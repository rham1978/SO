# Plan experimental riguroso (paper HCMS), formulación con λ

Alcance: SPSA, SMAC-GP+EI, SMAC-RF, SMAC-SK, SK-Adaptive, SK-KGCP, ASTRO-DF; incumbente y 3 políticas manuales (Management, Mgmt+Cap, Mgmt+Cap v2).
Restricción: `simulador_clinica_baseline.py` no se modifica. KPI nuevos salen de un script que instancia el modelo.

## 1. Preguntas e hipótesis (se fijan antes de correr)

- P1. ¿Existe una configuración que, con el mismo o menor uso de recursos que el incumbente, reduzca el ATS?
  H1: para λ alto (C óptimo ≈ 1), la mejor configuración encontrada tiene ATS menor que el incumbente a C ≤ 1.
- P2. ¿Cuánto ATS compra cada nivel adicional de recursos?
  H2: la curva ATS(C) tiene rendimientos decrecientes (codo entre C ≈ 1,2 y 1,5 según IFORS).
- P3. ¿Es SMAC-SK mejor que los demás métodos?
  H3: el ATS (J) reevaluado de SMAC-SK es menor que el de cada otro método, con pruebas pareadas por seed al 95 % y corrección de Holm; se reporta la diferencia con su IC95. (Decisión del autor 2026-12-16: no se usa margen de no inferioridad δ; "sin diferencia significativa" se reporta como falta de evidencia, no como equivalencia.)
- P4. ¿SMAC-SK tiene menor variabilidad entre corridas que SPSA?
  H4: prueba de varianzas (Levene o Brown-Forsythe) sobre los 15 resultados por método.

## 2. Simulador y KPI (actualizado tras la auditoría)

- Simulador: `simulador_corregido/simulador_clinica_baseline.py` (auditado etapa por etapa con el autor; ver `AUDITORIA_MODELO.md`). Aún NO congelado: `SIMULADOR_CONGELADO.json` apunta al simulador anterior (0f61a67). Se congela solo con confirmación del autor; luego se actualiza el hash y `verificar_simulador.py`.
- El simulador reproduce el régimen jul–sep 2025 de la primera consulta (prueba Mann–Whitney p ≈ 0,7); no reproduce el arranque ene–jun ni está validado estadísticamente en controles (declarar).
- **KPI principal (se optimiza): ATS penalizado** (`ats_cens_penal_days_mean`). Promedio sobre todos los pacientes (lista inicial con los días ya esperados, lista post-consulta y llegadas del año): terminados → tiempo hasta el alta; abiertos al cierre → espera hasta la semana 52; **salidas sin atención → espera hasta la semana 52** (así salir no mejora el indicador).
- **Segundo resultado (se reporta y entra al análisis del frente): circuito completo estricto** (`circuito_completo_estricto`): pacientes que terminan su circuito sin haber salido sin atención.
- Se reportan aparte: ATS con censura sin penalización (`ats_cens_days_mean`), ATS de completados (`tts_full_days_mean`), salidas sin atención (número y espera media), pacientes atendidos, ATS por grupo (`ats_cens_por_grupo`), C(x).
- Incumbente (50 réplicas, semillas 900000+): ATS penalizado 308,0 (sd 7,4); circuito estricto 796 (sd 89); atendidos 584; salidas sin atención 118; ATS con censura 299,1.
- Semillas del simulador: bloque propio por etapa, sin solapamiento (búsqueda: 1–10.000; evaluación final: 100.000+; validación: 200.000+).

### Variables de decisión (12) y rangos (pisos = valor del incumbente en los cuatro exámenes)

