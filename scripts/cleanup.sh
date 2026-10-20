#!/usr/bin/env bash
# Limpieza total del entorno de emulación (requiere sudo): reproductor, ping/mpstat/iperf del netns,
# srsUE, srsENB, broker, tshark de S1AP y netns ue1. Úsalo tras una corrida interrumpida.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN="${RUN:-/tmp}"
source "$ROOT/scripts/lib_srsran.sh"
pkill -f "$ROOT/orchestrator/play_trajectory.py" 2>/dev/null
pkill -f "$ROOT/orchestrator/move_ue.py" 2>/dev/null
pkill -f "$ROOT/scripts/run_traj.sh" 2>/dev/null
pkill -f "$ROOT/scripts/run_ho_test.sh" 2>/dev/null
pkill -x ping 2>/dev/null; pkill -x mpstat 2>/dev/null; pkill -x iperf3 2>/dev/null
kill_all
pkill -INT -x tshark 2>/dev/null
sleep 0.5
pgrep -a 'srsenb|srsue|tshark' && echo "AVISO: quedan procesos" || echo "limpio"
