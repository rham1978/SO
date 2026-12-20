#!/usr/bin/env bash
# Lanzamiento del benchmark HCMS en la maquina de Pelluhue. Reanudable: si se interrumpe, volver a ejecutar el mismo comando
# (correr_plan_hcms.py omite las corridas cuyo JSON ya existe).
#   bash lanzar_pelluhue.sh <N_NUCLEOS> [principal|sensibilidad|todo]
set -euo pipefail
N=${1:?uso: bash lanzar_pelluhue.sh <N_NUCLEOS> [principal|sensibilidad|todo]}
FASE=${2:-principal}
MU=${MU_ESTRELLA:-0.25}
SEEDS=${N_SEEDS:-15}     # para una primera tanda corta: N_SEEDS=5 bash lanzar_pelluhue.sh ... (despues se amplia a 15 sin repetir)
cd "$(dirname "$0")"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1   # un hilo numerico por proceso: sin esto, N procesos x todos los hilos saturan el equipo
mkdir -p pipeline_out/logs
REG=pipeline_out/logs/entorno_$(date +%Y%m%d_%H%M%S).txt
{ echo "inicio: $(date -Is)"; echo "commit: $(git rev-parse HEAD)"; echo "nucleos: $N"; python --version
  pip list 2>/dev/null | grep -i -E "^(smac|configspace|scikit-learn|numpy|scipy|simpy|pandas) "; } > "$REG"
python verificar_simulador.py | tee -a "$REG"
if [[ "$FASE" == "principal" || "$FASE" == "todo" ]]; then
  python correr_plan_hcms.py --metodos M4 M4RF M7 M8 M10 M11 M13 RS SA --n_seeds "$SEEDS" --mu "$MU" --n_cores "$N" \
    --out pipeline_out/plan_hcms 2>&1 | tee -a pipeline_out/logs/principal.log
fi
if [[ "$FASE" == "sensibilidad" || "$FASE" == "todo" ]]; then
  for M in 0 0.5 0.1; do   # sensibilidad al peso mu con las tres variantes SMAC (GP=M4, RF=M4RF, SK=M7); mu=0 = solo ATS (como IFORS)
    python correr_plan_hcms.py --metodos M4 M4RF M7 --n_seeds "$SEEDS" --mu "$M" --n_cores "$N" \
      --out pipeline_out/plan_hcms 2>&1 | tee -a pipeline_out/logs/sensibilidad_mu$M.log
  done
fi
echo "fin: $(date -Is)" | tee -a "$REG"
