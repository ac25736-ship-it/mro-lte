#!/usr/bin/env python3
"""Fase 5 — Barrido automatizado, reanudable y limpio.

Para cada (velocidad, offset, hys, TTT, semilla) lanza scripts/run_traj.sh en runs/<plan>/<id>/.
- Reanudable: si runs/<plan>/<id>/done.flag existe, la corrida se salta.
- Limpio: run_traj.sh mata srsENB/srsUE/broker y recrea el netns antes de cada corrida; si una corrida
  supera su tiempo máximo, se mata y se ejecuta scripts/cleanup.sh.
- Reintentos: hasta --retries veces si termina con failed.flag (p. ej. si no hubo attach).
- Orden: intercalado por velocidad, para que un corte a mitad de la noche deje datos de las 3 velocidades.

Uso (lanzar como root una sola vez, idealmente en tmux, porque dura horas):
  sudo .venv/bin/python orchestrator/sweep.py --plan full            # 192 corridas (plan B)
  sudo .venv/bin/python orchestrator/sweep.py --plan mini            # 4 combinaciones x 3 velocidades
  .venv/bin/python orchestrator/sweep.py --plan full --dry-run       # lista y tiempo estimado

Validación (Fase 6, --plan validation): lee configs/validation_configs.yaml (brazo confirmatorio = `configs`,
brazo exploratorio = `exploratory`). Una corrida por (velocidad, offset, hys, TTT, semilla) distinta: si dos
configuraciones coinciden, la corrida se comparte. Se niega a correr si hay cambios sin commitear en archivos
versionados; al terminar cada corrida escribe validation.json (commit, brazos y configuraciones) y lo registra en
runs/validation/sweep_log.jsonl. Reanudable con done.flag.
  sudo .venv/bin/python orchestrator/sweep.py --plan validation [--arm confirmatorio|exploratorio]
  .venv/bin/python orchestrator/sweep.py --plan validation --dry-run

Replicación (plan §10) y peatón en el borde (§9), --plan replicacion: lee configs/replicacion_configs.yaml (`arms`:
primero `replicacion`, después `peaton`) y escribe en runs/replicacion. Además de exigir el árbol limpio, se niega a
correr si la sección `replicacion` (o sus semillas y objetivo) difiere de la del tag `replicacion-congelada`. Las
corridas del peatón se llaman pb03_... (trayectoria `borde`); las del corredor, v.. como siempre.
  sudo .venv/bin/python orchestrator/sweep.py --plan replicacion [--arm replicacion|peaton]
  .venv/bin/python orchestrator/sweep.py --plan replicacion --dry-run

Parada limpia (todos los planes): si aparece runs/STOP, termina la corrida en curso, ejecuta cleanup.sh y sale sin
empezar otra (touch runs/STOP, sin sudo). Con --max-hours N, no empieza una corrida que terminaría después de N horas
desde el arranque. Si runs/STOP ya existe al arrancar, no corre nada (hay que borrarlo antes).
--limit N corre como máximo N corridas pendientes (pruebas).
"""
import argparse
import itertools
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "orchestrator"))
from trajectory import TrajParams, build  # noqa: E402

OVERHEAD_S = 30.0
MINI_COMBOS = [(0, 0, 128), (2, 1, 256), (3, 0, 480), (6, 3, 640)]  # agresiva, intermedia, por defecto, conservadora


def run_id(v, o, h, t, s, mode="corredor"):
    fmt = lambda x: f"{x:g}"  # noqa: E731  (3.0 -> 3, 3.5 -> 3.5)
    return f"{'pb' if mode == 'borde' else 'v'}{v:02d}_o{fmt(o)}_h{fmt(h)}_t{t}_s{s}"


ARMS = {"confirmatorio": "configs", "exploratorio": "exploratory"}
REP_ARMS = ["replicacion", "peaton"]


def git_state():
    """(commit HEAD, hay cambios sin commitear en archivos versionados)."""
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"],
                           capture_output=True, text=True).stdout.strip()
    return head, dirty


