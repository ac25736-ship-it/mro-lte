# Pre-registro de extensiones: velocidades altas y escenarios urbanos

**Estado:** BORRADOR — pendiente de aprobación del grupo
**Fecha de redacción:** 25 de octubre de 2026
**Rama:** `alex/decision-r1` (o la que defina el grupo)
**Tag al aprobar:** `prereg-extensiones-v1`

> Este documento se aprueba y se taguea **antes** de correr cualquier corrida de las extensiones, incluidos los pilotos. Las marcas `[COMPLETAR]` son datos del repositorio que hay que confirmar antes de aprobar.

---

## 0. Qué no cambia

- La replicación congelada (§10, `analysis/replicacion.py`, el YAML congelado y los tags `82a6f9d` y `e0ce0aa`) se ejecuta y se analiza **tal como está**, con las decisiones D1, D2, D3 y D5 de `docs/propuesta_decision_R1.md`.
- Las extensiones de este documento son **análisis aparte**. Sus resultados no reemplazan ni reinterpretan R1, y R1 no se usa para decidir nada de las extensiones.
- La definición de J y de fallo es la del código congelado (D2): J = HOF + w·PP, con `w = [COMPLETAR]`. Los `rlf_otro` se informan aparte en todas las condiciones.

## 1. Motivación

En la validación, la configuración por defecto de srsENB (DEF: `a3_offset = 6`, es decir, 3 dB reales; Hys 0 dB; TTT 480 ms) obtuvo J = 0 a 3, 30 y 45 km/h. Con ese **efecto piso**, el ML solo puede empatar a esas velocidades, y la reducción de HOF y PP prometida en el objetivo general del E1 solo podría observarse a 60 km/h.

El escenario base es más benigno que una red real: no incluye caídas bruscas de señal, usuarios que permanecen en el borde ni velocidades por encima de 60 km/h. Las dos extensiones agregan esas condiciones para medir la reducción donde la configuración por defecto sí falla.

## 2. Extensión A: velocidades altas

### 2.1 Condiciones

| Condición | Velocidad | Canal | Doppler a 2680 MHz | Caso que representa |
|---|---|---|---|---|
| A90 | 90 km/h | ETU | ≈ 223 Hz | vía expresa |
| A120 | 120 km/h | ETU | ≈ 298 Hz | velocidad alta de referencia en evaluaciones 3GPP |

Geometría, sombreado y trayectoria: los mismos del escenario de 60 km/h del análisis congelado, cambiando solo la velocidad `[COMPLETAR: confirmar parámetros]`.

### 2.2 Piloto de factibilidad

El piloto solo comprueba que el banco de pruebas funciona a esas velocidades. **No se registran ni se miran KPI de movilidad (HOF, PP, J)** durante el piloto.

- 10 corridas por condición, solo con DEF y semillas del rango de piloto (§6).
- Criterios de aprobación:
  - attach exitoso en ≥ 9 de 10 corridas;
  - srsUE sin pérdida de sincronismo atribuible al emulador en ≥ 9 de 10 corridas;
  - frecuencia efectiva de actualización de ganancias del broker ≥ 10 Hz (a 120 km/h el UE avanza 3,3 m cada 100 ms).
- Si A120 no cumple, se descarta y la extensión A sigue solo con A90. Se registra en la bitácora con la causa.

### 2.3 Pipeline

1. Barrido A3 completo (64 combinaciones de offset, Hys y TTT) en cada condición aprobada, con el mismo diseño del barrido original `[COMPLETAR: semillas por combinación]`.
2. Reentrenamiento del modelo con los datos originales más los nuevos. Mismo tipo de modelo e hiperparámetros que el análisis congelado `[COMPLETAR]`. Motivo: los bosques aleatorios y el gradient boosting no extrapolan fuera del rango de entrenamiento, así que sin datos a 90 y 120 km/h el modelo repetiría la recomendación de 60 km/h.
3. Validación (semillas de validación) y replicación (semillas de replicación) con tres brazos: ML, DEF y MRO por reglas.

### 2.4 Hipótesis

- **HA1 (primaria):** en cada condición de la extensión A, ML reduce J frente a DEF (superioridad).
- **HA2 (secundaria):** en cada condición, ML reduce J frente a la MRO por reglas.

## 3. Extensión B: escenarios urbanos

### 3.1 Escenarios

Se implementan como trazas de ganancia en el generador de trayectorias. La pila de srsRAN no se modifica.

| Escenario | Qué emula | Parámetro de intensidad (valores candidatos) |
|---|---|---|
| B1 Esquina | caída brusca de la celda servidora al doblar una esquina | caída Δ ∈ {10, 15, 20} dB en una distancia L ∈ {10, 20} m |
| B2 Borde | peatón que se detiene o va y viene cerca del límite entre celdas | pausa Tp ∈ {5, 10, 20} s en el punto donde las RSRP difieren menos de 2 dB, o ida y vuelta de 20 m |
| B3 Sombreado fuerte | entorno urbano denso | σ = 8 dB; distancia de decorrelación d ∈ {20, 50} m |

Velocidades: 3 y 30 km/h en los tres escenarios. Canal: EPA a 3 km/h y EVA a 30 km/h. Se agrega 60 km/h solo si el grupo lo decide **antes** de aprobar este documento.

