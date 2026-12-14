# Auditoría del modelo de simulación (paso a paso)

Objetivo: que la lógica del simulador refleje el servicio real antes de aplicar los algoritmos de optimización.
Método por etapa: (1) qué hace el código, en lenguaje llano; (2) parámetros y de dónde salen; (3) pruebas objetivas (invariantes, sensibilidad); (4) preguntas al conocedor del servicio; (5) decisión: correcto / corregir / supuesto declarado.
El archivo `simulador_clinica_baseline.py` no se modifica; las correcciones van en `simulador_corregido/`.

Estados: ☐ pendiente · ◐ revisada, con hallazgos abiertos · ✔ cerrada con el autor.

## Etapas (en el orden del paciente)

| # | Etapa | Código principal | Estado |
|---|---|---|---|
| 0 | Reloj, calendario, semillas, modo benchmark | `SimConfig`, `CAL_UGD`, `run_once` | ☐ |
| 1 | Llegadas, rechazo APS, prioridad, endometriosis | `daily_arrivals`, `arrival_at` | ☐ |
| 2 | Lista inicial sembrada (primera consulta y post-consulta) | `_seed_backlog`, `_seed_post_backlog` | ◐ |
| 3 | Reconversión, revisión de matrona, ajuste local, ruta de exámenes previos (20 %) | `reconversion_pipeline`, `special_prefirst_route` | ◐ |
| 4 | Publicación de agenda y cupos de primera consulta | `weekly_pre_publish_loop`, `_book_first_consult_slot` | ☐ |
| 5 | Contacto y agendamiento por el agente UGD | `agent_dispatcher_first` | ☐ |
| 6 | Día de la cita: cupo sin usar, CNU, bloqueo, consulta | `appointment_event_first` | ☐ |
| 7 | Asignación de ruta tras la primera consulta | `start_post_consulta` | ☐ |
| 8 | Exámenes (ecografía y laboratorio): publicación y reserva | `weekly_*_slots_loop`, `_book_from_pool` | ◐ |
| 9 | Ruta de control | `route_control`, `agent_dispatcher_post_ugd`, `dispatcher_post_matrona`, `post_control_appointment_event` | ◐ |
| 10 | Ruta pre-quirúrgica | `route_preq`, `preq_weekly_selector_loop` | ☐ |
| 11 | Ruta quirúrgica, becado, control post-operatorio | `route_quir`, `_after_surgery`, `weekly_surgery_tokens_loop` | ◐ |
| 12 | Cierre, alta y definición de KPI | `_complete_post`, `run_once` | ◐ |
| T | Pruebas transversales: conservación de pacientes, CRN, validación contra datos | | ☐ |

## Hallazgos abiertos hasta ahora

| Etapa | Hallazgo | Tipo | Acción |
|---|---|---|---|
| 2 | La lista inicial suma 388 pacientes (2+138+248); el texto del caso dice 318. | Dato | Confirmar fuente |
| 3 | Exámenes previos a la primera consulta: 20 % en el código (`special_dx_share`); el autor indicó 30 %. | Parámetro | Confirmar valor real |
| 8 | `ugd_lab_slots` se genera cada semana pero ningún proceso lo consume; `cupos_laboratorio_ugd` no tiene efecto. | Error | Corregido en `simulador_corregido/` (por validar) |
| 8 | Cada tipo de examen dura 60 min y la jornada es de 8 h: el máximo es 40 cupos por semana. Los rangos de 20–100 (laboratorio) y 10–50 (ecografía) superan ese tope. | Diseño | Definir rango efectivo |
| 8 | Los cupos de examen existen solo para la semana en curso; si no hay, el paciente espera hasta el lunes y reintenta cada 10 min (cola por lotes, sin prioridad). Esto además hace lento el simulador. | Diseño | Confirmar con el servicio |
| 9 | En la ruta de control con UGD, los controles vacíos se repiten solo reservando ecografía, no laboratorio. | Posible omisión | Revisar |
| 11 | Cirugía: 20 por semana, espera CRS de 60–90 días y control a 30 días son parámetros fijos, fuera de las variables de decisión. | Alcance | Declarar |
| 12 | `_complete_post` se invoca también cuando el paciente abandona (sin cupo de examen o resultado distinto de "attended"); esos casos entran al ATS. | Definición | Decidir criterio |
| 12 | El ATS es el promedio de quienes terminan antes del día 364 (censura a la derecha). | Definición | Declarar o complementar |
| 12 | `total_atenciones` suma primeras consultas y circuitos completados; no es el número de pacientes distintos. | Definición | Renombrar |
| 6 | Los bloqueos y las citas sin uso devuelven al paciente a la cola; el texto del caso habla de pérdidas. | Texto del paper | Corregir el texto |

## Pruebas transversales planeadas

- Conservación: llegadas + lista inicial = atendidos + abandonados + aún en el sistema, en cada corte.
- Cada variable de decisión debe mover al menos un KPI en la dirección esperada (prueba de sensibilidad, ya en curso).
- Validación contra datos de septiembre de 2025 con la versión que se adopte.
- Igualdad de resultados con la misma semilla en dos ejecuciones (reproducibilidad).

## Registro de decisiones

(se completa etapa a etapa con el autor)
