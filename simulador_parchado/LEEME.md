# Simulador parchado (copia de trabajo, NO es el simulador congelado del paper)

Copia de `simulador_corregido/simulador_clinica_baseline.py` con parches que no alteran la dinámica ni la secuencia aleatoria
(verificado: J_hcms, ATS_pen, TTS, atendidos y lista de espera idénticos en semillas 900000 y 900001, 52 semanas).

Parches: matplotlib/logging fuera del import (workers con spawn); feriados con rango completo de años; `summarize()` con unión de claves
y sin dict (`ats_cens_por_grupo` -> `_ats_cens_por_grupo`); `pacientes_circuito_completo` = `len(completo_ok)`; utilización dividida por la
capacidad; `_seed_offset` en cada réplica y orden por semilla en main().

NO incluidos (cambian la dinámica; exigirían recalibrar ATS_REF y re-correr): cancelación de la cola de reconversión, índices de slots en los despachadores,
locks, calendarios por cfg, `cum_removed_total` de post-consulta (solo afecta lista de espera final y validaciones).
Los 135 resultados del paper usan el simulador congelado; esta copia sirve para trabajos futuros.
