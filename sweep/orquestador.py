#!/usr/bin/env python3
"""
Orquestador del barrido de handover — Grupo 11.

Por cada escenario: reescribe rr.conf, levanta srsEPC, srsENB, el broker de
GNU Radio y srsUE en el orden correcto, ejecuta una rampa de ganancias por
XML-RPC que emula el desplazamiento del usuario, registra cada ganancia con
su marca de tiempo, para todo y extrae el dataset con parse_ho.py.

Se ejecuta como root para no pedir contraseña a mitad del barrido:

    sudo python3 orquestador.py --salida ~/barrido

Opciones útiles:
    --solo 1          corre un único escenario (para probar el montaje)
    --desde 37        retoma el barrido en el escenario 37
    --listar          imprime los escenarios y sale, sin tocar nada
    --modo s1         handover S1: Open5GS (servicio) + dos srsENB de una celda
    --perfil P        movimiento del usuario: rampa | escalones | oscilante | traza
    --velocidad V     lento | medio | rapido (con --cfgs)
    --traza CSV       perfil traza: margen de un drive test convertido a t_s,g0,g1
    --cfgs a:h:t,...  configuraciones a correr, en unidades de rr.conf
                      (a3_offset y hysteresis en pasos de 0,5 dB, TTT en ms)

Rejilla por defecto: a3_offset {1,2,3,4} dB × histéresis {0,2} dB ×
TTT {128,256,480,1024} ms × velocidad {lento,medio,rapido} = 96 escenarios.

Ejemplo (un escenario S1 con escalones):

    sudo python3 orquestador.py --modo s1 --perfil escalones --solo 2 --salida ~/prueba

Salidas, en --salida:
    NNN_<escenario>/      logs de la corrida (enb*.log, ue.log, broker.out,
                          ganancias.csv) y dataset.csv del escenario
    bitacora.csv          una fila por escenario (estado, nº de HO, tiempos)
    dataset_completo.csv  todos los handovers del barrido
Al final hace chown de la carpeta al usuario que lanzó sudo. Las rutas de
plantillas y broker se toman del repo (ver el bloque de configuración).

Modo S1 (31/10): no lanza srsepc; usa el MME de Open5GS (127.0.0.2), que
corre como servicio. Lanza dos srsENB (0x19B y 0x19C), cada uno con una celda
y la del otro como vecina, y el broker de siempre (mismos puertos). Como la
confirmación del traspaso aparece en el log del eNB destino con otro RNTI,
los handovers se extraen cruzando enb1.log y enb2.log (extraer_s1), no con
parse_ho.py.
"""

import argparse
import csv
import itertools
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import xmlrpc.client
from datetime import datetime, timezone
from pathlib import Path

# ===========================================================================
# Configuración — ajustar sólo este bloque
# ===========================================================================

# Rutas: por defecto todo se toma del propio repositorio (sweep/ y banco/), y
# los logs quedan a nombre del usuario que lanzó sudo. Cada ruta se puede
# sobrescribir con una variable de entorno (`sudo VAR=valor python3 …`).
#   G11_USUARIO       dueño de los resultados (por defecto $SUDO_USER, luego $USER)
#   G11_HOME          HOME de ese usuario (de ahí sale ~/.config/srsran)
#   G11_RR_PLANTILLA  plantilla de rr.conf del modo intra
#   G11_BROKER        flowgraph del broker compilado con grcc
USUARIO = (os.environ.get("G11_USUARIO") or os.environ.get("SUDO_USER")
           or os.environ.get("USER") or "root")
HOME = Path(os.environ.get("G11_HOME") or os.path.expanduser(f"~{USUARIO}"))
SWEEP_DIR = Path(__file__).resolve().parent
REPO = SWEEP_DIR.parent

RR_PLANTILLA = Path(os.environ.get("G11_RR_PLANTILLA")
                    or REPO / "banco" / "srsran" / "rr_template.conf")
RR_DESTINO = HOME / ".config" / "srsran" / "rr.conf"   # donde srsENB lee su rr.conf
BROKER_PY = Path(os.environ.get("G11_BROKER")
                 or REPO / "banco" / "gnuradio" / "intra_enb.py")   # compilado con grcc
PARSER = SWEEP_DIR / "parse_ho.py"

XMLRPC_URL = "http://localhost:8080"
NETNS = "ue1"
IP_SGI = "172.16.0.1"

# 25 PRB (5 MHz) con muestreo de 5,76 MHz: cuatro veces menos cómputo que
# 50 PRB a 23,04 MHz, que es lo que ahogaba el enlace de subida. Coincide
# además con la configuración documentada del banco de una celda.
N_PRB = 25
BASE_SRATE = "5.76e6"

ENB_ARGS = (
    "id=enb,"
    "tx_port0=tcp://*:2101,tx_port1=tcp://*:2201,"
    "rx_port0=tcp://localhost:2100,rx_port1=tcp://localhost:2200,"
    f"base_srate={BASE_SRATE}"
)
UE_ARGS = (
    "tx_port=tcp://*:2001,rx_port=tcp://localhost:2000,"
    f"id=ue,base_srate={BASE_SRATE}"
)

