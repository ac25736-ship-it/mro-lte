#!/usr/bin/env python3
"""Fase 2 — Resume runs/baseline/: attach, RTT, iperf3, CPU por núcleo (mpstat) y avisos de tiempo real.

Uso: .venv/bin/python analysis/summarize_baseline.py [runs/baseline]
Escribe runs/baseline/summary.json y imprime una tabla comparativa con el E2.
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

E2 = {"dl_mbps": 16.0, "rtt_ms": 29.0}
PICO_TEORICO_DL = 18.3  # Mbit/s, 25 PRB SISO 64QAM (E2)


def iperf(path):
    d = json.loads(path.read_text())
    end = d["end"]
    s = end.get("sum_received") or end.get("sum")
    out = {"mbps": s["bits_per_second"] / 1e6}
    if "lost_percent" in s:
        out.update(lost_pct=s["lost_percent"], jitter_ms=s["jitter_ms"])
    if "sum_sent" in end and "retransmits" in end["sum_sent"]:
        out["retransmits"] = end["sum_sent"]["retransmits"]
    return out


def ping(path):
    t = path.read_text()
    m = re.search(r"(\d+) packets transmitted, (\d+) received", t)
    r = re.search(r"= ([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+) ms", t)
    return {"tx": int(m[1]), "rx": int(m[2]),
            "rtt_min": float(r[1]), "rtt_avg": float(r[2]), "rtt_max": float(r[3]), "rtt_mdev": float(r[4])}


def mpstat_dl(run):
    """%uso por núcleo (100 - %idle) durante la ventana DL de 60 s."""
    txt = (run / "run.txt").read_text()
    t0 = float(re.search(r"DL_START ([\d.]+)", txt)[1])
    t1 = float(re.search(r"DL_END ([\d.]+)", txt)[1])
    day = datetime.fromtimestamp(t0).date()
    per = {}
    for line in (run / "mpstat.txt").read_text().splitlines():
        f = line.split()
        if len(f) < 12 or not re.match(r"\d\d:\d\d:\d\d", f[0]) or f[1] in ("CPU",) or "Media" in line or "Average" in line:
            continue
        ts = datetime.combine(day, datetime.strptime(f[0], "%H:%M:%S").time()).timestamp()
        if t0 + 3 <= ts <= t1 - 1:
            idle = float(f[-1].replace(",", "."))
            per.setdefault(f[1], []).append(100 - idle)
    return {cpu: {"media": sum(v) / len(v), "max": max(v), "seg_sobre_90": sum(x > 90 for x in v), "n": len(v)}
            for cpu, v in per.items()}


def main():
    run = Path(sys.argv[1] if len(sys.argv) > 1 else "runs/baseline")
    txt = (run / "run.txt").read_text()
    s = {
        "attach_s": float(re.search(r"Attach OK en ([\d.,]+) s", txt)[1].replace(",", ".")),
        "ue_ip": re.search(r"IP UE = ([\d.]+)", txt)[1],
        "ping": ping(run / "ping.txt"),
        "dl_tcp": iperf(run / "iperf_dl_tcp.json"),
        "ul_tcp": iperf(run / "iperf_ul_tcp.json"),
        "dl_udp": iperf(run / "iperf_dl_udp.json"),
        "cpu_dl": mpstat_dl(run),
    }
    pat = re.compile(r"late|underflow|overflow|real.?time", re.I)
    s["avisos_rt"] = {f: [l for l in (run / f).read_text(errors="replace").splitlines() if pat.search(l)][:20]
                      for f in ("enb_stdout.txt", "ue_stdout.txt")}
    (run / "summary.json").write_text(json.dumps(s, indent=2, ensure_ascii=False))

    dl = s["dl_tcp"]["mbps"]
    print(f"Attach: {s['attach_s']:.1f} s   IP UE: {s['ue_ip']}")
    print(f"{'KPI':<22}{'Fase 2':>10}{'E2':>10}")
    print(f"{'DL TCP (Mbit/s)':<22}{dl:>10.2f}{E2['dl_mbps']:>10.1f}   ({100 * dl / PICO_TEORICO_DL:.0f} % del pico {PICO_TEORICO_DL})")
    print(f"{'UL TCP (Mbit/s)':<22}{s['ul_tcp']['mbps']:>10.2f}{'—':>10}")
    print(f"{'DL UDP @20M (Mbit/s)':<22}{s['dl_udp']['mbps']:>10.2f}{'—':>10}   pérdida {s['dl_udp'].get('lost_pct', 0):.1f} %")
    p = s["ping"]
    print(f"{'RTT medio (ms)':<22}{p['rtt_avg']:>10.1f}{E2['rtt_ms']:>10.1f}   min/max {p['rtt_min']}/{p['rtt_max']}, {p['rx']}/{p['tx']} recibidos")
    print("\nCPU durante DL 60 s (% uso por núcleo):")
    for cpu, v in sorted(s["cpu_dl"].items(), key=lambda kv: (kv[0] != "all", kv[0].zfill(3))):
        flag = "  ⚠ >90 % sostenido" if v["seg_sobre_90"] > 0.5 * v["n"] else ""
        print(f"  {cpu:>4}: media {v['media']:5.1f}  máx {v['max']:5.1f}  s>90%: {v['seg_sobre_90']}/{v['n']}{flag}")
    for f, ls in s["avisos_rt"].items():
        print(f"Avisos RT en {f}: {len(ls)}" + ("".join(f"\n    {l}" for l in ls[:5])))


if __name__ == "__main__":
    main()
