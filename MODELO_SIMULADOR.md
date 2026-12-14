# Modelo de simulación CMI (CRS Cordillera): guía de lectura

Fuente: `simulador_clinica_baseline.py` (lectura del código; ninguna línea modificada).

## Flujo del paciente

```
Llegada (NegBin ~3,57/día; rechazo APS)  ─┐
Lista inicial sembrada (388 pacientes)   ─┤
                                          ▼
 Reconversión (revisión, prioridad) → Revisión matrona → ajuste local
                                          │
                 ┌── 20 % (special_dx_share): exámenes (eco+lab) ANTES de la 1ª consulta,
                 │      luego agenda 1ª consulta; tras ella va a cirugía
                 ▼
 Cola de primera consulta (alta/media/baja)
                 │  agente UGD llama: no contactable (p) → reintentos → sale del sistema
                 ▼
 Agendamiento en cupo publicado (lead corto/largo, tope semanal)
                 ▼
 Día de la cita: cupo sin usar | CNU | bloqueo administrativo → vuelve a la cola
                 │ (reagenda solo tras la próxima publicación)
                 ▼
 Primera consulta atendida  ── cuenta en `attended`
                 ▼
   ┌─ control (67 %) ─► ecografía/laboratorio (matrona o UGD) ─► consulta de control
   │        └─► alta, o seguimiento mensual si endometriosis (10 % se da de alta)
   ├─ pre-quirúrgico (5 %) ─► selección semanal ─► revisión matrona ─► cirugía
   └─ cirugía (resto) ─► revisión + eco + lab ─► (alterado: tratamiento o anestesista)
                    ─► espera CRS 60-90 días ─► ficha de cirugía (cupo semanal fijo)
                    ─► becado post-op ─► control post-op ─► alta
                 ▼
 `_complete_post` → se registra tiempo total (enqueued_at → fin)
```

## Qué mide el ATS (`tts_full_days_mean`)

Promedio de (fin del circuito − `enqueued_at`) sobre los pacientes para los que se llamó `_complete_post` dentro de las 52 semanas. Los sembrados traen espera previa (`enqueued_at` negativo).

Observaciones de la lectura:
1. `_complete_post` también se llama cuando el paciente abandona (sin cupo de ecografía, resultado distinto de "attended"). Esos casos entran al promedio.
2. Los pacientes que siguen esperando al día 364 no entran (censura a la derecha).
3. La ruta quirúrgica tiene tiempos que ninguna variable de decisión modifica: espera CRS de 60 a 90 días, anestesista de 21 a 30 días, cirugía con cupos semanales fijos (`surg_throughput_per_week`) y control post-op a los 30 días. Esto impone un piso al ATS y explica por qué el ATS no baja de ~170 días aunque se agreguen recursos.
4. Los bloqueos y las citas sin uso devuelven al paciente a la cola; no lo pierden. Solo la no contactabilidad repetida lo saca.
5. Las atenciones (`total_atenciones`) suman primeras consultas atendidas y circuitos completados.

## Dónde actúa cada variable de decisión

| Variable | Dónde entra |
|---|---|
| Horas de especialista (1ª consulta) | Cupos de primera consulta publicados cada semana |
| Horas de control post | Cupos de consultas de control |
| Cupos de laboratorio UGD | Examen de laboratorio en la ruta de control con UGD |
| Cupos de ecografía (matrona y UGD) | Exámenes previos al control o a la cirugía |
| Número de matronas / agentes | Capacidad de revisión y de contacto/agendamiento |
| Días de publicación | Cuándo se publica la agenda; fija la próxima fecha en que un paciente devuelto a la cola puede reagendarse |
| Tasas administrativas | Probabilidad de bloqueo, consulta vacía, no contactabilidad y bloqueo post-control |
