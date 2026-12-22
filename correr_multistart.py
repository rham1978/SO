#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ASTRO-DF (M11) y SPSA (M13) con punto de partida distinto por macro-seed.
Reutiliza el orquestador de correr_astrodf_rs.py (re-evaluación con r_final,
JSON por corrida, reanudable). Salida en un directorio aparte para no mezclar
con los resultados de IFORS.

Uso (prueba de humo, no simula nada pesado):
    python correr_multistart.py --solo_puntos
Corrida real, 5 seeds primero:
    python correr_multistart.py --modulos M11 M13 --n_seeds 5 --n_cores 4 --out pipeline_out/resultados_multistart
"""
# HCMS: usar el simulador corregido (simulador_corregido/) antes que el de la raiz
import sys as _s, os as _o
_D = _o.path.dirname(_o.path.abspath(__file__)); _SC = _o.path.join(_D, 'simulador_corregido')
for _p in (_D, _SC):
    while _p in _s.path: _s.path.remove(_p)
    _s.path.insert(0, _p)
_s.path.remove(_SC); _s.path.insert(0, _SC)
import argparse, logging, multiprocessing, os, sys
from pathlib import Path

_DIR = os.path.dirname(os.path.abspath(__file__))
if _DIR not in sys.path:
    sys.path.insert(0, _DIR)

import correr_astrodf_rs as base
from puntos_iniciales import x0_dict

log = logging.getLogger("multistart")


def _correr_m11_ms(macro_seed: int) -> dict:
    import modulo_11_astrodf as m11
    import modulo_comparativa_caja_negra as comp
    # ASTRO-DF consumió ~36 réplicas por iteración en IFORS (5 iter -> 180 réplicas)
    max_iter = 200   # el tope real es el presupuesto de replicas (max_reps)
    x0 = x0_dict(macro_seed, m11)
    log.info("M11 seed=%d x0=%s", macro_seed, x0)
    res = m11.optimizar_astro_df(
        x0=x0, seed=macro_seed, max_iter=max_iter, n_workers=1,
        objetivo="J_hcms", max_reps=base.B_SIM,
        guardar_json=f"resultado_m11_ms_seed{macro_seed:02d}_tmp.json")
    hist = res.historia_costos
    return {
        "modulo": "M11", "costo_incumbente": float(res.costo_incumbente),
        "tiempo_seg": float(res.tiempo_seg),
        "n_evaluaciones": int(getattr(res, "reps_total", sum(e.get("n_reps", 1) for e in hist))),
        "incumbente": comp._incumbente_a_dict(res.incumbente),
        "historia_costos": hist,
        "conv_eval": comp._convergencia_iterativa(hist),
        "conv_time": comp._tiempos_convergencia(hist),
        "seed": macro_seed, "x0": x0,
    }


def _correr_m13_ms(macro_seed: int) -> dict:
    import modulo13_spsa as m13
    import modulo_comparativa_caja_negra as comp
    n_reps = 5
    # cada iteracion evalua x+, x- y el nuevo iterado (3 evaluaciones de n_reps) y x0 una vez: B = n_reps*(1 + 3*max_iter)
    max_iter = max(1, (base.B_SIM // n_reps - 1) // 3)
    x0 = x0_dict(macro_seed, m13)
    log.info("M13 seed=%d x0=%s", macro_seed, x0)
    res = m13.optimizar_spsa(
        x0=x0, seed=macro_seed, max_iter=max_iter, n_reps=n_reps, n_workers=1,
        objetivo="J_hcms",
        guardar_json=f"resultado_m13_ms_seed{macro_seed:02d}_tmp.json")
    hist = res.historia_costos
    return {
        "modulo": "M13", "costo_incumbente": float(res.costo_incumbente),
        "tiempo_seg": float(res.tiempo_seg),
        "n_evaluaciones": (1 + 3 * (len(hist) - 1)) * n_reps,
        "incumbente": comp._incumbente_a_dict(res.incumbente),
        "historia_costos": hist,
        "conv_eval": comp._convergencia_iterativa(hist, evals_por_iter=3 * n_reps),
        "conv_time": comp._tiempos_convergencia(hist),
        "seed": macro_seed, "x0": x0,
    }


base._RUNNERS.update({"M11": _correr_m11_ms, "M13": _correr_m13_ms})
# Con spawn, los procesos hijos reimportan este módulo: el presupuesto viaja por variable de entorno
base.B_SIM = int(os.environ.get("B_SIM_MS", "300"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modulos", nargs="+", default=["M11", "M13"], choices=["M11", "M13"])
    ap.add_argument("--n_seeds", type=int, default=5)
    ap.add_argument("--n_cores", type=int, default=min(4, os.cpu_count() or 2))
    ap.add_argument("--out", default="pipeline_out/resultados_multistart")
    ap.add_argument("--b_sim", type=int, default=300,
                    help="Presupuesto de réplicas del simulador por corrida (plan nuevo: 300).")
    ap.add_argument("--solo_puntos", action="store_true",
                    help="Solo imprime los puntos de partida y termina.")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    if a.solo_puntos:
        import modulo_11_astrodf as m11
        for s in range(a.n_seeds):
            print(s, x0_dict(s, m11))
        return
    os.environ["B_SIM_MS"] = str(a.b_sim)   # heredada por los procesos spawn
    base.B_SIM = a.b_sim
    from verificar_simulador import verificar
    verificar()   # aborta si el simulador no es la versión congelada
    base.ejecutar(a.modulos, a.n_seeds, a.n_cores, Path(a.out))


if __name__ == "__main__":
    multiprocessing.set_start_method("spawn", force=True)
    main()
