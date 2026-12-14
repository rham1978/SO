# Plan experimental revisado (paper HCMS)

Alcance: los 7 optimizadores del paper (SPSA, SMAC-GP+EI, SMAC-RF, SMAC-SK, SK-Adaptive, SK-KGCP, ASTRO-DF), el incumbente y las 3 políticas manuales (Management, Mgmt+Cap, Mgmt+Cap v2).

Restricción vigente: `simulador_clinica_baseline.py` no se modifica. Cualquier KPI nuevo se obtiene desde un script que instancia el modelo, sin tocar el archivo.

Objetivo: comparación defendible ante la crítica de que el incumbente usa menos recursos que las soluciones optimizadas, y problema no trivial (que el óptimo no sea siempre "todo al máximo").

## Fase 0. Auditoría del simulador

Hallazgos de la revisión del código (versión del repositorio):

1. `tts_full_days_mean` (ATS) es el promedio de `env.now - enqueued_at` solo sobre los pacientes que completan el circuito post-consulta dentro de las 52 semanas (`_complete_post`). Los pacientes que siguen en espera al final no entran: el ATS está censurado a la derecha. Para pacientes de la lista inicial, `enqueued_at` es negativo e incluye la espera previa.
2. `total_atenciones` = `k.attended + k.post_completed`: primeras consultas atendidas más circuitos post completados. No es el número de pacientes distintos atendidos; un paciente puede aportar a ambos términos. En el paper debe llamarse "atenciones", no "pacientes servidos".
3. La lista inicial se siembra con `backlog_low_n + backlog_mid_n + backlog_high_n = 2 + 138 + 248 = 388` pacientes, y el texto del caso dice 318 casos activos en CMI. Verificar la diferencia antes de publicar.
4. No hay warm-up: los resultados son transitorios. Los ~2.200 atendidos de las configuraciones óptimas incluyen el vaciado de la lista inicial y no son sostenibles en régimen estacionario (~1.300 llegadas por año).
5. La expiración de cupos pasados cambió en el commit `0f61a67` (28-jul). Con esa versión el incumbente da 256,8 días; con `a47ef13` (IFORS) da 262,0.
6. Pendiente de revisar: criterio de bloqueo y no contactabilidad (por paciente o por intento), uso de `dias_publicacion`, capacidad gamma variable frente a fija.

Acciones:
- Escribir `evaluador_kpis.py` que reproduce `run_once` instanciando `ClinicModelAdjusted` y devuelve, además: lista de espera al día 364 (con edad media), pacientes distintos atendidos, ATS incluyendo pacientes censurados (espera acumulada) y utilización por recurso.
- Congelar la versión del simulador con un commit citado. Recomendación: HEAD, declarando la diferencia con IFORS. Mantener `a47ef13` como prueba de robustez.
- Extender la validación al ATS completo y no solo a la primera consulta (hoy p = 0,056).

## Fase 1. Formulación del problema

- Índice de recursos `C(x)`: promedio de x_i / x_i,incumbente sobre 7 recursos (horas especialista, horas control post, cupos laboratorio, cupos eco matrona, cupos eco UGD, matronas, agentes), expresado como porcentaje del incumbente. Pesos iguales; se declara como limitación.
- Tasas administrativas: mínimo histórico del centro o costo de esfuerzo; sin esto siempre caen en 5 %.
- Problemas:
  - P0 sin restricción (referencia, como IFORS).
  - P1 penalizado (principal): minimizar `ATS + λ·C(x)`. Grilla λ en {1, 2, 5, 10, 20, 50} días por unidad de C, calibrada con la pendiente del frente de IFORS (-16 días por unidad de C entre C = 1,2 y 1,5; -1,5 entre 1,5 y 1,9).
  - P2 por presupuesto: `min ATS` sujeto a `C(x) <= B`, con B en {1,0; 1,25; 1,5; 2,0}; reparametrización por proporciones de un presupuesto fijo.
  - P3 biobjetivo (ATS, C): frente por epsilon-restricción (P2); ParEGO de SMAC3 como comparación solo para SMAC. Una extensión SMAC-SK biobjetivo queda como trabajo futuro (ya existe kriging estocástico con ParEGO en la literatura).
- Métrica entre métodos en P3: hipervolumen por seed con punto de referencia (C = 1, ATS = 263).

## Fase 2. Líneas base

- Incumbente y políticas manuales re-simulados con 50 réplicas y CRN en el simulador congelado.
- Una política manual por cada B, para comparar a igual recurso.
- Descomposición 2x2 de las configuraciones óptimas: recursos del incumbente con tasas optimizadas, y al revés.

## Fase 3. Benchmark

- Núcleo (SMAC-SK, SPSA, SMAC-GP+EI): P0 y P1 con 15 seeds; P2 con 5 seeds por B.
- Resto (SMAC-RF, SK-Adaptive, SK-KGCP, ASTRO-DF): P0 con 15 seeds y P2 en B = 1,0 con 5 seeds.
- Presupuesto igualado en llamadas reales al simulador (hoy: SPSA 110, ASTRO-DF 180, SK-Adaptive 175-237, resto 150).
- Selección y evaluación separadas: elegir la configuración por su estimación interna y re-evaluarla con 50 réplicas con semillas independientes (evita el sesgo del mejor seed).

## Fase 4. Análisis

- Frente ATS contra C con todas las configuraciones y políticas manuales.
- Medias entre corridas con Wilcoxon pareado; mejor seed solo como dato complementario.
- Corrida larga con la lista inicial vaciada, para separar el vaciado del backlog del régimen estacionario.
- Utilización por recurso (agentes ya medidos: 12 % y 30 % a 52 semanas).
- Sensibilidad a λ y a los pesos del índice.

## Cómputo

~17 h por seed y método con las evaluaciones actuales. Se corre en el PC del autor con `correr_en_mi_pc.py`; aquí se preparan y validan los scripts.

## Orden

1. Fase 0: `evaluador_kpis.py`, hallazgos 3 y 6, decisión de versión.
2. Análisis ATS contra C sobre los resultados de IFORS (sin simular).
3. Fases 1 y 2 en el simulador congelado.
4. Fase 3: núcleo en P1 primero, después el resto.
5. Fase 4 y reescritura del paper.
