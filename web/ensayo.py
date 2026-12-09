#!/usr/bin/env python3
"""Grupo 11 · Ensayo de la demo: lanza una lista de corridas por la API del servidor y resume.

    python3 ensayo.py            (con servidor.py corriendo en :8000)

Salida: ensayo_final.json (o ensayo_servicio.json / ensayo_tras_attach.json según el modo) junto a
servidor.py, con una fila por corrida: configuración, P(HO) sellada, HO medidos y acierto.
"""
import json
import time
import urllib.request
from pathlib import Path

URL = "http://localhost:8000"
RUNS = Path(__file__).resolve().parent / "runs"
PRESETS = {
    "Banco limpio":        (3, 0, 480, "ninguna"),
    "UE cargado":          (3, 0, 480, "alta"),
    "Defecto · media":     (3, 0, 480, "media"),
    "Política ML · media": (3, 0, 128, "media"),
    "Ping-pong":           (1, 0, 128, "ninguna"),
}
import sys
CORTA = "--cinco" in sys.argv          # una vez cada preset
TRAS = "--tras-attach" in sys.argv    # carga aplicada al terminar el attach (solo presets con carga)
LISTA = [n for n in PRESETS if PRESETS[n][3] != "ninguna"] if TRAS else list(PRESETS) if CORTA else list(PRESETS) + ["UE cargado", "Defecto · media", "Política ML · media"]


def post(ruta, d):
    req = urllib.request.Request(URL + ruta, data=json.dumps(d).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


filas = []
for k, nombre in enumerate(LISTA, 1):
    a3, hys, ttt, carga = PRESETS[nombre]
    r = post("/api/corrida", {"a3_db": a3, "hys_db": hys, "ttt_ms": ttt, "carga": carga, "modo": "s1",
                            "carga_desde": "calentamiento" if TRAS else None})
    run = r["run"]
    print(f"[{time.strftime('%H:%M:%S')}] {k}/{len(LISTA)} {nombre} → {run}", flush=True)
    res = RUNS / run / "resumen.json"
    t0 = time.time()
    while not res.exists() and time.time() - t0 < 900:
        time.sleep(3)
    time.sleep(2)
    d = json.loads(res.read_text())
    d["preset"] = nombre
    filas.append(d)
    s = d.get("sellada") or {}
    print(f"   P={s.get('p')} RRC_sel={s.get('rrc_ms')} HO={d.get('ho')} acierto={d.get('acierto')} "
          f"clase={d.get('clase_mro')} RRC_fin={d.get('rrc_final_ms')} dur={d.get('duracion_total_s')} "
          f"RAMmin={d.get('ram_min_mb')} Tmax={d.get('temp_max_c')}", flush=True)
    time.sleep(5)

(RUNS.parent / ("ensayo_tras_attach.json" if TRAS else "ensayo_servicio.json" if CORTA else "ensayo_final.json")).write_text(json.dumps(filas, indent=2, ensure_ascii=False))
print("listo")
