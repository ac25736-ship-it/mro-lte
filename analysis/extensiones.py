#!/usr/bin/env python3
"""Extensiones A y B — análisis de la etapa confirmatoria (docs/preregistro_extensiones.md §4 y §5).
Fijado antes de correr nada (tag prereg-extensiones-v1). Probado solo con datos sintéticos (--data-dir).

Entrada: parse_kpi.py --collect runs/ext/confirm --out data/ext_confirm.csv --events-out data/ext_confirm_events.csv;
         configs/extensiones.yaml (secciones calibrated y confirm congeladas).

Por condición (A90, A120, B1_v3, ..., las que estén en `confirm`), con J = (fallos + w · PP_{T_pp}) / bordes:
- D pareada por semilla (CRN), solo semillas con los tres brazos completos. Si quedan < n_min, las hipótesis de la
  condición no se cumplen y su p vale 1 para Holm.
- validacion.compare(): límite superior conservador = máx(bootstrap por semilla P97,5; IC t) y p unilateral exacto de
  la permutación de signos (p_signos_A_menor).
- Superioridad: Holm dentro de cada familia (HA1: ML−DEF en A; HA2: ML−RULE en A; HB1: ML−DEF en B; HB2: ML−RULE
  en B) sobre p_signos_A_menor; se cumple si p ajustado < α.
- HB3 (solo B): no inferioridad ML−DEF con límite superior conservador ≤ δ.
- Robustez (solo se informa): superioridad ML−DEF con w = w_robustez, con el mismo Holm.
Siempre se informan los eventos (fallos, PP 1/2/5 s, rlf_otro), HO e interrupción por borde y las configuraciones.

Salidas: results/extensiones_comparaciones.csv, results/extensiones_tabla.csv, results/extensiones_resumen.txt
Uso: extensiones.py [--data-dir DIR] [--out-dir DIR] [--config YAML]
"""
import argparse
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validacion as va  # noqa: E402

ROOT = va.ROOT
ARMS = ("DEF", "ML", "RULE")
FAMILIES = {("A", "DEF"): "HA1", ("A", "RULE"): "HA2", ("B", "DEF"): "HB1", ("B", "RULE"): "HB2"}


def esc_label(cond, c, cand):
    """Igual que sweep.ext_esc: A90 o B1d10L20."""
    keys = {"drop_db": "d", "drop_m": "L", "pause_s": "p", "sigma_db": "s", "dcorr_m": "c"}
    return cond if c["ext"] == "A" else c["scenario"] + "".join(f"{keys[k]}{cand[k]:g}" for k in keys if k in cand)


def holm(p):
    """p ajustados de Holm (step-down) en el orden original."""
    p = np.asarray(p, float)
    order = np.argsort(p, kind="stable")
    adj, run = np.empty_like(p), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(p) - rank) * p[i]))
        adj[i] = run
    return adj


def load(data_dir: Path):
    r = pd.read_csv(data_dir / "ext_confirm.csv")
    ev = pd.read_csv(data_dir / "ext_confirm_events.csv")
    for d in (r, ev):
        d["key"] = list(zip(d.speed_kmh, d.offset_db.astype(float), d.hys_db.astype(float), d.ttt_ms, d.seed))
    r["fail"] = r.n_late + r.n_early + r.n_wrong
    return r, ev


def condition_cfg(xcfg, cond, seeds):
    """Formato de validacion.py para una condición: brazo -> {arm, v: ((o, h, t), semillas)}."""
    conf, v = {"DEF": xcfg["def_config"], **xcfg["confirm"][cond]}, xcfg["conditions"][cond]["speed"]
    return {a: {"arm": a, v: ((float(conf[a]["offset_db"]), float(conf[a]["hys_db"]), int(conf[a]["ttt_ms"])),
                              list(seeds))} for a in ARMS}


