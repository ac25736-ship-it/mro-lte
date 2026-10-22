# Manifiesto de reproducibilidad — barrido v1 (Fase 5, plan B3)

Tag git: `barrido-v1` (commit `c714b43`; el historial se reescribió el 2026-10-21 para quitar `.ctxt`, ver la tabla de
equivalencias en `docs/bitacora.md`). El código de orquestación con el que se generaron los datos es el commit `8171cc3`. El tag
agrega solo análisis y documentación; el parser cambió después del barrido (ver bitácora del 2026-10-21) y se vuelve a
correr sobre los logs crudos.

## Ejecución

| Dato | Valor |
|---|---|
| Plan | `full` (B3) de `configs/sweep_plan.yaml` |
| Corridas | 192/192 OK al primer intento, 0 reintentos (`runs/sweep/sweep_log.jsonl`) |
| Inicio / pausa / fin | 2026-10-20 09:50 / 21:51 (149 hechas) / reanudado 2026-10-21 07:02, fin 10:27 |
| Duración efectiva | 15,36 h (suma de `timing.json`: arranque + trayectoria + apagado); trayectoria 14,08 h |
| Duración por corrida | 3 km/h ≈ 400 s, 30 km/h ≈ 257 s, 60 km/h ≈ 212 s |
| Retrasos del reproductor | 0 pasos con > 20 ms de retraso (`play.json`, `late_steps`) |

## Software

| Componente | Versión / hash |
|---|---|
| srsRAN 4G | `release_23_11`, commit `eea87b1d893ae58e0b08bc381730c502024ae71f` |
| Build srsRAN | Release, `-DENABLE_WERROR=OFF` (GCC 13), ISA nativa (AVX2) |
| Binario `srsue` | sha256 `2f513e78a3e9a0888d331bd50cafc62982772e80473adb4b5a538d22b6be23d8` (2026-10-20 00:10, con los 2 parches) |
| Binario `srsenb` | sha256 `f3a7c8bb9cc5e81287612410e9e638f15d29a06cf2a259c35e673bca15d44dec` (sin parches) |
| Open5GS | 2.8.0~noble5 (PPA) |
| MongoDB | 7.0.45 en Docker (`mongo:7.0`, digest en `docs/versiones.md`) |
| GNU Radio | 3.10.9.2 (broker) |
| SO | Ubuntu 24.04.3, kernel 7.0.0-30-generic |
| Resto | `docs/versiones.md`, `requirements.lock` |

## Parches y desvíos respecto del código original

| Parche | Archivo | sha256 | Efecto |
|---|---|---|---|
| `-Werror` | (CMake, sin tocar el código) | — | `-DENABLE_WERROR=OFF`: los avisos de GCC 13 no detienen el build |
| Tiempo de vida de vecinas | `patches/srsue_neighbour_timeout.patch` | `bc9d4ed7…a927fb` | `neighbour_timeout_ms` 5000 → 400 ms (`rrc_cell.h`) |
| Sincronización con SINR a plena carga | `patches/srsue_insync_fullload_sinr.patch` | `5e1b40a3…c29575` | in/out-of-sync con min(SNR, SINR con vecinas a plena carga) frente a `--phy.in_sync_snr_db_th = −8` |

Se verificó con `git apply --check -R` que ambos parches están aplicados en `third_party/srsRAN_4G`, y que las fuentes
parcheadas son anteriores al binario `srsue`. Los aplica de forma idempotente `scripts/build_srsran.sh`.

## Configuración base (sha256)

| Archivo | sha256 |
|---|---|
| `configs/srsran/enb.conf` | `3d9b0f542744c79057a0c6da34977f2463e1c4c09fe985e137de616975ecf3cc` |
| `configs/srsran/sib.conf` | `fc0e2a0c0a59c183cfe02588ba3147c5e5bbd3699e6a7042f9b3ec8b4585de07` |
| `configs/srsran/rb.conf` | `5964b3011286730e294f75b913dd2b827773c50500c606b92d9c5664d559f976` |
| `configs/srsran/ue.conf` | `629ed9a5068133ebb37d0e5fb942798dff96b5c4d5434abdf62b63eac9e6db6c` |
| `configs/srsran/rr_enb1.conf.tmpl` | `263584ab3daeb5bc614318087dac3e2419f09bdb53fe71319d8c6eaa9e718a7f` |
| `configs/srsran/rr_enb2.conf.tmpl` | `4b5cd9d6e08b7ea26346982376eada17e25479f3e4ed526b43df847d4e4a585c` |
| `configs/sweep_plan.yaml` | `388ddd3915f5070fbd0a3a92fa02df68388a27f489fceaacb8f19e76fa6a962d` |

