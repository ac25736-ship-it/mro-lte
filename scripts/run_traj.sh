#!/usr/bin/env bash
# Una corrida: 3 celdas (2 eNB) + broker + srsUE (sin fast fading por defecto), reproduciendo una trayectoria.
#   sudo env SPEED=60 SEED=1 OFFSET_DB=3 HYS_DB=0 TTT_MS=480 CROSSINGS=3 RUN=runs/x bash scripts/run_traj.sh
# Variables: SPEED (km/h), SEED, OFFSET_DB, HYS_DB, TTT_MS, CROSSINGS (2), WINDOW_M (por velocidad),
#            FADING (none por defecto | auto | modelo srsRAN; ver bitácora Fase 4), RUN (directorio de salida, obligatorio),
#            INTERF (ue | broker | none; ver abajo), QOUT_DB (umbral de sincronización de srsUE),
#            TRAJ_MODE (corredor por defecto | borde: peatón en el borde, plan §9), AMP_M y DWELL_S (solo borde),
#            extensiones (docs/preregistro_extensiones.md): ESC (etiqueta), SIGMA_DB, DCORR_M (B3), DROP_DB, DROP_M (B1),
#            PAUSE_S (B2). Sin ellas, la trayectoria y params.json quedan como antes.
# Deja done.flag si la corrida terminó (aunque haya RLF); failed.flag con el motivo si no.
set -uo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Ejecuta con sudo"; exit 1; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
: "${RUN:?falta RUN}"; : "${SPEED:?falta SPEED}"; : "${SEED:?falta SEED}"
OFFSET_DB="${OFFSET_DB:-3}"; HYS_DB="${HYS_DB:-0}"; TTT_MS="${TTT_MS:-480}"; CROSSINGS="${CROSSINGS:-2}"
TRAJ_MODE="${TRAJ_MODE:-corredor}"
FADING="${FADING:-none}"  # decisión Fase 4: sin fast fading (el fading de srsUE rompe la búsqueda de celda)
# Interferencia de vecinas a plena carga (decisión Fase 5). INTERF:
#   ue     (por defecto) parche srsUE patches/srsue_insync_fullload_sinr.patch: la sincronización usa
#          min(SNR, SINR = RSRP_serv - 10log10(sum RSRP_vecinas + ruido)); broker sin ruido; QOUT_DB = -8 dB real.
#   broker ruido DL en el broker (configs/noise_calib.json). Descartado: sesga las RSRP de srsUE y A3 no dispara.
#   none   sin interferencia (vecinas vacías).
INTERF="${INTERF:-ue}"
case "$INTERF" in
  ue) QOUT_DB="${QOUT_DB:--8}"; LOAD=1.0 ;;
  broker) LOAD="${LOAD:-1.0}"
          QOUT_DB="${QOUT_DB:-$(python3 -c "import json;print(json.load(open('$ROOT/configs/noise_calib.json'))['qout_reported_db'])")}" ;;
  none) QOUT_DB="${QOUT_DB:-3}"; LOAD=0 ;;
  *) echo "INTERF: ue | broker | none"; exit 1 ;;
