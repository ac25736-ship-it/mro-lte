#!/usr/bin/env bash
# Fase 1 — Configura Open5GS para el proyecto (requiere sudo):
#   sudo bash scripts/setup_open5gs.sh 2>&1 | tee docs/setup_open5gs.log
# - MME: PLMN 001-01, TAC 7 (S1-MME queda en loopback 127.0.0.2:36412, valor por defecto).
# - Deshabilita el mongod nativo (8.0 no arranca con kernel >= 6.19); se usa mongo:7.0 en Docker.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Ejecuta con sudo"; exit 1; }
F=/etc/open5gs/mme.yaml
[ -f "$F.orig" ] || cp -a "$F" "$F.orig"
sed -i -E 's/^(\s+mcc:) 999$/\1 001/; s/^(\s+mnc:) 70$/\1 01/; s/^(\s+tac:) 1$/\1 7/' "$F"
grep -nE '^\s+(mcc|mnc|tac):' "$F"
systemctl disable --now mongod 2>/dev/null || true
systemctl reset-failed mongod 2>/dev/null || true
systemctl restart open5gs-mmed
sleep 2
systemctl is-active open5gs-mmed open5gs-hssd open5gs-pcrfd open5gs-sgwcd open5gs-sgwud open5gs-smfd open5gs-upfd
ss -lnp --sctp 2>/dev/null | grep 36412 || ss -ln --sctp | grep 36412
echo "OK: setup_open5gs terminado"
