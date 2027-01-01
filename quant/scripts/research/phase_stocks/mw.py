exec(open("test.py").read())
import sys
from multiprocessing import Pool
F=pd.read_pickle("matf.pkl"); MT=["due12_sh","due24_sh","due36_sh","due12_liq","due24_liq","gap12","gap24","wall","d_due12_sh","d_due24_sh"]
P=P.merge(F[["cik","t"]+MT],on=["cik","t"],how="left")
for k in MT: P["p_"+k]=P.groupby("t")[k].rank(pct=True)
def job(m):
    h=12; o=[]; r,y=label(m,h); D=P[r&(P.yr>=2013)].copy(); D["y"]=y[D.index]
    o.append("%s n=%d with schedule %.2f events %d base %.3f (with sched %.3f, without %.3f)"%(m,len(D),D.due12_sh.notna().mean(),D.y.sum(),D.y.mean(),D.y[D.due12_sh.notna()].mean(),D.y[D.due12_sh.isna()].mean()))
    for k in MT+["mat","cur_share","runway"]:
        x=D[k]; ok=x.notna(); e=(D.yr<=2019)
        o.append("   %-11s auc %.3f early %.3f late %.3f n=%d"%(k,auc(D.y.values,x.values),auc(D.y[e].values,x[e].values),auc(D.y[~e].values,x[~e].values),ok.sum()))
    for lab,c in(("due in 12m > cash+credit line+FCF",D.gap12>0),("due in 24m > cash+line+2yr FCF",D.gap24>0),(">30% of debt due in 12m",D.due12_sh>.3),(">50% due in 24m",D.due24_sh>.5)):
        k=D.due12_sh.notna(); o.append("   flag %-34s on %.2f firms %d rate on %.3f off %.3f"%(lab,c[k].mean(),D.cik[k&c].nunique(),D.y[k&c].mean(),D.y[k&~c].mean()))
    W=None
    for nm,fs in(("filings",list(ALL)),("filings+due",list(ALL)+MT)):
        d=walk(m,h,fs,"gb")[["cik","t","y","s","yr","due12_sh"]].rename(columns={"s":nm}); W=d if W is None else W.join(d[[nm]])
    for sub,V in(("all",W),("has schedule",W[W.due12_sh.notna()])):
        ci=boot(V,"y",["filings","filings+due"],n=150,diff=("filings+due","filings"))
        o.append("   OOS %s n=%d ev=%d: filings %.3f, +due dates %.3f, diff CI [%.3f, %.3f]; top tenth catches %.2f vs %.2f"%(sub,len(V),V.y.sum(),auc(V.y.values,V["filings"].values),auc(V.y.values,V["filings+due"].values),*ci["diff"],lift(V.y.values,V["filings"].values)[1],lift(V.y.values,V["filings+due"].values)[1]))
    return "\n".join(o)
if __name__=="__main__":
    with Pool(4) as p:
        for s in p.imap(job,MOVES): print(s,flush=True)
