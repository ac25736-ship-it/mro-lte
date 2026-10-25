#!/usr/bin/env python3
"""Prueba de analysis/extensiones.py con datos SINTÉTICOS (no lee corridas). Comprueba §4 con casos de resultado
conocido y termina con error si alguno no sale como se espera.

Casos (10 semillas, 3 bordes a 90/30 km/h; ML y RULE con 0 eventos salvo que se indique):
- A90:    DEF falla en 8 semillas            -> p = 2^-8; HA1 (m = 1) superior.
- B1_v30: DEF falla en 7 semillas            -> p = 2^-7 = 0,0078; Holm con m = 3: 0,023 < 0,05, superior.
- B2_v30: DEF falla en 3 semillas            -> p = 1/8: no superior; D ≤ 0 en todas: HB3 no inferior.
- B3_v30: solo 4 semillas con los 3 brazos   -> n < 5: no se cumple ninguna hipótesis, p = 1.
- RULE en B1_v30 falla en 2 semillas         -> HB2 de B1_v30 no superior (p = 1/4).

Uso: extensiones_sintetico.py [--keep DIR]
"""
import argparse
import sys
import tempfile
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extensiones as ex  # noqa: E402

ROOT = ex.ROOT
SEEDS = list(range(6001, 6011))
CONF = {"DEF": (3.0, 0.0, 480), "ML": (2.0, 1.0, 256), "RULE": (2.0, 0.0, 480)}


def config():
    x = yaml.safe_load((ROOT / "configs/extensiones.yaml").read_text())
    x["calibrated"] = {"A90": {}, "A120": None, "B1_v3": None, "B2_v3": None, "B3_v3": None,
                       "B1_v30": {"drop_db": 15, "drop_m": 20}, "B2_v30": {"pause_s": 10},
                       "B3_v30": {"sigma_db": 8, "dcorr_m": 50}}
    arms = {a: dict(zip(("offset_db", "hys_db", "ttt_ms"), CONF[a])) for a in ("ML", "RULE")}
    x["confirm"] = {c: arms for c in ("A90", "B1_v30", "B2_v30", "B3_v30")}
    return x


def runs(xcfg):
    fails = {("A90", "DEF"): 8, ("B1_v30", "DEF"): 7, ("B2_v30", "DEF"): 3, ("B3_v30", "DEF"): 6,
             ("B1_v30", "RULE"): 2}
    rows, evs = [], []
    for cond, conf in xcfg["confirm"].items():
        c = xcfg["conditions"][cond]
        lab = ex.esc_label(cond, c, xcfg["calibrated"][cond])
        for a, (o, h, t) in CONF.items():
            for i, s in enumerate(SEEDS):
                if cond == "B3_v30" and a == "ML" and i >= 4:  # B3_v30: ML solo terminó 4 semillas
                    continue
                late = 1 if i < fails.get((cond, a), 0) else 0
                rid = f"v{c['speed']:02d}_o{o:g}_h{h:g}_t{t}_s{s}_{lab}"
                base = dict(run_id=rid, speed_kmh=c["speed"], seed=s, offset_db=o, hys_db=h, ttt_ms=t, escenario=lab)
                rows.append(dict(base, n_late=late, n_early=0, n_wrong=0, n_rlf_other=0, n_pp_1s=0, n_pp_2s=0,
                                 n_pp_5s=0, n_edges=3, n_ho_ok=3 - late))
                evs.append(dict(base, event="ho", in_win=True, gap_ms=75.0))
                if late:
                    evs.append(dict(base, event="rlf", in_win=True, gap_ms=450.0))
    return pd.DataFrame(rows), pd.DataFrame(evs)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", type=Path, default=None, help="guardar los CSV sintéticos y las salidas en DIR")
    a = ap.parse_args()
    xcfg = config()
    r, ev = runs(xcfg)
    d = a.keep or Path(tempfile.mkdtemp())
    d.mkdir(parents=True, exist_ok=True)
    r.to_csv(d / "ext_confirm.csv", index=False)
    ev.to_csv(d / "ext_confirm_events.csv", index=False)
    r, ev = ex.load(d)
    comp, tab, excl = ex.analyze(r, ev, xcfg)
    g = comp.set_index(["familia", "condicion"])
    checks = [
        ("A90 HA1 superior (p = 2^-8)", bool(g.loc[("HA1", "A90"), "superior"])
         and abs(g.loc[("HA1", "A90"), "p"] - 2 ** -8) < 1e-9),
        ("B1_v30 HB1 superior con Holm (3 × 2^-7)", bool(g.loc[("HB1", "B1_v30"), "superior"])
         and abs(g.loc[("HB1", "B1_v30"), "p_holm"] - 3 * 2 ** -7) < 1e-9),
        ("B2_v30 HB1 no superior", not g.loc[("HB1", "B2_v30"), "superior"]),
        ("B2_v30 HB3 no inferior", bool(g.loc[("HB1", "B2_v30"), "no_inferior"])),
        ("B3_v30 n = 4 < 5: p = 1, no superior, no HB3", g.loc[("HB1", "B3_v30"), "n_semillas"] == 4
         and g.loc[("HB1", "B3_v30"), "p"] == 1 and not g.loc[("HB1", "B3_v30"), "superior"]
         and not g.loc[("HB1", "B3_v30"), "no_inferior"]),
        ("B1_v30 HB2 (frente a RULE) no superior", not g.loc[("HB2", "B1_v30"), "superior"]),
        ("6 semillas excluidas (B3_v30)", len(excl) == 6),
        ("robustez w = 0,5 informada para las 4 condiciones", (comp.familia.str.endswith("_w")).sum() == 4),
        ("tabla: 4 condiciones × 3 brazos", len(tab) == 12),
    ]
    for name, ok in checks:
        print(f"{'OK   ' if ok else 'FALLA'} {name}")
    print("\n".join(ex.reading(comp, tab, xcfg["objective"]["n_min"])))
    if not all(ok for _, ok in checks):
        sys.exit(1)


if __name__ == "__main__":
    main()
