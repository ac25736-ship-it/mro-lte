#!/usr/bin/env bash
# Parámetros A3 (a3-Offset, hysteresis, timeToTrigger) del measConfig enviado por srsENB, decodificados de su captura
# MAC (DLT 149 = UDP con framing mac-lte). Entre paréntesis, el valor del IE de 36.331 (pasos de 0,5 dB).
# Uso: scripts/decode_a3.sh runs/<plan>/<corrida>/enb1_mac.pcap
tshark -o 'uat:user_dlts:"User 2 (DLT=149)","udp","0","","0",""' --enable-heuristic mac_lte_udp \
  -o mac-lte.attempt_rrc_decode:TRUE -o mac-lte.attempt_to_dissect_srb_sdus:TRUE -o rlc-lte.call_pdcp_for_srb:TRUE \
  -r "$1" -Y 'lte-rrc.a3_Offset' -V 2>/dev/null \
  | grep -E 'a3-Offset:|hysteresis:|timeToTrigger:' | sed 's/^ *//' | sort | uniq -c
