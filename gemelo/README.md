# Gemelo digital del handover A3 (G11) · fase 3 · 21/11/2026

Simula solo lo que decide el handover en srsUE (commit bef8680), con los perfiles exactos de
`sweep/orquestador.py`. Una corrida tarda ~10–50 ms (el banco, 2–3 min).

```bash
cd gemelo                               # desde la raíz del repo
python3 gemelo.py                      # prueba rápida (demo nativa: 8 / 1 / 0 / 1 / 0 / 0 HO)
python3 validar.py --semillas 20       # compara con las 411 corridas reales (~1 min con 8 procesos)
python3 analizar_log.py RUN/escenario/ue.log.gz     # intervalos RRC y rachas A3 de un log real
python3 retraso_a3.py web/runs/<run>  (logs locales) # retraso de la condición A3 tras el escalón
```

## Modelo
| Pieza | Valor | Fuente |
|---|---|---|
| Margen | 0,907 · 20·log10(g_vec/g_serv) | §14.3 del informe (5,46 / 6,02) |
| Ruido de canal | AR(1) σ 0,02 dB, τ 250 ms; compresión extra U(0, 2 %) | margen medido p10–p90 = 5,45–5,49 dB |
| Evaluaciones RRC | lognormal, mediana = `periodo_rrc_ms`, σ = ln(p90/p50)/1,2816 | `carga_escenarios.csv`; nativo σ = 0,36 (medido en ue.log) |
| TTT | contador de evaluaciones, se reinicia si falla la entrada; dispara si > TTT | `rrc_meas.cc:1611-1628` |
| Entrada A3 | Mn − Ms > a3 + hys | `rrc_meas.cc` |
| Filtro L3 | a = 0,5 (fc4) por muestra | `rrc_meas.cc:68`, `:1535` |
| Muestras de la vecina | cada 0,2 s + **170 × periodo RRC** (19 ms → ~3,4 s) | **medido** en la demo nativa (abajo) |
| Duración HO | VM 218 ms, nativo 60 ms | informe / RESULTADO_INTRA_NATIVO |

### Hallazgo nuevo: bajo carga, la vecina se mide mucho más lento
`retraso_a3.py` sobre los ue.log de la demo nativa (escalón A→B de 1 s, umbral 3 dB):

| RRC p50 | retraso hasta enter_condition=1 | ventana con la condición cumplida (meseta 10,2 s) |
|---|---|---|
| 1,06 ms | 0,7 s (= cruce en la rampa) | 11,5 s |
| ~19 ms | 3,1–6,5 s | 5,5–9,3 s |
| ~24 ms | ~6,5 s | ~5,6 s |
| ~49 ms | 8,2–10,5 s o nunca | 2–4,7 s |

Por eso con 19 ms y TTT 480 (9,1 s de TTT efectivo < 10 s de meseta) **no** hay HO: no es solo el TTT
estirado, la ventana útil también se acorta. Este parámetro, medido en el nativo, subió también el acuerdo con la VM
(tanda 1 de 82 % a 90 %), así que no es un ajuste solo al nativo.

## Validación (`resultados/resumen_validacion.json`, 20 semillas, mayoría)
Semillas deterministas (crc32) desde el 21/11 noche; antes salían de `hash()` y variaban ±1 corrida (se había informado 95,4 % / 92,0 %).
| Fuente | n | acuerdo `hubo_ho` | nº de HO exacto |
|---|---|---|---|
| nat_demo (S1, cgroup) | 41 | 100 % | 100 % |
| nat_intra | 16 | 100 % | 100 % |
| vm_rampa_limpia | 96 | 100 % | 100 % |
| vm_tanda1 (cargada) | 96 | 88,5 % | 70,8 % |
| vm_tanda2 (escalones) | 162 | 85,2 % | 80,2 % |
| **Con carga medida (p90 en VM, o nativo)** | **345** | **95,1 %** ✅ criterio ≥ 95 % | |
| Todas | 411 | 91,5 % | 85,4 % |
| Mismo subconjunto que el RF (VM, umbral < 5,46) | 318 | 90,3 % (RF en CV: 88,9 %) | |

Límites (decirlos en el informe):
- Las 66 corridas de la tanda 2 sin p90 (sobre todo `barrido_esc_mixto`, noche del 26/10) solo dan 74 %: tienen
  mediana de RRC baja (2–5 ms) y aun así 0 HO, la carga venía en ráfagas que la mediana no ve. Sin su ue.log no
  hay cómo reconstruirla. Ya estaban marcadas como anómalas.
- Las corridas que quedan mal con carga medida están en el borde (umbral 5 dB con 0,46 dB de holgura, o
  P(HO) del gemelo entre 0,2 y 0,8): ruido del banco de corrida a corrida.
- La dispersión del RRC se modela iid; la carga real de la VM tiene colas más pesadas (media real ≈ 1,5× la lognormal).
- Es un modelo de nuestro modelo: lo que se concluya con él se confirma con unas pocas corridas reales (fase 4).

## Fase 4 · datos generados (21/11/2026)
```bash
python3 generar.py sintetico --n 20000 --procesos 10    # 78 s → datos/gemelo_sintetico.csv
python3 generar.py traza --por-traza 40 --procesos 10   # 15 s → datos/gemelo_traza.csv + datos/trazas_usadas.csv
```
- **Sintético (20 000):** rampa / escalones / oscilante × velocidad × a3 0,5–5 dB × hys 0–2,5 dB × TTT de 36.331
  (40–1024 ms) × RRC p50 log-uniforme 1–83 ms × régimen de carga (`nativo` σ 0,36 / `vm` σ ≈ 1,3).
