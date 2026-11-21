# Guía de traspaso completa — Proyecto handover LTE con ML (Grupo 11)

**Curso:** Comunicaciones Móviles 2026-II · UNMSM · FIEE
**Grupo 11:** Johan Huaman Mallqui · Alex Cordova Mejia · Daniel Ocaña Quispe
**Estado del proyecto:** lunes 2 de noviembre de 2026, 21:45 (hora de Lima)
**Escrita por:** el chat del asistente con el que Daniel hizo todo el trabajo técnico, para que un compañero y su propio asistente puedan seguir exactamente desde aquí.

---

## 0. Instrucciones para el asistente que lea este documento

Eres el asistente de un integrante del Grupo 11 (Alex o Johan) que recibe el proyecto de Daniel. Este documento es **todo** el contexto: no tienes acceso a los chats, artifacts ni archivos de Daniel salvo los que tu usuario te pase. Trátalo como fuente de verdad sobre lo que ya se hizo.

Cómo trabajar con el grupo (lo que funcionó con Daniel):

1. **Respuestas cortas y directas**, en español informal. Comandos listos para copiar y pegar, y siempre diciendo **qué tiene que salir** en la pantalla para saber que funcionó.
2. **Paso a paso.** El usuario pega la salida de la terminal o manda una captura; tú la lees y das el siguiente paso. No sueltes 15 pasos a ciegas si el 3 puede fallar.
3. **Verifica antes de afirmar.** Si no sabes cómo se comporta algo del banco, dilo y propón cómo comprobarlo (un `grep`, un `ls`, un escenario de prueba). Al grupo le molesta, con razón, que se afirme algo sin haberlo comprobado.
4. **Nombres técnicos en inglés**, sin traducir: Random Forest, Gradient Boosting, Decision Tree, Logistic Regression, k-NN, SVM, accuracy, AUC, ROC, confusion matrix, cross-validation, feature engineering, baseline, permutation importance, handover, ping-pong, time-to-trigger (TTT), etc.
5. **Diapositivas visuales:** el contexto se da con imágenes y diagramas, no solo con tarjetas de texto. Primero se muestra el trabajo real (código, capturas, datos) y después los resultados.
6. **Regla de oro del USRP: nada se transmite al aire.** Solo enlaces por cable SMA con atenuadores de 30–40 dB. La banda de 2,6 GHz es licenciada y el grupo no quiere interferir el espectro. Nunca conectar TX con RX sin atenuadores (se quema el RX, que aguanta −15 dBm como máximo).
7. El objetivo del grupo es **exonerarse del examen**: el informe y la sustentación tienen que impresionar, pero con números honestos.

---

## 1. Resumen en una página

**Qué es.** Un banco de pruebas LTE completamente por software: srsRAN 4G (eNodeB y terminal reales, mensajes del estándar) con radios virtuales ZeroMQ en vez de antenas. Un "broker" en GNU Radio mezcla las dos celdas con ganancias que se cambian en vivo por XML-RPC: bajar la ganancia de una celda y subir la de la otra equivale a que el usuario camina de una a otra. Un orquestador en Python repite el experimento cientos de veces variando los parámetros del evento A3 (`a3_offset`, `hysteresis`, `time_to_trigger`) y la velocidad, registra cada handover y arma un dataset. Con ese dataset se entrenan seis modelos de scikit-learn en el marco de la **MRO** (Mobility Robustness Optimisation, TS 36.300 §22.4.2).

**Resultados principales:**

| Resultado | Dato |
|---|---|
| Escenarios limpios medidos | **192** (96 en escalones + 96 en rampa), todos con el RRC del terminal a ≤ 5 ms |
| Frontera de umbral (escalones) | umbral efectivo ≤ 2 dB → **ping-pong**; 3–5 dB → **1 handover correcto**; 6 dB → **fallido** |
| Margen real del banco | **5,46 dB** (el nominal es 6,02): por eso 6 dB nunca dispara |
| Rampa limpia | **96/96** coinciden con la física |
| Efecto del TTT en banco limpio | **ninguno** (41/42, 40/42, 42/42, 41/42 con HO para 128/256/480/1024 ms) |
| Mismas 96 rampas, VM cargada vs limpia | correcto/incompleto/fallido: **13/25/58** vs **84/12/0** |
| Hallazgo 1 | srsUE cuenta el TTT en **evaluaciones del RRC**, no en ms → TTT efectivo = TTT × intervalo del RRC |
| Hallazgo 2 | Windows 11 manda la VM a los **E-cores** cuando su ventana no está al frente → el RRC pasa de 2 ms a 30–80 ms |
| ML sin la carga | ningún modelo supera el baseline (68,6 %) |
| ML con la carga del RRC | Random Forest **89,0 % accuracy, AUC 0,968** |
| Regla que el modelo descubre solo | hay handover si el **TTT efectivo < ~6,7 s** |
| Impacto de la política ML | con RRC a 25 ms: 76 % vs 25 % de la configuración por defecto (×3); a 50 ms: 54 % vs 7 % |
| Handover S1 con Open5GS | **demostrado** (NCC 2→3→4, c-RNTI nuevo, `HandoverRequest` en el MME) + mini-barrido de 16 escenarios: 15/16 iguales al intra-eNB |
| Duración del handover | S1 **360 ms** vs intra-eNB **218 ms** (mediana, +65 %) |
| USRP | software listo (UHD 4.1, srsRAN compilado con UHD, USB 3.0 en la VM); **falta la sesión de laboratorio** |

**Lo que falta**, en orden (detalle en §15):

1. Importar la VM en la laptop del compañero y verificarla.
2. Sesión de USRP en el laboratorio (etapas 1 a 3; la 4 si hay medio día).
3. Actualizar el informe (ML con seis modelos y nombres en inglés, resultados del USRP) y la diapositiva 47 del deck.
4. Preparar la sustentación.
5. Opcional: corregir `cerrar_barrido.py` y actualizar la tabla del simulador.
6. Confirmar la **fecha de entrega final** (todavía no se sabe).

---

## 2. Qué prometimos en el Entregable 2 y cómo quedó

| Compromiso del E2 | Estado |
|---|---|
| Broker GNU Radio: 2 celdas, ganancias por XML-RPC, primer handover | ✅ 19/10 |
| Orquestador: barrido A3 automático en srsRAN | ✅ 25/10, mejorado el 27/10 y el 31/10 (modo S1) |
| 192 escenarios reales | ✅ 192 limpios + 162 corridas extra con carga medida (354 corridas en total) |
| Modelo ML frente a reglas frente a configuración por defecto | ✅ seis modelos, validación cruzada, política MRO |
| Open5GS en lugar de srsEPC | ✅ 29/10 |
| Handover por S1 entre dos eNodeB | ✅ 31/10, mini-barrido 01/11 |
| USRP en laboratorio | ❌ software preparado; falta la sesión → **es el 7.º compromiso, el único que falta** (la diapositiva 5 del deck dice "6 de 7") |

Reparto original de roles: Johan → Open5GS y S1; Alex → USRP, broker y canal; Daniel → scripts, dataset y modelo. En la práctica Daniel hizo el banco, el broker, el S1 y el ML. Para que los aportes de Johan y Alex sean visibles:

- **Alex:** sesión de USRP y su anexo (fotos, capturas y la tabla del tono).
- **Johan:** teoría del handover S1 en el informe y la sustentación (flujo S1AP: HO Required → Handover Request → Request Ack → HO Command → Status Transfer → Notify, TS 36.300 §10.1.2.2).

La predicción del E2 frente a lo medido (hay que contarlo así):

| El E2 decía | Lo medido |
|---|---|
| Umbral ~4 dB es el mejor | ✅ confirmado: 3–4 dB es el óptimo |
| TTT 128 ms es el mejor | ⚠️ solo con la VM cargada; con el banco limpio el TTT no importa |
| Habrá ping-pong con parámetros agresivos | ✅ los escalones lo producen con umbral ≤ 2 dB |
| No cambia con la velocidad | ✅ la frontera es la misma en las tres velocidades |

