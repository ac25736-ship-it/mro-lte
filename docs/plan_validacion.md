# Plan de validación preregistrado — Fase 6

Redactado el 2026-10-21 y revisado el mismo día (δ y método del intervalo fijados, w separado por tipo de borde), **antes** de entrenar el modelo y de correr ninguna validación. Cualquier desvío posterior se
anota en la bitácora con su motivo. Datos de entrenamiento: barrido v1 (tag `barrido-v1`, `data/dataset.csv`).

## 1. Función de costo y elección de w

J = HOF/borde + w · PP/borde, donde HOF incluye los fallos tardíos, prematuros y a celda equivocada, y PP es el
ping-pong con T = 5 s.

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
| `RULE` | 3 / 0 / TTT × factor de escala por estado de movilidad (TS 36.331 `speedStatePars`): normal ×1 (3 km/h) → 480; medium ×0,75 (30 y 45 km/h) → **320**; high ×0,5 (60 km/h) → **256** | MRO por reglas (escalado estándar del TTT) |
| `ML` | argmin de la J predicha por velocidad, con w = 0,25 | Fase 6, modelo entrenado solo con el barrido v1 |
| `OG1` | 3,5 / 0,5 / 320 (margen de 4 dB, TTT fuera de la grilla) | Fuera de la grilla, centro de la zona segura |
| `OG2` | 1 / 1,5 / 160 (margen de 2,5 dB) | Fuera de la grilla, en el borde entre la zona de ping-pong y la segura |

- `RULE` a 3 km/h coincide con `DEF` y se corre una sola vez.
- **Regla de selección del ML** (fija desde ahora):
  1. modelo de conteos por borde: GLM de Poisson o binomial para fallos y PP, con covariables margen, offset, TTT,
     log(velocidad) e interacciones margen × velocidad y TTT × velocidad;
  2. candidatos: offset y hys en pasos de 0,5 dB en [0, 6] y [0, 3]; TTT ∈ {128, 160, 256, 320, 480, 512, 640};
  3. se elige el argmin de la J predicha. Ante un empate (diferencia < 0,02), se elige el candidato más alejado de
     ambas fronteras (máxima distancia en margen a la zona con J predicha > 0,1).
  
  Se valida con CV agrupada por borde. A 45 km/h la recomendación sale del modelo, sin datos de esa velocidad.

## 3. Escenarios y semillas

| Velocidad | Bordes por corrida | Ventana | Duración estimada | Semillas |
|---|---|---|---|---|
| 3 km/h | 1 (intra) | ±150 m | 396 s | 1001–1005 |
| 30 km/h | 3 (intra, S1, S1) | ±200 m | 252 s | 1001–1005 |
| **45 km/h (no vista)** | 3 | ±350 m | 240 s | 1001–1005 |
| 60 km/h | 3 | ±500 m | 207 s | 1001–1005 |

- El canal, el modelo de interferencia (`ue`, Qout = −8 dB), los temporizadores y los binarios son idénticos a los
  del barrido v1 (`docs/manifest_barrido_v1.md`).
- **Semillas comunes (CRN):** a una misma velocidad, todas las configuraciones usan la misma trayectoria de cada
  semilla, así que las comparaciones son pareadas por borde.
- Si la prueba de determinismo (bitácora del 2026-10-21) muestra variabilidad con la misma semilla, se mantiene el
  diseño. La variabilidad entra en el error y se informa.

## 4. Métricas

