#!/usr/bin/env python3
"""Fase 6b — Análisis de la replicación confirmatoria (docs/plan_validacion.md §10) y del peatón en el borde (§9).
Fijado antes de correr la replicación (tag replicacion-congelada).

Entrada: parse_kpi.py --collect runs/replicacion --out data/replicacion.csv --edges-out data/replicacion_edges.csv
         --events-out data/replicacion_events.csv; configs/replicacion_configs.yaml.

R1 (primaria): en cada velocidad (3, 30, 45 y 60 km/h) y con cada especificación (w = 0,25 y T_pp = 1 s; w = 0,5 y
   T_pp = 1 s; w = 0,25 y T_pp = 2 s), el límite superior conservador de J(ML-robusto) − J(DEF) es ≤ δ = 0,10.
   Se cumple solo si se cumplen las 12 condiciones (intersección-unión: sin corrección por multiplicidad).
R2 (secundaria): HO/borde(ML-robusto) − HO/borde(DEF) ≤ 0,5 en cada velocidad, con la misma regla.
Regla (como §4): D pareada por semilla; bootstrap por semilla (B = 10 000, RNG 20261021, percentiles 2,5–97,5) e IC t
   (gl = n − 1); se usa el mayor de los dos límites superiores. Prueba exacta de signos como complemento.
Semillas incompletas (una de las dos configuraciones sin corrida terminada) se excluyen de esa velocidad y se informan.
Descriptivo: tabla de KPI, interrupción por borde, J con w ∈ {0,1; 0,25; 0,5; 1} × T_pp ∈ {1, 2, 5} s.
Peatón (§9, solo descriptivo): por configuración, HO, PP (1/2/5 s), fallos e interrupción por corrida (300 s de vaivén).

Salidas: results/replicacion_*.csv, results/replicacion_resumen.txt
Uso: replicacion.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validacion as va  # noqa: E402

ROOT = va.ROOT
SPEEDS = [3, 30, 45, 60]


def load_cfg():
    y = yaml.safe_load((ROOT / "configs/replicacion_configs.yaml").read_text())
    vexp = yaml.safe_load((ROOT / "configs/validation_configs.yaml").read_text())["exploratory"]["ML-robusto"]
    rep = y["arms"]["replicacion"]["configs"]
    for v in SPEEDS:  # ML-robusto es el mismo de la validación (§10)
        assert rep["ML-robusto"][v] == vexp[v], f"ML-robusto a {v} km/h no coincide con validation_configs.yaml"
    return y


def cfg_from(section, seeds):
    """Formato de validacion.py: nombre -> {arm, v: ((o, h, t), [semillas])}."""
    out = {}
    for name, c in section.items():
        out[name] = {"arm": "replicacion"}
        for v in c["speeds_run"]:
            out[name][v] = ((float(c[v]["offset_db"]), float(c[v]["hys_db"]), int(c[v]["ttt_ms"])), seeds[c["seeds"]])
    return out


def complete_seeds(r, cfg):
    """Restringe cada velocidad a las semillas con las dos configuraciones terminadas; devuelve las excluidas."""
    have, dropped = set(r.key), []
    for v in SPEEDS:
        seeds = cfg["DEF"][v][1]
        ok = [s for s in seeds if all(k in have for n in ("DEF", "ML-robusto") for k in va.runs_of(cfg, n, v, [s]))]
        dropped += [(v, s) for s in seeds if s not in ok]
        for n in ("DEF", "ML-robusto"):
            cfg[n][v] = (cfg[n][v][0], ok)
    return dropped


def pedestrian(rp, evp, section, seeds):
    rows = []
    for name, c in section.items():
        (o, h, t) = (float(c[3]["offset_db"]), float(c[3]["hys_db"]), int(c[3]["ttt_ms"]))
        g = rp[(rp.offset_db == o) & (rp.hys_db == h) & (rp.ttt_ms == t) & rp.seed.isin(seeds[c["seeds"]])]
        if g.empty:
            continue
        gev = evp[evp.run_id.isin(g.run_id) & evp.in_win].drop_duplicates(["run_id", "gap_ms"])
        gap = gev.groupby("run_id").gap_ms.sum().reindex(g.run_id, fill_value=0.0)
        row = dict(config=name, offset_db=o, hys_db=h, ttt_ms=t, margen_db=o + h, corridas=len(g))
        for met, x in (("ho", g.n_ho_ok), ("pp1", g.n_pp_1s), ("pp2", g.n_pp_2s), ("pp5", g.n_pp_5s),
                       ("fallos", g.fail), ("interrupcion_ms", gap)):
            rng = np.random.default_rng(va.SEED)
            row[f"{met}_corrida"], row[f"{met}_lo"], row[f"{met}_hi"] = va.boot_mean_ci(x.values, rng)
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    y = load_cfg()
    delta, specs, ho_margin = y["objective"]["delta"], y["objective"]["specs"], y["objective"]["ho_margin"]
    r_all = pd.read_csv(ROOT / "data/replicacion.csv")
    e_all = pd.read_csv(ROOT / "data/replicacion_edges.csv")
    ev_all = pd.read_csv(ROOT / "data/replicacion_events.csv")
    for d in (r_all, e_all, ev_all):
        d["fail"] = d.n_late + d.n_early + d.n_wrong if "n_late" in d else 0
        d["key"] = list(zip(d.speed_kmh, d.offset_db.astype(float), d.hys_db.astype(float), d.ttt_ms, d.seed))
    corr = lambda d: d[d.run_id.str.startswith("v")]  # noqa: E731  (corredor; el peatón es "pb...")
    r, e, ev = corr(r_all), corr(e_all), corr(ev_all)
    cfg = cfg_from(y["arms"]["replicacion"]["configs"], y["seeds"])
    dropped = complete_seeds(r, cfg)
    out = [f"Semillas excluidas por corrida incompleta: {dropped or 'ninguna'}"]

    # R1 y R2
    rows = []
    for sp in specs:
        J = va.J_runs(r, e, w=sp["w"], tpp=sp["t_pp_s"])
        for v in SPEEDS:
            rows.append(dict(spec=f"w={sp['w']:g}, T_pp={sp['t_pp_s']} s",
                             **va.compare(J, cfg, "ML-robusto", "DEF", [v], "R1", delta=delta)))
    ho = pd.Series((r.n_ho_ok / r.n_edges).values, index=r.key)
    for v in SPEEDS:
        rows.append(dict(spec="HO/borde", **va.compare(ho, cfg, "ML-robusto", "DEF", [v], "R2", delta=ho_margin)))
    comp = pd.DataFrame(rows)
    comp.to_csv(ROOT / "results/replicacion_comparaciones.csv", index=False, float_format="%.4f")
    R1 = bool(comp[comp.familia == "R1"].no_inferior.all()) and len(comp[comp.familia == "R1"]) == 12
    R2 = bool(comp[comp.familia == "R2"].no_inferior.all())

    # descriptivo
    tab = va.describe(r, ev, cfg)
    sec = va.secondary(r, ev, cfg)
    tab = tab.merge(sec[["config", "velocidad", "interrupcion_ms_borde_lo", "interrupcion_ms_borde_hi"]],
                    on=["config", "velocidad"])
    tab.to_csv(ROOT / "results/replicacion_tabla.csv", index=False, float_format="%.4f")
    sens = []
    for w in va.W_GRID:
        for tpp in (1, 2, 5):
            J = va.J_runs(r, e, w=w, tpp=tpp)
            for v in SPEEDS:
                c = va.compare(J, cfg, "ML-robusto", "DEF", [v], "sensibilidad", delta=delta)
                sens.append(dict(w=w, t_pp_s=tpp, velocidad=v, D_media=c["D_media"],
                                 lim_sup_conservador=c["lim_sup_conservador"], no_inferior=c["no_inferior"]))
    sens = pd.DataFrame(sens)
    sens.to_csv(ROOT / "results/replicacion_sensibilidad.csv", index=False, float_format="%.4f")

    with pd.option_context("display.width", 220, "display.max_columns", 40, "display.float_format", "{:.3f}".format):
        out.append("\n== R1 / R2: D = ML-robusto − DEF (límite superior = máx(bootstrap, t))")
        out.append(comp[["familia", "spec", "velocidad", "n_semillas", "D_media", "boot_lo", "boot_hi", "t_lo", "t_hi",
                         "lim_sup_conservador", "no_inferior", "p_signos_no_inf", "n_D_neg", "n_D_cero", "n_D_pos"]]
                   .to_string(index=False))
        out.append(f"\nR1 (12 condiciones, δ = {delta}): {'SE CUMPLE' if R1 else 'NO SE CUMPLE'}")
        out.append(f"R2 (HO/borde, margen {ho_margin}): {'SE CUMPLE' if R2 else 'NO SE CUMPLE'}")
        out.append("\n== Tabla descriptiva (J con w = 0,25, T_pp = 1 s)")
        out.append(tab[["config", "velocidad", "corridas", "bordes", "J", "fallos", "pp1", "pp2", "pp5", "ho_borde",
                        "interrupcion_ms_borde", "interrupcion_ms_borde_lo", "interrupcion_ms_borde_hi",
                        "interrupcion_max_ms"]].to_string(index=False))
        out.append("\n== Sensibilidad descriptiva (w × T_pp)")
        out.append(sens.pivot_table(index=["w", "t_pp_s"], columns="velocidad", values="lim_sup_conservador")
                   .to_string())

        # peatón (§9)
        if "peaton" in y["arms"]:
            rp, evp = r_all[r_all.run_id.str.startswith("pb")], ev_all[ev_all.run_id.str.startswith("pb")]
            if not rp.empty:
                pe = pedestrian(rp, evp, y["arms"]["peaton"]["configs"], y["seeds"])
                pe.to_csv(ROOT / "results/peaton_tabla.csv", index=False, float_format="%.4f")
                out.append("\n== Peatón en el borde (§9, descriptivo): media por corrida e IC 95 % bootstrap por semilla")
                out.append(pe.to_string(index=False))
    txt = "\n".join(out)
    (ROOT / "results/replicacion_resumen.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
