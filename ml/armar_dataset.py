"""Grupo 11 · Une las tres fuentes en un dataset de una fila por corrida.

Entradas (carpeta de datos, por defecto data/vm del repo):
    tanda1/carga_escenarios.csv        rampa con la VM cargada        (96 corridas)
    tanda2/corridas.csv                escalones, todas las corridas  (162)
    rampa_limpia/carga_escenarios.csv  rampa sin carga                (96)
Salida:
    corridas_todas.csv (por defecto data/corridas_todas.csv): una fila por corrida con
    la configuración A3, el periodo del RRC, el TTT efectivo y la etiqueta hubo_ho.

Uso:
    python3 ml/armar_dataset.py [CARPETA_DATOS] [SALIDA_CSV]
"""
import re
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
D = Path(sys.argv[1] if len(sys.argv) > 1 else REPO / "data" / "vm")              # carpeta de la VM
SALIDA = Path(sys.argv[2] if len(sys.argv) > 2 else REPO / "data" / "corridas_todas.csv")

def config(nombre):
    """a3-6_hys-4_ttt-480_medio_esc -> (3.0 dB, 2.0 dB, 480 ms, 'medio')"""
    m = re.match(r"a3-(\d+)_hys-(\d+)_ttt-(\d+)_(\w+?)(?:_esc)?$", nombre)
    return int(m[1]) / 2, int(m[2]) / 2, int(m[3]), m[4]   # pasos de 0,5 dB

t1 = pd.read_csv(f"{D}/tanda1/carga_escenarios.csv").assign(fuente="tanda1_cargada", perfil="rampa")
t2 = pd.read_csv(f"{D}/tanda2/corridas.csv").assign(fuente="tanda2", perfil="escalones")
rl = pd.read_csv(f"{D}/rampa_limpia/carga_escenarios.csv").assign(fuente="rampa_limpia", perfil="rampa")

df = pd.concat([t1, t2, rl])[["fuente", "perfil", "escenario", "periodo_rrc_ms", "handovers"]]
df[["a3_db", "hys_db", "ttt_ms", "velocidad"]] = df.escenario.apply(lambda n: pd.Series(config(n)))

# --- feature engineering ---
# El A3 de srsUE se dispara cuando la vecina supera a la servidora por a3 + hys durante
# el TTT; srsUE cuenta el TTT en evaluaciones del RRC, así que se estira con la carga.
df["umbral_db"] = df.a3_db + df.hys_db                       # lo que la vecina debe superar
df["ttt_ef_s"] = df.ttt_ms * df.periodo_rrc_ms / 1000        # hallazgo 1: srsUE cuenta evaluaciones
df["limpia"] = df.periodo_rrc_ms <= 5                        # control de carga
df["hubo_ho"] = (df.handovers > 0).astype(int)

df.to_csv(SALIDA, index=False)
print(f"{len(df)} corridas · {df.limpia.sum()} limpias")
print(df.groupby("fuente").size().to_string())
