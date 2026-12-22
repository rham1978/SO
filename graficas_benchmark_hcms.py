#!/usr/bin/env python3
"""Todas las graficas del benchmark HCMS a partir de resultado_*.json (solo agregados).
Uso: python graficas_benchmark_hcms.py DIR [--out figuras_benchmark] [--an analisis_benchmark]
Genera: fig_J_boxplot, fig_convergencia, fig_ATS_vs_C, fig_ATS_vs_atendidos, fig_pares_holm, fig_variables,
        fig_tiempo, fig_replicas_usadas  (PNG 200 dpi + PDF)."""
import argparse, glob, json, itertools
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

ap = argparse.ArgumentParser(); ap.add_argument("dir"); ap.add_argument("--out", default="figuras_benchmark")
ap.add_argument("--an", default="analisis_benchmark"); a = ap.parse_args()
out = Path(a.out); out.mkdir(exist_ok=True, parents=True)
NOM = {"M4": "SMAC-GP+EI", "M4RF": "SMAC-RF", "M7": "SMAC-SK", "M8": "SK-Adaptive", "M10": "SK-KGCP",
       "M11": "ASTRO-DF", "M13": "SPSA", "RS": "Random search", "SA": "Sim. annealing"}
ATS_INC, C_INC = 308.0, 1.0
plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": .3, "axes.spines.top": False, "axes.spines.right": False})

rows, conv, var = [], {}, []
for f in sorted(glob.glob(str(Path(a.dir) / "resultado_*_seed*.json"))):
    r = json.load(open(f)); k = r["kpis_incumbente"]; m = r["modulo"]
    rows.append(dict(m=m, seed=r["macro_seed"], J=r["reeval"]["media"], ats=k["ats_penalizado_media"], C=k["C_recursos_media"],
                     circ=k["circuito_estricto_media"], reps=r["n_eval_usadas"], t=r["tiempo_seg"] / 3600))
    c_ = np.array(r["conv_eval"], float); c_[:, 0] *= r["n_eval_usadas"] / c_[:, 0].max()   # eje x en replicas reales (ASTRO-DF y SA cuentan evaluaciones distinto)
    conv.setdefault(m, []).append(c_); var.append(dict(m=m, **r["incumbente"]))
df = pd.DataFrame(rows); orden = df.groupby("m").J.mean().sort_values().index.tolist()
col = dict(zip(orden, plt.cm.tab10(np.linspace(0, 1, 10))[:len(orden)]))
def guardar(fig, n): fig.tight_layout(); fig.savefig(out / f"{n}.png", dpi=200); fig.savefig(out / f"{n}.pdf"); plt.close(fig)

# 1) boxplot de J por metodo
fig, ax = plt.subplots(figsize=(7.5, 4))
ax.boxplot([df[df.m == m].J for m in orden], tick_labels=[NOM[m] for m in orden], showmeans=True)
for i, m in enumerate(orden, 1):
    ax.scatter(np.random.default_rng(i).normal(i, .05, (df.m == m).sum()), df[df.m == m].J, s=8, alpha=.5, color=col[m])
ax.axhline(ATS_INC, color="k", ls="--", lw=1); ax.text(.5, ATS_INC - 3, "politica vigente (J=308)", fontsize=8)
ax.set_ylabel("J reevaluado (dias)"); plt.setp(ax.get_xticklabels(), rotation=30, ha="right"); guardar(fig, "fig_J_boxplot")

# 2) convergencia (mejor J acumulado vs replicas)
fig, ax = plt.subplots(figsize=(7, 4.2)); grid = np.linspace(10, 300, 150)
for m in orden:
    cs = [np.interp(grid, c[:, 0], np.minimum.accumulate(c[:, 1]), left=np.nan, right=np.nan) for c in conv[m]]
    mu = np.nanmean(np.array(cs), 0); ax.plot(grid, mu, label=NOM[m], color=col[m])
ax.set_xlabel("replicas de simulacion consumidas"); ax.set_ylabel("mejor J observado (promedio de 15 seeds)")
ax.set_ylim(top=330); ax.legend(ncol=3, fontsize=7); guardar(fig, "fig_convergencia")

# 3) ATS vs C
fig, ax = plt.subplots(figsize=(6, 4.2))
for m in orden:
    g = df[df.m == m]; ax.scatter(g.C, g.ats, s=10, alpha=.35, color=col[m])
    ax.scatter(g.C.mean(), g.ats.mean(), s=60, color=col[m], edgecolor="k", label=NOM[m], zorder=3)
