#!/usr/bin/env bash
# Fase 1 — Entorno Python del análisis/ML (sin sudo). El broker usa el python3 del sistema (GNU Radio).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
python3 -m venv "$ROOT/.venv"
"$ROOT/.venv/bin/pip" install -q --upgrade pip
"$ROOT/.venv/bin/pip" install -q -r "$ROOT/requirements.txt"
"$ROOT/.venv/bin/pip" freeze > "$ROOT/requirements.lock"
echo "OK: .venv listo"; cat "$ROOT/requirements.lock"
