# Auditoría del modelo de simulación (paso a paso)

Objetivo: que la lógica del simulador refleje el servicio real antes de aplicar los algoritmos de optimización.
Método por etapa: (1) qué hace el código, en lenguaje llano; (2) parámetros y de dónde salen; (3) pruebas objetivas (invariantes, sensibilidad); (4) preguntas al conocedor del servicio; (5) decisión: correcto / corregir / supuesto declarado.
El archivo `simulador_clinica_baseline.py` no se modifica; las correcciones van en `simulador_corregido/`.

Estados: ☐ pendiente · ◐ revisada, con hallazgos abiertos · ✔ cerrada con el autor.

## Etapas (en el orden del paciente)

| # | Etapa | Código principal | Estado |
|---|---|---|---|
| 0 | Reloj, calendario, semillas, modo benchmark | `SimConfig`, `CAL_UGD`, `run_once` | ◐ (falta publicación de agenda) |
| 1 | Llegadas, rechazo APS, prioridad, endometriosis | `daily_arrivals`, `arrival_at` | ✔ |
| 2 | Lista inicial sembrada (primera consulta y post-consulta) | `_seed_backlog`, `_seed_post_backlog` | ◐ |
| 3 | Reconversión, revisión de matrona, ajuste local, ruta de exámenes previos (20 %) | `reconversion_pipeline`, `special_prefirst_route` | ◐ |
| 4 | Publicación de agenda y cupos de primera consulta | `weekly_pre_publish_loop`, `_book_first_consult_slot` | ✔ |
| 5 | Contacto y agendamiento por el agente UGD | `agent_dispatcher_first` | ✔ |
| 6 | Día de la cita: cupo sin usar, CNU, bloqueo, consulta | `appointment_event_first` | ✔ |
| 7 | Asignación de ruta tras la primera consulta | `start_post_consulta` | ✔ |
| 8 | Exámenes (ecografía y laboratorio): publicación y reserva | `weekly_*_slots_loop`, `_book_from_pool` | ✔ |
| 9 | Ruta de control | `route_control`, `agent_dispatcher_post_ugd`, `dispatcher_post_matrona`, `post_control_appointment_event` | ✔ |
| 10 | Ruta pre-quirúrgica | `route_preq`, `preq_weekly_selector_loop` | ☐ |
| 11 | Ruta quirúrgica, becado, control post-operatorio | `route_quir`, `_after_surgery`, `weekly_surgery_tokens_loop` | ◐ |
| 12 | Cierre, alta y definición de KPI | `_complete_post`, `run_once` | ◐ |
| T | Pruebas transversales: conservación de pacientes, CRN, validación contra datos | | ☐ |

## Hallazgos abiertos hasta ahora

