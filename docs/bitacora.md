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
