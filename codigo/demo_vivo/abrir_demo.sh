#!/bin/bash
# Abre la demo en Firefox con un perfil limpio (sin pestañas ni extensiones) y en pantalla completa.
# Salir: Alt+F4.  Cierra antes el Firefox normal para liberar RAM.
cd "$(dirname "$0")"
systemctl --user is-active --quiet g11-demo || systemctl --user start g11-demo
exec firefox --no-remote -profile "$PWD/ff_demo" --kiosk "http://localhost:8000${1:-/}"
