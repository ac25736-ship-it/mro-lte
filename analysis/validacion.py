#!/usr/bin/env python3
"""Fase 6 — Análisis preregistrado de la validación (docs/plan_validacion.md §4, §5, §7 y §8).

Entrada: data/validation.csv, data/validation_edges.csv y data/validation_events.csv
         (parse_kpi.py --collect runs/validation) y configs/validation_configs.yaml (congelado).

- J por corrida = (fallos + w·PP_Tpp) / bordes, con w = 0,25 y T_pp = 1 s (primaria).
- Diferencias pareadas por semilla D = J(A) − J(B) (CRN): bootstrap por semilla (B = 10 000, RNG 20261021,
  percentiles 2,5–97,5) e IC t pareado (gl = n − 1). Agregado 3/30/60: bootstrap estratificado por velocidad y D
  ponderada por bordes (1/7, 3/7, 3/7). Regla conservadora: el mayor de los dos límites superiores.
  Prueba exacta de signos (permutación de signos) como complemento.
- H1: ML − DEF y ML − RULE-mal ≤ δ = 0,10 en 3, 30 y 60 km/h. H2: lo mismo a 45 km/h.
- H3: J observada de OG1/OG2 dentro del intervalo de predicción del 95 % del GB (200 réplicas bootstrap con la misma
  semilla que ml_train.py; por réplica se simulan los bordes de esas corridas con y_late ~ Bernoulli, y_pp ~ Poisson).
- Sensibilidad: w ∈ {0,1; 0,25; 0,5; 1}, w separado por tipo de borde (0,75/0,25 y la grilla 4 × 4) y T_pp = 2 y 5 s.
- Exploratorio (§8): ML-robusto − DEF, − RULE-mal y − ML. Descriptivo: ML − OG1/OG2, RULE-def, REF-SS.
- Secundarias post-preregistro (descriptivas, no tocan H1–H3): HO por borde e interrupción total por borde, con IC
  bootstrap por semilla.

Salidas: results/validacion_*.csv, results/validacion_resumen.txt, results/figs/validacion_{diferencias,secundarias}.png
Uso: validacion.py
"""
import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_table  # noqa: E402
import ml_train as m  # noqa: E402

ROOT = m.ROOT
SEED, B, DELTA, W = 20261021, 10_000, 0.10, 0.25
W_GRID = [0.1, 0.25, 0.5, 1.0]
W_SEP = (0.75, 0.25)
SPEEDS, H1_SPEEDS = [3, 30, 45, 60], [3, 30, 60]
AGG_W = {3: 1 / 7, 30: 3 / 7, 60: 3 / 7}
MAIN5 = ["DEF", "RULE-mal", "ML", "OG1", "OG2"]
BOOT_CACHE = ROOT / "runs/ml_boot_por_tipo.npz"


# ---------------------------------------------------------------- datos y configuraciones
def load_configs():
    y = yaml.safe_load((ROOT / "configs/validation_configs.yaml").read_text())
    seeds = y["seeds"]
    out = {}  # nombre -> {velocidad: ((o, h, t), [semillas])}
    for arm, sec in (("confirmatorio", y["configs"]), ("exploratorio", y["exploratory"])):
        for name, c in sec.items():
            out[name] = {"arm": arm}
            for v in c["speeds_run"]:
                s = c["seeds_by_speed"][v] if "seeds_by_speed" in c else c["seeds"]
                out[name][v] = ((float(c[v]["offset_db"]), float(c[v]["hys_db"]), int(c[v]["ttt_ms"])), seeds[s])
    # REF-SS a 3 km/h = DEF (no se corre aparte, §2)
    out["REF-SS"][3] = (out["DEF"][3][0], seeds["reduced"])
    return y, out


def load_runs():
    r = pd.read_csv(ROOT / "data/validation.csv")
    e = pd.read_csv(ROOT / "data/validation_edges.csv")
    ev = pd.read_csv(ROOT / "data/validation_events.csv")
    r["fail"] = r.n_late + r.n_early + r.n_wrong
    e["fail"] = e.n_late + e.n_early + e.n_wrong
    for d in (r, e, ev):
        d["key"] = list(zip(d.speed_kmh, d.offset_db.astype(float), d.hys_db.astype(float), d.ttt_ms, d.seed))
    return r, e, ev