- **Primaria:** J por borde (w = 0,25).
- **Método del intervalo (fijo): bootstrap por semilla, pareado.**
  1. Para cada velocidad v, semilla s y configuración c se calcula J_{v,s,c} = (fallos + w·PP5) / bordes de esa
     corrida.
  2. Diferencia pareada: D_{v,s} = J_{v,s,ML} − J_{v,s,ref}, donde ref es la configuración de comparación. Es pareada
     porque, con CRN, todas las configuraciones comparten la trayectoria de cada semilla.
  3. Se remuestrean las **5 semillas con reemplazo** (la semilla es la unidad independiente; los bordes de una misma
     corrida no se remuestrean por separado). B = 10 000 réplicas, semilla del RNG = 20261021.
  4. El estadístico es la media de D sobre las semillas remuestreadas, y el IC 95 % es el de percentiles 2,5–97,5.
  5. Para el agregado de 3/30/60 km/h se remuestrea la semilla dentro de cada velocidad (bootstrap estratificado) y se
     promedia D ponderando por bordes.
  6. **Limitación declarada:** con 5 semillas solo hay 126 remuestras distintas y el IC por percentiles queda
     estrecho. Como complemento se informa la prueba exacta de permutación de signos de D sobre las 5 semillas
     (2⁵ = 32 permutaciones, unilateral). Las decisiones H1/H2 se toman **solo** con el IC bootstrap.
- **Secundarias:**
  - fallos/borde (Garwood);
  - PP5/borde;
  - HOF (Wilson);
  - HO/borde;
  - interrupción total por borde (suma de los huecos de ping de HO y RLF);
  - mediana de la interrupción por HO.
- Se reportan por velocidad y agregadas (3/30/60), con 45 km/h por separado.

## 5. Criterios de éxito (fijados antes de ver los datos)

- **Margen de no inferioridad (fijo): δ = 0,10 de J por borde** (w = 0,25).
  - Equivale a 1 fallo de HO de más cada 10 bordes, o a 4 ping-pong de más cada 10 bordes.
  - En tiempo: 0,10 × 444 ms ≈ **44 ms de interrupción extra por borde**, menos que la interrupción de un solo HO
    exitoso (75 ms). Es una degradación que el usuario no percibe frente a lo que ya cuesta cruzar un borde.
  - Es menor que el menor salto entre celdas vecinas de la grilla del barrido v1 (0,17–0,33 por borde, ver
    `results/figs/costo_margen_ttt.png`), así que una configuración que caiga una fila hacia la zona de problemas
    queda fuera.
  - Con J_sep (w separado) se usa el mismo δ.
- **H1, no inferioridad frente a DEF:** en cada velocidad, el límite superior del IC 95 % (bootstrap por semilla) de
  J(ML) − J(DEF) debe ser ≤ δ.
- **H2, generalización a 45 km/h:** a 45 km/h, el límite superior del IC 95 % (bootstrap por semilla) de
  J(ML) − J(DEF) y el de J(ML) − J(RULE) deben ser ≤ δ.
- **H3, modelo calibrado:** la J observada en OG1 y OG2 queda dentro del intervalo de predicción del 95 % del modelo
  (comprueba que el modelo interpola fuera de la grilla).
- **Superioridad** (exploratoria, no es criterio de éxito): J(ML) < J(DEF) con un IC que excluye el 0.

**Expectativa honesta:** en el barrido v1, DEF cae en la zona segura (margen de 3 dB) a 3, 30 y 60 km/h. Lo más
probable es que el ML no supere a DEF y que su aporte sea la **robustez**: alejarse de las fronteras y adaptarse a la
velocidad. Si el ML queda peor que DEF (H1 falla), se informa así.

## 6. Tamaño y tiempo

- 5 configuraciones × 4 velocidades × 5 semillas = 100 corridas; menos 5 por RULE = DEF a 3 km/h, quedan **95**.
- Bordes: 3 km/h → 5 por configuración; 30, 45 y 60 km/h → 15 por configuración.
- Tiempo: 5 × (4 × 396 + 5 × 252 + 5 × 240 + 5 × 207) s ≈ 25 400 s ≈ **7,1 h**, más ~3 % de reintentos ≈ **7,3 h**.
  Es una noche, con el mismo `sweep.py` (plan `validation`, por agregar a `configs/sweep_plan.yaml`).
- **Potencia:** con 5 bordes por configuración, a 3 km/h solo se detectan diferencias grandes (≥ 0,5 fallos/borde).
  Es una limitación declarada.

## 7. Qué se publica pase lo que pase

- Tabla completa de J y de las métricas secundarias de las 5 configuraciones × 4 velocidades.
- Resultado de H1–H3.
- Sensibilidad a w.
- Lista de desvíos respecto de este plan.
