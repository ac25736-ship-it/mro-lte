#!/usr/bin/env python3
"""
Margen A3 que realmente MIDE el UE en la meseta favorable del perfil escalones.

    python3 medir_margen.py ~/barrido_esc ~/barrido_esc_mixto

Lee en ue.log las líneas de la capa RRC
    MEAS:  New measurement serving cell: earfcn=..., pci=1, rsrp=62.70 dBm, ...
    MEAS:  New measurement neighbour cell: earfcn=..., pci=2, rsrp=...
y calcula, mientras sirve la PCI 1, margen = RSRP(PCI 2) - RSRP(PCI 1).

En escalones la meseta B (0.50, 1.00) da +6,02 dB nominales y la A da -3 dB;
las transiciones duran 1 s, así que las muestras con margen > 3 dB son la
meseta B. De ellas sale el margen medido (mediana, p10, p90) y la fracción
de muestras que superan el umbral efectivo (a3_offset + hysteresis).

Escribe margen_escenarios.csv en cada carpeta e imprime una tabla.
"""

import csv
import re
import statistics
import sys
from pathlib import Path

TS = r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+)"
RE_MED = re.compile(TS + r".*MEAS:\s+New measurement (\w+) cell:\s*earfcn=\d+,\s*pci=(\d+),\s*rsrp=([-+0-9.]+)")
RE_HO = re.compile(r"Received HO command to target PCell=(\d+)")
RE_NOMBRE = re.compile(r"a3-(\d+)_hys-(\d+)_ttt-(\d+)_(lento|medio|rapido)(?:_(\w+))?$")
MESETA_MIN_DB = 3.0


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, max(0, int(round(p / 100 * (len(v) - 1)))))]


def margenes(ruta):
    """Margen PCI2 - PCI1 en cada medida, solo antes del primer HO (sirve PCI 1)."""
    ultimo = {}
    serv = None
    out = []
    with open(ruta, errors="ignore") as f:
        for linea in f:
            if "HO command" in linea and RE_HO.search(linea):
                break
            if "New measurement" not in linea:
                continue
            m = RE_MED.match(linea)
            if not m:
                continue
            tipo, pci, rsrp = m[2], m[3], float(m[4])
            ultimo[pci] = rsrp
            if tipo == "serving":
                serv = pci
            if serv == "1" and "1" in ultimo and "2" in ultimo:
                out.append(ultimo["2"] - ultimo["1"])
    return out


def leer_bitacora(base):
    try:
        with open(base / "bitacora.csv", newline="") as f:
            return {r["nombre"]: r for r in csv.DictReader(f)}
    except FileNotFoundError:
        return {}


def procesar(base):
    base = Path(base).expanduser()
    bit = leer_bitacora(base)
    filas = []
    for carpeta in sorted(base.glob("[0-9][0-9][0-9]_*")):
        nombre = carpeta.name.split("_", 1)[1]
        m = RE_NOMBRE.match(nombre)
        if not m or not (carpeta / "ue.log").exists():
            continue
        a3, hys, ttt, vel, _ = m.groups()
        umbral = (int(a3) + int(hys)) * 0.5
        mg = margenes(carpeta / "ue.log")
        meseta = [x for x in mg if x > MESETA_MIN_DB]
        fila = {
            "id": int(carpeta.name[:3]),
            "escenario": nombre,
            "umbral_db": umbral,
            "ttt_ms": int(ttt),
            "velocidad": vel,
            "handovers": bit.get(nombre, {}).get("handovers", ""),
            "muestras": len(mg),
            "muestras_meseta": len(meseta),
            "margen_med_db": round(statistics.median(meseta), 2) if meseta else "",
            "margen_p10_db": round(pct(meseta, 10), 2) if meseta else "",
            "margen_p90_db": round(pct(meseta, 90), 2) if meseta else "",
            "margen_max_db": round(max(mg), 2) if mg else "",
            "frac_sobre_umbral": round(sum(x > umbral for x in meseta) / len(meseta), 3) if meseta else "",
        }
        filas.append(fila)
    if not filas:
        print(f"{base}: sin escenarios")
        return
    with open(base / "margen_escenarios.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)
    print(f"\n{base}: {len(filas)} escenarios → {base / 'margen_escenarios.csv'}")
    print(f"  {'id':>3} {'escenario':34} {'umbral':>6} {'HO':>3} {'mediana':>8} {'p10':>6} {'p90':>6} {'max':>6} {'>umbral':>8}")
    for x in filas:
        print(f"  {x['id']:>3} {x['escenario']:34} {x['umbral_db']:>6} {str(x['handovers']):>3} "
              f"{str(x['margen_med_db']):>8} {str(x['margen_p10_db']):>6} {str(x['margen_p90_db']):>6} "
              f"{str(x['margen_max_db']):>6} {str(x['frac_sobre_umbral']):>8}")
    med = [x["margen_med_db"] for x in filas if x["margen_med_db"] != ""]
    if med:
        print(f"  margen medido en meseta B: mediana {statistics.median(med):.2f} dB "
              f"(nominal +6,02) · rango {min(med):.2f} a {max(med):.2f}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("uso: python3 medir_margen.py CARPETA [CARPETA ...]")
    for b in sys.argv[1:]:
        procesar(b)
