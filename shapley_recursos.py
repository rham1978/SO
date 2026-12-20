#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Valor de Shapley de cada variable de decision sobre la mejora de ATS_pen (juego cooperativo con el DES
como funcion caracteristica).

  Jugadores : variables de decision (--jugadores recursos = 8 del indice C; todas = las 12).
  Coalicion S: las variables de S toman el valor de la configuracion optimizada; las demas, el de la politica
               vigente (Current). v(S) = ATS_pen(Current) - ATS_pen(S)  [dias ganados]  (tambien se guarda
               J = ATS_pen + mu*ATS_REF*(C-1) y C).
  Shapley_i = sum_S |S|!(n-|S|-1)!/n! [ v(S u {i}) - v(S) ]   (exacto: se evalua cada una de las 2^n coaliciones).
  Semillas comunes 900000+r para TODAS las coaliciones (misma comparacion pareada que el benchmark).

Uso (desde la carpeta SO, con el venv activo):
  python shapley_recursos.py --res pipeline_out/plan_hcms/mu_0.25 --metodo M7 --r 20 --n_cores 8 --out shapley_out
  python shapley_recursos.py --config_json config.json ...     # config propia {variable: valor}
  python shapley_recursos.py --prueba                          # humo: 3 jugadores, 2 replicas

