#!/usr/bin/env python3
"""Latencia de las medidas de capa física con carga: ¿de cuándo es la señal que informa el UE?

    python3 medir_retraso.py   → resultados/retraso_medidas.csv

Para cada corrida (fase 4 y 4 B) toma las medidas que llegan al RRC antes del primer HO:
  vecina    "New measurement neighbour cell ... pci=2, rsrp=X"   (celda 2, ganancia g1)
  servidora "New measurement serving cell ... pci=1, rsrp=X"     (celda 1, ganancia g0)
y busca el retraso L (0–15 s, paso 0,05 s) que mejor explica X ≈ R0 + COMP·20·log10(g(t − L)), con R0 ajustado por
mínimos cuadrados. Se usan solo corridas con variación de ganancia suficiente.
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
COMP = 0.907
RE_M = re.compile(r"^(\S+) \[RRC\s*\] \[I\] MEAS:  New measurement (serving|neighbour) cell: earfcn=\d+, "
                  r"pci=(\d+), rsrp=([-\d.]+)")
RE_HO = re.compile(r"^(\S+) .*Received HO command")
LAGS = np.arange(0, 15.0001, 0.05)


def ts(s):
    return datetime.fromisoformat(s).timestamp()


def ajustar(t, x, tg, g):
    """retraso que minimiza el error (g en escalones: valor vigente en t − L)."""
    mejor = (np.inf, np.nan, np.nan)
    gdb = COMP * 20 * np.log10(g)
    if np.ptp(gdb) < 1.0 or len(t) < 4:
        return np.nan, np.nan, len(t)
    for L in LAGS:
        i = np.clip(np.searchsorted(tg, t - L, side="right") - 1, 0, None)
        pred = gdb[i]
        r0 = np.mean(x - pred)
        e = np.sqrt(np.mean((x - pred - r0) ** 2))
        if e < mejor[0] - 1e-9:
            mejor = (e, L, r0)
    return mejor[1], mejor[0], len(t)


filas = []
for base in (G11 / "fase4/runs", G11 / "fase4b/runs"):
    for d in sorted(base.glob("*/[0-9][0-9][0-9]_*")):
        f = d / "ganancias_vivo.csv"
        if not f.exists():
            continue
        viv = [l.split(",") for l in f.read_text().splitlines()[1:]]
        tm = next(ts(p[0]) for p in viv if p[1] == "calentamiento")
        tf = next(ts(p[0]) for p in viv if p[1] == "cierre")
        gan = [(ts(p[0]), float(p[2]), float(p[3])) for p in viv if p[1] == "ganancia"]
        tg = np.array([a for a, _, _ in gan])
        log = d / "ue.log" if (d / "ue.log").exists() else d / "ue.log.gz"
        abrir = open if log.suffix == ".log" else gzip.open
        vec, serv, t_ho = [], [], tf
        with abrir(log, "rt", errors="replace") as fh:
            for l in fh:
                if "Received HO command" in l:
                    m = RE_HO.match(l)
                    if m:
                        t_ho = min(t_ho, ts(m.group(1)))
                    continue
                if "New measurement" not in l:
                    continue
                m = RE_M.match(l)
                if not m:
                    continue
                x = ts(m.group(1))
                if not (tm <= x <= tf):
                    continue
                pci, rsrp = int(m.group(3)), float(m.group(4))
                if m.group(2) == "neighbour" and pci == 2:
                    vec.append((x, rsrp))
                elif m.group(2) == "serving" and pci == 1:
                    serv.append((x, rsrp))
        vec = np.array([v for v in vec if v[0] < t_ho]).reshape(-1, 2)
        serv = np.array([v for v in serv if v[0] < t_ho]).reshape(-1, 2)
        Lv, ev, nv = ajustar(vec[:, 0], vec[:, 1], tg, np.array([b for _, _, b in gan]))
        Ls, es, ns = ajustar(serv[:, 0], serv[:, 1], tg, np.array([a for _, a, _ in gan]))
        filas.append(dict(ruta=str(d.relative_to(G11)), carga=d.parent.name.split("_")[0],
                          perfil=d.parent.name.split("_")[1] if "fase4b" in str(base) else "traza",
                          lag_vecina_s=Lv, err_vecina_db=ev, n_vecina=nv,
                          lag_serv_s=Ls, err_serv_db=es, n_serv=ns))
df = pd.DataFrame(filas)
df.to_csv(Path(__file__).resolve().parent / "resultados/retraso_medidas.csv", index=False)
ok = df[(df.err_vecina_db < 0.6)]
print(f"{len(df)} corridas; con ajuste bueno de la vecina (error < 0,6 dB): {len(ok)}")
print(df.groupby("carga")[["lag_vecina_s", "err_vecina_db", "n_vecina", "lag_serv_s", "err_serv_db"]]
      .median().round(2).to_string())
print(ok.groupby(["carga", "perfil"]).lag_vecina_s.describe()[["count", "25%", "50%", "75%"]].round(2).to_string())
