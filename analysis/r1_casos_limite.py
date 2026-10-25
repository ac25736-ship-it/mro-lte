#!/usr/bin/env python3
"""Casos límite de la regla de decisión de R1 (docs/plan_validacion.md §10) con datos SINTÉTICOS.

No lee corridas ni datos de validación: arma vectores D = J(A) − J(B) a mano y los pasa por validacion.compare(),
la misma función que usa analysis/replicacion.py (congelado). Sirve solo para fijar, antes de correr la replicación,
cómo se interpretan los casos que §10 no especifica (ver docs/propuesta_decision_R1.md).

Uso: r1_casos_limite.py
"""
import sys
import warnings
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validacion as va  # noqa: E402

CASOS = [
    ("todo 0 (10 semillas)", [0] * 10),
    ("1 fallo de más a 3 km/h (1 borde)", [1] + [0] * 9),
    ("1 PP de más a 3 km/h (w = 0,25)", [0.25] + [0] * 9),
    ("1 fallo de más en 3 bordes", [1 / 3] + [0] * 9),
    ("1 fallo de más y 1 de menos (3 bordes)", [1 / 3, -1 / 3] + [0] * 8),
    ("3 PP de más en 3 bordes (w = 0,25)", [1 / 12] * 3 + [0] * 7),
    ("1 PP de más en 3 bordes (w = 0,5)", [1 / 6] + [0] * 9),
    ("n = 1 (9 semillas excluidas)", [0.5]),
    ("n = 2, D = 0", [0.0, 0.0]),
    ("n = 2, una positiva", [0.3, 0.0]),
    ("n = 0 (velocidad sin corridas)", []),
    ("D constante = δ", [0.1] * 10),
    ("D media = δ", [0.05, 0.15] * 5),
]


def caso(d):
    seeds = list(range(len(d)))
    cfg = {"A": {3: ((1.0, 0.0, 1), seeds)}, "B": {3: ((0.0, 0.0, 1), seeds)}}
    keys = [(3, 1.0, 0.0, 1, s) for s in seeds] + [(3, 0.0, 0.0, 1, s) for s in seeds]
    J = pd.Series(list(d) + [0.0] * len(d), index=keys)
    return va.compare(J, cfg, "A", "B", [3], "R1")


def main():
    warnings.simplefilter("ignore")
    print(f"{'caso':42s} {'n':>2s} {'D_media':>8s} {'boot_hi':>8s} {'t_hi':>8s} {'lím. sup.':>9s}  no_inferior")
    for nombre, d in CASOS:
        try:
            c = caso(d)
            print(f"{nombre:42s} {len(d):2d} {c['D_media']:8.3f} {c['boot_hi']:8.4f} {c['t_hi']:8.4f} "
                  f"{c['lim_sup_conservador']:9.4f}  {c['no_inferior']}")
        except Exception as ex:  # noqa: BLE001  (el caso n = 0 se documenta, no se arregla en el código congelado)
            print(f"{nombre:42s} {len(d):2d} ERROR {type(ex).__name__}: {ex}")


if __name__ == "__main__":
    main()
