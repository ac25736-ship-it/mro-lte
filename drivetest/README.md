# Drive test G11 · datos curados y hallazgos

> **Privacidad (versión del repositorio):** los logs crudos de G-NetTrack (`crudos/`) **no se publican**,
> y en los curados se quitaron las columnas `lat`, `lon` y `gps_acc_m`. Son recorridos reales de los
> integrantes con fecha y hora. Las cifras de este README (distancias, % de GPS, cambios por km) se calcularon
> con las coordenadas y se mantienen tal cual. `limpiar.py` se deja como documentación del curado y necesita
> los crudos, que están en poder del grupo. Nada del gemelo ni del ML usa las coordenadas.

Agregado al paquete de traspaso el 21/11/2026. Todo lo de `curados/` se regenera desde `crudos/` con:

```bash
cd drivetest
python3 limpiar.py          # pandas + numpy; tarda segundos
```

Los números de este README salen de esa corrida (si cambias `limpiar.py`, vuelve a correrlo y actualiza).

## 1. Qué hay

```
crudos/gnettrack/            7 logs G-NetTrack (CSV ';', 1 muestra/s), sin tocar, solo renombrados
  caminando_claro.csv        Claro  · caminata Centro de Lima · 02/11 17:17 · 95 min
  caminando_bitel.csv        Bitel  · misma caminata, otro teléfono · 02/11 17:17 · 95 min
  bus_claro.csv              Claro  · bus · 13/11 08:01 · 34 min
  combi_claro.csv            Claro  · combi · 13/11 11:44 · 38 min
  bus_bitel.csv              Bitel  · bus · 13/11 19:05 · 106 min (GPS solo 69 %)
  metropolitano_entel.csv    Entel  · Metropolitano · 14/11 09:33 · 65 min
  taxi_entel.csv             Entel  · taxi · 14/11 03:07 · 23 min (red descargada)
crudos/cobertura_bitel/      del trabajo de cobertura del mismo curso (Bitel banda 66, 2100 MHz)
  bitel_b66_muestras_okumura.csv   5698 muestras 30/10 con d a la estación y TA
  enb_bitel_estimados.csv          10 eNB con posición estimada (lat/lon, residuo, PCIs)
  a10_paradas_distancia.csv        11 paradas: RSRP medido vs Hata (por TA y por distancia)
limpiar.py                   crudos → curados (documenta el formato G-NetTrack en el docstring)
curados/
  recorridos/<recorrido>.csv       formato estándar, una fila por segundo (columnas abajo)
  drivetest_todo.csv               los 7 juntos (columnas recorrido/operador/modo)
  eventos_cambio_celda.csv         1 fila por cambio de celda servidora (733 en total)
  trazas_margen_ventanas.csv       margen(t) ±15 s alrededor de cada cambio → perfil "traza"
  kpis_recorridos.csv              KPIs por recorrido (tabla §3)
  propagacion_bitel_b66.json       ajuste log-distancia, σ, decorrelación, ISD, Hata vs medido
  caminando_bitel_distancia_enb.csv  caminata Bitel con distancia a su eNB y residuo
```

Columnas de `recorridos/*.csv` (formato estándar acordado por el grupo):
`recorrido, operador, modo, timestamp, t_s, ~~lat, lon, gps_acc_m~~ (quitadas), tech, band, earfcn, tac, enb, cid,
pci_serv, rsrp_serv_dbm, rsrq_serv_db, sinr_db, rsrp_vec_dbm, pci_vec, n_vecinas_lte, datos_activos,
margen_db, vel_kmh, ecgi, evento_cambio, interfrec`.

## 2. Limitaciones (decirlas en el informe)

1. **Cambio de celda ≠ handover.** El log no trae estado RRC (`call_state` siempre IDLE). Muchos cambios son
   reselecciones en idle. `datos_activos_pm3s` (datos activos ±3 s del cambio) es el mejor indicio de modo
   conectado: Metropolitano 230/235, caminando Claro solo 31/95.
2. **Vecina sin PCI.** Solo viene el RSRP de la vecina más fuerte (`pci_vec` vacío). El margen A3 es aproximado
   y no se puede confirmar que el destino fuera esa vecina.
3. **1 muestra/s → no se puede estimar el TTT** (40–640 ms). Sí la histéresis+offset efectivos (margen antes del cambio).
4. **Cambios entre frecuencias** (columna `interfrec`): bus Bitel 65/97, combi 20/73. El modelo A3 intrafrecuencia
   del banco no los representa: filtrarlos o tratarlos aparte.