# Modo S1 -------------------------------------------------------------------
# Dos eNB de una celda contra el MME de Open5GS. Los puertos ZMQ son los mismos
# que los de las dos celdas del modo intra, así que el broker no cambia.
MODO = "intra"                     # lo fija la línea de comandos
MME_ADDR = "127.0.0.2"             # S1AP de Open5GS (mme.yaml)
IP_UPF = "10.45.0.1"               # ogstun de Open5GS: destino del ping en S1
RR_DIR = HOME / ".config" / "srsran"
ENBS_S1 = [
    # nombre, enb_id, dirección S1/GTP, PCI, root_seq, ECI de la vecina, PCI vecina, puertos tx/rx
    {"nombre": "enb1", "enb_id": "0x19B", "bind": "127.0.1.1", "pci": 1, "rsi": 204,
     "vecina_eci": "0x19C01", "vecina_pci": 2, "tx": 2101, "rx": 2100},
    {"nombre": "enb2", "enb_id": "0x19C", "bind": "127.0.1.2", "pci": 2, "rsi": 268,
     "vecina_eci": "0x19B01", "vecina_pci": 1, "tx": 2201, "rx": 2200},
]

# Espacio de búsqueda -------------------------------------------------------
# a3_offset e hysteresis en pasos de 0,5 dB (TS 36.331).
A3_OFFSET = [2, 4, 6, 8]           # 1, 2, 3 y 4 dB
HYSTERESIS = [0, 4]                # 0 y 2 dB
TTT_MS = [128, 256, 480, 1024]
# Nombre del perfil -> segundos que tarda la rampa completa de 1,0 a 0,0.
VELOCIDADES = {"lento": 30.0, "medio": 12.0, "rapido": 5.0}

# Perfil de movimiento. Las dos celdas siguen siempre audibles para que el UE
# no pierda de vista a la vecina: mide la servidora once veces más a menudo que
# la vecina, así que si una se apaga del todo tarda muchísimo en redescubrirla.
G_CERCA = 1.00                     # ganancia de la celda dominante
G_LEJOS = 0.50                     # ganancia de la otra (−6 dB)
G_DESTINO = 0.35                   # a dónde cae la servidora en el extremo
CALENTAMIENTO = 20.0               # s con ambas encendidas antes de la rampa
CICLOS = 2                         # idas y vueltas por escenario

PASO_GANANCIA = 0.02               # resolución de la rampa

# Perfil oscilante: el usuario se queda en el borde entre las dos celdas y la
# señal baila alrededor del umbral. Es el que provoca el ping-pong, que la
# rampa monótona no puede producir.
G_OSC_A = (0.85, 0.60)             # margen −3,0 dB  (gana la servidora)
G_OSC_B = (0.50, 1.00)             # margen +6,0 dB  (gana la vecina)
PASO_OSC = 0.05                    # resolución más gruesa: la oscilación es rápida
OSCILACION_S = 60.0                # duración total del baile
# Medio periodo de la oscilación, según el perfil de velocidad.
# Calibrado con la prueba p_osc del 25/10: el UE mide la celda vecina, como
# mucho, una vez por segundo y a veces cada 15 s bajo carga. Un vaivén más
# rápido que eso no lo ve. Con 2-8 s por semiperiodo puede seguirlo.
SEMIPERIODO = {"lento": 8.0, "medio": 4.0, "rapido": 2.0}

# Perfil en escalones: el usuario salta entre los dos extremos del perfil
# oscilante y se queda quieto en cada uno. La prueba p_osc2 mostró que el
# terminal solo traspasa cuando la señal se estabiliza; aquí se le da ese
# tiempo en cada meseta. Ida con +6 dB, vuelta con +3 dB: solo regresan las
# configuraciones con umbral efectivo por debajo de 3 dB.
MESETA = {"lento": 15.0, "medio": 10.0, "rapido": 5.0}   # s quieto en cada extremo
ESCALONES_S = 80.0                 # duración total del vaivén en escalones

PERFIL = "rampa"                   # lo fija la línea de comandos

# Perfil traza (fase 4 nativa, 21/11/2026): reproduce ganancias (t, g0, g1) de un CSV, p. ej. el margen de
# una ventana del drive test ya pasado a ganancias. t = 0 es el fin del calentamiento. Con --cfgs se eligen
# las configuraciones (a3:hys:ttt en unidades de rr.conf) en lugar del producto de la rejilla.
TRAZA = None                       # lista de (t, g0, g1)
TRAZA_NOMBRE = ""
TRAZA_CFGS = None                  # lista de (a3, hys, ttt)
VEL_SOLO = None                    # --velocidad: limita las velocidades con --cfgs
ESPERA_ATTACH = 180                # s máximos esperando el attach del UE
ESPERA_ARRANQUE = 60               # s máximos esperando eNB / broker
REPOSO_TRAS_BROKER = 5             # s de respiro antes de lanzar el UE
REPOSO_ENTRE_RAMPAS = 10.0         # s en el extremo antes de volver
MARGEN_FINAL = 10.0                # s de cola para que cierre el último HO

# --ganancias-vivo (demo en vivo, 18/11): además de ganancias.csv al final,
# escribe ganancias_vivo.csv línea a línea (con flush) y marca las fases.
# Sin la opción, el comportamiento es idéntico al de siempre.
GANANCIAS_VIVO = False
_vivo = None                       # archivo abierto durante la corrida

# ===========================================================================


def ahora():
    """UTC sin zona, en el mismo formato que las marcas de srsRAN."""
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="microseconds")


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


# --------------------------------------------------------------------------
# Manejo de procesos
# --------------------------------------------------------------------------

