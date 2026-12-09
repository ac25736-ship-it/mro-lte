#!/usr/bin/env python3
"""Integra Dashboard_Handover_ML_G11.html (página única, datos embebidos) al servidor de la demo.

    python3 construir_dashboard.py [ruta/al/Dashboard_Handover_ML_G11.html]

Parte el HTML en piezas que el servidor sirve por separado y que el navegador puede cachear:
    static/vendor/chart.umd.js         Chart.js (tal cual venía embebido)
    static/dashboard/datos.js          const D = {...}   (datos de la evidencia, sin cambios)
    static/dashboard/app.js            el código del dashboard (sin cambios)
    static/dashboard.html              el marcado + <script src> + dashboard/vivo.js
dashboard/vivo.js (escrito a mano, no lo toca este script) conecta las pestañas con el servidor:
la de "Demo en vivo" pasa a ser el repositorio de corridas (/api/historial), etc.
Si el dashboard se regenera, basta volver a correr este script.
"""
import json
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ST = AQUI / "static"
ORIG = Path(sys.argv[1]) if len(sys.argv) > 1 else ST / "dashboard" / "Dashboard_Handover_ML_G11.original.html"

t = ORIG.read_text(encoding="utf-8")
bloques = list(re.finditer(r"<script>(.*?)</script>", t, re.S))
chart = next(b for b in bloques if "Chart.js v" in b.group(1)[:300])
datos = next(b for b in bloques if b.group(1).lstrip().startswith("const D="))
app = next(b for b in bloques if b not in (chart, datos) and "const TABS" in b.group(1))

D = json.loads(re.match(r"\s*const D=(\{.*\});?\s*$", datos.group(1), re.S).group(1))   # valida que sea JSON

(ST / "vendor").mkdir(exist_ok=True)
(ST / "dashboard").mkdir(exist_ok=True)
(ST / "vendor" / "chart.umd.js").write_text(chart.group(1), encoding="utf-8")
(ST / "dashboard" / "datos.js").write_text("const D=" + json.dumps(D, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                           encoding="utf-8")
(ST / "dashboard" / "app.js").write_text(app.group(1), encoding="utf-8")

html = t
for b, src in sorted(((chart, "/static/vendor/chart.umd.js"), (datos, "/static/dashboard/datos.js"),
                      (app, "/static/dashboard/app.js")), key=lambda x: -x[0].start()):
    extra = '\n<script src="/static/dashboard/vivo.js"></script>' if b is app else ""
    html = html[:b.start()] + f'<script src="{src}"></script>' + extra + html[b.end():]
html = html.replace("<title>Handover LTE + ML · Grupo 11 · Dashboard de resultados</title>",
                    "<title>Resultados · demo handover G11</title>")
(ST / "dashboard.html").write_text(html, encoding="utf-8")

for f in ("vendor/chart.umd.js", "dashboard/datos.js", "dashboard/app.js", "dashboard.html"):
    print(f"{f:24s} {(ST / f).stat().st_size / 1024:8.1f} KB")
print(f"datos: {', '.join(D)} · hist embebido {len(D.get('hist', []))} corridas (en el servidor se reemplaza por /api/historial)")
