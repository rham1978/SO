import sys, json, numpy as np
sys.path.insert(0,'.'); sys.path.insert(0,'../simulador_corregido')
import importlib; F = importlib.import_module('01_diseno_400_configuraciones')
from scipy.stats import qmc
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import Matern, WhiteKernel, ConstantKernel
from multiprocessing import Pool
REF=308.0
rows=json.load(open('./frontera_design.json'))
X=np.array([r['u'] for r in rows]); y=np.array([r['ats'] for r in rows])
# GP con ARD
k=ConstantKernel(1.0)*Matern(length_scale=np.ones(12),nu=2.5)+WhiteKernel(1.0)
gp=GaussianProcessRegressor(k,normalize_y=True,n_restarts_optimizer=2,random_state=0).fit(X,y)
# validacion cruzada simple
from sklearn.model_selection import cross_val_predict, KFold
pred=np.zeros(len(y))
for tr,te in KFold(5,shuffle=True,random_state=0).split(X):
    g=GaussianProcessRegressor(k,normalize_y=True,random_state=0).fit(X[tr],y[tr]); pred[te]=g.predict(X[te])
print('GP CV: R2=%.3f  RMSE=%.1f d (sd ATS=%.1f)'%(1-((y-pred)**2).sum()/((y-y.mean())**2).sum(), np.sqrt(((y-pred)**2).mean()), y.std()))
def C_of(u):
    d=F.vals(u); c=F.cfg_of(d); return s_idx(c)
import simulador_clinica_baseline as s
def s_idx(c): return s.indice_recursos(c)
Uc=qmc.Sobol(d=12,scramble=True,seed=5).random(2**15)
Cc=np.array([C_of(u) for u in Uc]); ats_hat=gp.predict(Uc)
print('C en [%.2f, %.2f]'%(Cc.min(),Cc.max()))
mus=[0,0.02,0.05,0.1,0.15,0.25,0.35,0.5,0.75,1,1.5,2,4]
sel={}
for mu in mus:
    J=ats_hat+mu*REF*(Cc-1); i=int(np.argmin(J)); sel[mu]=i
    print('mu=%.2f  C*=%.2f  ATS_hat=%.1f  (%.1f%% vs 308)'%(mu,Cc[i],ats_hat[i],100*(ats_hat[i]/REF-1)))
def ev(a):
    mu,i,r=a; res=s.run_once(7000+r,F.cfg_of(F.vals(Uc[i]))); return mu,r,res['ats_cens_penal_days_mean'],res['C_recursos'],res['circuito_completo_estricto'],res['n_sin_atencion_total']
jobs=[(mu,sel[mu],r) for mu in mus for r in range(20)]
if __name__=='__main__':
    out={}
    with Pool(4) as p:
        for mu,r,a,c,ci,sa in p.imap_unordered(ev,jobs,chunksize=2): out.setdefault(mu,[]).append((a,c,ci,sa))
    print('\nValidacion (20 replicas por punto, semillas distintas a las del diseno):')
    res=[]
    for mu in mus:
        A=np.array(out[mu]); a,sd=A[:,0].mean(),A[:,0].std(ddof=1)
        print('mu=%.2f  C=%.2f  ATS_pen=%.1f +-%.1f (%.1f%% vs 308)  circuito=%.0f  salidas=%.0f  J_mu=%.1f'%(mu,A[0,1],a,sd/np.sqrt(len(A)),100*(a/REF-1),A[:,2].mean(),A[:,3].mean(),a+mu*REF*(A[0,1]-1)))
        res.append({'mu':mu,'C':float(A[0,1]),'ats':float(a),'se':float(sd/np.sqrt(len(A))),'circ':float(A[:,2].mean()),'sin_at':float(A[:,3].mean()),'cfg':F.vals(Uc[sel[mu]])})
    json.dump(res,open('./frontera_valid.json','w'),indent=1,default=float)
