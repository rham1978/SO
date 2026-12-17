#!/usr/bin/env python3
"""Aplica el diseno HCMS de variables y objetivo a los modulos optimizadores (idempotente).
- Renombra variables: horas_especialista_1ra->cupos_1ra_semana, horas_control_post->cupos_control_semana,
  dias_publicacion->cupos_laboratorio_matrona (la publicacion queda fija en 5 dias habiles).
- Rangos con piso = incumbente en los cuatro examenes; bloqueos hasta 0,35; matronas y agentes 1-2;
  no contactabilidad 0,15-0,30 (contactabilidad 70-85 %).
- Objetivo: J_hcms = ATS penalizado + lambda (C-1) en lugar de tts_full_days_mean.
- Importa el simulador corregido (simulador_corregido/) antes que el de la raiz.
"""
import re, sys, os
ARCH = sys.argv[1:]
REN = [("horas_especialista_1ra","cupos_1ra_semana"),("horas_control_post","cupos_control_semana"),
       ("dias_publicacion","cupos_laboratorio_matrona")]
SNIP = ("# HCMS: usar el simulador corregido (simulador_corregido/) antes que el de la raiz\n"
        "import sys as _s, os as _o\n"
        "_D = _o.path.dirname(_o.path.abspath(__file__)); _SC = _o.path.join(_D, 'simulador_corregido')\n"
        "for _p in (_D, _SC):\n"
        "    while _p in _s.path: _s.path.remove(_p)\n"
        "    _s.path.insert(0, _p)\n"
        "_s.path.remove(_SC); _s.path.insert(0, _SC)\n")
def sub(t, pat, rep, cnt=None, flags=0):
    t2, n = re.subn(pat, rep, t, flags=flags)
    return t2, n
