# Pre-registro de extensiones: velocidades altas y escenarios urbanos

**Estado:** v3 — decisiones de §9 tomadas; código de §7 escrito y probado con datos sintéticos. Falta el tag.
**Fecha de redacción:** 25 de octubre de 2026 (v1: Alex; v2: revisión con datos del repo; v3: decisiones y código)
**Rama:** `alex/decision-r1`
**Tag al aprobar:** `prereg-extensiones-v1`

> Este documento se aprueba y se taguea **antes** de correr cualquier corrida de las extensiones, incluidos los
> pilotos. El código nuevo de §7 (trayectorias, `sweep.py` y `analysis/extensiones.py`) se escribe y se commitea
> **antes** del tag, igual que en §9.1 y §10 de `docs/plan_validacion.md`.

---

## 0. Qué no cambia

- La replicación congelada (§10, `analysis/replicacion.py`, el YAML congelado y los tags `validacion-resultados` =
  `82a6f9d` y `replicacion-congelada` = `e0ce0aa`) se ejecuta y se analiza **tal como está**, con las decisiones D1, D2,
  D3 y D5 de `docs/propuesta_decision_R1.md`. D4 queda sustituida por este documento.
- Las extensiones son **análisis aparte**. Sus resultados no reemplazan ni reinterpretan R1, y R1 no se usa para
  decidir nada de las extensiones.
- J y fallo se definen como en el código congelado (D2): **J por corrida = (fallos + w · PP_{T_pp}) / bordes**, con
  fallos = tardíos + prematuros + a celda equivocada, **w = 0,25 y T_pp = 1 s** (especificación primaria de §1 del
  plan). Los `rlf_otro` se informan aparte en todas las condiciones.
- Canal, interferencia, temporizadores y binarios son los de la validación (`plan_validacion.md` §3), salvo lo que
  cambie explícitamente cada condición:
  - TR 36.814, 128,1 + 37,6 log10(d_km);
  - sombreado σ = 6 dB, d_corr = 50 m, ρ_site = 0,5;
  - **sin fast fading**;
  - vecinas a plena carga con Qout = −8 dB;
  - ISD = 1 km y 25 PRB.

## 1. Motivación

En la validación, la configuración por defecto de srsENB (DEF: `a3_offset = 6`, es decir, 3 dB reales; Hys 0 dB; TTT
480 ms) obtuvo J = 0 a 3, 30 y 45 km/h y J = 0,067 a 60 km/h (2 fallos en 30 bordes). Con ese **efecto piso**, el ML
solo puede empatar a esas velocidades, y la reducción de HOF y PP prometida en el objetivo general del E1 solo podría
observarse a 60 km/h.

El escenario base es más benigno que una red real: no incluye caídas bruscas de señal, usuarios detenidos en el borde,
sombreado con σ = 8 dB (el valor macro de TR 36.814) ni velocidades por encima de 60 km/h. Las dos extensiones agregan
esas condiciones para medir la reducción donde DEF sí falla.

**Limitación que se mantiene:** no hay fast fading. Ni el emulador de srsUE (el UE no encuentra la celda ni con EPA a
7 Hz) ni los bloques de GNU Radio (no llegan al tiempo real a 5,76 Msps) sirven (bitácora, Fase 4). La velocidad
influye por la tasa de cambio del sombreado y de la pérdida de trayecto frente al TTT y al filtro L3, no por el
Doppler.

## 2. Extensión A: velocidades altas

### 2.1 Condiciones

| Condición | Velocidad | Duración de la trayectoria | Caso que representa |
|---|---|---|---|
| A90 | 90 km/h | 123 s | vía expresa |
| A120 | 120 km/h | 93 s | velocidad alta de referencia en evaluaciones 3GPP |

- Geometría, canal y trayectoria: los del escenario de 60 km/h del análisis congelado, cambiando **solo la velocidad**:
  - modo `corredor` con 3 bordes (C1→C2 intra, C2→C3 S1 y C3→C1 S1);
  - ventana de 500 m, que es el tope ISD/2, así que todo el recorrido va a la velocidad de la condición;
  - el canal y la interferencia de §0.
- Duraciones calculadas con `trajectory.py` (60 km/h: 183 s).
- El broker actualiza las ganancias cada 20 ms (50 Hz). A 120 km/h el UE avanza 0,67 m por paso, frente a la grilla de
  sombreado de 5 m.

