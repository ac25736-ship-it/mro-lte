# Guía de la demo en vivo · Predictor de handover (Grupo 11)

Prueba en vivo del prototipo: el Random Forest **sella su predicción antes de que el UE se mueva** y después el banco real (srsRAN 4G + ZeroMQ + Open5GS, handover S1) la confirma o la desmiente.

> Nada se transmite al aire: todo es ZeroMQ. No se usa el USRP.

---

## 1. Antes de la sustentación (15 min)

1. Laptop **enchufada**, perfil de energía **Rendimiento**, apps cerradas (sobre todo Firefox con pestañas: ocupa ~3,5 GB de 7,1).
2. Terminal 1:
   ```bash
   systemctl is-active open5gs-mmed mongod        # active / active
   ls /etc/sudoers.d/ | grep -c g11                # 4 (reglas 99-g11-audit, -carga, -freq, -cgroup)
   sudo -n /usr/local/sbin/g11-ue-carga estado     # sin cgroup g11_ue  (prueba que sudo -n funciona)
   cat /sys/devices/system/cpu/cpu5/cpufreq/scaling_max_freq   # 4056000
   ls /sys/fs/cgroup | grep g11 || echo ok         # ok (no debe quedar el cgroup g11_ue)
   ```
   Si Open5GS no está activo: `sudo systemctl start mongod 'open5gs-*'`.
3. El servidor ya corre solo como servicio de usuario `g11-demo` (arranca al iniciar sesión, se reinicia si se cae y guarda el historial en `runs/`). Solo comprobar:
   ```bash
   systemctl --user is-active g11-demo             # active
   tail -1 ~/g11/demo_vivo/servidor.log            # Demo en vivo · http://localhost:8000 · modelo RF (CV 88.9%, AUC 0.968)
   ```
   **No** lanzar `python3 servidor.py` a mano (el puerto 8000 ya está ocupado por el servicio).
4. Cerrar el Firefox normal (con varias pestañas ocupa ~825 MB) y abrir la demo con el perfil limpio en pantalla completa:
   ```bash
   ~/g11/demo_vivo/abrir_demo.sh            # o: abrir_demo.sh /arquitectura
   ```
   Sale con **Alt+F4**. En el proyector, si la letra queda chica, `Ctrl` + `+` una vez. Cerrar también el asistente y otras apps: el asistente ocupa ~1 GB.
5. Corrida de calentamiento (opcional, 3 min): preset **Ping-pong**. Confirma que todo arranca.

**Importante:** mientras corre el banco, no tener en ninguna terminal un comando que contenga las palabras `srsue`, `srsenb` o `intra_enb.py`. El orquestador limpia con `pkill -9 -f` sobre esas palabras y mata cualquier proceso cuya línea de comandos las contenga.

---

## 2. Qué muestra la página

Hay tres pestañas arriba: **En vivo** (la de abajo), **Predictor** (el mismo Random Forest con valores escritos a mano: umbral, TTT, RRC, velocidad y perfil; muestra P(HO), TTT efectivo, el TTT recomendado, la curva frente a la carga y las corridas reales del banco con esa configuración) y **Arquitectura** (diagrama del banco, línea de tiempo de una corrida y componentes).

| Panel | Qué es |
|---|---|
| Configuración A3 | a3-Offset, histéresis, TTT y carga del UE; 5 presets |
| Fases | núcleo → 2 eNB → broker → attach → calentamiento → movimiento → cierre → fin, con el segundo en que empezó cada una |
| **Predicción sellada 🔒** | P(HO) del Random Forest calculada con el RRC **medido en el calentamiento**; hora del sellado y hora del inicio del movimiento (el sello siempre es anterior) |
| Margen entre celdas | 20·log₁₀(g_destino/g_servidora) de las ganancias que aplica el broker, la línea del umbral A3 y una marca roja por cada handover |
| Intervalo del RRC | mediana móvil (3 s) del intervalo entre evaluaciones; línea de 5 ms; barra del **TTT efectivo** frente al corte de **6,7 s** |
| Condición A3 y medición | veces que el UE vio la condición A3 cumplida, informes enviados, medidas de la vecina, HO |
| Eventos | líneas clave de los logs (`eventA3 … enter_condition=1`, `Tx measurementReport`, `HO successful`, eventos S1 de los eNB) |
| Resultado | predicción frente a lo medido, ✓/✗, clase MRO, RRC y TTT efectivo finales |
| Historial | corridas del día con el % de aciertos (clic en la hora = replay) |

La "predicción en vivo" que aparece bajo el sello durante el movimiento es informativa: **la que se califica es la sellada**.

