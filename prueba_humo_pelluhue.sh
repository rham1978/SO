#!/usr/bin/env bash
# Prueba de humo (~5 min): 3 metodos, 2 seeds, presupuesto minimo. Verifica entorno, simulador congelado, guardado de resultados
# y conteo de replicas. NO es el benchmark.   Uso: bash prueba_humo_pelluhue.sh [N_NUCLEOS]
set -euo pipefail
N=${1:-8}
cd "$(dirname "$0")"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1   # un hilo numerico por proceso: sin esto, N procesos x todos los hilos saturan el equipo
python verificar_simulador.py
rm -rf pipeline_out/humo
python correr_plan_hcms.py --metodos M7 M11 RS --n_seeds 2 --b_sim 30 --r_final 3 --mu 0.25 --n_cores "$N" --out pipeline_out/humo 2>&1 | grep -v WARNING | tail -8
python - <<'PY'
import glob, json, sys
fs = sorted(glob.glob("pipeline_out/humo/mu_0.25/resultado_*.json"))
print(f"\nResultados guardados: {len(fs)} (esperado 6)")
ok = len(fs) == 6
for f in fs:
    d = json.load(open(f)); n = d.get("n_eval_usadas")
    print(f"  {f.split('/')[-1]:28s} replicas={n}  J_reeval={d['reeval']['media']:.1f}")
    ok &= n is not None and 3 <= n <= 40   # ASTRO-DF con presupuesto 30 solo alcanza a evaluar x0 (3 replicas)
print("\nPRUEBA DE HUMO:", "OK" if ok else "FALLO (revisar el log)")
sys.exit(0 if ok else 1)
PY
