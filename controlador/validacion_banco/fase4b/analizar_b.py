#!/usr/bin/env python3
"""Fase 4 B · banco vs gemelo y comparación de políticas en los perfiles del banco.

    python3 analizar_b.py   → resultados/comparacion.csv, politicas.csv, resumen.json

Igual que ../fase4/analizar.py: el gemelo usa las ganancias aplicadas (escalones) y el RRC medido en el
movimiento; solo cuentan los HO antes del cierre. Clase MRO con la regla general (gemelo/generar.py:clase_general).
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "fase4"))   # correr.py / analizar.py de la fase 4
from analizar import leer_corrida, Escenario, Params, simular, clase_general, features_margen, SEMILLAS  # noqa: E402

RE = re.compile(r"a3-(\d+)_hys-(\d+)_ttt-(\d+)_(lento|medio|rapido)")


def main():
    filas = []
    for d in sorted(AQUI.glob("runs/*/[0-9][0-9][0-9]_*")):
        mn = RE.search(d.name)
        if not mn or not (d / "ganancias_vivo.csv").exists():
            continue
        carga, perfil, _ = d.parent.name.split("_")
        a3, hys, ttt = int(mn.group(1)) / 2, int(mn.group(2)) / 2, int(mn.group(3))
        try:
            traza, hos, p50, p90 = leer_corrida(d)
        except (StopIteration, ValueError, FileNotFoundError) as e:
            print(f"{d}: no se pudo leer ({e})")
            continue
        sigma = max(0.05, np.log(p90 / p50) / 1.2816)
        esc = Escenario(a3_db=a3, hys_db=hys, ttt_ms=ttt, perfil="traza", velocidad=mn.group(4), rrc_p50_ms=p50,
                        rrc_sigma_ln=sigma, traza=traza, params=Params(dur_ho_s=0.06))
        sobre = features_margen(esc, a3 + hys)["t_sobre_umbral_s"] > 0
        clase_real = clase_general(esc, hos, len(hos), sobre)
        sims = [simular(esc, np.random.default_rng(s)) for s in range(SEMILLAS)]
        n_sim = np.array([n for n, _ in sims])
        clases = pd.Series([clase_general(esc, h, n, sobre) for n, h in sims])
        filas.append(dict(carga=carga, perfil=perfil, velocidad=mn.group(4), a3_db=a3, hys_db=hys, ttt_ms=ttt,
                          cfg_rr=f"{int(mn.group(1))}:{int(mn.group(2))}:{ttt}", rrc_p50_ms=round(p50, 2),
                          rrc_p90_ms=round(p90, 2), n_ho_real=len(hos),
                          n_ho_gemelo=int(np.bincount(n_sim).argmax()), p_ho_gemelo=float((n_sim > 0).mean()),
                          clase_real=clase_real, clase_gemelo=clases.mode()[0],
                          p_clase_real_gemelo=float((clases == clase_real).mean())))
    df = pd.DataFrame(filas)
    (AQUI / "resultados").mkdir(exist_ok=True)
    df.to_csv(AQUI / "resultados/comparacion.csv", index=False)
    ok = lambda a, b: round(float((a == b).mean()), 3)  # noqa: E731
    gem = {k: dict(n=len(g), rrc_p50=float(g.rrc_p50_ms.median()), hubo_ho=ok(g.n_ho_real > 0, g.p_ho_gemelo >= 0.5),
                   n_ho=ok(g.n_ho_real, g.n_ho_gemelo), clase=ok(g.clase_real, g.clase_gemelo))
           for k, g in [("total", df)] + list(df.groupby("carga")) + list(df.groupby("perfil"))}
    plan = pd.read_csv(AQUI / "plan.csv")
    m = plan.merge(df[["perfil", "velocidad", "carga", "cfg_rr", "clase_real", "n_ho_real", "rrc_p50_ms"]],
                   on=["perfil", "velocidad", "carga", "cfg_rr"], how="left")
    m.to_csv(AQUI / "resultados/politicas.csv", index=False)
    m["correcto"] = (m.clase_real == "correcto").astype(float)
    m.loc[m.clase_real.isna(), "correcto"] = np.nan
    pol = {"total": m.groupby("politica").correcto.mean().round(3).to_dict()}
    for col in ("carga", "perfil"):
        pol[col] = m.pivot_table(index=col, columns="politica", values="correcto", aggfunc="mean").round(3).to_dict()
    tabla = m.pivot_table(index=["perfil", "velocidad", "carga"], columns="politica", values="clase_real",
                          aggfunc="first")
    print(df.to_string(index=False))
    print("\n" + tabla.to_string())
    res = dict(gemelo_vs_banco=gem, politicas_correcto=pol, n_corridas=len(df))
    json.dump(res, open(AQUI / "resultados/resumen.json", "w"), indent=1, ensure_ascii=False)
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
