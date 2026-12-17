import sys, json, numpy as np
sys.path.insert(0,'.'); sys.path.insert(0,'../simulador_corregido')
import importlib; F=importlib.import_module('01_diseno_400_configuraciones'); s=F.s
from multiprocessing import Pool
v=json.load(open('frontera_valid.json'))
pick={}
for r in v:
    for m in (0.25,0.75,0.0):
        if r['mu']==m: pick[m]=r['cfg']
def run(a):
    name,seed=a
    cfg=s.SimConfig() if name=='inc' else F.cfg_of(pick[name])
    return name,seed,s.run_once(seed,cfg)['ats_cens_penal_days_mean']
if __name__=='__main__':
    N=30; names=['inc',0.25,0.75,0.0]
    jobs=[(n,900000+r) for n in names for r in range(N)]
    res={}
    with Pool(4) as p:
        for n,sd,x in p.imap_unordered(run,jobs): res.setdefault(n,{})[sd]=x
    A={n:np.array([res[n][900000+r] for r in range(N)]) for n in names}
    # sin CRN: mezclar semillas (desplazar 1 el vector del incumbente)
    for n in names[1:]:
        d=A['inc']-A[n]; dind=np.var(A['inc'],ddof=1)+np.var(A[n],ddof=1)
        rho=np.corrcoef(A['inc'],A[n])[0,1]
        print(f"inc vs mu/cfg {n}: media dif {d.mean():.1f}  sd dif (CRN) {d.std(ddof=1):.2f}  sd dif (indep) {dind**.5:.2f}  rho {rho:.2f}  reduccion de var {1-d.var(ddof=1)/dind:.0%}  sd inc {A['inc'].std(ddof=1):.1f} sd cfg {A[n].std(ddof=1):.1f}")