| Etapa | Hallazgo | Tipo | Acción |
|---|---|---|---|
| 2 | La lista inicial suma 388 pacientes (2+138+248); el texto del caso dice 318. | Dato | Cerrado: el autor usa 388 (2 baja, 138 media, 248 alta); el 318 del texto del paper debe corregirse |
| 3 | Exámenes previos a la primera consulta: 20 % en el código (`special_dx_share`); el autor indicó 30 %. | Parámetro | Cerrado: el autor usa 20 % (valor del código) |
| 8 | `ugd_lab_slots` se genera cada semana pero ningún proceso lo consume; `cupos_laboratorio_ugd` no tiene efecto. | Error | Corregido en `simulador_corregido/` (por validar) |
| 8 | Cada tipo de examen dura 60 min y la jornada es de 8 h: el máximo es 40 cupos por semana. Los rangos de 20–100 (laboratorio) y 10–50 (ecografía) superan ese tope. | Error | Corregido: los cupos de examen ya no tienen tope de 8 por día (hay capacidad en paralelo). Con el tope, los 54 laboratorios UGD del servicio quedaban en 40. Ahora se generan 54 por semana, y los rangos 20–100 (laboratorio) y 10–50 (ecografía) son efectivos. |
| 8 | Los cupos de examen existen solo para la semana en curso; si no hay, el paciente espera hasta el lunes y reintenta cada 10 min (cola por lotes, sin prioridad). Esto además hace lento el simulador. | Diseño | Confirmar con el servicio |
| 9 | En la ruta de control con UGD, los controles vacíos se repiten solo reservando ecografía, no laboratorio. | Posible omisión | Revisar |
| 11 | Cirugía: 20 por semana, espera CRS de 60–90 días y control a 30 días son parámetros fijos, fuera de las variables de decisión. | Alcance | Declarar |
| 12 | `_complete_post` se invoca también cuando el paciente abandona (sin cupo de examen o resultado distinto de "attended"); esos casos entran al ATS. | Definición | Decidir criterio |
| 12 | El ATS es el promedio de quienes terminan antes del día 364 (censura a la derecha). | Definición | Declarar o complementar |
| 12 | `total_atenciones` suma primeras consultas y circuitos completados; no es el número de pacientes distintos. | Definición | Renombrar |
| 6 | Los bloqueos y las citas sin uso devuelven al paciente a la cola; el texto del caso habla de pérdidas. | Texto del paper | Corregir el texto |
| 0 | Feriados: el modelo original no tenía. Decisión del autor: solo Semana Santa, Fiestas Patrias y fin de año; atención de lunes a viernes. | Corregido | Cerrado: solo Semana Santa, Fiestas Patrias y fin de año; lunes a viernes |
| 0 | Matrona trabaja 08–15 (7 h) y UGD 08–16 (8 h). El autor confirma que tienen horarios distintos; se mantienen esos valores El autor confirmó: matrona 08–15, UGD 08–16. | Dato | Cerrado |
| 0 | Un solo generador aleatorio por réplica: al cambiar la configuración cambian todos los sorteos posteriores; no hay números aleatorios comunes entre configuraciones. | Diseño | Declarar; comparar con réplicas independientes |
| 0 | Cerrado (autor): la agenda se publica 5 días hábiles antes: en la práctica, el lunes a las 16:00 de la semana previa (una semana antes). | Parámetro | Confirmar con el servicio |
| 1 | **Llegadas en fines de semana.** Los datos reales (CMI, consulta nueva, ene–sep 2025: 714 ingresos) casi no tienen ingresos sábado/domingo (11 de 714). El modelo sortea llegadas los 7 días con parámetros ajustados por día hábil (real 3,62 por día hábil; modelo 3,57). Resultado: 25 pacientes/semana en el modelo contra 18,3 reales (+37 %). | Error probable | Sortear solo lunes a viernes (por confirmar con el autor) |
| 1 | Prioridad de las llegadas: datos 74 % alta / 25 % media / 0,3 % baja; modelo 65 % / 35 % / 0,005 %. | Parámetro | Cerrado: el autor mantiene 65/35/0,005 del modelo (diferencia con los datos declarada) |
| 1 | Los ingresos reales se concentran en lunes y martes (4,6 y 4,3 por día) frente a 2,9–3,2 el resto de la semana. El modelo usa la misma tasa todos los días. | Diseño | Evaluar (efecto pequeño) |
| 2 | Lista al 30-sep-2025 (consulta nueva, CMI): 394 pacientes (379 esperando hora, 10 agendados, 5 egresados después del corte); prioridad 253 alta / 139 media / 2 baja. El modelo siembra 388 (248/138/2): coincide, y no se encontró el 318 del texto. | Dato | Usar 394 o dejar 388 declarado; corregir el texto |
| 2 | Días en lista al corte (real, alta): media 109, mediana 105, máx 264; (real, media): 107, 106, 236. Modelo: 119/111/281 y 115/110/245. | Parámetro | Cerrado: recalibrado con el Excel (alta: 270·Beta(1,0; 1,44) − 0,5, media 109 d; media: 245·Beta(0,84; 1,14) − 0,5, media 103 d; KS p = 0,28 y 0,75) |
| 12 | Referencia real: 291 atenciones realizadas en 39 semanas (7,7 por semana; 10–16 por semana en los últimos meses); espera real hasta atención (solo atendidos, con censura): media 63, mediana 42 días. | Dato de validación | Comparar con el modelo |
| 1 | Ajuste de la distribución de llegadas (194 días hábiles, ene–sep 2025): la binomial negativa del modelo (n=8,99; p=0,7157, sin truncar) se ajusta bien a los conteos por día hábil (chi² p=0,38; media real 3,62, IC95 del modelo 3,26–3,90; la reestimación da n=8,55, p=0,7024); Poisson se rechaza (p<0,001). | Validación | Distribución adecuada |
| 1 | El código re-sortea los ceros: elimina los días sin llegadas (reales: 14 de 194, 7,2 %) y sube la media diaria de 3,57 a 3,76 (+5 %). Ese +5 % se compensa por casualidad con el 5 % de rechazo APS (neto 3,57 contra 3,62 real). | Defecto menor | Permitir ceros; decidir el rechazo APS según la respuesta del autor |
| 1 | Los ingresos por día de la semana difieren (Kruskal-Wallis p=0,003): lunes 4,64, martes 4,31, miércoles 2,89, jueves 3,08, viernes 3,18. Autocorrelación diaria 0,06 (no hay arrastre). | Diseño | Opcional: tasa por día de semana |
| 2 | Lista de control inicial: el Excel (consulta repetida, CMI, al 30-sep-2025) tiene 811 pacientes en lista con prioridad 71,8 % alta / 26,1 % media / 2,1 % baja; el modelo siembra 700 con 72/26/2 (mismas proporciones). Los 200 pre-quirúrgicos y 170 en espera de cirugía no se pueden verificar con el Excel (no hay filas de cirugía de CMI); el autor indica que son cifras aproximadas del hospital. | Dato | Cerrado: se deja 700 (dato entregado por el hospital); 200 y 170 declarados como aproximados |
| 2 | La prioridad de los 1.070 se aplica con las mismas proporciones (72/26/2) a las tres rutas, sorteada al azar (≈770 alta, 278 media, 21 baja). | Supuesto | Cerrado: prioridad 72/26/2 para los 1.070 (el autor revierte el cambio a 65/35/0,005) |
| 3 | Proceso real descrito por el autor: una sola fila de espera; de ahí se selecciona quién entra a reconversión por prioridad y luego antigüedad. En el modelo todos entran a reconversión de inmediato (capacidad 3 × 5 min, ~288 por día); la regla prioridad+antigüedad se aplica después, al elegir a quién contactar y agendar (`pick_patient_first`). Dentro de reconversión el orden entre iguales es por orden de creación, no por antigüedad. | Diseño | Cerrado: reconversión no es cuello de botella; los pacientes avanzan hasta que hay cupo y ahí rige prioridad y antigüedad. El modelo ya funciona así. |
| 4 | El incumbente sortea los cupos semanales de primera consulta con una gamma (media ≈15, desv. ≈5); los algoritmos usan un número fijo (variable `horas_especialista_1ra`, en realidad cupos de 20 min, no horas). | Diseño | Cerrado (autor): se mantiene así; declarar la diferencia en el paper |
| 4 | El nombre `horas_especialista_1ra` es engañoso: son cupos por semana. | Nomenclatura | Renombrar en el paper |
| 5 | El agente de primera consulta trabajaba lunes a sábado (`{0..5}`) y el de post-consulta solo el lunes (`{0}`). | Error | Corregido (autor): ambos lunes a viernes |
| 5 | Contactabilidad: el modelo usaba 85 % (no contactable 0,15) en el incumbente; el autor indica 70 % en el incumbente, que sube a 85 % si aumentan los días de publicación. | Parámetro | Corregido: `not_contactable_p = 0.30` en `simulador_corregido/` |
| 5 | Diseño de variables: se reemplaza `dias_publicacion` por la contactabilidad como variable de decisión (los días de publicación quedan fijos en 5). Rango confirmado por el autor: contactabilidad 70 %–85 % (no contactable 0,30 a 0,15; incumbente 0,30). | Diseño | Cerrado; pendiente actualizar `modulo_11_astrodf.py` y los demás módulos (rango de `pct_no_contactabilidad` a 0,15–0,30 y quitar `dias_publicacion`) |
| 6 | Confirmación 48 h antes (solo citas con más de 48 h de anticipación): el 22 % cancela y **sale del sistema** (cierre `canceled`, sin reingreso); el 25 % de los restantes no confirma y vuelve a la fila. En el Excel (CMI, consulta nueva, 325 egresos) las salidas por renuncia (5) e inasistencia (1) suman ~2 %. | Error | Corregido según el diagrama del servicio: quien no confirma (22 %) libera el cupo y se reagenda; ya no sale del sistema |
| 6 | Bloqueo (32 %): el médico cancela el cupo; el cupo se pierde (no vuelve al conjunto) y el paciente vuelve a la lista de espera, con reagendamiento desde la siguiente publicación. `unused_pct` vale 0. | Supuesto | Cerrado: el paciente reagenda desde la siguiente publicación; los cupos que no se ocupan se pierden |
| 6 | Cancelación 'a la hora' en citas agendadas con menos de 48 h (33 %): no existía. | Omisión | Corregido (autor): vuelve a la lista de espera y puede reagendar desde la siguiente publicación (`short_cancel_p=0.33`) |
| 6 | CNU: 0 % en el modelo; 7 % en el diagrama. Bloqueo 32 % y CNU 7 % son del total de citas (un solo sorteo). | Parámetro | Corregido: `cnu_pct=0.07` |
| 6 | Duración de la primera consulta: 20 min en el modelo; el autor indica 30 min. El control post dura 20 min (confirmado). | Parámetro | Corregido: nuevo parámetro `first_consult_duration_min=30` (afecta cupos por día: máximo 16, y utilización) |
| 6 | Los cupos devueltos se reinsertaban al inicio del conjunto (rompía el orden cronológico). | Defecto menor | Corregido: reinserción ordenada |
| 5 | Los intentos de contacto fallidos se acumulaban durante toda la vida del paciente (con 30 % de no contacto y reagendamientos, salían ~2,3 pacientes por semana). | Error | Corregido (autor): 3 intentos por cada cita; el contador se reinicia al lograr contacto |
| 5 | Llamadas del agente: el modelo hace 68 llamadas de contacto por semana y 20 agendamientos (14,8 de 5 min y 5,3 de 15 min, coinciden con el diagrama: 15 y 5); el diagrama indica unas 100 llamadas de 5 min por semana. | Calibración | Aplicado (autor): se agregan 32 llamadas por semana como carga de fondo del agente (`extra_agent_calls_per_week=32`); falta confirmar su origen |
| 7 | Los pacientes de diagnóstico especial (20 %) iban directo a la ruta quirúrgica sin pasar por la pre-quirúrgica. | Error | Corregido (autor): pre-quirúrgica y luego quirúrgica (`route_preq`) |
| 7 | Porcentajes de ruta (67 % control, 5 % pre-quirúrgica, 28 % cirugía) y 67 % de control con laboratorio: datos del hospital. 70 % de los exámenes de control los agenda la matrona y 30 % UGD. | Dato | Cerrado |
| 7 | Consulta vacía (paciente llega al control sin exámenes, solo en la ruta UGD): existe (`empty_control_p_ugd`, 30 %, variable de decisión); gasta 20 min del especialista y rebookeaba solo ecografía. | Omisión | Corregido (autor): para dar el control el paciente debe llegar con laboratorio (67 %) y ecografía (100 %); si falta alguno, consulta vacía y se vuelven a reservar los exámenes requeridos. Aplica a todo control UGD (antes solo a los que requerían laboratorio). En la ruta matrona no ocurre. |
| 9 | Consultas vacías observadas: 5 en 16 semanas con 309 controles atendidos; la fracción esperada (UGD con laboratorio ×30 %) sugiere más, pero los controles atendidos incluyen seguimientos mensuales que no pueden ser vacíos. | Por verificar | Contar por tipo de control en la etapa 9 |
| 8 | Cupos reales del incumbente (autor): ecografía UGD 25 por semana, laboratorio UGD 54 por semana, 1 hora cada uno. Coinciden con los valores del modelo. | Dato | Cerrado para UGD; falta confirmar matrona (modelo: 25 y 25) |
| 8 | Agenda de exámenes (autor): se pueden agendar con antelación, respetando la misma prioridad y antigüedad de primera consulta y control; ecografía de matrona con plazo mínimo de 2 semanas y máximo de 25 cupos por semana; laboratorio con plazo de 2 días. | Rediseño | Aplicado: cupos publicados con 4 semanas de antelación (rodante), sin vaciar el conjunto cada lunes; si no hay cupo, el paciente espera hasta la siguiente publicación semanal y quien tiene mayor prioridad y antigüedad actúa primero (sin reintento cada 10 min). Parámetros `exam_advance_booking` y `exam_publish_horizon_weeks` (el horizonte de 4 semanas es supuesto). `mat_us_lead_days` pasó de 2 a 14. |
| 8 | Efecto del orden por prioridad y antigüedad en los exámenes: con orden, ATS 238,4 ± 9,0 y 302 circuitos completados; sin orden (llegada), ATS 207,0 ± 6,4 y 343 completados (8 semillas, 20 semanas, plazo de matrona 2 días). Los cupos y las reservas son los mismos; el ATS sube porque se completan primero los pacientes más antiguos y el ATS promedia solo a quienes terminan. | **Hallazgo de métrica** | Declarar; el ATS actual premia atender primero a los nuevos. Complementar con ATS que incluya a los censurados y con la lista de espera final (etapa 12) |
| 8 | Cuello de botella de exámenes: la ecografía de matrona (25 cupos por semana, 495 creados, 485 usados en 20 semanas; 822 solicitudes). El laboratorio de matrona usa 381 de 495; la ecografía y el laboratorio de UGD no son restrictivos. | Hallazgo | Declarar |
| 8 | Rendimiento: con la agenda anticipada una corrida de 20 semanas tarda ~0,8 s; antes ~65 s (sin reintentos cada 10 min). | Mejora | Cómputo de la optimización baja en dos órdenes de magnitud |
| 7 | Alta directa tras la primera consulta: el modelo mandaba a todos a post primera consulta. | Omisión | Corregido (autor): 10 % recibe el alta y 90 % pasa a post primera consulta (`first_consult_discharge_p=0.10`; no se aplica a los pacientes de diagnóstico especial, confirmado por el autor). |
| 9 | Cupos de control: el incumbente sortea cada semana horas = 3,5 + 26,8·Beta(0,945; 1,63), es decir unos 39,5 cupos de 20 min por semana (desv. 20,5; percentiles 10 y 90: 14 y 70); la variable `horas_control_post` (20–70, base 40) es un número fijo de **cupos** y no de horas. Matrona y UGD comparten el mismo conjunto de cupos (la matrona tiene precedencia en el bloqueo). | Validado | Cerrado: el autor confirma que el código tiene la distribución asociada. Comparación con el Excel (controles realizados por semana, 37 semanas completas): real media 19,1, desv. 11,1, p10 5, p90 34; modelo ≈ 23,7 atendidos por semana (39,5 cupos × 0,66 × 0,91), desv. ≈ 12; en las últimas 12 semanas el real promedia 27,3. |
| 9 | Contactabilidad en control UGD: los intentos fallidos se acumulaban por toda la vida del paciente. | Error | Corregido: se reinician al lograr contacto (por cada cita) |
| 9 | Bloqueo de control (mismo tipo que en primera consulta, confirmado por el autor: el médico cancela el cupo, el cupo se pierde y el paciente reagenda desde la siguiente publicación): 34 %; reagenda desde la siguiente publicación, hasta 3 veces (decisión del autor; antes 5, `max_control_rebooks=3`); luego el paciente sale del sistema como 'completado' sin atención (entra al ATS). Consulta vacía: hasta 2 repeticiones. No hay ciclos infinitos. | Cerrado | El parámetro también rige las citas pre-quirúrgicas y mensuales |
| 9 | `nsp_matrona_p = 0,09`: se aplicaba a toda cita posterior a la primera consulta (control UGD, mensual, pre-quirúrgica). El autor indica que significa que el paciente no se presentó cuando requería atención de matrona. | Error | Corregido: solo se aplica cuando la atención es de matrona (`need.source == 'matrona'`) |
| 9 | Endometriosis: el modelo daba una sola consulta mensual y el paciente salía. | Omisión | Corregido (autor): consulta a los 30 días y luego 2 consultas de seguimiento cada 6 meses (`endo_followup_repeats=2`, `endo_followup_gap_days=182`); el circuito se cuenta como completado al asistir a la consulta de 30 días (no perjudica el ATS); las consultas siguientes ocupan cupos de control; el bloqueo y la no presentación se aplican a todas las consultas mensuales y de seguimiento. Medido en 52 semanas (4 semillas): 31 consultas de seguimiento por año (≈0,6 por semana), utilización de los cupos de control 70,5 %. |

