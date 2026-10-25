# Plan de validación preregistrado — Fase 6

Redactado el 2026-10-21 y revisado el mismo día (δ y método del intervalo fijados, w separado por tipo de borde; regla de
decisión conservadora, 10 semillas para las comparaciones principales, T_pp = 1 s, orden de congelamiento; RULE
redefinida como MRO por umbrales con dos puntos de partida y el escalado de 36.331 como referencia; especificación
del ML en §2.2; brazo exploratorio y desvíos en §8; propuesta de peatón en el borde en §9), **antes** de entrenar el modelo y de correr ninguna validación. Cualquier desvío posterior se
anota en la bitácora con su motivo. Datos de entrenamiento: barrido v1 (tag `barrido-v1`, `data/dataset.csv`).

## 1. Función de costo y elección de w

J = HOF/borde + w · PP/borde, donde HOF incluye los fallos tardíos, prematuros y a celda equivocada, y PP es el
ping-pong con **T_pp = 1 s** (un HO A→B seguido de B→A cuyo comando llega menos de 1 s después de completar el
primero).

- **Ventana de ping-pong fija para J: T_pp = 1 s.** Es la que se usa en H1–H3 y en la selección del ML.
- **Sensibilidad:** T_pp = 2 s y 5 s, en el mismo informe de la sección 7. No cambian ninguna decisión.
- En el barrido v1 hubo 15 PP con T = 1 s, 40 con 2 s y 79 con 5 s. Con T = 1 s la zona sin problemas se ensancha
  (margen de 2 dB ya no da PP; ver `results/figs/costo_margen_ttt.png` frente a `costo_margen_ttt_pp5.png`).

**Criterio para w:** w = interrupción que causa un ping-pong ÷ interrupción que causa un fallo de HO. Así J mide
el tiempo sin servicio por borde, en unidades de "un RLF".

Interrupción medida en el barrido v1 (`data/dataset_events.csv`, eventos en ventana, mayor hueco de ping):

| Evento | n | Mediana | P90 |
|---|---|---|---|
| HO exitoso | 453 | 75 ms | 87 ms |
| RLF → restablecimiento (casi todos intra-eNB) | 32 | 199 ms | 296 ms |
| RLF → caída y nueva conexión (casi todos S1) | 63 | 486 ms | 548 ms |
| Todos los RLF | 95 | 444 ms | 548 ms |

- **Un ping-pong** son 2 HO de más (A→B→A): 2 × 75 = 150 ms (P90: 174 ms).
- **Un fallo de HO** cuesta una mediana de 444 ms (P90: 548 ms).
- Cociente: 150/444 = **0,34** con medianas y 174/548 = **0,32** con P90.
- **w = 0,25** (se redondea hacia abajo al valor más cercano de la grilla de sensibilidad), porque las medianas
  subestiman el costo de un RLF:
  1. después de una caída se vuelve a hacer attach del portador (señalización NAS/S1);
  2. en 1 de 95 RLF hubo un **corte de 54 s** del plano de usuario: un restablecimiento aceptado por el eNB destino de
     un HO S1 ya preparado, sin conmutación del portador. Ver la bitácora del 2026-10-21.
  
  Con la media en lugar de la mediana (1,55 s por RLF, dominada por ese corte), w ≈ 0,1.

**Análisis de sensibilidad:** w ∈ {0,1; 0,25; 0,5; 1}. Para cada w se informa:
- la configuración que recomienda el ML;
- el ranking de las 5 configuraciones de validación por J.

No se hacen corridas adicionales: se vuelven a puntuar las mismas.

**Sensibilidad con w separado por tipo de borde.** El costo de un RLF depende del borde: los intra-eNB casi siempre
se restablecen y los S1 casi siempre terminan en una caída con nueva conexión. Con los mismos datos, separados por
`edge_type`:

| Borde | HO: mediana / P90 | RLF: mediana / P90 | w (mediana) | w (P90) |
|---|---|---|---|---|
| intra (n = 183 HO, 31 RLF) | 75 / 97 ms | 204 / 298 ms | 0,74 | 0,65 |
| S1 (n = 270 HO, 64 RLF) | 75 / 77 ms | 491 / 549 ms | 0,30 | 0,28 |

- **Variante preregistrada:** J_sep = Σ_bordes [HOF_b + w_tipo(b) · PP_b] / n_bordes, con **w_intra = 0,75** y
  **w_S1 = 0,25**.
- Además se informa la grilla completa w_intra × w_S1 ∈ {0,1; 0,25; 0,5; 1}², 16 combinaciones: para cada una, si
  cambian la recomendación del ML y el resultado de H1/H2.
- A 3 km/h solo hay bordes intra, así que ahí J_sep usa solo w_intra.
- La variante con un único w = 0,25 sigue siendo el análisis primario.

## 2. Configuraciones a comparar (offset/hys en dB, TTT en ms)

