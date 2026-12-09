#!/usr/bin/env python3
"""Fase 5 · reentrenar con datos reales + gemelo, validación por grupos.

    cd ml/ml2 && python3 entrenar_ml2.py            → resultados/experimentos.csv, resultados/deja_fuente_fuera.csv
    (los modelos finales los guarda final_ml2.py)

Datos:
  real   411 corridas (VM tanda1 / tanda2 / rampa_limpia, nativo intra, demo nativa) — gemelo/validar.py (lee data/)
  gemelo gemelo/datos/gemelo_sintetico.csv (20 000) y gemelo_traza.csv (12 200)

Features:
  base   = umbral_db, log2_ttt, vel (0/1/2), escalones (0/1), periodo_rrc_ms            (modelo de la demo)
  fisica = umbral_db, log2_ttt, periodo_rrc_ms, ttt_ef_s, margen_max_db, margen_std_db,
           t_sobre_umbral_s, racha_sobre_umbral_s, cruces_umbral                        (sirve también para trazas)
  En las corridas reales las features de margen salen del perfil conocido (gemelo.features_margen).

Validación: StratifiedGroupKFold(5) × 5 repeticiones, grupo = escenario (misma configuración repetida en
distintas tandas no cae en train y test a la vez). Cuando se suma el gemelo, entra entero al train de cada fold
y la prueba es siempre sobre corridas reales.
"""
import json
import os
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, roc_auc_score, balanced_accuracy_score
from sklearn.model_selection import StratifiedGroupKFold

AQUI = Path(__file__).resolve().parent
# gemelo/ del repo (o G11_GEMELO): de ahí salen el simulador, validar.py y los datos del gemelo
GEM = Path(os.environ.get("G11_GEMELO") or AQUI.parent.parent / "gemelo")
sys.path.insert(0, str(GEM))
from gemelo import Escenario, Params  # noqa: E402
from generar import features_margen  # noqa: E402
import validar  # noqa: E402

VEL = {"lento": 0, "medio": 1, "rapido": 2}
BASE = ["umbral_db", "log2_ttt", "vel", "escalones", "periodo_rrc_ms"]
FISICA = ["umbral_db", "log2_ttt", "periodo_rrc_ms", "ttt_ef_s", "margen_max_db", "margen_std_db",
          "t_sobre_umbral_s", "racha_sobre_umbral_s", "cruces_umbral"]
CLASES = ["correcto", "ping-pong", "incompleto", "tardío", "fallido"]
REP, K = 5, 5


def rf(n=300):
    return RandomForestClassifier(n_estimators=n, min_samples_leaf=3, random_state=0, n_jobs=10)


def clase(n, sobre, perfil="escalones"):
    """Taxonomía del banco (§15.6), igual que gemelo/generar.py:clase_general en estos perfiles."""
    if n == 0:
        return "tardío" if sobre else "fallido"
    if perfil == "rampa":                       # ida y vuelta = correcto; solo ida = incompleto
        return "correcto" if n >= 2 else "incompleto"
    return "ping-pong" if n > 1 else "correcto"  # escalones: la vuelta (2,75 dB) no se justifica


def cargar_real():
    df, _ = validar.cargar()
    filas = []
    for r in df.itertuples():
        esc = Escenario(a3_db=r.a3, hys_db=r.hys, ttt_ms=r.ttt, perfil=r.perfil, velocidad=r.vel,
                        como_tanda1=r.como_tanda1, params=Params())
        filas.append(features_margen(esc, r.a3 + r.hys))
    d = pd.concat([df.reset_index(drop=True), pd.DataFrame(filas)], axis=1)
    d = d.rename(columns={"a3": "a3_db", "hys": "hys_db", "ttt": "ttt_ms", "p50": "periodo_rrc_ms",
                          "ho_real": "n_ho", "vel": "velocidad"})
    d["umbral_db"] = d.a3_db + d.hys_db
    d["hubo_ho"] = (d.n_ho > 0).astype(int)
    d["clase_mro"] = [clase(n, s > 0, p) for n, s, p in zip(d.n_ho, d.t_sobre_umbral_s, d.perfil)]
    d["grupo"] = d.escenario.str.replace(r"_(esc|s1)$", "", regex=True) + "|" + d.perfil
    d.loc[d.fuente == "nat_demo", "grupo"] = ("demo|" + d.a3_db.astype(str) + "|" + d.hys_db.astype(str)
                                              + "|" + d.ttt_ms.astype(str))
    d["origen"] = "real"
    return prep(d)


def cargar_gemelo():
    s = pd.read_csv(GEM / "datos/gemelo_sintetico.csv").assign(origen="gemelo")
    t = pd.read_csv(GEM / "datos/gemelo_traza.csv").assign(origen="gemelo")
    t["velocidad"] = "medio"   # no se usa en FISICA; en BASE la traza no entra
    return prep(pd.concat([s, t], ignore_index=True))


def prep(d):
    d = d.copy()
    d["log2_ttt"] = np.log2(d.ttt_ms)
    d["vel"] = d.velocidad.map(VEL).fillna(1)
    d["escalones"] = (d.perfil == "escalones").astype(int)
    d["ttt_ef_s"] = d.ttt_ms * d.periodo_rrc_ms / 1000
    return d