## Pruebas transversales planeadas

- Conservación: llegadas + lista inicial = atendidos + abandonados + aún en el sistema, en cada corte.
- Cada variable de decisión debe mover al menos un KPI en la dirección esperada (prueba de sensibilidad, ya en curso).
- Validación contra datos de septiembre de 2025 con la versión que se adopte.
- Igualdad de resultados con la misma semilla en dos ejecuciones (reproducibilidad).

## Registro de decisiones

Etapa 0, pruebas hechas (4 semanas, semilla 3): t=0 es lunes 00:00 y el primer minuto hábil es el lunes 08:00; sábado y domingo no son hábiles; el lunes 16:00 ya no es hábil; jornada UGD 2.400 min/semana (40 h), matrona 2.100 (35 h); el horizonte es semanas×7×24×60 min; dos ejecuciones con la misma semilla dan resultados idénticos. No se usa el módulo `random` más allá de sembrarlo.
Etapa 1, datos reales: archivo `Informe.ListaEspera septiembre` (101.603 filas de todas las especialidades; 2.308 de Ginecología Mín. Invasiva, de las cuales 714 son consulta nueva). Solo se guardan agregados; el archivo contiene nombres y RUT y no se sube al repositorio. El archivo parece incluir solo ingresos de 2025 (máximo 264 días en lista).
**Decisiones, etapa 1 (autor):** (1) llegadas solo de lunes a viernes, misma binomial negativa; (2) se permiten días con cero llegadas; (3) rechazo APS = 0, porque el Excel ya lo excluye (decisión anterior del autor). Aplicado en `simulador_corregido/` (`aps_reject_p=0.0`, `draw_daily_arrival_count` sin re-sorteo, `daily_arrivals` sin llegadas sábado y domingo). Verificado: 3,57 pacientes por día hábil, 17,9 por semana, 929 por año (real: 18,1 por semana). Pendiente: prioridad de llegadas (74/25 contra 65/35) y lista inicial.
**Decisiones, etapa 0 (autor):** feriados = solo Semana Santa (viernes y sábado santo), Fiestas Patrias (18 y 19 de septiembre) y fiestas de fin de año (25 de diciembre y 1 de enero), atención de lunes a viernes; los feriados se aplican al calendario (UGD, matrona, agentes), a las llegadas, a la publicación de cupos de consulta y de exámenes y a las fichas de cirugía (la capacidad del día feriado se pierde, no se reasigna). Supuesto de calendario: la semana 0 comienza el lunes 5 de enero de 2026, lo que deja 4 feriados en día hábil (3 abr, 18 sep, 25 dic, 1 ene) y 2.048 horas hábiles de UGD al año contra 2.080. Se puede apagar con `SIM_SIN_FERIADOS=1`.
**Confirmado por el autor (etapa 0):** horarios matrona 08–15 y UGD 08–16; feriados solo Semana Santa, Fiestas Patrias y fin de año; atención de lunes a viernes.
**Decisiones, etapas 2–3 (autor):** reconversión no es cuello de botella (sin cambio en el código); los 1.070 pacientes de la lista inicial post-consulta mantienen prioridad 72/26/2 (valor original; se probó 65/35/0,005 y el autor lo revirtió); control inicial = 700 (dato del hospital).
**Decisiones, etapa 1–2 (autor):** lista inicial = 388; exámenes previos a la primera consulta = 20 %; días ya esperados de la lista inicial recalibrados con el Excel (aplicado en `simulador_corregido/`). Prioridad de llegadas 65/35/0,005 sin cambio.
**Decisiones, etapa 4 (autor):** el incumbente conserva la distribución gamma de cupos semanales; los algoritmos usan valores fijos; duración de consulta 20 min; reparto por día (9/41/19/15/16 %) correcto; publicación con 5 días hábiles de anticipación en el incumbente, y la variable `dias_publicacion` busca aumentarla porque más días para agendar mejoran la asignación. Sin cambios de código.
**Decisiones, etapa 5 (autor):** el agente trabaja de lunes a viernes, en primera consulta y en post-consulta (`AGENT_BOOKING_WEEKDAYS_FIRST` y `_POST` = lunes a viernes en `simulador_corregido/`). Contacto: 3 intentos máximos, 5 min por intento, contactabilidad del incumbente 70 % (no contactable 0,30), paciente no contactado sale definitivamente del sistema; en los algoritmos la contactabilidad reemplaza a `dias_publicacion` como variable.
**Decisiones, etapa 6 (autor):** quien no confirma a 48 h se reagenda con menos de 48 h (no sale); si cancela a la hora una cita de menos de 48 h vuelve a la lista de espera; CNU 7 %, bloqueo 32 %; primera consulta de 30 min. Referencia: diagrama del flujo del servicio (agenda ≥48 h: 15 por semana, 5 min; <48 h: 5 por semana, 15 min; unas 100 llamadas por semana).
**Decisión, etapa 5 (autor):** los 3 intentos de contacto se cuentan por cada cita, no en total.
**Decisión, etapa 6 (autor):** si el médico cancela el cupo asignado, el cupo se pierde y el paciente vuelve a la lista de espera.
**Decisión, etapa 5 (autor):** usar las llamadas por semana del diagrama (100 llamadas de 5 min).
**Decisiones, etapa 6 (autor):** los cupos que no se logran ocupar se pierden; tras un bloqueo el paciente reagenda desde la siguiente publicación; el control dura 20 min. Sin cambios de código adicionales.
**Decisiones, etapa 7 (autor):** porcentajes de ruta del hospital; diagnóstico especial pasa por pre-quirúrgica y luego quirúrgica; 67 % de control con laboratorio; 70 % matrona / 30 % UGD; la consulta vacía aplica a todo control UGD (el control exige ecografía 100 % y laboratorio 67 %) y no ocurre en la ruta matrona.
**Decisiones, etapa 8 (autor):** UGD: 25 cupos de ecografía y 54 de laboratorio por semana, 1 hora cada uno; se elimina el tope de 8 cupos por día en los exámenes.
**Decisiones, etapa 8 (autor, matrona y agenda):** ecografía de matrona plazo 2 semanas y 25 cupos por semana; laboratorio plazo 2 días; agenda anticipada con prioridad y antigüedad.
**Decisiones, etapa 8 (autor, cierre):** horizonte de publicación de exámenes = 4 semanas (recurso que el servicio maneja); ecografía de UGD sin plazo mínimo (solo la disponibilidad de cupos); el flujo ecografía → laboratorio → control queda como está.
**Decisión, etapa 7 (autor):** tras la primera consulta el 10 % recibe el alta y el 90 % pasa a post primera consulta. (El autor retira lo dicho antes sobre pasar a pre-quirúrgica tras el control: el control termina en alta o seguimiento mensual, sin cambio.)
**Decisiones, etapa 9 (autor):** bloqueo igual que en primera consulta; no presentación cuando se requiere matrona (y en las consultas de seguimiento); 3 reagendamientos máximos; control de endometriosis a los 30 días y luego 2 consultas cada 6 meses; el circuito cuenta como completado al asistir a la consulta de 30 días.
(las decisiones se registran etapa a etapa con el autor)

