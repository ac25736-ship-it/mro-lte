# Handover intra-eNB en el banco nativo frente a la VM (18/11/2026, noche)

Barrido: `orquestador.py --modo intra --perfil escalones --ids 2,8,…,92`. Son los 16 escenarios del mini-barrido de la VM (8 pares a3/hys × TTT {128, 480}, velocidad media). Se corrió con srsEPC y **con Open5GS activo** en paralelo: usan direcciones distintas y no hubo conflictos. 16/16 `ok`, 45,4 min.

| id | umbral | TTT | nativo intra | VM intra | VM S1 | RRC nativo | RRC VM |
|---|---|---|---|---|---|---|---|
| 2 | 1 dB | 128 | 8 | 4 · 8 | 8 | 1,06 | 2,15 |
| 8 | 1 dB | 480 | 8 | 0 · 8 | 8 | 1,06 | 2,37 |
| 26 | 2 dB | 128 | 8 | 8 | 8 | 1,06 | 2,01 |
| 32 | 2 dB | 480 | 8 | 8 | 8 | 1,08 | 1,89 |
| 14, 50 | 3 dB | 128 | 1 · 1 | 1 · 1 | 1 · 1 | 1,06 | 2,2 |
| 20, 56 | 3 dB | 480 | 1 · 1 | 1 · 1 | 1 · 1 | 1,06 | 2,2–4,1 |
| 38, 74 | 4 dB | 128 | 1 · 1 | 1 · **0** | 1 · 1 | 1,06 | 2,1–2,7 |
| 44, 80 | 4 dB | 480 | 1 · 1 | 1 · 1 | 1 · 1 | 1,06 | 2,2–4,9 |
| 62 | 5 dB | 128 | 1 | 1 | 1 | 1,05 | 2,25 |
| 68 | 5 dB | 480 | 1 | 1 | 1 | 1,05 | 2,56 |
| 86, 92 | 6 dB | 128 / 480 | 0 · 0 | 0 · 0 | 0 · 0 | 1,06 | 2,0 |

- **Nativo intra = VM S1 en 16/16.** Frente a la VM intra, solo difieren las corridas que ya estaban marcadas como anómalas: la 74, y las corridas del barrido "mixto" de los ids 2 y 8, cuya repetición dio 8.
- Las fronteras MRO se reproducen igual: ping-pong con umbral ≤ 2 dB, 1 handover entre 3 y 5 dB, y ninguno con 6 dB, por encima del margen medido de 5,46 dB.
- El RRC del nativo es la mitad del de la VM (1,06 frente a ~2,2 ms) y es estable.

## Duración del handover (desde el inicio en la celda origen hasta la confirmación en la destino)

| | n | mediana | p25–p75 |
|---|---|---|---|
| Nativo intra | 42 | **60 ms** | 60–61 |
| Nativo S1, sin carga (corridas de la demo) | 53 | **59 ms** | 59–70 |
| VM intra | 41 | 218 ms | 179–242 |
| VM S1 | 42 | 360 ms | 316–410 |
| Nativo S1 con carga media | 8 | ~1,8 s | 1,5–1,9 s |

En el nativo, S1 e intra duran prácticamente lo mismo. Los +140 ms del S1 en la VM no venían de la señalización con el MME (que en la laptop va por loopback y es casi instantánea), sino de la virtualización. Con el UE cargado, el handover pasa de ~60 ms a ~1,8 s.

Archivos: `barrido/` (bitácora, dataset con una fila por handover, logs), `orq.log`, `referencia_vm.csv` y `comparacion.csv`.
