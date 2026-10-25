#!/usr/bin/env python3
"""Fase 4 — Trayectoria del UE en un corredor y ganancias del broker.

Modelo
------
* Corredor virtual con sitios cada ISD m (x_k = k*ISD) y una separación lateral `lateral_m` entre la vía y los sitios.
  La celda virtual k se emula con la celda física k mod 3 (C1, C2, C3). Así el UE puede recorrer el
  corredor sin fin y cada borde es un HO real: C1->C2 (intra-eNB), C2->C3 (S1), C3->C1 (S1).
  Si dos celdas virtuales caen en la misma celda física (k y k±3), sus potencias se suman (es continuo).
* Pérdidas TR 36.814 (macro, 2 GHz; las mismas del modelo numérico del E2):
      PL = 128.1 + 37.6 log10(d_km),  d >= 35 m
* Sombreado log-normal σ dB con autocorrelación exponencial (Gudmundson) a lo largo de la vía,
  ρ(Δx) = exp(-Δx/d_corr), y correlación entre sitios ρ_site = 0,5 (36.814):
      S_k(x) = sqrt(ρ_site)·A(x) + sqrt(1-ρ_site)·B_k(x)
  Se genera con un AR(1) en una grilla de `grid_m` m y se interpola linealmente (así las ganancias
  cambian de forma gradual, que es lo que exige la nota de srsRAN).
* RSRP relativa: R_k = -PL_k - S_k. Ganancia del broker normalizada a potencia total constante (como un AGC):
      g_c = R_c - 10 log10(sum_c' 10^(R_c'/10)) + total_db,  recortada a [floor_db, +10].
  La SINR entre celdas no cambia (solo dependen de los cocientes), pero así la componente común del sombreado no mueve
  el nivel absoluto: srsUE conserva hasta 5 s la última RSRP de una vecina que deja de detectar y, si el nivel
  absoluto cambia, la compara con una servidora actualizada (falso A3; ver bitácora, Fase 5).
  No se agrega ruido térmico (con ISD de 1 km el escenario está limitado por interferencia; ver bitácora).
* Perfil de velocidad: dentro de una ventana ±W alrededor de cada borde (x = (k+½)·ISD) el UE se mueve a la
  velocidad del escenario; fuera de ellas (centro de celda) se mueve a max(v, v_transit) para ahorrar tiempo.
* Modo `borde` (peatón en el borde, docs/plan_validacion.md §9): llega en tránsito (v_transit) al borde intra-eNB
  C1–C2 y hace un vaivén a la velocidad del escenario de ±amp_m alrededor del punto de igualdad de RSRP C1 = C2 durante
  dwell_s. El centro es el cruce de R_C1 − R_C2 más cercano al borde geométrico (ISD/2) dentro de ±150 m, calculado
  con el canal de esa semilla (sin mirar ningún resultado); si no hay cruce, ISD/2. Un único "borde" con ventana
  = todo el vaivén. El sombreado es una función de la posición, así que al volver a pasar por x se ve el mismo canal.
* Escenarios urbanos de las extensiones (docs/preregistro_extensiones.md §3.1), en el modo corredor. En cada borde se
  calcula el punto de igualdad de RSRP origen = destino (el cruce más cercano al borde geométrico dentro de ±150 m, como
  en el modo `borde`; si no hay cruce, el borde geométrico):
  - B1 esquina (drop_db > 0): la celda VIRTUAL de origen pierde drop_db dB de forma lineal en drop_m m a partir de ese
    punto y queda atenuada desde ahí (el sitio que quedó detrás de la esquina no vuelve).
  - B2 parada (pause_s > 0): el UE se detiene pause_s s en ese punto y sigue a la misma velocidad.
  Con drop_db = pause_s = 0 (por defecto) el modo corredor es idéntico byte a byte a la versión anterior.

Salida
------
CSV con t (s desde el inicio de la trayectoria), x, v_kmh, g_C1..g_C3 (dB), celda virtual/física dominante y
SINR "verdadera" por celda física, más un JSON con los metadatos (parámetros, ventanas y bordes con su tiempo).
"""
import argparse
import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

