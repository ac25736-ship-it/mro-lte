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
