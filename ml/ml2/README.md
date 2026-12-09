# ML2 · reentrenar con datos reales + gemelo (fase 5, 21/11/2026)

```bash
cd ml/ml2                  # desde la raíz del repo
python3 entrenar_ml2.py    # experimentos E0–E6 → resultados/experimentos.csv, deja_fuente_fuera.csv (~4 min)
python3 pesos_gemelo.py    # peso del gemelo α → resultados/pesos_gemelo.csv
python3 mro_fuera.py       # clase MRO dejando una fuente fuera → resultados/mro_deja_fuente_fuera.csv
python3 final_ml2.py       # modelos finales (α = 0,25) → modelo_ml2_{hubo,mro}.joblib + modelo_ml2_meta.json
```
El modelo de la demo (`web/modelo_rf.joblib`) **no se tocó**.

## Datos
- **Reales (411):** VM tanda1 96 + tanda2 162 + rampa_limpia 96, nativo intra 16, demo nativa 41
  (cargados con `gemelo/validar.py`).
- **Gemelo (32 200):** 20 000 sintéticas + 12 200 con trazas del drive test (`gemelo/datos`).
- **Features `fisica`:** umbral_db, log2_ttt, periodo_rrc_ms, ttt_ef_s, margen_max_db, margen_std_db,
  t_sobre_umbral_s, racha_sobre_umbral_s, cruces_umbral. En las corridas reales las de margen salen del perfil
  conocido. No usan `vel`/`escalones`, así que sirven igual para trazas del drive test.
- **Validación:** StratifiedGroupKFold 5 × 5, grupo = escenario (la misma configuración repetida en dos tandas no
  cae en train y test a la vez). El gemelo solo entra al train; **siempre se evalúa sobre corridas reales**.

## Resultados · ¿hubo handover?
| Experimento | Test | Accuracy | AUC |
|---|---|---|---|
| E0 RF de la demo (5 features), solo reales | VM 318 | 88,8 % ± 5,0 | 0,967 |
| E1 features `fisica`, solo reales | VM 318 | 88,8 % ± 4,0 | 0,965 |
| E2 **solo gemelo** → reales | VM 318 | 88,4–88,7 % | 0,88–0,89 |
| E4 `fisica`, solo reales | reales 411 | 90,8 % ± 3,1 | 0,972 |
| **Reales + gemelo α = 0,25** | reales 411 | **91,1 %** | 0,954 |
| E5 nativo (RRC 1,06 ms, fuera del rango VM) | nativo 57 | 98,7 % → 100 % con gemelo | 1,000 |

Dejando **una fuente entera fuera** (lo que pasa al llevar el modelo a condiciones nuevas):

| Fuente fuera | solo reales | reales + gemelo α = 0,25 |
|---|---|---|
| vm_rampa_limpia | 92,7 % | **100 %** |
| vm_tanda1 | 79,2 % | **83,3 %** |
| vm_tanda2 | 80,9 % | **88,3 %** |
| nat_demo / nat_intra | 100 % / 100 % | 100 % / 100 % |
| **media VM** | 84,2 % | **90,5 %** |

Peso del gemelo (`pesos_gemelo.csv`): con α ≥ 0,1 ya se gana la generalización; sin peso (32 200 contra ~300 reales)
el gemelo domina y baja el AUC a 0,92. El AUC con reales baja un poco (0,972 → 0,954) porque las
probabilidades del gemelo están menos calibradas: el corte es igual de bueno, la probabilidad es algo más gruesa.

## Resultados · clase MRO
Clases (misma regla en gemelo y reales, taxonomía del banco §15.6):
`correcto` · `ping-pong` (vuelta sin que la otra celda llegue a ser ≥ 3 dB mejor: escalones 2,75 dB) ·
`incompleto` (una celda ≥ 3 dB mejor durante ≥ 2 s y no se traspasa: rampa con 1 HO) · `tardío` (0 HO con el
margen sobre el umbral) · `fallido` (0 HO, nunca sobre el umbral).
La regla de la demo ("> 1 HO = ping-pong") solo vale para escalones; en la rampa, 2 HO es ida y vuelta correcta.

| | solo reales | reales + gemelo α = 0,25 |
|---|---|---|
| CV por grupos: accuracy / balanced | 89,4 % / 88,2 % | 86,2 % / 90,3 % |
| Fuente fuera (media): accuracy / balanced | 82,4 % / 70,7 % | **85,2 % / 88,6 %** |

Sin el gemelo, al dejar fuera una tanda el modelo predice casi todo "correcto" (balanced 43–61 %). Con el gemelo
reconoce ping-pong e incompleto en tandas que no vio. Errores que quedan (`mro_confusion_alfa025.csv`): sobre todo
corridas reales `tardío` (0 HO) predichas con HO, que son en buena parte las de carga en ráfagas de la tanda 2.

## Importancia (modelo final ¿hubo HO?, Gini)
ttt_ef_s 0,38 · periodo_rrc_ms 0,25 · racha_sobre_umbral_s 0,11 · t_sobre_umbral_s 0,08 · log2_ttt 0,06 ·
cruces 0,05 · umbral 0,05 · margen std/max 0,02. **El hallazgo central se mantiene:** el TTT efectivo
(TTT × periodo RRC) es lo que más decide. Ahora el modelo además sabe cuánto tiempo deja el movimiento.

## Modelo para el agente (fase 6)
`modelo_ml2_hubo.joblib` (P de HO) y `modelo_ml2_mro.joblib` (P por clase), features `fisica`, rango RRC 1–83 ms
(ya incluye el nativo 1,06 ms). Las features de margen exigen conocer o estimar el perfil de margen: en el agente
salen del margen reciente observado (o de la traza / del perfil del banco).
Versiones: sklearn 1.7.2, numpy 1.26.4 (`modelo_ml2_meta.json`).

**En el repositorio:** los `.joblib` (25 y 44 MB) no se suben; `python3 final_ml2.py` los regenera (unos minutos).