def J_runs(r, e, w=W, tpp=1, wsep=None):
    """J por corrida, indexada por key. wsep = (w_intra, w_s1) usa los bordes con su tipo."""
    if wsep is None:
        return pd.Series(((r.fail + w * r[f"n_pp_{tpp}s"]) / r.n_edges).values, index=r.key)
    ww = np.where(e.edge_type == "s1", wsep[1], wsep[0])
    num = (e.fail + ww * e[f"n_pp_{tpp}s"]).groupby(e.key).sum()
    return num / e.groupby("key").size()


def runs_of(cfg, name, v, seeds=None):
    (o, h, t), s = cfg[name][v]
    return [(v, o, h, t, x) for x in (seeds or s)]


# ---------------------------------------------------------------- intervalos y pruebas
def sign_test(d):
    """p unilaterales exactos de la permutación de signos: P(media ≤ obs) y P(media ≥ obs)."""
    d = np.asarray(d, float)
    sims = np.array([np.mean(d * s) for s in itertools.product((1, -1), repeat=len(d))])
    obs = d.mean()
    return np.mean(sims <= obs + 1e-12), np.mean(sims >= obs - 1e-12)


def t_ci(d):
    n = len(d)
    mu, sd = np.mean(d), np.std(d, ddof=1)
    h = stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)
    return mu - h, mu + h


def compare(J, cfg, a, b, speeds, family, delta=DELTA):
    """D pareada por semilla en cada velocidad de `speeds` (o el agregado si son varias); no inferioridad con `delta`."""
    rng = np.random.default_rng(SEED)
    D = {}
    # agregado: semillas comunes a todas las velocidades (10 en el confirmatorio; 5 en ML-robusto, que a 3 km/h tiene 5)
    allc = set.intersection(*(set(cfg[a][v][1]) & set(cfg[b][v][1]) for v in speeds))
    for v in speeds:
        common = sorted(allc)
        ka, kb = runs_of(cfg, a, v, common), runs_of(cfg, b, v, common)
        D[v] = J.loc[ka].values - J.loc[kb].values
    if len(speeds) == 1:
        d = D[speeds[0]]
        boots = rng.choice(d, size=(B, len(d)), replace=True).mean(axis=1)
        mean, tlo, thi = d.mean(), *t_ci(d)
        n, label = len(d), str(speeds[0])
        dsign = d
    else:  # agregado estratificado, ponderado por bordes
        wv = np.array([AGG_W[v] for v in speeds])
        boots = sum(w * rng.choice(D[v], size=(B, len(D[v])), replace=True).mean(axis=1) for w, v in zip(wv, speeds))
        per_seed = sum(w * D[v] for w, v in zip(wv, speeds))  # mismas semillas en las 3 velocidades
        mean, tlo, thi = per_seed.mean(), *t_ci(per_seed)
        n, label, dsign = len(per_seed), "3/30/60", per_seed
    blo, bhi = np.quantile(boots, [0.025, 0.975])
    if np.allclose(dsign, dsign[0]):  # D constante (p. ej. todas 0): el IC t degenera en la media
        tlo = thi = mean
    up = max(bhi, thi)
    p_menor, p_mayor = sign_test(dsign)
    p_ni, _ = sign_test(dsign - delta)
    return dict(familia=family, A=a, B=b, velocidad=label, n_semillas=n, D_media=mean, boot_lo=blo, boot_hi=bhi,
                t_lo=tlo, t_hi=thi, lim_sup_conservador=up, no_inferior=up <= delta, superior=up < 0,
                p_signos_A_menor=p_menor, p_signos_A_mayor=p_mayor, p_signos_no_inf=p_ni,
                n_D_neg=int((dsign < 0).sum()), n_D_cero=int((dsign == 0).sum()), n_D_pos=int((dsign > 0).sum()))