| ID | Configuración | Origen |
|---|---|---|
| `DEF` | 3 / 0 / 480 en todas las velocidades | Valor real por defecto de srsRAN: `srsenb/rr.conf.example` (commit `eea87b1`) trae `a3_offset = 6`, que srsENB copia sin convertir al IE de 36.331 (pasos de 0,5 dB) → **3 dB**. Verificado por el aire en `runs/mini/v30_o3_h0_t480_s12` (IE 6 = 3 dB). No está en la grilla |
| `RULE` (= `RULE-mal`) | Salida de la MRO por umbrales del §2.1 partiendo de **6/0/480**, para cada velocidad (valores de la grilla) | MRO clásica por umbrales, ejecutada offline sobre el barrido v1. **Es la RULE de la comparación principal (H1, H2)** |
| `RULE-def` | Salida de la misma MRO partiendo de **2/1/480** | Control: se espera que no se mueva. Fuera de H1–H3 |
| `REF-SS` | 3 / 0 / TTT escalado por estado de movilidad (TS 36.331 `speedStatePars`): normal ×1 (3 km/h) → 480; medium ×0,75 (30 y 45 km/h) → 320; high ×0,5 (60 km/h) → 256 | **Solo referencia descriptiva**: fuera de H1–H3 |
| `ML` | argmin del P90 de la J predicha por velocidad (§2.2), con w = 0,25 y T_pp = 1 s | Fase 6, modelo entrenado solo con el barrido v1 |
| `OG1` | 3,5 / 0,5 / 320 (margen de 4 dB, TTT fuera de la grilla) | Fuera de la grilla, centro de la zona segura |
| `OG2` | 1 / 1,5 / 160 (margen de 2,5 dB) | Fuera de la grilla, en el borde entre la zona de ping-pong y la segura |

- `REF-SS` a 3 km/h coincide con `DEF` y no se corre aparte. `RULE` se corre siempre, aunque coincida con otra
  configuración; en ese caso las corridas se comparten (§6).
- **Regla de selección del ML:** ver §2.2. Reemplaza la regla anterior (GLM de conteos por corrida y argmin de la J
  predicha) antes de entrenar ningún modelo; ver la bitácora del 2026-10-21.

### 2.1 RULE: MRO clásica por umbrales (especificación fija, previa a su ejecución)

Bucle de control por umbrales del tipo de la literatura clásica de MRO (por ejemplo, Saad et al., 2022): se mide la
tasa de HO tardíos y de ping-pong de la configuración actual y se mueve **un paso** en la dirección que corrige el
problema dominante. Se ejecuta **offline**: la "medición" de cada iteración es la fila de esa configuración en
`results/kpi_por_combinacion.csv` (barrido v1, tag `barrido-v1`). No usa corridas de validación.

**Entradas por velocidad v:**
- L(c) = n_late / edges: tasa de HO tardíos por borde (los prematuros y a celda equivocada fueron 0 en el barrido v1;
  si aparecieran, se suman a L).
- P(c) = n_pp_1s / edges: ping-pong con **T_pp = 1 s** por borde.

**Espacio de estados (solo valores de la grilla):**
- TTT ∈ {128, 256, 480, 640} ms.
- Margen m = offset + hys ∈ {0, …, 9} dB. Cada margen tiene un único par (offset, hys) de la grilla: el de offset más
  cercano a 3 dB (el de DEF) y, ante empate, el de menor histéresis:

| m (dB) | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|---|
| offset / hys | 0/0 | 0/1 | 2/0 | 2/1 | 4/0 | 4/1 | 4/2 | 4/3 | 6/2 | 6/3 |

**Dos puntos de partida, fijados antes de ejecutar la regla:**
- **RULE-def: 2/1/480.** DEF = 3/0/480 no está en la grilla, así que se parte del estado de la grilla con su mismo
  margen (3 dB) y TTT. Se espera que no se mueva y se reporta así.
- **RULE-mal: 6/0/480.** Es la configuración que resulta de leer el `a3_offset = 6` del `rr.conf.example` **como dB
  en lugar de pasos de 0,5 dB**: el error de configuración documentado en el E1/E2 (bitácora del 2026-10-21). El punto
  de partida **se justifica por ese error de configuración plausible, no por el resultado**: se eligió antes de
  ejecutar la regla y no se cambia después de ver su recorrido. Su configuración final es la `RULE` de la comparación
  principal.
- 6/0/480 está en la grilla pero no en la tabla m → (offset, hys) (allí m = 6 es 4/2). La primera iteración mide
  6/0/480 tal cual. Si converge ahí, la salida es 6/0/480. Si se mueve, el nuevo estado es el par de la tabla para el
  nuevo margen, y desde ahí sigue por la tabla.

**Paso:** 1 dB de margen (una fila de la tabla), o un valor de TTT en la lista ordenada.

**Umbrales** (en unidades de J, coherentes con δ y w):
- **umbral_hof = 0,10 HO tardíos por borde** (= δ).
- **umbral_pp = 0,40 PP por borde** (= δ / w, el mismo costo en J que umbral_hof con w = 0,25).

**Orden de ajuste en cada iteración** (los fallos primero, porque son los más costosos):
1. Si L(c) > umbral_hof → **bajar** el margen un paso (HO antes). Si m = 0, bajar el TTT un paso. Si además el TTT ya
   está en 128, no hay movimiento posible → parar.
2. Si no, y P(c) > umbral_pp → **subir** el margen un paso (HO más tarde). Si m = 9, subir el TTT un paso. Si además el
   TTT ya está en 640 → parar.
3. Si no se supera ningún umbral → **convergió**: parar.

**Criterios de parada** (el primero que se cumpla):
- convergencia (ningún umbral superado);
- no hay movimiento posible (en un extremo);
- **oscilación**: el siguiente estado ya fue visitado;
- **máximo de 20 iteraciones**.

Si para por oscilación, por un extremo o por el máximo, la salida es el estado visitado con menor
J = L + 0,25·P. Ante empate, el más cercano al punto de partida (en pasos), y si persiste, el de mayor TTT.

**45 km/h** (no medida): está **a la misma distancia** de 30 y de 60 km/h, así que no hay una "velocidad más cercana"
única. Se usa **interpolación lineal en la velocidad**: para cada configuración c, L₄₅(c) = (L₃₀(c) + L₆₀(c)) / 2 y
lo mismo con P. Sobre esa tabla interpolada se corre el mismo bucle. Como sensibilidad (no vinculante) se informa
la salida usando solo 30 km/h y solo 60 km/h.