for f in ARCH:
    t = open(f).read(); o = t
    for a, b in REN: t = t.replace(a, b)
    # --- rangos (tuplas) en dicts
    R = {
     r'"cupos_1ra_semana":(\s*)\(8,\s*30\)': r'"cupos_1ra_semana":\1(10,   40)',
     r'"cupos_laboratorio_ugd":(\s*)\(20,\s*100\)': r'"cupos_laboratorio_ugd":\1(54,  100)',
     r'"cupos_ecografia_matrona":(\s*)\(10,\s*50\)': r'"cupos_ecografia_matrona":\1(25,   50)',
     r'"cupos_ecografia_ugd":(\s*)\(10,\s*50\)': r'"cupos_ecografia_ugd":\1(25,   50)',
     r'"cupos_laboratorio_matrona":(\s*)\(1,\s*10\)': r'"cupos_laboratorio_matrona":\1(25,   50)',
     r'"pct_bloqueo_1ra":(\s*)\(0\.05,\s*0\.50\)': r'"pct_bloqueo_1ra":\1(0.05, 0.35)',
     r'"pct_bloqueo_post_control":(\s*)\(0\.05,\s*0\.50\)': r'"pct_bloqueo_post_control":\1(0.05, 0.35)',
     r'"num_matronas":(\s*)\(1,\s*4\)': r'"num_matronas":\1(1,     2)',
     r'"num_agentes_ugd":(\s*)\(1,\s*4\)': r'"num_agentes_ugd":\1(1,     2)',
     r'"pct_no_contactabilidad":(\s*)\(0\.05,\s*0\.50\)': r'"pct_no_contactabilidad":\1(0.15, 0.30)',
    }
    for p, r in R.items(): t, _ = sub(t, p, r)
    # --- ConfigSpace
    H = {
     r'IntHP\("cupos_1ra_semana",(\s*)lower=8,\s*upper=30,\s*default_value=16\)': r'IntHP("cupos_1ra_semana",\1lower=10,   upper=40,  default_value=20)',
     r'IntHP\("cupos_laboratorio_ugd",(\s*)lower=20,\s*upper=100,\s*default_value=54\)': r'IntHP("cupos_laboratorio_ugd",\1lower=54,   upper=100, default_value=54)',
     r'IntHP\("cupos_ecografia_matrona",(\s*)lower=10,\s*upper=50,\s*default_value=25\)': r'IntHP("cupos_ecografia_matrona",\1lower=25,   upper=50,  default_value=25)',
     r'IntHP\("cupos_ecografia_ugd",(\s*)lower=10,\s*upper=50,\s*default_value=25\)': r'IntHP("cupos_ecografia_ugd",\1lower=25,   upper=50,  default_value=25)',
     r'IntHP\("cupos_laboratorio_matrona",(\s*)lower=1,\s*upper=10,\s*default_value=5\)': r'IntHP("cupos_laboratorio_matrona",\1lower=25,   upper=50,  default_value=25)',
     r'FloatHP\("pct_bloqueo_1ra",(\s*)lower=0\.05,\s*upper=0\.50,': r'FloatHP("pct_bloqueo_1ra",\1lower=0.05, upper=0.35,',
     r'FloatHP\("pct_bloqueo_post_control",(\s*)lower=0\.05,\s*upper=0\.50,': r'FloatHP("pct_bloqueo_post_control",\1lower=0.05, upper=0.35,',
     r'IntHP\("num_matronas",(\s*)lower=1,\s*upper=4,': r'IntHP("num_matronas",\1lower=1,    upper=2,',
     r'IntHP\("num_agentes_ugd",(\s*)lower=1,\s*upper=4,': r'IntHP("num_agentes_ugd",\1lower=1,    upper=2,',
     r'FloatHP\("pct_no_contactabilidad",(\s*)lower=0\.05,\s*upper=0\.50,\s*default_value=0\.15\)': r'FloatHP("pct_no_contactabilidad",\1lower=0.15, upper=0.30, default_value=0.30)',
    }
    for p, r in H.items(): t, _ = sub(t, p, r)
    # --- baselines
    B = {r'"cupos_1ra_semana":(\s*)16,': r'"cupos_1ra_semana":\g<1>20,',
         r'"cupos_laboratorio_matrona":(\s*)5,': r'"cupos_laboratorio_matrona":\g<1>25,',
         r'"pct_no_contactabilidad":(\s*)0\.15,': r'"pct_no_contactabilidad":\g<1>0.30,'}
    for p, r in B.items(): t, _ = sub(t, p, r)
    # --- aplicar config
    t = t.replace('''    if "cupos_laboratorio_matrona" in config:
        cfg.publish_lead_workdays = int(config["cupos_laboratorio_matrona"])''',
                  '''    if "cupos_laboratorio_matrona" in config:
        cfg.mat_lab_per_week = int(config["cupos_laboratorio_matrona"])''')
    t = t.replace('"cupos_laboratorio_matrona":         [("publish_lead_workdays", int)]','"cupos_laboratorio_matrona":         [("mat_lab_per_week", int)]')
    t = t.replace('"cupos_laboratorio_matrona":         (None, "publish_lead_workdays")','"cupos_laboratorio_matrona":         (None, "mat_lab_per_week")')
    t = re.sub(r'("cupos_laboratorio_matrona":\s*\[\()"publish_lead_workdays"', r'\1"mat_lab_per_week"', t)
    t = re.sub(r'("cupos_laboratorio_matrona":\s*\(None,\s*)"publish_lead_workdays"', r'\1"mat_lab_per_week"', t)
    # --- objetivo
    t = t.replace("tts_full_days_mean", "J_hcms")
    # --- simulador corregido primero
    if "HCMS: usar el simulador corregido" not in t and os.path.basename(f).startswith(("modulo","harness","correr","run_")):
        m = re.search(r'^(import |from )(?!__future__)', t, flags=re.M)
        t = t[:m.start()] + SNIP + t[m.start():]
    if t != o: open(f, "w").write(t); print("parchado", f)
    else: print("sin cambios", f)
