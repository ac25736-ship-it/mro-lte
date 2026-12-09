#!/usr/bin/env python3
"""Lee un ue.log(.gz) de srsUE y mide lo que el gemelo necesita.

    python3 analizar_log.py RUTA/ue.log.gz [más rutas…]

Por corrida: intervalo entre evaluaciones del RRC (p50, media, p90, p99), evaluaciones A3,
racha más larga con enter_condition=1 (en evaluaciones y en segundos) e informes enviados.
"""
import gzip
import re
import sys
from datetime import datetime

import numpy as np

TS = r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+)"
RE_CALC = re.compile(TS + r".*MEAS:\s+Calculating trigger for MeasId=")
RE_A3 = re.compile(TS + r".*eventId=eventA3, pci=(\d+),.*enter_condition=(\d)")
RE_TX = re.compile(TS + r".*Tx measurementReport")


def t(s):
    return datetime.fromisoformat(s).timestamp()


def analizar(ruta):
    abrir = gzip.open if ruta.endswith(".gz") else open
    calc, a3, tx = [], [], []
    with abrir(ruta, "rt", errors="replace") as f:
        for linea in f:
            if "MEAS" not in linea and "measurementReport" not in linea:
                continue
            m = RE_CALC.match(linea)
            if m:
                calc.append(t(m[1])); continue
            m = RE_A3.match(linea)
            if m:
                a3.append((t(m[1]), int(m[3]))); continue
            m = RE_TX.match(linea)
            if m:
                tx.append(t(m[1]))
    iv = np.diff(calc) * 1000 if len(calc) > 1 else np.array([np.nan])
    iv = iv[iv < 5000]                 # fuera los huecos del HO/reconexión
    racha = mejor = 0
    t_ini = t_mejor = 0.0
    dur_mejor = 0.0
    for ti, e in a3:
        if e:
            if racha == 0:
                t_ini = ti
            racha += 1
            if racha > mejor:
                mejor, dur_mejor = racha, ti - t_ini
        else:
            racha = 0
    return dict(evaluaciones=len(calc), p50=np.median(iv), media=iv.mean(), p90=np.percentile(iv, 90),
                p99=np.percentile(iv, 99), sigma_ln_p90=np.log(np.percentile(iv, 90) / np.median(iv)) / 1.2816,
                a3_eval=len(a3), a3_cumplida=sum(e for _, e in a3), racha_max_eval=mejor,
                racha_max_s=round(dur_mejor, 2), informes=len(tx))


if __name__ == "__main__":
    for r in sys.argv[1:]:
        d = analizar(r)
        print(r.split("/runs/")[-1][:15], {k: (round(v, 2) if isinstance(v, float) else v) for k, v in d.items()})
