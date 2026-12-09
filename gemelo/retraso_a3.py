#!/usr/bin/env python3
"""Retraso entre el escalón de ganancia (A→B) y la primera evaluación con enter_condition=1, y
ventana real con la condición cumplida en cada meseta.   python3 retraso_a3.py RUN_DIR [...]"""
import csv, gzip, re, sys
from datetime import datetime, timezone
import numpy as np
RE_A3 = re.compile(r"^(\S+) .*eventId=eventA3, pci=(\d+),.*enter_condition=(\d)")
def ts(s): return datetime.fromisoformat(s).replace(tzinfo=None).timestamp()
for run in sys.argv[1:]:
    esc = f"{run}/escenario"
    g = [(r[0], r[1], r[2], r[3]) for r in csv.reader(open(f"{esc}/ganancias_vivo.csv")) if r and r[1] == "ganancia"]
    tg = np.array([ts(x[0]) for x in g]); g0 = np.array([float(x[2]) for x in g]); g1 = np.array([float(x[3]) for x in g])
    # inicio de cada subida a B (g1 llega a 1.0) y bajada (g1 deja 1.0)
    enB = tg[(g1 >= 0.999) & (np.r_[0, g1[:-1]] < 0.999)]
    saleB = tg[(g1 < 0.999) & (np.r_[0, g1[:-1]] >= 0.999)]
    ev = []
    with gzip.open(f"{esc}/ue.log.gz", "rt", errors="replace") as f:
        for l in f:
            if "eventA3, pci" in l:
                m = RE_A3.match(l)
                if m: ev.append((ts(m[1]), int(m[3])))
    ev = np.array(ev)
    out = []
    for a in enB:
        b = saleB[saleB > a][0] if (saleB > a).any() else a + 12
        sel = ev[(ev[:, 0] >= a - 1.0) & (ev[:, 0] <= b + 2.0)]
        on = sel[sel[:, 1] == 1]
        if len(on) == 0:
            out.append((round(b - a, 1), None, None)); continue
        out.append((round(b - a, 1), round(on[0, 0] - (a - 1.0), 2), round(on[-1, 0] - on[0, 0], 2)))
    print(run, "(meseta_s, retraso_desde_inicio_rampa_s, ventana_cond_s):", out[:4])
