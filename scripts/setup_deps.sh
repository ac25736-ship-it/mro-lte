#!/usr/bin/env bash
# Fase 1 — Dependencias del sistema (requiere sudo). Ejecutar UNA vez:
#   sudo bash scripts/setup_deps.sh 2>&1 | tee docs/setup_deps.log
# Instala: toolchain + libs de srsRAN 4G 23.11, GNU Radio 3.10, iperf3, tshark,
# python3-venv, MongoDB 8.0 (repo oficial) y Open5GS (PPA open5gs/latest).
# No cambia la configuración de Open5GS (eso va en setup_open5gs.sh).
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Ejecuta con sudo"; exit 1; }
export DEBIAN_FRONTEND=noninteractive

# tshark: no permitir captura a usuarios no root (valor por defecto); capturamos con sudo.
echo "wireshark-common wireshark-common/install-setuid boolean false" | debconf-set-selections

apt-get update
apt-get install -y \
  build-essential cmake pkg-config \
  libfftw3-dev libmbedtls-dev libboost-program-options-dev libconfig++-dev \
  libsctp-dev libzmq3-dev \
  gnuradio iperf3 tshark python3-venv python3-pip \
  sysstat iproute2 software-properties-common gnupg curl

# --- MongoDB 8.0 (base de datos del HSS/PCRF de Open5GS) ---
if [ ! -f /usr/share/keyrings/mongodb-server-8.0.gpg ]; then
  curl -fsSL https://pgp.mongodb.com/server-8.0.asc | gpg -o /usr/share/keyrings/mongodb-server-8.0.gpg --dearmor
fi
echo "deb [ arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server-8.0.gpg ] https://repo.mongodb.org/apt/ubuntu noble/mongodb-org/8.0 multiverse" \
  > /etc/apt/sources.list.d/mongodb-org-8.0.list

# --- Open5GS (PPA oficial) ---
add-apt-repository -y ppa:open5gs/latest

apt-get update
apt-get install -y mongodb-org
systemctl enable --now mongod
apt-get install -y open5gs

# SCTP para S1AP (se autocarga al abrir un socket SCTP; lo cargamos ya para verificar)
modprobe sctp

echo
echo "=== Verificación ==="
gcc --version | head -1
cmake --version | head -1
gnuradio-config-info --version
mongod --version | head -1
systemctl is-active mongod
dpkg-query -W -f='${Package} ${Version}\n' open5gs open5gs-mme open5gs-hss open5gs-sgwc open5gs-sgwu open5gs-smf open5gs-upf open5gs-pcrf
systemctl is-active open5gs-mmed open5gs-hssd open5gs-sgwcd open5gs-sgwud open5gs-smfd open5gs-upfd open5gs-pcrfd || true
ip -br addr show ogstun || true
lsmod | grep -w sctp
echo "OK: setup_deps terminado"