def hypotheses(J, cfg):
    rows = []
    for ref in ("DEF", "RULE-mal"):
        for v in SPEEDS:
            rows.append(compare(J, cfg, "ML", ref, [v], "confirmatorio"))
        rows.append(compare(J, cfg, "ML", ref, H1_SPEEDS, "confirmatorio"))
    df = pd.DataFrame(rows)
    sel = lambda vs: df[df.velocidad.isin([str(v) for v in vs])]  # noqa: E731
    return df, bool(sel(H1_SPEEDS).no_inferior.all()), bool(sel([45]).no_inferior.all())


# ---------------------------------------------------------------- tabla descriptiva (§7)
def describe(r, ev, cfg):
    rows = []
    for name, c in cfg.items():
        for v in SPEEDS:
            if v not in c:
                continue
            keys = runs_of(cfg, name, v)
            g = r[r.key.isin(keys)]
            if g.empty:
                continue
            gev = ev[ev.key.isin(keys) & ev.in_win]
            edges = int(g.n_edges.sum())
            n_fail = int(g.fail.sum())
            (o, h, t), _ = c[v]
            row = dict(config=name, brazo=c["arm"], velocidad=v, offset_db=o, hys_db=h, ttt_ms=t, corridas=len(g),
                       bordes=edges, J=float(((g.fail + W * g.n_pp_1s) / g.n_edges).mean()), fallos=n_fail,
                       tardios=int(g.n_late.sum()), prematuros=int(g.n_early.sum()), erroneos=int(g.n_wrong.sum()),
                       rlf_otro=int(g.n_rlf_other.sum()), pp1=int(g.n_pp_1s.sum()), pp2=int(g.n_pp_2s.sum()),
                       pp5=int(g.n_pp_5s.sum()), ho_ok=int(g.n_ho_ok.sum()))
            row["fallos_borde"], row["fallos_borde_lo"], row["fallos_borde_hi"] = ci_table.garwood(n_fail, edges)
            for x in (1, 2, 5):
                row[f"pp{x}_borde"] = row[f"pp{x}"] / edges
            row["hof"], row["hof_lo"], row["hof_hi"] = ci_table.wilson(n_fail, int((g.n_ho_att + g.n_late).sum()))
            row["ho_borde"] = row["ho_ok"] / edges
            # un mismo hueco de ping puede tocar dos eventos seguidos (RLF + RLF, HO + RLF): se cuenta una vez
            row["interrupcion_ms_borde"] = gev.drop_duplicates(["run_id", "gap_ms"]).gap_ms.fillna(0).sum() / edges
            row["interrupcion_max_ms"] = gev.gap_ms.max()
            row["interrupcion_ho_mediana_ms"] = gev[gev.event == "ho"].gap_ms.median()
            rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- métricas secundarias (post-preregistro)
def per_run_secondary(r, ev):
    """HO por borde e interrupción total por borde (ms) de cada corrida, indexadas por key. Interrupción = suma de los
    huecos de ping de los eventos en ventana (HO y RLF, cortes largos incluidos), sin contar dos veces un mismo hueco."""
    w = ev[ev.in_win].drop_duplicates(["run_id", "gap_ms"])
    gap = w.groupby("key").gap_ms.sum()
    ne = pd.Series(r.n_edges.values, index=r.key)
    return pd.DataFrame({"ho_borde": pd.Series((r.n_ho_ok / r.n_edges).values, index=r.key),
                         "interrupcion_ms_borde": gap.reindex(ne.index, fill_value=0.0) / ne})


def boot_mean_ci(x, rng):
    x = np.asarray(x, float)
    b = rng.choice(x, size=(B, len(x)), replace=True).mean(axis=1)
    return x.mean(), *np.quantile(b, [0.025, 0.975])


