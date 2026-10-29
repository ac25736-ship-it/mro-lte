# Bitácora técnica — Grupo 11 (MRO LTE emulada)

## 2026-10-19 — Fase 0: verificación del equipo
- Equipo: i3-12100F (4C/8T, AVX2), 31 GiB RAM, Ubuntu 24.04.3, kernel 7.0. Veredicto 🟢 (ver `hardware_report.md`).
- No hay sudo sin contraseña: los pasos con sudo irán en `scripts/setup_*.sh` y los ejecutará el usuario.
- GCC/CMake no instalados todavía.
- `check_hw.sh`: `systemd-detect-virt` devuelve código ≠ 0 cuando la salida es "none", y eso duplicaba la salida. Corregido. Como no hay `/sys/class/power_supply`, se usa `chassis_type` para saber si es un equipo de escritorio.
- `-Werror` en GCC 13: el `CMakeLists.txt` de `release_23_11` define `option(ENABLE_WERROR ... ON)` y solo agrega `-Werror` si esa opción está activa (líneas 101 y 541–544). Decisión: compilar con `-DENABLE_WERROR=OFF`, sin parchear el código. Los avisos siguen apareciendo, pero ya no detienen la compilación, y el binario es el mismo. Se descarta Docker para no complicar netns, SCTP, ZMQ y la prioridad RT.

## 2026-10-19 — Fase 1: instalación
- `setup_deps.sh` (lo ejecutó el usuario con sudo, en su terminal, porque el prompt `!` no puede pedir la contraseña): instaló la toolchain, las librerías, GNU Radio 3.10.9.2, MongoDB 8.0.34 y Open5GS 2.8.0.
- **Problema:** `mongod` 8.0.34 no arranca: *"Linux kernel versions 6.19 and newer has a known incompatibility"* (SERVER-121912). El TCMalloc de MongoDB 8.x viola el ABI de `rseq` del kernel ≥ 6.19, y este equipo tiene el 7.0. Sin la base de datos, `open5gs-hssd` y `open5gs-pcrfd` quedaron en bucle de reinicio.
  **Solución** (decisión del usuario): MongoDB **7.0** en Docker (`scripts/mongo_docker.sh`, solo en 127.0.0.1:27017, volumen `open5gs-mongo-data`). MongoDB 7.0 usa el TCMalloc anterior, que no tiene el problema. El `mongod` nativo quedó deshabilitado. Se descartaron el workaround con `GLIBC_TUNABLES` (MongoDB reporta que no es fiable) y bajar el kernel.
- srsRAN compilado con `-DENABLE_WERROR=OFF`. CMake avisa *"Package 'ZeroMQ' not found"* (por pkg-config), pero después lo encuentra: `Found libZEROMQ`, `ZEROMQ_FOUND=TRUE`. La primera versión de `build_srsran.sh` validaba ZeroMQ con un grep demasiado laxo; se corrigió para buscar `^-- Found libZEROMQ`. Plugin activo: `libsrsran_rf_zmq.so`.
- MME: PLMN 001-01, TAC 7 (`setup_open5gs.sh`, copia del original en `/etc/open5gs/mme.yaml.orig`, diff en `configs/open5gs/`). S1-MME en 127.0.0.2:36412/SCTP; GTP-U del SGW-U en 127.0.0.6.
- Suscriptor de prueba IMSI 001010123456780 (Milenage, APN `internet`) registrado con `scripts/add_subscriber.sh`.

## 2026-10-19 — Fase 2: línea base de 1 celda
- `scripts/run_baseline.sh` (con sudo): 1 celda ZMQ de 25 PRB, srsUE en el netns `ue1` y Open5GS. Resultados en `runs/baseline/` y `results/baseline_*`.
- Attach EPS-AKA correcto. La secuencia S1AP y NAS completa quedó en los pcap (S1Setup → Attach/Auth/SMC → InitialContextSetup → Attach complete). La parte NAS tarda 0,9 s. Los ~12 s que pasan entre el arranque del UE y el attach son la búsqueda de celda y la sincronización por ZMQ.
- DL TCP 16,81 Mbit/s (92 % del pico teórico de 18,3; en el E2 fueron 16,0), UL TCP 8,94 Mbit/s y RTT medio de 31,9 ms (en el E2 fue 29). El máximo de 123 ms corresponde al primer ping (el UE envía un Scheduling Request desde el estado inactivo).
- Radio durante el DL: MCS 28, BLER 0, `rf_o`/`rf_u`/`rf_l` = 0. **Ojo:** RSRP = 60 dB y SNR ≈ 137 dB. El canal ZMQ es ideal, sin ruido ni pérdidas, así que estos valores absolutos no tienen sentido físico. En las Fases 3 y 4 la RSRP útil va a ser la *relativa* entre celdas, controlada con las ganancias del broker. Hay que revisar si conviene agregar AWGN (canal de srsUE) para que haya RLF reales.
- Prueba de carga: CPU media del 7,6 % y ningún núcleo por encima del 19 % durante 60 s de DL. No hubo avisos de tiempo real. Hay mucho margen para 3 celdas.
- Problemas que aparecieron:
  1. Con el locale `es_PE`, `awk printf` escribe "12,5" con coma decimal. Se fuerza `LC_ALL=C` en awk y en mpstat, y el parser acepta las dos formas.
  2. Los pcap de srsRAN usan DLT de usuario (S1AP = USER3, NAS = USER1). Se agregó `scripts/decode_pcap.sh`.
  3. `powerprofilesctl set performance` deja el governor en `powersave`. Con `intel_pstate` es normal: el perfil sube el EPP a `performance`, que es lo que importa.

## 2026-10-19 — Fase 3: multicelda y primer handover
**Decisiones del usuario**
- Unidades A3: srsENB copia `a3_offset`/`hysteresis` del `rr.conf` al IE de 36.331, que va en **pasos de 0,5 dB** (srsUE `rrc_meas.cc:794,864`: `Off = 0.5*a3_offset`). El `a3_offset = 6` del ejemplo equivale a **3 dB**. Decisión: la configuración **por defecto pasa a ser 3 dB / Hys 0 / TTT 480 ms** (el valor real de srsRAN), y en el informe se corrige lo dicho en el E2. El barrido usa dB reales: `orchestrator/gen_rr.py` convierte (×2) y valida rangos y valores de TTT.
- Sudo: `scripts/setup_sudo_window.sh` instala `/etc/sudoers.d/mro-lte` (`timestamp_type=global`, 15 min). El usuario abre la ventana con `sudo -v` y la cierra con `sudo -k`.

**Topología.** eNB1 0x19B (C1 PCI 1 en rf_port 0, C2 PCI 6 en rf_port 1; 127.0.1.1); eNB2 0x19C (C3 PCI 11; 127.0.1.2). Los PCI%3 son distintos y los root_seq_idx también (204/264/324). Las vecinas intra-eNB las agrega srsENB solo; en `meas_cell_list` se declara solo la vecina S1. Puertos ZMQ (tx:rx): C1 2101:2100, C2 2201:2200, C3 2301:2300, UE 2001:2000.

**Resultados** (`results/fase3_ho.txt`, A3 3/0/480, rampa de 10 s, 6 dB/s de diferencia)
- Intra-eNB C1→C2: HO a los 6,33 s de la rampa (lo esperado era ≈6,0 s: cruce a 5 s + 0,5 s por el offset + 0,48 s de TTT; el resto es el filtro L3 con k = 4). Ejecución RRC de 52 ms y un hueco de ping de 76 ms (2 paquetes perdidos con `-i 0.01`).
- S1 C2→C3: secuencia S1AP completa en la captura de `lo`: HandoverRequired → HandoverRequest → Ack → HandoverCommand → ENB/MMEStatusTransfer → HandoverNotify (77 ms después del Command) → UEContextRelease (successful-handover). Ejecución RRC de 55–58 ms y hueco de ping de 82–99 ms.
- **HO tardío y RLF reales sin agregar ruido:** con una rampa de 2 s y A3 6/3/640, el UE pasa por out-of-sync → T310 (200 ms) → RLF → restablecimiento en PCI 6. La interferencia de la otra celda en el mismo canal (las celdas se suman en el broker) alcanza. Los temporizadores RLF quedan los de `sib.conf`: T310 = 200 ms, N310 = 1, T311 = 10 s, N311 = 1, T301 = 100 ms. **Son parte del modelo y no se cambian.**

**Problemas y soluciones**
1. **Broker al 525 % de CPU** (3 celdas): los `noise_source_c` (4 ramas de gaussianas a 5,76 Msps) seguían corriendo aunque la amplitud fuera 0. Ahora el ruido solo se instancia con `--noise-db`, y el broker bajó al 128 %. Con 3 celdas, UE e iperf3 DL, la CPU media del sistema queda en 44,6 % y ningún núcleo pasa del 57 %; no hay underflow/late. Si hace falta ruido: usar `analog.fastnoise_source_c` (tabla precalculada).
2. Los pcap S1AP de srsENB quedaban vacíos porque `kill_all` hacía SIGKILL a los 1,5 s. Ahora se espera la salida limpia (UE → eNB → broker), con hasta 10–15 s antes de SIGKILL. Además se captura S1AP y GTP-C en `lo` con tshark (`s1ap_lo.pcapng`), lo que incluye el lado del MME.
3. `tshark -w archivo` como root da *Permission denied* (dumpcap). Se usa `-w -` con redirección del shell.
4. `pkill -f broker/handover_broker.py` mató la shell que lo había invocado, porque su línea de comandos contenía el mismo texto. Ahora el broker se detiene por PID (`/run/mro-lte-broker.pid`).
5. `ho_check.py` marcaba como fallo el texto "Actions upon handover and reestablishment" (es parte de un HO normal). Los patrones de fallo ahora son los textos exactos de srsUE: `Timer T310 expired`, `Detected Radio-Link Failure`, `RRC Connection Reestablishment to`, `Max RLC reTx`, `MAC indicated RA problem`.
6. Con iperf3 saturando la celda, el ping pierde paquetes por colas llenas (29 en un HO) y no por el HO. **Para el barrido:** medir la interrupción con ping (o UDP a baja tasa), sin saturar.

