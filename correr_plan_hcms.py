#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Orquestador del benchmark HCMS (Fases B y C del plan): los 7 metodos con el MISMO presupuesto de
replicas reales del simulador (--b_sim, defecto 300; se cuentan las llamadas reales a run_once),
objetivo J_mu = ATS_pen + mu*ATS_REF*(C-1), reevaluacion final con r_final replicas frescas, JSON por
corrida (reanudable), ASTRO-DF y SPSA con punto inicial distinto por seed (Sobol).

Metodos: M4 (SMAC-GP+EI), M4RF (SMAC-RF), M7 (SMAC-SK), M8 (SK-Adaptive), M10 (SK-KGCP),
         M11 (ASTRO-DF), M13 (SPSA).

Uso:
  python correr_plan_hcms.py --dry_run                       # estimado de tiempo, no simula
  python correr_plan_hcms.py --metodos M7 --mu 0.25 --n_seeds 3 --n_cores 4 --out pipeline_out/plan_hcms
NO lanzar el benchmark real antes de congelar el simulador (ver RUNBOOK_LANZAMIENTO.md).
"""
import argparse, json, logging, multiprocessing, os, sys, tempfile, time
from pathlib import Path

_DIR = os.path.dirname(os.path.abspath(__file__))
_SC = os.path.join(_DIR, "simulador_corregido")
for _p in (_DIR, _SC):
    while _p in sys.path: sys.path.remove(_p)
    sys.path.insert(0, _p)
sys.path.remove(_SC); sys.path.insert(0, _SC)

import correr_astrodf_rs as base
import correr_multistart as ms   # runners M11 / M13 con punto inicial distinto por seed

log = logging.getLogger("plan_hcms")
SEED_OPT_BASE, SEED_OPT_PASO = 1_000_000, 100_000   # optimizacion: 1.000.000 + 100.000*macro_seed (no choca con 900000+ de la reevaluacion)
N_CORRIDAS_SMAC = 3        # replicas por configuracion en M4, M4RF, M7, M10
# segundos por replica y nucleo (medidos: 50 replicas, 3 procesos: 35 s; 1,8-2,6 s/replica); sobrecosto del algoritmo incluido
SEG_POR_REPLICA = {"M4": 2.6, "M4RF": 3.0, "M7": 2.8, "M8": 2.8, "M10": 3.0, "M11": 2.6, "M13": 2.6, "RS": 2.4, "SA": 2.4}
FRACCION_USADA = {"M11": 1.0}   # ASTRO-DF no inicia una iteracion que exceda el presupuesto (en prueba uso 80 de 150; con 300 ~230)


def _contar(f):
    try: return os.path.getsize(f)
    except OSError: return 0


def _smac_runner(metodo):
    def run(macro_seed: int) -> dict:
        import modulo_comparativa_caja_negra as comp
        b = base.B_SIM
        os.environ["HCMS_SEED_BASE"] = str(SEED_OPT_BASE + macro_seed * SEED_OPT_PASO)   # semillas de simulacion propias de esta macro-semilla
        tmp = tempfile.mkdtemp(prefix=f"hcms_{metodo}_{macro_seed}_")
        os.chdir(tmp)                      # cada corrida en su carpeta (sin choques de archivos de SMAC)
        cf = os.path.join(tmp, "reps.count"); open(cf, "wb").close()
        os.environ["HCMS_COUNT_FILE"] = cf
        try:
            if metodo == "M8":
                # M8: warmup de 10 configs con 2 reps y despues 2-6 reps (media esperada ~4): 10 + (b-20)/4 = 80 trials para b=300
                n_trials = max(10, round(10 + (b - 20) / 4.0))
                res = comp.run_m8_sk_adaptativo(n_trials=n_trials, n_corridas=2, seed=macro_seed)
            else:
                fn = {"M4": comp.run_m4_blackbox, "M4RF": comp.run_m4rf_hpo,
                      "M7": comp.run_m7_sk, "M10": comp.run_m10_kgcp}[metodo]
                res = fn(n_trials=round(b / N_CORRIDAS_SMAC), n_corridas=N_CORRIDAS_SMAC, seed=macro_seed)
        finally:
            os.environ.pop("HCMS_COUNT_FILE", None)
        res["n_evaluaciones"] = _contar(cf)    # replicas REALES
        return res
    return run


def _contado(runner):
    def run(macro_seed: int) -> dict:
        os.environ["HCMS_SEED_BASE"] = str(SEED_OPT_BASE + macro_seed * SEED_OPT_PASO)
        tmp = tempfile.mkdtemp(prefix=f"hcms_ms_{macro_seed}_")
        os.chdir(tmp)
        cf = os.path.join(tmp, "reps.count"); open(cf, "wb").close()
        os.environ["HCMS_COUNT_FILE"] = cf
        try:
            res = runner(macro_seed)
        finally:
            os.environ.pop("HCMS_COUNT_FILE", None)
        res["n_evaluaciones_declaradas"] = res.get("n_evaluaciones")
        # el contador por archivo puede quedar corto en ASTRO-DF (replicas en subprocesos): se usa el mayor de los dos
        res["n_evaluaciones"] = max(_contar(cf), int(res.get("n_evaluaciones_declaradas") or 0))
        return res
    return run


def runners():
    r = {m: _smac_runner(m) for m in ("M4", "M4RF", "M7", "M8", "M10")}
    r["M11"] = _contado(ms._correr_m11_ms)
    r["M13"] = _contado(ms._correr_m13_ms)
    import modulos_rs_sa_hcms as rs_sa
    r["RS"] = _contado(rs_sa.correr_rs)
    r["SA"] = _contado(rs_sa.correr_sa)
    return r


# Con spawn los procesos hijos reimportan este modulo: registrar runners y presupuesto a nivel de modulo (via entorno)
base.B_SIM = int(os.environ.get("B_SIM_MS", "300"))
base.R_FINAL = int(os.environ.get("R_FINAL_MS", "50"))
ms.base.B_SIM = base.B_SIM
base._RUNNERS.update(runners())


def estimado(metodos, n_seeds, n_cores, b_sim, r_final):
    tot = 0.0
    log.info("Estimado de tiempo (seg/replica medidos en este entorno; %d replicas por corrida + %d de reevaluacion)", b_sim, r_final)
    for m in metodos:
        reps = b_sim * FRACCION_USADA.get(m, 1.0) + r_final
        h = n_seeds * reps * SEG_POR_REPLICA[m] / 3600
        tot += h
        log.info("  %-5s %2d seeds x %4.0f replicas = %5.1f h-nucleo (%.1f min por corrida)", m, n_seeds, reps, h, reps * SEG_POR_REPLICA[m] / 60)
    log.info("  Total %.1f h-nucleo -> con %d nucleos ~ %.1f h (agregar 25 %% de margen)", tot, n_cores, tot / max(n_cores, 1))
    return tot


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--metodos", nargs="+", default=["M7"], choices=["M4", "M4RF", "M7", "M8", "M10", "M11", "M13", "RS", "SA"])
    ap.add_argument("--n_seeds", type=int, default=15)
    ap.add_argument("--n_cores", type=int, default=min(4, os.cpu_count() or 2))
    ap.add_argument("--b_sim", type=int, default=300)
    ap.add_argument("--r_final", type=int, default=50)
    ap.add_argument("--mu", type=float, default=0.25)
    ap.add_argument("--out", default="pipeline_out/plan_hcms")
    ap.add_argument("--dry_run", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    estimado(a.metodos, a.n_seeds, a.n_cores, a.b_sim, a.r_final)
    if a.dry_run:
        return
    os.environ["HCMS_MU"] = str(a.mu)          # lo heredan los procesos hijos (spawn)
    os.environ["B_SIM_MS"] = str(a.b_sim); os.environ["R_FINAL_MS"] = str(a.r_final)
    base.B_SIM = a.b_sim; base.R_FINAL = a.r_final
    ms.base.B_SIM = a.b_sim
    from verificar_simulador import verificar
    verificar()
    out = Path(a.out).resolve() / f"mu_{a.mu:g}"   # ruta ABSOLUTA: cada corrida hace chdir a una carpeta temporal
    base.ejecutar(a.metodos, a.n_seeds, a.n_cores, out)


if __name__ == "__main__":
    multiprocessing.set_start_method("spawn", force=True)
    main()
