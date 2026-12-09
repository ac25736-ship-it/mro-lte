#!/usr/bin/env python3
"""Fase 4 B · corre plan.csv con srsRAN (perfiles del banco) y carga controlada.

    python3 correr_b.py [--perfiles rampa,escalones] [--cargas media,alta]   → runs/<carga>_<perfil>_<vel>/NNN_*/

Una invocación del orquestador por (carga, perfil, velocidad) con sus configuraciones (--cfgs --velocidad;
rampa con --como-tanda1). Carga aplicada desde el calentamiento hasta "detenido" (ver ../fase4/correr.py).
Al terminar cada grupo, ue.log/enb.log se comprimen (gzip).
"""
import argparse
import subprocess
import sys
import threading
from pathlib import Path

import pandas as pd

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "fase4"))   # correr.py / analizar.py de la fase 4
from correr import vigilar_carga, quitar, ORQ  # noqa: E402

CARGAS = {"ninguna": None, "media": (2000, 25000), "alta": (2000, 50000)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfiles", default="rampa,escalones,oscilante")
    ap.add_argument("--cargas", default="ninguna,media,alta")
    a = ap.parse_args()
    plan = pd.read_csv(AQUI / "plan.csv")
    for perfil in a.perfiles.split(","):
        for carga in a.cargas.split(","):
            for vel in ("lento", "medio", "rapido"):
                g = plan[(plan.perfil == perfil) & (plan.carga == carga) & (plan.velocidad == vel)]
                cfgs = ",".join(dict.fromkeys(g.cfg_rr))
                salida = AQUI / "runs" / f"{carga}_{perfil}_{vel}"
                print(f"== {carga} · {perfil} · {vel} · {cfgs}", flush=True)
                fin = threading.Event()
                hilo = None
                if CARGAS[carga]:
                    hilo = threading.Thread(target=vigilar_carga, args=(salida, CARGAS[carga], fin), daemon=True)
                    hilo.start()
                cmd = ["sudo", "-n", "/usr/bin/python3", ORQ, "--perfil", perfil, "--cfgs", cfgs,
                       "--velocidad", vel, "--salida", str(salida), "--ganancias-vivo"]
                if perfil == "rampa":
                    cmd.append("--como-tanda1")
                try:
                    subprocess.run(cmd)
                finally:
                    fin.set()
                    if hilo:
                        hilo.join()
                    quitar()
                for log in salida.glob("[0-9][0-9][0-9]_*/*.log"):
                    subprocess.run(["gzip", "-6", "-f", str(log)])


if __name__ == "__main__":
    main()
