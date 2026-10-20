#!/usr/bin/env python3
"""Mueve el UE entre celdas cambiando las ganancias del broker por XML-RPC.

Cada tramo es una rampa lineal en dB desde las ganancias actuales hasta las del tramo, con un paso de --step-ms.
Los cambios graduales son obligatorios (nota de srsRAN: los saltos bruscos impiden el intercambio de mensajes).
Cada cambio se registra en un CSV (t_unix, g0..gN), que después se usa para alinear con los logs.

Ejemplos:
  # C1 -> C2 en 10 s (2 celdas)
  move_ue.py --path "0,-30 > -30,0 @10" --hold 5 --log gains.csv
  # C1 -> C2 -> C3 (3 celdas): dos tramos con una pausa de 5 s
  move_ue.py --path "0,-30,-40 > -30,0,-30 @10 | hold 5 | -40,-30,0 @10" --hold 5
"""
import argparse
import csv
import sys
import time
import xmlrpc.client


def parse_path(spec):
    """Devuelve [(ganancias_destino | None, duración_s)]. 'hold N' = mantener N s."""
    steps, first = [], None
    for seg in [s.strip() for s in spec.split("|")]:
        if seg.startswith("hold"):
            steps.append((None, float(seg.split()[1])))
            continue
        if ">" in seg:
            a, seg = (x.strip() for x in seg.split(">", 1))
            if first is None and not steps:
                first = [float(x) for x in a.split(",")]
        g, dur = seg.split("@")
        steps.append(([float(x) for x in g.split(",")], float(dur)))
    return first, steps


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--broker", default="http://127.0.0.1:8090")
    ap.add_argument("--path", required=True)
    ap.add_argument("--step-ms", type=float, default=20.0)
    ap.add_argument("--hold", type=float, default=0.0, help="segundos a mantener al final")
    ap.add_argument("--log", default=None)
    a = ap.parse_args()

    s = xmlrpc.client.ServerProxy(a.broker, allow_none=True)
    first, steps = parse_path(a.path)
    out = open(a.log, "w", newline="") if a.log else None
    w = csv.writer(out) if out else None

    def apply(g):
        s.set_gains_db(g)
        if w:
            w.writerow([f"{time.time():.3f}"] + [f"{x:.2f}" for x in g])

    cur = first or s.get_gains_db()
    if w:
        w.writerow(["t_unix"] + [f"g{i}_db" for i in range(len(cur))])
    apply(cur)
    dt = a.step_ms / 1000.0
    for target, dur in steps:
        if target is None:
            time.sleep(dur)
            continue
        n = max(1, round(dur / dt))
        start, t0 = list(cur), time.monotonic()
        for k in range(1, n + 1):
            cur = [g0 + (g1 - g0) * k / n for g0, g1 in zip(start, target)]
            apply(cur)
            # paso con reloj absoluto para no acumular deriva
            sleep = t0 + k * dt - time.monotonic()
            if sleep > 0:
                time.sleep(sleep)
        print(f"[{time.strftime('%T')}] tramo -> {target} dB en {dur} s", flush=True)
    time.sleep(a.hold)
    if out:
        out.close()


if __name__ == "__main__":
    sys.exit(main())
