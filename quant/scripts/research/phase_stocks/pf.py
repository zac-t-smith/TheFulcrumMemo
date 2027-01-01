"""Price features known at each quarter-end t (prices through the month-end of t)."""
import pandas as pd,numpy as np,bisect
A=pd.read_pickle("adj.pkl"); P=pd.read_pickle("rows.pkl")[["cik","t","debt"]]
S=pd.read_csv("shares.csv",names=["cik","k","end","filed","v"]); S["filed"]=pd.to_datetime(S.filed); S["v"]=pd.to_numeric(S.v,errors="coerce")
S=S[(S.k=="sh")&(S.v>0)].sort_values("filed"); SH={c:(g.filed.values,g.v.values) for c,g in S.groupby("cik")}
G={c:g.set_index("mi") for c,g in A.groupby("cik")}
out=[]
for r in P.itertuples(index=False):
    g=G.get(r.cik); m=r.t.year*12+r.t.month-1
    if g is None: continue
    h=g.loc[m-2:m]
    if not len(h): continue
    e=h.iloc[-1]; me=h.index[-1]; g=g[g.ch==e.ch]; a=g.adj
    def ret(k):
        p=a.loc[me-k-2:me-k]; return e.adj/p.iloc[-1]-1 if len(p) and p.iloc[-1]>0 else np.nan
    past=g.loc[me-11:me]; vol=np.sqrt(past.ssq.sum()/past.days.sum()*365) if past.days.sum()>120 else np.nan
    v3=g.loc[me-2:me]; vol3=np.sqrt(v3.ssq.sum()/v3.days.sum()*365) if v3.days.sum()>40 else np.nan
    hi=a.loc[me-36:me].max(); o=dict(cik=r.cik,t=r.t,px=e["last"],m12=ret(12),m6=ret(6),m3=ret(3),m1=ret(1),dd=e.adj/hi-1,vol=vol,vol3=vol3,stale=m-me)
    s=SH.get(r.cik)
    if s is not None:
        i=np.searchsorted(s[0],np.datetime64(r.t),side="right")-1
        if i>=0 and (r.t-pd.Timestamp(s[0][i])).days<500:
            mc=s[1][i]*e["last"]; o["mcap"]=mc
            if r.debt==r.debt and r.debt>0 and mc>0:
                o["mlev"]=r.debt/(r.debt+mc)
                if vol==vol and vol>0:
                    # naive distance to default (Bharath-Shumway): asset vol approx, 1-year horizon
                    sv=mc/(mc+r.debt)*vol+r.debt/(mc+r.debt)*(.05+.25*vol); o["dtd"]=(np.log((mc+r.debt)/r.debt)+(0-.5*sv*sv))/sv
    out.append(o)
F=pd.DataFrame(out); F.to_pickle("pf.pkl"); print(len(F),F.notna().mean().round(2).to_dict()); print(F.describe().round(2).T.to_string())