ax.scatter(C_INC, ATS_INC, marker="*", s=160, color="k", label="vigente", zorder=4)
ax.set_xlabel("indice de recursos C (vigente = 1)"); ax.set_ylabel("ATS penalizado (dias)"); ax.legend(fontsize=7, ncol=2)
guardar(fig, "fig_ATS_vs_C")

# 4) ATS vs atendidos (circuito completo estricto)
fig, ax = plt.subplots(figsize=(6, 4.2))
for m in orden:
    g = df[df.m == m]; ax.scatter(g.circ, g.ats, s=10, alpha=.35, color=col[m])
    ax.scatter(g.circ.mean(), g.ats.mean(), s=60, color=col[m], edgecolor="k", label=NOM[m], zorder=3)
ax.set_xlabel("pacientes con circuito completo (52 semanas)"); ax.set_ylabel("ATS penalizado (dias)"); ax.legend(fontsize=7, ncol=2)
guardar(fig, "fig_ATS_vs_atendidos")

# 5) pares Holm
pf = Path(a.an) / "pareto_pares_holm.csv"
if pf.exists():
    p = pd.read_csv(pf); M = np.full((len(orden), len(orden)), np.nan)
    for r in p.itertuples():
        i, j = orden.index(r.A), orden.index(r.B); M[i, j] = M[j, i] = r.p_holm
    fig, ax = plt.subplots(figsize=(6, 5)); im = ax.imshow(M, cmap="viridis_r", vmin=0, vmax=1)
    ax.set_xticks(range(len(orden)), [NOM[m] for m in orden], rotation=45, ha="right"); ax.set_yticks(range(len(orden)), [NOM[m] for m in orden])
    for i in range(len(orden)):
        for j in range(len(orden)):
            if i != j: ax.text(j, i, "*" if M[i, j] < .05 else f"{M[i,j]:.2f}", ha="center", va="center", fontsize=7, color="w" if M[i, j] < .5 else "k")
    ax.grid(False); fig.colorbar(im, label="p Holm (Wilcoxon pareado); * = p<0.05"); guardar(fig, "fig_pares_holm")

# 6) variables de decision (mediana normalizada al rango)
import sys; sys.path.insert(0, ".")
RNG = {"cupos_1ra_semana": (10, 40), "cupos_control_semana": (20, 70), "cupos_laboratorio_ugd": (54, 100), "cupos_laboratorio_matrona": (25, 50),
       "cupos_ecografia_matrona": (25, 50), "cupos_ecografia_ugd": (25, 50), "pct_no_contactabilidad": (.15, .30),
       "pct_bloqueo_1ra": (.05, .35), "pct_bloqueo_post_control": (.05, .35), "pct_consultas_vacias": (.05, .50),
       "num_matronas": (1, 2), "num_agentes_ugd": (1, 2)}
vd = pd.DataFrame(var).groupby("m").median(numeric_only=True)
Z = np.array([[(vd.loc[m, v] - lo) / (hi - lo) for v, (lo, hi) in RNG.items()] for m in orden])
fig, ax = plt.subplots(figsize=(8, 4)); im = ax.imshow(Z.T, cmap="RdYlGn_r", vmin=0, vmax=1, aspect="auto")
ax.set_xticks(range(len(orden)), [NOM[m] for m in orden], rotation=30, ha="right"); ax.set_yticks(range(len(RNG)), list(RNG))
for i, m in enumerate(orden):
    for j, v in enumerate(RNG): ax.text(i, j, f"{vd.loc[m, v]:.2g}", ha="center", va="center", fontsize=7)
ax.grid(False); fig.colorbar(im, label="posicion en el rango [min, max]"); guardar(fig, "fig_variables")

# 7) tiempo y replicas
fig, axs = plt.subplots(1, 2, figsize=(9, 3.6))
axs[0].bar([NOM[m] for m in orden], [df[df.m == m].t.mean() for m in orden], color=[col[m] for m in orden]); axs[0].set_ylabel("horas por corrida (notebook)")
axs[1].bar([NOM[m] for m in orden], [df[df.m == m].reps.mean() for m in orden], color=[col[m] for m in orden]); axs[1].axhline(300, color="k", ls="--", lw=1)
axs[1].set_ylabel("replicas usadas (presupuesto 300)")
for ax in axs: plt.setp(ax.get_xticklabels(), rotation=40, ha="right")
guardar(fig, "fig_tiempo_replicas")
print("Figuras en", out.resolve(), sorted(p.name for p in out.glob("*.png")))
