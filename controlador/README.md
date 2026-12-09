# Controlador MRO en lazo cerrado

El controlador elige la configuración A3 (offset, histéresis, TTT) **entre corridas** a partir de lo que observó
en la corrida anterior. srsENB no permite cambiar `measConfig` en caliente (ver abajo).

```
corrida k en el banco ──► RRC medido (periodo de evaluación del UE, sellado al final del calentamiento)
        ▲                          │
        │                          ▼
  lanza corrida k+1        features "fisica" de cada configuración (agente.features)
  con la configuración  ◄── modelo_ml2_mro.joblib → P(correcto) → máximo (empate: menor umbral·TTT)
  elegida (web: botón       (rejilla de 280; en la web, las 32 que el banco puede lanzar)
  "Lanzar esta decisión")
```

- **Política y evaluación en el gemelo:** `agente.py` (este directorio).
- **En vivo:** `web/servidor.py` expone `GET /controlador?carga=ninguna|media|alta`. Toma la última corrida válida
  con esa carga, usa su RRC sellado y devuelve el top 5 + el default de srsRAN (3/0/480). `POST /api/corrida` con
  `{"controlador": {"run_origen": ID}}` relanza la decisión: el servidor la recalcula y responde 409 si no coincide.
  La corrida nueva queda en el historial con `origen = controlador` y cierra el lazo.
- **En srsRAN real:** `validacion_banco/fase4` (trazas del drive test, 20 corridas) y `validacion_banco/fase4b`
  (27 contextos × 3 políticas, 72 corridas).
- El modelo `ml/ml2/modelo_ml2_mro.joblib` no está en el repo: `cd ml/ml2 && python3 final_ml2.py`.

---

## Agente MRO · fase 6 (21/11/2026)

```bash
cd controlador                      # desde la raíz del repo
python3 agente.py tabla --semillas 8 --procesos 10   # verdad del gemelo: 150 contextos × 280 configs × 8 (23 min)
python3 agente.py evaluar                            # → resultados/agente.csv, resumen_agente.json (evaluar.log)
```

**Reconfig en caliente: no.** srsENB bef8680 lee `meas_report_desc` de `rr.conf` al arrancar; la consola solo
tiene `t m p q sleep cell_gain flush` y `measConfig` solo viaja en el setup/HO. Cambiarlo en caliente exige un
parche (comando nuevo + RRCConnectionReconfiguration por UE). El agente decide **entre corridas**.

**Política:** con el contexto observado (periodo RRC y perfil de margen de la corrida anterior) calcula las features
`fisica` de las 280 configuraciones (a3 1–4 · hys 0–2 · TTT 128–1024) y elige la de mayor P(correcto) de
`ml/ml2/modelo_ml2_mro.joblib` (generarlo antes con `ml/ml2/final_ml2.py`) (empate → menor umbral·TTT).

**Contextos (150):** rampa/escalones/oscilante × 3 velocidades × RRC 1,06/5/12/24/49 ms × régimen nativo/vm (90)
+ 30 trazas del drive test × RRC 1,06/24 ms (60). Métrica: fracción de semillas con clase `correcto` en el gemelo.

| P(correcto) | fija srsRAN 3/0/480 | mejor fija (1/2/128) | agente solo reales | **agente ml2** | oráculo |
|---|---|---|---|---|---|
| escalones | 0,51 | 0,85 | 0,81 | 0,82 | 0,89 |
| oscilante | 0,26 | 0,53 | 0,34 | 0,51 | 0,69 |
| rampa | 0,20 | 0,50 | 0,50 | **0,65** | 0,67 |
| trazas drive test | 0,40 | 0,44 | 0,57 | **0,60** | 0,69 |
| **todos (150)** | 0,35 | 0,55 | 0,56 | **0,64** | 0,73 |

Por RRC (banco): 1,06 ms → todos ≈ 1,0 menos agente solo reales (0,78) · 24 ms: 0,50 vs 0,34 la mejor fija ·
**49 ms: 0,17 vs 0,24** (ahí el modelo tiene poca confianza, P(correcto) predicha 0,05–0,42).
El agente ml2 iguala o supera a la mejor fija en el 95 % de los contextos y cierra el 49 % de la brecha
mejor fija → oráculo. Ping-pong medio en lo elegido: 6 %. Casi siempre elige TTT 128–160 y umbral 1–3 dB: con TTT
efectivo = TTT × periodo RRC, bajo carga el TTT corto es lo único que deja HO a tiempo.

Límites (decirlos):
- Se evalúa en el gemelo, y el modelo ml2 vio datos del gemelo (otras semillas y configs): resultado optimista.
  El agente "solo reales" no tiene ese sesgo y ya empata a la mejor fija.
- El oráculo es el máximo sobre 8 semillas: algo inflado por selección.
- El modelo no ve el régimen de carga (σ nativo 0,36 vs VM ≈ 1,3); con 49 ms vm casi nada da `correcto`.
- Confirmar 2–3 elecciones del agente con corridas srsRAN reales (fase 4 pendiente).
