"""
Política semana a semana en un año de prueba: cupos elegidos por cada agente frente a la mejor fija,
y evolución de las listas. No cambia ningún resultado: re-simula una semilla de prueba con los pesos
guardados (la misma simulación que evaluar_final.py) y verifica que las acciones coinciden con
prueba/final.json.

Uso: python politica_semana.py --dir resultados/completa --semilla 500024 --out figuras
     (≈ 1 min). Por defecto toma la semilla con L mediano de la mejor fija y, por agente,
     la inicialización cuya Δ media está más cerca de la media del método.
"""
import argparse, json, os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from catalogo import CATALOGO
from entorno import rollout
from politicas_referencia import hacer_fija
from evaluar_final import hacer_red

plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "savefig.dpi": 300, "savefig.bbox": "tight"})
COL = {"Mejor fija": "k", "REINFORCE": "#2b6cb0", "PPO": "#dd6b20", "DDQN": "#2f855a"}


def representativa(t, m):
    media = t[f"{m} (prom. 5 inic.)"]["dif_pareada_L_vs_mejor_fija"]["media"]
    e = [t[f"{m}_s{s}"]["dif_pareada_L_vs_mejor_fija"]["media"] for s in range(5)]
    return int(np.argmin([abs(x - media) for x in e]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="resultados/completa")
    ap.add_argument("--semilla", type=int, default=None)
    ap.add_argument("--out", default="figuras")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fin = json.load(open(os.path.join(a.dir, "prueba", "final.json")))
    t, ps = fin["tabla"], fin["por_semilla"]
    if a.semilla is None:
        L = [r["L"] for r in ps["mejor_fija"]]
        a.semilla = ps["mejor_fija"][int(np.argsort(L)[len(L) // 2])]["seed"]
    pols = {"Mejor fija": ("mejor_fija", hacer_fija(fin["mejor_fija"], a.semilla))}
    for m, n in (("reinforce", "REINFORCE"), ("ppo", "PPO"), ("ddqn", "DDQN")):
        k = f"{m}_s{representativa(t, m)}"
        pols[n] = (k, hacer_red(os.path.join(a.dir, k, "mejor.pt"), a.semilla))

    res = {}
    for n, (k, pol) in pols.items():
        tr = rollout(pol, a.semilla)
        guardado = next(r for r in ps[k] if r["seed"] == a.semilla)
        assert list(tr["actions"]) == guardado["acciones"], f"{k}: acciones distintas a final.json"
        acc = [CATALOGO[i] for i in tr["actions"]]
        res[n] = {"clave": k, "L": tr["kpis"]["L"], "L_guardado": guardado["L"],
                  "primera": [c["first"] for c in acc], "eco": [c["eco"] for c in acc],
                  "esperan_1ra": tr["obs"][:, 0:3].sum(1).tolist(),
                  "post": tr["obs"][:, 3:8].sum(1).tolist(),
                  "atenciones": tr["kpis"].get("total_atenciones")}
        print(f"{n:10s} {k:13s} L = {tr['kpis']['L']:.1f} (guardado {guardado['L']:.1f})")

    w = np.arange(1, 53)
    fig, ax = plt.subplots(4, 1, figsize=(7.2, 7.4), sharex=True)
    for n, r in res.items():
        lw, ls = (1.6, "--") if n == "Mejor fija" else (1.1, "-")
        lab = f"{n} ({r['clave'].split('_s')[-1] if n != 'Mejor fija' else '14/42/41/34'}): L = {r['L']:.0f}".replace(".", ",")
        if n != "Mejor fija":
            lab = f"{n} (inic. {int(r['clave'][-1]) + 1}): L = {r['L']:.0f}"
        ax[0].step(w, r["primera"], where="mid", color=COL[n], lw=lw, ls=ls, label=lab)
        ax[1].step(w, r["eco"], where="mid", color=COL[n], lw=lw, ls=ls)
        ax[2].plot(w, r["esperan_1ra"], color=COL[n], lw=lw, ls=ls)
        ax[3].plot(w, r["post"], color=COL[n], lw=lw, ls=ls)
    ax[0].set_ylabel("cupos 1ra\n(control = 56 − 1ra)"); ax[0].set_yticks([8, 10, 12, 14])
    ax[1].set_ylabel("cupos ecografía\n(lab. = 75 − eco)"); ax[1].set_yticks([41, 47, 53, 59])
    ax[2].set_ylabel("esperando\n1ra consulta")
    ax[3].set_ylabel("en control y\netapas post"); ax[3].set_xlabel("semana del año")
    ax[0].legend(fontsize=7, frameon=False, ncol=2, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    for i, l in enumerate("abcd"):
        ax[i].text(-0.13, 1.0, f"({l})", transform=ax[i].transAxes, fontweight="bold")
    fig.align_ylabels(ax)
    fig.savefig(os.path.join(a.out, "fig_politica_semana.png")); plt.close(fig)
    json.dump({"semilla": a.semilla, "politicas": res}, open(os.path.join(a.out, "politica_semana.json"), "w"), indent=1)
    print("figura en", os.path.join(a.out, "fig_politica_semana.png"))