def analyze(r, ev, xcfg):
    obj = xcfg["objective"]
    seeds = xcfg["seeds"]["confirm"]
    comps, tab, excl = [], [], []
    for cond, c in xcfg["conditions"].items():
        if cond not in (xcfg.get("confirm") or {}):
            continue
        v, lab = c["speed"], esc_label(cond, c, xcfg["calibrated"][cond])
        rc, evc = r[(r.speed_kmh == v) & (r.escenario == lab)], ev[(ev.speed_kmh == v) & (ev.escenario == lab)]
        cfg = condition_cfg(xcfg, cond, seeds)
        have = set(rc.key)
        ok = [s for s in seeds if all(k in have for a in ARMS for k in va.runs_of(cfg, a, v, [s]))]
        excl += [(cond, s) for s in seeds if s not in ok]
        for a in ARMS:
            cfg[a][v] = (cfg[a][v][0], ok)
        n_ok = len(ok)
        for w, fam_sfx in ((obj["w"], ""), (obj["w_robustez"], "_w")):
            J = va.J_runs(rc, None, w=w, tpp=obj["t_pp_s"]) if n_ok else None
            for b in ("DEF", "RULE"):
                if fam_sfx and b == "RULE":
                    continue
                fam = FAMILIES[(c["ext"], b)] + fam_sfx
                row = dict(familia=fam, condicion=cond, w=w, B=b, n_semillas=n_ok)
                if n_ok >= obj["n_min"]:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        res = va.compare(J, cfg, "ML", b, [v], fam, delta=obj["delta"])
                    row.update({k: res[k] for k in ("D_media", "boot_hi", "t_hi", "lim_sup_conservador",
                                                    "p_signos_A_menor", "n_D_neg", "n_D_cero", "n_D_pos")})
                    row["p"] = res["p_signos_A_menor"]
                    row["no_inferior"] = bool(res["lim_sup_conservador"] <= obj["delta"])
                else:  # D1: menos de n_min semillas completas -> no cumplida
                    row.update(p=1.0, no_inferior=False, lim_sup_conservador=np.nan)
                comps.append(row)
        for a in ARMS:
            (o, h, t), _ = cfg[a][v]
            g = rc[rc.key.isin(va.runs_of(cfg, a, v))]
            if g.empty:
                continue
            gev = evc[evc.key.isin(g.key) & evc.in_win].drop_duplicates(["run_id", "gap_ms"])
            edges = int(g.n_edges.sum())
            tab.append(dict(condicion=cond, brazo=a, offset_db=o, hys_db=h, ttt_ms=t, corridas=len(g), bordes=edges,
                            J=float(((g.fail + obj["w"] * g[f"n_pp_{obj['t_pp_s']}s"]) / g.n_edges).mean()),
                            fallos=int(g.fail.sum()), tardios=int(g.n_late.sum()), prematuros=int(g.n_early.sum()),
                            erroneos=int(g.n_wrong.sum()), rlf_otro=int(g.n_rlf_other.sum()),
                            pp1=int(g.n_pp_1s.sum()), pp2=int(g.n_pp_2s.sum()), pp5=int(g.n_pp_5s.sum()),
                            ho_borde=float(g.n_ho_ok.sum() / edges),
                            interrupcion_ms_borde=float(gev.gap_ms.fillna(0).sum() / edges)))
    comp = pd.DataFrame(comps)
    comp["p_holm"] = np.nan
    for fam, g in comp.groupby("familia"):
        comp.loc[g.index, "p_holm"] = holm(g.p.values)
    comp["superior"] = comp.p_holm < obj["alpha"]
    return comp, pd.DataFrame(tab), excl


def reading(comp, tab, n_min):
    """Frases de §5 por condición (comparación frente a DEF con el w primario)."""
    out = []
    prim = comp[comp.familia.isin(["HA1", "HB1"])]
    for _, x in prim.iterrows():
        ev = tab[(tab.condicion == x.condicion)].set_index("brazo")
        cnt = (f"fallos ML/DEF = {ev.fallos.get('ML', '?')}/{ev.fallos.get('DEF', '?')}, "
               f"PP(1 s) ML/DEF = {ev.pp1.get('ML', '?')}/{ev.pp1.get('DEF', '?')}")
        if x.superior:
            out.append(f"- En {x.condicion}, el ML reduce J frente a la configuración por defecto ({cnt}).")
        elif x.no_inferior:
            out.append(f"- En {x.condicion}, el ML no empeora frente a la configuración por defecto; la reducción "
                       f"observada no es concluyente ({cnt}).")
        else:
            out.append(f"- En {x.condicion}, el ML no mejora frente a la configuración por defecto ({cnt}"
                       + (f"; n = {x.n_semillas} < {n_min} semillas completas" if x.n_semillas < n_min else "") + ").")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "results")
    ap.add_argument("--config", type=Path, default=ROOT / "configs/extensiones.yaml")
    a = ap.parse_args()
    xcfg = yaml.safe_load(a.config.read_text())
    if not xcfg.get("confirm") or not xcfg.get("calibrated"):
        sys.exit("faltan las secciones calibrated/confirm de configs/extensiones.yaml")
    r, ev = load(a.data_dir)
    comp, tab, excl = analyze(r, ev, xcfg)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    comp.to_csv(a.out_dir / "extensiones_comparaciones.csv", index=False, float_format="%.4f")
    tab.to_csv(a.out_dir / "extensiones_tabla.csv", index=False, float_format="%.4f")
    descartadas = [c for c, x in xcfg["calibrated"].items() if x is None]
    out = [f"Condiciones descartadas en el piloto o la calibración: {descartadas or 'ninguna'}",
           f"Semillas excluidas por corrida incompleta: {excl or 'ninguna'}"]
    with pd.option_context("display.width", 220, "display.max_columns", 40, "display.float_format", "{:.4f}".format):
        out.append("\n== Comparaciones (D = J(ML) − J(B); superioridad: p de signos con Holm < α; HB3: lím. sup. ≤ δ)")
        out.append(comp.to_string(index=False))
        for fam in ("HA1", "HB1"):
            g = comp[comp.familia == fam]
            if len(g):
                out.append(f"{fam}: superioridad en {int(g.superior.sum())}/{len(g)} condiciones "
                           f"({', '.join(g[g.superior].condicion) or 'ninguna'})")
        g = comp[comp.familia == "HB1"]
        if len(g):
            out.append(f"HB3: no inferioridad en {int(g.no_inferior.sum())}/{len(g)} condiciones")
        out.append("\n== Tabla descriptiva (J con el w primario)")
        out.append(tab.to_string(index=False))
    out.append("\n== Lectura (§5)")
    out += reading(comp, tab, xcfg["objective"]["n_min"])
    txt = "\n".join(out)
    (a.out_dir / "extensiones_resumen.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
