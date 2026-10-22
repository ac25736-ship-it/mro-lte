#!/usr/bin/env python3
"""Fase 6 — Región segura por velocidad según el ML (interpretación; docs/plan_validacion.md §5).

Región segura = meseta de candidatos empatados en el P90 de J (P90 <= mínimo + 0,01; w = 0,25, T_pp = 1 s), con el
mismo GB y las mismas 200 réplicas bootstrap del ML principal (reconstruidos y verificados por ml_robusto.py).
Cada celda margen × TTT muestra la fracción de pares (offset, hys) con ese margen que están en la meseta.

Salidas: results/ml_region_segura.csv, results/figs/ml_region_segura.png
Uso: fig_region_segura.py
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ml_robusto as mr  # noqa: E402
import ml_train as m  # noqa: E402

SURF, INK, INK2, MUTED = "#fcfcfb", "#0b0b0b", "#52514e", "#898781"
MARKS = [("DEF", "s", INK, 9), ("RULE-mal", "o", "#e34948", 9), ("ML", "*", "#eb6834", 15),
         ("ML-robusto", "D", "#6250d6", 8)]


def main():
    e, cand = m.load(), m.candidates()
    PL, PP = mr.bootstrap_parts(e, cand)
    rec = pd.read_csv(m.ROOT / "results/ml_recomendaciones.csv")
    vc = yaml.safe_load((m.ROOT / "configs/validation_configs.yaml").read_text())
    confs = {"DEF": vc["configs"]["DEF"], "RULE-mal": vc["configs"]["RULE-mal"], "ML": vc["configs"]["ML"],
             "ML-robusto": vc["exploratory"]["ML-robusto"]}
    rows, frac = [], {}
    margins = np.arange(0, 9.01, 0.5)
    for v in m.SPEEDS:
        p90 = np.quantile(PL[v] + m.W * PP[v], 0.9, axis=0)
        i_ml = rec[(rec.speed_kmh == v) & (rec.config == "ML")].index[0]
        assert abs(p90.min() - rec.J_p90[i_ml]) < 0.01 + 1e-9  # el ML congelado está en la meseta
        flat = p90 <= p90.min() + 0.01
        rows.append(cand.assign(speed_kmh=v, J_p90=p90, en_meseta=flat))
        F = np.full((len(margins), len(m.TTTS)), np.nan)
        for a, mg in enumerate(margins):
            for b, t in enumerate(m.TTTS):
                sel = (cand.margen_db == mg) & (cand.ttt_ms == t)
                if sel.any():
                    F[a, b] = flat[sel].mean()
        frac[v] = (F, int(flat.sum()))
    pd.concat(rows).to_csv(m.ROOT / "results/ml_region_segura.csv", index=False, float_format="%.4f")

    fig, axes = plt.subplots(1, 4, figsize=(13, 4.8), sharey=True, constrained_layout=True)
    fig.patch.set_facecolor(SURF)
    for ax, v in zip(axes, m.SPEEDS):
        F, n = frac[v]
        im = ax.imshow(F, origin="lower", aspect="auto", cmap="Greens", vmin=0, vmax=1,
                       extent=(-0.5, len(m.TTTS) - 0.5, -0.25, 9.25))
        for k, (name, mk, col, ms) in enumerate(MARKS):
            c = confs[name][v]
            dx = (k - 1.5) * 0.12  # pequeño corrimiento para que no se tapen si coinciden
            ax.plot(m.TTTS.index(c["ttt_ms"]) + dx, c["offset_db"] + c["hys_db"], mk, color=col, markersize=ms,
                    markeredgecolor=SURF, markeredgewidth=1.5, label=name)
        ax.set_xticks(range(len(m.TTTS)), m.TTTS, fontsize=7.5)
        ax.set_title(f"{v} km/h{' (no vista)' if v == 45 else ''} — meseta: {n}/637", fontsize=10.5, color=INK)
        ax.set_xlabel("TTT (ms)", color=INK2)
        ax.tick_params(colors=MUTED)
        ax.set_facecolor(SURF)
        for sp in ax.spines.values():
            sp.set_visible(False)
    axes[0].set_ylabel("Margen offset + hys (dB)", color=INK2)
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="outside lower center", ncol=4, fontsize=9, frameon=False, labelcolor=INK2)
    cb = fig.colorbar(im, ax=axes, shrink=0.85, pad=0.01)
    cb.set_label("Fracción de pares offset/hys en la meseta", color=INK2)
    cb.outline.set_visible(False)
    fig.suptitle("Región segura según el ML: candidatos con P90 de J ≤ mínimo + 0,01 (w = 0,25, PP de 1 s; "
                 "200 réplicas bootstrap)", x=0.01, ha="left", color=INK, fontsize=11)
    fig.savefig(m.ROOT / "results/figs/ml_region_segura.png", dpi=200, facecolor=SURF)
    print({v: frac[v][1] for v in m.SPEEDS})


if __name__ == "__main__":
    main()