def validation_runs(vcfg, arms, sections=None, modes=None):
    """Corridas únicas de la validación: {(v, o, h, t, s, modo): [(brazo, config), ...]}, en orden de ejecución.
    Orden: brazos en el orden dado; dentro de cada brazo, semilla ascendente e intercalado por velocidad, para que
    un corte deje semillas completas en todas las velocidades. `sections`/`modes` (plan replicacion): configuraciones
    y modo de trayectoria por brazo; por defecto, las secciones de validation_configs.yaml y corredor."""
    seeds = vcfg["seeds"]
    sections = sections or {arm: vcfg.get(ARMS[arm]) for arm in arms}
    labels, order = {}, []
    for arm in arms:
        mode = (modes or {}).get(arm, "corredor")
        items = []
        for name, c in (sections.get(arm) or {}).items():
            for v in c["speeds_run"]:
                sk = c["seeds_by_speed"][v] if "seeds_by_speed" in c else c["seeds"]
                for s in seeds[sk]:
                    p = c[v]
                    items.append((s, v, name, (v, p["offset_db"], p["hys_db"], p["ttt_ms"], s, mode)))
        for *_, name, key in sorted(items, key=lambda x: (x[0], x[1], x[2])):
            if key not in labels:
                labels[key] = []
                order.append(key)
            labels[key].append((arm, name))
    return order, labels


def runs_for(plan_name, plan):
    speeds = plan["speeds_kmh"]
    if plan_name == "mini":
        combos = MINI_COMBOS
    else:
        g = plan["grid"]
        combos = list(itertools.product(g["offset_db"], g["hys_db"], g["ttt_ms"]))
    per_speed = {v: [(v, o, h, t, plan["seeds_train"][v]) for (o, h, t) in combos] for v in speeds}
    # intercalar velocidades
    out = []
    for i in range(max(len(x) for x in per_speed.values())):
        for v in speeds:
            if i < len(per_speed[v]):
                out.append(per_speed[v][i])
    return out


def traj_env(v, mode, plan):
    """Parámetros de trayectoria de una corrida (variables de entorno de run_traj.sh)."""
    tr = plan["trajectory"]
    if mode == "borde":
        b = plan["borde"]
        return {"CROSSINGS": "1", "TRAJ_MODE": "borde", "AMP_M": str(b["amp_m"]), "DWELL_S": str(b["dwell_s"])}
    return {"CROSSINGS": str(tr["crossings"][v]), "WINDOW_M": str(tr["window_m"][v])}


def est_duration(r, plan, cache={}):
    v, mode = r[0], (r[5] if len(r) > 5 else "corredor")
    if (v, mode) not in cache:
        tr, te = plan["trajectory"], traj_env(v, mode, plan)
        _, meta = build(TrajParams(speed_kmh=v, seed=0, crossings=int(te["CROSSINGS"]),
                                   window_m=float(te["WINDOW_M"]) if "WINDOW_M" in te else None,
                                   transit_kmh=tr["transit_kmh"], isd_m=tr["isd_m"], sigma_db=tr["sigma_db"],
                                   dcorr_m=tr["dcorr_m"], rho_site=tr["rho_site"], mode=mode,
                                   **({"amp_m": float(te["AMP_M"]), "dwell_s": float(te["DWELL_S"])} if mode == "borde" else {})))
        cache[(v, mode)] = meta["duration_s"] + OVERHEAD_S
    return cache[(v, mode)]


