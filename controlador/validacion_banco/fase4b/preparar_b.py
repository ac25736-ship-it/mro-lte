#!/usr/bin/env python3
"""Fase 4 B · plan srsRAN con los perfiles del banco: rampa (como tanda 1) / escalones / oscilante × lento / medio /
rápido × carga ninguna / media / alta × políticas srsRAN 3/0/480, mejor fija 1/2/128 y agente (modelo ml2).

    python3 preparar_b.py   → plan.csv
"""
import sys
from pathlib import Path

import joblib
import pandas as pd

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parent.parent.parent   # raíz del repo
sys.path.insert(0, str(REPO / "controlador"))
import agente as A  # noqa: E402

CARGAS = {"ninguna": 1.06, "media": 24.0, "alta": 49.0}
FIJAS = {"srsran": (3.0, 0.0, 480), "mejor_fija": (1.0, 2.0, 128)}

modelo = joblib.load(REPO / "ml/ml2/modelo_ml2_mro.joblib")
plan = []
for perfil in ("rampa", "escalones", "oscilante"):
    for vel in ("lento", "medio", "rapido"):
        for carga, p50 in CARGAS.items():
            c = dict(ctx="x", perfil=perfil, velocidad=vel, periodo_rrc_ms=p50, regimen="nativo")
            X = pd.DataFrame([dict(a3_db=a, hys_db=h, ttt_ms=t, **A.features(c, a, h, t)) for a, h, t in A.REJILLA])
            i, pc = A.politica(modelo, X)
            for nombre, (a3, hys, ttt) in dict(FIJAS, agente=A.REJILLA[i]).items():
                plan.append(dict(perfil=perfil, velocidad=vel, carga=carga, p50_esperado=p50, politica=nombre,
                                 a3_db=a3, hys_db=hys, ttt_ms=ttt, cfg_rr=f"{int(a3 * 2)}:{int(hys * 2)}:{ttt}",
                                 p_correcto_modelo=round(float(pc[A.REJILLA.index((a3, hys, ttt))]), 3)))
df = pd.DataFrame(plan)
df.to_csv(AQUI / "plan.csv", index=False)
ag = df[df.politica == "agente"]
print(ag[["perfil", "velocidad", "carga", "cfg_rr", "p_correcto_modelo"]].to_string(index=False))
print("corridas únicas:", len(df.drop_duplicates(["perfil", "velocidad", "carga", "cfg_rr"])))
