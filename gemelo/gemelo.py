#!/usr/bin/env python3
"""Gemelo digital del banco G11: solo lo que decide el handover A3 en srsUE (commit bef8680).

Qué se copia del banco y de srsUE:
  - Perfiles de ganancia del orquestador (sweep/orquestador.py): rampa (con --como-tanda1 o normal),
    escalones y oscilante, con sus tiempos exactos.
  - Margen visto por el UE = COMP · 20·log10(g_vecina / g_servidora)   (COMP = 0,907, §14.3 del informe).
  - Evaluaciones del RRC a intervalos aleatorios (lognormal con mediana = periodo_rrc_ms y dispersión
    sacada del p90 medido): es lo que estira el TTT.
  - Contador del TTT en evaluaciones (rrc_meas.cc:1611-1628): +1 si se cumple la entrada, 0 si no;
    dispara cuando nof_tti_enter > TTT (en "ms" = evaluaciones).
  - Entrada A3: margen > a3 + hys.  Tras el HO se cambia la servidora y el contador vuelve a 0.
  - Filtro L3 (a = 0,5, fc4) sobre muestras de la vecina, que se mide con menos frecuencia que la servidora.
  - Desvanecimiento lento AR(1) por celda y compresión extra por corrida que solo baja el margen.

    from gemelo import Escenario, simular
    n_ho, t_ho = simular(Escenario(a3_db=1, hys_db=0, ttt_ms=128, perfil="escalones",
                                   velocidad="medio", rrc_p50_ms=24))
"""
from dataclasses import dataclass, field
import numpy as np

# --- perfiles del orquestador -------------------------------------------------------------
VELOCIDADES = {"lento": 30.0, "medio": 12.0, "rapido": 5.0}
G_CERCA, G_LEJOS, G_DESTINO = 1.00, 0.50, 0.35
CALENTAMIENTO = 20.0
G_OSC_A, G_OSC_B = (0.85, 0.60), (0.50, 1.00)
SEMIPERIODO = {"lento": 8.0, "medio": 4.0, "rapido": 2.0}
OSCILACION_S = 60.0
MESETA = {"lento": 15.0, "medio": 10.0, "rapido": 5.0}
ESCALONES_S = 80.0


@dataclass
class Params:
    """Parámetros físicos/calibrables del gemelo (valores por defecto = calibración 21/11)."""
    comp: float = 0.907            # compresión fija del margen (5,46 / 6,02)
    comp_extra_max: float = 0.02   # compresión extra por corrida, U(0, max), solo hacia abajo
    sigma_fad_db: float = 0.02     # desvanecimiento lento por celda (margen medido p10–p90: 5,45–5,49 dB)
    tau_fad_s: float = 0.25
    sigma_med_db: float = 0.02     # ruido de cada muestra de medición
    filtro_a: float = 0.5          # filterCoefficient fc4 → a = 0,5^(4/4)
    t_vecina_s: float = 0.2        # cada cuánto llega una muestra nueva de la vecina (sin carga)
    vecina_por_rrc: float = 170.0  # + este múltiplo del periodo RRC: con 19 ms → ~3,2 s entre muestras (demo nativa)
    dur_ho_s: float = 0.218        # duración del HO (VM intra 218 ms; nativo 60 ms)
    # medido en 92 corridas srsRAN nativas con cgroup (medir_retraso.py / medir_muestras.py, 21/11):
    lat_vecina_por_rrc: float = 0.0  # la muestra de la vecina es de la señal de hace k × periodo RRC (≈ 68)
    serv_por_rrc: float = 0.0        # la servidora se muestrea cada k × periodo RRC (≈ 18); 0 = en cada evaluación
    lat_serv_por_rrc: float = 0.0    # retraso de la muestra de la servidora (≈ 15)
    dt_ruido_s: float = 0.05       # rejilla del ruido de canal


@dataclass
class Escenario:
    a3_db: float
    hys_db: float
    ttt_ms: int
    perfil: str = "escalones"      # rampa | escalones | oscilante
    velocidad: str = "medio"
    rrc_p50_ms: float = 1.06       # mediana del intervalo entre evaluaciones del RRC
    rrc_sigma_ln: float = 0.0      # dispersión lognormal del intervalo (ln(p90/p50)/1,2816)
    como_tanda1: bool = False      # rampa: 1 ciclo, reposo y cola de 12 s
    traza: tuple = None            # perfil "traza": (t_s array, margen_db array) relativo a la celda 1
    rrc_iv_ms: np.ndarray = None   # intervalos RRC medidos (ms): si se dan, se remuestrean en bloques (cgroup)
    rrc_bloque: int = 0            # 0 = iid; > 0 = bloques contiguos de ese largo (conserva las ráfagas)
    params: Params = field(default_factory=Params)


