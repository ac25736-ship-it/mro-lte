# Siguientes pasos · G11 (desde 21/11/2026)

Plan acordado: **(1) meter los datos del drive test → (2) afinar el modelo → (3) generar datos nuevos por
una de dos rutas (gemelo digital en Python o srsRAN) → (4) agente que ajusta parámetros según la predicción.**

Lo que dice "verificado" está medido en el banco. Lo que dice "por verificar" es una propuesta y hay
que comprobarlo antes de afirmarlo en el informe.

---

## 1. Drive test: qué aporta y cómo encaja

**Hecho (21/11):** el formato es G-NetTrack (CSV `;`, 1 muestra/s). Los datos crudos, los curados, el script
`drivetest/limpiar.py` y los hallazgos (KPIs, propagación Bitel, limitaciones) están en `drivetest/README.md`.
Ojo: G-NetTrack no da el PCI de la vecina ni el estado RRC, así que un cambio de celda no siempre es un HO.

Importante: **el drive test no alimenta directamente al modelo actual.** Las features del modelo son
configuración de red (`umbral_db`, `log2_ttt`) + perfil y velocidad del banco + `periodo_rrc_ms`.
Un teléfono real no da el intervalo del RRC ni sabemos la A3/TTT del operador (a veces sí sale en
los mensajes RRC si la app los decodifica: buscar `reportConfig` / `measConfig`).

Para qué sirve, ordenado por valor:

1. **Trazas reales de margen** `margen(t) = RSRP_vecina − RSRP_servidora`. Son el "movimiento" real que
   hoy reemplazamos con rampas y escalones sintéticos. Se pueden reproducir en el gemelo o en srsRAN (§3).
2. **Estadística realista**: velocidad, fading (desviación del margen), cuánto dura el borde de celda.
   De ahí salen perfiles nuevos y features nuevas.
3. **Validación**: si el drive test trae eventos de HO, se compara contra lo que predice el gemelo con
   los parámetros del operador (si se conocen).

Primer paso concreto (**ya hecho**, ver `drivetest/curados/recorridos/`): script `drivetest/limpiar.py` que lleve el archivo a un CSV estándar:

```
t_s, lat, lon, vel_kmh, pci_serv, rsrp_serv_dbm, rsrq_serv_db, pci_vec, rsrp_vec_dbm, evento_ho (0/1)
```

y de ahí `margen_db` por muestra, segmentado en "pasadas por borde de celda" (ventanas alrededor de
cada cruce de margen = 0 o de cada HO).

## 2. Afinar el modelo

Un Random Forest no se "fine-tunea" como una red: **se reentrena con los datos juntos**. Propuesta:

- Partir de `codigo/ml/entrenar.py` (reproduce 88,9 % / 0,968; si no lo reproduce, no guarda).
- Agregar columna `fuente` (vm, nativo, gemelo, srsran_traza, drivetest…) y usar **validación por grupos**
  (`GroupKFold` por fuente o por escenario) para no inflar la accuracy con corridas casi repetidas.
- Features nuevas candidatas, sacadas de la traza de margen: tiempo sobre el umbral, margen máximo,
  desviación del margen, número de cruces; y `ttt_ef_s = ttt_ms × periodo_rrc_ms / 1000` (ya existe en
  `corridas_todas.csv`, es el hallazgo central).
- Etiquetas: hoy es binaria `hubo_ho`. Para el agente conviene la **clase MRO** (correcto / tardío /
  prematuro / ping-pong, ya está en `datos/historial_corridas.csv` para la demo) o el número de HO.
- Mantener el aviso de dominio: `modelo_meta.json → rango`. El RRC nativo 1,07 ms está fuera del rango (1,87–83).

## 3. Datos nuevos: dos rutas

### Ruta A · Gemelo digital en Python

Simular solo lo que decide el handover, con la lógica de srsUE:

```
para cada evaluación del RRC (cada periodo_rrc_ms):
    rsrp_filtrado = filtro L3 (5.5.3.2, rrc_meas.cc:68) sobre la muestra
    entra A3 si  vecina − servidora > a3_offset + hysteresis
    contador TTT en EVALUACIONES (nof_tti_enter, rrc_meas.cc:1625), no en ms
    si el contador cubre el TTT → measurementReport → HO (con la duración medida: ~60 ms nativo)
```

