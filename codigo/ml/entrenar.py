#!/usr/bin/env python3
"""Grupo 11 · Demo en vivo · Entrena el Random Forest del predictor de handover.

Reproduce armar_dataset.py y la sección 15 del documento técnico:
  - una fila por corrida (tanda 1 cargada, tanda 2 con todas sus corridas, rampa limpia)
  - solo corridas con umbral efectivo < 5,46 dB (donde el margen medido alcanza)
  - features: umbral_db, log2_ttt, vel, escalones, periodo_rrc_ms ; etiqueta hubo_ho
  - Random Forest 500 árboles, min_samples_leaf=3, random_state=0
  - cross-validation RepeatedStratifiedKFold 5 × 10

    python3 entrenar.py [CARPETA_DATOS]     (por defecto ~/g11/vm_datos/g11)

Escribe modelo_rf.joblib y modelo_meta.json junto a este script.
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import RepeatedStratifiedKFold, cross_validate

AQUI = Path(__file__).resolve().parent
D = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "g11" / "vm_datos" / "g11").expanduser()
FEATURES = ["umbral_db", "log2_ttt", "vel", "escalones", "periodo_rrc_ms"]
MARGEN_MEDIDO_DB = 5.46
ESPERADO = {"accuracy": 0.890, "auc": 0.968}      # §15.7 del documento


def config(nombre):
    """a3-6_hys-4_ttt-480_medio_esc -> (3.0 dB, 2.0 dB, 480 ms, 'medio')  — igual que armar_dataset.py"""
    m = re.match(r"a3-(\d+)_hys-(\d+)_ttt-(\d+)_(\w+?)(?:_esc)?$", nombre)
    return int(m[1]) / 2, int(m[2]) / 2, int(m[3]), m[4]


# --- armar_dataset.py ---
t1 = pd.read_csv(D / "tanda1/carga_escenarios.csv").assign(fuente="tanda1_cargada", perfil="rampa")
t2 = pd.read_csv(D / "tanda2/corridas.csv").assign(fuente="tanda2", perfil="escalones")
rl = pd.read_csv(D / "rampa_limpia/carga_escenarios.csv").assign(fuente="rampa_limpia", perfil="rampa")
df = pd.concat([t1, t2, rl])[["fuente", "perfil", "escenario", "periodo_rrc_ms", "handovers"]]
df[["a3_db", "hys_db", "ttt_ms", "velocidad"]] = df.escenario.apply(lambda n: pd.Series(config(n)))
df["umbral_db"] = df.a3_db + df.hys_db
df["ttt_ef_s"] = df.ttt_ms * df.periodo_rrc_ms / 1000
df["limpia"] = df.periodo_rrc_ms <= 5
df["hubo_ho"] = (df.handovers > 0).astype(int)
print(f"{len(df)} corridas · {df.limpia.sum()} limpias")

# --- entrenar_modelos.py (solo el Random Forest con carga) ---
df = df[df.umbral_db < MARGEN_MEDIDO_DB].copy()
df["log2_ttt"] = np.log2(df.ttt_ms)
df["vel"] = df.velocidad.map({"lento": 0, "medio": 1, "rapido": 2})
df["escalones"] = (df.perfil == "escalones").astype(int)
X, y = df[FEATURES], df.hubo_ho
base = max(y.mean(), 1 - y.mean())
print(f"{len(df)} corridas para el modelo · {y.mean():.1%} con handover · baseline {base:.1%}")


def nuevo():
    return RandomForestClassifier(n_estimators=500, min_samples_leaf=3, random_state=0, n_jobs=4)


cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=10, random_state=0)
r = cross_validate(nuevo(), X, y, cv=cv, scoring=["accuracy", "roc_auc"])
acc, auc = r["test_accuracy"].mean(), r["test_roc_auc"].mean()
print(f"Random Forest (500) · CV 5×10 · accuracy {acc:.1%} ± {r['test_accuracy'].std():.1%} · "
      f"AUC {auc:.3f} ± {r['test_roc_auc'].std():.3f}")

ok = abs(acc - ESPERADO["accuracy"]) <= 0.01 and abs(auc - ESPERADO["auc"]) <= 0.01
if not ok:
    sys.exit(f"⚠ No reproduce el doc (esperado ≈ {ESPERADO['accuracy']:.1%} / {ESPERADO['auc']}). "
             "No se guarda el modelo.")

modelo = nuevo().fit(X, y)
modelo.n_jobs = 1
joblib.dump(modelo, AQUI / "modelo_rf.joblib")

esc = df[df.escalones == 1]
meta = {
    "creado": datetime.now().isoformat(timespec="seconds"),
    "features": FEATURES,
    "etiqueta": "hubo_ho = handovers > 0",
    "modelo": "RandomForestClassifier(n_estimators=500, min_samples_leaf=3, random_state=0)",
    "sklearn": sklearn.__version__,
    "datos": str(D),
    "filas": int(len(df)),
    "filtro": f"umbral_db < {MARGEN_MEDIDO_DB}",
    "baseline": round(float(base), 4),
    "cv": {"esquema": "RepeatedStratifiedKFold 5x10, random_state=0",
           "accuracy": round(float(acc), 4), "accuracy_std": round(float(r["test_accuracy"].std()), 4),
           "auc": round(float(auc), 4), "auc_std": round(float(r["test_roc_auc"].std()), 4)},
    "rango": {c: [float(df[c].min()), float(df[c].max())] for c in FEATURES},
    "rango_escalones_rrc_ms": [float(esc.periodo_rrc_ms.min()), float(esc.periodo_rrc_ms.max())],
    "margen_medido_db": MARGEN_MEDIDO_DB,
    "corte_ttt_efectivo_s": 6.7,
}
(AQUI / "modelo_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
print(f"guardado modelo_rf.joblib y modelo_meta.json · RRC de entrenamiento {meta['rango']['periodo_rrc_ms']} ms")