---

## 3. Fundamentos que hay que dominar para la sustentación

### 3.1 Evento A3

Condición de entrada (TS 36.331 §5.5.4.4): `Mn + Ofn + Ocn − Hys > Mp + Ofp + Ocp + Off`. Con los offsets de frecuencia y celda en 0: **la vecina tiene que superar a la servidora en más de `Off + Hys`** durante todo el **TTT**. A `a3_offset + hysteresis` le llamamos **umbral efectivo**; es la variable que decide todo.

**Unidades (error clásico):** `a3_offset` y `hysteresis` en el `rr.conf` van en **pasos de 0,5 dB**. `a3_offset = 6` son **3 dB**. Se comprobó experimentalmente el 19/10: con 1,58 dB entre celdas no disparaba y disparó al pasar de 3 dB.

| Parámetro en `rr.conf` | Valores probados | Equivale a |
|---|---|---|
| `a3_offset` | 2 · 4 · 6 · 8 | 1 · 2 · 3 · 4 dB |
| `hysteresis` | 0 · 4 | 0 · 2 dB |
| `time_to_trigger` | 128 · 256 · 480 · 1024 | ms |

Rejilla: 4 × 2 × 4 × 3 velocidades = **96 escenarios por perfil**.

### 3.2 Averías que mide la MRO

| Avería | Qué pasa | En el banco |
|---|---|---|
| Handover tardío | el enlace cae antes de cambiar de celda | rampa con umbral alto o carga |
| Handover prematuro | cae justo después; vuelve a la celda origen | ningún perfil lo produce (limitación declarada) |
| Ping-pong | vuelve a la celda anterior sin necesidad | escalones con umbral ≤ 2 dB |

### 3.3 Tipos de handover

| | Intra-eNB | X2 | S1 |
|---|---|---|---|
| Entre | celdas del mismo eNB | eNB con enlace X2 | eNB vía el MME |
| srsRAN 4G 23.11 | sí | **no implementa X2** | sí, pero **solo con Open5GS** (srsEPC no lo soporta) |
| En el proyecto | celdas 1 ↔ 2 de un eNB | — | eNB 0x19B ↔ eNB 0x19C |

---

## 4. Arquitectura del banco

```
 Windows 11 → VirtualBox 7.2.20 → Ubuntu 22.04.5 (VM "srsran-lab": 6 vCPU, 6 GB RAM, 60 GB)

 MODO INTRA (dataset de 192 escenarios)
 srsEPC ── S1 ── srsENB (celda 1 PCI 1 · celda 2 PCI 2)
                    tx 2101 / 2201 ──▶ broker GNU Radio (× cell_gain0, × cell_gain1, Σ) ──▶ 2000 ──▶ srsUE (netns ue1, IP 172.16.0.2)
                    rx 2100 / 2200 ◀── (copia el UL a las dos celdas)                    ◀── 2001 ◀──
                                         ▲ XML-RPC :8080 (set_cell_gain0/1)
                                   orquestador.py

 MODO S1 (Open5GS)
 Open5GS (MME 127.0.0.2) ── S1 ── srsENB 0x19B (127.0.1.1, ZMQ 2101/2100, PCI 1)
                         ── S1 ── srsENB 0x19C (127.0.1.2, ZMQ 2201/2200, PCI 2)
 mismo broker, mismo UE (IP 10.45.0.x, UPF 10.45.0.1)
```

- Radio: banda 7, **EARFCN 3350** (DL 2680 MHz / UL 2560 MHz), **25 PRB** (5 MHz), `base_srate = 5.76e6`, FDD, SISO. PLMN 00101, **TAC 7**.
- Las dos celdas en la misma frecuencia (intrafrecuencia). PCI 1 y 2 (distinto mod 3). root_seq_idx 204 y 268.
- ECI = enb_id + cell_id: en intra 0x19B01 y 0x19B02; en S1 0x19B01 y 0x19C01.
- **El margen entre celdas** = `20·log10(g_destino / g_servidora)` dB.
- **`samp_rate` del broker tiene que ser igual al `base_srate`** (5,76e6). Si no, el bloque Throttle estrangula el uplink y los measurement reports no llegan. Si se cambia, hay que recompilar con `grcc -o ~ ~/handover_broker.grc` (genera `~/intra_enb.py`).
- Orden de arranque manual estricto: **núcleo (srsEPC u Open5GS) → eNB → broker → UE**. Si se reinicia una pieza, se reinician todas las que van después. El orquestador lo hace solo.

Perfiles de movimiento:

| Perfil | Movimiento | Mide |
|---|---|---|
| **rampa** | (1,0·0,5) → (0,35·1,0) → (1,0·0,5); cada rampa dura 30/12/5 s (lento/medio/rápido) | handover tardío o fallido |
| **escalones** | salta entre A=(0,85·0,60) [margen de retorno +3,03 dB] y B=(0,50·1,00) [+6,02 nominal, **5,46 medido**] y se queda quieto 15/10/5 s, durante 80 s | ping-pong |
| oscilante | zigzag continuo; **descartado** (el UE no reporta mientras la señal se mueve) | — |

Clase MRO de cada corrida:

| Perfil | 0 HO | 1 HO | 2 HO | > 2 HO |
|---|---|---|---|---|
| escalones | fallido | **correcto** | ping-pong | ping-pong |
| rampa | fallido | incompleto | **correcto** | ping-pong |

---

## 5. Cronología completa (qué se hizo, día por día)

| Fecha | Qué |
|---|---|
| E2 | marco teórico, plan, modelo numérico propio de 3 celdas |
| 19/10 | VM, srsRAN 4G compilado con ZMQ, broker GNU Radio, **primer handover manual** (ida y vuelta) |
| 25/10 | orquestador; 11 pruebas de depuración (throttle del broker, CPU → se baja de 50 a 25 PRB, UTC en logs, etc.); **tanda 1** (rampa, 96) — después se supo que corrió con la VM cargada |
| 25–28/10 | **tanda 2** (escalones) en varias sesiones; se descubre que la carga viene de Windows (hallazgo 2) y que srsUE cuenta el TTT en evaluaciones (hallazgo 1); `medir_carga.py`, `medir_margen.py`, `juntar_tanda.py`; **96 escalones limpios** en `~/tanda2_final` |
| 27–29/10 | **rampa repetida en limpio**: 96/96 → **192 escenarios limpios** |
| 29/10 | snapshot "banco 192 completo"; **MongoDB 8 + Open5GS 2.8.0**; attach y handover intra-eNB con Open5GS |
| 31/10 | **handover S1 entre dos eNB** con evidencia; orquestador con `--modo s1` |
| 01/11 | **mini-barrido S1** (16 escenarios); **USRP etapa 0** (UHD + srsRAN con UHD + USB 3.0); **ML v4** (seis modelos); deck .pptx v4 (51 diapositivas) |
| 02/11 | respaldo de los datos a Google Drive (`respaldo_g11.tar.gz`, 181 MB) y **exportación de la VM** a `srsran-lab.ova` (~10 GB) |

---

## 6. Recibir la VM: importar y verificar (lo primero que hay que hacer)

### 6.1 Lo que tiene que pasar Daniel

