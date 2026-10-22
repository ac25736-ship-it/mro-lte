# Diccionario de datos — barrido v1

Los genera `analysis/parse_kpi.py --collect runs/sweep --out data/dataset.csv --edges-out data/dataset_edges.csv
--events-out data/dataset_events.csv` a partir de los logs crudos de cada corrida (`ue.log` de srsUE, `ping.txt`,
`traj.json`, `play.json`, `params.json`, `timing.json`). La tabla con intervalos de confianza la genera
`analysis/ci_table.py`.

## Definiciones comunes

- **Evento:** una línea del `ue.log` de srsUE 23.11 con nivel RRC `info`, identificada por su texto exacto (ver el
  docstring de `parse_kpi.py`). Los instantes están en segundos Unix.
- **Ventana:** un evento está "en ventana" si cae en [t_win_start − 0,5 s, t_win_end + 2 s] de algún borde de
  `traj.json`. El tramo de ventana se recorre a la velocidad del escenario. Los KPI principales cuentan solo eventos
  en ventana; los del tránsito rápido van a las columnas `*_transit`.
- **Borde:** el cruce entre dos celdas virtuales vecinas. Se asigna al evento el borde cuyo instante nominal
  (`t_s`) está más cerca. Tipos: `intra` (C1→C2, mismo eNB) y `s1` (C2→C3 y C3→C1, entre eNB).
- **T_store = 1 s:** tiempo después de un HO dentro del cual un RLF se atribuye a ese HO (TS 36.300 §22.4.2).
- **Hueco de ping:** el mayor intervalo entre respuestas consecutivas del ping (`-D -i 0.01`, 100 paquetes/s) que
  toca [t − 0,5 s, t + 1,5 s] alrededor de un HO o [t − 0,5 s, t + 12 s] alrededor de un RLF. Cada hueco se asigna a
  un solo HO (el primero en el tiempo). Resolución ≈ 10 ms.

## `data/dataset.csv` — una fila por corrida (192)

| Columna | Unidad | Descripción / cálculo |
|---|---|---|
| `run_id` | — | `v<vel>_o<offset>_h<hys>_t<TTT>_s<semilla>` |
| `speed_kmh` | km/h | Velocidad dentro de las ventanas (3, 30 o 60) |
| `seed` | — | Semilla de la trayectoria y del sombreado (CRN: una por velocidad) |
| `offset_db` | dB | Offset de A3 (dB reales; el IE emitido vale ×2, verificado por el aire) |
| `hys_db` | dB | Histéresis de A3 (dB reales; IE ×2) |
| `ttt_ms` | ms | Time-to-trigger |
| `crossings` | bordes | Bordes recorridos (1 a 3 km/h, 3 a 30/60 km/h) |
| `window_m` | m | Semiancho de la ventana alrededor de cada borde |
| `fading` | — | Siempre `none` (sin fast fading) |
| `prb` | PRB | Ancho de banda (25 = 5 MHz) |
| `interf` | — | Modelo de interferencia: `ue` = SINR con vecinas a plena carga (parche de srsUE) |
| `load` | 0–1 | Carga supuesta de las vecinas (1,0) |
| `qout_db` | dB | Umbral de out-of-sync sobre min(SNR, SINR a plena carga) (−8) |
| `n_ho_att` | eventos | Comandos de HO recibidos (`Received HO command`) |
| `n_ho_ok` | eventos | HO completados (`HO to PCI=… successful`) |
| `n_ho_fail_t304` | eventos | Fallos de HO por expiración de T304 |
| `n_rlf` | eventos | RLF detectados (`Detected Radio-Link Failure`), sin contar el RLF que sigue ≤ 0,5 s a un fallo de T304 |
| `n_late` | eventos | HO tardío: RLF sin HO en los T_store previos, con reconexión en otra celda; o fallo de T304 con reconexión en la celda destino |
| `n_early` | eventos | HO prematuro: RLF ≤ T_store tras un HO con reconexión en la celda origen; o fallo de T304 con reconexión en la celda origen |
| `n_wrong` | eventos | HO a celda equivocada: RLF ≤ T_store tras un HO con reconexión en una tercera celda |
| `n_rlf_other` | eventos | RLF con reconexión en la misma celda (no se atribuye a la configuración de HO) |
| `n_unknown` | eventos | RLF sin reconexión observable |
| `n_reest_ok` | eventos | RLF resueltos con `rrcConnectionReestablishment` |
| `n_drop` | eventos | RLF que terminan en IDLE (reestablecimiento rechazado o T311) y una nueva conexión |
| `n_pp_1s`, `n_pp_2s`, `n_pp_5s` | eventos | Ping-pong: pares de HO A→B, B→A con t(cmd B→A) − t(ok A→B) < 1, 2 o 5 s |
| `ho_gap_ms_mean`, `ho_gap_ms_max` | ms | Media y máximo del hueco de ping por HO exitoso |
| `rlf_gap_ms_mean` | ms | Media del hueco de ping por RLF |
| `hof_rate` | 0–1 | (late + early + wrong) / (n_ho_att + n_late) |
| `pp_rate_1s`, `pp_rate_2s`, `pp_rate_5s` | 0–1 | n_pp_Ts / n_ho_ok |
| `n_edges` | bordes | Bordes de la trayectoria (= `crossings`) |
| `hof_per_edge` | eventos/borde | (late + early + wrong) / n_edges |
| `pp_per_edge` | eventos/borde | n_pp_1s / n_edges |
| `ho_per_edge` | eventos/borde | n_ho_ok / n_edges (lo ideal es 1) |
| `*_transit` | eventos | Los mismos conteos, pero fuera de las ventanas (tránsito a 60 km/h); todos son 0 en v1 |
| `traj_s` | s | Duración de la reproducción de la trayectoria (`timing.json`) |

