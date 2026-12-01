# Asignación adaptativa de cupos con aprendizaje reforzado (IEE3031)

Proyecto final de IEE3031 Aprendizaje de Máquina. Usa el simulador de eventos
discretos de la tesis (`../simulador_clinica_baseline.py`) como entorno.

**Pregunta:** ¿cuánto reduce el tiempo promedio en el sistema una política que
ajusta los cupos cada semana con aprendizaje reforzado, frente a la mejor
configuración fija y a una política aleatoria, con el mismo presupuesto de cupos?

## Archivos

| Archivo | Qué hace |
|---|---|
| `sim_fast.py` | Parche que acelera el simulador ≈ 80× (148 → 1,8 s por año simulado, 100 semillas) sin cambiar su lógica (elimina el sondeo cada 10 min en `_book_from_pool`). |
| `verificar_sim_fast.py`, `validar_estadistico.py` | Comparan simulador original y parcheado (KPIs por semilla). |
| `catalogo.py` | Catálogo de 28 acciones (4 × 7, con control ≥ 3 × 1ra): cómo repartir los 56 cupos semanales del especialista entre 1ra consulta y control, y los 75 cupos de exámenes entre ecografía y laboratorio de matrona. La cirugía queda fija (caja negra del CRS, ~2,5 meses de demora). |
| `entorno.py` | Entorno semanal: estado, acción, recompensa, particiones por semilla y `rollout(policy, seed)`. |
| `evaluar.py` | Evaluación paralela de una política en un conjunto de semillas. |
| `sensibilidad.py` | Re-evalúa las políticas con el backlog inicial ×0,5 y ×1,5. |
| `indicadores.py` | Validez de respuesta del indicador L (demanda, capacidad, cirugía +15–25 %). |
| `figuras_informe.py` | Genera las cuatro figuras del informe. |
| `validar_equivalencia.py` | Equivalencia original vs acelerado (TOST ±2 %, IC90). |
| `corrida_completa.py` | Corrida completa de punta a punta (≈ 9 h con 4 núcleos; se reanuda si se corta). |
| `politicas_referencia.py` | Política aleatoria, búsqueda exhaustiva de la mejor configuración fija (con el presupuesto común) y regla SMAC-SK de la tesis (`modulo7_smac_sk.py`) como referencia de contexto. |
| `presupuesto.py` | Presupuesto de simulación igual para todos: B = 3 000 años simulados por método e inicialización. |
| `comun.py` | Red, normalización, muestreo de episodios y punto de control compartidos por los tres agentes. |
| `reinforce.py`, `ppo.py`, `ddqn.py` | Los tres agentes (gradiente de política, actor-crítico, valor). |
| `evaluar_final.py` | Evaluación final con las mismas semillas de prueba: diferencia pareada por semilla vs la mejor fija (IC95, Wilcoxon) e interpretación de la política (árbol de decisión de profundidad 3). |
| `corrida_humo.sh` | Corrida pequeña de punta a punta (~1/30 del presupuesto) en semillas de humo, sin tocar prueba. |

## Diseño

- **Episodio:** 52 semanas. Decisión el viernes 00:00 previo a cada semana (antes de publicar agenda y generar cupos).
- **Condición inicial:** backlog calibrado de la tesis en t = 0: 388 esperando 1ra consulta (248 alta, 138 media, 2 baja) y 1 070 en etapas post (700 control, 200 prequirúrgico, 170 lista quirúrgica); las antigüedades iniciales dependen de la semilla. El DES usa un único generador aleatorio para llegadas y servicios, así que con la misma semilla dos políticas distintas NO ven las mismas llegadas: las pruebas pareadas por semilla son válidas, pero no reducen varianza.
- **Fin del horizonte:** la semana 52 es terminal (sin valor de arranque). Se reporta `en_sistema_final` para detectar políticas que posterguen trabajo.
- **Estado (17):** pacientes esperando 1ra consulta por prioridad, pacientes por etapa post (agendado 1ra, control, prequirúrgico, quirúrgico, otros), antigüedad media de la espera, pacientes esperando cupo de examen, controles bloqueados la semana anterior, semana del año (seno/coseno), cupos de la semana anterior (4 palancas).
- **Recompensa:** −(pacientes en el sistema × días) / 1000 en la semana, muestreado al cierre de cada día.
- **Métrica principal:** L = pacientes promedio en el sistema = pacientes·día / 364 (ley de Little).
- **Particiones (semillas del simulador):** entrenamiento 0–9999 (las últimas 200 solo para la normalización), validación 10000–10099, prueba 500000–500029 en la corrida principal y 500000–500099 en la de 2 M pasos (mismo bloque con que `benchmark_riguroso.py` re-evaluó los incumbentes de SMAC y demás métodos), humo 900000+ (solo pruebas del pipeline).
- **Estandarización:** el estado se estandariza (z-score) con media y desviación FIJAS, calculadas una vez con 200 años de política aleatoria en las semillas 9800–9999 de entrenamiento (`comun.Normalizador`), iguales para los tres agentes. La recompensa se divide por 10 (constante). Las ventajas se estandarizan dentro de cada lote de 8 años (REINFORCE y PPO). Nada usa validación ni prueba.
- **Supuestos fijos:** `publish_lead_workdays = 1`, capacidades fijas (no aleatorias) para 1ra consulta y control, cirugía = 20/semana.

## Reproducir

Guía paso a paso y tabla completa de qué script regenera cada tabla y figura del informe final: `../LEEME.md`
(en el .zip de entrega) o, resumido:

```bash
pip install -r requirements.txt
python reproducir.py rapido     # tablas (CSV) y figuras desde los resultados guardados, ≈ 3 min
python reproducir.py evaluar    # + re-simula la prueba de las Tablas 6 y 7 con los pesos entregados
python reproducir.py todo       # + sensibilidad, validez de respuesta y equivalencia corta del simulador
```

Archivos nuevos de la entrega final: `corrida_larga.py` y `seleccion_val.py` (robustez con 2 000 000 de pasos),
`figuras_entrega.py` (Fig. 1 datos, Fig. 2 partición, Fig. 5 robustez), `tablas_informe.py` (Tablas 6, 7 y B1 en CSV)
y `reproducir.py`.