| Archivo | Qué es | Dónde está |
|---|---|---|
| `srsran-lab.ova` (~10 GB) | la VM completa en su estado actual | Drive de Daniel o disco externo |
| `respaldo_g11.tar.gz` (181 MB) | todos los logs, carpetas de barrido, `~/sweep` y configs | Drive de Daniel (también va dentro de la VM, en `~`) |
| **Usuario `daniel` y su contraseña** | para entrar al Ubuntu y usar `sudo` | que Daniel la pase en privado |
| `Handover_LTE_ML_Grupo11.pptx` (v4, 51 diapositivas) | el deck final | chat de Daniel |
| `ml_g11_scripts.zip` | `armar_dataset.py`, `entrenar_modelos.py`, `ver_dataset.py`, `corridas_todas.csv` | chat de Daniel |
| Este documento | traspaso | — |
| Acceso al informe | el informe está como documento del asistente en la cuenta de Daniel; él tiene que **compartirlo** o exportarlo a Word/PDF | chat de Daniel |

> **Ojo:** la `.ova` lleva solo el **estado actual**. Los snapshots de VirtualBox ("banco 192 completo", "S1 completo", "listo USRP") **no viajan**. Lo primero después de importar es tomar un snapshot propio.

### 6.2 Requisitos de la laptop que recibe

| Requisito | Por qué |
|---|---|
| Windows o Linux con **VirtualBox 7.2.x** | la VM se hizo con 7.2.20 |
| **Extension Pack de la misma versión exacta** de VirtualBox | sin él no hay USB 3.0 y el USRP no se ve |
| CPU con **8 núcleos o más** y **12–16 GB de RAM** | la VM usa 6 vCPU y 6 GB; srsRAN es intensivo en CPU |
| CPU con **AVX** | MongoDB 8 (base de datos de Open5GS) no arranca sin AVX |
| ~25 GB libres en disco | la VM descomprimida |
| Puertos **USB 3.0** (azules o marcados SS) | para los USRP |
| Virtualización activada en la BIOS (VT-x / AMD-V) | VirtualBox la necesita |

### 6.3 Importar

1. Instalar VirtualBox 7.2.x y luego su Extension Pack (doble clic en el `.vbox-extpack`).
2. VirtualBox → **Archivo → Importar servicio virtualizado** → elegir `srsran-lab.ova` → Siguiente.
3. Revisar que diga 6 CPU y 6144 MB. Si la laptop tiene menos de 8 núcleos, bajar a 4 CPU (la carga va a subir; ver §6.5). Política MAC: "Incluir todas". Importar (~10 min).
4. Antes de arrancar: **Configuración → USB → Controlador USB 3.0 (xHCI)** marcado. Si no aparece, falta el Extension Pack.
5. Arrancar, entrar con el usuario `daniel`.
6. **Tomar snapshot**: Máquina → Tomar instantánea → "recibida OK".

### 6.4 Verificación paso a paso (en la terminal del Ubuntu)

```bash
# 1. AVX (tiene que imprimir "avx")
grep -o avx /proc/cpuinfo | head -1

# 2. Open5GS corriendo (tiene que decir "active" en todas)
systemctl is-active open5gs-mmed open5gs-sgwcd open5gs-sgwud open5gs-smfd open5gs-upfd open5gs-hssd open5gs-pcrfd mongod

# 3. srsRAN con UHD y ZMQ (tiene que listar libsrsran_rf_uhd.so y libsrsran_rf_zmq.so)
ls /usr/local/lib/libsrsran_rf_*
#    (al arrancar un srsenb también se ve: "Active RF plugins: libsrsran_rf_uhd.so libsrsran_rf_zmq.so")

# 4. Broker con samp_rate correcto (tiene que decir 5.76e6)
grep -m1 "samp_rate =" ~/intra_enb.py

# 5. Herramientas del barrido
ls ~/sweep
```

`~/sweep` tiene que contener al menos `orquestador.py`, `rr_template.conf`, `parse_ho.py`, `cerrar_barrido.py`, `medir_carga.py`, `medir_margen.py`, `juntar_tanda.py` y `diag.sh`.

**Prueba funcional (≈ 4 min):** un escenario S1 cuyo resultado se conoce.

```bash
cd ~/sweep
sudo python3 orquestador.py --modo s1 --perfil escalones --salida ~/prueba_import --solo 2
```

Debe terminar con una línea parecida a:

```
· ok · 8 handovers · S1 8/8 completos · UE 8 HO · … s · RRC ~3 ms
```

(En la laptop de Daniel dio 8 HO con RRC 3,14 ms.) Si sale `⚠ CARGADO` (RRC > 5 ms), revisa §6.5. Si sale `open5gs_inactivo`, el paso 2 de la verificación falló.

### 6.5 Condiciones obligatorias para cualquier corrida

Sin esto los datos salen "cargados" y no sirven:

1. **Ventana de VirtualBox maximizada y al frente** durante toda la corrida. No cambiar de ventana en Windows; usar el chat desde el celular.
2. Laptop **enchufada** y en el **modo de máximo rendimiento** (en la Lenovo de Daniel era el modo rojo con Fn+Q; en otras laptops: Configuración de Windows → Energía → Máximo rendimiento, más el modo "performance" del fabricante).
3. VM recién arrancada y **Firefox cerrado** dentro de la VM.
4. Mirar el `RRC x ms` que imprime el orquestador al final de cada escenario: **> 5 ms = cargado**, ese escenario se repite.
5. Para parar: **Ctrl+C justo después de una línea "ok"**, y borrar el escenario a medias con `sudo rm -rf ~/CARPETA/NNN_*` (los archivos son de root).
6. Opcional, para que Windows no frene la VM en segundo plano (no se probó; si se aplica, verificar con un escenario): en una consola de Windows como administrador
   `powercfg /powerthrottling disable /path "C:\Program Files\Oracle\VirtualBox\VirtualBoxVM.exe"`
7. No usar la pausa de VirtualBox con un barrido corriendo. Para apagar: `sudo poweroff`.
8. Desactivar el bloqueo de pantalla de Ubuntu:
   `gsettings set org.gnome.desktop.screensaver lock-enabled false; gsettings set org.gnome.desktop.session idle-delay 0`

---

## 7. Qué hay dentro de la VM (`/home/daniel`)

| Ruta | Contenido |
|---|---|
| `~/srsRAN_4G/` | código y compilación de srsRAN 4G 23.11 (commit `bef8680d5`), con ZMQ **y** UHD |
| `~/.config/srsran/` | `enb.conf`, `ue.conf`, `epc.conf`, `rr.conf` (lo reescribe el orquestador), `rr_enb1.conf` y `rr_enb2.conf` (S1) |
| `~/handover_broker.grc`, `~/intra_enb.py` | broker GNU Radio y su versión compilada (`samp_rate = 5.76e6`, XML-RPC en 8080) |
| `~/sweep/` | orquestador y herramientas (§8) |
| `~/barrido/` | tanda 1 original (rampa, **cargada**) + `carga_escenarios.csv` |
| `~/barrido_esc_mixto`, `~/barrido_esc`, `~/barrido_esc_rep` … `~/barrido_esc_rep5` | sesiones de la tanda 2 |
| **`~/tanda2_final/`** | tanda 2 final: 96 escalones limpios (enlaces a las corridas elegidas) + `corridas.csv` (162 corridas con su carga) |
| **`~/barrido_rampa_limpia/`** | 96 rampas limpias |
| **`~/barrido_s1/`** | mini-barrido S1 (16 escenarios) |
| `~/evidencia_s1_mme.txt` | log del MME con los 3 `HandoverRequest` de la demostración S1 |
| `~/datos_g11.zip`, `~/datos_s1.zip` | paquetes de datos que se subieron al chat |
| `~/prueba_uhd/` | compilación de prueba de UHD |
| `~/barrido_prueba*`, `~/p6`, `~/p_osc*`, `~/p_esc`, `~/logs` | pruebas de depuración |
| `~/respaldo_g11.tar.gz` | el respaldo completo (copia también en el Drive de Daniel) |
| `/etc/open5gs/mme.yaml` | PLMN 001/01, TAC 7 (original guardado en `mme.yaml.orig`) |

Abonado en Open5GS (MongoDB): IMSI `001010123456780`, K `00112233445566778899aabbccddeeff`, OPc `63BFA50EE6523365FF14C1F45F88737D`, APN `internet`.

