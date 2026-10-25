# MRO con ML sobre LTE emulada — Grupo 11 (Comunicaciones Móviles, UNMSM 2026-II)

Optimización del handover (A3: offset, histéresis, TTT) con aprendizaje automático sobre una red LTE multicelda
emulada en software: **srsRAN 4G 23.11** (srsENB + srsUE, radios ZeroMQ) + **Open5GS 2.8** (EPC) + un broker
**GNU Radio** headless que combina 3 celdas (2 eNB) con ganancias controladas por XML-RPC.

> **Equipo: empezar por [`HANDOFF.md`](HANDOFF.md)** (estado, instalación, reglas y reparto).
>
> Bitácora técnica, decisiones y problemas: `docs/bitacora.md`. Versiones exactas: `docs/versiones.md`.

## Estructura

| Carpeta | Contenido |
|---|---|
| `scripts/` | instalación (`setup_*.sh`), compilación, ejecución de corridas (`run_*.sh`, `lib_srsran.sh`), limpieza |
| `configs/` | configs de srsRAN (`enb.conf`, `sib.conf`, `rb.conf`, `ue.conf`, plantillas `rr_*.conf.tmpl`), MME, plan del barrido |
| `broker/` | `handover_broker.py`: broker ZMQ headless con XML-RPC |
| `orchestrator/` | `trajectory.py` (canal y trayectorias), `play_trajectory.py`, `gen_rr.py`, `sweep.py`, `budget.py` |
| `analysis/` | `parse_kpi.py` (KPI de MRO), `ci_table.py`, resúmenes, ML (Fase 6) |
| `data/`, `results/` | dataset consolidado y resultados |
| `runs/` | salidas crudas por corrida (no versionado) |

## Reproducir en otra laptop (Ubuntu 22.04/24.04, ≥ 4 núcleos con AVX2, ≥ 16 GB)

```bash
git clone <repo> ~/mro-lte && cd ~/mro-lte
bash scripts/check_hw.sh                                   # Fase 0: verificar el equipo
sudo bash scripts/setup_deps.sh                            # apt: toolchain, libs, GNU Radio, MongoDB repo, Open5GS PPA
bash scripts/mongo_docker.sh                               # MongoDB 7.0 en Docker (8.0 no arranca con kernel >= 6.19)
sudo bash scripts/setup_open5gs.sh                         # MME: PLMN 001-01, TAC 7; deshabilita mongod nativo
bash scripts/add_subscriber.sh                             # USIM de prueba en el HSS
bash scripts/build_srsran.sh                               # srsRAN 23.11 con ZMQ (-DENABLE_WERROR=OFF)
bash scripts/setup_python.sh                               # .venv (Python >= 3.12; en 22.04 usa uv)
sudo bash scripts/setup_sudo_window.sh                     # opcional: ventana sudo compartida (15 min)
powerprofilesctl set performance                           # recomendado durante las corridas
```

Si el kernel es < 6.19, MongoDB 8.0 nativo también sirve (entonces se puede omitir `mongo_docker.sh` y no deshabilitar `mongod`).

## Pruebas por fase

```bash
sudo bash scripts/run_baseline.sh                          # Fase 2: 1 celda, ping + iperf3 -> runs/baseline
.venv/bin/python analysis/summarize_baseline.py
sudo bash scripts/run_ho_test.sh intra                     # Fase 3: HO intra-eNB (C1->C2)
sudo bash scripts/run_ho_test.sh s1                        # Fase 3: HO intra + S1 (C1->C2->C3)
python3 analysis/ho_check.py runs/ho_s1
sudo env SPEED=60 SEED=1 CROSSINGS=3 RUN=runs/pilot_60 bash scripts/run_traj.sh   # Fase 4: una trayectoria
.venv/bin/python analysis/parse_kpi.py runs/pilot_60
```

## Barrido (Fase 5)

```bash
.venv/bin/python orchestrator/sweep.py --plan full --dry-run     # lista y duración (~17 h)
tmux new -s sweep 'sudo .venv/bin/python orchestrator/sweep.py --plan full 2>&1 | tee runs/sweep_stdout.txt'
# reanudable: si se corta, relanzar el mismo comando (salta las corridas con done.flag)
sudo bash scripts/cleanup.sh                                     # si algo quedó colgado
.venv/bin/python analysis/parse_kpi.py --collect runs/sweep --out data/dataset.csv --edges-out data/dataset_edges.csv --events-out data/dataset_events.csv
.venv/bin/python analysis/ci_table.py data/dataset.csv
.venv/bin/python analysis/figs_barrido.py                       # figuras (results/figs) y results/zonas_margen.csv
bash scripts/decode_a3.sh runs/sweep/<corrida>/enb1_mac.pcap     # A3 emitido por el aire (measConfig)
```

## Convenciones importantes

- `a3_offset` y `hysteresis` del `rr.conf` van en **pasos de 0,5 dB** (36.331). `gen_rr.py` recibe dB reales y convierte.
  La configuración por defecto de srsRAN (`a3_offset = 6`) equivale a **3 dB**.
- Celdas: C1 = PCI 1 y C2 = PCI 6 (eNB1 0x19B), C3 = PCI 11 (eNB2 0x19C). EARFCN 3350, 25 PRB, TAC 7.
- Nunca usar `pkill -f <patrón>` en una línea de comandos que contenga el mismo patrón (se mata a sí misma).
  Para limpiar, usar `scripts/cleanup.sh`.
