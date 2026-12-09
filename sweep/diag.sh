#!/bin/bash
# Recoge todo lo necesario para diagnosticar una corrida del orquestador.
#   bash diag.sh ~/barrido_prueba4
# Deja el informe en /tmp/diag.txt y lo imprime.

D="${1:-$HOME/barrido_prueba4}"
C=$(ls -d "$D"/0*/ 2>/dev/null | head -1)
OUT=/tmp/diag.txt

{
echo "=== carpeta: $C"
echo
echo "=== bitacora"
cat "$D/bitacora.csv" 2>/dev/null
echo
echo "=== dataset (filas)"
wc -l < "$D/dataset_completo.csv" 2>/dev/null
python3 -c "
import csv,sys
try: fs=list(csv.DictReader(open('$D/dataset_completo.csv')))
except Exception as e: print('sin dataset:',e); sys.exit()
for f in fs:
    print({k:f[k] for k in ('ho_id','resultado','duracion_ho_ms','margen_db',
          'margen_ganancia_db','g0_disparo','g1_disparo','pci_servidora','pci_vecina')})
"
echo
echo "=== ping"
tail -3 "$C/ping.out" 2>/dev/null
echo
echo "=== attach"
grep -m1 "Network attach successful" "$C"/ue*.out 2>/dev/null
echo
echo "=== condicion A3 (veces / primera / ultima)"
grep -c "enter_condition=1" "$C/ue.log" 2>/dev/null
grep "enter_condition=1" "$C/ue.log" 2>/dev/null | head -1
grep "enter_condition=1" "$C/ue.log" 2>/dev/null | tail -1
echo
echo "=== informes de medicion recibidos por el eNB"
grep -c "measurementReport" "$C/enb.log" 2>/dev/null
echo
echo "=== eventos de handover en el eNB"
grep -E "Starting (intraeNB|S1) Handover|successfully handovered|rrc_mobility" "$C/enb.log" 2>/dev/null | tail -8
echo
echo "=== medidas de vecina"
grep "Found neighbour cell" "$C/ue.log" 2>/dev/null | awk '{print $1, $(NF-5)}' | head -12
echo
echo "=== ganancias: inicio, extremo, fin"
head -2 "$C/ganancias.csv" 2>/dev/null
awk -F, 'NR>1 && $2+0<0.45' "$C/ganancias.csv" 2>/dev/null | head -2
tail -1 "$C/ganancias.csv" 2>/dev/null
echo
echo "=== errores del UE"
grep -E "\[E\]" "$C/ue.log" 2>/dev/null | tail -6
echo
echo "=== errores del eNB"
grep -E "\[E\]" "$C/enb.log" 2>/dev/null | tail -6
} | tee "$OUT"

echo
echo ">>> informe guardado en $OUT"
