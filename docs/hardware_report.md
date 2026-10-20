# Reporte de hardware — Fase 0

Generado con `scripts/check_hw.sh` el 2026-10-19. La salida completa está en `docs/hw_raw.txt`.

## Veredicto: 🟢 APTO

**Configuración que se usará:** 25 PRB, 3 celdas (2 eNB), HO intra-eNB y por S1.

| Criterio 🟢 | Requisito | Equipo | ✔ |
|---|---|---|---|
| Núcleos | ≥ 4 físicos / ≥ 8 hilos | 4 físicos / 8 hilos (Intel Core i3-12100F, solo núcleos P) | ✅ |
| SIMD | AVX2 | SSE4.1, SSE4.2, AVX, AVX2, FMA (sin AVX-512) | ✅ |
| RAM | ≥ 16 GB | 31 GiB (25 GiB libres) + 8 GiB de swap | ✅ |
| Disco | ≥ 25 GB libres | 482 GB libres en /home | ✅ |
| SCTP | disponible | módulo `sctp.ko.zst` presente (sin cargar todavía) | ✅ |

## Detalle

- **CPU:** i3-12100F (Alder Lake), base 3,3 GHz, turbo 4,3 GHz. Los 4 núcleos son homogéneos (núcleos P, sin núcleos E), así que no hace falta fijar hilos para evitar núcleos lentos.
- **Entorno:** máquina física (`systemd-detect-virt` = none), no es WSL. Es un equipo de escritorio (chassis_type 3), así que siempre está conectado a la red eléctrica.
- **Governor:** `powersave` (driver `intel_pstate`, EPP `balance_performance`, power-profiles-daemon en `balanced`).
- **SO:** Ubuntu **24.04.3 LTS** (noble), kernel 7.0.0-30-generic.
- **Toolchain:** **GCC y CMake no están instalados** todavía; se instalan en la Fase 1.
- **Tiempo real:** `ulimit -r` = 0 y `sched_rt_runtime_us` = 950000. Sin root, srsENB/srsUE no pueden subir la prioridad de sus hilos.

## Riesgos y acciones

1. **Ubuntu 24.04 en lugar de 22.04:** GCC 13 hace fallar a srsRAN 23.11 por `-Werror` (avisos de array-bounds). No hace falta editar `CMakeLists.txt`: srsRAN 23.11 trae la opción `ENABLE_WERROR` (línea 101), así que se compila con `cmake -DENABLE_WERROR=OFF`. Queda anotado en la bitácora.
2. **Kernel 7.0 (muy reciente):** no se esperan problemas, porque SCTP y los netns son estables, pero si algo falla se anota.
3. **Governor `powersave`:** puede causar *late*/*underflow* en la emulación en tiempo real. Recomendación: usar `performance` durante las corridas (ver abajo).
4. **Prioridad RT:** ejecutar srsenb/srsue con `sudo` (como en la nota oficial) o dar `CAP_SYS_NICE` a los binarios. Se decide en la Fase 1.
5. **Prueba de carga** (1 celda + iperf3 60 s, después con 2 y 3 celdas + broker): pendiente para después de la Fase 1.

## Recomendación de energía (la ejecuta el usuario)

```bash
# Opción A (sin instalar nada): perfil de power-profiles-daemon
powerprofilesctl set performance
# Opción B: governor directo en todos los núcleos
echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
# Revertir: powerprofilesctl set balanced   (o: echo powersave | sudo tee ...)
```
Al ser un equipo de escritorio, no hay que preocuparse por la batería.
