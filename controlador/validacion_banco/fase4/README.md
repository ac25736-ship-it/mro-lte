# Fase 4 · srsRAN nativo con perfil `traza` (21/11/2026)

```bash
cd controlador/validacion_banco/fase4
python3 preparar.py     # trazas/<evento>.csv (t_s,g0,g1) + plan.csv (configs: srsRAN, mejor fija, agente)
python3 correr.py       # 20 corridas, ~33 min (sudo -n: orquestador, g11-ue-carga, taskset, cpupower)
python3 analizar.py     # resultados/comparacion.csv, resumen.json (banco vs gemelo)
```
Orquestador: nuevo `--perfil traza --traza CSV --cfgs a3:hys:ttt,...` (unidades de rr.conf). Respaldo previo en
`orquestador_pre_traza_bk.py` (no incluido en el repo); los perfiles viejos listan igual.

**Trazas:** 3 ventanas del drive test (`caminando_claro_005` cruce limpio, `metropolitano_entel_218` ping-pong real
a 56 km/h, `caminando_claro_070` oscila cerca de 0 dB). Margen recortado a ±8 dB del banco → ganancias
(la que pierde ≥ 0,35). Línea de tiempo: calentamiento 20 s, 2 s al primer punto, 33 s de traza, 10 s de cola.
**Carga:** ninguna (RRC 1,06 ms) y media (cgroup 2000/25000, tras el attach → RRC p50 24,2 ms medido).

## Banco vs gemelo (gemelo con las ganancias aplicadas y el RRC medido, 20 semillas)
| | n | ¿hubo HO? | nº HO | clase MRO |
|---|---|---|---|---|
| sin carga | 10 | 100 % | 90 % | 90 % |
| carga media (24 ms) | 10 | 100 % | 100 % | 100 % |
| **total** | **20** | **100 %** | **95 %** | **95 %** |
Error mediano del instante del primer HO: 0,46 s. Único fallo: 070 con 1/2/128 sin carga (umbral 3 dB con la traza
llegando a ~3,6 dB: real 3 HO, gemelo 1).

**Artefacto detectado y corregido:** en 3 corridas con carga hubo un HO 0,3–1,1 s *después* de la marca `cierre`:
el runner retiraba la carga al cerrar y el UE, de vuelta a 1 ms, traspasaba al vuelo. `analizar.py` solo cuenta
HO antes del cierre y `correr.py` ahora mantiene la carga hasta `detenido`. (La demo retira la carga igual en el
cierre; sus HO se cuentan en el movimiento, así que no le afecta.)

## Políticas en el banco real (clase MRO real)
| carga · traza | srsRAN 3/0/480 | mejor fija 1/2/128 | agente |
|---|---|---|---|
| sin carga · 005 | correcto | correcto | correcto (1,5/2/320) |
| sin carga · 218 | correcto | correcto | correcto (1/2/160) |
| sin carga · 070 | incompleto | correcto | correcto (1/2/128) |
| media · 005 | tardío | tardío | tardío (1/2/128) |
| media · 218 | tardío | tardío | incompleto (1/0/128) |
| media · 070 | tardío | tardío | **correcto** (1/0/128) |
| **correcto** | 2/6 | 3/6 | **4/6** |
Con carga, el agente baja la histéresis a 0 y deja TTT 128: es lo único que traspasa con 24 ms de RRC. Muestra
chica (6 contextos): confirma la dirección del resultado del gemelo, no la magnitud.