N_PHYS = 3
C_LIGHT = 299_792_458.0


@dataclass
class TrajParams:
    speed_kmh: float
    seed: int
    crossings: int = 2             # número de bordes de celda que se cruzan
    isd_m: float = 1000.0
    lateral_m: float = 50.0
    sigma_db: float = 6.0
    dcorr_m: float = 50.0
    rho_site: float = 0.5
    grid_m: float = 5.0
    window_m: float | None = None  # semiancho de la ventana alrededor del borde; None = por velocidad
    transit_kmh: float = 60.0
    dt_s: float = 0.02
    total_db: float = -10.0        # potencia total recibida (suma de las 3 celdas) en dB respecto a amplitud 1
    floor_db: float = -80.0
    start_x_m: float | None = None # None: arranca lead_m antes de la primera ventana (attach en C1)
    lead_m: float = 150.0          # en x = 500-W-150 m, C1 domina a C2 por ≥ 13,7 dB (sin sombreado)
    tail_s: float = 3.0            # tiempo extra tras la última ventana (para capturar PP/prematuros)
    mode: str = "corredor"         # corredor | borde (§9)
    amp_m: float = 25.0            # borde: semiamplitud del vaivén
    dwell_s: float = 300.0         # borde: duración del vaivén
    borde_lead_m: float = 300.0    # borde: tramo de llegada en tránsito antes del vaivén
    drop_db: float = 0.0           # B1 esquina: caída de la celda de origen (0 = sin esquina)
    drop_m: float = 20.0           # B1 esquina: distancia en que se completa la caída
    pause_s: float = 0.0           # B2 parada: tiempo detenido en el punto de igualdad de RSRP (0 = sin parada)
    extra: dict = field(default_factory=dict)


DEFAULT_WINDOW = {3: 50.0, 30: 150.0, 60: 500.0}  # 60 km/h: ventana = toda la celda (sin tránsito rápido)


def doppler_hz(speed_kmh, f_hz=2680e6):
    return speed_kmh / 3.6 * f_hz / C_LIGHT


def pathloss_db(d_m):
    return 128.1 + 37.6 * np.log10(np.maximum(d_m, 35.0) / 1000.0)


def ar1_field(rng, n, step_m, dcorr_m):
    """Proceso gaussiano N(0,1) con autocorrelación exp(-Δx/dcorr) en una grilla uniforme."""
    rho = math.exp(-step_m / dcorr_m)
    z = rng.standard_normal(n)
    out = np.empty(n)
    out[0] = z[0]
    s = math.sqrt(1 - rho * rho)
    for i in range(1, n):
        out[i] = rho * out[i - 1] + s * z[i]
    return out


def shadowing(p: TrajParams, gx, ks):
    """Sombreado de cada celda virtual en la grilla gx (mismo orden de llamadas al RNG que la versión original)."""
    rng = np.random.default_rng(p.seed)
    A = ar1_field(rng, len(gx), p.grid_m, p.dcorr_m)
    Sg = np.empty((len(ks), len(gx)))
    for i in range(len(ks)):
        Bk = ar1_field(rng, len(gx), p.grid_m, p.dcorr_m)
        Sg[i] = p.sigma_db * (math.sqrt(p.rho_site) * A + math.sqrt(1 - p.rho_site) * Bk)
    return Sg


