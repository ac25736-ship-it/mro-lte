"""Grupo 11 · Une las tres fuentes en un dataset de una fila por corrida."""
import re
import pandas as pd

D = "datos_g11"  # carpeta del zip que sale de la VM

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
df["umbral_db"] = df.a3_db + df.hys_db                       # lo que la vecina debe superar
df["ttt_ef_s"] = df.ttt_ms * df.periodo_rrc_ms / 1000        # hallazgo 1: srsUE cuenta evaluaciones
df["limpia"] = df.periodo_rrc_ms <= 5                        # control de carga
df["hubo_ho"] = (df.handovers > 0).astype(int)

df.to_csv("corridas_todas.csv", index=False)
print(f"{len(df)} corridas · {df.limpia.sum()} limpias")
print(df.groupby("fuente").size().to_string())
