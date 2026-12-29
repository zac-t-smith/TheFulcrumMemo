"""Step 10. Transition rates, calibration, lead times, and today's ranks (kept out of the repo).
Run from the work folder (see README.md)."""
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"phase_lib.py")).read())
import json
N={0:"Healthy",1:"Strained",2:"Distressed",3:"Restructuring",4:"Court"}
# transitions: worst state reached by exact 12m-later quarter
g=P.groupby("cik"); f=g[["t","phase"]].shift(-4); ok=((f.t-P.t).dt.days.between(355,376))
d=P.nC<=365
to=np.where(d,4,np.where(ok,f.phase,9)); M=P[(P.left>=365)&(P.phase<4)&(P.yr>=2013)]
to=pd.Series(to,index=P.index)[M.index]
T=pd.crosstab(M.phase,to,normalize="index").round(4)*100; print(T.round(1)); print(M.groupby("phase").agg(rows=("cik","size"),firms=("cik","nunique")))
sk=M.assign(c12=M.nC<=365).groupby("phase").c12.mean(); print((sk*100).round(2))
M24=P[(P.left>=730)&(P.phase<4)&(P.yr>=2013)]; print((M24.assign(c=M24.nC<=730).groupby("phase").c.mean()*100).round(2))
# where bankrupt firms stood before filing
C=P[(P.nC.notna())&(P.phase<4)]; print("phase at last quarter-ends before court, by months out")
for a,b in((0,92),(275,366),(640,731)):
    x=C[(C.nC>a)&(C.nC<=b)].drop_duplicates("cik",keep="last"); print(b,len(x),(x.phase.value_counts(normalize=True).sort_index()*100).round(0).to_dict())
cal={}
for m in MOVES:
    w=walk(m,12,list(ALL),"gb"); w["q"]=pd.qcut(w.s.rank(method="first"),10,labels=False)
    c=w.groupby("q").agg(p=("s","mean"),a=("y","mean")); cal[m]=c.values.tolist(); print(m,"cal pred/actual top3",(c.tail(3)*100).round(1).values.tolist(),"bottom half",round(100*w[w.q<5].y.mean(),2), "bottom half share events",round(w[w.q<5].y.sum()/w.y.sum(),3))
    # company-level: flagged (top 10% of that quarter) before event & lead
    w["top"]=w.groupby("t").s.rank(pct=True)>.9; e=w[w.y==1]
    nd={"H>S+":None,"S>D+":["nD","nR","nC"],"D>R+":["nR","nC"],"R>C":["nC"],"ANY>C":["nC"]}[m]
    if nd:
        ld=P.loc[e.index,nd].min(axis=1); z=e.assign(ld=ld,ev=(e.t+pd.to_timedelta(ld,"D")).dt.date); q=z.groupby(["cik","ev"]).agg(hit=("top","max")); L=z[z.top].groupby(["cik","ev"]).ld.max()
        print("   events",len(q),"flagged in 12m before",round(q.hit.mean(),3),"median first-flag lead days",L.median())
json.dump(cal,open("cal.json","w"))
# live
day=P.t.max(); out=[]
for m,ph,nxt_ in(("H>S+",0,"Strained or worse"),("S>D+",1,"Distressed or worse"),("D>R+",2,"Restructuring or court"),("R>C",3,"Court")):
    r,y=label(m,12); D=P[r&(P.yr>=2012)]; X=lambda Q:pd.DataFrame({f:(Q["p_"+f] if "p_"+f in Q else np.log1p(Q[f])) for f in ALL})
    H=HistGradientBoostingClassifier(max_depth=3,learning_rate=.05,max_iter=150,min_samples_leaf=60,l2_regularization=5,random_state=0).fit(X(D),y[D.index])
    L=P[(P.t==day)&(P.phase==ph)].copy(); L["next_phase"]=nxt_; L["prob_12m"]=H.predict_proba(X(L))[:,1]; L["avg"]=y[D.index].mean(); out.append(L)
L=pd.concat(out); L["phase_name"]=L.phase.map(N); L["rank_in_phase"]=L.groupby("phase").prob_12m.rank(ascending=False,method="first").astype(int)
L.to_pickle("live.pkl"); print(L.phase_name.value_counts())
for ph in(1,2,3): print(L[L.phase==ph].sort_values("rank_in_phase")[["name","debt","prob_12m","cov","lev","runway","s_i301","s_gc","days_rep"]].head(14).to_string())
