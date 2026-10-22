#!/usr/bin/env bash
# Avance de la validación (Fase 6), sin sudo: corridas hechas / total, tiempo estimado restante y últimas líneas.
# Uso: bash scripts/avance_validacion.sh
cd "$(dirname "$0")/.." || exit 1
.venv/bin/python orchestrator/sweep.py --plan validation --dry-run 2>/dev/null | grep -m1 'plan=validation' \
  | sed -E 's/.*plan=validation: ([0-9]+) corridas, ([0-9]+) ya hechas, ([0-9]+) pendientes, ~([0-9.]+) h.*/hechas \2\/\1 · pendientes \3 · faltan ~\4 h/'
if pgrep -af 'python[^ ]* orchestrator/sweep[.]py --plan validation' | grep -qv -- '--dry-run'; then
  echo "estado: corriendo"; else echo "estado: detenido"; fi
[ -f runs/STOP ] && echo "AVISO: existe runs/STOP (parada pedida)"
fails=$(grep -c '"ok": false' runs/validation/sweep_log.jsonl 2>/dev/null); echo "intentos fallidos: ${fails:-0}"
tail -n 3 runs/validation.log 2>/dev/null || true
