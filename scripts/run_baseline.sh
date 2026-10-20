#!/usr/bin/env bash
# Fase 2 — Línea base: 1 celda ZMQ (25 PRB, EARFCN 3350) + srsUE en netns ue1 + Open5GS.
# Requiere sudo (netns, TUN, prioridad RT):
#   sudo bash scripts/run_baseline.sh
# Mide: attach, ping (RTT), iperf3 TCP DL 60 s (prueba de carga, con mpstat) y UL 30 s, UDP DL.
# Salida: runs/baseline/
set -uo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Ejecuta con sudo"; exit 1; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BIN="$ROOT/third_party/srsRAN_4G/build"
CFG="$ROOT/configs/srsran"
RUN="$ROOT/runs/baseline"
NS=ue1
UPF_IP=10.45.0.1
PRB="${PRB:-25}"

log() { echo "[$(date +%T)] $*" | tee -a "$RUN/run.txt"; }

cleanup() {
  pkill -INT -x srsue 2>/dev/null; sleep 2
  pkill -INT -x srsenb 2>/dev/null; sleep 2
  pkill -9 -x srsue 2>/dev/null; pkill -9 -x srsenb 2>/dev/null
  [ -n "${IPERF_PID:-}" ] && kill "$IPERF_PID" 2>/dev/null
  [ -n "${MPSTAT_PID:-}" ] && kill "$MPSTAT_PID" 2>/dev/null
  ip netns del "$NS" 2>/dev/null
  [ -n "${SUDO_USER:-}" ] && chown -R "$SUDO_USER:$SUDO_USER" "$RUN"
}

# --- limpieza previa ---
pkill -9 -x srsue 2>/dev/null; pkill -9 -x srsenb 2>/dev/null
ip netns del "$NS" 2>/dev/null
[ -d "$RUN" ] && mv "$RUN" "$RUN.$(date +%Y%m%d-%H%M%S).bak"
mkdir -p "$RUN"
trap cleanup EXIT

for s in open5gs-mmed open5gs-hssd open5gs-sgwcd open5gs-sgwud open5gs-smfd open5gs-upfd open5gs-pcrfd; do
  systemctl is-active -q "$s" || { log "ERROR: $s no está activo"; exit 1; }
done
log "governor: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor), perfil: $(powerprofilesctl get 2>/dev/null)"
ip netns add "$NS"

LC_ALL=C mpstat -P ALL 1 > "$RUN/mpstat.txt" 2>&1 &
MPSTAT_PID=$!

log "Lanzando srsENB ($PRB PRB)"
"$BIN/srsenb/src/srsenb" "$CFG/enb.conf" \
  --enb_files.sib_config="$CFG/sib.conf" --enb_files.rr_config="$CFG/rr_1cell.conf" --enb_files.rb_config="$CFG/rb.conf" \
  --enb.mme_addr=127.0.0.2 --enb.gtp_bind_addr=127.0.1.1 --enb.s1c_bind_addr=127.0.1.1 --enb.n_prb="$PRB" \
  --rf.device_name=zmq \
  --rf.device_args="fail_on_disconnect=true,tx_port=tcp://*:2000,rx_port=tcp://localhost:2001,id=enb,base_srate=23.04e6" \
  --log.filename="$RUN/enb.log" --log.all_level=warning --log.rrc_level=info --log.s1ap_level=info \
  --pcap.s1ap_enable=true --pcap.s1ap_filename="$RUN/enb_s1ap.pcap" \
  --expert.metrics_csv_enable=true --expert.metrics_csv_filename="$RUN/enb_metrics.csv" \
  < /dev/null > "$RUN/enb_stdout.txt" 2>&1 &
sleep 4
grep -q "eNodeB started" "$RUN/enb_stdout.txt" || { log "ERROR: srsENB no arrancó"; cat "$RUN/enb_stdout.txt"; exit 1; }

log "Lanzando srsUE (netns $NS)"
T0=$(date +%s.%N)
"$BIN/srsue/src/srsue" "$CFG/ue.conf" \
  --rf.device_name=zmq \
  --rf.device_args="tx_port=tcp://*:2001,rx_port=tcp://localhost:2000,id=ue,base_srate=23.04e6" \
  --rat.eutra.dl_earfcn=3350 --gw.netns="$NS" \
  --log.filename="$RUN/ue.log" --log.all_level=warning --log.rrc_level=info --log.nas_level=info \
  --pcap.enable=nas --pcap.nas_filename="$RUN/ue_nas.pcap" \
  --general.metrics_csv_enable=true --general.metrics_csv_filename="$RUN/ue_metrics.csv" \
  < /dev/null > "$RUN/ue_stdout.txt" 2>&1 &

for i in $(seq 1 120); do
  grep -q "Network attach successful" "$RUN/ue_stdout.txt" && break
  sleep 0.5
done
grep -q "Network attach successful" "$RUN/ue_stdout.txt" || { log "ERROR: no hubo attach en 60 s"; tail -20 "$RUN/ue_stdout.txt"; exit 1; }
T1=$(date +%s.%N)
UE_IP=$(grep -o 'IP: [0-9.]*' "$RUN/ue_stdout.txt" | head -1 | cut -d' ' -f2)
log "Attach OK en $(LC_ALL=C awk "BEGIN{printf \"%.1f\", $T1-$T0}") s, IP UE = $UE_IP"
ip netns exec "$NS" ip route add default dev tun_srsue 2>/dev/null

log "ping (50 x 0.2 s)"
ip netns exec "$NS" ping -c 50 -i 0.2 "$UPF_IP" > "$RUN/ping.txt" 2>&1
tail -2 "$RUN/ping.txt" | tee -a "$RUN/run.txt"

iperf3 -s -B "$UPF_IP" > "$RUN/iperf_server.txt" 2>&1 &
IPERF_PID=$!
sleep 1

echo "DL_START $(date +%s.%N)" >> "$RUN/run.txt"
log "iperf3 TCP DL 60 s (prueba de carga)"
ip netns exec "$NS" iperf3 -c "$UPF_IP" -R -t 60 -J > "$RUN/iperf_dl_tcp.json"
echo "DL_END $(date +%s.%N)" >> "$RUN/run.txt"
sleep 2
log "iperf3 TCP UL 30 s"
ip netns exec "$NS" iperf3 -c "$UPF_IP" -t 30 -J > "$RUN/iperf_ul_tcp.json"
sleep 2
log "iperf3 UDP DL 20 Mbit/s, 20 s"
ip netns exec "$NS" iperf3 -c "$UPF_IP" -R -u -b 20M -t 20 -J > "$RUN/iperf_dl_udp.json"

log "Fin de mediciones"
grep -ciE 'late|underflow|overflow|real.?time' "$RUN/enb_stdout.txt" "$RUN/ue_stdout.txt" | tee -a "$RUN/run.txt"
