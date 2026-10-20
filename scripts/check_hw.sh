#!/usr/bin/env bash
# Fase 0 — Verificación del equipo (no requiere sudo, no modifica el sistema).
# Uso: scripts/check_hw.sh [archivo_salida]
set -u
OUT="${1:-/dev/stdout}"

sec() { printf '\n=== %s ===\n' "$1"; }

{
sec "Fecha"
date -Iseconds

sec "Procesador"
lscpu | grep -E '^(Model name|Nombre del modelo|Architecture|Arquitectura|CPU\(s\)|CPU\(s\):|Thread|Hilo|Core|Núcleo|Socket|CPU max MHz|CPU min MHz|CPU MHz|MHz máx|MHz mín)' || lscpu
echo "nproc (hilos lógicos): $(nproc)"
PHYS=$(lscpu -p=Core,Socket 2>/dev/null | grep -v '^#' | sort -u | wc -l)
echo "Núcleos físicos (Core,Socket únicos): $PHYS"
if [ -r /sys/devices/system/cpu/cpu0/cpufreq/base_frequency ]; then
  echo "Frecuencia base: $(( $(cat /sys/devices/system/cpu/cpu0/cpufreq/base_frequency) / 1000 )) MHz"
fi
if [ -r /sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq ]; then
  echo "Frecuencia máx:  $(( $(cat /sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq) / 1000 )) MHz"
  echo "Frecuencia mín:  $(( $(cat /sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_min_freq) / 1000 )) MHz"
fi

sec "SIMD"
SIMD=$(grep -o -w 'sse4_1\|sse4_2\|avx\|avx2\|fma\|avx512f' /proc/cpuinfo | sort -u | tr '\n' ' ')
echo "Flags: $SIMD"
for f in sse4_1 avx avx2 fma; do
  if grep -qw "$f" <<<"$SIMD"; then echo "  $f: SI"; else echo "  $f: NO"; fi
done

sec "Governor / energía"
if ls /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor >/dev/null 2>&1; then
  echo "Governors: $(cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c | tr -s ' ' | tr '\n' ';')"
  [ -r /sys/devices/system/cpu/cpu0/cpufreq/scaling_driver ] && echo "Driver: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_driver)"
  [ -r /sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference ] && \
    echo "EPP: $(cat /sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference)"
else
  echo "cpufreq no disponible (¿VM?)"
fi
command -v powerprofilesctl >/dev/null && echo "power-profiles-daemon: $(powerprofilesctl get 2>/dev/null)"
AC="desconocido"
for s in /sys/class/power_supply/*; do
  [ -e "$s/type" ] || continue
  t=$(cat "$s/type")
  if [ "$t" = "Mains" ] || [ "$t" = "USB" ]; then
    [ "$(cat "$s/online" 2>/dev/null)" = "1" ] && AC="enchufado" || { [ "$AC" = "desconocido" ] && AC="en batería"; }
  fi
  if [ "$t" = "Battery" ]; then
    echo "Batería $(basename "$s"): $(cat "$s/status" 2>/dev/null), $(cat "$s/capacity" 2>/dev/null)%"
  fi
done
CH=$(cat /sys/class/dmi/id/chassis_type 2>/dev/null)
if [ "$AC" = "desconocido" ] && ! ls /sys/class/power_supply/* >/dev/null 2>&1; then
  AC="sin batería (chassis_type=$CH; 3=escritorio) → red eléctrica"
fi
echo "Alimentación: $AC"
echo "Límites RT: sched_rt_runtime_us=$(cat /proc/sys/kernel/sched_rt_runtime_us), ulimit -r=$(ulimit -r)"

sec "Virtualización"
echo "systemd-detect-virt: $(systemd-detect-virt 2>/dev/null; true)"
grep -qi microsoft /proc/version && echo "WSL: SI" || echo "WSL: NO"

sec "Memoria y disco"
free -h
df -h ~

sec "Sistema"
lsb_release -a 2>/dev/null
echo "Kernel: $(uname -r)"
if command -v gcc >/dev/null; then gcc --version | head -1; else echo "GCC: NO INSTALADO"; fi
command -v cmake >/dev/null && cmake --version | head -1 || echo "CMake: NO INSTALADO"

sec "SCTP"
if lsmod | grep -qw sctp; then echo "sctp: cargado"; else echo "sctp: no cargado"; fi
if modprobe -n -v sctp >/dev/null 2>&1 || modinfo sctp >/dev/null 2>&1; then
  echo "sctp: módulo disponible ($(modinfo -F filename sctp 2>/dev/null))"
else
  echo "sctp: MÓDULO NO DISPONIBLE"
fi
} > "$OUT" 2>&1
