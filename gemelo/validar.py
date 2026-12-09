#!/usr/bin/env python3
"""Compara el gemelo con todas las corridas reales que tenemos.

    python3 validar.py [--semillas 10] [--procesos 8] [--param clave=valor ...]

Fuentes (cada fila = una corrida real):
  vm_tanda1, vm_rampa_limpia  rampa --como-tanda1, VM, p50 y p90 del RRC medidos
  vm_tanda2                   escalones, VM, 162 corridas (p90 solo en las 96 de carga_escenarios; resto imputado)
  nat_intra                   16 escalones medio en el nativo (srsEPC), RRC 1,06 ms
  nat_demo                    corridas de la demo nativa que califican (escalones medio, S1, carga cgroup)

Criterio de aceptación (SIGUIENTES_PASOS §3): acuerdo en hubo_ho ≥ 95 % sobre VM + nativo.
Escribe resultados/validacion.csv (una fila por corrida) y resultados/resumen_validacion.json.
"""
import zlib
import argparse
import json
import re
from multiprocessing import Pool
import os
from pathlib import Path

import numpy as np
import pandas as pd

from gemelo import Escenario, Params, simular, sigma_desde_p90

AQUI = Path(__file__).resolve().parent
# Datos reales (CSV de data/ del repo); se puede apuntar a otra copia con G11_DATOS.
PAQ = Path(os.environ.get("G11_DATOS") or AQUI.parent / "data")
RE_N = re.compile(r"a3-(\d+)_hys-(\d+)_ttt-(\d+)_(lento|medio|rapido)")


def cfg(nombre):
    m = RE_N.match(nombre)
    return int(m[1]) / 2, int(m[2]) / 2, int(m[3]), m[4]


def cargar():
    filas = []
    for carpeta, fuente in (("tanda1", "vm_tanda1"), ("rampa_limpia", "vm_rampa_limpia")):
        d = pd.read_csv(PAQ / f"vm/{carpeta}/carga_escenarios.csv")
        for r in d.itertuples():
            a3, hys, ttt, vel = cfg(r.escenario)
            filas.append(dict(fuente=fuente, escenario=r.escenario, perfil="rampa", como_tanda1=True,
                              a3=a3, hys=hys, ttt=ttt, vel=vel, p50=r.periodo_rrc_ms,
                              p90=r.periodo_rrc_p90_ms, ho_real=r.handovers, dur_ho=0.218,
                              media=r.duracion_s * 1000 / max(r.llamadas_rrc, 1)))
    ce = pd.read_csv(PAQ / "vm/tanda2/carga_escenarios.csv")
    p90_de = {(r.id, round(r.periodo_rrc_ms, 2)): r.periodo_rrc_p90_ms for r in ce.itertuples()}
    media_de = {(r.id, round(r.periodo_rrc_ms, 2)): r.duracion_s * 1000 / max(r.llamadas_rrc, 1)
                for r in ce.itertuples()}
    for r in pd.read_csv(PAQ / "vm/tanda2/corridas.csv").itertuples():
        a3, hys, ttt, vel = cfg(r.escenario)
        filas.append(dict(fuente="vm_tanda2", escenario=r.escenario, perfil="escalones", como_tanda1=False,
                          a3=a3, hys=hys, ttt=ttt, vel=vel, p50=r.periodo_rrc_ms,
                          p90=p90_de.get((r.id, round(r.periodo_rrc_ms, 2)), np.nan),
                          media=media_de.get((r.id, round(r.periodo_rrc_ms, 2)), np.nan),
                          ho_real=r.handovers, dur_ho=0.218))
    for r in pd.read_csv(PAQ / "nativo_intra/comparacion.csv").itertuples():
        a3, hys, ttt, vel = cfg(r.nombre)
        filas.append(dict(fuente="nat_intra", escenario=r.nombre, perfil="escalones", como_tanda1=False,
                          a3=a3, hys=hys, ttt=ttt, vel=vel, p50=r.rrc_ms, p90=np.nan,
                          ho_real=r.nativo_intra, dur_ho=0.060))
    h = pd.read_csv(PAQ / "historial_corridas.csv")
    h = h[h.califica == True]
    for r in h.itertuples():
        # en modo "calentamiento" el RRC del movimiento es el sellado (desde carga+3 s)
        p50 = r.rrc_sellado_ms if r.carga_desde == "calentamiento" else r.rrc_final_ms
        filas.append(dict(fuente="nat_demo", escenario=r.run, perfil="escalones", como_tanda1=False,
                          a3=r.a3_db, hys=r.hys_db, ttt=int(r.ttt_ms), vel="medio", p50=p50, p90=np.nan,
                          ho_real=int(r.ho), dur_ho=0.059))
    df = pd.DataFrame(filas)
    if "media" not in df:
        df["media"] = np.nan

    # dispersión del intervalo RRC: medida si hay p90; si no, regresión ln(sigma) ~ ln(p50) en la VM
    df["sigma"] = [sigma_desde_p90(a, b) if b == b else np.nan for a, b in zip(df.p50, df.p90)]
    vm = df[df.sigma > 0]
    k = np.polyfit(np.log(vm.p50), np.log(vm.sigma), 1)
    imp = np.exp(np.polyval(k, np.log(df.p50)))
    es_vm = df.fuente.str.startswith("vm")
    df.loc[es_vm & df.sigma.isna(), "sigma"] = imp[es_vm & df.sigma.isna()]
    df["sigma_imputada"] = df.p90.isna()
    df["carga_medida"] = df.p90.notna() | df.fuente.str.startswith("nat")
    return df, k


