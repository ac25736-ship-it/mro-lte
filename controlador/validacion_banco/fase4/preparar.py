#!/usr/bin/env python3
"""Fase 4 · preparar las corridas srsRAN con perfil traza.

    python3 preparar.py   → trazas/<evento>.csv (t_s, g0, g1 para el orquestador) + plan.csv

Margen del drive test (destino − origen) → margen del banco recortado a ±MAX_DB → ganancias:
    margen_banco = COMP · 20·log10(g1/g0); la celda que gana queda en 1,0 y la otra baja (mínimo G_MIN, para que
    el UE no pierda de vista a la vecina, igual que G_DESTINO = 0,35 del orquestador).
traza_gemelo() da (t, margen) con la misma línea de tiempo que el orquestador: calentamiento 20 s a −5,46 dB,
rampa 2 s al primer punto, la traza y 10 s de cola.
Configuraciones por traza y carga: srsRAN por defecto, la mejor fija del gemelo, y la elegida por el agente.
"""
import csv
import sys
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parent.parent.parent   # raíz del repo
sys.path.insert(0, str(REPO / "gemelo"))
sys.path.insert(0, str(REPO / "controlador"))
from generar import cargar_trazas  # noqa: E402

COMP = 0.907
MAX_DB = 8.0                     # margen del banco recortado (rampa del banco: −8,3…+8,3)
G_MIN = 0.35
CALENTAMIENTO, RAMPA_INI, COLA = 20.0, 2.0, 10.0
PASO_S = 0.5
EVENTOS = ["caminando_claro_005", "metropolitano_entel_218", "caminando_claro_070"]
CARGAS = {"ninguna": 1.06, "media": 24.0}          # RRC p50 esperado (ms)
FIJAS = {"srsran": (3.0, 0.0, 480), "mejor_fija": (1.0, 2.0, 128)}


def ganancias(m_banco):
    crudo = np.clip(m_banco / COMP, 20 * np.log10(G_MIN), -20 * np.log10(G_MIN))
    g = 10 ** (-np.abs(crudo) / 20)
    return np.where(crudo >= 0, g, 1.0), np.where(crudo >= 0, 1.0, g)


def margen_de_ganancias(g0, g1):
    return COMP * 20 * np.log10(np.asarray(g1) / np.asarray(g0))


def traza_gemelo(t_s, g0, g1):
    """Línea de tiempo completa del orquestador (t = 0 al empezar el calentamiento)."""
    m = margen_de_ganancias(g0, g1)
    m_cal = COMP * 20 * np.log10(0.5)
    t0 = CALENTAMIENTO + RAMPA_INI
    tt = np.r_[0.0, CALENTAMIENTO, t0 + np.asarray(t_s), t0 + t_s[-1] + COLA]
    mm = np.r_[m_cal, m_cal, m, m[-1]]
    return tt, mm


def main():
    trazas, _ = cargar_trazas()
    (AQUI / "trazas").mkdir(exist_ok=True)
    import agente as A
    import joblib
    modelo = joblib.load(REPO / "ml/ml2/modelo_ml2_mro.joblib")
    plan = []
    for eid in EVENTOS:
        t, m, _ = trazas[eid]
        ts = np.arange(0, t[-1] + 1e-9, PASO_S)
        mb = np.clip(np.interp(ts, t, m), -MAX_DB, MAX_DB)
        g0, g1 = ganancias(mb)
        with open(AQUI / f"trazas/{eid}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["t_s", "g0", "g1"])
            w.writerows([(round(a, 2), round(b, 4), round(c, 4)) for a, b, c in zip(ts, g0, g1)])
        A._TRAZAS = {eid: traza_gemelo(ts, g0, g1)}
        for carga, p50 in CARGAS.items():
            c = dict(ctx=eid, perfil="traza", velocidad="medio", periodo_rrc_ms=p50, regimen="nativo",
                     evento_id=eid)
            X = pd.DataFrame([dict(a3_db=a, hys_db=h, ttt_ms=tt_, **A.features(c, a, h, tt_))
                              for a, h, tt_ in A.REJILLA])
            i, pc = A.politica(modelo, X)
            cfgs = dict(FIJAS, agente=A.REJILLA[i])
            for nombre, (a3, hys, ttt) in cfgs.items():
                plan.append(dict(evento=eid, carga=carga, p50_esperado=p50, politica=nombre, a3_db=a3, hys_db=hys,
                                 ttt_ms=ttt, cfg_rr=f"{int(a3 * 2)}:{int(hys * 2)}:{ttt}",
                                 p_correcto_modelo=round(float(pc[A.REJILLA.index((a3, hys, ttt))]), 3)))
    df = pd.DataFrame(plan)
    df.to_csv(AQUI / "plan.csv", index=False)
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
