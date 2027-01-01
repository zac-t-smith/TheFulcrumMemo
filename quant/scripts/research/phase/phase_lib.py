"""Shared: signals, phase-move labels, metrics, walk-forward models.
Run from the work folder (see README.md)."""
import pandas as pd,numpy as np,sys,warnings; warnings.filterwarnings("ignore")
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
import os
P=pd.read_pickle("rows.pkl")
# Stock-price measures known at each quarter-end (pf.pkl from research/phase_stocks/pf.py), where there is a price.
PRICE={"m12":-1,"vol":1,"dd":-1}   # one-year price change, one-year price swings, drop from the three-year high
if os.path.exists("pf.pkl"): P=P.merge(pd.read_pickle("pf.pkl")[["cik","t"]+list(PRICE)],on=["cik","t"],how="left",validate="1:1")
P["yr"]=P.t.dt.year
P["d_cov_worse"]=0
# next-year strained state for H->S
P=P.sort_values(["cik","t"]); g=P.groupby("cik")
for q in range(1,5): 
    x=g[["strained","t","phase"]].shift(-q); ok=(x.t-P.t).dt.days<=95*q
    P[f"st{q}"]=np.where(ok&x.strained.notna(),x.strained.astype(float),np.nan)
RAT={"cov":-1,"lev":1,"z":-1,"runway":-1,"curr":-1,"eq_a":-1,"debt_a":1,"cash_a":-1,"ebitda_a":-1,"fcf_debt":-1,"cur_share":1,"mat":1,"cashint":-1,"assets":-1}
CHG={"d_ebitda_a":-1,"d_debt_a":1,"d_cash_a":-1,"d_z":-1,"d_eq_a":-1,"d_rev":-1,"d_ap_rev":1,"revdraw":1,"imp_a":1}
MKT={"float_debt":-1,"d_float":-1}
FIL={"s_"+k:1 for k in["nt","i301","i401","i402","i205","i206","i502","i102","i101","i203","i302","atm","s13d","amend","cro","rxadv","gc_allev"]}
EVT={"s_"+k:1 for k in["gc","covrel","forb","rsa","missed","default"]}
ALL={**RAT,**CHG,**MKT,**FIL,**EVT}
CONT=list(RAT)+list(CHG)+list(MKT)
for k in CONT: P["p_"+k]=P.groupby("t")[k].rank(pct=True)*ALL[k]
for k in PRICE:
    if k in P: P["p_"+k]=P.groupby("t")[k].rank(pct=True)*PRICE[k]
for k in("cov_fy","lev_fy","z_fy"): P["p_"+k]=P.groupby("t")[k].rank(pct=True)*(1 if "lev" in k else -1)
P["base3"]=P[["p_cov","p_lev","p_z"]].mean(axis=1,skipna=False); P["base3_fy"]=P[["p_cov_fy","p_lev_fy","p_z_fy"]].mean(axis=1,skipna=False)
P["base3"]=P.base3.fillna(P[["p_cov","p_lev","p_z"]].mean(axis=1)); P["base3_fy"]=P.base3_fy.fillna(P[["p_cov_fy","p_lev_fy","p_z_fy"]].mean(axis=1))
def label(m,h):
    d=h*30.4375
    if m=="H>S+":
        n=h//3; A=[P[f"st{q}"]==1 for q in range(1,min(n,4)+1)]
        s=A[0] if len(A)==1 else np.logical_or.reduce([A[i]&A[i+1] for i in range(len(A)-1)])
        y=s|(P.nD<=d)|(P.nR<=d)|(P.nC<=d); r=P.phase==0
    elif m=="S>D+": y=(P.nD<=d)|(P.nR<=d)|(P.nC<=d); r=P.phase==1
    elif m=="D>R+": y=(P.nR<=d)|(P.nC<=d); r=P.phase==2
    elif m=="R>C": y=P.nC<=d; r=P.phase==3
    else: y=P.nC<=d; r=P.phase<4   # any > court
    return r&(P.left>=d),y.astype(int)
MOVES=["H>S+","S>D+","D>R+","R>C","ANY>C"]
def auc(y,x):
    ok=~pd.isna(x); return roc_auc_score(y[ok],x[ok]) if ok.sum()>50 and 0<y[ok].sum()<ok.sum() else np.nan
def lift(y,x,f=.1):
    ok=~pd.isna(x); y=np.asarray(y)[ok]; x=np.asarray(x)[ok]; n=max(1,int(len(x)*f)); o=np.argsort(-x,kind="stable")[:n]; return y[o].mean()/y.mean(),y[o].sum()/y.sum()
def boot(D,ycol,cols,n=200,seed=1,diff=None):
    rng=np.random.default_rng(seed); gr=[v.values for _,v in D.reset_index(drop=True).groupby("cik").groups.items()] if False else None
    idx=D.reset_index(drop=True).groupby("cik").indices; ks=list(idx.values()); y=D[ycol].values; X={c:D[c].values for c in cols}; out={c:[] for c in cols}
    for _ in range(n):
        i=np.concatenate([ks[j] for j in rng.integers(0,len(ks),len(ks))])
        if y[i].sum()<3: continue
        for c in cols:
            ok=~np.isnan(X[c][i]); out[c].append(roc_auc_score(y[i][ok],X[c][i][ok]))
    r={c:np.percentile(v,[2.5,97.5]) for c,v in out.items()}
    if diff: r["diff"]=np.percentile(np.array(out[diff[0]])-np.array(out[diff[1]]),[2.5,97.5])
    return r
def walk(m,h,feats,kind,y0=2015,y1=2025):
    r,y=label(m,h); D=P[r].copy(); D["y"]=y[r]; D["s"]=np.nan
    X=pd.DataFrame({f:(D["p_"+f] if "p_"+f in D else np.log1p(D[f])) for f in feats})
    if kind=="lr": 
        Z=pd.concat([X.fillna(X.median()),X.loc[:,X.isna().mean()>.02].isna().astype(float).add_prefix("na_")],axis=1)
    for Y in range(y0,y1+1):
        te=D.yr==Y; tr=D.t+pd.Timedelta(days=int(h*30.44))<pd.Timestamp(Y,1,1)
        if te.sum()==0 or D.y[tr].sum()<15: continue
        if kind=="lr":
            mu,sd=Z[tr].mean(),Z[tr].std()+1e-9; M=LogisticRegression(C=.03,max_iter=500).fit((Z[tr]-mu)/sd,D.y[tr]); D.loc[te,"s"]=M.predict_proba((Z[te]-mu)/sd)[:,1]
        else:
            M=HistGradientBoostingClassifier(max_depth=3,learning_rate=.05,max_iter=150,min_samples_leaf=60,l2_regularization=5,random_state=0).fit(X[tr],D.y[tr]); D.loc[te,"s"]=M.predict_proba(X[te])[:,1]
    return D.dropna(subset=["s"])