## Etapa 10 — Ruta pre-quirúrgica (diagnóstico, pendiente de respuestas del usuario)
Lógica actual: cola `preq_queue`; cada lunes 08:00 se seleccionan `preq_select_per_week = 6` (prioridad, luego mayor espera); revisión matrona 20–30 min; eco matrona (lead 14 d) y lab (lead 2 d) desde pools compartidos; 10 % tratamiento especial de 7 días; consulta pre-quirúrgica en cupos de control (fuente matrona, nsp 9 %, 3 reintentos); luego ruta quirúrgica.
Medición (52 sem, 3 semillas): ingresan a la cola ~355-380 (200 iniciales + ~160 nuevos), se seleccionan 312 (6/sem), completan pre-q 270-290; cola máxima 194, cola final 42-66.
Preguntas abiertas: (1) ¿6 pacientes/semana es dato real? (2) ¿10 %/7 días de tratamiento especial? (3) ¿la consulta pre-q usa los mismos cupos de control? (4) ¿se aplica bloqueo/nsp a pre-q?
Decisiones Etapa 10 (usuario): 6 pacientes/semana ✔; 10 % tratamiento especial de 7 d ✔; consulta pre-q usa cupos de control compartidos ✔; bloqueo 34 % sí, **no presentación 0 %** (corregido: nsp no se aplica a kind='preq'); revisión matrona 20–30 min, eco 14 d y lab 2 d ✔ (pools de matrona; el usuario mencionó "o de UGD" para laboratorio: se mantiene pool matrona, confirmado: solo laboratorio matrona).

## Etapa 11 — Cirugía, becado, post-op (diagnóstico)
Lógica: ruta quir directa (matrona + eco + lab, +2 d) o desde preq; 50 % "alterado" (mitad tratamiento 7 d + lab matrona + consulta matrona; mitad consulta anestesia tras 21–30 d); revisión matrona; espera CRS 60–90 d; cupo de cirugía (20/semana, repartidos L–V, se pierden feriados); becado a los 4–6 d (agenda ≤5 d); control post-op a 30 d en cupo de control UGD; endometriosis → seguimiento (Etapa 9).
Medición (52 sem, 3 semillas): tokens de cirugía sin usar al final ≈ 590 de ~1000 → cirugía NO es cuello de botella (la espera la fija el lead CRS 60–90 d); becado atendidos 420–430; alterados 155–173 (tratamiento 78–98, anestesia 69–86).
Decisiones Etapa 11 (usuario): 20 cirugías/semana ✔; 50 % alterado y 50/50 tratamiento/anestesia ✔ (datos reales); espera CRS 60–90 d previa al cupo ✔; anestesia 21–30 d, tratamiento 7 d, becado 4–6 d (agenda ≤5 d), control 30 d ✔; sin cancelación de cirugía ✔. Sin cambios de código. Etapa 11 cerrada.
Corrección Etapa 10 (usuario): tras el tratamiento especial (10 %, 7 d) se requiere nuevo cupo de laboratorio matrona (lead 2 d), luego revisión de matrona y recién después cupo de control. Implementado en route_preq.

## Etapa 12 — KPI principal ATS con censura (implementado, pendiente de visto bueno final)
Usuario: el ATS incluye lo que esperan los pacientes de backlog. Implementado `ats_cens_days_mean`: todos los pacientes del sistema (iniciales con sus días ya esperados, post-backlog y nuevos); salidos → tiempo hasta salida (alta o abandono); siguen → espera hasta el cierre (52 sem). Se reportan además `ats_cens_inicial_days`, `ats_cens_nuevos_days`, `n_abiertos_cierre`, `n_salidas_sin_atencion`. El ATS antiguo (`tts_full_days_mean`) se mantiene como "ATS de completados".
Medición 52 sem (3 semillas): ATS cens ≈ 291 d (iniciales ≈ 365 d, nuevos ≈ 175 d); ATS completados ≈ 304–319 d; pacientes totales ≈ 2.370; abiertos al cierre 1.300–1.440; salidas sin atención 59–70.
Decisiones Etapa 12 (usuario): salidas sin atención como KPI aparte ✔ (`n_salidas_sin_atencion`); tiempo hasta primera consulta separado iniciales/nuevos ✔ (`t_primera_inicial_days`, `t_primera_nuevos_days`, con censura, excluye lista post-backlog de 1070); pacientes atendidos como segundo objetivo del frente de Pareto ✔ (`pacientes_atendidos` = primeras consultas atendidas; `pacientes_circuito_completo` = salidas por alta sin abandono, alternativo).
Medición 52 sem: t primera consulta iniciales ≈ 290–302 d, nuevos ≈ 145–161 d; pacientes_atendidos 480–511; circuito completo 828–957.

## Hallazgo (Etapa 12): dinámica de listas
Primera consulta: entrada 18/sem vs atención ~8/sem → la lista crece (388 → 650–725); coincide con la realidad según el usuario. Control: el modelo VACÍA la lista (700 → 230–280 en 52 sem) pero el usuario indica que en la realidad se acumula. Datos reales sobre evolución de la lista de control y nº de controles hasta alta: NO existen (parámetros no definidos → se tratarán como incertidumbre/escenarios). Los 39,5 cupos de control semanales son compartidos por todos los usos (matrona, UGD, preq, quir, post-op, mensual, seguimiento endometriosis).

## Escenarios de controles por paciente (parámetro `control_extra_p`, defecto 0.0 = comportamiento actual)
Implementado en route_control: tras el primer control atendido, con prob. p el paciente requiere otro control a ≥30 d (máx. 8), mismo recurso; n medio de controles = 1/(1−p).
Medición 52 sem (3 semillas): p=0 → lista control 700→230–280, util cupos 72 %, ATS cens 291.7, circuito completo 890; p=0.5 (2 controles) → lista 430–510, util 65 %, ATS cens 327.6, circuito 407; p=0.75 (4 controles) → lista 640–690 (se mantiene), util 63 %, ATS cens 345.7, circuito 218.
PENDIENTE de explicar: con más demanda la utilización de cupos BAJA (72→63 %) y los bloqueos suben (388→614 en una semilla) aunque los cupos reservados son similares; revisar antes de usar los escenarios.
Investigación utilización/bloqueos: (1) los bloqueos (34 %) solo se aplicaban a kind='control'; los demás usos de cupos (preq, quir, post-op, mensual) no se bloqueaban → al subir control_extra_p sube la proporción bloqueada (efecto esperado, no error). (2) ERROR corregido: la consulta pre-quirúrgica NO tenía bloqueo (el usuario indicó 34 %) → ahora kind in ('control','preq'). (3) Con más controles la utilización baja porque la separación mínima de 30 d hace que parte de la demanda no sea elegible cuando hay cupo libre. Pendiente de definir con el usuario: ¿bloqueo 34 % también en consulta quir (matrona), post-op y mensual?
Decisión (usuario): el bloqueo 34 % NO aplica a la consulta matrona de ruta quirúrgica, al control post-operatorio ni al control mensual → el código ya está así (solo kind control/preq se bloquean); sin cambios. Duda abierta: el seguimiento de endometriosis (cada 6 meses) hoy SÍ tiene bloqueo (decisión previa del usuario "si aplica bloqueo y nsp"); confirmar.
Decisión final (usuario): seguimiento de endometriosis (control mensual a 30 d y 2 consultas cada 6 meses) SIN bloqueo y SIN no presentación. Implementado: nsp ya no aplica a kind='monthly' (el bloqueo ya no se aplicaba a ese tipo; mi afirmación previa de que lo tenía era incorrecta: solo tenía nsp). nsp 9 % ahora solo en consultas de matrona (source='matrona') que no sean preq.

## Validación tiempo hasta primera consulta (atendidos, con backlog) vs Excel — 298 pacientes
Real: media 131 d, mediana 88, sd 122, p10 21, p90 348, máx 503. Modelo 39 sem (6 semillas, regla actual prioridad+antigüedad): media 183, mediana 182, p10 123, p90 236 → rechazado (KS D=0.56). Con selección aleatoria dentro de prioridad: media 148, med 132, p10 29, p90 285, KS D=0.18 (mejora pero aún rechaza); aleatoria sin prioridad D=0.22; mixta 50/50 D=0.40. Hallazgo: la regla estricta de "paciente más antiguo primero" produce esperas casi iguales entre sí; la realidad es muy dispersa (muchas esperas cortas y cola larga). Pendiente: el usuario debe indicar cómo el hospital elige a quién llamar/agendar. Simulador sin cambios.

## Re-análisis del Excel: validación tiempo a primera consulta (corrige la comparación anterior)
Hallazgos (CMI, consulta nueva, 714 filas, Ingreso 6-ene a 30-sep-2025; NO hay pacientes con ingreso anterior a 2025 → la lista real partió vacía en enero): 298 atendidos, 389 esperando al corte (DiasEnLista media 118, máx 281 = desde Ingreso), 27 salidas por otras causas.
Columna `total` (los 298 pegados por el usuario) = (FechaCita − Ingreso) + 2–248 d adicionales (media +67): incluye un tiempo previo al Ingreso cuyo origen está por confirmar. Desde Ingreso: media 64, mediana 42, p10 8, p90 173.
La comparación previa (modelo con 388 backlog vs 298 atendidos) NO era equivalente: los atendidos del Excel entraron todos en 2025 con lista inicial vacía.
Prueba equivalente (modelo, lista inicial 0, 39 sem, 6 semillas): atendidos 339 (real 298), lista final 321 (real 389), espera de atendidos media 44 / mediana 29 / p10 9 / p90 103 (real 64/42/8/173), KS D=0.17. El modelo se acerca bastante pero atiende ~14 % más y las esperas son algo menores → capacidad efectiva de primera consulta algo sobreestimada. Con backlog 388 el modelo no es comparable con estos datos.
Los días de backlog (DiasEnLista, media 118) NO están sobreestimados: provienen de la lista real al corte; si `total` fuera la espera verdadera estarían, al contrario, subestimados (~+67 d).