**Salida:** una configuración de la grilla por velocidad (3, 30, 45 y 60 km/h), junto con el recorrido completo
(estado, L, P y acción en cada iteración). Se guarda en `configs/validation_configs.yaml` y se congela con el resto
(§3, "Orden y congelamiento"). La implementación (`analysis/mro_rule.py`) se escribe y se commitea **antes** de
ejecutarla, y este §2.1 no se modifica después de verla correr.

**Nota previsible:** el punto de partida de RULE-def (m = 3, TTT = 480) está dentro de la zona sin problemas del
barrido v1, así que es probable que converja en la primera iteración y quede en 2/1/480. Eso no es un fallo de la
regla: una MRO por umbrales no se mueve si la configuración vigente no supera ningún umbral.

**Salidas guardadas:** `results/mro_rule_trayectorias.csv` (una fila por iteración: punto de partida, velocidad o
variante, estado, L, P, J y acción) y `results/figs/mro_rule_trayectorias.png`. Para 45 km/h: la interpolación
(vinculante) y las variantes que usan solo 30 km/h o solo 60 km/h (referencia).

### 2.2 ML: especificación (fijada antes de entrenar)

**Hipótesis declarada.** RULE se detiene en el **primer** punto sin fallos que encuentra (4/1/480, pegado a la zona de
HO tardío) porque decide con 1–3 bordes por combinación. El ML comparte información entre configuraciones vecinas, así
que debería recomendar puntos **más al centro de la zona segura**, a mayor distancia del borde de la zona tardía. Se
contrasta con la distancia d_late (definida abajo) de cada recomendación y con H1/H2 en la validación.

**Limitación de RULE declarada.** Con 1 borde (3 km/h) o 3 bordes (30/60 km/h) por combinación, las tasas observables
son 0, 1/3, 2/3 o 1. Por eso umbral_hof = 0,10 y umbral_pp = 0,40 funcionan, en la práctica, como **umbrales de
tolerancia cero**: un solo HO tardío (o dos PP en 3 bordes) basta para moverse, y cero eventos basta para detenerse.

**Datos.** `data/dataset_edges.csv` (barrido v1): 448 bordes, una fila por borde.
- **Objetivo 1, HO tardío:** y_late = 1 si n_late + n_early + n_wrong > 0 en el borde. En v1 hay 95 positivos;
  prematuros y a celda equivocada = 0.
- **Objetivo 2, ping-pong:** y_pp = n_pp_1s, cantidad de PP con T_pp = 1 s en el borde. En v1: 438 bordes con 0,
  5 con 1 y 5 con 2.
- **Variables:** margen = offset + hys (dB), offset (dB), hys (dB), TTT (ms), velocidad (km/h, continua) y
  tipo de borde (intra = 0, S1 = 1).
- **Limitación declarada:** el objetivo de PP tiene solo 10 bordes positivos. El término de PP del modelo es débil y
  su incertidumbre se refleja en el bootstrap.

**Modelos** (hiperparámetros fijos, sin búsqueda; `random_state = 20261021`):
- **(a) GLM:**
  - logístico para y_late y Poisson para y_pp;
  - covariables estandarizadas: margen, offset, TTT, log(velocidad), tipo de borde, margen × log(velocidad) y
    TTT × log(velocidad). hys no entra como variable aparte, porque es margen − offset (colinealidad perfecta);
  - penalización L2 con C = 1, porque y_late está casi separado por el margen. Implementación: `LogisticRegression` y
    `PoissonRegressor(alpha = 1/n)` de scikit-learn 1.9.1.
- **(b) Gradient boosting con monotonía:**
  - `HistGradientBoostingClassifier` (y_late) y `HistGradientBoostingRegressor(loss = "poisson")` (y_pp);
  - restricciones: margen y TTT **no decrecientes** en y_late y **no crecientes** en y_pp; el resto sin restricción;
  - max_iter = 200, learning_rate = 0,05, max_depth = 3, min_samples_leaf = 20, l2_regularization = 1.
- **(c) Bosque aleatorio** (comparación):
  - `RandomForestClassifier` (y_late) y `RandomForestRegressor(criterion = "poisson")` (y_pp);
  - n_estimators = 500, min_samples_leaf = 5.

**Selección del modelo final** (criterio fijado antes de ver resultados):
- **Validación cruzada dejando una velocidad fuera** (3 pliegues: 3, 30 y 60 km/h). Se entrena con las otras dos
  velocidades y se evalúa en la que quedó fuera.
- **Pérdida por pliegue:** L = log-loss(y_late) + 0,25 · devianza de Poisson media(y_pp). El factor 0,25 es el mismo w
  de J.
- **Pérdida del modelo:** media de las 3 L, con igual peso por pliegue.
- **Se elige la pérdida menor.** Si la diferencia con el siguiente es < 1 % relativo, se elige el más simple en el
  orden GLM < GB < RF.
- Se informan la pérdida por pliegue y las dos componentes por separado.
- Para que la recomendación no viole la física, el modelo final debe ser monótono en margen y TTT en el rango
  candidato (P(tardío) no decreciente; E[PP] no creciente). Esto se verifica sobre la grilla de candidatos: si el modelo
  elegido viola la monotonía en más del 5 % de los pares vecinos, se pasa al siguiente modelo por pérdida y se informa.
- El modelo final se reentrena con las 3 velocidades.

