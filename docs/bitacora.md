# Bitácora técnica — Grupo 11 (MRO LTE emulada)

## 2026-10-19 — Fase 0: verificación del equipo
- Equipo: i3-12100F (4C/8T, AVX2), 31 GiB RAM, Ubuntu 24.04.3, kernel 7.0. Veredicto 🟢 (ver `hardware_report.md`).
- No hay sudo sin contraseña: los pasos con sudo irán en `scripts/setup_*.sh` y los ejecutará el usuario.
- GCC/CMake no instalados todavía.
- `check_hw.sh`: `systemd-detect-virt` devuelve código ≠ 0 cuando la salida es "none", y eso duplicaba la salida. Corregido. Como no hay `/sys/class/power_supply`, se usa `chassis_type` para saber si es un equipo de escritorio.
- `-Werror` en GCC 13: el `CMakeLists.txt` de `release_23_11` define `option(ENABLE_WERROR ... ON)` y solo agrega `-Werror` si esa opción está activa (líneas 101 y 541–544). Decisión: compilar con `-DENABLE_WERROR=OFF`, sin parchear el código. Los avisos siguen apareciendo, pero ya no detienen la compilación, y el binario es el mismo. Se descarta Docker para no complicar netns, SCTP, ZMQ y la prioridad RT.
