#!/usr/bin/env python3
"""Fase 6 · agente MRO sobre la rejilla a3 × hys × TTT, evaluado en el gemelo.

    python3 agente.py tabla   --semillas 8 --procesos 10   → datos/tabla_gemelo.csv  (verdad del gemelo, ~10 min)
    python3 agente.py evaluar                              → resultados/agente.csv, resumen_agente.json

srsENB (bef8680) no permite cambiar measConfig en caliente: rr.conf se lee al arrancar y la consola solo tiene
t / m / p / q / sleep / cell_gain / flush. El agente decide **entre corridas**: observa el contexto (periodo RRC y
perfil de margen de la corrida anterior) y elige la configuración para la siguiente.

Política: para cada configuración de la rejilla calcula las features `fisica` y pide al modelo MRO P(clase);
elige la que maximiza P(correcto) (empate → menor umbral·TTT). Comparación, todo con la verdad del gemelo
(fracción de semillas con clase correcto):
  fija_srs     a3 3 / hys 0 / TTT 480 (rr.conf.example de srsRAN)
  mejor_fija   la mejor configuración única para todos los contextos (elegida con el gemelo, cota "sin agente")
  agente_real  agente con un modelo entrenado solo con corridas reales
  agente_ml2   agente con modelo_ml2_mro.joblib (reales + gemelo α 0,25)
  oraculo      la mejor configuración por contexto según el gemelo (cota superior)
"""
import argparse
import json
import os
import sys
import time
import zlib
from multiprocessing import Pool
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parent
# Rutas del repo (sobrescribibles): gemelo/ (simulador) y ml/ml2/ (modelo MRO, se genera con final_ml2.py)
GEMELO = Path(os.environ.get("G11_GEMELO") or REPO / "gemelo")
ML2 = Path(os.environ.get("G11_ML2") or REPO / "ml" / "ml2")
MODELO_MRO = ML2 / "modelo_ml2_mro.joblib"
sys.path.insert(0, str(GEMELO))
sys.path.insert(0, str(ML2))
from gemelo import Escenario, Params, simular  # noqa: E402
from generar import features_margen, clase_general, sigma_regimen, cargar_trazas  # noqa: E402

A3 = [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0]
HYS = [0.0, 0.5, 1.0, 1.5, 2.0]
TTT = [128, 160, 256, 320, 480, 512, 640, 1024]
REJILLA = [(a, h, t) for a in A3 for h in HYS for t in TTT]          # 280
FIJA_SRS = (3.0, 0.0, 480)
FEATS = ["umbral_db", "log2_ttt", "periodo_rrc_ms", "ttt_ef_s", "margen_max_db", "margen_std_db",
         "t_sobre_umbral_s", "racha_sobre_umbral_s", "cruces_umbral"]
P50S = [1.06, 5.0, 12.0, 24.0, 49.0]
N_TRAZAS = 30


def contextos():
    out = []
    for perfil in ("rampa", "escalones", "oscilante"):
        for vel in ("lento", "medio", "rapido"):
            for p50 in P50S:
                for reg in ("nativo", "vm"):
                    out.append(dict(ctx=f"{perfil}|{vel}|{p50}|{reg}", perfil=perfil, velocidad=vel,
                                    periodo_rrc_ms=p50, regimen=reg))
    trazas, meta = cargar_trazas()
    rng = np.random.default_rng(1)
    elegidas = rng.choice(meta.evento_id.to_numpy(), N_TRAZAS, replace=False)
    for eid in elegidas:
        for p50 in (1.06, 24.0):
            out.append(dict(ctx=f"traza{eid}|{p50}|nativo", perfil="traza", velocidad="medio",
                            periodo_rrc_ms=p50, regimen="nativo", evento_id=str(eid)))
    return out, trazas


_TRAZAS = None


def escenario(c, a3, hys, ttt):
    p = Params(dur_ho_s=0.06 if c["regimen"] == "nativo" else 0.218)
    traza = _TRAZAS[c["evento_id"]][:2] if c["perfil"] == "traza" else None
    return Escenario(a3_db=a3, hys_db=hys, ttt_ms=ttt, perfil=c["perfil"], velocidad=c["velocidad"],
                     rrc_p50_ms=c["periodo_rrc_ms"], rrc_sigma_ln=sigma_regimen(c["regimen"], c["periodo_rrc_ms"]),
                     como_tanda1=c["perfil"] == "rampa", traza=traza, params=p)


def features(c, a3, hys, ttt):
    esc = escenario(c, a3, hys, ttt)
    f = features_margen(esc, a3 + hys)
    return dict(umbral_db=a3 + hys, log2_ttt=np.log2(ttt), periodo_rrc_ms=c["periodo_rrc_ms"],
                ttt_ef_s=ttt * c["periodo_rrc_ms"] / 1000, **f)


def _init(trazas):
    global _TRAZAS
    _TRAZAS = trazas


def _celda(args):
    c, (a3, hys, ttt), semillas = args
    esc = escenario(c, a3, hys, ttt)
    f = features_margen(esc, a3 + hys)
    cuenta = {}
    nho = []
    for s in range(semillas):
        rng = np.random.default_rng(zlib.crc32(f"{c['ctx']}|{a3}|{hys}|{ttt}|{s}".encode()))
        n, hos = simular(esc, rng)
        k = clase_general(esc, hos, n, f["t_sobre_umbral_s"] > 0)
        cuenta[k] = cuenta.get(k, 0) + 1
        nho.append(n)
    return dict(ctx=c["ctx"], a3_db=a3, hys_db=hys, ttt_ms=ttt, n_ho_medio=float(np.mean(nho)),
                **{f"p_{k}": v / semillas for k, v in cuenta.items()})