**Recomendación por velocidad v ∈ {3, 30, 45, 60} km/h:**
- **Candidatos:** solo valores válidos del IE y dentro del rango medido:
  - offset ∈ {0; 0,5; …; 6} dB y hys ∈ {0; 0,5; …; 3} dB (pasos de 0,5 dB);
  - TTT ∈ {128, 160, 256, 320, 480, 512, 640} ms (valores de 36.331 entre 128 y 640 ms);
  - 13 × 7 × 7 = 637 candidatos.
- **J esperada por borde:** J(c, v) = Σ_tipo π_v(tipo) · [P(tardío | c, v, tipo) + 0,25 · E[PP | c, v, tipo]], con la
  mezcla de bordes de la validación: π₃(intra) = 1; π_{30,45,60}(intra) = 1/3 y π(S1) = 2/3.
- **Incertidumbre:** 200 réplicas bootstrap del modelo final. Cada réplica remuestrea los bordes con reemplazo,
  estratificando por (velocidad, índice de borde), y se reentrena con los mismos hiperparámetros (semilla 20261021).
- **Recomendación ML:** el argmin del **P90 de J** sobre las 200 réplicas.
  - Hay empate si el P90 está a ≤ 0,01 del mínimo.
  - Se desempata por: (i) mayor d_late; (ii) mayor d_pp; (iii) menor |offset − 3| + |hys − 0|; (iv) TTT más cercano a
    480.
- **También se informa** el argmin de la **J media** (mismo desempate), sin que entre en la comparación.
- **Distancias a los bordes** (con el modelo final, predicción media, a la velocidad v y con el mismo TTT):
  - **d_late** = m_late(TTT) − margen(c), donde m_late(TTT) es el menor margen, entre los candidatos con ese TTT, cuya
    P(tardío) media ponderada por π_v es ≥ 0,10 (umbral_hof). Si no existe, d_late = 9 − margen(c) y se marca como
    censurada ("≥").
  - **d_pp** = margen(c) − m_pp(TTT), donde m_pp(TTT) es el mayor margen con E[PP] ≥ 0,40 (umbral_pp). Si no existe,
    d_pp = margen(c) y se marca como censurada.
  - Ambas se informan para ML, RULE-mal, RULE-def y DEF.
- 45 km/h se predice con velocidad = 45 (continua), sin datos de esa velocidad.

**Salidas:**
- `results/ml_cv.csv`: pérdidas por modelo y pliegue.
- `results/ml_recomendaciones.csv`: argmin del P90 y de la media, P90 y media de J, y d_late y d_pp por velocidad,
  también para las configuraciones de referencia.
- `results/figs/ml_mapa_j.png`.
- Código: `analysis/ml_train.py`, commiteado antes de entrenar.

## 3. Escenarios y semillas

| Velocidad | Bordes por corrida | Ventana | Duración estimada | Semillas |
|---|---|---|---|---|
| 3 km/h | 1 (intra) | ±150 m | 396 s | DEF, RULE, ML: 1001–1010; OG1, OG2: 1001–1005 |
| 30 km/h | 3 (intra, S1, S1) | ±200 m | 252 s | ídem |
| **45 km/h (no vista)** | 3 | ±350 m | 240 s | ídem |
| 60 km/h | 3 | ±500 m | 207 s | ídem |

- **Limitación a 3 km/h (declarada).** A 3 km/h cada corrida cruza ~1 borde a paso de peatón, y el corredor solo
  deja ~6 min en la ventana. En el barrido v1 no hubo **ningún** ping-pong a 3 km/h (64 bordes), y la validación
  tampoco podrá observarlo con esta geometría. Por eso todo lo que se diga del ping-pong a 3 km/h (incluido que el ML
  recomiende margen 0 dB) es una extrapolación del modelo y no algo medido. **Propuesta (no implementada):** ver §9.
- El canal, el modelo de interferencia (`ue`, Qout = −8 dB), los temporizadores y los binarios son idénticos a los
  del barrido v1 (`docs/manifest_barrido_v1.md`).
- **Semillas comunes (CRN):** a una misma velocidad, todas las configuraciones usan la misma trayectoria de cada
  semilla, así que las comparaciones son pareadas por borde.
- **Determinismo** (bitácora del 2026-10-21): con la misma semilla, los KPI de conteo coincidieron, pero los
  instantes varían ±70 ms. Esa variabilidad entra en el error por semilla; no se agregan repeticiones.

### Orden y congelamiento (obligatorio)

1. **El ML y RULE usan solo el barrido v1** (tag `barrido-v1`). Ninguna corrida de validación (semillas 1001–1010) se
   usa para entrenar, ajustar hiperparámetros, elegir w o T_pp, ni para cambiar la regla de selección del ML o la
   especificación de RULE (§2.1). RULE se ejecuta offline sobre `results/kpi_por_combinacion.csv`.
2. Se entrena el modelo, se aplica la regla de selección del §2 y se escribe
   `configs/validation_configs.yaml` con la configuración (offset/hys/TTT) de **DEF, RULE-mal, RULE-def, ML, OG1, OG2 y REF-SS para cada
   velocidad, incluida la de 45 km/h**, junto con el hash del dataset (`sha256` de `data/dataset.csv`).
3. Ese archivo, el código del modelo y el plan `validation` de `sweep_plan.yaml` se **commitean y se taguean
   (`validacion-congelada`) antes de la primera corrida de validación**. El hash de ese commit se cita en el informe.
4. `sweep.py --plan validation` se niega a correr si `configs/validation_configs.yaml` tiene cambios sin commitear
   (se agrega como control al implementar el plan).
5. Cualquier cambio posterior a esas configuraciones es un **desvío**: se documenta, y los resultados de las corridas
   ya hechas se informan igual.