def secondary(r, ev, cfg):
    """Media por semilla e IC bootstrap por semilla (B = 10 000, percentiles) de cada métrica, por configuración y
    velocidad; y diferencia pareada con DEF en las semillas comunes (descriptiva)."""
    s = per_run_secondary(r, ev)
    rows = []
    for name, c in cfg.items():
        for v in SPEEDS:
            if v not in c:
                continue
            keys = runs_of(cfg, name, v)
            row = dict(config=name, brazo=c["arm"], velocidad=v, n_semillas=len(keys))
            for met in s.columns:
                rng = np.random.default_rng(SEED)
                row[met], row[f"{met}_lo"], row[f"{met}_hi"] = boot_mean_ci(s.loc[keys, met], rng)
                row[f"{met}_max_corrida"] = s.loc[keys, met].max()
                if name != "DEF":
                    common = sorted(set(cfg[name][v][1]) & set(cfg["DEF"][v][1]))
                    d = s.loc[runs_of(cfg, name, v, common), met].values - s.loc[runs_of(cfg, "DEF", v, common), met].values
                    rng = np.random.default_rng(SEED)
                    row[f"{met}_D_DEF"], row[f"{met}_D_DEF_lo"], row[f"{met}_D_DEF_hi"] = boot_mean_ci(d, rng)
            rows.append(row)
    return pd.DataFrame(rows)


def figure_secondary(sec, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, INK2, GRID, SURF = "#0b0b0b", "#5f5f5c", "#d9d9d6", "#fcfcfb"
    # categóricos 1–6 en orden fijo (DEF, RULE-mal y ML con el mismo color que validacion_diferencias.png)
    COL = {"DEF": "#2a78d6", "RULE-mal": "#eb6834", "ML": "#1baf7a", "ML-robusto": "#eda100", "OG1": "#e87ba4",
           "OG2": "#008300"}
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.6), sharey=True, constrained_layout=True)
    mets = [("ho_borde", "HO exitosos por borde", False), ("interrupcion_ms_borde", "Interrupción total por borde (ms, escala log)", True)]
    for ax, (met, xl, log) in zip(axes, mets):
        for j, name in enumerate(COL):
            for k, v in enumerate(SPEEDS):
                rr = sec[(sec.config == name) & (sec.velocidad == v)]
                if rr.empty:
                    continue
                rr = rr.iloc[0]
                y = k + (j - (len(COL) - 1) / 2) * 0.13
                ax.plot([rr[f"{met}_lo"], rr[f"{met}_hi"]], [y, y], color=COL[name], lw=2, solid_capstyle="round")
                ax.plot(rr[met], y, "o", color=COL[name], markersize=6, markeredgecolor=SURF,
                        label=name if k == 0 and met == "ho_borde" else None)
        if log:
            ax.set_xscale("log")
            ticks = [50, 100, 300, 1000, 3000, 10000]
            ax.set_xticks(ticks, [f"{t:,}".replace(",", " ") for t in ticks])
            ax.minorticks_off()
        ax.set_yticks(range(len(SPEEDS)), [f"{v} km/h" for v in SPEEDS])
        ax.set_ylim(len(SPEEDS) - 0.5, -0.5)
        ax.set_xlabel(xl, color=INK2)
        ax.grid(axis="x", color=GRID, lw=0.6)
        ax.tick_params(colors=INK2, length=0, which="both")
        for sp in ax.spines.values():
            sp.set_visible(False)
    fig.suptitle("Métricas secundarias (descriptivas, post-preregistro): media por semilla e IC 95 % bootstrap",
                 x=0.01, ha="left", fontsize=11, color=INK)
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="outside lower center", ncol=6, fontsize=9.5, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=SURF)
    plt.close(fig)


