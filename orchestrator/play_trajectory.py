#!/usr/bin/env python3
"""Reproduce en tiempo real una trayectoria (CSV de trajectory.py) enviando las ganancias al broker por XML-RPC.

Registra en --log (formato gains.csv: t_unix, g0_db..) el instante real de cada envío, y en --log-meta
el t_unix del inicio (t=0 de la trayectoria), para alinear los bordes del JSON con los logs de srsRAN.

Uso: play_trajectory.py traj.csv --log gains.csv [--broker http://127.0.0.1:8090] [--first-only]
  --first-only: solo aplica la primera fila (para fijar las ganancias iniciales antes del attach).

Interferencia de vecinas a plena carga (--ue-log ue.log --calib-db C [--load L]):
  sigue en vivo la celda servidora real del UE (última línea 'FSM "selecting_cell" - Cell {pci=P...} successfully
  selected' de ue.log, que cubre attach, HO y restablecimiento) y en cada paso fija el ruido DL del broker en
      n = C + 10 log10( L * sum_{j != servidora} 10^(g_j/10) )
  para que la SNR que mide srsUE sobre los CRS sea la SINR con vecinas cargadas: SINR = g_s - 10log10(L*sum I).
  C se mide con scripts/calib_noise.sh (relación entre el nivel de ruido del broker y la SNR que reporta srsUE).
"""
import argparse
import csv
import json
import math
import re
import threading
import time
import xmlrpc.client

PCI2IDX = {1: 0, 6: 1, 11: 2}
SEL = re.compile(r'FSM "selecting_cell" - Cell \{pci=(\d+), dl_earfcn=\d+\} successfully selected')


class ServingTracker(threading.Thread):
    """Sigue la celda servidora leyendo ue.log en vivo (polling cada 5 ms)."""

    def __init__(self, path):
        super().__init__(daemon=True)
        self.path, self.serving, self.changes = path, None, []
        with open(path, errors="replace") as f:
            for line in f:
                m = SEL.search(line)
                if m:
                    self.serving = PCI2IDX.get(int(m[1]), self.serving)
            self.pos = f.tell()

    def run(self):
        buf = ""
        with open(self.path, errors="replace") as f:
            f.seek(self.pos)
            while True:
                chunk = f.read()
                if not chunk:
                    time.sleep(0.005)
                    continue
                buf += chunk
                *lines, buf = buf.split("\n")
                for line in lines:
                    m = SEL.search(line)
                    if m and int(m[1]) in PCI2IDX:
                        self.serving = PCI2IDX[int(m[1])]
                        self.changes.append((time.time(), self.serving))


def noise_db(gains, serving, load, calib_db):
    i = sum(10 ** (g / 10) for j, g in enumerate(gains) if j != serving)
    return calib_db + 10 * math.log10(max(load * i, 1e-20))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("traj")
    ap.add_argument("--broker", default="http://127.0.0.1:8090")
    ap.add_argument("--log", default=None)
    ap.add_argument("--log-meta", default=None)
    ap.add_argument("--first-only", action="store_true")
    ap.add_argument("--ue-log", default=None, help="activa la interferencia de vecinas a plena carga")
    ap.add_argument("--calib-db", type=float, default=None)
    ap.add_argument("--load", type=float, default=1.0)
    a = ap.parse_args()

    with open(a.traj) as f:
        r = csv.DictReader(f)
        gcols = [c for c in r.fieldnames if c.startswith("g") and c.endswith("_db")]
        rows = [(float(x["t"]), [float(x[c]) for c in gcols]) for x in r]

    s = xmlrpc.client.ServerProxy(a.broker, allow_none=True)
    tracker = None
    if a.ue_log:
        if a.calib_db is None:
            ap.error("--ue-log requiere --calib-db")
        tracker = ServingTracker(a.ue_log)
        if tracker.serving is None:
            ap.error("no se encontró la celda servidora inicial en ue.log")
        tracker.start()

    def apply(g):
        if tracker:
            n = noise_db(g, tracker.serving, a.load, a.calib_db)
            s.set_state(g, n)
            return n, tracker.serving
        s.set_gains_db(g)
        return None, None

    if a.first_only:
        apply(rows[0][1])
        return

    out = open(a.log, "w", newline="") if a.log else None
    w = csv.writer(out) if out else None
    if w:
        w.writerow(["t_unix"] + gcols + ["noise_db", "serving"])
    t0_wall = time.time()
    t0 = time.monotonic()
    late = 0
    for t_rel, g in rows:
        wait = t0 + t_rel - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        elif wait < -0.02:
            late += 1
        n, sv = apply(g)
        if w:
            w.writerow([f"{time.time():.3f}"] + [f"{x:.2f}" for x in g] + ["" if n is None else f"{n:.2f}", "" if sv is None else sv])
    if out:
        out.close()
    if a.log_meta:
        with open(a.log_meta, "w") as f:
            json.dump({"t0_unix": t0_wall, "n": len(rows), "late_steps": late,
                       "duration_s": time.monotonic() - t0, "interference": bool(tracker), "load": a.load,
                       "calib_db": a.calib_db, "serving_changes": tracker.changes if tracker else []}, f, indent=2)
    print(f"trayectoria reproducida: {len(rows)} pasos, {late} con >20 ms de retraso", flush=True)


if __name__ == "__main__":
    main()
