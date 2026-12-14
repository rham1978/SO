# Runbook de lanzamiento (paper HCMS)

Estado al 14-dic-2026. Nada de lo marcado "pendiente" debe lanzarse antes de cerrarse.

## 1. Mapa de archivos

| Archivo | Para qué sirve | Estado |
|---|---|---|
| `PLAN_EXPERIMENTAL_HCMS.md` | Diseño del experimento, hipótesis, estadística, cómputo | listo (revisar δ y λ*) |
| `MODELO_SIMULADOR.md`, `figuras/fig_flujo_simulador.png` | Cómo funciona el simulador | listo; 2 discrepancias abiertas |
| `SIMULADOR_CONGELADO.json`, `verificar_simulador.py` | Versión fija del simulador (0f61a67) con hash | listo |
| `simulador_ifors2026/` | Simulador exacto de IFORS (a47ef13), referencia | listo |
| `puntos_iniciales.py`, `correr_multistart.py` | ASTRO-DF y SPSA con punto de partida distinto por seed | listo, sin correr |
| `correr_astrodf_rs.py`, `benchmark_riguroso.py` | Flujo IFORS original (centro del espacio, sin λ) | no usar para el plan nuevo |
| `paper_hcms.tex` | Paper en revisión | ver sección 4 |

## 2. Lo que NO existe todavía (bloquea el benchmark con λ)

1. **Script del objetivo penalizado `ATS + λ·(C−1)`.** No está escrito. Los runners actuales optimizan solo el ATS. Sin esto no se puede lanzar ningún bloque del plan con λ.
2. **`evaluador_kpis.py`** (lista de espera al día 364, ATS con censurados, utilización).
3. **Validación del simulador congelado** contra los datos de sept-2025 (y comparación con a47ef13).
4. **Piloto de λ** (SMAC-SK, 3 seeds, 6 valores) para fijar λ*.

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

## 5. Orden de lanzamiento (cuando todo lo anterior esté cerrado)

1. `python verificar_simulador.py` en la máquina de Pelluhue (debe decir OK).
2. `pip install -r requirements_analisis.txt` (SMAC-RF exige scikit-learn 1.6.1).
3. Prueba de humo: `python correr_multistart.py --solo_puntos --n_seeds 3`.
4. Piloto de λ (bloque B del plan).
5. Líneas base y 2×2 (bloque A), luego bloques C1, C2, C3.
6. Multi-start de ASTRO-DF y SPSA: `python correr_multistart.py --modulos M11 M13 --n_seeds 5 --n_cores <N>`.

## 6. Qué registrar en cada corrida

Hash del simulador, commit del repositorio, lista de semillas, versiones de smac, ConfigSpace, scikit-learn, número de núcleos y fechas de inicio y fin. Los JSON por corrida van a `pipeline_out/` (fuera de git).

## 7. Incidentes abiertos

- La simulación de 3 años continuos (persistencia) se perdió dos veces por falta de memoria del entorno; no hay resultados. Se repetirá con menos procesos en paralelo.
