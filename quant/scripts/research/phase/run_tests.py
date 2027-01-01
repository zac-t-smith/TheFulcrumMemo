"""Step 8. Every signal and model on every phase move at 6, 12 and 24 months.
Run from the work folder (see README.md)."""
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"phase_lib.py")).read())
import json,sys
from multiprocessing import Pool
SETS={"ratios":list(RAT),"ratios+changes":list(RAT)+list(CHG),"+float":list(RAT)+list(CHG)+list(MKT),"filings only":list(FIL)+list(EVT),"all":list(ALL)}
# The live rank is this set (filings plus three price measures), so it is tested wherever pf.pkl is present.
HAS_PRICE=all("p_"+k in P for k in PRICE)
if HAS_PRICE: SETS["all+price"]=list(ALL)+list(PRICE)
def job(a):
    m,h=a; out={}
    r,y=label(m,h); D0=P[r&(P.yr>=2013)].copy(); D0["y"]=y[D0.index]
    out["n"]=dict(rows=len(D0),firms=int(D0.cik.nunique()),events=int(D0.y.sum()),evfirms=int(D0.cik[D0.y==1].nunique()),base=float(D0.y.mean()))
    if h==12:
        U=[]
        for f,sg in ALL.items():
            x=(D0["p_"+f] if "p_"+f in D0 else D0[f]).astype(float); yy=D0.y.values; e=(D0.yr<=2018).values
            row=dict(sig=f,auc=auc(yy,x.values),early=auc(yy[e],x.values[e]),late=auc(yy[~e],x.values[~e]),cov=float(x.notna().mean()))
            if f.startswith("s_") or f=="revdraw":
                on=(D0[f]>0).values; row.update(on=float(on.mean()),firms_on=int(D0.cik[on].nunique()),rate_on=float(yy[on].mean()),rate_off=float(yy[~on].mean()))
            else: l,c=lift(yy,x.values); row.update(lift10=l)
            U.append(row)
        ds=D0[["cik","y"]].copy(); 
        for f in ALL: ds[f]=(D0["p_"+f] if "p_"+f in D0 else D0[f]).astype(float)
        ci=boot(ds,"y",list(ALL),n=40 if len(ds)>50000 else 100)
        for u in U: u["lo"],u["hi"]=map(float,ci[u["sig"]])
        out["uni"]=U
    W=None
    for nm,fs in SETS.items():
        for kd in("lr","gb"):
            d=walk(m,h,fs,kd)[["cik","t","y","s","base3","base3_fy","yr"]].rename(columns={"s":nm+"|"+kd})
            W=d if W is None else W.join(d[[nm+"|"+kd]])
    W["ens"]=(W.groupby("yr")["all|lr"].rank(pct=True)+W.groupby("yr")["all|gb"].rank(pct=True))/2
    cols=[c for c in W if c not in("cik","t","y","yr")]
    big=P.loc[W.index,"debt"]>=250e6
    KEY=["base3_fy","base3","ratios|gb","filings only|gb","all|gb"]+(["all+price|gb"] if HAS_PRICE else [])
    ci=boot(W,"y",KEY,n=60 if len(W)>50000 else 200,diff=("all|gb","base3_fy")); ci2=boot(W,"y",["all|gb","ratios|gb"],n=60 if len(W)>50000 else 200,diff=("all|gb","ratios|gb"))
    for c in cols: ci.setdefault(c,[np.nan,np.nan])
    out["oos"]=dict(n=len(W),ev=int(W.y.sum()),evf=int(W.cik[W.y==1].nunique()),base=float(W.y.mean()),diff=list(map(float,ci["diff"])),diff_vs_ratios=list(map(float,ci2["diff"])))
    out["mod"]=[dict(m=c,auc=auc(W.y.values,W[c].values),lo=float(ci[c][0]),hi=float(ci[c][1]),lift=lift(W.y.values,W[c].values)[0],cap=lift(W.y.values,W[c].values)[1],cap20=lift(W.y.values,W[c].values,.2)[1],big=auc(W.y[big].values,W[c][big].values),byyr=float(np.mean([auc(g.y.values,g[c].values) for _,g in W.groupby("yr") if g.y.sum()>=5]))) for c in cols]
    W.to_pickle(f"w_{m.replace('>','_')}_{h}.pkl"); return m,h,out
if __name__=="__main__":
    J=[(m,h) for h in(12,6,24) for m in MOVES]
    with Pool(4) as p: R={f"{m}|{h}":o for m,h,o in p.imap_unordered(job,J)}
    json.dump(R,open("results.json","w"),indent=0)
    for h in(6,12,24):
        for m in MOVES:
            o=R[f"{m}|{h}"]; print("\n",m,h,o["n"],"OOS",o["oos"])
            for x in o["mod"]: print("  %-20s auc %.3f [%.3f %.3f] lift %.2f cap10 %.2f cap20 %.2f big %.3f byyr %.3f"%tuple(x[k] for k in("m","auc","lo","hi","lift","cap","cap20","big","byyr")))
