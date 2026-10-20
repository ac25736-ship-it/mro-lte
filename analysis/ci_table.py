#!/usr/bin/env python3
"""Fase 5 — Tabla de KPI por combinación (velocidad, offset, hys, TTT) con intervalos de confianza al 95 %.

- Tasas (HOF, PP): IC de Wilson sobre los conteos sumados de las corridas de la combinación.
  HOF = fallos / (HO intentados + tardíos);  PP_Ts = PP / HO exitosos.
- Eventos por borde: IC de Poisson exacto (Garwood) para fallos/borde y PP/borde.
- Interrupción: media del hueco máximo de ping por HO.

Uso: ci_table.py data/dataset.csv --out results/kpi_por_combinacion.csv
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

KEYS = ["speed_kmh", "offset_db", "hys_db", "ttt_ms"]


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan, np.nan)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (p, max(0.0, c - h), min(1.0, c + h))


def garwood(k, expo):
    lo = stats.chi2.ppf(0.025, 2 * k) / 2 if k > 0 else 0.0
    hi = stats.chi2.ppf(0.975, 2 * (k + 1)) / 2
    return (k / expo, lo / expo, hi / expo)


def table(df):
    rows = []
    for key, g in df.groupby(KEYS):
        n_fail = int((g.n_late + g.n_early + g.n_wrong).sum())
        n_den = int((g.n_ho_att + g.n_late).sum())
        n_ok = int(g.n_ho_ok.sum())
        edges = int(g.n_edges.sum())
        r = dict(zip(KEYS, key))
        r.update(runs=len(g), edges=edges, n_ho_ok=n_ok, n_late=int(g.n_late.sum()), n_early=int(g.n_early.sum()),
                 n_wrong=int(g.n_wrong.sum()), n_pp_1s=int(g.n_pp_1s.sum()), n_pp_5s=int(g.n_pp_5s.sum()))
        r["hof"], r["hof_lo"], r["hof_hi"] = wilson(n_fail, n_den)
        r["pp1"], r["pp1_lo"], r["pp1_hi"] = wilson(r["n_pp_1s"], n_ok)
        r["pp5"], r["pp5_lo"], r["pp5_hi"] = wilson(r["n_pp_5s"], n_ok)
        r["fail_per_edge"], r["fail_per_edge_lo"], r["fail_per_edge_hi"] = garwood(n_fail, edges)
        r["ho_per_edge"] = n_ok / edges if edges else np.nan
        r["ho_gap_ms_mean"] = g.ho_gap_ms_mean.mean()
        rows.append(r)
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset", type=Path)
    ap.add_argument("--out", type=Path, default=Path("results/kpi_por_combinacion.csv"))
    a = ap.parse_args()
    t = table(pd.read_csv(a.dataset))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    t.to_csv(a.out, index=False, float_format="%.4f")
    show = t[KEYS + ["edges", "n_ho_ok", "n_late", "n_early", "n_wrong", "n_pp_1s", "n_pp_5s", "hof", "hof_lo", "hof_hi",
                     "pp5", "ho_per_edge", "ho_gap_ms_mean"]]
    with pd.option_context("display.width", 200, "display.max_columns", 30, "display.float_format", "{:.2f}".format):
        print(show.to_string(index=False))
    print(f"\n-> {a.out}")


if __name__ == "__main__":
    main()
