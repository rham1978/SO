# Plan experimental revisado (paper HCMS)

Objetivo: que la comparación sea defendible ante la crítica de que el incumbente usa menos recursos que las soluciones optimizadas, y que el óptimo no sea trivialmente "todo al máximo".

Restricción vigente: `simulador_clinica_baseline.py` no se modifica. Los cambios van en los scripts de benchmark y en la formulación.

## Fase 0. Congelar el simulador y los KPI

1. Elegir versión y congelarla con un tag/commit citado en el paper.
   - `a47ef13`: reproduce IFORS (incumbente 262,0 días; paper 263,0).
   - `0f61a67` (HEAD): corrige la expiración de cupos. Incumbente 256,8 días; no reproduce IFORS pero es más fiel al servicio.
   - Recomendación: HEAD, y declarar que las cifras difieren de IFORS por esa corrección. Se mantiene `a47ef13` solo como prueba de robustez.
2. Verificar en el código qué cuenta `total_atenciones` (pacientes distintos o citas) y cómo se censura `tts_full_days_mean`.
3. Agregar KPI: lista de espera al día 364, pacientes distintos atendidos, utilización por recurso.
4. Extender la validación del DES al ATS completo, no solo a la primera consulta (hoy p = 0,056).

## Fase 1. Formulación del problema

- Índice de recursos relativo al incumbente: C(x) = promedio de x_i / x_i,inc sobre los 7 recursos (horas especialista, horas control post, cupos laboratorio, cupos eco matrona, cupos eco UGD, matronas, agentes). Pesos iguales; se declara como limitación.
- Tasas administrativas: fijar su mínimo en el mejor valor histórico del centro o asignarles un costo de esfuerzo. Sin esto siempre caen en 5 %.
- Formulación elegida: biobjetivo (ATS, C(x)). C(x) es exacto (sin ruido), solo el ATS es estocástico.
  - Frente por epsilon-restricción: para cada B se resuelve min ATS sujeto a C(x) <= B (los 7 métodos soportan esto).
  - Comparación adicional para SMAC: ParEGO nativo de SMAC3, una corrida entrega el frente.
  - Métrica entre métodos: hipervolumen por seed con punto de referencia (C=1, ATS=263) o uno peor que todos; Wilcoxon pareado entre seeds.
  - El incumbente y las políticas manuales se ubican como puntos en el plano (C, ATS).
- Variantes del problema (la biobjetivo reemplaza a P1 como análisis principal):
  - P0 sin restricción (referencia, como IFORS).
  - P1 con presupuesto C(x) <= B, B en {1,0; 1,25; 1,5; 2,0}. Reparametrización por proporciones de un presupuesto fijo, o costo alto si C > B.
  - P2 penalizado: ATS + lambda*C(x), lambda barrido como sensibilidad. Con los datos de IFORS (90 configuraciones finales, sin ASTRO-DF) la pendiente del frente es -16 días por unidad de C entre C=1,2 y 1,5, y -1,5 entre 1,5 y 1,9; grilla propuesta lambda en {1, 2, 5, 10, 20, 50} días por unidad de C. C se expresa como porcentaje del incumbente.

## Fase 2. Líneas base

- Incumbente y políticas manuales (Management, Mgmt+Cap, Mgmt+Cap v2) re-simuladas con 50 réplicas y CRN en el simulador congelado.
- Política manual a igual presupuesto: una por cada B, para comparar manual vs optimizado al mismo C.

## Fase 3. Benchmark

- Métodos: SMAC-SK, SPSA, SMAC-GP+EI como núcleo; SMAC-RF, SK-Adaptive, SK-KGCP y ASTRO-DF en P0 y en B = 1,0.
- Presupuesto igualado en llamadas reales al simulador (hoy: SPSA 110, ASTRO-DF 180, SK-Adaptive 175-237, resto 150).
- Semillas: 15 en P0; 5 por cada B en P1.
- Selección y evaluación separadas: elegir la configuración de cada corrida por su estimación interna, y re-evaluarla con 50 réplicas con semillas independientes. Evita elegir el mejor seed por la re-evaluación (sesgo del ganador).

## Fase 4. Análisis

- Frente ATS contra C(x) para todas las configuraciones y políticas manuales.
- Descomposición 2x2: recursos del incumbente con tasas optimizadas, y al revés.
- Medias entre corridas con Wilcoxon pareado; el mejor seed se reporta aparte.
- Sostenibilidad: corrida más larga con lista de espera inicial vaciada, para separar el efecto de vaciar el backlog del régimen estacionario.
- Utilización por recurso (cuello de botella).

## Cómputo

Cerca de 17 h por seed y método con las evaluaciones actuales. P0 sobre 7 métodos x 15 seeds es el bloque más caro. Se corre en el PC del autor con `correr_en_mi_pc.py`; aquí se preparan y validan los scripts.

## Orden sugerido

1. Fase 0 (decisiones y verificaciones, sin cómputo pesado).
2. Análisis ATS contra C(x) sobre los resultados de IFORS (sin simular).
3. Fase 1 y 2 en el simulador congelado.
4. Fase 3 por bloques: núcleo en P1 primero, después P0 completo.
5. Fase 4 y reescritura del paper.