| # | Variable | Incumbente | Rango |
|---|---|---|---|
| 1 | `cupos_1ra_semana` | Gamma, media 19,9 | 10–40 |
| 2 | `cupos_control_semana` | Beta, media 39,5 | 20–70 |
| 3 | `cupos_laboratorio_ugd` | 54 | 54–100 |
| 4 | `cupos_laboratorio_matrona` | 25 | 25–50 |
| 5 | `cupos_ecografia_matrona` | 25 | 25–50 |
| 6 | `cupos_ecografia_ugd` | 25 | 25–50 |
| 7 | contactabilidad (`pct_no_contactabilidad` = 1 − contactabilidad) | 70 % (0,30) | 70–85 % (0,30–0,15) |
| 8 | `pct_bloqueo_1ra` | 0,32 | 0,05–0,35 |
| 9 | `pct_bloqueo_post_control` | 0,34 | 0,05–0,35 |
| 10 | `pct_consultas_vacias` | 0,30 | 0,05–0,50 |
| 11 | `num_matronas` | 1 | 1–2 |
| 12 | `num_agentes_ugd` | 1 | 1–2 |

Fijos (se declaran): publicación de agenda en 5 días hábiles, cirugía 20/semana, espera CRS 60–90 d, control a 30 d, becado 4–6 d, llegadas, lista inicial de 416 pacientes, regla de selección `prioridad_sesgo_nuevos`. El incumbente sortea los cupos de primera consulta (Gamma) y de control (Beta); los algoritmos fijan un número semanal constante (diferencia declarada).

## 3. Formulación con λ estandarizada

- **C(x) = (1/8) Σ x_i / x_inc,i** sobre 8 recursos: cupos de primera consulta, cupos de control, laboratorio UGD, laboratorio matrona, ecografía matrona, ecografía UGD, matronas, agentes. C = 1 son los recursos del incumbente (cupos de 1ra y control del incumbente = medias 19,9 y 39,5). Con los rangos con piso, C ∈ [0,81; 1,70]. Las tasas administrativas (bloqueos, vacías, contactabilidad) no tienen costo en C. Es exacto (sin ruido).
- **Objetivo estandarizado:** J_μ(x) = ATS_pen(x)/ATS_REF + μ·(C(x) − 1), con ATS_REF = 308,0 días (ATS penalizado del incumbente, fijo). En el código se usa en días: J = ATS_pen + μ·ATS_REF·(C − 1), es decir λ = μ·ATS_REF días por unidad de C. μ se lee como "fracción del ATS del incumbente que vale cada unidad de recursos". Variables de entorno: `HCMS_MU` (defecto 0,25), `HCMS_ATS_REF`, `HCMS_LAMBDA` (fuerza λ directo). En `modulo_comparativa_caja_negra.py`: `--mu`.
- **Por qué no la grilla de IFORS (λ 1–50):** con el simulador corregido, subir los cupos de control de 20 a 70 compra ≈ −480 días de ATS por unidad de C, y subir los de primera consulta de 10 a 40 ≈ −69. Con λ ≤ 50 el algoritmo gastaría todos los recursos (cuestan casi nada).
- **Grilla de μ:** {0,05; 0,1; 0,25; 0,5; 1; 2} → λ ≈ {15, 31, 77, 154, 308, 616} días/unidad de C. Cubre las dos pendientes (69 y 480). μ* se fija con el piloto (Fase B) y se confirma con el autor antes de la Fase C; mientras tanto el defecto es μ = 0,25.
- ASTRO-DF: el criterio de muestreo adaptativo κΔ²/√λk se evalúa sobre J/ATS_REF (si no, con σ ≈ 7 días siempre alcanza n_max = 30 réplicas por punto y no cabe ni una iteración en 300 réplicas). Presupuesto: `max_reps` (cuenta réplicas reales; no se inicia una iteración si el costo de la anterior excede lo que queda).
- Riesgo declarado: el ATS global puede mejorar a costa de un grupo (ocurría al recortar exámenes de matrona); los pisos lo evitan, y se reporta `ats_cens_por_grupo`.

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
- Comparaciones (H3): pruebas pareadas al 95 % con Holm e IC95 de la diferencia (sin margen de no inferioridad; decisión del autor).
- Tamaño del efecto y potencia: con 15 seeds y desviación de las diferencias pareadas ~15 días, la diferencia mínima detectable (potencia 80 %, α = 0,05) es ≈ 0,72·sd ≈ 11 días. Diferencias menores no son detectables y no deben declararse "equivalentes": se reportan como falta de evidencia. Si H3 es central, usar 30 seeds en C1.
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

