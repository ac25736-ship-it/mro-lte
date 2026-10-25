#!/usr/bin/env bash
# Fase 1 — Entorno Python del análisis/ML (sin sudo). El broker usa el python3 del sistema (GNU Radio).
# requirements.txt exige Python >= 3.12 (Ubuntu 22.04 trae 3.10: entonces se usa uv, que baja un 3.12 propio).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY=""
for c in python3 python3.13 python3.12; do
    if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 12))'; then PY="$c"; break; fi
done
if [ -n "$PY" ]; then
    "$PY" -m venv "$ROOT/.venv"
elif command -v uv >/dev/null; then
    uv venv --seed --python 3.12 "$ROOT/.venv"
else
    echo "ERROR: hace falta Python >= 3.12. En Ubuntu 22.04: curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
    echo "       y volver a correr este script (uv crea el .venv con su propio Python 3.12)." >&2
    exit 1
fi
"$ROOT/.venv/bin/pip" install -q --upgrade pip
"$ROOT/.venv/bin/pip" install -q -r "$ROOT/requirements.txt"
"$ROOT/.venv/bin/pip" freeze > "$ROOT/requirements.lock"
echo "OK: .venv listo"; cat "$ROOT/requirements.lock"