## Hallazgo clave: la columna `total` del Excel duplica la espera
Verificado en los 298 atendidos: `total` = DiasEnLista + (FechaCita − Ingreso) EXACTAMENTE (298/298), y `fecha cita atencion` = FechaCita − Ingreso. Ambas columnas miden lo mismo (espera desde Ingreso), así que `total` suma dos veces la misma espera (media 131 vs 64 real). Los 714 DiasEnLista pegados por el usuario coinciden con los de la base (atendidos: media 67, mediana 45.5; esperando: media 118, mediana 113). Espera real a primera consulta (atendidos) = FechaCita − Ingreso: media 64, mediana 42. Conclusión: los días de backlog NO estaban sobreestimados; la comparación válida es contra 64/42 (el modelo con lista inicial vacía da 44/29, KS D=0.17); el "tiempo previo al ingreso" de la pregunta anterior no existe (era el doble conteo).

## Validación jul–sep 2025 (modelo iniciado con la lista real reconstruida al 30-jun: 321 pacientes, edad media 77 d)
Real jul–sep: llegadas 18.2/sem, atendidos 11.4/sem, lista final 394, espera de atendidos media 85 / mediana 59 / p90 200.
Modelo actual (antiguo primero, cupos x1.0): atendidos 9.0/sem, lista final 484, espera 150/146/186, KS D=0.68.
Cupos x1.3: atendidos 11.5/sem, lista final 444, espera 132/123/175, D=0.60 (la regla "antiguo primero" no reproduce la espera).
Selección al azar dentro de prioridad: cupos x1.0 → 8.7/sem, espera 102/94/201, D=0.22; x1.15 → 10.4/sem, D=0.20; x1.3 → 12.1/sem, lista 434, espera 95/86/193, D=0.16.
Conclusión: dos desajustes: (1) capacidad efectiva ~20–25 % menor que la real reciente; (2) la regla de selección "más antiguo primero" no se parece a la realidad (esperas casi uniformes). Pendiente decisión del usuario sobre regla de selección y escala de cupos. Simulador sin cambios.

## KPI de espera separado (backlog previo vs dentro de la simulación) — implementado
`backlog_previo_inicial_days`, `espera_sim_primera_inicial_days` (+ `_atendidos_`), `espera_sim_primera_nuevos_days` (+ `_atendidos_`), `n_iniciales_atendidos_primera`, `n_nuevos_atendidos_primera`. Suma verificada: backlog previo 107.0 + espera en sim 184.3 = 291.3 = `t_primera_inicial_days` (52 sem, 6 semillas). Atendidos: iniciales esperan 101 d en la sim (239 de 387 atendidos), nuevos 168 d (238 de ~900).

## Análisis de primera consulta con el Excel (CMI, consulta nueva, ene–sep 2025)
Ingresos 714 (18.3/sem, sd 4.9; lun 181, mar 168, mié 110, jue 120, vie 124, fin de semana 11). Prioridad al ingreso: alta 531 (74 %), media 181 (25 %), baja 2. Atendidos 298 (alta 262, media 36); siguen esperando 389 (alta 248, media 139, baja 2). % atendido: alta 49 %, media 20 %. Espera de atendidos: alta media 62/mediana 43/p90 160; media prioridad 74/38/198. Esperando al corte: alta 119/112, media 117/113. Atendidos/semana: media 7.4, sd 4.6 (0–21); por día de la cita: lun 54, mar 130, mié 37, jue 44, vie 33. Salidas sin atención 34 (duplicado 10, error digitación 7, no pertinencia 7, renuncia 5, cambio condición 3, fallecimiento 1, cambio asegurador 1). GES 5/298; edad media 43.
Regla de selección (rango de antigüedad dentro de la misma prioridad al momento de agendar; 0 = el más antiguo, 0.5 = azar): media 0.53–0.55 (mediana 0.57–0.60; n 205–298) → la antigüedad NO se usa; la prioridad sí influye en quién es atendido. Regla observada: prioridad primero, azar dentro de prioridad.

## Cambios aplicados (usuario: "si") y prueba Mann–Whitney
Simulador corregido: `first_pick_random_in_priority = True` (prioridad y azar dentro de prioridad; False = antiguo primero) y `gamma_scale` 1.77 → 2.124 (x1.2; cupos incumbente ≈ 18.4/sem publicados).
Mann–Whitney (espera de atendidos, modelo vs Excel): 
- Jul–sep 2025 (lista real al 30-jun, 13 sem, 20 semillas): atendidos 10.6/sem (real 11.4); media 99 vs 85, mediana 91 vs 59; MW p=0.001, KS D=0.19 → se rechaza igualdad (el modelo espera más en la mediana); lista final 454 (real 394).
- Ene–sep 2025 (lista vacía, 39 sem, 20 semillas): atendidos 10.6/sem (real 7.4, el hospital iba subiendo); media 30 vs 64, mediana 15 vs 42; MW p<0.001, KS D=0.37 → rechazo esperado por la etapa de arranque.
Nota: con n grande los tests rechazan diferencias pequeñas; la validación jul–sep es la relevante.

## Decisión (usuario): se quita el aumento de 20 % de cupos (gamma_scale vuelve a 1.77). Descomposición backlog + simulación vs Excel (jul–sep 2025, t0 = 30-jun, lista real al 30-jun, modelo 13 sem, 20 semillas, solo atendidos)
Real: iniciales atendidos 104 (backlog al 30-jun media 79 + tiempo después de t0 media 32 [mediana 29] = 111); nuevos 44 (espera 25 d).
Modelo: iniciales 88/corrida (backlog 84 + en simulación 40 [mediana 37] = 124); nuevos 26/corrida (32 d).
Mann–Whitney tiempo en simulación: iniciales p=0.0004 (KS 0.20); nuevos p=0.038 (KS 0.19). El modelo es ~8 d más lento y atiende menos (88 vs 104; 26 vs 44), coherente con ~20 % menos capacidad que la real reciente. El backlog (84 vs 79 d) coincide. Nota: el Excel sí permite separar backlog y simulación de forma exacta (backlog = t0 − Ingreso; simulación = FechaCita − t0), no hay que estimarlo por diferencia.

## Validación del backlog inicial con las edades al corte 30-sep (416 valores entregados por el usuario)
Real (usuario): n=416, media 113.6, mediana 110, p10 20, p90 216, máx 264. (Mi reconstrucción propia daba 389 esperando, media 118; el usuario entrega 416 pacientes en lista al 30-sep → ~7 % más que los 388 del modelo.)
Modelo (Beta calibradas, muestra grande): media 108.3, mediana 101, p10 17, p90 212, máx 269. KS D=0.058 p=0.125; Mann–Whitney p=0.165 → no se rechaza igualdad. La diferencia de media (113.6 vs 108.3, −5 d) es pequeña. Pendiente decidir si el tamaño del backlog se sube de 388 a 416.

## Validación primera consulta jul–sep 2025 (modelo con lista real al 30-jun, cupos x1.0, 30 semillas)
Real: llegadas 18.2/sem (71 % alta); atendidos 11.4/sem (87 % alta); salidas sin atención 1.1/sem; lista final 394 (64 % alta); espera atendidos 85/59/200 (media/mediana/p90).
Modelo prioridad estricta + azar: llegadas 18.2 (64 % alta); atendidos 9.0/sem (99 % alta); salidas inalcanzables 0.9/sem; lista final 490 (57 % alta); espera 101/94/200; MW p=0.0002, KS 0.21.
Selección ponderada al azar (peso alta vs media): peso 2 → alta 0.82; **peso 3.3 → alta atendidos 0.88 (real 0.87), lista final alta 0.62 (0.64)**; peso 5 → 0.91. Esperas ~103/95/199 y atendidos 8.6/sem con cualquier peso; MW sigue rechazando (KS 0.20–0.22).
Conclusión: el peso 3.3 reproduce la mezcla de prioridades; la brecha restante es de capacidad (8.6 vs 11.4/sem) y de esperas cortas (mediana 95 vs 59). La validación de primera consulta NO está cerrada. Backlog inicial sí válido (MW p=0.165). Pendiente: decidir cómo cerrar la brecha de capacidad (el usuario rechazó x1.2).

## CNU del 7 % retirado (usuario)
El usuario pidió sacar el 7 % de CNU de la consulta nueva (`cnu_pct` 0.07 → 0.0; reversible). Efecto jul–sep (20 semillas): atendidos/sem 8.93 → 10.49 (real 11.4); lista final 488 → 466 (real 394); espera media 101 → 102 (real 85); Mann–Whitney sigue rechazando (p≈0.0002). El 9 % (`nsp_matrona_p`) no afecta la primera consulta (solo controles de matrona).

## Análisis solo con esperas > 60 d (usuario) — DiasEnLista (714) y atendidos jul–sep
(1) 714 DiasEnLista vs modelo con lista vacía 39 sem (cupos actuales, 20 semillas): real 55 % > 60 d (media 146, mediana 141) vs modelo 29 % (125/115); solo >60 d: MW p=1.8e-11, KS 0.21 → la comparación ene–sep no es válida (el hospital atendía 7.4/sem en el arranque y el modelo 10.5).
(2) **Atendidos jul–sep (lista real al 30-jun, cnu 0, 30 semillas):** todos: real media 85/med 59 vs modelo 102/93, MW p=0.0002; **> 30 d: real n=102 (69 % de atendidos) media 116/med 102 vs modelo 117/108, MW p=0.53, KS 0.09; > 60 d: real n=74 (50 %) 144/139 vs modelo 137/130, MW p=0.34, KS 0.13 → el modelo NO se rechaza para esperas > 30 y > 60 d.** La discrepancia está en las esperas cortas: ≤30 d son 31 % de los atendidos reales y 15 % en el modelo.