## 7. Cómputo (estimado con el simulador corregido)

Medido en este entorno (4 núcleos): una réplica de 52 semanas tarda ≈ 1,8–2,1 s por núcleo (50 réplicas con 3 procesos: 35 s). La agenda anticipada de exámenes y el simulador corregido son ≈ 50 veces más rápidos que en IFORS (≈ 17 h por corrida con 150 réplicas).

Por corrida (método, seed), con 300 réplicas: ≈ 10 min de simulación + reevaluación con 50 réplicas (≈ 1,5 min) + sobrecosto del algoritmo (SMAC-RF/SK/KGCP ajustan modelos; en las pruebas de humo el sobrecosto fue pequeño). Se toma 15 min por corrida como valor de planificación (20 min para ASTRO-DF, pendiente de medir).

| Bloque | Corridas | Horas-núcleo |
|---|---|---|
| A. Líneas base y 2×2 (≈ 7 configuraciones × 50 réplicas) | 7 × 50 réplicas | 0,2 |
| B. Piloto: SMAC-SK, 3 seeds × 6 μ | 18 | 4,5 |
| C1. SMAC-SK, SPSA, SMAC-GP × 2 μ × 15 seeds | 90 | 22,5 |
| C2. SMAC-RF, SK-Adaptive, SK-KGCP, ASTRO-DF × 15 seeds | 60 | 16 |
| C3. SMAC-SK, 4 μ restantes × 15 seeds | 60 | 15 |
| E. Persistencia 3 años (3 políticas × 20 réplicas) | — | 0,7 |
| **Total** | | **≈ 59 h-núcleo** |

Tiempo real = total / núcleos: 4 núcleos ≈ 15 h; 8 núcleos ≈ 7,5 h; 16 núcleos ≈ 3,7 h (agregar 25 % de margen). La corrida es reanudable (JSON por corrida). Orquestador: `correr_plan_hcms.py` (7 métodos, mismo presupuesto de réplicas reales, μ por argumento, reevaluación con 50 réplicas, JSON por corrida reanudable; `--dry_run` imprime este estimado). Medido en pruebas de humo (1 seed, presupuesto reducido): los 7 métodos corren de principio a fin.

ASTRO-DF (medido): el muestreo adaptativo gasta ≈ 75 réplicas por iteración (13 puntos × ≈ 6 réplicas) más ≈ 5 de la evaluación inicial; con 300 réplicas completa ≈ 3 iteraciones (≈ 230 réplicas, no inicia una iteración que exceda el presupuesto). Es una limitación de ASTRO-DF en 12 dimensiones con presupuesto de 300 y debe declararse en el paper. Conteo de réplicas: archivo contador (`HCMS_COUNT_FILE`, un byte por `run_once`); en ASTRO-DF se usa el mayor entre ese conteo y el interno (`reps_total`).

Estimación por método con el orquestador (15 seeds, 300 réplicas + 50 de reevaluación; `--dry_run`): SMAC-GP 3,8 h-núcleo; SMAC-RF 4,4; SMAC-SK 4,1; SK-Adaptive 4,1; SK-KGCP 4,4; ASTRO-DF 3,0; SPSA 3,8 (total 27,5 h-núcleo por valor de μ).

## 8. Orden de ejecución

1. Decisión de versión del simulador, validación (Fase A.1) y KPI (`evaluador_kpis.py`).
2. Fase A.2–A.4 (rápida).
3. Prueba de humo del script con 2 seeds.
4. Fase B (piloto) y fijación de λ*.
5. Fase C1 → C2 → C3; Fase D automática al final de cada corrida.
6. Fase E y reescritura del paper con el análisis pre-especificado.

## 9. Pendientes para que sea ejecutable

Cerrado: lista inicial (416, datos del autor), 20 % de exámenes previos, 12 variables y rangos, KPI definitivos, objetivo estandarizado J_μ (implementado en el simulador y en los módulos), módulos optimizadores actualizados (pruebas de humo OK).

