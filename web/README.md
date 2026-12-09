# Web: Predictor de handover MRO, demo en vivo y controlador · G11 (08/12/2026)

`web/servidor.py`: Python stdlib (http.server + SSE) + scikit-learn, en `http://localhost:8000`.
Corre como servicio de usuario `g11-demo` ([`banco/sistema/g11-demo.service`](../banco/sistema/g11-demo.service); `systemctl --user restart g11-demo`). Si el servicio está activo, no lanzarlo a mano: choca en :8000.
Lo que necesita root lo pide con `sudo -n` (reglas `/etc/sudoers.d/99-g11*` (plantilla en [`banco/sistema/99-g11.sudoers.ejemplo`](../banco/sistema/99-g11.sudoers.ejemplo))): orquestador, taskset, cpupower, g11-ue-carga.

## Páginas (barra de arriba en todas)
| Página | Ruta | Qué muestra |
|---|---|---|
| En vivo | `/` | Lanza una corrida real del banco (presets + A3/hys/TTT/carga), sigue los logs por SSE, sella P(HO) al final del calentamiento y compara con lo medido. Botón **Controlador MRO** (`/?ctrl=media`). |
| Replay | `/replay?run=ID&vel=1\|2\|4` | Reproduce una corrida guardada desde su `eventos.jsonl`. |
| Predictor | `/predictor` | P(HO) del mismo RF para cualquier umbral/TTT/RRC/velocidad (sin lanzar el banco). |
| Arquitectura | `/arquitectura` | Diagrama del proyecto: gemelo + drive test → modelos → servidor + controlador → banco srsRAN/ZeroMQ/Open5GS. |
| **Resultados** | `/dashboard` | Dashboard interactivo con todos los resultados (abajo). |

## APIs
| Método · ruta | Para qué |
|---|---|
| `POST /api/corrida` | `{a3_db, hys_db, ttt_ms, carga, modo}` lanza una corrida; con `{"controlador":{"run_origen":ID}}` la lanza el controlador (rehace la decisión, 409 si no coincide). |
| `POST /api/cancelar` | Detiene la corrida en curso. |
| `GET /api/stream` | Eventos SSE de la corrida en curso. |
| `GET /api/estado` | Si hay corrida en curso, datos del modelo, niveles de carga, RAM, temperatura y Open5GS. |
| `GET /api/historial[?formato=tabla]` | Corridas guardadas (tabla = una fila plana por corrida, mismas columnas que `historial_corridas.csv`). |
| `GET /api/resumen?run=ID` · `/api/eventos?run=ID` · `/api/descargar?run=ID` | `resumen.json`, `eventos.jsonl`, zip de la carpeta de la corrida. |
| `POST /api/predecir` | `{umbral_db, ttt_ms, rrc_ms, vel, escalones}` → P(HO). |
| `GET /controlador?carga=…&vel=medio` | Decisión del controlador MRO: RRC de la última corrida válida con esa carga → `modelo_ml2_mro` en las 32 configs lanzables → top 5 + default. |
| `GET /static/…` | Archivos estáticos (gzip). |

Datos en disco: `runs/AAAAMMDD_HHMMSS/` (`resumen.json`, `eventos.jsonl`, `banco/` con logs) y `historial_corridas.csv` (se regenera al cerrar cada corrida).
Modelos: `modelo_rf.joblib` (P(HO), predicción sellada) y `ml/ml2/modelo_ml2_mro.joblib` (controlador, vía `controlador/agente.py`; se genera con `ml/ml2/final_ml2.py`).

## Pestaña Resultados (`/dashboard`)
Origen: `static/dashboard/Dashboard_Handover_ML_G11.original.html`, partido por `construir_dashboard.py` en `static/dashboard.html`,
`static/dashboard/{datos,app}.js`, `static/vendor/chart.umd.js`. `static/dashboard/vivo.js` lo conecta con el servidor
(estado del banco arriba a la derecha, decisión del controlador en vivo, repositorio de corridas). Cada pestaña tiene enlace propio.

| Pestaña | Enlace | Contenido |
|---|---|---|
| Resumen | `#s-res` | Flujo gemelo → reales + gemelo → explorador → controlador → demo; cifras clave; **la regla física** (TTT efectivo = TTT × intervalo del RRC); importancia de features del RF. |
| Gemelo digital | `#s-gem` | Acuerdo gemelo vs banco real por fuente (¿hubo HO?, 95,1 % en 345 con carga medida); retraso de la vecina con carga (92 corridas). |
| Modelo ML | `#s-ml` | Los modelos del proyecto (RF 500, leaf 3); acierto dejando cada fuente fuera; peso α del gemelo; matriz de confusión de la clase MRO (α = 0,25); métricas; tabla de los experimentos E0–E6. |
| Explorador | `#s-exp` | Elegir escenario, RRC, régimen, histéresis → mapa de P(correcto) de las 280 configs × 150 contextos del gemelo, configuración elegida y comparación de las 4 políticas. |
| Controlador MRO | `#s-ctl` | **Decisión actual del servidor** (sin carga / media / alta): top 5 + default, RRC usado, TTT efectivo, botón "Lanzar esta decisión en la demo" (`/?ctrl=…`). Gemelo: P(correcto) por carga y por movimiento (default 0,35 · mejor fija 0,55 · controlador 0,64 · oráculo 0,73). srsRAN real fase 4B: mapa 27 contextos × 3 políticas (56 / 52 / 37 % correctos). Fase 4: 20 corridas con trazas del drive test, clase real vs gemelo. |
| Demo en vivo | `#s-demo` | **Repositorio de corridas** del servidor (en vivo desde `/api/historial?formato=tabla`, se refresca al terminar una corrida). Tarjetas: 53 completas, 51/53 predicciones acertadas, default 3/0/480 con carga media 0/10 con HO, TTT 128 con carga media 12/12 (3/3 del controlador). Gráficos: P(HO) sellada vs RRC; default vs controlador con carga media. Tabla con filtros (carga, origen, califica), exportar CSV, y por fila: replay, json y zip. |

Capturas: [`docs/img/`](../docs/img/) (`web_01…04`, `dash_01`, `dash_03`, `dash_05`). Cifras al 08/12/2026 20:30.

## Rutas en el repositorio
| Variable | Por defecto | Para qué |
|---|---|---|
| `G11_SWEEP` | `sweep/` | orquestador que se lanza con `sudo -n` (la regla sudo debe permitir esa ruta exacta) |
| `G11_AGENTE` | `controlador/` | `agente.py` y `datos/tabla_gemelo.csv` del controlador |
| `G11_ML2` | `ml/ml2/` | `modelo_ml2_mro.joblib` (vía `agente.py`) |

Salidas locales que no se versionan: `runs/`, `historial_corridas.csv` (se regenera), `servidor.log`, `ff_demo/`
(perfil de Firefox que crea `abrir_demo.sh`). El historial de referencia está en `data/`.
