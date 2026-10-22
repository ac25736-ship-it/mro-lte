#!/usr/bin/env python3
"""Fase 5 — KPI de MRO a partir de los logs de una corrida (srsUE RRC + ping + trayectoria).

Eventos (ue.log, textos exactos de srsUE 23.11):
  sel        FSM "selecting_cell" - Cell {pci=P, ...} successfully selected
  ho_cmd     Proc "Handover" - Received HO command to target PCell=P
  ho_ok      Proc "Handover" - HO to PCI=P, EARFCN=... successful
  ho_fail    Timer t304 expired: Handover failed
  rlf        Detected Radio-Link Failure ...           (causa: línea previa T310 / Max RLC reTx / RA problem)
  reest_req  RRC Connection Reestablishment to PCI=P
  reest_ok   SRB0 - Rx rrcConnectionReestablishment (
  reest_rej  rrcConnectionReestablishmentReject
  idle       Timer T311 expired / Timer T301 expired: Going to RRC IDLE / ... Going to IDLE
  setup      Finished Connection Setup successfully   (nueva conexión tras IDLE: cell = última 'sel')

Clasificación (TS 36.300 §22.4.2, adaptada; ventanas configurables):
  HO tardío      : RLF sin HO exitoso en los T_store s previos, y reconexión en otra celda.
  HO prematuro   : RLF ≤ T_store s después de un HO exitoso, y reconexión en la celda origen;
                   o fallo de HO (T304) con reconexión en la celda origen.
  HO a celda errónea: RLF ≤ T_store s después de un HO, y reconexión en una tercera celda.
  RLF otro       : RLF con reconexión en la misma celda servidora (no se atribuye a la configuración de HO).
  Ping-pong      : HO exitoso A->B seguido de un HO exitoso B->A antes de T_pp s (se reportan 1, 2 y 5 s).
  Interrupción   : mayor hueco entre respuestas del ping (-D, -i 0.01) en [t-0.5, t+1.5] s alrededor de cada HO,
                   y en [t-0.5, t+12] s alrededor de cada RLF.
Ventana: el KPI principal cuenta solo los eventos dentro de la ventana de un borde (a la velocidad del escenario),
           [t_win_start - 0,5 s, t_win_end + 2 s]; los del tránsito rápido se reportan aparte (*_transit).
Tasas: HOF = (tardío + prematuro + errónea) / (HO intentados + tardíos);  PP = PP / HO exitosos.
       También por borde cruzado: *_per_edge = eventos / bordes.

Uso:
  parse_kpi.py RUN_DIR [--json]          # resumen de una corrida (con línea de tiempo)
  parse_kpi.py --collect runs/sweep --out data/dataset.csv [--edges-out data/dataset_edges.csv]
"""
import argparse
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

PCI2CELL = {1: "C1", 6: "C2", 11: "C3"}
T_STORE_S = 1.0
T_PP_S = (1.0, 2.0, 5.0)

RX = [
    ("sel", re.compile(r'FSM "selecting_cell" - Cell \{pci=(\d+), dl_earfcn=\d+\} successfully selected')),
    ("ho_cmd", re.compile(r'Proc "Handover" - Received HO command to target PCell=(\d+)')),
    ("ho_ok", re.compile(r'Proc "Handover" - HO to PCI=(\d+), EARFCN=\d+ successful')),
    ("ho_fail", re.compile(r"Timer t304 expired: Handover failed")),
    ("rlf_cause", re.compile(r"(Timer T310 expired|Max RLC reTx attempted|MAC indicated RA problem)")),
    ("rlf", re.compile(r"Detected Radio-Link Failure")),
    ("reest_req", re.compile(r"RRC Connection Reestablishment to PCI=(\d+)")),
    ("reest_rej", re.compile(r"rrcConnectionReestablishmentReject")),
    ("reest_ok", re.compile(r"SRB0 - Rx rrcConnectionReestablishment \(")),
    ("idle", re.compile(r"(Timer T311 expired|Timer T301 expired: Going to RRC IDLE|Going to IDLE)")),
    ("setup", re.compile(r"Finished Connection Setup successfully")),
]
TS = re.compile(r"^(\d{4}-\d\d-\d\dT[\d:.]+) \[RRC")