Abierto (decide el autor):
- **Congelar `simulador_corregido/`** (nuevo hash en `SIMULADOR_CONGELADO.json`, y `verificar_simulador.py` apuntando a él). Hoy `verificar_simulador.py` comprueba el simulador de la raíz (0f61a67), que ya no es el que importan los módulos.
- ~~μ* y grilla de μ~~ → DECIDIDO (§10.1); queda el piloto de confirmación.
- Mínimo histórico de las tasas administrativas.
- Núcleos disponibles en la máquina de Pelluhue (determina el tiempo real).
- Validación del simulador corregido contra sept-2025 (ya hecha para primera consulta jul–sep; declarar limitaciones).

## 10. Elección de μ (análisis `analisis_lambda/`)

Método: diseño Sobol de 400 configuraciones × 3 réplicas (simulador congelado); GP sobre el ATS penalizado (validación cruzada 5 pliegues: R² = 0,993, RMSE = 2,4 días con sd del ATS = 29 días); para cada μ se busca la configuración que minimiza J_μ según el GP (32.768 candidatos Sobol) y se valida con 20 réplicas nuevas.

Curva ATS–C validada (ATS del incumbente = 308,0):
| μ | C | ATS penalizado | vs incumbente | Circuito estricto |
|---|---|---|---|---|
| 0 | 1,59 | 213,0 | −30,8 % | 1829 |
| 0,02–0,10 | 1,42 | 220,0 | −28,6 % | 1791 |
| 0,15 | 1,35 | 228,3 | −25,9 % | 1673 |
| 0,25–0,35 | 1,23 | 231,3 | −24,9 % | 1576 |
| 0,50 | 1,14 | 242,6 | −21,2 % | 1365 |
| 0,75 | 1,09 | 249,7 | −18,9 % | 1382 |
| ≥ 1 | 1,01 | 271,3 | −11,9 % | 1176 |

Lectura: (i) incluso sin recursos adicionales (C ≈ 1,01) el ATS baja 11,9 %, por las variables sin costo (bloqueos, consultas vacías, contactabilidad); (ii) la pendiente cae de ≈ 270 días por unidad de C (μ ≈ 0,9) entre C = 1,01 y 1,09 a ≈ 125 (μ ≈ 0,4) entre 1,14 y 1,23, y a < 40 (μ < 0,13) sobre 1,35; (iii) con μ = 0,25 se obtiene el 81 % de la mejora máxima con +23 % de recursos; bajar a μ = 0,15 agrega solo 1 punto porcentual por +12 % de recursos. **Codo ≈ μ = 0,25.**

Propuesta (el autor aprobó el criterio del codo): μ* = 0,25; μ bajo = 0,1 y μ alto = 0,5 para la sensibilidad. La grilla {0,05; 0,1; 0,25; 0,5; 1; 2} tiene redundancia: μ ≤ 0,10 da el mismo óptimo (C = 1,42) y μ ≥ 1 también (C = 1,01); se propone {0,1; 0,15; 0,25; 0,5; 0,75; 1}. Pendiente: confirmar con el piloto de SMAC-SK (3 seeds).

### 10.1 Decisión (autor, 2026-12-16)

- **Objetivo de optimización:** J = ATS_pen + μ·ATS_REF·(C−1), con **μ\* = 0,25**; sensibilidad con μ = 0,1 y 0,5; grilla {0,1; 0,15; 0,25; 0,5; 0,75; 1}.
- **Biobjetivo:** no se optimiza ATS vs pacientes atendidos (mejoran juntos a lo largo de la frontera: circuito estricto 1176→1829 mientras el ATS baja 271→213, y sin C el óptimo sería gastar todo el rango). El frente de Pareto es ATS–C, obtenido con el barrido de μ; los pacientes atendidos (circuito estricto) y las salidas sin atención se reportan a lo largo de la frontera como resultado secundario.
- **Chequeo ε:** ATS mínimo sujeto a C ≤ 1,23 debe coincidir con el óptimo de μ = 0,25.
- **Limitaciones a declarar:** C pondera los 8 recursos por igual (no es costo monetario; sensibilidad con otra ponderación); el codo es un criterio; frontera estimada con GP (R² = 0,993) y validada con 20 réplicas.

