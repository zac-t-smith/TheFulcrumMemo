"""Fitted add-on tests (train on earlier years only) for short interest and debt marks; debt marks as a stand-in for a stock price."""
import pandas as pd,numpy as np,warnings; warnings.filterwarnings("ignore")
from sklearn.metrics import roc_auc_score
from sklearn.linear_model import LogisticRegression
P=pd.read_pickle("P_sd.pkl").drop(columns=["phase"])
def auc(y,x): return roc_auc_score(y,x) if 0<y.sum()<len(y) else np.nan
def boot(V,a,b,n=300):
    V=V.reset_index(drop=True); idx=list(V.groupby("cik").indices.values()); rng=np.random.default_rng(1); y=V.y.values; A=V[a].values; B=V[b].values; o=[]
    for _ in range(n):
        i=np.concatenate([idx[j] for j in rng.integers(0,len(idx),len(idx))])
        if 0<y[i].sum()<len(i): o.append(roc_auc_score(y[i],B[i])-roc_auc_score(y[i],A[i]))
    return np.percentile(o,[2.5,97.5])
def cap(y,s,f=.1):
    k=s.rank(ascending=False,method="first")<=max(1,int(len(s)*f)); return y[k].sum()/y.sum()
def fitted(D,base,feats,first):
    """stack: logistic on base rank + feature ranks (+missing flags), trained on earlier years only"""
    D=D.copy(); X=pd.DataFrame({"b":D.groupby("t")[base].rank(pct=True)})
    for f in feats: X[f]=D.groupby("t")[f].rank(pct=True).fillna(.5); X[f+"_na"]=D[f].isna().astype(float)
    X=X.loc[:,X.nunique()>1]; D["b"]=X.b; D["c"]=np.nan
    for yr in sorted(D.yr.unique()):
        tr=(D.yr<yr-1)   # labels need a year to mature
        if yr<first or tr.sum()<300 or D.y[tr].sum()<15: continue
        m=LogisticRegression(C=1.0,max_iter=500).fit(X[tr],D.y[tr]); D.loc[D.yr==yr,"c"]=m.predict_proba(X[D.yr==yr])[:,1]
    return D.dropna(subset=["c"])
for m,nm in(("H_S+","healthy gets worse"),("S_D+","strained gets worse"),("D_R+","distressed to restructuring/court"),("R_C","restructuring to court"),("ANY_C","anyone to court")):
    V=pd.read_pickle(f"pw_{m}_12.pkl").rename(columns={"filings+price|gb":"fp","filings|gb":"f"}).merge(P,on=["cik","t"],how="left",suffixes=("","_p"))
    print("\n==",nm)
    for lab,feats,lo,first,need in(("short interest",["si","dtc","d_si3","d_si12"],2018,2021,"si"),("debt marks",["p_low","p_min","p_loan","d_p"],2020,2023,"p_low"),("loan marks only",["p_loan"],2020,2023,"p_loan")):
        D=V[(V.yr>=lo)&V.fp.notna()&V.px.notna()&V[need].notna()]
        if len(D)<300: print(" %-16s too few"%lab); continue
        E=fitted(D,"fp",feats,first)
        if len(E)<200 or E.y.sum()<12: print(" %-16s too few to test (%d rows, %d events)"%(lab,len(E),E.y.sum())); continue
        ci=boot(E,"b","c"); print(" %-16s tested %d-%d n=%5d ev=%4d | filings+price %.3f -> with it %.3f (gain CI %+.3f to %+.3f) | top tenth %.2f -> %.2f"%(lab,E.yr.min(),E.yr.max(),len(E),E.y.sum(),auc(E.y,E.b),auc(E.y,E.c),ci[0],ci[1],cap(E.y,E.b),cap(E.y,E.c)))
    # stand-in for price: filings-only score plus debt mark, on rows that have a mark
    D=V[(V.yr>=2020)&V.p_low.notna()]
    for lab,S in(("priced rows",D[D.px.notna()]),("no stock price",D[D.px.isna()])):
        if len(S)<300 or S.y.sum()<12: print(" stand-in, %-14s too few (%d rows, %d events)"%(lab,len(S),S.y.sum())); continue
        S=S.copy(); rb=S.groupby("t").f.rank(pct=True); rm=-S.groupby("t").p_low.rank(pct=True); S["b"]=rb; S["c"]=rb+rm; ci=boot(S,"b","c")
        extra=" | filings+price %.3f"%auc(S.y,S.fp) if lab=="priced rows" else ""
        print(" stand-in, %-14s n=%5d cos=%4d ev=%4d | filings %.3f -> filings+mark %.3f (gain CI %+.3f to %+.3f) | mark alone %.3f%s | top tenth %.2f -> %.2f"%(lab,len(S),S.cik.nunique(),S.y.sum(),auc(S.y,S.b),auc(S.y,S.c),ci[0],ci[1],auc(S.y,-S.p_low),extra,cap(S.y,S.b),cap(S.y,S.c)))
# who are the unpriced names with marks, and how do marks split their outcomes
V=pd.read_pickle("pw_ANY_C_12.pkl").merge(P,on=["cik","t"],how="left",suffixes=("","_p")); U=V[(V.yr>=2020)&V.px.isna()&V.p_low.notna()]
print("\nno stock price, has fund marks: court within 12 months by lowest median mark"); print(U.groupby(pd.cut(U.p_low,[0,70,85,95,200])).agg(n=("y","size"),cos=("cik","nunique"),court=("y","sum"),rate=("y","mean")).round(3).to_string())
V=pd.read_pickle("pw_ANY_C_12.pkl").merge(P,on=["cik","t"],how="left",suffixes=("","_p")); U=V[(V.yr>=2020)&V.px.notna()&V.p_low.notna()]
print("priced, has fund marks"); print(U.groupby(pd.cut(U.p_low,[0,70,85,95,200])).agg(n=("y","size"),cos=("cik","nunique"),court=("y","sum"),rate=("y","mean")).round(3).to_string())
# lead: how long before court did the mark first drop below 90 / 80, vs the stock being down 50%
R=pd.read_pickle("rows.pkl")[["cik","t","phase"]]; c=R[R.phase==4].groupby("cik").t.min().rename("tc"); Q=pd.read_pickle("P_sd.pkl").merge(c,on="cik"); Q=Q[(Q.t<Q.tc)&(Q.tc>="2021-06-30")]; Q["q"]=((Q.tc-Q.t).dt.days/91).round()
have=Q[Q.p_low.notna()].cik.nunique(); print("\ncourt filers from mid-2021 with any fund mark before filing:",have,"of",Q.cik.nunique())
for lab,cond in(("mark below 90",Q.p_low<90),("mark below 80",Q.p_low<80),("mark below 60",Q.p_low<60),("stock down 50% in a year",Q.m12<-.5)):
    f=Q[cond].groupby("cik").q.max(); print("  %-26s %3d companies, first seen a median %.0f quarters before court (quarter range 25-75%%: %.0f-%.0f)"%(lab,len(f),f.median(),f.quantile(.25),f.quantile(.75)))
B=Q[Q.p_low.notna()&Q.m12.notna()]; a=B[B.p_low<90].groupby("cik").q.max(); b=B[B.m12<-.5].groupby("cik").q.max(); j=pd.concat([a,b],axis=1,keys=["mark","stock"]).dropna()
print("  both seen (%d companies): mark first %.0f%%, stock first %.0f%%, same quarter %.0f%%"%(len(j),(j.mark>j.stock).mean()*100,(j.stock>j.mark).mean()*100,(j.mark==j.stock).mean()*100))