## 2026-10-19 — Fase 4: trayectorias y canal
**Modelo** (`orchestrator/trajectory.py`)
- Corredor **virtual** con sitios cada ISD = 1 km y 50 m de separación lateral. La celda virtual k se emula con la celda física k mod 3, así el UE recorre el corredor sin fin y cada borde es un HO real: C1→C2 (intra), C2→C3 (S1) y C3→C1 (S1, de eNB2 a eNB1). Las celdas virtuales que caen en la misma celda física se suman en potencia, así la ganancia es continua.
- Pérdidas TR 36.814: `128.1 + 37.6 log10(d_km)`, d ≥ 35 m. Sombreado log-normal σ = 6 dB, autocorrelación exponencial (d_corr = 50 m) y correlación entre sitios de 0,5. Se genera con AR(1) en una grilla de 5 m interpolada linealmente, con semilla. Ganancia del broker = RSRP relativa + 85 dB, recortada a [−80, +10] dB, actualizada cada 20 ms (`play_trajectory.py`).
- Sin ruido térmico: con ISD de 1 km y macro a 46 dBm, la SNR en el borde es ≈ 21 dB, así que el escenario está limitado por interferencia. Con sombreado, la SINR de la mejor celda en el borde llega a unos −3 dB. Un RLF aparece cuando el UE se queda en la celda equivocada (ver la prueba de HO tardío de la Fase 3).
- Velocidad: dentro de ±W del borde (W = 50/150/500 m para 3/30/60 km/h) se usa la velocidad del escenario. Afuera, el UE se mueve a max(v, 60 km/h) para ahorrar tiempo. El UE arranca 150 m antes de la primera ventana (C1 domina por ≥ 13,7 dB). Cambios de ganancia: p99 de 20–26 dB/s, todos en el tránsito o en celdas débiles.

**Fast fading: se descartó** (decisión del usuario)
- Con el emulador de srsUE (`channel.dl.fading.model = epa7 / etu149`), el UE **no encuentra la celda** ("ProcError while searching for PLMNs"), ni siquiera con EPA a 7 Hz. Sin fading funciona. Además, el emulador se aplica a la señal ya sumada (las 3 celdas tendrían el mismo fading) y usa una semilla fija (`0x1234*i`). No se depuró el C.
- En el broker con GNU Radio: `channels.fading_model` (plano, 8 sinusoides) llega a 4,7 Msps (123 % de un núcleo por celda) y `selective_fading_model2` (ETU) a 0,5 Msps. Ninguno alcanza el tiempo real a 5,76 Msps.
- Decisión: **sin fast fading**, igual que el modelo numérico del E2 (TR 36.814 + sombreado + L3 con k = 4). La velocidad influye por la tasa de cambio del sombreado y de la ruta frente al TTT y al filtro L3. Es una limitación para el informe. `run_traj.sh` mantiene `FADING=auto` por si alguien lo arregla.

**Presupuesto** (`orchestrator/budget.py`, `docs/presupuesto_tiempo.txt`)
- Sin optimizar, solo el peatón ocuparía 43 h. Con ventanas, tránsito rápido y arranque cerca de la primera ventana: **plan B aprobado**, con 3 bordes por corrida, 1 semilla común por velocidad (CRN) y 192 corridas ≈ **17 h**. Plan guardado en `configs/sweep_plan.yaml`. Validación de la Fase 6 con semillas 1001–1005.
- Con CRN, todas las combinaciones de una velocidad ven el mismo sombreado. Las diferencias entre combinaciones son entonces pareadas y tienen mucha menos varianza. Para la CV agrupada, la unidad independiente es el **borde** (los bordes están separados 1 km ≫ 50 m de d_corr).

**Piloto** (`runs/pilot_60`, 60 km/h, 3 bordes, A3 3/0/480): 5 HO (C1→C2→C1→C2 en el primer borde por el sombreado, con 6 s entre cambios, que no cuenta como PP con T_PP = 1 s; C2→C3 por S1; C3→C1 por S1). Ejecución RRC de 44–47 ms, hueco de ping ≤ 77 ms y ningún paso atrasado. Overhead medido: arranque 13,3 s + apagado 11,0 s.

**Problemas**
1. `--gains-db -2.84,...` fallaba porque argparse toma el valor negativo como una opción. Ahora se pasa como `--gains-db=...`.
2. `pkill -f <patrón>` mató otra vez la shell que lo llamaba, porque el patrón aparecía en su línea de comandos. Regla: nunca escribir `pkill -f` en la línea de comandos. Se agregó `scripts/cleanup.sh` (patrones con ruta absoluta y `pkill -x`).

## 2026-10-19 — Fase 5: barrido, parser de KPI y validación
**Herramientas.** `orchestrator/sweep.py` (reanudable con `done.flag`, reintentos, timeout por corrida + `cleanup.sh`, velocidades intercaladas, `chown` en un `finally` también ante SIGTERM). `scripts/run_traj.sh` (una corrida). `analysis/parse_kpi.py` (eventos RRC de srsUE con los textos exactos de 23.11; clasificación TS 36.300 §22.4.2; T_store = 1 s; PP con 1/2/5 s; interrupción por huecos de ping; asignación de cada evento a su borde). `analysis/ci_table.py` (Wilson para tasas, Garwood para eventos/borde).

**Problema 1 — ventanas demasiado estrechas (plan B → B3).** En la primera corrida del mini-barrido (peatón, A3 0/0/128) hubo 3 PP de menos de 1 s en x ≈ 640 m, **fuera** de la ventana de ±50 m, o sea en el tránsito a 60 km/h. La trayectoria muestra un cruce real del sombreado (C1 ≈ C2). Con 200 semillas: ±50 m cubre el 41 % de los cambios de mejor celda, ±100 m el 73 %, ±150 m el 91 % y ±200 m el 98 % (p50 = 63 m, p95 = 168 m del borde nominal). **Decisión del usuario: plan B3**, con peatón ±150 m y 1 borde (intra), vehículo ±200 m y 3 bordes, metro con la celda completa y 3 bordes: 192 corridas, ≈ 15,5 h. El KPI principal cuenta solo eventos en ventana ([inicio − 0,5 s, fin + 2 s]); los del tránsito se reportan como `*_transit`. La corrida vieja quedó en `runs/mini_old_w50/`.

**Problema 2 — HO falso por medición vieja de srsUE.** Revisión manual del único fallo de HO (60 km/h, A3 0/0/128, t = 141,7 s): el UE pidió HO a C1 con RSRP_C1 = 26,4 frente a una servidora de 26,0, pero en ese momento C1 estaba ~16 dB por debajo de C3. Causa:
- srsUE había medido C1 por última vez en t = 139,07 s (26,8) y conservó ese valor;
- en t ≈ 140 s las tres ganancias bajaron ~14 dB a la vez (componente común del sombreado, ρ_site = 0,5) y la RSRP de la servidora cayó de 41 a 26;
- A3 comparó el valor viejo con la servidora actualizada, el UE no pudo sincronizar con C1 y vino T304 (2 s) → restablecimiento en C3. El parser lo clasificó bien según la definición (prematuro), pero el evento era un artefacto.

`srsue/hdr/stack/rrc/rrc_cell.h:49` define `neighbour_timeout_ms = 5000`. Correcciones:
1. **Broker con potencia total constante** (`trajectory.py`): g_c = R_c − 10·log10(Σ 10^(R/10)) − 10 dB, como un AGC. La SINR no cambia.
2. **Parche en srsUE** `neighbour_timeout_ms` 5000 → 400 ms (decisión del usuario), en `patches/srsue_neighbour_timeout.patch`, aplicado de forma idempotente por `build_srsran.sh`. En nuestros logs srsUE mide las vecinas detectables cada 210 ms (p50 y p90); solo el 2 % de los intervalos supera 400 ms. 400 ms son 2 periodos de medición de 36.133.

Los resultados del mini-barrido anterior quedaron en `runs/mini_old_artefacto/` (no válidos: mezclan el código viejo con el corregido).

**Otros.**
- Con una build existente, CMake toma ZeroMQ de la caché y no imprime "Found libZEROMQ". `build_srsran.sh` también acepta `ZEROMQ_FOUND:INTERNAL=TRUE` de `CMakeCache.txt`.
- Si el barrido se corta, `runs/mini` puede quedar con dueño root. Por eso se agregó el `finally` con `chown`.
- La ventana de sudo de 15 min puede vencer durante un barrido largo. El barrido se lanza **como root una sola vez** (`sudo .venv/bin/python orchestrator/sweep.py ...`), así que no depende de la ventana; solo hace falta sudo para detenerlo.