def launch(rdir: Path, r, plan, timeout_s):
    v, o, h, t, s = r[:5]
    tr = plan["trajectory"]
    env = {"SPEED": str(v), "SEED": str(s), "OFFSET_DB": str(o), "HYS_DB": str(h), "TTT_MS": str(t),
           **traj_env(v, r[5] if len(r) > 5 else "corredor", plan), "FADING": tr.get("fading", "none"),
           "PRB": str(plan.get("prb", 25)), "RUN": str(rdir),
           "INTERF": str(plan.get("interference", {}).get("mode", "ue")),
           "QOUT_DB": str(plan.get("interference", {}).get("qout_db", -8))}
    cmd = ["bash", str(ROOT / "scripts/run_traj.sh")]
    if os.geteuid() != 0:
        cmd = ["sudo", "-n", "env", *[f"{k}={x}" for k, x in env.items()]] + cmd
        full_env = None
    else:
        full_env = {**os.environ, **env}
    try:
        subprocess.run(cmd, env=full_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        (rdir / "failed.flag").write_text(f"timeout {timeout_s:.0f} s\n")
        cleanup = ["bash", str(ROOT / "scripts/cleanup.sh")]
        subprocess.run(cleanup if os.geteuid() == 0 else ["sudo", "-n"] + cleanup,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", choices=["mini", "full", "validation", "replicacion"], required=True)
    ap.add_argument("--arm", choices=list(ARMS) + REP_ARMS, action="append", default=None,
                    help="validation: confirmatorio|exploratorio; replicacion: replicacion|peaton "
                         "(por defecto, todos, en ese orden)")
    ap.add_argument("--config", type=Path, default=ROOT / "configs/sweep_plan.yaml")
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only-speed", type=int, default=None)
    ap.add_argument("--max-hours", type=float, default=None, help="no empezar corridas que terminen después de N h")
    ap.add_argument("--limit", type=int, default=None, help="como máximo N corridas pendientes (pruebas)")
    a = ap.parse_args()

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # para que corra el finally (chown) con kill
    plan = yaml.safe_load(a.config.read_text())
    plan["trajectory"]["window_m"] = {int(k): v for k, v in plan["trajectory"]["window_m"].items()}
    cr = plan["trajectory"]["crossings"]
    plan["trajectory"]["crossings"] = {int(k): v for k, v in cr.items()} if isinstance(cr, dict) else \
        {v: cr for v in plan["speeds_kmh"]}
    plan["seeds_train"] = {int(k): v for k, v in plan["seeds_train"].items()}
    labels, head = {}, None
    if a.plan in ("validation", "replicacion"):
        val = plan["validation"]
        for k in ("crossings", "window_m"):  # 45 km/h: misma geometría en la validación y la replicación
            plan["trajectory"][k].update({int(v): x for v, x in val["trajectory_extra"][k].items()})
        head, dirty = git_state()
        if dirty:
            msg = f"hay cambios sin commitear en archivos versionados:\n{dirty}"
            if not a.dry_run:
                sys.exit(f"NO se corre el plan {a.plan}: " + msg)
            print("AVISO (dry-run): " + msg)
        if a.plan == "validation":
            vcfg = yaml.safe_load((ROOT / val["configs_file"]).read_text())
            base = ROOT / val["out_dir"]
            arms = [x for x in ARMS if x in (a.arm or list(ARMS))]
            order, labels = validation_runs(vcfg, arms)
        else:
            rep = plan["replicacion"]
            vcfg = yaml.safe_load((ROOT / rep["configs_file"]).read_text())
            frozen = yaml.safe_load(subprocess.run(
                ["git", "-C", str(ROOT), "show", f"{rep['frozen_tag']}:{rep['configs_file']}"],
                capture_output=True, text=True, check=True).stdout)
            for k in (("arms", "replicacion"), ("seeds", "rep"), ("objective",)):
                cur, frz = vcfg, frozen
                for x in k:
                    cur, frz = cur[x], frz[x]
                if cur != frz:
                    sys.exit(f"NO se corre: {'/'.join(k)} difiere del tag {rep['frozen_tag']}")
            base = ROOT / rep["out_dir"]
            arms = [x for x in REP_ARMS if x in (a.arm or REP_ARMS)]
            plan["borde"] = vcfg["arms"]["peaton"]["trajectory"]
            order, labels = validation_runs(vcfg, arms, sections={x: vcfg["arms"][x]["configs"] for x in arms},
                                            modes={x: vcfg["arms"][x]["trajectory"]["mode"] for x in arms})
        if any(x not in (ARMS if a.plan == "validation" else REP_ARMS) for x in (a.arm or [])):
            sys.exit(f"--arm no válido para el plan {a.plan}")
        todo = [r for r in order if a.only_speed in (None, r[0])]
    else:
        base = ROOT / "runs" / ("mini" if a.plan == "mini" else "sweep")
        todo = [r for r in runs_for(a.plan, plan) if a.only_speed in (None, r[0])]
    pending_all = [r for r in todo if not (base / run_id(*r) / "done.flag").exists()]
    pending = pending_all[:a.limit]
    eta = sum(est_duration(r, plan) for r in pending)
    print(f"[{datetime.now():%F %T}] plan={a.plan}: {len(todo)} corridas, {len(todo) - len(pending_all)} ya hechas, "
          f"{len(pending_all)} pendientes{f' (esta sesión: {len(pending)})' if a.limit else ''}, ~{eta / 3600:.1f} h (fin estimado {datetime.now() + timedelta(seconds=eta):%a %H:%M})",
          flush=True)
    if labels:
        print(f"commit {head}")
        for arm in arms:
            mine = [r for r in todo if any(x[0] == arm for x in labels[r])]
            only = [r for r in mine if all(x[0] == arm for x in labels[r])]
            print(f"  brazo {arm}: {len(mine)} corridas ({len(only)} propias), "
                  f"{sum(est_duration(r, plan) for r in only) / 3600:.1f} h propias")
    if a.dry_run:
        for r in pending:
            extra = "  [" + ", ".join(f"{arm}:{c}" for arm, c in labels[r]) + "]" if labels else ""
            print("  ", run_id(*r) + extra)
        return

    stop_file = ROOT / "runs/STOP"
    if stop_file.exists():
        sys.exit(f"existe {stop_file}: no se corre nada (bórralo para lanzar)")
    base.mkdir(parents=True, exist_ok=True)
    try:
        log = open(base / "sweep_log.jsonl", "a")
        t_start = time.time()
        for n, r in enumerate(pending, 1):
            rid = run_id(*r)
            rdir = base / rid
            dur = est_duration(r, plan)
            why = ("runs/STOP" if stop_file.exists() else
                   f"--max-hours {a.max_hours}" if a.max_hours and time.time() - t_start + dur > a.max_hours * 3600 else None)
            if why:
                cleanup = ["bash", str(ROOT / "scripts/cleanup.sh")]
                subprocess.run(cleanup if os.geteuid() == 0 else ["sudo", "-n"] + cleanup,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                print(f"[{datetime.now():%F %T}] parada limpia ({why}): {n - 1}/{len(pending)} hechas en esta sesión; "
                      f"quedan {len(pending) - n + 1} (se reanudan con el mismo comando)", flush=True)
                break
            for attempt in range(1, a.retries + 2):
                t0 = time.time()
                launch(rdir, r, plan, timeout_s=dur + 240)
                ok = (rdir / "done.flag").exists()
                reason = None if ok else ((rdir / "failed.flag").read_text().strip() if (rdir / "failed.flag").exists() else "?")
                rec = {"ts": datetime.now().isoformat(timespec="seconds"), "run": rid, "attempt": attempt,
                       "ok": ok, "reason": reason, "elapsed_s": round(time.time() - t0, 1)}
                if labels:
                    rec.update(commit=head, arms=sorted({x[0] for x in labels[r]}),
                               configs=[f"{arm}:{c}" for arm, c in labels[r]])
                    if ok:
                        (rdir / f"{a.plan}.json").write_text(json.dumps(rec, indent=2) + "\n")
                log.write(json.dumps(rec) + "\n")
                log.flush()
                if ok:
                    break
                time.sleep(5)
            left = sum(est_duration(x, plan) for x in pending[n:])
            print(f"[{datetime.now():%F %T}] {n}/{len(pending)} {rid}: {'OK' if ok else 'FALLÓ (' + str(reason) + ')'}"
                  f"  ({time.time() - t0:.0f} s; quedan ~{left / 3600:.1f} h)", flush=True)
    finally:  # devolver la propiedad aunque se interrumpa
        sudo_user = os.environ.get("SUDO_USER")
        if os.geteuid() == 0 and sudo_user:
            subprocess.run(["chown", "-R", f"{sudo_user}:{sudo_user}", str(base)])
    left = [r for r in todo if not (base / run_id(*r) / "done.flag").exists()]
    print(f"[{datetime.now():%F %T}] fin de la sesión del plan {a.plan} en {(time.time() - t_start) / 3600:.2f} h; "
          f"hechas {len(todo) - len(left)}/{len(todo)}", flush=True)


if __name__ == "__main__":
    main()
