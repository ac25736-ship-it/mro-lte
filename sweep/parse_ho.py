#!/usr/bin/env python3
"""
parse_ho.py — Extrae el dataset de handover de los logs de srsRAN 4G.

Lee el log del eNodeB (eventos de movilidad) y el del UE (medidas de RSRP),
los cruza por tiempo y produce dos CSV:

  1. <salida>            una fila por intento de handover (el dataset del modelo)
  2. <salida>_rsrp.csv   serie temporal de RSRP, para graficar

Uso:
    python3 parse_ho.py ~/logs/enb.log ~/logs/ue.log -o dataset.csv \
        --a3-offset 6 --hysteresis 0 --ttt 480 --escenario base

Grupo 11 · Optimización del handover con ML en LTE · UNMSM 2026-II
"""

import argparse
import csv
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

# ---------------------------------------------------------------------------
# Formato de marca de tiempo de srsRAN: 2026-10-20T03:54:53.229515
# ---------------------------------------------------------------------------
TS = r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+)"


def ts(cadena):
    """Convierte la marca de tiempo de srsRAN en datetime."""
    return datetime.strptime(cadena, "%Y-%m-%dT%H:%M:%S.%f")


def num(cadena):
    """Convierte a float; devuelve None si es nan o no es numérico."""
    try:
        valor = float(cadena.replace("+", ""))
    except (ValueError, AttributeError):
        return None
    return None if valor != valor else valor  # descarta nan


# ---------------------------------------------------------------------------
# Log del UE: medidas de RSRP
# ---------------------------------------------------------------------------
# Celda servidora, capa RRC:
#   [RRC] [I] MEAS:  New measurement serving cell: earfcn=0, pci=1, rsrp=62.70 dBm, cfo=-165.2 Hz
RE_SERV = re.compile(
    TS + r".*MEAS:\s+New measurement serving cell:\s*"
         r"earfcn=(\d+),\s*pci=(\d+),\s*rsrp=([-+0-9.]+|[-+]?nan)\s*dBm"
)

# Celda vecina, capa PHY (búsqueda intrafrecuencia):
#   [PHY] [I] [ 3315] INTRA-LTE-3350: Found neighbour cell: PCI=002, RSRP= 54.8 dBm, RSRQ= -8.7, ...
RE_VEC = re.compile(
    TS + r".*INTRA-LTE-(\d+):\s*Found neighbour cell:\s*"
         r"PCI=(\d+),\s*RSRP=\s*([-+0-9.]+)\s*dBm"
         r"(?:,\s*RSRQ=\s*([-+0-9.]+))?"
)

# Eventos del UE, para contrastar con el eNodeB:
#   Received HO command to target PCell=2, NCC=0
RE_UE_HO_CMD = re.compile(TS + r".*Received HO command to target PCell=(\d+)")
RE_UE_HO_OK = re.compile(TS + r".*HO successful")
RE_UE_RLF = re.compile(TS + r".*(Radio link failure|RLF|radio link failure)")


def leer_log_ue(ruta):
    """Devuelve (medidas, eventos) del log del UE.

    medidas: lista de dict con t, tipo ('servidora'|'vecina'), pci, rsrp, rsrq
    eventos: lista de dict con t, evento, pci
    """
    medidas, eventos = [], []
    with open(ruta, "r", errors="replace") as f:
        for linea in f:
            m = RE_SERV.search(linea)
            if m:
                rsrp = num(m.group(4))
                if rsrp is not None:
                    medidas.append({
                        "t": ts(m.group(1)), "tipo": "servidora",
                        "pci": int(m.group(3)), "rsrp": rsrp, "rsrq": None,
                    })
                continue

            m = RE_VEC.search(linea)
            if m:
                rsrp = num(m.group(4))
                if rsrp is not None:
                    medidas.append({
                        "t": ts(m.group(1)), "tipo": "vecina",
                        "pci": int(m.group(3)), "rsrp": rsrp,
                        "rsrq": num(m.group(5)) if m.group(5) else None,
                    })
                continue

            m = RE_UE_HO_CMD.search(linea)
            if m:
                eventos.append({"t": ts(m.group(1)), "evento": "ho_cmd",
                                "pci": int(m.group(2))})
                continue

            m = RE_UE_HO_OK.search(linea)
            if m:
                eventos.append({"t": ts(m.group(1)), "evento": "ho_ok", "pci": None})
                continue

            m = RE_UE_RLF.search(linea)
            if m:
                eventos.append({"t": ts(m.group(1)), "evento": "rlf", "pci": None})

    medidas.sort(key=lambda x: x["t"])
    eventos.sort(key=lambda x: x["t"])
    return medidas, eventos