def lanzar(cmd, salida):
    """Arranca un proceso en su propio grupo, con la salida a un archivo."""
    f = open(salida, "wb")
    p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT,
                         start_new_session=True)
    p._archivo = f
    return p


def parar(p, nombre=""):
    """Manda SIGINT al grupo entero y, si no cede, SIGKILL."""
    if p is None or p.poll() is not None:
        return
    try:
        pgid = os.getpgid(p.pid)
    except ProcessLookupError:
        return
    for sig, espera in ((signal.SIGINT, 6), (signal.SIGTERM, 3), (signal.SIGKILL, 2)):
        try:
            os.killpg(pgid, sig)
        except ProcessLookupError:
            break
        t0 = time.time()
        while time.time() - t0 < espera:
            if p.poll() is not None:
                break
            time.sleep(0.2)
        if p.poll() is not None:
            break
    try:
        p._archivo.close()
    except Exception:
        pass
    if nombre:
        log(f"   · {nombre} detenido")


def limpiar_residuos():
    """Mata cualquier resto de una corrida anterior."""
    for patron in ("srsue", "srsenb", "srsepc", "intra_enb.py"):
        subprocess.run(["pkill", "-9", "-f", patron],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)


def esperar_en_log(rutas, aguja, limite, proceso=None):
    """Espera a que una cadena aparezca en alguno de los archivos indicados."""
    if isinstance(rutas, (str, Path)):
        rutas = [rutas]
    t0 = time.time()
    while time.time() - t0 < limite:
        if proceso is not None and proceso.poll() is not None:
            return False
        for ruta in rutas:
            try:
                if aguja in Path(ruta).read_text(errors="ignore"):
                    return True
            except FileNotFoundError:
                pass
        time.sleep(0.5)
    return False


# --------------------------------------------------------------------------
# Escenarios
# --------------------------------------------------------------------------

def construir_escenarios():
    if PERFIL == "traza":
        cfgs = TRAZA_CFGS or list(itertools.product(A3_OFFSET, HYSTERESIS, TTT_MS))
        return [
            {"id": i, "a3_offset": a3, "hysteresis": hys, "ttt": ttt,
             "velocidad": "traza", "rampa_s": 0.0, "perfil": PERFIL,
             "nombre": f"a3-{a3}_hys-{hys}_ttt-{ttt}_tra-{TRAZA_NOMBRE}"}
            for i, (a3, hys, ttt) in enumerate(cfgs, 1)
        ]
    combos = itertools.product(A3_OFFSET, HYSTERESIS, TTT_MS, VELOCIDADES)
    if TRAZA_CFGS:                 # --cfgs también en rampa/escalones/oscilante (fase 4 B, 21/11/2026)
        combos = [(a3, hys, ttt, vel) for a3, hys, ttt in TRAZA_CFGS for vel in (VEL_SOLO or VELOCIDADES)]
    return [
        {"id": i, "a3_offset": a3, "hysteresis": hys, "ttt": ttt,
         "velocidad": vel, "rampa_s": VELOCIDADES[vel],
         "perfil": PERFIL,
         "nombre": (f"a3-{a3}_hys-{hys}_ttt-{ttt}_{vel}"
                    + ("" if PERFIL == "rampa" else f"_{PERFIL[:3]}")
                    + ("_s1" if MODO == "s1" else ""))}
        for i, (a3, hys, ttt, vel) in enumerate(combos, 1)
    ]


def escribir_rr(esc):
    txt = RR_PLANTILLA.read_text()
    for marca, valor in (("__A3_OFFSET__", esc["a3_offset"]),
                         ("__HYSTERESIS__", esc["hysteresis"]),
                         ("__TTT__", esc["ttt"])):
        txt = txt.replace(marca, str(valor))
    if "__" in txt:
        raise RuntimeError("quedaron marcadores sin sustituir en rr.conf")
    RR_DESTINO.parent.mkdir(parents=True, exist_ok=True)
    RR_DESTINO.write_text(txt)


def escribir_rr_s1(esc):
    """Un rr.conf por eNB: el de la plantilla con cell_list reducido a una
    celda, que declara como vecina la celda del otro eNB (eso hace que el
    traspaso sea por S1). Devuelve {nombre_enb: ruta}."""
    txt = RR_PLANTILLA.read_text()
    i = txt.index("cell_list")
    j = txt.index("(", i)
    d = 0
    for k in range(j, len(txt)):
        if txt[k] == "(":
            d += 1
        elif txt[k] == ")":
            d -= 1
            if d == 0:
                break
    fin = txt.index(";", k) + 1
    rutas = {}
    for e in ENBS_S1:
        celda = f"""cell_list =
(
  {{
    rf_port = 0; cell_id = 0x01; tac = 0x0007; pci = {e['pci']}; root_seq_idx = {e['rsi']};
    dl_earfcn = 3350; ho_active = true;
    scell_list = ();
    meas_cell_list = ( {{ eci = {e['vecina_eci']}; dl_earfcn = 3350; pci = {e['vecina_pci']}; }} );
    meas_report_desc = ( {{ eventA = 3; a3_offset = {esc['a3_offset']}; hysteresis = {esc['hysteresis']};
      time_to_trigger = {esc['ttt']}; trigger_quant = "RSRP"; max_report_cells = 1;
      report_interv = 120; report_amount = 1; }} );
    meas_quant_desc = {{ rsrq_config = 4; rsrp_config = 4; }};
  }}
);"""
        ruta = RR_DIR / f"rr_{e['nombre']}.conf"
        ruta.write_text(txt[:i] + celda + txt[fin:])
        rutas[e["nombre"]] = ruta
    return rutas


