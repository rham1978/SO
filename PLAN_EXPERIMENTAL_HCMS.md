# Plan experimental riguroso (paper HCMS), formulación con λ

Alcance: SPSA, SMAC-GP+EI, SMAC-RF, SMAC-SK, SK-Adaptive, SK-KGCP, ASTRO-DF; incumbente y 3 políticas manuales (Management, Mgmt+Cap, Mgmt+Cap v2).
Restricción: `simulador_clinica_baseline.py` no se modifica. KPI nuevos salen de un script que instancia el modelo.

## 1. Preguntas e hipótesis (se fijan antes de correr)

- P1. ¿Existe una configuración que, con el mismo o menor uso de recursos que el incumbente, reduzca el ATS?
  H1: para λ alto (C óptimo ≈ 1), la mejor configuración encontrada tiene ATS menor que el incumbente a C ≤ 1.
- P2. ¿Cuánto ATS compra cada nivel adicional de recursos?
  H2: la curva ATS(C) tiene rendimientos decrecientes (codo entre C ≈ 1,2 y 1,5 según IFORS).
- P3. ¿Es SMAC-SK al menos tan bueno como el mejor método?
  H3: ATS de SMAC-SK está dentro de un margen de no inferioridad δ del mejor método (δ a fijar con el centro; propuesta 5 días ≈ 2 % del incumbente), con prueba de equivalencia (TOST) y no con "p no significativo".
- P4. ¿SMAC-SK tiene menor variabilidad entre corridas que SPSA?
  H4: prueba de varianzas (Levene o Brown-Forsythe) sobre los 15 resultados por método.

## 2. Simulador y KPI

- Congelar un commit (recomendación `0f61a67`; decisión pendiente tras validar contra datos de sept-2025, comparando con `a47ef13`). Cada script registra el hash del archivo.
- KPI desde `evaluador_kpis.py` (copia de `run_once` que instancia el modelo): ATS de completadores (como hoy), ATS incluyendo censurados (espera acumulada), lista de espera al día 364, atenciones, pacientes distintos atendidos, utilización por recurso.
- ATS primario: `tts_full_days_mean`. Sensibilidad: ATS con censurados.
- Semillas del simulador: bloque propio por etapa, sin solapamiento (búsqueda: 1–10.000; evaluación final: 100.000+; validación: 200.000+).

## 3. Formulación con λ

- C(x) = (1/7) Σ x_i / x_i,inc sobre los 7 recursos (horas especialista, horas control post, cupos laboratorio, eco matrona, eco UGD, matronas, agentes). Es una razón (C = 1 son los recursos del incumbente); se informa también como porcentaje.
- Objetivo: J_λ(x) = ATS(x) + λ · (C(x) − 1), con λ en días por unidad de C (cada +10 % de recursos cuesta 0,1·λ días de ATS). El ruido está solo en ATS; C es exacto.
- Tasas administrativas: mínimo histórico del centro (a obtener) o, si no existe, mínimo 0,05 declarado como limitación; no tienen costo en el modelo.
- Grilla λ ∈ {1, 2, 5, 10, 20, 50}. Justificación: pendiente del frente de IFORS: −16 días por unidad de C entre C = 1,2 y 1,5; −1,5 entre 1,5 y 1,9. λ < 1,5 reproduce la solución con recursos en los topes; λ > 16 lleva a C ≈ 1,2.
- λ no se interpreta como precio; se reporta la curva completa, y los resultados principales se dan en un λ pre-especificado (λ* = 10, a confirmar con el piloto).

## 4. Fases

### Fase A. Líneas base y validación (sin optimizar)
1. Validar el simulador congelado contra los datos de sept-2025 (ATS completo y primera consulta), con las dos versiones del simulador.
2. Incumbente y políticas manuales: 50 réplicas, CRN, semillas de evaluación.
3. Descomposición 2×2 de las configuraciones de IFORS: recursos del incumbente con tasas optimizadas, y al revés.
4. Análisis C–ATS de las 105 configuraciones de IFORS (sin simular).

### Fase B. Piloto de λ
- SMAC-SK, 3 seeds, 6 valores de λ. Objetivo: confirmar el rango útil de λ y elegir λ* y un segundo λ (bajo). Salida: curva ATS–C preliminar.

### Fase C. Benchmark principal
| Bloque | Métodos | Problema | Seeds |
|---|---|---|---|
| C1 | SMAC-SK, SPSA, SMAC-GP+EI | J_λ* y J_λ bajo | 15 |
| C2 | SMAC-RF, SK-Adaptive, SK-KGCP, ASTRO-DF | J_λ* | 15 |
| C3 | SMAC-SK | J_λ para toda la grilla | 15 (si hay cómputo; si no, 5) |
- Presupuesto: 300 réplicas del simulador por corrida para todos los métodos, contadas con el mismo criterio (en IFORS fueron 150 nominales: SMAC 50 configuraciones × 3 réplicas, SPSA 110, ASTRO-DF 180, SK-Adaptive 175–237). Con 300, SMAC visita unas 100 configuraciones. Se reporta, por método, réplicas reales usadas y configuraciones distintas visitadas. Un método que no llegue a 300 se completa o se declara.
- n_r y reglas de réplica de cada método, como hoy; se documentan.
- Cada seed de búsqueda es independiente. Misma lista de seeds de búsqueda para todos los métodos (pareo por seed).

