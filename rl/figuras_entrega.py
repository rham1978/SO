"""
Figuras nuevas del informe final (además de las de figuras_informe.py).

  fig_datos.png      Datos del DES: backlog inicial, llegadas diarias (binomial negativa vs
                     Poisson), escalas del estado (por qué se estandariza) y ruido entre años
                     frente a la diferencia entre acciones.
  fig_particion.png  Partición de semillas en entrenamiento / validación / prueba y qué se
                     decide con cada bloque.
  fig_2M.png         Robustez: curvas de aprendizaje de la corrida de 2 000 000 pasos y
                     diferencia pareada en prueba de ambas corridas.

Uso:
  python figuras_entrega.py --completa resultados/completa --larga resultados/larga_2M --out figuras
La escala del estado se calcula con 200 episodios de política aleatoria en las semillas
9 800–9 999 de entrenamiento (las mismas del normalizador; ≈ 2 min con 4 núcleos) y se guarda
en <out>/escalas_estado.json para no repetirla.
"""
import argparse, glob, json, os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from scipy import stats

plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "savefig.dpi": 300, "savefig.bbox": "tight"})
AZUL, GRIS, NARANJA, VERDE = "#2b6cb0", "#8a8f98", "#dd6b20", "#2f855a"
COLORES = {"reinforce": AZUL, "ppo": NARANJA, "ddqn": VERDE}
NOMBRES = {"reinforce": "REINFORCE", "ppo": "PPO", "ddqn": "DDQN"}
VARIABLES = ["1ra alta", "1ra media", "1ra baja", "1ra agendada", "control", "prequirúrg.", "lista quirúrg.",
             "otras post", "antigüedad 1ra (d)", "esperan examen", "controles bloq.", "sen(semana)",
             "cos(semana)", "cupos 1ra prev.", "cupos control prev.", "cupos eco prev.", "cupos lab prev."]


