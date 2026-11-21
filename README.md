# MRO con ML sobre LTE emulada · Grupo 11 (Comunicaciones Móviles, UNMSM 2026-II)

Optimización del handover LTE (A3: offset, histéresis, TTT) con machine learning sobre srsRAN 4G + ZeroMQ +
broker GNU Radio + Open5GS / srsEPC.

**Empezar por [`NOTAS.md`](NOTAS.md)** (estado, estructura, trampas conocidas) y luego
[`docs/SIGUIENTES_PASOS.md`](docs/SIGUIENTES_PASOS.md).

| Carpeta | Contenido |
|---|---|
| `docs/` | informe técnico v4, guías de traspaso y demo, plan nativo, siguientes pasos |
| `codigo/sweep/` | orquestador del banco, parser de HO, medición de carga y margen |
| `codigo/ml/` | armado del dataset y entrenamiento (RF: 88,9 % accuracy, AUC 0,968) |
| `codigo/demo_vivo/` | servidor de la demo (:8000), páginas web y modelo entrenado |
| `datos/` | corridas de la VM, barrido intra nativo, corridas de la demo |
| `drivetest/` | drive test G-NetTrack (7 recorridos) + cobertura Bitel B66: crudos, curados, `limpiar.py` |
| `capturas/` | capturas de las páginas de la demo |

La versión anterior del repo (banco de 3 celdas, estado al 25/10/2026) está en el historial: commit `54530e8`.
