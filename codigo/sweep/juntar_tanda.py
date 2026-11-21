#!/usr/bin/env python3
"""
Junta varias carpetas de un mismo barrido en una sola, quedándose con la
corrida limpia de cada escenario.

    python3 juntar_tanda.py ~/tanda2_final ~/barrido_esc ~/barrido_esc_rep ~/barrido_esc_rep2 \\
                                           ~/barrido_esc_rep3 ~/barrido_esc_rep4

Primero va la carpeta de destino, después las de origen. Por cada id de
escenario se mira el periodo del RRC (medir_carga.py) de todas sus corridas:
se elige la limpia (periodo <= 5 ms); si hay varias, la de la carpeta que
aparece más tarde en la lista; si no hay ninguna limpia, la de menor periodo,
marcada como cargada.

En el destino:
  NNN_escenario  -> enlace a la carpeta elegida (no copia los logs)
  bitacora.csv, dataset_completo.csv   solo las filas de las corridas elegidas
  corridas.csv   todas las corridas vistas, con su carga y cuál se eligió
                 (sirve para el análisis del efecto de la carga)
Después se puede correr cerrar_barrido.py y medir_carga.py sobre el destino.
"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from medir_carga import analizar_ue  # noqa: E402

LIMPIO_MS = 5.0


def leer_csv(ruta):
    try:
        with open(ruta, newline="") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []


def main():
    if len(sys.argv) < 3:
        sys.exit("uso: python3 juntar_tanda.py DESTINO ORIGEN [ORIGEN ...]")
    destino = Path(sys.argv[1]).expanduser()
    origenes = [Path(a).expanduser() for a in sys.argv[2:]]
    if destino in origenes:
        sys.exit("El destino no puede ser una de las carpetas de origen.")
    destino.mkdir(parents=True, exist_ok=True)

    corridas, vistas = [], set()
    for orden, base in enumerate(origenes):
        bit = {r["nombre"]: r for r in leer_csv(base / "bitacora.csv")}
        for d in sorted(base.glob("[0-9][0-9][0-9]_*")):
            if not d.is_dir() or d.is_symlink():
                continue
            nombre = d.name.split("_", 1)[1]
            b = bit.get(nombre)
            if not b or b.get("estado") != "ok":
                continue  # interrumpida o con error
            r = analizar_ue(d / "ue.log") or {}
            p = r.get("periodo_rrc_ms", "")
            huella = (int(d.name[:3]), p, b.get("handovers", ""), r.get("llamadas_rrc"))
            if huella in vistas:
                continue  # la misma corrida copiada en otra carpeta (p. ej. el respaldo _mixto)
            vistas.add(huella)
            corridas.append({
                "id": int(d.name[:3]), "escenario": nombre, "origen": str(base),
                "orden": orden, "carpeta": d, "periodo_rrc_ms": p,
                "handovers": b.get("handovers", ""),
                "limpia": p != "" and p <= LIMPIO_MS,
            })

    elegidas = {}
    for c in corridas:
        a = elegidas.get(c["id"])
        if a is None:
            elegidas[c["id"]] = c
            continue
        clave_c = (c["limpia"], c["orden"] if c["limpia"] else -(c["periodo_rrc_ms"] or 1e9))
        clave_a = (a["limpia"], a["orden"] if a["limpia"] else -(a["periodo_rrc_ms"] or 1e9))
        if clave_c > clave_a:
            elegidas[c["id"]] = c

    # enlaces
    for d in destino.glob("[0-9][0-9][0-9]_*"):
        if d.is_symlink():
            d.unlink()
    for c in elegidas.values():
        (destino / c["carpeta"].name).symlink_to(c["carpeta"].resolve())

    # bitácora y dataset, solo de las corridas elegidas
    bit_f, ds_f, campos_b, campos_d = [], [], None, None
    for c in sorted(elegidas.values(), key=lambda x: x["id"]):
        base = Path(c["origen"])
        for r in leer_csv(base / "bitacora.csv"):
            if r["nombre"] == c["escenario"]:
                bit_f.append(r); campos_b = campos_b or list(r.keys())
        for r in leer_csv(base / "dataset_completo.csv"):
            if r.get("escenario") == c["escenario"]:
                ds_f.append(r); campos_d = campos_d or list(r.keys())
    if campos_b:
        with open(destino / "bitacora.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=campos_b); w.writeheader(); w.writerows(bit_f)
    if campos_d:
        with open(destino / "dataset_completo.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=campos_d); w.writeheader(); w.writerows(ds_f)

    with open(destino / "corridas.csv", "w", newline="") as f:
        campos = ["id", "escenario", "origen", "periodo_rrc_ms", "handovers", "limpia", "elegida"]
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        for c in sorted(corridas, key=lambda x: (x["id"], x["orden"])):
            w.writerow({k: c[k] for k in campos[:-1]} | {"elegida": elegidas[c["id"]] is c})

    ids = sorted(elegidas)
    faltan = [i for i in range(1, max(ids) + 1) if i not in elegidas] if ids else []
    cargadas = [c["id"] for c in elegidas.values() if not c["limpia"]]
    print(f"{len(corridas)} corridas vistas · {len(elegidas)} escenarios en {destino}")
    print(f"  limpios: {len(elegidas) - len(cargadas)} · cargados (sin alternativa limpia): {len(cargadas)}"
          + (f" → {sorted(cargadas)}" if cargadas else ""))
    print(f"  faltan: {faltan if faltan else 'ninguno'}")
    print(f"  filas: bitácora {len(bit_f)} · dataset {len(ds_f)} handovers")


if __name__ == "__main__":
    main()
