"""
Reproduce las tablas y figuras del informe con los pesos ya entrenados (no reentrena).

  python reproducir.py rapido     tablas (CSV) y figuras desde los resultados guardados        ≈ 3 min
  python reproducir.py evaluar    + re-evalúa en prueba la Tabla 6 (30 semillas) y la Tabla 7     ≈ 35 min
                                    (100 semillas) y compara con lo guardado
  python reproducir.py todo       + sensibilidad (Fig. 7), validez de respuesta y equivalencia     ≈ 1 h 10
                                    corta del simulador (8 semillas)
Tiempos con 4 núcleos (variable RL_NUCLEOS). Todo queda en resultados/repro/.
"""
import json, os, subprocess, sys, time

PY = sys.executable
OUT = "resultados/repro"


def correr(desc, args):
    t0 = time.time()
    print(f"\n▶ {desc}\n  $ {' '.join(args)}", flush=True)
    subprocess.run([PY] + args, check=True)
    print(f"  listo en {(time.time() - t0) / 60:.1f} min", flush=True)


def comparar(nuevo, guardado, nombre):
    a = json.load(open(nuevo))["tabla"]; b = json.load(open(guardado))["tabla"]
    peor = max(abs(a[k]["L"]["media"] - b[k]["L"]["media"]) for k in b if k in a and "L" in b[k])
    print(f"  {nombre}: diferencia máxima de L medio vs lo guardado = {peor:.3g} pacientes "
          f"({'idéntico' if peor < 1e-6 else 'revisar' if peor > 1 else 'diferencias de redondeo por hardware'})")


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "rapido"
    os.makedirs(OUT, exist_ok=True)
    correr("Tablas 6, 7 y B1 (CSV) desde los JSON guardados",
           ["tablas_informe.py", "--completa", "resultados/completa", "--larga", "resultados/larga_2M", "--out", f"{OUT}/tablas"])
    correr("Fig. 3, 4, 6 y 7 (corrida principal)", ["figuras_informe.py", "--dir", "resultados/completa", "--out", f"{OUT}/figuras"])
    correr("Fig. 1, 2 y 5 (datos, partición, robustez 2M)",
           ["figuras_entrega.py", "--completa", "resultados/completa", "--larga", "resultados/larga_2M", "--out", f"{OUT}/figuras"])
    if modo in ("evaluar", "todo"):
        correr("Tabla 6: 15 agentes + referencias en las 30 semillas de prueba",
               ["evaluar_final.py", "--semillas", "prueba", "--refs", "resultados/completa/referencias.json",
                "--agentes", "resultados/completa/*_s*/mejor.pt", "--out", f"{OUT}/principal"])
        comparar(f"{OUT}/principal/final.json", "resultados/completa/prueba/final.json", "Tabla 6")
        correr("Tabla 7: 15 agentes de 2 M pasos + referencias en 100 semillas de prueba",
               ["evaluar_final.py", "--semillas", "prueba", "--n_prueba", "100", "--refs", "resultados/completa/referencias.json",
                "--smac", "resultados/completa/smac_sk.json",
                "--agentes", "resultados/larga_2M/*_s*/mejor_val100.pt", "--out", f"{OUT}/larga_2M"])
        comparar(f"{OUT}/larga_2M/final.json", "resultados/larga_2M/prueba/final.json", "Tabla 7")
    if modo == "todo":
        correr("Fig. 7: sensibilidad al backlog inicial", ["sensibilidad.py", "--dir", "resultados/completa", "--out", f"{OUT}/sensibilidad"])
        correr("Tabla 4: validez de respuesta del indicador L", ["indicadores.py", "30"])
        correr("Tabla A1 (versión corta): equivalencia simulador original vs acelerado", ["validar_equivalencia.py", "8"])
    print(f"\nTodo en {OUT}/")
