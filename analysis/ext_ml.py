#!/usr/bin/env python3
"""Extensiones — reentrenamiento, ML-robusto y RULE offline por condición (docs/preregistro_extensiones.md §2.3, §3.3).
Escrito antes de tener datos de los barridos nuevos (después del tag prereg-extensiones-v1; adenda en la bitácora).

Datos: data/dataset_edges.csv (barrido v1, escenario base) + data/ext_barrido_edges.csv y data/ext_barrido.csv
       (parse_kpi.py --collect runs/ext/barrido --out data/ext_barrido.csv --edges-out data/ext_barrido_edges.csv).
Modelo: el GB monótono de ml_train.py (mismos hiperparámetros, semilla y restricciones), con 3 indicadores de escenario
        (B1, B2, B3; base = A y barrido v1) sin restricción de monotonía. Sin selección de modelo: el preregistro fija GB.
Recomendación (ML): por condición, P90 de J = P(tardío) + w·E[PP 1 s] sobre 200 réplicas bootstrap (estratificadas por
        velocidad, escenario e índice de borde), mezcla de bordes de la condición (1 borde: intra; 3 bordes: 1/3 intra y
        2/3 S1), empate ≤ 0,01 y desempate de ML-robusto (ml_robusto.pick_robust), en los 637 candidatos de ml_train.
RULE: mro_rule.run() desde RULE-def (2/1/480), con L y P medidos en el barrido de la condición. Si el barrido usó la
        media grilla (§8) y la regla visita una combinación no medida, usa la predicción media del modelo final para esa
        combinación (fijado antes de ver datos; se marca en la salida).

Salidas: results/ext_ml_recomendaciones.csv, results/ext_rule_trayectorias.csv, results/ext_ml_meta.json,
         results/ext_confirm_propuesto.yaml; con --write-confirm, la sección `confirm` de configs/extensiones.yaml.
Uso: ext_ml.py [--data-dir DIR] [--out-dir DIR] [--config YAML] [--write-confirm]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ml_robusto as mr  # noqa: E402
import ml_train as m  # noqa: E402
import mro_rule as rule  # noqa: E402

ROOT = m.ROOT
SCEN = ["B1", "B2", "B3"]
DEF = (3.0, 0.0, 480)


def scen_of(label):
    return label[:2] if isinstance(label, str) and label[:2] in SCEN else "base"


def features(df):
    return np.column_stack([m.features(df, "GB")] + [(df.esc == s).astype(int).values for s in SCEN])


class ExtModel(m.Model):
    """GB de ml_train con los indicadores de escenario (monotonía 0 en esas columnas)."""

    def __init__(self):
        super().__init__("GB")

    def fit(self, df):
        self.clf, self.reg = m.make("GB", len(df))
        for est in (self.clf, self.reg):
            est.set_params(monotonic_cst=list(est.monotonic_cst) + [0] * len(SCEN))
        X = features(df)
        self.clf.fit(X, df.y_late)
        self.reg.fit(X, df.y_pp)
        return self

    def predict(self, df):
        X = features(df)
        return self.clf.predict_proba(X)[:, 1], np.clip(self.reg.predict(X), 1e-9, None)


def conditions(xcfg):
    """Condiciones aprobadas: nombre -> (velocidad, escenario, etiqueta, π de bordes)."""
    keys = {"drop_db": "d", "drop_m": "L", "pause_s": "p", "sigma_db": "s", "dcorr_m": "c"}
    out = {}
    for cond, cand in xcfg["calibrated"].items():
        if cand is None:
            continue
        c = xcfg["conditions"][cond]
        lab = cond if c["ext"] == "A" else c["scenario"] + "".join(f"{keys[k]}{cand[k]:g}" for k in keys if k in cand)
        pi = {0: 1.0} if c["crossings"] == 1 else {0: 1 / 3, 1: 2 / 3}
        out[cond] = (c["speed"], "base" if c["ext"] == "A" else c["scenario"], lab, pi)
    return out


def load(data_dir: Path, conds):
    base = m.load().assign(esc="base", cond="v1")
    ext = pd.read_csv(data_dir / "ext_barrido_edges.csv")
    ext["y_late"] = ((ext.n_late + ext.n_early + ext.n_wrong) > 0).astype(int)
    ext["y_pp"] = ext.n_pp_1s
    ext["s1"] = (ext.edge_type == "s1").astype(int)
    lab2cond = {(v, lab): c for c, (v, _, lab, _) in conds.items()}
    ext["cond"] = [lab2cond.get((v, lab)) for v, lab in zip(ext.speed_kmh, ext.escenario)]
    ext = ext[ext.cond.notna()]
    ext["esc"] = [scen_of(x) for x in ext.escenario]
    cols = list(dict.fromkeys(list(base.columns) + ["esc", "cond"]))
    return pd.concat([base, ext[[c for c in cols if c in ext.columns]]], ignore_index=True)


def predict_cond(model, cand, v, esc, pi):
    pl, pp = np.zeros(len(cand)), np.zeros(len(cand))
    for s1, w in pi.items():
        p, mu = model.predict(cand.assign(speed_kmh=v, s1=s1, esc=esc))
        pl += w * p
        pp += w * mu
    return pl, pp


def bootstrap(e, cand, conds, w):
    rng = np.random.default_rng(m.SEED)
    groups = [g.index.to_numpy() for _, g in e.groupby(["speed_kmh", "esc", "edge"])]
    J = {c: np.zeros((m.N_BOOT, len(cand))) for c in conds}
    for b in range(m.N_BOOT):
        idx = np.concatenate([rng.choice(g, size=len(g), replace=True) for g in groups])
        mod = ExtModel().fit(e.loc[idx].reset_index(drop=True))
        for c, (v, esc, _, pi) in conds.items():
            pl, pp = predict_cond(mod, cand, v, esc, pi)
            J[c][b] = pl + w * pp
    return J


def rule_table(runs, v, lab, model, cand_pred):
    """(o, h, t) -> (L, P) medidos en la condición; las combinaciones no medidas de la grilla se completan con el modelo."""
    g = runs[(runs.speed_kmh == v) & (runs.escenario == lab)]
    tab = {(float(r.offset_db), float(r.hys_db), int(r.ttt_ms)):
           ((r.n_late + r.n_early + r.n_wrong) / r.n_edges, r.n_pp_1s / r.n_edges) for r in g.itertuples()}
    filled = {}
    for o, h, t in ((o, h, t) for o, h in rule.PAIR.values() for t in rule.TTTS):
        if (float(o), float(h), t) not in tab:
            filled[(float(o), float(h), t)] = cand_pred[(float(o), float(h), t)]
    return {**tab, **filled}, set(filled)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "results")
    ap.add_argument("--config", type=Path, default=ROOT / "configs/extensiones.yaml")
    ap.add_argument("--write-confirm", action="store_true", help="escribe la sección confirm del YAML (si es null)")
    a = ap.parse_args()
    xcfg = yaml.safe_load(a.config.read_text())
    if not xcfg.get("calibrated"):
        sys.exit("falta la sección calibrated (tag extensiones-escenarios)")
    w = xcfg["objective"]["w"]
    conds = conditions(xcfg)
    e = load(a.data_dir, conds)
    runs = pd.read_csv(a.data_dir / "ext_barrido.csv")
    cand = m.candidates()
    key = {(r.offset_db, r.hys_db, r.ttt_ms): i for i, r in enumerate(cand.itertuples())}
    model = ExtModel().fit(e)
    J = bootstrap(e, cand, conds, w)
    rec, traj, confirm = [], [], {}
    for c, (v, esc, lab, pi) in conds.items():
        pl, pp = predict_cond(model, cand, v, esc, pi)
        d_late, c_late, d_pp, c_pp = m.distances(cand, pl, pp)
        p90 = np.quantile(J[c], 0.9, axis=0)
        i = mr.pick_robust(cand, p90, d_late, d_pp)
        ml = (float(cand.offset_db[i]), float(cand.hys_db[i]), int(cand.ttt_ms[i]))
        pred = {k: (pl[j], pp[j]) for k, j in key.items()}
        table, filled = rule_table(runs, v, lab, model, pred)
        rows, final, stop = rule.run(table, rule.STARTS["RULE-def"])
        for r in rows:
            traj.append(dict(condicion=c, **r, medido=(float(r["offset_db"]), float(r["hys_db"]), int(r["ttt_ms"]))
                             not in filled, final="/".join(map(str, final)), parada=stop))
        confirm[c] = {"ML": dict(zip(("offset_db", "hys_db", "ttt_ms"), ml)),
                      "RULE": dict(zip(("offset_db", "hys_db", "ttt_ms"), (float(final[0]), float(final[1]), int(final[2]))))}
        for name, conf in (("ML", ml), ("DEF", DEF), ("RULE", tuple(final))):
            j = key[(float(conf[0]), float(conf[1]), int(conf[2]))]
            rec.append(dict(condicion=c, velocidad=v, escenario=lab, config=name, offset_db=conf[0], hys_db=conf[1],
                            ttt_ms=int(conf[2]), margen_db=conf[0] + conf[1], J_p90=p90[j], p_late=pl[j], e_pp=pp[j],
                            d_late=d_late[j], d_late_censurada=c_late[j], d_pp=d_pp[j], d_pp_censurada=c_pp[j],
                            n_empate=int((p90 <= p90.min() + 0.01).sum())))
        print(f"{c:7s} ML {ml[0]:g}/{ml[1]:g}/{ml[2]}  RULE {'/'.join(map(str, final))} ({stop}"
              f"{', con ' + str(len(filled)) + ' combinaciones predichas' if filled else ''})")
    a.out_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rec).to_csv(a.out_dir / "ext_ml_recomendaciones.csv", index=False, float_format="%.4f")
    pd.DataFrame(traj).to_csv(a.out_dir / "ext_rule_trayectorias.csv", index=False, float_format="%.4f")
    (a.out_dir / "ext_ml_meta.json").write_text(json.dumps(
        {"bordes_entrenamiento": int(len(e)), "bordes_por_condicion": e.groupby("cond").size().to_dict(),
         "monotonia_violada": {s: m.monotonic_violations(model, cand.assign(esc=s)) for s in ["base"] + SCEN},
         "n_boot": m.N_BOOT, "seed": m.SEED, "w": w},
        indent=2))
    block = "confirm:\n" + "".join(
        f"  {c}: {{ML: {{offset_db: {x['ML']['offset_db']:g}, hys_db: {x['ML']['hys_db']:g}, ttt_ms: {x['ML']['ttt_ms']}}}, "
        f"RULE: {{offset_db: {x['RULE']['offset_db']:g}, hys_db: {x['RULE']['hys_db']:g}, ttt_ms: {x['RULE']['ttt_ms']}}}}}\n"
        for c, x in confirm.items())
    (a.out_dir / "ext_confirm_propuesto.yaml").write_text(block)
    print(block, end="")
    if a.write_confirm:
        txt = a.config.read_text()
        if "\nconfirm: null\n" not in txt:
            sys.exit("la sección confirm ya no es null: no se sobrescribe")
        a.config.write_text(txt.replace("\nconfirm: null\n", "\n" + block))
        print(f"-> {a.config}: revisar, commitear y crear el tag extensiones-configs antes de ext_confirm")


if __name__ == "__main__":
    main()
