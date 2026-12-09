#!/usr/bin/env python3
"""Periodo real de las muestras de capa física que llegan al RRC (servidora y vecina), por corrida.

    python3 medir_muestras.py   → resultados/muestras_cgroup.csv

Lee "MEAS:  New measurement serving|neighbour cell" en ue.log(.gz) durante el movimiento (ganancias_vivo.csv).
"""
import gzip
import re
from datetime import datetime
import os
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
# Carpeta con fase4/ y fase4b/ (sus runs/ con los ue.log.gz NO están en el repo: solo en la máquina del banco).
G11 = Path(os.environ.get("G11_FASES") or REPO / "controlador" / "validacion_banco")
RE_M = re.compile(r"^(\S+) \[RRC\s*\] \[I\] MEAS:  New measurement (serving|neighbour) cell: earfcn=\d+, pci=(\d+)")
RE_C = re.compile(r"^(\S+) .*MEAS:\s+Calculating trigger for MeasId=")


def ts(s):
    return datetime.fromisoformat(s).timestamp()


filas = []
for base in (G11 / "fase4/runs", G11 / "fase4b/runs"):
    for d in sorted(base.glob("*/[0-9][0-9][0-9]_*")):
        f = d / "ganancias_vivo.csv"
        if not f.exists():
            continue
        viv = [l.split(",") for l in f.read_text().splitlines()[1:]]
        tm = next(ts(p[0]) for p in viv if p[1] == "movimiento")
        tf = next(ts(p[0]) for p in viv if p[1] == "cierre")
        log = d / "ue.log"
        abrir = open if log.exists() else gzip.open
        log = log if log.exists() else d / "ue.log.gz"
        serv, vec, calc = [], [], []
        with abrir(log, "rt", errors="replace") as fh:
            for l in fh:
                m = RE_M.match(l)
                if m:
                    x = ts(m.group(1))
                    if tm <= x <= tf:
                        (serv if m.group(2) == "serving" else vec).append(x)
                    continue
                m = RE_C.match(l)
                if m:
                    x = ts(m.group(1))
                    if tm <= x <= tf:
                        calc.append(x)
        iv = np.diff(sorted(set(calc))) * 1000
        iv = iv[iv > 0]
        p = lambda v, q: float(np.percentile(np.diff(v), q)) if len(v) > 2 else np.nan  # noqa: E731
        filas.append(dict(ruta=str(d.relative_to(G11)), carga=d.parent.name.split("_")[0],
                          rrc_p50_ms=float(np.median(iv)), dur_s=tf - tm,
                          n_serv=len(serv), serv_p50_s=p(serv, 50), serv_p90_s=p(serv, 90),
                          n_vec=len(vec), vec_p50_s=p(vec, 50), vec_p90_s=p(vec, 90)))
df = pd.DataFrame(filas)
df.to_csv(Path(__file__).resolve().parent / "resultados/muestras_cgroup.csv", index=False)
print(df.groupby("carga")[["rrc_p50_ms", "n_serv", "serv_p50_s", "serv_p90_s", "n_vec", "vec_p50_s", "vec_p90_s"]]
      .median().round(2).to_string())
print("\nmodelo actual vecina = 0,2 + 170 × p50:", {c: round(0.2 + 0.17 * g.rrc_p50_ms.median(), 2)
                                                   for c, g in df.groupby("carga")})
