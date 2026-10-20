# Parches sobre srsRAN 4G 23.11 (aplicados por scripts/build_srsran.sh)

| Parche | Motivo |
|---|---|
| `srsue_neighbour_timeout.patch` | `neighbour_timeout_ms` 5000 → 400 ms en `srsue/hdr/stack/rrc/rrc_cell.h`. srsUE conservaba hasta 5 s la última RSRP de una vecina que ya no detecta y la comparaba con la servidora actualizada (falso A3 → HO a una celda 16 dB más débil → fallo por T304). 400 ms = 2 periodos de medición intrafrecuencia (36.133, 200 ms). En nuestros logs, srsUE mide las vecinas detectables cada 210 ms (p90 = 212 ms); solo el 2 % de los intervalos supera 400 ms. Decisión del usuario, Fase 5. |