- **Traza (12 200):** 305 ventanas del drive test (intrafrecuencia, ≤ 30 % de huecos; de 733) × 40 configuraciones.
  Margen = celda destino − origen según `ecgi` (supuesto: la vecina más fuerte es la otra celda del par).
  `t_primer_ho_s` es relativo al cambio real del teléfono.
- Columnas: configuración, `periodo_rrc_ms`, `sigma_ln`, `regimen`, `ttt_ef_s`, features de margen
  (`margen_max_db`, `margen_std_db`, `t_sobre_umbral_s`, `racha_sobre_umbral_s`, `cruces_umbral`) y etiquetas
  (`n_ho`, `hubo_ho`, `n_pp` ≤ 5 s, `t_primer_ho_s`, `clase_mro` con la regla de la demo).

**Prueba de transferencia gemelo → banco:** RF de la demo (mismas 5 features) entrenado **solo** con el gemelo
(rampa + escalones, régimen vm, 7 502 corridas) y evaluado en las 318 corridas reales de la VM:
accuracy **88,7 %**, AUC 0,898 (RF con datos reales en CV: 88,9 % / 0,968). El gemelo sirve como fuente de datos;
el AUC más bajo indica que la probabilidad no está tan bien calibrada como el corte.

**Observación del drive test (no afirmar como dato del operador):** sin carga, con a3 1 dB / TTT 128 el gemelo
traspasa ~10 s antes que el teléfono y con ping-pong (n_ho medio 2,3); con 3 dB / 480 ms la mediana del primer HO
queda a −2,2 s del cambio real y con 4 dB / 1024 ms a −0,9 s. El comportamiento real se parece más a umbrales de
3–4 dB con TTT largo. Limitado por 1 muestra/s y vecina sin PCI.

## Calibración con las 92 corridas srsRAN nativas con cgroup (fase 4 + 4 B, 21/11 noche)
```bash
python3 medir_muestras.py          # periodo real de las muestras servidora/vecina → resultados/muestras_cgroup.csv
python3 medir_retraso.py           # latencia de las muestras → resultados/retraso_medidas.csv
python3 calibrar_cgroup.py         # 4 modelos de RRC × vecina_por_rrc → resultados/calib_cgroup.csv (3 min)
python3 calibrar_cgroup.py --retrasos   # modelos con latencia → resultados/calib_retrasos.csv
```
**Lo medido en los ue.log (nuevo, para el informe):**

| carga (RRC p50) | intervalo RRC | muestra servidora | muestra vecina | latencia vecina | latencia servidora |
|---|---|---|---|---|---|
| ninguna (1,06 ms) | 1 ms | 0,02 s | 0,21 s | 0 s | 0 s |
| media (24,3 ms) | 27 % ráfagas ~1 ms, 60 % 1×, 9 % 2× el periodo del cgroup | 0,42 s | 4,2 s | **1,55 s** | 0,35 s |
| alta (49,4 ms) | ídem con 50 ms | 0,90 s | 9,0 s | **3,45 s** | 0,75 s |

- El periodo de la vecina del modelo (0,2 + 170 × p50 → 4,3 / 8,6 s) coincide con lo medido (4,2 / 9,0 s).
- Con carga la vecina llega **vieja**: el RSRP informado corresponde a la señal de hace ≈ 68 × p50 (ajuste con error
  0,2 dB, igual en rampa, escalones, oscilante y traza). Con escalones rápidos la vecina queda en contrafase.
- Se agregaron al gemelo `rrc_iv_ms`/`rrc_bloque` (remuestrear intervalos medidos) y `lat_vecina_por_rrc`,
  `serv_por_rrc`, `lat_serv_por_rrc` (Params). **Por defecto 0: el gemelo por defecto no cambió** (verificado).

**Resultado de la calibración:** ninguna variante mejora de forma robusta. En las 57 corridas con carga, el acuerdo
¿hubo HO? se mueve entre 87 y 95 % según el modelo y la mitad, sin patrón; los modelos con latencia medida dan el
mismo acuerdo (91 %) y un Brier algo peor (0,10 vs 0,09). `vecina_por_rrc` 140 iba algo mejor en las 92 pero peor en
las 411 (94,8 vs 95,1 %): se queda 170. Diagnóstico de los fallos con carga: HO esperados 27,6 vs 24 reales; fallos
esperados por azar (fase de la muestra de la vecina) 5,2 vs 7 observados; sesgo optimista en la banda
P(HO) 0,6–0,9 (predice 0,79, el banco da 0,45 en 11 corridas). Es decir: buena parte es azar irreducible del banco y
queda un sesgo optimista en casos límite con perfil rápido/oscilante y carga, que la física medida no explica.

## En el repositorio
- Rutas: `validar.py` lee `data/` (variable `G11_DATOS`), `generar.py` lee `drivetest/curados` (`G11_DRIVETEST`).
- `calibrar_cgroup.py`, `medir_muestras.py` y `medir_retraso.py` necesitan los `ue.log.gz` de las 92 corridas de
  fase 4/4B, que no se publican por tamaño. Apuntar `G11_FASES` a la carpeta que tenga `fase4/runs` y `fase4b/runs`.
  Sus resultados sí están en `resultados/` (`calib_cgroup.csv`, `muestras_cgroup.csv`, `retraso_medidas.csv`).
- `datos/gemelo_sintetico.csv` (20 000) y `datos/gemelo_traza.csv` (12 200) son las corridas del gemelo que usa
  `ml/ml2`; se regeneran con `python3 generar.py sintetico` y `python3 generar.py traza --por-traza 40` (verificado: sale idéntico).