def channel(p: TrajParams, x, gx, Sg, ks, att=None):
    """RSRP por celda física, ganancias del broker, SINR y mejor celda en las posiciones x.
    att: atenuación extra por celda virtual (n_virt, N) en dB (B1 esquina); None = ninguna."""
    S = np.array([np.interp(x, gx, Sk) for Sk in Sg])
    xk = ks * p.isd_m
    d = np.sqrt((x[None, :] - xk[:, None]) ** 2 + p.lateral_m ** 2)
    R = -pathloss_db(d) - S  # (n_virt, N)
    if att is not None:
        R = R - att
    # celda física = k mod 3; si dos celdas virtuales comparten celda física (k y k±3, ambas a ≥1,5 ISD
    # en la zona de cambio) se suman en potencia: así la ganancia es continua y no hay saltos.
    Rphys = np.full((N_PHYS, len(x)), -np.inf)
    for ph in range(N_PHYS):
        sel = (ks % N_PHYS) == ph
        Rphys[ph] = 10 * np.log10((10 ** (R[sel] / 10)).sum(axis=0))
    tot_db = 10 * np.log10((10 ** (Rphys / 10)).sum(axis=0))
    G = np.clip(Rphys - tot_db + p.total_db, p.floor_db, 10.0)
    lin = 10 ** (Rphys / 10)
    tot = lin.sum(axis=0)
    with np.errstate(divide="ignore"):
        sinr = 10 * np.log10(lin / np.maximum(tot - lin, 1e-30))
    return Rphys, G, sinr, np.argmax(Rphys, axis=0)


def rsrp_crossing(p: TrajParams, gx, Sg, ks, e0, a, b):
    """Cruce de R_a − R_b (celdas físicas) más cercano a e0 dentro de ±150 m: (x, encontrado, n_cruces)."""
    xf = np.arange(e0 - 150.0, e0 + 150.0 + 1e-9, 0.5)
    Rf = channel(p, xf, gx, Sg, ks)[0]
    dR = Rf[a] - Rf[b]
    idx = np.flatnonzero(np.sign(dR[:-1]) != np.sign(dR[1:]))
    if len(idx):
        xc = xf[idx] + 0.5 * dR[idx] / (dR[idx] - dR[idx + 1])  # interpolación lineal del cero
        return float(xc[np.argmin(np.abs(xc - e0))]), True, int(len(idx))
    return e0, False, 0


def assemble(p, t, x, v, G, sinr, best, W, meta_edges, **extra):
    meta = {"params": asdict(p), "window_m": W, "duration_s": float(t[-1]), "edges": meta_edges,
            "doppler_hz": doppler_hz(p.speed_kmh), "n_samples": len(t), **extra}
    cols = {"t": t, "x": x, "v_kmh": v * 3.6}
    for ph in range(N_PHYS):
        cols[f"g{ph}_db"] = G[ph]
    for ph in range(N_PHYS):
        cols[f"sinr{ph}_db"] = sinr[ph]
    cols["best_phys"] = best
    return cols, meta


