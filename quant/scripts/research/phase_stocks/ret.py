import pandas as pd,numpy as np,glob
A=pd.read_pickle("adj.pkl"); P=pd.read_pickle("rows.pkl")
P=P[(P.t>="2012-12-01")&(P.t.dt.is_quarter_end)]
S=[]
for f,ph in(("w_H_S+_12.pkl",0),("w_S_D+_12.pkl",1),("w_D_R+_12.pkl",2),("w_R_C_12.pkl",3)):
    w=pd.read_pickle(f)[["cik","t","all|gb"]].rename(columns={"all|gb":"s"}).assign(phase=ph); S.append(w)
S=pd.concat(S); g=S.groupby(["phase","t"]).s; S["fifth"]=np.ceil(g.rank(ascending=False,method="first")/g.transform("size")*5)
P=P.merge(S[["cik","t","s","fifth"]],on=["cik","t"],how="left")
spy=pd.read_csv("/home/user/fulcrummemo/quant/data/etf_SPY.csv",parse_dates=["date"]).set_index("date").iloc[:,0]
G={c:g.set_index("mi") for c,g in A.groupby("cik")}
rows=[]
for r in P[["cik","t","phase","fifth","s","debt","flt","nC","sic"]].itertuples(index=False):
    g=G.get(r.cik); m0=r.t.year*12+r.t.month
    if g is None or m0 not in g.index: continue
    e=g.loc[m0]; p0=e["first"]/e.f
    g=g[g.ch==e.ch]
    past=g.loc[m0-12:m0-1]; vol=np.sqrt(past.ssq.sum()/past.days.sum()*365) if past.days.sum()>120 else np.nan
    p12=g.loc[:m0-12]; mom=(e["first"]/e.f)/p12.iloc[-1].adj-1 if len(p12) and m0-p12.index[-1]<15 else np.nan
    o=dict(r._asdict(),m0=m0,px=e["first"],vol=vol,mom=mom)
    for h in(3,6,12):
        q=g.loc[m0:m0+h-1]; o[f"r{h}"]=q.iloc[-1].adj/p0-1; o[f"alive{h}"]=q.index[-1]>=m0+h-2
        a=pd.Timestamp(m0//12,m0%12+1,1); b=a+pd.DateOffset(months=h)-pd.Timedelta(days=1)
        o[f"m{h}"]=spy.asof(b)/spy.asof(a)-1
    o["mx12"]=(g.loc[m0:m0+11].adj.max())/p0-1
    rows.append(o)
R=pd.DataFrame(rows); mE=2026*12+10
for h in(3,6,12): R.loc[R.m0+h-1>mE,[f"r{h}",f"m{h}"]]=np.nan
R.to_pickle("ret.pkl"); print(len(R),R.groupby("phase").size().to_dict())
x=R[(R.px>=1)&(R.r12>9)]; print(len(x)); print(x.sort_values("r12",ascending=False)[["cik","t","phase","px","r12"]].head(25).to_string())