## Prueba: selección sin respetar prioridad (usuario: "los tiempos cortos son un problema de cómo eligen, no respetan prioridades")
Jul–sep, 30 semillas, cnu 0, peso alta 1.0 / 2.0 / 3.3: atendidos/sem 9.6/9.9/10.0; % alta entre atendidos 0.73/0.82/0.88 (real 0.87; % alta en lista ≈ 0.71); ≤30 d 15 % en los tres (real 31 %); ≤60 d 33 % (real 50 %); MW p<0.001 en los tres. Conclusión: ignorar la prioridad NO crea esperas cortas (15 % igual); y los datos reales sí muestran preferencia por alta (87 % vs 71 % en lista). Las esperas cortas dependen de la relación capacidad/lista (11.4/sem sobre ~350 pacientes en el real vs ~10/sem sobre ~420 en el modelo), no de la regla de elección.

## Regla de selección con "vicio del agendador" (usuario) — implementada y validada
Con probabilidad q el agendador toma al paciente MÁS RECIENTE elegible (sin mirar prioridad); si no, elige al azar con peso 3.3 para prioridad alta. Barrido jul–sep (30 semillas): q=0 → ≤30 d 15 %, MW p<0.001; q=0.15 → 26 %, p=0.30; q=0.30 → 35 %, p=0.26; q=0.50 → 50 %, p<0.001. Se adopta **q=0.20** (`first_pick_recent_p`, `first_pick_high_weight`=3.3; `first_pick_random_in_priority=False` vuelve a la regla original).
Resultado (60 semillas, lista real al 30-jun, cnu 0): atendidos 9.9/sem (real 11.4); alta 0.86 (0.87); nuevos atendidos 45 (44); ≤30 d 29 % (31); ≤60 d 43 % (50); espera media 88 (85), mediana 76 (59), p90 197 (200); **Mann–Whitney p=0.78, KS D=0.10 → no se rechaza**. Brecha restante: capacidad (9.9 vs 11.4/sem) y lista final (480 vs 394).

## Regla de selección configurable (usuario: la prioridad es relevante; configurable si dentro de ella se toma al azar o por antigüedad)
`first_pick_rule` ∈ {`prioridad_antiguedad` (original), `prioridad_azar` (defecto), `observada_excel` (peso 3.3 alta + sesgo q=0.20 hacia el más reciente, reproduce el Excel)}.
Jul–sep, 30 semillas: prioridad_antiguedad → ≤30 d 0 %, media 145, MW p<0.0001, KS 0.67; prioridad_azar → ≤30 d 15 %, media 101/mediana 92, MW p=0.0003, KS 0.19; observada_excel → ≤30 d 29 %, media 87/mediana 72, MW p=0.91, KS 0.10 (atendidos alta 0.86; real 0.87). Con prioridad estricta casi todos los atendidos son de prioridad alta (0.99–1.00 vs 0.87 real).

## Backlog inicial 388 → 416 (usuario)
`backlog_low_n/mid_n/high_n` = 2/147/267 (suma 416; misma proporción de prioridades que la lista al 30-sep: 64 % alta, 35 % media, 0.5 % baja). Distribuciones de días sin cambio (validadas: MW p=0.165).
Medición 52 sem (6 semillas, regla prioridad_azar): backlog previo 106 d; espera en sim hasta primera consulta de los iniciales 215 d; total iniciales 321 d; nuevos 135 d; iniciales atendidos 238 de 414; ATS con censura 301 d (antes 296); ATS completados 297 d; lista primera consulta al cierre 705.

## Agendas generadas (archivo del usuario: Agendas generadas GMI) — capacidad de cupos
Expandiendo cada bloque (Fecha Desde–Hasta, día de semana) a la semana de 2025 (6-ene a 30-sep): **Consulta Nueva: 20.2 cupos/sem (sd 8.3, rango 0–38; ene–jun 19.5, jul–sep 21.6)**, duración 68 % 20 min y 32 % 30 min, por día lun 19 %/mar 44 %/mié 14 %/jue 12 %/vie 10 % (modelo 9/41/19/15/16). **Consulta Repetida: 66.8 cupos/sem (sd 20.0, rango 19–117)**, 91 % 20 min y 9 % 15 min (modelo: 39.5 cupos de control/sem → PENDIENTE de revisar). 8 profesionales; hay 9 bloques con Fecha Desde > Hasta y rangos de vigencia con mediana 6 días (cautela en la expansión).
Calibración (jul–sep, lista real al 30-jun, 30 semillas): Gamma ajustada a la agenda (shape 5.63, escala 3.50; media 20.2) con CNU 0 → atendidos 13.1/sem (real 11.4); **con CNU 7 % restaurado → 11.7/sem, regla observada_excel: MW p=0.97, KS 0.11; prioridad_azar: MW p=0.002**. Se aplica gamma_shape=5.63, gamma_scale=3.50, cnu_pct=0.07 (ambos respaldados por datos: agenda y diagrama). Lista final modelo 471 vs real 394 (pendiente). Cupos de nueva usados por semana en el real: 11.4/21.6 ≈ 53 % (modelo con CNU ≈ 54 %).

## Cierre de la validación del tiempo hasta primera consulta (jul–sep 2025, lista real al 30-jun, 20–30 semillas, cupos de agenda + CNU 7 % + regla observada_excel)
Llegadas 232 (real 236); atendidos 152 = 11.7/sem (real 148 = 11.4/sem); salidas sin atención 16 (real 14); balance de lista: 317 + 232 − 152 − 16 = **380 (real 394)**; espera de atendidos media 87/mediana 75 (85/59); **Mann–Whitney p=0.97**, KS D=0.11; >30 d y >60 d: MW p>0.3 (corrida previa). Backlog inicial: MW p=0.165.
Aclaración: `wl_first_end` (480 vs 394) NO es comparable en esta prueba porque `cum_wait_total` se inicializa con el backlog configurado (416) y la prueba sembró 317 pacientes (diferencia ≈ +99); el balance real de la lista (380) sí coincide con el Excel.
Pendiente de cierre: elegir la regla `first_pick_rule` para los experimentos (con prioridad_azar la espera no valida: MW p=0.002).

## Regla definida (usuario): observada_excel como defecto. Comparación con los 298 DiasEnLista de atendidos
`first_pick_rule` = 'observada_excel' por defecto. Los 298 valores pegados = DiasEnLista de los atendidos (media 67, mediana 46, p90 181; coinciden 298/298 con la base).
Modelo (cupos agenda, CNU 7 %, observada_excel, 30 semillas): jul–sep (lista real 30-jun): real n=148 media 88/mediana 64/p90 203 vs modelo n=154 media 86/76/194, **MW p=0.45**, KS 0.15; >30 d MW p=0.13; >60 d MW p=0.30. Ene–sep desde lista vacía: real 298 (67/46/181) vs modelo 447 atendidos (29/14/80), MW p<1e-40 → rechazo esperado: en ene–jun el hospital atendía 5.2/sem con 19.5 cupos/sem (eficiencia ~27 %) y en jul–sep 11.4/sem con 21.6 (53 %); el modelo reproduce la etapa jul–sep, no el arranque.

## Regla definida por el usuario: prioridad primero y sesgo hacia los más nuevos → `prioridad_sesgo_nuevos` (defecto)
Prioridad estricta; dentro de ella, con prob. q=0.20 se toma al paciente más nuevo y si no al azar. Jul–sep (30 semillas): q=0.20 → atendidos 145 (real 148), ≤30 d 28 % (real 26 %), media 89/mediana 79 (88/64), **MW p=0.84 (0.69 con otra semilla), KS 0.13**; q=0.35 → p=0.009; q=0.50 → p<0.001. Costo: entre los atendidos la prioridad alta es ~100 % (real 87 %). `observada_excel` (peso 3.3 + sesgo) reproduce además el 87 %; queda como opción para sensibilidad. 52 sem (4 semillas): ATS completados 292.3, atenciones 1403.

## Validación formal con la configuración por defecto (prioridad_sesgo_nuevos q=0.20, cupos agenda Gamma 5.63/3.50, CNU 7 %, backlog real al 30-jun, 2 bloques x 60 semillas, jul–sep 2025, 148 atendidos reales)
Bloque A: atendidos 149/corrida (real 148); media 89 / mediana 79 / p90 196 (real 88/64/203); MW p=0.826, KS 0.13; >30 d p=0.117; >60 d p=0.269; 98 % de las corridas individuales no rechazan (p>0.05).
Bloque B: atendidos 154; MW p=0.805, KS 0.13; >30 d p=0.117; >60 d p=0.292; 100 % de corridas no rechazan. **PASA.**

## Comparación de las tres reglas con prioridad estricta (jul–sep, cupos agenda, CNU 7 %, 60 semillas, 148 atendidos reales)
prioridad_antiguedad: ≤30 d 0 %, media 132/mediana 126; MW todos p<0.0001, >30 d p<0.0001, >60 d p=0.37; KS 0.57 → NO pasa. prioridad_azar: ≤30 d 17 %, media 99/90; MW todos p=0.012, >30 d p=0.34, >60 d p=0.20; KS 0.15 → rechaza en el conjunto total. prioridad_sesgo_nuevos: ≤30 d 29 %, media 89/79; MW todos p=0.83, >30 d p=0.12, >60 d p=0.27; KS 0.13 → PASA. (real: ≤30 d 26 %, 88/64.)

