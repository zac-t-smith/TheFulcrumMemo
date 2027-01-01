import pandas as pd,numpy as np,bisect,sys,os
R=os.path.join(os.path.dirname(os.path.abspath(__file__)),"../../../research/phase_stocks/")
USEY="noy" not in sys.argv
D=pd.read_csv(R+"prices.csv.gz",dtype={"cusip":str,"sym":str},keep_default_na=False); 
for c in("first","last","hi","lo","ssq"): D[c]=D[c].astype(float)
# one line per company-month: the security with most observations, preferring the one that ends latest on a changeover month
Y=pd.read_csv(R+"splits.csv",keep_default_na=False); Ys={s:list(zip(pd.to_datetime(g.date),g.ratio.astype(float))) for s,g in Y.groupby("sym")}
S=pd.read_csv("shares.csv",names=["cik","k","end","filed","v"]); S["filed"]=pd.to_datetime(S.filed); S["v"]=pd.to_numeric(S.v,errors="coerce")
sp={c:list(zip(g.filed,g.v)) for c,g in S[(S.k=="sp")&(S.v>0)].groupby("cik")}
sh={c:g.groupby("end").v.max().rename(lambda x:pd.Timestamp(x)).sort_index() for c,g in S[(S.k=="sh")&(S.v>0)].groupby("cik")}
D["d"]=pd.to_datetime(D.last_day.astype(str)); D["mi"]=(D.ym.astype(int)//100)*12+D.ym.astype(int)%100-1
import json
COURT={c:e['court'] for c,e in json.load(open('events.json')).items() if 'court' in e}
LIVE=set(D[D.ym.astype(int)>=202610].sym)
def one(a):
    c,g=a; log=[]
    # primary symbol: total observations; keep others only for months primary's root lacks
    tot=g.groupby("sym").n.sum().sort_values(ascending=False); 
    g=g.assign(w=g.sym.map(tot)); prim=tot.index[0]
    rows=[]; last=None
    for mi,m in g.groupby("mi"):
        if len(m)>1:
            # same symbol twice = CUSIP change this month: take the newer; else heaviest symbol
            top=m.sort_values(["w"],ascending=False).sym.iloc[0]
            if last is not None and (m.sym==last.sym).any(): top=last.sym if m[m.sym==last.sym].n.sum()*3>=m.n.max() else top
            m=m[m.sym==top].sort_values("d")
        r=m.iloc[-1]; rows.append((mi,m.iloc[0]["first"],r["last"],r.d,m.ssq.sum(),m.days.sum(),m.n.sum(),r.sym,r.cusip,m.hi.max() if len(m)==1 else np.nan)); last=r
    live=rows[-1][7] in LIVE; ch=0; CH=[0]; YS=sorted({x for y in {r[7] for r in rows if r[7] in LIVE} for x in Ys.get(y,[])}) if USEY else []
    P=pd.DataFrame(rows,columns="mi first last d ssq days n sym cusip hi".split()); f=1.0; F=[1.0]
    for i in range(1,len(P)):
        a,b=P.iloc[i-1],P.iloc[i]; q=b["last"]/a["last"]; k=1.0; lr=np.log(q); chg=a.cusip!=b.cusip
        crt=[x for x in COURT.get(str(c),()) if 0<=b.d.toordinal()-x<=1000]
        if crt and chg and (q>=3 or (b["first"]/a["last"]>=3)): ch+=1; f=1.0; F.append(f); CH.append(ch); continue   # old shares cancelled, new ones issued
        ys=[x for d,x in YS if a.d<=d<b.d]
        if ys: k=1/np.prod(ys)
        elif live and USEY and not (chg and q>=3): pass
        elif abs(lr)>np.log(1.45):
            tags=[v for fd,v in sp.get(c,[]) if -70<=(fd-a.d).days<=420 and v!=1]; z=None; s_=sh.get(c)
            if s_ is not None:
                i0=s_[s_.index<=a.d]; i1=s_[s_.index>=b.d]
                if len(i0) and len(i1) and (b.d-i0.index[-1]).days<200 and (i1.index[0]-b.d).days<200: z=i0.iloc[-1]/i1.iloc[0]
            near=lambda x,y,t: abs(np.log(x/y))<t
            if lr>0:   # reverse split: new CUSIP, or a tag backed by the share count
                C=[max(v,1/v) for v in tags]+([float(round(z))] if z and z>1.4 else [])
                C=[x for x in C if near(q,x,.5*lr) and (chg or (z and near(z,x,.4)))]
                if C: k=min(C,key=lambda x:abs(lr-np.log(x)))
                elif chg and q>=2: k=float(round(q))
            else:      # forward split: needs the tag, the price and the share count to agree
                C=[min(v,1/v) for v in tags]; C=[x for x in C if near(q,x,.3) and z and near(z,x,.25)]
                if C: k=min(C,key=lambda x:abs(lr-np.log(x)))
        if k!=1: log.append((c,b.d,a["last"],b["last"],k,bool(ys)))
        f*=k; F.append(f); CH.append(ch)
    P["f"]=F; P["adj"]=P["last"]/P.f; P["cik"]=c; P["ch"]=CH; return P,log
from multiprocessing import Pool
with Pool(4) as pool: Z=pool.map(one,list(D.groupby("cik")),32)
log=[x for z in Z for x in z[1]]
A=pd.concat([z[0] for z in Z]); A.to_pickle("adj.pkl" if USEY else "adj_noy.pkl"); L=pd.DataFrame(log,columns="cik d p0 p1 k y".split()); L.to_pickle("splits_used.pkl" if USEY else "splits_noy.pkl")
print(len(A),A.cik.nunique(),len(L),L.y.sum())
A["r"]=A.groupby(["cik","ch"]).adj.pct_change(); print(A.r.describe(percentiles=[.001,.01,.5,.99,.999]).round(3).to_dict())
print((A.r>3).sum(),(A.r<-.8).sum()); L2=A[(A.r>3)&(A['last']>=1)&(A['last']/(1+A.r)>=.5)]; print(len(L2)); print(L2.head(40)[["cik","sym","d","first","last","r"]])
