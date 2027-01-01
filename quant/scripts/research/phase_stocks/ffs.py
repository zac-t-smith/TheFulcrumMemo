import pandas as pd,numpy as np
pd.set_option("display.width",250)
R=pd.read_pickle("ret.pkl"); A=pd.read_pickle("adj.pkl"); G={c:g.set_index("mi").n for c,g in A.groupby("cik")}
o=[]
for r in R[["cik","t"]].itertuples(index=False):
    g=G[r.cik]; m=r.t.year*12+r.t.month-1; b=g.loc[m-2:m]; o.append(b.sum()/63 if len(b)==3 else np.nan)
R["ff3"]=o; R["y"]=R.t.dt.year
U=R[(R.px>=1)&R.ff3.notna()&(R.y>=2015)].dropna(subset=["r3"]).copy()
def stat(s): return "%.1f%%/yr t=%.2f worst %.0f%% win %.2f q=%d"%(s.mean()*400,s.mean()/s.std()*np.sqrt(len(s)),s.min()*100,(s>0).mean(),len(s))
for nm,D in(("healthy",U[U.phase==0]),("strained",U[U.phase==1]),("distressed+restructuring",U[U.phase.isin([2,3])]),("strained+ (1-3)",U[U.phase.isin([1,2,3])]),("strained+ px>=3",U[U.phase.isin([1,2,3])&(U.px>=3)]),("strained+ px>=5 float>=300M",U[U.phase.isin([1,2,3])&(U.px>=5)&(U.flt>=3e8)])):
    D=D.copy(); D["q"]=D.groupby("t").ff3.rank(pct=True); hi=D[D.q>.8].groupby("t"); lo=D[D.q<=.2].groupby("t"); m=D.groupby("t").m3.first()
    print(nm,"| n/q hi %.0f | short most-fails vs S&P: %s | most vs fewest fails: %s | ex2020: %s"%(hi.size().mean(),stat(m-hi.r3.mean()),stat(lo.r3.mean()-hi.r3.mean()),stat((lo.r3.mean()-hi.r3.mean())[lambda s:s.index.year!=2020])))
    # control for momentum & vol: within terciles of mom
    D=D.dropna(subset=["mom","vol"]); D["mt"]=D.groupby("t").mom.rank(pct=True).pipe(lambda x:np.ceil(x*3)); D["q2"]=D.groupby(["t","mt"]).ff3.rank(pct=True)
    s=D[D.q2<=.2].groupby("t").r3.mean()-D[D.q2>.8].groupby("t").r3.mean(); print("     within momentum thirds:",stat(s))
    D["vt"]=D.groupby("t").vol.rank(pct=True).pipe(lambda x:np.ceil(x*3)); D["q3"]=D.groupby(["t","vt"]).ff3.rank(pct=True)
    s=D[D.q3<=.2].groupby("t").r3.mean()-D[D.q3>.8].groupby("t").r3.mean(); print("     within volatility thirds:",stat(s))
