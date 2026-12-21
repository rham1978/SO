#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
¿Que tan distintos son el simulador de IFORS y el corregido?  Se evalua el MISMO conjunto de configuraciones en ambos,
con las MISMAS semillas, y se comparan (i) niveles de los KPI y (ii) si ordenan las configuraciones igual
(lo que importa para optimizar: correlacion de Spearman/Kendall y solapamiento del top-k).

Uso (desde SO):
  python comparar_simuladores.py --n_cfg 30 --r 3 --n_cores 4 --out comparacion_simuladores
  python comparar_simuladores.py --cfg_json configs.json ...   # lista de configuraciones propias (dicts de las 12 variables)

Configuraciones: la politica vigente + Sobol en la interseccion de rangos de ambos modelos (variables comunes).
Salidas: tabla.csv (una fila por configuracion), resumen.txt, dispersion.png.  Solo agregados.
El simulador de IFORS es LENTO (reintento de examenes cada 10 min): usar pocas replicas y varios nucleos.
"""
import argparse, dataclasses as dc, importlib.util, json, sys, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np

D = Path(__file__).resolve().parent
SIMS = {"ifors": D / "simulador_ifors2026" / "simulador_clinica_baseline.py",
        "corregido": D / "simulador_corregido" / "simulador_clinica_baseline.py"}
# variables comunes a ambos modelos y rango interseccion (IFORS: 1ra 8-30, control 20-70, lab UGD 20-100, eco 10-50, tasas 0.05-0.50)
RANGOS = {"cupos_1ra_semana": (10, 30), "cupos_control_semana": (20, 70), "cupos_laboratorio_ugd": (54, 100),
          "cupos_ecografia_matrona": (25, 50), "cupos_ecografia_ugd": (25, 50),
          "pct_no_contactabilidad": (0.15, 0.30), "pct_bloqueo_1ra": (0.05, 0.35), "pct_bloqueo_post_control": (0.05, 0.35),
          "pct_consultas_vacias": (0.05, 0.50), "num_matronas": (1, 2), "num_agentes_ugd": (1, 2)}
ENT = {"cupos_1ra_semana", "cupos_control_semana", "cupos_laboratorio_ugd", "cupos_ecografia_matrona", "cupos_ecografia_ugd",
       "num_matronas", "num_agentes_ugd"}
KPI = ("tts_full_days_mean", "total_atenciones", "ats_cens_penal_days_mean")
_M = {}


def _sim(nom):
    if nom not in _M:
        spec = importlib.util.spec_from_file_location("sim_" + nom, SIMS[nom]); m = importlib.util.module_from_spec(spec)
        sys.modules["sim_" + nom] = m; spec.loader.exec_module(m); _M[nom] = m
    return _M[nom]


def _aplicar(cfg, v):
    if v is None: return cfg    # politica vigente: capacidad variable y valores por defecto del modelo
    cfg.use_fixed_weekly_capacity = True; cfg.fixed_weekly_capacity = int(round(v["cupos_1ra_semana"]))
    cfg.use_fixed_post_control_hours = True; cfg.fixed_post_control_capacity = int(round(v["cupos_control_semana"]))
    cfg.ugd_lab_per_week = int(round(v["cupos_laboratorio_ugd"])); cfg.mat_us_per_week = int(round(v["cupos_ecografia_matrona"]))
    cfg.ugd_us_per_week = int(round(v["cupos_ecografia_ugd"])); cfg.not_contactable_p = float(v["pct_no_contactabilidad"])
    cfg.blocked_pct = float(v["pct_bloqueo_1ra"]); cfg.blocked_pct_post_control = float(v["pct_bloqueo_post_control"])
    cfg.empty_control_p_ugd = float(v["pct_consultas_vacias"]); cfg.matrona_capacity = int(round(v["num_matronas"]))
    cfg.agent_capacity = int(round(v["num_agentes_ugd"]))
    return cfg


def _eval(a):
    nom, i, v, r, seed0 = a
    m = _sim(nom); cfg = dc.replace(m.CFG); cfg.benchmark_mode = True; _aplicar(cfg, v)
    t = time.time(); res = m.run_once(seed_offset=seed0 + r, cfg=cfg)
    return nom, i, r, time.time() - t, {k: float(res[k]) for k in KPI if k in res}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n_cfg", type=int, default=30); ap.add_argument("--r", type=int, default=3)
    ap.add_argument("--n_cores", type=int, default=4); ap.add_argument("--seed0", type=int, default=900_000)
    ap.add_argument("--cfg_json"); ap.add_argument("--out", default="comparacion_simuladores")
    ap.add_argument("--solo", choices=["ifors", "corregido"], help="correr solo un simulador (para repartir el trabajo)")
    a = ap.parse_args(); out = Path(a.out); out.mkdir(exist_ok=True, parents=True)
    if a.cfg_json:
        cfgs = [None] + json.load(open(a.cfg_json))
    else:
        from scipy.stats import qmc
        u = qmc.Sobol(len(RANGOS), seed=1).random(a.n_cfg); nom = list(RANGOS); cfgs = [None]
        for row in u:
            cfgs.append({k: (int(round(lo + x * (hi - lo))) if k in ENT else float(lo + x * (hi - lo)))
                         for x, (k, (lo, hi)) in zip(row, RANGOS.items())})
    sims = [a.solo] if a.solo else ["ifors", "corregido"]
    tareas = [(s, i, v, r, a.seed0) for s in sims for i, v in enumerate(cfgs) for r in range(a.r)]
    print(f"{len(cfgs)} configuraciones x {a.r} replicas x {len(sims)} simuladores = {len(tareas)} corridas", flush=True)
    t0 = time.time()
    with Pool(a.n_cores) as p: res = p.map(_eval, tareas, chunksize=1)
    print(f"listo en {(time.time()-t0)/60:.1f} min", flush=True)
    tab = {}
    for nom, i, r, dt, k in res:
        for kk, vv in k.items(): tab.setdefault((nom, i), {}).setdefault(kk, []).append(vv)
        tab[(nom, i)].setdefault("seg", []).append(dt)
    import csv
    with open(out / "tabla.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["cfg", "simulador", *KPI, "seg_por_replica"])
        for (nom, i), d in sorted(tab.items()):
            w.writerow([i, nom, *[round(float(np.mean(d[k])), 2) if k in d else "" for k in KPI], round(float(np.mean(d["seg"])), 1)])
    L = []
    if len(sims) == 2:
        from scipy.stats import spearmanr, kendalltau
        idx = [i for i in range(1, len(cfgs))]
        for kpi in ("tts_full_days_mean", "total_atenciones"):
            x = np.array([np.mean(tab[("ifors", i)][kpi]) for i in idx]); y = np.array([np.mean(tab[("corregido", i)][kpi]) for i in idx])
            rho = spearmanr(x, y)[0]; tau = kendalltau(x, y)[0]; k = max(3, len(idx) // 5)
            sol = len(set(np.argsort(x)[:k]) & set(np.argsort(y)[:k]))
            L.append(f"{kpi}: Spearman={rho:.2f} Kendall={tau:.2f}  top-{k} comun={sol}/{k}  media IFORS={x.mean():.1f} corregido={y.mean():.1f} dif={y.mean()-x.mean():+.1f}")
        i0 = 0
        L.append("Politica vigente (cfg 0): " + "; ".join(f"{s}: tts={np.mean(tab[(s,0)]['tts_full_days_mean']):.1f}" for s in sims))
        try:
            import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(4.5, 4.2)); ax.scatter(x, y, s=14); lo, hi = min(x.min(), y.min()), max(x.max(), y.max())
            ax.plot([lo, hi], [lo, hi], "k--", lw=.8); ax.set_xlabel("TTS simulador IFORS (dias)"); ax.set_ylabel("TTS simulador corregido (dias)")
            ax.set_title(f"Spearman={rho:.2f}"); fig.tight_layout(); fig.savefig(out / "dispersion.png", dpi=200)
        except Exception as e: L.append(f"(sin grafico: {e})")
    L.append("Tiempo medio por replica: " + ", ".join(f"{s}={np.mean([np.mean(d['seg']) for (n,_),d in tab.items() if n==s]):.0f}s" for s in sims))
    (out / "resumen.txt").write_text("\n".join(L) + "\n"); print("\n".join(L))


if __name__ == "__main__":
    main()
