#!/usr/bin/env python3
"""Grupo 11 · Demo en vivo del predictor de handover (MRO).

Servidor local, solo stdlib + el modelo ya entrenado (joblib/scikit-learn):

    python3 servidor.py            # y abrir http://localhost:8000

- POST /api/corrida   {a3_db, hys_db, ttt_ms, carga, modo}  lanza una corrida real del banco
- POST /api/cancelar  detiene la corrida en curso
- GET  /api/stream    Server-Sent Events de la corrida en curso (con lo ya ocurrido)
- GET  /api/historial corridas anteriores (resumen)
- GET  /api/eventos?run=ID  eventos.jsonl de una corrida guardada (para el replay)
- GET  /  y  /replay?run=ID[&vel=2|4]   la página en vivo / reproducción
- GET  /predictor, /arquitectura      predictor interactivo y arquitectura
- POST /api/predecir   {umbral_db, ttt_ms, rrc_ms, vel, escalones} → P(HO) del mismo RF

Corre como el usuario normal. Lo que necesita root lo pide con `sudo -n` y está
cubierto por las reglas de /etc/sudoers.d/99-g11-*: el orquestador, taskset,
cpupower frequency-set -u, g11-ue-carga y los pkill de limpieza.
"""

import json
import math
import os
import queue
import re
import signal
import statistics
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import joblib
import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
SWEEP = Path.home() / "sweep"
ORQ = SWEEP / "orquestador.py"
RUNS = AQUI / "runs"
PUERTO = 8000

sys.path.insert(0, str(SWEEP))
import medir_carga as mc                                    # noqa: E402  misma lógica que analizar_ue()
from orquestador import RE_S1_DISPARO, RE_S1_INICIO, RE_S1_EXITO, CALENTAMIENTO  # noqa: E402  §17.5

MODELO = joblib.load(AQUI / "modelo_rf.joblib")
META = json.loads((AQUI / "modelo_meta.json").read_text())
FEATURES = META["features"]
RRC_MIN, RRC_MAX = META["rango"]["periodo_rrc_ms"]

# Carga del terminal: calibrada en la Fase 1 (cgroup cpu.max sobre srsue, hilos a
# SCHED_OTHER, CPU a 0,8 GHz, srsue fijado a la CPU 5). El modelo usa el RRC MEDIDO.
CPU_UE = 5
CARGAS = {
    "ninguna": None,
    "media": {"freq_mhz": 800, "cuota_us": 2000, "periodo_us": 25000},   # ≈ 24 ms medido (estable)
    "alta":  {"freq_mhz": 800, "cuota_us": 2000, "periodo_us": 50000},   # ≈ 49 ms medido (estable)
}
FREQ_NORMAL_MHZ = 4056
# Cuándo se aplica la carga: "inicio" (desde que aparece el UE, como en la VM) o
# "calentamiento" (tras el attach: el attach cargado tarda ~2 min; el RRC sellado se
# mide igual en el calentamiento y el handover ocurre en el movimiento).
CARGA_DESDE = ("inicio", "calentamiento")
# Ensayo 18/11: media tras el attach = mismos resultados (A3 ~1000 / 1 HO) y ~70 s menos;
# alta tras el attach acierta igual pero la A3 se cumple menos (0–157 veces): se deja "inicio".
CARGA_DESDE_DEFECTO = {"ninguna": "inicio", "media": "calentamiento", "alta": "inicio"}
TTTS = (128, 256, 480, 1024)
A3S = (1.0, 2.0, 3.0, 4.0)
HYSS = (0.0, 2.0)

RE_HO_UE = re.compile(mc.TS + r'.*Proc "Handover" - HO to PCI=(\d+), EARFCN=\d+ successful')
RE_HO_CMD = re.compile(mc.TS + r'.*Proc "Handover" - Received HO command to target PCell=(\d+)')
RE_VECINA = re.compile(mc.TS + r".*Found neighbour cell: PCI=(\d+), RSRP=\s*([-+0-9.]+)")
RE_SERV = re.compile(mc.TS + r".*MEAS:\s+New measurement serving cell:.*pci=(\d+), rsrp=([-+0-9.]+)")
RE_FIN = re.compile(r"· (\S+) · (\d+) handovers(?: · S1 (\d+)/(\d+) completos · UE (\d+) HO)?"
                    r".* · (\d+) s(?: · RRC ([\d.]+) ms)?")


def utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def sh(*cmd, timeout=20):
    """Ejecuta un comando y devuelve (código, salida)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except Exception as e:                                   # noqa: BLE001
        return -1, str(e)


def mediana_gaps(ts):
    """Intervalo entre evaluaciones del RRC: mismo filtro y estadístico que analizar_ue()."""
    gaps = [(b - a).total_seconds() * 1000 for a, b in zip(ts, ts[1:])]
    gaps = [g for g in gaps if 0 < g < 5000]
    return round(statistics.median(gaps), 2) if gaps else None


def predecir(umbral_db, ttt_ms, rrc_ms):
    x = pd.DataFrame([[umbral_db, math.log2(ttt_ms), 1, 1, rrc_ms]], columns=FEATURES)  # vel media, escalones
    return float(MODELO.predict_proba(x)[0, 1])


CPUS_FUERA_UE = sorted(set(range(os.cpu_count() or 1)) - {4, CPU_UE}) or None  # 4-5 = núcleo físico del UE
TTT_CURVA = (128, 256, 480, 1024)
RRC_CURVA = [round(1.0 * (100 / 1.0) ** (i / 47), 3) for i in range(48)]          # 1–100 ms, log


def predecir_libre(d):
    """Predictor interactivo: el mismo RF que sella las corridas, con valores escritos a mano."""
    try:
        u = float(d["umbral_db"]); ttt = float(d["ttt_ms"]); rrc = float(d["rrc_ms"])
        vel = int(d.get("vel", 1)); esc = int(d.get("escalones", 1))
    except (KeyError, TypeError, ValueError):
        return None, "faltan números: umbral_db, ttt_ms, rrc_ms (y vel 0–2, escalones 0/1)"
    if not (0 < u <= 20 and 1 <= ttt <= 10000 and 0.1 <= rrc <= 1000 and vel in (0, 1, 2) and esc in (0, 1)):
        return None, "valores fuera de lo razonable (umbral 0–20 dB, TTT 1–10000 ms, RRC 0,1–1000 ms)"
    if CPUS_FUERA_UE:
        try:
            os.sched_setaffinity(0, CPUS_FUERA_UE)    # este hilo no compite con el UE cargado
        except OSError:
            pass
    filas = [[u, math.log2(ttt), vel, esc, rrc]]
    filas += [[u, math.log2(t), vel, esc, r] for t in TTT_CURVA for r in RRC_CURVA]
    filas += [[u, math.log2(t), vel, esc, rrc] for t in TTT_CURVA]
    p = MODELO.predict_proba(pd.DataFrame(filas, columns=FEATURES))[:, 1]
    n = len(RRC_CURVA)
    rango = META["rango"]
    avisos = []
    if not rango["umbral_db"][0] <= u <= rango["umbral_db"][1]:
        avisos.append(f"umbral {u:g} dB fuera del rango de entrenamiento ({rango['umbral_db'][0]:g}–{rango['umbral_db'][1]:g} dB)"
                      + (f"; en escalones el margen medido máximo es {META['margen_medido_db']} dB: el A3 no dispararía" if u > META["margen_medido_db"] else ""))
    if not 2 ** rango["log2_ttt"][0] <= ttt <= 2 ** rango["log2_ttt"][1]:
        avisos.append(f"TTT {ttt:g} ms fuera del rango de entrenamiento (128–1024 ms)")
    if not rango["periodo_rrc_ms"][0] <= rrc <= rango["periodo_rrc_ms"][1]:
        avisos.append(f"RRC {rrc:g} ms fuera del rango de entrenamiento ({rango['periodo_rrc_ms'][0]}–{rango['periodo_rrc_ms'][1]} ms)")
    return {"p": round(float(p[0]), 4),
            "ttt_ef_s": round(ttt * rrc / 1000, 3), "corte_s": META["corte_ttt_efectivo_s"],
            "por_ttt": {str(t): round(float(x), 4) for t, x in zip(TTT_CURVA, p[1 + 4 * n:])},
            "curva": {"rrc_ms": RRC_CURVA,
                      **{str(t): [round(float(x), 4) for x in p[1 + k * n:1 + (k + 1) * n]]
                         for k, t in enumerate(TTT_CURVA)}},
            "avisos": avisos}, None


def escenarios_s1():
    """Mapa nombre → id de la rejilla, tal como lo lista el orquestador."""
    r = subprocess.run([sys.executable, str(ORQ), "--modo", "s1", "--perfil", "escalones", "--listar"],
                       capture_output=True, text=True, check=True)
    mapa = {}
    for linea in r.stdout.splitlines():
        m = re.match(r"\s*(\d+)\s+(\S+)$", linea)
        if m:
            mapa[m[2]] = int(m[1])
    return mapa


ESCENARIOS = escenarios_s1()


def temperatura():
    for h in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            if (h / "name").read_text().strip() == "k10temp":
                return int((h / "temp1_input").read_text()) / 1000
        except OSError:
            pass
    return None


def ram_disponible_mb():
    for l in open("/proc/meminfo"):
        if l.startswith("MemAvailable"):
            return int(l.split()[1]) // 1024
    return None


# ---------------------------------------------------------------------------
# Lectura incremental de archivos (tail)
# ---------------------------------------------------------------------------

class Cola:
    """Devuelve las líneas completas nuevas de un archivo que crece."""

    def __init__(self, ruta):
        self.ruta, self.pos, self.resto = Path(ruta), 0, b""

    def nuevas(self, maximo=8 << 20):
        try:
            with open(self.ruta, "rb") as f:
                f.seek(self.pos)
                datos = f.read(maximo)
        except FileNotFoundError:
            return []
        self.pos += len(datos)
        datos = self.resto + datos
        lineas = datos.split(b"\n")
        self.resto = lineas.pop()
        return [l.decode(errors="ignore") for l in lineas]

    def existe(self):
        return self.ruta.exists()


# ---------------------------------------------------------------------------
# Difusión de eventos (SSE)
# ---------------------------------------------------------------------------

class Difusor:
    def __init__(self):
        self.lock = threading.Lock()
        self.clientes = []
        self.historia = []          # eventos de la corrida en curso (para quien se conecta tarde)

    def nueva_corrida(self):
        with self.lock:
            self.historia = []

    def emitir(self, ev):
        with self.lock:
            self.historia.append(ev)
            for q in list(self.clientes):
                q.put(ev)

    def suscribir(self):
        q = queue.Queue()
        with self.lock:
            for ev in self.historia:
                q.put(ev)
            self.clientes.append(q)
        return q

    def baja(self, q):
        with self.lock:
            if q in self.clientes:
                self.clientes.remove(q)


DIF = Difusor()


# ---------------------------------------------------------------------------
# Una corrida
# ---------------------------------------------------------------------------

class Corrida:
    def __init__(self, cfg):
        self.cfg = cfg
        self.umbral = cfg["a3_db"] + cfg["hys_db"]
        self.nombre = f"a3-{int(cfg['a3_db'] * 2)}_hys-{int(cfg['hys_db'] * 2)}_ttt-{cfg['ttt_ms']}_medio_esc_s1"
        self.id_esc = ESCENARIOS[self.nombre]
        self.t0 = utc()
        self.run_id = self.t0.strftime("%Y%m%d_%H%M%S")
        self.dir = RUNS / self.run_id
        self.banco = self.dir / "banco"
        self.dir.mkdir(parents=True)
        self.f_ev = open(self.dir / "eventos.jsonl", "w")
        self.proc = None
        self.cancelada = False
        self.terminada = threading.Event()
        self.fase = None
        self.t_cal = self.t_mov = None
        self.t_carga_ok = None
        self.t_cierre = None
        self.calc_mov = []                # evaluaciones del RRC durante el movimiento            # cuándo quedó aplicada la carga (modo "calentamiento")
        self.sellada = None
        self.resumen = None
        self.cont = {}
        self.ram_min = None
        self.temp_max = None
        self.lock = threading.Lock()

    # --- eventos ---
    def emitir(self, tipo, **datos):
        ahora = utc()
        ev = {"tipo": tipo, "run": self.run_id, "t": ahora.isoformat(timespec="milliseconds"),
              "t_rel": round((ahora - self.t0).total_seconds(), 3), **datos}
        with self.lock:
            if self.f_ev.closed:   # corrida ya cerrada: el monitor llegó tarde
                return
            self.f_ev.write(json.dumps(ev, ensure_ascii=False) + "\n")
            self.f_ev.flush()
        DIF.emitir(ev)

    def rel(self, t):
        return round((t - self.t0).total_seconds(), 3)

    def pasar_a(self, fase):
        orden = ["nucleo", "enb", "broker", "attach", "calentamiento", "movimiento", "cierre", "fin"]
        if self.fase is None or orden.index(fase) > orden.index(self.fase):
            self.fase = fase
            self.emitir("fase", fase=fase)

    # --- ciclo de vida ---
    def lanzar(self):
        self.emitir("inicio", cfg=self.cfg, umbral_db=self.umbral, escenario=self.nombre, id=self.id_esc,
                    modelo={"cv_accuracy": META["cv"]["accuracy"], "cv_auc": META["cv"]["auc"],
                            "rrc_rango": [RRC_MIN, RRC_MAX], "filas": META["filas"]},
                    dominio=self.umbral < META["margen_medido_db"],
                    ram_mb=ram_disponible_mb(), temp_c=temperatura())
        self.pasar_a("nucleo")
        cmd = ["sudo", "-n", "/usr/bin/python3", str(ORQ), "--modo", "s1", "--perfil", "escalones",
               "--solo", str(self.id_esc), "--salida", str(self.banco), "--ganancias-vivo"]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        threading.Thread(target=self._leer_orq, daemon=True).start()
        threading.Thread(target=self._monitor, daemon=True).start()
        if CARGAS[self.cfg["carga"]]:
            threading.Thread(target=self._carga, daemon=True).start()

    def cancelar(self):
        self.cancelada = True
        self.emitir("aviso", texto="Corrida cancelada por el presentador")
        for patron in ("srsue", "srsenb", "intra_enb.py"):
            sh("sudo", "-n", "/usr/bin/pkill", "-9", "-f", patron)

    def _leer_orq(self):
        fin = None
        for linea in self.proc.stdout:
            linea = linea.rstrip()
            if not linea:
                continue
            self.emitir("orq", texto=linea)
            m = RE_FIN.search(linea)
            if m:
                fin = m
        self.proc.wait()
        self._cerrar(fin)

    # --- carga controlada del UE ---
    def _carga(self):
        c = CARGAS[self.cfg["carga"]]
        if self.cfg.get("carga_desde") == "calentamiento":
            self.emitir("carga", texto="la carga se aplicará al terminar el attach")
            while not self.terminada.is_set() and self.fase not in ("calentamiento", "movimiento", "cierre", "fin"):
                time.sleep(0.5)
            if self.terminada.is_set() or self.fase in ("cierre", "fin"):
                return
        cod, out = sh("sudo", "-n", "/usr/bin/cpupower", "frequency-set", "-u", f"{c['freq_mhz']}MHz")
        self.emitir("carga", texto=f"CPU limitada a {c['freq_mhz']} MHz" if cod == 0 else f"cpupower falló: {out}")
        ultimo = None
        try:
            # Se reaplica cada 2 s hasta el cierre: cubre hilos creados tarde y el reintento del UE.
            while not self.terminada.is_set() and self.fase not in ("cierre", "fin"):
                cod, pid = sh("pgrep", "-x", "srsue")
                pid = pid.split()[0] if cod == 0 and pid else None
                if pid:
                    sh("sudo", "-n", "/usr/bin/taskset", "-a", "-cp", str(CPU_UE), pid)
                    cod, out = sh("sudo", "-n", "/usr/local/sbin/g11-ue-carga", "aplicar", pid,
                                  str(c["cuota_us"]), str(c["periodo_us"]))
                    if cod == 0 and self.t_carga_ok is None:
                        self.t_carga_ok = utc()
                    if pid != ultimo:
                        pct = 100 * c["cuota_us"] / c["periodo_us"]
                        self.emitir("carga", texto=(f"UE limitado al {pct:.0f} % de una CPU (cgroup cpu.max)"
                                                    if cod == 0 else f"no se pudo cargar el UE: {out}"))
                        ultimo = pid
                time.sleep(2)
        finally:
            quitar_carga()
            self.emitir("carga", texto="carga retirada · CPU restaurada")

    # --- seguimiento de los logs ---
    def _monitor(self):
        carpeta = None
        colas = {}
        calc = deque()                    # marcas de rrc.run_tti() (ventana móvil)
        calc_cal = []                     # las del calentamiento, para el sellado
        a3_si = a3_tot = informes = vecinas = 0
        racha = {}
        enb_ok = set()
        servidora = 1
        ho_ue = 0
        ult_vecina = ult_serv = 0.0
        ult_tick = ult_vivo = 0.0
        g0 = g1 = None
        while not self.terminada.is_set():
            time.sleep(0.25)
            if carpeta is None:
                c = sorted(self.banco.glob("[0-9][0-9][0-9]_*")) if self.banco.exists() else []
                if not c:
                    continue
                carpeta = c[0]
                self.emitir("carpeta", ruta=str(carpeta))
                for n in ("enb1.out", "enb2.out", "broker.out", "ue.out", "ue.log", "enb1.log", "enb2.log",
                          "ganancias_vivo.csv"):
                    colas[n] = Cola(carpeta / n)

            # eNB y broker (consolas)
            for n in ("enb1.out", "enb2.out"):
                for l in colas[n].nuevas():
                    if "eNodeB started" in l:
                        enb_ok.add(n)
                        self.emitir("log", fuente=n[:4], texto="eNodeB started")
                    elif "Failed to initiate S1" in l:
                        self.emitir("log", fuente=n[:4], texto=l.strip(), nivel="error")
            if enb_ok and self.fase == "nucleo":
                self.pasar_a("enb")
            if colas["broker.out"].existe():
                self.pasar_a("broker")
            if colas["ue.out"].existe():
                self.pasar_a("attach")

            # Consola del UE: attach y conteo de control de HO (igual que ho_en_ue())
            for l in colas["ue.out"].nuevas():
                if "Network attach successful" in l:
                    self.emitir("log", fuente="ue", texto=l.strip())
                elif "HO successful" in l:
                    ho_ue += 1
                    self.emitir("ho_ue", n=ho_ue)

            # Ganancias y fases que escribe el orquestador (--ganancias-vivo)
            for l in colas["ganancias_vivo.csv"].nuevas():
                p = l.split(",")
                if len(p) < 4 or p[0] == "t":
                    continue
                t = datetime.fromisoformat(p[0])
                if p[1] == "ganancia":
                    g0, g1 = float(p[2]), float(p[3])
                    self._margen(t, g0, g1, servidora)
                elif p[1] == "calentamiento":
                    self.t_cal = t
                    self.pasar_a("calentamiento")
                elif p[1] == "movimiento":
                    self.t_mov = t
                    self.pasar_a("movimiento")
                    self.emitir("marca", que="movimiento", t_log=self.rel(t))
                elif p[1] == "cierre":
                    self.t_cierre = t
                    self.pasar_a("cierre")

            # Log del UE (tiempo real)
            for l in colas["ue.log"].nuevas():
                if "MEAS:" in l:
                    m = mc.RE_CALC.match(l)
                    if m:
                        t = mc.ts(m[1])
                        calc.append(t)
                        if self.t_cal and t >= self._inicio_ventana() and self.sellada is None:
                            calc_cal.append(t)
                        if self.t_mov and t >= self.t_mov and (self.t_cierre is None or t < self.t_cierre):
                            self.calc_mov.append(t)
                        continue
                    m = mc.RE_A3.match(l)
                    if m:
                        a3_tot += 1
                        pci, si = m[2], m[3] == "1"
                        if si:
                            a3_si += 1
                            if pci not in racha:
                                racha[pci] = mc.ts(m[1])
                                self.emitir("log", fuente="ue", texto=f"eventA3 pci={pci} enter_condition=1",
                                            t_log=self.rel(mc.ts(m[1])))
                        else:
                            racha.pop(pci, None)
                        continue
                    m = RE_SERV.match(l)
                    if m and time.time() - ult_serv > 4:
                        ult_serv = time.time()
                        self.emitir("log", fuente="ue", texto=f"MEAS: New measurement serving cell pci={m[2]} "
                                    f"rsrp={m[3]}", t_log=self.rel(mc.ts(m[1])))
                    continue
                if "Found neighbour cell" in l:
                    vecinas += 1
                    m = RE_VECINA.match(l)
                    if m and time.time() - ult_vecina > 4:
                        ult_vecina = time.time()
                        self.emitir("log", fuente="ue", texto=f"Found neighbour cell PCI={int(m[2])} "
                                    f"RSRP={m[3]}", t_log=self.rel(mc.ts(m[1])))
                elif "Tx measurementReport" in l and mc.RE_TX.match(l):
                    informes += 1
                    self.emitir("log", fuente="ue", texto="Tx measurementReport", t_log=self.rel(mc.ts(l[:26])))
                elif 'Proc "Handover"' in l:
                    m = RE_HO_CMD.match(l)
                    if m:
                        self.emitir("log", fuente="ue", texto=f"Received HO command → PCell={m[2]}",
                                    t_log=self.rel(mc.ts(m[1])))
                        continue
                    m = RE_HO_UE.match(l)
                    if m:
                        servidora = int(m[2])
                        self.emitir("ho", t_log=self.rel(mc.ts(m[1])), pci=servidora,
                                    texto=f"HO successful → PCI {servidora}")
                        if g0 is not None:
                            self._margen(mc.ts(m[1]), g0, g1, servidora)

            # Eventos S1 en los eNB (llegan con retraso: srsENB escribe en bloques de 4 KB)
            for n in ("enb1.log", "enb2.log"):
                for l in colas[n].nuevas():
                    for rx, txt in ((RE_S1_DISPARO, "HO Required (s1_source_ho_st)"),
                                    (RE_S1_INICIO, "Starting S1 Handover"),
                                    (RE_S1_EXITO, "successfully handovered (destino)")):
                        m = rx.match(l)
                        if m:
                            self.emitir("s1", fuente=n[:4], texto=txt, t_log=self.rel(datetime.fromisoformat(m[1])))

            # Cada segundo: RRC en ventana móvil y contadores
            ahora = time.time()
            if ahora - ult_tick >= 1.0 and calc:
                ult_tick = ahora
                ram, tc = ram_disponible_mb(), temperatura()
                self.ram_min = ram if self.ram_min is None else min(self.ram_min, ram)
                if tc is not None:
                    self.temp_max = tc if self.temp_max is None else max(self.temp_max, tc)
                limite = calc[-1] - timedelta(seconds=3)
                while calc and calc[0] < limite:
                    calc.popleft()
                rrc = mediana_gaps(list(calc))
                if rrc is not None:
                    self.emitir("rrc", ms=rrc, t_log=self.rel(calc[-1]),
                                ttt_ef_s=round(self.cfg["ttt_ms"] * rrc / 1000, 2))
                self.cont = {"a3_cumplida": a3_si, "a3_eval": a3_tot, "informes": informes,
                             "vecinas": vecinas, "ho_ue": ho_ue}
                self.emitir("contadores", **self.cont)
                # Predicción "en vivo" (informativa; la que se califica es la sellada)
                if self.sellada and self.fase == "movimiento" and rrc and ahora - ult_vivo >= 2:
                    ult_vivo = ahora
                    self.emitir("prediccion_vivo", p=round(predecir(self.umbral, self.cfg["ttt_ms"], rrc), 4),
                                rrc_ms=rrc)

            # Sellado: 1,5 s antes de que termine el calentamiento, solo con datos del calentamiento
            if (self.sellada is None and self.t_cal is not None
                    and utc() >= self.t_cal + timedelta(seconds=CALENTAMIENTO - 1.5)):
                self._sellar(calc_cal)

    def _margen(self, t, g0, g1, servidora):
        dest, serv = (g1, g0) if servidora == 1 else (g0, g1)
        margen = round(20 * math.log10(dest / serv), 2) if dest > 0 and serv > 0 else None
        self.emitir("margen", t_log=self.rel(t), g0=g0, g1=g1, servidora=servidora, margen_db=margen)

    def _inicio_ventana(self):
        """Desde cuándo cuentan las evaluaciones del RRC para el sello."""
        if CARGAS[self.cfg["carga"]] and self.cfg.get("carga_desde") == "calentamiento":
            if self.t_carga_ok is None:
                return datetime.max      # aún sin carga: no se cuenta nada
            return max(self.t_cal, self.t_carga_ok + timedelta(seconds=3))
        return self.t_cal

    def _sellar(self, ts):
        rrc = mediana_gaps(ts)
        if rrc is None:
            self.sellada = {"error": "sin evaluaciones del RRC en el calentamiento"}
            self.emitir("prediccion_sellada", **self.sellada)
            return
        p = predecir(self.umbral, self.cfg["ttt_ms"], rrc)
        avisos = []
        if rrc < RRC_MIN or rrc > RRC_MAX:
            avisos.append(f"RRC {rrc} ms fuera del rango de entrenamiento ({RRC_MIN}–{RRC_MAX} ms)")
        if self.umbral >= META["margen_medido_db"]:
            avisos.append(f"umbral {self.umbral:g} dB ≥ margen medido {META['margen_medido_db']} dB: "
                          "fuera del dominio del modelo (no se califica)")
        ahora = utc()
        self.sellada = {"p": round(p, 4), "rrc_ms": rrc, "ttt_ef_s": round(self.cfg["ttt_ms"] * rrc / 1000, 2),
                        "n_eval": len(ts), "sellada_utc": ahora.isoformat(timespec="milliseconds"),
                        "sellada_local": datetime.now().strftime("%H:%M:%S.%f")[:-3],
                        "ventana": [ts[0].isoformat(timespec="milliseconds"), ts[-1].isoformat(timespec="milliseconds")],
                        "avisos": avisos, "dominio": self.umbral < META["margen_medido_db"]}
        self.emitir("prediccion_sellada", **self.sellada)

    def _cerrar(self, fin):
        self.pasar_a("fin")
        time.sleep(1.0)                      # que el monitor lea lo último
        self.terminada.set()
        quitar_carga()
        res = {"run": self.run_id, "cfg": self.cfg, "umbral_db": self.umbral, "escenario": self.nombre,
               "inicio_utc": self.t0.isoformat(timespec="seconds"),
               "inicio_local": (self.t0.replace(tzinfo=timezone.utc).astimezone()).strftime("%d/%m/%Y %H:%M:%S"),
               "sellada": self.sellada, "cancelada": self.cancelada,
               "ram_min_mb": self.ram_min, "temp_max_c": self.temp_max,
               "duracion_total_s": round((utc() - self.t0).total_seconds(), 1)}
        if fin:
            estado, n, s1_ok, s1_tot, ho_ue, dur, rrc = fin.groups()
            ho = int(s1_ok) if s1_ok is not None else int(n)
            res.update(estado=estado, ho=ho, ho_ue=int(ho_ue) if ho_ue else None,
                       s1=f"{s1_ok}/{s1_tot}" if s1_ok else None, duracion_s=int(dur),
                       rrc_final_ms=float(rrc) if rrc else None)
            res["rrc_mov_ms"] = mediana_gaps(self.calc_mov)
            if self.cfg.get("carga_desde") == "calentamiento" and res["rrc_mov_ms"]:
                # el orquestador mide todo el ue.log (incluye el attach sin carga): se informa el del movimiento
                res["rrc_orq_ms"] = res["rrc_final_ms"]
                res["rrc_final_ms"] = res["rrc_mov_ms"]
                rrc = res["rrc_mov_ms"]
            res["hubo_ho"] = int(ho > 0)
            res["ttt_ef_final_s"] = round(self.cfg["ttt_ms"] * res["rrc_final_ms"] / 1000, 2) if rrc else None
            a3n = self.cont.get("a3_cumplida", 0)
            res["contadores"] = self.cont
            res["clase_mro"] = ("ping-pong" if ho > 1 else "correcto" if ho == 1 else
                                f"tardío: A3 cumplida {a3n} veces, {self.cont.get('informes', 0)} informes" if a3n else
                                "fallido: la condición A3 no se cumplió")
            sel = self.sellada or {}
            if estado == "ok" and "p" in sel:
                res["prediccion"] = int(sel["p"] >= 0.5)
                res["acierto"] = int(res["prediccion"] == res["hubo_ho"])
                res["califica"] = bool(sel.get("dominio")) and not self.cancelada
            else:
                res["califica"] = False
        else:
            res.update(estado="sin_resultado", califica=False)
        try:
            enlace = self.dir / "escenario"
            c = sorted(self.banco.glob("[0-9][0-9][0-9]_*"))
            if c and not enlace.exists():
                enlace.symlink_to(c[0])
        except OSError:
            pass
        (self.dir / "resumen.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))
        self.resumen = res
        self.emitir("resultado", **res)
        self.f_ev.close()
        global ACTUAL
        ACTUAL = None
        threading.Thread(target=comprimir_logs, args=(self.dir,), daemon=True).start()


def comprimir_logs(d):
    """Servidor siempre activo: los *.log del banco (ue.log ~70 MB) se guardan en gzip.
    El historial y el replay solo usan resumen.json y eventos.jsonl."""
    for f in d.glob("banco/*/*.log"):
        try:
            if f.stat().st_size > 1 << 20 and os.access(f, os.W_OK):
                subprocess.run(["gzip", "-6", str(f)], timeout=300, check=False)
        except (OSError, subprocess.SubprocessError):
            pass


ACTUAL = None
LOCK_CORRIDA = threading.Lock()


def quitar_carga():
    sh("sudo", "-n", "/usr/local/sbin/g11-ue-carga", "quitar")
    sh("sudo", "-n", "/usr/bin/cpupower", "frequency-set", "-u", f"{FREQ_NORMAL_MHZ}MHz")


def historial():
    out = []
    for r in sorted(RUNS.glob("*/resumen.json")):
        try:
            out.append(json.loads(r.read_text()))
        except (OSError, json.JSONDecodeError):
            pass
    return out


def validar(d):
    try:
        cfg = {"a3_db": float(d["a3_db"]), "hys_db": float(d["hys_db"]), "ttt_ms": int(d["ttt_ms"]),
               "carga": str(d.get("carga", "ninguna")), "modo": str(d.get("modo", "s1")),
               "carga_desde": str(d.get("carga_desde") or CARGA_DESDE_DEFECTO.get(str(d.get("carga", "ninguna")), "inicio"))}
    except (KeyError, ValueError, TypeError):
        return None, "faltan campos o tienen tipo inválido"
    if cfg["a3_db"] not in A3S or cfg["hys_db"] not in HYSS or cfg["ttt_ms"] not in TTTS:
        return None, "configuración fuera de la rejilla (a3 1–4 dB, hys 0/2 dB, TTT 128/256/480/1024)"
    if cfg["carga"] not in CARGAS:
        return None, "carga debe ser ninguna, media o alta"
    if cfg["carga_desde"] not in CARGA_DESDE:
        return None, "carga_desde debe ser inicio o calentamiento"
    if cfg["modo"] != "s1":
        return None, "solo el modo s1 (Open5GS) está validado en este banco"
    return cfg, None


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

class Manejador(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):     # silencio en consola salvo errores
        pass

    def _json(self, obj, codigo=200):
        cuerpo = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def _archivo(self, ruta, tipo):
        cuerpo = ruta.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path in ("/", "/replay", "/index.html"):
            return self._archivo(AQUI / "static" / "index.html", "text/html; charset=utf-8")
        if u.path in ("/predictor", "/arquitectura"):
            return self._archivo(AQUI / "static" / (u.path[1:] + ".html"), "text/html; charset=utf-8")
        if u.path == "/api/estado":
            a = ACTUAL
            return self._json({"corriendo": a is not None, "run": a.run_id if a else None,
                               "modelo": META, "cargas": CARGAS, "ram_mb": ram_disponible_mb(),
                               "temp_c": temperatura(), "open5gs": sh("systemctl", "is-active", "open5gs-mmed")[1]})
        if u.path == "/api/historial":
            return self._json(historial())
        if u.path == "/api/eventos":
            run = (q.get("run") or [""])[0]
            if not re.fullmatch(r"\d{8}_\d{6}", run) or not (RUNS / run / "eventos.jsonl").exists():
                return self._json({"error": "corrida no encontrada"}, 404)
            evs = [json.loads(l) for l in (RUNS / run / "eventos.jsonl").read_text().splitlines() if l.strip()]
            return self._json(evs)
        if u.path == "/api/stream":
            return self._sse()
        self._json({"error": "no existe"}, 404)

    def do_POST(self):
        global ACTUAL
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self._json({"error": "JSON inválido"}, 400)
        if u.path == "/api/corrida":
            cfg, err = validar(d)
            if err:
                return self._json({"error": err}, 400)
            with LOCK_CORRIDA:
                if ACTUAL is not None:
                    return self._json({"error": "ya hay una corrida en curso"}, 409)
                if sh("systemctl", "is-active", "open5gs-mmed")[1] != "active":
                    return self._json({"error": "Open5GS no está activo (sudo systemctl start open5gs-mmed)"}, 409)
                DIF.nueva_corrida()
                ACTUAL = Corrida(cfg)
                ACTUAL.lanzar()
            return self._json({"ok": True, "run": ACTUAL.run_id, "id": ACTUAL.id_esc, "escenario": ACTUAL.nombre})
        if u.path == "/api/predecir":
            res, err = predecir_libre(d)
            return self._json(res if res else {"error": err}, 200 if res else 400)
        if u.path == "/api/cancelar":
            a = ACTUAL
            if a is None:
                return self._json({"error": "no hay corrida en curso"}, 409)
            a.cancelar()
            return self._json({"ok": True})
        self._json({"error": "no existe"}, 404)

    def _sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q = DIF.suscribir()
        try:
            self.wfile.write(b": hola\n\n")
            self.wfile.flush()
            while True:
                try:
                    ev = q.get(timeout=15)
                    self.wfile.write(f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": latido\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            DIF.baja(q)


def main():
    RUNS.mkdir(exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", PUERTO), Manejador)
    srv.daemon_threads = True

    def salir(*_):
        print("\ncerrando: deteniendo corrida y retirando la carga…", flush=True)
        if ACTUAL is not None:
            ACTUAL.cancelar()
        quitar_carga()
        threading.Thread(target=srv.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, salir)
    signal.signal(signal.SIGTERM, salir)
    print(f"Demo en vivo · http://localhost:{PUERTO}  · modelo RF (CV {META['cv']['accuracy']:.1%}, "
          f"AUC {META['cv']['auc']:.3f}) · Ctrl+C para salir", flush=True)
    try:
        srv.serve_forever()
    finally:
        quitar_carga()


if __name__ == "__main__":
    main()
