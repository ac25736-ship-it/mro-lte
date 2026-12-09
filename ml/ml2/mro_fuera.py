#!/usr/bin/env python3
"""Clase MRO dejando una fuente real fuera, α = 0 vs 0,25.
    cd ml/ml2 && python3 mro_fuera.py   → resultados/mro_deja_fuente_fuera.csv"""
import numpy as np, pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score
from entrenar_ml2 import cargar_real, cargar_gemelo, rf, FISICA
real, gem = cargar_real(), cargar_gemelo()
filas = []
for f in sorted(real.fuente.unique()):
    tr, te = real[real.fuente != f], real[real.fuente == f]
    for alfa in (0, 0.25):
        X = pd.concat([tr[FISICA], gem[FISICA]]) if alfa else tr[FISICA]
        y = np.r_[tr.clase_mro, gem.clase_mro] if alfa else tr.clase_mro
        w = np.r_[np.ones(len(tr)), np.full(len(gem), alfa * len(tr) / len(gem))] if alfa else None
        p = rf().fit(X, y, sample_weight=w).predict(te[FISICA])
        filas.append(dict(fuera=f, alfa=alfa, acc=accuracy_score(te.clase_mro, p),
                          bal=balanced_accuracy_score(te.clase_mro, p)))
d = pd.DataFrame(filas).round(3); d.to_csv("resultados/mro_deja_fuente_fuera.csv", index=False)
print(d.pivot(index="fuera", columns="alfa", values=["acc", "bal"]).to_string())
print(d.groupby("alfa")[["acc", "bal"]].mean().round(3).to_string())
