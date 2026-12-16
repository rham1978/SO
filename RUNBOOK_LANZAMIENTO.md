# Runbook de lanzamiento (paper HCMS)

Estado al 16-dic-2026 (actualizado tras la auditoría y la actualización de los módulos). Nada de lo marcado "pendiente" debe lanzarse antes de cerrarse.

## 1. Mapa de archivos

| Archivo | Para qué sirve | Estado |
|---|---|---|
| `PLAN_EXPERIMENTAL_HCMS.md` | Diseño del experimento, hipótesis, estadística, cómputo (con estimación de tiempo) | actualizado (revisar δ y μ*) |
| `MODELO_SIMULADOR.md`, `figuras/fig_flujo_simulador.png` | Cómo funciona el simulador | listo; 2 discrepancias abiertas |
| `SIMULADOR_CONGELADO.json`, `verificar_simulador.py` | Versión fija del simulador (0f61a67, ANTERIOR a la auditoría) con hash | pendiente: congelar el corregido |
| `simulador_ifors2026/` | Simulador exacto de IFORS (a47ef13), referencia | listo |
| `puntos_iniciales.py`, `correr_multistart.py` | ASTRO-DF y SPSA con punto de partida distinto por seed (secuencia de Sobol) | actualizado, pruebas de humo OK; sin correr el experimento |
| `correr_plan_hcms.py` | Orquestador del benchmark HCMS (9 métodos con RS y SA, presupuesto de réplicas reales, μ por argumento, `--dry_run` con estimado de tiempo) | listo; prueba de humo OK; sin correr el experimento |
| `parchar_hcms.py` | Aplica variables, rangos y objetivo HCMS a los módulos | listo |
| `correr_astrodf_rs.py`, `benchmark_riguroso.py` | Flujo IFORS original (centro del espacio, sin λ) | no usar para el plan nuevo |
| `paper_hcms.tex` | Paper en revisión | ver sección 4 |

## 2. Qué se hizo y qué falta

Hecho:
- Simulador auditado en `simulador_corregido/` (ver `AUDITORIA_MODELO.md`); KPI definitivos y objetivo `J_hcms = ATS_pen + μ·ATS_REF·(C − 1)` implementados en el simulador (`run_once`).
- Módulos optimizadores actualizados con `parchar_hcms.py` (idempotente): M4/M4RF (`modulo4_smac_v2`), M7, M8, M10, M11 (ASTRO-DF, con `max_reps` y criterio de muestreo estandarizado) y M13 (SPSA), más `modulo_comparativa_caja_negra.py`, `harness_experimentos.py`, `correr_multistart.py`, `correr_astrodf_rs.py`. Importan el simulador de `simulador_corregido/` antes que el de la raíz. Variables: ver plan (12, con pisos). Pruebas de humo: M4, M4RF, M7, M8, M10, M13 corren y respetan los rangos; M11 multi-start en prueba.
- Parámetros nuevos: `--mu` (defecto 0,25), variables de entorno `HCMS_MU`, `HCMS_ATS_REF` (308,0), `HCMS_LAMBDA`.

Falta (bloquea el benchmark):
1. **Congelar `simulador_corregido/`** con confirmación del autor, actualizar `SIMULADOR_CONGELADO.json` y `verificar_simulador.py` (hoy comprueba la versión de la raíz, que ya no es la que se usa; las pruebas de humo se hicieron con `ALLOW_SIM_MISMATCH=1`).
2. **Piloto de μ** (SMAC-SK, 3 seeds, 6 valores) para fijar μ*.
3. Rehacer la sensibilidad de las variables con el objetivo final (la primera, con 30 semillas, está en `AUDITORIA_MODELO.md`).
4. Líneas base (incumbente y políticas manuales) y 2×2 con el simulador corregido; `comparar_manual_vs_optimo.py` fue parchado pero no se ejecutó.

## 3. Decisiones abiertas (las toma el autor)

- Margen de no inferioridad δ (propuesta: 5 días).
- Mínimo histórico de las tasas administrativas (si no existe, mínimo 0,05 declarado como limitación).
- Lista inicial: 388 en el código frente a 318 en el texto del caso.
- Exámenes previos a la primera consulta: 20 % en el código (`special_dx_share`); el autor indicó 30 %.
- Núcleos de la máquina de Pelluhue.
- Confirmar versión congelada tras la validación (0f61a67 propuesta).

- Presupuesto del plan nuevo: 300 réplicas por corrida (`--b_sim 300`, por defecto en `correr_multistart.py`). Duplica el cómputo respecto de IFORS.

## 4. Paper: pendientes que no dependen de cómputo

- Reemplazar afirmaciones falsas: "aumentos modestos de capacidad" y "todas las tasas llegan a ~5 %" (solo SMAC-SK y SK-Adaptive).
- Párrafo de ASTRO-DF ya corregido; revisar la mención en Conclusiones.
- Llamar "atenciones" a `total_atenciones`, no "pacientes servidos"; explicar que incluye el vaciado de la lista inicial.
- Declarar: ATS censurado, abandonos que cuentan como completados, tiempos quirúrgicos fijos.
- Formato HCMS (plantilla Springer, referencias de la revista, declaraciones).

## 5. Orden de lanzamiento en Pelluhue (actualizado: 9 métodos)

El simulador no lee archivos de datos (los datos reales del Excel NO se copian a Pelluhue).

1. `git clone` del repositorio, rama `claude/sharp-goldberg-cd7nws` (o su merge) y `pip install -r requirements_analisis.txt` (SMAC-RF exige scikit-learn 1.6.1).
2. `python verificar_simulador.py` (debe decir OK: sha256 `c2d3df6c737c…`, commit 825f95b).
3. Piloto ya hecho en el entorno de desarrollo (SMAC-SK, 3 seeds, μ* = 0,25); repetirlo en Pelluhue es opcional.
4. Benchmark principal (9 métodos × 15 seeds, 300 réplicas, reevaluación 50 con semillas comunes 900000+): `bash lanzar_pelluhue.sh <N_NUCLEOS> principal`. Registra commit, versiones y fechas en `pipeline_out/logs/`. Reanudable (repetir el mismo comando).
5. Sensibilidad de μ (SMAC-SK, μ = 0,1 y 0,5, 15 seeds): `bash lanzar_pelluhue.sh <N_NUCLEOS> sensibilidad`. `todo` hace ambas.
6. Después: políticas manuales con las mismas semillas 900000+ (`comparar_manual_vs_optimo.py`), chequeo ε, sensibilidad con el objetivo final, Fase D (reevaluación fuerte) y Fase E (persistencia a 3 años, con pocos procesos en paralelo por memoria).
7. Copiar `pipeline_out/` de vuelta (queda fuera de git) para el análisis estadístico.

Tiempo estimado: principal 35 h-núcleo, sensibilidad 8, resto 15–20 (con N núcleos dividir por N, más 25 % de margen). `python correr_plan_hcms.py --metodos M4 M4RF M7 M8 M10 M11 M13 RS SA --n_seeds 15 --n_cores <N> --dry_run` da el estimado.

## 6. Qué registrar en cada corrida

Hash del simulador, commit del repositorio, lista de semillas, versiones de smac, ConfigSpace, scikit-learn, número de núcleos y fechas de inicio y fin. Los JSON por corrida van a `pipeline_out/` (fuera de git).

## 7. Incidentes abiertos

- La simulación de 3 años continuos (persistencia) se perdió dos veces por falta de memoria del entorno; no hay resultados. Se repetirá con menos procesos en paralelo.
