#!/usr/bin/env python3
"""Fase 4 · compara las corridas srsRAN (perfil traza) con el gemelo.

    python3 analizar.py   → resultados/comparacion.csv, resultados/resumen.json

Por corrida: HO reales (dataset.csv, éxitos) y sus instantes, RRC p50/p90 medido en ue.log durante el movimiento,
clase MRO real (clase_general con los HO reales) y predicción del gemelo con las ganancias aplicadas de verdad
(ganancias.csv) y el RRC medido: 20 semillas, mayoría de n_ho, P(hubo HO), clase más frecuente.
"""
import csv
import gzip
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parent.parent.parent   # raíz del repo
sys.path.insert(0, str(REPO / "gemelo"))
from gemelo import Escenario, Params, simular  # noqa: E402
from generar import clase_general, features_margen  # noqa: E402

COMP = 0.907
SEMILLAS = 20
RE_CALC = re.compile(r"^(\S+) .*MEAS:\s+Calculating trigger for MeasId=")
RE_NOMBRE = re.compile(r"a3-(\d+)_hys-(\d+)_ttt-(\d+)_tra-(.+)$")


def ts(s):
    return datetime.fromisoformat(s).timestamp()


def leer_corrida(d, con_iv=False):
    vivo = [l.split(",") for l in (d / "ganancias_vivo.csv").read_text().splitlines()[1:]]
    t_cal = next(ts(p[0]) for p in vivo if p[1] == "calentamiento")
    t_mov = next(ts(p[0]) for p in vivo if p[1] == "movimiento")
    t_fin = next((ts(p[0]) for p in vivo if p[1] == "cierre"), None)
    g = [(ts(p[0]) - t_cal, float(p[2]), float(p[3])) for p in vivo if p[1] == "ganancia"]
    t = np.array([x[0] for x in g])
    m = COMP * 20 * np.log10(np.array([x[2] for x in g]) / np.array([x[1] for x in g]))
    # el banco mantiene cada ganancia hasta la siguiente: escalones, no interpolación lineal
    te = np.r_[np.c_[t[1:] - 1e-3, t[1:]].ravel(), t_fin - t_cal]
    me = np.r_[np.c_[m[:-1], m[1:]].ravel(), m[-1]]
    traza = (np.r_[t[0], te], np.r_[m[0], me])
    hos = []
    if (d / "dataset.csv").exists():
        with open(d / "dataset.csv", newline="") as f:
            for r in csv.DictReader(f):
                # solo HO antes del cierre: al cerrar se retiraba la carga y el UE traspasaba al vuelo (artefacto)
                if r.get("t_exito") and ts(r["t_exito"]) <= t_fin:
                    hos.append(ts(r["t_exito"]) - t_cal)
    calc = []
    log = d / "ue.log"
    abrir = open
    if not log.exists():
        log, abrir = d / "ue.log.gz", gzip.open
    with abrir(log, "rt", errors="replace") as f:
        for linea in f:
            mm = RE_CALC.match(linea)
            if mm:
                x = ts(mm.group(1))
                if t_mov <= x <= t_fin:
                    calc.append(x)
    iv = np.diff(sorted(set(calc))) * 1000
    iv = iv[iv > 0]
    if con_iv:
        return traza, sorted(hos), float(np.median(iv)), float(np.percentile(iv, 90)), iv
    return traza, sorted(hos), float(np.median(iv)), float(np.percentile(iv, 90))


def main():
    filas = []
    for d in sorted(AQUI.glob("runs/*/[0-9][0-9][0-9]_*")):
        mn = RE_NOMBRE.search(d.name)
        if not mn or not (d / "ganancias_vivo.csv").exists():
            continue
        a3, hys, ttt = int(mn.group(1)) / 2, int(mn.group(2)) / 2, int(mn.group(3))
        carga = d.parent.name.split("_")[0]
        try:
            traza, hos, p50, p90 = leer_corrida(d)
        except (StopIteration, ValueError, FileNotFoundError) as e:
            print(f"{d.name}: no se pudo leer ({e})")
            continue
        sigma = max(0.05, np.log(p90 / p50) / 1.2816)
        esc = Escenario(a3_db=a3, hys_db=hys, ttt_ms=ttt, perfil="traza", velocidad="medio", rrc_p50_ms=p50,
                        rrc_sigma_ln=sigma, traza=traza, params=Params(dur_ho_s=0.06))
        f = features_margen(esc, a3 + hys)
        sobre = f["t_sobre_umbral_s"] > 0
        clase_real = clase_general(esc, hos, len(hos), sobre)
        sims = [simular(esc, np.random.default_rng(s)) for s in range(SEMILLAS)]
        n_sim = np.array([n for n, _ in sims])
        clases = pd.Series([clase_general(esc, h, n, sobre) for n, h in sims])
        t1 = [h[0] for n, h in sims if n]
        filas.append(dict(carga=carga, evento=mn.group(4), cfg=f"{a3}/{hys}/{ttt}", rrc_p50_ms=round(p50, 2),
                          rrc_p90_ms=round(p90, 2), n_ho_real=len(hos), n_ho_gemelo=int(np.bincount(n_sim).argmax()),
                          p_ho_gemelo=float((n_sim > 0).mean()), clase_real=clase_real,
                          clase_gemelo=clases.mode()[0], p_clase_real_gemelo=float((clases == clase_real).mean()),
                          t_ho1_real=round(hos[0], 2) if hos else np.nan,
                          t_ho1_gemelo=round(float(np.median(t1)), 2) if t1 else np.nan))
    df = pd.DataFrame(filas)
    (AQUI / "resultados").mkdir(exist_ok=True)
    df.to_csv(AQUI / "resultados/comparacion.csv", index=False)
    print(df.to_string(index=False))
    ok = lambda a, b: float((a == b).mean())  # noqa: E731
    res = dict(n=len(df), acuerdo_hubo_ho=ok(df.n_ho_real > 0, df.p_ho_gemelo >= 0.5),
               acuerdo_n_ho=ok(df.n_ho_real, df.n_ho_gemelo), acuerdo_clase=ok(df.clase_real, df.clase_gemelo),
               err_t_ho1_s_mediana=float((df.t_ho1_gemelo - df.t_ho1_real).abs().median()),
               por_carga={c: dict(n=len(g), rrc_p50=float(g.rrc_p50_ms.median()),
                                  acuerdo_hubo_ho=ok(g.n_ho_real > 0, g.p_ho_gemelo >= 0.5),
                                  acuerdo_clase=ok(g.clase_real, g.clase_gemelo)) for c, g in df.groupby("carga")})
    json.dump(res, open(AQUI / "resultados/resumen.json", "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