def sigma_por_media(df, f):
    """Dispersión lognormal que reproduce la media real del intervalo (× f, corrige el tiempo sin conexión)."""
    m = df.media * f
    s = np.sqrt(np.clip(2 * np.log(m / df.p50), 0, None))
    out = df.sigma.copy()
    ok = m.notna() & (m > df.p50)
    out[ok] = s[ok]
    return out


def _una(args):
    fila, params, semillas, sigma_nativo = args
    p = Params(**{**params, "dur_ho_s": fila["dur_ho"]})
    sig = fila["sigma"] if fila["sigma"] == fila["sigma"] else sigma_nativo
    e = Escenario(a3_db=fila["a3"], hys_db=fila["hys"], ttt_ms=fila["ttt"], perfil=fila["perfil"],
                  velocidad=fila["vel"], rrc_p50_ms=fila["p50"], rrc_sigma_ln=sig,
                  como_tanda1=fila["como_tanda1"], params=p)
    rng = np.random.default_rng(zlib.crc32(f"{fila['escenario']}|{fila['fuente']}|{fila['p50']}".encode()))
    n = [simular(e, rng)[0] for _ in range(semillas)]
    return np.mean(n), np.mean(np.array(n) > 0), int(np.median(n))


def validar(df, params, semillas=10, procesos=8, sigma_nativo=0.05):
    tareas = [(f, params, semillas, sigma_nativo) for f in df.to_dict("records")]
    with Pool(procesos) as pool:
        res = pool.map(_una, tareas, chunksize=4)
    out = df.copy()
    out["ho_sim_media"], out["p_ho_sim"], out["ho_sim_mediana"] = zip(*res)
    out["hubo_real"] = (out.ho_real > 0).astype(int)
    out["hubo_sim"] = (out.p_ho_sim >= 0.5).astype(int)
    out["acuerdo"] = (out.hubo_real == out.hubo_sim).astype(int)
    out["ho_exacto"] = (out.ho_real == out.ho_sim_mediana).astype(int)
    return out


def resumen(out):
    g = out.groupby("fuente").agg(n=("acuerdo", "size"), acuerdo_hubo_ho=("acuerdo", "mean"),
                                  ho_exacto=("ho_exacto", "mean"),
                                  err_abs_ho=("ho_real", lambda s: np.nan))
    g["err_abs_ho"] = out.assign(e=(out.ho_real - out.ho_sim_media).abs()).groupby("fuente").e.mean()
    total = dict(n=len(out), acuerdo_hubo_ho=out.acuerdo.mean(), ho_exacto=out.ho_exacto.mean(),
                 err_abs_ho=(out.ho_real - out.ho_sim_media).abs().mean())
    return g, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--semillas", type=int, default=10)
    ap.add_argument("--procesos", type=int, default=8)
    ap.add_argument("--sigma-nativo", type=float, default=0.36)   # medido en ue.log de la demo
    ap.add_argument("--param", nargs="*", default=[], help="clave=valor de Params")
    ap.add_argument("--media-f", type=float, default=None,
                    help="si se da, sigma sale de la media real del intervalo × f (donde la haya)")
    a = ap.parse_args()
    params = {k: float(v) for k, v in (x.split("=") for x in a.param)}
    df, k = cargar()
    print(f"{len(df)} corridas · ln(sigma) = {k[0]:.3f}·ln(p50) + {k[1]:.3f} (imputación)")
    if a.media_f is not None:
        df["sigma"] = sigma_por_media(df, a.media_f)
    out = validar(df, params, a.semillas, a.procesos, a.sigma_nativo)
    g, total = resumen(out)
    m = out[out.carga_medida]
    print(f"con carga medida (p90 o nativo): n={len(m)} acuerdo={m.acuerdo.mean():.3f}")
    print(g.round(3).to_string())
    print("TOTAL", {kk: round(v, 3) for kk, v in total.items()})
    (AQUI / "resultados").mkdir(exist_ok=True)
    out.to_csv(AQUI / "resultados/validacion.csv", index=False)
    json.dump({"params": params, "sigma_nativo": a.sigma_nativo, "semillas": a.semillas, "media_f": a.media_f,
               "acuerdo_carga_medida": m.acuerdo.mean(), "n_carga_medida": len(m),
               "por_fuente": g.round(4).to_dict("index"), "total": total},
              open(AQUI / "resultados/resumen_validacion.json", "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
