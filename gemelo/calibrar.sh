#!/bin/bash
# Rejilla corta de calibración del gemelo (resultados en resultados/calib.txt)
cd "$(dirname "$0")"
for f in none 0.7 0.85 1.0; do for v in 0 3 8; do for sn in 0.05 0.3; do
  arg=""; [ "$f" != none ] && arg="--media-f $f"
  r=$(python3 validar.py --semillas 6 --sigma-nativo $sn $arg --param sigma_fad_db=0.02 sigma_med_db=0.02 vecina_por_rrc=$v 2>&1 | grep -E "TOTAL|carga medida")
  echo "f=$f vec=$v sn=$sn | $(echo $r | tr '\n' ' ')"
done; done; done | tee resultados/calib.txt
