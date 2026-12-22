import json
v=json.load(open('frontera_valid.json'))
inc={'cupos_1ra_semana':19.9,'cupos_control_semana':39.5,'cupos_laboratorio_ugd':54,'cupos_laboratorio_matrona':25,'cupos_ecografia_matrona':25,'cupos_ecografia_ugd':25,'num_matronas':1,'num_agentes_ugd':1}
free=['pct_no_contactabilidad','pct_bloqueo_1ra','pct_bloqueo_post_control','pct_consultas_vacias']
seen=set();rows=[]
for r in v:
    k=round(r['C'],3)
    if k in seen: continue
    seen.add(k);rows.append(r)
rows.sort(key=lambda r:r['C'])
print('Aporte a C de cada recurso = (x/x_inc)/8 ; en paréntesis el valor')
hdr=['C','ATS','mu']+list(inc)+free
print(' | '.join(hdr))
for r in rows:
    c=r['cfg']; mus=[x['mu'] for x in v if round(x['C'],3)==round(r['C'],3)]
    print(f"{r['C']:.2f} | {r['ats']:.0f} | {min(mus):g}-{max(mus):g} | "+' | '.join(f"{c[k]:.4g}({c[k]/inc[k]:.2f}x)" for k in inc)+' | '+' | '.join(f"{c[k]:.2f}" for k in free))
