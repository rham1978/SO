import json, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
v=json.load(open('frontera_valid.json')); d=json.load(open('frontera_design.json'))
REF=308.0
# puntos únicos de la frontera
pts={}
for r in v: pts.setdefault((round(r['C'],3),round(r['ats'],1)),[]).append(r['mu'])
fig,ax=plt.subplots(1,2,figsize=(12,4.8))
a=ax[0]
try:
    C=[x['C'] for x in d] if isinstance(d,list) else d['C']; A=[x['ats'] for x in d] if isinstance(d,list) else d['ats']
    a.scatter(C,A,s=8,c='#c8ccd2',label='400 configuraciones (diseño)')
except Exception as e: print('design',e)
a.axhline(REF,color='k',ls='--',lw=1); a.scatter([1],[REF],c='k',zorder=5); a.annotate('Incumbente',(1,REF),(1.02,REF+3))
xs=sorted(pts); a.plot([k[0] for k in xs],[k[1] for k in xs],'-o',c='#1f5fbf',lw=2,label='Frontera validada (20 réplicas)')
for (c,at),mus in pts.items():
    lab=f"μ={min(mus):g}" if len(mus)==1 else f"μ={min(mus):g}–{max(mus):g}"
    a.annotate(lab,(c,at),(c+0.01,at-9),fontsize=8,color='#1f5fbf')
k=[k for k,m in pts.items() if 0.25 in m][0]
a.scatter([k[0]],[k[1]],s=160,facecolors='none',edgecolors='#d1495b',lw=2.5,zorder=6,label='μ* = 0,25 (codo)')
a.set_xlabel('C(x): recursos relativos al incumbente'); a.set_ylabel('ATS penalizado (días)'); a.set_title('Frontera ATS–recursos'); a.legend(fontsize=8,loc='upper right'); a.grid(alpha=.3)
b=ax[1]
mus=[r['mu'] for r in v]; 
xs2=sorted(xs,key=lambda k:k[0])
# pendiente entre puntos consecutivos
sl=[(xs2[i][1]-xs2[i+1][1])/(xs2[i+1][0]-xs2[i][0]) for i in range(len(xs2)-1)]
mid=[(xs2[i][0]+xs2[i+1][0])/2 for i in range(len(xs2)-1)]
b.bar(range(len(sl)),sl,color='#1f5fbf'); b.set_xticks(range(len(sl))); b.set_xticklabels([f"{xs2[i][0]:.2f}→{xs2[i+1][0]:.2f}" for i in range(len(sl))],rotation=35,fontsize=8)
b.set_ylabel('Días de ATS ahorrados por unidad de C adicional'); b.set_title('Rendimiento marginal (cae al subir C)'); b.grid(alpha=.3,axis='y')
plt.tight_layout(); plt.savefig('frontera_ats_C.png',dpi=150)
