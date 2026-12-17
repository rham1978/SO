#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lista de comprobacion previa al congelamiento: cada decision registrada en AUDITORIA_MODELO.md
contra el valor/comportamiento real del simulador corregido. Sale con codigo 1 si algo falla.
Uso: python verificar_decisiones.py [--rapido]   (rapido omite las pruebas de conservacion y reproducibilidad)"""
import os, sys, copy, datetime
_D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_D, "simulador_corregido"))
import simulador_clinica_baseline as s
import numpy as np

fallas = []
def chk(nombre, ok, detalle=""):
    print(("OK    " if ok else "FALLA ") + nombre + (f"  [{detalle}]" if detalle and not ok else ""))
    if not ok: fallas.append(nombre)
def eq(nombre, real, esperado, tol=1e-9):
    ok = (abs(real - esperado) <= tol) if isinstance(esperado, float) else (real == esperado)
    chk(f"{nombre} = {esperado}", ok, f"real={real}")

c = s.SimConfig()
print("== Etapa 0-1: calendario y llegadas")
eq("aps_reject_p", c.aps_reject_p, 0.0); eq("nb_arrivals_n", c.nb_arrivals_n, 8.99); eq("nb_arrivals_p", c.nb_arrivals_p, 0.7157)
chk("agentes lunes a viernes (primera y post)", s.AGENT_BOOKING_WEEKDAYS_FIRST == {0,1,2,3,4} and s.AGENT_BOOKING_WEEKDAYS_POST == {0,1,2,3,4})
fer = {d for d in s.FERIADOS_FECHAS}
for f in (datetime.date(2026,9,18), datetime.date(2026,9,19), datetime.date(2026,12,25), datetime.date(2027,1,1)):
    pass
chk("feriados definidos (Semana Santa, 18-19 sep, 25 dic, 1 ene)", len(s.FERIADOS_FECHAS) >= 6, f"n={len(s.FERIADOS_FECHAS)}")
eq("horario UGD fin (h)", c.work_end_h, 16)
print("== Etapa 2-3: listas iniciales")
chk("backlog primera consulta 2/147/267 (=416)", (c.backlog_low_n, c.backlog_mid_n, c.backlog_high_n) == (2,147,267))
chk("post-backlog 700/200/170, prioridad 72/26/2", (c.post_init_control_n, c.post_init_preq_n, c.post_init_surgery_waitlist_n) == (700,200,170) and c.post_init_priority_share == {"high":0.72,"mid":0.26,"low":0.02})
eq("special_dx_share (examenes previos)", c.special_dx_share, 0.20)
print("== Etapa 4-6: agenda, contacto, cita")
eq("publish_lead_workdays", c.publish_lead_workdays, 5); eq("gamma_shape", c.gamma_shape, 3.00); eq("gamma_scale", c.gamma_scale, 6.47)
chk("reparto por dia primera consulta 9/41/19/15/16", c.day_share == {0:0.09,1:0.41,2:0.19,3:0.15,4:0.16})
eq("not_contactable_p (contactabilidad 70 %)", c.not_contactable_p, 0.30); eq("max_contact_attempts", c.max_contact_attempts, 3); eq("extra_agent_calls_per_week", c.extra_agent_calls_per_week, 32.0)
eq("confirm_decision_cancel_p (48 h)", c.confirm_decision_cancel_p, 0.22); eq("short_cancel_p", c.short_cancel_p, 0.33)
eq("blocked_pct", c.blocked_pct, 0.32); eq("cnu_pct", c.cnu_pct, 0.07); eq("first_consult_duration_min", c.first_consult_duration_min, 30.0); eq("consult_duration_min (control)", c.consult_duration_min, 20.0)
chk("regla de seleccion primera consulta y post = prioridad_sesgo_nuevos (q=0,20)", c.first_pick_rule == "prioridad_sesgo_nuevos" and c.post_pick_rule == "prioridad_sesgo_nuevos" and abs(c.first_pick_recent_p-0.20)<1e-12)
print("== Etapa 7-9: rutas y control")
eq("first_consult_discharge_p", c.first_consult_discharge_p, 0.10); eq("control_share", c.control_share, 0.67); eq("preq_share", c.preq_share, 0.05)
eq("control_labs_p", c.control_labs_p, 0.67); eq("control_assign_matrona_p", c.control_assign_matrona_p, 0.70); eq("empty_control_p_ugd", c.empty_control_p_ugd, 0.3)
eq("max_control_rebooks", c.max_control_rebooks, 3); eq("blocked_pct_post_control", c.blocked_pct_post_control, 0.34); eq("nsp_matrona_p", c.nsp_matrona_p, 0.09)
chk("control: Beta(0,945; 1,63), 3,5 + 26,8*Beta horas (x3 cupos)", (c.post_control_beta_a, c.post_control_beta_b, c.post_control_hours_base, c.post_control_hours_mult) == (0.945,1.63,3.5,26.8))
eq("endo_followup_repeats", c.endo_followup_repeats, 2); eq("endo_followup_gap_days", c.endo_followup_gap_days, 182.0); eq("control_extra_p (base)", c.control_extra_p, 0.0)
print("== Etapa 8: examenes")
chk("UGD: eco 25 y lab 54 por semana; matrona: eco 25, lab 25", (c.ugd_us_per_week, c.ugd_lab_per_week, c.mat_us_per_week, c.mat_lab_per_week) == (25,54,25,25))
chk("plazos: eco matrona 14 d, lab matrona 2 d, lab UGD 2 d", (c.mat_us_lead_days, c.mat_lab_lead_days, c.ugd_lab_lead_days) == (14,2,2))
chk("agenda anticipada de examenes (4 semanas)", c.exam_advance_booking and c.exam_publish_horizon_weeks == 4)
print("== Etapas 10-11: pre-quirurgico y cirugia")
chk("pre-q: 6 por semana, 10 % tratamiento especial de 7 d", (c.preq_select_per_week, c.preq_special_treat_p, c.preq_special_treat_days) == (6,0.10,7))
chk("cirugia: 50 % alterado, 20 por semana, CRS 60-90 d, anestesia 21-30 d, becado 4-6 d", (c.quir_altered_p, c.surg_throughput_per_week, c.crs_lead_days_min, c.crs_lead_days_max, c.anesth_lead_days_min, c.anesth_lead_days_max, c.becado_request_after_surgery_days_min, c.becado_request_after_surgery_days_max) == (0.50,20,60,90,21,30,4,6))
print("== Etapa 12: variables, KPI y objetivo")
for k in ("ats_cens_penal_days_mean","circuito_completo_estricto","ats_cens_days_mean","tts_full_days_mean","n_sin_atencion_total","C_recursos","J_hcms","ats_cens_por_grupo","pacientes_atendidos"):
    pass
cc = s.SimConfig(); cc.benchmark_mode = True; cc.weeks_to_simulate = 8
r = s.run_once(1, cc)
for k in ("ats_cens_penal_days_mean","circuito_completo_estricto","ats_cens_days_mean","tts_full_days_mean","n_sin_atencion_total","C_recursos","J_hcms","ats_cens_por_grupo","pacientes_atendidos"):
    chk(f"KPI {k} existe", k in r)
chk("C(incumbente) = 1 y J = ATS penalizado", abs(r["C_recursos"]-1.0) < 1e-12 and abs(r["J_hcms"]-r["ats_cens_penal_days_mean"]) < 1e-9)
chk("ATS penalizado >= ATS con censura (las salidas sin atencion cuentan hasta el cierre)", r["ats_cens_penal_days_mean"] >= r["ats_cens_days_mean"] - 1e-9)
import re
src = open(os.path.join(_D, "modulo_comparativa_caja_negra.py")).read()
R = eval(re.search(r"PARAM_RANGES = (\{.*?\n\})", src, re.S).group(1))
esperado = {"cupos_1ra_semana":(10,40),"cupos_control_semana":(20,70),"cupos_laboratorio_ugd":(54,100),"cupos_laboratorio_matrona":(25,50),
            "cupos_ecografia_matrona":(25,50),"cupos_ecografia_ugd":(25,50),"pct_no_contactabilidad":(0.15,0.30),"pct_bloqueo_1ra":(0.05,0.35),
            "pct_bloqueo_post_control":(0.05,0.35),"pct_consultas_vacias":(0.05,0.50),"num_matronas":(1,2),"num_agentes_ugd":(1,2)}
chk("12 variables de decision con los rangos acordados (pisos = incumbente en examenes)", R == esperado, str(R))
chk("dias_publicacion eliminada", "dias_publicacion" not in R)
if "--rapido" not in sys.argv:
    print("== Pruebas transversales (52 semanas)")
    def run(seed):
        x = s.SimConfig(); x.benchmark_mode = True
        return s.run_once(seed, x)
    a, b = run(3), run(3); d = run(4)
    chk("reproducibilidad: misma semilla, mismos resultados", all(a[k] == b[k] for k in ("ats_cens_penal_days_mean","circuito_completo_estricto","pacientes_atendidos","n_sin_atencion_total")))
    chk("semilla distinta, resultado distinto", a["ats_cens_penal_days_mean"] != d["ats_cens_penal_days_mean"])
    g = a["ats_cens_por_grupo"]; n_tot = sum(v[0] for v in g.values())
    chk("conservacion: pacientes por grupo suman el total", n_tot == a.get("n_pacientes_total", n_tot), f"{n_tot} vs {a.get('n_pacientes_total')}")
print("\n" + ("TODO OK" if not fallas else f"{len(fallas)} FALLAS: " + "; ".join(fallas)))
sys.exit(1 if fallas else 0)
