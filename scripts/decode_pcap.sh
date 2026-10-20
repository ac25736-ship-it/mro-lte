#!/usr/bin/env bash
# Decodifica las capturas de srsRAN (usan DLT de usuario): S1AP = USER3 (DLT 150), NAS = USER1 (DLT 148).
# Uso: scripts/decode_pcap.sh <archivo.pcap> [s1ap|nas] [args extra de tshark]
f="$1"; proto="${2:-s1ap}"; shift 2 2>/dev/null || shift $#
case "$proto" in
  s1ap) uat='"User 3 (DLT=150)","s1ap","0","","0",""' ;;
  nas)  uat='"User 1 (DLT=148)","nas-eps","0","","0",""' ;;
  *) echo "protocolo: s1ap|nas"; exit 1 ;;
esac
tshark -o "uat:user_dlts:$uat" -r "$f" -T fields -e frame.time_relative -e _ws.col.Info "$@"