> **Con `sudo`, srsenb y srsue leen la configuración de `/root/.config/srsran/`**, no la de `daniel`. Por eso los comandos pasan `--enb_files.rr_config=/home/daniel/...` y la dirección del MME por línea de comandos.

---

## 8. Herramientas (`~/sweep/`)

### 8.1 `orquestador.py`

Se ejecuta como root: `sudo python3 orquestador.py ...`

| Opción | Uso |
|---|---|
| `--modo intra\|s1` | intra (por defecto): srsEPC + 1 eNB con 2 celdas. s1: Open5GS + 2 eNB de una celda |
| `--perfil rampa\|escalones\|oscilante` | movimiento del usuario (por defecto rampa) |
| `--salida DIR` | carpeta de resultados |
| `--solo N` | solo el escenario N |
| `--ids 1-12,40,67` | lista de escenarios |
| `--desde N` / `--hasta N` | rango |
| `--como-tanda1` | rampa con la temporización de la tanda 1 (1 ciclo, reposo y cola de 12 s) |
| `--listar` | imprime la rejilla y sale |

En cada escenario: escribe el `rr.conf` desde la plantilla → lanza el núcleo (srsEPC en intra; en S1 comprueba que Open5GS esté activo) → eNB(s) → broker (con `xvfb-run`) → UE en el netns `ue1` (espera el attach hasta 180 s, reintenta una vez) → ping (a 172.16.0.1 en intra, a 10.45.0.1 en S1) → 20 s de calentamiento → perfil de movimiento → para todo → extrae los handovers → mide la carga del RRC → escribe `bitacora.csv` y `dataset_completo.csv`.

Salida típica por escenario:

```
[23:19:28]    · ok · 1 handovers · 156 s · RRC 1.91 ms
[22:25:34]    · ok · 0 handovers · 212 s · RRC 24.35 ms  ⚠ CARGADO
```

En S1 añade `S1 x/y completos · UE n HO`, y `⚠ NO CUADRA` si los handovers cruzados de los dos eNB no coinciden con los `HO successful` del UE.

> **Intra frente a S1 en la misma VM:** Open5GS arranca solo como servicio. Para usar `--modo intra` (que lanza srsEPC) hay que parar Open5GS antes: `sudo systemctl stop open5gs-*` (no se probó si conviven). Para volver a S1: `sudo systemctl start open5gs-*` o reiniciar la VM.

### 8.2 Las demás

| Script | Qué hace | Uso |
|---|---|---|
| `parse_ho.py` | cruza `enb.log` y `ue.log` y saca una fila por handover (intra) | lo llama el orquestador |
| `medir_carga.py` | intervalo del RRC (mediana y p90), evaluaciones A3, racha máxima, informes y **TTT efectivo**; escribe `carga_escenarios.csv` | `python3 medir_carga.py CARPETA` |
| `medir_margen.py` | margen real medido por el UE en la meseta favorable de los escalones; escribe `margen_escenarios.csv` | `python3 medir_margen.py CARPETA` |
| `juntar_tanda.py` | junta varias carpetas, elige por cada id la corrida limpia más reciente y escribe `corridas.csv` con todas | `python3 juntar_tanda.py DESTINO ORIGEN1 ORIGEN2 …` |
| `cerrar_barrido.py` | corrige el signo del margen y arma `dataset_final.csv` y `dataset_escenarios.csv` | `python3 cerrar_barrido.py CARPETA` |
| `diag.sh` | diagnóstico de una corrida en un comando | `bash diag.sh CARPETA` |

Extracción S1 (dentro del orquestador, `extraer_s1`), con las líneas exactas de srsENB:

- eNB origen: `transition detected - idle_st -> s1_source_ho_st` y `Starting S1 Handover of rnti=0x46 to cellid=0x19c01.`
- eNB destino: `User rnti=0x47 successfully handovered to cell_id=0x1` (con otro RNTI).
- Empareja cada inicio con el primer éxito en el **otro** eNB dentro de 15 s.

### 8.3 Arrancar el banco a mano (por si hay que mostrarlo en vivo)

Modo S1 (Open5GS ya corriendo como servicio); cada comando en una pestaña distinta, en este orden. Antes de cada `sudo ... &` en segundo plano, correr `sudo -v`.

```bash
# eNB 1
sudo srsenb --enb_files.rr_config=/home/daniel/.config/srsran/rr_enb1.conf --enb.enb_id=0x19B --enb.n_prb=25 \
  --enb.mme_addr=127.0.0.2 --enb.gtp_bind_addr=127.0.1.1 --enb.s1c_bind_addr=127.0.1.1 --log.filename=/tmp/enb1.log \
  --rf.device_name=zmq --rf.device_args="id=enb1,tx_port=tcp://*:2101,rx_port=tcp://localhost:2100,base_srate=5.76e6"
# eNB 2
sudo srsenb --enb_files.rr_config=/home/daniel/.config/srsran/rr_enb2.conf --enb.enb_id=0x19C --enb.n_prb=25 \
  --enb.mme_addr=127.0.0.2 --enb.gtp_bind_addr=127.0.1.2 --enb.s1c_bind_addr=127.0.1.2 --log.filename=/tmp/enb2.log \
  --rf.device_name=zmq --rf.device_args="id=enb2,tx_port=tcp://*:2201,rx_port=tcp://localhost:2200,base_srate=5.76e6"
# broker
xvfb-run -a python3 ~/intra_enb.py
# UE
sudo ip netns add ue1 2>/dev/null
sudo srsue --rf.device_name=zmq --rf.device_args="tx_port=tcp://*:2001,rx_port=tcp://localhost:2000,id=ue,base_srate=5.76e6" --gw.netns=ue1
# tráfico
sudo ip netns exec ue1 ping 10.45.0.1
# mover al usuario hacia la celda 2 (y volver con 1.0 / 0.5)
python3 -c "import xmlrpc.client as x; s=x.ServerProxy('http://localhost:8080'); s.set_cell_gain0(0.35); s.set_cell_gain1(1.0)"
# comprobar en el MME
sudo grep -E "eNB-S1 accepted|HandoverRequest" /var/log/open5gs/mme.log | tail
```

En la consola del UE se ve `Received HO command to target PCell=2, NCC=2` y `HO successful`.

---

## 9. Resultados del banco (detalle)

### 9.1 Escalones (tanda 2, 96 limpios, `~/tanda2_final`)

| Umbral efectivo | Lento | Medio | Rápido | Clase MRO |
|---|---|---|---|---|
| 1 dB | 3·6·6·6 | 8·8·8·8 | 8·14·14·14 | ping-pong 12/12 |
| 2 dB | 6·6·6·6 | 8·8·8·8 | 6·14·14·14 | ping-pong 12/12 |
| 3 dB | 1 × 8 | 1 × 8 | 1 × 8 | correcto 24/24 |
| 4 dB | 1 × 8 | 0 · 1 × 7 | 1 × 8 | correcto 23/24 |
| 5 dB | 0·1·1·1 | 0·1·1·1 | 0·1·1·1 | correcto 9/12 |
| 6 dB | 0 × 4 | 0 × 4 | 0 × 4 | fallido 12/12 |

- Ping-pong = **un handover por escalón**: en 80 s caben 6/8/14 saltos con mesetas de 15/10/5 s, justo lo medido.
- La frontera del ping-pong está entre 2 y 3 dB (margen de retorno medido ~2,3–2,8 dB). La del fallo, entre 5 y 6 dB (margen medido 5,46 dB).

### 9.2 Rampa repetida en limpio (96, `~/barrido_rampa_limpia`)

Umbral 1–5 dB: 2 HO (ida y vuelta) en todo; 6 dB: 1 HO (la vuelta solo tiene 5,46 dB). **96/96 coinciden con la física.** El TTT no influye (TTT efectivo máximo 2,41 s frente a rampas de 5–30 s).

