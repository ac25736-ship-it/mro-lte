# Contexto · Demo en vivo del predictor de handover (Grupo 11)

Resumen para retomar el trabajo en otro chat. Estado al 18/11/2026 (noche).
Proyecto: UNMSM · FIEE · Comunicaciones Móviles 2026-II · handover LTE con predicción ML.

## 1. Qué es

Una web local (`http://localhost:8000`) que lanza el **banco LTE real** en la laptop. El banco es srsRAN 4G + ZeroMQ + Open5GS, con handover S1 entre dos eNB.
- Al terminar el calentamiento, la web **sella la predicción** de un Random Forest, antes de que el UE empiece a moverse.
- Después el banco confirma o desmiente la predicción, y cada corrida queda en un historial.
- Nada se transmite al aire: todo va por ZeroMQ y no se usa el USRP.

- Máquina: HP 15-ef2xxx, Ryzen 5 5500U (6 núcleos / 12 hilos), 7,1 GB de RAM, sin swap, Ubuntu 22.04.5.
- Modelo: `RandomForestClassifier(n_estimators=500, min_samples_leaf=3)`. Se entrenó con **318 corridas de la VM** (VirtualBox sobre Windows) y CV 5×10 dio exactitud 88,9 % y AUC 0,968.
  - Features: umbral efectivo (a3+hys), log₂ TTT, velocidad, perfil e **intervalo del RRC** (la carga del UE).
  - Etiqueta: hubo handover (sí/no).
- Hallazgo central: el TTT efectivo ≈ TTT × intervalo del RRC. Con más de ~6,7 s no hay handover.
  - La causa es que srsUE cuenta el TTT en evaluaciones, no en tiempo real (`nof_tti_enter`, `srsue/src/stack/rrc/rrc_meas.cc:1625`).
  - Sin la feature de carga, el AUC cae a 0,60.

## 2. Resultados

- **45 corridas en el historial y 41/41 aciertos entre las que califican.** Detalle en `historial_corridas.csv`.
- Presets (perfil escalones, velocidad media, handover S1):

| Preset | Configuración | RRC | P sellada | HO medidos |
|---|---|---|---|---|
| Banco limpio | 3 dB · TTT 480 · sin carga | 1,07 ms | 99,3 % | 1 (correcto) |
| UE cargado | 3 dB · TTT 480 · carga alta | ≈ 49 ms | 7 % | 0 (tardío: A3 cumplida ~200 veces, 0 informes) |
| Defecto · media | 3 dB · TTT 480 · carga media | ≈ 24 ms | 27 % | 0 (tardío) |
| Política ML · media | 3 dB · **TTT 128** · carga media | ≈ 24 ms | 76 % | 1 (correcto) |
| Ping-pong | 1 dB · TTT 128 · sin carga | 1,07 ms | 99,6 % | 8 (ping-pong) |
| (no usar) Política ML · alta | 3 dB · TTT 128 · alta | ≈ 49 ms | 54 % | 0: con esa carga ni la política ML alcanza |

- Ensayos: madrugada del 18/11, 32/32 (`ensayo_final.json`). Noche, con el servidor como servicio: 5/5 (`ensayo_servicio.json`). Carga aplicada tras el attach: 3/3 (`ensayo_tras_attach.json`).
- 3 corridas (20261119_0242…0247, ids en UTC) están marcadas "no califica". En ellas el sello mezcló mediciones previas a la carga. Fue un error del servidor y ya está corregido.

## 3. Diferencias entre la VM y el nativo

- RRC sin carga: 2,1 ms en la VM y 1,07 ms en el nativo. El nativo queda por debajo del rango de entrenamiento (1,87–83 ms), así que es una extrapolación y la página lo avisa.
- Carga:
  - En la VM venía de Windows: no estaba controlada y el RRC variaba entre 3 y 83 ms.
  - En el nativo, srsUE corre en SCHED_FIFO y ninguna carga normal lo afecta. Para imitar la VM:
    1. la CPU se limita a 0,8 GHz;
    2. srsUE se fija a la CPU 5;
    3. sus hilos pasan a SCHED_OTHER dentro de un cgroup con `cpu.max` (media = 2000/25000 µs → RRC ≈ 24 ms; alta = 2000/50000 µs → RRC ≈ 49 ms).
  - Script: `/usr/local/sbin/g11-ue-carga`.
