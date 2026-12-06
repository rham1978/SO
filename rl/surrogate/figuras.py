"""Figuras del pronóstico del simulador con redes (MLP y GRU)."""
import json, os, sys
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = sys.argv[1]
m = json.load(open(os.path.join(OUT, "mlp_resultados.json")))
g = json.load(open(os.path.join(OUT, "gru_resultados.json")))
pc = m["por_config"]
real = np.array([c["L_real"] for c in pc]); ee = np.array([c["sd_real"] for c in pc]) / 10
mlp = np.array([c["L_mlp"] for c in pc]); sde = np.array([c["sd_epistemica_mlp"] for c in pc])
quad = np.array([c["L_cuadratica"] for c in pc])
gru = np.array(g["resumen"]["val_fija/secuencia"]["L_medias_pred"])
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

fig, ax = plt.subplots(1, 2, figsize=(10, 4.2))
lo, hi = real.min() - 8, real.max() + 8
for a in ax:
    a.plot([lo, hi], [lo, hi], color="#888", lw=1, zorder=0)
    a.set_xlim(lo, hi); a.set_ylim(lo, hi)
    a.set_xlabel("L real (DES, media de 100 semillas de validación)")
b = int(np.argmin(real))
ax[0].errorbar(real, mlp, xerr=1.96 * ee, yerr=1.96 * sde, fmt="o", ms=4, color="#2a6fb0", ecolor="#9cc0e3", label="MLP (ensamble)")
ax[0].scatter(real, quad, marker="x", s=22, color="#d07a2a", label="Cuadrática (referencia)")
ax[0].scatter(real[b], mlp[b], s=120, facecolors="none", edgecolors="k", label="Mejor fija real 14/42/41/34")
ax[0].set_ylabel("L pronosticada"); ax[0].set_title("a) MLP: configuración fija → L\n(28 configuraciones no vistas)")
ax[0].legend(fontsize=8, frameon=False, loc="upper left")
ax[1].errorbar(real, gru, xerr=1.96 * ee, fmt="o", ms=4, color="#3a9a5b", ecolor="#a9d6b8")
ax[1].scatter(real[b], gru[b], s=120, facecolors="none", edgecolors="k")
ax[1].set_title("b) GRU secuencia: 52 semanas encadenadas\n(promedio de 20 semillas por configuración)")
fig.tight_layout(); fig.savefig(os.path.join(OUT, "fig1_medias_28_config.png"), dpi=160)

fig, ax = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
sem = np.arange(1, 53)
for a, conj, tit in ((ax[0], "val_unif", "a) Política aleatoria semana a semana"),
                     (ax[1], "val_fija", "b) 28 configuraciones fijas")):
    c = g["rmse_por_semana"]
    a.plot(sem, c[f"{conj}/sd_entre_semillas"], color="#888", ls="--", label="Piso de ruido (desv. entre semillas)")
    a.plot(sem, c[f"{conj}/secuencia"], color="#3a9a5b", label="GRU secuencia")
    a.plot(sem, c[f"{conj}/un_paso_encadenado"], color="#2a6fb0", label="GRU un paso, entrenada encadenada")
    a.plot(sem, c[f"{conj}/un_paso"], color="#c0392b", label="GRU un paso, entrenada paso a paso")
    a.set_title(tit); a.set_xlabel("Semana del año")
ax[0].set_ylabel("RMSE de pacientes en el sistema (por semana)")
ax[0].legend(fontsize=8, frameon=False)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "fig2_error_por_semana.png"), dpi=160)
print("ok")
