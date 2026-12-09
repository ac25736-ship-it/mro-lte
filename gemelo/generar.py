#!/usr/bin/env python3
"""Fase 4 · datos nuevos con el gemelo.

    python3 generar.py sintetico --n 20000            → datos/gemelo_sintetico.csv
    python3 generar.py traza --por-traza 24           → datos/gemelo_traza.csv  (+ datos/trazas_usadas.csv)
    opciones: --procesos 8 --semilla 0

sintetico: perfiles del banco (rampa, escalones, oscilante) × velocidad × a3/hys/TTT × carga, muestreado al azar.
traza:     ventanas reales del drive test (±15 s alrededor de cada cambio de celda intrafrecuencia) como margen(t).

Carga (columna `regimen`):
  nativo → intervalo RRC lognormal σ 0,36 (cgroup, medido en ue.log de la demo)
  vm     → σ de la regresión de la VM: ln σ = −0,040·ln p50 + 0,294 (≈ 1,3; colas pesadas)
p50 se muestrea log-uniforme en [1, 83] ms (rango VM 1,87–83 + nativo 1,06).

Etiquetas por corrida: n_ho, hubo_ho, n_pp (HO que vuelve a la celda anterior en ≤ 5 s), t_primer_ho_s,
clase_mro (regla general, ver clase_general: ping-pong / incompleto / correcto / tardío / fallido; coincide con la
taxonomía del banco) y clase_demo (regla de la demo, solo válida para escalones).
Features de margen (desde el margen nominal a 1 Hz, lo que vería la red): margen_max_db, margen_std_db,
t_sobre_umbral_s, racha_sobre_umbral_s, cruces_umbral.
"""
import argparse
import time
from multiprocessing import Pool
import os
from pathlib import Path

import numpy as np
import pandas as pd

from gemelo import Escenario, Params, simular, margen_nominal, duracion

AQUI = Path(__file__).resolve().parent
# Drive test curado (drivetest/curados del repo); otra copia con G11_DRIVETEST.
DT = Path(os.environ.get("G11_DRIVETEST") or AQUI.parent / "drivetest" / "curados")
TTT_SRS = [40, 64, 80, 100, 128, 160, 256, 320, 480, 512, 640, 1024]   # valores válidos de TS 36.331
A3_DB = np.arange(0.5, 5.01, 0.5)        # pasos de 0,5 dB (rr.conf en unidades de 0,5)
HYS_DB = np.arange(0.0, 2.51, 0.5)
P50_MIN, P50_MAX = 1.0, 83.0
T_PP = 5.0


def sigma_regimen(regimen, p50):
    return 0.36 if regimen == "nativo" else float(np.exp(-0.040 * np.log(p50) + 0.294))


def features_margen(esc, umbral):
    T = duracion(esc)
    t = np.arange(0, T, 1.0)
    m = margen_nominal(esc, t)
    # margen relativo a la servidora inicial (celda 1): lo que habría que superar para el primer HO
    sobre = m > umbral
    rach = mejor = 0
    for s in sobre:
        rach = rach + 1 if s else 0
        mejor = max(mejor, rach)
    return dict(margen_max_db=round(float(m.max()), 2), margen_std_db=round(float(m.std()), 2),
                t_sobre_umbral_s=int(sobre.sum()), racha_sobre_umbral_s=mejor,
                cruces_umbral=int(np.abs(np.diff(sobre.astype(int))).sum()))


J_DB = 3.0          # margen mínimo que "justifica" un HO (taxonomía del banco, §15.6 del informe)
MISS_S = 2.0        # segundos seguidos con una celda ≥ J dB mejor sin traspasar → incompleto


