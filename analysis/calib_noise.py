#!/usr/bin/env python3
"""Ajusta la constante C del ruido DL: SNR_srsUE = g_s - n + C (en la zona lineal del estimador).

La SNR es la del estimador de canal de srsUE (`avg_snr_db`, sobre CRS), que es la que decide in-sync/out-of-sync
(phy_common.cc:805). Solo se registra con --log.phy_level=debug: "SNR=x dB, RSRP=y dBm sync=in-sync ...".

Uso: .venv/bin/python analysis/calib_noise.py RUN [RUN ...]  -> C (zona lineal), umbral Qout en unidades de srsUE,
     configs/noise_calib.json
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

pat = re.compile(r"^(\S+) \[PHY\d*\s*\] \[[DW]\] .*SNR=([-\d.]+) dB,? RSRP=([-\d.]+) dBm,? sync=(in|out-of)")
runs = [Path(x) for x in (sys.argv[1:] or ["runs/calib_noise"])]
QOUT_TRUE_DB = -8.0
ts, snr = [], []
steps = []
for run in runs:
    with open(run / "ue.log", errors="replace") as f:
        for line in f:
            if "sync=" not in line:
                continue
            m = pat.match(line)
            if m:
                ts.append(datetime.fromisoformat(m[1]).replace(tzinfo=timezone.utc).timestamp())
                snr.append(float(m[2]))
    steps.append(pd.read_csv(run / "steps.csv"))
ts, snr = np.array(ts), np.array(snr)
steps = pd.concat(steps)
rows = []
for _, s in steps.iterrows():
    sel = (ts >= s.t_start + 1.0) & (ts <= s.t_end - 0.2)
    if sel.sum() > 500:  # descarta escalones con pérdida de sincronización
        rows.append({"noise_db": s.noise_db, "gain_db": s.gain_db, "snr_ue": float(np.median(snr[sel])),
                     "snr_p10": float(np.percentile(snr[sel], 10)), "snr_p90": float(np.percentile(snr[sel], 90)),
                     "n": int(sel.sum())})
d = pd.DataFrame(rows).sort_values("noise_db")
d["c_est"] = d.snr_ue - (d.gain_db - d.noise_db)
# C: zona donde el estimador es lineal (pendiente 1); a SNR baja el estimador de srsUE se satura en ~+1 dB
lin = d[(d.snr_ue > 15) & (d.snr_ue < 60)]
C = float(np.median(lin.c_est))
slope = float(np.polyfit(lin.gain_db - lin.noise_db, lin.snr_ue, 1)[0])
d["snr_true"] = d.gain_db - d.noise_db + C
print(d.round(2).to_string(index=False))
# umbral en unidades de srsUE equivalente a Qout verdadero (interpolación en la curva verdadera -> reportada)
low = d.sort_values("snr_true")
q_rep = float(np.interp(QOUT_TRUE_DB, low.snr_true, low.snr_ue))
q_def = float(np.interp(3.0, low.snr_ue, low.snr_true))
print(f"\nC = {C:.2f} dB (zona lineal 15..60 dB: {len(lin)} escalones, pendiente {slope:.3f}, dispersión {lin.c_est.std():.2f} dB)")
print(f"Qout verdadero {QOUT_TRUE_DB} dB  ->  umbral srsUE phy.in_sync_snr_db_th = {q_rep:.2f} dB (reportado)")
print(f"(el umbral por defecto de srsUE, 3 dB reportado, equivale a ≈ {q_def:.1f} dB verdadero)")
Path("configs/noise_calib.json").write_text(json.dumps(
    {"calib_db": round(C, 2), "slope": round(slope, 3), "points_linear": int(len(lin)),
     "qout_true_db": QOUT_TRUE_DB, "qout_reported_db": round(q_rep, 2), "default_3db_true_db": round(q_def, 2),
     "curve": low[["snr_true", "snr_ue", "snr_p10", "snr_p90"]].round(2).values.tolist(),
     "sources": [str(r) for r in runs], "estimator": "srsUE chest avg_snr_db (in/out-of-sync, phy_common.cc:805)"},
    indent=2))
print("-> configs/noise_calib.json")
