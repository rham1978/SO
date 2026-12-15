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
| 9 | Ruta de control | `route_control`, `agent_dispatcher_post_ugd`, `dispatcher_post_matrona`, `post_control_appointment_event` | ◐ |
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
| 7 | Alta directa tras la primera consulta: el modelo mandaba a todos a post primera consulta. | Omisión | Corregido (autor): 10 % recibe el alta y 90 % pasa a post primera consulta (`first_consult_discharge_p=0.10`; se aplica a todos los pacientes, incluidos los de diagnóstico especial). Medido: 8,7 % en 6 semillas. |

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
(las decisiones se registran etapa a etapa con el autor)
