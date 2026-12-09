# Optimización del handover LTE con Machine Learning (MRO)

**Comunicaciones Móviles · Trabajo aplicativo 2026-II · Grupo 11**
Universidad Nacional Mayor de San Marcos · Facultad de Ingeniería Electrónica y Eléctrica (FIEE)

| Integrantes | Docente |
|---|---|
| Johan Huaman Mallqui · Alex Cordova Mejia · Daniel Ocaña Quispe | Villafuerte Barreto, Hernán |

Banco de pruebas LTE emulado por software (srsRAN 4G + ZeroMQ + GNU Radio + Open5GS) para estudiar la
**Mobility Robustness Optimization** (MRO, 3GPP TS 36.300 §22.4.2). El orquestador repite el handover cientos de
veces variando el evento A3 (offset, histéresis, time-to-trigger), la velocidad del usuario y la carga del terminal.
Con esas corridas se entrenan varios modelos. El **Random Forest** predice si habrá handover. Un **gemelo digital**
en Python reproduce el banco en milisegundos, y un **controlador MRO en lazo cerrado** elige la configuración A3
según la carga medida. Todo se usa desde una web local: el **Predictor de handover MRO**.

> **Nada se transmite al aire.** El banco es 100 % ZeroMQ y el USRP B200 solo se usó por cable con 30–40 dB de
> atenuación. Las credenciales de la SIM son las de ejemplo de srsRAN (PLMN de prueba 001/01): son
> **valores de laboratorio** (ver [`banco/README.md`](banco/README.md)).

![Predictor de handover MRO: corrida en vivo con la decisión del controlador](docs/img/web_01_en_vivo.png)

## Arquitectura

```
                       Open5GS (MME 127.0.0.2, PLMN 001/01, TAC 7) ◄── modo S1
                          ▲ S1AP             ▲ S1AP
   srsEPC ◄── modo intra  │                  │
      ▲              ┌────┴─────┐       ┌────┴─────┐
      │ S1           │ srsENB 1 │       │ srsENB 2 │    modo intra: un srsENB con las dos celdas
      └──────────────┤ PCI 1    │       │ PCI 2    │    modo S1:    dos srsENB (0x19B y 0x19C)
                     └──┬────▲──┘       └──┬────▲──┘
               ZMQ 2101 │    │ 2100   2201 │    │ 2200
                     ┌──▼────┴─────────────▼────┴──┐
                     │ broker GNU Radio            │  DL = g0·celda 1 + g1·celda 2
                     │ intra_enb.py · XML-RPC 8080 │  g0 / g1 emulan el movimiento del usuario
                     └───────────┬────▲────────────┘
                        ZMQ 2000 │    │ 2001
                              ┌──▼────┴──┐
                              │  srsUE   │  netns ue1 · carga controlada con g11-ue-carga (cgroup)
                              └──────────┘
 orquestador.py: reescribe rr.conf → arranca todo → mueve g0/g1 → para → parse_ho.py → dataset
```

- **Handover intra-eNB:** un srsENB con dos celdas y srsEPC (tandas 1 y 2, en la VM).
- **Handover S1 vía MME:** dos srsENB de una celda contra Open5GS. srsRAN 4G no implementa X2, así que el
  traspaso entre eNB pasa por el MME (Handover Required → Handover Request → … → Handover Notify).
- **Perfiles de movimiento:** rampa, escalones, oscilante y `traza`. Esta última usa el margen real medido en un drive test.

Hay un diagrama interactivo en la página `/arquitectura` de la web ([captura](docs/img/web_04_arquitectura.png)).

## Resultados principales

**1. ¿Habrá handover? Seis modelos con validación cruzada `RepeatedStratifiedKFold` 5 × 10.**
Se usaron 318 corridas de la VM con umbral < 5,46 dB; el baseline es 68,6 %. Es la salida de
`python3 ml/entrenar_modelos.py`:

| Modelo | Solo configuración: accuracy / AUC | Configuración + carga RRC: accuracy / AUC |
|---|---|---|
| Logistic Regression | 67,2 % / 0,661 | 86,6 % / 0,881 |
| k-NN (k = 7) | 64,1 % / 0,573 | 87,6 % / 0,874 |
| SVM (RBF) | 69,4 % / 0,606 | 88,1 % / 0,909 |
| Decision Tree | 66,4 % / 0,614 | 85,8 % / 0,931 |
| **Random Forest** | 62,7 % / 0,586 | **89,0 % / 0,968** |
| Gradient Boosting | 62,8 % / 0,607 | 88,4 % / 0,952 |

El modelo de la web es un Random Forest de 500 árboles con `min_samples_leaf = 3`
([`web/entrenar.py`](web/entrenar.py)). Con la misma validación da **88,9 % ± 4,3 de accuracy y AUC 0,968**.

**Hallazgo físico:** srsUE cuenta el TTT en evaluaciones del RRC, no en milisegundos. Con carga, el TTT efectivo
pasa a ser `TTT × intervalo del RRC`, y además la vecina se mide más lento. Sin la carga del terminal ningún modelo
pasa del 70 % (el baseline es 68,6 %). Con la carga, todos superan el 85 %.

**2. Gemelo digital** ([`gemelo/`](gemelo/)). Reproduce la decisión A3 de srsUE (commit bef8680).
Su acuerdo con las corridas reales en "¿hubo HO?" es **95,1 %** en las 345 corridas con carga medida y 91,5 %
en las 411. En srsRAN nativo acierta 20 de 20 corridas con trazas del drive test, y el 90 % de 72 corridas con
los perfiles del banco y carga.