### 2.2 Piloto de factibilidad

El piloto solo comprueba que el banco de pruebas funciona a esas velocidades. **No se corre `parse_kpi.py` ni se mira
ningún KPI de movilidad (HO, HOF, PP, J)** durante el piloto.

- 10 corridas por condición, solo con DEF, semillas 4001–4010 y carpeta `runs/ext_piloto`.
- Criterios de aprobación (todos, en ≥ 9 de 10 corridas):
  - la corrida termina (`done.flag`) con attach exitoso y sin caída de srsUE, srsENB ni del broker;
  - `late_steps` / pasos ≤ 1 % en el `play.json` de `play_trajectory.py` (pasos con más de 20 ms de retraso).
- El criterio de "pérdida de sincronismo" de la v1 se eliminó: los out-of-sync de srsUE son parte del mecanismo de RLF
  (un KPI) y no se pueden separar de un fallo del emulador sin mirar la movilidad.
- Si A120 no cumple, se descarta y la extensión A sigue solo con A90. Se registra en la bitácora con la causa.

### 2.3 Pipeline

1. **Barrido A3 completo:** las 64 combinaciones de offset {0, 2, 4, 6} dB, Hys {0, 1, 2, 3} dB y TTT {128, 256, 480,
   640} ms en cada condición aprobada.
   - Mismo diseño que el barrido v1: **una semilla por condición, común a las 64 combinaciones (CRN)**.
   - Semillas: §6.
2. **Reentrenamiento** con los datos del barrido v1 (192 corridas) más los nuevos.
   - Mismo modelo e hiperparámetros que `analysis/ml_train.py` (commit `b1c9ce5`): GB monótono
     (`HistGradientBoosting`, `max_iter = 200`, `learning_rate = 0,05`, `max_depth = 3`, `min_samples_leaf = 20`,
     `l2_regularization = 1,0`) con las mismas restricciones de monotonía, la misma unidad (el borde) y 200 réplicas
     bootstrap.
   - En la extensión B se agregan indicadores de escenario sin restricción de monotonía.
   - Motivo: los modelos de árboles no extrapolan fuera del rango de entrenamiento. Sin datos a 90 y 120 km/h, el
     modelo repetiría la recomendación de 60 km/h.
3. **Configuración ML:** regla de **ML-robusto** (`analysis/ml_robusto.py`). Se busca el mínimo del P90 de J
   (w = 0,25); los empates (≤ 0,01) se resuelven así:
   1. mayor min(d_late, d_pp);
   2. mayor d_late;
   3. menor |offset − 3| + hys;
   4. TTT más cercano a 480.

   Es la regla que se está replicando (§10). El ML principal resultó frágil frente a w y T_pp (decisión 1, §9).
4. **Configuración RULE:** la MRO por umbrales de `plan_validacion.md` §2.1, sin cambios (umbrales 0,10 y 0,40, paso,
   orden, parada y 20 iteraciones). Se ejecuta offline sobre el barrido de cada condición, partiendo de **RULE-def
   (2/1/480)**, el estado de la grilla equivalente a DEF. En estas condiciones DEF sí falla, así que la regla debería
   moverse.
5. **Una etapa confirmatoria** con tres brazos (ML, DEF y RULE), 10 semillas por condición (§6) y CRN entre brazos.
   Si ML o RULE coinciden con DEF en una condición, la corrida se comparte y D = 0 (decisión 2, §9).

Las configuraciones ML y RULE de cada condición se congelan en `configs/extensiones_configs.yaml` con el tag
`extensiones-configs` **antes** de la etapa confirmatoria.

### 2.4 Hipótesis

- **HA1 (primaria):** en cada condición de la extensión A, ML reduce J frente a DEF (superioridad, §4).
- **HA2 (secundaria):** en cada condición, ML reduce J frente a RULE.

## 3. Extensión B: escenarios urbanos

### 3.1 Escenarios

Se implementan como trazas de ganancia en `orchestrator/trajectory.py`. La pila de srsRAN no se modifica. Todos usan el
modo corredor de la velocidad correspondiente: a 3 km/h, 1 borde intra con ventana de ±150 m; a 30 km/h, 3 bordes con
ventana de ±200 m.

