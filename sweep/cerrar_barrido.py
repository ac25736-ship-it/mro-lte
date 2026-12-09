#!/usr/bin/env python3
"""
Cierra el barrido. Genera dos datasets y un resumen.

    python3 cerrar_barrido.py ~/barrido

1. dataset_final.csv — una fila por handover, con el signo del margen
   corregido. El margen es destino − servidora, así que cuando sirve la
   celda 2 la razón de ganancias se invierte; el orquestador lo calculaba
   siempre como 20·log10(g1/g0) y dejaba negativos los traspasos de vuelta.

2. dataset_escenarios.csv — una fila por escenario, incluidos los que no
   produjeron ningún handover. Un escenario donde la condición A3 se cumplió
   y el traspaso nunca ocurrió es un handover tardío, que es una de las tres
   averías que estudia la MRO. Sin estas filas el modelo solo ve casos buenos.
"""

import collections
import csv
import math
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path


# ===========================================================================
# Lectura de artefactos de una corrida
# ===========================================================================

def leer_ganancias(carpeta):
    filas = []
    try:
        with open(carpeta / "ganancias.csv", newline="") as f:
            for r in csv.DictReader(f):
                try:
                    filas.append((datetime.fromisoformat(r["t"]),
                                  float(r["cell_gain0"]), float(r["cell_gain1"])))
                except (ValueError, KeyError):
                    pass
    except FileNotFoundError:
        pass
    return filas


def ganancias_en(t_iso, ganancias):
    try:
        t = datetime.fromisoformat(t_iso)
    except (ValueError, TypeError):
        return None
    if t.tzinfo:
        t = t.replace(tzinfo=None)
    previo = None
    for tg, g0, g1 in ganancias:
        if tg.tzinfo:
            tg = tg.replace(tzinfo=None)
        if tg > t:
            break
        previo = (g0, g1)
    return previo


def margen(g0, g1, pci_servidora, celda_destino):
    """Margen destino − servidora, en dB."""
    serv = (pci_servidora or "").strip()
    if not serv:
        d = (celda_destino or "").lower()
        serv = "1" if d.endswith("02") else "2" if d.endswith("01") else ""
    num, den = (g0, g1) if serv == "2" else (g1, g0)
    if num <= 0 or den <= 0:
        return ""
    return round(20 * math.log10(num / den), 2)


def contar(ruta, aguja):
    try:
        with open(ruta, errors="ignore") as f:
            return sum(linea.count(aguja) for linea in f)
    except FileNotFoundError:
        return 0


RE_RTT = re.compile(r"rtt min/avg/max/mdev = [\d.]+/([\d.]+)/")
RE_PERDIDA = re.compile(r"([\d.]+)% packet loss")


def leer_ping(carpeta):
    rtt, perdida = "", ""
    try:
        texto = (carpeta / "ping.out").read_text(errors="ignore")
    except FileNotFoundError:
        return rtt, perdida
    m = RE_RTT.search(texto)
    if m:
        rtt = round(float(m.group(1)), 1)
    m = RE_PERDIDA.search(texto)
    if m:
        perdida = round(float(m.group(1)), 2)
    return rtt, perdida


def partes_del_nombre(nombre):
    """a3-4_hys-0_ttt-256_medio -> (4, 0, 256, 'medio')"""
    m = re.match(r"a3-(\d+)_hys-(\d+)_ttt-(\d+)_(\w+)", nombre)
    if not m:
        return None
    a3, hys, ttt, vel = m.groups()
    return int(a3), int(hys), int(ttt), vel


# ===========================================================================