---

## 3. Cómo se carga el terminal (para explicarlo si preguntan)

En la VM de Daniel la carga venía de Windows, que frenaba la VM entera por debajo de Linux. En Ubuntu nativo los hilos críticos de srsUE corren con prioridad de tiempo real (FIFO 94–98) y ninguna carga normal los toca. Para reproducir lo de la VM, la carga "media" y "alta":

1. limita la CPU a 0,8 GHz (`cpupower frequency-set -u 800MHz`),
2. fija srsUE a un núcleo (`taskset`),
3. pasa sus hilos a planificación normal y le pone un tope con un cgroup (`/usr/local/sbin/g11-ue-carga`): **media** = 2 ms cada 25 ms (RRC ≈ 24 ms), **alta** = 2 ms cada 50 ms (RRC ≈ 49 ms).

Todo se retira solo al terminar o al cancelar. **El modelo nunca usa el nivel nominal**: usa el intervalo del RRC que mide en el `ue.log`, con la misma lógica que `medir_carga.analizar_ue()`.

---

## 4. Orden recomendado y guion

Desde el 18/11 la carga **media** se aplica al terminar el attach (el attach cargado tardaba ~2 min y no aporta nada): esas corridas bajaron de ~3 min 50 s a **2 min 45 s** con los mismos resultados. La carga **alta** se sigue aplicando desde el inicio (aplicada tarde acierta igual, pero la A3 se cumple menos veces y una vez ni se cumplió, lo que debilita el mensaje del paso 2).

Tiempo total con las 5 corridas: **~16 min**. Versión corta recomendada: **~7 min** (sección 4.1).

Mientras arranca cada corrida (los primeros 15–65 s: núcleo, eNB, broker, attach) se explica qué se está viendo; el sello aparece ~20 s después del attach.

| # | Preset | Qué esperar | Dura |
|---|---|---|---|
| 1 | **Banco limpio** (3 dB · TTT 480 · sin carga) | RRC ≈ 1 ms · TTT efectivo 0,5 s · sellado **99 %** → **1 HO** ✓ · clase correcto | 2 min 50 s |
| 2 | **UE cargado** (misma config · carga alta) | RRC ≈ 49 ms · TTT efectivo ≈ 24 s · sellado **7 %** → **0 HO** ✓ · A3 cumplida ~200 veces, 0 informes | 5 min |
| 3 | **Defecto · media** (3 dB · TTT 480 · carga media) | RRC ≈ 24 ms · TTT efectivo 11,6 s · sellado **27 %** → **0 HO** ✓ · A3 cumplida ~1000 veces, 0 informes | 2 min 45 s |
| 4 | **Política ML · media** (3 dB · **TTT 128** · carga media) | RRC ≈ 24 ms · TTT efectivo 3,1 s · sellado **76 %** → **1 HO** ✓ | 2 min 45 s |
| 5 | **Ping-pong** (1 dB · TTT 128 · sin carga) — opcional | sellado **99,6 %** → **8 HO** ✓ · clase ping-pong | 2 min 50 s |

### 4.1 Versión corta (~7 min): una corrida en vivo + replays ×4

1. Lanzar en vivo **UE cargado** (4 min 50 s). Mientras hace el attach (~2 min, la barra de fases lo muestra) se usan las otras pestañas: **Arquitectura** (cómo está armado el banco) y **Predictor** (escribir 3 dB / 480 ms / 1 ms → 99 %, luego cambiar el RRC a 49 ms → 7 %: "esto es lo que vamos a comprobar en vivo"). Volver a **En vivo** antes del sello (la fase pasa a *calentamiento*).
2. Cuando sale el resultado, en el historial: clic en **×4** de una corrida de **Banco limpio** (≈ 42 s) y luego de **Política ML · media** (≈ 41 s). El banner naranja dice que es una reproducción y a qué velocidad: decirlo en voz alta.
3. Cerrar con el % de aciertos del historial.

Si el tiempo es todavía más corto: lanzar **Política ML · media** en vivo (2 min 45 s) y mostrar **UE cargado** y **Banco limpio** en replay ×4.

**Qué decir en cada paso**

