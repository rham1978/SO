# Instalación y lanzamiento en Pelluhue (Ubuntu 22.04, i9-10900K, 64 GB)

## Versión rápida (para conexión lenta): 3 comandos

```bash
unzip paquete_pelluhue.zip && cd SO
bash ejecutar_todo_pelluhue.sh 16          # pide la clave de sudo una vez y sigue solo en segundo plano
bash ejecutar_todo_pelluhue.sh estado      # cuando quieras ver el avance (pocas líneas)
```
Instala, verifica el simulador, hace la prueba de humo, corre el benchmark principal (~3–4 h) y la sensibilidad (~1 h) y deja `resultados_hcms.tar.gz`. Se puede cerrar la terminal; si el equipo se reinicia, repetir el segundo comando (reanuda). Los pasos detallados de abajo son la versión manual.

Todo se ejecuta en una terminal. El simulador no lee archivos de datos: **no copies los Excel con datos de pacientes**.

## 1. Instalar (una vez, ~10 min)

**Opción A — sin GitHub (el caso de Pelluhue):** copia el archivo `paquete_pelluhue.zip` (≈ 0,8 MB, solo código; sin datos de pacientes) por pendrive, correo o Drive, y en la terminal:
```bash
sudo apt update && sudo apt install -y python3-venv python3-pip tmux unzip
unzip paquete_pelluhue.zip && cd SO
python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip && pip install -r requirements_analisis.txt
```
Solo necesita internet para instalar las librerías de Python (`pip`) y los paquetes de `apt`.

**Opción B — con GitHub:** `git clone https://github.com/rham1978/SO.git && cd SO && git checkout claude/sharp-goldberg-cd7nws` y luego los mismos comandos de entorno (venv y pip). Si el repositorio es privado, pedirá un token en lugar de la contraseña.

## 2. Verificar el simulador congelado

```bash
python verificar_simulador.py
```
Debe decir `simulador OK: c2d3df6c737c …`. Si dice otra cosa, **no lances nada** (el simulador cambió).

## 3. Prueba de humo (~5 min)

```bash
bash prueba_humo_pelluhue.sh 16
```
Termina con `PRUEBA DE HUMO: OK` (6 resultados; ~30 réplicas en M7 y RS, y solo 3 en ASTRO-DF, que con presupuesto 30 apenas evalúa el punto inicial: es normal). Si falla, mándame las últimas líneas.

## 4. Lanzar el benchmark principal (3–4 h)

Usa `tmux` para que siga corriendo aunque se cierre la terminal o la sesión:

```bash
tmux new -s hcms
source .venv/bin/activate
bash lanzar_pelluhue.sh 16 principal        # 9 métodos × 15 seeds, μ = 0,25
# desconectarse sin detenerlo: Ctrl+B y luego D ;  volver: tmux attach -t hcms
```
- Evita que el equipo se suspenda: Configuración → Energía → Suspensión automática: Nunca.
- 16 procesos dejan hilos libres para el sistema (el equipo tiene 10 núcleos físicos / 20 hilos).

**Avance:** `ls pipeline_out/plan_hcms/mu_0.25/resultado_*.json | wc -l` (de 135) y `tail -f pipeline_out/logs/principal.log`.

**Si se corta** (apagón, error): vuelve a ejecutar el mismo comando; omite lo ya guardado.

## 5. Sensibilidad de μ (~1 h)

```bash
bash lanzar_pelluhue.sh 16 sensibilidad     # SMAC-SK con μ = 0,1 y 0,5, 15 seeds
```
(`todo` hace principal + sensibilidad.)

## 6. Traer los resultados

```bash
tar czf resultados_hcms.tar.gz pipeline_out/plan_hcms pipeline_out/logs
```
Y envía el archivo (queda fuera de git). Los logs registran commit, versiones, núcleos y fechas.
