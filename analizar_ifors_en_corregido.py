"""Resume reevaluacion.json: ranking IFORS vs ranking con el simulador corregido (mismas configuraciones)."""
import json, sys, glob, os
import numpy as np, pandas as pd
from scipy.stats import spearmanr, kendalltau, friedmanchisquare

d = sys.argv[1] if len(sys.argv) > 1 else "analisis_ifors_en_corregido"
ifors = sys.argv[2] if len(sys.argv) > 2 else "resultados_ifors"
df = pd.DataFrame(json.load(open(os.path.join(d, "reevaluacion.json"))))
inc = df[df.metodo == "Incumbente"].iloc[0]; df = df[df.metodo != "Incumbente"].copy()
orig = {}
for f in glob.glob(os.path.join(ifors, "resultado_*_seed*.json")):
    j = json.load(open(f)); orig[(j["modulo"], int(j["macro_seed"]))] = j["reeval"]["media"]
df["tts_ifors"] = [orig[(m, s)] for m, s in zip(df.metodo, df.seed)]
NOM = {"M4": "SMAC-GP", "M7": "SMAC-SK", "M8": "SK-Adaptive", "M10": "SK-KGCP", "M13": "SPSA"}
g = df.groupby("metodo").agg(tts_ifors=("tts_ifors", "mean"), tts_corr=("tts_full_days_mean", "mean"),
    ats_pen=("ats_cens_penal_days_mean", "mean"), C=("C_recursos", "mean"), atenc=("total_atenciones", "mean"),
    circuito=("circuito_completo_estricto", "mean"), sin_atencion=("n_sin_atencion_total", "mean"), n=("seed", "count"))
g["rank_ifors"] = g.tts_ifors.rank().astype(int); g["rank_tts_corr"] = g.tts_corr.rank().astype(int); g["rank_ats_pen"] = g.ats_pen.rank().astype(int)
g.index = [NOM.get(i, i) for i in g.index]; g = g.sort_values("tts_ifors")
pd.set_option("display.width", 200)
print(f"Incumbente en simulador corregido: TTS {inc.tts_full_days_mean:.1f} | ATS_pen {inc.ats_cens_penal_days_mean:.1f} | C {inc.C_recursos:.2f} | atenc {inc.total_atenciones:.0f} | sin atencion {inc.n_sin_atencion_total:.0f}\n")
print(g.round(1).to_string())
rho = spearmanr(df.tts_ifors, df.tts_full_days_mean); tau = kendalltau(df.tts_ifors, df.tts_full_days_mean)
print(f"\nSobre las {len(df)} configuraciones: Spearman(TTS IFORS, TTS corregido) = {rho.statistic:.2f} (p={rho.pvalue:.2g}); Kendall = {tau.statistic:.2f}")
rho2 = spearmanr(df.tts_ifors, df.ats_cens_penal_days_mean); print(f"Spearman(TTS IFORS, ATS_pen corregido) = {rho2.statistic:.2f}")
for col in ["tts_full_days_mean", "ats_cens_penal_days_mean"]:
    w = df.pivot(index="seed", columns="metodo", values=col).dropna()
    if len(w) > 2: print(f"Friedman en {col}: chi2={friedmanchisquare(*[w[c] for c in w]).statistic:.1f} p={friedmanchisquare(*[w[c] for c in w]).pvalue:.2g}")
g.to_csv(os.path.join(d, "ranking_ifors_vs_corregido.csv"))
