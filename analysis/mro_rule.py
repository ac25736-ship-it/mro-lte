#!/usr/bin/env python3
"""Fase 6 — RULE: MRO clásica por umbrales, ejecutada offline sobre el barrido v1 (docs/plan_validacion.md §2.1).

En cada iteración "mide" la configuración vigente en results/kpi_por_combinacion.csv:
  L = n_late/edges (+ prematuros y a celda equivocada), P = n_pp_1s/edges (T_pp = 1 s)
  1. L > UMBRAL_HOF -> bajar el margen 1 dB (si m = 0, bajar el TTT; si tampoco se puede, parar)
  2. si no, P > UMBRAL_PP -> subir el margen 1 dB (si m = 9, subir el TTT; si tampoco se puede, parar)
  3. si no, convergió.
Parada también por oscilación (estado ya visitado) o a las MAX_ITER iteraciones. Si no convergió, la salida es el
estado visitado con menor J = L + W·P (empate: menos pasos desde el inicio; después, mayor TTT).
45 km/h: interpolación lineal entre 30 y 60 km/h (vinculante); 30 y 60 km/h solos como referencia.

Salidas: results/mro_rule_trayectorias.csv, results/figs/mro_rule_trayectorias.png
Uso: mro_rule.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
UMBRAL_HOF, UMBRAL_PP, W, MAX_ITER = 0.10, 0.40, 0.25, 20
TTTS = [128, 256, 480, 640]
# margen m (dB) -> (offset, hys) de la grilla: offset más cercano a 3 dB; empate -> menor histéresis
PAIR = {0: (0, 0), 1: (0, 1), 2: (2, 0), 3: (2, 1), 4: (4, 0), 5: (4, 1), 6: (4, 2), 7: (4, 3), 8: (6, 2), 9: (6, 3)}
STARTS = {"RULE-def": (2, 1, 480), "RULE-mal": (6, 0, 480)}
# variante -> (velocidad para el informe, velocidades medidas promediadas, vinculante)
VARIANTS = {"3": (3, [3], True), "30": (30, [30], True), "60": (60, [60], True),
            "45-interp": (45, [30, 60], True), "45-solo30": (45, [30], False), "45-solo60": (45, [60], False)}


def rates(kpi, speeds):
    """Tabla (offset, hys, ttt) -> (L, P); con varias velocidades, promedio de las tasas (interpolación lineal)."""
    k = kpi[kpi.speed_kmh.isin(speeds)].assign(
        L=lambda d: (d.n_late + d.n_early + d.n_wrong) / d.edges, P=lambda d: d.n_pp_1s / d.edges)
    t = k.groupby(["offset_db", "hys_db", "ttt_ms"])[["L", "P"]].mean()
    assert all(k.groupby(["offset_db", "hys_db", "ttt_ms"]).size() == len(speeds)), "faltan combinaciones"
    return {key: (r.L, r.P) for key, r in t.iterrows()}


def run(table, start):
    o, h, t = start
    m = o + h
    visited, rows = [], []
    for it in range(MAX_ITER):
        L, P = table[(o, h, t)]
        state = (o, h, t)
        visited.append((state, L, P, it))
        if L > UMBRAL_HOF:
            action = "bajar margen" if m > 0 else ("bajar TTT" if t > TTTS[0] else "extremo")
        elif P > UMBRAL_PP:
            action = "subir margen" if m < 9 else ("subir TTT" if t < TTTS[-1] else "extremo")
        else:
            action = "convergió"
        rows.append(dict(iter=it, offset_db=o, hys_db=h, ttt_ms=t, margen_db=m, L=L, P=P, J=L + W * P, accion=action))
        if action in ("convergió", "extremo"):
            break
        if action == "bajar margen":
            m -= 1
        elif action == "subir margen":
            m += 1
        elif action == "bajar TTT":
            t = TTTS[TTTS.index(t) - 1]
        else:
            t = TTTS[TTTS.index(t) + 1]
        o, h = PAIR[m]
        if (o, h, t) in [v[0] for v in visited]:
            rows[-1]["accion"] += " -> oscilación"
            break
    else:
        rows[-1]["accion"] += " (máx. iteraciones)"
    if rows[-1]["accion"] == "convergió":
        final, stop = visited[-1][0], "convergencia"
    else:
        best = min(visited, key=lambda v: (v[1] + W * v[2], v[3], -v[0][2]))
        final, stop = best[0], rows[-1]["accion"]
    return rows, final, stop


def fig(df, path):
    starts, variants = list(STARTS), list(VARIANTS)
    fig, axes = plt.subplots(len(starts), 1, figsize=(10, 6.2), sharex=True, constrained_layout=True)
    surf, ink, ink2, grid = "#fcfcfb", "#0b0b0b", "#52514e", "#e1e0d9"
    fig.patch.set_facecolor(surf)
    for ax, st in zip(axes, starts):
        ax.set_facecolor(surf)
        for i, var in enumerate(variants):
            g = df[(df.inicio == st) & (df.variante == var)]
            y = len(variants) - 1 - i
            for _, r in g.iterrows():
                c = "#e34948" if r.L > UMBRAL_HOF else ("#2a78d6" if r.P > UMBRAL_PP else "#1baf7a")
                ax.plot(r.iter, y, "o", color=c, markersize=13, markeredgecolor=surf, markeredgewidth=2)
                ax.annotate(f"{int(r.offset_db)}/{int(r.hys_db)}/{int(r.ttt_ms)}", (r.iter, y), xytext=(0, 10),
                            textcoords="offset points", ha="center", fontsize=7.5, color=ink2)
            if len(g) > 1:
                ax.plot(g.iter, [y] * len(g), color=grid, linewidth=2, zorder=0)
            fin = g.iloc[0]
            ax.annotate(f"salida {fin.final}", (g.iter.max(), y), xytext=(14, 0), textcoords="offset points",
                        va="center", fontsize=8, color=ink)
        ax.set_yticks(range(len(variants)), [f"{v}{'' if VARIANTS[v][2] else ' (ref.)'}" for v in variants][::-1])
        ax.set_title(f"{st}: inicio {'/'.join(map(str, STARTS[st]))}", loc="left", color=ink, fontsize=11)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        ax.tick_params(colors="#898781")
        ax.set_ylim(-0.6, len(variants) - 0.2)
    axes[-1].set_xlabel("Iteración", color=ink2)
    axes[-1].set_xlim(-0.5, max(3, df.iter.max()) + 1.8)
    axes[-1].set_xticks(range(int(df.iter.max()) + 1))
    for lab, c in (("HO tardío > umbral (baja el margen)", "#e34948"), ("PP 1 s > umbral (sube el margen)", "#2a78d6"),
                   ("sin umbral superado", "#1baf7a")):
        axes[0].plot([], [], "o", color=c, markersize=9, label=lab)
    axes[0].legend(loc="upper right", fontsize=8, frameon=False, labelcolor=ink2)
    fig.suptitle(f"MRO por umbrales offline (umbral_hof = {UMBRAL_HOF}, umbral_pp = {UMBRAL_PP} por borde; "
                 "etiquetas: offset/hys/TTT)", x=0.01, ha="left", fontsize=11, color=ink)
    fig.savefig(path, dpi=200, facecolor=surf)
    plt.close(fig)


def main():
    kpi = pd.read_csv(ROOT / "results/kpi_por_combinacion.csv")
    out = []
    for st, start in STARTS.items():
        for var, (v, speeds, binding) in VARIANTS.items():
            rows, final, stop = run(rates(kpi, speeds), start)
            for r in rows:
                out.append(dict(inicio=st, variante=var, speed_kmh=v, vinculante=binding, **r,
                                final="/".join(map(str, final)), parada=stop))
            print(f"{st:9s} {var:10s} {' -> '.join(f'{r['offset_db']}/{r['hys_db']}/{r['ttt_ms']}' for r in rows)}"
                  f"  => {'/'.join(map(str, final))} ({stop})")
    df = pd.DataFrame(out)
    df.to_csv(ROOT / "results/mro_rule_trayectorias.csv", index=False, float_format="%.4f")
    (ROOT / "results/figs").mkdir(parents=True, exist_ok=True)
    fig(df, ROOT / "results/figs/mro_rule_trayectorias.png")
    print("-> results/mro_rule_trayectorias.csv, results/figs/mro_rule_trayectorias.png")


if __name__ == "__main__":
    main()