- Handover: en la VM era intra-eNB (srsEPC con un eNB de dos celdas); la demo usa S1 (Open5GS con dos eNB). En la VM, un mini-barrido de 16 escenarios dio 15/16 resultados iguales en los dos modos. S1 tarda 360 ms y el intra 218 ms.
- Lo más realista es el nativo sin carga: 1 evaluación por ms, como un módem real. La carga emula un UE que reacciona tarde.
- Barrido intra-eNB en el nativo (18/11, noche), con los mismos 16 escenarios: **16/16 iguales al S1 de la VM**. Frente a la VM intra solo difieren corridas que ya eran anómalas. Duración del handover en el nativo: intra 60 ms y S1 59 ms (en la VM, 218 y 360 ms): la diferencia venía de la virtualización. Detalle en `RESULTADO_INTRA_NATIVO.md` / `nativo_intra/`.

## 4. Cómo está hecho

- `servidor.py`: Python stdlib (http.server con SSE) y scikit-learn. Corre como **servicio systemd de usuario `g11-demo`** (`~/.config/systemd/user/g11-demo.service`).
  - Lanza `sudo -n orquestador.py --modo s1 --perfil escalones --solo ID --ganancias-vivo`.
  - Sigue los logs en vivo: `ue.log` (intervalo del RRC, eventA3, measurementReport), `enb*.log` (S1 HO) y `ganancias_vivo.csv`.
  - Sella P(HO) 1,5 s antes de que termine el calentamiento de 20 s.
  - Aplica y retira la carga.
  - Guarda `runs/AAAAMMDD_HHMMSS/{resumen.json, eventos.jsonl, banco/*.log.gz}`.
  - Opción `carga_desde`: con carga media se aplica tras el attach (ahorra ~70 s y da los mismos resultados); con carga alta se aplica desde el inicio.
- API:
  - `GET /api/estado`, `/api/historial`, `/api/eventos?run=ID`, `/api/stream` (SSE);
  - `POST /api/corrida {a3_db, hys_db, ttt_ms, carga, modo:"s1", carga_desde?}`, `/api/cancelar`, `/api/predecir {umbral_db, ttt_ms, rrc_ms, vel, escalones}`.
- Páginas (`static/`):
  - `index.html`: en vivo, más replay con `?run=ID&vel=1|2|4`;
  - `predictor.html`: el mismo RF con valores escritos a mano;
  - `arquitectura.html`.
- `entrenar.py`: entrena el modelo a partir de `vm_datos/g11/{tanda1,tanda2,rampa_limpia}` y produce `modelo_rf.joblib` y `modelo_meta.json`.
- `ensayo.py`: lanza presets por la API (`--cinco`, `--tras-attach`).
- `~/sweep/orquestador.py`: escribe `rr.conf` (A3, hys, TTT), lanza núcleo, eNB, broker GNU Radio (XML-RPC :8080, ganancias por celda) y UE en el netns `ue1`, y aplica el perfil de ganancias. `medir_carga.py` calcula el RRC.
- Stack: srsRAN 4G commit bef8680 (25 PRB, 5,76 Msps), Open5GS 2.8.0, MongoDB 8.0, UHD 4.1.

## 5. Archivos del zip

| Archivo | Qué es |
|---|---|
| `CONTEXTO_DEMO_G11.md` | este resumen |
| `historial_corridas.csv` | una fila por corrida real: configuración, P sellada, RRC, HO, acierto, clase MRO, duración, RAM, temperatura |
| `demo_vivo/GUIA_DEMO.md` | guía de la sustentación: preparación, guion, versión corta de ~7 min, qué hacer si algo falla, replay, OBS, resultados |
| `demo_vivo/servidor.py`, `entrenar.py`, `ensayo.py`, `abrir_demo.sh` | código |
| `demo_vivo/static/*.html` | las tres páginas |
| `demo_vivo/modelo_meta.json` | metadatos y validación del modelo (el `.joblib` no va en el zip) |
| `demo_vivo/ensayo_*.json / .log` | resultados de los ensayos |
| `demo_vivo/capturas/pag_*.png` | capturas de las páginas |
| `sweep/orquestador.py`, `medir_carga.py`, `parse_ho.py` | banco |
| `sistema/g11-ue-carga`, `sistema/g11-demo.service` | script de carga y servicio |
| `docs/PLAN_NATIVO_G11.md`, `docs/GUIA_TRASPASO_G11_handover_ML.md`, `docs/Proyecto_completo_handover_ML_Grupo11_v4.md` | plan de migración, traspaso desde la VM e informe completo |

## 6. Cuidados

- Mientras corre el banco, no tener ningún comando cuya línea contenga `srsue`, `srsenb`, `srsepc` o `intra_enb.py`. El orquestador hace `pkill -9 -f` con esas palabras.
- Las reglas NOPASSWD están en `/etc/sudoers.d/99-g11-{audit,carga,freq,cgroup}`. Hay que borrarlas después de la sustentación.
- No lanzar `python3 servidor.py` a mano, porque el servicio ya ocupa el puerto 8000. Para reiniciarlo: `systemctl --user restart g11-demo`.