def build(p: TrajParams):
    if p.mode == "borde":
        return build_borde(p)
    if p.mode != "corredor":
        raise ValueError(f"modo de trayectoria desconocido: {p.mode}")
    W = p.window_m if p.window_m is not None else DEFAULT_WINDOW.get(int(p.speed_kmh), 150.0)
    W = min(W, p.isd_m / 2)
    edges = [(k + 0.5) * p.isd_m for k in range(p.crossings)]
    if p.start_x_m is None:
        p.start_x_m = max(0.0, edges[0] - W - p.lead_m)
    x_end = edges[-1] + W
    v_win = p.speed_kmh / 3.6
    v_tr = max(p.speed_kmh, p.transit_kmh) / 3.6

    def speed_at(x):
        return v_win if any(abs(x - e) <= W for e in edges) else v_tr

    # integración temporal de la posición (paso dt)
    xs, ts, vs = [p.start_x_m], [0.0], [speed_at(p.start_x_m)]
    while xs[-1] < x_end:
        v = speed_at(xs[-1])
        xs.append(min(xs[-1] + v * p.dt_s, x_end))
        ts.append(ts[-1] + p.dt_s)
        vs.append(v)
    n_tail = int(round(p.tail_s / p.dt_s))
    for _ in range(n_tail):
        xs.append(xs[-1] + v_win * p.dt_s)
        ts.append(ts[-1] + p.dt_s)
        vs.append(v_win)
    x = np.array(xs)
    t = np.array(ts)
    v = np.array(vs)

    # sombreado en grilla espacial (con margen) e interpolación lineal
    ks = np.arange(-1, p.crossings + 2)  # celdas virtuales (incluye la anterior al inicio y la siguiente al final)
    gx = np.arange(p.start_x_m - p.grid_m, x[-1] + 2 * p.grid_m, p.grid_m)
    extra = {}
    if p.drop_db == 0 and p.pause_s == 0:
        _, G, sinr, best = channel(p, x, gx, shadowing(p, gx, ks), ks)
    else:  # escenarios urbanos (§3.1): mismo sombreado y misma grilla que el corredor de esa semilla
        Sg = shadowing(p, gx, ks)
        eq = [rsrp_crossing(p, gx, Sg, ks, e, i % N_PHYS, (i + 1) % N_PHYS) for i, e in enumerate(edges)]
        x_eq = [c[0] for c in eq]
        if p.pause_s > 0:  # mismos pasos de avance; se intercalan muestras detenidas en cada punto de igualdad
            n_pause, pending = int(round(p.pause_s / p.dt_s)), list(x_eq)
            xs2, ts2, vs2 = [xs[0]], [ts[0]], [vs[0]]
            for xi, vi in zip(xs[1:], vs[1:]):
                xs2.append(xi)
                ts2.append(ts2[-1] + p.dt_s)
                vs2.append(vi)
                while pending and xi >= pending[0]:
                    pending.pop(0)
                    for _ in range(n_pause):
                        xs2.append(xi)
                        ts2.append(ts2[-1] + p.dt_s)
                        vs2.append(0.0)
            x, t, v = np.array(xs2), np.array(ts2), np.array(vs2)
        att = None
        if p.drop_db > 0:
            att = np.zeros((len(ks), len(x)))
            for i, xe in enumerate(x_eq):  # celda virtual de origen del borde i: k = i (fila i + 1 de ks)
                att[i + 1] = p.drop_db * np.clip((x - xe) / p.drop_m, 0.0, 1.0)
        _, G, sinr, best = channel(p, x, gx, Sg, ks, att)
        extra["escenario"] = {"drop_db": p.drop_db, "drop_m": p.drop_m, "pause_s": p.pause_s, "x_eq_m": x_eq,
                              "x_eq_por_cruce_rsrp": [c[1] for c in eq]}

    # tiempos de los bordes y de las ventanas
    meta_edges = []
    for i, e in enumerate(edges):
        src_v, dst_v = i, i + 1
        meta_edges.append({
            "x_m": e,
            "t_s": float(np.interp(e, x, t)),
            "t_win_start_s": float(np.interp(max(e - W, p.start_x_m), x, t)),
            "t_win_end_s": float(np.interp(e + W, x, t)),
            "src_phys": src_v % N_PHYS, "dst_phys": dst_v % N_PHYS,
            "type": "intra" if (src_v % N_PHYS, dst_v % N_PHYS) == (0, 1) else "s1",
        })
        if "escenario" in extra:
            meta_edges[-1]["x_eq_m"] = extra["escenario"]["x_eq_m"][i]
    return assemble(p, t, x, v, G, sinr, best, W, meta_edges, **extra)


