#!/usr/bin/env bash
# Fase 1 — Compila srsRAN 4G 23.11 con ZMQ (sin sudo, sin make install).
# Binarios en third_party/srsRAN_4G/build/{srsenb/src/srsenb, srsue/src/srsue}
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/third_party/srsRAN_4G"
TAG=release_23_11
COMMIT=eea87b1d893ae58e0b08bc381730c502024ae71f
[ -d "$SRC" ] || git clone --depth 1 --branch "$TAG" https://github.com/srsran/srsRAN_4G.git "$SRC"
[ "$(git -C "$SRC" rev-parse HEAD)" = "$COMMIT" ] || { echo "Commit inesperado en $SRC"; exit 1; }
# Parches del proyecto (idempotente): ver patches/README.md
for p in "$ROOT"/patches/*.patch; do
  if git -C "$SRC" apply --reverse --check "$p" 2>/dev/null; then echo ">> ya aplicado: $(basename "$p")"
  else git -C "$SRC" apply "$p" && echo ">> aplicado: $(basename "$p")"; fi
done
mkdir -p "$SRC/build" && cd "$SRC/build"
# ENABLE_WERROR=OFF: GCC 13 emite avisos array-bounds/stringop que -Werror convierte en error (ver bitácora).
cmake .. -DCMAKE_BUILD_TYPE=Release -DENABLE_WERROR=OFF 2>&1 | tee "$ROOT/docs/cmake_srsran.log"
{ grep -q '^-- Found libZEROMQ' "$ROOT/docs/cmake_srsran.log" || grep -q '^ZEROMQ_FOUND:INTERNAL=TRUE' CMakeCache.txt; } \
  && echo ">> ZeroMQ detectado" || { echo ">> ERROR: CMake no detectó ZeroMQ"; exit 1; }
make -j"$(nproc)" srsenb srsue 2>&1 | tail -20
ls -l srsenb/src/srsenb srsue/src/srsue