# ---------------------------------------------------------------------------
# Log del eNodeB: eventos de movilidad
# ---------------------------------------------------------------------------
# Informe de medición recibido:
#   [RRC] [I] Rx SRB1 PDU, rnti=0x46 - measurementReport (8 B)
RE_INFORME = re.compile(TS + r".*rnti=(0x[0-9a-fA-F]+)\s*-\s*measurementReport")

# Valor de RSRP dentro del bloque del informe:  "rsrpResult": 97,
RE_RSRP_RESULT = re.compile(r'"rsrpResult"\s*:\s*(\d+)')

# Disparo del evento A3:
#   FSM "rrc_mobility" - transition detected - idle_st -> intraenb_ho_st (cause: ho_meas_report_ev)
RE_DISPARO = re.compile(
    TS + r'.*FSM "rrc_mobility".*transition detected.*->\s*(\w+_ho_st)'
         r'\s*\(cause:\s*([\w]+)\)'
)

# Inicio del handover:
#   Starting intraeNB Handover of rnti=0x46 to 0x19b02.
RE_INICIO = re.compile(
    TS + r".*Starting\s+(intraeNB|S1)\s+Handover of rnti=(0x[0-9a-fA-F]+)"
         r"\s+to\s+(0x[0-9a-fA-F]+)"
)

# Handover completado:
#   User rnti=0x46 successfully handovered to cell_id=0x2
RE_EXITO = re.compile(
    TS + r".*User rnti=(0x[0-9a-fA-F]+) successfully handovered to cell_id=(0x[0-9a-fA-F]+)"
)

# Vuelta al estado de reposo:
#   FSM "rrc_mobility" - transition detected - intraenb_ho_st -> idle_st (cause: ...)
RE_FIN = re.compile(
    TS + r'.*FSM "rrc_mobility".*transition detected.*->\s*idle_st\s*\(cause:\s*([\w]+)\)'
)

# Caída del enlace o liberación del usuario:
RE_CAIDA = re.compile(TS + r".*(Disconnecting rnti|Radio link failure|rlf)")


def leer_log_enb(ruta):
    """Devuelve la lista de eventos de movilidad del eNodeB, en orden."""
    eventos = []
    ultimo_informe = None  # para asociar los rsrpResult al informe en curso

    with open(ruta, "r", errors="replace") as f:
        for linea in f:
            m = RE_INFORME.search(linea)
            if m:
                ultimo_informe = {
                    "t": ts(m.group(1)), "tipo": "informe",
                    "rnti": m.group(2), "rsrp_idx": [],
                }
                eventos.append(ultimo_informe)
                continue

            # Las líneas del bloque JSON no llevan marca de tiempo.
            if ultimo_informe is not None and "rsrpResult" in linea:
                m = RE_RSRP_RESULT.search(linea)
                if m:
                    ultimo_informe["rsrp_idx"].append(int(m.group(1)))
                continue

            m = RE_DISPARO.search(linea)
            if m:
                eventos.append({"t": ts(m.group(1)), "tipo": "disparo",
                                "estado": m.group(2), "causa": m.group(3)})
                ultimo_informe = None
                continue

            m = RE_INICIO.search(linea)
            if m:
                eventos.append({"t": ts(m.group(1)), "tipo": "inicio",
                                "clase": m.group(2), "rnti": m.group(3),
                                "destino": m.group(4)})
                ultimo_informe = None
                continue

            m = RE_EXITO.search(linea)
            if m:
                eventos.append({"t": ts(m.group(1)), "tipo": "exito",
                                "rnti": m.group(2), "celda": m.group(3)})
                ultimo_informe = None
                continue

            m = RE_FIN.search(linea)
            if m:
                eventos.append({"t": ts(m.group(1)), "tipo": "fin",
                                "causa": m.group(2)})
                ultimo_informe = None
                continue

            m = RE_CAIDA.search(linea)
            if m:
                eventos.append({"t": ts(m.group(1)), "tipo": "caida"})

    eventos.sort(key=lambda x: x["t"])
    return eventos


# ---------------------------------------------------------------------------
# Cruce de ambos logs
# ---------------------------------------------------------------------------
def ultima_medida(medidas, instante, tipo, ventana_s=5.0):
    """RSRP más reciente de ese tipo anterior al instante dado."""
    limite = instante - timedelta(seconds=ventana_s)
    candidata = None
    for med in medidas:
        if med["t"] > instante:
            break
        if med["tipo"] == tipo and med["t"] >= limite:
            candidata = med
    return candidata