**Problema 3 — HOF = 0: no había interferencia real (2026-10-19/20).** El mini-barrido corregido dio HOF = 0 en las 12 corridas. En `v30_o6_h3_t640` el UE pasó 5,6 s con una SINR "verdadera" (vecinas cargadas) < −8 dB, mínimo −16 dB, sin RLF. Causa: las celdas emuladas están **vacías** (solo CRS, sync y control). Los PCI 1/6/11 tienen desplazamientos de CRS distintos, y srsUE decide in/out-of-sync con la SNR de su estimador sobre CRS (`phy_common.cc:805`, umbral 3 dB), así que esa SNR nunca baja. Decisión del usuario: **vecinas a plena carga** (como el modelo SINR del E2).
- *Intento 1: ruido DL en el broker* igual a Σ vecinas de la servidora real (seguida en vivo desde `ue.log`). Hallazgos:
  1. `fastnoise_source_c.set_amplitude()` regenera la tabla (137 ms por llamada). Ahora la amplitud es fija y el nivel se fija con `multiply_const`.
  2. La métrica `dl_snr` de `ue_metrics.csv` no es la SNR de sincronización: es otro estimador y queda en ~90.
  3. Calibración (`scripts/calib_noise.sh`, `analysis/calib_noise.py`, PHY en debug): SNR_srsUE = g − n + 72,80 dB (pendiente 0,997), pero **el estimador se satura en ~+1 dB** (una SNR verdadera de −10 dB se reporta como 1,2). El umbral de 3 dB por defecto equivale a ≈ −1,4 dB verdadero.
  4. **Es inviable:** con el ruido, el estimador de RSRP de srsUE no descuenta el ruido. La RSRP de servidora y vecinas queda comprimida en ~48–50 dB y A3 no se dispara nunca (0 reportes, todo termina en RLF).
- *Solución adoptada (decisión del usuario): parche en srsUE* `patches/srsue_insync_fullload_sinr.patch`. srsUE ya calculaba una SINR a partir de la RSRP de las vecinas, pero dividiendo la interferencia por la fracción de CRS (vecinas vacías). El parche agrega `avg_sinr_full_db = RSRP_serv − 10log10(Σ RSRP_vecinas + ruido)` (vecinas a plena carga) y decide in/out-of-sync con min(SNR del estimador, SINR a plena carga) frente a `--phy.in_sync_snr_db_th = −8` (Qout de 36.133). El broker queda sin ruido, así que las RSRP y A3 siguen limpias. Limitación: el throughput de datos no sufre la interferencia, solo la sincronización y los RLF.
- Verificación (30 km/h, semilla 12, 3 bordes): con A3 3/0/480 hay 3 HO limpios y 0 out-of-sync. Con 6/3/640 hay **3 HO tardíos** (SINR a plena carga = −8 dB → T310 → RLF). En el borde intra-eNB el UE se restablece en C2. En los S1, el eNB destino rechaza el restablecimiento ("no rnti context", srsENB no tiene recuperación de contexto por X2) → IDLE → nueva conexión. Ahora existe el compromiso tardío ↔ ping-pong.
- `run_traj.sh`: `INTERF = ue` (por defecto) | `broker` | `none`. `sweep_plan.yaml`: `interference.mode = ue`, `qout_db = −8`.

## 2026-10-20 — Fase 5: mini-barrido validado y barrido completo
**Mini-barrido** (`runs/mini`, 12 corridas, 07:00–07:58, todas OK al primer intento). KPI en `data/mini_dataset.csv` (28 bordes) y `results/mini_kpi_por_combinacion.csv`. La tabla del mini anterior (no válida) quedó como `results/mini_old_kpi_por_combinacion.csv`.

| A3 (offset/hys/TTT) | 3 km/h | 30 km/h | 60 km/h |
|---|---|---|---|
| 0/0/128 | 1 HO limpio | 17 HO, 9 PP (≤5 s), 4 PP (≤1 s) | 7 HO, 4 PP (≤5 s), 2 PP (≤1 s) |
| 2/1/256 | limpio | 3 HO limpios | 3 HO limpios |
| 3/0/480 (defecto) | limpio | 3 HO limpios | 3 HO limpios |
| 6/3/640 | 1/1 HO tardío (RLF) | 3/3 tardíos | 3/3 tardíos |

- Ya se ve el compromiso: la configuración agresiva produce ping-pong y la conservadora, HO tardío con RLF (HOF = 1, IC Wilson 95 % [0,44; 1] con 3 bordes). Las intermedias dan 1 HO por borde. Ejecución con hueco de ping de ~67–78 ms.
- Desaparecieron los problemas 2 y 3 del 2026-10-19: no hay HO prematuros por mediciones viejas y ya existe HOF.
- **Detalle pendiente en `parse_kpi.py`:** en `v60_o0_h0_t128_s13` hubo 3 HO en < 1 s (borde 1) dentro de un mismo hueco de ping de 728 ms. Ese hueco se asigna a los 3 HO, así que `ho_gap_ms_mean` sube a 354 ms. Los eventos y la clasificación están bien. Corregir en la Fase 6: contar cada hueco una sola vez.
- **Decisión:** validación OK → `touch runs/GO_FULL` (09:50).

**Barrido completo** (`scripts/run_night.sh`, plan B3, 192 corridas: 64 combinaciones × 3 velocidades). Empezó a las 09:50, fin estimado 2026-10-21 01:20. A las 19:47 llevaba 123/192 OK, sin fallos ni reintentos. Duración por corrida: 400 s (3 km/h), 257 s (30 km/h), 212 s (60 km/h).
- **Pausa a pedido del usuario** (2026-10-20, 21:51): se detuvieron `run_night.sh` y `sweep.py` (kill por PID) y se corrió `cleanup.sh`. Hechas 149/192, todas OK; la corrida 150 (`v60_o6_h0_t256_s13`) quedó a medias y se repite al reanudar. Reanudar con `sudo nohup .venv/bin/python orchestrator/sweep.py --plan full > runs/sweep_resume.log 2>&1 &` (43 pendientes, ~3,5 h).
- **Reanudado** 2026-10-21 07:02 (`runs/sweep_resume.log`): 43 pendientes, fin estimado 10:29.
- **`parse_kpi.py` corregido** (2026-10-21): cada hueco de ping se asigna a un solo HO, el primero que lo toca en orden temporal; los siguientes toman su mayor hueco libre. La interrupción total se conserva. Mini: `v60_o0_h0_t128` 354 → 160 ms y `v30_o0_h0_t128` 74 → 68 ms; el resto no cambia. `data/mini_*` y `results/mini_kpi_por_combinacion.csv` regenerados.
- **Barrido completo terminado** 2026-10-21 10:27: 192/192 OK (3,42 h de reanudación), entorno limpio y `runs/sweep` con dueño `alex`. Dataset en `data/dataset.csv` (192 corridas) y `data/dataset_edges.csv` (448 bordes). Tablas en `results/kpi_por_combinacion.csv` y `results/resumen_barrido.txt`.

## 2026-10-21 — Resultados del barrido completo
- Solo aparecen **fallos tardíos**: 0 prematuros y 0 a celda equivocada. Ningún evento en el tránsito, así que las ventanas B3 alcanzan.
- **Variable dominante: el margen offset + hys.**
  - Margen ≤ 2 dB: ping-pong a 30/60 km/h (PP5: 49 y 30 en total), nunca a 3 km/h.
  - Margen 3–4 dB: **0 fallos y 0 PP5 en las 3 velocidades**.
  - Margen ≥ 5 dB: HO tardío y RLF. A 3 km/h solo desde 8 dB (offset 6 con hys 2–3).
- **TTT:** más TTT aumenta los fallos (30 km/h: 4 → 16; 60 km/h: 4 → 20 de 128 a 640 ms) y reduce los PP5 (17 → 7 y 10 → 4). Su efecto es menor que el del margen.
- **Combinaciones limpias:** 56/64 a 3 km/h, 34/64 a 30 km/h y 30/64 a 60 km/h. Interrupción mediana por HO: 73–76 ms.
- **RLF en borde S1:** terminan en "drop" (nueva conexión: 28 a 30 km/h, 35 a 60 km/h). Los RLF intra-eNB se restablecen.
- **Ojo:** la configuración por defecto 3/0/480 (margen 3) **no está en la grilla** (offset ∈ {0, 2, 4, 6}). Se evalúa en la validación de la Fase 6, junto a la configuración aprendida, con las semillas 1001–1005.
- **Limitación:** 1 semilla por velocidad (CRN), así que con 1 o 3 bordes por combinación cada celda de la grilla tiene IC anchos. Las conclusiones se apoyan en los patrones agregados (margen y TTT), no en celdas individuales.

## 2026-10-21 — Cierre de la Fase 5: verificación y documentación
**1. Unidades A3 verificadas por el aire.** Con `scripts/decode_a3.sh` (tshark sobre `enb1_mac.pcap`; DLT 149 = UDP con framing `mac-lte`, heurística `mac_lte_udp`) se decodificó el `measConfig` del RRCConnectionReconfiguration en 5 corridas:

| Corrida | a3-Offset | hysteresis | timeToTrigger |
|---|---|---|---|
| v30_o0_h0_t128 | 0 dB (IE 0) | 0 dB (0) | ms128 |
| v30_o2_h1_t256 | 2 dB (IE 4) | 1 dB (2) | ms256 |
| v60_o4_h2_t480 | 4 dB (IE 8) | 2 dB (4) | ms480 |
| v30_o6_h3_t640 | 6 dB (IE 12) | 3 dB (6) | ms640 |
| v03_o6_h3_t640 | 6 dB (IE 12) | 3 dB (6) | ms640 |

`gen_rr.py` sí multiplica por 2: los dB del dataset son los reales y **no hace falta corregir nada** (no se agregaron columnas `*_real`).

**3. Tiempos de interrupción y reestablecimiento.** `parse_kpi.py` ahora también escribe tiempos por borde en `dataset_edges.csv` (`ho_exec_ms_mean`, `ho_gap_ms_mean`, `rlf_reconn_ms_mean`, `rlf_gap_ms_mean`) y un CSV por evento (`--events-out data/dataset_events.csv`). `dataset.csv` no cambia (verificado con `cmp`). Eventos en ventana:
- HO exitoso (n = 453): ejecución RRC con mediana de 46 ms (P90: 47). Hueco de ping con mediana de **75 ms** (P90: **87**).
- RLF (n = 95, todos tardíos):
  - RLF → reconexión RRC: mediana de 185 ms (P90: 253). Es solo el plano de control, sin contar T310.
  - **Hueco de ping:** mediana de **444 ms** (P90: **548**).
  - Por tipo: restablecimiento (n = 32; 30 intra y 2 S1) con mediana de 199 ms (P90: 296); caída y nueva conexión (n = 63; 62 S1 y 1 intra) con mediana de 486 ms (P90: 548).