| Escenario | Qué emula | Intensidad (candidatos, en orden de calibración) |
|---|---|---|
| B1 Esquina | caída brusca de la celda servidora al doblar una esquina | (Δ, L) = (10 dB, 20 m), (10, 10), (15, 20), (15, 10), (20, 20), (20, 10) |
| B2 Parada en el borde | peatón que se detiene, o vehículo en un semáforo, en el borde | pausa Tp = 5, 10, 20 s |
| B3 Sombreado fuerte | entorno urbano denso | σ = 8 dB con d_corr = 50 m y 20 m |

Definiciones (para implementarlas sin ambigüedad):
- **B1:** en cada borde, la celda de origen (la servidora antes del borde) pierde Δ dB de forma lineal a lo largo de L
  m, empezando **en el punto de igualdad de RSRP** entre origen y destino (calculado como en el modo `borde`, sin el
  efecto de la esquina; decisión 3, §9). La atenuación se aplica a la celda **virtual** de origen y se mantiene hasta
  el final de la trayectoria: el sitio que quedó detrás de la esquina no vuelve, y así no hay un salto de vuelta. La
  celda de destino no cambia.
  - Las intensidades se ordenan de la más suave a la más fuerte: primero por Δ y, a igual Δ, primero la caída más
    gradual (L mayor).
- **B2:** en cada borde, el UE se detiene Tp segundos en el punto de igualdad de RSRP y después sigue a la misma
  velocidad. El perfil es escalonado, igual que el modo corredor, sin aceleración modelada.
  - El vaivén de ±20 m de la v1 **se quitó**: ya lo cubre el peatón en el borde de §9.1 (±25 m, 300 s), que se corre en
    la misma sesión que la replicación.
- **B3:** solo cambian σ y d_corr del sombreado. Con σ = 8 dB, incluso d_corr = 50 m difiere del escenario base
  (σ = 6 dB).

Velocidades: **3 y 30 km/h** en los tres escenarios (6 condiciones), sin fast fading (§1). Se agrega 60 km/h solo si
el grupo lo decide **antes** de aprobar este documento.

### 3.2 Calibración (solo con DEF)

Objetivo: que DEF falle lo suficiente para que una reducción sea medible, sin exagerar el escenario.

- Solo se corre DEF. **El modelo ML y la RULE no se ejecutan durante la calibración**, y el barrido A3 todavía no
  existe.
- Semillas 4101–4110 (§6), 10 corridas por intensidad, en cada condición escenario × velocidad.
- **Criterio:** se elige la **intensidad mínima** de la lista con la que DEF tiene al menos un evento (fallo o PP con
  T_pp = 1 s) en ≥ 7 de 10 corridas. "Mínima" es la primera que cumple, en el orden de la tabla.
- Las intensidades se prueban **en ese orden y se para en la primera que cumple**. Da el mismo resultado que correrlas
  todas y ahorra corridas.
- Si ningún candidato cumple, el escenario se descarta en esa velocidad y se registra. No se agregan valores a la lista.
- El umbral de 7 de 10 es coherente con §4: con Holm entre 6 condiciones, la superioridad necesita al menos 7 semillas
  en que ML gane sin que pierda en ninguna.
- Las intensidades elegidas se congelan en `configs/extensiones_escenarios.yaml` con el tag `extensiones-escenarios`
  antes del barrido.

### 3.3 Pipeline

El mismo de §2.3: barrido A3 de 64 combinaciones por condición con una semilla CRN; reentrenamiento con todos los
datos, con la velocidad y el escenario como variables de entrada; regla de ML-robusto; RULE-def offline; y la etapa
confirmatoria con los tres brazos.

### 3.4 Hipótesis

- **HB1 (primaria):** en cada condición escenario × velocidad, ML reduce J frente a DEF (superioridad).
- **HB2 (secundaria):** en cada condición, ML reduce J frente a RULE.
- **HB3 (secundaria):** ML no es inferior a DEF en ninguna condición, con el margen δ = 0,10 de R1.

## 4. Análisis estadístico

- **Unidad de análisis:** la diferencia pareada por semilla, d = J_ML − J_DEF (o J_ML − J_RULE).
- **Función:** `analysis/validacion.py::compare()`, la misma que calcula el límite de R1. Para cada condición da:
  - el límite superior conservador: el **mayor** entre el percentil 97,5 del bootstrap por semilla (B = 10 000, RNG
    20261021) y el IC t pareado (gl = n − 1), que degenera en la media si d es constante;
  - el p unilateral exacto de la permutación de signos, `p_signos_A_menor` (2^n permutaciones).
