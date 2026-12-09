# Datos procesados

Solo hay CSV ya procesados. Los logs crudos de los barridos (`ue.log`, `enb*.log`, de 50–70 MB por corrida)
no están en el repo. Como evidencia queda un recorte de un handover S1 en [`ejemplos/`](ejemplos/).

| Archivo / carpeta | Filas | Qué es | Lo genera |
|---|---|---|---|
| `corridas_todas.csv` | 354 | **Dataset del ML**: una fila por corrida de la VM (tanda 1 + tanda 2 + rampa limpia) | `ml/armar_dataset.py` |
| `vm/tanda1/` | 96 | Rampa con la VM cargada (25–27/10) | `sweep/` (orquestador + cierre) |
| `vm/tanda2/` | 96 escenarios · 162 corridas | Escalones; varias repeticiones por escenario | `sweep/` + `juntar_tanda.py` |
| `vm/rampa_limpia/` | 96 | Rampa repetida sin carga (96/96 completas) | `sweep/` |
| `nativo_intra/` | 16 | Barrido intra-eNB en Ubuntu nativo vs. VM | orquestador `--modo intra` |
| `demo_runs/` | 46 corridas | `resumen.json` + `eventos.jsonl` de la demo nativa (18–20/11), para el replay de la web | `web/servidor.py` |
| `historial_corridas.csv` | 45 | Historial de la demo al 20/11. **Es el que usan `gemelo/validar.py` y `ml/ml2`** (41 corridas completas) | `web/servidor.py` |
| `historial_corridas_20261208.csv` | 58 | Historial de la demo al 08/12, con las corridas lanzadas por el controlador MRO | `web/servidor.py` |
| `ejemplos/s1_nativo/` | — | Escenario S1 de referencia (a3 1 dB, hys 0, TTT 128, escalones medio): 8 HO de 58–71 ms, logs recortados al primer HO | orquestador `--modo s1` |

## `corridas_todas.csv`

| Columna | Significado |
|---|---|
| `fuente` | `tanda1_cargada`, `tanda2` o `rampa_limpia` |
| `perfil` | `rampa` o `escalones` (movimiento del usuario emulado por el broker) |
| `escenario` | nombre `a3-A_hys-H_ttt-T_VEL[_esc]`, con A y H en unidades de `rr.conf` (pasos de 0,5 dB) |
| `periodo_rrc_ms` | mediana del intervalo entre evaluaciones de medida del RRC del UE (`ue.log`). Mide la carga del terminal: 1–2 ms limpio, decenas de ms con carga |
| `handovers` | número de handovers completados en la corrida |
| `a3_db`, `hys_db`, `ttt_ms` | parámetros A3 en dB y ms |
| `velocidad` | `lento` / `medio` / `rapido` (rampa de 30 / 12 / 5 s) |
| `umbral_db` | `a3_db + hys_db`: lo que la vecina debe superar a la servidora |
| `ttt_ef_s` | TTT efectivo = `ttt_ms × periodo_rrc_ms / 1000`. srsUE cuenta el TTT en evaluaciones, no en ms |
| `limpia` | `periodo_rrc_ms <= 5` |
| `hubo_ho` | **etiqueta**: 1 si `handovers > 0` |

El modelo usa solo las filas con `umbral_db < 5,46` (el margen máximo que mide el UE en el banco): 318 corridas.

## Archivos por tanda (`vm/*/`)

**`carga_escenarios.csv`** (`sweep/medir_carga.py`): una fila por escenario.
`id, escenario, perfil, a3_offset_db, hysteresis_db, ttt_ms, velocidad, estado, handovers, duracion_s, inicio_utc`,
`rtt_medio_ms` (ping por el túnel), `llamadas_rrc`, `periodo_rrc_ms` / `periodo_rrc_p90_ms` (mediana / p90 del
intervalo RRC), `evaluaciones_a3`, `a3_cumplida` (evaluaciones con la condición A3 cumplida), `racha_max_ms`,
`informes_tx` (measurement reports enviados), `avisos_lentitud`, `ttt_efectivo_s`.

**`corridas.csv`** (tanda 2, `sweep/juntar_tanda.py`): todas las corridas vistas de cada escenario.
`origen` es la carpeta original del barrido en la VM, `limpia` indica si `periodo_rrc_ms <= 5` y `elegida`
marca la corrida que se quedó para el escenario.

**`margen_escenarios.csv`** (tanda 2, `sweep/medir_margen.py`): margen A3 que mide el UE en la meseta favorable
de los escalones (`margen_med_db`, `p10`, `p90`, `max`) y `frac_sobre_umbral`. De aquí sale el 5,46 dB.

**`bitacora.csv`**: estado de cada escenario del orquestador (`ok` / error, nº de HO, duración, hora).

**`dataset_completo.csv` / `dataset_final.csv`**: una fila por handover (de `parse_ho.py`). `dataset_final` es el mismo
con el signo del margen corregido por `cerrar_barrido.py`. Columnas principales: `t_disparo` (measurement report),
`t_inicio`, `t_exito`, `clase` (intraeNB / S1), `pci_servidora`, `rsrp_*_dbm`, `margen_db`, `duracion_ho_ms`,
`segundos_desde_ho_previo`, `ping_pong`, `resultado`, parámetros A3, `g0_disparo` / `g1_disparo` (ganancias del
broker al disparar) y `margen_ganancia_db = 20·log10(g_destino/g_servidora)`.

**`dataset_escenarios.csv`**: una fila por escenario, incluidos los que no tuvieron HO (`etiqueta`:
`handover_ok`, `sin_condicion`, `handover_tardio`), con éxitos, fallos, ping-pong, informes y pérdida de ping.

## `nativo_intra/`

`comparacion.csv`: por escenario, HO en nativo (`nativo_intra`), `rrc_ms` nativo, HO y RRC en la VM
(`vm_intra`, `vm_rrc`; varios valores separados por espacio si hubo repeticiones) y HO en S1 (`vm_s1`).
`referencia_vm.csv`: lo mismo desde la VM. Por escenario: `dataset.csv` (HO), `dataset_rsrp.csv` (RSRP en el
tiempo: `t, tipo, pci, rsrp_dbm, rsrq_db`) y `ganancias.csv` (`t, cell_gain0, cell_gain1` del broker).
Resumen en [`nativo_intra/RESULTADO.md`](nativo_intra/RESULTADO.md).

## `historial_corridas*.csv` (demo en vivo)

`run` (id = carpeta), `inicio_local`, `a3_db`, `hys_db`, `ttt_ms`, `carga` (`ninguna`/`media`/`alta`, y `calib25`/`calib50` en las corridas de calibración), `umbral_db`,
`p_sellada` (P(HO) del Random Forest, sellada al terminar el calentamiento), `rrc_sellado_ms`, `ho` (HO medidos),
`prediccion`, `acierto`, `califica` (si la corrida cuenta para las métricas), `clase_mro` (correcto, ping-pong,
incompleto, tardío, fallido), `rrc_final_ms`, `informes`, `duracion_s`, `ram_min_mb`, `temp_max_c`,
`origen` (`manual` / `controlador`), `rrc_decision_ms` y `run_origen` (corrida en la que se basó el controlador).

Los datos del drive test están en [`../drivetest/`](../drivetest/) y los del gemelo en [`../gemelo/datos/`](../gemelo/datos/).
