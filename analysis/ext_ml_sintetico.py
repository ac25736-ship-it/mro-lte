#!/usr/bin/env python3
"""Prueba de analysis/ext_ml.py con barridos SINTÉTICOS (deterministas) más el barrido v1 real (data/dataset_edges.csv).
No lee corridas nuevas. Termina con error si algún chequeo falla.

Generador (por borde): logit P(tardío) = −4 + 0,9·(margen − 3) + 0,006·(TTT − 480) + k_condición, con fallo si
P ≥ 0,5 (determinista); PP = redondeo de 0,6·exp(−0,8·margen)·(2 si TTT < 200), ×4 en B2.
k: A90 = +3, A120 = +5, B1_v30 = +4, B2_v3 = 0. A120 y B1_v30 fallan siempre en RULE-def (2/1/480) -> la regla debe
moverse; B1_v30 usa media grilla -> la regla completa con el modelo las combinaciones no medidas.

Uso: ext_ml_sintetico.py [--keep DIR]
"""
import argparse
import itertools
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ext_ml as X  # noqa: E402

ROOT = X.ROOT
K = {"A90": 3.0, "A120": 5.0, "B1_v30": 4.0, "B2_v3": 0.0}


def config():
    x = yaml.safe_load((ROOT / "configs/extensiones.yaml").read_text())
    x["calibrated"] = {"A90": {}, "A120": {}, "B1_v3": None, "B2_v3": {"pause_s": 10}, "B3_v3": None,
                       "B1_v30": {"drop_db": 15, "drop_m": 20}, "B2_v30": None, "B3_v30": None}
    return x


def data(xcfg):
    conds, g = X.conditions(xcfg), xcfg["grid"]
    runs, edges = [], []
    for c, (v, esc, lab, pi) in conds.items():
        n_edges = xcfg["conditions"][c]["crossings"]
        for i, j, k in itertools.product(range(4), range(4), range(4)):
            if c == "B1_v30" and (i + j + k) % 2:  # media grilla en B1_v30
                continue
            o, h, t = g["offset_db"][i], g["hys_db"][j], g["ttt_ms"][k]
            mg = o + h
            p = 1 / (1 + math.exp(-(-4 + 0.9 * (mg - 3) + 0.006 * (t - 480) + K[c])))
            late = int(p >= 0.5)
            pp = round(0.6 * math.exp(-0.8 * mg) * (2 if t < 200 else 1) * (4 if esc == "B2" else 1))
            base = dict(run_id=f"v{v:02d}_o{o}_h{h}_t{t}_s{xcfg['seeds']['barrido'][c]}_{lab}", speed_kmh=v,
                        seed=xcfg["seeds"]["barrido"][c], offset_db=o, hys_db=h, ttt_ms=t, escenario=lab)
            for ed in range(n_edges):
                edges.append(dict(base, edge=ed, edge_type="intra" if ed == 0 else "s1", n_late=late, n_early=0,
                                  n_wrong=0, n_pp_1s=pp, n_ho_ok=1 - late + 2 * pp))
            runs.append(dict(base, n_late=late * n_edges, n_early=0, n_wrong=0, n_pp_1s=pp * n_edges,
                             n_edges=n_edges))
    return pd.DataFrame(runs), pd.DataFrame(edges)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", type=Path, default=None)
    a = ap.parse_args()
    d = a.keep or Path(tempfile.mkdtemp())
    d.mkdir(parents=True, exist_ok=True)
    xcfg = config()
    runs, edges = data(xcfg)
    runs.to_csv(d / "ext_barrido.csv", index=False)
    edges.to_csv(d / "ext_barrido_edges.csv", index=False)
    (d / "cfg.yaml").write_text(yaml.safe_dump(xcfg, sort_keys=False).replace("confirm: null", "confirm: null"))
    res = subprocess.run([sys.executable, str(Path(__file__).with_name("ext_ml.py")), "--data-dir", str(d),
                          "--out-dir", str(d / "out"), "--config", str(d / "cfg.yaml"), "--write-confirm"],
                         capture_output=True, text=True)
    print(res.stdout[-2500:], res.stderr[-1500:])
    rec = pd.read_csv(d / "out/ext_ml_recomendaciones.csv")
    traj = pd.read_csv(d / "out/ext_rule_trayectorias.csv")
    conf = yaml.safe_load((d / "cfg.yaml").read_text())["confirm"]
    ml = rec[rec.config == "ML"].set_index("condicion")
    # rule_table directo: B1_v30 tiene 32 combinaciones medidas y completa el resto de los 40 estados de la regla
    xc = X.conditions(xcfg)
    v, esc, lab, pi = xc["B1_v30"]
    cand = X.m.candidates()
    pred = {(r.offset_db, r.hys_db, r.ttt_ms): (0.0, 0.0) for r in cand.itertuples()}
    table, filled = X.rule_table(runs, v, lab, None, pred)
    checks = [
        ("ext_ml.py terminó sin error", res.returncode == 0),
        ("4 condiciones aprobadas recomendadas", set(ml.index) == set(K)),
        ("A120: ML adelanta el HO frente a DEF (margen < 3 o TTT < 480)",
         ml.loc["A120", "margen_db"] < 3 or ml.loc["A120", "ttt_ms"] < 480),
        ("A120: P(tardío) de ML < la de DEF",
         ml.loc["A120", "p_late"] < rec[(rec.condicion == "A120") & (rec.config == "DEF")].p_late.iloc[0]),
        ("A120: RULE se mueve desde 2/1/480", traj[traj.condicion == "A120"].final.iloc[0] != "2/1/480"),
        ("B1_v30: RULE se mueve desde 2/1/480", traj[traj.condicion == "B1_v30"].final.iloc[0] != "2/1/480"),
        ("B1_v30: media grilla completada (40 estados, alguno predicho)", len(table) >= 40 and len(filled) > 0),
        ("confirm escrito en el YAML con ML y RULE por condición",
         isinstance(conf, dict) and set(conf) == set(K) and all({"ML", "RULE"} <= set(x) for x in conf.values())),
        ("ML en pasos de 0,5 dB y TTT válido", all((x["ML"]["offset_db"] * 2) % 1 == 0 and (x["ML"]["hys_db"] * 2) % 1 == 0
                                                  and x["ML"]["ttt_ms"] in X.m.TTTS for x in conf.values())),
    ]
    for name, ok in checks:
        print(f"{'OK   ' if ok else 'FALLA'} {name}")
    if not all(ok for _, ok in checks):
        sys.exit(1)


if __name__ == "__main__":
    main()