Los `rr_enb*.conf` de cada corrida se generan con `orchestrator/gen_rr.py` a partir de las plantillas y quedan en
`runs/sweep/<corrida>/`.

## Radio y red

| Celda | eNB (ID, IP S1) | cell_id | PCI | root_seq_idx | EARFCN DL | Vecinas declaradas |
|---|---|---|---|---|---|---|
| C1 | eNB1 0x19B, 127.0.1.1 | 0x01 | 1 | 204 | 3350 | C2 (automática, intra), C3 (S1) |
| C2 | eNB1 0x19B, 127.0.1.1 | 0x02 | 6 | 264 | 3350 | C1 (automática, intra), C3 (S1) |
| C3 | eNB2 0x19C, 127.0.1.2 | 0x03 | 11 | 324 | 3350 | C1, C2 (S1) |

- 25 PRB (5 MHz), TAC 7, PLMN 001-01. MME en 127.0.0.2.
- **Temporizadores RLF** (`sib.conf`): T310 = 200 ms, N310 = 1, T311 = 10 s, N311 = 1, T301 = 100 ms, T300 = 2 s.
  T304 = 2 s (valor de srsENB).
- **Evento A3:** offset ∈ {0, 2, 4, 6} dB, hys ∈ {0, 1, 2, 3} dB, TTT ∈ {128, 256, 480, 640} ms. `gen_rr.py` escribe
  el IE en pasos de 0,5 dB (×2). Verificado por el aire con `scripts/decode_a3.sh` (ver bitácora del 2026-10-21).
  srsENB no tiene valor por defecto: copia el número del rr.conf directamente al IE (`enb_cfg_parser.cc:1387, 1436`). El
  `rr.conf.example` de srsRAN (`a3_offset = 6`, `hysteresis = 0`, `time_to_trigger = 480`) equivale a **3 dB / 0 dB /
  480 ms**, que es el `DEF` de la validación (fuera de la grilla).
- **Filtro L3:** k = 4 (srsENB por defecto). Disparo por RSRP.

## Canal y trayectorias

- Pérdidas TR 36.814 (128,1 + 37,6·log10 d_km), ISD = 1 km.
- Sombreado σ = 6 dB, d_corr = 50 m, correlación entre sitios ρ = 0,5. Sin fast fading.
- El broker mantiene la potencia total constante; las ganancias se actualizan cada 20 ms.
- Interferencia: modo `ue` (parche de SINR a plena carga), Qout = −8 dB.
- Ventanas: 3 km/h ±150 m (1 borde intra); 30 km/h ±200 m y 60 km/h ±500 m (3 bordes: intra, S1, S1). Tránsito a
  60 km/h.
- **Semillas de entrenamiento** (CRN, una por velocidad): 3 km/h → 11, 30 km/h → 12, 60 km/h → 13.
  **Validación** (reservadas): 1001–1005.

## Equipo

- Intel Core i3-12100F: 4 núcleos y 8 hilos, AVX2, solo núcleos P.
- 31 GiB de RAM.
- Máquina física de escritorio, perfil de energía `performance`.

## Determinismo

Se repitieron 2 combinaciones con la misma semilla (`v30_o0_h0_t128_s12` y `v30_o6_h3_t640_s12`, en `runs/determinismo/`).
Las entradas (trayectoria y rr.conf) son idénticas bit a bit. **La salida no es bit a bit idéntica**, porque la
emulación corre en tiempo real:
- los instantes de los eventos varían −40 a +66 ms;
- el hueco de ping varía hasta ~20 ms por evento.

La secuencia de eventos y todos los KPI de conteo (HO, fallos y su clase, PP con T = 1/2/5 s) coincidieron. Detalle
en `docs/bitacora.md`.
