#!/usr/bin/env python3
"""Fase 4 — Presupuesto de tiempo del barrido (la emulación corre en tiempo real).

Para cada plan imprime la duración por corrida y el total. La duración de una corrida se calcula con
trajectory.build(), así que incluye la ventana, el tránsito y la cola reales, más el overhead fijo
(arranque de eNB, attach, apagado limpio).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from trajectory import TrajParams, build  # noqa: E402

N_COMBOS = 64
OVERHEAD_S = 30.0  # eNB ~4 s + attach ~13 s + estabilización 2 s + apagado limpio ~8 s + margen


def run_s(speed, crossings, window=None, transit=60.0):
    _, meta = build(TrajParams(speed_kmh=speed, seed=0, crossings=crossings, window_m=window, transit_kmh=transit))
    return meta["duration_s"] + OVERHEAD_S


def plan(name, cfg):
    """cfg: {speed: (crossings, seeds, window)}"""
    tot = 0
    print(f"\n== {name}")
    print(f"{'v km/h':>7} {'ventana':>8} {'bordes':>7} {'semillas':>9} {'s/corrida':>10} {'corridas':>9} {'horas':>6} {'bordes/combo':>13}")
    for v, (k, seeds, win) in cfg.items():
        s = run_s(v, k, win)
        n = N_COMBOS * seeds
        h = n * s / 3600
        tot += h
        _, meta = build(TrajParams(speed_kmh=v, seed=0, crossings=k, window_m=win))
        print(f"{v:>7} {'±%dm' % meta['window_m']:>8} {k:>7} {seeds:>9} {s:>10.0f} {n:>9} {h:>6.2f} {k * seeds:>13}")
    print(f"{'TOTAL':>7} {'':>8} {'':>7} {'':>9} {'':>10} {'':>9} {tot:>6.2f}")
    return tot


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    full = {v: TrajParams(speed_kmh=v, seed=0, crossings=1, window_m=500, transit_kmh=v) for v in (3, 30, 60)}
    print("Referencia sin optimizar (1 km por borde, sin tránsito rápido, 1 semilla, 2 bordes):")
    for v, p in full.items():
        p.crossings = 2
        _, m = build(p)
        print(f"  {v} km/h: {m['duration_s'] + OVERHEAD_S:.0f} s/corrida -> {N_COMBOS * (m['duration_s'] + OVERHEAD_S) / 3600:.1f} h")
    plan("A: 1 noche (~10 h) — 2 bordes por corrida, 1 semilla común por velocidad",
         {3: (2, 1, 50), 30: (2, 1, 150), 60: (2, 1, 500)})
    plan("B: 1 noche larga — 3 bordes (intra + 2 S1), 1 semilla",
         {3: (3, 1, 50), 30: (3, 1, 150), 60: (3, 1, 500)})
    plan("C: 2 noches (~25 h) — 3 bordes, 2 semillas en 30/60 km/h, 1 en peatón",
         {3: (3, 1, 50), 30: (3, 2, 150), 60: (3, 2, 500)})


if __name__ == "__main__":
    main()