def open5gs_activo():
    r = subprocess.run(["systemctl", "is-active", "--quiet", "open5gs-mmed"])
    return r.returncode == 0


# --------------------------------------------------------------------------
# Rampa de ganancias
# --------------------------------------------------------------------------

def aplicar(srv, g0, g1, registro):
    srv.set_cell_gain0(float(g0))
    srv.set_cell_gain1(float(g1))
    registro.append((ahora(), round(g0, 4), round(g1, 4)))
    if _vivo is not None:
        t, a, b = registro[-1]
        _vivo.write(f"{t},ganancia,{a},{b}\n")
        _vivo.flush()


def marcar(evento):
    """Marca de fase en ganancias_vivo.csv (solo con --ganancias-vivo)."""
    if _vivo is not None:
        _vivo.write(f"{ahora()},{evento},,\n")
        _vivo.flush()


def rampa(srv, g0_ini, g1_ini, g0_fin, g1_fin, duracion, registro, paso=None):
    """Interpola linealmente entre dos pares de ganancias."""
    pasos = max(1, int(round(abs(g0_fin - g0_ini) / (paso or PASO_GANANCIA))))
    intervalo = duracion / pasos
    for k in range(1, pasos + 1):
        f = k / pasos
        aplicar(srv, g0_ini + (g0_fin - g0_ini) * f,
                g1_ini + (g1_fin - g1_ini) * f, registro)
        time.sleep(intervalo)


# --------------------------------------------------------------------------
# Una corrida completa
# --------------------------------------------------------------------------

