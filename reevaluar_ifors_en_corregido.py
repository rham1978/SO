"""Reevalua en el simulador CORREGIDO las configuraciones finales que cada metodo encontro en IFORS (simulador antiguo).
Responde: ¿el ranking de IFORS se mantiene si las mismas decisiones se miden con el modelo corregido?
Mismas semillas comunes para todas las configuraciones (900000+r). Solo agregados; sin datos de pacientes.
Uso: python reevaluar_ifors_en_corregido.py --ifors resultados_ifors --r 20 --n_cores 4 --out analisis_ifors_en_corregido
"""
import argparse, glob, json, os, sys, copy, dataclasses as dc
from concurrent.futures import ProcessPoolExecutor
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.join(AQUI, "simulador_corregido")
KPIS = ["tts_full_days_mean", "ats_cens_penal_days_mean", "J_hcms", "C_recursos", "total_atenciones",
        "circuito_completo_estricto", "n_sin_atencion_total"]


def aplicar(cfg, c):
    """Mismo mapeo que modulo4_smac_v2 de IFORS (nombres IFORS -> SimConfig)."""
    if "horas_especialista_1ra" in c: cfg.fixed_weekly_capacity = int(c["horas_especialista_1ra"]); cfg.use_fixed_weekly_capacity = True
    if "horas_control_post" in c: cfg.fixed_post_control_capacity = int(c["horas_control_post"]); cfg.use_fixed_post_control_hours = True
    if "cupos_laboratorio_ugd" in c: cfg.ugd_lab_per_week = int(c["cupos_laboratorio_ugd"])
    if "cupos_ecografia_matrona" in c: cfg.mat_us_per_week = int(c["cupos_ecografia_matrona"])
    if "cupos_ecografia_ugd" in c: cfg.ugd_us_per_week = int(c["cupos_ecografia_ugd"])
    if "dias_publicacion" in c: cfg.publish_lead_workdays = int(c["dias_publicacion"])
    if "pct_bloqueo_1ra" in c: cfg.blocked_pct = float(c["pct_bloqueo_1ra"])
    if "pct_consultas_vacias" in c: cfg.empty_control_p_ugd = float(c["pct_consultas_vacias"])
    if "num_matronas" in c: cfg.matrona_capacity = int(c["num_matronas"])
    if "num_agentes_ugd" in c: cfg.agent_capacity = int(c["num_agentes_ugd"])
    if "pct_no_contactabilidad" in c: cfg.not_contactable_p = float(c["pct_no_contactabilidad"])
    if "pct_bloqueo_post_control" in c: cfg.blocked_pct_post_control = float(c["pct_bloqueo_post_control"])
    return cfg


def _worker(args):
    cfgd, r = args
    if SIM not in sys.path: sys.path.insert(0, SIM)
    import simulador_clinica_baseline as m
    c = m.SimConfig(**cfgd); c.benchmark_mode = True
    res = m.run_once(seed_offset=900000 + r, cfg=c)
    return {k: float(res[k]) for k in KPIS}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ifors", default="resultados_ifors"); ap.add_argument("--r", type=int, default=20)
    ap.add_argument("--n_cores", type=int, default=4); ap.add_argument("--out", default="analisis_ifors_en_corregido")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    sys.path.insert(0, SIM); import simulador_clinica_baseline as m
    base = m.SimConfig(); base.benchmark_mode = True
    items = [("Incumbente", -1, copy.deepcopy(base), {})]
    for f in sorted(glob.glob(os.path.join(a.ifors, "resultado_*_seed*.json"))):
        j = json.load(open(f)); c = j.get("incumbente") or {}
        if not c: continue
        items.append((j["modulo"], int(j["macro_seed"]), aplicar(copy.deepcopy(base), c), c))
    print(len(items), "configuraciones x", a.r, "replicas =", len(items) * a.r, "corridas", flush=True)
    tareas = [(dc.asdict(cfg), r) for (_, _, cfg, _) in items for r in range(a.r)]
    with ProcessPoolExecutor(a.n_cores) as ex:
        out = list(ex.map(_worker, tareas, chunksize=4))
    filas = []
    for i, (mod, seed, cfg, c) in enumerate(items):
        reps = out[i * a.r:(i + 1) * a.r]
        fila = {"metodo": mod, "seed": seed, "config_ifors": c, "r": a.r}
        for k in KPIS: fila[k] = float(np.mean([x[k] for x in reps]))
        filas.append(fila)
    json.dump(filas, open(os.path.join(a.out, "reevaluacion.json"), "w"), indent=1)
    print("listo ->", os.path.join(a.out, "reevaluacion.json"))


if __name__ == "__main__":
    main()