## 4. Métricas

- **Primaria:** J por borde (w = 0,25, T_pp = 1 s).
- **Método del intervalo (fijo): bootstrap por semilla, pareado.**
  1. Para cada velocidad v, semilla s y configuración c se calcula J_{v,s,c} = (fallos + w·PP1) / bordes de esa
     corrida.
  2. Diferencia pareada: D_{v,s} = J_{v,s,ML} − J_{v,s,ref}, donde ref es la configuración de comparación. Es pareada
     porque, con CRN, todas las configuraciones comparten la trayectoria de cada semilla.
  3. Se remuestrean las **n semillas con reemplazo** (la semilla es la unidad independiente; los bordes de una misma
     corrida no se remuestrean por separado). B = 10 000 réplicas, semilla del RNG = 20261021. n = 10 en las
     comparaciones ML–DEF y ML–RULE; n = 5 en OG1/OG2 (§3).
  4. El estadístico es la media de D sobre las semillas remuestreadas, y el IC 95 % es el de percentiles 2,5–97,5.
  5. Para el agregado de 3/30/60 km/h se remuestrea la semilla dentro de cada velocidad (bootstrap estratificado) y se
     promedia D ponderando por bordes.
- **IC t pareado:** media(D) ± t_{0,975; gl} · sd(D)/√n, con **gl = n − 1**: gl = 9 con 10 semillas y gl = 4 con 5
  semillas. Para el agregado se usa la media ponderada de las D por velocidad y gl = n − 1 sobre las semillas.
- **Regla de decisión: el más conservador de los dos.** Para no inferioridad se usa el **mayor** de los dos límites
  superiores del IC 95 %. Para la superioridad exploratoria también se usa el mayor de los dos límites superiores, y
  se declara superioridad solo si es < 0.
- **Limitaciones declaradas de la resolución con pocas semillas:**
  - **5 semillas:** el bootstrap tiene solo C(9, 5) = **126 remuestreos distintos**, así que el IC por percentiles es
    discreto y tiende a quedar estrecho. La prueba exacta de signos (permutación de los signos de D) tiene
    2⁵ = 32 asignaciones, por lo que **el p mínimo alcanzable es 1/32 = 0,031** (unilateral). Por eso el IC t
    (gl = 4, t = 2,776) suele ser el conservador.
  - **10 semillas:** C(19, 10) = 92 378 remuestreos distintos; la prueba de signos tiene 2¹⁰ = 1024 asignaciones
    (p mínimo de 1/1024); t_{0,975; 9} = 2,262.
  - La prueba de signos se informa como complemento y no entra en la regla de decisión.
- **Secundarias:**
  - fallos/borde (Garwood);
  - PP/borde con T_pp = 1, 2 y 5 s;
  - HOF (Wilson);
  - HO/borde;
  - interrupción total por borde (suma de los huecos de ping de HO y RLF);
  - mediana de la interrupción por HO.
- Se reportan por velocidad y agregadas (3/30/60), con 45 km/h por separado.

## 5. Criterios de éxito (fijados antes de ver los datos)

- **Margen de no inferioridad (fijo): δ = 0,10 de J por borde** (w = 0,25).
  - Equivale a 1 fallo de HO de más cada 10 bordes, o a 4 ping-pong (T_pp = 1 s) de más cada 10 bordes.
  - En tiempo: 0,10 × 444 ms ≈ **44 ms de interrupción extra por borde**, menos que la interrupción de un solo HO
    exitoso (75 ms). Es una degradación que el usuario no percibe frente a lo que ya cuesta cruzar un borde.
  - Frente a la grilla del barrido v1 (`results/figs/costo_margen_ttt.png`, T_pp = 1 s): un solo fallo de más en
    una corrida de 3 bordes ya suma 0,33 > δ, así que **cualquier corrimiento hacia la zona de HO tardío queda fuera**.
    En cambio, un PP de más en 3 bordes suma solo 0,083 < δ: **δ es permisivo con un ping-pong aislado**, de forma
    coherente con w (un PP cuesta ≈ 1/4 de un RLF). Es una limitación declarada; la sensibilidad con T_pp = 2 y 5 s
    lo muestra.
  - Con J_sep (w separado) se usa el mismo δ.
- **H1, no inferioridad frente a DEF y frente a RULE:** en cada velocidad (3, 30 y 60 km/h; 10 semillas), el límite
  superior conservador del IC 95 % (§4) de J(ML) − J(DEF) y el de J(ML) − J(RULE) deben ser ≤ δ.
- **H2, generalización a 45 km/h:** lo mismo a 45 km/h (10 semillas), velocidad que no está en el entrenamiento.
- **H3, modelo calibrado:** la J observada en OG1 y OG2 queda dentro del intervalo de predicción del 95 % del modelo
  (comprueba que el modelo interpola fuera de la grilla).
- **Superioridad** (exploratoria, no es criterio de éxito): J(ML) < J(DEF), o J(ML) < J(RULE), con el límite superior
  conservador < 0.

**Interpretación preregistrada del peso w.** Con w = 0,25 un ping-pong cuesta un cuarto de un fallo, así que
**acercarse al borde de ping-pong es barato por diseño**: una configuración con margen bajo que agregue algún PP
aislado puede salir con J menor que una que corra el riesgo de un HO tardío. Si el ML principal resulta peor que DEF o
que RULE por exceso de PP, se lee como una consecuencia de w y de la ventana T_pp = 1 s, no como un fallo del modelo.
Con el modelo ya entrenado y sin correr nada (`analysis/ml_robusto.py`, `results/ml_robusto_y_w.csv`), **w = 0,5 y
w = 1 no cambian la recomendación del ML principal** (2/0/160 a 30, 45 y 60 km/h). A 3 km/h pasa de 0/0/640 a 2/0/320.
El motivo es que 260–420 de los 637 candidatos empatan (P90 ≤ mín + 0,01), así que la recomendación la decide el
desempate, no w.

