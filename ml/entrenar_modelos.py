"""Grupo 11 · ¿Habrá handover? Seis modelos de scikit-learn, con y sin la carga del terminal.

Entrada: corridas_todas.csv (por defecto data/corridas_todas.csv; lo genera armar_dataset.py).
Salida:  tabla por consola con accuracy y AUC medios de una validación cruzada
         RepeatedStratifiedKFold 5 × 10 (50 evaluaciones) para cada modelo y conjunto de features.
         Con "config + carga RRC" el Random Forest da 89,0 % / AUC 0,968 sobre 318 corridas.

Uso:
    python3 ml/entrenar_modelos.py [corridas_todas.csv]          (~40 s)
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import RepeatedStratifiedKFold, cross_validate
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier

REPO = Path(__file__).resolve().parent.parent
df = pd.read_csv(sys.argv[1] if len(sys.argv) > 1 else REPO / "data" / "corridas_todas.csv")
df = df[df.umbral_db < 5.46]                       # solo donde el margen medido (5,46 dB) alcanza
# (con umbral >= 5,46 dB el HO es imposible en el banco: etiquetas triviales que inflarían el acierto)
df["log2_ttt"] = np.log2(df.ttt_ms)
df["vel"] = df.velocidad.map({"lento": 0, "medio": 1, "rapido": 2})
df["escalones"] = (df.perfil == "escalones").astype(int)
y = df.hubo_ho

FEATURES = {
    "solo configuración":   ["umbral_db", "log2_ttt", "vel", "escalones"],
    "config + carga RRC":   ["umbral_db", "log2_ttt", "vel", "escalones", "periodo_rrc_ms"],
}
MODELOS = {
    "Logistic Regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000)),
    "k-NN (k=7)":          make_pipeline(StandardScaler(), KNeighborsClassifier(7)),
    "SVM (RBF)":           make_pipeline(StandardScaler(), SVC()),
    "Decision Tree":       DecisionTreeClassifier(max_depth=3, random_state=0),
    "Random Forest":       RandomForestClassifier(300, min_samples_leaf=3, random_state=0),
    "Gradient Boosting":   GradientBoostingClassifier(random_state=0),
}
cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=10, random_state=0)   # 50 evaluaciones

print(f"{len(df)} corridas · {y.mean():.1%} con handover · baseline {max(y.mean(), 1 - y.mean()):.1%}\n")
print(f"{'modelo':<21}{'features':<21}{'accuracy':>10}{'AUC':>8}")
for nombre, modelo in MODELOS.items():
    for fs, cols in FEATURES.items():
        r = cross_validate(modelo, df[cols], y, cv=cv, scoring=["accuracy", "roc_auc"])
        print(f"{nombre:<21}{fs:<21}{r['test_accuracy'].mean():>9.1%}{r['test_roc_auc'].mean():>8.3f}")
