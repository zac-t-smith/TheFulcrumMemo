import pandas as pd,numpy as np
R=pd.read_pickle("ret.pkl"); P=pd.read_pickle("rows.pkl")[["cik","t","phase"]]
F=None
for k in(1,2,3,4):
    q=P.copy(); q["t"]=(q.t-pd.offsets.QuarterEnd(k)); q=q.rename(columns={"phase":f"p{k}"}); F=q if F is None else F.merge(q,on=["cik","t"],how="outer")
F["mxp"]=F[["p1","p2","p3","p4"]].max(axis=1)
R=R.merge(F[["cik","t","mxp"]],on=["cik","t"],how="left"); R["y"]=R.t.dt.year
U=R[(R.px>=1)&R.r12.notna()].copy()
print("movers vs not, 12m from quarter-end BEFORE move")
for p in range(4):
    d=U[U.phase==p]
    for l,x in(("got worse",d[d.mxp>p]),("did not",d[~(d.mxp>p)])): print(p,l,len(x),x.cik.nunique(),"mean %.2f med %.2f dn50 %.2f minus spy %.2f"%(x.r12.mean(),x.r12.median(),(x.r12<-.5).mean(),(x.r12-x.m12).mean()))
    c=d[d.mxp==4]; print("   to court",len(c),c.cik.nunique(),"med %.2f mean %.2f"%(c.r12.median(),c.r12.mean()))
print("wipeout sensitivity: court within 12m & last price stale -> -100%")
for p in range(1,4):
    d=U[U.phase==p]; z=d.r12.where(~((d.mxp==4)),-1); print(p,"mean %.3f -> %.3f"%(d.r12.mean(),z.mean()))
print("ex-2020 mean r12/ m12 / trimmed(1/99)")
for p in range(4):
  for f in(None,1):
    d=U[(U.phase==p)&(U.y!=2020)&(U.y>=2015)]; d=d[d.fifth==f] if f else d
    w=d.r12.clip(d.r12.quantile(.01),d.r12.quantile(.99)); q=d.groupby("t").r12.mean(); print(p,f,len(d),"mean %.3f wins %.3f spy %.3f med %.3f"%(d.r12.mean(),w.mean(),d.m12.mean(),d.r12.median()))
def bask(D,h=3,b=0,tc=.01):
    D=D.dropna(subset=["r3"]); D=D[D.y>=2015]; g=D.groupby("t"); r=g.r3.mean(); m=g.m3.first(); n=g.size()
    s=m-r-b/4-2*tc; return "q=%d n=%.0f ann %.1f%% t=%.2f worst %.0f%%"%(len(s),n.mean(),s.mean()*400,s.mean()/s.std()*np.sqrt(len(s)),s.min()*100)
V=R[R.px.ge(1)]
c={"Healthy bottom fifth":V[(V.phase==0)&(V.fifth==1)],"Strained all":V[V.phase==1],"Strained top fifth":V[(V.phase==1)&(V.fifth==1)],"Distressed":V[V.phase==2],"Restr":V[V.phase==3],"Strained f1 & down 50% yr":V[(V.phase==1)&(V.fifth==1)&(V.mom<-.5)],"Strained f1 & up yr":V[(V.phase==1)&(V.fifth==1)&(V.mom>0)],"Strained f1 $1-3":V[(V.phase==1)&(V.fifth==1)&(V.px<3)]}
print("hedged short (long SPY), 1% cost each way, borrow 0/10/30%")
for k,D in c.items(): print(k,"|",bask(D,b=0,tc=0),"|",bask(D,b=.10),"|",bask(D,b=.30))
print("Teads-like: px<1")
for p in(1,2,3):
  for l,D in(("<$1",R[(R.phase==p)&(R.px<1)&(R.px>=.05)]),("<$1 & down 50% yr",R[(R.phase==p)&(R.px<1)&(R.px>=.05)&(R.mom<-.5)]),("<$1, debt>300M",R[(R.phase==p)&(R.px<1)&(R.px>=.05)&(R.debt>3e8)])):
    d=D.dropna(subset=["r12"]); print(p,l,len(d),d.cik.nunique(),"med %.2f mean %.2f dn50 %.2f dn80 %.2f up100 %.2f; peak>100%% %.2f; 3m med %.2f; court %.2f"%(d.r12.median(),d.r12.mean(),(d.r12<-.5).mean(),(d.r12<-.8).mean(),(d.r12>1).mean(),(d.mx12>1).mean(),D.r3.median(),(d.mxp==4).mean()))
