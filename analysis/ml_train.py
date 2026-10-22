#!/usr/bin/env python3
"""Fase 6 — ML de MRO: selección de modelo, recomendación por velocidad y distancias a los bordes
(docs/plan_validacion.md §2.2; hiperparámetros fijos, sin búsqueda).

Datos: data/dataset_edges.csv (un borde por fila).
  y_late = 1 si hubo un fallo (tardío/prematuro/celda equivocada) en el borde; y_pp = PP con T_pp = 1 s.
Modelos: GLM (logístico + Poisson, L2), GB con monotonía (margen y TTT), RF. Selección por CV dejando una velocidad
fuera con L = log-loss(y_late) + W * devianza de Poisson(y_pp); empate < 1 % -> GLM < GB < RF; el modelo final debe ser
monótono (≤ 5 % de pares vecinos violados).
Recomendación: argmin del P90 de J = Σ π·[P(tardío) + W·E[PP]] sobre 200 réplicas bootstrap (estratificadas por
velocidad e índice de borde), en 637 candidatos válidos del IE.

Salidas: results/ml_cv.csv, results/ml_recomendaciones.csv, results/figs/ml_mapa_j.png
Uso: ml_train.py
"""
import itertools
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.ensemble import (HistGradientBoostingClassifier, HistGradientBoostingRegressor,  # noqa: E402
                              RandomForestClassifier, RandomForestRegressor)
from sklearn.linear_model import LogisticRegression, PoissonRegressor  # noqa: E402
from sklearn.metrics import log_loss, mean_poisson_deviance  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SEED, W, N_BOOT = 20261021, 0.25, 200
UMBRAL_HOF, UMBRAL_PP = 0.10, 0.40
ORDER = ["GLM", "GB", "RF"]
OFFSETS = np.arange(0, 6.01, 0.5)
HYS = np.arange(0, 3.01, 0.5)
TTTS = [128, 160, 256, 320, 480, 512, 640]
SPEEDS = [3, 30, 45, 60]
PI = {3: {0: 1.0}, 30: {0: 1 / 3, 1: 2 / 3}, 45: {0: 1 / 3, 1: 2 / 3}, 60: {0: 1 / 3, 1: 2 / 3}}
REFS = {"DEF": {v: (3, 0, 480) for v in SPEEDS},
        "RULE-mal": {3: (6, 0, 480), 30: (4, 1, 480), 45: (4, 1, 480), 60: (4, 1, 480)},
        "RULE-def": {v: (2, 1, 480) for v in SPEEDS},
        "REF-SS": {3: (3, 0, 480), 30: (3, 0, 320), 45: (3, 0, 320), 60: (3, 0, 256)},
        "OG1": {v: (3.5, 0.5, 320) for v in SPEEDS},
        "OG2": {v: (1, 1.5, 160) for v in SPEEDS}}


def features(df, kind):
    """df con offset_db, hys_db, ttt_ms, speed_kmh, s1. GLM: estandarizado con log(v) e interacciones."""
    m = df.offset_db + df.hys_db
    if kind == "GLM":
        lv = np.log(df.speed_kmh)
        return np.column_stack([m, df.offset_db, df.ttt_ms, lv, df.s1, m * lv, df.ttt_ms * lv])
    return np.column_stack([m, df.offset_db, df.hys_db, df.ttt_ms, df.speed_kmh, df.s1])


def make(kind, n):
    if kind == "GLM":
        return (make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=5000)),
                make_pipeline(StandardScaler(), PoissonRegressor(alpha=1 / n, max_iter=5000)))
    if kind == "GB":
        gb = dict(max_iter=200, learning_rate=0.05, max_depth=3, min_samples_leaf=20, l2_regularization=1.0,
                  random_state=SEED)
        return (HistGradientBoostingClassifier(monotonic_cst=[1, 0, 0, 1, 0, 0], **gb),
                HistGradientBoostingRegressor(loss="poisson", monotonic_cst=[-1, 0, 0, -1, 0, 0], **gb))
    rf = dict(n_estimators=500, min_samples_leaf=5, random_state=SEED, n_jobs=-1)
    return RandomForestClassifier(**rf), RandomForestRegressor(criterion="poisson", **rf)


class Model:
    def __init__(self, kind):
        self.kind = kind

    def fit(self, df):
        self.clf, self.reg = make(self.kind, len(df))
        X = features(df, self.kind)
        self.clf.fit(X, df.y_late)
        self.reg.fit(X, df.y_pp)
        return self

    def predict(self, df):
        X = features(df, self.kind)
        return self.clf.predict_proba(X)[:, 1], np.clip(self.reg.predict(X), 1e-9, None)


def load():
    e = pd.read_csv(ROOT / "data/dataset_edges.csv")
    e["y_late"] = ((e.n_late + e.n_early + e.n_wrong) > 0).astype(int)
    e["y_pp"] = e.n_pp_1s
    e["s1"] = (e.edge_type == "s1").astype(int)
    return e


