exec(open("test.py").read())
import json,sys
from multiprocessing import Pool
F=pd.read_pickle("pf.pkl"); PR=["px","m12","m6","m3","m1","dd","vol","vol3","mlev","dtd","mcap"]
P=P.merge(F[["cik","t"]+PR],on=["cik","t"],how="left")
for k in PR: P["p_"+k]=P.groupby("t")[k].rank(pct=True)
SETS={"filings":list(ALL),"price only":PR,"filings+price":list(ALL)+PR,"filings+3":list(ALL)+["m12","vol","dd"]}
def job(a):
    m,h=a; W=None
    for nm,fs in SETS.items():
        for kd in("gb",):
            d=walk(m,h,fs,kd)[["cik","t","y","s","yr","px"]].rename(columns={"s":nm+"|"+kd})
            W=d if W is None else W.join(d[[nm+"|"+kd]])
    W.to_pickle(f"pw_{m.replace('>','_')}_{h}.pkl"); o=[]
    for sub,V in(("all rows",W),("priced rows",W[W.px.notna()])):
        ci=boot(V,"y",["filings|gb","filings+price|gb"],n=150,diff=("filings+price|gb","filings|gb"))
        o.append("%s %s h=%d n=%d firms=%d events=%d evfirms=%d base %.3f | diff CI [%.3f, %.3f]"%(m,sub,h,len(V),V.cik.nunique(),V.y.sum(),V.cik[V.y==1].nunique(),V.y.mean(),*ci["diff"]))
        for c in [c for c in W if "|" in c]:
            by=np.mean([auc(g.y.values,g[c].values) for _,g in V.groupby("yr") if g.y.sum()>=5]); e=V.yr<=2019
            o.append("   %-18s auc %.3f  2015-19 %.3f  2020-25 %.3f  by-year %.3f  top-tenth catches %.2f  top-fifth %.2f"%(c,auc(V.y.values,V[c].values),auc(V.y[e].values,V[c][e].values),auc(V.y[~e].values,V[c][~e].values),by,lift(V.y.values,V[c].values)[1],lift(V.y.values,V[c].values,.2)[1]))
    return "\n".join(o)
if __name__=="__main__":
    h=int(sys.argv[1])
    with Pool(4) as p:
        for s in p.imap_unordered(job,[(m,h) for m in MOVES]): print(s,flush=True)
