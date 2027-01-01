import pandas as pd,numpy as np
M=pd.read_pickle("matsched.pkl").sort_values("filed"); P=pd.read_pickle("rows.pkl")[["cik","t","debt","cash","avail_debt","fcf_debt"]]
G={c:g for c,g in M.groupby("cik")}; RQ={"Q1":.75,"Q2":.5,"Q3":.25}
def ov(a,b,lo,hi): return max(0,min(b,hi)-max(a,lo))/(b-a)
out=[]
for r in P.itertuples(index=False):
    g=G.get(r.cik)
    if g is None: continue
    g=g[(g.filed<=r.t)]
    if not len(g): continue
    s=g.sort_values(["end","filed"]).iloc[-1]; e=(r.t-s.end).days/365.25
    if e>1.3 or e<0: continue
    bk=[]
    if s.rem==s.rem and s.fp in RQ:
        q=RQ[s.fp]; bk.append((0,q,s.rem)); seq=[s.y1,s.y2,s.y3,s.y4,s.y5] if s.y1==s.y1 else [s.y2,s.y3,s.y4,s.y5]
        for i,v in enumerate(seq): bk.append((q+i,q+i+1,v))
        bk.append((q+len(seq),q+len(seq)+3,s.y6))
    else:
        for i,v in enumerate([s.y1,s.y2,s.y3,s.y4,s.y5]): bk.append((i,i+1,v))
        bk.append((5,8,s.y6))
    bk=[(a,b,v) for a,b,v in bk if v==v and v>=0]
    tot=sum(v*ov(a,b,e,99) for a,b,v in bk)
    if not bk or tot<=0: continue
    d12=sum(v*ov(a,b,e,e+1) for a,b,v in bk); d24=sum(v*ov(a,b,e+1,e+2) for a,b,v in bk); d36=sum(v*ov(a,b,e+2,e+3) for a,b,v in bk)
    liq=(r.cash if r.cash==r.cash else 0)+(r.avail_debt*r.debt if r.avail_debt==r.avail_debt and r.debt==r.debt else 0)
    fcf=r.fcf_debt*r.debt if r.fcf_debt==r.fcf_debt and r.debt==r.debt else 0
    out.append(dict(cik=r.cik,t=r.t,due12=d12,due24=d24,sched=tot,due12_sh=d12/tot,due24_sh=(d12+d24)/tot,due36_sh=(d12+d24+d36)/tot,
        due12_liq=min(99,d12/max(1e5,liq)),due24_liq=min(99,(d12+d24)/max(1e5,liq+max(0,fcf)*2)),gap12=(d12-liq-max(0,fcf))/tot,gap24=(d12+d24-liq-2*max(0,fcf))/tot,
        wall=max(d12,d24,d36)/tot,age=e))
F=pd.DataFrame(out).sort_values(["cik","t"]); g=F.groupby("cik")
F["d_due12_sh"]=F.due12_sh-g.due12_sh.shift(4); F["d_due24_sh"]=F.due24_sh-g.due24_sh.shift(4)
F.to_pickle("matf.pkl"); print(len(F),F.cik.nunique()); print(F.describe().round(3).T.to_string())
P=pd.read_pickle("rows.pkl")[["cik","t","phase"]].merge(F,on=["cik","t"],how="left"); print(P.due12.notna().groupby(P.phase).mean().round(2).to_dict())
