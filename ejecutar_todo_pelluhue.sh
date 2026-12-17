#!/usr/bin/env bash
# TODO EN UNO para Pelluhue, pensado para conexion lenta o inestable: se lanza una vez y sigue solo en segundo plano
# (aunque se cierre la terminal). Instala, verifica el simulador, hace la prueba de humo, corre el benchmark principal y la
# sensibilidad, y deja los resultados en resultados_hcms.tar.gz.
#   bash ejecutar_todo_pelluhue.sh [N_PROCESOS]     -> lanza (pide la clave de sudo una vez); N por defecto 16
#   N_SEEDS=5 bash ejecutar_todo_pelluhue.sh 6      -> primera tanda corta con 5 seeds (despues se amplia a 15 repitiendo con N_SEEDS=15)
#   bash ejecutar_todo_pelluhue.sh estado           -> muestra el avance en pocas lineas
set -uo pipefail
cd "$(dirname "$0")"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1   # un hilo numerico por proceso: sin esto, N procesos x todos los hilos saturan el equipo
mkdir -p pipeline_out/logs
EST=pipeline_out/ESTADO.txt
if [[ "${1:-}" == "estado" ]]; then
  echo "== $(date '+%F %T') =="; cat "$EST" 2>/dev/null || echo "sin estado todavia"
  SD=${N_SEEDS:-15}
  echo "principal: $(ls pipeline_out/plan_hcms/mu_0.25/resultado_*.json 2>/dev/null | wc -l)/$((9*SD)) corridas"
  echo "sensibilidad: $(ls pipeline_out/plan_hcms/mu_0.1/resultado_*.json pipeline_out/plan_hcms/mu_0.5/resultado_*.json 2>/dev/null | wc -l)/$((2*SD)) corridas"
  pgrep -f correr_plan_hcms >/dev/null && echo "proceso: CORRIENDO" || echo "proceso: detenido o terminado"
  exit 0
fi
if [[ "${1:-}" != "__run" ]]; then
  N=${1:-16}
  sudo -v || { echo "Se necesita la clave de sudo (una vez)"; exit 1; }
  nohup bash "$0" __run "$N" > pipeline_out/logs/todo.log 2>&1 &
  echo "Lanzado en segundo plano (N=$N). Puedes cerrar la terminal."
  echo "Para ver el avance:  bash ejecutar_todo_pelluhue.sh estado"
  exit 0
fi
N=$2
paso() { echo "$(date '+%F %T')  $1" | tee -a "$EST"; }
: > "$EST"
paso "1/5 instalando herramientas y librerias"
sudo -n apt-get update -qq && sudo -n apt-get install -y -qq python3-venv python3-pip unzip > /dev/null || { paso "ERROR en apt (ver pipeline_out/logs/todo.log)"; exit 1; }
[[ -d .venv ]] || python3 -m venv .venv
source .venv/bin/activate
pip install -q --upgrade pip && pip install -q -r requirements_analisis.txt || { paso "ERROR en pip (revisar internet)"; exit 1; }
paso "2/5 verificando el simulador congelado"
VER=$(python verificar_simulador.py 2>&1 | tail -1); paso "$VER"
[[ "$VER" == *"simulador OK"* ]] || { paso "ERROR: el simulador no coincide con la version congelada"; exit 1; }
paso "3/5 prueba de humo"
bash prueba_humo_pelluhue.sh "$N" > pipeline_out/logs/humo.log 2>&1 || { paso "ERROR: fallo la prueba de humo (ver pipeline_out/logs/humo.log)"; exit 1; }
paso "4/5 benchmark principal (9 metodos x 15 seeds, ~3-4 h)"
bash lanzar_pelluhue.sh "$N" principal > /dev/null 2>&1
paso "5/5 sensibilidad de mu (~1 h)"
bash lanzar_pelluhue.sh "$N" sensibilidad > /dev/null 2>&1
tar czf resultados_hcms.tar.gz pipeline_out/plan_hcms pipeline_out/logs 2>/dev/null
paso "TERMINADO. Resultados en resultados_hcms.tar.gz"
