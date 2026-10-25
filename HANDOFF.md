# HANDOFF — estado del proyecto y cómo trabajar (Grupo 11)

Para Johan y Daniel. Leer esto primero; el detalle está en `docs/bitacora.md` y `docs/plan_validacion.md`.

## 1. Estado actual (2026-10-25)

**Validado (Fase 6, tag `validacion-resultados`):**
- Análisis preregistrado de la validación (220 corridas, semillas 1001–1010): **H1, H2 y H3 se cumplen**.
  Ver `results/validacion_resumen.txt` y `results/figs/validacion_diferencias.png`.
- Métricas secundarias (HO/borde, interrupción por borde con IC bootstrap por semilla): **solo descriptivas**,
  agregadas después del preregistro. No cambian H1–H3. Archivos: `results/validacion_secundarias.csv` y
  `results/figs/validacion_secundarias.png`.

**Preregistrado, todavía sin correr:**
- Replicación confirmatoria de ML-robusto frente a DEF: `docs/plan_validacion.md` §10, semillas 2001–2010, 80 corridas.
  Las configuraciones y el análisis (`configs/replicacion_configs.yaml` y `analysis/replicacion.py`) están congelados
  con el tag `replicacion-congelada`.
- Peatón en el borde (§9.1, solo descriptivo): 30 corridas, en el mismo plan y después de la replicación. La corrida
  corta de prueba (`pb03_o3_h0_t480_s3001`) salió bien: 6/6 HO, 0 RLF, 0 pasos atrasados.

**Falta:**
- Sesión larga: `sweep.py --plan replicacion`, 110 corridas ≈ **9,1 h** (replicación 6,2 h + peatón 2,9 h). La corre
  y supervisa Alex en su laptop.
- Open5GS + HO por S1 con dos eNB, documentado para el informe.
- Informe del E3 (incluye validación, secundarias, replicación y limitaciones).

**Decisión pendiente sobre R1:** falta fijar cómo se interpretan las especificaciones de R1 (las 3 combinaciones de
w y T_pp × 4 velocidades = 12 condiciones de §10). **Se decide antes de lanzar la sesión larga** y se registra en
`docs/bitacora.md`, **sin editar §10**. Hasta entonces no se lanza nada.

## 2. Instalación

### (a) Solo análisis (cualquier Linux o macOS; no hace falta srsRAN)

