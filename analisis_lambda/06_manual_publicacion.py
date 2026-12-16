import sys, numpy as np
sys.path.insert(0,'../simulador_corregido')
import simulador_clinica_baseline as s
from multiprocessing import Pool
MAN=dict(use_fixed_weekly_capacity=True,fixed_weekly_capacity=16,use_fixed_post_control_hours=True,fixed_post_control_capacity=40,
         blocked_pct=0.10,agent_capacity=1,blocked_pct_post_control=0.10,empty_control_p_ugd=0.10)
CASOS={'Current (5d, 70%)':dict(),
 'Management lead5, contact 70%':dict(MAN),
 'Management lead7, contact 70% (codigo actual)':dict(MAN,publish_lead_workdays=7),
 'Management lead5, contact 85% (propuesto)':dict(MAN,not_contactable_p=0.15),
 'Management lead7, contact 85% (doble conteo)':dict(MAN,publish_lead_workdays=7,not_contactable_p=0.15)}
def f(a):
    k,r=a; c=s.SimConfig()
    for kk,v in CASOS[k].items(): setattr(c,kk,v)
    x=s.run_once(900000+r,c); return k,x['ats_cens_penal_days_mean'],x['circuito_completo_estricto'],x['n_sin_atencion_total']
if __name__=='__main__':
    N=20; out={}
    with Pool(4) as p:
        for k,a,c,e in p.imap_unordered(f,[(k,r) for k in CASOS for r in range(N)]): out.setdefault(k,[]).append((a,c,e))
    for k in CASOS:
        v=np.array(out[k]); print(f"{k:48s} ATS pen {v[:,0].mean():6.1f} (sd {v[:,0].std(ddof=1):.1f})  circuito {v[:,1].mean():6.0f}  sin atencion {v[:,2].mean():5.0f}")
