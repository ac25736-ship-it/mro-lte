# MRO con ML sobre LTE emulada — Resumen del proyecto (Grupo 11)

Comunicaciones Móviles, UNMSM 2026-II. Estado al **2026-10-21, 22:40**. Este archivo reúne todo lo hecho para armar una
presentación: el contexto, la arquitectura, cada fase con sus resultados y problemas, las decisiones, las limitaciones y
lo que falta. El detalle completo está en `docs/bitacora.md`.

> **Nota de corrección (E1/E2).** El E1 y el E2 decían que la configuración A3 de ejemplo de srsRAN usa un
> "offset de 6 dB". Es incorrecto: en `rr.conf`, `a3_offset = 6` son **6 pasos de 0,5 dB = 3 dB** (IE `a3-Offset`
> de TS 36.331). srsENB copia el número sin convertir y srsUE aplica `Off = 0,5 · a3_offset`. Se verificó por el aire
> (un rr.conf con 6 emite a3-Offset = 3 dB). El valor por defecto real es **3 dB / Hys 0 dB / TTT 480 ms**.

---

## 1. Objetivo

Optimizar los parámetros del **evento A3** de handover (offset, histéresis y TTT) con **aprendizaje automático**
(MRO, Mobility Robustness Optimization), sobre una red LTE multicelda **emulada en software con pila real**, y no solo
con un modelo numérico como en el E2.

- **Función objetivo (Fase 6):** J = HOF + w·PP, donde HOF es la tasa de fallos de HO (tardío, prematuro o a celda
  equivocada) y PP la tasa de ping-pong.
- **Comparación:** la configuración aprendida frente a la configuración por defecto de srsRAN y frente a reglas fijas.
- **Escenarios:** 3 velocidades: peatón (3 km/h), vehículo (30 km/h) y vehículo rápido o metro (60 km/h).

## 2. Arquitectura (todo en una sola PC)

```
 srsUE (netns ue1) ──ZMQ── broker GNU Radio ──ZMQ── srsENB 1 (eNB 0x19B): C1 (PCI 1), C2 (PCI 6)
                          (suma 3 celdas con          srsENB 2 (eNB 0x19C): C3 (PCI 11)
                           ganancias por XML-RPC)            │ S1 (SCTP/GTP-U)
                                 ▲                      Open5GS 2.8 (EPC: MME, HSS, SGW, PGW)
                     play_trajectory.py                 MongoDB 7 (Docker)
                     (canal TR 36.814 + sombreado,
                      actualiza ganancias cada 20 ms)
```

- **Pila:** srsRAN 4G 23.11 (eNB y UE reales, radios ZeroMQ), Open5GS 2.8.0 y GNU Radio 3.10.9 sin interfaz gráfica.
- **Celdas:** EARFCN 3350, 25 PRB (5 MHz), TAC 7, PLMN 001-01. Hay **HO intra-eNB** (C1→C2) y **HO por S1**
  (C2→C3 y C3→C1).
- **Equipo:** i3-12100F (4 núcleos y 8 hilos, AVX2), 31 GiB de RAM, Ubuntu 24.04.3 con kernel 7.0. Se controla a
  distancia por AnyDesk.
- **Código propio:**
  - `broker/handover_broker.py`: broker ZMQ con XML-RPC.
  - `orchestrator/`: canal y trayectorias, generación de `rr.conf`, barrido reanudable y presupuesto de tiempo.
  - `analysis/`: parser de KPI de MRO, intervalos de confianza y el ML (Fase 6).
  - `scripts/`: instalación, corridas y limpieza.
  - `patches/`: 2 parches a srsUE.

## 3. Fases y resultados

### Fase 0: verificación del equipo (veredicto 🟢 apto)
- Cumple todos los criterios: ≥ 4 núcleos, AVX2, ≥ 16 GB de RAM, disco y SCTP.
- **Riesgo resuelto:** GCC 13 hace fallar a srsRAN 23.11 por `-Werror`. Se compila con `-DENABLE_WERROR=OFF`, sin
  tocar el código.

