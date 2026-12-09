#!/usr/bin/env python3
"""Fase 4 · corre el plan con srsRAN (perfil traza) y carga controlada.

    python3 correr.py [--solo-carga ninguna|media] [--eventos a,b]   → runs/<carga>_<evento>/NNN_*/

Una invocación del orquestador por (carga, evento) con todas sus configuraciones (--cfgs).
Carga media (como la demo): CPU 800 MHz, srsue fijado a la CPU 5, cgroup cpu.max 2000/25000, aplicada al empezar
el calentamiento (tras el attach) y retirada en el cierre de cada corrida. Todo por sudo -n (reglas 99-g11-*).
"""
import argparse
import os
import subprocess
import threading
import time
from pathlib import Path

import pandas as pd

AQUI = Path(__file__).resolve().parent
# Orquestador del repo (o G11_ORQ). Ojo: las reglas sudo NOPASSWD deben permitir esta ruta exacta.
ORQ = os.environ.get("G11_ORQ") or str(AQUI.parent.parent.parent / "sweep" / "orquestador.py")
CARGAS = {"ninguna": None, "media": (2000, 25000)}
CPU_UE, FREQ_CARGA, FREQ_NORMAL = 5, 800, 4056
NOMBRE_UE = "srs" + "ue"


def sh(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def quitar():
    sh("sudo", "-n", "/usr/local/sbin/g11-ue-carga", "quitar")
    sh("sudo", "-n", "/usr/bin/cpupower", "frequency-set", "-u", f"{FREQ_NORMAL}MHz")


def fase_actual(salida):
    carpetas = sorted(p for p in salida.glob("[0-9][0-9][0-9]_*") if p.is_dir())
    if not carpetas:
        return None, None
    f = carpetas[-1] / "ganancias_vivo.csv"
    fase = None
    if f.exists():
        for linea in f.read_text().splitlines():
            p = linea.split(",")
            if len(p) > 1 and p[1] != "ganancia":
                fase = p[1]
    return carpetas[-1].name, fase


def vigilar_carga(salida, cuota, fin):
    aplicada = None
    while not fin.is_set():
        corrida, fase = fase_actual(salida)
        if fase in ("calentamiento", "movimiento", "cierre"):   # hasta "detenido": sin carga al cerrar el UE traspasa al vuelo
            if aplicada != corrida:
                sh("sudo", "-n", "/usr/bin/cpupower", "frequency-set", "-u", f"{FREQ_CARGA}MHz")
            cod, pid = sh("pgrep", "-x", NOMBRE_UE)
            if cod == 0 and pid:
                pid = pid.split()[0]
                sh("sudo", "-n", "/usr/bin/taskset", "-a", "-cp", str(CPU_UE), pid)
                cod, out = sh("sudo", "-n", "/usr/local/sbin/g11-ue-carga", "aplicar", pid, *map(str, cuota))
                if aplicada != corrida:
                    print(f"   carga {corrida}: {out}", flush=True)
                aplicada = corrida
        elif aplicada is not None:
            quitar()
            print(f"   carga retirada ({aplicada})", flush=True)
            aplicada = None
        time.sleep(1)
    quitar()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo-carga", default=None)
    ap.add_argument("--eventos", default=None)
    a = ap.parse_args()
    plan = pd.read_csv(AQUI / "plan.csv")
    eventos = a.eventos.split(",") if a.eventos else list(dict.fromkeys(plan.evento))
    cargas = [a.solo_carga] if a.solo_carga else list(CARGAS)
    for carga in cargas:
        for ev in eventos:
            cfgs = ",".join(dict.fromkeys(plan[plan.evento == ev].cfg_rr))
            salida = AQUI / "runs" / f"{carga}_{ev}"
            print(f"== {carga} · {ev} · {cfgs}", flush=True)
            fin = threading.Event()
            hilo = None
            if CARGAS[carga]:
                hilo = threading.Thread(target=vigilar_carga, args=(salida, CARGAS[carga], fin), daemon=True)
                hilo.start()
            try:
                subprocess.run(["sudo", "-n", "/usr/bin/python3", ORQ, "--perfil", "traza",
                                "--traza", str(AQUI / f"trazas/{ev}.csv"), "--cfgs", cfgs,
                                "--salida", str(salida), "--ganancias-vivo"])
            finally:
                fin.set()
                if hilo:
                    hilo.join()
                quitar()


if __name__ == "__main__":
    main()