def tabla(semillas, procesos):
    ctxs, trazas = contextos()
    tareas = [(c, cfg, semillas) for c in ctxs for cfg in REJILLA]
    print(f"{len(ctxs)} contextos × {len(REJILLA)} configuraciones × {semillas} semillas = {len(tareas) * semillas}")
    t = time.time()
    with Pool(procesos, initializer=_init, initargs=(trazas,)) as pool:
        filas = pool.map(_celda, tareas, chunksize=8)
    df = pd.DataFrame(filas).fillna(0.0)
    (AQUI / "datos").mkdir(exist_ok=True)
    df.to_csv(AQUI / "datos/tabla_gemelo.csv", index=False)
    print(f"listo en {time.time() - t:.0f} s")


def modelo_solo_real():
    from sklearn.ensemble import RandomForestClassifier
    from entrenar_ml2 import cargar_real
    real = cargar_real()
    return RandomForestClassifier(n_estimators=500, min_samples_leaf=3, random_state=0,
                                  n_jobs=10).fit(real[FEATS], real.clase_mro)


def politica(modelo, X):
    """índice de la configuración elegida: max P(correcto), empate → menor umbral·TTT."""
    pc = modelo.predict_proba(X[FEATS])[:, list(modelo.classes_).index("correcto")]
    orden = np.lexsort((X.umbral_db.to_numpy() * X.ttt_ms.to_numpy(), -np.round(pc, 3)))
    return orden[0], pc


def evaluar():
    ctxs, trazas = contextos()
    _init(trazas)
    tab = pd.read_csv(AQUI / "datos/tabla_gemelo.csv").set_index(["ctx", "a3_db", "hys_db", "ttt_ms"])
    modelos = {"agente_ml2": joblib.load(MODELO_MRO), "agente_real": modelo_solo_real()}
    media_cfg = tab.p_correcto.groupby(level=[1, 2, 3]).mean()
    mejor_fija = media_cfg.idxmax()
    filas = []
    for c in ctxs:
        X = pd.DataFrame([dict(a3_db=a, hys_db=h, ttt_ms=t, **features(c, a, h, t)) for a, h, t in REJILLA])
        verdad = tab.loc[c["ctx"]].p_correcto.reindex(list(REJILLA)).to_numpy()
        fila = dict(ctx=c["ctx"], perfil=c["perfil"], velocidad=c["velocidad"], periodo_rrc_ms=c["periodo_rrc_ms"],
                    regimen=c["regimen"],
                    fija_srs=tab.loc[(c["ctx"], *FIJA_SRS)].p_correcto,
                    mejor_fija=tab.loc[(c["ctx"], *mejor_fija)].p_correcto,
                    oraculo=verdad.max())
        for nombre, m in modelos.items():
            i, pc = politica(m, X)
            fila[nombre] = verdad[i]
            fila[nombre + "_cfg"] = "{}/{}/{}".format(*REJILLA[i])
            fila[nombre + "_p_pred"] = round(float(pc[i]), 3)
            clase_real = tab.loc[(c["ctx"], *REJILLA[i])]
            fila[nombre + "_p_pingpong"] = clase_real.get("p_ping-pong", 0.0)
        filas.append(fila)
    df = pd.DataFrame(filas)
    (AQUI / "resultados").mkdir(exist_ok=True)
    df.to_csv(AQUI / "resultados/agente.csv", index=False)
    cols = ["fija_srs", "mejor_fija", "agente_real", "agente_ml2", "oraculo"]
    df["grupo"] = np.where(df.perfil == "traza", "traza", df.perfil)
    res = df.groupby("grupo")[cols].mean().round(3)
    res.loc["banco (90)"] = df[df.perfil != "traza"][cols].mean().round(3)
    res.loc["todos"] = df[cols].mean().round(3)
    por_rrc = df[df.perfil != "traza"].groupby("periodo_rrc_ms")[cols].mean().round(3)
    print("P(correcto) según el gemelo, media por contexto\n" + res.to_string())
    print("\npor periodo RRC (banco)\n" + por_rrc.to_string())
    print(f"\nmejor fija: {mejor_fija}")
    json.dump(dict(mejor_fija=[float(x) for x in mejor_fija], fija_srs=list(FIJA_SRS), por_grupo=res.to_dict(),
                   por_rrc={str(k): v for k, v in por_rrc.to_dict().items()},
                   gap_cerrado_ml2=round(float((res.loc["todos", "agente_ml2"] - res.loc["todos", "mejor_fija"]) /
                                               (res.loc["todos", "oraculo"] - res.loc["todos", "mejor_fija"])), 3)),
              open(AQUI / "resultados/resumen_agente.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("modo", choices=["tabla", "evaluar"])
    ap.add_argument("--semillas", type=int, default=8)
    ap.add_argument("--procesos", type=int, default=10)
    a = ap.parse_args()
    tabla(a.semillas, a.procesos) if a.modo == "tabla" else evaluar()