def build_borde(p: TrajParams):
    """Peatón en el borde (§9): llegada en tránsito y vaivén de ±amp_m alrededor del cruce de RSRP C1 = C2."""
    e0 = 0.5 * p.isd_m
    ks = np.arange(-1, 3)
    gx = np.arange(-p.grid_m, p.isd_m + 2 * p.grid_m, p.grid_m)
    Sg = shadowing(p, gx, ks)
    center, found, n_rsrp = rsrp_crossing(p, gx, Sg, ks, e0, 0, 1)
    lo, hi = center - p.amp_m, center + p.amp_m
    p.start_x_m = max(0.0, lo - p.borde_lead_m)
    v_win, v_tr = p.speed_kmh / 3.6, max(p.speed_kmh, p.transit_kmh) / 3.6
    xs, ts, vs = [p.start_x_m], [0.0], [v_tr]
    while xs[-1] < lo:  # llegada en tránsito
        xs.append(min(xs[-1] + v_tr * p.dt_s, lo))
        ts.append(ts[-1] + p.dt_s)
        vs.append(v_tr)
    t_arr = ts[-1]
    pos, direction = lo, 1.0
    for _ in range(int(round((p.dwell_s + p.tail_s) / p.dt_s))):  # vaivén (la cola sigue el mismo movimiento)
        pos += direction * v_win * p.dt_s
        if pos >= hi:
            pos, direction = 2 * hi - pos, -1.0
        elif pos <= lo:
            pos, direction = 2 * lo - pos, 1.0
        xs.append(pos)
        ts.append(ts[-1] + p.dt_s)
        vs.append(v_win)
    x, t, v = np.array(xs), np.array(ts), np.array(vs)
    _, G, sinr, best = channel(p, x, gx, Sg, ks)
    dwell = (t >= t_arr) & (t <= t_arr + p.dwell_s)
    side = np.sign(x[dwell] - center)
    n_cross = int((side[:-1] * side[1:] < 0).sum() + (side == 0).sum())
    edge = {"x_m": center, "x_geom_m": e0, "t_s": t_arr + p.amp_m / v_win, "t_win_start_s": t_arr,
            "t_win_end_s": t_arr + p.dwell_s, "src_phys": 0, "dst_phys": 1, "type": "intra"}
    return assemble(p, t, x, v, G, sinr, best, p.amp_m, [edge],
                    borde={"centro_m": center, "centro_por_cruce_rsrp": found, "cruces_centro": n_cross,
                           "cruces_rsrp_en_150m": n_rsrp})


def write(cols, meta, out_csv: Path):
    keys = list(cols)
    with open(out_csv, "w") as f:
        f.write(",".join(keys) + "\n")
        for j in range(len(cols["t"])):
            f.write(",".join(f"{cols[k][j]:.3f}" if k != "best_phys" else str(int(cols[k][j])) for k in keys) + "\n")
    out_csv.with_suffix(".json").write_text(json.dumps(meta, indent=2))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--speed", type=float, required=True, help="km/h")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--crossings", type=int, default=2)
    ap.add_argument("--isd", type=float, default=1000.0)
    ap.add_argument("--sigma", type=float, default=6.0)
    ap.add_argument("--dcorr", type=float, default=50.0)
    ap.add_argument("--window", type=float, default=None)
    ap.add_argument("--transit", type=float, default=60.0)
    ap.add_argument("--dt", type=float, default=0.02)
    ap.add_argument("--mode", choices=["corredor", "borde"], default="corredor")
    ap.add_argument("--amp", type=float, default=25.0, help="borde: semiamplitud del vaivén (m)")
    ap.add_argument("--dwell", type=float, default=300.0, help="borde: duración del vaivén (s)")
    ap.add_argument("--drop-db", type=float, default=0.0, help="B1 esquina: caída de la celda de origen (dB)")
    ap.add_argument("--drop-m", type=float, default=20.0, help="B1 esquina: distancia de la caída (m)")
    ap.add_argument("--pause", type=float, default=0.0, help="B2 parada: tiempo detenido en el borde (s)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    p = TrajParams(speed_kmh=a.speed, seed=a.seed, crossings=a.crossings, isd_m=a.isd, sigma_db=a.sigma,
                   dcorr_m=a.dcorr, window_m=a.window, transit_kmh=a.transit, dt_s=a.dt, mode=a.mode, amp_m=a.amp,
                   dwell_s=a.dwell, drop_db=a.drop_db, drop_m=a.drop_m, pause_s=a.pause)
    cols, meta = build(p)
    write(cols, meta, a.out)
    print(f"{a.out}: {meta['duration_s']:.1f} s, {len(meta['edges'])} bordes, ventana ±{meta['window_m']:.0f} m, "
          f"Doppler {meta['doppler_hz']:.1f} Hz" + (f", vaivén: {meta['borde']}" if "borde" in meta else "")
          + (f", escenario: {meta['escenario']}" if "escenario" in meta else ""))


if __name__ == "__main__":
    main()
