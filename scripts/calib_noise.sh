#!/usr/bin/env bash
# Calibración del ruido DL del broker: relación entre el nivel de ruido n (dB) y la SNR que reporta srsUE.
#   sudo bash scripts/calib_noise.sh            -> runs/calib_noise/ ; luego: analysis/calib_noise.py
# Solo C1 activa (g = G_DB, las demás a -80 dB); el ruido sube en escalones de 2,5 dB cada 3 s
# desde N_START (40) durante N_STEPS (25) escalones: con g = -10 dB cubre SNR ≈ +23 a −37 dB (C ≈ 72,8 dB).
# Umbral de sincronización de srsUE a -30 dB durante la calibración, para que no haya RLF.
set -uo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Ejecuta con sudo"; exit 1; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN="$ROOT/runs/calib_noise"
G_DB="${G_DB:--10}"
source "$ROOT/scripts/lib_srsran.sh"
finish() { kill_all; [ -n "${SUDO_USER:-}" ] && chown -R "$SUDO_USER:$SUDO_USER" "$RUN"; }
rm -rf "$RUN"; mkdir -p "$RUN"; kill_all; trap finish EXIT
check_core || exit 1
for e in enb1 enb2; do
  python3 "$ROOT/orchestrator/gen_rr.py" "$CFG/rr_$e.conf.tmpl" "$RUN/rr_$e.conf" --offset-db 3 --hys-db 0 --ttt-ms 480 || exit 1
done
ip netns add "$NS"
start_enb enb1 0x19B 127.0.1.1 "$RUN/rr_enb1.conf" \
  "tx_port0=tcp://*:2101,rx_port0=tcp://localhost:2100,tx_port1=tcp://*:2201,rx_port1=tcp://localhost:2200"
wait_enb enb1 || exit 1
start_enb enb2 0x19C 127.0.1.2 "$RUN/rr_enb2.conf" "tx_port=tcp://*:2301,rx_port=tcp://localhost:2300"
wait_enb enb2 || exit 1
start_broker "2101:2100,2201:2200,2301:2300" "$G_DB,-80,-80" --noise-db=-120 || exit 1
# PHY en debug solo aquí: la SNR del estimador de canal (la que decide in/out-of-sync) solo se registra en debug
start_ue --phy.in_sync_snr_db_th=-30 --log.phy_level=debug --log.phy_lib_level=none
wait_attach 60 || exit 1
sleep 3
python3 - "$RUN/steps.csv" "$G_DB" "${N_START:-40}" "${N_STEPS:-25}" <<'PY'
import sys, time, xmlrpc.client
s = xmlrpc.client.ServerProxy("http://127.0.0.1:8090", allow_none=True)
out = open(sys.argv[1], "w"); out.write("t_start,t_end,gain_db,noise_db\n")
g = float(sys.argv[2])
for k in range(int(sys.argv[4])):      # n desde N_START en pasos de 2,5 dB
    n = float(sys.argv[3]) + 2.5 * k
    s.set_noise_db(n); t0 = time.time(); time.sleep(3.0)
    out.write(f"{t0:.3f},{time.time():.3f},{g},{n}\n"); out.flush()
s.set_noise_db(-120)
PY
log "calibración terminada"