def cv(real, feats, extra=None, objetivo="hubo_ho", filtro=None):
    """Devuelve métricas medias sobre corridas reales (test) en REP×K folds."""
    y = real[objetivo].to_numpy()
    acc, auc, bal = [], [], []
    for rep in range(REP):
        sgk = StratifiedGroupKFold(n_splits=K, shuffle=True, random_state=rep)
        for tr, te in sgk.split(real, real.hubo_ho, real.grupo):
            Xtr, ytr = real.iloc[tr][feats], y[tr]
            if extra is not None:
                Xtr = pd.concat([Xtr, extra[feats]])
                ytr = np.r_[ytr, extra[objetivo].to_numpy()]
            tst = real.iloc[te]
            if filtro is not None:
                tst = tst[filtro(tst)]
            if len(tst) == 0:
                continue
            m = rf().fit(Xtr, ytr)
            yt = tst[objetivo].to_numpy()
            pr = m.predict(tst[feats])
            acc.append(accuracy_score(yt, pr))
            bal.append(balanced_accuracy_score(yt, pr))
            if objetivo == "hubo_ho" and len(set(yt)) == 2:
                auc.append(roc_auc_score(yt, m.predict_proba(tst[feats])[:, 1]))
    return dict(accuracy=np.mean(acc), acc_sd=np.std(acc), auc=np.mean(auc) if auc else np.nan,
                bal_acc=np.mean(bal), folds=len(acc))


def solo_gemelo(real, gem, feats, objetivo="hubo_ho", filtro=None):
    m = rf().fit(gem[feats], gem[objetivo])
    tst = real if filtro is None else real[filtro(real)]
    pr = m.predict(tst[feats])
    out = dict(accuracy=accuracy_score(tst[objetivo], pr), acc_sd=0.0,
               bal_acc=balanced_accuracy_score(tst[objetivo], pr), folds=1, auc=np.nan)
    if objetivo == "hubo_ho":
        out["auc"] = roc_auc_score(tst[objetivo], m.predict_proba(tst[feats])[:, 1])
    return out


def por_fuente(real, gem, feats):
    """Deja una fuente real fuera; entrena con el resto de reales + gemelo."""
    out = {}
    for f in sorted(real.fuente.unique()):
        tr, te = real[real.fuente != f], real[real.fuente == f]
        for nombre, X in (("real", tr), ("real+gemelo", pd.concat([tr, gem]))):
            m = rf().fit(X[feats], X.hubo_ho)
            out[(f, nombre)] = accuracy_score(te.hubo_ho, m.predict(te[feats]))
    return out


def main():
    t0 = time.time()
    real, gem = cargar_real(), cargar_gemelo()
    gem_banco = gem[gem.perfil.isin(["rampa", "escalones"])]
    vm318 = lambda d: d.fuente.str.startswith("vm") & (d.umbral_db < 5.46)  # noqa: E731
    print(f"reales {len(real)} · gemelo {len(gem)} (banco {len(gem_banco)})")
    exps = []

    def anota(nombre, feats, res, test):
        exps.append(dict(experimento=nombre, features=feats, test=test, **{k: round(v, 4) for k, v in res.items()}))
        print(f"{nombre:55s} {test:10s} acc {res['accuracy']:.3f} ±{res['acc_sd']:.3f}  AUC {res['auc']:.3f}  "
              f"bal {res['bal_acc']:.3f}")

    # hubo_ho
    r318 = real[vm318(real)]
    anota("E0 real VM318 · base (protocolo por grupos)", "base", cv(r318, BASE), "vm318")
    anota("E1 real VM318 · fisica", "fisica", cv(r318, FISICA), "vm318")
    anota("E2 solo gemelo(banco) → VM318 · base", "base", solo_gemelo(real, gem_banco, BASE, filtro=vm318), "vm318")
    anota("E2 solo gemelo(todo) → VM318 · fisica", "fisica", solo_gemelo(real, gem, FISICA, filtro=vm318), "vm318")
    anota("E3 real+gemelo(todo) · fisica", "fisica", cv(r318, FISICA, extra=gem), "vm318")
    anota("E4 real 411 · base", "base", cv(real, BASE), "real411")
    anota("E4 real 411 · fisica", "fisica", cv(real, FISICA), "real411")
    anota("E4 real 411 + gemelo · fisica", "fisica", cv(real, FISICA, extra=gem), "real411")
    nat = lambda d: d.fuente.str.startswith("nat")  # noqa: E731
    anota("E5 nativo (fuera de rango VM) · real · base", "base", cv(real, BASE, filtro=nat), "nativo57")
    anota("E5 nativo · real+gemelo · fisica", "fisica", cv(real, FISICA, extra=gem, filtro=nat), "nativo57")
    # clase MRO
    anota("E6 clase MRO · real 411 · fisica", "fisica", cv(real, FISICA, objetivo="clase_mro"), "real411")
    anota("E6 clase MRO · real+gemelo · fisica", "fisica",
          cv(real, FISICA, extra=gem, objetivo="clase_mro"), "real411")
    anota("E6 clase MRO · solo gemelo · fisica", "fisica",
          solo_gemelo(real, gem, FISICA, objetivo="clase_mro"), "real411")

    lofo = por_fuente(real, gem, FISICA)
    (AQUI / "resultados").mkdir(exist_ok=True)
    pd.DataFrame(exps).to_csv(AQUI / "resultados/experimentos.csv", index=False)
    lf = pd.Series(lofo).unstack()
    lf.to_csv(AQUI / "resultados/deja_fuente_fuera.csv")
    print("\nDejando una fuente fuera (accuracy hubo_ho, fisica):\n" + lf.round(3).to_string())

    # los modelos finales (gemelo con peso α = 0,25) los guarda final_ml2.py
    print(f"\nlisto en {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
