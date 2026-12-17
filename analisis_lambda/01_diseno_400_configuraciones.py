import sys, copy, json, numpy as np
sys.path.insert(0,'../simulador_corregido')
import simulador_clinica_baseline as s
from multiprocessing import Pool
from scipy.stats import qmc
R={"cupos_1ra_semana":(10,40),"cupos_control_semana":(20,70),"cupos_laboratorio_ugd":(54,100),"cupos_laboratorio_matrona":(25,50),
 "cupos_ecografia_matrona":(25,50),"cupos_ecografia_ugd":(25,50),"pct_no_contactabilidad":(0.15,0.30),"pct_bloqueo_1ra":(0.05,0.35),
 "pct_bloqueo_post_control":(0.05,0.35),"pct_consultas_vacias":(0.05,0.50),"num_matronas":(1,2),"num_agentes_ugd":(1,2)}
N=list(R); INT={"cupos_1ra_semana","cupos_control_semana","cupos_laboratorio_ugd","cupos_laboratorio_matrona","cupos_ecografia_matrona","cupos_ecografia_ugd","num_matronas","num_agentes_ugd"}
def vals(u):
    d={}
    for i,k in enumerate(N):
        lo,hi=R[k]; v=lo+float(u[i])*(hi-lo); d[k]=int(round(v)) if k in INT else v
    return d
def cfg_of(d):
    c=copy.deepcopy(s.SimConfig()); c.benchmark_mode=True
    c.use_fixed_weekly_capacity=True; c.fixed_weekly_capacity=int(d["cupos_1ra_semana"])
    c.use_fixed_post_control_hours=True; c.fixed_post_control_capacity=int(d["cupos_control_semana"])
    c.ugd_lab_per_week=int(d["cupos_laboratorio_ugd"]); c.mat_lab_per_week=int(d["cupos_laboratorio_matrona"])
    c.mat_us_per_week=int(d["cupos_ecografia_matrona"]); c.ugd_us_per_week=int(d["cupos_ecografia_ugd"])
    c.not_contactable_p=float(d["pct_no_contactabilidad"]); c.blocked_pct=float(d["pct_bloqueo_1ra"])
    c.blocked_pct_post_control=float(d["pct_bloqueo_post_control"]); c.empty_control_p_ugd=float(d["pct_consultas_vacias"])
    c.matrona_capacity=int(d["num_matronas"]); c.agent_capacity=int(d["num_agentes_ugd"])
    return c
def f(a):
    idx,d,r=a
    res=s.run_once(5000+r,cfg_of(d))
    return idx,r,res['ats_cens_penal_days_mean'],res['C_recursos'],res['circuito_completo_estricto']
if __name__=='__main__':
    U=qmc.Sobol(d=12,scramble=True,seed=11).random(512)[:400]
    D=[vals(u) for u in U]
    jobs=[(i,D[i],r) for i in range(400) for r in range(3)]
    out={}
    with Pool(4) as p:
        for idx,r,a,c,ci in p.imap_unordered(f,jobs,chunksize=4):
            out.setdefault(idx,[]).append((a,c,ci))
    rows=[]
    for i in range(400):
        a=np.mean([x[0] for x in out[i]]); c=out[i][0][1]; ci=np.mean([x[2] for x in out[i]])
        rows.append({'u':list(map(float,U[i])),'d':D[i],'ats':float(a),'C':float(c),'circ':float(ci)})
    json.dump(rows,open('./frontera_design.json','w'))
    print('done')
