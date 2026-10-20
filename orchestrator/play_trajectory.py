#!/usr/bin/env python3
"""Reproduce en tiempo real una trayectoria (CSV de trajectory.py) enviando las ganancias al broker por XML-RPC.

Registra en --log (formato gains.csv: t_unix, g0_db..) el instante real de cada envío, y en --log-meta
el t_unix del inicio (t=0 de la trayectoria), para alinear los bordes del JSON con los logs de srsRAN.

Uso: play_trajectory.py traj.csv --log gains.csv [--broker http://127.0.0.1:8090] [--first-only]
  --first-only: solo aplica la primera fila (para fijar las ganancias iniciales antes del attach).
"""
import argparse
import csv
import json
import time
import xmlrpc.client


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("traj")
    ap.add_argument("--broker", default="http://127.0.0.1:8090")
    ap.add_argument("--log", default=None)
    ap.add_argument("--log-meta", default=None)
    ap.add_argument("--first-only", action="store_true")
    a = ap.parse_args()

    with open(a.traj) as f:
        r = csv.DictReader(f)
        gcols = [c for c in r.fieldnames if c.startswith("g") and c.endswith("_db")]
        rows = [(float(x["t"]), [float(x[c]) for c in gcols]) for x in r]

    s = xmlrpc.client.ServerProxy(a.broker, allow_none=True)
    if a.first_only:
        s.set_gains_db(rows[0][1])
        return

    out = open(a.log, "w", newline="") if a.log else None
    w = csv.writer(out) if out else None
    if w:
        w.writerow(["t_unix"] + gcols)
    t0_wall = time.time()
    t0 = time.monotonic()
    late = 0
    for t_rel, g in rows:
        wait = t0 + t_rel - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        elif wait < -0.02:
            late += 1
        s.set_gains_db(g)
        if w:
            w.writerow([f"{time.time():.3f}"] + [f"{x:.2f}" for x in g])
    if out:
        out.close()
    if a.log_meta:
        with open(a.log_meta, "w") as f:
            json.dump({"t0_unix": t0_wall, "n": len(rows), "late_steps": late,
                       "duration_s": time.monotonic() - t0}, f, indent=2)
    print(f"trayectoria reproducida: {len(rows)} pasos, {late} con >20 ms de retraso", flush=True)


if __name__ == "__main__":
    main()