- **Superioridad (HA1, HB1, HA2, HB2):** se cumple si el **p de la permutación de signos, ajustado por Holm dentro de
  la familia, es < 0,05**. El límite superior conservador se informa al lado (decisión 4, §9).
  - Motivo: Holm necesita un p por hipótesis, y `compare()` calcula los IC a un nivel fijo del 95 %. El p de signos es
    exacto y no supone normalidad.
  - Potencia mínima que esto implica: si solo k semillas tienen d ≠ 0 y todas favorecen a ML, el menor p posible es
    2^−k.
    - Familia de 2 (HA1), primer umbral 0,025: hace falta k ≥ 6.
    - Familia de 6 (HB1), primer umbral 0,0083: hace falta k ≥ 7.
- **Familias de Holm (α = 0,05):** HA1, HA2, HB1 y HB2, cada una por separado y formada por sus condiciones aprobadas.
  Una condición descartada en el piloto o en la calibración no entra en la familia.
- **No inferioridad (HB3):** se cumple si el límite superior conservador es **≤ δ = 0,10**. Es la misma regla de R1,
  inclusiva en el empate; la v1 decía "< δ" y se corrigió. Sin corrección por multiplicidad.
- **Robustez a w:** la superioridad de HA1 y HB1 se informa también con w = 0,5, el valor del E1, con el mismo Holm.
  **Solo se informa;** no es criterio (decisión 5, §9).
- **Semillas:** 10 por condición y brazo en la etapa confirmatoria.
- **Semillas incompletas:** si a una condición le quedan menos de 5 semillas completas en los tres brazos, las
  hipótesis de esa condición cuentan como **no cumplidas** (misma regla que D1). Para Holm, su p vale 1.
  `analysis/extensiones.py` maneja ese caso sin caerse.
- **Siempre se informan,** se cumpla o no cada hipótesis: los eventos HOF, PP (1, 2 y 5 s) y `rlf_otro` por brazo y
  condición, el HO por borde, la interrupción por borde y la configuración recomendada por el modelo y por RULE.

## 5. Lectura de resultados (fijada antes de verlos)

| Resultado | Cómo se informa |
|---|---|
| HA1 o HB1 se cumplen en una condición | "En [condición], el ML reduce J frente a la configuración por defecto." |
| No se cumple la superioridad, pero sí HB3 | "En [condición], el ML no empeora frente a la configuración por defecto; la reducción observada (X eventos) no es concluyente." |
| No se cumple ni la superioridad ni la no inferioridad | "En [condición], el ML no mejora frente a la configuración por defecto", con el número de eventos. |
| Condición descartada en el piloto o en la calibración | Se informa como descartada, con la causa. |

En la extensión A no hay HA3 de no inferioridad. Si HA1 no se cumple, se informa con la segunda o la tercera fila
usando el límite superior conservador, de forma descriptiva.

Ningún resultado lleva a repetir corridas, cambiar escenarios o agregar semillas (misma regla que D3). Las únicas
repeticiones permitidas son las de corridas fallidas por infraestructura: `sweep.py` reintenta hasta 2 veces y se
reanuda con el mismo comando.

## 6. Rangos de semillas (sin solapamiento)

| Uso | Rango |
|---|---|
| Ya usadas: pilotos y diagnóstico (1); barrido v1 (11, 12 y 13); validación (1001–1010); replicación (2001–2010); peatón §9.1 (3001–3005) | — (no se reutilizan) |
| Piloto de la extensión A | 4001–4010 |
| Calibración de la extensión B | 4101–4110 |
| Barridos de las extensiones (una por condición, CRN) | A90 = 5001, A120 = 5002; B1/B2/B3 a 3 km/h = 5011/5012/5013; a 30 km/h = 5021/5022/5023 |
| Etapa confirmatoria de las extensiones | 6001–6010 |
| Reservadas (no se usan en este preregistro) | 7001–7010 |

## 7. Requisitos previos (antes del tag)

- [x] **Unidades del barrido:** {0, 2, 4, 6} dB son dB reales. `configs/sweep_plan.yaml` lo declara, `gen_rr.py`
  escribe 2 × dB en el `rr.conf` (IE de 36.331 en pasos de 0,5 dB) y la bitácora ("A3 por defecto confirmado") lo
  verificó en el código de srsENB y srsUE. No hay nada que corregir.