- **Hallazgo: corte de 54 s en `v60_o4_h3_t256_s13`, borde 1 (S1).**
  - El RLF ocurrió en C2 con un HO S1 hacia C3 ya preparado: srsENB 2 había recibido el HandoverRequest, pero el comando no llegó al UE.
  - El UE pidió restablecimiento en C3 y srsENB 2 lo aceptó ("Found old UE Context … performing handover"), pero el portador nunca se conmutó (no hubo HandoverNotify/path switch).
  - El plano de usuario quedó caído 54 s, hasta el siguiente RLF.
  - Es un 1 % de los RLF y una limitación de srsENB. Infla las medias, así que para w se usan mediana y P90.

**4–7.** Documentos y figuras nuevos:
- `docs/manifest_barrido_v1.md` (hashes, versiones, parches, radio, semillas, equipo y duración: 15,36 h efectivas);
- `docs/diccionario_datos.md`;
- figuras en `results/figs/` (`analysis/figs_barrido.py`; también genera `results/zonas_margen.csv`);
- `docs/plan_validacion.md`: preregistro con w = 0,25 (cociente de interrupción PP/RLF de 0,32–0,34), 5 configuraciones, 3/30/45/60 km/h, semillas 1001–1005, H1–H3 y 95 corridas ≈ 7,3 h.

**8. Limpieza.**
- No quedan procesos srs*, broker, reproductor, tshark ni iperf3, ni netns `ue*`.
- Siguen activos los 17 servicios systemd de Open5GS y su `ogstun` (el EPC debe quedar arriba).
- Espacio: `runs/` 3,6 GB (`runs/sweep` 2,9 GB, de los cuales 1,96 GB son capturas; 2,44 GB de capturas en total); `data/` 176 kB; `results/` 0,5 MB. Hay 477 GB libres.

**9. Git.** `.ctxt` (contexto NAS de srsUE, se reescribe en cada corrida y contiene `k_asme`) se sacó del índice y se ignora, igual que `*.pcapng`. `runs/` ya estaba ignorado.

## 2026-10-21 — Valor A3 por defecto: ¿6/0/480 o 3/0/480? → 3/0/480 (confirmado)
Se revisó la contradicción con el E1/E2, que dicen "a3_offset = 6, hysteresis = 0, TTT = 480".
- **(a) Ejemplo de srsRAN** (`srsenb/rr.conf.example`, commit `eea87b1`): `a3_offset = 6; hysteresis = 0; time_to_trigger = 480;`.
- **(b) Código:** no hay valor por defecto. `enb_cfg_parser.cc:1382–1387` exige `a3_offset` (si falta, da *"Missing a3_offset field for A3 event"* y el parseo falla) y lo copia sin convertir: `event_a3().a3_offset = (int)root[i]["a3_offset"]`. Lo mismo con `hysteresis` (línea 1436). Sin `meas_report_desc` y con `ho_active`, srsENB no arranca (línea 1511). srsUE lo interpreta como IE de 36.331: `Off = 0.5 * a3_offset` y `hyst = 0.5 * hysteresis` (`rrc_meas.cc:794, 864`).
- **(c) Base del orquestador:** las plantillas `rr_enb*.conf.tmpl` escriben `${A3_OFFSET_HALF_DB}` = 2 × dB (`gen_rr.py`).
- **Evidencia por el aire:**
  - `runs/mini/v30_o3_h0_t480_s12` (rr.conf con `a3_offset = 6`, como el ejemplo) emitió **a3-Offset = 3 dB (IE 6)**.
  - `runs/sweep/v30_o6_h3_t640_s12` (rr.conf con `a3_offset = 12`) emitió **6 dB (IE 12)**.

  El número del rr.conf **es** el IE: no son dB.
- **Conclusión:** el "6" del E1/E2 son 6 pasos de 0,5 dB, o sea **3 dB**. El default real sigue siendo **3/0/480**, que **no está en la grilla** (el offset solo toma 0/2/4/6). No se modifica ninguna tabla. La premisa "srsRAN toma estos valores en dB (6 dB → IE 12)" era una lectura invertida de la verificación del 2026-10-21: el IE 12 salió de un rr.conf que decía 12, no 6.
- **A modo informativo:** si el default fuera 6/0/480 (margen de 6 dB), caería en la zona de HO tardío. En el barrido, offset 6 / hys 0 / TTT 480 dio 0 fallos a 3 km/h (1 borde), 1 HO tardío en 3 bordes a 30 km/h y 1 HO tardío en 3 bordes a 60 km/h, sin ping-pong (ver `data/dataset.csv`).
- `docs/plan_validacion.md`: se fijó δ = 0,10 por borde (justificación en tiempo de interrupción), el método del intervalo (bootstrap pareado por semilla, B = 10 000, percentiles, más la permutación de signos como complemento) y la sensibilidad con w separado (w_intra = 0,75, w_S1 = 0,25, y la grilla 4 × 4). La comparación frente a DEF sigue siendo de no inferioridad.
- **Historial de git:** `git log --all -- '*.ctx'` no devuelve nada. En cambio, `.ctxt` (contexto NAS de srsUE con `k_asme` de la USIM de prueba) **sí está en el historial**: se agregó en `ef1d3c4` (Fase 2), se modificó en `8cc920e`, `1e0802d` y `440d0a1`, y se borró en `c714b43`. En ese momento no se reescribió nada (el repo no tiene remoto); la reescritura se hizo después, ver "Historial reescrito".

## 2026-10-21 — Determinismo: repetición con la misma semilla
Se repitieron 2 combinaciones del barrido v1 con la misma semilla y el mismo entorno que `sweep.py` (`runs/determinismo/`, 21:11–21:19, `cleanup.sh` al final: limpio).
- **Entradas idénticas:** `traj.csv` y `traj.json` son idénticos bit a bit (sha256), y también los `rr_enb*.conf`.
- **Resultados:**

| Combinación | Eventos | Conteos y clasificación | PP 1/2/5 s | Fallos | Desfase de instantes | Interrupción |
|---|---|---|---|---|---|---|
| `v30_o0_h0_t128_s12` (ping-pong) | misma secuencia de 17 HO | idénticos | 4/8/9 = 4/8/9 | 0 = 0 | −40 a +66 ms | hueco medio de HO 64 → 67 ms; máximo 77 → 97 ms |
| `v30_o6_h3_t640_s12` (tardío) | misma secuencia de 3 RLF (reest, drop, drop) | idénticos | 0 | 3 tardíos = 3 | +6 a +17 ms | hueco medio de RLF 380 → 373 ms |

- **Conclusión: el resultado NO es idéntico bit a bit.** La emulación corre en tiempo real (ZMQ, planificación del SO, fase del ping a 10 ms respecto del HO), así que hay **variabilidad entre corridas con la misma semilla**:
  - los instantes de los eventos varían ±70 ms;
  - el hueco de ping por evento varía hasta ~20 ms (un HO pasó de 75 a 97 ms).
- En estas 2 combinaciones los **KPI de conteo** (HO, fallos, PP con T = 1/2/5 s y su clasificación) fueron **idénticos**.
- **Límite de esta prueba:** con un desfase de ±70 ms, un par de HO separado por casi exactamente T_pp, o un borde donde el RLF apenas ocurre (SINR al borde de Qout durante T310), podría cambiar de clase entre repeticiones. Con 2 combinaciones no se puede estimar esa tasa. Las conclusiones por zonas no dependen de casos aislados, pero los valores de una celda individual de la grilla llevan este ruido además del de la semilla.
- **Consecuencia para la Fase 6** (ya prevista en `docs/plan_validacion.md` §3): la variabilidad intra-semilla entra en el error del bootstrap por semilla. No se agregan repeticiones.

## 2026-10-21 — Ajustes previos a la Fase 6
- **Tags:** `barrido-v1` queda en `c714b43` (no se movió). Se agregó `fase5-cierre` en `fa36a5d`.
- **`docs/plan_validacion.md`:**
  - **(a) Regla de decisión:** el límite más conservador entre el bootstrap pareado por semilla y el IC t pareado (gl = n − 1). Se documentó la resolución: con 5 semillas, 126 remuestreos distintos y p mínimo de 1/32 en la prueba de signos.
  - **(b)** DEF, RULE y ML con 10 semillas (1001–1010) a 3, 30, 45 y 60 km/h; OG1 y OG2 siguen con 5. Son 150 corridas, ≈ 11,4 h, en 2 sesiones.
  - **(c)** T_pp = 1 s para J (2 y 5 s como sensibilidad).
  - **(d)** Orden: el ML y RULE se definen solo con el barrido v1; las configuraciones por velocidad (incluida 45 km/h) se congelan en `configs/validation_configs.yaml`, con commit y tag `validacion-congelada`, antes de la primera corrida.
  - **Nota sobre gl:** el pedido decía "gl = 4", que corresponde a 5 semillas. Con 10 semillas, gl = 9. El plan usa gl = n − 1 en cada caso.
- **T_pp = 1 s cambia la lectura de las zonas:** en el barrido v1 hubo 15 PP con T = 1 s, contra 79 con T = 5 s. Con T = 1 s, margen 2 dB ya no da ping-pong y margen 1 solo da a 30 km/h (TTT 256/480). `analysis/figs_barrido.py` genera `costo_margen_ttt.png` con T = 1 s y `costo_margen_ttt_pp{2,5}.png` como sensibilidad. δ = 0,10 es permisivo con un PP aislado (0,083 por corrida de 3 bordes); queda declarado en el plan.
- **`docs/resumen_presentacion.md`:** nota de corrección del E1/E2 ("offset 6 dB" → 6 pasos de 0,5 dB = 3 dB).