def main():
    base = Path(sys.argv[1] if len(sys.argv) > 1 else "~/barrido").expanduser()
    if not base.exists():
        sys.exit(f"No encuentro {base}")

    carpetas = {}
    for d in sorted(base.glob("[0-9][0-9][0-9]_*")):
        carpetas[d.name.split("_", 1)[1]] = d
    if not carpetas:
        sys.exit("No hay carpetas de escenario.")

    # ----------------------------------------------------------------- 1
    filas, corregidas = [], 0
    cache = {}
    origen = base / "dataset_completo.csv"
    if origen.exists():
        with open(origen, newline="") as f:
            for fila in csv.DictReader(f):
                esc = fila.get("escenario", "")
                if esc not in cache:
                    c = carpetas.get(esc)
                    cache[esc] = leer_ganancias(c) if c else []
                g = ganancias_en(fila.get("t_disparo", ""), cache[esc])
                if g:
                    nuevo = margen(g[0], g[1], fila.get("pci_servidora", ""),
                                   fila.get("celda_destino", ""))
                    if str(nuevo) != fila.get("margen_ganancia_db", ""):
                        corregidas += 1
                    fila["g0_disparo"], fila["g1_disparo"] = g
                    fila["margen_ganancia_db"] = nuevo
                filas.append(fila)

    if filas:
        destino = base / "dataset_final.csv"
        with open(destino, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
            w.writeheader()
            w.writerows(filas)

    por_escenario = collections.defaultdict(list)
    for x in filas:
        por_escenario[x.get("escenario", "")].append(x)

    # ----------------------------------------------------------------- 2
    escenarios = []
    for nombre, carpeta in carpetas.items():
        p = partes_del_nombre(nombre)
        if not p:
            continue
        a3_u, hys_u, ttt, vel = p
        hos = por_escenario.get(nombre, [])
        exitos = sum(1 for x in hos if x.get("resultado") == "exito")
        fallos = sum(1 for x in hos if x.get("resultado") == "fallo")
        pingpong = sum(1 for x in hos if x.get("resultado") == "ping_pong")

        cond = contar(carpeta / "ue.log", "enter_condition=1")
        informes = contar(carpeta / "enb.log", "measurementReport")
        rtt, perdida = leer_ping(carpeta)

        # Etiqueta a nivel de escenario
        if pingpong:
            etiqueta = "ping_pong"
        elif exitos:
            etiqueta = "handover_ok"
        elif fallos:
            etiqueta = "handover_fallido"
        elif cond:
            etiqueta = "handover_tardio"      # la condición se cumplió y nadie traspasó
        else:
            etiqueta = "sin_condicion"

        duraciones = []
        margenes = []
        for x in hos:
            for campo, acc in (("duracion_ho_ms", duraciones),
                               ("margen_ganancia_db", margenes)):
                try:
                    acc.append(float(x[campo]))
                except (ValueError, KeyError, TypeError):
                    pass

        escenarios.append({
            "escenario": nombre,
            "a3_offset_db": a3_u * 0.5,
            "hysteresis_db": hys_u * 0.5,
            "ttt_ms": ttt,
            "velocidad": vel,
            "rampa_s": {"lento": 30, "medio": 12, "rapido": 5}.get(vel, ""),
            "handovers": len(hos),
            "exitos": exitos,
            "fallos": fallos,
            "ping_pong": pingpong,
            "condicion_a3_veces": cond,
            "informes_medicion": informes,
            "duracion_media_ms": round(statistics.mean(duraciones), 1) if duraciones else "",
            "margen_medio_db": round(statistics.mean(margenes), 2) if margenes else "",
            "rtt_medio_ms": rtt,
            "perdida_pct": perdida,
            "etiqueta": etiqueta,
        })

    escenarios.sort(key=lambda x: x["escenario"])
    destino2 = base / "dataset_escenarios.csv"
    with open(destino2, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(escenarios[0].keys()))
        w.writeheader()
        w.writerows(escenarios)

    # ----------------------------------------------------------------- 3
    print(f"\n{len(filas)} handovers · {corregidas} márgenes recalculados")
    print(f"{len(escenarios)} escenarios")
    print(f"\n  {base/'dataset_final.csv'}")
    print(f"  {destino2}\n")

    print("ETIQUETA POR ESCENARIO")
    cnt = collections.Counter(x["etiqueta"] for x in escenarios)
    for k, v in cnt.most_common():
        print(f"  {k:18} {v:4}   {100*v/len(escenarios):5.1f} %")

    print("\nTASA DE HANDOVER POR TTT")
    for ttt in sorted(set(x["ttt_ms"] for x in escenarios)):
        sub = [x for x in escenarios if x["ttt_ms"] == ttt]
        ok = sum(1 for x in sub if x["etiqueta"] == "handover_ok")
        print(f"  {ttt:5} ms  {ok:3}/{len(sub):<3} escenarios con traspaso")

    print("\nTASA DE HANDOVER POR VELOCIDAD")
    for vel in ("lento", "medio", "rapido"):
        sub = [x for x in escenarios if x["velocidad"] == vel]
        if not sub:
            continue
        ok = sum(1 for x in sub if x["etiqueta"] == "handover_ok")
        print(f"  {vel:8}  {ok:3}/{len(sub):<3} escenarios con traspaso")

    print("\nTASA DE HANDOVER POR a3_offset")
    for a3 in sorted(set(x["a3_offset_db"] for x in escenarios)):
        sub = [x for x in escenarios if x["a3_offset_db"] == a3]
        ok = sum(1 for x in sub if x["etiqueta"] == "handover_ok")
        print(f"  {a3:5} dB  {ok:3}/{len(sub):<3} escenarios con traspaso")

    if filas:
        for campo, etiqueta in (("duracion_ho_ms", "Duración del HO (ms)"),
                                ("margen_db", "Margen medido (dB)"),
                                ("margen_ganancia_db", "Margen por ganancias (dB)")):
            v = []
            for x in filas:
                try:
                    v.append(float(x[campo]))
                except (ValueError, KeyError, TypeError):
                    pass
            if v:
                print(f"\n{etiqueta}: n={len(v)} · mín {min(v):.2f} · "
                      f"mediana {statistics.median(v):.2f} · máx {max(v):.2f}")
        neg = [x for x in filas
               if x.get("margen_ganancia_db") not in ("", None)
               and float(x["margen_ganancia_db"]) < 0]
        if neg:
            print(f"   atención: {len(neg)} márgenes siguen negativos")

    rtts = [x["rtt_medio_ms"] for x in escenarios if x["rtt_medio_ms"] != ""]
    if rtts:
        print(f"\nRTT medio del banco: mediana {statistics.median(rtts):.0f} ms · "
              f"máx {max(rtts):.0f} ms")


if __name__ == "__main__":
    main()
