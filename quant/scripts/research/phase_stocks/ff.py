exec(open("test.py").read())
from multiprocessing import Pool
A=pd.read_pickle("adj.pkl"); G={c:g.set_index("mi").n for c,g in A.groupby("cik")}
F=pd.read_pickle("pf.pkl"); PR=["px","m12","m6","m3","m1","dd","vol","vol3","mlev","dtd","mcap"]
o=[]
for r in F[["cik","t"]].itertuples(index=False):
    g=G[r.cik]; m=r.t.year*12+r.t.month-1; a=g.loc[m-11:m]; b=g.loc[m-2:m]; o.append((a.sum()/252 if len(a)>=10 else np.nan,b.sum()/63 if len(b)==3 else np.nan))
F["ff12"],F["ff3"]=zip(*o); F["d_ff"]=F.ff3-F.ff12; F[["cik","t","ff12","ff3","d_ff"]].to_pickle("ff.pkl")
FF=["ff12","ff3","d_ff"]; P=P.merge(F[["cik","t"]+PR+FF],on=["cik","t"],how="left")
for k in PR+FF: P["p_"+k]=P.groupby("t")[k].rank(pct=True)
def job(m):
    W=None
    for nm,fs in(("filings+price",list(ALL)+PR),("+fails",list(ALL)+PR+FF),("fails only",FF)):
        d=walk(m,12,fs,"gb")[["cik","t","y","s","yr","px"]].rename(columns={"s":nm}); W=d if W is None else W.join(d[[nm]])
    V=W[W.px.notna()]; ci=boot(V,"y",["filings+price","+fails"],n=150,diff=("+fails","filings+price"))
    return "%s priced n=%d ev=%d: filings+price %.3f, +fails %.3f (diff CI %.3f to %.3f), fails only %.3f; top tenth %.2f vs %.2f"%(m,len(V),V.y.sum(),auc(V.y.values,V["filings+price"].values),auc(V.y.values,V["+fails"].values),*ci["diff"],auc(V.y.values,V["fails only"].values),lift(V.y.values,V["filings+price"].values)[1],lift(V.y.values,V["+fails"].values)[1])
if __name__=="__main__":
    with Pool(4) as p:
        for s in p.imap_unordered(job,MOVES): print(s,flush=True)
