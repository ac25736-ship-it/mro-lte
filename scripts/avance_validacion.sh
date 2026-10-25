#!/usr/bin/env bash
# Avance de un plan de corridas (Fase 6), sin sudo: corridas hechas / total, tiempo estimado restante y últimas líneas.
# Uso: bash scripts/avance_validacion.sh [validation|replicacion]   (por defecto: validation)
cd "$(dirname "$0")/.." || exit 1
PLAN="${1:-validation}"
case "$PLAN" in validation) DIR=runs/validation ;; replicacion) DIR=runs/replicacion ;; *) echo "plan: validation | replicacion"; exit 1 ;; esac
.venv/bin/python orchestrator/sweep.py --plan "$PLAN" --dry-run 2>/dev/null | grep -m1 "plan=$PLAN" \
  | sed -E "s/.*plan=$PLAN: ([0-9]+) corridas, ([0-9]+) ya hechas, ([0-9]+) pendientes, ~([0-9.]+) h.*/hechas \2\/\1 · pendientes \3 · faltan ~\4 h/"
if pgrep -af "python[^ ]* orchestrator/sweep[.]py --plan $PLAN" | grep -qv -- '--dry-run'; then
  echo "estado: corriendo"; else echo "estado: detenido"; fi
[ -f runs/STOP ] && echo "AVISO: existe runs/STOP (parada pedida)"
fails=$(grep -c '"ok": false' "$DIR/sweep_log.jsonl" 2>/dev/null); echo "intentos fallidos: ${fails:-0}"
tail -n 3 "runs/$PLAN.log" 2>/dev/null || true