# ---------------------------------------------------------------- modelo: réplicas por tipo de borde
def boot_by_type(cand_extra):
    """P(tardío) y E[PP] por réplica, velocidad y tipo de borde (misma secuencia que ml_train.bootstrap).
    Devuelve dict[(v, s1)] -> (PL[b, c], PP[b, c]) sobre los 637 candidatos + cand_extra (configs fuera de la grilla)."""
    e = m.load()
    cand = pd.concat([m.candidates(), cand_extra], ignore_index=True)
    if BOOT_CACHE.exists():
        z = np.load(BOOT_CACHE)
        if z["n_cand"] == len(cand):
            return cand, {(v, s): (z[f"pl_{v}_{s}"], z[f"pp_{v}_{s}"]) for v in SPEEDS for s in (0, 1)}
    rng = np.random.default_rng(m.SEED)
    groups = [g.index.to_numpy() for _, g in e.groupby(["speed_kmh", "edge"])]
    out = {(v, s): (np.zeros((m.N_BOOT, len(cand))), np.zeros((m.N_BOOT, len(cand)))) for v in SPEEDS for s in (0, 1)}
    for b in range(m.N_BOOT):
        idx = np.concatenate([rng.choice(g, size=len(g), replace=True) for g in groups])
        mod = m.Model("GB").fit(e.loc[idx].reset_index(drop=True))
        for v in SPEEDS:
            for s in (0, 1):
                out[(v, s)][0][b], out[(v, s)][1][b] = mod.predict(cand.assign(speed_kmh=v, s1=s))
    BOOT_CACHE.parent.mkdir(exist_ok=True)
    np.savez_compressed(BOOT_CACHE, n_cand=len(cand),
                        **{f"{k}_{v}_{s}": out[(v, s)][i] for v in SPEEDS for s in (0, 1) for i, k in enumerate(("pl", "pp"))})
    return cand, out


def verify_reproduction(cand, bt):
    """El P90 de J con π_v y w = 0,25 debe reproducir results/ml_recomendaciones.csv."""
    rec = pd.read_csv(ROOT / "results/ml_recomendaciones.csv")
    key = {(r.offset_db, r.hys_db, r.ttt_ms): i for i, r in enumerate(cand.itertuples())}
    for _, r in rec.iterrows():
        v, i = r.speed_kmh, key[(float(r.offset_db), float(r.hys_db), int(r.ttt_ms))]
        Jb = sum(p * (bt[(v, s)][0][:, i] + W * bt[(v, s)][1][:, i]) for s, p in m.PI[v].items())
        assert abs(np.quantile(Jb, 0.9) - r.J_p90) < 5e-4, f"no reproduce {v} {r.config}"
    return key


def recommend(cand, bt, model_means, v, wl):
    """Recomendación del ML principal (desempate congelado) con w por tipo de borde wl = {s1: w}."""
    n = 637
    Jb = sum(p * (bt[(v, s)][0][:, :n] + wl[s] * bt[(v, s)][1][:, :n]) for s, p in m.PI[v].items())
    p90 = np.quantile(Jb, 0.9, axis=0)
    c = cand.iloc[:n]
    pl, pp = model_means[v]
    d_late, _, d_pp, _ = m.distances(c, pl, pp)
    i = m.pick(c, p90, d_late, d_pp)
    return (float(c.offset_db[i]), float(c.hys_db[i]), int(c.ttt_ms[i])), int((p90 <= p90.min() + 0.01).sum())


def h3(r, cfg, cand, bt, key):
    rng = np.random.default_rng(SEED)
    rows = []
    for name in ("OG1", "OG2"):
        for v in SPEEDS:
            keys = runs_of(cfg, name, v)
            g = r[r.key.isin(keys)]
            (o, h, t), _ = cfg[name][v]
            i = key[(o, h, t)]
            types = [0] if v == 3 else [0, 1, 1]  # tipos de borde de cada corrida (intra; intra, S1, S1)
            n_runs = len(g)
            draws = []
            for b in range(m.N_BOOT):
                for _ in range(50):
                    js = []
                    for _run in range(n_runs):
                        fl = sum(rng.random() < bt[(v, s)][0][b, i] for s in types)
                        pp = sum(rng.poisson(bt[(v, s)][1][b, i]) for s in types)
                        js.append((fl + W * pp) / len(types))
                    draws.append(np.mean(js))
            lo, hi = np.quantile(draws, [0.025, 0.975])
            Jm = sum(p * (bt[(v, s)][0][:, i] + W * bt[(v, s)][1][:, i]) for s, p in m.PI[v].items())
            Jobs = float(((g.fail + W * g.n_pp_1s) / g.n_edges).mean())
            rows.append(dict(config=name, velocidad=v, offset_db=o, hys_db=h, ttt_ms=t, corridas=n_runs,
                             J_obs=Jobs, J_pred_media=float(Jm.mean()), IP95_lo=lo, IP95_hi=hi,
                             dentro=bool(lo - 1e-12 <= Jobs <= hi + 1e-12)))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- figura