def perfil_ganancias(esc):
    """Devuelve (t, g0, g1) en nodos; entre nodos el orquestador interpola linealmente.
    t = 0 es el inicio del calentamiento."""
    nodos = [(0.0, G_CERCA, G_LEJOS), (CALENTAMIENTO, G_CERCA, G_LEJOS)]
    t = CALENTAMIENTO

    def ir(dur, g0, g1):
        nonlocal t
        t += dur
        nodos.append((t, g0, g1))

    def quieto(dur):
        ir(dur, nodos[-1][1], nodos[-1][2])

    if esc.perfil == "escalones":
        h = MESETA.get(esc.velocidad, 10.0)
        ir(2.0, *G_OSC_A); quieto(h)
        t0 = t
        while t - t0 < ESCALONES_S:
            ir(1.0, *G_OSC_B); quieto(h)
            ir(1.0, *G_OSC_A); quieto(h)
        quieto(10.0)
    elif esc.perfil == "oscilante":
        s = SEMIPERIODO.get(esc.velocidad, 1.0)
        ir(2.0, *G_OSC_A)
        t0 = t
        while t - t0 < OSCILACION_S:
            ir(s, *G_OSC_B); ir(s, *G_OSC_A)
        quieto(10.0)
    elif esc.perfil == "rampa":
        d = VELOCIDADES[esc.velocidad]
        ciclos, reposo, cola = (1, 12.0, 12.0) if esc.como_tanda1 else (2, 10.0, 10.0)
        for _ in range(ciclos):
            ir(d, G_DESTINO, G_CERCA); quieto(reposo)
            ir(d, G_CERCA, G_LEJOS); quieto(reposo)
        quieto(cola)
    else:
        raise ValueError(esc.perfil)
    return np.array(nodos)


def margen_nominal(esc, t):
    """Margen celda2 − celda1 (dB) en los instantes t, ya con la compresión fija."""
    if esc.traza is not None:
        tt, mm = esc.traza
        return np.interp(t, tt, mm)
    n = perfil_ganancias(esc)
    g0 = np.interp(t, n[:, 0], n[:, 1])
    g1 = np.interp(t, n[:, 0], n[:, 2])
    return esc.params.comp * 20 * np.log10(g1 / g0)


def duracion(esc):
    if esc.traza is not None:
        return float(esc.traza[0][-1])
    return float(perfil_ganancias(esc)[-1, 0])


def _ar1(rng, n, dt, tau, sigma):
    if sigma <= 0:
        return np.zeros(n)
    rho = np.exp(-dt / tau)
    e = rng.normal(0, sigma * np.sqrt(1 - rho ** 2), n)
    x = np.empty(n)
    x[0] = rng.normal(0, sigma)
    for i in range(1, n):
        x[i] = rho * x[i - 1] + e[i]
    return x


def _remuestrear(rng, iv, T, bloque):
    """Intervalos remuestreados de los medidos hasta cubrir T (iid o en bloques contiguos)."""
    n = int(T / iv.mean() * 1.2) + 100
    if bloque <= 0 or bloque >= len(iv):
        return rng.choice(iv, n)
    k = n // bloque + 1
    ini = rng.integers(0, len(iv) - bloque, k)
    return np.concatenate([iv[i:i + bloque] for i in ini])


