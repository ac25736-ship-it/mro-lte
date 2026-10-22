#!/usr/bin/env python3
"""Fase 6 — Análisis posteriores sobre el ML principal (desvíos declarados; docs/plan_validacion.md §8).

No reentrena en sentido metodológico: reconstruye el GB final y sus 200 réplicas bootstrap con los mismos datos,
hiperparámetros y semilla (ml_train.py, commit b1c9ce5), y verifica que reproducen exactamente
results/ml_recomendaciones.csv antes de usarlos.

1. ML-robusto (brazo exploratorio): mismo P90 de J (w = 0,25) y empate <= 0,01, pero el desempate es
   (i) mayor min(d_late, d_pp); (ii) mayor d_late; (iii) menor |offset - 3| + hys; (iv) TTT más cercano a 480.
2. Sensibilidad a w (sin correr nada): recomendación con w = 0,5 y w = 1, con el desempate principal y con el robusto.
   Los umbrales de las distancias se mantienen (P(tardío) >= 0,10; E[PP] >= 0,40) para que d_late y d_pp sean
   comparables entre w.

Salida: results/ml_robusto_y_w.csv
Uso: ml_robusto.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ml_train as m  # noqa: E402


def bootstrap_parts(e, cand):
    """Igual que ml_train.bootstrap, pero guarda P(tardío) y E[PP] por separado (misma secuencia aleatoria)."""
    rng = np.random.default_rng(m.SEED)
    groups = [g.index.to_numpy() for _, g in e.groupby(["speed_kmh", "edge"])]
    PL = {v: np.zeros((m.N_BOOT, len(cand))) for v in m.SPEEDS}
    PP = {v: np.zeros((m.N_BOOT, len(cand))) for v in m.SPEEDS}
    for b in range(m.N_BOOT):
        idx = np.concatenate([rng.choice(g, size=len(g), replace=True) for g in groups])
        mod = m.Model("GB").fit(e.loc[idx].reset_index(drop=True))
        for v in m.SPEEDS:
            PL[v][b], PP[v][b] = m.predict_pi(mod, cand, v)
    return PL, PP


def pick_robust(cand, score, d_late, d_pp):
    tie = np.flatnonzero(score <= score.min() + 0.01)
    key = lambda i: (-min(d_late[i], d_pp[i]), -d_late[i],  # noqa: E731
                     abs(cand.offset_db[i] - 3) + cand.hys_db[i], abs(cand.ttt_ms[i] - 480))
    return min(tie, key=key)


def main():
    e, cand = m.load(), m.candidates()
    model = m.Model("GB").fit(e)
    PL, PP = bootstrap_parts(e, cand)
    rec = pd.read_csv(m.ROOT / "results/ml_recomendaciones.csv")
    key = {(r.offset_db, r.hys_db, r.ttt_ms): i for i, r in enumerate(cand.itertuples())}
    rows = []
    for v in m.SPEEDS:
        pl, pp = m.predict_pi(model, cand, v)
        d_late, c_late, d_pp, c_pp = m.distances(cand, pl, pp)
        # verificación: reproduce el ML principal guardado
        for _, r in rec[rec.speed_kmh == v].iterrows():
            i = key[(float(r.offset_db), float(r.hys_db), int(r.ttt_ms))]
            p90 = np.quantile(PL[v][:, i] + m.W * PP[v][:, i], 0.9)
            assert abs(pl[i] - r.p_late) < 5e-4 and abs(pp[i] - r.e_pp) < 5e-4 and abs(p90 - r.J_p90) < 5e-4, \
                f"no reproduce {v} {r.config}"
        for w in (0.25, 0.5, 1.0):
            p90 = np.quantile(PL[v] + w * PP[v], 0.9, axis=0)
            for rule, f in (("principal", m.pick), ("robusto", pick_robust)):
                i = f(cand, p90, d_late, d_pp)
                rows.append(dict(speed_kmh=v, w=w, desempate=rule, offset_db=cand.offset_db[i], hys_db=cand.hys_db[i],
                                 ttt_ms=cand.ttt_ms[i], margen_db=cand.margen_db[i], J_p90=p90[i], p_late=pl[i],
                                 e_pp=pp[i], d_late=d_late[i], d_late_censurada=c_late[i], d_pp=d_pp[i],
                                 d_pp_censurada=c_pp[i], n_empate=int((p90 <= p90.min() + 0.01).sum())))
    out = pd.DataFrame(rows)
    ml = out[(out.w == 0.25) & (out.desempate == "principal")]
    for _, r in ml.iterrows():  # el principal con w = 0,25 debe ser el congelado
        g = rec[(rec.speed_kmh == r.speed_kmh) & (rec.config == "ML")].iloc[0]
        assert (r.offset_db, r.hys_db, r.ttt_ms) == (g.offset_db, g.hys_db, g.ttt_ms)
    out.to_csv(m.ROOT / "results/ml_robusto_y_w.csv", index=False, float_format="%.4f")
    print("reproducción del ML principal: OK")
    print(out.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
