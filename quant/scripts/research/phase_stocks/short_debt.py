"""Short interest and fund debt marks: features known at each quarter-end, then tests against the out-of-sample filings+price score."""
import pandas as pd,numpy as np,warnings; warnings.filterwarnings("ignore")
from sklearn.metrics import roc_auc_score
pd.set_option("display.width",250)
R="../../../research/phase_stocks/"
P=pd.read_pickle("rows.pkl")[["cik","t","phase","debt"]]; F=pd.read_pickle("pf.pkl")[["cik","t","mcap","px","m12"]]; P=P.merge(F,on=["cik","t"],how="left")
# ---- short interest (published about 7 business days after the settlement date)
S=pd.read_csv(R+"short.csv.gz"); S["d"]=pd.to_datetime(S.date.astype(str)); S=S[S.short>=0]
S=S.sort_values("short").groupby(["cik","d"]).tail(1).sort_values("d")   # the main share class
SH=pd.read_csv("shares.csv",names=["cik","k","end","filed","v"]); SH["filed"]=pd.to_datetime(SH.filed); SH["v"]=pd.to_numeric(SH.v,errors="coerce"); SH=SH[(SH.k=="sh")&(SH.v>0)].sort_values("filed")
P=P.sort_values("t"); P["tk"]=P.t-pd.Timedelta(days=11)
def asof(left,right,on_l,on_r,cols,tol,suffix=""):
    r=right[["cik",on_r]+cols].rename(columns={c:c+suffix for c in cols}).sort_values(on_r)
    return pd.merge_asof(left.sort_values(on_l),r,left_on=on_l,right_on=on_r,by="cik",tolerance=pd.Timedelta(days=tol)).drop(columns=[on_r])
P=asof(P,S,"tk","d",["short","adv","dtc"],40)
for back,sf in((91,"_3"),(365,"_12")):
    P["tb"]=P.tk-pd.Timedelta(days=back); P=asof(P,S,"tb","d",["short"],40,sf)
P=asof(P,SH.rename(columns={"v":"shs"}),"t","filed",["shs"],500)
P["si"]=(P.short/P.shs).where(lambda x:x<1.5); P["d_si3"]=(P.short-P.short_3)/P.shs; P["d_si12"]=(P.short-P.short_12)/P.shs; P["dtc"]=P.dtc.where(P.dtc<200)
# ---- fund marks on debt (known once filed)
M=pd.read_csv(R+"debt_marks.csv.gz"); M["f"]=pd.to_datetime(M.first_filed.astype(str),errors="coerce"); M=M.dropna(subset=["f"])
M["bad"]=M.n_default+M.n_arrears; 
W=M.groupby(["cik","ym"]).agg(f=("f","max"),p_bond=("p_med",lambda x:x[M.loc[x.index,"cat"]=="DBT"].min()),p_loan=("p_med",lambda x:x[M.loc[x.index,"cat"]=="LON"].min()),p_low=("p_med","min"),p_min=("p_min","min"),funds=("funds","sum"),n=("n","sum"),bad=("bad","sum"),pik=("n_pik","sum"),l3=("n_level3","sum"),face=("face","sum")).reset_index()
W["bad_sh"]=W.bad/W.n; W=W[W.n>=2]
P=asof(P,W,"t","f",["p_bond","p_loan","p_low","p_min","funds","bad_sh","pik","face"],200)
P["tb"]=P.t-pd.Timedelta(days=182); P=asof(P,W,"tb","f",["p_low"],200,"_6"); P["d_p"]=P.p_low-P.p_low_6
P["held"]=P.face/P.debt.where(P.debt>0)
P.to_pickle("P_sd.pkl")
print("coverage by year: short interest, debt marks"); print(P.groupby(P.t.dt.year)[["si","p_low"]].agg(lambda x:x.notna().mean()).round(2).T.to_string())
print(P[P.t.dt.year>=2020].groupby("phase")[["si","dtc","p_bond","p_loan","p_low","p_min","d_p","bad_sh"]].median().round(3).to_string())
def auc(y,x):
    ok=x.notna()&y.notna(); return roc_auc_score(y[ok],x[ok]) if ok.sum()>50 and 0<y[ok].sum()<ok.sum() else np.nan
def boot(V,a,b,n=300):
    idx=list(V.reset_index(drop=True).groupby("cik").indices.values()); rng=np.random.default_rng(1); y=V.y.values; A=V[a].values; B=V[b].values; o=[]
    for _ in range(n):
        i=np.concatenate([idx[j] for j in rng.integers(0,len(idx),len(idx))])
        if 0<y[i].sum()<len(i): o.append(roc_auc_score(y[i],B[i])-roc_auc_score(y[i],A[i]))
    return np.percentile(o,[2.5,97.5])
def cap(y,s,f=.1):
    k=s.rank(ascending=False,method="first")<=max(1,int(len(s)*f)); return y[k].sum()/y.sum()