- [ ] **Frecuencia del broker:** 50 Hz nominales (dt = 20 ms). `play_trajectory.py` ya cuenta los `late_steps`. Se mide
  en el piloto A (§2.2); el piloto de 60 km/h dio 0 pasos atrasados.
- [x] **Peatón de §9.1:** σ = 6 dB, d_corr = 50 m, ρ_site = 0,5, vaivén de ±25 m a 3 km/h durante 300 s, centrado en el
  cruce R_C1 = R_C2 más cercano a 500 m.
- [x] **Código** (commiteado antes del tag):
  - `configs/extensiones.yaml`: condiciones, candidatos en orden, semillas, objetivo y recorte. Las secciones
    `calibrated` y `confirm` empiezan en null y se congelan con sus tags.
  - `orchestrator/trajectory.py`: `drop_db`/`drop_m` (B1) y `pause_s` (B2) en el modo corredor. Con los valores por
    defecto, el CSV del corredor (3/30/45/60 km/h) y el del modo `borde` son **idénticos byte a byte** a los de antes
    (`cmp`); el JSON solo suma los 3 parámetros.
  - `scripts/run_traj.sh`: `ESC`, `SIGMA_DB`, `DCORR_M`, `DROP_DB`, `DROP_M` y `PAUSE_S`. Solo con `ESC` se agregan
    al `params.json` (las corridas de §10 no cambian de formato).
  - `orchestrator/sweep.py`: planes `ext_piloto`, `ext_calib` (en orden y con parada en la primera intensidad que
    cumple, reanudable), `ext_barrido` y `ext_confirm`, y `--write-calibrated`. Cada plan comprueba que sus secciones
    coincidan con las de su tag. El dry-run de `full`, `mini`, `validation` y `replicacion` sale idéntico al de antes.
  - `analysis/extensiones.py` (§4 y §5) y `analysis/extensiones_sintetico.py` (9 casos de resultado conocido: Holm,
    n < 5, HB3, D = 0 compartida; todos OK).
- [ ] **Antes de ver los datos del barrido** (antes del tag `extensiones-configs`): un script de reentrenamiento que
  extienda `ml_train.py` y `ml_robusto.py` a las condiciones nuevas, más la ejecución de `mro_rule.py` sobre cada
  barrido, commiteados antes de que termine `ext_barrido`.
- [ ] **Si se usan dos laptops:** cada condición completa (las 64 combinaciones o los 3 brazos × 10 semillas) se corre
  en una sola máquina, para no mezclar máquinas dentro de un par CRN, y el host se anota en `params.json`.

## 8. Orden de ejecución y carga estimada

Duración por corrida = trayectoria + ≈ 29 s de arranque y apagado, el valor que se deduce del dry-run de la
replicación (80 corridas ≈ 6,2 h). Corredor: 3 km/h ≈ 6,7 min, 30 km/h ≈ 4,3 min, 90 km/h ≈ 2,5 min y 120 km/h
≈ 2,0 min.

| Paso | Bloque | Corridas | Horas |
|---|---|---|---|
| 1 | Replicación congelada + peatón (§10 y §9.1) | 110 | 9,1 |
| 2 | Piloto A (solo DEF) | 20 | 0,8 |
| 2 | Calibración B (solo DEF, con parada en la primera que cumple) | 60–220 | 5,5–20 |
| 3 | Tag `extensiones-escenarios` | — | — |
| 4 | Barridos: A (2 condiciones) y B (6 condiciones) × 64 | 512 | 4,9 + 35,1 = 40 |
| 5 | Reentrenamiento, ML-robusto y RULE offline; tag `extensiones-configs` | — | — |
| 6 | Etapa confirmatoria: 8 condiciones × 3 brazos × 10 semillas | 240 | 18,7 |

- **Total de las extensiones: ≈ 65–80 h**, más las 9,1 h de la replicación congelada.
- La v1 estimaba 80–85 h en total, pero con validación y replicación (480 corridas, ≈ 37,5 h) y la calibración completa
  el total habría sido ≈ 107 h.
- Con 2 laptops en paralelo (§7) son unas 35–45 h por máquina: 5–6 sesiones de 7 h. Los resultados no llegan al E3 de
  esta semana; el E3 informa la replicación y este preregistro.
