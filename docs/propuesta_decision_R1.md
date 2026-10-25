# Propuesta: cómo se interpreta R1 (§10) — ADOPTADAS D1, D2, D3 y D5 (2026-10-25); D4 sustituida por docs/preregistro_extensiones.md

Fecha: 2026-10-25. Responde a la "decisión pendiente sobre R1" de `HANDOFF.md` §1.
**No modifica §10, `analysis/replicacion.py`, `configs/replicacion_configs.yaml` ni los tags.** Cuando el grupo la
apruebe, se copia la decisión a `docs/bitacora.md` (con fecha y antes de lanzar `sweep.py --plan replicacion`) y este
archivo queda como respaldo.

Todo lo que sigue sale de `analysis/r1_casos_limite.py`, que pasa vectores D **sintéticos** por
`validacion.compare()` (la función que usa `replicacion.py`). No se miró ningún dato nuevo y los datos de validación no
se reutilizaron. Salida: `results/r1_casos_limite.txt`.

## 1. Qué hace la regla congelada (hechos, no decisiones)

| Caso (10 semillas salvo que se indique) | Límite sup. | ¿No inferior? |
|---|---|---|
| Todo D = 0 | 0,000 | sí |
| 1 PP de más en 3 bordes, w = 0,5 | 0,054 | sí |
| 3 PP de más en 3 bordes, w = 0,25 | 0,054 | sí |
| **1 fallo de más en 3 bordes** (30/45/60 km/h) | **0,109** | **no** |
| **1 fallo de más a 3 km/h** (1 borde) | **0,326** | **no** |
| **1 fallo de más en una semilla y 1 de menos en otra** (D media = 0) | **0,112** | **no** |
| D constante = δ | 0,100 | sí (≤ δ es inclusivo) |
| n = 2, D = 0 | 0,000 | sí |
| n = 2, una D = 0,3 | 2,056 | no |
| n = 0 (velocidad sin ninguna pareja completa) | — | `replicacion.py` **termina con ZeroDivisionError** |

Consecuencias:
- **R1 equivale, en la práctica, a "ningún fallo de HO de ML-robusto que no ocurra también en la misma semilla con
  DEF"**, en las 4 velocidades. Aunque las dos configuraciones fallen *igual de seguido*, si lo hacen en semillas
  distintas R1 no se cumple. En la validación DEF tuvo 2 fallos a 60 km/h y ML-robusto 0; con la regresión a la media
  que ya declara §10, que R1 no se cumpla por **un solo evento** es un resultado plausible.
- El ping-pong casi no puede tumbar R1: con w = 0,5, un PP de más pesa 0,054 en el peor caso.
- J **no incluye** `rlf_otro` (RLF fuera de la ventana de un borde): `fail = n_late + n_early + n_wrong`. En la
  validación, ML tuvo 1 a 60 km/h.
- El caso n = 0 no está definido en §10 y el script congelado no lo maneja.
- Con n muy chico, R1 puede "cumplirse" con D = 0 sin aportar evidencia.

## 2. Decisiones propuestas (a aprobar)

**D1 — Velocidad sin datos.** Si en alguna velocidad quedan **menos de 5 semillas completas** después de los
reintentos de `sweep.py`, esa condición **se cuenta como no cumplida** y R1 no se cumple. Se informa n en cada
velocidad. *Motivo:* en una prueba de intersección-unión, una condición que no se pudo demostrar no se cumple, y así se
evita tanto el caso n = 0 (que rompe el script) como el n = 2 trivial. Si eso pasa, `replicacion.py` se corre igual,
sobre las velocidades restantes, con un filtro externo documentado. El script no se toca.
*Alternativa:* exigir n = 10 en todas (más estricta; un solo cuelgue de srsRAN que no se recupere invalidaría R1).

**D2 — Definición de fallo.** Se mantiene la del código congelado (`late + early + wrong`). Los `rlf_otro` de cada
configuración se informan aparte, en la tabla descriptiva. Si ML-robusto tiene más `rlf_otro` que DEF, se señala en el
informe como reserva, sin cambiar R1. *Motivo:* el código congelado es la definición operativa, y cambiarla ahora
sería un desvío.

**D3 — Lectura del resultado (se fija antes de verlo).**
- *R1 se cumple:* "ML-robusto es no inferior a DEF (δ = 0,10) en 3, 30, 45 y 60 km/h con semillas nuevas y bajo las
  3 especificaciones de costo". No se dice "reduce".
- *R1 no se cumple:* se informa **qué condición falló y con cuántos eventos** (por ejemplo, "1 fallo de HO en 1 de las
  10 semillas a 60 km/h"), junto con la cuenta de DEF en las mismas semillas. No se repite la replicación ni se agregan
  semillas.
- La **superioridad** (`superior = lím. sup. < 0`) y la prueba de signos `p_signos_A_menor` siguen siendo
  **exploratorias**, como en §5.

**D4 — Relación con el compromiso con el docente.** `CLAUDE.md` pide demostrar que el ML "reduce HOF y ping-pong" frente
a DEF. Con lo que ya mostró la validación (DEF tiene J = 0 a 3, 30 y 45 km/h), **una reducción estadística solo es
posible, si acaso, a 60 km/h**. Se propone:
- presentar como resultado principal la no inferioridad (H1, H2, R1) y el **mapa de región segura** (§5);
- informar la reducción de HOF/PP **de forma descriptiva por velocidad**, con IC (DEF 2 fallos a 60 km/h frente a 0 de
  ML-robusto en la validación, y lo que salga en la replicación);
- **conversarlo con el docente antes del informe del E3**, para que la no inferioridad junto con la región segura sea
  la lectura acordada del objetivo. Es mejor fijarlo ahora que después de ver la replicación.

**D5 — Nota sobre DEF.** El `a3_offset = 6` de srsENB es el valor del IE de 36.331, es decir, **3 dB reales**
(bitácora, "A3 por defecto confirmado"). DEF = 3/0/480 en dB reales es el mismo "6 dB / 0 / 480 ms" del `CLAUDE.md`.
Se aclara así en el informe para que no parezca que se comparó con otro default.

## 3. Lo que no cambia
δ = 0,10, las 3 especificaciones (w, T_pp), las 12 condiciones, B = 10 000, RNG 20261021, la regla máx(bootstrap, t),
las semillas 2001–2010 y las configuraciones. Todo sigue congelado en `replicacion-congelada`.