### 9.3 La comparación más fuerte: las mismas 96 rampas

| | Correcto | Incompleto | Fallido |
|---|---|---|---|
| Tanda 1, VM cargada (25/10) | 13 | 25 | **58** |
| Repetida limpia (27–29/10) | **84** | 12 (los de 6 dB) | 0 |

Lo que en la tanda 1 parecía "efecto del TTT" era la carga de la VM.

### 9.4 Hallazgo 1 — srsUE cuenta el TTT en evaluaciones del RRC

Código de srsRAN 4G, commit `bef8680d5`:

- `srsue/src/stack/rrc/rrc_meas.cc`, líneas 1611–1628: `nof_tti_enter++` una vez por evaluación; dispara cuando `nof_tti_enter > TTT` (el TTT en ms tratado como número de evaluaciones).
- `srsue/src/stack/ue_stack_lte.cc`, líneas 526–532: cuando la pila va atrasada, la MAC se pone al día milisegundo a milisegundo pero el RRC se evalúa **una sola vez** por grupo.

```
TTT efectivo ≈ TTT configurado × intervalo entre evaluaciones del RRC
ej.: 480 ms × 52 ms ≈ 25 s  > 22,8 s de condición cumplida → no dispara
     128 ms ×  2 ms ≈ 0,26 s < 10,7 s                     → dispara
```

Es una simplificación de srsUE que deja de cumplir TS 36.331 (que define el TTT como tiempo) cuando el terminal no procesa en tiempo real.

### 9.5 Hallazgo 2 — Windows frena la VM

El i9-14900HX tiene P-cores y E-cores. Windows 11 manda VirtualBox a los E-cores cuando su ventana no está al frente. Prueba: al maximizar la VM, el RRC pasó de 9–21 ms a 2,2–2,8 ms sin tocar nada más. Se descartó la temperatura (CPU a 3,32 GHz, 7 % de uso total).

### 9.6 Hallazgo 3 — margen real 5,46 dB

`medir_margen.py` en 119 escenarios: mediana 5,46 dB (máximo 5,51) frente a 6,02 nominal. Es una compresión fija del banco (×0,907); por eso el umbral de 6 dB nunca dispara.

### 9.7 Handover S1 (Open5GS)

**Demostración (31/10):** 3 handovers S1 con NCC 2→3→4 y c-RNTI 0x46→0x47→0x48. En intra-eNB el NCC queda en 0 y el c-RNTI no cambia; en S1 el MME deriva una clave nueva para cada eNB destino y cada eNB asigna su RNTI. El MME registra 3 `HandoverRequest`. Evidencia en `~/evidencia_s1_mme.txt`.

**Mini-barrido (01/11, `~/barrido_s1`):** escalones, velocidad media, ids 2, 8, 14, …, 92 (los 8 pares a3/hys × TTT {128, 480}). 16/16 `ok`, RRC 2,6–3,5 ms, 42 handovers, 42 exitosos.

| Umbral | ids | S1 | Intra |
|---|---|---|---|
| 1 dB | 2, 8 | 8 · 8 | 8 · 8 |
| 2 dB | 26, 32 | 8 · 8 | 8 · 8 |
| 3 dB | 14, 20, 50, 56 | 1·1·1·1 | 1·1·1·1 |
| 4 dB | 38, 44, 74, 80 | 1·1·1·1 | 1·1·0·1 |
| 5 dB | 62, 68 | 1 · 1 | 1 · 1 |
| 6 dB | 86, 92 | 0 · 0 | 0 · 0 |

15/16 iguales (el 74 en intra era una anomalía conocida). **El tipo de handover no cambia las fronteras MRO.**

| Duración (inicio en origen → confirmación en destino) | n | Mediana | p25–p75 |
|---|---|---|---|
| **S1** | 42 | **360 ms** | 316–410 |
| **Intra**, mismos escenarios | 41 | **218 ms** | 179–242 |

S1 es ~140 ms más lento (+65 %; Mann-Whitney p = 3,2·10⁻¹¹) por la señalización a través del MME. Matiz: el RRC estuvo algo más cargado en S1 (~3 frente a ~2,2 ms).

---

## 10. Machine learning (la parte central de la sustentación)

### 10.1 Stack

| Capa | Herramientas |
|---|---|
| Radio y red | srsRAN 4G 23.11, ZeroMQ, GNU Radio, Open5GS 2.8, UHD 4.1 |
| Automatización | Python 3, `orquestador.py`, `parse_ho.py`, `medir_carga.py`, XML-RPC, bash |
| Datos y ML | pandas, NumPy, **scikit-learn 1.9**, matplotlib |
| Entorno | Ubuntu 22.04, VirtualBox 7.2, MongoDB 8, Windows 11 |

El ML se corre fuera de la VM, con los CSV que deja el orquestador (en `~/datos_g11.zip`: carpetas `tanda1/`, `tanda2/`, `rampa_limpia/`).

### 10.2 Dataset: 354 corridas (una fila por corrida, no por escenario)

| Fuente | Perfil | Corridas | Limpias |
|---|---|---|---|
| Tanda 1 original (VM cargada) | rampa | 96 | 23 |
| Tanda 2, todas las corridas (`corridas.csv`) | escalones | 162 | 115 |
| Rampa repetida en limpio | rampa | 96 | 96 |
| **Total** | | **354** | **234** |

Feature engineering: `umbral_db = a3_db + hys_db`; `ttt_ef_s = ttt_ms × periodo_rrc_ms / 1000` (**la variable que sale del hallazgo 1**); `limpia = periodo_rrc_ms ≤ 5`; `hubo_ho = handovers > 0`.

Ejemplo real: dos corridas con TTT 480 ms. Con el RRC a 2,17 ms → TTT efectivo 1,04 s → hubo handover. Con el RRC a 46,16 ms → 22,16 s → no hubo. Misma configuración, distinto resultado según la carga.

### 10.3 Código real

`armar_dataset.py` (se corre en una carpeta que tenga `datos_g11/` descomprimido):

```python
"""Grupo 11 · Une las tres fuentes en un dataset de una fila por corrida."""
import re
import pandas as pd

D = "datos_g11"  # carpeta del zip que sale de la VM

def config(nombre):
    """a3-6_hys-4_ttt-480_medio_esc -> (3.0 dB, 2.0 dB, 480 ms, 'medio')"""
    m = re.match(r"a3-(\d+)_hys-(\d+)_ttt-(\d+)_(\w+?)(?:_esc)?$", nombre)
    return int(m[1]) / 2, int(m[2]) / 2, int(m[3]), m[4]   # pasos de 0,5 dB

t1 = pd.read_csv(f"{D}/tanda1/carga_escenarios.csv").assign(fuente="tanda1_cargada", perfil="rampa")
t2 = pd.read_csv(f"{D}/tanda2/corridas.csv").assign(fuente="tanda2", perfil="escalones")
rl = pd.read_csv(f"{D}/rampa_limpia/carga_escenarios.csv").assign(fuente="rampa_limpia", perfil="rampa")

df = pd.concat([t1, t2, rl])[["fuente", "perfil", "escenario", "periodo_rrc_ms", "handovers"]]
df[["a3_db", "hys_db", "ttt_ms", "velocidad"]] = df.escenario.apply(lambda n: pd.Series(config(n)))

# --- feature engineering ---
df["umbral_db"] = df.a3_db + df.hys_db                       # lo que la vecina debe superar
df["ttt_ef_s"] = df.ttt_ms * df.periodo_rrc_ms / 1000        # hallazgo 1: srsUE cuenta evaluaciones
df["limpia"] = df.periodo_rrc_ms <= 5                        # control de carga
df["hubo_ho"] = (df.handovers > 0).astype(int)

df.to_csv("corridas_todas.csv", index=False)
print(f"{len(df)} corridas · {df.limpia.sum()} limpias")
print(df.groupby("fuente").size().to_string())
```