1. *Banco limpio.* "Configuramos A3 con umbral de 3 dB y TTT 480, la configuración por defecto. Antes de que el usuario se mueva, el modelo mira cuán rápido evalúa el terminal (el RRC, ~1 ms) y sella su predicción: 99 % de handover. Ahí está la hora del sello, antes del inicio del movimiento. … Un handover S1, correcto." (Avisar que el RRC de 1 ms queda un poco por debajo del rango de entrenamiento, 1,9 ms: la página lo marca; para el modelo es "banco limpio".)
2. *UE cargado.* "Misma configuración. Solo cambia el estado del terminal: le quitamos CPU, como le pasaba a la VM. La configuración es idéntica, pero el modelo ve que el RRC subió a ~49 ms: TTT efectivo ~24 s, muy por encima de los 6,7 s que aprendió. Sella 7 %. … La condición A3 se cumple cientos de veces y el terminal nunca envía el informe: handover tardío. Un predictor que solo mire la configuración no puede distinguir estas dos corridas; este sí." (Es el corazón de la demo: AUC 0,60 → 0,97 al agregar la carga.)
3. *Defecto con carga media.* "Carga intermedia (RRC ~24 ms). Con el TTT por defecto, el modelo da 27 %: no habrá handover."
4. *Política ML.* "Misma carga; aplicamos la política que propone el modelo: con el terminal cargado, TTT mínimo. Sube a 76 % … y hay handover. Es la política MRO dependiente del estado del UE."
5. *Ping-pong* (si hay tiempo). "Con umbral de 1 dB el usuario va y viene en cada escalón: 8 handovers. El modelo predice que habrá handover (99,6 %); que sea ping-pong lo dice la regla del umbral (≤ 2 dB), que el ML del banco limpio ya había encontrado."

Al final, el historial muestra el % de aciertos de la sesión.

**Qué no hacer:** no usar "Política ML" con carga **alta**. Con RRC ~49 ms el modelo da 54 % (zona dudosa) y en el banco no hay handover ni con TTT 128 (con 39 ms ya no lo hubo): con esa carga, ni la política ML alcanza. Es un buen comentario para preguntas, no una corrida para calificar.

---

## 5. Si algo falla

| Síntoma | Qué hacer |
|---|---|
| La corrida se queda en "Attach" más de 3 min | botón **Cancelar**; volver a lanzar |
| "Open5GS no está activo" | `sudo systemctl start mongod 'open5gs-*'` y relanzar |
| La página no actualiza | F5 (el servidor reenvía todo lo ocurrido en la corrida en curso) |
| El servidor se colgó | `systemctl --user restart g11-demo` (detiene la corrida, retira la carga y vuelve a arrancar) |
| Quedó carga aplicada (la laptop va lenta) | `sudo /usr/local/sbin/g11-ue-carga quitar` y `sudo cpupower frequency-set -u 4056MHz` |
| Quedaron procesos del banco | el orquestador los mata al empezar cada corrida; a mano: `sudo pkill -9 -f srsue; sudo pkill -9 -f srsenb; sudo pkill -9 -f intra_enb.py` |
| Carpeta de una corrida a medias | `ls ~/g11/demo_vivo/runs/` y `sudo rm -rf ~/g11/demo_vivo/runs/AAAAMMDD_HHMMSS` (los logs son de root) |
| El banco no funciona en absoluto | modo replay (sección 6) |

Disco: al terminar cada corrida el servidor comprime sus `.log` con gzip (el `ue.log` pasa de ~70 MB a pocos MB; el historial y el replay no los necesitan). Para limpiar las de ensayo: `sudo rm -rf ~/g11/demo_vivo/runs/2026111*` (ojo: borra también su historial).

---

## 6. Modo respaldo (replay)

Solo si el banco falla en la sustentación. Reproduce a velocidad real una corrida **real** ya guardada, con un banner naranja fijo: **"REPRODUCCIÓN de la corrida real del <fecha y hora> · no es una corrida en vivo"**. Hay que decirlo en voz alta: no es en vivo.

- Desde el historial: clic en la hora de la corrida (velocidad real) o en **×4** al lado.
- O directo: `http://localhost:8000/replay?run=AAAAMMDD_HHMMSS&vel=2` (`vel` = 1, 2 o 4; los ids están en UTC: `ls ~/g11/demo_vivo/runs/`). El banner indica la velocidad y permite cambiarla.
- `&fin=1` muestra el estado final de inmediato (para mostrar el resultado sin esperar 3 min).

En el replay los botones están desactivados.

---

## 7. Resultados del ensayo (18/11/2026, madrugada)

Corridas reales por la página/servidor, perfil escalones, velocidad media, handover S1. "P" es la predicción sellada con el RRC del calentamiento.