def construir_handovers(ev_enb, medidas, ev_ue, timeout_s=3.0, pingpong_s=1.0):
    """Arma una fila por intento de handover cruzando ambos logs."""
    handovers = []
    pendiente = None

    for i, ev in enumerate(ev_enb):
        if ev["tipo"] == "disparo" and ev["estado"].endswith("ho_st"):
            # Informe de medición inmediatamente anterior (si lo hay)
            idx_report = None
            for ant in reversed(ev_enb[:i]):
                if ant["tipo"] == "informe":
                    idx_report = ant
                    break
                if ant["tipo"] in ("inicio", "exito"):
                    break

            pendiente = {
                "t_disparo": ev["t"],
                "causa": ev["causa"],
                "clase": None,
                "rnti": None,
                "destino": None,
                "t_inicio": None,
                "t_exito": None,
                "celda_destino": None,
                "rsrp_idx": idx_report["rsrp_idx"] if idx_report else [],
            }
            handovers.append(pendiente)
            continue

        if pendiente is None:
            continue

        if ev["tipo"] == "inicio" and pendiente["t_inicio"] is None:
            pendiente["t_inicio"] = ev["t"]
            pendiente["clase"] = ev["clase"]
            pendiente["rnti"] = ev["rnti"]
            pendiente["destino"] = ev["destino"]
        elif ev["tipo"] == "exito" and pendiente["t_exito"] is None:
            pendiente["t_exito"] = ev["t"]
            pendiente["celda_destino"] = ev["celda"]
            pendiente = None

    # Enriquecer con las medidas del UE y calcular los indicadores
    filas = []
    t_anterior = None
    destino_anterior = None

    for n, ho in enumerate(handovers, start=1):
        t0 = ho["t_disparo"]
        serv = ultima_medida(medidas, t0, "servidora")
        vec = ultima_medida(medidas, t0, "vecina")

        rsrp_s = serv["rsrp"] if serv else None
        rsrp_v = vec["rsrp"] if vec else None
        margen = round(rsrp_v - rsrp_s, 2) if (rsrp_s is not None and rsrp_v is not None) else None

        exito = ho["t_exito"] is not None
        duracion = None
        if exito and ho["t_inicio"]:
            duracion = round((ho["t_exito"] - ho["t_inicio"]).total_seconds() * 1000, 1)

        # Ping-pong: vuelve a la celda anterior en menos de pingpong_s
        pingpong = False
        separacion = None
        if t_anterior is not None:
            separacion = round((t0 - t_anterior).total_seconds(), 3)
            if separacion <= pingpong_s and destino_anterior is not None \
                    and ho["destino"] is not None and ho["destino"] != destino_anterior:
                pingpong = True

        # Clasificación del resultado
        if exito and pingpong:
            resultado = "ping_pong"
        elif exito:
            resultado = "exito"
        elif ho["t_inicio"] is not None:
            resultado = "fallo"          # arrancó pero nunca completó
        else:
            resultado = "sin_inicio"     # se disparó el A3 y no hubo orden de HO

        # Índices de RSRP reportados por el UE (0–97; dBm = índice − 141)
        idx = ho["rsrp_idx"]
        idx_serv = idx[0] if len(idx) > 0 else None
        idx_vec = idx[1] if len(idx) > 1 else None

        filas.append({
            "ho_id": n,
            "t_disparo": t0.isoformat(timespec="microseconds"),
            "t_inicio": ho["t_inicio"].isoformat(timespec="microseconds") if ho["t_inicio"] else "",
            "t_exito": ho["t_exito"].isoformat(timespec="microseconds") if ho["t_exito"] else "",
            "clase": ho["clase"] or "",
            "rnti": ho["rnti"] or "",
            "celda_destino": ho["celda_destino"] or ho["destino"] or "",
            "pci_servidora": serv["pci"] if serv else "",
            "pci_vecina": vec["pci"] if vec else "",
            "rsrp_servidora_dbm": rsrp_s if rsrp_s is not None else "",
            "rsrp_vecina_dbm": rsrp_v if rsrp_v is not None else "",
            "margen_db": margen if margen is not None else "",
            "rsrq_vecina_db": vec["rsrq"] if (vec and vec["rsrq"] is not None) else "",
            "rsrp_idx_servidora": idx_serv if idx_serv is not None else "",
            "rsrp_idx_vecina": idx_vec if idx_vec is not None else "",
            "duracion_ho_ms": duracion if duracion is not None else "",
            "segundos_desde_ho_previo": separacion if separacion is not None else "",
            "ping_pong": int(pingpong),
            "resultado": resultado,
        })

        t_anterior = t0
        destino_anterior = ho["destino"]

    return filas


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(
        description="Extrae el dataset de handover de los logs de srsRAN 4G.")
    ap.add_argument("enb_log", help="log del eNodeB (p. ej. ~/logs/enb.log)")
    ap.add_argument("ue_log", help="log del UE (p. ej. ~/logs/ue.log)")
    ap.add_argument("-o", "--salida", default="dataset_ho.csv",
                    help="CSV de salida (por defecto: dataset_ho.csv)")
    ap.add_argument("--a3-offset", type=float, default=None,
                    help="a3_offset del rr.conf, en unidades de 0,5 dB")
    ap.add_argument("--hysteresis", type=float, default=None,
                    help="hysteresis del rr.conf, en unidades de 0,5 dB")
    ap.add_argument("--ttt", type=int, default=None,
                    help="time_to_trigger en ms")
    ap.add_argument("--escenario", default="",
                    help="etiqueta libre del escenario (velocidad, perfil de canal…)")
    ap.add_argument("--offset-rsrp", type=float, default=0.0,
                    help="desplazamiento en dB para llevar el RSRP de ZMQ a valores "
                         "realistas (p. ej. -140)")
    args = ap.parse_args()

    ruta_enb = Path(args.enb_log).expanduser()
    ruta_ue = Path(args.ue_log).expanduser()
    for ruta in (ruta_enb, ruta_ue):
        if not ruta.exists():
            sys.exit(f"ERROR: no existe {ruta}")

    medidas, ev_ue = leer_log_ue(ruta_ue)
    ev_enb = leer_log_enb(ruta_enb)

    # Desplazamiento opcional del RSRP (ZMQ no aplica pérdida de propagación)
    if args.offset_rsrp:
        for med in medidas:
            med["rsrp"] += args.offset_rsrp

    filas = construir_handovers(ev_enb, medidas, ev_ue)

    # Columnas de configuración: iguales para todas las filas de esta corrida
    extras = {
        "a3_offset_unidades": args.a3_offset if args.a3_offset is not None else "",
        "a3_offset_db": args.a3_offset / 2 if args.a3_offset is not None else "",
        "hysteresis_unidades": args.hysteresis if args.hysteresis is not None else "",
        "hysteresis_db": args.hysteresis / 2 if args.hysteresis is not None else "",
        "ttt_ms": args.ttt if args.ttt is not None else "",
        "escenario": args.escenario,
    }
    for fila in filas:
        fila.update(extras)

    salida = Path(args.salida).expanduser()
    if filas:
        with open(salida, "w", newline="") as f:
            escritor = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
            escritor.writeheader()
            escritor.writerows(filas)

    # Serie temporal de RSRP, para graficar
    salida_rsrp = salida.with_name(salida.stem + "_rsrp.csv")
    with open(salida_rsrp, "w", newline="") as f:
        escritor = csv.writer(f)
        escritor.writerow(["t", "tipo", "pci", "rsrp_dbm", "rsrq_db"])
        for med in medidas:
            escritor.writerow([
                med["t"].isoformat(timespec="microseconds"), med["tipo"],
                med["pci"], round(med["rsrp"], 2),
                med["rsrq"] if med["rsrq"] is not None else "",
            ])

    # ---- Resumen por consola ----
    n_serv = sum(1 for m in medidas if m["tipo"] == "servidora")
    n_vec = sum(1 for m in medidas if m["tipo"] == "vecina")
    print(f"Medidas del UE      : {n_serv} de celda servidora, {n_vec} de vecina")
    print(f"Eventos del eNodeB  : {len(ev_enb)}")
    print(f"Handovers detectados: {len(filas)}")

    if filas:
        from collections import Counter
        conteo = Counter(f["resultado"] for f in filas)
        for resultado, n in conteo.most_common():
            print(f"  {resultado:12s}: {n}")
        duraciones = [f["duracion_ho_ms"] for f in filas if f["duracion_ho_ms"] != ""]
        if duraciones:
            print(f"Duración media del HO: {sum(duraciones)/len(duraciones):.1f} ms "
                  f"(mín {min(duraciones)}, máx {max(duraciones)})")
        margenes = [f["margen_db"] for f in filas if f["margen_db"] != ""]
        if margenes:
            print(f"Margen en el disparo : {sum(margenes)/len(margenes):+.2f} dB "
                  f"(mín {min(margenes):+.2f}, máx {max(margenes):+.2f})")

    print(f"\nEscrito: {salida}")
    print(f"Escrito: {salida_rsrp}")


if __name__ == "__main__":
    main()
