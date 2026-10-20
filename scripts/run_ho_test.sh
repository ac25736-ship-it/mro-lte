#!/usr/bin/env bash
# Fase 3 — Prueba de handover con el broker headless.
#   sudo bash scripts/run_ho_test.sh intra   # 1 eNB, C1 -> C2
#   sudo bash scripts/run_ho_test.sh s1      # 2 eNB, C1 -> C2 (intra) -> C3 (S1)
# Parámetros A3 (dB reales): OFFSET_DB=3 HYS_DB=0 TTT_MS=480 (por defecto acordado). RAMP_S=10.
# Tráfico: ping -i 0.01 al UPF durante todo el recorrido (sirve para medir la interrupción).
# TRAFFIC=iperf añade iperf3 TCP DL durante el recorrido (prueba de carga). mpstat siempre.
# TAG=xxx cambia el directorio de salida a runs/ho_<modo>_<tag>/.
# Salida: runs/ho_<modo>/
set -uo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Ejecuta con sudo"; exit 1; }
MODE="${1:-intra}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN="$ROOT/runs/ho_$MODE${TAG:+_$TAG}"
OFFSET_DB="${OFFSET_DB:-3}"; HYS_DB="${HYS_DB:-0}"; TTT_MS="${TTT_MS:-480}"; RAMP_S="${RAMP_S:-10}"
source "$ROOT/scripts/lib_srsran.sh"

finish() {
  [ -n "${PING_PID:-}" ] && kill -INT "$PING_PID" 2>/dev/null
  [ -n "${MPSTAT_PID:-}" ] && kill "$MPSTAT_PID" 2>/dev/null
  pkill -f "iperf3 -s -B $UPF_IP" 2>/dev/null
  kill_all
  [ -n "${SUDO_USER:-}" ] && chown -R "$SUDO_USER:$SUDO_USER" "$RUN"
}

[ -d "$RUN" ] && mv "$RUN" "$RUN.$(date +%Y%m%d-%H%M%S).bak"
mkdir -p "$RUN"
kill_all
trap finish EXIT
check_core || exit 1
log "modo=$MODE offset=${OFFSET_DB}dB hys=${HYS_DB}dB ttt=${TTT_MS}ms rampa=${RAMP_S}s PRB=$PRB"
ip netns add "$NS"
start_s1ap_capture

if [ "$MODE" = intra ]; then
  python3 "$ROOT/orchestrator/gen_rr.py" "$CFG/rr_enb1_intra.conf.tmpl" "$RUN/rr_enb1.conf" \
    --offset-db "$OFFSET_DB" --hys-db "$HYS_DB" --ttt-ms "$TTT_MS" || exit 1
  start_enb enb1 0x19B 127.0.1.1 "$RUN/rr_enb1.conf" \
    "tx_port0=tcp://*:2101,rx_port0=tcp://localhost:2100,tx_port1=tcp://*:2201,rx_port1=tcp://localhost:2200"
  wait_enb enb1 || exit 1
  start_broker "2101:2100,2201:2200" "0,-30" || exit 1
  PATH_SPEC="0,-30 > -30,0 @$RAMP_S"
elif [ "$MODE" = s1 ]; then
  for e in enb1 enb2; do
    python3 "$ROOT/orchestrator/gen_rr.py" "$CFG/rr_$e.conf.tmpl" "$RUN/rr_$e.conf" \
      --offset-db "$OFFSET_DB" --hys-db "$HYS_DB" --ttt-ms "$TTT_MS" || exit 1
  done
  start_enb enb1 0x19B 127.0.1.1 "$RUN/rr_enb1.conf" \
    "tx_port0=tcp://*:2101,rx_port0=tcp://localhost:2100,tx_port1=tcp://*:2201,rx_port1=tcp://localhost:2200"
  wait_enb enb1 || exit 1
  start_enb enb2 0x19C 127.0.1.2 "$RUN/rr_enb2.conf" "tx_port=tcp://*:2301,rx_port=tcp://localhost:2300"
  wait_enb enb2 || exit 1
  start_broker "2101:2100,2201:2200,2301:2300" "0,-30,-40" || exit 1
  PATH_SPEC="0,-30,-40 > -30,0,-30 @$RAMP_S | hold 5 | -40,-30,0 @$RAMP_S"
else
  echo "modo: intra | s1"; exit 1
fi

start_ue
wait_attach 60 || exit 1
sleep 2

ip netns exec "$NS" ping -D -i 0.01 "$UPF_IP" > "$RUN/ping.txt" 2>&1 &
PING_PID=$!
LC_ALL=C mpstat -P ALL 1 > "$RUN/mpstat.txt" 2>&1 &
MPSTAT_PID=$!
if [ "${TRAFFIC:-}" = iperf ]; then
  iperf3 -s -B "$UPF_IP" > "$RUN/iperf_server.txt" 2>&1 &
  sleep 1
  ip netns exec "$NS" iperf3 -c "$UPF_IP" -R -t 600 -i 1 --forceflush > "$RUN/iperf_dl.txt" 2>&1 &
  IPERF_PID=$!
fi
sleep 2
log "MOVE_START"
python3 "$ROOT/orchestrator/move_ue.py" --path "$PATH_SPEC" --hold 5 --log "$RUN/gains.csv" | tee -a "$RUN/run.txt"
log "MOVE_END"
[ -n "${IPERF_PID:-}" ] && kill -INT "$IPERF_PID" 2>/dev/null
kill -INT "$PING_PID" 2>/dev/null; wait "$PING_PID" 2>/dev/null; PING_PID=
tail -3 "$RUN/ping.txt" | tee -a "$RUN/run.txt"

log "--- Resultado ---"
grep -hE "HO command|HO successful|HO failed|Radio Link Failure|RLF|Reestablishment" "$RUN/ue_stdout.txt" | tee -a "$RUN/run.txt"
grep -hiE "S1 Handover|Handover" "$RUN"/enb*_stdout.txt "$RUN"/enb*.log 2>/dev/null | head -20 | tee -a "$RUN/run.txt"