## Cupos según la tabla dinámica de agendas (usuario: es su tabla; los cupos cambian cada semana → distribución de probabilidad)
Tabla dinámica (cada fila una vez, semana de generación), 2025 sem 1–39: Consulta Nueva media 14.1 sd 9.7 (jul–sep, sem 27–39: 19.9, sd 11.2, CV 0.56); Consulta Repetida media 41.5 sd 26.6 (jul–sep: 54.2, sd 25.7). La expansión por vigencia (20.2 / 66.8) se descarta.
Primera consulta: Gamma ajustada a jul–sep (media 19.9, sd 11.2): `gamma_shape` 3.00, `gamma_scale` 6.47. Revalidación (60 semillas, jul–sep): atendidos 143 (real 148); media 88/mediana 77 (88/64); MW todos p=0.70, >30 d p=0.13, >60 d p=0.33; KS 0.13 → PASA.
Controles: el usuario indica que la distribución actual (3.5 + 26.8·Beta(0.945, 1.63) horas → media 39.5 slots/sem, sd 20.5) coincide con la tabla dinámica (período ene–sep: 41.5, sd 26.6) → se mantiene sin cambios. Nota: en jul–sep la tabla da 54.2; queda pendiente si se usa el período completo o jul–sep para los controles (para la primera consulta se usa jul–sep).

## Decisión (usuario): período completo ene–sep 2025 para ambas distribuciones de cupos
Tabla de consulta nueva entregada por el usuario (sem 1–39): media 14.1, sd 9.7 (jul–sep 19.9) — coincide con mi cálculo. `gamma_shape`=1.97, `gamma_scale`=6.92 (media 14.1, sd 9.7). Controles sin cambio (media 39.5, sd 20.5 vs tabla 41.5, 26.6).
Revalidación jul–sep (lista real al 30-jun, 2 bloques x 60 semillas): atendidos 103 y 110 (real 148, −30 %); espera media 91/mediana 79–83 (88/64); MW todos p=0.91 y 0.85, >30 d p=0.10/0.08, >60 d p=0.41/0.38; KS 0.12–0.13. La FORMA de las esperas pasa, pero el volumen de atendidos queda 30 % bajo el real de jul–sep (con cupos jul–sep 19.9 daba 143–154). Limitación: el modelo con cupos del período completo reproduce el nivel anual, no el de jul–sep.

## Propuesta del usuario: dos distribuciones de cupos de primera consulta (1ª y 2ª parte del año) — prueba
Tabla: ene–jun (sem 1–26) media 11.1 sd 7.5 → Gamma shape 2.01, escala 5.27; jul–sep (sem 27–39) media 19.9 sd 11.2 → shape 3.00, escala 6.47.
Ene–jun (lista vacía, 26 sem, 30 semillas, cupos ene–jun): real 136 atendidos, espera 41/38/71 (media/med/p90) vs modelo 165 atendidos, 33/19/85; MW p<0.001, KS 0.28 → NO pasa (el hospital usó menos de lo que dicen los cupos: arranque del servicio, 5.2 atendidos/sem vs 6.3 del modelo). Jul–sep con cupos 19.9: atendidos 143–154 (real 148), MW p=0.70 → pasa.

## Decisión (usuario: "ok"): primera consulta con distribución de cupos de jul–sep 2025 (régimen actual)
`gamma_shape`=3.00, `gamma_scale`=6.47 (media 19.9, sd 11.2). Controles: período completo (3.5 + 26.8·Beta(0.945,1.63) horas; media 39.5, sd 20.5). Ene–jun solo como sensibilidad (2.01/5.27). Validación primera consulta jul–sep: atendidos 143–154 (real 148), MW p=0.70 → pasa. Etapa de primera consulta cerrada.

## Controles / post primera consulta: decisión (usuario: "el Excel es poco exacto en esta etapa") — no se calibra contra el Excel
Comparación indicativa jul–sep (no se usa para ajustar): Excel seguimiento: ingresos 45.1/sem, atendidos 28.6/sem, lista 624 (30-jun) → 811 (30-sep), espera atendidos media 66/mediana 44/p90 150. Modelo (13 sem, 10 semillas, solo necesidades creadas tras la siembra): atendidos ~21.5/sem, lista de control final ~537, espera 37/37/59 (sesgada a corta: excluye la lista sembrada). Etapa post-primera consulta se mantiene con los parámetros entregados por el hospital (agenda de controles, 700/200/170 pacientes iniciales, % de rutas, bloqueo 34 %, 3 reintentos) y se declara como limitación: sin validación estadística contra datos.

## Pacientes iniciales en post primera consulta (corrección: sí se consideran)
Los 1070 pacientes iniciales (700 control, 200 preq, 170 lista cirugía) se siembran con días ya esperados. Edades modelo: media 120, mediana 107, p90 217 (alta 123, media 110, baja 130) vs lista de seguimiento del Excel al corte (798): media 123, mediana 112, p90 245; KS D=0.10, MW p=0.51 → coinciden.
Dinámica 13 sem (10 semillas): atenciones 21.5/sem (Excel 28.6); lista control final ~537; iniciales atendidos (días ya esperados + simulación): 232 d de media (mediana 232, p90 296); necesidades nuevas 44/38/71. Excel: atendidos jul–sep media 66/mediana 44/p90 150, MENOR que la edad de la lista (123): en la realidad no se atiende al más antiguo primero (el modelo, que usa prioridad y antigüedad en controles, atiende a los antiguos: 232 d). Pendiente: decidir si los controles reciben también sesgo hacia los más nuevos.

## Controles con la misma regla que la primera consulta (usuario)
`post_pick_rule` = 'prioridad_sesgo_nuevos' (defecto; 'prioridad_antiguedad' = original): prioridad estricta; dentro de ella prob. 0.20 el más nuevo, si no al azar (`first_pick_recent_p`). Aplica a todas las necesidades que usan cupos de control.
Efecto 52 sem (4 semillas): ATS completados 290 → 259; atenciones 1426 → 1315; controles atendidos 1282 → 1159; seguimientos de 6 meses de endometriosis 18 → 1 (los pacientes iniciales ya no se atienden por antigüedad y sus seguimientos a 30 d + 6 meses caen fuera del año); utilización de cupos de control 66 → 64 %. 13 sem: iniciales atendidos 230 d (sin cambio: la espera de los iniciales está dominada por los pools de exámenes), lista de control final 553.

## Pruebas transversales (simulador corregido, 52 sem)
1) Conservación de pacientes (8 semillas): en todas, pacientes del circuito de primera consulta = atendidos + salidas + esperando (p.ej. 1388 = 657 + 130 + 601); post: entraron = completados + en proceso; 0 duplicados en colas; validaciones internas (balance primera consulta, balance post, sin arrastre diario) = 1/1/1 y 0 errores → 0 fallas de 8.
2) Reproducibilidad: 3 corridas con la misma semilla dan resultados idénticos (ATS compl. 262.5, ATS cens. 300.5, 1461 atenciones, 635 primeras consultas); semilla distinta da resultado distinto.
Pendientes: recalcular el índice de recursos C(x) y repetir sensibilidad: dependen del diseño final de variables de decisión (se hacen al actualizar los módulos de optimización). Validación contra septiembre 2025 hecha en las etapas de primera consulta.

## Decisión (usuario: "si"): se acepta que el seguimiento de endometriosis a 6 meses casi no ocurra en el año simulado (18 → 1 consultas/año por la nueva regla de selección de controles); consume <0.4 cupos/semana y no cambia ATS ni lista de espera. Se documenta como limitación.

## Etapa 12: variables de decisión (decisión del autor)

12 variables (antes 12, sin dias_publicacion y con laboratorio matrona):

| # | Variable | Incumbente | Rango |
|---|---|---|---|
| 1 | cupos_1ra_semana (antes horas_especialista_1ra) | Gamma, media 19,9 | 10–40 |
| 2 | cupos_control_semana (antes horas_control_post) | media 39,5 | 20–70 |
| 3 | cupos_laboratorio_ugd | 54 | 54–100 (piso = incumbente) |
| 4 | cupos_laboratorio_matrona (NUEVA) | 25 | 25–50 (piso = incumbente, ver decisión abajo) |
| 5 | cupos_ecografia_matrona | 25 | 25–50 (piso = incumbente) |
| 6 | cupos_ecografia_ugd | 25 | 25–50 (piso = incumbente) |
| 7 | contactabilidad (reemplaza pct_no_contactabilidad) | 70 % | 70–85 % |
| 8 | pct_bloqueo_1ra | 0,32 | 0,05–0,35 |
| 9 | pct_bloqueo_post_control | 0,34 | 0,05–0,35 |
| 10 | pct_consultas_vacias | 0,30 | 0,05–0,50 |
| 11 | num_matronas | 1 | 1–2 |
| 12 | num_agentes_ugd | 1 | 1–2 |

- `dias_publicacion` se elimina: publicación fija en 5 días hábiles.
- Fijos: cirugía 20/semana, espera CRS 60–90 d, control a 30 d, becado 4–6 d, llegadas, backlog 416, regla `prioridad_sesgo_nuevos`.
- Pendiente: actualizar módulos optimizadores y `SIMULADOR_CONGELADO.json` (solo con confirmación del autor).

Confirmado por el autor: laboratorio matrona 10–50 y bloqueos con tope 0,35. Los incumbentes usan distribución en cupos de primera consulta (Gamma, media 19,9) y de control (Beta, media 39,5, desv. 20,5); los algoritmos fijan un número semanal constante. Diferencia declarada en el paper.