Costo: 2^n coaliciones x r replicas (8 jugadores, r=20: 5.120 replicas; 12 jugadores, r=10: 40.960).
Solo agregados (sin datos de pacientes). El simulador congelado NO se modifica.
"""
import argparse, dataclasses as dc, glob, itertools, json, math, os, sys, time
from multiprocessing import Pool
from pathlib import Path

_DIR = os.path.dirname(os.path.abspath(__file__)); _SC = os.path.join(_DIR, "simulador_corregido")
for _p in (_DIR, _SC):
    while _p in sys.path: sys.path.remove(_p)
    sys.path.insert(0, _p)
sys.path.remove(_SC); sys.path.insert(0, _SC)
import numpy as np

ATS_REF, MU = 308.0, 0.25
RECURSOS = ["cupos_1ra_semana", "cupos_control_semana", "cupos_laboratorio_ugd", "cupos_laboratorio_matrona",
            "cupos_ecografia_matrona", "cupos_ecografia_ugd", "num_matronas", "num_agentes_ugd"]
TASAS = ["pct_no_contactabilidad", "pct_bloqueo_1ra", "pct_bloqueo_post_control", "pct_consultas_vacias"]
SEED0 = 900_000


def _aplicar(cfg, var, v):
    if var == "cupos_1ra_semana":        cfg.use_fixed_weekly_capacity = True; cfg.fixed_weekly_capacity = int(round(v))
    elif var == "cupos_control_semana":  cfg.use_fixed_post_control_hours = True; cfg.fixed_post_control_capacity = int(round(v))
    elif var == "cupos_laboratorio_ugd": cfg.ugd_lab_per_week = int(round(v))
    elif var == "cupos_laboratorio_matrona": cfg.mat_lab_per_week = int(round(v))
    elif var == "cupos_ecografia_matrona":   cfg.mat_us_per_week = int(round(v))
    elif var == "cupos_ecografia_ugd":       cfg.ugd_us_per_week = int(round(v))
    elif var == "num_matronas":          cfg.matrona_capacity = int(round(v))
    elif var == "num_agentes_ugd":       cfg.agent_capacity = int(round(v))
    elif var == "pct_no_contactabilidad": cfg.not_contactable_p = float(v)
    elif var == "pct_bloqueo_1ra":       cfg.blocked_pct = float(v)
    elif var == "pct_bloqueo_post_control": cfg.blocked_pct_post_control = float(v)
    elif var == "pct_consultas_vacias":  cfg.empty_control_p_ugd = float(v)
    else: raise KeyError(var)


def _cfg_current():
    from simulador_clinica_baseline import SimConfig
    c = SimConfig(); c.benchmark_mode = True
    c.use_fixed_weekly_capacity = False; c.use_fixed_post_control_hours = False
    c.blocked_pct = 0.32; c.publish_lead_workdays = 5; c.not_contactable_p = 0.30; c.agent_capacity = 1
    c.blocked_pct_post_control = 0.34; c.empty_control_p_ugd = 0.30
    return c


def _eval(args):
    """(coalicion como tuple de variables, dict optimo, r) -> (ATS_pen, J, C) de la replica r."""
    coal, opt, r = args
    from simulador_clinica_baseline import run_once
    cfg = _cfg_current()
    for var in coal: _aplicar(cfg, var, opt[var])
    res = run_once(seed_offset=SEED0 + r, cfg=cfg)
    return float(res["ats_cens_penal_days_mean"]), float(res["J_hcms"]), float(res["C_recursos"])


def shapley_exacto(jugadores, valor):
    n = len(jugadores); phi = {j: 0.0 for j in jugadores}
    for j in jugadores:
        otros = [k for k in jugadores if k != j]
        for m in range(n):
            w = math.factorial(m) * math.factorial(n - m - 1) / math.factorial(n)
            for S in itertools.combinations(otros, m):
                phi[j] += w * (valor[frozenset(S) | {j}] - valor[frozenset(S)])
    return phi


def cargar_optimo(a):
    if a.config_json:
        return json.load(open(a.config_json)), "config_json"
    mejores = []
    for f in glob.glob(str(Path(a.res) / f"resultado_{a.metodo}_seed*.json")):
        r = json.load(open(f)); mejores.append((r["reeval"]["media"], f, r["incumbente"]))
    if not mejores: raise SystemExit(f"No hay resultados de {a.metodo} en {a.res}")
    mejores.sort(key=lambda t: t[0])
    if a.seleccion == "mediana": j, f, inc = mejores[len(mejores) // 2]
    else: j, f, inc = mejores[0]
    return inc, f"{os.path.basename(f)} (J={j:.1f}, {a.seleccion})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--res", default="pipeline_out/plan_hcms/mu_0.25")
    ap.add_argument("--metodo", default="M7")
    ap.add_argument("--seleccion", choices=["mejor", "mediana"], default="mediana")
    ap.add_argument("--config_json")
    ap.add_argument("--jugadores", choices=["recursos", "todas"], default="recursos")
    ap.add_argument("--r", type=int, default=20)
    ap.add_argument("--n_cores", type=int, default=4)
    ap.add_argument("--out", default="shapley_out")
    ap.add_argument("--prueba", action="store_true")
    a = ap.parse_args()
    out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)

    if a.prueba:
        opt = {"cupos_1ra_semana": 25, "cupos_control_semana": 60, "cupos_laboratorio_ugd": 70}
        jug, origen, a.r = list(opt), "prueba", 2
    else:
        opt, origen = cargar_optimo(a)
        jug = RECURSOS + (TASAS if a.jugadores == "todas" else [])
    n = len(jug); coaliciones = [frozenset(S) for m in range(n + 1) for S in itertools.combinations(jug, m)]
    print(f"Optimo: {origen}; {n} jugadores, {len(coaliciones)} coaliciones x {a.r} replicas = {len(coaliciones)*a.r} replicas", flush=True)

    tareas = [(tuple(sorted(S)), opt, r) for S in coaliciones for r in range(a.r)]
    t0 = time.time()
    with Pool(a.n_cores) as p:
        sal = p.map(_eval, tareas, chunksize=4)
    print(f"Simulacion terminada en {(time.time()-t0)/60:.1f} min", flush=True)

    ats, J, C = {}, {}, {}
    for i, S in enumerate(coaliciones):
        blk = np.array(sal[i * a.r:(i + 1) * a.r])
        ats[S], J[S], C[S] = blk[:, 0].mean(), blk[:, 1].mean(), blk[:, 2].mean()
    vac = frozenset()
    v_ats = {S: ats[vac] - ats[S] for S in coaliciones}     # dias ganados
    v_J = {S: J[vac] - J[S] for S in coaliciones}           # mejora del objetivo
    phi_ats, phi_J = shapley_exacto(jug, v_ats), shapley_exacto(jug, v_J)
    total, total_J = v_ats[frozenset(jug)], v_J[frozenset(jug)]
    # intervalo bootstrap sobre replicas (semillas comunes)
    filas = []
    for j in jug:
        filas.append(dict(variable=j, optimo=opt[j], shapley_ATS_dias=phi_ats[j],
                          pct_de_la_mejora_ATS=100 * phi_ats[j] / total if total else float("nan"),
                          shapley_J=phi_J[j], pct_de_la_mejora_J=100 * phi_J[j] / total_J if total_J else float("nan"),
                          valor_solo_ATS=v_ats[frozenset([j])]))
    filas.sort(key=lambda d: -d["shapley_J"])
    res = dict(origen=origen, n_jugadores=n, r=a.r, ATS_current=ats[vac], ATS_optimo=ats[frozenset(jug)],
               C_optimo=C[frozenset(jug)], mejora_total_ATS=total, mejora_total_J=total_J,
               suma_shapley_ATS=sum(phi_ats.values()), filas=filas)
    (out / "shapley.json").write_text(json.dumps(res, indent=1, default=float))
    import csv
    with open(out / "shapley.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0])); w.writeheader(); w.writerows(filas)
    print(f"\nATS_pen vigente {ats[vac]:.1f} -> optimo {ats[frozenset(jug)]:.1f} (mejora {total:.1f} d); suma Shapley {sum(phi_ats.values()):.1f}")
    print(f"{'variable':28s} {'optimo':>8s} {'Shapley ATS (d)':>16s} {'% ATS':>7s} {'Shapley J':>10s} {'% J':>6s}")
    for d in filas:
        print(f"{d['variable']:28s} {d['optimo']:8.3g} {d['shapley_ATS_dias']:16.1f} {d['pct_de_la_mejora_ATS']:7.1f} {d['shapley_J']:10.1f} {d['pct_de_la_mejora_J']:6.1f}")
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        fs = sorted(filas, key=lambda d: d["shapley_ATS_dias"])
        fig, ax = plt.subplots(figsize=(7, 4)); ax.barh([d["variable"] for d in fs], [d["shapley_ATS_dias"] for d in fs])
        ax.set_xlabel("Valor de Shapley sobre la reduccion de ATS_pen (dias)"); ax.grid(alpha=.3, axis="x")
        fig.tight_layout(); fig.savefig(out / "shapley.png", dpi=200)
    except Exception as e:
        print("(sin grafico:", e, ")")


if __name__ == "__main__":
    main()
