import pandas as pd
df = pd.read_csv("corridas_todas.csv")
cols = ["fuente", "escenario", "umbral_db", "ttt_ms", "periodo_rrc_ms", "ttt_ef_s", "handovers", "hubo_ho"]
print(df.sample(8, random_state=3)[cols].round(2).to_string(index=False))
print(f"\n[{len(df)} rows x {df.shape[1]} columns]")
