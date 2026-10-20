#!/usr/bin/env bash
# Habilita la "ventana sudo compartida": tras `sudo -v` en cualquier terminal, el usuario
# (y el asistente en esta sesión) puede usar sudo sin contraseña durante 15 min, sin importar el tty.
#   sudo bash scripts/setup_sudo_window.sh          # instalar
#   sudo bash scripts/setup_sudo_window.sh --remove # quitar
# Para cerrar la ventana antes de tiempo: sudo -k
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Ejecuta con sudo"; exit 1; }
U="${SUDO_USER:?ejecuta con sudo desde tu usuario}"
F=/etc/sudoers.d/mro-lte
if [ "${1:-}" = "--remove" ]; then rm -f "$F"; echo "Eliminado $F"; exit 0; fi
TMP=$(mktemp)
printf '# Proyecto mro-lte: ventana sudo compartida entre terminales (timestamp global, 15 min)\nDefaults:%s timestamp_type=global, timestamp_timeout=15\n' "$U" > "$TMP"
visudo -cf "$TMP"
install -m 0440 -o root -g root "$TMP" "$F"
rm -f "$TMP"
echo "OK: $F instalado. Abre la ventana con: sudo -v   (ciérrala con: sudo -k)"
