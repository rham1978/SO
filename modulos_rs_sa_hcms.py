#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Random Search (RS) y Simulated Annealing (SA, Alrefaei & Andradottir 1999) para el benchmark HCMS.
Mismo simulador congelado, mismo objetivo J_hcms, mismas 12 variables/rangos y mismo presupuesto de replicas
reales (b_sim=300) que los demas metodos.

  RS : b/3 configuraciones uniformes en el espacio de decision x 3 replicas cada una.
  SA : temperatura constante, vecindario = re-muestrear UNA variable; en cada iteracion se evaluan x y z con
       L=3 replicas y se ACUMULAN las replicas por configuracion (A[x]/C[x]) -> 2L = 6 replicas por iteracion
       (50 iteraciones con b=300). Punto inicial: Sobol distinto por macro-semilla (igual que ASTRO-DF y SPSA).
       Temperatura T = 5 dias de J (~1,6 % de ATS_REF; del orden del ruido de una media de 3 replicas); sin afinar.

Semillas de simulacion: HCMS_SEED_BASE (rango propio por macro-semilla) + contador.
"""
import dataclasses, os, time
import numpy as np

_ENT = {"cupos_1ra_semana", "cupos_control_semana", "cupos_laboratorio_ugd", "cupos_laboratorio_matrona",
        "cupos_ecografia_matrona", "cupos_ecografia_ugd", "num_matronas", "num_agentes_ugd"}
OBJ = "J_hcms"
T_SA = 5.0
L_SA = 3


def _cfg(vals):
    from simulador_clinica_baseline import SimConfig
    c = SimConfig()
    c.benchmark_mode = True
    c.use_fixed_weekly_capacity = True;    c.fixed_weekly_capacity = int(round(vals["cupos_1ra_semana"]))
    c.use_fixed_post_control_hours = True; c.fixed_post_control_capacity = int(round(vals["cupos_control_semana"]))
    c.ugd_lab_per_week = int(round(vals["cupos_laboratorio_ugd"]))
    c.mat_lab_per_week = int(round(vals["cupos_laboratorio_matrona"]))
    c.mat_us_per_week = int(round(vals["cupos_ecografia_matrona"]))
    c.ugd_us_per_week = int(round(vals["cupos_ecografia_ugd"]))
    c.not_contactable_p = float(vals["pct_no_contactabilidad"])
    c.blocked_pct = float(vals["pct_bloqueo_1ra"])
    c.blocked_pct_post_control = float(vals["pct_bloqueo_post_control"])
    c.empty_control_p_ugd = float(vals["pct_consultas_vacias"])
    c.matrona_capacity = int(round(vals["num_matronas"]))
    c.agent_capacity = int(round(vals["num_agentes_ugd"]))
    return c


class _Sim:
    def __init__(self):
        self.seed = int(os.environ.get("HCMS_SEED_BASE", "0")); self.n = 0

    def media(self, vals, L):
        from simulador_clinica_baseline import run_once
        cfg = _cfg(vals); xs = []
        for _ in range(L):
            xs.append(float(run_once(seed_offset=self.seed, cfg=cfg)[OBJ])); self.seed += 1; self.n += 1
        return float(np.mean(xs))


def _rangos():
    import modulo_comparativa_caja_negra as comp
    return comp.PARAM_NAMES, comp.PARAM_RANGES


def _muestra(rng, nombres, rangos):
    v = {}
    for n in nombres:
        lo, hi = rangos[n]
        v[n] = int(rng.integers(lo, hi + 1)) if n in _ENT else float(lo + rng.random() * (hi - lo))
    return v


def correr_rs(macro_seed, b_sim=None, n_reps=3):
    import correr_astrodf_rs as base
    b = int(b_sim or base.B_SIM); nombres, rangos = _rangos()
    rng = np.random.default_rng(macro_seed); sim = _Sim(); t0 = time.time()
    hist, mejor, mejor_v = [], float("inf"), None
    for t in range(b // n_reps):
        v = _muestra(rng, nombres, rangos); f = sim.media(v, n_reps)
        if f < mejor: mejor, mejor_v = f, dict(v)
        hist.append({"iter": t, "costo": round(f, 4), "n_reps": n_reps, "mejor_hasta_ahora": round(mejor, 4),
                     "t_seg": round(time.time() - t0, 2)})
    return {"modulo": "RS", "costo_incumbente": round(mejor, 4), "tiempo_seg": round(time.time() - t0, 2),
            "n_evaluaciones": sim.n, "incumbente": mejor_v, "historia_costos": hist, "seed": macro_seed}


def correr_sa(macro_seed, b_sim=None, L=L_SA, temp=T_SA):
    import correr_astrodf_rs as base
    import modulo_11_astrodf as m11
    from puntos_iniciales import x0_dict
    b = int(b_sim or base.B_SIM); nombres, rangos = _rangos()
    rng = np.random.default_rng(macro_seed); sim = _Sim(); t0 = time.time()
    x = x0_dict(macro_seed, m11)
    key = lambda v: tuple(int(v[n]) if n in _ENT else round(float(v[n]), 3) for n in nombres)
    A, C, V = {}, {}, {}
    hist = []
    for k in range(max(5, b // (2 * L))):
        z = dict(x); n = nombres[int(rng.integers(0, len(nombres)))]; lo, hi = rangos[n]
        z[n] = int(rng.integers(lo, hi + 1)) if n in _ENT else float(lo + rng.random() * (hi - lo))
        for s in (x, z):
            kk = key(s); f = sim.media(s, L)
            A[kk] = A.get(kk, 0.0) + f * L; C[kk] = C.get(kk, 0) + L; V.setdefault(kk, dict(s))
        fx, fz = A[key(x)] / C[key(x)], A[key(z)] / C[key(z)]
        if rng.random() < np.exp(-max(fz - fx, 0.0) / temp):
            x = z
        km = min(A, key=lambda q: A[q] / C[q])
        hist.append({"iter": k, "costo": round(fz, 4), "mejor_hasta_ahora": round(A[km] / C[km], 4),
                     "t_seg": round(time.time() - t0, 2)})
    km = min(A, key=lambda q: A[q] / C[q])
    return {"modulo": "SA", "costo_incumbente": round(A[km] / C[km], 4), "tiempo_seg": round(time.time() - t0, 2),
            "n_evaluaciones": sim.n, "incumbente": V[km], "historia_costos": hist, "seed": macro_seed,
            "x0": x0_dict(macro_seed, m11), "temp": temp, "L": L}
