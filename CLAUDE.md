# Proyecto: MRO con ML en LTE (Grupo 11, Comunicaciones Móviles, UNMSM 2026-II)

Red LTE multicelda emulada (srsRAN 4G 23.11 + ZeroMQ + broker GNU Radio + Open5GS) para optimizar
los parámetros del evento A3 (offset, hys, TTT) con ML. Caso de aplicación: corredores de transporte.

## Compromiso con el docente (condición para exonerar el examen final)
Se presenta el resultado tal como se planteó en el E1. Lo que hay que demostrar sí o sí:
- **La configuración propuesta por el ML reduce HOF y ping-pong frente a la configuración por defecto
  de srsENB** (a3_offset 6 dB, hys 0 dB, TTT 480 ms), en trayectorias NO vistas.
- La MRO por reglas (Saad et al., 2022) debe estar implementada y medida, pero solo se compromete
  la comparación, no superarla (objetivo específico 5; riesgo R4).
- Los resultados finales deben salir de corridas en srsRAN. El modelo numérico del E2
  (TR 36.814, 3840 filas) solo sirve como pre-exploración/pre-entrenamiento y se rotula como tal.

## Plazo
Prototipo funcional en **S12 (9–15 nov 2026)**.
- S10 (26 oct–1 nov): broker con 2 celdas intra-eNB, trayectorias por XML-RPC, primer HO, parser de KPI. E3.
  Control jueves 29: si el broker no hace HO → 2 celdas en un solo srsENB con ganancias por celda.
- S11 (2–8 nov): barrido 64 combinaciones × 3 velocidades × semillas (1 por noche; 2 laptops en paralelo).
  Pipeline de ML probado con datos numéricos; MRO por reglas implementada. Control viernes 6: ≥1 semilla completa.
- S12: entrenamiento, tabla por velocidad, validación pareada, demo en bucle cerrado (ML → rr.conf → corrida).
El HO por S1 (Open5GS) avanza en paralelo y no bloquea el resultado del ML.

## Diseño experimental
- offset ∈ {0,2,4,6} dB · hys ∈ {0,1,2,3} dB · TTT ∈ {128,256,480,640} ms (64 combinaciones)
- Velocidades: 3, 30 y 60 km/h. Trayectorias en TIEMPO REAL (no comprimir: el TTT es en ms absolutos);
  recortar la distancia a la zona de borde: peatón ~200 m, auto ~400 m, Metro ~600 m (≈8 h por semilla).
- Costo fijado ANTES de medir: J = HOF + w·PP (w = 0,5). No cambiarlo tras ver resultados.
- Comparación pareada: default, reglas y ML con la misma semilla y trayectoria; prueba de Wilcoxon.
- Validación: semillas reservadas + una velocidad no vista (p. ej. 45 u 80 km/h).
- Argumentos del ML más allá de la grilla: generaliza a condiciones no medidas; con 50 % de las
  combinaciones predice J del resto y elige una configuración casi óptima.
- Indicadores: tasa de HOF, tasa de PP, HO por km, tiempo de interrupción, throughput en la ventana del HO.

## Definiciones operativas de KPI (desde logs de srsUE/srsENB)
- HO tardío: RLF (expiración de T310) sin HO previo.
- HO prematuro: RLF dentro de 1 s después de un HO.
- Ping-pong: regreso a la celda anterior en < 1 s.
- Si el UE no se recupera: registrar como HOF, cerrar la corrida y reiniciar (las fallas son datos).

## Realismo del modelo de canal (aplicar ANTES del barrido de S11)
1. Sombreado TR 36.814 macro: σ = 8 dB, decorrelación espacial ~50 m (Gudmundson), correlación 0,5 entre sitios.
2. RLF por SINR (Qout ≈ −8 dB, Qin ≈ −6 dB, N310/T310 = 1000 ms), no por umbral de RSRP.
3. Interferencia co-canal: verificar que las celdas del broker usen el mismo EARFCN y se sumen.
4. Perfil de velocidad con aceleración, frenado y paradas (estaciones / semáforos).
5. Corrección de frecuencia a 2680 MHz (≈ +2,5 dB respecto a la fórmula a 2 GHz).
Limitación a declarar: el emulador de srsUE aplica el mismo fading a todas las celdas.
Validación externa: medición pasiva con Android (solo LTE, GPS activo) en Metro L1 / Metropolitano (60 km/h)
y Corredor Rojo (30 km/h): HO/km, σ de RSRP y perfil de velocidad. Solo para validar, no para entrenar.

## Riesgo R1 (RF real)
No aplica al alcance comprometido (E1 excluye RF real). El USRP se usa solo para validar una celda
(espectro, attach conducido, BLER vs. atenuación) y calibrar el canal emulado. El barrido sigue en ZMQ.

## Entorno
Ubuntu 22.04 (laptops del grupo); el E2 se probó en Ubuntu 24.04 (GCC 13: quitar -Werror en CMakeLists).
Scripts existentes del E2: run_test.sh (EPC+eNB+UE, ping, iperf3, CSV por segundo) y sweep.sh.