## 2026-10-21 — Historial reescrito: `.ctxt` eliminado con git filter-repo
- **Respaldo previo** (historial completo, verificado con `git bundle verify`): `~/mro-lte-respaldo-2026-10-21.bundle` (925 kB).
- **Comando:** `git filter-repo --invert-paths --path .ctxt --force` (git-filter-repo 2.x instalado con pip en un venv temporal; el repo no tiene remoto).
- **Verificación:**
  - `git log --all --name-only` ya no muestra ningún archivo `.ctxt`. Las 2 coincidencias de `git log --all --stat | grep ctxt` son texto de mensajes de commit.
  - El árbol de cada commit nuevo es idéntico al del viejo sin `.ctxt`, comparando `ls-tree -r` contra el bundle (12/12).
  - Los tags apuntan a los commits equivalentes.
- filter-repo también tradujo los hashes abreviados que aparecían en los mensajes de commit. En esta bitácora y en el manifiesto se reemplazaron los hashes citados por los nuevos.

| Commit | Hash viejo | Hash nuevo |
|---|---|---|
| Fase 2: línea base | `e4e732d` | `ef1d3c4` |
| Fase 3: HO intra y S1 | `64239b2` | `8cc920e` |
| Fase 4: trayectorias | `f9e86e9` | `1e0802d` |
| Fase 5 (WIP) | `ee32a8d` | `440d0a1` |
| run_night.sh (código de orquestación del barrido) | `6731fa5` | `8171cc3` |
| Fase 5 cerrada — tag `barrido-v1` | `c5c736b` | `c714b43` |
| A3 por defecto confirmado | `22f289b` | `52a72e8` |
| Determinismo — tag `fase5-cierre` | `806a470` | `fa36a5d` |
| Ajustes del plan de validación | `aedf794` | `d463640` |
| Tag `barrido-v1` (objeto) | `67f228cc` | `970dc403` |
| Tag `fase5-cierre` (objeto) | `216d0c0c` | `0fabd66c` |

No cambian: `905c974` (Fase 0), `d36612f`, `3cb6dc8` (Fase 1).

## 2026-10-21 — RULE redefinida como MRO por umbrales (especificación, sin ejecutar)
- `docs/plan_validacion.md` §2.1: RULE pasa a ser una MRO clásica por umbrales, ejecutada offline sobre `results/kpi_por_combinacion.csv`.
  - PP con T_pp = 1 s; parte de m = 3 (2/1), TTT = 480 (el estado de la grilla equivalente a DEF 3/0/480).
  - umbral_hof = 0,10 tardíos/borde (= δ); umbral_pp = 0,40 PP/borde (= δ/w).
  - Paso: 1 dB de margen sobre una tabla fija m → (offset, hys); si el margen está en un extremo, se mueve el TTT. Los fallos se corrigen primero.
  - Parada: convergencia, extremo, oscilación o 20 iteraciones.
  - 45 km/h: interpolación lineal entre 30 y 60 km/h, porque está equidistante de las dos.
- El escalado de TTT de 36.331 queda como `REF-SS`: referencia descriptiva con 5 semillas, fuera de H1–H3.
- Total de validación: 175 corridas ≈ 13,5 h.
- **No se ejecutó RULE ni se entrenó el ML.** Siguiente paso: escribir `analysis/mro_rule.py`, commitearlo y recién entonces ejecutarlo.

## 2026-10-21 — RULE ejecutada (offline): RULE-def y RULE-mal
Primero se agregó a §2.1 el segundo punto de partida y se commiteó `analysis/mro_rule.py` (`e609f54`, antes de ejecutarlo). Después se ejecutó; salidas en `results/mro_rule_trayectorias.csv` y `results/figs/mro_rule_trayectorias.png`.

| Inicio | 3 km/h | 30 km/h | 45 km/h (interp.) | 60 km/h | 45 solo 30 / solo 60 (ref.) |
|---|---|---|---|---|---|
| RULE-def 2/1/480 | 2/1/480 | 2/1/480 | 2/1/480 | 2/1/480 | 2/1/480 / 2/1/480 |
| RULE-mal 6/0/480 | **6/0/480** (no se mueve) | 6/0/480 → **4/1/480** | 6/0/480 → **4/1/480** | 6/0/480 → **4/1/480** | 4/1/480 / 4/1/480 |

- **RULE-def** no se mueve en ninguna velocidad: J = 0 en el inicio, como se había previsto.
- **RULE-mal:**
  - A 30 y 60 km/h, 6/0/480 tiene L = 1/3 tardíos por borde (> 0,10). Baja un paso de margen (m 6 → 5 = 4/1) y converge en 1 iteración, con L = P = 0.
  - A 3 km/h no hay fallos con margen 6 (1 borde), así que se queda en 6/0/480.
  - La interpolación para 45 km/h y las dos variantes de referencia coinciden (4/1/480), así que la elección del método para 45 km/h no influye.
- **Fragilidad (para el informe):**
  1. La decisión de bajar se apoya en **1 solo HO tardío en 3 bordes** (una semilla); a 3 km/h, en 1 solo borde sin fallo.
  2. **4/1/480 queda en el borde de la zona de HO tardío:** sus vecinas 4/1/640 y 4/2/480 tienen 1 tardío en 3 bordes a 30 km/h, y 2 y 1 a 60 km/h.
  3. RULE-mal a 3 km/h se queda en margen 6 dB, que en el barrido v1 es seguro a 3 km/h (la zona de fallos empieza en 8 dB), pero solo con 1 borde de evidencia.
  
  La validación con 10 semillas dirá si esa configuración aguanta.
- **Configuración para la comparación principal (`RULE` = RULE-mal):** 3 km/h 6/0/480; 30, 45 y 60 km/h 4/1/480. **Todavía no está congelada** (falta el ML).

## 2026-10-21 — Especificación del ML (§2.2 del plan), antes de entrenar
- Se escribió §2.2 de `docs/plan_validacion.md`:
  - hipótesis (RULE se detiene en el primer punto sin fallos; el ML debería recomendar puntos más al centro) y limitación (los umbrales de RULE equivalen a tolerancia cero con 1–3 bordes);
  - datos por borde (y_late binario, y_pp = PP de 1 s);
  - 3 modelos con hiperparámetros fijos: GLM, GB con monotonía y RF;
  - selección por CV dejando una velocidad fuera, con log-loss + 0,25 · devianza de Poisson;
  - recomendación por argmin del P90 de J sobre 200 réplicas bootstrap, en 637 candidatos válidos del IE;
  - distancias d_late y d_pp.
- **Desvío respecto del preregistro anterior:** la "regla de selección del ML" de §2 (GLM de conteos por corrida y argmin de la J predicha) se reemplazó por §2.2 **antes de entrenar ningún modelo**. Ningún modelo se había ajustado hasta este commit.

## 2026-10-21 — ML entrenado y configuraciones congeladas
`analysis/ml_train.py` se commiteó (`b1c9ce5`) antes de entrenar. Después se cambió solo la posición de la leyenda de la figura, sin tocar ningún resultado: la figura se regeneró y se comprobó que el P90 reproduce el del CSV.

**CV dejando una velocidad fuera** (`results/ml_cv.csv`; L = log-loss + 0,25 · devianza de Poisson):

| Modelo | 3 km/h fuera | 30 km/h fuera | 60 km/h fuera | Media |
|---|---|---|---|---|
| GLM | 11,58 (devianza de PP = 45,3: extrapola mal con log v) | 0,222 | 0,191 | 3,998 |
| **GB monótono** | 0,214 | 0,247 | 0,169 | **0,210** |
| RF | 0,187 | 0,321 | 0,212 | 0,240 |

Modelo final: **GB**, con un 0,07 % de pares vecinos que violan la monotonía (≤ 5 %).

**Recomendaciones** (`results/ml_recomendaciones.csv`, `results/figs/ml_mapa_j.png`):

| Velocidad | ML (P90 de J) | ML (J media) | d_late / d_pp del ML | RULE-mal | d_late / d_pp de RULE-mal | DEF: d_late / d_pp |
|---|---|---|---|---|---|---|
| 3 | **0/0/640** | 0/0/640 | 7 / ≥0 (cens.) | 6/0/480 | 1 / ≥6 | 4 / ≥3 |
| 30 | **2/0/160** | 2/0/160 | 6 / **0,5** | 4/1/480 | 1 / 4,5 | 3 / 2,5 |
| 45 | **2/0/160** | 2/0/160 | 6 / **0,5** | 4/1/480 | 1 / 4,5 | 3 / 2,5 |
| 60 | **2/0/160** | 2/0/160 | 6 / ≥2 (cens.) | 4/1/480 | **0** / ≥5 | 2 / ≥3 |

- **La hipótesis de §2.2 se cumple solo a medias.**
  - El ML se aleja mucho más que RULE-mal del borde de la zona tardía (d_late de 6–7 frente a 0–1).
  - Pero **no queda en el centro de la zona segura**: a 30 y 45 km/h queda a 0,5 dB del borde de ping-pong.
  - A 3 km/h recomienda margen 0, porque en el barrido nunca hubo PP a 3 km/h (1 borde por corrida).
- **Causa:** con J ≈ 0 en una región amplia, el empate (≤ 0,01) incluye muchos candidatos, y el primer criterio de desempate preregistrado (mayor d_late) empuja siempre hacia el **menor margen del empate**, es decir, hacia la frontera de ping-pong. Es un defecto del criterio de desempate, no del modelo. **No se cambió** (preregistrado). Además, RULE-mal a 60 km/h queda con d_late = 0: el modelo ya predice P(tardío) ≥ 0,10 en 4/1/480 a 60 km/h.
- **Congelamiento:** `configs/validation_configs.yaml` (DEF, RULE-mal, RULE-def, ML, OG1, OG2 y REF-SS por velocidad, con semillas y procedencia), con commit y tag `validacion-congelada`.
- **Pendiente:** el plan `validation` en `sweep.py` debe leer este archivo y negarse a correr si tiene cambios sin commitear (§3). Todavía no está implementado y no se lanzó nada.

