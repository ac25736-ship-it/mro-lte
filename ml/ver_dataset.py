"""Grupo 11 · Muestra 8 filas al azar (fijo) de corridas_todas.csv y su tamaño.

Uso: python3 ml/ver_dataset.py [corridas_todas.csv]     (por defecto data/corridas_todas.csv)
"""
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
df = pd.read_csv(sys.argv[1] if len(sys.argv) > 1 else REPO / "data" / "corridas_todas.csv")
cols = ["fuente", "escenario", "umbral_db", "ttt_ms", "periodo_rrc_ms", "ttt_ef_s", "handovers", "hubo_ho"]
print(df.sample(8, random_state=3)[cols].round(2).to_string(index=False))
print(f"\n[{len(df)} rows x {df.shape[1]} columns]")