## Etapa 12: KPI (decisión del autor)
- KPI principal: ATS con censura (`ats_cens_days_mean`), cuenta a todos los pacientes.
- Segundo objetivo del frente de Pareto: pacientes con circuito completo (`pacientes_circuito_completo`).
- Se reportan aparte: ATS de completados, salidas sin atención, pacientes atendidos.
- Etapa 12 cerrada. Pendiente: actualizar módulos optimizadores, recalcular C(x) y sensibilidad, y congelar el simulador con confirmación del autor.

## Sensibilidad (30 semillas, 52 semanas, simulador corregido, cada variable en el extremo de su rango)
Base: ATS cens 300,2 (sd 4,6); circuito completo 726 (sd 98); atendidos 578 (sd 44). Significativo si |t|>3.
- Mueven el ATS: cupos de control (20→+28 d; 70→−48 d), bloqueo post-control 0,05 (−26 d), cupos primera consulta (10→+7; 40→−6), consultas vacías (0,05→−8; 0,50→+5).
- Mueven atendidos: cupos primera consulta (10→310; 40→762) y bloqueo primera consulta 0,05 (→848).
- Sin efecto detectable: cupos laboratorio UGD, ecografía UGD, matronas 2, agentes 2 (el ATS no se mueve; matronas y agentes solo con 30 semillas; cupos 1ra/ctrl al límite).
- **Hallazgo (por explicar):** con laboratorio de matrona en 10 cupos, la espera por un cupo de laboratorio SÍ sube (de ~6 a ~102 días), pero el ATS baja 13-15 d y el circuito completo sube (695→877, 6 semillas). Efecto indirecto: los pacientes de ruta matrona quedan detenidos antes del control (menos pre-quirúrgicos 360→257 y menos alterados 188→91), los cupos de control compartidos los usan los pacientes de ruta UGD (controles 791→984) y la espera de primera consulta baja (mediana 105→82). No es por salidas (las salidas sin atención solo suben 97→107, el pool de exámenes nunca se agota). Con contactabilidad 85 % sí hay efecto de salidas: las salidas sin atención bajan 94→16 y el ATS sube 6 d (los no contactados salían rápido). Falta descomponer el ATS por ruta (matrona/UGD) y decidir si el KPI debe incluir la espera de exámenes o una restricción.

## Descomposición del ATS por grupo (8 semillas; lab matrona 10 vs base 25)
Instrumentación de diagnóstico en `simulador_corregido/` (`ats_cens_por_grupo`, sin efecto en el azar).
| Grupo | n base | ATS base | n lab10 | ATS lab10 |
|---|---|---|---|---|
| Antes de primera consulta / sin ruta aún | 926 | 261 | 923 | 247 |
| Control ruta matrona | 672 | 294 | 716 | 320 (+26) |
| Control ruta UGD | 296 | 343 | 315 | 244 (−99) |
| Pre-quirúrgico | 363 | 412 | 260 | 450 (+39) |
| Quirúrgico | 114 | 310 | 145 | 280 |
| Alta | 44 | 108 | 51 | 106 |
Conclusión: los pacientes de ruta matrona y pre-quirúrgica esperan MÁS con menos cupos (como se espera); el ATS global baja porque los pacientes de ruta UGD y los de primera consulta esperan mucho menos (los cupos de control compartidos se desplazan hacia UGD). El promedio global oculta el perjuicio a la ruta matrona. Pendiente decidir salvaguarda (restricción de espera máxima por examen o ATS por ruta).

**Decisión (autor): piso de cupos de exámenes de matrona = valor del incumbente.** Laboratorio de matrona y ecografía de matrona: rango 25–50 (no se permite bajar de 25). Razón: recortar esos cupos reduce el ATS global y el costo C(x) pero deja esperando más a los pacientes de ruta matrona (ver descomposición por grupo). Laboratorio y ecografía UGD mantienen 20–100 y 10–50 (sin efecto detectable en la sensibilidad). Se declara en el paper como restricción de gestión.

**Decisión (autor): el piso también aplica a los exámenes de UGD.** Laboratorio UGD 54–100 y ecografía UGD 25–50 (no se baja del valor del incumbente). Los cuatro exámenes quedan con piso = incumbente; los algoritmos solo pueden mantener o aumentar cupos de exámenes.

## Salidas sin atención: análisis (12 semillas, 52 semanas)
KPI de diagnóstico agregados (sin cambiar el comportamiento): `n_sin_atencion_total/primera/post`, `sin_atencion_espera_media_days`, `ats_cens_penal_days_mean` (las salidas sin atención cuentan espera hasta el cierre), `circuito_completo_estricto` (circuito completado sin haber salido sin atención).
| Caso | ATS cens (actual) | ATS penalizado | Salidas sin atención (1ra / post) | Circuito completo actual | Circuito estricto |
|---|---|---|---|---|---|
| Base | 301,0 | 309,7 | 114 (86 / 28) | 709 | 775 |
| Contactabilidad 85 % | 302,5 | 305,1 | 36 (13 / 23) | 853 | 844 |
| Bloqueo post 0,05 | 273,0 | 281,2 | 113 (92 / 20) | 1068 | 1160 |
| Control 70 cupos | 250,8 | 263,7 | 157 (84 / 73) | 1245 | 1296 |
- La definición actual `n_salidas_sin_atencion` (94 en base) solo cuenta contacto fallido; las salidas por bloqueos agotados (3 reagendamientos) y fallas de la ruta de diagnóstico especial no se contaban (total real 114).
- Con la regla penalizada la contactabilidad 85 % mejora el ATS (309,7 → 305,1); con la regla actual lo empeoraba (301,0 → 302,5). La regla corrige el signo.
- El circuito completo actual restaba las salidas de primera consulta que nunca estaban en la cuenta: el valor correcto es el estricto.

## Decisión (autor): KPI definitivos
- KPI principal: ATS penalizado (`ats_cens_penal_days_mean`): salidas sin atención cuentan espera hasta el cierre (semana 52); incluye días ya esperados en backlog.
- Segundo objetivo del Pareto: `circuito_completo_estricto`.
- Reportados aparte: ATS con censura sin penalización (`ats_cens_days_mean`), ATS de completados, salidas sin atención (número y espera media), pacientes atendidos, ATS por grupo.
- Pendiente: actualizar módulos optimizadores (12 variables y rangos con pisos, KPI definitivos), recalcular C(x) y sensibilidad, congelar el simulador con confirmación del autor.

## Verificación previa al congelamiento (16-dic-2026)
1. **Lista de comprobación automática** (`verificar_decisiones.py`): 56 comprobaciones de parámetros y comportamiento del simulador corregido contra las decisiones del registro (calendario, llegadas, listas iniciales, agenda, contacto, bloqueos, rutas, exámenes, pre-quirúrgico, cirugía, 12 variables con rangos y pisos, KPI, C(incumbente) = 1, reproducibilidad con misma semilla, conservación de pacientes). Resultado: TODO OK.
2. **Primera consulta contra datos reales, jul–sep 2025** (modelo parte con la lista real reconstruida al 30-jun: 321 pacientes; 13 semanas; 2 bloques × 60 semillas; real: 148 atendidos, espera media 88, mediana 64, p90 203). Simulador final:
| Bloque | Atendidos/corrida | Media / mediana / p90 | Mann–Whitney (todos) | MW > 30 d | MW > 60 d | KS D | Corridas individuales con p > 0,05 |
|---|---|---|---|---|---|---|---|
| A | 139 | 89 / 78 / 198 | p = 0,79 | p = 0,10 | p = 0,38 | 0,13 | 100 % |
| B | 146 | 87 / 77 / 193 | p = 0,57 | p = 0,15 | p = 0,28 | 0,14 | 100 % |
No se rechaza que las distribuciones sean iguales (PASA). Limitaciones que se declaran: la regla de selección (sesgo hacia pacientes nuevos, q = 0,20) se calibró con estos mismos datos (validación dentro de muestra); el modelo reproduce el régimen jul–sep y no el arranque ene–jun (Mann–Whitney rechaza); los controles y la ruta posterior no están validados estadísticamente.

## Simulador congelado (autor, 16-dic-2026)
`simulador_corregido/simulador_clinica_baseline.py`, sha256 c2d3df6c737c…, commit 825f95b, registrado en `SIMULADOR_CONGELADO.json` (la versión anterior a la auditoría queda como `version_anterior_a_auditoria`). `verificar_simulador.py` y los runners comprueban este hash; cualquier cambio posterior al simulador exige re-congelar con confirmación.

## Politicas manuales: publicacion 7 dias = contactabilidad 85 % (validado 2026-12-16)
Decision del autor: en las politicas manuales el paso de 5 a 7 dias de publicacion se representa con contactabilidad 85 % (no contactable 0,15) y la publicacion queda fija en 5 dias, para no contar el efecto dos veces. Prueba (20 semillas comunes 900000+, `analisis_lambda/06_manual_publicacion.py`): Current 308,0; Management 5 d/70 % 273,5; 7 d/70 % 271,6 (el lead de 7 d solo mueve ~2 d); 5 d/85 % 273,2 (salidas sin atencion 43 -> 5, ATS casi igual porque las salidas ya cuentan como espera); 7 d/85 % 272,6 (doble conteo). Aplicado en `comparar_manual_vs_optimo.py` (Management, Mgmt+Cap, Mgmt+Cap v2: lead 5, no contactable 0,15; Current: 0,30). Pendiente: el autor menciona 75 % como contactabilidad original; el simulador y la auditoria usan 70 % (decision etapa 5).
