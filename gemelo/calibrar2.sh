#!/bin/bash
# Calibración 2: retraso de la vecina proporcional al periodo RRC (medido en la demo nativa)
cd "$(dirname "$0")"
for v in 0 50 100 170 250; do for f in none 0.85; do
  arg=""; [ "$f" != none ] && arg="--media-f $f"
  r=$(python3 validar.py --semillas 6 --sigma-nativo 0.36 $arg --param sigma_fad_db=0.02 sigma_med_db=0.02 vecina_por_rrc=$v 2>&1 | grep -E "TOTAL|carga medida")
  echo "vec=$v f=$f | $(echo $r | tr '\n' ' ')"
done; done | tee resultados/calib2.txt