**Interpretación del ML (agregada el 2026-10-21, sin cambiar nada de lo congelado).** El P90 de J forma una
**meseta**: entre 262 y 417 de los 637 candidatos (según la velocidad) quedan a ≤ 0,01 del mínimo. Por eso **la
recomendación puntual del ML está determinada por el desempate**, no por el modelo. El resultado principal del ML es
el **mapa de la región segura por velocidad** (`results/figs/ml_region_segura.png`, `results/ml_region_segura.csv`):
- DEF, ML y ML-robusto caen dentro de la meseta en las 4 velocidades; RULE-mal queda fuera en las 4.
- La meseta se estrecha con la velocidad (417 → 329 → 262 candidatos), sobre todo con TTT largo: a 60 km/h ningún
  candidato con TTT = 640 ms está en la meseta.

H1–H3 se evalúan igual con la configuración puntual congelada. Se informa además si la validación confirma la forma de
la región segura.

**Expectativa honesta:** en el barrido v1, DEF cae en la zona segura (margen de 3 dB) a 3, 30 y 60 km/h. Lo más
probable es que el ML no supere a DEF y que su aporte sea la **robustez**: alejarse de las fronteras y adaptarse a la
velocidad. Si el ML queda peor que DEF (H1 falla), se informa así.

## 6. Tamaño y tiempo

| Configuración | Velocidades | Semillas | Corridas | Tiempo |
|---|---|---|---|---|
| DEF | 3, 30, 45, 60 | 1001–1010 | 40 | 10 × 1095 s = 10 950 s |
| ML | 3, 30, 45, 60 | 1001–1010 | 40 | 10 950 s |
| RULE-mal (= RULE) | 3, 30, 45, 60 | 1001–1010 | 40 | 10 950 s |
| RULE-def (control) | 30, 60 | 1001–1005 | 10 | 5 × (252 + 207) s = 2 295 s |
| OG1, OG2 | 3, 30, 45, 60 | 1001–1005 | 2 × 20 = 40 | 2 × 5 × 1095 s = 10 950 s |
| REF-SS (referencia) | 30, 45, 60 (a 3 km/h = DEF) | 1001–1005 | 15 | 5 × 699 s = 3 495 s |
| **Total confirmatorio** | | | **185** | **49 590 s ≈ 13,8 h** |
| ML-robusto (exploratorio, §8) | 3 (5 semillas); 30, 45, 60 (10) | 1001–1005 / 1001–1010 | 5 + 30 = 35 | 5 × 396 + 10 × 699 = 8 970 s |
| **Total** | | | **220** | **58 560 s ≈ 16,3 h**, más ~3 % de reintentos ≈ **16,8 h** |

1095 s = 396 + 252 + 240 + 207 (una corrida por velocidad); 699 s = 252 + 240 + 207.

- Si dos configuraciones coinciden en alguna velocidad (por ejemplo, ML = RULE), esas corridas se comparten (D = 0
  en esa comparación) y el total baja.
- **No entra en una noche:** `sweep.py --plan validation` corre primero el brazo confirmatorio (por semilla, intercalando
  velocidades) y después el exploratorio, y se puede cortar y reanudar. Se necesitan 2 sesiones de ~8 h. Opcional:
  `--arm confirmatorio` y `--arm exploratorio` por separado. `sweep.py --plan validation --dry-run` estima 16,6 h
  (usa 30 s de overhead por corrida).
- **Bordes por configuración:** con 10 semillas, 10 a 3 km/h y 30 a 30/45/60 km/h; con 5 semillas (OG), 5 y 15.
- **Potencia:** a 3 km/h, con 10 bordes, solo se detectan diferencias de ≳ 0,3 fallos por borde. Es una limitación
  declarada.

## 7. Qué se publica pase lo que pase

- Tabla completa de J y de las métricas secundarias de las 5 configuraciones × 4 velocidades, más REF-SS como
  referencia.
- Recorrido de RULE-mal y RULE-def por velocidad (§2.1).
- Resultado de H1–H3.
- Sensibilidad a w (único y separado por tipo de borde) y a T_pp (2 y 5 s).
- Lista de desvíos respecto de este plan.

## 8. Desvíos respecto del preregistro

| Fecha | Desvío | Momento | Efecto sobre las conclusiones |
|---|---|---|---|
| 2026-10-21 | §2.2 reemplazó la regla de selección del ML de §2 | Antes de entrenar ningún modelo | Ninguno (no se había visto ningún resultado del ML) |
| 2026-10-21 | **Brazo exploratorio ML-robusto** | **Después** de ver las recomendaciones del ML principal (2/0/160, a 0,5 dB del borde de PP a 30 y 45 km/h) y **antes** de cualquier dato de validación | **Ninguno sobre las conclusiones confirmatorias.** Sus resultados son exploratorios |
| 2026-10-25 | Construcción del intervalo de predicción de H3 (no especificada): simulación de los bordes por réplica bootstrap del GB (Bernoulli/Poisson). Agregado de ML-robusto con las 5 semillas comunes. Interrupción por borde sin contar dos veces un mismo hueco | **Después** de ver los datos de validación | H3 se cumple igual con cualquier IP que incluya J = 0 (OG1 y OG2 sin eventos); el resto no toca H1/H2 |