**3. Reentrenamiento con corridas reales + gemelo** ([`ml/ml2/`](ml/ml2/)), con el gemelo a peso α = 0,25.
Da 91,1 % en validación por grupos. Dejando fuera una fuente entera de la VM, el acierto medio sube de 84,2 %
a **90,5 %**.

**4. Controlador MRO en lazo cerrado** ([`controlador/`](controlador/)). Toma el intervalo del RRC de la última
corrida y elige la configuración A3 que maximiza P(correcto):

| P(handover correcto) | default srsRAN 3/0/480 | mejor fija 1/2/128 | **controlador** | oráculo |
|---|---|---|---|---|
| Gemelo, 150 contextos | 0,35 | 0,55 | **0,64** | 0,73 |
| srsRAN real, 27 contextos (fase 4B) | 37 % | 52 % | **56 %** | — |

En srsRAN real el controlador no queda peor que la mejor fija en ninguno de los 27 contextos. Supera a la mejor
fija en 2 y al default de srsRAN en 7. Con carga, lo que cambia es la histéresis (0–1 dB) y el TTT (128–160 ms).

**5. Demo en vivo.** El RF sella su predicción antes del movimiento y acierta **52 de 52** corridas válidas
([`data/historial_corridas_20261208.csv`](data/historial_corridas_20261208.csv)).
En Ubuntu nativo el handover dura unos **60 ms** (intra y S1), frente a 218 y 360 ms en la VM.

![Controlador MRO en srsRAN real, fase 4B](docs/img/01_agente_srsran_fase4b.png)

## Estructura del repositorio

| Carpeta | Contenido |
|---|---|
| [`banco/`](banco/) | Configuración de srsRAN (`enb/ue/epc/rr*.conf`, plantillas), Open5GS (`mme.yaml`), broker GNU Radio (`.grc` + `intra_enb.py`), carga controlada del UE, servicio systemd y reglas sudo de ejemplo |
| [`sweep/`](sweep/) | Orquestador del banco (intra, S1, perfiles) y scripts de medición y cierre (`parse_ho`, `medir_carga`, `medir_margen`, `juntar_tanda`, `cerrar_barrido`) |
| [`data/`](data/) | CSV procesados (VM, nativo, demo), [diccionario de columnas](data/README.md) y logs recortados de ejemplo |
| [`ml/`](ml/) | Armado del dataset, entrenamiento de los 6 modelos, figuras resumen y [`ml2/`](ml/ml2/) (reales + gemelo) |
| [`gemelo/`](gemelo/) | Gemelo digital del handover A3 y su validación contra las corridas reales |
| [`drivetest/`](drivetest/) | Drive test G-NetTrack curado (7 recorridos, 733 cambios de celda), sin coordenadas GPS |
| [`controlador/`](controlador/) | Controlador MRO (agente) y su validación en srsRAN (fases 4 y 4B) |
| [`web/`](web/) | Predictor de handover MRO: demo en vivo, replay, predictor, arquitectura, dashboard y endpoint del controlador |
| [`usrp/`](usrp/) | Sesión con el USRP B200 en el laboratorio (por cable) |
| [`docs/`](docs/) | Manuales, lecciones aprendidas y figuras |

## Inicio rápido

Sin el banco, solo con Python (ML, gemelo, controlador y predictor):

```bash
git clone git@github.com:ac25736-ship-it/mro-lte.git && cd mro-lte
python3 -m pip install --user -r requirements.txt
python3 ml/armar_dataset.py                 # data/vm → data/corridas_todas.csv (354 corridas)
python3 ml/entrenar_modelos.py              # tabla de los 6 modelos (~40 s)
python3 gemelo/validar.py --semillas 20     # gemelo vs. 411 corridas reales (~40 s)
(cd ml/ml2 && python3 final_ml2.py)         # modelo del controlador (~2 min, 44 MB)
python3 controlador/agente.py evaluar       # controlador evaluado en el gemelo (~30 s)
python3 web/servidor.py                     # http://localhost:8000 → /predictor y /dashboard
```

Con el banco instalado ([manual de instalación](docs/manual_instalacion.md)), un escenario S1 de prueba:

```bash
sudo python3 sweep/orquestador.py --modo s1 --perfil escalones --solo 2 --salida ~/prueba
# unos 3 min; en ~/prueba/bitacora.csv deben salir 8 handovers
```

## Documentación

- [Manual de instalación](docs/manual_instalacion.md): Ubuntu 22.04 nativo, UHD, srsRAN 4G, Open5GS, GNU Radio y Python.
- [Manual de usuario](docs/manual_usuario.md): escenarios, barridos, cierre, entrenamiento, web, controlador y problemas frecuentes.
- [Lecciones aprendidas](docs/lecciones_aprendidas.md).
- Cada carpeta tiene su propio README con detalles y resultados.

## Versiones

srsRAN 4G commit `bef8680` (versión 25.10.0 según el código, compilado con ZeroMQ y UHD) · UHD 4.1.0.5 · GNU Radio 3.10.1.1 ·
Open5GS 2.8.0 · MongoDB 8.0 · Ubuntu 22.04.5 · Python 3.10 · scikit-learn 1.7.2 · numpy 1.26.4 · pandas 2.3.3.

## Licencia

[MIT](LICENSE). Hay dos excepciones: `banco/gnuradio/intra_enb.py` es código generado por GNU Radio Companion
y conserva su encabezado GPL-3.0, y `web/static/vendor/chart.umd.js` es Chart.js (MIT).
