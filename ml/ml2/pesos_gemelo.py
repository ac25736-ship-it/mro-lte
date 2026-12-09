#!/usr/bin/env python3
"""Fase 5b · peso del gemelo en el entrenamiento. α = peso total del gemelo / nº de corridas reales del train.
    cd ml/ml2 && python3 pesos_gemelo.py   → resultados/pesos_gemelo.csv"""
import warnings
import numpy as np, pandas as pd
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from entrenar_ml2 import cargar_real, cargar_gemelo, rf, FISICA, REP, K
warnings.simplefilter("error", UserWarning)
real, gem = cargar_real(), cargar_gemelo()

def fit(tr, alfa):
    X = pd.concat([tr[FISICA], gem[FISICA]]) if alfa > 0 else tr[FISICA]
    y = np.r_[tr.hubo_ho, gem.hubo_ho] if alfa > 0 else tr.hubo_ho.to_numpy()
    w = np.r_[np.ones(len(tr)), np.full(len(gem), alfa * len(tr) / len(gem))] if alfa > 0 else None
    return rf().fit(X, y, sample_weight=w)

filas = []
for alfa in [0, 0.1, 0.25, 0.5, 1.0, 3.0]:
    acc, auc = [], []
    for rep in range(REP):
        for tr, te in StratifiedGroupKFold(K, shuffle=True, random_state=rep).split(real, real.hubo_ho, real.grupo):
            m = fit(real.iloc[tr], alfa); t = real.iloc[te]
            acc.append(accuracy_score(t.hubo_ho, m.predict(t[FISICA])))
            auc.append(roc_auc_score(t.hubo_ho, m.predict_proba(t[FISICA])[:, 1]))
    lofo = {}
    for f in sorted(real.fuente.unique()):
        m = fit(real[real.fuente != f], alfa); t = real[real.fuente == f]
        lofo[f] = accuracy_score(t.hubo_ho, m.predict(t[FISICA]))
    filas.append(dict(alfa=alfa, cv_acc=np.mean(acc), cv_auc=np.mean(auc), **{f"fuera_{k}": v for k, v in lofo.items()},
                      fuera_media_vm=np.mean([v for k, v in lofo.items() if k.startswith("vm")])))
    print({k: round(v, 3) for k, v in filas[-1].items()}, flush=True)
pd.DataFrame(filas).round(4).to_csv("resultados/pesos_gemelo.csv", index=False)
