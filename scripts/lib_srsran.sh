# Funciones comunes para lanzar srsENB/srsUE/broker (se carga con `source`). Requiere root.
# Variables esperadas: ROOT, RUN (directorio de salida). Opcionales: PRB (25), NS (ue1).

BIN="$ROOT/third_party/srsRAN_4G/build"
CFG="$ROOT/configs/srsran"
PRB="${PRB:-25}"
NS="${NS:-ue1}"
UPF_IP=10.45.0.1
ZMQ_SR=23.04e6

log() { echo "[$(date +%T.%3N)] $*" | tee -a "$RUN/run.txt"; }

wait_exit() {  # wait_exit <nombre_proceso> <timeout_s>: espera que termine; si no, SIGKILL
  local i
  for i in $(seq 1 $(( $2 * 4 ))); do pgrep -x "$1" >/dev/null || return 0; sleep 0.25; done
  log "AVISO: $1 no terminó en $2 s, SIGKILL"; pkill -9 -x "$1"; return 0
}

# Orden: UE -> eNB(s) (el broker sigue vivo para que no se bloqueen en ZMQ) -> broker -> captura.
# Hay que esperar la salida limpia para que srsENB/srsUE vacíen los pcap y los CSV.
kill_all() {
  pkill -INT -x srsue 2>/dev/null && wait_exit srsue 10
  pkill -INT -x srsenb 2>/dev/null && wait_exit srsenb 15
  stop_broker
  if [ -n "${TSHARK_PID:-}" ]; then kill -INT "$TSHARK_PID" 2>/dev/null; wait "$TSHARK_PID" 2>/dev/null; TSHARK_PID=; fi
  ip netns del "$NS" 2>/dev/null
  return 0
}

start_s1ap_capture() {  # captura SCTP (S1AP) y GTP-C en loopback: incluye el lado del MME
  # -w - y redirección: dumpcap no puede abrir directamente archivos en este directorio (Permission denied)
  tshark -q -i lo -f "sctp or udp port 2123" -w - > "$RUN/s1ap_lo.pcapng" 2> "$RUN/tshark.txt" &
  TSHARK_PID=$!
  sleep 1
}

check_core() {
  local s
  for s in open5gs-mmed open5gs-hssd open5gs-sgwcd open5gs-sgwud open5gs-smfd open5gs-upfd open5gs-pcrfd; do
    systemctl is-active -q "$s" || { log "ERROR: $s no está activo"; return 1; }
  done
}

# start_enb <nombre> <enb_id> <bind_ip> <rr.conf> <zmq_ports>
#   zmq_ports: "tx_port0=tcp://*:2101,rx_port0=tcp://localhost:2100,..."
start_enb() {
  local name=$1 id=$2 ip=$3 rr=$4 ports=$5
  "$BIN/srsenb/src/srsenb" "$CFG/enb.conf" \
    --enb_files.sib_config="$CFG/sib.conf" --enb_files.rr_config="$rr" --enb_files.rb_config="$CFG/rb.conf" \
    --enb.enb_id="$id" --enb.mme_addr=127.0.0.2 --enb.gtp_bind_addr="$ip" --enb.s1c_bind_addr="$ip" \
    --enb.n_prb="$PRB" \
    --rf.device_name=zmq --rf.device_args="fail_on_disconnect=true,$ports,id=$name,base_srate=$ZMQ_SR" \
    --log.filename="$RUN/$name.log" --log.all_level=warning --log.rrc_level=info --log.s1ap_level=info \
    --pcap.enable=true --pcap.filename="$RUN/${name}_mac.pcap" \
    --pcap.s1ap_enable=true --pcap.s1ap_filename="$RUN/${name}_s1ap.pcap" \
    --expert.metrics_csv_enable=true --expert.metrics_csv_filename="$RUN/${name}_metrics.csv" \
    < /dev/null > "$RUN/${name}_stdout.txt" 2>&1 &
}

wait_enb() {  # wait_enb <nombre>
  local i
  for i in $(seq 1 40); do grep -q "eNodeB started" "$RUN/$1_stdout.txt" && return 0; sleep 0.25; done
  log "ERROR: $1 no arrancó"; tail -20 "$RUN/$1_stdout.txt"; return 1
}

start_ue() {  # start_ue [args extra de srsue]
  "$BIN/srsue/src/srsue" "$CFG/ue.conf" \
    --rf.device_name=zmq --rf.device_args="tx_port=tcp://*:2001,rx_port=tcp://localhost:2000,id=ue,base_srate=$ZMQ_SR" \
    --rat.eutra.dl_earfcn=3350 --gw.netns="$NS" \
    --log.filename="$RUN/ue.log" --log.all_level=warning --log.rrc_level=info --log.nas_level=info \
    --pcap.enable=nas --pcap.nas_filename="$RUN/ue_nas.pcap" \
    --general.metrics_csv_enable=true --general.metrics_csv_filename="$RUN/ue_metrics.csv" \
    "$@" < /dev/null > "$RUN/ue_stdout.txt" 2>&1 &
}

wait_attach() {  # wait_attach [timeout_s]
  local i n=$(( ${1:-60} * 2 ))
  for i in $(seq 1 $n); do grep -q "Network attach successful" "$RUN/ue_stdout.txt" && break; sleep 0.5; done
  grep -q "Network attach successful" "$RUN/ue_stdout.txt" || { log "ERROR: no hubo attach"; tail -20 "$RUN/ue_stdout.txt"; return 1; }
  ip netns exec "$NS" ip route add default dev tun_srsue 2>/dev/null
  log "Attach OK, IP UE = $(grep -o 'IP: [0-9.]*' "$RUN/ue_stdout.txt" | head -1 | cut -d' ' -f2)"
}

BROKER_PIDFILE=/run/mro-lte-broker.pid
stop_broker() {  # por PID (pkill -f podría coincidir con otras líneas de comando que mencionen el script)
  local p
  [ -f "$BROKER_PIDFILE" ] || return 0
  p=$(cat "$BROKER_PIDFILE")
  if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then
    kill "$p" 2>/dev/null; sleep 0.5; kill -9 "$p" 2>/dev/null
  fi
  rm -f "$BROKER_PIDFILE"
}

start_broker() {  # start_broker <cells> <gains_db> [args extra]
  python3 "$ROOT/broker/handover_broker.py" --cells "$1" --gains-db "$2" "${@:3}" > "$RUN/broker.txt" 2>&1 &
  echo $! > "$BROKER_PIDFILE"
  local i
  for i in $(seq 1 40); do grep -q "broker listo" "$RUN/broker.txt" && return 0; sleep 0.25; done
  log "ERROR: el broker no arrancó"; cat "$RUN/broker.txt"; return 1
}
