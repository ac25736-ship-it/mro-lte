#!/usr/bin/env python3
"""Fase 5c · modelos finales con el gemelo a peso α = 0,25 (elegido en pesos_gemelo.py).
    cd ml/ml2 && python3 final_ml2.py → modelo_ml2_hubo.joblib, modelo_ml2_mro.joblib, modelo_ml2_meta.json,
                                         resultados/mro_alfa.csv, resultados/mro_confusion_alfa025.csv
Los .joblib (25 y 44 MB) no están en el repo: se generan con este script en unos minutos y los usa
el controlador MRO (controlador/agente.py y el endpoint /controlador de web/servidor.py).
Escribe en el directorio actual: correrlo desde ml/ml2."""
import json
import joblib, numpy as np, pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix
from sklearn.model_selection import StratifiedGroupKFold
from entrenar_ml2 import cargar_real, cargar_gemelo, rf, FISICA, REP, K
ALFA = 0.25
real, gem = cargar_real(), cargar_gemelo()

def pesos(n_tr, alfa):
    return np.r_[np.ones(n_tr), np.full(len(gem), alfa * n_tr / len(gem))]

# clase MRO con distintos α (CV por grupos sobre reales)
filas, cm_tot = [], None
etq = ["correcto", "ping-pong", "incompleto", "tardío", "fallido"]
for alfa in [0, 0.1, 0.25]:
    acc, bal = [], []
    for rep in range(REP):
        for tr, te in StratifiedGroupKFold(K, shuffle=True, random_state=rep).split(real, real.hubo_ho, real.grupo):
            t = real.iloc[tr]
            X = pd.concat([t[FISICA], gem[FISICA]]) if alfa else t[FISICA]
            y = np.r_[t.clase_mro, gem.clase_mro] if alfa else t.clase_mro
            m = rf().fit(X, y, sample_weight=pesos(len(t), alfa) if alfa else None)
            s = real.iloc[te]; p = m.predict(s[FISICA])
            acc.append(accuracy_score(s.clase_mro, p)); bal.append(balanced_accuracy_score(s.clase_mro, p))
            if alfa == ALFA:
                c = confusion_matrix(s.clase_mro, p, labels=etq)
                cm_tot = c if cm_tot is None else cm_tot + c
    filas.append(dict(alfa=alfa, acc=round(np.mean(acc), 4), bal_acc=round(np.mean(bal), 4)))
    print(filas[-1])
pd.DataFrame(filas).to_csv("resultados/mro_alfa.csv", index=False)
cm = pd.DataFrame(cm_tot, index=[f"real_{e}" for e in etq], columns=[f"pred_{e}" for e in etq])
cm.to_csv("resultados/mro_confusion_alfa025.csv"); print(cm.to_string())

todo = pd.concat([real, gem], ignore_index=True)
w = pesos(len(real), ALFA)
m_h = RandomForestClassifier(500, min_samples_leaf=3, random_state=0, n_jobs=10).fit(todo[FISICA], todo.hubo_ho, sample_weight=w)
m_c = RandomForestClassifier(500, min_samples_leaf=3, random_state=0, n_jobs=10).fit(todo[FISICA], todo.clase_mro, sample_weight=w)
joblib.dump(m_h, "modelo_ml2_hubo.joblib", compress=3); joblib.dump(m_c, "modelo_ml2_mro.joblib", compress=3)
imp = pd.Series(m_h.feature_importances_, FISICA).sort_values(ascending=False)
meta = dict(fecha="2026-11-21", features=FISICA, alfa_gemelo=ALFA, n_real=len(real), n_gemelo=len(gem),
            rango_rrc_ms=[float(todo.periodo_rrc_ms.min()), float(todo.periodo_rrc_ms.max())],
            clases_mro=list(m_c.classes_), importancia_hubo=imp.round(4).to_dict(),
            cv_por_grupos_real={"hubo_acc": 0.911, "hubo_auc": 0.954, "fuera_fuente_vm_media": 0.905},
            sklearn=__import__("sklearn").__version__, numpy=np.__version__)
json.dump(meta, open("modelo_ml2_meta.json", "w"), indent=1, ensure_ascii=False)
print(imp.round(3).to_string())