Salida: `354 corridas · 234 limpias` (rampa_limpia 96, tanda1_cargada 96, tanda2 162).

`entrenar_modelos.py`:

```python
"""Grupo 11 · ¿Habrá handover? Seis modelos de scikit-learn, con y sin la carga del terminal."""
import numpy as np
import pandas as pd
from sklearn.model_selection import RepeatedStratifiedKFold, cross_validate
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier

df = pd.read_csv("corridas_todas.csv")
df = df[df.umbral_db < 5.46]                       # solo donde el margen medido (5,46 dB) alcanza
df["log2_ttt"] = np.log2(df.ttt_ms)
df["vel"] = df.velocidad.map({"lento": 0, "medio": 1, "rapido": 2})
df["escalones"] = (df.perfil == "escalones").astype(int)
y = df.hubo_ho

FEATURES = {
    "solo configuración":   ["umbral_db", "log2_ttt", "vel", "escalones"],
    "config + carga RRC":   ["umbral_db", "log2_ttt", "vel", "escalones", "periodo_rrc_ms"],
}
MODELOS = {
    "Logistic Regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000)),
    "k-NN (k=7)":          make_pipeline(StandardScaler(), KNeighborsClassifier(7)),
    "SVM (RBF)":           make_pipeline(StandardScaler(), SVC()),
    "Decision Tree":       DecisionTreeClassifier(max_depth=3, random_state=0),
    "Random Forest":       RandomForestClassifier(300, min_samples_leaf=3, random_state=0),
    "Gradient Boosting":   GradientBoostingClassifier(random_state=0),
}
cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=10, random_state=0)   # 50 evaluaciones

print(f"{len(df)} corridas · {y.mean():.1%} con handover · baseline {max(y.mean(), 1 - y.mean()):.1%}\n")
print(f"{'modelo':<21}{'features':<21}{'accuracy':>10}{'AUC':>8}")
for nombre, modelo in MODELOS.items():
    for fs, cols in FEATURES.items():
        r = cross_validate(modelo, df[cols], y, cv=cv, scoring=["accuracy", "roc_auc"])
        print(f"{nombre:<21}{fs:<21}{r['test_accuracy'].mean():>9.1%}{r['test_roc_auc'].mean():>8.3f}")
```

Para correrlo (en la VM o en cualquier PC con Python 3):

```bash
pip3 install pandas scikit-learn matplotlib
python3 armar_dataset.py && python3 entrenar_modelos.py
```

### 10.4 Resultados (los números del deck y del informe)

318 corridas con umbral < 5,46 dB, 68,6 % con handover → **baseline 68,6 %**. Validación: RepeatedStratifiedKFold 5 × 10.

| Model | Config only: accuracy / AUC | Config + RRC load: accuracy / AUC |
|---|---|---|
| Logistic Regression | 67,2 % / 0,661 | 86,6 % / 0,881 |
| k-NN (k=7) | 64,1 % / 0,573 | 87,6 % / 0,874 |
| SVM (RBF) | 69,4 % / 0,606 | 88,1 % / 0,909 |
| Decision Tree | 66,4 % / 0,614 | 85,8 % / 0,931 |
| **Random Forest** | 62,7 % / 0,586 | **89,0 % / 0,968** |
| Gradient Boosting | 62,8 % / 0,607 | 88,4 % / 0,952 |

Otros resultados:

- **Banco limpio**, 4 clases MRO, Decision Tree de profundidad 4: **97,9 %**, igual que la regla física. Los 4 errores son escenarios de 5 dB que no traspasaron. Lectura: con el sistema ideal el ML reproduce la física; no hay nada más que aprender.
- **Confusion matrix** del Random Forest (fuera de muestra): corridas sin handover detectadas **15 → 78 de 100**; falsas alarmas **31 → 9** de 218.
- **Permutation importance** (Random Forest con carga): carga del RRC 0,344 · TTT 0,123 · umbral 0,043 · velocidad 0,036 · perfil 0,013. La carga pesa casi 3 veces más que el TTT.
- **Regla descubierta**: Decision Tree de profundidad 2 sobre umbral y log₂(TTT efectivo) corta en 2,75 → **TTT efectivo ≈ 6,7 s**. Por debajo, 211 de 238 corridas con handover; por encima, 73 de 80 sin handover. Accuracy 87,9 %. El modelo encontró en los datos lo que se dedujo leyendo el código de srsUE.

### 10.5 Impacto y política MRO

Probabilidad de handover predicha por el Random Forest (escalones, umbral 3 dB, velocidad media):

| RRC (ms) | 2,2 | 10 | 25 | 50 | 80 |
|---|---|---|---|---|---|
| Política ML, TTT 128 | 100 | 75 | **76** | **54** | 46 |
| Por defecto srsRAN, TTT 480 | 99 | 45 | **25** | **7** | 6 |
| Conservadora, TTT 1024 | 99 | 38 | 21 | 5 | 5 |

Son predicciones del modelo; lo medido las respalda: con la VM cargada, la configuración por defecto traspasó en 0 de 3 escenarios.

**Política MRO:** umbral efectivo de **3 dB** (evita el ping-pong de ≤ 2 dB y el fallo de ≥ 5 dB); sin carga, cualquier TTT; **con carga, el TTT mínimo (128 ms)**.

**Cómo contarlo:** el ML no le gana a la física cuando el sistema es ideal, y eso es un resultado. Aporta cuando entra una variable que la configuración no ve, la carga del terminal: pasa de adivinar (≤ 69 %) a 89 % y AUC 0,97, descubre el umbral de TTT efectivo y convierte la recomendación en una política que depende del estado del UE.

---

## 11. Entregables y dónde están

| Entregable | Estado | Dónde |
|---|---|---|
| **Deck `Handover_LTE_ML_Grupo11.pptx` v4** (51 diapositivas) | ✅ listo; solo falta la diapositiva 47 tras el laboratorio | chat de Daniel → pedírselo |
| **Informe final** (documento del asistente) | 🟡 completo en estructura; falta actualizar el ML a seis modelos y el USRP | cuenta de Daniel (asistente.ai/artifact/7u8Paw3rTUZCJKP6Vf4kbZ, privado: Daniel tiene que compartirlo o exportarlo a .docx) |
| Simulador interactivo del evento A3 (HTML) | ✅; falta actualizar la tabla "Lo que midió el banco" | cuenta de Daniel (privado) |
| Deck HTML antiguo de 18 diapositivas | reemplazado por el .pptx | cuenta de Daniel |
| Scripts de ML | ✅ | `ml_g11_scripts.zip` |
| Datos | ✅ | `~/datos_g11.zip`, `~/datos_s1.zip` en la VM; respaldo en Drive |

Mapa del deck v4:

| Diapositivas | Sección |
|---|---|
| 1–5 | Portada, resumen, evento A3, averías MRO, 6/7 compromisos del E2 |
| 6–12 | Banco: arquitectura, emulación del aire, radio, broker, orquestador, perfiles, rejilla |
| 13–18 | Resultados MRO: frontera de umbral, rampa limpia, TTT con carga, 58 vs 0 fallidas, periodo del RRC |
| 19–21 | Hallazgos: TTT efectivo, hallazgo 1 (código), hallazgo 2 (Windows) |
| 22–40 | ML: lazo cerrado, **stack**, del log a la fila, `armar_dataset.py`, dataset real, cross-validation, datos y permutation importance, `entrenar_modelos.py`, salida del entrenamiento, 6 modelos en un vistazo, banco limpio 97,9 %, accuracy/AUC, ROC, confusion matrix, regla de 6,7 s, heatmap, impacto, política |
| 41–46 | S1: montaje, evidencia NCC/c-RNTI, mini-barrido, duración, extracción |
| **47** | **USRP: "el software está listo, falta la sesión de laboratorio"** ← actualizar tras el lab |
| 48–51 | E2 vs medido, limitaciones, conclusiones, cierre |