def cv(e):
    rows = []
    for kind in ORDER:
        for v in sorted(e.speed_kmh.unique()):
            tr, te = e[e.speed_kmh != v], e[e.speed_kmh == v]
            p, mu = Model(kind).fit(tr).predict(te)
            ll = log_loss(te.y_late, np.clip(p, 1e-6, 1 - 1e-6), labels=[0, 1])
            dev = mean_poisson_deviance(te.y_pp, mu)
            rows.append(dict(modelo=kind, velocidad_fuera=v, n=len(te), logloss_late=ll, dev_pp=dev, L=ll + W * dev))
    return pd.DataFrame(rows)


def candidates():
    c = pd.DataFrame(list(itertools.product(OFFSETS, HYS, TTTS)), columns=["offset_db", "hys_db", "ttt_ms"])
    c["margen_db"] = c.offset_db + c.hys_db
    return c


def predict_pi(model, cand, v):
    """P(tardío) y E[PP] ponderados por la mezcla de bordes π_v."""
    pl, pp = np.zeros(len(cand)), np.zeros(len(cand))
    for s1, w in PI[v].items():
        p, mu = model.predict(cand.assign(speed_kmh=v, s1=s1))
        pl += w * p
        pp += w * mu
    return pl, pp


def monotonic_violations(model, cand):
    """Fracción de pares vecinos (+0,5 dB de offset o de hys, o siguiente TTT) que violan la monotonía."""
    key = {(r.offset_db, r.hys_db, r.ttt_ms): i for i, r in enumerate(cand.itertuples())}
    bad = tot = 0
    for v in SPEEDS:
        for s1 in PI[v]:
            p, mu = model.predict(cand.assign(speed_kmh=v, s1=s1))
            for (o, h, t), i in key.items():
                for nb in ((o + 0.5, h, t), (o, h + 0.5, t),
                           (o, h, TTTS[TTTS.index(t) + 1] if t != TTTS[-1] else None)):
                    j = key.get(nb)
                    if j is None:
                        continue
                    tot += 1
                    bad += (p[j] < p[i] - 1e-6) or (mu[j] > mu[i] + 1e-6)
    return bad / tot


def distances(cand, pl, pp):
    """d_late y d_pp de cada candidato (predicción media, mismo TTT); censuradas si no hay borde en el rango."""
    d_late, c_late, d_pp, c_pp = (np.zeros(len(cand)), np.zeros(len(cand), bool),
                                  np.zeros(len(cand)), np.zeros(len(cand), bool))
    for t in TTTS:
        idx = cand.ttt_ms == t
        m = cand.margen_db[idx]
        late_m = m[pl[idx] >= UMBRAL_HOF]
        pp_m = m[pp[idx] >= UMBRAL_PP]
        if len(late_m):
            d_late[idx] = late_m.min() - m
        else:
            d_late[idx], c_late[idx] = 9 - m, True
        if len(pp_m):
            d_pp[idx] = m - pp_m.max()
        else:
            d_pp[idx], c_pp[idx] = m, True
    return d_late, c_late, d_pp, c_pp


def pick(cand, score, d_late, d_pp):
    """argmin de score con empate ≤ 0,01; desempate: mayor d_late, mayor d_pp, menor |o−3|+|h|, TTT más cercano a 480."""
    tie = np.flatnonzero(score <= score.min() + 0.01)
    key = lambda i: (-d_late[i], -d_pp[i], abs(cand.offset_db[i] - 3) + cand.hys_db[i],  # noqa: E731
                     abs(cand.ttt_ms[i] - 480))
    return min(tie, key=key)


def bootstrap(e, kind, cand):
    rng = np.random.default_rng(SEED)
    groups = [g.index.to_numpy() for _, g in e.groupby(["speed_kmh", "edge"])]
    J = {v: np.zeros((N_BOOT, len(cand))) for v in SPEEDS}
    for b in range(N_BOOT):
        idx = np.concatenate([rng.choice(g, size=len(g), replace=True) for g in groups])
        m = Model(kind).fit(e.loc[idx].reset_index(drop=True))
        for v in SPEEDS:
            pl, pp = predict_pi(m, cand, v)
            J[v][b] = pl + W * pp
    return J


