#!/usr/bin/env python3
"""Analisis estadistico del benchmark HCMS (sin margen de no inferioridad).

Uso:  python analizar_benchmark_hcms.py DIR [DIR2 ...] [--out salida]
  DIR = carpeta con resultado_<METODO>_seedNN.json (p.ej. pipeline_out/plan_hcms/mu_0.25).
Solo usa agregados (sin datos de pacientes).

Salidas (en --out): tabla_metodos.csv, friedman.txt, pareto_pares_holm.csv,
  convergencia.png, variables_mediana.csv, resumen.md
Pruebas: Friedman entre metodos (bloques = macro-seeds completas), Wilcoxon pareado con
correccion de Holm, IC95% (t) de las diferencias. "Sin diferencia significativa" = falta
de evidencia, no equivalencia.
"""
import argparse, glob, json, itertools
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

ap = argparse.ArgumentParser()
ap.add_argument("dirs", nargs="+")
ap.add_argument("--out", default="analisis_benchmark")
a = ap.parse_args()
out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

filas, conv, vars_ = [], {}, []
for d in a.dirs:
    for f in sorted(glob.glob(str(Path(d) / "resultado_*_seed*.json"))):
        r = json.load(open(f))
        k = r.get("kpis_incumbente", {})
        m = r["modulo"]
        filas.append(dict(metodo=m, seed=r["macro_seed"], reps=r.get("n_eval_usadas"),
                          J=r["reeval"]["media"], J_sd=r["reeval"]["sd"],
                          ATS_pen=k.get("ats_penalizado_media"), C=k.get("C_recursos_media"),
                          circuito=k.get("circuito_estricto_media"),
                          sin_atencion=k.get("salidas_sin_atencion_media"),
                          tiempo_s=r.get("tiempo_seg")))
        conv.setdefault(m, []).append(r.get("conv_eval"))
        vars_.append(dict(metodo=m, seed=r["macro_seed"], **r.get("incumbente", {})))
df = pd.DataFrame(filas)
if df.empty:
    raise SystemExit("No se encontraron resultados.")
df.to_csv(out / "resultados_por_seed.csv", index=False)

# ---- tabla resumen por metodo
def ic(x):
    x = np.asarray(x, float); n = len(x)
    if n < 2: return (np.nan, np.nan)
    h = stats.t.ppf(.975, n - 1) * x.std(ddof=1) / np.sqrt(n)
    return x.mean() - h, x.mean() + h
res = []
for m, g in df.groupby("metodo"):
    lo, hi = ic(g.J)
    res.append(dict(metodo=m, n_seeds=len(g), reps_medias=g.reps.mean(), J_media=g.J.mean(),
                    J_ic95_lo=lo, J_ic95_hi=hi, J_mejor=g.J.min(), J_peor=g.J.max(),
                    ATS_pen=g.ATS_pen.mean(), C=g.C.mean(), circuito=g.circuito.mean(),
                    sin_atencion=g.sin_atencion.mean(), tiempo_min=g.tiempo_s.mean() / 60))
tab = pd.DataFrame(res).sort_values("J_media")
tab["ranking"] = range(1, len(tab) + 1)
tab.to_csv(out / "tabla_metodos.csv", index=False)

# ---- Friedman (bloques completos)
P = df.pivot_table(index="seed", columns="metodo", values="J").dropna()
lineas = [f"Bloques completos (seeds con todos los metodos): {len(P)}; metodos: {list(P.columns)}"]
pares = []
if len(P) >= 3 and P.shape[1] >= 3:
    chi, p = stats.friedmanchisquare(*[P[c] for c in P.columns])
    lineas.append(f"Friedman chi2={chi:.3f}  p={p:.4g}")
    rk = P.rank(axis=1).mean().sort_values()
    lineas.append("Rango medio (1=mejor J): " + ", ".join(f"{c}={v:.2f}" for c, v in rk.items()))
else:
    lineas.append("Insuficiente para Friedman (se requieren >=3 seeds y >=3 metodos).")

# ---- pares: Wilcoxon + Holm + IC95 de la diferencia
if len(P) >= 3:
    for x, y in itertools.combinations(P.columns, 2):
        dif = (P[x] - P[y]).values
        try:
            pv = stats.wilcoxon(dif).pvalue if np.any(dif != 0) else 1.0
        except ValueError:
            pv = 1.0
        lo, hi = ic(dif)
        pares.append(dict(A=x, B=y, dif_media_A_menos_B=dif.mean(), ic95_lo=lo, ic95_hi=hi, p_wilcoxon=pv))
    pr = pd.DataFrame(pares)
    o = pr.p_wilcoxon.sort_values().index
    k = len(pr); adj = pd.Series(index=pr.index, dtype=float); prev = 0
    for i, ix in enumerate(o):
        prev = max(prev, min(1, (k - i) * pr.p_wilcoxon[ix])); adj[ix] = prev
    pr["p_holm"] = adj
    pr["signif_95"] = pr.p_holm < 0.05
    pr.to_csv(out / "pareto_pares_holm.csv", index=False)
    lineas.append("Pares significativos (Holm, alfa=0.05): " +
                  (", ".join(f"{r.A} vs {r.B} (dif {r.dif_media_A_menos_B:+.1f})"
                             for r in pr[pr.signif_95].itertuples()) or "ninguno"))
    lineas.append("Nota: p alto = falta de evidencia de diferencia, no equivalencia.")
(out / "friedman.txt").write_text("\n".join(lineas) + "\n")

# ---- convergencia
try:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4.2))
    grid = np.linspace(3, 300, 100)
    for m, cs in sorted(conv.items()):
        cur = []
        for c in cs:
            if not c: continue
            c = np.array(c, float)
            cur.append(np.interp(grid, c[:, 0], np.minimum.accumulate(c[:, 1]), left=np.nan))
        if cur:
            ax.plot(grid, np.nanmean(cur, 0), label=m)
    ax.set_xlabel("replicas de simulacion"); ax.set_ylabel("mejor J (estimado en optimizacion)")
    ax.legend(ncol=3, fontsize=8); ax.grid(alpha=.3)
    fig.tight_layout(); fig.savefig(out / "convergencia.png", dpi=200)
except Exception as e:
    lineas.append(f"(sin grafico de convergencia: {e})")

# ---- variables
vd = pd.DataFrame(vars_)
if len(vd):
    vd.groupby("metodo").median(numeric_only=True).drop(columns="seed", errors="ignore") \
      .round(3).to_csv(out / "variables_mediana.csv")

(out / "resumen.md").write_text(
    "# Resumen benchmark HCMS\n\n" + "```\n" + tab.round(2).to_string(index=False) + "\n```" + "\n\n```\n" +
    "\n".join(lineas) + "\n```\n")
print(tab.round(2).to_string(index=False)); print("\n".join(lineas))