## 2026-10-21 — Brazo exploratorio ML-robusto, sensibilidad a w y modo `validation`
- **Decisión del usuario:** lo congelado (tag `validacion-congelada`) sigue siendo el análisis principal. No se reentrena ni se cambia el desempate del ML principal.
- **ML-robusto** (desvío posterior, `docs/plan_validacion.md` §8):
  - Usa el mismo GB. `analysis/ml_robusto.py` lo reconstruye con los mismos datos y la misma semilla, y verifica que reproduce `results/ml_recomendaciones.csv` (P(tardío), E[PP] y P90) antes de usarlo.
  - Desempate: mayor min(d_late, d_pp).
  - Resultado: 3 km/h 3/1/320; 30 y 45 km/h 3/1,5/160; 60 km/h 3/1/160.
  - Se agregó en la sección `exploratory` de `configs/validation_configs.yaml` (la sección `configs` no cambió: el diff contra `validacion-congelada` son solo líneas agregadas). Tag `validacion-exploratoria`.
- **Sensibilidad a w** (`results/ml_robusto_y_w.csv`, sin corridas): w = 0,5 y w = 1 no cambian el ML principal a 30, 45 y 60 km/h (2/0/160); a 3 km/h pasa de 0/0/640 a 2/0/320. Entre 260 y 420 de los 637 candidatos empatan en P90, así que la recomendación la decide el desempate, no w.
- **Limitación a 3 km/h** declarada (plan §3 y resumen): no se puede observar ping-pong con ~1 borde por corrida. Propuesta (no implementada) de peatón en vaivén ±25 m sobre el borde durante 300 s (plan §9).
- **`sweep.py --plan validation`:**
  - Lee `configs/validation_configs.yaml` (brazos `configs` = confirmatorio y `exploratory` = exploratorio) y los parámetros de 45 km/h de `sweep_plan.yaml` (`validation.trajectory_extra`: 3 bordes, ±350 m).
  - Deduplica las corridas idénticas y ordena: confirmatorio primero, por semilla e intercalando velocidades.
  - Se niega a correr con cambios sin commitear en archivos versionados (probado: sale con el listado de archivos).
  - Escribe `validation.json` (commit, brazos y configuraciones) en cada corrida OK y lo registra en el log. Se reanuda con `done.flag`.
  - El dry-run sin sudo da 220 corridas (185 confirmatorias y 35 exploratorias, ninguna compartida), ≈ 16,6 h.
  - `run_id` ahora formatea los dB con `:g` (3.5 → `o3.5`). Los nombres del barrido v1 no cambian (el dry-run de `full` sigue viendo 192 hechas).
- **Total recalculado:** 220 corridas ≈ 16,3 h con las duraciones medidas (≈ 16,8 h con reintentos), en 2 sesiones. **No se lanzó nada.**

## 2026-10-21 — Prueba corta del modo `validation` (2 corridas reales, borradas después)
- Commit `99193ad`, como root, 22:44–22:51.
  - **Confirmatoria:** `--arm confirmatorio --only-speed 60 --limit 2`, con `runs/STOP` creado a los 60 s. Corrió `v60_o3_h0_t480_s1001` (DEF), OK en 211 s, y después **paró limpio** sin empezar la segunda ("parada limpia (runs/STOP): 1/2 hechas").
  - **Exploratoria:** `v60_o3_h1_t160_s1001` (ML-robusto), OK en 211 s.
- **Verificado:**
  - `done.flag` en las dos;
  - `validation.json` y `sweep_log.jsonl` con commit, brazo y configuración;
  - todos los archivos de `runs/validation` con dueño `alex`;
  - sin procesos srs*, broker, reproductor, tshark ni iperf3, y sin netns;
  - `parse_kpi.py` lee las corridas (3 HO limpios en cada una);
  - A3 por el aire en la exploratoria: 3 dB (IE 6), 1 dB (IE 2), ms160. El TTT 160, que no estaba en la grilla del barrido, se emite bien.
  - Con `runs/STOP` presente al lanzar, no corre nada.
- Las 2 corridas y su log **se borraron** (`runs/validation` eliminado), para que la validación arranque limpia y todas sus corridas salgan del mismo commit.
- **No probado en real:** 45 km/h. La trayectoria se genera (3 bordes, ±350 m, ≈ 240 s), pero la primera corrida a 45 km/h será la de la validación.

## 2026-10-25 — Análisis preregistrado de la validación (Fase 6)
- **Datos:** `parse_kpi.py --collect runs/validation` → `data/validation.csv` (220 corridas), `data/validation_edges.csv`
  (570 bordes) y `data/validation_events.csv`. Los conteos por borde y por corrida coinciden en las 220; 0 eventos
  `unknown`, 0 eventos de tránsito. Todas del commit `5a8f215`.
- **Código:** `analysis/validacion.py` (§4, §5, §7 y §8 del plan). Reconstruye las 200 réplicas del GB por tipo de borde
  (caché en `runs/ml_boot_por_tipo.npz`) y verifica que reproducen `results/ml_recomendaciones.csv` antes de usarlas.
- **Salidas:** `results/validacion_{tabla,comparaciones,h3,sensibilidad,region}.csv`, `results/validacion_resumen.txt`,
  `results/figs/validacion_diferencias.png`.

**Resultado primario (w = 0,25, T_pp = 1 s, δ = 0,10, límite superior conservador = máx(bootstrap, t)):**
- **H1 se cumple.** Límite superior de ML − DEF: 0 / 0 / 0,093 (3 / 30 / 60 km/h); de ML − RULE-mal: 0 / 0,033 / 0,025.
  A 60 km/h, frente a DEF, el margen es estrecho (0,093 frente a 0,10).
- **H2 se cumple** (45 km/h): ML − DEF 0,042; ML − RULE-mal 0,020.
- **H3 se cumple** (8/8), pero **es una prueba débil**: OG1 y OG2 no tuvieron ningún fallo ni PP de 1 s, y el
  modelo predice J ≈ 0 (IP 95 % [0; 0,017]). Solo confirma que el modelo no predice problemas donde no los hay.
- **Superioridad (exploratoria):** solo ML < RULE-mal en el agregado 3/30/60 (D = −0,143; límite superior −0,008).
  Frente a DEF no hay superioridad en ninguna velocidad.

**Lo que se ve en los datos:**
- RULE-mal (fuera de la meseta en las 4 velocidades) es la única configuración con fallos sistemáticos:
  4 / 5 / 7 HO tardíos a 30 / 45 / 60 km/h (fallos por borde: 0,13 / 0,17 / 0,23). A 3 km/h (6/0/480), 0 fallos.
- **Dos cortes largos con RULE-mal** (72,7 s en `v30_o4_h1_t480_s1004` y 58,9 s en `v60_o4_h1_t480_s1006`):
  es el mismo patrón que el corte de 54 s del barrido v1 (restablecimiento aceptado en el eNB destino de un HO S1 y
  después la caída). Con eso, la interrupción de RULE-mal es de ≈ 2,1–2,5 s por borde. J no lo refleja (un fallo
  pesa 1).
- DEF tuvo 2 tardíos a 60 km/h (J = 0,067); RULE-def, 1 a 60 km/h. Las configuraciones dentro de la meseta no
  tuvieron fallos fuera de esos tres.
- ML (2/0/160) a 45 y 60 km/h: 0 fallos, pero 2 y 4 PP de 1 s (9 y 13 con 2 s; 21 y 28 con 5 s). Era lo esperado:
  está a 0,5 dB del borde de ping-pong. ML-robusto: 0 fallos y 0 PP de 1 s en todas las velocidades.
- **Oscilación lenta a 3 km/h con el ML (0/0/640):** 5 HO por borde (de 1 a 13 por corrida), con intervalos de
  5–18 s entre HO. Casi ninguna cuenta como PP (0 con 1 y 2 s; 3 con 5 s), así que J no la ve. La interrupción es de
  362 ms por borde, frente a 145 ms con DEF. Esto **corrige en parte la limitación declarada en §3**: a 3 km/h sí se
  observa ida y vuelta, pero con períodos más largos que cualquier T_pp del plan.

**Sensibilidad (no cambia el resultado primario; se informa por §7):**
- w = 0,1: H1 y H2 se cumplen. Con **w = 0,5, H1 falla** (60 km/h, ML − DEF 0,169); con w = 1 fallan H1 y H2.
- **J_sep (w_intra = 0,75, w_S1 = 0,25, variante preregistrada): H1 falla** a 60 km/h (ML − DEF 0,123); H2 se cumple.
  En la grilla 4 × 4, H1 solo se cumple con w_intra ≤ 0,25 y w_S1 ≤ 0,25, o con w_intra = 0,5 y w_S1 = 0,1.
- T_pp = 2 s y 5 s: fallan H1 y H2 (el ML acumula PP lentos).
- La recomendación del ML no cambia a 30, 45 ni 60 km/h con ningún w ni w_sep (2/0/160). A 3 km/h, sí:
  1/0/320 con w = 0,1 y 2/0/320 con w ≥ 0,5.
- **Lectura:** el ML principal es no inferior **solo** con el peso preregistrado del ping-pong (w ≤ 0,25) y T_pp = 1 s.
  Coincide con la "interpretación preregistrada del peso w" (§5): el ML gana su margen acercándose al borde de PP.
  ML-robusto no tiene esa debilidad en estos datos (exploratorio).

