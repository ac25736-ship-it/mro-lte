#!/usr/bin/env bash
# Registra en el HSS de Open5GS la USIM de prueba de srsue/ue.conf.example (Milenage). Idempotente.
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
IMSI=001010123456780
K=00112233445566778899aabbccddeeff
OPC=63BFA50EE6523365FF14C1F45F88737D
"$D/open5gs-dbctl" remove "$IMSI" >/dev/null 2>&1 || true
"$D/open5gs-dbctl" add_ue_with_apn "$IMSI" "$K" "$OPC" internet
mongosh --quiet open5gs --eval "printjson(db.subscribers.findOne({imsi:'$IMSI'},{imsi:1,'security.k':1,'security.opc':1,'slice.session.name':1,_id:0}))"