def fig(cand, res, path):
    fig, axes = plt.subplots(1, 4, figsize=(13, 4.4), sharey=True, constrained_layout=True)
    margins = np.arange(0, 9.01, 0.5)
    for ax, v in zip(axes, SPEEDS):
        p90 = res[v]["p90"]
        M = np.full((len(margins), len(TTTS)), np.nan)
        for i, mg in enumerate(margins):
            for j, t in enumerate(TTTS):
                sel = (cand.margen_db == mg) & (cand.ttt_ms == t)
                if sel.any():
                    M[i, j] = p90[sel].min()
        im = ax.imshow(M, origin="lower", aspect="auto", cmap="Blues", vmin=0, vmax=1,
                       extent=(-0.5, len(TTTS) - 0.5, -0.25, 9.25))
        for name, mk, col in (("ML", "*", "#eb6834"), ("RULE-mal", "o", "#e34948"), ("DEF", "s", "#0b0b0b")):
            o, h, t = res[v]["confs"][name]
            ax.plot(TTTS.index(t), o + h, mk, color=col, markersize=12 if mk == "*" else 8,
                    markeredgecolor="#fcfcfb", markeredgewidth=1.5, label=name)
        ax.set_xticks(range(len(TTTS)), TTTS, fontsize=7.5)
        ax.set_title(f"{v} km/h{' (no vista)' if v == 45 else ''}", fontsize=11)
        ax.set_xlabel("TTT (ms)")
        for sp in ax.spines.values():
            sp.set_visible(False)
    axes[0].set_ylabel("Margen offset + hys (dB)")
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="outside lower center", ncol=3, fontsize=9, frameon=False)
    cb = fig.colorbar(im, ax=axes, shrink=0.85, pad=0.01)
    cb.set_label("P90 de J por borde (mín. sobre offset/hys con ese margen)")
    cb.outline.set_visible(False)
    fig.suptitle("ML: P90 de J = P(tardío) + 0,25·E[PP 1 s] sobre 200 réplicas bootstrap", x=0.01, ha="left")
    fig.savefig(path, dpi=200, facecolor="#fcfcfb")
    plt.close(fig)


def main():
    e = load()
    cvdf = cv(e)
    cvdf.to_csv(ROOT / "results/ml_cv.csv", index=False, float_format="%.5f")
    loss = cvdf.groupby("modelo").L.mean().reindex(ORDER)
    print(cvdf.round(4).to_string(index=False))
    print("pérdida media:", loss.round(4).to_dict())
    ranked = sorted(ORDER, key=lambda k: (loss[k], ORDER.index(k)))
    best = ranked[0]
    for k in ORDER:  # empate < 1 % relativo -> el más simple
        if k != best and loss[k] <= loss[best] * 1.01 and ORDER.index(k) < ORDER.index(best):
            best = k
            break
    ranked = [best] + [k for k in ranked if k != best]
    cand = candidates()
    viol = {}
    for kind in ranked:
        viol[kind] = monotonic_violations(Model(kind).fit(e), cand)
        print(f"monotonía {kind}: {100 * viol[kind]:.2f} % de pares violados")
        if viol[kind] <= 0.05:
            final = kind
            break
    else:
        raise SystemExit("ningún modelo cumple la monotonía")
    model = Model(final).fit(e)
    print(f"modelo final: {final}")
    J = bootstrap(e, final, cand)
    key = {(r.offset_db, r.hys_db, r.ttt_ms): i for i, r in enumerate(cand.itertuples())}
    res, rows = {}, []
    for v in SPEEDS:
        pl, pp = predict_pi(model, cand, v)
        d_late, c_late, d_pp, c_pp = distances(cand, pl, pp)
        p90, mean = np.quantile(J[v], 0.9, axis=0), J[v].mean(axis=0)
        i90, imean = pick(cand, p90, d_late, d_pp), pick(cand, mean, d_late, d_pp)
        confs = {"ML": tuple(cand.loc[i90, ["offset_db", "hys_db", "ttt_ms"]]),
                 "ML-media": tuple(cand.loc[imean, ["offset_db", "hys_db", "ttt_ms"]]),
                 **{n: r[v] for n, r in REFS.items()}}
        res[v] = dict(p90=p90, confs=confs)
        for name, (o, h, t) in confs.items():
            i = key[(float(o), float(h), int(t))]
            rows.append(dict(speed_kmh=v, config=name, offset_db=o, hys_db=h, ttt_ms=int(t), margen_db=o + h,
                             J_p90=p90[i], J_media=mean[i], p_late=pl[i], e_pp=pp[i],
                             d_late=d_late[i], d_late_censurada=c_late[i], d_pp=d_pp[i], d_pp_censurada=c_pp[i]))
    rec = pd.DataFrame(rows)
    rec.to_csv(ROOT / "results/ml_recomendaciones.csv", index=False, float_format="%.4f")
    (ROOT / "results/ml_meta.json").write_text(json.dumps(
        {"modelo_final": final, "perdida_cv": loss.round(5).to_dict(), "monotonia_violada": viol,
         "n_boot": N_BOOT, "seed": SEED}, indent=2))
    fig(cand, res, ROOT / "results/figs/ml_mapa_j.png")
    show = rec[rec.config.isin(["ML", "ML-media", "RULE-mal", "DEF"])]
    print(show.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