| Preset | Corridas | RRC sellado | RRC final | P sellada | HO medidos | Aciertos | Duración | RAM mín. | Temp. máx. |
|---|---|---|---|---|---|---|---|---|---|
| Banco limpio (3/480/sin carga) | 4 | 1,05–1,07 ms | 1,05–1,07 | 99,3 % | 1 · 1 · 1 · 1 | 4/4 | 166 s | 2,3 GB | 81–84 °C |
| UE cargado (3/480/alta) | 4 | 49,2–49,6 ms | 48,9–49,2 | 7,1–7,3 % | 0 · 0 · 0 · 0 | 4/4 | 263–298 s | 2,4 GB | 48–67 °C |
| Defecto · media (3/480/media) | 4 | 24,1–24,3 ms | 24,0–24,3 | 26,8–27,0 % | 0 · 0 · 0 · 0 | 4/4 | 214–238 s | 2,4 GB | 47–68 °C |
| Política ML · media (3/128/media) | 4 | 24,2–24,4 ms | 24,3–24,5 | 76,0–76,2 % | 1 · 1 · 1 · 1 | 4/4 | 217–237 s | 2,4 GB | 51–65 °C |
| Ping-pong (1/128/sin carga) | 5 | 1,06 ms | 1,06–1,07 | 99,6 % | 8 · 8 · 8 · 8 · 8 | 5/5 | 166 s | 2,3 GB | 79–90 °C |
| (extra) 3/1024/alta | 1 | 49,4 ms | 48,9 | 5,2 % | 0 | 1/1 | 299 s | — | 52 °C |

**Total del día: 32 corridas calificadas, 32 aciertos** (incluye las de calibración con niveles anteriores).
Dos corridas de cada preset con carga se hicieron con el nivel ya definitivo pero bajo el nombre de calibración (`calib25` = media, `calib50` = alta); así aparecen en el historial.

Casos que quedaron en la franja dudosa (30–70 %) y por qué se cambió la calibración:

- Con la primera carga "media" (cgroup 1 ms cada 10 ms) el RRC del calentamiento salía a veces 10,5 ms y a veces 19 ms (los intervalos son múltiplos del periodo del cgroup), y "3 dB / TTT 480" selló **32–44 %** en 4 corridas (todas acertaron, pero es mal caso para calificar). Se cambió a 2 ms cada 25 ms: RRC estable en 24 ms y predicción 27 %.
- La primera "alta" (1 ms cada 30 ms) sellaba 59 ms pero terminaba en 30 ms y tardaba hasta 335 s. Se cambió a 2 ms cada 50 ms: estable en 49 ms, P 7 %.

Notas:
- Las corridas sin carga calientan la CPU a 80–90 °C (van a 4 GHz); las cargadas no pasan de ~68 °C porque la CPU va a 0,8 GHz. No encadenar más de 4–5 corridas limpias seguidas sin pausa.
- Con carga, el attach tarda más (~50 s en lugar de ~10 s): es normal.
- Cada corrida deja ~70 MB en `runs/`.

---

## 8. ¿Grabar video con OBS?

No hace falta: el **replay** ya es una grabación de una corrida real (los mismos eventos, a ×1/×2/×4) y no gasta CPU mientras corre el banco. Si igual se quiere un video de respaldo (por ejemplo, por si la laptop falla):

- Grabar **otra** reproducción (replay) y no una corrida en vivo: así el banco no comparte CPU con el codificador.
- Si se graba una corrida en vivo: OBS con codificador por hardware (**VAAPI**, la Radeon del 5500U) y fijado lejos del UE: `taskset -c 0-3 obs`. Las corridas limpias no se ven afectadas (srsUE corre con prioridad de tiempo real), pero ya llegan a 85–90 °C y OBS suma calor. En las cargadas la CPU va a 0,8 GHz en todos los núcleos: un codificador por software perdería cuadros y, si cae en la CPU 4–5, le quitaría tiempo al UE.
- La propia página delata cualquier contaminación: el RRC sellado tiene que salir ≈ 1,07 / 24 / 49 ms como en la tabla de la sección 7.
- OBS no está instalado (`sudo apt install obs-studio`).

## 9. Ensayo del 18/11 (noche) · servidor como servicio

Por la API del servicio `g11-demo`, con Firefox abierto: los 5 presets → **5/5** (P 99,3 / 7,2 / 26,1 / 76,2 / 99,6 %, mismos valores que la madrugada).
Carga tras el attach: media → 4/4 corridas con el mismo desenlace (Defecto: A3 974–1107, 0 HO · Política ML: 1 HO), 164 s cada una; alta → 2/2 aciertos (P 7 %, 0 HO) pero A3 cumplida 157 y 0 veces. Tres corridas de esta prueba quedaron marcadas "no califica": el primer intento selló con evaluaciones previas a la carga (error del servidor, ya corregido).