esac
case "$RUN" in /*) ;; *) RUN="$ROOT/$RUN" ;; esac
source "$ROOT/scripts/lib_srsran.sh"
PY="$ROOT/.venv/bin/python"

fail() { log "FALLO: $*"; echo "$*" > "$RUN/failed.flag"; exit 1; }
finish() {
  [ -n "${PING_PID:-}" ] && kill -INT "$PING_PID" 2>/dev/null
  [ -n "${MPSTAT_PID:-}" ] && kill "$MPSTAT_PID" 2>/dev/null
  kill_all
  [ -n "${SUDO_USER:-}" ] && chown -R "$SUDO_USER:$SUDO_USER" "$RUN"
}

rm -rf "$RUN"; mkdir -p "$RUN"
kill_all
trap finish EXIT
check_core || fail "núcleo Open5GS inactivo"

if [ "$FADING" = auto ]; then
  case "$SPEED" in 3) FADING=epa7 ;; 30) FADING=eva74 ;; 60) FADING=etu149 ;; *) FADING=none ;; esac
fi
log "speed=$SPEED seed=$SEED offset=${OFFSET_DB}dB hys=${HYS_DB}dB ttt=${TTT_MS}ms crossings=$CROSSINGS traj=$TRAJ_MODE fading=$FADING PRB=$PRB"
cat > "$RUN/params.json" <<EOF
{"speed_kmh": $SPEED, "seed": $SEED, "offset_db": $OFFSET_DB, "hys_db": $HYS_DB, "ttt_ms": $TTT_MS,
 "crossings": $CROSSINGS, "window_m": ${WINDOW_M:-null}, "fading": "$FADING", "prb": $PRB,
 "interf": "$INTERF", "load": $LOAD, "qout_db": $QOUT_DB, "traj_mode": "$TRAJ_MODE"}
EOF
if [ -n "${ESC:-}" ]; then  # extensiones: se agregan al mismo params.json (parse_kpi --collect las pasa a los CSV)
  "$PY" - "$RUN/params.json" <<EOF || fail "params.json"
import json, sys
p = json.load(open(sys.argv[1]))
p.update(escenario="$ESC", sigma_db=${SIGMA_DB:-6}, dcorr_m=${DCORR_M:-50}, drop_db=${DROP_DB:-0}, drop_m=${DROP_M:-20},
         pause_s=${PAUSE_S:-0})
json.dump(p, open(sys.argv[1], "w"))
EOF
fi

"$PY" "$ROOT/orchestrator/trajectory.py" --speed "$SPEED" --seed "$SEED" --crossings "$CROSSINGS" \
  ${WINDOW_M:+--window "$WINDOW_M"} --mode "$TRAJ_MODE" ${AMP_M:+--amp "$AMP_M"} ${DWELL_S:+--dwell "$DWELL_S"} \
  ${SIGMA_DB:+--sigma "$SIGMA_DB"} ${DCORR_M:+--dcorr "$DCORR_M"} ${DROP_DB:+--drop-db "$DROP_DB"} \
  ${DROP_M:+--drop-m "$DROP_M"} ${PAUSE_S:+--pause "$PAUSE_S"} \
  --out "$RUN/traj.csv" >> "$RUN/run.txt" || fail "trajectory.py"
for e in enb1 enb2; do
  python3 "$ROOT/orchestrator/gen_rr.py" "$CFG/rr_$e.conf.tmpl" "$RUN/rr_$e.conf" \
    --offset-db "$OFFSET_DB" --hys-db "$HYS_DB" --ttt-ms "$TTT_MS" || fail "gen_rr $e"
done

ip netns add "$NS"
start_s1ap_capture
T_START=$(date +%s.%N)
start_enb enb1 0x19B 127.0.1.1 "$RUN/rr_enb1.conf" \
  "tx_port0=tcp://*:2101,rx_port0=tcp://localhost:2100,tx_port1=tcp://*:2201,rx_port1=tcp://localhost:2200"
wait_enb enb1 || fail "enb1 no arrancó"
start_enb enb2 0x19C 127.0.1.2 "$RUN/rr_enb2.conf" "tx_port=tcp://*:2301,rx_port=tcp://localhost:2300"
wait_enb enb2 || fail "enb2 no arrancó"
G0=$(sed -n 2p "$RUN/traj.csv" | cut -d, -f4-6)
if [ "$INTERF" = broker ]; then
  CALIB=$(python3 -c "import json;print(json.load(open('$ROOT/configs/noise_calib.json'))['calib_db'])") \
    || fail "falta configs/noise_calib.json (ejecutar scripts/calib_noise.sh)"
  start_broker "2101:2100,2201:2200,2301:2300" "$G0" --noise-db=-120 || fail "broker"
else
  start_broker "2101:2100,2201:2200,2301:2300" "$G0" || fail "broker"
fi

UE_CH=()
if [ "$FADING" != none ]; then
  UE_CH=(--channel.dl.enable=true --channel.dl.fading.enable=true --channel.dl.fading.model="$FADING"
         --channel.ul.enable=true --channel.ul.fading.enable=true --channel.ul.fading.model="$FADING")
fi
start_ue "${UE_CH[@]}" --phy.in_sync_snr_db_th="$QOUT_DB"
wait_attach 60 || fail "sin attach"
PLAY_INTERF=()
if [ "$INTERF" = broker ]; then
  PLAY_INTERF=(--ue-log "$RUN/ue.log" --calib-db "$CALIB" --load "$LOAD")
  # fijar ya el ruido correspondiente a la posición inicial
  "$PY" "$ROOT/orchestrator/play_trajectory.py" "$RUN/traj.csv" --first-only "${PLAY_INTERF[@]}" || fail "ruido inicial"
fi
T_ATTACH=$(date +%s.%N)
sleep 2

ip netns exec "$NS" ping -D -i 0.01 "$UPF_IP" > "$RUN/ping.txt" 2>&1 &
PING_PID=$!
LC_ALL=C mpstat -P ALL 1 > "$RUN/mpstat.txt" 2>&1 &
MPSTAT_PID=$!
sleep 1
log "TRAJ_START"
"$PY" "$ROOT/orchestrator/play_trajectory.py" "$RUN/traj.csv" --log "$RUN/gains.csv" --log-meta "$RUN/play.json" "${PLAY_INTERF[@]}" \
  | tee -a "$RUN/run.txt" || fail "play_trajectory"
log "TRAJ_END"
kill -INT "$PING_PID" 2>/dev/null; wait "$PING_PID" 2>/dev/null; PING_PID=
kill "$MPSTAT_PID" 2>/dev/null; MPSTAT_PID=
T_STOP=$(date +%s.%N)
kill_all
T_END=$(date +%s.%N)
LC_ALL=C awk -v a="$T_START" -v b="$T_ATTACH" -v c="$T_STOP" -v d="$T_END" \
  'BEGIN{printf "{\"setup_s\": %.1f, \"traj_s\": %.1f, \"teardown_s\": %.1f, \"total_s\": %.1f}\n", b-a, c-b, d-c, d-a}' \
  > "$RUN/timing.json"
cat "$RUN/timing.json" | tee -a "$RUN/run.txt"
date -Iseconds > "$RUN/done.flag"