### Fase D. Evaluación final (separada de la búsqueda)
- Cada configuración final se reevalúa con 50 réplicas, semillas de evaluación independientes y CRN entre métodos.
- La configuración de cada corrida es la que devuelve el optimizador por su estimación interna, no la mejor por reevaluación. El "mejor de 15" se informa solo como dato descriptivo.

### Fase E. Persistencia y sostenibilidad
- Corrida larga de 3 años continuos para el incumbente y las configuraciones de J_λ*: atenciones, ATS y personas en el sistema por año (el año 2 parte del estado final del año 1).

## 5. Análisis estadístico (pre-especificado)

- Unidad de análisis: el valor reevaluado de cada corrida (n = 15 por método). No se mezclan réplicas con corridas.
- Comparación contra el incumbente: Wilcoxon de una cola de los 15 valores contra el ATS del incumbente a C ≤ 1 (para H1, solo configuraciones con C ≤ 1).
- Entre métodos: Wilcoxon de rangos con signo pareado por seed, con corrección de Holm sobre todas las comparaciones por pares.
- No inferioridad (H3): TOST con margen δ y límite de confianza de la diferencia de medias pareada.
- Tamaño del efecto y potencia: con 15 seeds y desviación de las diferencias pareadas ~15 días, la diferencia mínima detectable (potencia 80 %, α = 0,05) es ≈ 0,72·sd ≈ 11 días. Diferencias menores no son detectables y no deben declararse "equivalentes" sin TOST. Si H3 es central, usar 30 seeds en C1.
- Frente ATS–C: hipervolumen por seed con punto de referencia (C = 1,3·máx observado, ATS = ATS del incumbente + 10 %), solo como métrica complementaria.
- Variabilidad entre métodos: Brown-Forsythe sobre los 15 valores (H4).
- Se reportan IC bootstrap de las medias entre corridas.

## 6. Control de sesgos y validez

- Sesgo del ganador: evaluación independiente (Fase D).
- Equidad del presupuesto: llamadas reales, no nominales.
- Equidad con el incumbente: C ≤ 1 en H1; políticas manuales a distintos C.
- Censura del ATS: sensibilidad con ATS incluyendo censurados.
- Transitorio frente a estacionario: Fase E.
- Validez externa: un solo servicio; supuestos de pesos iguales en C; las tasas administrativas no tienen costo.
- Reproducibilidad: registrar commit del repositorio, hash del simulador, lista de semillas, versión de SMAC/ConfigSpace/scikit-learn (SMAC-RF requiere scikit-learn 1.6.1), y los JSON por corrida.

## 7. Cómputo

Unidad medida en IFORS: ~17 h por (método, seed) con 150 réplicas. Con 300 réplicas el costo se duplica (~34 h; ASTRO-DF más). Cifras con la unidad de 17 h; multiplicar por 2 para 300 réplicas. Cada bloque:
- B (piloto): 3 seeds × 6 λ × 17 h ≈ 306 h.
- C1: 3 métodos × 2 λ × 15 seeds ≈ 1.530 h.
- C2: 4 métodos × 15 seeds ≈ 1.020 h.
- C3 (resto de la grilla): 4 λ extra × 15 seeds ≈ 1.020 h (o 340 h con 5 seeds).
- Total ≈ 2.900–3.900 h-corrida con 150 réplicas; ≈ 5.800–7.800 h con 300. El tiempo real es ese total dividido entre el número de corridas en paralelo.
- Cuello de botella del simulador: `_book_from_pool` reintenta cada 10 min simulados; más pacientes esperando cupos de exámenes = más lento. No se acelera sin cambiar el modelo.

## 8. Orden de ejecución

1. Decisión de versión del simulador, validación (Fase A.1) y KPI (`evaluador_kpis.py`).
2. Fase A.2–A.4 (rápida).
3. Prueba de humo del script con 2 seeds.
4. Fase B (piloto) y fijación de λ*.
5. Fase C1 → C2 → C3; Fase D automática al final de cada corrida.
6. Fase E y reescritura del paper con el análisis pre-especificado.

## 9. Pendientes para que sea ejecutable

- Margen de no inferioridad δ (con el centro).
- Mínimo histórico de las tasas administrativas.
- Aclaración de la lista inicial (388 en código frente a 318 en el texto).
- Aclaración del 20 % frente al 30 % de exámenes previos a la primera consulta.
- Núcleos disponibles en la máquina de Pelluhue (determina el tiempo real).
