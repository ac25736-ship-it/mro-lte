#!/usr/bin/env python3
"""Fase 3 — Resumen de una prueba de HO: eventos (UE/eNB), tiempo de ejecución e interrupción en el ping.

Uso: python3 analysis/ho_check.py runs/ho_s1
- Eventos del UE (ue.log, RRC): comando de HO -> "HO ... successful" (ejecución en la capa RRC).
- Interrupción: el mayor hueco entre respuestas de ping (-D, -i 0.01) en una ventana de ±1 s alrededor de cada HO.
- Momento de cada HO respecto al inicio de la rampa (primera fila de gains.csv).
"""
import csv
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


def ts(s):  # marcas de srsRAN en UTC: 2026-10-20T01:47:15.210172
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()


def ue_events(run):
    ev, cur = [], None
    pat_cmd = re.compile(r"^(\S+) \[RRC\s*\] \[I\] Proc \"Handover\" - Received HO command to target PCell=(\d+)")
    pat_ok = re.compile(r"^(\S+) \[RRC\s*\] \[I\] Proc \"Handover\" - HO to PCI=(\d+).*successful")
    pat_fail = re.compile(r"^(\S+) .*(Detected Radio-Link Failure|Timer T310 expired|Max RLC reTx|MAC indicated RA problem|RRC Connection Reestablishment to|T304 expired|HO failed)")
    for line in (run / "ue.log").read_text(errors="replace").splitlines():
        if m := pat_cmd.match(line):
            cur = {"t_cmd": ts(m[1]), "target_pci": int(m[2])}
        elif (m := pat_ok.match(line)) and cur:
            cur["t_ok"] = ts(m[1])
            ev.append(cur)
            cur = None
        elif m := pat_fail.match(line):
            ev.append({"t_cmd": ts(m[1]), "fail": m[2]})
    return ev


def ping_rx(run):
    out = []
    for line in (run / "ping.txt").read_text().splitlines():
        if m := re.match(r"\[([\d.]+)\].*icmp_seq=(\d+)", line):
            out.append((float(m[1]), int(m[2])))
    return out


def main():
    run = Path(sys.argv[1])
    with open(run / "gains.csv") as f:
        rows = list(csv.reader(f))
    t_ramp = float(rows[1][0])
    rx = ping_rx(run)
    t = [a for a, _ in rx]
    seqs = {s for _, s in rx}
    lost_total = (max(seqs) - min(seqs) + 1) - len(seqs) if seqs else 0
    print(f"{run}: ping recibidos {len(rx)}, perdidos {lost_total}")
    for i, e in enumerate(ue_events(run), 1):
        if "fail" in e:
            print(f"  [{i}] FALLO '{e['fail']}' a t={e['t_cmd'] - t_ramp:.2f} s")
            continue
        win = [(b - a, a) for a, b in zip(t, t[1:]) if e["t_cmd"] - 1 <= a <= e["t_cmd"] + 1]
        gap, at = max(win) if win else (float("nan"), 0)
        lost = sum(1 for (a, s), (b, s2) in zip(rx, rx[1:]) if e["t_cmd"] - 1 <= a <= e["t_cmd"] + 1 for _ in range(s2 - s - 1))
        print(f"  [{i}] HO -> PCI {e['target_pci']}: comando a t={e['t_cmd'] - t_ramp:.2f} s de la rampa, "
              f"ejecución RRC {1000 * (e['t_ok'] - e['t_cmd']):.0f} ms, hueco máx ping {1000 * gap:.0f} ms, "
              f"perdidos {lost}")


if __name__ == "__main__":
    main()