- **Recorte preregistrado si el tiempo se aprieta:** se aplica en este orden y se registra en la bitácora antes de
  correr el bloque afectado.
  1. El barrido B se reduce al escenario con más eventos de DEF en la calibración. Si empatan, al primero de la tabla.
  2. El barrido B usa la mitad de la grilla: las 32 combinaciones con i_offset + i_hys + i_TTT par, donde i es la
     posición (0–3) de cada valor en su lista. Es un tablero de ajedrez: cada valor de cada parámetro aparece 8 veces
     y cada par de valores de dos parámetros, 2 veces. El ML predice el resto, que es el argumento del 50 % del E1
     (decisión 6, §9). Se activa con `recorte.half_grid_b: true` en `configs/extensiones.yaml`.

## 9. Decisiones (tomadas el 2026-10-25, antes de correr nada)

1. **Brazo ML: la regla de ML-robusto.** Es la que se está replicando, y el ML principal resultó frágil frente a w y
   T_pp.
2. **Una sola etapa confirmatoria.** Todo queda preregistrado antes de elegir las configuraciones, así que no hay una
   elección a posteriori que replicar. Ahorra ≈ 19 h.
3. **B1: la caída empieza en el punto de igualdad de RSRP (0 m).** Es el caso más exigente para el A3, porque la
   caída llega antes de que se cumpla el offset, y el punto ya se calcula en el código.
4. **Superioridad: Holm sobre el p exacto de signos.** `compare()` ya lo calcula; un IC de Bonferroni exigiría otro
   nivel de bootstrap.
5. **w = 0,5: solo se informa.** El plan fijó w = 0,25 como primario (§1), y R1 ya exige w = 0,5 para ML-robusto.
6. **Recorte a media grilla:** el tablero de ajedrez de §8.

**Aprobación:** registrar en `docs/bitacora.md`, crear el tag `prereg-extensiones-v1` sobre el commit que contiene
este texto y recién después lanzar la replicación congelada.

## Cambios respecto de la v1

- **Canal sin ETU, EPA ni EVA:** el fast fading se descartó en la Fase 4 por infactible. Se quitó la columna de Doppler.
- **σ base:** el escenario base usa 6 dB. B3 con σ = 8 dB sí cambia el escenario, incluso con d_corr = 50 m.
- **Piloto:** "≥ 10 Hz" y "pérdida de sincronismo" se reemplazaron por criterios medibles sin mirar KPI (`late_steps`
  y corrida completa).
- **B2:** se quitó el vaivén (duplica §9.1) y "peatón" pasó a "parada en el borde" (también aplica a 30 km/h).
- **B1:** se fijó el orden de las intensidades y su definición geométrica.
- **Calibración:** parada en la primera intensidad que cumple, en un orden fijado de antemano.
- **Brazos ML y RULE especificados** (ML-robusto y RULE-def), y se agregaron tags intermedios para escenarios y
  configuraciones.
- **Holm:** ahora con un p explícito (signos exacto) y su potencia mínima.
- **HB3:** "≤ δ", igual que R1.
- **Completados:** semillas, hiperparámetros, unidades, frecuencia del broker y parámetros del peatón.
- **Carga recalculada:** la v1 subestimaba la etapa de validación y replicación (480 corridas, no 240–300) y la
  calibración (hasta 220, no 80–110).

## Adenda 1 (2026-10-25, después del tag `prereg-extensiones-v1` y antes de correr nada)

El script del paso 5 (§2.3) quedó escrito y probado con barridos sintéticos: `analysis/ext_ml.py`, con la prueba
`analysis/ext_ml_sintetico.py` (9/9 chequeos OK). Implementa §2.3 tal cual:
- GB de `ml_train.py` con los indicadores B1/B2/B3;
- bootstrap de 200 réplicas estratificado por velocidad, escenario y borde;
- P90 de J con el desempate de ML-robusto y la mezcla de bordes de cada condición;
- RULE-def con `mro_rule.run()` sobre los KPI medidos.

**Caso que el preregistro no cubría:** si se aplica el recorte de media grilla (§8) y la RULE visita una combinación
que no se midió, usa la predicción media del modelo final para esa combinación y se marca `medido = False` en
`results/ext_rule_trayectorias.csv`. Se fija ahora, sin datos. No afecta a la grilla completa.

`ext_ml.py --write-confirm` escribe la sección `confirm` de `configs/extensiones.yaml`. Después hay que commitear y
crear el tag `extensiones-configs` antes de `--plan ext_confirm`.