Estructura del informe: Datos del grupo · Resumen · Introducción (objetivos) · Marco teórico (arquitectura, tipos de handover, evento A3, averías) · Metodología (entorno, handover intra y S1, perfiles, rejilla, control de carga, extracción) · Resultados (escalones, rampa, efecto de la carga, S1) · Modelo de ML (datos, banco limpio, con carga, recomendación) · Hallazgos (1, 2, 3) · Discusión (predicción del E2, cumplimiento, qué aporta el ML) · Validación con USRP · Limitaciones · Conclusiones y trabajo futuro · Referencias · Anexos (reproducción, evidencias, primer handover, materiales).

---

## 12. Limitaciones que hay que declarar

| Limitación | Cómo se trata |
|---|---|
| srsUE cuenta el TTT en evaluaciones del RRC | se mide el periodo del RRC por corrida; el modelo usa el TTT efectivo |
| Sensibilidad a la carga del host (Windows) | VM al frente; corridas con > 5 ms se repiten; la tanda 1 cargada queda como experimento natural de carga |
| Margen comprimido a 5,46 dB | se usa el margen medido, no el nominal |
| Sin desvanecimiento real | el óptimo no depende de la radio; trabajo futuro con el emulador de canal de srsUE |
| RSRP positivo bajo ZMQ, `rsrpResult` saturado en 97 | solo se usan diferencias |
| Duraciones dependientes de la carga | se reportan las del banco limpio |
| Sin handover prematuro | declarar; perfil futuro |
| S1 con solo 16 escenarios | mini-barrido; el barrido completo es trabajo futuro |
| USRP sin validar todavía | se resuelve en el laboratorio (§13) |

---

## 13. Sesión de USRP en el laboratorio (lo único técnico que falta)

### 13.1 Equipos (prestados por el laboratorio)

- **NI USRP-2901** (≈ B210, 2×2, 70 MHz – 6 GHz, USB 3.0) → hace de **eNB**.
- **Ettus USRP B200** (1×1, 70 MHz – 6 GHz, USB 3.0) → hace de **UE**.
- TX hasta +20 dBm; **RX máximo −15 dBm**.

### 13.2 Qué llevar

- La laptop con la VM importada y verificada (§6), con su **cargador**.
- Los 2 USRP con sus cables USB 3.0.
- Cables SMA macho-macho y **atenuadores de 30–40 dB en total** (por ejemplo, 2 de 20 dB en serie), aptos para 2,6 GHz o más.
- Celular para fotos del montaje.

### 13.3 Etapa 0 — ya hecha en la VM

UHD **4.1.0.5** (`libuhd-dev`, `uhd-host`) con las imágenes del FPGA (`uhd_images_downloader`, incluye b200 y b210). srsRAN recompilado con UHD y ZMQ. USB 3.0 (xHCI) en la VM. Open5GS con el abonado dado de alta. Se verificó que el banco ZMQ sigue igual tras recompilar.

### 13.4 Conectar

1. Cada USRP a un puerto **USB 3.0** de la laptop.
2. En la ventana de la VM: **Dispositivos → USB →** marcar cada "Ettus Research" (o "National Instruments").
3. En la VM: `lsusb` tiene que mostrarlos. Con `lsusb -t` tienen que colgar de `xhci_hcd ... 5000M`. Si dicen 480M, están en USB 2.0: cambiar de puerto.

> Nota: el B200/B210 cambia de identificador USB al cargar el firmware la primera vez, y VirtualBox puede soltarlo. Si `uhd_find_devices` falla después del primer intento, vuelve a marcarlo en Dispositivos → USB. Para que no pase, crear un **filtro USB** permanente en Configuración → USB → "+" con cada dispositivo.

### 13.5 Etapa 1 — Detección (10 min) → evidencia mínima

```bash
uhd_find_devices
uhd_usrp_probe --args="serial=XXXX"     # una vez por equipo, con el serial que imprime el anterior
```

Capturas: número de serie, tipo (b200 / b210), rango de frecuencias. Con esto el compromiso del E2 queda cubierto como mínimo.

### 13.6 Etapa 2 — Espectro, solo recepción (opcional, 20 min)

```bash
uhd_fft -f 2.68e9 -s 10e6 -g 40
```

Recibir no emite nada. Se puede usar antena **solo en RX**. Captura del espectro de la banda 7.

### 13.7 Etapa 3 — Tono conducido (30 min) → valida que "ganancia = dB"

Montaje: **2901 TX → atenuadores (30–40 dB) → B200 RX2**. Revisar los atenuadores **antes** de transmitir.

```bash
# TX (2901)
/usr/lib/uhd/examples/tx_waveforms --args="serial=<SERIAL_2901>" --freq 2.68e9 --rate 1e6 --wave-type SINE --wave-freq 100e3 --ampl 0.3 --gain 0
# RX (B200), en otra pestaña
uhd_fft --args="serial=<SERIAL_B200>" -f 2.68e9 -s 1e6 -g 20
```

Subir la ganancia de TX de 6 en 6 dB (0, 6, 12, 18, …) y anotar el pico recibido. Se espera que suba ~6 dB por paso en la zona lineal. Esto valida que el modelo del broker (ganancia ↔ dB) se cumple en radio real. Si `tx_waveforms` no está ahí: `find / -name tx_waveforms 2>/dev/null`.

Tabla a llenar:

| Ganancia TX (dB) | Pico RX (dB) | Δ respecto al anterior |
|---|---|---|
| 0 | | — |
| 6 | | |
| 12 | | |
| 18 | | |
| 24 | | |

### 13.8 Etapa 4 — Enlace LTE real (1–2 h, solo si hay medio día)

Mismo cable con atenuadores. Open5GS corre como servicio.

```bash
# eNB con el 2901
sudo srsenb --enb_files.rr_config=/home/daniel/.config/srsran/rr_enb1.conf \
  --rf.device_name=uhd --rf.device_args="serial=<SERIAL_2901>" --enb.n_prb=25 \
  --enb.mme_addr=127.0.0.2 --rf.tx_gain=50 --rf.rx_gain=40
# UE con el B200
sudo ip netns add ue1 2>/dev/null
sudo srsue --rf.device_name=uhd --rf.device_args="serial=<SERIAL_B200>" --rf.tx_gain=50 --rf.rx_gain=40 --gw.netns=ue1
# tráfico
sudo ip netns exec ue1 ping -c 20 10.45.0.1
```

- Objetivo: `Network attach successful`, ping y, si da tiempo, `iperf3`. Después, una tabla de RSRP (consola del UE, tecla `t`) frente a la ganancia de TX.
- Muchas `U` u `O` en la consola (underflow/overflow): bajar a 15 PRB (`--enb.n_prb=15`), cerrar programas, VM al frente y máximo rendimiento. El USB dentro de una VM es exigente; si no se estabiliza, quedarse con las etapas 1–3, que ya son evidencia suficiente.
- Sin attach: probar ±10 dB de ganancia, revisar el CFO en la consola del UE, confirmar la misma EARFCN (3350) en los dos.
- Ojo con `rr_enb1.conf`: tiene una vecina S1 declarada; para una celda sola no estorba.

### 13.9 Evidencia para el anexo (Alex)

Fotos del montaje (cable y atenuadores visibles), capturas de cada etapa, la tabla del tono y, si sale, la consola del UE con `Network attach successful` sobre radio real. En el informe hay que **declarar: enlace conducido con atenuadores, sin emisión al aire**.

### 13.10 Después del laboratorio