def correr(esc, dir_salida):
    carpeta = dir_salida / f"{esc['id']:03d}_{esc['nombre']}"
    carpeta.mkdir(parents=True, exist_ok=True)
    enb_log = carpeta / "enb.log"
    ue_log = carpeta / "ue.log"

    procesos = {}
    registro = []
    limpiar_residuos()

    global _vivo
    if GANANCIAS_VIVO:
        _vivo = open(carpeta / "ganancias_vivo.csv", "w")
        _vivo.write("t,evento,cell_gain0,cell_gain1\n")
        _vivo.flush()

    try:
        if MODO == "s1":
            # 1+2 · Núcleo Open5GS (servicio) y dos eNodeB de una celda
            if not open5gs_activo():
                return "open5gs_inactivo"
            rutas = escribir_rr_s1(esc)
            for e in ENBS_S1:
                n = e["nombre"]
                procesos[n] = lanzar([
                    "srsenb",
                    f"--enb_files.rr_config={rutas[n]}",
                    f"--enb.enb_id={e['enb_id']}",
                    f"--enb.n_prb={N_PRB}",
                    f"--enb.mme_addr={MME_ADDR}",
                    f"--enb.gtp_bind_addr={e['bind']}",
                    f"--enb.s1c_bind_addr={e['bind']}",
                    "--rf.device_name=zmq",
                    f"--rf.device_args=id={n},tx_port=tcp://*:{e['tx']},"
                    f"rx_port=tcp://localhost:{e['rx']},base_srate={BASE_SRATE}",
                    f"--log.filename={carpeta / (n + '.log')}",
                    "--log.all_level=warning",
                    "--log.rrc_level=debug",   # FSM, Starting S1 Handover, successfully handovered
                    "--log.s1ap_level=info",   # HO Required / Request / Command / Notify
                ], carpeta / f"{n}.out")
                if not esperar_en_log(carpeta / f"{n}.out", "eNodeB started",
                                      ESPERA_ARRANQUE, procesos[n]):
                    return f"{n}_no_arranca"
                if "Failed to initiate S1" in (carpeta / f"{n}.out").read_text(errors="ignore"):
                    return f"{n}_sin_s1"
            time.sleep(2)                       # S1 Setup de los dos con el MME
        else:
            escribir_rr(esc)
            # 1 · EPC
            procesos["epc"] = lanzar(["srsepc"], carpeta / "epc.out")
            time.sleep(3)
            if procesos["epc"].poll() is not None:
                return "epc_no_arranca"

            # 2 · eNodeB
            procesos["enb"] = lanzar([
                "srsenb",
                f"--enb_files.rr_config={RR_DESTINO}",
                f"--enb.n_prb={N_PRB}",
                "--rf.device_name=zmq",
                f"--rf.device_args={ENB_ARGS}",
                f"--log.filename={enb_log}",
                "--log.all_level=warning",     # el parser solo necesita RRC
                "--log.rrc_level=debug",
            ], carpeta / "enb.out")
            if not esperar_en_log(carpeta / "enb.out", "eNodeB started",
                                  ESPERA_ARRANQUE, procesos["enb"]):
                return "enb_no_arranca"

        # 3 · Broker de GNU Radio (sin ventana, bajo Xvfb)
        procesos["broker"] = lanzar(
            ["xvfb-run", "-a", "python3", str(BROKER_PY)], carpeta / "broker.out")
        srv = None
        t0 = time.time()
        while time.time() - t0 < ESPERA_ARRANQUE:
            try:
                srv = xmlrpc.client.ServerProxy(XMLRPC_URL, allow_none=True)
                srv.set_cell_gain0(G_CERCA)
                srv.set_cell_gain1(G_LEJOS)
                break
            except Exception:
                srv = None
                time.sleep(1.0)
        if srv is None:
            return "broker_sin_xmlrpc"
        registro.append((ahora(), G_CERCA, G_LEJOS))
        time.sleep(REPOSO_TRAS_BROKER)

        # 4 · UE — con un reintento, porque la adquisición del SIB2 a veces
        #     se pierde si el banco va cargado.
        def arrancar_ue(sufijo=""):
            return lanzar([
                "srsue",
                "--rf.device_name=zmq",
                f"--rf.device_args={UE_ARGS}",
                f"--gw.netns={NETNS}",
                f"--log.filename={ue_log}",
                "--log.all_level=warning",
                "--log.rrc_level=debug",   # MEAS y evento A3
                "--log.phy_level=info",    # INTRA-LTE: celdas vecinas
                "--log.nas_level=info",    # attach
            ], carpeta / f"ue{sufijo}.out")

        vigilar = [carpeta / "ue.out", ue_log]
        procesos["ue"] = arrancar_ue()
        if not esperar_en_log(vigilar, "Network attach successful",
                              ESPERA_ATTACH, procesos["ue"]):
            log("   · sin attach, reintentando el UE")
            parar(procesos.pop("ue"), "ue")
            time.sleep(3)
            procesos["ue"] = arrancar_ue("_2")
            vigilar.append(carpeta / "ue_2.out")
            if not esperar_en_log(vigilar, "Network attach successful",
                                  ESPERA_ATTACH, procesos["ue"]):
                return "sin_attach"

        # 5 · Tráfico, para que el UE no entre en reposo
        procesos["ping"] = lanzar(
            ["ip", "netns", "exec", NETNS, "ping", "-i", "1",
             IP_UPF if MODO == "s1" else IP_SGI],
            carpeta / "ping.out")
        time.sleep(2)

        # 6 · Calentamiento: que el UE descubra la vecina con calma
        marcar("calentamiento")
        aplicar(srv, G_CERCA, G_LEJOS, registro)
        time.sleep(CALENTAMIENTO)
        marcar("movimiento")

        # 7 · Ida y vuelta. El margen recorre −6 dB → +9 dB y vuelve, así que
        #     cruza todos los umbrales del barrido en los dos sentidos.
        if PERFIL == "escalones":
            h = MESETA.get(esc["velocidad"], 10.0)
            a0, a1 = G_OSC_A
            b0, b1 = G_OSC_B
            rampa(srv, G_CERCA, G_LEJOS, a0, a1, 2.0, registro)
            time.sleep(h)
            fin = time.time() + ESCALONES_S
            while time.time() < fin:
                rampa(srv, a0, a1, b0, b1, 1.0, registro, paso=PASO_OSC)
                time.sleep(h)
                rampa(srv, b0, b1, a0, a1, 1.0, registro, paso=PASO_OSC)
                time.sleep(h)
            time.sleep(MARGEN_FINAL)
        elif PERFIL == "oscilante":
            # Vaivén rápido alrededor del umbral. El margen va de −3 a +6 dB y
            # vuelve, una y otra vez: si el TTT es corto el UE traspasa en los
            # dos sentidos y aparece el ping-pong; si es largo, no le da tiempo
            # y no traspasa nunca. Esa es justo la disyuntiva que mide la MRO.
            t = SEMIPERIODO.get(esc["velocidad"], 1.0)
            a0, a1 = G_OSC_A
            b0, b1 = G_OSC_B
            rampa(srv, G_CERCA, G_LEJOS, a0, a1, 2.0, registro)
            fin = time.time() + OSCILACION_S
            while time.time() < fin:
                rampa(srv, a0, a1, b0, b1, t, registro, paso=PASO_OSC)
                rampa(srv, b0, b1, a0, a1, t, registro, paso=PASO_OSC)
            time.sleep(MARGEN_FINAL)
        elif PERFIL == "traza":
            rampa(srv, G_CERCA, G_LEJOS, TRAZA[0][1], TRAZA[0][2], 2.0, registro)
            t0 = time.time()
            for t, g0, g1 in TRAZA:
                espera = t0 + t - time.time()
                if espera > 0:
                    time.sleep(espera)
                aplicar(srv, g0, g1, registro)
            time.sleep(MARGEN_FINAL)
        else:
            d = esc["rampa_s"]
            for _ in range(CICLOS):
                rampa(srv, G_CERCA, G_LEJOS, G_DESTINO, G_CERCA, d, registro)
                time.sleep(REPOSO_ENTRE_RAMPAS)
                rampa(srv, G_DESTINO, G_CERCA, G_CERCA, G_LEJOS, d, registro)
                time.sleep(REPOSO_ENTRE_RAMPAS)
            time.sleep(MARGEN_FINAL)
        return "ok"

    finally:
        marcar("cierre")
        for nombre in ("ping", "ue", "broker", "enb", "enb2", "enb1", "epc"):
            parar(procesos.get(nombre), nombre)
        if _vivo is not None:
            marcar("detenido")
            _vivo.close()
            _vivo = None
        with open(carpeta / "ganancias.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["t", "cell_gain0", "cell_gain1"])
            w.writerows(registro)


# --------------------------------------------------------------------------
# Extracción del dataset
# --------------------------------------------------------------------------

def extraer(esc, dir_salida):
    carpeta = dir_salida / f"{esc['id']:03d}_{esc['nombre']}"
    destino = carpeta / "dataset.csv"
    cmd = [
        sys.executable, str(PARSER),
        str(carpeta / "enb.log"), str(carpeta / "ue.log"),
        "-o", str(destino),
        "--a3-offset", str(esc["a3_offset"]),
        "--hysteresis", str(esc["hysteresis"]),
        "--ttt", str(esc["ttt"]),
        "--escenario", esc["nombre"],
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        log(f"   · el parser falló: {r.stderr.strip()[:200]}")
        return []
    if not destino.exists():
        return []

    ganancias = leer_ganancias(carpeta / "ganancias.csv")
    filas = []
    with open(destino, newline="") as f:
        for fila in csv.DictReader(f):
            fila["velocidad"] = esc["velocidad"]
            fila["rampa_s"] = esc["rampa_s"]
            fila.update(margen_por_ganancia(
                fila.get("t_disparo", ""), ganancias,
                fila.get("pci_servidora", ""), fila.get("celda_destino", "")))
            filas.append(fila)
    return filas


# Líneas de srsENB (commit bef8680d5, rrc_mobility.cc y fsm.h):
#   origen:  FSM "rrc_mobility" - transition detected - idle_st -> s1_source_ho_st (cause: ho_meas_report_ev)
#   origen:  Starting S1 Handover of rnti=0x46 to cellid=0x19c01.
#   destino: User rnti=0x47 successfully handovered to cell_id=0x1
# La confirmación está en el log del OTRO eNB y con otro RNTI, por eso se
# empareja por tiempo: el primer éxito en el destino después del inicio.
_TS = r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+)"
RE_S1_DISPARO = re.compile(_TS + r".*transition detected - idle_st -> s1_source_ho_st")
RE_S1_INICIO = re.compile(_TS + r".*Starting S1 Handover of rnti=(0x[0-9a-fA-F]+) to cellid=(0x[0-9a-fA-F]+)")
RE_S1_EXITO = re.compile(_TS + r".*User rnti=(0x[0-9a-fA-F]+) successfully handovered to cell_id=(0x[0-9a-fA-F]+)")
S1_MAX_HO_S = 15.0                 # tiempo máximo inicio → confirmación
PINGPONG_S = 1.0                   # igual que parse_ho.py


def _eventos(ruta, regex):
    out = []
    try:
        for linea in Path(ruta).read_text(errors="ignore").splitlines():
            m = regex.match(linea)
            if m:
                out.append((datetime.fromisoformat(m.group(1)),) + m.groups()[1:])
    except FileNotFoundError:
        pass
    return out


def extraer_s1(esc, dir_salida):
    carpeta = dir_salida / f"{esc['id']:03d}_{esc['nombre']}"
    logs = {e["pci"]: carpeta / f"{e['nombre']}.log" for e in ENBS_S1}
    ganancias = leer_ganancias(carpeta / "ganancias.csv")
    intentos = []
    for pci, ruta in logs.items():
        otro = 2 if pci == 1 else 1
        disparos = [t for (t,) in _eventos(ruta, RE_S1_DISPARO)]
        exitos_dest = _eventos(logs[otro], RE_S1_EXITO)
        usados = set()
        for t_ini, rnti, eci in _eventos(ruta, RE_S1_INICIO):
            t_disp = max((t for t in disparos if t <= t_ini), default=t_ini)
            exito = None
            for k, (t, r, _) in enumerate(exitos_dest):
                if k not in usados and t >= t_ini and (t - t_ini).total_seconds() <= S1_MAX_HO_S:
                    usados.add(k)
                    exito = (t, r)
                    break
            intentos.append({"pci_servidora": pci, "pci_destino": otro, "t_disparo": t_disp,
                             "t_inicio": t_ini, "rnti": rnti, "celda_destino": eci.lower(),
                             "exito": exito})
    intentos.sort(key=lambda x: x["t_inicio"])

    filas, previo = [], None
    for n, h in enumerate(intentos, 1):
        t_ex = h["exito"][0] if h["exito"] else None
        desde = ""
        pp = 0
        if previo is not None and previo["t_exito"] is not None:
            desde = round((h["t_inicio"] - previo["t_exito"]).total_seconds(), 3)
        if t_ex is None:
            resultado = "fallo"
        else:
            resultado = "exito"
            if (previo is not None and previo["t_exito"] is not None
                    and previo["pci_servidora"] == h["pci_destino"]
                    and (t_ex - previo["t_exito"]).total_seconds() < PINGPONG_S):
                resultado, pp = "ping_pong", 1
        # el margen se orienta por la celda que sirve: en S1 la sabemos por el log del eNB origen
        mg = margen_por_ganancia(h["t_disparo"].isoformat(), ganancias, str(h["pci_servidora"]))
        filas.append({
            "ho_id": n, "clase": "S1",
            "t_disparo": h["t_disparo"].isoformat(), "t_inicio": h["t_inicio"].isoformat(),
            "t_exito": t_ex.isoformat() if t_ex else "",
            "rnti_origen": h["rnti"], "rnti_destino": h["exito"][1] if h["exito"] else "",
            "celda_destino": h["celda_destino"],
            "pci_servidora": h["pci_servidora"], "pci_destino": h["pci_destino"],
            "duracion_ho_ms": round((t_ex - h["t_inicio"]).total_seconds() * 1000, 1) if t_ex else "",
            "segundos_desde_ho_previo": desde, "ping_pong": pp, "resultado": resultado,
            "a3_offset_db": esc["a3_offset"] / 2, "hysteresis_db": esc["hysteresis"] / 2,
            "ttt_ms": esc["ttt"], "escenario": esc["nombre"],
            "velocidad": esc["velocidad"], "rampa_s": esc["rampa_s"], **mg,
        })
        previo = {"t_exito": t_ex, "pci_servidora": h["pci_servidora"]}

    with open(carpeta / "dataset.csv", "w", newline="") as f:
        if filas:
            w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
            w.writeheader()
            w.writerows(filas)
    return filas


def ho_en_ue(esc, dir_salida):
    """Control independiente: 'HO successful' en la consola/log del UE."""
    carpeta = dir_salida / f"{esc['id']:03d}_{esc['nombre']}"
    n = 0
    for nombre in ("ue.out", "ue_2.out"):
        try:
            n += (carpeta / nombre).read_text(errors="ignore").count("HO successful")
        except FileNotFoundError:
            pass
    return n


def leer_ganancias(ruta):
    try:
        with open(ruta, newline="") as f:
            return [(r["t"], float(r["cell_gain0"]), float(r["cell_gain1"]))
                    for r in csv.DictReader(f)]
    except FileNotFoundError:
        return []


def margen_por_ganancia(t_disparo, ganancias, pci_servidora="", celda_destino=""):
    """Margen reconstruido desde las ganancias que aplicó el broker.

    Evita el sesgo de medir la vecina 11 veces menos que la servidora: aquí
    sabemos exactamente qué ganancia tenía cada celda en ese instante.

    El margen es siempre destino − servidora, así que hay que orientarlo:
    con la celda 2 sirviendo, el destino es la 1 y la razón se invierte.
    """
    vacio = {"g0_disparo": "", "g1_disparo": "", "margen_ganancia_db": ""}
    if not t_disparo or not ganancias:
        return vacio
    try:
        t = datetime.fromisoformat(t_disparo)
    except ValueError:
        return vacio
    previo = None
    for ts, g0, g1 in ganancias:
        try:
            tg = datetime.fromisoformat(ts)
        except ValueError:
            continue
        if tg.tzinfo and not t.tzinfo:
            tg = tg.replace(tzinfo=None)
        if tg > t:
            break
        previo = (g0, g1)
    if previo is None:
        return vacio
    g0, g1 = previo

    # ¿Quién sirve? Si el log no lo dice, se deduce de la celda destino:
    # destino 0x..02 significa que servía la celda 1, y al revés.
    serv = (pci_servidora or "").strip()
    if not serv:
        destino = (celda_destino or "").lower()
        if destino.endswith("02"):
            serv = "1"
        elif destino.endswith("01"):
            serv = "2"

    if serv == "2":
        num, den = g0, g1          # el destino es la celda 1
    else:
        num, den = g1, g0          # el destino es la celda 2

    if num <= 0 or den <= 0:
        margen = ""
    else:
        margen = round(20 * math.log10(num / den), 2)
    return {"g0_disparo": g0, "g1_disparo": g1, "margen_ganancia_db": margen}


def volcar(filas, ruta):
    if not filas:
        return
    campos = list(filas[0].keys())
    nuevo = not ruta.exists()
    with open(ruta, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        if nuevo:
            w.writeheader()
        w.writerows(filas)


# --------------------------------------------------------------------------

try:  # medir_carga.py en la misma carpeta: muestra la carga al final de cada escenario
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from medir_carga import analizar_ue
except Exception:
    analizar_ue = None


def main():
    ap = argparse.ArgumentParser(description="Barrido de handover — Grupo 11")
    ap.add_argument("--salida", default=str(HOME / "barrido"))
    ap.add_argument("--solo", type=int, help="corre sólo ese escenario")
    ap.add_argument("--desde", type=int, default=1)
    ap.add_argument("--hasta", type=int, default=None,
                    help="se detiene tras completar ese escenario")
    ap.add_argument("--ids", default=None,
                    help="lista de escenarios a correr, p. ej. 1-40,67,69-73")
    ap.add_argument("--como-tanda1", action="store_true",
                    help="rampa con la temporización de la tanda 1: 1 ciclo, reposo y cola de 12 s")
    ap.add_argument("--listar", action="store_true")
    ap.add_argument("--modo", choices=["intra", "s1"], default="intra",
                    help="intra: srsEPC + un eNB de dos celdas (tandas 1 y 2); "
                         "s1: Open5GS + dos eNB de una celda (handover por el MME)")
    ap.add_argument("--perfil", choices=["rampa", "oscilante", "escalones", "traza"], default="rampa",
                    help="movimiento del usuario: rampa de ida y vuelta, "
                         "u oscilación rápida sobre el umbral (ping-pong)")
    ap.add_argument("--ganancias-vivo", action="store_true",
                    help="escribe ganancias_vivo.csv en tiempo real con las fases (demo en vivo)")
    ap.add_argument("--traza", default=None,
                    help="perfil traza: CSV con columnas t_s,g0,g1 (t desde el fin del calentamiento)")
    ap.add_argument("--cfgs", default=None,
                    help="perfil traza: configuraciones a3:hys:ttt en unidades de rr.conf, p. ej. 6:0:480,2:4:128")
    ap.add_argument("--velocidad", choices=list(VELOCIDADES), default=None,
                    help="con --cfgs en rampa/escalones/oscilante: solo esa velocidad")
    args = ap.parse_args()

    global PERFIL, CICLOS, REPOSO_ENTRE_RAMPAS, MARGEN_FINAL, MODO, GANANCIAS_VIVO
    PERFIL = args.perfil
    global TRAZA_CFGS, VEL_SOLO
    if args.cfgs and PERFIL != "traza":
        TRAZA_CFGS = [tuple(int(x) for x in c.split(":")) for c in args.cfgs.split(",")]
        VEL_SOLO = [args.velocidad] if args.velocidad else None
    if PERFIL == "traza":
        global TRAZA, TRAZA_NOMBRE
        if not args.traza:
            sys.exit("--perfil traza necesita --traza CSV")
        with open(args.traza, newline="") as f:
            TRAZA = [(float(r["t_s"]), float(r["g0"]), float(r["g1"])) for r in csv.DictReader(f)]
        TRAZA_NOMBRE = Path(args.traza).stem
        if args.cfgs:
            TRAZA_CFGS = [tuple(int(x) for x in c.split(":")) for c in args.cfgs.split(",")]
    MODO = args.modo
    GANANCIAS_VIVO = args.ganancias_vivo
    if args.como_tanda1:
        CICLOS, REPOSO_ENTRE_RAMPAS, MARGEN_FINAL = 1, 12.0, 12.0
    escenarios = construir_escenarios()

    if args.ids:
        pedidos = set()
        for trozo in args.ids.split(","):
            a, _, b = trozo.strip().partition("-")
            pedidos.update(range(int(a), int(b or a) + 1))
        escenarios = [e for e in escenarios if e["id"] in pedidos]
    elif args.solo:
        escenarios = [e for e in escenarios if e["id"] == args.solo]
    else:
        escenarios = [e for e in escenarios if e["id"] >= args.desde
                      and (args.hasta is None or e["id"] <= args.hasta)]

    if args.listar:
        for e in escenarios:
            print(f"{e['id']:3d}  {e['nombre']}")
        print(f"\n{len(escenarios)} escenarios")
        return

    if os.geteuid() != 0:
        sys.exit("Hay que correrlo como root:  sudo python3 orquestador.py")
    for ruta in (RR_PLANTILLA, BROKER_PY, PARSER):
        if not Path(ruta).exists():
            sys.exit(f"Falta {ruta}")
    if shutil.which("xvfb-run") is None:
        sys.exit("Falta xvfb:  sudo apt install -y xvfb")
    subprocess.run(["ip", "netns", "add", NETNS],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if MODO == "s1" and not open5gs_activo():
        sys.exit("Open5GS no está activo:  sudo systemctl start open5gs-mmed (y el resto)")
    if MODO == "intra" and open5gs_activo():
        log("aviso: Open5GS está corriendo; para comparar con las tandas 1 y 2 "
            "conviene pararlo:  sudo systemctl stop 'open5gs-*' mongod")

    dir_salida = Path(args.salida).expanduser()
    dir_salida.mkdir(parents=True, exist_ok=True)
    dataset = dir_salida / "dataset_completo.csv"
    bitacora = dir_salida / "bitacora.csv"

    log(f"{len(escenarios)} escenarios · salida en {dir_salida}")
    t_inicio = time.time()

    for n, esc in enumerate(escenarios, 1):
        log(f"[{n}/{len(escenarios)}] {esc['nombre']}")
        t0 = time.time()
        try:
            estado = correr(esc, dir_salida)
        except KeyboardInterrupt:
            limpiar_residuos()
            log("interrumpido")
            break
        except Exception as e:
            estado = f"error: {type(e).__name__}: {e}"

        if estado != "ok":
            filas = []
        elif MODO == "s1":
            filas = extraer_s1(esc, dir_salida)
        else:
            filas = extraer(esc, dir_salida)
        volcar(filas, dataset)
        ho_ue = ho_en_ue(esc, dir_salida) if MODO == "s1" else None

        dur = time.time() - t0
        carga = ""
        if analizar_ue is not None:
            try:
                r = analizar_ue(next(dir_salida.glob(f"{esc['id']:03d}_*")) / "ue.log")
                if r and r["periodo_rrc_ms"] != "":
                    p = r["periodo_rrc_ms"]
                    carga = f" · RRC {p} ms" + ("  ⚠ CARGADO" if p > 5 else "")
            except Exception:
                pass
        if MODO == "s1":
            ok_s1 = sum(1 for f in filas if f["resultado"] != "fallo")
            extra = f" · S1 {ok_s1}/{len(filas)} completos · UE {ho_ue} HO"
            if ho_ue != ok_s1:
                extra += "  ⚠ NO CUADRA"
        else:
            extra = ""
        log(f"   · {estado} · {len(filas)} handovers{extra} · {dur:.0f} s{carga}")
        fila_b = {
            "id": esc["id"], "nombre": esc["nombre"], "estado": estado,
            "handovers": len(filas), "duracion_s": round(dur, 1), "t": ahora(),
        }
        if MODO == "s1":
            fila_b["ho_ue"] = ho_ue
        volcar([fila_b], bitacora)

    limpiar_residuos()
    total = time.time() - t_inicio
    log(f"terminado en {total/60:.1f} min · dataset en {dataset}")
    # Los archivos quedan como root porque el script corre con sudo.
    subprocess.run(["chown", "-R", f"{USUARIO}:{USUARIO}", str(dir_salida)])


if __name__ == "__main__":
    main()