def clase_general(esc, hos_abs, n, a3_nominal_cumplida):
    """Clase MRO coherente con el banco para cualquier perfil (también trazas):
    ping-pong  algún HO de vuelta tras el cual la celda destino nunca llega a ser ≥ J dB mejor (escalones: 2,75)
    incompleto hubo HO, pero luego otra celda fue ≥ J dB mejor ≥ MISS_S s y no se traspasó (rampa con 1 HO)
    correcto   hubo HO y nada de lo anterior
    tardío     0 HO aunque el margen nominal superó el umbral;  fallido  0 HO y nunca lo superó"""
    if n == 0:
        return "tardío" if a3_nominal_cumplida else "fallido"
    T = duracion(esc)
    tt = np.arange(0, T, 0.5)
    m = margen_nominal(esc, tt)
    # la vuelta se justifica si, durante la estadía que empieza, la celda destino llega a ser ≥ J dB mejor
    serv = 1
    lims = list(hos_abs) + [T]
    for k, t in enumerate(hos_abs):
        destino = 2 if serv == 1 else 1
        tramo = (tt >= t) & (tt < lims[k + 1])
        a_favor = (m[tramo] if destino == 2 else -m[tramo]).max() if tramo.any() else -99
        if k >= 1 and a_favor < J_DB:
            return "ping-pong"
        serv = destino
    # oportunidades perdidas después de cada HO
    serv_t = np.ones(len(tt), int)
    for t in hos_abs:
        serv_t[tt >= t] = 3 - serv_t[tt >= t]
    mejor_otra = np.where(serv_t == 1, m, -m) >= J_DB
    rach = 0
    for v in mejor_otra[tt > hos_abs[0]]:
        rach = rach + 1 if v else 0
        if rach * 0.5 >= MISS_S:
            return "incompleto"
    return "correcto"


def etiquetas(n, hos, a3_nominal_cumplida, clase):
    hos = list(hos)
    pp = sum(1 for i in range(1, len(hos)) if hos[i] - hos[i - 1] <= T_PP)
    return dict(n_ho=n, hubo_ho=int(n > 0), n_pp=pp, t_primer_ho_s=round(hos[0], 2) if hos else np.nan,
                clase_mro=clase,
                clase_demo=("ping-pong" if n > 1 else "correcto" if n == 1 else
                            "tardío" if a3_nominal_cumplida else "fallido"))


def _correr(tarea):
    rng = np.random.default_rng(tarea["semilla"])
    traza = tarea.pop("_traza", None)
    p = Params(dur_ho_s=0.06 if tarea["regimen"] == "nativo" else 0.218)
    esc = Escenario(a3_db=tarea["a3_db"], hys_db=tarea["hys_db"], ttt_ms=tarea["ttt_ms"],
                    perfil=tarea.get("perfil", "traza"), velocidad=tarea.get("velocidad", "medio"),
                    rrc_p50_ms=tarea["periodo_rrc_ms"], rrc_sigma_ln=tarea["sigma_ln"],
                    como_tanda1=tarea.get("como_tanda1", False), traza=traza, params=p)
    umbral = tarea["a3_db"] + tarea["hys_db"]
    f = features_margen(esc, umbral)
    n, hos = simular(esc, rng)
    clase = clase_general(esc, hos, n, f["t_sobre_umbral_s"] > 0)
    if traza is not None:
        hos = [h - tarea["t0_traza"] for h in hos]          # tiempo relativo al cambio real del teléfono
    return {**tarea, "umbral_db": umbral, "ttt_ef_s": round(tarea["ttt_ms"] * tarea["periodo_rrc_ms"] / 1000, 3),
            **f, **etiquetas(n, hos, f["t_sobre_umbral_s"] > 0, clase)}


def config_al_azar(rng):
    regimen = rng.choice(["nativo", "vm"])
    p50 = float(np.exp(rng.uniform(np.log(P50_MIN), np.log(P50_MAX))))
    return dict(a3_db=float(rng.choice(A3_DB)), hys_db=float(rng.choice(HYS_DB)),
                ttt_ms=int(rng.choice(TTT_SRS)), regimen=regimen, periodo_rrc_ms=round(p50, 2),
                sigma_ln=round(sigma_regimen(regimen, p50), 3))