### 3.2 Calibración (solo con DEF)

Objetivo: que DEF falle lo suficiente para que una reducción sea medible, sin exagerar el escenario.

- Solo se corre DEF. **El modelo ML y la MRO por reglas no se ejecutan durante la calibración.**
- Semillas del rango de calibración (§6), 10 corridas por valor de intensidad.
- Criterio: se elige la **intensidad mínima** de la lista de candidatos con la que DEF tiene al menos un evento (HOF o PP) en ≥ 7 de 10 corridas.
- Si ningún valor candidato cumple, el escenario se descarta y se registra. No se agregan valores nuevos a la lista.
- Las intensidades elegidas se congelan en un YAML `[COMPLETAR: nombre]` con su propio tag antes del barrido.

### 3.3 Pipeline

El mismo de §2.3: barrido A3 de 64 combinaciones por condición, reentrenamiento con todos los datos (con la velocidad y el escenario como variables de entrada), validación y replicación con los tres brazos.

### 3.4 Hipótesis

- **HB1 (primaria):** en cada condición escenario × velocidad, ML reduce J frente a DEF (superioridad).
- **HB2 (secundaria):** en cada condición, ML reduce J frente a la MRO por reglas.
- **HB3 (secundaria):** ML no es inferior a DEF en ninguna condición, con el mismo margen δ = 0,10 de R1.

## 4. Análisis estadístico

- **Unidad de análisis:** la diferencia pareada por semilla, d = J_ML − J_DEF (o J_ML − J_reglas).
- **Función:** la misma función de comparación del análisis congelado (la que calcula el límite de R1) `[COMPLETAR: confirmar nombre y método del intervalo]`.
  - Superioridad: se cumple si el límite superior del intervalo de la media de d es < 0.
  - No inferioridad (HB3): se cumple si el límite superior es < δ = 0,10.
- **Semillas:** 10 por condición y brazo en la replicación.
- **Semillas incompletas:** si a una condición le quedan menos de 5 semillas completas en los tres brazos, la hipótesis de esa condición cuenta como **no cumplida** (misma regla que D1). El script debe manejar ese caso sin caerse.
- **Multiplicidad:** corrección de Holm dentro de cada familia de hipótesis primarias (HA1 por un lado, HB1 por otro), con α = 0,05.
- **Siempre se informan,** se cumpla o no cada hipótesis: el número de eventos HOF, PP y `rlf_otro` por brazo y condición, y la configuración recomendada por el modelo.

## 5. Lectura de resultados (fijada antes de verlos)

| Resultado | Cómo se informa |
|---|---|
| HA1 o HB1 se cumplen en una condición | "En [condición], el ML reduce J frente a la configuración por defecto." |
| No se cumple superioridad, pero sí HB3 | "En [condición], el ML no empeora frente a la configuración por defecto; la reducción observada (X eventos) no es concluyente." |
| No se cumple ni superioridad ni no inferioridad | "En [condición], el ML no mejora frente a la configuración por defecto", con el número de eventos. |
| Condición descartada en piloto o calibración | Se informa como descartada, con la causa. |

Ningún resultado lleva a repetir corridas, cambiar escenarios o agregar semillas (misma regla que D3). Las únicas repeticiones permitidas son las de corridas fallidas por infraestructura, con el criterio de corrida incompleta del código congelado.

## 6. Rangos de semillas (sin solapamiento)

| Uso | Rango |
|---|---|
| Barrido original, validación y replicación congeladas | `[COMPLETAR: rangos actuales]` |
| Pilotos y calibración | `[COMPLETAR]` |
| Barridos de las extensiones | `[COMPLETAR]` |
| Validación de las extensiones | `[COMPLETAR]` |
| Replicación de las extensiones | `[COMPLETAR]` |

## 7. Requisitos previos

- [ ] Confirmar que los valores del barrido {0, 2, 4, 6} dB del orquestador están en dB reales y no en unidades de 0,5 dB de `rr.conf` (ver D5). Si estuvieran en unidades crudas, se corrige antes de cualquier barrido nuevo y se documenta.
- [ ] Medir la frecuencia real de actualización de ganancias del broker.
- [ ] Revisar el sigma y la distancia de decorrelación que usa hoy el escenario de peatón, y anotarlos aquí: `[COMPLETAR]`.

## 8. Orden de ejecución y carga estimada

A unos 5 min por corrida (referencia: la replicación congelada).

| Paso | Bloque | Corridas aprox. | Horas aprox. |
|---|---|---|---|
| 1 | Replicación congelada | 110 | 9 |
| 2 | Pilotos A y calibración B (solo DEF) | 80–110 | 7–9 |
| 3 | Tag del YAML de escenarios calibrados | — | — |
| 4 | Barridos A (2 condiciones) y B (6 condiciones) | 512 | 43 |
| 5 | Reentrenamiento | — | — |
| 6 | Validación y replicación de las extensiones | 240–300 | 20–25 |

Total: unas 80–85 h, es decir, entre 11 y 14 sesiones de mañana de 6–8 h. Si el tiempo se aprieta, el barrido B se reduce al escenario en el que DEF falle más según la calibración, y se registra en la bitácora antes de correrlo.

registrar en `docs/bitacora.md`, crear el tag `prereg-extensiones-v1` y recién después lanzar la replicación congelada.