**ML-robusto (exploratorio).**
- Usa el **mismo GB** ya entrenado (`analysis/ml_robusto.py` lo reconstruye con los mismos datos, hiperparámetros y
  semilla, y verifica que reproduce `results/ml_recomendaciones.csv` antes de usarlo), el mismo P90 de J con w = 0,25
  y el mismo criterio de empate (≤ 0,01).
- Solo cambia el desempate: (i) mayor **min(d_late, d_pp)**; (ii) mayor d_late; (iii) menor |offset − 3| + hys;
  (iv) TTT más cercano a 480.
- **Configuraciones:** 3 km/h **3/1/320**; 30 y 45 km/h **3/1,5/160**; 60 km/h **3/1/160**.
- **Corridas:** 10 semillas (1001–1010) a 30, 45 y 60 km/h, y 5 semillas (1001–1005) a 3 km/h. Son 35 corridas.
- **Análisis:** J(ML-robusto) − J(DEF), J(ML-robusto) − J(RULE-mal) y J(ML-robusto) − J(ML), con el mismo método
  (§4), informados como **exploratorios**. No entran en H1–H3 ni modifican su resultado.
- La sección `configs` de `configs/validation_configs.yaml` (tag `validacion-congelada`) no cambió. ML-robusto está en
  la sección separada `exploratory` (tag `validacion-exploratoria`).

## 9. Peatón que permanece en el borde — propuesta original (implementada en §9.1)

**Objetivo.** Medir el ping-pong a 3 km/h, que con la geometría actual no se puede observar (§3).

**Escenario.** Sin fast fading, un UE quieto ve un canal constante y no puede generar ping-pong. Por eso el peatón
tiene que moverse. Se propone:
- llegar al borde intra-eNB (C1–C2) en tránsito a 60 km/h;
- hacer un **vaivén a 3 km/h de ±25 m alrededor del borde durante 300 s**: ~5 idas y vueltas, cruzando la zona de
  igualdad de RSRP unas 10 veces dentro de la longitud de correlación del sombreado (50 m);
- mismo canal, interferencia, temporizadores y binarios.

Duración ≈ 300 s de vaivén + ~36 s de llegada y arranque/apagado ≈ **340 s por corrida**.

**Diseño sugerido:**
- **Mínimo:** 6 configuraciones (margen 0, 1, 2 y 3 dB con TTT 160, más DEF y ML 0/0/640) × 5 semillas = 30 corridas
  ≈ **2,8 h**.
- **Completo:** margen {0, 1, 2, 3} × TTT {160, 640} + DEF + ML-robusto = 10 configuraciones × 10 semillas = 100 corridas
  ≈ **9,4 h**.

**Calendario:** el **diseño mínimo (30 corridas, ≈ 2,8 h)** queda como **tercera sesión, después de la validación**
(sesiones 1 y 2). Se implementa y se preregistra cuando la validación haya terminado; no antes.

**Requiere:**
- un nuevo modo de trayectoria en `orchestrator/trajectory.py` (vaivén acotado);
- su propio plan preregistrado.

No forma parte de esta validación.


### 9.1 Implementación y preregistro del diseño mínimo (2026-10-25, antes de correr nada)

Se implementó después de la validación, como estaba previsto, en el mismo plan de corridas que la replicación (§10),
que va primero: `sweep.py --plan replicacion`, brazo `peaton`. **Es solo descriptivo: no tiene hipótesis ni
criterio de éxito.**

**Dos correcciones a la propuesta de arriba:**
1. **La cuenta de cruces estaba mal.** A 3 km/h (0,83 m/s), en 300 s se recorren 250 m. Con ±25 m, eso son **5 cruces
   del centro (2,5 idas y vueltas)**, no 10. Se mantienen ±25 m y 300 s, como en la propuesta, y se corrige la cuenta.
2. **Centro del vaivén.** Con σ = 6 dB, el punto donde R_C1 = R_C2 se reparte ±150 m alrededor del borde geométrico
   (500 m). Un vaivén de ±25 m sobre los 500 m no cruzaría ese punto en muchas semillas. Por eso el vaivén se centra
   en el cruce de R_C1 − R_C2 **más cercano a 500 m dentro de ±150 m**, calculado con el canal de esa semilla (sin
   mirar ningún resultado). Si no hay cruce, se usa 500 m. Se registra en `traj.json` (`borde.centro_m`).

**Trayectoria** (`orchestrator/trajectory.py --mode borde`):
- Arranca 300 m antes del extremo inferior del vaivén, donde C1 domina por 18–31 dB en las semillas 3001–3005.
- Llega en tránsito a 60 km/h y hace el vaivén a 3 km/h durante 300 s, más 3 s de cola.
- Dura ≈ 321 s por corrida.
- El sombreado es función de la posición: al pasar de nuevo por un punto se ve el mismo canal.
- En las 5 semillas, R_C2 − R_C1 recorre dentro del vaivén rangos de [−2,9; +3,6] a [−7,2; +9,1] dB.
- Un único "borde" (intra-eNB), cuya ventana es todo el vaivén. Por eso los KPI "por borde" son **por corrida
  de 300 s**.
- El modo `corredor` no cambió: se verificó que las trayectorias salen idénticas byte a byte en 3, 30, 45 y 60 km/h.

**Diseño** (`configs/replicacion_configs.yaml`, sección `peaton`; semillas **3001–3005**, CRN entre configuraciones):

| ID | offset / hys / TTT | Margen |
|---|---|---|
| M0 | 0 / 0 / 160 | 0 dB |
| M1 | 1 / 0 / 160 | 1 dB |
| M2 | 2 / 0 / 160 | 2 dB |
| M3 | 3 / 0 / 160 | 3 dB |
| DEF | 3 / 0 / 480 | 3 dB |
| ML | 0 / 0 / 640 (ML principal a 3 km/h) | 0 dB |