Entradas: traza de margen (perfiles rampa/escalones de §9.3 del informe, o trazas del drive test),
`a3`, `hys`, `ttt`, `periodo_rrc_ms`, ruido de medición.

- **Condición antes de usarlo para nada:** que reproduzca las 354 corridas de la VM y las 16 del nativo
  (mismo `hubo_ho` y número de HO parecido). Si no llega a ~95 % de acuerdo, no sirve como fuente de datos.
  Calibrar con el margen medido (5,46 dB en A→B, no los 6,02 nominales) y el ruido de `dataset_rsrp.csv`.
- Ventajas: miles de corridas en minutos, cualquier parámetro, ideal para entrenar el agente (es su "entorno").
- Riesgo: es un modelo de nuestro modelo. Lo que salga se tiene que confirmar con unas pocas corridas reales.

### Ruta B · srsRAN (banco real, ZeroMQ)

Reusar `codigo/sweep/orquestador.py` y agregar un perfil `traza`: lee la traza de margen del drive test y la
convierte en ganancias del broker (`margen = 20·log10(g_destino/g_servidora)`, mismo XML-RPC :8080 que usan
rampa y escalones). Lo demás (rr.conf con A3/hys/TTT, parse_ho, medir_carga) ya está hecho.

- Ventajas: datos reales del stack, misma tubería que las 354 corridas.
- Costo: ~2–4 min por corrida, y en la VM el RRC lo mete el hipervisor (condiciones de §3.4 de NOTAS.md).
- Rango útil: el broker escala amplitudes; revisar que la servidora nunca baje tanto que se pierda la vecina
  (en la rampa se dejó mínimo 0,35).

**Recomendación:** hacer A primero (rápido, sirve para el agente), validarlo contra los datos que ya
tenemos, y usar B para confirmar con un subconjunto (por ejemplo, 16–32 trazas del drive test).
Si el tiempo alcanza para una sola, la B da datos más defendibles en la sustentación.

## 4. Agente que actúa sobre la red

Lazo cerrado tipo MRO (self-organizing network):

```
observar (RRC, margen reciente, velocidad, HO previos)
   → predecir con el modelo P(HO) / clase MRO para cada configuración candidata
   → elegir (a3, hys, ttt) de una rejilla permitida que maximice "HO correcto" y penalice tardío/ping-pong
   → aplicar → medir → registrar → (reentrenar)
```

- Ya tenemos la prueba de concepto manual: con carga media, pasar TTT 480 → 128 sube P de 27 % a 76 % y
  recupera el HO (preset "Política ML · media"). Con carga alta ni así alcanza (54 %, 0 HO): el agente
  tiene que saber decir "no hay configuración buena".
- Acciones permitidas: solo la rejilla ya medida (a3 1–4 dB, hys 0–2 dB, TTT 128/256/480/1024 ms).
  Cambios acotados por paso y vuelta a la configuración por defecto si algo falla.
- **Cómo se aplica en srsRAN (por verificar):** hasta donde sabemos, srsENB lee `rr.conf` al arrancar y no
  cambia el `measConfig` en caliente, así que el agente actuaría **entre corridas** (reescribe rr.conf y
  reinicia el eNB, que es lo que ya hace el orquestador). Revisar en el código de srsENB si hay forma de
  reconfigurar en caliente antes de prometerlo.
- En el gemelo (Ruta A) puede actuar en cada paso: ahí se entrena/evalúa la política; luego se prueban
  unas pocas decisiones en el banco real.
- Primero una política simple (búsqueda sobre la rejilla con el modelo como predictor); RL solo si sobra tiempo.
  Si se usa un LLM como "agente", que solo proponga y que la acción la valide código con los límites de arriba.

## 5. Orden sugerido

1. Comprobación del paquete (NOTAS.md §4).
2. Limpiar el drive test a CSV estándar y graficar margen(t) por pasada.
3. Gemelo: reproducir las 354 + 16 corridas existentes.
4. Generar datos (gemelo y/o srsRAN con perfil `traza`) y reentrenar con validación por grupos.
5. Agente sobre el gemelo → unas corridas reales de confirmación → números para el informe.