## `data/dataset_edges.csv` — una fila por borde (448)

Repite las columnas de parámetros de `dataset.csv` (desde `run_id` hasta `qout_db`), más:

| Columna | Unidad | Descripción / cálculo |
|---|---|---|
| `edge` | — | Índice del borde en la corrida (0, 1, 2) |
| `edge_type` | — | `intra` o `s1` |
| `n_ho_ok`, `n_late`, `n_early`, `n_wrong`, `n_rlf_other` | eventos | Como en `dataset.csv`, contando solo los eventos asignados a este borde (en ventana o no) |
| `n_pp_1s`, `n_pp_2s`, `n_pp_5s` | eventos | Ping-pong entre los HO de este borde |
| `hof` | 0/1 | 1 si hubo al menos un fallo (late, early o wrong) en el borde |
| `ho_exec_ms_mean` | ms | Media de t(HO ok) − t(comando de HO): ejecución RRC |
| `ho_gap_ms_mean` | ms | Media del hueco de ping de los HO del borde |
| `rlf_reconn_ms_mean` | ms | Media de t(reconexión) − t(RLF). Reconexión = `rrcConnectionReestablishment` recibido, o bien `Connection Setup` terminado tras IDLE. **Es el plano de control: no incluye T310 ni el restablecimiento del plano de usuario** |
| `rlf_gap_ms_mean` | ms | Media del hueco de ping de los RLF del borde. Incluye T310 y la recuperación del plano de usuario |

## `data/dataset_events.csv` — una fila por evento (548)

Repite las columnas de parámetros, más:

| Columna | Unidad | Descripción / cálculo |
|---|---|---|
| `event` | — | `ho` (HO exitoso), `rlf` o `ho_fail` |
| `t_unix` | s | Instante del comando de HO o del RLF |
| `edge`, `in_win` | — | Borde asignado y si el evento cae en ventana |
| `class` | — | `ok` (HO), `late`, `early`, `wrong`, `rlf_other`, `unknown` |
| `src`, `dst` | PCI | HO: origen y destino. RLF: celda servidora y celda de reconexión |
| `exec_ms` | ms | Solo HO: ejecución RRC |
| `gap_ms` | ms | Hueco de ping (ver las definiciones comunes) |
| `reconn_how` | — | Solo RLF: `reest`, `drop` o `none` |
| `reconn_ms` | ms | Solo RLF: t(reconexión) − t(RLF) |

## `results/kpi_por_combinacion.csv` — una fila por (velocidad, offset, hys, TTT) (192)

| Columna | Unidad | Descripción / cálculo |
|---|---|---|
| `speed_kmh`, `offset_db`, `hys_db`, `ttt_ms` | — | Combinación |
| `runs`, `edges` | — | Corridas y bordes sumados (en v1: 1 corrida; 1 o 3 bordes) |
| `n_ho_ok` … `n_pp_5s` | eventos | Conteos sumados |
| `hof`, `hof_lo`, `hof_hi` | 0–1 | HOF con IC de Wilson al 95 % |
| `pp1*`, `pp5*` | 0–1 | Ping-pong (T = 1 y 5 s) / HO exitosos, con IC de Wilson |
| `fail_per_edge*` | eventos/borde | Fallos por borde con IC exacto de Poisson (Garwood) |
| `ho_per_edge` | eventos/borde | HO exitosos por borde |
| `ho_gap_ms_mean` | ms | Media de `ho_gap_ms_mean` de las corridas |
| `margen_db` | dB | offset_db + hys_db (solo en `results/zonas_margen.csv`) |