5. **SINR inválido en Claro** (2147483647 → NaN): solo 22–59 % válido. Bitel y Entel ≥ 95 %.
6. Tres operadores distintos: sirven como rangos realistas, no como el mismo escenario repetido.
7. Mensajes RRC (`measConfig`/`reportConfig`) no vienen: **no se conoce la A3/hys/TTT real del operador.**

## 3. KPIs por recorrido (`kpis_recorridos.csv`)

| Recorrido | km | v mediana / p90 (km/h) | RSRP med (dBm) | Cambios | Interfrec | Ping-pong ≤10 s | Cambios/km | Permanencia med (s) | Margen antes med (dB) |
|---|---|---|---|---|---|---|---|---|---|
| caminando_claro | 5,9 | 4,4 / 5 | −76 | 95 | 10 | 11,6 % | 16,0 | 33 | +1,0 |
| caminando_bitel | 6,3 | 4,4 / 6 | −87 | 109 | 22 | 19,3 % | 17,3 | 30 | 0,0 |
| bus_claro | 4,2 | 2,3 / 23 | −88 | 47 | 6 | 12,8 % | 11,2 | 21 | +2,0 |
| combi_claro | 8,0 | 7,1 / 33 | −86 | 73 | 20 | 11,0 % | 9,1 | 12 | +2,5 |
| bus_bitel | ≥7,5* | 0 / 22 | −107 | 97 | 65 | 6,2 % | ~13 | 42 | −1,0 |
| metropolitano_entel | 23,6 | 17,5 / 54 | −88 | 235 | 39 | 23,0 % | 10,0 | 6 | +1,0 |
| taxi_entel | 10,9 | 33,7 / 54 | −90 | 77 | 10 | 22,1 % | 7,1 | 10 | −1,0 |

*bus_bitel: GPS 69 %, distancia subestimada; 22 % de muestras con RSRP < −110 dBm (único con cobertura mala).
Taxi a las 3 a. m.: SINR mediano 11 dB (el resto 1–6 dB).

## 4. Propagación Bitel B66 (`propagacion_bitel_b66.json`)

| Conjunto | N | Ajuste | n | σ |
|---|---|---|---|---|
| Okumura 30/10 | 5698 | RSRP = −37,6 − 20,5·log10(d) | 2,05 | 9,5 dB |
| Caminando Bitel 02/11 | 5078 | RSRP = −39,6 − 19,7·log10(d) | 1,97 | 10,0 dB |

- Dos días distintos, mismo resultado (±2 dB, ±0,1 en n): validación cruzada.
- Decorrelación del shadowing (autocorrelación < 1/e): **~65 m** (0,51 a 50 m).
- eNB vecino más cercano: 238–466 m, mediana ~290 m (macro urbana densa).
- Hata subestima el RSRP en las paradas: error medio +7,4 dB (σ 7,2). Usar el log-distancia ajustado.
- n ≈ 2 es bajo para urbano: rango corto (50–670 m) y sin patrón de antena por sector (queda dentro de σ).

## 5. Cómo encaja con el resto (ver [`../gemelo/README.md`](../gemelo/README.md))

- **No entra directo al RF actual** (sus features son A3/hys/TTT/RRC del banco). Sirve para:
  1. Perfil `traza` del orquestador o del gemelo: `trazas_margen_ventanas.csv` (margen real alrededor de cada cambio).
  2. Parámetros del canal del gemelo: log-distancia, σ = 10 dB, 65 m de decorrelación, ISD ~290 m.
  3. Objetivos de calibración de la línea base: cambios/km, % ping-pong, permanencia y margen antes del cambio
     por escenario de velocidad (caminando ~5, bus/combi 7–33, Metropolitano/taxi hasta 54 km/h).
- Sugerencia: calibrar con **metropolitano_entel** (casi todo con datos activos, 23,6 km) y validar con
  **taxi_entel** (mismo operador, otro recorrido); caminando_bitel para baja velocidad (y es el único con geometría real).

## 6. Estimación de tiempo si se generan datos con srsRAN (ruta B)

~2 min por corrida (cruce de ~300 m + ~30 s de arranque/attach). Malla 7 hys × 6 TTT × 5 vel × 5 semillas =
1050 corridas ≈ 35 h con una instancia, ≈ 18 h con dos en paralelo (8 GB RAM: dos es lo seguro).
**Por verificar con un piloto de ~20 corridas.** El perfil de ganancia debe avanzar por muestras procesadas,
no por reloj de pared (si la CPU se satura, ZMQ va más lento y la velocidad simulada se distorsiona).
