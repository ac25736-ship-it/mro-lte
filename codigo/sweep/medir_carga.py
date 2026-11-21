#!/usr/bin/env python3
"""
Mide, escenario por escenario, lo cargado que iba el banco y el TTT efectivo.

    python3 medir_carga.py ~/barrido ~/barrido_esc ~/barrido_esc_mixto

Por cada carpeta de barrido escribe carga_escenarios.csv con una fila por
escenario.

Por qué hace falta: srsUE cuenta el time-to-trigger en llamadas a
rrc.run_tti(), suponiendo una por milisegundo. Cuando la pila del UE va con
retraso agrupa varios milisegundos por llamada, y el TTT real se estira:

    ttt_efectivo ≈ ttt_configurado × periodo_rrc

donde periodo_rrc es el intervalo entre llamadas sucesivas, que se lee en
ue.log en las líneas "MEAS:  Calculating trigger for MeasId=" (una por llamada
mientras el UE está conectado).
"""

import csv
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

TS = r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+)"
RE_CALC = re.compile(TS + r".*MEAS:\s+Calculating trigger for MeasId=")
RE_A3 = re.compile(TS + r".*eventId=eventA3, pci=(\d+),.*enter_condition=(\d)")
RE_TX = re.compile(TS + r".*Tx measurementReport")
RE_LENTO = re.compile(r"Detected slow task processing")
RE_NOMBRE = re.compile(r"a3-(\d+)_hys-(\d+)_ttt-(\d+)_(lento|medio|rapido)(?:_(\w+))?$")
RE_RTT = re.compile(r"rtt min/avg/max/mdev = [\d.]+/([\d.]+)/")
SUFIJO = {None: "rampa", "osc": "oscilante", "esc": "escalones"}


def ts(s):
    return datetime.fromisoformat(s)


def percentil(v, p):
    if not v:
        return ""
    v = sorted(v)
    k = min(len(v) - 1, max(0, int(round(p / 100 * (len(v) - 1)))))
    return v[k]


def analizar_ue(ruta):
    calc, a3, tx, lentos = [], [], 0, 0
    try:
        with open(ruta, errors="ignore") as f:
            for linea in f:
                if "MEAS:" in linea:
                    m = RE_CALC.match(linea)
                    if m:
                        calc.append(ts(m[1]))
                        continue
                    m = RE_A3.match(linea)
                    if m:
                        a3.append((ts(m[1]), m[2], m[3] == "1"))
                        continue
                if "Tx measurementReport" in linea and RE_TX.match(linea):
                    tx += 1
                elif "slow task" in linea and RE_LENTO.search(linea):
                    lentos += 1
    except FileNotFoundError:
        return None

    # Periodo entre llamadas a rrc.run_tti() con el UE conectado. Los huecos de
    # más de 5 s son tramos sin conexión (antes del attach, al parar), no lag.
    gaps = [(b - a).total_seconds() * 1000 for a, b in zip(calc, calc[1:])]
    gaps = [g for g in gaps if 0 < g < 5000]

    # Racha más larga con la condición A3 cumplida sin interrupción, por celda.
    mejor = 0.0
    inicio = {}
    for t, pci, ok in a3:
        if ok:
            inicio.setdefault(pci, t)
            mejor = max(mejor, (t - inicio[pci]).total_seconds() * 1000)
        else:
            inicio.pop(pci, None)

    return {
        "llamadas_rrc": len(calc),
        "periodo_rrc_ms": round(statistics.median(gaps), 2) if gaps else "",
        "periodo_rrc_p90_ms": round(percentil(gaps, 90), 2) if gaps else "",
        "evaluaciones_a3": len(a3),
        "a3_cumplida": sum(1 for _, _, ok in a3 if ok),
        "racha_max_ms": round(mejor),
        "informes_tx": tx,
        "avisos_lentitud": lentos,
    }


def leer_bitacora(base):
    d = {}
    try:
        with open(base / "bitacora.csv", newline="") as f:
            for r in csv.DictReader(f):
                d[r["nombre"]] = r
    except FileNotFoundError:
        pass
    return d


def rtt(carpeta):
    try:
        m = RE_RTT.search((carpeta / "ping.out").read_text(errors="ignore"))
        return round(float(m[1]), 1) if m else ""
    except FileNotFoundError:
        return ""


def procesar(base):
    base = Path(base).expanduser()
    bit = leer_bitacora(base)
    filas = []
    for carpeta in sorted(base.glob("[0-9][0-9][0-9]_*")):
        nombre = carpeta.name.split("_", 1)[1]
        m = RE_NOMBRE.match(nombre)
        if not m:
            continue
        a3, hys, ttt, vel, suf = m.groups()
        r = analizar_ue(carpeta / "ue.log")
        if r is None:
            continue
        b = bit.get(nombre, {})
        ttt_ef = ""
        if r["periodo_rrc_ms"] != "":
            ttt_ef = round(int(ttt) * r["periodo_rrc_ms"] / 1000, 2)
        filas.append({
            "id": int(carpeta.name[:3]),
            "escenario": nombre,
            "perfil": SUFIJO.get(suf, suf),
            "a3_offset_db": int(a3) * 0.5,
            "hysteresis_db": int(hys) * 0.5,
            "ttt_ms": int(ttt),
            "velocidad": vel,
            "estado": b.get("estado", ""),
            "handovers": b.get("handovers", ""),
            "duracion_s": b.get("duracion_s", ""),
            "inicio_utc": b.get("t", ""),
            "rtt_medio_ms": rtt(carpeta),
            **r,
            "ttt_efectivo_s": ttt_ef,
        })
    if not filas:
        print(f"{base}: sin escenarios")
        return
    destino = base / "carga_escenarios.csv"
    with open(destino, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)

    per = [x["periodo_rrc_ms"] for x in filas if x["periodo_rrc_ms"] != ""]
    print(f"\n{base}: {len(filas)} escenarios → {destino}")
    if per:
        print(f"  periodo del RRC: mediana {statistics.median(per):.1f} ms · "
              f"mín {min(per):.1f} · máx {max(per):.1f}")
    print(f"  {'id':>3} {'escenario':34} {'HO':>3} {'periodo':>8} {'TTT ef.':>8} {'racha':>7} {'lento':>6}")
    for x in filas:
        print(f"  {x['id']:>3} {x['escenario']:34} {str(x['handovers']):>3} "
              f"{str(x['periodo_rrc_ms']):>8} {str(x['ttt_efectivo_s']):>8} "
              f"{x['racha_max_ms']/1000:>6.1f}s {x['avisos_lentitud']:>6}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("uso: python3 medir_carga.py CARPETA [CARPETA ...]")
    for b in sys.argv[1:]:
        procesar(b)
