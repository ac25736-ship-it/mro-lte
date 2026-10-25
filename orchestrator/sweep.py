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

Extensiones (docs/preregistro_extensiones.md), --plan ext_piloto | ext_calib | ext_barrido | ext_confirm: leen
configs/extensiones.yaml y escriben en runs/ext/<piloto|calib|barrido|confirm>. Además del árbol limpio, cada plan exige
que sus secciones coincidan con las de su tag (prereg-extensiones-v1; + extensiones-escenarios para el barrido;
+ extensiones-configs para la etapa confirmatoria). Las corridas llevan la etiqueta de la condición (..._A90,
..._B1d10L20).
  - ext_piloto: DEF a 90 y 120 km/h (semillas de piloto); al final escribe runs/ext/piloto/resumen.json (§2.2).
  - ext_calib: solo DEF; intensidades en orden y parada en la primera que cumple (§3.2); runs/ext/calib/resumen.json.
  - --write-calibrated: pasa los dos resúmenes a la sección `calibrated` del YAML (después: commit y tag).
  - ext_barrido: 64 combinaciones (o 32 con recorte.half_grid_b) por condición aprobada, con una semilla CRN.
  - ext_confirm: DEF, ML y RULE × 10 semillas por condición (CRN).
  sudo .venv/bin/python orchestrator/sweep.py --plan ext_piloto
  .venv/bin/python orchestrator/sweep.py --plan ext_calib --dry-run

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


def run_id(v, o, h, t, s, mode="corredor", esc=None):
    fmt = lambda x: f"{x:g}"  # noqa: E731  (3.0 -> 3, 3.5 -> 3.5)
    return f"{'pb' if mode == 'borde' else 'v'}{v:02d}_o{fmt(o)}_h{fmt(h)}_t{t}_s{s}" + (f"_{esc}" if esc else "")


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


def traj_env(v, mode, plan, esc=None):
    """Parámetros de trayectoria de una corrida (variables de entorno de run_traj.sh)."""
    tr = plan["trajectory"]
    if esc:  # extensiones: geometría e intensidad de la condición
        return dict(plan["ext_env"][(v, esc)]["env"])
    if mode == "borde":
        b = plan["borde"]
        return {"CROSSINGS": "1", "TRAJ_MODE": "borde", "AMP_M": str(b["amp_m"]), "DWELL_S": str(b["dwell_s"])}
    return {"CROSSINGS": str(tr["crossings"][v]), "WINDOW_M": str(tr["window_m"][v])}


def est_duration(r, plan, cache={}):
    v, mode, esc = r[0], (r[5] if len(r) > 5 else "corredor"), (r[6] if len(r) > 6 else None)
    if (v, mode, esc) not in cache:
        tr, te = plan["trajectory"], traj_env(v, mode, plan, esc)
        kw = dict(sigma_db=tr["sigma_db"], dcorr_m=tr["dcorr_m"])
        if esc:
            kw.update(plan["ext_env"][(v, esc)]["traj"])
        _, meta = build(TrajParams(speed_kmh=v, seed=0, crossings=int(te["CROSSINGS"]),
                                   window_m=float(te["WINDOW_M"]) if "WINDOW_M" in te else None,
                                   transit_kmh=tr["transit_kmh"], isd_m=tr["isd_m"],
                                   rho_site=tr["rho_site"], mode=mode, **kw,
                                   **({"amp_m": float(te["AMP_M"]), "dwell_s": float(te["DWELL_S"])} if mode == "borde" else {})))
        cache[(v, mode, esc)] = meta["duration_s"] + OVERHEAD_S
    return cache[(v, mode, esc)]