Hace falta **Python ≥ 3.12** (numpy 2.5 y scipy 1.18 lo exigen). Ubuntu 22.04 trae 3.10: en ese caso
`setup_python.sh` usa [uv](https://docs.astral.sh/uv/), que baja su propio Python 3.12.

```bash
git clone git@github.com:ac25736-ship-it/mro-lte.git ~/mro-lte && cd ~/mro-lte
# solo si python3 --version < 3.12 y no hay uv:
curl -LsSf https://astral.sh/uv/install.sh | sh
bash scripts/setup_python.sh                      # .venv con las versiones fijadas de requirements.txt
.venv/bin/python analysis/validacion.py           # regenera results/validacion_* idénticos (~35 s)
```

Todo lo que el análisis necesita (`data/*.csv`, `results/`, `configs/`) está en git. Las corridas crudas (`runs/`)
no hacen falta para analizar.

### (b) Correr srsRAN (Ubuntu 22.04)

Seguir el `README.md` (de `check_hw.sh` a `setup_python.sh`). Diferencias con la laptop de Alex (Ubuntu 24.04,
kernel 7.0):
- **`-Werror`:** el problema era solo de GCC 13. En 22.04 (GCC 11) no aparece; `build_srsran.sh` igual compila con
  `-DENABLE_WERROR=OFF`, que no molesta.
- **SCTP:** con el kernel normal de 22.04 basta el módulo `sctp` (`setup_deps.sh` lo carga). **No hace falta ningún
  shim SCTP ni LD_PRELOAD.**
- **MongoDB:** con kernel < 6.19 sirve MongoDB nativo; se puede omitir `mongo_docker.sh`.
- El broker usa el `python3` del sistema (GNU Radio 3.10 por apt), no el `.venv`.

## 3. Mapa del repo

| Ruta | Qué hay |
|---|---|
| `scripts/` | Instalación (`setup_*.sh`, `build_srsran.sh`), corridas (`run_traj.sh`, `run_ho_test.sh`, `run_baseline.sh`, `lib_srsran.sh`), `cleanup.sh` si algo queda colgado, decodificación de pcap |
| `configs/` | srsRAN (`srsran/`), MME (`open5gs/`), plan del barrido (`sweep_plan.yaml`), configuraciones de validación y replicación (**congeladas**) |
| `broker/handover_broker.py` | Broker ZMQ de GNU Radio que combina las 3 celdas; ganancias por XML-RPC |
| `orchestrator/` | `trajectory.py` (canal y trayectorias), `play_trajectory.py`, `gen_rr.py` (rr.conf), `sweep.py` (barridos reanudables) |
| `analysis/parse_kpi.py` | KPI de MRO por corrida; `--collect` arma los CSV de `data/` |
| `analysis/validacion.py` | Análisis preregistrado de la validación (H1–H3) y secundarias |
| `analysis/replicacion.py` | Análisis de la replicación (R1/R2) y del peatón. **Congelado** |
| `analysis/ml_train.py`, `ml_robusto.py`, `mro_rule.py` | ML (GB monótono), ML-robusto, regla MRO de referencia |
| `data/` | CSV consolidados (barrido v1, validación). Diccionario en `docs/diccionario_datos.md` |
| `results/` | Tablas, resúmenes y figuras (`results/figs/`) |
| `docs/` | `bitacora.md` (decisiones, día a día), `plan_validacion.md` (preregistro), `versiones.md`, `resumen_presentacion.md` |
| `patches/` | Parches de srsUE aplicados (ver `patches/README.md`) |
| `runs/` | Salidas crudas por corrida (**no versionado**) |

## 4. Reglas

- **No tocar** `docs/plan_validacion.md` §10, `analysis/replicacion.py`, `configs/replicacion_configs.yaml`
  (sección `replicacion`) ni los tags. `sweep.py` se niega a correr si la sección congelada difiere del tag.
  Para verificar que los tags no se movieron:
  ```bash
  git rev-parse validacion-resultados^{commit}   # 82a6f9d48ee73617e0e4c95bbdfbfce8aee4c8a3
  git rev-parse replicacion-congelada^{commit}   # e0ce0aadbef9ae8ceb036a4d2d9a2ef675905ef4
  ```
- **No escribir en `runs/replicacion`** (es de la sesión larga) ni en `runs/validation` o `runs/sweep`.
- Corridas propias en otra carpeta: `sudo env ... RUN=runs/johan/<nombre> bash scripts/run_traj.sh`.
- Trabajar en ramas propias (`johan/...`, `daniel/...`) y entrar a `main` **solo por pull request**. Nada de
  `push --force`, y nunca mover ni borrar tags. (El repo es privado y en plan Free, así que GitHub no lo impide
  técnicamente: es un acuerdo del grupo.)
- Decisiones y problemas nuevos van a `docs/bitacora.md`, con fecha.

## 5. Reparto sugerido

- **Johan:** Open5GS + HO por S1 con dos eNB (`run_ho_test.sh s1`, `analysis/ho_check.py`), documentado para el
  informe.
- **Daniel:** pasar la validación y las secundarias al informe y al manual, incluida la limitación de R2 a 3 km/h
  (§10, "Limitaciones declaradas"). Revisar `analysis/replicacion.py` (leerlo, sin modificarlo; las observaciones
  van a un issue o a la bitácora).
- **Alex:** supervisar la sesión larga (replicación + peatón) y el video del prototipo.

## 6. Datos que no están en git

- `runs/` (≈ 6,6 GB: corridas crudas con pcap y logs de srsRAN; `runs/sweep` y `runs/validation` ≈ 3 GB cada una)
  está solo en la laptop de Alex. **No hace falta para trabajar:** los CSV de `data/` salen de ahí y se verificó que
  `parse_kpi.py --collect runs/validation` los reproduce idénticos.
- `runs/ml_boot_por_tipo.npz` es una caché de `validacion.py`; se regenera sola.
- Respaldo en Drive (si se sube): <LINK_DRIVE>