**Forma de la región segura:** se confirma de manera cualitativa. Todas las configuraciones dentro de la meseta tienen
J ≤ 0,067; RULE-mal, fuera de la meseta, tiene J de 0,13–0,23 a 30/45/60 km/h. A 3 km/h la meseta no discrimina
(0 fallos en todas).

**Desvíos de este análisis** (anotados en el plan, §8):
- Construcción del intervalo de predicción de H3: el plan no la especificaba. Se fijó **después de ver los datos**:
  por réplica bootstrap del GB se simulan los bordes de esas corridas (y_late ~ Bernoulli, y_pp ~ Poisson; 200 × 50
  simulaciones).
- Agregado de ML-robusto: se usan las 5 semillas comunes a 3, 30 y 60 km/h (a 3 km/h tiene 5).
- Interrupción por borde: un mismo hueco de ping que toca dos eventos seguidos (RLF + RLF o HO + RLF) se cuenta una
  vez. Con parse_kpi tal cual, los dos cortes largos se sumaban dos veces.

## 2026-10-25 — Métricas secundarias y preregistro de la replicación (§10)
- **Secundarias post-preregistro** (descriptivas, no cambian H1–H3): HO/borde e interrupción total por borde con IC
  bootstrap por semilla (`results/validacion_secundarias.csv`, `results/figs/validacion_secundarias.png`).
  - ML a 3 km/h: 5,0 HO/borde [2,5; 7,8] frente a 2,0 de DEF.
  - RULE-mal a 30 y 60 km/h: 2,5 y 2,1 s de interrupción por borde, por los dos cortes largos.
  - ML-robusto queda en el nivel de DEF en todas las velocidades.
- **Replicación confirmatoria de ML-robusto frente a DEF** (plan §10): semillas 2001–2010 y 4 velocidades
  (80 corridas). R1 = no inferioridad con δ = 0,10 bajo (w = 0,25; T_pp = 1 s), (w = 0,5; T_pp = 1 s) y
  (w = 0,25; T_pp = 2 s), las 12 condiciones. R2 = HO/borde ≤ DEF + 0,5.
  - Archivos: `configs/replicacion_configs.yaml` y `analysis/replicacion.py`, congelados con el tag
    `replicacion-congelada`.
  - El código se probó sobre una copia de los datos de validación, solo para ver que funciona. Esa prueba mostró que
    R2 a 3 km/h es ruidosa con 5 semillas; se declaró como limitación en §10 y **no** se cambió el margen.
- `validacion.compare()` recibe ahora δ como parámetro. Los resultados de la validación no cambian (se regeneraron y
  salieron idénticos).

## 2026-10-25 — Peatón en el borde (§9.1) y plan `replicacion` en sweep.py
- **`trajectory.py --mode borde`:** llegada en tránsito y vaivén de ±25 m a 3 km/h durante 300 s, centrado en el cruce
  R_C1 = R_C2 de cada semilla más cercano a 500 m.
  - Duración ≈ 321 s. En las semillas 3001–3005 el vaivén cruza el centro 5 veces y R_C2 − R_C1 oscila entre ±3 y
    ±9 dB.
  - El código del canal se separó en `shadowing()`/`channel()`. El modo corredor queda **idéntico byte a byte**
    (traj.csv de 3/30/45/60 km/h comparados con `cmp`); traj.json solo suma los parámetros nuevos.
- **Corrección a §9:** con ±25 m y 300 s hay 5 cruces del centro, no 10. Además, centrar el vaivén en el borde
  geométrico no cruzaría el punto de igualdad en muchas semillas. Las dos cosas quedan en §9.1.
- **`run_traj.sh`:** acepta TRAJ_MODE, AMP_M y DWELL_S, y escribe `traj_mode` en params.json.
- **`sweep.py --plan replicacion`:** brazos `replicacion` (80 corridas) y después `peaton` (30, nombres `pb03_...`),
  en runs/replicacion.
  - Además del árbol limpio, exige que `arms/replicacion`, `seeds/rep` y `objective` coincidan con el tag
    `replicacion-congelada` (probado: si se cambia un valor, sale sin correr).
  - La validación y el barrido v1 siguen viendo 220/220 y 192/192 hechas.
  - Dry-run: 110 corridas ≈ 9,1 h (replicación 6,2 h + peatón 2,9 h).
- `scripts/avance_validacion.sh` acepta el plan como argumento (`replicacion`).
- **No probado en real:** el modo borde con srsRAN (no se lanzó nada). Antes de la sesión larga conviene una corrida
  corta del peatón con `--arm peaton --limit 1` (≈ 6 min).

## 2026-10-25 — Decisión sobre R1 (HANDOFF §1) y preregistro de extensiones (borrador)
- **R1 (§10, sin editar §10 ni el código):** se adoptan D1, D2, D3 y D5 de `docs/propuesta_decision_R1.md`.
  - D1: una velocidad con < 5 semillas completas cuenta como condición no cumplida. Evita el `ZeroDivisionError` de
    `compare()` con n = 0 y el "cumplimiento" trivial con n = 2.
  - D2: fallo = tardío + prematuro + a celda equivocada, como en el código; `rlf_otro` aparte.
  - D3: lectura fijada antes de ver los datos. Si R1 falla, se informa con el número de eventos y no se repite.
  - D5: DEF = 3/0/480 dB reales (`a3_offset = 6` del IE).
  - D4 (no inferioridad + región segura frente al "reducir" del E1) queda sustituida por las extensiones.
  - Casos límite con datos sintéticos (`analysis/r1_casos_limite.py`): un solo fallo neto de más, o un fallo de cada
    configuración en semillas distintas, alcanza para que R1 no se cumpla.
- **`docs/preregistro_extensiones.md` (v2, borrador):** A = 90/120 km/h; B = esquina, parada en el borde y sombreado
  σ = 8 dB a 3 y 30 km/h; HA1/HB1 de superioridad frente a DEF con Holm.
  - Correcciones a la v1: el canal sigue sin fast fading (descartado en la Fase 4); la carga se recalculó en 65–80 h
    con una sola etapa confirmatoria.
  - Quedan 6 decisiones `[DECIDIR]` (§9). **No se corrió nada.** Al aprobarlo: tag `prereg-extensiones-v1` y después
    `sweep.py --plan replicacion`.

## 2026-10-25 — Preregistro de extensiones v3: decisiones y código (no se corrió nada)
- **Decisiones de §9** (delegadas por Alex): (1) ML-robusto; (2) una sola etapa confirmatoria; (3) la caída de B1
  empieza en el punto de igualdad de RSRP; (4) Holm sobre el p exacto de signos; (5) w = 0,5 solo se informa;
  (6) media grilla en tablero de ajedrez como recorte.
- **Código de §7:** `configs/extensiones.yaml`; B1 y B2 en `trajectory.py`; pase de variables en `run_traj.sh`; planes
  `ext_*` y `--write-calibrated` en `sweep.py`; `analysis/extensiones.py`; `analysis/extensiones_sintetico.py`.
  - **Regresión:** el corredor (3/30/45/60 km/h, semilla 2001) y el borde (semilla 3001) salen idénticos byte a byte
    con `cmp`. El dry-run de `full`, `mini`, `validation` y `replicacion` sale idéntico al de la versión anterior.
  - **Prueba sintética:** 9/9 casos OK.
  - **Dry-run:** piloto 20 corridas ≈ 0,8 h; calibración ≈ 1,1 h por intensidad a 3 km/h y ≈ 0,7 h a 30 km/h.
- **Falta antes del tag `extensiones-configs`:** un script de reentrenamiento (ML-robusto) y la RULE offline sobre los
  barridos nuevos, commiteados antes de que termine `ext_barrido`.
- **Para lanzar:** tag `prereg-extensiones-v1` → `sweep.py --plan replicacion` (9,1 h) → `ext_piloto` y `ext_calib`.

## 2026-10-25 — Tag prereg-extensiones-v1 y script del paso 5 (no se corrió nada)
- **Tag `prereg-extensiones-v1` → `4327fed`** (preregistro v3 + `configs/extensiones.yaml`). `ext_piloto --dry-run`
  ya pasa la comprobación de congelamiento.
- **Organización:** el grupo decidió que cada integrante hace su propia experimentación. Esto se trabaja en la rama
  `alex/decision-r1`, sin pasar por main.
- **`analysis/ext_ml.py` + `ext_ml_sintetico.py`:** reentrenamiento (GB + indicadores de escenario), ML-robusto por
  condición y RULE-def offline. Prueba sintética 9/9 OK en 31 s. Adenda 1 del preregistro: con media grilla, las
  combinaciones no medidas que visita la RULE se completan con la predicción del modelo.
- **Sigue:** `sudo .venv/bin/python orchestrator/sweep.py --plan replicacion` (9,1 h; necesita sudo con contraseña),
  después `--plan ext_piloto` (0,8 h) y `--plan ext_calib`.

## 2026-10-26 — Replicación confirmatoria (§10): R1 y R2 se cumplen
- **Sesión:** `sweep.py --plan replicacion` en `3975f12`, en dos tramos: 2026-10-25 17:54–23:33 (73 corridas,
  pausada con runs/STOP por apagado de la PC) y 2026-10-26 07:28–10:52 (37). **110/110 OK, 0 fallidas, 0 reintentos.**
- **Análisis congelado** (`analysis/replicacion.py`, idéntico al tag `replicacion-congelada`), con D1–D3 y D5:
  - Semillas excluidas: ninguna (n = 10 en las 4 velocidades).
  - **R1 SE CUMPLE (12/12).** Límite superior conservador de D = J(ML-robusto) − J(DEF): 3 y 30 km/h → 0,000;
    45 km/h → 0,042; 60 km/h → −0,010 (w = 0,25; T_pp = 1 s), −0,007 (w = 0,5) y −0,010 (T_pp = 2 s).
  - **R2 SE CUMPLE:** HO/borde ML − DEF ≤ 0,5 en las 4 velocidades. Límites: 0,203 / 0,030 / 0,126 / 0,367. A 3 km/h
    no hizo falta la limitación declarada.