def figure(comp, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, INK2, GRID, SURF = "#0b0b0b", "#5f5f5c", "#d9d9d6", "#fcfcfb"
    COL = {"DEF": "#2a78d6", "RULE-mal": "#eb6834", "ML": "#1baf7a"}  # categóricos 1–3, orden fijo
    sel = comp[(comp.familia.isin(["confirmatorio", "exploratorio"])) & comp.B.isin(COL)]
    groups = [("confirmatorio", "ML"), ("exploratorio", "ML-robusto")]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8), sharex=True, constrained_layout=True)
    order = ["3", "30", "45", "60", "3/30/60"]
    for ax, (fam, a) in zip(axes, groups):
        g = sel[(sel.familia == fam) & (sel.A == a)]
        refs = [x for x in COL if x in set(g.B)]
        for j, ref in enumerate(refs):
            for k, vel in enumerate(order):
                rr = g[(g.B == ref) & (g.velocidad == vel)]
                if rr.empty:
                    continue
                rr = rr.iloc[0]
                y = k + (j - (len(refs) - 1) / 2) * 0.22
                lo, hi = min(rr.boot_lo, rr.t_lo), rr.lim_sup_conservador
                ax.plot([lo, hi], [y, y], color=COL[ref], lw=2, solid_capstyle="round")
                ax.plot(rr.D_media, y, "o", color=COL[ref], markersize=6, markeredgecolor=SURF,
                        label=f"frente a {ref}" if k == 0 else None)
        ax.axvline(0, color=INK2, lw=1)
        ax.axvline(DELTA, color=INK2, lw=1, ls=(0, (4, 3)))
        ax.text(DELTA, -0.75, " δ = 0,10", color=INK2, fontsize=8.5, va="center")
        ax.set_yticks(range(len(order)), [f"{x} km/h" if x != "3/30/60" else "3/30/60 (agr.)" for x in order])
        ax.set_ylim(len(order) - 0.5, -1)
        ax.set_title(f"{a} − referencia ({fam})", loc="left", fontsize=11, color=INK)
        ax.set_xlabel("Diferencia de J por borde (IC 95 % conservador)", color=INK2)
        ax.grid(axis="x", color=GRID, lw=0.6)
        ax.tick_params(colors=INK2, length=0)
        for sp in ax.spines.values():
            sp.set_visible(False)
    h, lab = axes[1].get_legend_handles_labels()
    fig.legend(h, lab, loc="outside lower center", ncol=3, fontsize=9.5, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=200, facecolor=SURF)
    plt.close(fig)