def tareas_sintetico(n, semilla):
    rng = np.random.default_rng(semilla)
    out = []
    for i in range(n):
        perfil = rng.choice(["rampa", "escalones", "oscilante"], p=[0.35, 0.4, 0.25])
        out.append(dict(fuente="gemelo_sintetico", id=i, perfil=str(perfil),
                        velocidad=str(rng.choice(["lento", "medio", "rapido"])),
                        como_tanda1=bool(perfil == "rampa"), semilla=int(rng.integers(2**31)),
                        **config_al_azar(rng)))
    return out


def cargar_trazas(max_huecos=0.3, pre_s=3.0):
    """Ventanas del drive test → margen celda2(destino) − celda1(origen) en el tiempo.
    Supuesto (README del drive test §2.2): la vecina más fuerte es la otra celda del par."""
    v = pd.read_csv(DT / "trazas_margen_ventanas.csv")
    e = pd.read_csv(DT / "eventos_cambio_celda.csv").set_index("evento_id")
    trazas, filas = {}, []
    for eid, g in v.groupby("evento_id"):
        ev = e.loc[eid]
        if ev.interfrec == 1 or len(g) < 25:
            continue
        g = g.sort_values("t_rel_s")
        m = np.where(g.ecgi == ev.ecgi_origen, g.margen_db,
                     np.where(g.ecgi == ev.ecgi_destino, -g.margen_db, np.nan))
        if np.isnan(m).mean() > max_huecos:
            continue
        t = g.t_rel_s.to_numpy(float)
        ok = ~np.isnan(m)
        m = np.interp(t, t[ok], m[ok])
        # unos segundos quietos al principio (el gemelo arranca servido por la celda 1)
        tt = np.r_[t[0] - pre_s, t] - (t[0] - pre_s)
        mm = np.r_[m[0], m]
        trazas[eid] = (tt, mm, float(-t[0] + pre_s))   # t0 del cambio real
        filas.append(dict(evento_id=eid, recorrido=ev.recorrido, operador=ev.operador, modo=ev.modo,
                          vel_kmh=ev.vel_kmh, datos_activos=int(ev.datos_activos_pm3s),
                          ping_pong_real=int(ev.ping_pong), margen_antes_real_db=ev.margen_antes_db,
                          huecos_pct=round(100 * (1 - ok.mean()), 1)))
    return trazas, pd.DataFrame(filas)


def tareas_traza(por_traza, semilla):
    trazas, meta = cargar_trazas()
    rng = np.random.default_rng(semilla)
    out = []
    for r in meta.itertuples():
        tt, mm, t0 = trazas[r.evento_id]
        for k in range(por_traza):
            out.append(dict(fuente="gemelo_traza", id=f"{r.evento_id}_{k}", evento_id=r.evento_id,
                            recorrido=r.recorrido, modo=r.modo, vel_kmh=r.vel_kmh, perfil="traza",
                            t0_traza=t0, semilla=int(rng.integers(2**31)), _traza=(tt, mm),
                            **config_al_azar(rng)))
    return out, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("modo", choices=["sintetico", "traza"])
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--por-traza", type=int, default=24)
    ap.add_argument("--procesos", type=int, default=8)
    ap.add_argument("--semilla", type=int, default=0)
    a = ap.parse_args()
    (AQUI / "datos").mkdir(exist_ok=True)
    t = time.time()
    if a.modo == "sintetico":
        tareas = tareas_sintetico(a.n, a.semilla)
    else:
        tareas, meta = tareas_traza(a.por_traza, a.semilla)
        meta.to_csv(AQUI / "datos/trazas_usadas.csv", index=False)
        print(f"{len(meta)} trazas intrafrecuencia usables de 733 ventanas")
    with Pool(a.procesos) as pool:
        filas = pool.map(_correr, tareas, chunksize=16)
    df = pd.DataFrame(filas)
    ruta = AQUI / f"datos/gemelo_{a.modo}.csv"
    df.to_csv(ruta, index=False)
    print(f"{len(df)} corridas en {time.time() - t:.0f} s → {ruta}")
    print(df.groupby("regimen").hubo_ho.mean().round(3).to_string())
    print(df.clase_mro.value_counts().to_string())


if __name__ == "__main__":
    main()