### Fase 1: instalación
- **Problema:** MongoDB 8.0 no arranca con un kernel ≥ 6.19 (incompatibilidad de TCMalloc con `rseq`, SERVER-121912).
  Sin la base de datos, el HSS y el PCRF quedan en bucle de reinicio.
  **Solución:** MongoDB **7.0 en Docker**.
- Se registró un suscriptor de prueba (IMSI 001010123456780, Milenage, APN `internet`). Las versiones exactas están en
  `docs/versiones.md`.

### Fase 2: línea base con 1 celda

| KPI | Fase 2 (emulado) | E2 |
|---|---|---|
| DL TCP | **16,81 Mbit/s** (92 % del pico de 18,3) | 16,0 |
| UL TCP | 8,94 Mbit/s | — |
| RTT medio | 31,9 ms | 29,0 |
| Attach | 12,5 s (de eso, NAS = 0,9 s) | — |
| CPU | 7,6 % de media, ningún núcleo > 19 % | — |

- Attach EPS-AKA completo, verificado en las capturas S1AP y NAS.
- El canal ZMQ es ideal (RSRP 60 dB, SNR ≈ 137 dB), así que lo que importa es la RSRP **relativa** entre celdas, que
  controla el broker.

### Fase 3: multicelda y primer handover
- **Hallazgo de unidades:** el `a3_offset`/`hysteresis` de srsRAN va en **pasos de 0,5 dB** (36.331). El valor por
  defecto (`a3_offset = 6`) equivale a **3 dB**, no a 6. Por eso la configuración por defecto real es
  **3 dB / Hys 0 / TTT 480 ms**, y se corrige lo dicho en el E2.
- **HO intra-eNB (C1→C2):** el comando llega a los 6,33 s de la rampa (lo teórico era ≈ 6,0 s más el filtro L3
  k = 4). Ejecución RRC de 52 ms e interrupción de ping de 76 ms.
- **HO por S1 (C2→C3):** se capturó la secuencia S1AP completa: HandoverRequired → Request → Ack → Command →
  Status Transfer → Notify (77 ms) → UEContextRelease. Ejecución de 55–58 ms e interrupción de 82–99 ms.
- **HO tardío real:** con una rampa rápida y A3 6/3/640 se llega a out-of-sync → T310 → **RLF** → restablecimiento.
- **Problemas resueltos:**
  - El broker usaba el 525 % de CPU por fuentes de ruido inactivas que seguían corriendo; bajó al 128 %.
  - Los pcap de S1AP quedaban vacíos porque los procesos se mataban con SIGKILL; ahora se hace un apagado limpio.
  - Con iperf saturando la celda se perdían pings por colas llenas, así que la interrupción se mide con ping sin
    saturar.

### Fase 4: trayectorias y canal
- **Corredor virtual:** sitios cada **ISD = 1 km**. La celda virtual k se emula con la celda física k mod 3, así que
  cada borde es un HO real (intra, S1, S1).
- **Canal:**
  - Pérdidas **TR 36.814**: 128,1 + 37,6·log10(d_km).
  - **Sombreado log-normal** con σ = 6 dB, d_corr = 50 m y correlación entre sitios de 0,5.
  - Filtro L3 con k = 4.
  - Las ganancias se actualizan cada 20 ms.
- **Fast fading descartado:**
  - Con el emulador de srsUE, el UE no encuentra la celda.
  - Con GNU Radio no se llega al tiempo real a 5,76 Msps.
  
  Queda igual que el modelo del E2. La velocidad influye a través de la tasa de cambio del sombreado frente al TTT y
  al filtro L3.
- **Ahorro de tiempo:** a la velocidad real solo se recorre una ventana alrededor de cada borde; afuera el UE se mueve
  a 60 km/h. Sin esto, el peatón solo necesitaría 43 h.
- **Piloto a 60 km/h:** 5 HO con ejecución de 44–47 ms y huecos de ping ≤ 77 ms. Overhead por corrida: 24 s.