def ts(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()


def ue_events(run: Path):
    ev = []
    cause = None
    for line in (run / "ue.log").read_text(errors="replace").splitlines():
        m0 = TS.match(line)
        if not m0:
            continue
        for kind, rx in RX:
            m = rx.search(line)
            if not m:
                continue
            e = {"t": ts(m0[1]), "kind": kind}
            if kind in ("sel", "ho_cmd", "ho_ok", "reest_req"):
                e["pci"] = int(m[1])
            if kind == "rlf_cause":
                cause = m[1]
                break
            if kind == "rlf":
                e["cause"] = cause or "?"
                cause = None
            ev.append(e)
            break
    return ev


def build_timeline(ev):
    """Recorre los eventos manteniendo la celda servidora. Devuelve HO exitosos, intentos, fallos y RLF anotados."""
    serving = None
    hos, attempts, rlfs = [], [], []
    pending = None      # HO en curso (comando recibido)
    for i, e in enumerate(ev):
        k = e["kind"]
        if k == "sel" and serving is None:
            serving = e["pci"]
        elif k == "ho_cmd":
            pending = {"t": e["t"], "src": serving, "dst": e["pci"]}
            attempts.append(pending)
        elif k == "ho_ok" and pending:
            pending["t_ok"] = e["t"]
            hos.append(dict(pending))
            serving = e["pci"]
            pending = None
        elif k in ("ho_fail", "rlf"):
            r = {"t": e["t"], "kind": k, "serving": serving, "cause": e.get("cause", "t304"),
                 "ho_src": pending["src"] if (k == "ho_fail" and pending) else None,
                 "ho_dst": pending["dst"] if (k == "ho_fail" and pending) else None}
            if k == "ho_fail" and pending:
                r["serving"] = pending["src"]
            # reconexión: siguiente reest_req (+ ok/rej) o setup tras idle
            r["reconn"], r["reconn_how"], r["t_reconn"] = None, "none", None
            for f in ev[i + 1:]:
                if f["kind"] == "reest_req" and r["reconn"] is None:
                    r["reconn"] = f["pci"]
                elif f["kind"] == "reest_ok" and r["reconn"] is not None:
                    r["reconn_how"], r["t_reconn"] = "reest", f["t"]
                    break
                elif f["kind"] in ("reest_rej", "idle"):
                    r["reconn_how"] = "drop"
                elif f["kind"] == "sel" and r["reconn_how"] == "drop":
                    r["reconn"] = f["pci"]
                elif f["kind"] == "setup" and r["reconn_how"] == "drop":
                    r["t_reconn"] = f["t"]
                    break
                elif f["kind"] in ("ho_cmd", "rlf", "ho_fail"):
                    break
            if k == "ho_fail":
                pending = None
            if r["reconn"] is not None and r["t_reconn"] is not None:
                serving = r["reconn"]
            # un RLF que sigue (≤ 0,5 s) a un fallo de T304 es el mismo evento: se conserva solo el fallo de HO
            if k == "rlf" and rlfs and rlfs[-1]["kind"] == "ho_fail" and e["t"] - rlfs[-1]["t"] <= 0.5:
                continue
            rlfs.append(r)
    return hos, attempts, rlfs


def classify(hos, rlfs, t_store=T_STORE_S):
    for r in rlfs:
        prev = [h for h in hos if h["t_ok"] <= r["t"]]
        last = prev[-1] if prev else None
        R = r["reconn"]
        if r["kind"] == "ho_fail":
            src, dst = r["ho_src"], r["ho_dst"]
            r["class"] = "early" if R == src else ("late" if R == dst else ("wrong" if R is not None else "unknown"))
        elif last and r["t"] - last["t_ok"] <= t_store:
            r["class"] = "early" if R == last["src"] else ("wrong" if R not in (None, last["dst"]) else "rlf_other")
        else:
            r["class"] = "late" if (R is not None and R != r["serving"]) else ("rlf_other" if R is not None else "unknown")
        r["since_ho_s"] = (r["t"] - last["t_ok"]) if last else None


def pingpongs(hos, t_pp):
    n = 0
    for a, b in zip(hos, hos[1:]):
        if a["src"] == b["dst"] and a["dst"] == b["src"] and b["t"] - a["t_ok"] < t_pp:
            n += 1
    return n


def ping_times(run: Path):
    p = run / "ping.txt"
    if not p.exists():
        return []
    return [float(m[1]) for m in re.finditer(r"^\[([\d.]+)\].*icmp_seq=\d+", p.read_text(), re.M)]


def max_gap(t, a, b, used=None):
    """Mayor hueco (s) entre respuestas consecutivas que toque el intervalo [a, b].
    Con `used` (set), ignora los huecos ya asignados a otro evento y marca el elegido: así un hueco que abarca
    varios HO seguidos (ping-pong rápido) se cuenta una sola vez."""
    g, best = 0.0, None
    for i, (x, y) in enumerate(zip(t, t[1:])):
        if y >= a and x <= b and (used is None or i not in used) and y - x > g:
            g, best = y - x, i
    if used is not None and best is not None:
        used.add(best)
    return g


def edge_index(t_unix, run):
    pj, tj = run / "play.json", run / "traj.json"
    if not (pj.exists() and tj.exists()):
        return None
    t0 = json.loads(pj.read_text())["t0_unix"]
    edges = json.loads(tj.read_text())["edges"]
    tr = t_unix - t0
    return min(range(len(edges)), key=lambda i: abs(edges[i]["t_s"] - tr))


def window_fn(run: Path):
    """Devuelve f(t_unix) -> True si el instante cae dentro de la ventana de algún borde."""
    pj, tj = run / "play.json", run / "traj.json"
    if not (pj.exists() and tj.exists()):
        return lambda t: True
    t0 = json.loads(pj.read_text())["t0_unix"]
    edges = json.loads(tj.read_text())["edges"]
    return lambda t: any(e["t_win_start_s"] - 0.5 <= t - t0 <= e["t_win_end_s"] + 2.0 for e in edges)


def kpis(attempts, hos, rlfs, pt, n_edges):
    pp = {f"n_pp_{int(x)}s": pingpongs(hos, x) for x in T_PP_S}
    cnt = lambda c: sum(1 for r in rlfs if r.get("class") == c)  # noqa: E731
    k = {
        "n_ho_att": len(attempts), "n_ho_ok": len(hos),
        "n_ho_fail_t304": sum(1 for r in rlfs if r["kind"] == "ho_fail"),
        "n_rlf": sum(1 for r in rlfs if r["kind"] == "rlf"),
        "n_late": cnt("late"), "n_early": cnt("early"), "n_wrong": cnt("wrong"),
        "n_rlf_other": cnt("rlf_other"), "n_unknown": cnt("unknown"),
        "n_reest_ok": sum(1 for r in rlfs if r["reconn_how"] == "reest"),
        "n_drop": sum(1 for r in rlfs if r["reconn_how"] == "drop"),
        **pp,
    }
    gaps = [h["gap_ms"] for h in hos if h["gap_ms"] is not None]
    k["ho_gap_ms_mean"] = sum(gaps) / len(gaps) if gaps else None
    k["ho_gap_ms_max"] = max(gaps) if gaps else None
    rg = [r["gap_ms"] for r in rlfs if r["gap_ms"] is not None]
    k["rlf_gap_ms_mean"] = sum(rg) / len(rg) if rg else None
    n_fail = k["n_late"] + k["n_early"] + k["n_wrong"]
    k["hof_rate"] = n_fail / (k["n_ho_att"] + k["n_late"]) if (k["n_ho_att"] + k["n_late"]) else 0.0
    for x in T_PP_S:
        k[f"pp_rate_{int(x)}s"] = k[f"n_pp_{int(x)}s"] / k["n_ho_ok"] if k["n_ho_ok"] else 0.0
    k["n_edges"] = n_edges
    if n_edges:
        k["hof_per_edge"] = n_fail / n_edges
        k["pp_per_edge"] = k["n_pp_1s"] / n_edges
        k["ho_per_edge"] = k["n_ho_ok"] / n_edges
    return k


def analyze(run: Path):
    ev = ue_events(run)
    hos, attempts, rlfs = build_timeline(ev)
    classify(hos, rlfs)
    pt = ping_times(run)
    inw = window_fn(run)
    used = set()
    for h in sorted(hos, key=lambda h: h["t"]):
        h["gap_ms"] = 1000 * max_gap(pt, h["t"] - 0.5, h["t"] + 1.5, used) if pt else None
        h["edge"] = edge_index(h["t"], run)
        h["in_win"] = inw(h["t"])
    for r in rlfs:
        r["gap_ms"] = 1000 * max_gap(pt, r["t"] - 0.5, r["t"] + 12) if pt else None
        r["edge"] = edge_index(r["t"], run)
        r["in_win"] = inw(r["t"])
    tj = run / "traj.json"
    n_edges = len(json.loads(tj.read_text())["edges"]) if tj.exists() else None
    # KPI principal: solo eventos en ventana (PP: ambos HO del par en ventana)
    k = kpis([x for x in attempts if inw(x["t"])], [h for h in hos if h["in_win"]], [r for r in rlfs if r["in_win"]],
             pt, n_edges)
    kt = kpis([x for x in attempts if not inw(x["t"])], [h for h in hos if not h["in_win"]],
              [r for r in rlfs if not r["in_win"]], pt, None)
    for x in ("n_ho_ok", "n_late", "n_early", "n_wrong", "n_rlf_other", "n_pp_1s", "n_pp_5s"):
        k[f"{x}_transit"] = kt[x]
    return k, hos, rlfs


def edges_rows(run, hos, rlfs):
    tj = run / "traj.json"
    if not tj.exists():
        return []
    edges = json.loads(tj.read_text())["edges"]
    rows = []
    for i, e in enumerate(edges):
        hh = [h for h in hos if h["edge"] == i]
        rr = [r for r in rlfs if r["edge"] == i]
        row = {"edge": i, "edge_type": e["type"], "n_ho_ok": len(hh),
               "n_late": sum(r["class"] == "late" for r in rr), "n_early": sum(r["class"] == "early" for r in rr),
               "n_wrong": sum(r["class"] == "wrong" for r in rr), "n_rlf_other": sum(r["class"] == "rlf_other" for r in rr)}
        for x in T_PP_S:
            row[f"n_pp_{int(x)}s"] = pingpongs(hh, x)
        row["hof"] = int(row["n_late"] + row["n_early"] + row["n_wrong"] > 0)
        mean = lambda xs: sum(xs) / len(xs) if xs else None  # noqa: E731
        row["ho_exec_ms_mean"] = mean([1000 * (h["t_ok"] - h["t"]) for h in hh])
        row["ho_gap_ms_mean"] = mean([h["gap_ms"] for h in hh if h["gap_ms"] is not None])
        row["rlf_reconn_ms_mean"] = mean([1000 * (r["t_reconn"] - r["t"]) for r in rr if r["t_reconn"] is not None])
        row["rlf_gap_ms_mean"] = mean([r["gap_ms"] for r in rr if r["gap_ms"] is not None])
        rows.append(row)
    return rows


def events_rows(hos, rlfs):
    """Una fila por evento (HO exitoso o RLF/fallo de HO) con sus tiempos, para distribuciones."""
    rows = [{"event": "ho", "t_unix": h["t"], "edge": h["edge"], "in_win": h["in_win"], "class": "ok",
             "src": h["src"], "dst": h["dst"], "exec_ms": 1000 * (h["t_ok"] - h["t"]), "gap_ms": h["gap_ms"],
             "reconn_how": None, "reconn_ms": None} for h in hos]
    rows += [{"event": r["kind"], "t_unix": r["t"], "edge": r["edge"], "in_win": r["in_win"], "class": r["class"],
              "src": r["serving"], "dst": r["reconn"], "exec_ms": None, "gap_ms": r["gap_ms"],
              "reconn_how": r["reconn_how"],
              "reconn_ms": 1000 * (r["t_reconn"] - r["t"]) if r["t_reconn"] is not None else None} for r in rlfs]
    return sorted(rows, key=lambda x: x["t_unix"])


def timeline_txt(run, hos, rlfs):
    t0 = None
    pj = run / "play.json"
    if pj.exists():
        t0 = json.loads(pj.read_text())["t0_unix"]
    f = (lambda t: f"{t - t0:8.2f}s") if t0 else (lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%H:%M:%S.%f")[:-3])
    items = [(h["t"], f"{'' if h['in_win'] else '[tránsito] '}HO {PCI2CELL.get(h['src'], h['src'])}->{PCI2CELL.get(h['dst'], h['dst'])} "
                      f"(ejec {1000 * (h['t_ok'] - h['t']):.0f} ms, hueco {h['gap_ms']:.0f} ms, borde {h['edge']})") for h in hos]
    items += [(r["t"], f"{'' if r['in_win'] else '[tránsito] '}{r['kind'].upper()} en {PCI2CELL.get(r['serving'], r['serving'])} causa={r['cause']} "
                       f"-> {r['reconn_how']} en {PCI2CELL.get(r['reconn'], r['reconn'])}: {r['class'].upper()} "
                       f"(desde HO: {r['since_ho_s'] if r['since_ho_s'] is None else round(r['since_ho_s'], 2)} s, "
                       f"hueco {r['gap_ms']:.0f} ms, borde {r['edge']})") for r in rlfs]
    return "\n".join(f"  {f(t)}  {s}" for t, s in sorted(items))


def collect(root: Path, out: Path, edges_out: Path | None, events_out: Path | None = None):
    rows, erows, vrows = [], [], []
    for run in sorted(p for p in root.iterdir() if (p / "done.flag").exists()):
        params = json.loads((run / "params.json").read_text())
        k, hos, rlfs = analyze(run)
        timing = json.loads((run / "timing.json").read_text()) if (run / "timing.json").exists() else {}
        rows.append({"run_id": run.name, **params, **k, "traj_s": timing.get("traj_s")})
        for e in edges_rows(run, hos, rlfs):
            erows.append({"run_id": run.name, **params, **e})
        for e in events_rows(hos, rlfs):
            vrows.append({"run_id": run.name, **params, **e})
    if not rows:
        sys.exit(f"sin corridas terminadas en {root}")
    out.parent.mkdir(parents=True, exist_ok=True)
    for path, data in ((out, rows), (edges_out, erows), (events_out, vrows)):
        if path and data:
            keys = list(dict.fromkeys(k for r in data for k in r))
            with open(path, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=keys)
                w.writeheader()
                w.writerows(data)
    print(f"{out}: {len(rows)} corridas" + (f"; {edges_out}: {len(erows)} bordes" if edges_out else "")
          + (f"; {events_out}: {len(vrows)} eventos" if events_out else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", nargs="?", type=Path)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--collect", type=Path)
    ap.add_argument("--out", type=Path, default=Path("data/dataset.csv"))
    ap.add_argument("--edges-out", type=Path, default=None)
    ap.add_argument("--events-out", type=Path, default=None)
    a = ap.parse_args()
    if a.collect:
        collect(a.collect, a.out, a.edges_out, a.events_out)
        return
    k, hos, rlfs = analyze(a.run)
    if a.json:
        print(json.dumps({"kpi": k, "hos": hos, "rlfs": rlfs}, indent=2, default=str))
        return
    print(f"== {a.run}")
    print(timeline_txt(a.run, hos, rlfs))
    print("  KPI: " + ", ".join(f"{x}={v:.3g}" if isinstance(v, float) else f"{x}={v}" for x, v in k.items()))


if __name__ == "__main__":
    main()