def simular(esc, rng=None, devolver_traza=False):
    """Una corrida. Devuelve (n_ho, lista de instantes de HO en s desde el inicio del calentamiento)."""
    rng = rng if rng is not None else np.random.default_rng()
    p = esc.params
    T = duracion(esc)

    # 1 · instantes de evaluación del RRC
    med = esc.rrc_p50_ms / 1000.0
    if esc.rrc_iv_ms is not None:
        iv = _remuestrear(rng, np.asarray(esc.rrc_iv_ms) / 1000.0, T, esc.rrc_bloque)
    else:
        n_est = int(T / (med * np.exp(esc.rrc_sigma_ln ** 2 / 2)) * 1.2) + 100
        iv = med * np.exp(esc.rrc_sigma_ln * rng.standard_normal(n_est)) if esc.rrc_sigma_ln > 0 \
            else np.full(n_est, med)
    te = np.cumsum(iv)
    while te[-1] < T:
        te = np.concatenate([te, te[-1] + np.cumsum(iv)])
    te = te[te < T]

    # 2 · canal: margen nominal + desvanecimiento de cada celda + compresión extra
    c = 1.0 - rng.uniform(0, p.comp_extra_max)
    tg = np.arange(0, T + p.dt_ruido_s, p.dt_ruido_s)
    f1 = _ar1(rng, len(tg), p.dt_ruido_s, p.tau_fad_s, p.sigma_fad_db)
    f2 = _ar1(rng, len(tg), p.dt_ruido_s, p.tau_fad_s, p.sigma_fad_db)

    # muestras de la vecina: cada t_vecina_s (+ múltiplo del periodo RRC), con jitter
    tv_paso = p.t_vecina_s + p.vecina_por_rrc * med
    tv = np.cumsum(tv_paso * rng.uniform(0.8, 1.2, int(T / tv_paso) + 10))
    tv = tv[tv < T]

    def rsrp_rel(celda, t):
        """RSRP relativo de cada celda (celda 1 = 0 dB de referencia + fading)."""
        m = c * margen_nominal(esc, t)
        if celda == 1:
            return np.interp(t, tg, f1)
        return m + np.interp(t, tg, f2)

    # muestras (instantáneas + ruido) en la rejilla de la vecina, para las dos celdas: la servidora
    # se mide en cada evaluación; la vecina solo cuando llega muestra. Se aplica el filtro L3 a cada una.
    def filtrar(x):
        y = np.empty_like(x)
        y[0] = x[0]
        a = p.filtro_a
        for i in range(1, len(x)):
            y[i] = (1 - a) * y[i - 1] + a * x[i]
        return y

    # muestras de la servidora: en cada evaluación (por defecto) o en su propia rejilla con retraso
    if p.serv_por_rrc > 0:
        ts_paso = p.serv_por_rrc * med
        tsv = np.cumsum(ts_paso * rng.uniform(0.8, 1.2, int(T / ts_paso) + 10))
        tsv = tsv[tsv < T]
        idx_s = np.clip(np.searchsorted(tsv, te, side="right") - 1, 0, None)
    lat_v, lat_s = p.lat_vecina_por_rrc * med, p.lat_serv_por_rrc * med
    cel = {}
    for k in (1, 2):
        if p.serv_por_rrc > 0:
            xs = rsrp_rel(k, np.maximum(tsv - lat_s, 0)) + rng.normal(0, p.sigma_med_db, len(tsv))
            xs = filtrar(xs)[idx_s]
        else:
            xs = filtrar(rsrp_rel(k, te) + rng.normal(0, p.sigma_med_db, len(te)))
        xv = rsrp_rel(k, np.maximum(tv - lat_v, 0)) + rng.normal(0, p.sigma_med_db, len(tv))
        cel[k] = (xs, filtrar(xv))
    idx_v = np.clip(np.searchsorted(tv, te, side="right") - 1, 0, None)

    # 3 · TTT en evaluaciones, con cambio de servidora tras cada HO
    umbral = esc.a3_db + esc.hys_db
    servidora = 1
    hos = []
    i0 = 0                                 # en el calentamiento el margen es −5,5 dB: no dispara
    t_ultimo_ho, valor_al_dejarla = -1.0, None
    while i0 < len(te):
        vec = 2 if servidora == 1 else 1
        ms = cel[servidora][0][i0:]                 # servidora: filtrada en cada evaluación
        mn = cel[vec][1][idx_v[i0:]].copy()         # vecina: último valor filtrado disponible
        if valor_al_dejarla is not None:
            # la vecina es la celda que se acaba de dejar: hasta su próxima muestra vale lo que
            # medía como servidora en el momento del HO (no la muestra vieja de la rejilla lenta)
            vieja = tv[idx_v[i0:]] < t_ultimo_ho
            mn[vieja] = valor_al_dejarla
        cond = (mn - ms) > umbral
        # longitud de racha de True hasta cada índice
        pos = np.arange(len(cond))
        ult_falso = np.maximum.accumulate(np.where(~cond, pos, -1))
        racha = pos - ult_falso
        disp = np.nonzero(racha > esc.ttt_ms)[0]
        if len(disp) == 0:
            break
        t_disp = te[i0 + disp[0]]
        t_fin = t_disp + p.dur_ho_s
        hos.append(t_disp)
        valor_al_dejarla, t_ultimo_ho = ms[disp[0]], t_disp
        servidora = vec
        i0 = int(np.searchsorted(te, t_fin, side="right"))
    if devolver_traza:
        return len(hos), hos, te, cel, idx_v
    return len(hos), hos


def sigma_desde_p90(p50, p90):
    if not (p50 and p90) or p90 <= p50:
        return 0.0
    return float(np.log(p90 / p50) / 1.2816)


if __name__ == "__main__":
    rng = np.random.default_rng(0)
    for a3, ttt, rrc, s in [(1, 128, 1.06, 0), (3, 480, 1.06, 0), (3, 480, 24, 0.05),
                            (3, 128, 24, 0.05), (3, 480, 49, 0.05), (6, 128, 2, 0)]:
        e = Escenario(a3_db=a3, hys_db=0, ttt_ms=ttt, rrc_p50_ms=rrc, rrc_sigma_ln=s,
                      params=Params(dur_ho_s=0.06))
        print(a3, ttt, rrc, [simular(e, rng)[0] for _ in range(5)])
