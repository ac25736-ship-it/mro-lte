#!/usr/bin/env python3
"""Captura de pantalla vía xdg-desktop-portal (Wayland). Uso: portal_shot.py destino.png"""
import sys, shutil, urllib.parse
from gi.repository import Gio, GLib
dest = sys.argv[1]
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
loop = GLib.MainLoop(); res = {}
def on_resp(conn, sender, path, iface, sig, params):
    code, results = params.unpack(); res['code'] = code; res['uri'] = results.get('uri'); loop.quit()
token = 'g11shot'
sender = bus.get_unique_name()[1:].replace('.', '_')
hpath = f'/org/freedesktop/portal/desktop/request/{sender}/{token}'
bus.signal_subscribe(None, 'org.freedesktop.portal.Request', 'Response', hpath, None, 0, on_resp)
bus.call_sync('org.freedesktop.portal.Desktop', '/org/freedesktop/portal/desktop', 'org.freedesktop.portal.Screenshot',
              'Screenshot', GLib.Variant('(sa{sv})', ('', {'handle_token': GLib.Variant('s', token), 'interactive': GLib.Variant('b', False)})),
              None, 0, -1, None)
GLib.timeout_add_seconds(20, loop.quit); loop.run()
if res.get('code') == 0 and res.get('uri'):
    src = urllib.parse.unquote(urllib.parse.urlparse(res['uri']).path); shutil.move(src, dest); print('OK', dest)
else:
    print('FALLO', res); sys.exit(1)
