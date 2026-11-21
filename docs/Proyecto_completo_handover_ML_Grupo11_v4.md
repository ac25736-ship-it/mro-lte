# Optimización del handover con ML en LTE: documento técnico completo (v4)

**Comunicaciones Móviles · Trabajo aplicativo 2026-II · Grupo 11**
Johan Huaman Mallqui · Alex Cordova Mejia · Daniel Ocaña Quispe
UNMSM · Facultad de Ingeniería Electrónica y Eléctrica

Estado del proyecto al **9 de noviembre de 2026, 23:45** (hora de Lima).
Reemplaza a la v3 (28/10) y a las notas de avance sueltas (29/10, 31/10, 01/11, 09/11) y a la guía de traspaso del 02/11. Reúne todo: el montaje desde cero, cada decisión y cada error, los resultados finales del banco, el ML, el handover S1 con Open5GS, la validación con USRP en el laboratorio, el traspaso al Ubuntu nativo de Alex y el estado de los entregables. Con este documento, cualquier integrante del grupo o un asistente de IA debe poder entender, reproducir y continuar el trabajo sin haber estado presente.

---

## Índice

- [Antes de seguir: cómo continuar este trabajo](#antes-de-seguir-cómo-continuar-este-trabajo)
0. Resumen en una página
1. El proyecto: qué prometimos y qué cumplimos
2. Fundamentos técnicos imprescindibles
3. Arquitectura del banco de pruebas
4. Montaje del entorno desde cero (VM)
5. Configuración de radio: las dos celdas
6. El broker de GNU Radio
7. Primer handover manual (19 de octubre)
8. Registro de eventos y extracción del dataset
9. Automatización: el orquestador
10. Historia de depuración del barrido
11. Tanda 1 original: rampa, con la VM cargada
12. Tanda 2: escalones, resultado final
13. Tanda 1 repetida en limpio: rampa completa (96/96)
14. Hallazgos técnicos del banco
15. Modelo de ML para MRO (versión final, seis modelos)
16. Simulador interactivo
17. Open5GS y handover S1 entre dos eNodeB
18. Validación con radio real: USRP en el laboratorio
19. Respaldo, exportación de la VM y banco en Ubuntu nativo
20. Entregables: deck, informe, scripts y artifacts
21. Limitaciones que hay que declarar
22. Trabajo pendiente y plan
23. Guía de uso rápida (todos los comandos)
24. Inventario de archivos
25. Glosario
- Referencias

---

## Antes de seguir: cómo continuar este trabajo

Esta sección es para la persona o el asistente de IA que retome el proyecto.

### Instrucciones para un asistente de IA que lea esto

1. **Este documento es la fuente de verdad.** No tienes acceso a los chats anteriores ni a los artifacts privados de Daniel salvo los que te pasen. Todo lo medido está aquí con sus números.
2. **Respuestas cortas y directas**, en español informal. Comandos listos para copiar y pegar, diciendo **qué tiene que salir** para saber que funcionó. Paso a paso: el usuario pega la salida o manda captura y recién das el siguiente paso.
3. **Verifica antes de afirmar.** Si no sabes algo del banco, propón cómo comprobarlo (un `grep`, un `ls`, un escenario de prueba). Al grupo le molesta, con razón, que se afirme algo sin verificarlo, y Daniel revisa el código.
4. **Nombres técnicos en inglés**, sin traducir: Random Forest, Gradient Boosting, Decision Tree, Logistic Regression, k-NN, SVM, accuracy, AUC, ROC, confusion matrix, cross-validation, feature engineering, baseline, permutation importance, handover, ping-pong, time-to-trigger (TTT).
5. **Diapositivas visuales**: el contexto se da con imágenes, diagramas y capturas reales, no solo con tarjetas de texto. Primero se muestra el trabajo real (código, capturas, datos) y después los resultados.
6. **Regla de oro de radio: nada se transmite al aire.** Con USRP solo enlaces por cable con 30–40 dB de atenuación. La banda 7 (2,6 GHz) es licenciada. Nunca TX directo a RX sin atenuadores: el RX del B200 aguanta −15 dBm como máximo. Antes de cualquier transmisión, pedir foto de la cadena.
7. El objetivo del grupo es **exonerarse del examen**: el informe y la sustentación tienen que impresionar, con números honestos.

### Dónde estamos exactamente (09/11/2026)

| Pieza | Estado |
|---|---|
| Banco srsRAN 4G + ZeroMQ, 2 celdas, handover intra-eNB | ✅ estable |
| Orquestador (`--ids`, `--como-tanda1`, carga en vivo, `--modo s1`) | ✅ |
| Tanda 2 (escalones), 96 limpios | ✅ `~/tanda2_final` |
| Tanda 1 repetida en limpio (rampa), 96 limpios | ✅ `~/barrido_rampa_limpia` |
| **192 escenarios limpios** + 162 corridas con carga medida (354 en total) | ✅ |
| ML final: seis modelos de scikit-learn, código y salidas reales | ✅ (§15) |
| Open5GS 2.8 + MongoDB 8 en lugar de srsEPC | ✅ 29/10 |
| **Handover S1 entre dos eNodeB**, con evidencia en el MME | ✅ 31/10 |
| Mini-barrido S1 (16 escenarios) + duración S1 frente a intra | ✅ 01/11 |
| USRP etapa 0 (UHD, srsRAN con UHD, USB 3.0 en la VM) | ✅ 01/11 |
| VM exportada (`srsran-lab.ova`) + respaldo en Drive | ✅ 02/11 |
| **Banco reconstruido en el Ubuntu nativo de Alex**, prueba S1 8/8 | ✅ 07–09/11 |
| **Sesión USRP en laboratorio** (probe, benchmark, espectro, tono, portadora LTE) | ✅ 09/11 |
| Deck `Handover_LTE_ML_Grupo11.pptx` v6, 58 diapositivas | ✅ |
| Informe final (documento del asistente en la cuenta de Daniel) | ✅ al día |
| Teoría del S1 para la sustentación (Johan) | 🟡 pendiente |
| Ensayo de la sustentación | 🟡 pendiente |
| **Fecha de entrega final** | ❓ sin confirmar |

**Los 7 compromisos del Entregable 2 están cumplidos.** Lo que queda es preparar la sustentación (§22).

### Condiciones obligatorias para cualquier corrida en la VM

Si no se cumplen, los datos salen "cargados" y no sirven (§14.2):

1. **Ventana de VirtualBox maximizada y al frente** toda la corrida. El chat se usa desde el celular.
2. Laptop enchufada con el **cargador original** y en **modo de máximo rendimiento** (en la Lenovo Legion de Daniel: modo rojo con Fn+Q).
3. VM recién arrancada y **Firefox cerrado** dentro de la VM.
4. Mirar el `RRC x ms` que imprime el orquestador al final de cada escenario: **más de 5 ms = `⚠ CARGADO`**, ese escenario se repite.
5. Parar con **Ctrl+C justo después de una línea "ok"** y borrar el escenario a medias con `sudo rm -rf CARPETA/NNN_*` (los archivos son de root).
6. Bloqueo de pantalla desactivado: `gsettings set org.gnome.desktop.screensaver lock-enabled false; gsettings set org.gnome.desktop.session idle-delay 0`.

En el **Ubuntu nativo** de Alex no hace falta la regla de la ventana (no hay hipervisor): el RRC va a ~1 ms. Igual, laptop enchufada y en máximo rendimiento.

### Cómo trabajar con el grupo

- **Daniel** escribe en español informal muy abreviado; quiere respuestas cortas, comandos listos y lo que tiene que salir. Sus sesiones son de 1–1,5 h y prefiere parar él mismo con Ctrl+C. Revisa el código: no afirmar nada sin verificarlo.
- En la VM, los archivos llegan por el chat: se descargan desde Firefox dentro de la VM y se mueven con `mv ~/Downloads/ARCHIVO ~/sweep/`. Si `mv` dice *cannot stat*, falta descargar.
- Para devolver datos: zip con `python3 -m zipfile -c` (no hay `zip` instalado en la VM) o subida a Google Drive desde Firefox.
- La Lenovo Legion de Daniel se calienta si pasa 6–7 h enchufada; sesiones de 1–2 h no son problema. La tapa quedó configurada otra vez en "Suspender" (08/11).
- **Alex** tiene ahora el banco completo en su HP con Ubuntu nativo y trabaja con su propio asistente; es quien lleva el USRP.
- **Johan** prepara la teoría del handover S1 para la sustentación.

---

## 0. Resumen en una página

**Qué es.** Un banco de pruebas LTE completamente por software: srsRAN 4G (eNodeB y terminal reales, mensajes del estándar) con radios virtuales ZeroMQ. Un "broker" en GNU Radio mezcla las dos celdas con ganancias que se cambian en vivo por XML-RPC: bajar una y subir la otra equivale a que el usuario camina de una celda a otra. Un orquestador en Python repite el experimento cientos de veces variando `a3_offset`, `hysteresis`, `time_to_trigger` y la velocidad, registra cada handover y arma un dataset. Con ese dataset se entrenan seis modelos de scikit-learn en el marco de la **MRO** (TS 36.300 §22.4.2). Además: handover **S1** entre dos eNodeB con **Open5GS**, y validación de la radio con un **USRP B200** y un analizador **R&S FSH4**.

| Resultado | Dato |
|---|---|
| Escenarios limpios | **192** (96 escalones + 96 rampa), RRC ≤ 5 ms en todos |
| Frontera de umbral | ≤ 2 dB → **ping-pong**; 3–5 dB → **correcto**; 6 dB → **fallido** |
| Margen real del banco | **5,46 dB** (nominal 6,02) |
| Rampa limpia | **96/96** coinciden con la física |
| Efecto del TTT en banco limpio | **ninguno** (41/42, 40/42, 42/42, 41/42 escenarios con HO para 128/256/480/1024 ms) |
| Mismas 96 rampas, VM cargada frente a limpia | correcto/incompleto/fallido **13/25/58** frente a **84/12/0** |
| Hallazgo 1 | srsUE cuenta el TTT en **evaluaciones del RRC**: TTT efectivo = TTT × intervalo del RRC |
| Hallazgo 2 | Windows 11 manda la VM a los **E-cores** si su ventana no está al frente: RRC de 2 a 30–80 ms |
| Hallazgo 3 | el margen nominal de 6,02 dB llega comprimido a 5,46 dB |
| ML sin la carga | ningún modelo supera el baseline (68,6 %) |
| ML con la carga del RRC | **Random Forest 89,0 % de accuracy, AUC 0,968** |
| Regla que descubre el modelo | hay handover si el **TTT efectivo < ~6,7 s** |
| Impacto de la política ML | RRC a 25 ms: 76 % frente a 25 % de la configuración por defecto; a 50 ms: 54 % frente a 7 % |
| Handover S1 | demostrado (NCC 2→3→4, c-RNTI nuevo, `HandoverRequest` en el MME); mini-barrido 15/16 igual al intra |
| Duración del handover | S1 **360 ms** frente a intra **218 ms** (mediana, +65 %) |
| Reproducibilidad | banco reconstruido en Ubuntu nativo: S1 **8/8**, RRC **1,07 ms** (3,14 en la VM) |
| USRP: linealidad | ganancia TX de 40 a 80 dB → **1,00 dB/dB** medido con el FSH4 |
| USRP: portadora LTE real | srsENB con UHD en 2680 MHz, **OBW 4,52 MHz** frente a 4,48 MHz simulados |

---

## 1. El proyecto: qué prometimos y qué cumplimos

### 1.1 Objetivo

Optimizar los parámetros de handover de LTE (los del evento A3) usando datos medidos en un banco experimental y un modelo de aprendizaje automático, en el marco de la **MRO** (*Mobility Robustness Optimisation*, TS 36.300 §22.4.2): reducir los handovers tardíos, los prematuros y el ping-pong.

### 1.2 Roles: lo planeado frente a lo real

| Integrante | En el E2 | En la práctica |
|---|---|---|
| Johan | Open5GS y handover S1 | el S1 lo hizo Daniel en su VM; Johan prepara la teoría del S1 (flujo S1AP) para el informe y la sustentación |
| Alex | USRP, broker y modelo de canal | lideró la sesión del USRP (09/11) y tiene el banco reconstruido en su Ubuntu nativo |
| Daniel | scripts, dataset y modelo | banco completo, broker, orquestador, 354 corridas, ML, S1, informe y deck |

### 1.3 Los 7 compromisos del Entregable 2

| # | Compromiso | Semana | Estado | Evidencia |
|---|---|---|---|---|
| 1 | Broker GNU Radio: 2 celdas, ganancias por XML-RPC, primer HO | S10 | ✅ 19/10 | handover de ida y vuelta (§7) |
| 2 | Orquestador: barrido A3 automatizado | S10 | ✅ 25/10 | modos intra y S1, carga en vivo (§9, §17) |
| 3 | Dataset de 192 escenarios reales | S11–12 | ✅ | 192 limpios + 162 con carga (§12, §13) |
| 4 | Modelo frente a reglas y configuración por defecto | S11–12 | ✅ | 6 modelos, AUC 0,968, política MRO (§15) |
| 5 | Open5GS en lugar de srsEPC | S9 | ✅ 29/10 | attach, ping y HO intra (§17.2) |
| 6 | Dos eNodeB por S1 y handover S1 | S9 | ✅ 31/10 | NCC 2→3→4, mini-barrido de 16 (§17) |
| 7 | USRP en laboratorio: espectro, probe, enlace conducido | S9 | ✅ 09/11 | 1,00 dB/dB; portadora LTE 4,52 MHz (§18) |

Lo que se hizo de más: los tres hallazgos del banco (§14), la comparación cargada frente a limpia (58 fallidas frente a 0), el simulador interactivo (§16), la reproducción en Ubuntu nativo (§19.3) y las medidas OBW/ACLR de la portadora real (§18.6).

### 1.4 Qué pasó con la predicción del E2

La diapositiva 19 del E2 presentó un modelo numérico propio (3 celdas, ISD 1 km, sombreado de 6 dB, 3 840 filas) que concluía: *«gana un offset de 4 dB con TTT de 128 ms en las tres velocidades»*.

| Predicción del E2 | Tanda 1 cargada (25/10) | Banco limpio (192 escenarios) |
|---|---|---|
| Umbral de ~4 dB es el mejor | ✅ | ✅ 3–4 dB es el óptimo |
| TTT 128 ms es el mejor | ✅ aparentemente | ⚠️ con banco limpio el TTT no importa; con carga, sí conviene el mínimo |
| Ping-pong con parámetros agresivos | ❌ la rampa no lo produjo | ✅ los escalones lo producen con umbral ≤ 2 dB |
| No cambia con la velocidad | ✅ | ✅ misma frontera en las tres |

Así se cuenta en la sustentación: la recomendación de umbral se confirmó; la del TTT, solo bajo carga, y el banco permitió explicar por qué.

---

## 2. Fundamentos técnicos imprescindibles

Esta sección no repite el marco teórico del E2; resume solo lo que hace falta para
entender las decisiones del banco.

### 2.1 Arquitectura EPS e interfaces

```
            E-UTRAN                         EPC
  ┌────┐  Uu  ┌──────────┐ S1-MME ┌─────┐ S6a ┌─────┐
  │ UE │──────│ eNodeB 1 │────────│ MME │─────│ HSS │
  └────┘      └──────────┘        └─────┘     └─────┘
                  │  ╲ S1-U          │ S11
               X2 ┆   ╲           ┌──────┐  S5  ┌──────┐  SGi
                  ┆    ╲──────────│ S-GW │──────│ P-GW │────── Internet
              ┌──────────┐        └──────┘      └──────┘
              │ eNodeB 2 │
              └──────────┘
```

| Interfaz | Protocolo | En nuestro banco |
|---|---|---|
| Uu | RRC · PDCP / RLC / MAC / PHY | sí, sobre ZeroMQ en lugar de aire |
| S1-MME | S1AP sobre SCTP | sí (señalización NAS) |
| S1-U | GTP-U sobre UDP | sí (datos de usuario) |
| **X2** | X2AP + GTP-U de reenvío | **no existe en srsRAN 4G** |
| S6a | Diameter | conceptual: srsEPC lleva el HSS dentro del mismo proceso |
| S11 · S5 | GTP-C | conceptual: srsEPC fusiona S-GW y P-GW en un binario |

**X2** conecta dos eNodeB directamente. Lleva la negociación del traspaso (X2AP) y un
túnel por el que el eNodeB origen reenvía al destino los paquetes en vuelo. srsRAN 4G
no lo implementa, y de eso sale la estructura del proyecto:

- Traspaso entre dos celdas del **mismo** eNodeB → **intra-eNB**: no necesita X2,
  todo ocurre dentro de srsENB. Es lo que está hecho.
- Traspaso entre eNodeB **distintos** → sin X2, tiene que pasar por el MME:
  **handover por S1** (TS 36.300 §10.1.2.2). srsEPC no lo soporta; hace falta
  **Open5GS**. Se hizo entre el 29 y el 31/10 (§17).

### 2.2 Tipos de handover

| | Intra-eNB | X2 | S1 |
|---|---|---|---|
| Cuándo | entre celdas del mismo eNB | entre eNB con enlace X2 | entre eNB vía el MME |
| Señalización | solo RRC dentro del eNB | X2AP; Path Switch al MME | S1AP: HO Required → HO Command |
| Interrupción | la menor | baja | mayor (pasa por el núcleo) |
| srsRAN 4G 23.11 | sí | no | sí, con Open5GS |
| En el proyecto | celdas 1 ↔ 2 (eNB 1) | — | eNB 0x19B (PCI 1) ↔ eNB 0x19C (PCI 2), §17 |

### 2.3 El evento A3

El terminal mide la potencia de la celda que lo sirve y de las vecinas, y avisa al
eNodeB cuando una vecina pasa a ser "suficientemente mejor". La condición de entrada
(TS 36.331 §5.5.4.4) es:

```
Mn + Ofn + Ocn − Hys  >  Mp + Ofp + Ocp + Off
```

- `Mn`, `Mp`: medida de la vecina y de la servidora (aquí, RSRP filtrada).
- `Ofn`, `Ocn`, `Ofp`, `Ocp`: offsets por frecuencia y por celda; en el banco son 0.
- `Hys`: histéresis.
- `Off`: el `a3-Offset`.

Simplificando con los offsets a cero: **la vecina tiene que superar a la servidora
en más de `Off + Hys`**. A esa suma la llamamos **umbral efectivo**:

```
umbral_efectivo = a3_offset + hysteresis
```

Esta variable resultó clave en el análisis: `a3_offset` por separado no tiene un
efecto significativo (p = 0,40), pero el umbral efectivo sí (p = 0,006).

La condición tiene que mantenerse durante todo el **time-to-trigger (TTT)**. Solo
entonces el terminal envía el *measurement report* y el eNodeB decide traspasar.

> **Unidades — error que se corrigió en el E2.** `a3-Offset` e `hysteresis` se
> codifican en **pasos de 0,5 dB**. En el `rr.conf` de srsRAN, `a3_offset = 6`
> significa **3 dB**, no 6. La diapositiva 14 del E2 decía "6 dB" y se corrigió.
> Se comprobó experimentalmente el 19/10: con una diferencia de 1,58 dB entre
> celdas no disparaba; disparó al pasar de 3 dB.

| Parámetro en `rr.conf` | Valor | Equivale a |
|---|---|---|
| `a3_offset` | 2 · 4 · 6 · 8 | 1 · 2 · 3 · 4 dB |
| `hysteresis` | 0 · 4 | 0 · 2 dB |
| `time_to_trigger` | 128 · 256 · 480 · 1024 | milisegundos, directo |

Otros parámetros del informe de medición que aparecen en el `rr.conf`:

- `trigger_quant = "RSRP"`: la magnitud que se compara.
- `report_amount = 1`: cuántos informes envía el terminal cada vez que se dispara.
- `report_interv = 120`: separación entre informes repetidos (ms).
- `rsrp_config = 4`: coeficiente del **filtro de capa 3** (k = 4), que suaviza las
  medidas antes de evaluarlas: `F_n = (1 − a)·F_(n−1) + a·M_n` con `a = 1/2^(k/4)`.

### 2.4 Las tres averías que mide la MRO

| Avería | Qué pasa |
|---|---|
| **Handover tardío** | el enlace cae (RLF) antes de cambiar de celda; el terminal se restablece en otra |
| **Handover prematuro** | el enlace cae justo después del traspaso; el terminal vuelve a la celda de origen |
| **Ping-pong** | el terminal regresa a la celda anterior poco después, sin necesidad real |

La disyuntiva que la MRO intenta equilibrar: parámetros **agresivos** (umbral bajo,
TTT corto) reaccionan rápido pero generan ping-pong; parámetros **conservadores**
evitan el ping-pong pero llegan tarde.

### 2.5 Cómo mide la potencia srsRAN bajo ZeroMQ

Tres hallazgos del 19/10 que condicionan qué variables se pueden usar:

1. **El `rsrpResult` del informe RRC está saturado.** Es un índice de 0 a 97 con
   `RSRP_dBm = índice − 141`. Bajo ZeroMQ siempre vale **97** (−44 dBm, el tope),
   porque no hay pérdida de propagación. No sirve como variable.
2. **El log del terminal sí trae RSRP utilizable.** Los valores salen positivos
   (62,70 dBm con ganancia 1,0), lo que no tiene sentido físico, pero las
   **diferencias son exactas**:

   | Ganancia | RSRP medido | Esperado (20·log₁₀) |
   |---|---|---|
   | 1,0 | 62,70 dBm | referencia |
   | 0,5 | 56,99 dBm | 56,68 ✓ |
   | 0,3 | 52,30 dBm | 52,24 ✓ |

   Como el evento A3 compara diferencias, eso es lo que importa.
3. **El terminal mide la celda vecina mucho menos que la propia**: en la primera
   corrida, 1 368 medidas de servidora frente a 123 de vecina (11:1). Bajo carga,
   la vecina llega a medirse cada 15–25 segundos. Esto es la raíz de casi todos los
   problemas de §10.

---

## 3. Arquitectura del banco de pruebas

### 3.1 Vista completa

```
 ENTORNO  Windows 11 → VirtualBox 7.2.20 → Ubuntu 22.04.5 · 6 vCPU · 6 GB · 60 GB

 1 · PLANO DE RADIO Y RED
 ┌────────┐ S1  ┌──────────────────┐ ZMQ 2101 ┌───────────────────┐ ZMQ 2000 ┌──────────┐ SGi ┌────────┐
 │ srsEPC │─────│ srsENB           │─────────▶│ GNU Radio         │─────────▶│ srsUE    │─────│ ping   │
 │MME·HSS │     │ celda 1 · PCI 1  │ ZMQ 2201 │ × cell_gain0      │          │netns ue1 │     │ iperf3 │
 │ S/P-GW │     │ celda 2 · PCI 2  │─────────▶│ × cell_gain1  → Σ │◀─────────│172.16.0.2│     └────────┘
 └────────┘     └──────────────────┘◀─────────│ XML-RPC :8080     │ ZMQ 2001 └──────────┘
                              2100 / 2200     └───────────────────┘
                                                      ▲
 2 · PLANO DE CONTROL Y DATOS                         │ set_cell_gain0/1
 ┌───────────────┐   escribe rr.conf, lanza procesos, mueve ganancias
 │ orquestador.py│───────────────────────────────────────────────────────────────┐
 └───────────────┘                                                               │
        │ por escenario                                                          │
        ▼                                                                        ▼
 enb.log · ue.log · ganancias.csv ──▶ parse_ho.py ──▶ dataset.csv ──▶ cerrar_barrido.py
                                                                         │
                                         dataset_final.csv (1 fila por HO)
                                         dataset_escenarios.csv (1 fila por escenario)
                                                                         │
                                                       modelo.py · figuras.py
```

### 3.2 Puertos ZeroMQ

| Flujo | Celda 1 | Celda 2 | Terminal |
|---|---|---|---|
| El eNB transmite (DL) | tx 2101 | tx 2201 | — |
| El broker entrega al UE | — | — | rx 2000 |
| El UE transmite (UL) | — | — | tx 2001 |
| El broker entrega al eNB | rx 2100 | rx 2200 | — |

El cruce de puertos es lo que emula el aire: lo que el eNodeB transmite por 2101 y
2201, GNU Radio lo multiplica por una ganancia, lo suma y lo entrega al terminal
por 2000. El terminal transmite por 2001 y GNU Radio lo copia a las dos celdas.

### 3.3 Por qué esta arquitectura

- **ZeroMQ en lugar de radio real**: el experimento es repetible, no hace falta
  laboratorio y se puede correr cientos de veces de madrugada.
- **Lo único emulado es el aire.** Todo lo demás es la pila LTE real: los mensajes
  RRC, NAS y S1AP son los del estándar. Un handover en el banco recorre el mismo
  procedimiento que en una red comercial.
- **GNU Radio como broker**: la forma documentada por srsRAN de tener dos celdas
  y controlar cuánto "oye" el terminal de cada una.
- **Multiplicar por una ganancia equivale a cambiar la distancia**: bajar
  `cell_gain0` y subir `cell_gain1` es alejarse de la celda 1 y acercarse a la 2.
  El margen entre celdas es `20·log₁₀(g_destino / g_servidora)` dB.

---

## 4. Montaje del entorno desde cero

### 4.1 Equipo

| Componente | Valor |
|---|---|
| Portátil | Lenovo Legion, Windows 11 |
| Procesador | Intel Core i9-14900HX (24 núcleos, 32 hilos) |
| Memoria | 32 GB |
| Virtualización | habilitada en la BIOS |

Se descartó WSL2: el montaje necesita espacios de nombres de red, interfaces GTP y
una aplicación gráfica (GNU Radio), y en WSL2 eso da problemas.

### 4.2 Máquina virtual

**Oracle VirtualBox 7.2.20**.

| Parámetro | Valor | Motivo |
|---|---|---|
| Nombre | `srsran-lab` | — |
| Sistema | Ubuntu 22.04.5 LTS, escritorio, 64 bits | la 24.04 da problemas al compilar srsRAN 4G |
| Memoria | **6144 MB** | srsRAN exige CPU, no memoria |
| Procesadores | **6** | ver nota |
| Disco | 60 GB dinámico | ~12 GB tras instalar; los logs son lo que más crece |
| Vídeo | 128 MB, aceleración 3D | el escritorio va a tirones con 16 MB |
| Red | NAT | suficiente |

> **Nota sobre los procesadores — no cambiar.** El 25/10 se probó subir a 12
> núcleos para acelerar. El resultado fue peor: el escenario tardó 339 s en lugar de
> ~150, el RTT mínimo subió de 111 a 749 ms y no hubo handovers. Una explicación
> plausible es que el i9-14900HX mezcla núcleos de rendimiento y de eficiencia, y
> VirtualBox no garantiza en cuáles caen los vCPU. Además, **las dos tandas tienen
> que correr con la misma configuración** para ser comparables. Se volvió a 6.

> **Instantánea.** Existe una instantánea de VirtualBox llamada **"banco
> funcionando"** (25/10, 14:53) con todo instalado. Para volver a ella: VM apagada →
> Instantáneas → seleccionar → Restaurar.

### 4.3 Ubuntu y Guest Additions

- Idioma del sistema en **inglés**: los mensajes de srsRAN se buscan mejor así.
- Teclado: Spanish (Latin American).

Guest Additions (portapapeles compartido). El autoarranque no funcionó:

```bash
cd /media/$USER/VBox_GAs_7.2.20
sudo ./VBoxLinuxAdditions.run
sudo reboot
```

Ubuntu 22.04 arranca bajo Wayland, donde el servicio de portapapeles no se inicia
solo:

```bash
VBoxClient --clipboard
echo "VBoxClient --clipboard" >> ~/.profile
```

En la terminal de Linux: copiar `Ctrl+Shift+C`, pegar `Ctrl+Shift+V` o clic
derecho → Paste. `Ctrl+C` **cancela** el comando en curso.

### 4.4 srsRAN 4G

Ojo con el nombre: **srsRAN 4G** (`srsran/srsRAN_4G`) trae eNB, UE y EPC. El
**srsRAN Project** es solo el gNB de 5G y no incluye UE. Se usa el primero.

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y cmake make gcc g++ pkg-config \
     libfftw3-dev libmbedtls-dev libboost-program-options-dev \
     libconfig++-dev libsctp-dev libzmq3-dev git

git clone https://github.com/srsran/srsRAN_4G.git
cd srsRAN_4G && mkdir build && cd build
cmake ../
grep -i zeromq CMakeCache.txt        # debe decir ZEROMQ_FOUND:INTERNAL=TRUE
make -j6                             # ~20 min
sudo make install
sudo ldconfig                        # imprescindible
srsran_install_configs.sh user       # SIN sudo
```

Versión instalada: **srsRAN 4G 23.11**, commit `bef8680d5`, rama master.

Si `cmake` no detecta ZeroMQ, srsRAN compila sin radio virtual y nada funciona.
Comprobar siempre esa línea de `CMakeCache.txt` antes de `make`.

### 4.5 Problemas del montaje y soluciones

| Síntoma | Causa | Solución |
|---|---|---|
| `error while loading shared libraries: libsrsran_rf.so.0` | el sistema no indexó `/usr/local/lib` | `sudo ldconfig` |
| configs en `/root/.config/srsran` | se ejecutó `srsran_install_configs.sh` con `sudo` | repetirlo sin `sudo` |
| el eNB abría 1 canal en vez de 2 | con `sudo` lee el `rr.conf` de `/root` | pasar `--enb_files.rr_config=/home/daniel/.config/srsran/rr.conf` |
| `Failed to initiate S1 connection` | EPC no estaba corriendo | lanzar srsEPC primero |
| `Received ConnectionReject` en el UE | el eNB aún no tenía S1 | esperar al EPC |
| el eNB moría al parar GNU Radio | `fail_on_disconnect=true` | quitarlo de `--rf.device_args` |
| UE en "Attaching UE…" tras reiniciar el eNB | sockets ZMQ obsoletos en el broker | reiniciar todo en orden |
| portapapeles sin funcionar | sesión Wayland | `VBoxClient --clipboard` |

### 4.6 Orden de arranque (estricto)

```
srsEPC  →  srsENB  →  broker GNU Radio  →  srsUE
```

Si se reinicia cualquier pieza, hay que reiniciar también todas las que van después.
El orquestador lo hace solo; a mano hay que respetarlo.

### 4.7 Espacio de nombres del terminal

El UE necesita su propia pila de red aislada:

```bash
sudo ip netns add ue1
```

Se pierde al reiniciar la VM. El orquestador la recrea si falta.

---

## 5. Configuración de radio: las dos celdas

### 5.1 Plantilla `rr_template.conf`

El orquestador escribe `~/.config/srsran/rr.conf` a partir de esta plantilla en cada
escenario, sustituyendo los tres marcadores. **No editar `rr.conf` a mano.** Se
muestra la sección `cell_list`, que es la que importa (la plantilla completa incluye
también `mac_cnfg` y `phy_cnfg` con los valores por defecto de srsRAN):

```c
cell_list =
(
  {
    rf_port      = 0;
    cell_id      = 0x01;
    tac          = 0x0007;
    pci          = 1;
    root_seq_idx = 204;
    dl_earfcn    = 3350;
    ho_active    = true;
    scell_list = ()
    meas_cell_list = ( { eci = 0x19B02;  dl_earfcn = 3350;  pci = 2; } );
    meas_report_desc = (
      {
        eventA          = 3;
        a3_offset       = __A3_OFFSET__;
        hysteresis      = __HYSTERESIS__;
        time_to_trigger = __TTT__;
        trigger_quant   = "RSRP";
        max_report_cells = 1;
        report_interv   = 120;
        report_amount   = 1;
      }
    );
    meas_quant_desc = { rsrq_config = 4;  rsrp_config = 4; };
  },
  {
    rf_port      = 1;
    cell_id      = 0x02;
    tac          = 0x0007;
    pci          = 2;
    root_seq_idx = 268;
    dl_earfcn    = 3350;
    ho_active    = true;
    scell_list = ()
    meas_cell_list = ( { eci = 0x19B01;  dl_earfcn = 3350;  pci = 1; } );
    meas_report_desc = (
      {
        eventA          = 3;
        a3_offset       = __A3_OFFSET__;
        hysteresis      = __HYSTERESIS__;
        time_to_trigger = __TTT__;
        trigger_quant   = "RSRP";
        max_report_cells = 1;
        report_interv   = 120;
        report_amount   = 1;
      }
    );
    meas_quant_desc = { rsrq_config = 4;  rsrp_config = 4; };
  }
);
```

### 5.2 Qué significa cada parámetro

| Parámetro | Valor | Significado |
|---|---|---|
| `rf_port` | 0 y 1 | puerto de radio distinto por celda, para controlarlas por separado en el broker |
| `cell_id` | 0x01 y 0x02 | identificador de celda dentro del eNodeB |
| `pci` | 1 y 2 | identidad física: lo que usa el terminal para distinguirlas |
| `dl_earfcn` | 3350 en ambas | **misma frecuencia** (banda 7, DL 2680 / UL 2560 MHz): handover intrafrecuencia, reuso 1 |
| `ho_active` | true | habilita el traspaso; tiene que estar en las dos |
| `meas_cell_list` | la otra celda | cada celda declara a la otra como vecina |
| `eci` | 0x19B01 / 0x19B02 | E-UTRAN Cell Identifier = `enb_id` (0x19B, el de `enb.conf`) seguido de `cell_id` |
| `root_seq_idx` | 204 y 268 | secuencias de acceso aleatorio distintas, para no confundir PRACH entre celdas |

**Restricción de PCI.** Celdas vecinas deben tener distinto `PCI mod 3`, porque ese
resto fija las subportadoras de las señales de referencia. PCI 1 (resto 1) y PCI 2
(resto 2) cumplen.

### 5.3 Ancho de banda y muestreo — cómo se llegó a 25 PRB

| Fecha | PRB | `base_srate` | Por qué |
|---|---|---|---|
| E2 (una celda) | 25 | 5,76 MHz | configuración inicial del banco |
| 19/10 (primer HO) | 50 | 23,04 MHz | valores de la guía oficial de handover de srsRAN |
| **25/10, ambas tandas** | **25** | **5,76 MHz** | con 50 PRB la VM no daba abasto (§10, paso 6) |

Con 25 PRB y 5,76 MHz el cómputo se divide por cuatro respecto a 50 PRB y 23,04 MHz,
y el banco vuelve a coincidir con la configuración documentada en el E2. Se pasa al
eNodeB con `--enb.n_prb=25`.

| Parámetro común de radio | Valor |
|---|---|
| Banda / EARFCN | 7 · 3350 → DL 2680 MHz, UL 2560 MHz |
| Ancho de banda | 25 PRB (5 MHz), FDD, SISO |
| PLMN / TAC | 00101 / 7 |
| IP del UE / pasarela | 172.16.0.2 / 172.16.0.1 |

---

## 6. El broker de GNU Radio

### 6.1 El flowgraph

Archivo `~/handover_broker.grc`, descargado de la documentación oficial de srsRAN:

```bash
wget https://docs.srsran.com/projects/4g/en/latest/_downloads/41742cf2f30ae7b90c8822332605c811/handover_broker.grc
```

Tres cadenas:

```
DESCENDENTE (eNB → UE)
 ZMQ REQ Source tcp://localhost:2101 ─▶ Multiply Const (cell_gain0) ─┐
                                                                      ├─▶ Add ─▶ ZMQ REP Sink tcp://*:2000
 ZMQ REQ Source tcp://localhost:2201 ─▶ Multiply Const (cell_gain1) ─┘

ASCENDENTE (UE → eNB)
 ZMQ REQ Source tcp://localhost:2001 ─▶ Throttle (samp_rate) ─┬─▶ ZMQ REP Sink tcp://*:2100
                                                               └─▶ ZMQ REP Sink tcp://*:2200

CONTROL
 QT GUI Range cell_gain0 (0…1, paso 0,1, inicial 1)
 QT GUI Range cell_gain1 (0…1, paso 0,1, inicial 0)
 XMLRPC Server localhost:8080
 Variable samp_rate = 5.76e6
```

### 6.2 Control remoto: XML-RPC

Se añadió un bloque **XMLRPC Server** (`localhost`, puerto `8080`; GRC lo muestra
como "8.08k"). No se conecta a nada: publica como métodos remotos las variables del
flowgraph. Cada `QT GUI Range` genera un método `set_<nombre>`:

```python
import xmlrpc.client
srv = xmlrpc.client.ServerProxy("http://localhost:8080")
srv.set_cell_gain0(0.35)
srv.set_cell_gain1(1.00)
```

Esto es lo que convierte el experimento manual (mover deslizadores) en uno
automatizable.

### 6.3 Compilar a Python y correr sin ventana

El orquestador no puede abrir GNU Radio Companion; necesita el script:

```bash
grcc -o ~ ~/handover_broker.grc       # el flag es -o, no -d
```

El script se llama según el **título** del flowgraph, no según el `.grc`: sale
`~/intra_enb.py`.

Los bloques de Qt exigen pantalla. Con **Xvfb** (pantalla virtual) corre sin abrir
ventana:

```bash
sudo apt install -y xvfb
xvfb-run -a python3 ~/intra_enb.py
```

Los avisos `failed to XInitThreads()` y `Ignoring XDG_SESSION_TYPE=wayland` son
normales.

### 6.4 `samp_rate` tiene que ser igual al `base_srate` — hallazgo crítico

El flowgraph oficial trae `samp_rate = 1.92M`. Ese valor alimenta al bloque
**Throttle** del enlace ascendente. Si el banco corre más rápido (5,76 o 23,04 MHz),
el throttle **estrangula el uplink** a una fracción de la tasa real: el terminal no
consigue enviar sus informes de medición a tiempo y los handovers no ocurren
(§10, paso 4). **Cada vez que se cambie el `base_srate` de srsENB y srsUE hay que
cambiar `samp_rate` en el flowgraph y recompilar con `grcc`.**

Valor actual: **`samp_rate = 5.76e6`**. Para comprobarlo:

```bash
grep -m1 "samp_rate =" ~/intra_enb.py
```

---

## 7. Primer handover manual (19 de octubre)

### 7.1 Lanzamiento a mano

Entonces se usaba 50 PRB / 23,04 MHz. Cuatro terminales:

```bash
# 1
sudo srsepc
# 2
sudo srsenb --enb_files.rr_config=/home/daniel/.config/srsran/rr.conf \
  --rf.device_name=zmq \
  --rf.device_args="id=enb,tx_port0=tcp://*:2101,tx_port1=tcp://*:2201,rx_port0=tcp://localhost:2100,rx_port1=tcp://localhost:2200,base_srate=23.04e6"
# 3
gnuradio-companion ~/handover_broker.grc      # y pulsar play
# 4
sudo srsue --rf.device_name=zmq \
  --rf.device_args="tx_port=tcp://*:2001,rx_port=tcp://localhost:2000,id=ue,base_srate=23.04e6" \
  --gw.netns=ue1
```

Luego `sudo ip netns exec ue1 ping 172.16.0.1` para mantener tráfico y mover los
deslizadores despacio: `cell_gain0` 1,0 → 0,5, `cell_gain1` 0,0 → 1,0.

### 7.2 Resultado

Terminal:

```
Received HO command to target PCell=2, NCC=0
Random Access Complete.     c-rnti=0x46, ta=0
HO successful
Received HO command to target PCell=1, NCC=0
HO successful
```

eNodeB:

```
[RRC] Rx SRB1 PDU, rnti=0x46 - measurementReport (8 B)
[RRC] FSM "rrc_mobility" - transition detected - idle_st -> intraenb_ho_st (cause: ho_meas_report_ev)
[RRC] Starting intraeNB Handover of rnti=0x46 to 0x19b02.
[RRC] User rnti=0x46 successfully handovered to cell_id=0x2
```

Dos handovers, ida y vuelta; 707 ms de duración media; 2,52 % de pérdida en el ping.

### 7.3 Verificación del umbral A3

Con `cell_gain0 = 0,5` y `cell_gain1 = 0,6` **no disparó**:
`20·log₁₀(0,6/0,5) = 1,58 dB < 3 dB`. Disparó al pasar `cell_gain1` de 0,71, que es
cuando la diferencia supera 3 dB. Es la prueba experimental de que `a3_offset = 6`
son 3 dB.

---

## 8. Registro de eventos y extracción del dataset

### 8.1 Niveles de registro

Cada proceso escribe su log a un archivo con `--log.filename=` y niveles por capa.

| Tanda | srsENB | srsUE |
|---|---|---|
| Tanda 1 (rampa) | `all=info`, `rrc=debug` | `all=info`, `rrc=debug` |
| Tanda 2 (escalones) | `all=warning`, `rrc=debug` | `all=warning`, `rrc=debug`, `phy=info`, `nas=info` |

En la tanda 2 se bajó todo a `warning` salvo las capas que lee el parser, para
reducir escritura a disco (el log del UE pasaba de 30 000 líneas por escenario).
**Esto es una diferencia entre tandas que hay que declarar**: menos carga de disco
puede bajar la latencia del banco. Por eso el RTT de cada escenario se registra y
entra al modelo como variable de control.

### 8.2 Las líneas que importan

> **Hora de los logs.** srsRAN escribe las marcas en **UTC**. En Lima son 5 horas
> menos: `20:54` en un log son las `15:54` en el reloj. `ganancias.csv` también va en
> UTC para que se puedan cruzar.

**Log del UE — medida de la celda servidora (RRC):**
```
2026-10-20T03:53:20.626356 [RRC] [I] MEAS:  New measurement serving cell: earfcn=0, pci=1, rsrp=62.70 dBm, cfo=-165.2 Hz
```

**Log del UE — medida de una vecina (PHY):**
```
2026-10-20T03:54:23.257274 [PHY] [I] [3315] INTRA-LTE-3350: Found neighbour cell: PCI=002, RSRP= 54.8 dBm, RSRQ= -8.7, peak_idx=172800, CFO=-0.2Hz
```

**Log del UE — evaluación del evento A3 (RRC debug):**
```
[RRC] [D] MEAS:  eventId=eventA3, pci=2, Ms=56.23, hyst=0.00, Thresh=0.00, enter_condition=1, exit_condition=0
```
`enter_condition=1` significa que en esa evaluación la vecina cumplía la condición.

**Log del UE — envío del informe:**
```
[RRC] [D] SRB1 - Tx measurementReport (8 B)
```

**Log del eNodeB — el ciclo completo de un handover:**

| Evento | Línea |
|---|---|
| Informe recibido | `Rx SRB1 PDU, rnti=0x46 - measurementReport (8 B)` |
| Disparo | `FSM "rrc_mobility" - transition detected - idle_st -> intraenb_ho_st (cause: ho_meas_report_ev)` |
| Orden de handover | `Starting intraeNB Handover of rnti=0x46 to 0x19b02.` |
| **Confirmación** | `User rnti=0x46 successfully handovered to cell_id=0x2` |

> **La línea de confirmación es la "verdad" del dataset.** srsENB solo la escribe
> cuando recibe del terminal el `RRCConnectionReconfigurationComplete` en la celda
> destino: el traspaso se negoció, el terminal se enganchó y lo confirmó. El
> terminal lo registra por su cuenta como `HO successful` en su propio log. Cuando
> el dataset dice que un handover ocurrió, es porque esta línea existe.

> **Cuidado al contar informes.** Cada informe ocupa **3 líneas** en `enb.log`: la
> cabecera y dos líneas de contenido JSON. Hay que contar solo las cabeceras
> (`- measurementReport`). La columna `informes_medicion` de la tanda 1 contaba las
> tres y está multiplicada por 3; `cerrar_barrido.py` ya está corregido.

### 8.3 `parse_ho.py`

Lee `enb.log` y `ue.log`, los cruza por marca de tiempo y escribe una fila por cada
intento de handover.

Expresiones regulares clave (`TS` es la marca ISO del inicio de línea):

```python
RE_SERV    = TS + r".*MEAS:\s+New measurement serving cell:\s*earfcn=(\d+),\s*pci=(\d+),\s*rsrp=([-+0-9.]+|[-+]?nan)\s*dBm"
RE_VEC     = TS + r".*INTRA-LTE-(\d+):\s*Found neighbour cell:\s*PCI=(\d+),\s*RSRP=\s*([-+0-9.]+)\s*dBm"
RE_DISPARO = TS + r'.*FSM "rrc_mobility".*transition detected.*->\s*(\w+_ho_st)\s*\(cause:\s*([\w]+)\)'
RE_INICIO  = TS + r".*Starting\s+(intraeNB|S1)\s+Handover of rnti=(0x[0-9a-fA-F]+)\s+to\s+(0x[0-9a-fA-F]+)"
RE_EXITO   = TS + r".*User rnti=(0x[0-9a-fA-F]+) successfully handovered to cell_id=(0x[0-9a-fA-F]+)"
```

`RE_INICIO` reconoce la palabra `S1`, pero **en la práctica no sirve para el handover
por Open5GS**: en S1 el inicio dice `to cellid=…` y la confirmación aparece en el log del
otro eNodeB con otro RNTI. Para S1 se escribió `extraer_s1()` dentro del orquestador (§17.5).

Algoritmo:

1. Recorre el log del eNB y agrupa disparo → inicio → éxito de cada handover.
2. Para cada disparo, toma del log del UE la **última** medida de servidora y de
   vecina anteriores a ese instante.
3. Calcula `margen_db = rsrp_vecina − rsrp_servidora`, la duración y el tiempo
   desde el handover anterior.
4. Clasifica.

Uso:
```bash
python3 parse_ho.py enb.log ue.log -o dataset.csv \
        --a3-offset 6 --hysteresis 0 --ttt 480 --escenario nombre
```

Columnas de salida:

| Columna | Origen | Notas |
|---|---|---|
| `ho_id`, `t_disparo`, `t_inicio`, `t_exito` | enb.log | |
| `clase` | enb.log | `intraeNB` o `S1` |
| `rnti`, `celda_destino` | enb.log | |
| `pci_servidora`, `pci_vecina` | ue.log | |
| `rsrp_servidora_dbm`, `rsrp_vecina_dbm`, `rsrq_vecina_db` | ue.log | |
| `margen_db` | calculado | puede faltar si no hubo medida de vecina reciente |
| `rsrp_idx_servidora`, `rsrp_idx_vecina` | enb.log | siempre 97, saturado (§2.5) |
| `duracion_ho_ms` | calculado | inicio → éxito |
| `segundos_desde_ho_previo` | calculado | base para el ping-pong |
| `ping_pong` | calculado | 1 si vuelve a la celda anterior en < `pingpong_s` (1 s por defecto) |
| `resultado` | clasificado | ver abajo |
| `a3_offset_*`, `hysteresis_*`, `ttt_ms`, `escenario` | argumentos | |

Clasificación del `resultado`:

| Valor | Condición |
|---|---|
| `exito` | disparo, inicio y confirmación |
| `ping_pong` | éxito, pero regreso a la celda anterior antes de `pingpong_s` |
| `fallo` | arrancó y nunca se confirmó |
| `sin_inicio` | se disparó pero no hubo orden de handover |

### 8.4 `cerrar_barrido.py`

Se ejecuta al terminar una tanda:

```bash
python3 ~/sweep/cerrar_barrido.py ~/barrido
```

Hace tres cosas.

**1. Corrige el signo del margen reconstruido.** El margen tiene que ser siempre
`destino − servidora`. El orquestador de la tanda 1 calculaba siempre
`20·log₁₀(g1/g0)`, que es correcto cuando sirve la celda 1 pero sale invertido
cuando sirve la 2. El script lee el `ganancias.csv` de cada escenario, busca las
ganancias vigentes en el instante del disparo y recalcula orientando por
`pci_servidora` (o deduciéndolo de `celda_destino`). Escribe `dataset_final.csv`.

**2. Construye un dataset por escenario**, incluidos los que no produjeron ningún
handover. Sin estas filas el modelo solo vería casos buenos. Escribe
`dataset_escenarios.csv` con:

| Columna | Qué es |
|---|---|
| `escenario`, `perfil`, `velocidad`, `rampa_s` | identificación |
| `a3_offset_db`, `hysteresis_db`, `ttt_ms` | parámetros probados |
| `handovers`, `exitos`, `fallos`, `ping_pong` | conteos |
| `condicion_a3_veces` | veces que el UE evaluó la condición como cumplida |
| `informes_medicion` | informes que llegaron al eNB |
| `duracion_media_ms`, `margen_medio_db` | promedios de los handovers |
| `rtt_medio_ms`, `perdida_pct` | latencia y pérdida del ping en ese escenario |
| `etiqueta` | resultado del escenario |

Etiquetas:

| Etiqueta | Condición |
|---|---|
| `ping_pong` | algún handover marcado como ping-pong |
| `handover_ok` | al menos un handover completado |
| `handover_fallido` | hubo intentos y ninguno se completó |
| `handover_tardio` | **la condición A3 se cumplió y nunca hubo traspaso** |
| `sin_condicion` | la condición ni siquiera llegó a cumplirse |

**3. Imprime un resumen**: reparto de etiquetas, tasa de traspaso por TTT,
velocidad y offset, rangos de duración y margen, RTT del banco.

El nombre de carpeta lleva el perfil como sufijo (`_esc`, `_osc`); el script lo
reconoce y lo pone en la columna `perfil`.

### 8.5 `diag.sh`

Diagnóstico de una corrida en un solo comando:

```bash
bash ~/sweep/diag.sh ~/carpeta_de_salida
```

Muestra: bitácora, filas del dataset, estadística del ping, attach, veces que se
cumplió la condición A3, informes recibidos por el eNB, eventos de handover,
medidas de vecina, ganancias inicial/extremo/final y errores de ambos lados. Deja
copia en `/tmp/diag.txt`.

---

## 9. Automatización: el orquestador

`~/sweep/orquestador.py`. Se ejecuta como root para que no pida contraseña a mitad
del barrido:

```bash
sudo python3 orquestador.py --perfil escalones --salida ~/barrido_esc
```

### 9.1 Qué hace en cada escenario

1. Mata cualquier resto de la corrida anterior (`pkill -9` de srsue, srsenb,
   srsepc e `intra_enb.py`).
2. Escribe `rr.conf` desde `rr_template.conf` con el `a3_offset`, la `hysteresis`
   y el TTT del escenario.
3. Lanza **srsEPC**; espera 3 s.
4. Lanza **srsENB** con `--enb.n_prb=25`, `base_srate=5.76e6` y los dos canales
   ZMQ; espera a ver `eNodeB started` en su salida (máx. 60 s).
5. Lanza el **broker** con `xvfb-run -a python3 ~/intra_enb.py`; reintenta la
   conexión XML-RPC hasta que responde (máx. 60 s) y fija las ganancias iniciales
   `(1,0 · 0,5)`.
6. Espera 5 s y lanza **srsUE** en el namespace `ue1`; espera
   `Network attach successful` en la consola o en `ue.log` (máx. 180 s). Si no
   llega, **reintenta el UE una vez**.
7. Lanza `ping -i 1 172.16.0.1` dentro del namespace, para que el terminal no
   pase a reposo.
8. **Calentamiento**: 20 s con las ganancias en `(1,0 · 0,5)`, para que el UE
   descubra la celda vecina antes de que empiece el movimiento.
9. Ejecuta el **perfil de movimiento** (§9.3), anotando cada ganancia aplicada con
   su marca de tiempo en UTC.
10. Detiene todo en orden inverso (ping → UE → broker → eNB → EPC) con SIGINT, y
    SIGKILL si no cede.
11. Corre `parse_ho.py`, añade a cada fila la velocidad y el **margen reconstruido
    desde las ganancias**, y acumula en `dataset_completo.csv`.
12. Escribe una línea en `bitacora.csv` con el estado del escenario.

Un escenario que falla no detiene el barrido: se anota y se pasa al siguiente.

### 9.2 La rejilla de parámetros

| Parámetro | Valores | |
|---|---|---|
| `a3_offset` | 2 · 4 · 6 · 8 | 1 · 2 · 3 · 4 dB |
| `hysteresis` | 0 · 4 | 0 · 2 dB |
| `time_to_trigger` | 128 · 256 · 480 · 1024 ms | |
| velocidad | lento · medio · rápido | qué significa depende del perfil |

4 × 2 × 4 × 3 = **96 escenarios por tanda**. Dos tandas, dos perfiles: **192**, el
número comprometido en el E2.

> La primera rejilla tenía 3 valores de histéresis (144 escenarios, 6,5 h). Se
> recortó a 2 para que cupiera en una noche. Fue una decisión de tiempo, no de
> capacidad.

Nombre de cada escenario: `a3-6_hys-0_ttt-480_medio`, con sufijo `_esc` u `_osc`
según el perfil.

### 9.3 Perfiles de movimiento

En todos, las ganancias se expresan como `(cell_gain0, cell_gain1)` y el margen se
calcula siempre desde la celda que sirve en ese momento:
`margen = 20·log₁₀(g_destino / g_servidora)`.

**Perfil `rampa` — tanda 1.** El usuario se aleja de la celda 1, se queda un rato
en la 2 y vuelve.

```
(1,00 · 0,50) ── rampa ──▶ (0,35 · 1,00) ── reposo ── rampa ──▶ (1,00 · 0,50) ── cola
 margen −6,02 dB              margen +9,12 dB                    margen −6,02 dB
```

| Velocidad | Duración de cada rampa |
|---|---|
| lento | 30 s |
| medio | 12 s |
| rápido | 5 s |

Paso de ganancia 0,02. Las dos celdas siguen siempre audibles (la servidora nunca
baja de 0,35) para que el terminal no pierda de vista a la vecina.

**Perfil `oscilante` — descartado.** El usuario se queda en el borde y la señal
baila en zigzag entre `(0,85 · 0,60)` [−3 dB] y `(0,50 · 1,00)` [+6 dB] durante
60 s. Se probó con semiperiodos de 2/1/0,5 s y luego 8/4/2 s. **No produjo
ping-pong**: el terminal veía la vecina como mejor a mitad del vaivén pero no
enviaba el informe hasta que la señal se estabilizaba (§10, pasos 9–11).

**Perfil `escalones` — tanda 2.** Mismos dos extremos que el oscilante, pero el
usuario **salta** de uno a otro en 1 s y **se queda quieto** en cada uno.

```
(1,00·0,50) ─▶ A ── meseta ──▶ B ── meseta ──▶ A ── meseta ──▶ B …   durante 80 s
              A = (0,85 · 0,60)        B = (0,50 · 1,00)
```

| Velocidad | Duración de cada meseta |
|---|---|
| lento | 15 s |
| medio | 10 s |
| rápido | 5 s |

Los márgenes son **asimétricos a propósito**:

| Transición | Margen | Quién traspasa |
|---|---|---|
| A → B (de la celda 1 a la 2) | **+6,02 dB** nominal, **5,46 dB medido** (§14.3) | umbral efectivo ≤ 5 dB; con 6 dB nunca |
| B → A (de la celda 2 a la 1) | **+3,03 dB** | solo umbral efectivo **< 3 dB** |

Lo que se espera: con umbral bajo el usuario va y viene en cada meseta (ping-pong);
con umbral de 4 dB o más se va a la celda 2 y se queda. Es la histéresis
suprimiendo el ping-pong, que es para lo que existe en el estándar. Y como depende
de decibelios y no de tiempos, la latencia del banco no lo contamina.

### 9.4 El margen reconstruido

El `margen_db` del parser usa la última medida de vecina disponible, que puede
tener segundos de antigüedad (§2.5). Pero el orquestador **sabe exactamente** qué
ganancias aplicó y cuándo. Para cada disparo busca las ganancias vigentes en ese
instante en `ganancias.csv` y calcula:

```
margen_ganancia_db = 20·log₁₀(g_destino / g_servidora)
```

Las dos medidas coinciden con r = 0,958 (§11.6). La diferencia entre ambas (+0,79 dB
de mediana) cuantifica el retardo de medición del terminal.

**Dos detalles que costaron un bug cada uno:**
- Las marcas de srsRAN están en **UTC sin zona**. `ganancias.csv` también se escribe
  en UTC sin zona. Al principio se escribía en hora local y el cruce fallaba (§10,
  paso 2).
- La razón se orienta según quién sirve: con la celda 2 sirviendo, el destino es la
  1 y la razón se invierte (§10, paso 5).

### 9.5 Opciones de línea de comandos

| Opción | Uso |
|---|---|
| `--perfil rampa\|oscilante\|escalones` | movimiento del usuario (por defecto `rampa`) |
| `--salida DIR` | carpeta de resultados |
| `--solo N` | corre solo el escenario N (para probar) |
| `--desde N` | retoma desde el escenario N |
| `--hasta N` | se detiene tras completar el N |
| `--listar` | imprime la rejilla y sale |

### 9.6 Qué deja en disco

```
~/barrido_esc/
├── 001_a3-2_hys-0_ttt-128_lento_esc/
│   ├── enb.log, ue.log          logs de srsRAN
│   ├── epc.out, enb.out, broker.out, ue.out, ping.out   consola de cada proceso
│   ├── ganancias.csv            cada ganancia aplicada, con marca UTC
│   └── dataset.csv              handovers de este escenario
├── 002_…/
├── bitacora.csv                 estado y duración de cada escenario
└── dataset_completo.csv         todos los handovers, en bruto
```

Estados posibles en `bitacora.csv`:

| Estado | Qué pasó |
|---|---|
| `ok` | la corrida terminó (con o sin handovers) |
| `epc_no_arranca` | srsEPC murió al inicio |
| `enb_no_arranca` | no apareció `eNodeB started`; probablemente error en `rr.conf` |
| `broker_sin_xmlrpc` | no respondió el 8080: falta el bloque o el `.py` está desactualizado |
| `sin_attach` | el UE no consiguió IP ni al segundo intento |
| `error: …` | excepción de Python |

### 9.7 Cuánto tarda

| Perfil | Por escenario | 96 escenarios |
|---|---|---|
| rampa | 85–230 s | 4 h 01 min (medido) |
| escalones | ≈ 200–230 s | ≈ 5,5 h (estimado) |

La mayor parte es arranque y attach (60–90 s) y esperas fijas; ninguna CPU acelera
las esperas.

### 9.8 Cambios del 26 al 28 de octubre

**Opciones nuevas del orquestador** (la versión vigente es la del 27/10, 23:23):

| Opción | Uso |
|---|---|
| `--ids 1-40,67,69-73` | corre solo esa lista de escenarios (rangos y sueltos) |
| `--hasta N` | se detiene tras completar el escenario N |
| `--como-tanda1` | rampa con la temporización de la tanda 1: `CICLOS = 1`, reposo y cola de 12 s |

**Medición de carga en vivo.** Al terminar cada escenario, el orquestador lee el
`ue.log` con `analizar_ue()` de `medir_carga.py` (tiene que estar en la misma
carpeta) e imprime el intervalo mediano entre evaluaciones del RRC:

```
[23:19:28]    · ok · 1 handovers · 156 s · RRC 1.91 ms
[22:25:34]    · ok · 0 handovers · 212 s · RRC 24.35 ms  ⚠ CARGADO
```

Por encima de 5 ms se marca como cargado.

**Scripts nuevos** (todos en `~/sweep/`):

| Script | Qué hace | Uso |
|---|---|---|
| `medir_carga.py` | por escenario: intervalo entre evaluaciones del RRC (mediana y p90), evaluaciones A3, racha máxima con la condición cumplida, informes enviados, RTT y **TTT efectivo = TTT × periodo**. Escribe `carga_escenarios.csv` | `python3 medir_carga.py CARPETA [CARPETA…]` |
| `medir_margen.py` | margen real medido por el UE (RSRP PCI 2 − PCI 1 en las líneas `MEAS: New measurement … cell`) en la meseta favorable de los escalones; mediana, p10, p90 y fracción sobre el umbral. Escribe `margen_escenarios.csv` | `python3 medir_margen.py CARPETA` |
| `juntar_tanda.py` | junta varias carpetas de una tanda: por cada id elige la corrida limpia (periodo ≤ 5 ms), y si hay varias, la de la carpeta más tardía en la lista. Crea enlaces a las carpetas elegidas (no copia logs), une bitácora y dataset, y escribe `corridas.csv` con **todas** las corridas y su carga | `python3 juntar_tanda.py DESTINO ORIGEN1 ORIGEN2 …` |

Ojo: los logs los escribe root, así que para borrar una carpeta de escenario hace
falta `sudo rm -rf`.

**Tiempos reales con el banco limpio:** escalones ~3,3 min por escenario (5,3 h las
96); rampa con `--como-tanda1` ~1,9 min (rampa media; la lenta dura más).

---

## 10. Historia de depuración del barrido

Todo lo de esta tabla ocurrió el 25/10 entre las 14:50 y las 21:30. Cada fila es
una prueba de un solo escenario (`--solo 1`, configuración
`a3-2_hys-0_ttt-128_lento`, la más favorable). Es la parte más útil para quien
continúe: casi todos los problemas vienen de la latencia y del ritmo de medición
del banco.

| # | Prueba | Síntoma | Evidencia | Causa | Arreglo |
|---|---|---|---|---|---|
| 1 | `barrido_prueba` | `sin_attach` | el UE encontró celda y PLMN y se quedó en `SI Acquire` de SIB2; tardó 47 s solo en inicializar | límite de attach de 60 s, demasiado corto con la VM cargada | espera de 180 s, reintento del UE, 5 s de respiro tras el broker, detectar attach también en `ue.log` |
| 2 | `barrido_prueba2` | 1 handover, `fallo`, margen vacío | `g0/g1` del disparo eran los finales; el disparo ocurrió en la rampa de vuelta | (a) logs en UTC y ganancias en hora local; (b) el UE no había descubierto la vecina durante la ida | (a) ganancias en UTC; (b) calentamiento de 20 s con la vecina a 0,5, y rampas que nunca apagan una celda |
| 3 | `barrido_prueba3` | 0 handovers | `enter_condition=1` 120 veces pero **0 informes** en el eNB; RTT medio **3 484 ms**, 43 pings en vuelo | **throttle del broker a 1,92 MHz** con el banco a 23,04 MHz: uplink estrangulado | `samp_rate = 23.04e6` en el flowgraph; ping de `-i 0.2` a `-i 1` |
| 4 | `barrido_prueba4` | 2 handovers ✅ | 6 informes; RTT 2 850 ms; duraciones 5 971 y 680 ms | — | — |
| 5 | (mismo) | margen −6,02 dB en el HO de vuelta | servía la celda 2 | razón de ganancias sin orientar | orientar por `pci_servidora` |
| 6 | `barrido_prueba5` | 0 handovers con la misma config que dio 2 | condición cumplida 121 veces, 0 informes; RTT **4 475 ms** | **falta de CPU**: 23 Msps por dos celdas, UE y GNU Radio en 6 núcleos | **25 PRB y 5,76 MHz** (÷4 de cómputo), `samp_rate = 5.76e6` |
| 7 | `p6` | 2 handovers ✅ | RTT 1 386 ms, pérdida 0,93 %, duraciones 257 y 280 ms; margen medido 1,90 vs reconstruido 2,26 dB | — | **se lanza la tanda 1** a las 15:52 |
| 8 | `p_osc` (12 núcleos) | 0 handovers, 339 s | RTT mín. 749 ms; vecina medida cada ~15 s; semiperiodo de 2 s | (a) 12 núcleos no ayudaron; (b) la oscilación iba más rápido que el UE midiendo | volver a 6 núcleos; semiperiodos 8/4/2 s |
| 9 | `p_osc2` | 2 handovers, pero sin ida y vuelta durante el baile | el UE vio la celda 1 como mejor desde 02:10:31 (216 veces) y solo envió **2** informes (`Tx measurementReport`) | el UE no avisa mientras la señal se mueve; solo al estabilizarse | probar `report_amount = 8` |
| 10 | `p_osc3` | 0 handovers | RTT 2 677 ms, 8 % de pérdida | `report_amount` no era la causa | restaurar `report_amount = 1` |
| 11 | `p_esc` | **4 handovers** ✅ ida-vuelta-ida-vuelta | márgenes 6,02 / 3,03 / 6,02 / 3,03 dB; duraciones 212, 347, 179, 252 ms; ~16 s entre handovers | dejar la señal quieta en cada extremo funciona | **se lanza la tanda 2** a las ~21:35 |

**Lecciones generales:**
- El banco es **ruidoso de corrida a corrida**. La misma configuración dio 2
  handovers en una prueba y 0 en la siguiente (pasos 4 y 6). Una prueba suelta no
  demuestra nada; las conclusiones salen de agregar muchos escenarios.
- Cuando aparece `enter_condition=1` y no hay handover, mirar primero el RTT del
  ping: casi siempre es el enlace de subida que no deja pasar el informe.
- **Cambiar una sola cosa a la vez entre tandas.** Se descartaron recortes de
  esperas y el cambio de núcleos por esta razón.

**Continuación, 26 al 28 de octubre — la carga.**

| # | Cuándo | Síntoma | Evidencia | Causa | Arreglo |
|---|---|---|---|---|---|
| 12 | 26/10, tanda 2 noche (1–40) | casi 0 HO con TTT ≥ 480; la mañana siguiente (41–63) todo con HO | `medir_carga`: periodo del RRC de 2 a 83 ms por la noche, 2,2 ms en la mañana | carga de la VM (entonces se atribuyó a Firefox o a la sesión larga) | separar los 40 de la noche en `~/barrido_esc_mixto` y repetirlos |
| 13 | 26/10 tarde (64–96) | cargados 67–84, limpios 85–96 | periodo 30–46 ms en 67–84 | — | se descartó la temperatura: CPU a 3,32 GHz y 7 % de uso total en Windows |
| 14 | 26/10 22:05 y 22:55 | carga a los ~17 min de cada sesión | coincide con el momento en que Daniel volvía a Windows a escribir en el chat | **Windows pasa la VM a los núcleos de eficiencia cuando su ventana no está al frente** | con la VM maximizada y al frente, cinco escenarios seguidos a 2,2–2,8 ms (§14.2) |
| 15 | 26/10 23:30 | prueba del modo blanco con la VM al frente | RRC 3,3–4,1 ms, sin `⚠` | el modo de energía influye poco si la ventana está al frente | se sigue en rojo para que todo sea homogéneo |
| 16 | 27/10 | margen de los escalones menor que el nominal | `medir_margen`: 5,46 dB en los 119 escenarios, en vez de 6,02 | compresión fija del banco | el umbral de 6 dB nunca dispara; el de 5 dB queda en el límite |

**Lección principal:** medir la carga en cada escenario, no suponerla. Desde el
27/10 el orquestador la imprime y `juntar_tanda.py` la usa para elegir.

---

## 11. Tanda 1 original — rampa, con la VM cargada

> ⚠️ **Leer antes de usar esta sección.** Esta tanda corrió el 25/10 en modo blanco
> y con Daniel usando Windows (series, chat): la VM estuvo casi siempre en segundo
> plano. `medir_carga.py` midió después un **periodo mediano del RRC de 43 ms**;
> solo **23 de 96** escenarios están por debajo de 5 ms. Sus conclusiones sobre el
> TTT son **efecto de la carga** (§11.9 y §13). Se conserva por dos razones: es lo
> que se presentó en el E2 y es un **experimento natural de carga** que el modelo
> final usa (§15). Lo que sigue (§11.1–§11.8) es el análisis tal como se hizo el
> 25/10.

### 11.1 Configuración exacta con la que corrió

25 de octubre, **15:52:41 → 19:53:36** (240,9 min). VM con 6 núcleos y 6 GB.

| Elemento | Valor |
|---|---|
| Radio | 25 PRB · `base_srate` 5,76 MHz · broker `samp_rate` 5,76e6 |
| `rr.conf` | plantilla de §5.1 con `report_amount = 1` |
| Perfil | rampa de ida y vuelta, **1 ciclo** |
| Ganancias | `(1,0 · 0,5)` → `(0,35 · 1,0)` → `(1,0 · 0,5)`, paso 0,02 |
| Tiempos | calentamiento 20 s · reposo en el extremo **12 s** · cola **12 s** |
| Tráfico | `ping -i 1` |
| Registro | `all=info`, `rrc=debug` en ambos |

> La versión actual de `orquestador.py` tiene, para el perfil rampa, 2 ciclos y
> reposo/cola de 10 s. **Para repetir la tanda 1 exactamente** hay que volver a
> `CICLOS = 1`, `REPOSO_ENTRE_RAMPAS = 12.0`, `MARGEN_FINAL = 12.0` y los niveles de
> registro a `info`.

### 11.2 Resultado bruto

51 handovers en 96 escenarios. **Los 51 se completaron** (todos tienen `t_exito`).

| Etiqueta del escenario | n | % |
|---|---|---|
| `handover_tardio` | 51 | 53,1 |
| `handover_ok` | 38 | 39,6 |
| `sin_condicion` | 7 | 7,3 |

Sin `ping_pong` ni `handover_fallido`: la rampa es monótona y el usuario no oscila.

### 11.3 Efecto de cada parámetro

**TTT** — el factor dominante:

| TTT | Escenarios con traspaso |
|---|---|
| 128 ms | 18/24 · 75,0 % |
| 256 ms | 10/24 · 41,7 % |
| 480 ms | 5/24 · 20,8 % |
| 1024 ms | 5/24 · 20,8 % |

Chi-cuadrado p = 0,0002. Entre los extremos, razón de momios 11,4 (Fisher
p = 0,0004).

**Umbral efectivo × TTT** (traspasos / escenarios):

| Umbral | 128 ms | 256 ms | 480 ms | 1024 ms |
|---|---|---|---|---|
| 1 dB | 3/3 | 2/3 | 1/3 | 1/3 |
| 2 dB | 3/3 | 1/3 | 1/3 | 0/3 |
| 3 dB | 6/6 | 3/6 | 0/6 | 2/6 |
| 4 dB | 5/6 | 3/6 | 2/6 | 2/6 |
| 5 dB | 1/3 | 0/3 | 0/3 | 0/3 |
| 6 dB | 0/3 | 1/3 | 1/3 | 0/3 |

**Velocidad**: 50 % (lento) → 38 % (medio) → 31 % (rápido). Va en la dirección
esperada pero **no es significativo** (p = 0,30; 32 escenarios por nivel).

**`a3_offset` por separado**: sin efecto claro (p = 0,40). Cobra sentido solo
sumado a la histéresis (§2.3).

### 11.4 Modelo explicativo: regresión logística

Variable de salida: el escenario completó al menos un traspaso. n = 96,
pseudo-R² = 0,366.

| Variable | Coeficiente | p | Razón de momios |
|---|---|---|---|
| log₂(TTT) | −1,544 | < 0,0001 | 0,214 |
| umbral efectivo (dB) | −0,579 | 0,006 | 0,560 |
| RTT del escenario (ms) | −0,0027 | 0,0007 | 0,997 |
| log₂(duración de la rampa) | +0,401 | 0,13 | 1,493 |

- Duplicar el TTT reduce las probabilidades de traspaso a una quinta parte.
- Cada decibelio de umbral efectivo las reduce un 44 %.
- Cada 100 ms de latencia del banco, un 24 %.

La fórmula completa, para calcular a mano:

```
z = 17,38 − 1,544·log₂(TTT) − 0,579·umbral + 0,401·log₂(rampa_s) − 0,0027·RTT
P(traspaso) = 1 / (1 + e^(−z))
```

| Configuración (rampa 12 s, RTT 1 666 ms) | z | P(traspaso) |
|---|---|---|
| Por defecto · TTT 480, umbral 3 dB | −1,17 | 23,6 % |
| Recomendada · TTT 128, umbral 1 dB | +2,93 | 94,9 % |
| Peor caso · TTT 1024, umbral 6 dB (rampa 5 s) | −5,11 | 0,6 % |

### 11.5 Clasificadores

Validación cruzada estratificada 5×10. Variables: log₂(TTT), umbral, log₂(rampa),
RTT.

| Modelo | Exactitud | AUC |
|---|---|---|
| Clase mayoritaria | 0,604 ± 0,024 | 0,500 |
| **Regresión logística** | **0,821 ± 0,068** | **0,860 ± 0,077** |
| Árbol de decisión (prof. 3) | 0,739 ± 0,078 | 0,779 ± 0,086 |
| Bosque aleatorio | 0,814 ± 0,060 | 0,880 ± 0,075 |

Importancia (bosque): TTT 0,392 · RTT 0,382 · umbral 0,161 · velocidad 0,065.

Reglas del árbol (log₂ 7,5 = 181 ms):

```
TTT ≤ 181 ms
├── umbral ≤ 3,5 dB  →  12 de 12 con traspaso
└── umbral > 3,5 dB  →   6 de 12
TTT > 181 ms
├── RTT ≤ 1 390 ms   →  10 de 12
└── RTT > 1 648 ms   →   2 de 35
```

### 11.6 Configuración por defecto frente a la recomendada

| | Escenarios con traspaso |
|---|---|
| **Por defecto de srsRAN** — 3 dB · Hys 0 · TTT 480 ms | **0 de 3** (condición A3 cumplida 399, 239 y 138 veces) |
| **Recomendada** — TTT 128 ms y umbral ≤ 4 dB | **17 de 18 · 94 %** |

Fisher exacto: p = 0,003. Es el titular del trabajo: el terminal detectó cientos de
veces que debía traspasar y el procedimiento nunca llegó a ejecutarse con la
configuración por defecto.

**Validación del método de medida.** Sobre los 28 handovers con ambas medidas, el
margen del terminal y el reconstruido desde las ganancias correlacionan
**r = 0,958**, con +0,79 dB de diferencia mediana. Valida a la vez el broker y la
medida del terminal.

**Cuatro handovers con margen negativo** (hasta −4,70 dB): traspasos hacia una
celda más débil. La condición se cumplió cuando la vecina era mejor, pero el
informe tardó tanto en llegar que las ganancias ya habían girado. Es el handover
tardío en su forma más clara.

### 11.7 La pregunta incómoda: ¿mejora el ML a una regla?

| Enfoque | Exactitud |
|---|---|
| Regla escrita a mano: «TTT ≤ 128 ms y umbral ≤ 4 dB» | 77,1 % |
| Regresión logística con **solo parámetros configurables** | 76,0 % |
| Regresión logística + latencia observada | 80,2 % |

**En este espacio de escenarios el ML no supera a la regla.** La relación es
monótona y de pocas dimensiones: el mapa de calor de §11.3 lleva a la misma
conclusión a simple vista. Y la configuración óptima no cambia con la velocidad,
así que no hay nada que adaptar.

Dónde el modelo sí aporta: da probabilidades en lugar de sí/no, acepta variables
continuas y puede negociar entre ellas. Ejemplo real: en `a3-2_hys-0_ttt-1024_lento`
la regla dice "no" por el TTT largo, el modelo dice 95 % porque esa corrida tuvo
RTT de 126 ms, y hubo traspaso. Con el modelo ajustado sobre los 96 escenarios,
pasa en 15 casos y lo contrario en 7 (es un recuento sobre los mismos datos de
ajuste, así que favorece al modelo; las cifras honestas son las de validación
cruzada).

**Cómo hay que contarlo en el informe:** el modelo predice bien (AUC 0,86), la
configuración por defecto falla y una alternativa la mejora de 0 % a 94 %, y
demostrar la ventaja del ML sobre una regla fija requiere un espacio de escenarios
más heterogéneo. La tanda 2 y, si da tiempo, una tanda con el emulador de canal de
srsUE (desvanecimiento) son el camino.

### 11.8 Figuras

| Archivo | Muestra |
|---|---|
| `fig1_mapa_umbral_ttt.png` | mapa de calor umbral × TTT |
| `fig2_tasa_vs_ttt.png` | tasa de traspaso por TTT con IC de Wilson al 95 % |
| `fig3_duracion_vs_latencia.png` | duración del HO frente al RTT (ρ = +0,72) |
| `fig4_validacion_margen.png` | margen medido frente a reconstruido (r = 0,958) |
| `fig5_defecto_vs_recomendada.png` | 0 % frente a 94 % |

### 11.9 Reinterpretación con la carga medida (27/10)

| | Valor |
|---|---|
| Periodo mediano del RRC | **43,2 ms** (mín. 2,2 · máx. 80,6) |
| Escenarios limpios (≤ 5 ms) | 23 de 96 |
| TTT efectivo mediano | decenas de segundos con TTT ≥ 480 |

- La regla del árbol "TTT > 181 ms y RTT > 1 648 ms → 2 de 35" es el mecanismo del
  §14.1: la carga sube el RTT y a la vez estira el TTT efectivo.
- La regla física que explica la tanda 1, incluidas las corridas cargadas: **hay
  handover si la condición A3 dura más que el TTT efectivo**. Ejemplo: escenario 2,
  periodo 63,9 ms, TTT efectivo 8,2 s, condición sostenida 22,8 s → sí hubo HO.
- "Por defecto 0/3 frente a recomendada 17/18" sigue siendo cierto *en ese banco
  cargado*, pero no es una propiedad de la configuración por defecto: con la VM al
  frente, la configuración por defecto (3 dB, TTT 480) da ida y vuelta (§13).
- Las corridas "limpias" de esta tanda también dieron resultados raros (p. ej. 0 HO
  con umbral de 1 dB); por eso se decidió **repetir la tanda 1 entera** con las
  condiciones nuevas, no solo las cargadas (§13).

---

## 12. Tanda 2 — escalones: resultado final

### 12.1 Configuración

| Elemento | Valor |
|---|---|
| VM | 6 núcleos, 6 GB |
| Radio | 25 PRB · `base_srate` 5,76 MHz · broker `samp_rate` 5,76e6 |
| `rr.conf` | plantilla de §5.1, `report_amount = 1` |
| Rejilla | a3_offset {1, 2, 3, 4 dB} × hys {0, 2 dB} × TTT {128, 256, 480, 1024} × velocidad = 96 |
| Perfil | escalones (§9.3): A = (0,85 · 0,60), B = (0,50 · 1,00), saltos de 1 s, mesetas de 15 / 10 / 5 s durante 80 s |
| Calentamiento | 20 s · cola 10 s |
| Registro | eNB `all=warning, rrc=debug`; UE `all=warning, rrc=debug, phy=info, nas=info` |
| Condiciones | modo rojo, VM al frente (las corridas válidas); periodo del RRC ≤ 5 ms en las 96 elegidas |

### 12.2 Cómo se llegó a 96 limpios

Se corrió en varias sesiones; las primeras, sin saber lo de la ventana de Windows.

| Carpeta en la VM | Escenarios | Condición | Uso |
|---|---|---|---|
| `~/barrido_esc_mixto` | 1–63 | 1–40 de noche (cargados), 41–63 de mañana (limpios) | respaldo; la noche entra en `corridas.csv` como dato de carga |
| `~/barrido_esc` | 41–96 | 67–84 cargados (tarde) | 41–66, 85–96 |
| `~/barrido_esc_rep` | 1–15 | 7, 9–15 cargados | 1–6, 8 |
| `~/barrido_esc_rep2` | 7, 9–22 | 9–12 cargados; 18–22 en modo blanco | 7, 13–17 (18–22 superados por rep3) |
| `~/barrido_esc_rep3` | 9–12, 24–36 | todo limpio | sí |
| `~/barrido_esc_rep4` | 37–40, 67–84 pendientes | todo limpio | sí |
| `~/barrido_esc_rep5` | 23, 41, 42 | todo limpio | sí |
| **`~/tanda2_final`** | **1–96** | **96 limpios** | **enlaces a las corridas elegidas + `corridas.csv` (162 corridas)** |

Comando con que se armó:

```bash
python3 juntar_tanda.py ~/tanda2_final ~/barrido_esc_mixto ~/barrido_esc ~/barrido_esc_rep \
  ~/barrido_esc_rep2 ~/barrido_esc_rep3 ~/barrido_esc_rep4 ~/barrido_esc_rep5
python3 cerrar_barrido.py ~/tanda2_final
```

### 12.3 Resultado

Handovers por escenario (cada celda lista las corridas elegidas de ese umbral y
velocidad; los dos a3/hys que dan el mismo umbral se juntan):

| Umbral efectivo | Lento | Medio | Rápido | Clase MRO |
|---|---|---|---|---|
| 1 dB | 3 · 6 · 6 · 6 | 8 · 8 · 8 · 8 | 8 · 14 · 14 · 14 | ping-pong 12/12 |
| 2 dB | 6 · 6 · 6 · 6 | 8 · 8 · 8 · 8 | 6 · 14 · 14 · 14 | ping-pong 12/12 |
| 3 dB | 1 × 8 | 1 × 8 | 1 × 8 | correcto 24/24 |
| 4 dB | 1 × 8 | 0 · 1 × 7 | 1 × 8 | correcto 23/24 |
| 5 dB | 0 · 1 · 1 · 1 | 0 · 1 · 1 · 1 | 0 · 1 · 1 · 1 | correcto 9/12 |
| 6 dB | 0 × 4 | 0 × 4 | 0 × 4 | fallido 12/12 |

- **Ping-pong = un handover por escalón.** En 80 s hay 6 / 8 / 14 saltos para
  mesetas de 15 / 10 / 5 s (`k·(meseta+1) ≤ 80`), justo lo que se midió.
- **El TTT no influye** con el banco limpio: 20/24, 19/24, 21/24 y 20/24 escenarios
  con HO para TTT 128, 256, 480 y 1024 ms.
- **La frontera del ping-pong está entre 2 y 3 dB.** El margen de retorno (meseta
  A) es 3,03 dB nominal; el comportamiento indica un margen medido de ~2,3–2,8 dB
  (en la prueba `p_esc` se midieron 2,68 y 2,78 dB).
- **La frontera del fallo está entre 5 y 6 dB:** el margen medido en la meseta B es
  5,46 dB (§14.3).
- Los 0 de umbral 5 dB caen con TTT 1024 (la condición tiene que sostenerse más con
  solo 0,46 dB de holgura). En 64 y 65 de la tarde (TTT 256, limpios) tampoco hubo
  HO y la racha con la condición cumplida fue 0: queda sin explicar del todo; la
  hipótesis es que la A3 usa el RSRP filtrado (filtro L3, `rsrp_config = 4`) y el
  filtrado queda por debajo del crudo.

Datos del cierre (`cerrar_barrido.py`): 263 handovers; margen medido en el disparo:
mediana 5,46 dB; RTT mediano del banco 132 ms (en la tanda 1 cargada eran ~1 666 ms).

### 12.4 Pendientes de procesamiento de esta tanda

- `cerrar_barrido.py` etiqueta el ping-pong solo si el retorno ocurre en < 1 s;
  en escalones los retornos tardan 5–15 s, así que las etiquetas de
  `dataset_escenarios.csv` dicen `handover_ok` donde hay ping-pong. El análisis
  final usa la clase calculada en §15 (HO > 1 en escalones = ping-pong). Falta
  corregir el script.
- En `dataset_escenarios.csv` la columna `velocidad` sale como `lento_esc`: la
  regex de ese script no separa el sufijo. El análisis la toma del nombre.
- 2 márgenes por ganancias negativos (−3,03 dB): probablemente handovers durante
  el salto de 1 s. Revisar.

---

## 13. Tanda 1 repetida en limpio: rampa completa (96/96)

### 13.1 Configuración

Igual que la tanda 1 original (§11.1) gracias a `--como-tanda1` (1 ciclo, reposo y cola de 12 s), pero con la VM al frente, modo rojo y el registro de la tanda 2.

```bash
sudo python3 orquestador.py --perfil rampa --como-tanda1 --salida ~/barrido_rampa_limpia --ids <lista>
```

| Velocidad | Fecha | ids | RRC |
|---|---|---|---|
| medio | 27/10, 23:40 → 28/10, 00:41 | 2, 5, 8, …, 95 | 1,96–2,40 ms |
| lento | 28/10, 22:23 → 23:44 | 1, 4, 7, …, 94 | 1,94–2,24 ms |
| rápido | 29/10, 18:27 → 19:20 | 3, 6, 9, …, 96 | 1,90–2,48 ms |

Resultado: **96/96 limpios** en `~/barrido_rampa_limpia`. Con la tanda 2 suman **192 escenarios limpios**. Datos subidos en `datos_g11.zip` (29/10, 19:22). RTT mediano por velocidad: lento 115 ms, medio 123 ms, rápido 131 ms. TTT efectivo máximo: 2,41 s.

### 13.2 Resultado

Handovers por escenario (rampa: ida a la celda 2 y vuelta a la 1 = 2):

| Umbral efectivo | Lento | Medio | Rápido |
|---|---|---|---|
| 1 a 5 dB | 2 en todos | 2 en todos | 2 en todos |
| 6 dB | 1 en todos | 1 en todos | 1 en todos |

- **Coincide al 100 % con la física.** La ida tiene un margen máximo de 20·log₁₀(1/0,35) × 0,907 ≈ 8,3 dB y la vuelta 5,46 dB. Con 6 dB, la ida dispara y la vuelta no: 1 HO.
- El TTT no influye: las rampas duran 5–30 s y el TTT efectivo máximo es 2,41 s.

### 13.3 La comparación más fuerte del proyecto

Las **mismas 96 configuraciones** de rampa; solo cambia la carga del host:

| | Correcto (ida y vuelta) | Incompleto (1 HO) | Fallido (0 HO) |
|---|---|---|---|
| Tanda 1, 25/10, VM en segundo plano | 13 | 25 | **58** |
| Repetida en limpio, 27–29/10, VM al frente | **84** | 12 (todos de 6 dB) | **0** |

Lo que en la tanda 1 parecía "efecto del TTT" era la carga de la VM (§14.1, §14.2).

---

## 14. Hallazgos técnicos del banco

### 14.1 Hallazgo: cómo cuenta srsUE el time-to-trigger

**Síntoma.** En la tanda 2, con TTT de 480 y 1024 ms no hubo ningún handover en los
primeros 18 escenarios, aunque en los escalones la señal favorable se mantiene
quieta 5–15 s.

**Diagnóstico** (escenarios 001 y 007 de la tanda 2, mismos parámetros salvo el
TTT):

| | 001 · TTT 128 | 007 · TTT 480 |
|---|---|---|
| Condición A3 cumplida | 564 veces | 693 veces |
| Informes enviados por el UE | 3 | **0** |
| Informes recibidos por el eNB | 3 | 0 |
| Racha positiva ininterrumpida más larga | 10,7 s | **22,8 s** |
| Intervalo mediano entre evaluaciones | ~2 ms | **~52 ms** |

No es latencia (en el 001 no se pierde ningún informe) ni falta de continuidad (la
condición se mantuvo 22,8 s seguidos). El UE simplemente no disparó.

**Causa, en el código** (srsRAN 4G, commit `bef8680`, el compilado en la VM):

`srsue/src/stack/rrc/rrc_meas.cc`, líneas 1611–1628:
```cpp
void cell_trigger_state::event_condition(const bool enter, const bool exit) {
  if (enter) { nof_tti_enter++; nof_tti_exit = 0; }   // +1 por evaluación
  ...
}
bool cell_trigger_state::is_enter_equal(const uint32_t nof_tti) {
  return nof_tti < nof_tti_enter;                     // nof_tti = TTT en ms
}
```
Se llama con `time_to_trigger.to_number()` (línea 536). El TTT se compara contra un
**número de evaluaciones**, suponiendo una por milisegundo.

`srsue/src/stack/ue_stack_lte.cc`, líneas 526–532:
```cpp
for (uint32_t i = 0; i < tti_jump; ++i) {
  mac.run_tti(next_tti);     // la MAC se pone al día milisegundo a milisegundo
}
rrc.run_tti();               // el RRC, y con él el contador del TTT, una sola vez
```
Cuando la pila del UE va con retraso (`tti_jump > 1`), procesa varios milisegundos
de golpe y el RRC evalúa una sola vez por todo el grupo. El contador avanza más
despacio que el reloj.

**Consecuencia:**

```
TTT efectivo  ≈  TTT configurado  ×  intervalo entre evaluaciones
007:  480 × 52 ms ≈ 25 s    >  22,8 s de racha  →  no dispara
001:  128 ×  2 ms ≈ 0,26 s  <  10,7 s de racha  →  dispara
```

**Qué implica para los resultados:**

1. El efecto del TTT medido en la tanda 1 es real en el banco, pero su magnitud está
   **inflada** por esta implementación. En un UE que evalúe cada milisegundo, un TTT
   de 480 ms no bloquearía traspasos con 15 s de señal favorable.
2. **El TTT y la latencia no son dos efectos independientes.** La misma carga de CPU
   que sube el RTT del ping hace que el UE agrupe más milisegundos por evaluación y
   estira el TTT efectivo. La regla del árbol (TTT > 181 ms y RTT > 1 648 ms → 2 de
   35 con traspaso) es este mecanismo.
3. Los pocos traspasos con TTT ≥ 480 ms de la tanda 1 coinciden con varias corridas
   de banco descargado (RTT ≈ 125–150 ms).

No se trata de un error del montaje: con una radio real y CPU suficiente la pila
del UE va al día (`tti_jump = 1`) y la aproximación funciona. Es una simplificación
de srsUE que deja de cumplir el estándar (TS 36.331 define el TTT como un tiempo)
cuando el terminal no procesa en tiempo real, que es lo habitual bajo ZeroMQ en una
máquina virtual.

**Estado (27/10):** hecho. `medir_carga.py` calcula el periodo del RRC y el TTT
efectivo de cada escenario, y el modelo final los usa (§15). El aviso
`Detected slow task processing` no aparece en los logs con el nivel `warning`, así
que no sirve como indicador; el periodo del RRC sí.

### 14.2 Hallazgo: Windows frena la VM cuando su ventana no está al frente

**Síntoma.** En las sesiones del 26/10 la carga aparecía y desaparecía: escenarios
seguidos con 2 ms y luego decenas con 30–80 ms, sin cambiar nada en la VM.

**Lo que se descartó:**

| Hipótesis | Prueba | Resultado |
|---|---|---|
| Temperatura de la laptop | Administrador de tareas durante un escenario cargado | CPU a **3,32 GHz** (base 2,20) y **7 % de uso total**: no hay estrangulamiento térmico |
| Falta de CPU | mismo dato | 7 % de 32 hilos ≈ 2 hilos ocupados; si la VM usara sus 6 núcleos se vería ~19 % |
| Firefox abierto en la VM | sesiones con Firefox cerrado | siguió apareciendo |
| Modo de energía | blanco frente a rojo, con la VM al frente | blanco 3,3–4,1 ms; rojo 2,2–2,8 ms; los dos válidos |

**Causa.** El i9-14900HX tiene núcleos de rendimiento (P) y de eficiencia (E).
Windows 11 trata como proceso de segundo plano a VirtualBox cuando su ventana no
está al frente y lo manda a los núcleos E (y a la cola de ahorro de energía). La
VM recibe menos CPU de la que necesita aunque el equipo esté casi ocioso.

**Prueba.** 26/10, 23:18: se maximizó la VM sin tocar nada más. Antes: 9–21 ms por
escenario. Después: **2,79 · 2,32 · 2,22 · 2,17 · 2,24 ms**, y así en todas las
sesiones posteriores con la VM al frente (27/10: 51 escenarios seguidos a
1,87–2,40 ms).

**El patrón encaja con todo lo anterior:** la mañana del 26/10 Daniel estaba
acostado con la VM al frente (limpio); la tarde y la noche estaba en Windows con el
chat (cargado); la tanda 1 corrió con series y el chat abiertos (cargada).

**Solución permanente posible** (no aplicada nunca): desactivar el *power
throttling* para el ejecutable de la VM, en una consola de Windows como
administrador:

```
powercfg /powerthrottling disable /path "C:\Program Files\Oracle\VirtualBox\VirtualBoxVM.exe"
```

Si se aplica, hay que verificarlo con un escenario de prueba en segundo plano antes
de confiar en él. Por ahora, la regla es la VM al frente.

### 14.3 Hallazgo: el margen real del banco es 5,46 dB, no 6,02

`medir_margen.py` mide RSRP(PCI 2) − RSRP(PCI 1) en el `ue.log` durante la meseta
favorable de los escalones (B = 0,50 / 1,00, nominal +6,02 dB):

| | Valor |
|---|---|
| Mediana en 119 escenarios (las tres sesiones) | **5,46 dB** |
| Máximo en cualquier corrida | 5,51 dB |
| Por sesión | igual de noche, de mañana y de tarde |

- Es una **compresión fija** del banco (5,46 / 6,02 = 0,907), no un efecto de la
  carga ni del momento: no cambia entre sesiones.
- Consecuencias: umbral de 6 dB → nunca dispara (fallido limpio, fracción de
  muestras sobre el umbral = 0); 5 dB → solo 0,46 dB de holgura, resultado según la
  corrida.
- El margen nunca supera 5,5 dB en ninguna corrida: el ruido solo lo baja. El
  simulador modela esto con una compresión extra por corrida que solo reduce.

---

## 15. Modelo de ML para MRO (versión final, seis modelos)

Versiones: v1 (25/10, solo tanda 1, §11.4–§11.7), v2 (28/10, 290 corridas), v3 (29/10, 354 corridas, logística/árbol/bosque), **v4 final (01/11): seis modelos, ROC, confusion matrix, permutation importance y scripts limpios** (`armar_dataset.py`, `entrenar_modelos.py`, `ver_dataset.py`), que reproducen exactamente los números del deck y del informe.

### 15.1 Stack

| Capa | Herramientas |
|---|---|
| Radio y red | srsRAN 4G 23.11, ZeroMQ, GNU Radio 3.10, Open5GS 2.8, UHD 4.1 |
| Automatización | Python 3, `orquestador.py`, `parse_ho.py`, `medir_carga.py`, XML-RPC, bash |
| Datos y ML | pandas, NumPy, **scikit-learn 1.9**, matplotlib |
| Entorno | Ubuntu 22.04, VirtualBox 7.2, MongoDB 8, Windows 11 |

El ML se corre fuera de la VM, con los CSV que deja el orquestador, empaquetados en `~/datos_g11.zip` con carpetas `tanda1/`, `tanda2/`, `rampa_limpia/`. Entorno usado: Python 3.13, pandas 3.0.5, NumPy 2.5.3, scikit-learn 1.9.1, matplotlib 3.11.2.

### 15.2 Del log a la fila

Seguimos una corrida real (rampa limpia, `a3-2_hys-0_ttt-128_lento`):

1. **Logs:** el orquestador cuenta `HO successful` en el log del UE (2) y `medir_carga.py` mide el RRC (30 978 llamadas, periodo 2,11 ms).
2. **CSV del orquestador** (`carga_escenarios.csv`): escenario, estado ok, 2 handovers, `periodo_rrc_ms` 2,11, `rtt_medio_ms` 113,2.
3. **Fila del dataset** (`armar_dataset.py`): a3 1,0 dB, hys 0, TTT 128, lento, `umbral_db` 1,0, `ttt_ef_s` 0,27 (= 128 × 2,11 / 1000), `limpia` 1, `hubo_ho` 1.

### 15.3 Dataset: 354 corridas (una fila por corrida, no por escenario)

| Fuente | Perfil | Corridas | Limpias |
|---|---|---|---|
| Tanda 1 original (VM cargada) | rampa | 96 | 23 |
| Tanda 2, todas las corridas (`corridas.csv`) | escalones | 162 | 115 |
| Rampa repetida en limpio | rampa | 96 | 96 |
| **Total** | | **354** | **234** |

Una fila por corrida (no por escenario) para que las repeticiones de la tanda 2 con cargas distintas le enseñen al modelo el efecto de la carga.

Ejemplo real del dataset: dos corridas con TTT 480 ms. Con RRC a 2,17 ms → TTT efectivo 1,04 s → hubo handover. Con RRC a 46,16 ms → 22,16 s → no hubo. Misma configuración, distinto resultado.

### 15.4 Código: `armar_dataset.py`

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

### 15.5 Código: `entrenar_modelos.py`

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

`ver_dataset.py` imprime `df.sample(8, random_state=3)` con las columnas fuente, escenario, umbral, TTT, periodo, TTT efectivo, handovers y `hubo_ho`.

Para correrlo (VM o cualquier PC con Python 3):

```bash
pip3 install pandas scikit-learn matplotlib
unzip datos_g11.zip     # tiene que quedar ./datos_g11/
python3 armar_dataset.py && python3 entrenar_modelos.py
```

### 15.6 Banco limpio: el ML aprende la física

192 escenarios limpios, clases correcto / ping-pong / fallido / incompleto:

| Enfoque | Acierto |
|---|---|
| Regla física (escalones: < 2,5 dB ping-pong, < 5,46 dB correcto; rampa: < 5,46 dB correcto, si no incompleto) | 97,9 % |
| Decision Tree (profundidad 4) con umbral y perfil | 97,9 % ± 1,7 |
| Decision Tree con la configuración completa | 97,7 % ± 2,2 |

El árbol encuentra solo los cortes de 2,5 y 5,5 dB; importancia del TTT 0,003 y de la velocidad 0. Los 4 errores son escenarios de 5 dB que no traspasaron. **El ML no supera a la regla porque no hay nada más que aprender: el sistema es determinista en el umbral.** Eso es un resultado.

### 15.7 Con carga: el ML descubre el mecanismo

Pregunta: ¿hubo handover? Solo corridas donde el margen alcanza (umbral < 5,46 dB): **318 corridas, 68,6 % con handover → baseline 68,6 %**. Validación `RepeatedStratifiedKFold` 5 × 10 (50 evaluaciones fuera de muestra por modelo); los modelos sensibles a la escala llevan `StandardScaler` dentro del `Pipeline` (sin fuga de datos).

| Model | Solo configuración: accuracy | AUC | Config + carga RRC: accuracy | AUC | TTT efectivo + umbral: accuracy |
|---|---|---|---|---|---|
| Logistic Regression | 67,2 % | 0,661 | 86,6 % | 0,881 | 87,8 % |
| k-NN (k = 7) | 64,1 % | 0,573 | 87,6 % | 0,874 | 88,7 % |
| SVM (RBF) | 69,4 % | 0,606 | 88,1 % | 0,909 | 88,5 % |
| Decision Tree (prof. 3) | 66,4 % | 0,614 | 85,8 % | 0,931 | 88,6 % |
| **Random Forest** | 62,7 % | 0,586 | **89,0 %** | **0,968** | 89,7 % |
| Gradient Boosting | 62,8 % | 0,607 | 88,4 % | 0,952 | 87,3 % |

- **Sin la carga, ningún modelo supera al baseline** del 68,6 %.
- **ROC del Random Forest:** AUC 0,60 (solo configuración) → 0,97 (+ carga) → 0,95 (solo TTT efectivo + umbral).
- **Confusion matrix del Random Forest** (fuera de muestra, 5 bloques): corridas sin handover detectadas **15 → 78 de 100**; falsas alarmas sobre las 218 con handover **31 → 9**. Matrices: solo config [[15, 85], [31, 187]]; con carga [[78, 22], [9, 209]].
- **Permutation importance** (Random Forest con carga): periodo del RRC 0,344 · TTT 0,123 · umbral 0,043 · velocidad 0,036 · perfil 0,013. La carga pesa casi el triple que el TTT.
- **La regla descubierta:** Decision Tree de profundidad 2 sobre umbral y log₂(TTT efectivo) corta en 2,75 → **TTT efectivo ≈ 6,7 s**. Por debajo, 211 de 238 corridas con handover (89 %); por encima, 73 de 80 sin handover (91 %). Accuracy 87,9 %. Es la duración típica de la condición favorable en los perfiles, y es lo que se dedujo leyendo el código de srsUE (§14.1).

### 15.8 Impacto y política MRO

Probabilidad de handover predicha por el Random Forest (escalones, umbral 3 dB, velocidad media):

| RRC (ms) | 2,2 | 10 | 25 | 50 | 80 |
|---|---|---|---|---|---|
| Política ML, TTT 128 | 100 % | 75 % | **76 %** | **54 %** | 46 % |
| Por defecto srsRAN, TTT 480 | 99 % | 45 % | **25 %** | **7 %** | 6 % |
| Conservadora, TTT 1024 | 99 % | 38 % | 21 % | 5 % | 5 % |

Con el RRC a 25 ms la política ML triplica a la configuración por defecto; a 50 ms, casi ×8. Son predicciones; lo medido las respalda: con la VM cargada, la configuración por defecto traspasó en 0 de 3 escenarios de la tanda 1, aunque la condición A3 se cumplió entre 138 y 399 veces.

**Política MRO resultante:** umbral efectivo de **3 dB** (evita el ping-pong de ≤ 2 dB y el fallo de ≥ 5 dB); sin carga, cualquier TTT; **con el terminal cargado, el TTT mínimo (128 ms)**.

### 15.9 Figuras y scripts de las figuras

| Script | Produce |
|---|---|
| `ml_figs.py` | `ml.json` (todos los números), `cm_clean.png`, `cm_cfg.png`, `cm_load.png`, `scatter_tef.png`, `heatmap.png`. Ojo: volver a correrlo sobrescribe `cm_clean.png` con una versión de etiquetas superpuestas; hay que redibujarla a 5,6 × 4,8 in con ticks de 12 pt. |
| `explain_figs.py` | figuras de contexto: `exp_a3` (evento A3), `exp_averias` (ping-pong y tardío), `exp_tttef` (TTT efectivo), `exp_cv` (cross-validation), `exp_metricas` (confusion matrix y ROC), `exp_modelos` (fronteras de los 6 modelos) |
| `render_caps.py` | capturas de código (pygments, estilo one-dark) y de terminal estilo Ubuntu para el deck |
| `lab_figs.py`, `lab_caps.py` | gráfica de linealidad del USRP y capturas de la laptop de Alex (§18, §19) |

### 15.10 Cómo contarlo en la sustentación

El ML no le gana a la física cuando el sistema es ideal, y eso es un resultado: reproduce de forma interpretable la frontera de umbral. Aporta cuando entra una variable que la configuración no ve, la carga del terminal: pasa de no superar el baseline (68,6 %) a 89 % con AUC 0,97, descubre el umbral de TTT efectivo y convierte la recomendación en una política que depende del estado del UE. Esa es la diferencia entre una regla fija y una optimización basada en datos.

---

## 16. Simulador interactivo

Página HTML publicada como artifact privado de Daniel: **"Simulador de handover
A3"** ([enlace privado]; para que otros la vean
hay que compartirla desde su menú). Archivo fuente: `sim/simulador_a3.html`.

- Escena con dos eNodeB y el UE; gráfica de RSRP filtrado de las dos celdas con el
  umbral `M_servidora + Off + Hys`, marcas de handover, franja de celda servidora y
  contador del TTT.
- Controles: perfil (escalones / rampa), velocidad, a3-offset, histéresis, TTT,
  **periodo del RRC** y **modo de conteo del TTT** (srsUE en evaluaciones / estándar
  en ms). Botones de configuraciones: Recomendada MRO, Ping-pong, Umbral alto, VM
  cargada, Defecto srsRAN; "Otra corrida" cambia la semilla del ruido.
- KPIs: handovers, ping-pong, retardo del primer HO, TTT efectivo y veredicto MRO.
- Calibración: perfiles idénticos a los del orquestador; ganancias escaladas con
  factor 0,857 y +0,3 dB en la celda 2 para reproducir 5,46 dB en la meseta
  favorable y ~2,3 dB de retorno; compresión extra por corrida de hasta ~10 % solo
  hacia abajo; desvanecimiento lento σ 0,18 dB (τ 250 ms); filtro L3. Contador de
  TTT copiado de `rrc_meas.cc` (se reinicia en cuanto falla la condición de
  entrada).
- Verificado: reproduce 6 / 8 / 14 HO con 1 dB, 1 HO con 3 dB, 0 con 6 dB, 0 con
  "VM cargada" (TTT 480, 52 ms) y 1 al pasar a conteo estándar, y el
  comportamiento aleatorio con 5 dB y TTT 1024.
- Pendiente: actualizar la tabla "Lo que midió el banco" con los números finales.

---

## 17. Open5GS y handover S1 entre dos eNodeB

### 17.1 Por qué hacía falta

srsRAN 4G no implementa X2. Sin X2, el traspaso entre dos eNodeB distintos pasa por el MME: **handover por S1** (TS 36.300 §10.1.2.2: HO Required → Handover Request → Handover Request Ack → HO Command → eNB Status Transfer → MME Status Transfer → Handover Notify). srsEPC no lo soporta, así que se reemplazó por **Open5GS**. Era el compromiso de la diapositiva 7 del E2.

### 17.2 Sesión 1 (29/10): Open5GS como núcleo

1. **Snapshot** de VirtualBox **"banco 192 completo"** (29/10, 22:50): punto de retorno si Open5GS rompía el banco.
2. La VM tiene AVX y AVX2 (`grep -o avx /proc/cpuinfo | head -1`) → MongoDB 8 funciona. Sin AVX, MongoDB 8 no arranca.
3. **MongoDB 8** (repositorio de mongodb.org para jammy) y **Open5GS 2.8.0** (PPA `open5gs/latest`):
   ```bash
   sudo apt install -y gnupg curl
   curl -fsSL https://www.mongodb.org/static/pgp/server-8.0.asc | sudo gpg -o /usr/share/keyrings/mongodb-server-8.0.gpg --dearmor
   echo "deb [ arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server-8.0.gpg ] https://repo.mongodb.org/apt/ubuntu jammy/mongodb-org/8.0 multiverse" | sudo tee /etc/apt/sources.list.d/mongodb-org-8.0.list
   sudo apt update && sudo apt install -y mongodb-org && sudo systemctl enable --now mongod
   sudo add-apt-repository -y ppa:open5gs/latest && sudo apt update && sudo apt install -y open5gs
   ```
   Los servicios (`open5gs-mmed`, `sgwcd`, `sgwud`, `smfd`, `upfd`, `hssd`, `pcrfd`…) arrancan solos con el sistema.
4. `/etc/open5gs/mme.yaml`: el original queda en `mme.yaml.orig`. Cambios (verificados con `diff` el 06/11): **mcc 999 → 001, mnc 70 → 01, tac 1 → 7** (en las secciones de GUMMEI y TAI). S1AP escucha en **127.0.0.2**. Después: `sudo systemctl restart open5gs-mmed`.
5. **Abonado** (IMSI 001010123456780, K 00112233445566778899aabbccddeeff, OPc 63BFA50EE6523365FF14C1F45F88737D, APN `internet`). En la VM de Daniel se insertó directo con `mongosh` (`insertOne`) porque el script `open5gs-dbctl` no se pudo descargar. La forma estándar:
   ```bash
   wget https://raw.githubusercontent.com/open5gs/open5gs/main/misc/db/open5gs-dbctl
   chmod +x open5gs-dbctl
   ./open5gs-dbctl add 001010123456780 00112233445566778899aabbccddeeff 63BFA50EE6523365FF14C1F45F88737D
   ```
   Los valores salen de `grep -E "^\s*(imsi|k|opc)\s*=" ~/.config/srsran/ue.conf`.
6. Banco de siempre **sin srsepc** y con `--enb.mme_addr=127.0.0.2`: MME `eNB-S1 accepted[127.0.1.1]`; UE `Network attach successful. IP: 10.45.0.2` (pool de Open5GS 10.45.0.0/16; la UPF es **10.45.0.1**); ping a 10.45.0.1 con RTT 134–362 ms; **handover intra-eNB con Open5GS** OK.

> Con `sudo`, srsenb y srsue leen la configuración de `/root/.config/srsran/` (enb.conf, ue.conf), no la del usuario. Por eso la dirección del MME y el `rr.conf` se pasan por línea de comandos.

> Para volver al modo intra con srsEPC hay que parar Open5GS: `sudo systemctl stop 'open5gs-*' mongod` (los dos núcleos usan el puerto S1-MME 36412). El orquestador avisa si Open5GS está corriendo en modo intra.

### 17.3 Sesiones 2 y 3 (31/10): dos eNodeB y el primer handover S1

**Configuración de cada eNB** (una celda cada uno), en `~/.config/srsran/rr_enb1.conf` y `rr_enb2.conf`, generados a partir del `rr.conf` reemplazando el bloque `cell_list` (contando paréntesis):

| | eNB 1 | eNB 2 |
|---|---|---|
| `enb_id` | 0x19B | 0x19C |
| Dirección S1/GTP | 127.0.1.1 | 127.0.1.2 |
| PCI · root_seq_idx | 1 · 204 | 2 · 268 |
| Vecina declarada (ECI · PCI) | **0x19C01** · 2 | **0x19B01** · 1 |
| ZMQ tx / rx | 2101 / 2100 | 2201 / 2200 |
| A3 inicial | a3_offset 6 (3 dB), hys 0, TTT 128 | igual |

```bash
sudo srsenb --enb_files.rr_config=/home/daniel/.config/srsran/rr_enb1.conf --enb.enb_id=0x19B --enb.n_prb=25 \
  --enb.mme_addr=127.0.0.2 --enb.gtp_bind_addr=127.0.1.1 --enb.s1c_bind_addr=127.0.1.1 --log.filename=/tmp/enb1.log \
  --rf.device_name=zmq --rf.device_args="id=enb1,tx_port=tcp://*:2101,rx_port=tcp://localhost:2100,base_srate=5.76e6"
sudo srsenb --enb_files.rr_config=/home/daniel/.config/srsran/rr_enb2.conf --enb.enb_id=0x19C --enb.n_prb=25 \
  --enb.mme_addr=127.0.0.2 --enb.gtp_bind_addr=127.0.1.2 --enb.s1c_bind_addr=127.0.1.2 --log.filename=/tmp/enb2.log \
  --rf.device_name=zmq --rf.device_args="id=enb2,tx_port=tcp://*:2201,rx_port=tcp://localhost:2200,base_srate=5.76e6"
```

**El broker `intra_enb.py` sirvió sin cambios**: los puertos de los dos eNB de una celda coinciden con los de las dos celdas del modo intra (2101/2201 → 2000, 2001 → 2100/2200). No hizo falta otro flowgraph.

**Truco:** antes de lanzar `sudo … &` en segundo plano en una pestaña nueva, correr `sudo -v`; si no, el job queda en *Stopped* y se traga las líneas que siguen.

**Resultado (31/10, 10:30 → 10:40):**
- MME: `eNB-S1 accepted[127.0.1.1]` (10:33:21) y `eNB-S1 accepted[127.0.1.2]` (10:34:02).
- UE (attach por eNB 1, IP 10.45.0.2): **3 handovers S1**: PCell 2 (NCC 2, c-RNTI 0x46) → PCell 1 (NCC 3, c-RNTI 0x47) → PCell 2 (NCC 4, c-RNTI 0x48).
- MME: **3 `HandoverRequest`** (10:38:18.949, 10:39:01.754, 10:39:19.340). Evidencia guardada en `~/evidencia_s1_mme.txt` y foto de la consola del UE.

**Por qué está demostrado que es S1 y no intra-eNB:**

| | Intra-eNB (29/10) | S1 (31/10) |
|---|---|---|
| NCC | se mantiene en 0 | 2 → 3 → 4: el MME deriva una clave nueva (NH encadenado) para cada eNB destino |
| c-RNTI | se mantiene (0x46) | 0x46 → 0x47 → 0x48: cada eNB asigna el suyo |
| MME | no participa | `HandoverRequest` S1AP hacia el eNB destino |

Nota: el `enb.conf` de /root registra solo warnings; para ver los mensajes S1AP del lado del eNB hay que pasar `--log.all_level=info --log.rrc_level=debug --log.s1ap_level=info`. Open5GS registra `HandoverRequest` a nivel INFO en `/var/log/open5gs/mme.log`.

### 17.4 Sesión 4: el orquestador con `--modo s1`

Sin `--modo` (o con `--modo intra`) hace exactamente lo de antes. Con `--modo s1`:

- **No lanza srsEPC.** Comprueba con `systemctl is-active --quiet open5gs-mmed` que Open5GS esté activo; si no, el escenario sale `open5gs_inactivo` (y `main()` aborta con un mensaje si al empezar ya no lo está).
- `escribir_rr_s1()` genera `rr_enb1.conf` y `rr_enb2.conf` desde `rr_template.conf`, con la celda propia, la vecina del otro eNB y los a3/hys/TTT del escenario.
- Lanza los dos srsENB (tabla `ENBS_S1`: enb1 0x19B en 127.0.1.1, enb2 0x19C en 127.0.1.2), con `--log.all_level=warning --log.rrc_level=debug --log.s1ap_level=info`, logs `enb1.log` y `enb2.log` en la carpeta del escenario. Espera `eNodeB started` en cada uno y falla con `enbN_sin_s1` si aparece `Failed to initiate S1`. Luego 2 s para el S1 Setup.
- Broker y UE como siempre; el ping va a **10.45.0.1** (`IP_UPF`) en lugar de 172.16.0.1.
- El nombre del escenario lleva el sufijo `_s1` (p. ej. `a3-2_hys-0_ttt-128_medio_esc_s1`).

### 17.5 Extracción S1: `extraer_s1()` (sin `parse_ho.py`)

`parse_ho.py` no sirve para S1: su `RE_INICIO` espera `to 0x…` y empareja dentro de un solo log, pero en S1 el inicio y la confirmación están en **logs distintos** y con **RNTI distintos**. Líneas exactas de srsENB (comprobadas en `rrc_mobility.cc`, `fsm.h` y `rrc_mobility.h`, commit `bef8680d5`):

```python
RE_S1_DISPARO = re.compile(_TS + r".*transition detected - idle_st -> s1_source_ho_st")
RE_S1_INICIO  = re.compile(_TS + r".*Starting S1 Handover of rnti=(0x[0-9a-fA-F]+) to cellid=(0x[0-9a-fA-F]+)")
RE_S1_EXITO   = re.compile(_TS + r".*User rnti=(0x[0-9a-fA-F]+) successfully handovered to cell_id=(0x[0-9a-fA-F]+)")
```

- En el eNB origen: `idle_st -> s1_source_ho_st (cause: ho_meas_report_ev)` y `Starting S1 Handover of rnti=0x46 to cellid=0x19c01.`
- En el eNB **destino**: `User rnti=0x47 successfully handovered to cell_id=0x1` (otro RNTI; `cell_id` es 0x1 en los dos eNB).
- Empareja cada inicio con el **primer éxito en el otro eNB dentro de 15 s** (`S1_MAX_HO_S`), usando cada éxito una sola vez. Ping-pong si vuelve a la celda anterior en < 1 s.
- El margen por ganancias se orienta por el eNB origen (PCI 1 ↔ `cell_gain0`).
- **Control independiente:** `ho_en_ue()` cuenta `HO successful` en `ue.out`. Si no coincide con los S1 completos, la línea del escenario muestra `⚠ NO CUADRA`.
- `dataset.csv` del escenario: `clase=S1`, `rnti_origen`, `rnti_destino`, `pci_servidora`, `pci_destino`, `duracion_ho_ms`, `resultado` (exito, ping_pong, fallo), `margen_ganancia_db`; la bitácora añade `ho_ue`.
- Se probó primero con logs sintéticos con las líneas exactas (2 éxitos y 1 fallo).

### 17.6 Mini-barrido S1 (01/11, 08:08 → 08:55)

16 escenarios: escalones, velocidad media, los 8 pares a3/hys × TTT {128, 480}. Son los mismos ids que en la tanda 2 (2, 8, 14, …, 92), para comparar directo. Carpeta `~/barrido_s1`.

```bash
sudo python3 orquestador.py --modo s1 --perfil escalones --salida ~/barrido_s1 \
  --ids 2,8,14,20,26,32,38,44,50,56,62,68,74,80,86,92
```

- 16/16 `ok`, RRC **2,6–3,5 ms** (algo más que en intra, ~2,2 ms, por los dos procesos eNB).
- **42 handovers, 42 exitosos, 0 fallos**; en los 16 coinciden los S1 cruzados con los `HO successful` del UE.

| Umbral efectivo | ids | S1 | Intra (tanda 2) |
|---|---|---|---|
| 1 dB | 2, 8 | 8 · 8 | 8 · 8 |
| 2 dB | 26, 32 | 8 · 8 | 8 · 8 |
| 3 dB | 14, 20, 50, 56 | 1 · 1 · 1 · 1 | 1 · 1 · 1 · 1 |
| 4 dB | 38, 44, 74, 80 | 1 · 1 · 1 · 1 | 1 · 1 · 0 · 1 |
| 5 dB | 62, 68 | 1 · 1 | 1 · 1 |
| 6 dB | 86, 92 | 0 · 0 | 0 · 0 |

**Coinciden 15/16.** La única diferencia es el id 74: en intra dio 0 (anomalía conocida de la tanda 2); en S1 dio 1, que es lo que dice la física. **El tipo de handover no cambia las fronteras MRO**, y el TTT tampoco influye en S1 con el banco limpio.

### 17.7 Duración del handover: S1 frente a intra

Inicio en el eNB origen → confirmación en el destino:

| | n | Mediana | p25–p75 | Mín–máx |
|---|---|---|---|---|
| **S1** | 42 | **360 ms** | 316–410 | 188–552 |
| **Intra**, mismos escenarios | 41 | **218 ms** | 179–242 | 85–450 |
| Intra, tanda 2 completa | 263 | 228 ms | 187–268 | 85–3398 |

- S1 es **~140 ms más lento (+65 %)**; Mann-Whitney unilateral p = 3,2·10⁻¹¹. Es simétrico: S1 363 ms desde PCI 1 y 356 desde PCI 2; intra 228 y 217.
- Interpretación: el S1 añade la señalización por el MME; el intra se resuelve dentro del eNB.
- Matiz a declarar: el RRC estuvo algo más cargado en S1 (~3 frente a ~2,2 ms); explica una parte, no 140 ms. Las duraciones son del banco emulado, no de una red comercial.

---

## 18. Validación con radio real: USRP en el laboratorio

### 18.1 Equipos

- Prestados por el laboratorio FIEE: **Ettus USRP B200** (1×1, 70 MHz – 6 GHz, USB 3.0) y en una visita anterior también un **NI USRP-2901** (≈ B210, 2×2). El 09/11 solo hubo el B200.
- Analizador de espectro portátil **Rohde & Schwarz FSH4** (9 kHz – 3,6 GHz), antena omnidireccional de panel.
- Atenuadores **HAMEG HZ24** de 3, 6, 10 y 20 dB (50 Ω, 1 W, conector **BNC**), adaptadores SMA–N y N–BNC, cables.
- Límites: TX del B200 hasta +20 dBm; **RX máximo −15 dBm**.

### 18.2 Etapa 0: preparación del software (01/11, en la VM de Daniel)

```bash
sudo apt install -y libuhd-dev uhd-host
sudo uhd_images_downloader                    # imágenes FPGA, incluye b200 y b210
cd ~/srsRAN_4G/build && cmake ../ && make -j6 && sudo make install && sudo ldconfig
```

- UHD **4.1.0.5**. srsRAN recompilado con los dos plugins: `Active RF plugins: libsrsran_rf_uhd.so libsrsran_rf_zmq.so`. Se verificó que el banco ZeroMQ sigue igual (S1, escenario 2: 8 HO, RRC 3,14 ms).
- VirtualBox 7.2.20 + **Extension Pack 7.2.20** + controlador **USB 3.0 (xHCI)** en la VM (`lsusb -t` → `xhci_hcd … 5000M`).
- Snapshots: "banco 192 completo" → "S1 completo" → "listo USRP".
- La sesión final se hizo en la **laptop de Alex con Ubuntu nativo** (§19.3), donde el USB va directo sin VirtualBox.

### 18.3 Etapa 1: detección y rendimiento USB

- `uhd_find_devices`: B200, **serial 3125CB9**, nombre **UNMSM2**.
- `uhd_usrp_probe --args="type=b200"`: revision 5, **FW 8.0, FPGA 16.0**, Operating over USB 3, register loopback test passed, `ref_locked`; RX FE-RX1 con antenas TX/RX y RX2, 50–6000 MHz, ganancia 0–76 dB (paso 1 dB), ancho de banda 0,2–56 MHz.
- Si sale `No devices found`, otro proceso (srsenb, uhd_fft) tiene abierto el USRP: el B200 admite un solo proceso. Ctrl+C o `sudo pkill -9 srsenb`, y reintentar.
- `benchmark_rate`, 30 s, solo recepción:

| Tasa | Muestras recibidas | Tasa efectiva | Dropped / overruns / underruns / late / timeouts |
|---|---|---|---|
| 7,68 MS/s (canal LTE de 5 MHz) | 230 791 560 | 7,69 MS/s | 0 |
| 20 MS/s (la usada en `uhd_fft`) | 601 015 929 | 20,03 MS/s | 0 |

### 18.4 Etapa 2: espectro en recepción (USRP frente al FSH4)

- FSH4 con la antena omni; B200 con una antena de 2,4 GHz **solo en RX2**. Los dos en **2,41 GHz, span 20 MHz, Max Hold**, con un celular haciendo hotspot cerca.
- `uhd_fft -f 2.41e9 -s 20e6 -g 40` (marcar **Max Hold** y **Axis Labels** en la ventana; con señal débil, `-g 65`).
- Ambos ven las mismas emisiones: **Bluetooth LE en 2,402 GHz** (−46 dBm en el FSH4) y **WiFi del hotspot entre 2,407 y 2,418 GHz**. El FSH4 mide dBm calibrados; `uhd_fft`, dB relativos.
- La raya fina en la frecuencia central del USRP es la **fuga de DC** del receptor de conversión directa, no una señal.
- Lección: dos receptores apuntados uno al otro no muestran nada; hace falta una fuente (hotspot, router, generador). En 2,44 GHz no había nadie transmitiendo.

### 18.5 Etapa 3: tono conducido (valida "ganancia = dB")

**Cadena** (sin antenas en ningún puerto, RX2 vacío):
```
B200 [TX/RX] → cable SMA–N → adaptador N–BNC → 3 dB → 6 dB → 10 dB → 20 dB (39 dB nominales) → adaptador BNC–N → FSH4 (entrada RF)
```

**FSH4:** Center 915 MHz, Span 1 MHz, RBW 30 kHz, **atenuación RF manual 0 dB** (AMPT → Aten. RF), preamplificador on, Ref Level −41 dBm (luego −35), traza Clear/Write, MARKER → Peak.

Se usó 915 MHz porque los HAMEG son BNC y atenúan de forma más predecible en frecuencias bajas.

```bash
/usr/lib/uhd/examples/tx_waveforms --freq 915e6 --rate 1e6 --wave-type SINE --wave-freq 100e3 --ampl 0.3 --gain 40
# Ctrl+C y repetir con --gain 50, 60, 70, 80
```

| Ganancia TX (dB) | FSH4 (dBm) | Δ |
|---|---|---|
| 40 | −77,8 | — |
| 50 | −67,7 | +10,1 |
| 60 | −57,6 | +10,1 |
| 70 | −47,5 | +10,1 |
| 80 | −37,8 | +9,7 (inicio de compresión) |

- **Pendiente ajustada 1,00 dB/dB** en 40 dB de rango → valida el supuesto del broker (`margen = 20·log₁₀(g₂/g₁)`).
- Frecuencia medida **915,103175 MHz** en todos los pasos (esperada 915,100): desvío de 3,2 kHz ≈ **3,5 ppm** entre los osciladores del B200 y del FSH4.
- Fuga de LO en 915,0 MHz ~34 dB bajo el tono; desde ganancia 70, 2.º armónico del tono en 915,2 MHz ~55 dB bajo.
- Salida del B200: ≈ −39 dBm con ganancia 40, ≈ +1 dBm con ganancia 80 (sumando los 39 dB).
- En consola: `Actual TX Gain: 80.000000 dB`, `Checking TX: LO: locked`.

### 18.6 Etapa 4: portadora LTE real de srsENB

Open5GS activo en la laptop (`systemctl is-active open5gs-mmed` → `active`). Misma cadena por cable.

```bash
sudo srsenb --enb_files.rr_config=$HOME/.config/srsran/rr_enb1.conf --enb.enb_id=0x19B --enb.n_prb=25 \
  --enb.mme_addr=127.0.0.2 --rf.device_name=uhd --rf.device_args="type=b200" --rf.tx_gain=80 --rf.rx_gain=30
```

Salida: `Opening USRP channels=1, args: type=b200,master_clock_rate=23.04e6`, `Operating over USB 3`, **`==== eNodeB started ===`**, `Setting frequency: DL=2680.0 Mhz, UL=2560.0 MHz for cc_idx=0 nof_prb=25`.

- Con ganancia 50 no se vio nada: a 2,68 GHz la cadena BNC atenúa mucho más que 39 dB. Con **ganancia 80** y el FSH4 en Att 0 dB / Ref −40 dBm apareció la portadora.
- FSH4 a 2,68 GHz, span 10 MHz: en Clear/Write se ve un **peine** (sin UE, el eNB solo emite CRS, PSS/SSS, PBCH y control, en ráfagas); con **Max Hold** aparece el contorno completo del canal, ~35 dB sobre el piso (−70 a −78 dBm con RBW 100 kHz y detector RMS; piso −110 dBm). La lomita central es la fuga de LO.
- **MEAS → Ancho de banda ocupado** (Ch BW 5 MHz, 99 %): **OBW = 4,524 MHz**. Teórico 25 × 180 kHz = 4,50 MHz; simulación del E2 4,48 MHz → diferencia < 1 %. (Con el Ch BW por defecto de 3,84 MHz, propio de WCDMA, había dado 4,540 MHz.)
- **MEAS → Potencia de canal:** −57,5 dBm; en la pantalla de ACLR, TX Pwr **−56,6 dBm**.
- **MEAS → ACLR** con el estándar del FSH4 **"LTE (ChBw 5 MHz Adj LTE)"**: adyacente −37,7 / −37,6 dB; alterno −37,7 / −37,8 dB; el equipo marca **FAIL** frente a 45 dB. Lectura correcta: los cuatro valores son iguales porque en los canales vecinos solo hay piso de ruido del analizador. La señal llega débil (~58 dB de atenuación real a 2,68 GHz en lugar de 39), así que el **ACLR ≥ 37,7 dB está limitado por el rango dinámico de la medición, no por el B200**.

| Magnitud | Simulación E2 (`pdsch_enodeb`, 25 PRB) | Radio real (B200 + FSH4) |
|---|---|---|
| Ancho ocupado al 99 % | 4,48 MHz | **4,52 MHz** |
| Potencia fuera del canal | −31 dB respecto de la banda | ACLR ≥ 37,7 dB (limitado por la medición) |
| Potencia de canal (5 MHz) | — | −56,6 dBm |
| PAPR | 13,4 dB | no medido |

### 18.7 Lo que no se pudo hacer

Con un solo USRP no hubo **attach por radio, ping ni BLER frente a atenuación**. Queda como trabajo futuro con dos USRP (2901 como eNB y B200 como UE) y atenuadores especificados para 2,6 GHz. Para ver la portadora con más margen se puede usar el barril N–N directo al FSH4 (sigue siendo por cable) con ganancia ≤ 40.

### 18.8 Evidencia guardada

Fotos del montaje (B200 con antena en RX2, cadena de atenuadores), capturas de `uhd_find_devices`, `uhd_usrp_probe`, `benchmark_rate`, uhd_fft y FSH4 a 2,41 GHz, las cinco pantallas del tono con marcador, las cinco consolas de `tx_waveforms`, la consola de srsENB con UHD y las pantallas del FSH4 (Clear/Write, Max Hold, OBW, ACLR). En la laptop de Alex: `~/usrp_lab/` (`1_probe/`, `2_benchmark/`…). Resumen en el proyecto: `Resultados_USRP_lab_2026-11-09.md`.

---

## 19. Respaldo, exportación de la VM y banco en Ubuntu nativo

### 19.1 Respaldo de datos (02/11)

En la VM:
```bash
cd ~ && tar czf respaldo_g11.tar.gz barrido* sweep tanda2_final logs p_osc* p_esc p6 *.txt *.zip handover_broker.grc intra_enb.py .config/srsran 2>/dev/null
ls -lh respaldo_g11.tar.gz      # 182 MB
```
Subido a Google Drive desde Firefox dentro de la VM (181,4 MB). Deja fuera `srsRAN_4G/` y `prueba_uhd/` (código compilable).

### 19.2 Exportación de la VM (02/11)

`sudo poweroff` → VirtualBox → Archivo → **Exportar servicio virtualizado** → `srsran-lab`, formato **OVF 2.0**, manifiesto marcado, sin ISO → `srsran-lab.ova` (~10 GB). Ojo: **la `.ova` lleva solo el estado actual; los snapshots no viajan**. Para importar: VirtualBox 7.2.x con su **Extension Pack de la misma versión** (si no, no hay USB 3.0), CPU con AVX, ≥ 8 núcleos y 12–16 GB de RAM, Archivo → Importar, habilitar USB 3.0 (xHCI) y tomar un snapshot propio. Si el FAT32 del USB no acepta el archivo (> 4 GB), formatear en exFAT o pasarlo por Drive.

### 19.3 Banco reconstruido en el Ubuntu nativo de Alex (07–09/11)

Alex prefirió Ubuntu nativo (mejor para el USRP: USB directo, sin underflows de VM). Se le pasó un paquete mínimo:

```bash
cd ~ && tar czf traspaso_nativo.tgz sweep handover_broker.grc intra_enb.py .config/srsran     # 57 KB
sudo diff /etc/open5gs/mme.yaml.orig /etc/open5gs/mme.yaml                                     # mcc, mnc, tac
```
(Una versión más completa añadía `/root/.config/srsran` y `mme.yaml` en una carpeta `extra/`; no fue necesaria: las configs de root se regeneran con `sudo srsran_install_configs.sh user` y los comandos pasan el `rr_config` y el MME por línea de comandos.)

En la HP de Alex (Ubuntu 22.04, kernel 6.8, GCC 11.4):
- Dependencias: `gnuradio` 3.10.1.1, `xvfb`, `python3-pip`, `libuhd-dev`/`uhd-host` 4.1.0.5, MongoDB 8, Open5GS.
- **srsRAN 4G** desde `~/srsRAN_4G/build`: CMake encontró UHD (`/usr/lib/x86_64-linux-gnu/libuhd.so`), ZeroMQ (`libzmq.so`), FFTW, mbedTLS, SCTP, Boost 1.74, con SSE4.1/AVX/AVX2/FMA y `-march=native`. La versión que imprime CMake es **25.10.0**, pero el binario reporta **`commit bef8680`**, el mismo de la VM. `make`: 1 458 líneas, srsepc (87 %), srsue (99 %) y srsenb (100 %), **0 errores y 0 warnings**. `make install` dejó `libsrsran_rf_uhd.so` y `libsrsran_rf_zmq.so` en `/usr/local/lib`.
- **Prueba de referencia** (la misma de la VM):
  ```
  [22:51:37] [1/1] a3-2_hys-0_ttt-128_medio_esc_s1
  [22:54:22]    · ok · 8 handovers · S1 8/8 completos · UE 8 HO · 164 s · RRC 1.07 ms
  [22:54:24] terminado en 2.8 min · dataset en /home/alex/prueba_nativo/dataset_completo.csv
  chown: usuario inválido: «daniel:daniel»
  ```

| | VM de Daniel | Laptop de Alex (nativo) |
|---|---|---|
| Handovers S1 completos | 8 / 8 | **8 / 8** |
| `HO successful` en el UE | 8 | **8** |
| Intervalo del RRC | 3,14 ms | **1,07 ms** |

Reproducible en otra máquina y sin hipervisor; el RRC tres veces más rápido confirma que la carga medida en la VM venía del host.

**Pendiente menor:** el `chown` falla porque `orquestador.py` tiene `USUARIO = "daniel"` fijo (línea 47, y `HOME = /home/daniel`). En la laptop de Alex hay que poner `USUARIO = "alex"`; no afecta la medida.

---

## 20. Entregables: deck, informe, scripts y artifacts

### 20.1 Deck `Handover_LTE_ML_Grupo11.pptx` (v6, 58 diapositivas)

Generado con pptxgenjs (`pptx/build.js`, masters CONTENIDO / PORTADA / SECCION, Cambria + Calibri, figuras en Carlito). Mapa:

| Diapositivas | Sección | Contenido |
|---|---|---|
| 1–5 | Introducción | portada; resumen; evento A3; averías MRO; **7 de 7 compromisos** |
| 6–12 | Banco de pruebas | arquitectura; emulación del aire; radio; broker; orquestador; perfiles; rejilla |
| 13–18 | Resultados MRO | frontera de umbral; rampa limpia 96/96; TTT con carga; 58 vs 0 fallidas; periodo del RRC |
| 19–21 | Hallazgos | TTT efectivo; hallazgo 1 (código); hallazgo 2 (Windows) |
| 22–40 | Modelo de ML | lazo cerrado; stack; del log a la fila; `armar_dataset.py`; dataset real; cross-validation; datos y permutation importance; `entrenar_modelos.py`; salida del entrenamiento; 6 modelos en un vistazo; banco limpio 97,9 %; accuracy/AUC; ROC; confusion matrix; regla de 6,7 s; heatmap; impacto; política |
| 41–46 | Handover S1 | portada; montaje; evidencia NCC/c-RNTI; mini-barrido; duración; extracción |
| 47–54 | Validación con USRP | portada; montaje; **reproducibilidad en la laptop de Alex**; **benchmark USB**; recepción; tono (gráfica 1,00 dB/dB + capturas); portadora LTE + consola srsENB; OBW 4,52 MHz y ACLR |
| 55–58 | Cierre | E2 vs medido; limitaciones; 6 conclusiones y trabajo futuro; gracias |

Reparto sugerido para la sustentación: Daniel 6–40 (banco, hallazgos, ML); Johan 1–5 y 41–46 (teoría y S1); Alex 47–58 (USRP, limitaciones, conclusiones).

### 20.2 Informe final

Documento de asistente en la cuenta de Daniel (privado; hay que compartirlo o exportarlo a Word/PDF). Estructura: datos del grupo · resumen · introducción · marco teórico · metodología · resultados (escalones, rampa, carga, S1) · modelo de ML (seis modelos, baseline, confusion matrix, permutation importance, política) · hallazgos · discusión · **validación con radio real (USRP)**, con figuras U1–U6 (montaje, reproducibilidad nativa, benchmark USB, recepción, linealidad, tono, portadora, consola srsENB, OBW/ACLR) y tablas · limitaciones · 6 conclusiones y trabajo futuro · referencias · anexos (reproducción, evidencia S1, primer handover, material complementario).

### 20.3 Otros

- `ml_g11_scripts.zip`: `armar_dataset.py`, `entrenar_modelos.py`, `ver_dataset.py`, `corridas_todas.csv`.
- Simulador interactivo del evento A3 (§16), artifact privado de Daniel.
- Documentos del proyecto "Com Moviles" en la plataforma del asistente: este documento, `GUIA_TRASPASO_G11_handover_ML.md`, `Resultados_USRP_lab_2026-11-09.md`, `ML_v4_resultados_2026-11-01.md`, `Resultados_S1_minibarrido_2026-11-01.md`, `Orquestador_modo_S1.md` y las notas de avance.

---

## 21. Limitaciones que hay que declarar

| Limitación | Efecto | Cómo se trata |
|---|---|---|
| srsUE cuenta el TTT en evaluaciones del RRC (§14.1) | con carga, el TTT efectivo es decenas de veces el configurado | se mide el periodo del RRC por corrida; el modelo usa el TTT efectivo |
| Sensibilidad a la carga del host (§14.2) | con la VM en segundo plano, el UE evalúa cada 30–80 ms | VM al frente; corridas > 5 ms se repiten; la tanda 1 cargada queda como experimento natural; en nativo el RRC va a 1 ms |
| Margen comprimido a 5,46 dB (§14.3) | el umbral de 6 dB nunca dispara | se usa el margen medido |
| Canal emulado sin desvanecimiento | el óptimo depende solo del umbral | el simulador añade ruido calibrado; el USRP validó la radio, no la movilidad |
| RSRP positivo bajo ZMQ, `rsrpResult` saturado en 97 | valores absolutos sin sentido físico | solo se usan diferencias |
| Una corrida por configuración en el dataset limpio | celdas individuales ruidosas (5 dB) | conclusiones sobre efectos agregados; la tanda 2 aporta repeticiones |
| Duraciones del banco | no comparables con una red comercial | se comparan entre sí (S1 frente a intra) |
| Sin handover prematuro | ningún perfil lo produce | perfil futuro |
| Ping-pong definido por perfil | en escalones cuenta cada retorno; `cerrar_barrido.py` usa < 1 s | la clase final se calcula en el análisis (§12.4) |
| S1 con solo 16 escenarios | mini-barrido | barrido completo como trabajo futuro |
| Radio real solo conducida y con un USRP | sin attach por radio ni BLER; ACLR limitado por la medición | se validaron linealidad y portadora; el enlace completo es trabajo futuro |

---

## 22. Trabajo pendiente y plan

| # | Tarea | Quién | Tiempo |
|---|---|---|---|
| 1 | Teoría del handover S1 (flujo S1AP, TS 36.300 §10.1.2.2) para la sustentación | Johan | 1 h |
| 2 | Ensayo de la sustentación con el reparto de §20.1 y las preguntas de §22.1 | los tres | 1 h |
| 3 | Confirmar la **fecha de entrega final** | cualquiera | — |
| 4 | Compartir o exportar el informe (Word/PDF) | Daniel | 10 min |
| 5 | Opcional: reemplazar las fotos del FSH4 con reflejos por las capturas internas del FSH4 (botón de cámara) | Alex | 15 min |
| 6 | Opcional: `USUARIO = "alex"` en el orquestador de Alex | Alex | 1 min |
| 7 | Opcional: corregir `cerrar_barrido.py` (ping-pong en escalones = HO > 1; rampa = HO > 2; regex `(\w+?)(?:_esc|_osc)?(?:_s1)?$` para la velocidad) | — | 30 min |
| 8 | Opcional: actualizar la tabla "Lo que midió el banco" del simulador | Daniel | 15 min |
| 9 | Futuro: dos USRP con attach por radio y BLER; canal con desvanecimiento; perfil de handover prematuro; barrido S1 completo | — | — |

### 22.1 Preguntas probables en la sustentación

| Pregunta | Respuesta corta |
|---|---|
| ¿Por qué ZeroMQ y no radio real? | repetible, cientos de corridas sin laboratorio; solo el aire es emulado, los mensajes RRC/NAS/S1AP son los del estándar; el USRP validó la parte de radio |
| ¿El supuesto del broker es válido? | sí: con el B200 y el FSH4 la potencia sube 1,00 dB por dB de ganancia en 40 dB de rango |
| ¿Por qué el ML no supera a la regla en el banco limpio? | el sistema es determinista en el umbral: el modelo llega al 97,9 %, igual que la física; aporta con una variable oculta (la carga) |
| ¿Hay data leakage? | métricas fuera de muestra (5 × 10), `StandardScaler` dentro del `Pipeline`, la carga se mide en el propio terminal |
| ¿Por qué 6 dB nunca dispara? | el margen medido es 5,46 dB (compresión fija ×0,907) |
| ¿Cómo sabes que es S1? | NCC 2→3→4, c-RNTI nuevo por eNB y `HandoverRequest` en el MME |
| ¿Por qué el S1 tarda más? | pasa por el MME (HO Required → Request → Ack → Command → Notify); el intra se resuelve dentro del eNB |
| ¿Qué es el TTT efectivo? | TTT × intervalo entre evaluaciones del RRC; es como srsUE lo cuenta (`rrc_meas.cc` 1611–1628) |
| ¿Es reproducible? | sí: el banco reconstruido en otra laptop con Ubuntu nativo dio 8/8 S1, con RRC de 1,07 ms |
| ¿Por qué el ACLR dice FAIL? | los cuatro canales vecinos dan lo mismo: es el piso del analizador; la señal llegaba débil por la atenuación a 2,68 GHz; ACLR ≥ 37,7 dB |
| ¿Sirve en una red real? | las fronteras de umbral y la lógica MRO sí; las duraciones absolutas no. En un UE comercial el TTT se cuenta en ms, pero la política dependiente del estado se mantiene |

---

## 23. Guía de uso rápida (todos los comandos)

**Modo intra (VM, srsEPC):**

**Lanzar una lista de escenarios, ver la carga y parar:**
```bash
cd ~/sweep
sudo python3 orquestador.py --perfil escalones --salida ~/CARPETA --ids 1-12
# Ctrl+C justo después de un "ok"; borrar el escenario a medias:
sudo rm -rf ~/CARPETA/NNN_*
```

**Probar un escenario:**
```bash
sudo python3 orquestador.py --perfil escalones --solo 1 --salida ~/prueba
bash ~/sweep/diag.sh ~/prueba
```

**Medir y juntar:**
```bash
python3 ~/sweep/medir_carga.py ~/CARPETA          # carga y TTT efectivo
python3 ~/sweep/medir_margen.py ~/CARPETA         # margen real (escalones)
python3 ~/sweep/juntar_tanda.py ~/DESTINO ~/ORIGEN1 ~/ORIGEN2
python3 ~/sweep/cerrar_barrido.py ~/DESTINO
```

**Banco a mano** (25 PRB):
```bash
sudo srsepc
sudo srsenb --enb_files.rr_config=/home/daniel/.config/srsran/rr.conf --enb.n_prb=25 \
  --rf.device_name=zmq \
  --rf.device_args="id=enb,tx_port0=tcp://*:2101,tx_port1=tcp://*:2201,rx_port0=tcp://localhost:2100,rx_port1=tcp://localhost:2200,base_srate=5.76e6"
xvfb-run -a python3 ~/intra_enb.py
sudo srsue --rf.device_name=zmq \
  --rf.device_args="tx_port=tcp://*:2001,rx_port=tcp://localhost:2000,id=ue,base_srate=5.76e6" \
  --gw.netns=ue1
sudo ip netns exec ue1 ping 172.16.0.1
```

**Mover ganancias a mano:**
```bash
python3 -c "import xmlrpc.client as x; s=x.ServerProxy('http://localhost:8080'); s.set_cell_gain0(0.35); s.set_cell_gain1(1.0)"
```

**Reglas que conviene no olvidar:**
- VM al frente y maximizada; chat desde el celular.
- Orden de arranque estricto: EPC → eNB → broker → UE.
- `samp_rate` del flowgraph = `base_srate` de srsRAN; recompilar con `grcc -o ~`.
- No usar la pausa de VirtualBox con un barrido corriendo.
- Para cerrar la VM: `sudo poweroff` (o *Apagar* desde el menú), no guardar estado
  a mitad de un barrido.


**Prueba de referencia S1** (para verificar cualquier instalación; tiene que dar 8 HO, S1 8/8, UE 8 HO):
```bash
systemctl is-active open5gs-mmed                 # active
cd ~/sweep
sudo python3 orquestador.py --modo s1 --perfil escalones --solo 2 --salida ~/prueba_ref
```

**Alternar núcleo:**
```bash
sudo systemctl stop 'open5gs-*' mongod           # modo intra con srsEPC
sudo systemctl start mongod 'open5gs-*'          # modo S1 con Open5GS
sudo grep -E "eNB-S1 accepted|HandoverRequest" /var/log/open5gs/mme.log | tail
```

**Banco S1 a mano** (Open5GS como servicio; `sudo -v` antes de cada `sudo … &`): comandos de los dos eNB en §17.3, después `xvfb-run -a python3 ~/intra_enb.py`, el UE de siempre con `--gw.netns=ue1`, `sudo ip netns exec ue1 ping 10.45.0.1` y las ganancias por XML-RPC.

**USRP (siempre por cable con atenuadores; RX2 sin antena si se transmite):**
```bash
uhd_find_devices
uhd_usrp_probe --args="type=b200" | head -40
benchmark_rate --args "type=b200" --rx_rate 7.68e6 --duration 30
uhd_fft -f 2.41e9 -s 20e6 -g 40                                   # solo recepción
/usr/lib/uhd/examples/tx_waveforms --freq 915e6 --rate 1e6 --wave-type SINE --wave-freq 100e3 --ampl 0.3 --gain 40
sudo srsenb --enb_files.rr_config=$HOME/.config/srsran/rr_enb1.conf --enb.enb_id=0x19B --enb.n_prb=25 \
  --enb.mme_addr=127.0.0.2 --rf.device_name=uhd --rf.device_args="type=b200" --rf.tx_gain=80 --rf.rx_gain=30
```
Si un comando UHD dice `No devices found`, otro proceso tiene abierto el USRP.

**ML:**
```bash
python3 armar_dataset.py && python3 entrenar_modelos.py && python3 ver_dataset.py
```

---

## 24. Inventario de archivos

**En la VM de Daniel (`/home/daniel`, y dentro de `srsran-lab.ova`):**

| Ruta | Contenido |
|---|---|
| `~/srsRAN_4G/` | código y compilación (commit `bef8680d5`), con ZMQ **y** UHD |
| `~/.config/srsran/` | `enb.conf`, `ue.conf`, `epc.conf`, `rr.conf` (lo reescribe el orquestador), `rr_enb1.conf`, `rr_enb2.conf` (S1) |
| `~/handover_broker.grc`, `~/intra_enb.py` | broker y su versión compilada (`samp_rate = 5.76e6`, XML-RPC :8080) |
| `~/sweep/` | `orquestador.py` (intra y S1), `rr_template.conf`, `rr_template_ra1.conf`, `parse_ho.py`, `cerrar_barrido.py`, `diag.sh`, `medir_carga.py`, `medir_margen.py`, `juntar_tanda.py` |
| `~/barrido/` | tanda 1 original (rampa, cargada) + `carga_escenarios.csv` |
| `~/barrido_esc_mixto`, `~/barrido_esc`, `~/barrido_esc_rep` … `rep5` | sesiones de la tanda 2 |
| **`~/tanda2_final/`** | tanda 2 final (96 limpios, enlaces) + `corridas.csv` (162 corridas) y los CSV de cierre |
| **`~/barrido_rampa_limpia/`** | 96 rampas limpias |
| **`~/barrido_s1/`** | mini-barrido S1 (16 escenarios) |
| `~/evidencia_s1_mme.txt` | log del MME con los 3 `HandoverRequest` |
| `~/datos_g11.zip`, `~/datos_s1.zip` | paquetes de datos subidos al chat |
| `~/prueba_uhd/` | prueba de compilación de UHD |
| `~/barrido_prueba*`, `~/p6`, `~/p_osc*`, `~/p_esc`, `~/logs` | pruebas de depuración (§10) |
| `~/respaldo_g11.tar.gz` | respaldo completo (también en el Drive de Daniel) |
| `/etc/open5gs/mme.yaml` (+ `.orig`) | PLMN 001/01, TAC 7 |

**En la laptop de Alex (`/home/alex`):** `~/srsRAN_4G/` (compilado nativo), `~/sweep/`, `~/.config/srsran/`, `~/intra_enb.py`, `~/prueba_nativo/` (prueba de referencia S1), `~/usrp_lab/` (salidas de la sesión: `1_probe/`, `2_benchmark/`, …), `~/g11/`.

**Fuera de las máquinas:**

| Archivo | Dónde |
|---|---|
| `srsran-lab.ova` (~10 GB) | Drive de Daniel / disco externo |
| `respaldo_g11.tar.gz` (181 MB) | Drive de Daniel |
| `traspaso_nativo.tgz` (57 KB) | Drive (se pasó a Alex) |
| `Handover_LTE_ML_Grupo11.pptx` v6 | chat de Daniel |
| Informe final | documento del asistente de Daniel |
| `ml_g11_scripts.zip` | chat de Daniel |
| Fotos y capturas del laboratorio | celulares de Alex y Daniel, chat |

---

## 25. Glosario

| Término | Significado |
|---|---|
| **A3** | evento de medición: una vecina pasa a ser mejor que la servidora por un umbral |
| **`a3_offset`** | margen del evento A3, en pasos de 0,5 dB |
| **AUC** | área bajo la curva ROC; 0,5 es azar, 1,0 es perfecto |
| **broker** | flowgraph de GNU Radio que mezcla las celdas y emula el desplazamiento |
| **ECI** | E-UTRAN Cell Identifier: `enb_id` + `cell_id` |
| **EARFCN** | número de canal de radiofrecuencia; 3350 = banda 7, DL 2680 MHz |
| **EPC / srsEPC** | núcleo de paquetes: MME, HSS, S-GW, P-GW |
| **eNodeB / srsENB** | estación base LTE |
| **filtro de capa 3** | promedio exponencial que suaviza las medidas antes de evaluarlas |
| **ganancia (`cell_gain0/1`)** | factor por el que el broker multiplica cada celda; equivale a la distancia |
| **handover tardío / prematuro / ping-pong** | las tres averías de la MRO (§2.4) |
| **histéresis** | margen extra que evita traspasos por fluctuaciones pequeñas |
| **intra-eNB** | traspaso entre celdas del mismo eNodeB |
| **margen** | diferencia de potencia destino − servidora, en dB |
| **MRO** | *Mobility Robustness Optimisation*: ajuste de parámetros de movilidad |
| **netns** | espacio de nombres de red; aísla la pila de red del UE |
| **PCI** | identidad física de celda |
| **perfil de movimiento** | forma en que el orquestador mueve las ganancias: rampa, oscilante, escalones |
| **PRB** | bloque de recursos físicos; 25 PRB = 5 MHz |
| **RRC** | protocolo de control de radio entre UE y eNodeB |
| **RSRP** | potencia recibida de las señales de referencia de una celda |
| **RTT** | tiempo de ida y vuelta del ping; mide la latencia del banco |
| **S1** | interfaz eNodeB ↔ núcleo; también el handover que pasa por el MME |
| **TTT** | *time-to-trigger*: cuánto debe mantenerse la condición antes de avisar |
| **umbral efectivo** | `a3_offset + hysteresis`: lo que la vecina debe superar a la servidora |
| **UE / srsUE** | terminal de usuario |
| **X2** | interfaz directa entre eNodeB; srsRAN 4G no la implementa |
| **XML-RPC** | protocolo con el que el orquestador mueve las ganancias del broker |
| **ZeroMQ** | biblioteca de mensajería que sustituye a la radio física |
| **ACLR** | *Adjacent Channel Leakage Ratio*: potencia del canal frente a la que se filtra a los canales vecinos; TS 36.104 exige ≥ 45 dB a una estación base |
| **AUC / ROC** | área bajo la curva ROC (tasa de verdaderos frente a falsos positivos); 0,5 es azar, 1 es perfecto |
| **baseline** | lo que acierta quien siempre dice la clase mayoritaria (68,6 %) |
| **benchmark_rate** | utilidad de UHD que mide si el enlace USB sostiene una tasa de muestras sin pérdidas |
| **confusion matrix** | tabla de aciertos y errores por clase |
| **cross-validation** | evaluar siempre con corridas que el modelo no vio al entrenar (aquí 5 bloques × 10 repeticiones) |
| **FSH4** | analizador de espectro portátil Rohde & Schwarz, 9 kHz – 3,6 GHz |
| **fuga de DC / de LO** | raya en la frecuencia central de un receptor o transmisor de conversión directa como el B200 |
| **MME** | entidad de gestión de movilidad del núcleo; en Open5GS escucha S1AP en 127.0.0.2 |
| **NCC** | *Next hop Chaining Count*: sube en cada handover S1 porque el MME deriva una clave nueva |
| **OBW** | *Occupied Bandwidth*: ancho que contiene el 99 % de la potencia |
| **Open5GS** | núcleo 4G/5G de código abierto; reemplazó a srsEPC para poder hacer S1 |
| **permutation importance** | cuánto cae el acierto al desordenar una variable |
| **TTT efectivo** | TTT × intervalo entre evaluaciones del RRC: el TTT que aplica srsUE en la práctica |
| **UHD** | *USRP Hardware Driver*, el controlador de los USRP (4.1.0.5) |
| **UPF** | función de plano de usuario de Open5GS; destino del ping en S1 (10.45.0.1) |
| **USRP B200 / 2901** | radios definidas por software de Ettus/NI, 70 MHz – 6 GHz, USB 3.0 |

---

## Referencias

- ETSI TS 136 331 (3GPP TS 36.331), §5.5.4.4: evento A3 y campos `a3-Offset`, `hysteresis`, `timeToTrigger`, `reportAmount`.
- ETSI TS 136 300 (3GPP TS 36.300), §10.1.2.2 (handover por S1) y §22.4.2 (MRO).
- ETSI TS 136 104 (3GPP TS 36.104): requisitos de transmisión de la estación base (ACLR).
- Software Radio Systems. *srsRAN 4G 23.11 Documentation*: «Intra-eNB & S1 Handover» y «srsRAN 4G with ZeroMQ Virtual Radios». docs.srsran.com/projects/4g
- Gomez-Miguelez, I., et al. (2016). srsLTE: An open-source platform for LTE evolution and experimentation. *WiNTECH '16*, 25–32.
- Open5GS. *Open5GS Documentation*, versión 2.8. open5gs.org
- Ettus Research. *USRP Hardware Driver (UHD) Manual*, versión 4.1. files.ettus.com/manual
- Pedregosa, F., et al. (2011). Scikit-learn: Machine Learning in Python. *JMLR* 12, 2825–2840.
- Rohde & Schwarz. *R&S FSH4/8/13/20 Handheld Spectrum Analyzer, User Manual*.