def launch(rdir: Path, r, plan, timeout_s):
    v, o, h, t, s = r[:5]
    tr = plan["trajectory"]
    env = {"SPEED": str(v), "SEED": str(s), "OFFSET_DB": str(o), "HYS_DB": str(h), "TTT_MS": str(t),
           **traj_env(v, r[5] if len(r) > 5 else "corredor", plan, r[6] if len(r) > 6 else None),
           "FADING": tr.get("fading", "none"),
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


def execute(rdir: Path, rid, r, plan, retries, log, extra=None, json_name=None):
    """Corre r con reintentos; registra cada intento en log. Devuelve (ok, motivo, segundos del último intento)."""
    dur = est_duration(r, plan)
    for attempt in range(1, retries + 2):
        t0 = time.time()
        launch(rdir, r, plan, timeout_s=dur + 240)
        ok = (rdir / "done.flag").exists()
        reason = None if ok else ((rdir / "failed.flag").read_text().strip() if (rdir / "failed.flag").exists() else "?")
        rec = {"ts": datetime.now().isoformat(timespec="seconds"), "run": rid, "attempt": attempt,
               "ok": ok, "reason": reason, "elapsed_s": round(time.time() - t0, 1)}
        if extra:
            rec.update(extra)
            if ok and json_name:
                (rdir / f"{json_name}.json").write_text(json.dumps(rec, indent=2) + "\n")
        log.write(json.dumps(rec) + "\n")
        log.flush()
        if ok:
            break
        time.sleep(5)
    return ok, reason, time.time() - t0


# ---------------------------------------------------------------- extensiones (docs/preregistro_extensiones.md)
EXT_PLANS = ["ext_piloto", "ext_calib", "ext_barrido", "ext_confirm"]
EXT_FROZEN = {"prereg": ["objective", "def_config", "conditions", "candidates", "seeds", "calibration", "grid"],
              "escenarios": ["calibrated"], "configs": ["confirm"]}
EXT_NEEDS = {"ext_piloto": ["prereg"], "ext_calib": ["prereg"], "ext_barrido": ["prereg", "escenarios"],
             "ext_confirm": ["prereg", "escenarios", "configs"]}
ESC_KEYS = {"drop_db": "d", "drop_m": "L", "pause_s": "p", "sigma_db": "s", "dcorr_m": "c"}


def ext_check_frozen(ecfg, xcfg, plan_name, dry_run):
    """Cada sección congelada que usa el plan debe existir en su tag y coincidir con el archivo actual."""
    for tag_key in EXT_NEEDS[plan_name]:
        tag = ecfg["tags"][tag_key]
        res = subprocess.run(["git", "-C", str(ROOT), "show", f"{tag}:{ecfg['configs_file']}"],
                             capture_output=True, text=True)
        if res.returncode != 0:
            msg = f"falta el tag {tag} (el plan {plan_name} solo se corre con {ecfg['configs_file']} congelado)"
            if dry_run:
                print("AVISO (dry-run): " + msg)
                continue
            sys.exit("NO se corre: " + msg)
        frozen = yaml.safe_load(res.stdout)
        for sec in EXT_FROZEN[tag_key]:
            if xcfg.get(sec) is None:
                sys.exit(f"NO se corre: la sección {sec} está vacía")
            if xcfg[sec] != frozen.get(sec):
                sys.exit(f"NO se corre: {sec} difiere del tag {tag}")


def ext_esc(plan, xcfg, cond, cand=None):
    """Etiqueta de la condición (A90, B1d10L20, ...) y registro de sus parámetros de trayectoria en plan['ext_env']."""
    c = xcfg["conditions"][cond]
    cand = cand or {}
    label = cond if c["ext"] == "A" else c["scenario"] + "".join(f"{ESC_KEYS[k]}{cand[k]:g}" for k in ESC_KEYS if k in cand)
    env = {"CROSSINGS": str(c["crossings"]), "WINDOW_M": str(c["window_m"]), "ESC": label,
           **{k.upper(): str(x) for k, x in cand.items()}}
    plan.setdefault("ext_env", {})[(c["speed"], label)] = {"env": env, "traj": dict(cand)}
    return label


def ext_key(xcfg, cond, conf, seed, label):
    c = xcfg["conditions"][cond]
    return (c["speed"], conf["offset_db"], conf["hys_db"], conf["ttt_ms"], seed, "corredor", label)


def ext_grid(xcfg, cond):
    g = xcfg["grid"]
    combos = list(itertools.product(range(4), range(4), range(4)))
    if xcfg["conditions"][cond]["ext"] == "B" and (xcfg.get("recorte") or {}).get("half_grid_b"):
        combos = [x for x in combos if sum(x) % 2 == 0]  # tablero de ajedrez (§8)
    return [{"offset_db": g["offset_db"][i], "hys_db": g["hys_db"][j], "ttt_ms": g["ttt_ms"][k]} for i, j, k in combos]


def ext_runs(plan, xcfg, plan_name):
    """Corridas de ext_piloto, ext_barrido y ext_confirm: (orden, etiquetas {key: [(brazo, condición)]})."""
    items = []
    if plan_name == "ext_piloto":
        for cond, c in xcfg["conditions"].items():
            if c["ext"] == "A":
                lab = ext_esc(plan, xcfg, cond)
                items += [((s, cond), ext_key(xcfg, cond, xcfg["def_config"], s, lab), ("DEF", cond))
                          for s in xcfg["seeds"]["piloto"]]
    elif plan_name == "ext_barrido":
        only = (xcfg.get("recorte") or {}).get("b_scenario")
        for cond, cand in xcfg["calibrated"].items():
            c = xcfg["conditions"][cond]
            if cand is None or (c["ext"] == "B" and only and c["scenario"] != only):
                continue
            lab = ext_esc(plan, xcfg, cond, cand)
            items += [((i, cond), ext_key(xcfg, cond, conf, xcfg["seeds"]["barrido"][cond], lab), ("barrido", cond))
                      for i, conf in enumerate(ext_grid(xcfg, cond))]
    else:  # ext_confirm: DEF, ML y RULE con semillas comunes
        for cond, confs in xcfg["confirm"].items():
            lab = ext_esc(plan, xcfg, cond, xcfg["calibrated"][cond])
            for arm, conf in (("DEF", xcfg["def_config"]), ("ML", confs["ML"]), ("RULE", confs["RULE"])):
                items += [((s, cond, arm), ext_key(xcfg, cond, conf, s, lab), (arm, cond))
                          for s in xcfg["seeds"]["confirm"]]
    order, labels = [], {}
    for _, key, lab in sorted(items, key=lambda x: x[0]):  # semilla (o índice de combinación) primero: intercalado
        if key not in labels:
            labels[key] = []
            order.append(key)
        labels[key].append(lab)
    return order, labels


def run_events(rdir: Path):
    """Calibración (solo DEF): ¿la corrida tuvo al menos un fallo o PP (1 s)? None si no está terminada."""
    if not (rdir / "done.flag").exists():
        return None
    sys.path.insert(0, str(ROOT / "analysis"))
    import parse_kpi  # noqa: E402
    k = parse_kpi.analyze(rdir)[0]
    return k["n_late"] + k["n_early"] + k["n_wrong"] + k["n_pp_1s"] > 0


def pilot_summary(base: Path, plan, xcfg, order):
    out = {}
    for cond, c in xcfg["conditions"].items():
        if c["ext"] != "A":
            continue
        rows = []
        for r in (x for x in order if x[0] == c["speed"]):
            rdir = base / run_id(*r)
            pj = rdir / "play.json"
            late = json.loads(pj.read_text()) if pj.exists() else None
            frac = late["late_steps"] / late["n"] if late and late.get("n") else None
            rows.append({"run": rdir.name, "done": (rdir / "done.flag").exists(), "late_frac": frac,
                         "ok": (rdir / "done.flag").exists() and frac is not None and frac <= 0.01})
        n_ok = sum(x["ok"] for x in rows)
        out[cond] = {"corridas": rows, "ok": n_ok, "aprobada": n_ok >= 9 if len(rows) == 10 else None}
        print(f"  piloto {cond}: {n_ok}/{len(rows)} corridas válidas -> "
              f"{'APROBADA' if n_ok >= 9 else 'NO aprobada'}{' (incompleto)' if len(rows) < 10 else ''}")
    (base / "resumen.json").write_text(json.dumps(out, indent=2) + "\n")
    return out


def ext_calib(a, plan, xcfg, base, head):
    """Calibración secuencial (§3.2): por condición B, intensidades en orden; para en la primera con DEF con evento en
    ≥ min_runs_with_event de `runs` corridas. Reanudable (lee done.flag). Escribe base/resumen.json."""
    crit = xcfg["calibration"]
    stop_file, t_start, n_run = ROOT / "runs/STOP", time.time(), 0
    summary = {}
    base.mkdir(parents=True, exist_ok=True)
    log = open(base / "sweep_log.jsonl", "a")
    for cond, c in xcfg["conditions"].items():
        if c["ext"] != "B":
            continue
        summary[cond] = {"candidatos": [], "elegida": None, "completa": False}
        for cand in xcfg["candidates"][c["scenario"]]:
            lab = ext_esc(plan, xcfg, cond, cand)
            runs = [ext_key(xcfg, cond, xcfg["def_config"], s, lab) for s in xcfg["seeds"]["calibracion"]]
            for r in runs:
                rdir, rid = base / run_id(*r), run_id(*r)
                if (rdir / "done.flag").exists() or a.dry_run:
                    continue
                dur = est_duration(r, plan)
                why = ("runs/STOP" if stop_file.exists() else
                       f"--max-hours {a.max_hours}" if a.max_hours and time.time() - t_start + dur > a.max_hours * 3600
                       else f"--limit {a.limit}" if a.limit is not None and n_run >= a.limit else None)
                if why:
                    print(f"[{datetime.now():%F %T}] parada limpia ({why}); se reanuda con el mismo comando", flush=True)
                    (base / "resumen.json").write_text(json.dumps(summary, indent=2) + "\n")
                    return summary
                ok, reason, el = execute(rdir, rid, r, plan, a.retries, log,
                                         extra={"commit": head, "arms": ["calibracion"], "configs": [f"DEF:{cond}"]},
                                         json_name=a.plan)
                n_run += 1
                print(f"[{datetime.now():%F %T}] {rid}: {'OK' if ok else 'FALLÓ (' + str(reason) + ')'} ({el:.0f} s)",
                      flush=True)
            if a.dry_run:
                print(f"  {cond} {lab}: {len(runs)} corridas, ~{sum(est_duration(r, plan) for r in runs) / 3600:.1f} h"
                      " (se para en la primera intensidad que cumple)")
                continue
            ev = [run_events(base / run_id(*r)) for r in runs]
            n_ev, n_done = sum(bool(x) for x in ev), sum(x is not None for x in ev)
            summary[cond]["candidatos"].append({"intensidad": cand, "etiqueta": lab, "completas": n_done,
                                                "con_evento": n_ev})
            print(f"  calibración {cond} {lab}: DEF con evento en {n_ev}/{n_done} corridas completas", flush=True)
            if n_ev >= crit["min_runs_with_event"]:
                summary[cond]["elegida"] = cand
                break
        summary[cond]["completa"] = not a.dry_run
    if not a.dry_run:
        (base / "resumen.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def write_calibrated(ecfg, xcfg):
    """Escribe la sección `calibrated` de configs/extensiones.yaml a partir de los resúmenes del piloto y la calibración."""
    out = ROOT / ecfg["out_dir"]
    pil = json.loads((out / "piloto/resumen.json").read_text())
    cal = json.loads((out / "calib/resumen.json").read_text())
    lines = ["calibrated:"]
    for cond, c in xcfg["conditions"].items():
        if c["ext"] == "A":
            if pil.get(cond, {}).get("aprobada") is None:
                sys.exit(f"el piloto de {cond} no está completo")
            lines.append(f"  {cond}: {'{}' if pil[cond]['aprobada'] else 'null'}")
        else:
            if not cal.get(cond, {}).get("completa"):
                sys.exit(f"la calibración de {cond} no está completa")
            ch = cal[cond]["elegida"]
            lines.append(f"  {cond}: " + ("null" if ch is None else "{" + ", ".join(f"{k}: {x:g}" for k, x in ch.items()) + "}"))
    path = ROOT / ecfg["configs_file"]
    txt = path.read_text()
    if "\ncalibrated: null\n" not in txt:
        sys.exit("la sección calibrated ya no es null: no se sobrescribe")
    path.write_text(txt.replace("\ncalibrated: null\n", "\n" + "\n".join(lines) + "\n"))
    print("\n".join(lines))
    print(f"-> {path}: revisar, commitear y crear el tag {ecfg['tags']['escenarios']} antes de ext_barrido")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", choices=["mini", "full", "validation", "replicacion"] + EXT_PLANS, required=True)
    ap.add_argument("--write-calibrated", action="store_true",
                    help="extensiones: escribe la sección calibrated de configs/extensiones.yaml y sale")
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
    if a.plan in EXT_PLANS:
        ecfg = plan["extensiones"]
        xcfg = yaml.safe_load((ROOT / ecfg["configs_file"]).read_text())
        if a.write_calibrated:
            return write_calibrated(ecfg, xcfg)
        head, dirty = git_state()
        if dirty:
            msg = f"hay cambios sin commitear en archivos versionados:\n{dirty}"
            if not a.dry_run:
                sys.exit(f"NO se corre el plan {a.plan}: " + msg)
            print("AVISO (dry-run): " + msg)
        ext_check_frozen(ecfg, xcfg, a.plan, a.dry_run)
        base = ROOT / ecfg["out_dir"] / a.plan.removeprefix("ext_")
        if a.plan == "ext_calib":
            if (ROOT / "runs/STOP").exists() and not a.dry_run:
                sys.exit(f"existe {ROOT / 'runs/STOP'}: no se corre nada (bórralo para lanzar)")
            print(f"[{datetime.now():%F %T}] plan=ext_calib, commit {head}", flush=True)
            try:
                ext_calib(a, plan, xcfg, base, head)
            finally:
                sudo_user = os.environ.get("SUDO_USER")
                if os.geteuid() == 0 and sudo_user and base.exists():
                    subprocess.run(["chown", "-R", f"{sudo_user}:{sudo_user}", str(base)])
            return
        order, labels = ext_runs(plan, xcfg, a.plan)
        arms = sorted({x[0] for v in labels.values() for x in v})
        todo = [r for r in order if a.only_speed in (None, r[0])]
    elif a.plan in ("validation", "replicacion"):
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
            extra = dict(commit=head, arms=sorted({x[0] for x in labels[r]}),
                         configs=[f"{arm}:{c}" for arm, c in labels[r]]) if labels else None
            ok, reason, el = execute(rdir, rid, r, plan, a.retries, log, extra=extra, json_name=a.plan)
            left = sum(est_duration(x, plan) for x in pending[n:])
            print(f"[{datetime.now():%F %T}] {n}/{len(pending)} {rid}: {'OK' if ok else 'FALLÓ (' + str(reason) + ')'}"
                  f"  ({el:.0f} s; quedan ~{left / 3600:.1f} h)", flush=True)
    finally:  # devolver la propiedad aunque se interrumpa
        sudo_user = os.environ.get("SUDO_USER")
        if os.geteuid() == 0 and sudo_user:
            subprocess.run(["chown", "-R", f"{sudo_user}:{sudo_user}", str(base)])
    left = [r for r in todo if not (base / run_id(*r) / "done.flag").exists()]
    print(f"[{datetime.now():%F %T}] fin de la sesión del plan {a.plan} en {(time.time() - t_start) / 3600:.2f} h; "
          f"hechas {len(todo) - len(left)}/{len(todo)}", flush=True)
    if a.plan == "ext_piloto":
        pilot_summary(base, plan, xcfg, todo)


if __name__ == "__main__":
    main()