6 configuraciones × 5 semillas = **30 corridas** ≈ 2,9 h.

**Métricas** (`analysis/replicacion.py`, sección del peatón; media por corrida e IC 95 % bootstrap por semilla):
- HO exitosos;
- PP con T_pp = 1, 2 y 5 s;
- fallos (tardío, prematuro y a celda equivocada);
- interrupción total en ms (huecos de ping de HO y RLF, sin contar dos veces un mismo hueco).

**Qué se espera ver (sin criterio de éxito):** que los HO y el PP bajen al aumentar el margen y el TTT. También se
contrasta lo que vio la validación a 3 km/h: la oscilación lenta del ML (0/0/640) y que J no la registre.

## 10. Replicación confirmatoria de ML-robusto (preregistrada el 2026-10-25, antes de correr nada)

**Justificación.** El brazo exploratorio de §8 (ML-robusto) fue el único sin fallos ni ping-pong de 1 s en la
validación, y no tiene la fragilidad del ML principal frente a w y T_pp (bitácora del 2026-10-25). Como ese brazo se
agregó después de ver las recomendaciones del ML y sus resultados son exploratorios, **no** se lo puede declarar
confirmado con los mismos datos. Esta replicación lo prueba con semillas nuevas. **Los datos de validación (semillas
1001–1010) no se reutilizan**: no entran en el análisis ni se agregan a las nuevas corridas.

**Configuraciones** (`configs/replicacion_configs.yaml`, tag `replicacion-congelada`):
- `ML-robusto`: 3 km/h 3/1/320; 30 y 45 km/h 3/1,5/160; 60 km/h 3/1/160. Son las mismas de §8, sin cambios
  (`analysis/replicacion.py` verifica que coinciden con `validation_configs.yaml`).
- `DEF`: 3/0/480 en todas las velocidades.

**Escenario y semillas:**
- 3, 30, 45 y 60 km/h, con la misma geometría, canal, interferencia, temporizadores y binarios que la validación (§3).
- **Semillas 2001–2010** en las cuatro velocidades, con semillas comunes (CRN) entre las dos configuraciones.
- 2 configuraciones × 4 velocidades × 10 semillas = **80 corridas**.
- Las corridas se lanzan con `sweep.py --plan replicacion`, que se niega a correr si hay cambios sin commitear o si la
  sección `replicacion` del archivo difiere de la del tag.

**Hipótesis primaria (R1): no inferioridad con δ = 0,10.**
- Para cada velocidad v ∈ {3, 30, 45, 60} y cada especificación S ∈ {(w = 0,25; T_pp = 1 s), (w = 0,5; T_pp = 1 s),
  (w = 0,25; T_pp = 2 s)}, el límite superior conservador del IC 95 % de D = J(ML-robusto) − J(DEF) debe ser ≤ 0,10.
- **R1 se cumple solo si se cumplen las 12 condiciones.** Es una prueba de intersección-unión, así que no requiere
  corrección por multiplicidad. No hay agregado entre velocidades.
- J por corrida = (fallos + w · PP_{T_pp}) / bordes, como en §1.

**Hipótesis secundaria (R2):** HO/borde(ML-robusto) − HO/borde(DEF) ≤ 0,5 en cada velocidad, con la misma regla de
decisión. No afecta a R1.

**Regla de decisión (la misma de §4):**
- D pareada por semilla.
- Bootstrap por semilla: B = 10 000, RNG 20261021, percentiles 2,5–97,5.
- IC t pareado con gl = n − 1 = 9.
- Se usa el **mayor** de los dos límites superiores. Si D es constante, el IC t degenera en la media.
- La prueba exacta de signos se informa como complemento y no entra en la decisión.

**Corridas fallidas:**
- `sweep.py` reintenta hasta 2 veces y se reanuda con el mismo comando.
- Si una corrida no se puede completar, la semilla se excluye **en esa velocidad para las dos configuraciones** y se
  informa (n < 10).

**Se publica pase lo que pase** (`results/replicacion_resumen.txt`):
- R1 y R2 con todas sus D e IC;
- tabla descriptiva (fallos, PP con 1, 2 y 5 s, HO/borde e interrupción por borde con IC bootstrap);
- límites superiores con w ∈ {0,1; 0,25; 0,5; 1} × T_pp ∈ {1, 2, 5} s (descriptivo).

**Limitaciones declaradas:**
- **Potencia a 3 km/h:** con 1 borde por corrida y 10 semillas, solo se detectan diferencias grandes.
- **R2 a 3 km/h es ruidosa.** El número de HO por corrida varía mucho entre semillas. Al probar el código (ver abajo),
  con 5 semillas el límite superior t superó 0,5 aunque ML-robusto hizo *menos* HO que DEF. Con 10 semillas debería
  estrecharse, pero R2 puede fallar a 3 km/h por varianza y no por sesgo; si pasa, se informa así.
- **Regresión a la media:** ML-robusto se eligió para replicar *porque* le fue bien en la validación. Es esperable
  que en la replicación tenga algún evento.

**Código:**
- `analysis/replicacion.py` queda fijado en el mismo commit que este texto.
- Antes del tag se probó solo su funcionamiento, sobre una copia de los datos de validación con las semillas
  1001–1010. Ese resultado no se usa para nada: no es una replicación.

**Tiempo:** ver `sweep.py --plan replicacion --dry-run` (80 corridas ≈ 6–7 h, además del peatón de §9, que va después
en el mismo plan).
