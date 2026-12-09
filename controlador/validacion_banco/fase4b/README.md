# Fase 4 B · srsRAN nativo con los perfiles del banco (21/11/2026)

```bash
cd controlador/validacion_banco/fase4b
python3 preparar_b.py   # plan.csv: 27 contextos × (srsRAN 3/0/480, mejor fija 1/2/128, agente) → 72 corridas únicas
python3 correr_b.py     # 2 h 48 min (15:33 → 18:21), sudo -n; logs en gzip
python3 analizar_b.py   # resultados/comparacion.csv, politicas.csv, resumen.json (analizar_b.log)
```
Contextos: rampa (como tanda 1) / escalones / oscilante × lento / medio / rápido × carga ninguna (RRC 1,06 ms) /
media (24,4 ms) / alta (49,4 ms), carga aplicada desde el calentamiento hasta `detenido`.
Orquestador: `--cfgs` ahora también en los perfiles del banco, con `--velocidad` (respaldo
`orquestador_traza_bk.py` (no incluido en el repo); los listados de rampa / escalones / oscilante / traza no cambian).

## Banco vs gemelo (ganancias aplicadas + RRC medido, 20 semillas)
| | n | ¿hubo HO? | nº HO | clase MRO |
|---|---|---|---|---|
| sin carga | 25 | 100 % | 100 % | 100 % |
| media 24 ms | 22 | 86 % | 86 % | 77 % |
| alta 49 ms | 25 | 84 % | 72 % | 80 % |
| **total** | **72** | **90 %** | 86 % | 86 % |
Por perfil: escalones 95 %, rampa 92 %, oscilante 83 %. De los 7 fallos de ¿hubo HO?, 6 son el gemelo prediciendo
HO donde el banco no traspasó, casi todos con perfil rápido u oscilante y carga. Con la cuota del cgroup el
intervalo RRC es bimodal (p90 ≈ 2 × p50: 24/48 ms, 49/99 ms) y el gemelo lo modela lognormal: subestima las
rachas largas y es optimista cuando la ventana útil es corta.

## Políticas en el banco real (27 contextos)
| | srsRAN 3/0/480 | mejor fija 1/2/128 | **agente** |
|---|---|---|---|
| correcto, total | 37 % | 52 % | **56 %** |
| correcto, sin carga | 100 % | 100 % | 100 % |
| correcto, media / alta | 11 % / 0 % | 33 % / 22 % | 33 % / **33 %** |
| algún HO con carga (media + alta) | 28 % | 56 % | **67 %** |
| por perfil: escalones / oscilante / rampa | 44 / 33 / 33 % | 89 / 33 / 33 % | 89 / **44** / 33 % |

Comparando contexto a contexto (correcto > incompleto > ping-pong > tardío/fallido): el agente **nunca queda peor**;
mejora a la mejor fija en 2 contextos (oscilante lento alta, rampa rápido alta) y a srsRAN en 7.
- Rampa con carga: ninguna política logra la vuelta (incompleto = solo la ida). Con TTT efectivo ≥ 3 s y la
  vecina medida cada 4–8 s, la meseta de 12 s no alcanza.
- Oscilante con carga media/alta: casi nada traspasa (semiperiodo 2–8 s vs vecina medida cada 4–8 s).
- Lo que el agente cambia con carga: hys 0–1 dB y TTT 128–160, para recuperar parte de la ventana.