### Fase 5: barrido, parser de KPI y validación
- **Herramientas:**
  - `sweep.py`: reanudable, con reintentos y timeout.
  - `parse_kpi.py`: clasifica según TS 36.300 §22.4.2 en tardío, prematuro, celda equivocada y ping-pong con
    T = 1/2/5 s. Mide la interrupción con los huecos de ping.
  - `ci_table.py`: intervalos de Wilson para tasas y de Garwood para eventos por borde.
- **Plan B3:**
  - Grilla 4×4×4: offset {0, 2, 4, 6} dB × Hys {0, 1, 2, 3} dB × TTT {128, 256, 480, 640} ms = 64 combinaciones.
  - × 3 velocidades = **192 corridas, ≈ 15,5 h**.
  - Ventanas de ±150 m (peatón, 1 borde), ±200 m (30 km/h, 3 bordes) y ±500 m (60 km/h, 3 bordes).
  - Semillas comunes por velocidad (CRN), para que las comparaciones entre configuraciones sean pareadas.
  - Para validar en la Fase 6 se reservan las semillas 1001–1010.
- **Tres problemas importantes resueltos:**
  1. **Ventanas demasiado estrechas:** con σ = 6 dB, ±50 m cubría solo el 41 % de los cambios de mejor celda; ±150 m
     cubre el 91 % y ±200 m el 98 %. Así nació el plan B3.
  2. **HO falso por medición vieja:** srsUE guardaba la RSRP de las vecinas durante 5 s.
     - **Parche 1:** ese tiempo baja a 400 ms.
     - Además, el broker mantiene la **potencia total constante** (como un AGC).
  3. **HOF = 0, sin interferencia real:** las celdas emuladas están vacías, así que la SNR de sincronización de srsUE
     nunca bajaba.
     - El ruido agregado en el broker no servía: comprimía la RSRP y A3 dejaba de dispararse.
     - **Parche 2:** srsUE decide in/out-of-sync con la **SINR con vecinas a plena carga**, con Qout = −8 dB
       (36.133).
     - Resultado: HO tardíos y RLF reales.
- **Mini-barrido validado (2026-10-20):** 12 corridas, todas OK. Se ve el **compromiso**:

| A3 (offset/hys/TTT) | 3 km/h | 30 km/h | 60 km/h |
|---|---|---|---|
| 0/0/128 (agresivo) | 1 HO limpio | 17 HO, **9 ping-pong** | 7 HO, **4 ping-pong** |
| 2/1/256 | limpio | limpio | limpio |
| 3/0/480 (defecto) | limpio | limpio | limpio |
| 6/3/640 (conservador) | **HO tardío** (1/1) | **HO tardío** (3/3) | **HO tardío** (3/3) |

  En los HO limpios, la interrupción ronda los 67–78 ms.
- **Barrido completo:** empezó el 2026-10-20 a las 09:50, se pausó a las 21:51 (149/192) y terminó el 2026-10-21 a las
  10:27. **192/192 corridas OK** y 448 bordes. Archivos: `data/dataset.csv`, `results/resumen_barrido.txt`.
- **Resultados del barrido completo:**
  - Solo hubo **HO tardíos** (0 prematuros, 0 a celda equivocada).
  - La **variable dominante es el margen = offset + hys**:

| Margen offset+hys | 3 km/h | 30 km/h | 60 km/h |
|---|---|---|---|
| 0–2 dB | limpio | **ping-pong** (49 PP en total) | **ping-pong** (30 PP) |
| **3–4 dB** | **limpio** | **limpio** | **limpio** |
| 5–7 dB | limpio | **HO tardío** (18 fallos) | **HO tardío** (25) |
| 8–9 dB | **HO tardío** (8) | **HO tardío** (22) | **HO tardío** (22) |

  - **TTT:** un TTT mayor aumenta los fallos tardíos (60 km/h: 4 → 20 de 128 a 640 ms) y reduce el ping-pong; su
    efecto es menor que el del margen.
  - **La velocidad estrecha la zona segura:** las combinaciones limpias son 56/64 a 3 km/h, 34/64 a 30 km/h y 30/64 a
    60 km/h.
  - En los HO exitosos, la interrupción mediana es de 73–76 ms.
  - Un RLF en un borde S1 termina en una nueva conexión: es la limitación de srsENB.
  - La configuración por defecto 3/0/480 (margen 3) cae en la zona segura, pero **no está en la grilla**; se valida en
    la Fase 6.