def coma(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


N_NORM = 200  # igual que comun.N_NORM


def _rollout_aleatorio(seed):
    """Mismo episodio aleatorio que comun._rollout_aleatorio (sin importar torch)."""
    from catalogo import N_ACCIONES
    from entorno import rollout
    rng = np.random.default_rng(seed)
    return rollout(lambda o: int(rng.integers(N_ACCIONES)), seed)


def escalas_estado(out):
    path = os.path.join(out, "escalas_estado.json")
    if os.path.exists(path):
        return json.load(open(path))
    from concurrent.futures import ProcessPoolExecutor
    from entorno import SEMILLAS_TRAIN
    from presupuesto import nucleos
    with ProcessPoolExecutor(nucleos()) as ex:
        trajs = list(ex.map(_rollout_aleatorio, list(SEMILLAS_TRAIN[-N_NORM:])))
    X = np.concatenate([t["obs"] for t in trajs])
    r = {"media": X.mean(0).tolist(), "desv": X.std(0).tolist(), "n_obs": int(len(X)),
         "semillas": [SEMILLAS_TRAIN[-N_NORM], SEMILLAS_TRAIN[-1]]}
    json.dump(r, open(path, "w"), indent=1)
    return r


def fig_datos(refs, esc, out):
    fig, ax = plt.subplots(2, 2, figsize=(7.2, 5.4))
    # (a) backlog inicial (condición inicial de cada episodio)
    a = ax[0, 0]
    a.bar(0, 248, color=AZUL, label="prioridad alta"); a.bar(0, 138, bottom=248, color="#90cdf4", label="media")
    a.bar(0, 2, bottom=386, color="#e2e8f0", label="baja")
    for i, (n, v) in enumerate([("control", 700), ("prequirúrg.", 200), ("lista quirúrg.", 170)], 1):
        a.bar(i, v, color=GRIS)
    for i, v in enumerate([388, 700, 200, 170]):
        a.text(i, v + 15, str(v), ha="center", fontsize=8)
    a.set_xticks(range(4)); a.set_xticklabels(["espera 1ra", "control", "prequirúrg.", "lista quirúrg."], fontsize=8)
    a.set_ylabel("pacientes al inicio del año"); a.set_ylim(0, 800)
    a.set_title("(a) Backlog inicial calibrado (1 458 pacientes)", fontsize=9, loc="left")
    a.legend(fontsize=7, frameon=False, loc="upper right")
    # (b) llegadas diarias: binomial negativa truncada en k ≥ 1 vs Poisson de igual media
    a = ax[0, 1]
    n, p = 8.99, 0.7157
    k = np.arange(1, 14)
    nb = stats.nbinom.pmf(k, n, p) / (1 - stats.nbinom.pmf(0, n, p))
    mu = (k * nb).sum(); var = ((k - mu) ** 2 * nb).sum()
    lam = mu - 0.5  # Poisson truncada con la misma media: se busca λ numéricamente
    from scipy.optimize import brentq
    lam = brentq(lambda l: l / (1 - np.exp(-l)) - mu, 0.5, 10)
    po = stats.poisson.pmf(k, lam) / (1 - stats.poisson.pmf(0, lam))
    a.bar(k - 0.2, nb, 0.4, color=AZUL, label=f"binomial negativa (var/media = {coma(var / mu, 2)})")
    a.bar(k + 0.2, po, 0.4, color=GRIS, label="Poisson de igual media")
    a.set_xlabel("derivaciones nuevas por día hábil"); a.set_ylabel("probabilidad")
    a.set_title(f"(b) Llegadas: modelo {coma(mu, 2)}/día (observado 3,66)", fontsize=9, loc="left")
    a.legend(fontsize=7, frameon=False)
    # (c) escala de las 17 variables del estado → estandarización
    a = ax[1, 0]
    m = np.abs(np.array(esc["media"])); s = np.array(esc["desv"])
    y = np.arange(len(VARIABLES))[::-1]
    a.barh(y, np.maximum(s, 1e-2), color=AZUL, height=0.6, label="desviación estándar")
    a.scatter(np.maximum(m, 1e-2), y, color="k", s=8, zorder=3, label="|media|")
    a.set_xscale("log"); a.set_yticks(y); a.set_yticklabels(VARIABLES, fontsize=6.5)
    a.set_xlabel("valor (escala log)")
    a.set_title("(c) Estado: barra = DE, punto = |media|", fontsize=9, loc="left")
    # (d) ruido entre años vs diferencia entre acciones (validación, 100 semillas)
    a = ax[1, 1]
    Lb = np.array([r["L"] for r in refs["finalistas"][str(refs["mejor_fija"])]])
    medias = np.array([np.mean([r["L"] for r in v]) for v in refs["tamizaje"].values()])
    a.hist(Lb, bins=18, color=GRIS, alpha=0.8, label=f"L por año, mejor fija (DE = {coma(Lb.std(ddof=1))})")
    for i, v in enumerate(medias):
        a.axvline(v, ymin=0, ymax=0.12, color=AZUL, lw=1)
    a.plot([], [], color=AZUL, label=f"media de cada una de las 28 acciones\n(rango {coma(medias.max() - medias.min())})")
    a.set_xlabel("L (pacientes en el sistema)"); a.set_ylabel("semillas de validación")
    a.set_title("(d) Ruido entre años ≈ diferencia entre acciones", fontsize=9, loc="left")
    a.legend(fontsize=7, frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig_datos.png")); plt.close(fig)
    return {"var_media_llegadas": var / mu, "media_llegadas": mu, "de_L_mejor_fija_val": float(Lb.std(ddof=1)),
            "rango_acciones_val": float(medias.max() - medias.min())}


def fig_particion(out):
    fig, ax = plt.subplots(figsize=(7.2, 2.4)); ax.axis("off"); ax.set_xlim(-0.05, 10.05); ax.set_ylim(0, 3.1)
    w = 1.9
    cajas = [
        (0.0, "Entrenamiento", "semillas 0–9 799\n2M: + 100 000–\n199 999", "actualizar los pesos\nde las redes", "#bee3f8", "-"),
        (2.03, "Normalizador", "semillas 9 800–9 999\n200 años con\npolítica aleatoria", "media y DE del estado\n(fijas, no móviles)", "#e2e8f0", "-"),
        (4.06, "Validación", "semillas\n10 000–10 099\n(100 años)", "hiperparámetros, punto\nde control, mejor fija,\nSMAC-SK", "#fefcbf", "-"),
        (6.09, "Prueba", "500 000–500 029 (30)\n2M: 500 000–\n500 099 (100)", "una sola evaluación\nde cada política final", "#fed7d7", "-"),
        (8.12, "Humo", "900 000+", "solo pruebas\ndel código", "white", "--"),
    ]
    for x, t, sub, uso, c, ls in cajas:
        ax.add_patch(FancyBboxPatch((x + 0.04, 1.4), w - 0.08, 1.6, boxstyle="round,pad=0.03", fc=c, ec="#4a5568", lw=0.8, ls=ls))
        ax.text(x + w / 2, 2.78, t, ha="center", va="center", fontweight="bold", fontsize=8.5)
        ax.text(x + w / 2, 2.0, sub, ha="center", va="center", fontsize=6.8)
        ax.text(x + w / 2, 0.8, uso, ha="center", va="center", fontsize=6.8, color="#2d3748")
    ax.text(5.0, 0.08, "Cada semilla = un año simulado independiente (52 decisiones semanales). Bloques disjuntos, fijados antes de entrenar.",
            ha="center", fontsize=7.2, style="italic")
    fig.savefig(os.path.join(out, "fig_particion.png")); plt.close(fig)


def fig_2M(completa, larga, out):
    fc = json.load(open(os.path.join(completa, "prueba", "final.json")))["tabla"]
    fl = json.load(open(os.path.join(larga, "prueba", "final.json")))["tabla"]
    refs = json.load(open(os.path.join(completa, "referencias.json")))
    Lfija_val = np.mean([r["L"] for r in refs["finalistas"][str(refs["mejor_fija"])]])
    fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.8), gridspec_kw={"width_ratios": [1.35, 1]})
    a = ax[0]
    for m in ("reinforce", "ppo", "ddqn"):
        cur = []
        for f in sorted(glob.glob(os.path.join(larga, f"{m}_s*", "curva.json"))):
            c = json.load(open(f))["curva"]
            cur.append(([x["episodios"] for x in c], [x["L_val"] for x in c]))
        n = min(len(c[0]) for c in cur)
        x = np.array(cur[0][0][:n]) / 1000; Y = np.array([c[1][:n] for c in cur])
        a.plot(x, Y.mean(0), color=COLORES[m], lw=1.2, label=NOMBRES[m])
        a.fill_between(x, Y.min(0), Y.max(0), color=COLORES[m], alpha=0.12, lw=0)
    a.axhline(Lfija_val, color="k", ls="--", lw=0.8, label="mejor fija (val.)")
    a.axvline(2.76, color=GRIS, ls=":", lw=0.8); a.text(3.2, 1712, "corrida\nprincipal", fontsize=7, color=GRIS)
    a.set_xlabel("episodios de entrenamiento (miles; 38,5 mil = 2 000 000 semanas)")
    a.set_ylabel("L en validación (20 semillas)"); a.set_ylim(1640, 1720)
    a.legend(fontsize=7, frameon=False, ncol=2, loc="upper right")
    a.set_title("(a) Curvas de aprendizaje, 5 inicializaciones", fontsize=9, loc="left")
    a = ax[1]
    filas = [("SMAC-SK", "smac_sk"), ("REINFORCE", "reinforce (prom. 5 inic.)"),
             ("PPO", "ppo (prom. 5 inic.)"), ("DDQN", "ddqn (prom. 5 inic.)")]
    for i, (n, k) in enumerate(filas):
        y = len(filas) - 1 - i
        for t, dy, c, lab in ((fc, 0.15, GRIS, "principal: 2 760 ep., 30 semillas"), (fl, -0.15, AZUL, "2M: 38 462 ep., 100 semillas")):
            dp = t[k]["dif_pareada_L_vs_mejor_fija"]
            a.errorbar(dp["media"], y + dy, xerr=dp["ic95"], fmt="o", color=c, capsize=2.5, ms=4, label=lab if i == 0 else None)
    a.axvline(0, color="k", lw=0.8, ls="--")
    a.set_yticks(range(len(filas))); a.set_yticklabels([f[0] for f in filas][::-1])
    a.set_xlabel("Δ L pareado vs mejor fija (prueba)")
    a.legend(fontsize=6.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.28))
    a.set_title("(b) Prueba: ambas corridas", fontsize=9, loc="left")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig_2M.png")); plt.close(fig)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--completa", default="resultados/completa")
    ap.add_argument("--larga", default="resultados/larga_2M")
    ap.add_argument("--out", default="figuras")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    refs = json.load(open(os.path.join(a.completa, "referencias.json")))
    r = fig_datos(refs, escalas_estado(a.out), a.out)
    print("datos:", {k: round(v, 2) for k, v in r.items()})
    fig_particion(a.out)
    if os.path.isdir(a.larga):
        fig_2M(a.completa, a.larga, a.out)
    print("figuras en", a.out)