# ---------------------------------------------------------------- principal
def main():
    y, cfg = load_configs()
    assert y["objective"] == {"w": W, "t_pp_s": 1, "delta": DELTA}
    r, e, ev = load_runs()
    assert len(r) == 220 and set(r.key) >= {k for n in cfg for v in SPEEDS if v in cfg[n] for k in runs_of(cfg, n, v)}
    out = []

    # 1. tabla descriptiva
    tab = describe(r, ev, cfg)
    tab.to_csv(ROOT / "results/validacion_tabla.csv", index=False, float_format="%.4f")

    # 2. H1/H2 (primario) y comparaciones exploratorias/descriptivas
    J = J_runs(r, e)
    hyp, H1, H2 = hypotheses(J, cfg)
    extra = []
    for ref in ("DEF", "RULE-mal", "ML"):
        for v in SPEEDS:
            extra.append(compare(J, cfg, "ML-robusto", ref, [v], "exploratorio"))
        extra.append(compare(J, cfg, "ML-robusto", ref, H1_SPEEDS, "exploratorio"))
    for ref in ("OG1", "OG2", "REF-SS"):
        for v in SPEEDS:
            extra.append(compare(J, cfg, "ML", ref, [v], "descriptivo"))
    for v in (30, 60):
        extra.append(compare(J, cfg, "RULE-def", "DEF", [v], "descriptivo"))
    comp = pd.concat([hyp, pd.DataFrame(extra)], ignore_index=True)
    comp.to_csv(ROOT / "results/validacion_comparaciones.csv", index=False, float_format="%.4f")

    # 3. modelo: reproducción, H3 y sensibilidad de la recomendación
    off_grid = pd.DataFrame([dict(offset_db=o, hys_db=h, ttt_ms=t, margen_db=o + h)
                             for (o, h, t) in {cfg[n][v][0] for n in cfg for v in SPEEDS if v in cfg[n]}])
    cand, bt = boot_by_type(off_grid)
    key = verify_reproduction(cand, bt)
    e_tr = m.load()
    model = m.Model("GB").fit(e_tr)
    means = {v: m.predict_pi(model, cand.iloc[:637], v) for v in SPEEDS}
    h3t = h3(r, cfg, cand, bt, key)
    h3t.to_csv(ROOT / "results/validacion_h3.csv", index=False, float_format="%.4f")
    H3 = bool(h3t.dentro.all())

    frozen = {v: cfg["ML"][v][0] for v in SPEEDS}
    sens = []
    variants = [("w", w, None, 1) for w in W_GRID] + [("tpp", W, None, t) for t in (2, 5)] + \
               [("wsep", None, W_SEP, 1)] + [("wsep_grid", None, ws, 1) for ws in itertools.product(W_GRID, W_GRID)]
    for kind, w, ws, tpp in variants:
        Jv = J_runs(r, e, w=w if w is not None else W, tpp=tpp, wsep=ws)
        hv, h1v, h2v = hypotheses(Jv, cfg)
        wl = {0: ws[0], 1: ws[1]} if ws else {0: w, 1: w}
        for v in SPEEDS:
            rec, n_tie = recommend(cand, bt, means, v, wl)
            means_obs = {c: Jv.loc[runs_of(cfg, c, v)].mean() for c in MAIN5}
            ranking = ""
            for c in sorted(means_obs, key=lambda c: (means_obs[c], MAIN5.index(c))):
                if ranking:
                    ranking += " = " if abs(means_obs[c] - prev) < 1e-9 else " < "
                ranking, prev = ranking + c, means_obs[c]
            hv_v = hv[hv.velocidad == str(v)]
            sens.append(dict(variante=kind, w=w, w_intra=ws[0] if ws else None, w_s1=ws[1] if ws else None, t_pp_s=tpp,
                             velocidad=v, ml_recomendado="/".join(f"{x:g}" for x in rec),
                             cambia_recomendacion=(rec != frozen[v]) if kind != "tpp" else None, n_empate=n_tie,
                             ranking_J=ranking, lim_sup_ML_DEF=hv_v[hv_v.B == "DEF"].lim_sup_conservador.iloc[0],
                             lim_sup_ML_RULE=hv_v[hv_v.B == "RULE-mal"].lim_sup_conservador.iloc[0], H1=h1v, H2=h2v))
    sens = pd.DataFrame(sens)
    sens.to_csv(ROOT / "results/validacion_sensibilidad.csv", index=False, float_format="%.4f")

    # 4. forma de la región segura
    reg = pd.read_csv(ROOT / "results/ml_region_segura.csv")
    regk = {(r_.speed_kmh, r_.offset_db, r_.hys_db, r_.ttt_ms): r_.en_meseta for r_ in reg.itertuples()}
    tab["en_meseta"] = [regk.get((t.velocidad, t.offset_db, t.hys_db, t.ttt_ms)) for t in tab.itertuples()]
    tab[["config", "velocidad", "offset_db", "hys_db", "ttt_ms", "en_meseta", "corridas", "bordes", "J", "fallos",
         "pp1"]].to_csv(ROOT / "results/validacion_region.csv", index=False, float_format="%.4f")

    figure(comp, ROOT / "results/figs/validacion_diferencias.png")
    sec = secondary(r, ev, cfg)
    sec.to_csv(ROOT / "results/validacion_secundarias.csv", index=False, float_format="%.4f")
    figure_secondary(sec, ROOT / "results/figs/validacion_secundarias.png")

    # 5. resumen
    fmt = dict(display_width=220, max_columns=40)
    with pd.option_context("display.width", fmt["display_width"], "display.max_columns", fmt["max_columns"],
                           "display.float_format", "{:.3f}".format):
        out.append("== Tabla por configuración y velocidad (J con w = 0,25, T_pp = 1 s)")
        out.append(tab[["config", "velocidad", "offset_db", "hys_db", "ttt_ms", "corridas", "bordes", "J", "fallos",
                        "tardios", "prematuros", "erroneos", "rlf_otro", "pp1", "pp2", "pp5", "fallos_borde_hi", "hof",
                        "hof_hi", "ho_borde", "interrupcion_ms_borde", "interrupcion_max_ms",
                        "interrupcion_ho_mediana_ms", "en_meseta"]]
                   .to_string(index=False))
        cols = ["familia", "A", "B", "velocidad", "n_semillas", "D_media", "boot_lo", "boot_hi", "t_lo", "t_hi",
                "lim_sup_conservador", "no_inferior", "superior", "p_signos_A_menor", "p_signos_no_inf", "n_D_neg",
                "n_D_cero", "n_D_pos"]
        out.append("\n== Comparaciones pareadas (D = J(A) − J(B); δ = 0,10; límite superior = máx(bootstrap, t))")
        out.append(comp[cols].to_string(index=False))
        out.append(f"\nH1 (no inferioridad a 3, 30 y 60 km/h frente a DEF y RULE-mal): {'SE CUMPLE' if H1 else 'NO SE CUMPLE'}")
        out.append(f"H2 (no inferioridad a 45 km/h): {'SE CUMPLE' if H2 else 'NO SE CUMPLE'}")
        out.append("\n== H3: J observada de OG1/OG2 frente al intervalo de predicción del 95 % del GB")
        out.append(h3t.to_string(index=False))
        out.append(f"H3: {'SE CUMPLE' if H3 else 'NO SE CUMPLE'} ({int(h3t.dentro.sum())}/{len(h3t)} dentro)")
        out.append("\n== Sensibilidad (w, T_pp, w por tipo de borde)")
        out.append(sens.to_string(index=False))
        out.append("\n== Métricas secundarias — DESCRIPTIVAS, agregadas DESPUÉS del preregistro (no cambian H1–H3)")
        out.append("HO exitosos por borde e interrupción total por borde (ms; huecos de ping de HO y RLF en ventana, "
                   "cortes largos incluidos). Media por semilla, IC 95 % bootstrap por semilla (B = 10 000) y "
                   "diferencia pareada con DEF en las semillas comunes.")
        out.append(sec[["config", "velocidad", "n_semillas", "ho_borde", "ho_borde_lo", "ho_borde_hi", "ho_borde_D_DEF",
                        "ho_borde_D_DEF_lo", "ho_borde_D_DEF_hi", "interrupcion_ms_borde", "interrupcion_ms_borde_lo",
                        "interrupcion_ms_borde_hi", "interrupcion_ms_borde_max_corrida", "interrupcion_ms_borde_D_DEF",
                        "interrupcion_ms_borde_D_DEF_lo", "interrupcion_ms_borde_D_DEF_hi"]].to_string(index=False))
        out.append("\n== Recorrido de RULE (results/mro_rule_trayectorias.csv, filas finales)")
        rt = pd.read_csv(ROOT / "results/mro_rule_trayectorias.csv")
        out.append(rt[rt.vinculante.astype(str) == "True"].groupby(["inicio", "speed_kmh"]).tail(1)
                   [["inicio", "speed_kmh", "iter", "final", "parada"]].to_string(index=False))
    txt = "\n".join(out)
    (ROOT / "results/validacion_resumen.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