### Cierre de la Fase 5 (2026-10-21)
- **Unidades A3 verificadas por el aire:** el measConfig decodificado con tshark coincide con los dB nominales
  (por ejemplo, 6 dB se emite como IE 12). No hubo que corregir nada.
- **Interrupción (eventos en ventana):**
  - HO exitoso: mediana de 75 ms (P90: 87).
  - RLF: mediana de 444 ms (P90: 548).
  - Por tipo de RLF: con restablecimiento, 199 ms; con caída y nueva conexión, 486 ms.
  - Un caso aislado (1 de 95 RLF) dejó **54 s sin datos**: srsENB aceptó un restablecimiento sobre un HO S1 ya
    preparado sin conmutar el portador.
- **Valor por defecto confirmado: 3/0/480.** El `a3_offset = 6` del `rr.conf.example` de srsRAN son pasos de
  0,5 dB; srsENB lo copia sin convertir. Se verificó en el aire: un rr.conf con 6 emite el IE 6 (3 dB). El "6 dB" del
  E1/E2 era un error de unidades.
- **Determinismo:** al repetir 2 combinaciones con la misma semilla se obtienen los mismos eventos y KPI de conteo,
  pero no los mismos tiempos (±70 ms en los instantes, hasta ~20 ms en la interrupción): la emulación en tiempo real no
  es bit a bit reproducible.
- **Ventana de ping-pong para J: T = 1 s** (2 y 5 s como sensibilidad). Las tablas de zonas de arriba usan T = 5 s;
  con T = 1 s la zona sin problemas se ensancha (margen 2 dB ya no da ping-pong; `results/figs/costo_margen_ttt.png`).
- **Peso de J:** w = 0,25, porque un ping-pong (2 HO, ≈ 150 ms) cuesta ≈ 1/3 de un RLF (≈ 444 ms).
- **Figuras para el PPT** en `results/figs/`:
  - `mapa_margen_ttt.png`: tipo de falla;
  - `costo_margen_ttt.png`: costo J;
  - `combos_sin_problemas.png`;
  - `interrupcion.png`.
- **Documentos:**
  - `docs/manifest_barrido_v1.md`: reproducibilidad;
  - `docs/diccionario_datos.md`;
  - `docs/plan_validacion.md`: preregistro de la Fase 6 (versión final: 220 corridas ≈ 16,3 h).

### Fase 6: preparación (2026-10-21; validación todavía no ejecutada)
- **Plan preregistrado** en `docs/plan_validacion.md`:
  - J = P(HO tardío) + 0,25 · PP de 1 s por borde;
  - no inferioridad con δ = 0,10 frente a la configuración por defecto (DEF, 3/0/480) y a una MRO por umbrales;
  - semillas nuevas 1001–1010; velocidades 3, 30, 60 y 45 km/h (esta última no vista en el entrenamiento).
- **MRO por umbrales (RULE):** partiendo del error del E1/E2 (6/0/480) baja a **4/1/480**, en el borde de la zona de
  HO tardío.
- **ML:** gradient boosting con monotonía, elegido por validación cruzada dejando una velocidad fuera.
  - Recomienda **2/0/160** a 30, 45 y 60 km/h y **0/0/640** a 3 km/h: lejos del HO tardío, pero cerca del borde de
    ping-pong, por el desempate preregistrado.
  - Un brazo exploratorio (ML-robusto) prueba configuraciones centradas: 3/1,5/160, 3/1/160 y 3/1/320.
- **Limitación a 3 km/h:** con ~1 borde por corrida, ni el barrido ni la validación pueden observar ping-pong a paso de
  peatón. Lo que se diga del ping-pong a 3 km/h es una extrapolación del modelo. Se propone un escenario de peatón en
  vaivén sobre el borde (30–100 corridas, 2,8–9,4 h).
