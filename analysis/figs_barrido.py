#!/usr/bin/env python3
"""Figuras y tabla de zonas del barrido v1 (Fase 5) para el informe y el PPT.

- results/figs/mapa_margen_ttt.png      mapa de calor margen (offset+hys) × TTT por velocidad: tipo de falla y tasa por borde
- results/figs/costo_margen_ttt.png     mismo mapa con el costo J = HOF/borde + w·PP1/borde (w y T_pp = 1 s del plan de validación)
- results/figs/costo_margen_ttt_pp{2,5}.png  sensibilidad del costo a la ventana de ping-pong (T_pp = 2 y 5 s)
- results/figs/combos_sin_problemas.png combinaciones sin fallos ni ping-pong (T=5 s) por velocidad
- results/figs/interrupcion.png         distribución (ECDF) de la interrupción: HO exitoso, RLF con restablecimiento, RLF con caída
- results/zonas_margen.csv              eventos agregados por (velocidad, margen, TTT)

Uso: figs_barrido.py [--w 0.25]
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/figs"
DPI = 200
# Paleta de referencia (skill dataviz, modo claro)
SURF, INK, INK2, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9"
BLUE, RED, NEUTRAL = "#2a78d6", "#e34948", "#f0efec"
CAT = ["#2a78d6", "#eb6834", "#1baf7a"]
DIVERGING = LinearSegmentedColormap.from_list("pp_late", ["#104281", "#3987e5", "#9ec5f4", NEUTRAL,
                                                          "#f2a3a2", RED, "#a12a2a"])

plt.rcParams.update({"figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
                     "text.color": INK, "axes.labelcolor": INK2, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.edgecolor": "#c3c2b7", "font.size": 10, "axes.titlesize": 11,
                     "axes.spines.top": False, "axes.spines.right": False})


def zonas(d):
    d = d.assign(margen_db=d.offset_db + d.hys_db, fail=d.n_late + d.n_early + d.n_wrong)
    z = d.groupby(["speed_kmh", "margen_db", "ttt_ms"]).agg(
        combos=("run_id", "size"), edges=("n_edges", "sum"), n_ho_ok=("n_ho_ok", "sum"), fail=("fail", "sum"),
        n_late=("n_late", "sum"), n_pp_5s=("n_pp_5s", "sum"), n_pp_2s=("n_pp_2s", "sum"), n_pp_1s=("n_pp_1s", "sum")).reset_index()
    z["fail_per_edge"] = z.fail / z.edges
    for t in (1, 2, 5):
        z[f"pp{t}_per_edge"] = z[f"n_pp_{t}s"] / z.edges
    return z


def heat(z, value, title, fname, cbar_label, annot):
    speeds = sorted(z.speed_kmh.unique())
    ttts = sorted(z.ttt_ms.unique())
    margins = sorted(z.margen_db.unique())
    vmax = max(1e-9, np.nanmax(np.abs(value(z))))
    fig, axes = plt.subplots(1, len(speeds), figsize=(11, 4.6), sharey=True, constrained_layout=True)
    for ax, v in zip(axes, speeds):
        g = z[z.speed_kmh == v].set_index(["margen_db", "ttt_ms"])
        M = np.array([[value(g.loc[(m, t)]) if (m, t) in g.index else np.nan for t in ttts] for m in margins])
        im = ax.imshow(M, origin="lower", aspect="auto", cmap=DIVERGING,
                       norm=TwoSlopeNorm(vmin=-vmax, vcenter=0, vmax=vmax))
        for i, m in enumerate(margins):
            for j, t in enumerate(ttts):
                if (m, t) in g.index:
                    s = annot(g.loc[(m, t)])
                    if s:
                        ax.text(j, i, s, ha="center", va="center", fontsize=7.5,
                                color="white" if abs(M[i, j]) > 0.55 * vmax else INK)
        ax.set_xticks(range(len(ttts)), [str(t) for t in ttts])
        ax.set_yticks(range(len(margins)), [str(m) for m in margins])
        # separadores de 2 px entre celdas
        ax.set_xticks(np.arange(-.5, len(ttts)), minor=True)
        ax.set_yticks(np.arange(-.5, len(margins)), minor=True)
        ax.grid(which="minor", color=SURF, linewidth=2)
        ax.tick_params(which="minor", length=0)
        ax.set_title(f"{v} km/h", color=INK)
        ax.set_xlabel("TTT (ms)")
        for sp in ax.spines.values():
            sp.set_visible(False)
    axes[0].set_ylabel("Margen offset + hys (dB)")
    cb = fig.colorbar(im, ax=axes, shrink=0.85, pad=0.01)
    cb.set_label(cbar_label, color=INK2)
    cb.outline.set_visible(False)
    cb.ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{abs(x):g}"))  # el signo solo codifica el tipo
    fig.suptitle(title, color=INK, fontsize=12, x=0.01, ha="left")
    fig.savefig(OUT / fname, dpi=DPI)
    plt.close(fig)


def fmt(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def combos_fig(d):
    d = d.assign(fail=d.n_late + d.n_early + d.n_wrong)
    s = d.groupby("speed_kmh").apply(lambda g: int(((g.fail == 0) & (g.n_pp_5s == 0)).sum()), include_groups=False)
    fig, ax = plt.subplots(figsize=(6, 3.6), constrained_layout=True)
    x = [f"{v} km/h" for v in s.index]
    ax.bar(x, s.values, width=0.5, color=BLUE)
    ax.axhline(64, color=MUTED, linewidth=1, linestyle=(0, (3, 3)))
    ax.text(len(x) - 0.5, 64, "64 combinaciones en la grilla", ha="right", va="bottom", fontsize=8, color=INK2)
    for i, val in enumerate(s.values):
        ax.text(i, val + 1, f"{val}/64", ha="center", va="bottom", fontsize=10, color=INK)
    ax.set_ylim(0, 72)
    ax.set_ylabel("Combinaciones sin fallo ni ping-pong")
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_title("Combinaciones A3 sin problemas por velocidad", loc="left", color=INK)
    fig.savefig(OUT / "combos_sin_problemas.png", dpi=DPI)
    plt.close(fig)
    return s


def interrupcion_fig(ev):
    ev = ev[ev.in_win]
    groups = [("HO exitoso", ev[ev.event == "ho"].gap_ms),
              ("RLF → restablecimiento", ev[(ev.event != "ho") & (ev.reconn_how == "reest")].gap_ms),
              ("RLF → caída y nueva conexión", ev[(ev.event != "ho") & (ev.reconn_how == "drop")].gap_ms)]
    fig, ax = plt.subplots(figsize=(7.5, 4), constrained_layout=True)
    for (name, x), c in zip(groups, CAT):
        x = np.sort(x.dropna().values)
        y = np.arange(1, len(x) + 1) / len(x)
        med, p90 = np.median(x), np.quantile(x, .9)
        ax.step(x, y, where="post", color=c, linewidth=2,
                label=f"{name}: n={len(x)}, mediana {med:.0f} ms, P90 {p90:.0f} ms")
        ax.plot([med], [0.5], "o", color=c, markersize=8, markeredgecolor=SURF, markeredgewidth=2)
    ax.legend(loc="lower right", frameon=False, fontsize=8, labelcolor=INK2)
    ax.set_xscale("log")
    ax.set_xlabel("Interrupción del servicio (mayor hueco de ping, ms, escala log)")
    ax.set_ylabel("Fracción de eventos ≤ x")
    ax.grid(True, which="major", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_title("Interrupción por evento de movilidad (barrido v1, eventos en ventana)", loc="left", color=INK)
    fig.savefig(OUT / "interrupcion.png", dpi=DPI)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--w", type=float, default=0.25)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(ROOT / "data/dataset.csv")
    z = zonas(d)
    z.to_csv(ROOT / "results/zonas_margen.csv", index=False, float_format="%.4f")

    def tipo(r):
        if r.fail and r.n_pp_5s:
            return f"T{fmt(r.fail_per_edge)}\nPP{fmt(r.pp5_per_edge)}"
        if r.fail:
            return f"T {fmt(r.fail_per_edge)}"
        if r.n_pp_5s:
            return f"PP {fmt(r.pp5_per_edge)}"
        return ""
    heat(z, lambda r: r.fail_per_edge - r.pp5_per_edge,
         "Tipo de falla por margen y TTT  (azul: ping-pong ≤5 s, rojo: HO tardío; gris: sin eventos)",
         "mapa_margen_ttt.png", "← PP por borde   |   fallos por borde →", tipo)
    for t in (1, 2, 5):
        pp, npp = f"pp{t}_per_edge", f"n_pp_{t}s"
        heat(z, lambda r: np.sign(r.fail_per_edge - r[pp]) * (r.fail_per_edge + a.w * r[pp]),
             f"Costo J = fallos/borde + w·PP/borde  (w = {a.w}, PP con T = {t} s; el color indica qué término domina)",
             "costo_margen_ttt.png" if t == 1 else f"costo_margen_ttt_pp{t}.png",
             "← domina PP   |   costo J   |   domina HO tardío →",
             lambda r: fmt(r.fail_per_edge + a.w * r[pp]) if (r.fail or r[npp]) else "")
    s = combos_fig(d)
    interrupcion_fig(pd.read_csv(ROOT / "data/dataset_events.csv"))
    print("combinaciones sin problemas:", s.to_dict())
    print(f"-> {OUT}/*.png, results/zonas_margen.csv")


if __name__ == "__main__":
    main()