## 11. Métodos del benchmark (actualizado 2026-12-16)

Nueve métodos con el mismo presupuesto de ≈300 réplicas reales: SMAC-GP+EI (M4), SMAC-RF (M4RF), SMAC-SK (M7), SK-Adaptive (M8), SK-KGCP (M10), ASTRO-DF (M11), SPSA (M13), **Random Search (RS)** y **Recocido simulado (SA)** (`modulos_rs_sa_hcms.py`; RS = 100 configuraciones × 3 réplicas; SA de Alrefaei y Andradóttir con acumulación de réplicas, L = 3, T = 5 días sin afinar, punto inicial Sobol por macro-semilla).

Conteo real de réplicas (verificación, 1 seed): M10 300, M8 292, M11 289 (última iteración con muestreo reducido), RS y SA exactos; SPSA corregido a 19 iteraciones × 15 réplicas (290; cada iteración evalúa x+, x− y el nuevo iterado).
Semillas: optimización con rango propio por macro-semilla (`HCMS_SEED_BASE` = 1.000.000 + 100.000·seed); reevaluación común 900000+r para todos los métodos, el incumbente y las políticas manuales.

### 10.2 Piloto SMAC-SK (3 seeds, μ* = 0,25, 300 réplicas, reevaluación 50 con semillas 900000+)

| Seed | J reevaluado | ATS penalizado | C | Circuito estricto | Cupos control |
|---|---|---|---|---|---|
| 0 | 263,6 | 238,7 | 1,32 | 1573 | 70 |
| 1 | 256,5 | 232,6 | 1,31 | 1556 | 70 |
| 2 | 251,6 | 225,3 | 1,34 | 1730 | 70 |

Réplicas usadas: 300 exactas en las tres. Referencia del GP (400 configuraciones, 1.200 réplicas) en μ = 0,25: J = 249,0 (ATS 231,3, C 1,23). SMAC-SK con 300 réplicas queda entre +1 % y +6 % de esa referencia (ATS 225–239 contra 308,0 del incumbente, −23 % a −27 %). Hallazgos: (i) los cupos de control quedan en el máximo del rango (70) en las tres seeds, es decir, el límite superior está activo (ya el GP usaba 65); (ii) la contactabilidad tiende a 85 % (no contactable 0,15) en 2 de 3; (iii) tiempo ≈ 20 min por seed con 3 corridas en paralelo en 4 núcleos (estimado 16).

### 10.3 Piloto SPSA (3 seeds, μ* = 0,25)

Réplicas usadas: 290 exactas (19 iteraciones × 15 + 5). J reevaluado 274,4 / 275,9 / 274,7 (sd 2,5); ATS penalizado 263,5 / 212,1 / 262,4 y C 1,14 / 1,83 / 1,16: tres puntos de partida distintos terminan en soluciones distintas con el mismo J (la seed 1 compra ATS con muchos recursos, las otras dos ahorran recursos). Quedan ≈ 10 % por encima de SMAC-SK (J 252–264) con este presupuesto, como se esperaba de un método local con 19 iteraciones. Cupos de control en 70 (máximo del rango) en las tres.

**Decisión (autor, 2026-12-16):** el mínimo de las tasas administrativas queda en 0,05 (bloqueo 1ra, bloqueo post-control, consultas vacías) y la contactabilidad máxima en 85 %; no existe un mínimo histórico, y se declara como limitación (las soluciones que llegan a estos extremos requieren un esfuerzo de gestión que no está medido).

### 11.1 Rendimiento en un notebook (i5-1334U, 12 hilos, 16 GB)
Con 8 procesos y sin limitar los hilos numéricos, el ritmo medido fue de 38 configuraciones SMAC por 10 minutos (load average 32): las librerías numéricas usan todos los hilos en cada proceso. Los scripts de lanzamiento fijan ahora `OMP_NUM_THREADS=OPENBLAS_NUM_THREADS=MKL_NUM_THREADS=NUMEXPR_NUM_THREADS=1`.