- **Resultado principal del ML: el mapa de la región segura** (`results/figs/ml_region_segura.png`). Entre 262 y 417
  de 637 configuraciones empatan (una meseta), así que la recomendación puntual la decide el desempate. DEF, ML y
  ML-robusto están dentro de la región en todas las velocidades y RULE-mal queda fuera. La región se estrecha con la
  velocidad.
- **Tamaño:** 220 corridas ≈ 16,3 h (185 confirmatorias y 35 exploratorias), en 2 sesiones. Tercera sesión: peatón en
  el borde (30 corridas, ≈ 2,8 h), todavía sin implementar.

### Fase 6: pendiente
- Ejecutar la validación (`sweep.py --plan validation`, 2 sesiones) y el análisis preregistrado (H1–H3, sensibilidades).
- Parser corregido (2026-10-21): cada corte de ping se cuenta una sola vez aunque abarque varios HO seguidos
  (antes inflaba la interrupción media en los casos de ping-pong).

## 4. Decisiones clave

- La configuración por defecto se toma como **3/0/480**, el valor real de srsRAN.
- Sin fast fading; es una limitación explícita.
- Plan B3 de ventanas, con semillas comunes por velocidad.
- 2 parches mínimos a srsUE, versionados en `patches/` y aplicados por `build_srsran.sh`.
- MongoDB 7 en Docker.
- Los temporizadores de RLF se quedan en los valores de `sib.conf`: T310 = 200 ms, N310 = 1, T311 = 10 s.

## 5. Limitaciones (para mencionar en la presentación)

- Sin fast fading: solo pérdidas por distancia y sombreado.
- La interferencia afecta la sincronización y los RLF, pero **no el throughput de datos**.
- Hay 1 semilla por velocidad en el entrenamiento, así que los bordes por combinación son pocos (1 o 3) y los
  intervalos de confianza son anchos.
- En el HO por S1, el restablecimiento en el eNB destino falla ("no rnti context", srsENB no recupera el contexto por
  X2). Tras un RLF en un borde S1 el UE pasa a IDLE y hace una nueva conexión.
- Es emulación en tiempo real en una sola PC, no RF real.

## 6. Estructura sugerida para el PPT (≈ 12–15 diapositivas)

1. Título: Grupo 11, MRO con ML sobre LTE emulada.
2. Problema: HO tardío frente a ping-pong; parámetros A3.
3. Objetivo y función J = HOF + w·PP.
4. Arquitectura (diagrama de la sección 2).
5. Fases 0–2: instalación y línea base (tabla comparada con el E2).
6. Fase 3: primer HO intra y S1 (secuencia S1AP y tiempos); hallazgo de los 0,5 dB.
7. Fase 4: modelo de canal y corredor virtual.
8. Fase 5: plan del barrido (grilla, velocidades, ventanas y CRN).
9. Problemas y soluciones: ventanas, medición vieja e interferencia a plena carga (los parches).
10. Resultados del mini-barrido: tabla del compromiso.
11. Resultados del barrido completo: tabla por margen offset+hys y efecto del TTT.
12. ML y comparación con la configuración por defecto *(pendiente)*.
13. Limitaciones.
14. Conclusiones y trabajo futuro.

## 7. Archivos de referencia

- Bitácora completa: `docs/bitacora.md`.
- Versiones: `docs/versiones.md`.
- Hardware: `docs/hardware_report.md`.
- Presupuesto de tiempo: `docs/presupuesto_tiempo.txt`.
- Resultados:
  - `results/baseline_resumen.txt`
  - `results/fase3_ho.txt`
  - `results/mini_kpi_por_combinacion.csv`
  - `data/mini_dataset.csv`
  - `data/mini_dataset_edges.csv`
  - `data/dataset.csv`, `data/dataset_edges.csv` (barrido completo)
  - `results/kpi_por_combinacion.csv`, `results/resumen_barrido.txt`
- Plan del barrido: `configs/sweep_plan.yaml`.
