#!/usr/bin/env bash
# Corrida nocturna con compuerta de validación (se lanza como root UNA vez):
#   sudo nohup bash scripts/run_night.sh > runs/night.log 2>&1 &
# 1) mini-barrido (12 corridas, ~1 h)
# 2) espera hasta GATE_H horas a que aparezca runs/GO_FULL (validación OK) o runs/STOP (abortar);
#    ambos archivos se pueden crear sin sudo (touch).
# 3) barrido completo (192 corridas, ~15,5 h). Reanudable.
set -u
[ "$(id -u)" -eq 0 ] || { echo "Ejecuta con sudo"; exit 1; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
GATE_H="${GATE_H:-3}"
rm -f runs/GO_FULL runs/STOP
echo "[$(date '+%F %T')] mini-barrido"
.venv/bin/python orchestrator/sweep.py --plan mini 2>&1 | tee runs/mini_sweep_stdout.txt
echo "[$(date '+%F %T')] esperando runs/GO_FULL o runs/STOP (máx. ${GATE_H} h)"
for i in $(seq 1 $(( GATE_H * 360 ))); do
  [ -f runs/STOP ] && { echo "[$(date '+%F %T')] STOP: no se lanza el barrido completo"; exit 0; }
  [ -f runs/GO_FULL ] && break
  sleep 10
done
[ -f runs/GO_FULL ] || { echo "[$(date '+%F %T')] sin GO_FULL en ${GATE_H} h: fin"; exit 0; }
echo "[$(date '+%F %T')] barrido completo"
.venv/bin/python orchestrator/sweep.py --plan full 2>&1 | tee runs/sweep_stdout.txt
echo "[$(date '+%F %T')] fin de la noche"
[ -n "${SUDO_USER:-}" ] && chown -R "$SUDO_USER:$SUDO_USER" runs