- **Eventos** (D2: `rlf_otro` aparte; hubo 0 en ambos brazos):
  - DEF: 45 km/h, 1 HO tardío (con caída); 60 km/h, 4 HO tardíos (3 con caída) y 1 PP de 1 s.
  - ML-robusto: **0 fallos y 0 PP de 1 s en las 4 velocidades.**
- **Superioridad (exploratoria, no preregistrada en §10):**
  - A 60 km/h el límite superior conservador queda < 0 en las 3 especificaciones (`superior = True`).
  - La prueba exacta de signos da p = 0,0625: 4 semillas con D < 0 y 6 con D = 0, y con 4 semillas el mínimo posible
    es 1/16. Se informa como "reducción observada, no concluyente por la prueba de signos".
- **Descriptivo:** ML-robusto a 30 km/h tuvo una interrupción máxima de 1415 ms sin fallo ni PP; queda en la tabla.
- **Peatón en el borde (§9.1, descriptivo):** 0 fallos en todas las configuraciones. Los HO por corrida bajan con el
  margen: M0 14,2 → M3 2,6, y DEF igual a M3. ML (0/0/640) hace 12,2 HO por corrida, con 0,6 PP de 5 s.
- Archivos: `data/replicacion*.csv`, `results/replicacion_*.csv` y `results/replicacion_resumen.txt`.
- **Sigue:** `--plan ext_piloto` (0,8 h) y `--plan ext_calib`.

## 2026-10-26 — Piloto de la extensión A (§2.2): A90 y A120 aprobadas
- `sweep.py --plan ext_piloto` en `4730f0d`, 14:04–14:49: **20/20 OK**, solo DEF, semillas 4001–4010.
- **Criterios de infraestructura:** A90 10/10 y A120 10/10 corridas válidas. `late_steps` = 0 en las 20 (a 120 km/h:
  0/4652 pasos). Duración de la trayectoria como la prevista (93 s a 120 km/h). → **Las dos condiciones siguen.**
  Resumen: `results/ext_piloto_resumen.json`.
- **Nota de transparencia:** al revisar la salud de la primera corrida (`v120_..._s4001_A120`) se contaron por error
  las líneas con "HO" de `ue_stdout.txt` (6). §2.2 dice que en el piloto no se mira ningún KPI de movilidad. Fue una
  sola corrida de DEF, no se calcularon fallos, PP ni J, y no entra en ninguna decisión (los criterios del piloto son
  de infraestructura). No se repitió.
- La calibración de B (`ext_calib`) arrancó encadenada a las 14:49.

## 2026-10-27 — Calibración de la extensión B (§3.2) y tag extensiones-escenarios
- `sweep.py --plan ext_calib`, en dos tramos: 2026-10-26 14:49–2026-10-27 00:40 (pausada con runs/STOP por apagado)
  y 2026-10-27 07:25–16:32. **190 corridas de DEF, todas OK** (semillas 4101–4110), en el orden preregistrado y con
  parada en la primera intensidad que cumple (≥ 7/10 corridas con algún fallo o PP de 1 s).
- Veredictos (corridas con evento / 10):

| Condición | Intensidades probadas | Resultado |
|---|---|---|
| B1_v3 esquina | d10L20 0 · d10L10 0 · d15L20 0 · d15L10 0 · d20L20 0 · d20L10 0 | descartada |
| B2_v3 parada | p5 0 · p10 0 · p20 0 | descartada |
| B3_v3 σ 8 dB | c50 0 · c20 0 | descartada |
| **B1_v30 esquina** | d10L20 0 · d10L10 2 · d15L20 0 · **d15L10 8** | **15 dB en 10 m** |
| B2_v30 parada | p5 0 · p10 0 · p20 0 | descartada |
| B3_v30 σ 8 dB | c50 1 · c20 4 | descartada |

- **Lectura:**
  - A 3 km/h DEF no falla con ninguno de los tres escenarios, lo que es coherente con J = 0 en la replicación. A paso
    de peatón, el A3 por defecto se dispara mucho antes de que la SINR llegue a Qout. En B1_v3 se verificó que la
    caída sí se aplica: la SINR de C1 baja de 0 a −21 dB en 20 m.
  - La parada en el borde no provoca fallos ni PP a ninguna velocidad.
  - En la esquina a 30 km/h manda la pendiente de la caída: 1,5 dB/m alcanza; 0,75 y 1 dB/m no.
- **Pasan al barrido: A90, A120 y B1_v30** (3 condiciones × 64 = 192 corridas, ≈ 9,5 h). Las familias de Holm
  quedan HA1/HA2 con m = 2 y HB1/HB2 con m = 1.
- `--write-calibrated` → sección `calibrated` de `configs/extensiones.yaml`. Resumen: `results/ext_calib_resumen.json`.
- Nota operativa: el vigilante de esta sesión usaba `pgrep -f` con un patrón que también coincidía con su propia
  línea de comando, así que no avisó el fin. No afectó a ninguna corrida.

## 2026-10-28 — Barrido de las extensiones (§2.3) y tag extensiones-configs
- `sweep.py --plan ext_barrido` desde el tag `extensiones-escenarios` (5169e69): 2026-10-28 10:12–19:37 (9,42 h).
  **192/192 corridas OK** (A90 s5001, A120 s5002, B1_v30 d15L10 s5021; 64 combinaciones cada una, CRN).
- `parse_kpi.py --collect runs/ext/barrido` → `data/ext_barrido{,_edges,_events}.csv` (192 corridas, 576 bordes,
  693 eventos).
- Paso 5 (`analysis/ext_ml.py`, sin cambios desde 3975f12): 1024 bordes de entrenamiento (448 del barrido v1 + 192
  por condición), 200 réplicas bootstrap, w = 0,25.

| Condición | ML (offset/hys/TTT) | P90 J ML | RULE | P90 J RULE | P90 J DEF |
|---|---|---|---|---|---|
| A90 | 3/1/160 | 0,005 | 2/0/480 | 0,023 | 0,145 |
| A120 | 2,5/1/160 | 0,008 | 2/1/480 | 0,246 | 0,239 |
| B1_v30 | 3/1/160 | 0,004 | 2/0/480 | 0,148 | 0,315 |

- RULE: en A90 y B1_v30 baja el margen una vez (L = 1/3 en 2/1/480) y converge en 2/0/480. En A120 converge en el
  punto de partida, porque el barrido no tuvo HO tardíos en 2/1/480 (L = 0), aunque el modelo predice P(tardío) = 0,14.
  Todas las combinaciones visitadas fueron medidas.
- Los valores de P90 J son predicciones del modelo (pre-confirmatorias); la comparación se decide en `ext_confirm`.
- `--write-confirm` → sección `confirm` de `configs/extensiones.yaml`. Detalle en `results/ext_ml_recomendaciones.csv`,
  `results/ext_rule_trayectorias.csv` y `results/ext_ml_meta.json`.

## 2026-10-29 — Etapa confirmatoria de las extensiones (§4, §5)
- `sweep.py --plan ext_confirm` desde el tag `extensiones-configs` (a7098e3): 07:13–11:35 (4,37 h). **90/90 corridas
  OK** (DEF, ML y RULE × A90, A120 y B1_v30 × semillas 6001–6010). Ninguna semilla excluida.
  El intento del 2026-10-28 20:49 no llegó a correr (sudo sin terminal); no generó corridas.
- `parse_kpi.py --collect runs/ext/confirm` → `data/ext_confirm{,_edges,_events}.csv` (90 corridas, 270 bordes,
  341 eventos). `analysis/extensiones.py` sin cambios.
- **Hipótesis (w = 0,25; Holm):**

| Familia | Condición | D media | Signos −/0/+ | p Holm | Resultado |
|---|---|---|---|---|---|
| HA1 (ML−DEF) | A90 | −0,200 | 5/5/0 | 0,031 | se cumple |
| HA1 (ML−DEF) | A120 | −0,317 | 8/1/1 | 0,008 | se cumple |
| HA2 (ML−RULE) | A90 | −0,133 | 4/6/0 | 0,063 | no se cumple |
| HA2 (ML−RULE) | A120 | −0,325 | 8/1/1 | 0,008 | se cumple |
| HB1 (ML−DEF) | B1_v30 | −0,567 | 9/1/0 | 0,002 | se cumple |
| HB2 (ML−RULE) | B1_v30 | −0,375 | 8/2/0 | 0,004 | se cumple |
| HB3 (no inferioridad) | B1_v30 | lím. sup. −0,370 | | | se cumple |

  Robustez (w = 0,5): ML−DEF superior en las tres condiciones.
- **Eventos (30 bordes por brazo; fallos ML/RULE/DEF):** A90 0/4/6, A120 0/10/10, B1_v30 0/11/17. Todos los fallos son
  HO tardíos. Interrupción por borde: ML 81–96 ms frente a 155–278 ms de DEF.
- **PP:** con T_pp = 1 s, ML/DEF = 0/0 (A90), 2/0 (A120) y 0/0 (B1_v30). Con ventanas de 2 y 5 s el ML tiene más PP
  (A90: 6 y 8 frente a 0 y 1; A120: 4 y 10 frente a 2 y 5) y más HO por borde (1,07–1,33 frente a 0,57–0,93). El ML
  cambia fallos por PP de 1 s pocas veces; se informa así, sin reinterpretar J.
- Lectura (§5): "En A90, A120 y B1_v30, el ML reduce J frente a la configuración por defecto." Salidas en
  `results/extensiones_{comparaciones,tabla}.csv` y `results/extensiones_resumen.txt`.
