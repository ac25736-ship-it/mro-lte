#!/usr/bin/env python3
"""Calibración del gemelo con las corridas srsRAN nativas con carga cgroup (fase 4 y 4 B, 92 corridas).

    python3 calibrar_cgroup.py [--semillas 12 --procesos 10]   → resultados/calib_cgroup.csv

El intervalo RRC con cgroup es cuantizado (ráfagas de ~1 ms + múltiplos del periodo del cgroup), no lognormal.
Variantes del modelo de evaluaciones RRC:
  lognormal  el de siempre (p50, σ desde p90)
  iid        remuestreo iid de los intervalos medidos en esa corrida
  bloque50 / bloque200   remuestreo en bloques contiguos (conserva las ráfagas)
× vecina_por_rrc (muestra de vecina cada 0,2 s + k × p50).
Mitades: calibración = corridas con índice par; validación = impar (orden fijo por ruta).
"""
import argparse
import pickle
import sys
from multiprocessing import Pool
import os
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
REPO = Path(__file__).resolve().parent.parent
# Carpeta con fase4/ y fase4b/ (sus runs/ con los ue.log.gz NO están en el repo: solo en la máquina del banco).
G11 = Path(os.environ.get("G11_FASES") or REPO / "controlador" / "validacion_banco")
sys.path.insert(0, str(G11 / "fase4"))
from analizar import leer_corrida  # noqa: E402
from gemelo import Escenario, Params, simular  # noqa: E402

import re  # noqa: E402

RE = re.compile(r"a3-(\d+)_hys-(\d+)_ttt-(\d+)_")
VARIANTES = {"lognormal": None, "iid": 0, "bloque50": 50, "bloque200": 200}
VECINA = [100.0, 140.0, 170.0, 220.0, 300.0]
# --retrasos: modelo con latencias medidas (medir_retraso.py); (lat_vecina, serv, lat_serv) × p50
RETRASOS = {"sin": (0, 0, 0), "solo_vecina68": (68, 0, 0), "medido": (68, 18, 15),
            "medido_lat50": (50, 18, 15), "medido_lat85": (85, 18, 15), "medido_serv_x0.5": (68, 9, 8)}
CACHE = AQUI / "datos/corridas_cgroup.pkl"


def cargar():
    if CACHE.exists():
        return pickle.load(open(CACHE, "rb"))
    out = []
    for base in (G11 / "fase4/runs", G11 / "fase4b/runs"):
        for d in sorted(base.glob("*/[0-9][0-9][0-9]_*")):
            m = RE.search(d.name)
            if not m or not (d / "ganancias_vivo.csv").exists():
                continue
            traza, hos, p50, p90, iv = leer_corrida(d, con_iv=True)
            out.append(dict(ruta=str(d.relative_to(G11)), carga=d.parent.name.split("_")[0],
                            a3=int(m.group(1)) / 2, hys=int(m.group(2)) / 2, ttt=int(m.group(3)),
                            traza=traza, hos=hos, p50=p50, p90=p90, iv=iv.astype(np.float32)))
    pickle.dump(out, open(CACHE, "wb"))
    return out


def _uno(args):
    r, var, vec, semillas = args[:4]
    lv, sp, ls = RETRASOS[args[4]] if len(args) > 4 else (0, 0, 0)
    bloque = VARIANTES[var]
    sigma = max(0.05, np.log(r["p90"] / r["p50"]) / 1.2816)
    esc = Escenario(a3_db=r["a3"], hys_db=r["hys"], ttt_ms=r["ttt"], perfil="traza", rrc_p50_ms=r["p50"],
                    rrc_sigma_ln=sigma, traza=r["traza"], params=Params(dur_ho_s=0.06, vecina_por_rrc=vec, lat_vecina_por_rrc=lv,
                                                 serv_por_rrc=sp, lat_serv_por_rrc=ls),
                    rrc_iv_ms=None if bloque is None else r["iv"], rrc_bloque=bloque or 0)
    n = np.array([simular(esc, np.random.default_rng(s))[0] for s in range(semillas)])
    real = len(r["hos"])
    return dict(ruta=r["ruta"], carga=r["carga"], variante=var if len(args) == 4 else args[4],
                vecina_por_rrc=vec, n_real=real,
                p_ho=float((n > 0).mean()), n_moda=int(np.bincount(n).argmax()),
                ok_hubo=int((real > 0) == ((n > 0).mean() >= 0.5)), ok_n=int(real == np.bincount(n).argmax()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--semillas", type=int, default=12)
    ap.add_argument("--procesos", type=int, default=10)
    ap.add_argument("--retrasos", action="store_true", help="compara modelos de retraso (vecina_por_rrc 170, lognormal)")
    a = ap.parse_args()
    corridas = cargar()
    for i, r in enumerate(corridas):
        r["mitad"] = "calib" if i % 2 == 0 else "valid"
    print(f"{len(corridas)} corridas")
    if a.retrasos:
        tareas = [(r, "lognormal", 170.0, a.semillas, m) for r in corridas for m in RETRASOS]
    else:
        tareas = [(r, v, k, a.semillas) for r in corridas for v in VARIANTES for k in VECINA]
    with Pool(a.procesos) as pool:
        filas = pool.map(_uno, tareas, chunksize=4)
    df = pd.DataFrame(filas)
    df["mitad"] = df.ruta.map({r["ruta"]: r["mitad"] for r in corridas})
    df.to_csv(AQUI / ("resultados/calib_retrasos.csv" if a.retrasos else "resultados/calib_cgroup.csv"), index=False)
    con_carga = df[df.carga != "ninguna"]
    t = con_carga.pivot_table(index=["variante", "vecina_por_rrc"], columns="mitad", values=["ok_hubo", "ok_n"],
                              aggfunc="mean").round(3)
    t[("ok_hubo", "todas92")] = df.groupby(["variante", "vecina_por_rrc"]).ok_hubo.mean().round(3)
    print("con carga (media + alta):\n" + t.to_string())
    if a.retrasos:
        print(df.pivot_table(index="variante", columns="carga", values=["ok_hubo", "ok_n"], aggfunc="mean")
              .round(3).to_string())


if __name__ == "__main__":
    main()