- Diapositiva 5: pasar a **"Cumplimos los 7 compromisos del Entregable 2"** (si al menos salió la etapa 1).
- Diapositiva 47: cambiar "falta la sesión de laboratorio" por los resultados reales (capturas de `uhd_usrp_probe`, la tabla del tono y la foto del montaje).
- Informe: completar la sección "Validación con USRP" y el anexo B.
- Diapositiva 50 e informe: sacar el USRP del "trabajo futuro" si se hizo la etapa 4.

---

## 14. Preparar la sustentación

### 14.1 Mensajes clave (en este orden)

1. Construimos un banco LTE real por software: la pila es la del estándar, solo el aire es emulado.
2. **El umbral efectivo decide la clase MRO**: ping-pong con ≤ 2 dB, correcto con 3–5 dB, fallido con 6 dB.
3. **Con el banco limpio, el TTT no importa**: lo que parecía su efecto era la carga del terminal (58 fallidas frente a 0 en las mismas 96 rampas).
4. Encontramos **por qué**, en el código de srsUE: cuenta el TTT en evaluaciones del RRC.
5. **El ML aporta donde la configuración no ve**: sin la carga, nadie supera el baseline; con ella, Random Forest 89 % y AUC 0,97. El modelo redescubre solo la regla de 6,7 s.
6. Política MRO: 3 dB y, con carga, TTT mínimo. Con el RRC a 25 ms triplica los handovers frente a la configuración por defecto.
7. **El handover S1 funciona con Open5GS** y tarda 360 ms frente a 218 ms del intra-eNB.
8. USRP: enlace conducido, sin emisión al aire.

### 14.2 Reparto sugerido

| Quién | Parte |
|---|---|
| Daniel | banco, hallazgos y ML (diapositivas 6–40) |
| Johan | introducción, teoría (A3, MRO) y handover S1 (1–5, 41–46) |
| Alex | USRP, limitaciones y conclusiones (47–51) |

### 14.3 Preguntas probables y respuestas

| Pregunta | Respuesta corta |
|---|---|
| ¿Por qué ZeroMQ y no radio real? | repetible, cientos de corridas sin laboratorio; solo el aire se emula, los mensajes RRC/NAS/S1AP son los del estándar; el USRP valida la parte de radio |
| ¿Por qué el ML no supera a la regla con el banco limpio? | porque el sistema es determinista en el umbral: el modelo llega al 97,9 %, igual que la física. Aporta cuando hay una variable oculta (la carga) |
| ¿No hay data leakage? | toda métrica es fuera de muestra (cross-validation 5 × 10); el StandardScaler va dentro del Pipeline; la carga se mide **antes** de decidir, en el propio terminal |
| ¿Por qué 6 dB nunca dispara si el margen es 6,02? | el margen medido es 5,46 dB (compresión fija ×0,907 del banco) |
| ¿Cómo sabes que es S1 y no intra? | NCC 2→3→4 (el MME deriva clave nueva), c-RNTI nuevo en cada eNB y `HandoverRequest` en el log del MME |
| ¿Por qué el S1 tarda más? | pasa por el MME: HO Required → Handover Request → Ack → HO Command → Notify; el intra se resuelve dentro del eNB |
| ¿Qué es el TTT efectivo? | TTT × intervalo entre evaluaciones del RRC; es como srsUE lo cuenta en realidad (rrc_meas.cc 1611–1628) |
| ¿Por qué 192 escenarios? | 4 offsets × 2 histéresis × 4 TTT × 3 velocidades × 2 perfiles |
| ¿Sirve en una red real? | las fronteras de umbral y la lógica MRO sí; las duraciones absolutas no (banco emulado). En un UE comercial el TTT se cuenta en ms, pero la idea de política dependiente del estado se mantiene |

---

## 15. Lista de pendientes (en orden) con responsable

| # | Tarea | Quién | Tiempo | Detalle |
|---|---|---|---|---|
| 1 | Importar la VM, snapshot "recibida OK", verificación §6.4 y escenario de prueba S1 | compañero que recibe | 1 h | §6 |
| 2 | Pedir al laboratorio los USRP (mínimo 2 h, ideal medio día) y conseguir atenuadores | Alex / Johan | — | §13.1–13.2 |
| 3 | Sesión de USRP: etapas 1, 2, 3 (y 4 si hay tiempo) | Alex (+ quien tenga la VM) | 2 h – medio día | §13 |
| 4 | Actualizar el deck: diapositivas 5, 47 y 50 | quien tenga el .pptx | 30 min | §13.10 |
| 5 | Actualizar el informe: sección ML con los **seis modelos** y nombres en inglés (§10.4), sección USRP y anexo | Daniel o quien tenga acceso al informe | 1–2 h | §10, §13 |
| 6 | Teoría del S1 en el informe (flujo S1AP) | Johan | 1 h | §3.3, §9.7 |
| 7 | Ensayo de la sustentación con el reparto de §14.2 | los tres | 1 h | §14 |
| 8 | Confirmar la **fecha de entrega final** | cualquiera | — | todavía no se sabe |
| 9 | Opcional: corregir `cerrar_barrido.py` | — | 30 min | §16 |
| 10 | Opcional: tabla del simulador con los números finales | Daniel | 15 min | — |

---

## 16. Detalle técnico del arreglo opcional de `cerrar_barrido.py`

No afecta a los resultados (el análisis final calcula la clase por su cuenta), pero deja el script consistente:

1. Etiqueta el ping-pong solo si el retorno ocurre en **< 1 s**; en escalones los retornos tardan 5–15 s. Arreglo: en perfil escalones, `handovers > 1` → `ping_pong`; en rampa, `handovers > 2` → `ping_pong`.
2. La columna `velocidad` sale como `lento_esc`: la regex no separa el sufijo `_esc`. Arreglo: usar `(\w+?)(?:_esc|_osc)?(?:_s1)?$`.

---

## 17. Glosario rápido

| Término | Significado |
|---|---|
| A3 | evento: una vecina supera a la servidora por un umbral durante el TTT |
| umbral efectivo | `a3_offset + hysteresis` (en dB) |
| TTT / TTT efectivo | time-to-trigger configurado / el que realmente aplica srsUE (TTT × intervalo del RRC) |
| MRO | Mobility Robustness Optimisation (TS 36.300 §22.4.2) |
| broker | flowgraph de GNU Radio que mezcla las dos celdas con ganancias controladas por XML-RPC |
| RRC x ms | intervalo mediano entre evaluaciones del RRC del UE; > 5 ms = corrida cargada |
| intra-eNB / S1 / X2 | handover dentro de un eNB / a través del MME / directo entre eNB (srsRAN 4G no tiene X2) |
| NCC | Next hop Chaining Count: sube en cada handover S1 porque el MME deriva una clave nueva |
| PCI / ECI | identidad física de celda / enb_id + cell_id |
| baseline | lo que acierta quien siempre dice la clase mayoritaria (68,6 %) |
| AUC | área bajo la ROC: 0,5 azar, 1 perfecto |
| permutation importance | cuánto cae el acierto al desordenar una variable |

---

## 18. Referencias

- ETSI TS 136 331 §5.5.4.4 — evento A3, `a3-Offset`, `hysteresis`, `timeToTrigger`.
- ETSI TS 136 300 §10.1.2.2 (handover S1) y §22.4.2 (MRO).
- Software Radio Systems. *srsRAN 4G 23.11 documentation* — "Intra-eNB & S1 Handover" y "srsRAN 4G with ZeroMQ Virtual Radios". docs.srsran.com/projects/4g
- Open5GS 2.8 documentation. open5gs.org
- Gomez-Miguelez, I., et al. (2016). srsLTE: An open-source platform for LTE evolution and experimentation. *WiNTECH '16*.
- Pedregosa, F., et al. (2011). Scikit-learn: Machine Learning in Python. *JMLR* 12, 2825–2830.
- Ettus Research. *USRP Hardware Driver (UHD) 4.1 manual*.
