import pandas as pd,numpy as np
from scipy.stats import norm
pd.set_option("display.width",220)
R=pd.read_pickle("ret.pkl"); R["y"]=R.t.dt.year; N={0:"Healthy",1:"Strained",2:"Distressed",3:"Restruct",4:"Court"}
print("by phase, entry px>=1")
U=R[(R.px>=1)].copy()
for h in(3,6,12): 
    b=U[U.phase==0].groupby("t")[f"r{h}"].mean(); U[f"x{h}"]=U[f"r{h}"]-U.t.map(b)
def tab(D,name):
    d=D.dropna(subset=["r12"]); q=d.groupby("t").r12.mean()
    return dict(g=name,n=len(d),cos=d.cik.nunique(),mean3=D.r3.mean(),mean12=d.r12.mean(),eqqtr=q.mean(),med12=d.r12.median(),spy=d.m12.mean(),x12=d.x12.mean(),dn50=(d.r12<-.5).mean(),dn=(d.r12<0).mean(),up50=(d.r12>.5).mean(),up100=(d.r12>1).mean(),mx100=(d.mx12>1).mean(),vol=d.vol.median())
T=[]
for p in range(5):
    T.append(tab(U[U.phase==p],N[p]))
    if p<4:
        for f in(1,2,3,4,5): T.append(tab(U[(U.phase==p)&(U.fifth==f)],f"  {N[p][:4]} f{f}"))
        n=U[(U.phase==p)&U.s.notna()]; k=n.groupby("t").s.rank(ascending=False,pct=True); T.append(tab(n[k<=.1],f"  {N[p][:4]} top10%"))
        k=n.groupby("t").s.rank(ascending=False); T.append(tab(n[k<=10],f"  {N[p][:4]} top10"))
print(pd.DataFrame(T).set_index("g").round(3).to_string())
# quarterly-rebalanced short baskets, non overlapping 3m
print("\nquarterly short basket, 3m holds; gross")
Q=U[U.y>=2015].dropna(subset=["r3"]); H=Q[Q.phase==0].groupby("t").r3.mean(); M=Q.groupby("t").m3.first()
for nm,D in [(N[p]+" all",Q[Q.phase==p]) for p in(1,2,3,4)]+[(N[p]+" f1",Q[(Q.phase==p)&(Q.fifth==1)]) for p in(0,1,2,3)]+[("Str f1 $5+",Q[(Q.phase==1)&(Q.fifth==1)&(Q.px>=5)]),("Str f1 debt100+",Q[(Q.phase==1)&(Q.fifth==1)&(Q.debt>=1e8)]),("Str f1 float300+",Q[(Q.phase==1)&(Q.fifth==1)&(Q.flt>=3e8)])]:
    r=D.groupby("t").r3.mean(); n=D.groupby("t").size(); s=-r; ls=H.reindex(r.index)-r; sm=M.reindex(r.index)-r
    b=np.polyfit(M.reindex(r.index),r,1); 
    f=lambda x:f"{x.mean()*4*100:6.1f}%/yr t={x.mean()/x.std()*np.sqrt(len(x)):5.2f} worst {x.min()*100:6.1f}%"
    print(f"{nm:18s} q={len(r)} n/q={n.mean():5.0f} short {f(s)} | vs healthy {f(ls)} | vs SPY {f(sm)} beta {b[0]:.2f} hit {(ls>0).mean():.2f}")
print("\nby start year: mean r12, x12"); print(U[U.phase.isin([1,2,3])].groupby(["y","phase"])[["r12","x12"]].mean().unstack().round(2))
print(U[(U.phase==1)&(U.fifth==1)].groupby("y")[["r12","x12","m12"]].agg("mean").round(2).T.to_string())
# puts
def bs(k,v,T,cp=-1,r=.02):
    v=np.maximum(v,.05); d1=(np.log(1/k)+(r+v*v/2)*T)/(v*np.sqrt(T)); d2=d1-v*np.sqrt(T); return cp*(norm.cdf(cp*d1)-k*np.exp(-r*T)*norm.cdf(cp*d2))
print("\noptions, entry>=3, return on premium; IV = trailing vol x mult")
O=U[(U.px>=3)&U.vol.notna()&(U.y>=2015)&(U.flt>=1e8)]
for nm,D in [(N[p],O[O.phase==p]) for p in range(4)]+[(N[p]+" f1",O[(O.phase==p)&(O.fifth==1)]) for p in range(4)]:
    o=[]
    for h in(6,12):
        d=D.dropna(subset=[f"r{h}"]); r=d[f"r{h}"].values
        for k,cp,l in((1.,-1,"ATMput"),(.7,-1,"30%OTMput"),(1.,1,"ATMcall")):
            pay=np.maximum(cp*(1+r-k),0); c1=bs(k,d.vol.values,h/12,cp)
            lo,hi=.05,5
            for _ in range(50):
                m=(lo+hi)/2; lo,hi=(m,hi) if bs(k,m,h/12,cp)<pay.mean() else (lo,m)
            o.append(f"{h}m {l}: {pay.sum()/c1.sum()-1:+.0%} @1.0, {pay.sum()/bs(k,d.vol.values*1.2,h/12,cp).sum()-1:+.0%} @1.2, beIV {m:.0%}, win {(pay>c1).mean():.0%}")
    print(f"{nm} n={len(D)} vol med {D.vol.median():.0%} mean {D.vol.mean():.0%}\n   "+"\n   ".join(o))