for m,nm in(("H_S+","healthy gets worse"),("S_D+","strained gets worse"),("D_R+","distressed to restructuring/court"),("R_C","restructuring to court"),("ANY_C","anyone to court")):
    V=pd.read_pickle(f"pw_{m}_12.pkl")[["cik","t","y","yr","filings+price|gb"]].rename(columns={"filings+price|gb":"base"}).merge(P.drop(columns=["phase"]),on=["cik","t"],how="left")
    print("\n==",nm)
    for lab,feats,sgn,lo in(("short interest",["si","dtc","d_si3","d_si12"],1,2018),("debt marks",["p_low","p_bond","p_loan","p_min","d_p","bad_sh","held"],-1,2020)):
        D=V[V.yr>=lo]
        k=D[feats[0]].notna(); print(" %s: %d rows %d events; have it %.2f; rate with %.3f without %.3f"%(lab,len(D),D.y.sum(),k.mean(),D.y[k].mean(),D.y[~k].mean()))
        for f in feats:
            E=D[D[f].notna()].copy()
            if len(E)<200 or E.y.sum()<15: print("   %-7s too few"%f); continue
            s=(1 if f in("si","dtc","d_si3","d_si12","bad_sh") else -1)
            rb=E.groupby("t").base.rank(pct=True); rf=E.groupby("t")[f].rank(pct=True)*s; E["b"]=rb; E["c"]=rb+.5*rf
            ci=boot(E,"b","c"); print("   %-7s n=%5d ev=%4d alone %.3f | base %.3f -> with it %.3f (gain CI %+.3f to %+.3f) | top tenth %.2f -> %.2f"%(f,len(E),E.y.sum(),auc(E.y,E[f]*s),auc(E.y,E.b),auc(E.y,E.c),ci[0],ci[1],cap(E.y,E.b),cap(E.y,E.c)))
    if m=="S_D+":
        D=V[(V.yr>=2020)&V.p_low.notna()]; print(D.groupby(pd.cut(D.p_low,[0,60,80,90,95,99,200])).agg(n=("y","size"),cos=("cik","nunique"),rate=("y","mean")).round(3).to_string())
        D=V[(V.yr>=2018)&V.si.notna()]; print(D.groupby(pd.qcut(D.si,5)).agg(n=("y","size"),rate=("y","mean")).round(3).to_string())
# ---- returns: short interest and rebounds/squeezes
T=pd.read_pickle("ret.pkl").merge(P[["cik","t","si","dtc","d_si3","p_low","d_p"]],on=["cik","t"],how="left"); T["y"]=T.t.dt.year
U=T[(T.px>=1)&T.r12.notna()&T.si.notna()]
def st(d): return "n=%d cos=%d | 3m mean %.3f | 12m median %.3f mean %.3f minus S&P %.3f | halved %.2f doubled %.2f peaked 2x %.2f"%(len(d),d.cik.nunique(),d.r3.mean(),d.r12.median(),d.r12.mean(),(d.r12-d.m12).mean(),(d.r12<-.5).mean(),(d.r12>1).mean(),(d.mx12>1).mean())
for nm,S_ in(("healthy",U[U.phase==0]),("strained+",U[U.phase.isin([1,2,3])]),("strained+ down 50%",U[U.phase.isin([1,2,3])&(U.mom<-.5)]),("strained+ down 50% ex2020",U[U.phase.isin([1,2,3])&(U.mom<-.5)&(U.y!=2020)])):
    print("\n"+nm+" by short interest (share of shares)")
    for lo,hi in((0,.02),(.02,.05),(.05,.10),(.10,.20),(.20,2)): print("  %4.0f%%-%3.0f%%"%(lo*100,hi*100),st(S_[(S_.si>=lo)&(S_.si<hi)]))
Q=T[(T.px>=1)&T.r3.notna()&T.si.notna()]
for nm,S_ in(("healthy",Q[Q.phase==0]),("strained+",Q[Q.phase.isin([1,2,3])]),("strained+ px>=5",Q[Q.phase.isin([1,2,3])&(Q.px>=5)])):
    S_=S_.copy(); S_["q"]=S_.groupby("t").si.rank(pct=True); hi=S_[S_.q>.8].groupby("t").r3.mean(); lo=S_[S_.q<=.2].groupby("t").r3.mean(); s=(lo-hi).dropna(); mk=(S_.groupby("t").m3.first()-hi).dropna()
    print("%s: least-shorted minus most-shorted fifth %.1f%%/yr t=%.2f; S&P minus most-shorted %.1f%%/yr t=%.2f (q=%d, n/q %.0f)"%(nm,s.mean()*400,s.mean()/s.std()*np.sqrt(len(s)),mk.mean()*400,mk.mean()/mk.std()*np.sqrt(len(mk)),len(s),S_[S_.q>.8].groupby("t").size().mean()))
U=T[(T.px>=1)&T.r12.notna()&T.p_low.notna()]
print("\nstock return after debt marks, strained+"); S_=U[U.phase.isin([1,2,3])]
for lo,hi in((0,70),(70,90),(90,97),(97,200)): print("  mark %3d-%3d"%(lo,hi),"n=%d cos=%d 12m median %.3f mean %.3f halved %.2f doubled %.2f"%(lambda d:(len(d),d.cik.nunique(),d.r12.median(),d.r12.mean(),(d.r12<-.5).mean(),(d.r12>1).mean()))(S_[(S_.p_low>=lo)&(S_.p_low<hi)]))
