"""Rate-adjusted fund marks (spread over Treasuries) as a stand-in for the stock price: walk-forward refit."""
exec(open("../phase/phase_lib.py").read())
import sys
from multiprocessing import Pool
M=pd.read_csv("../../../research/phase_stocks/debt_marks.csv.gz"); M=M[(M.cat=="ALL")&(M.n>=2)].copy()
for k in("first_filed","last_filed"): M[k]=pd.to_datetime(M[k].astype(str),errors="coerce")
M=M.dropna(subset=["last_filed"])
# strict: the weekly job reads the SEC's quarterly data-set files, which come out after the filing quarter ends
M["strict"]=M.last_filed+pd.offsets.QuarterEnd(0)+pd.Timedelta(days=60)
def asof(P,on,cols,sfx,tol):
    r=M[["cik",on]+cols].rename(columns={c:c+sfx for c in cols}).sort_values(on)
    return pd.merge_asof(P.sort_values("t"),r,left_on="t",right_on=on,by="cik",tolerance=pd.Timedelta(days=tol)).drop(columns=[on])
i0=P.index.name; P=P.reset_index(drop=True)
P=asof(P,"last_filed",["s_med","s_max","p_med"],"_f",200); P=asof(P,"strict",["s_med","s_max","p_med"],"",330)
P=P.sort_values(["cik","t"]).reset_index(drop=True)
un=P.m12.isna()
P["spr"]=P.s_med; P["sprx"]=P.s_max; P["mark"]=P.p_med; P["spr_f"]=P.s_med_f; P["spr_u"]=P.s_med.where(un)
for k in("spr","sprx","mark","spr_f","spr_u"): P["p_"+k]=P.groupby("t")[k].rank(pct=True)
if __name__=="__main__":
    print("2020+: rows %d, no stock price %d, of those with a spread (strict) %d, (by filing date) %d"%((P.yr>=2020).sum(),(un&(P.yr>=2020)).sum(),(un&(P.yr>=2020)&P.spr.notna()).sum(),(un&(P.yr>=2020)&P.spr_f.notna()).sum()))
BASE=list(ALL)+list(PRICE)
SETS={"now":BASE,"+spread":BASE+["spr"],"+spread, unpriced only":BASE+["spr_u"],"+spread+worst":BASE+["spr","sprx"],"+raw mark":BASE+["mark"],"+spread by filing date":BASE+["spr_f"]}
def job(m):
    W=None
    for nm,fs in SETS.items():
        d=walk(m,12,fs,"gb")[["cik","t","y","s","yr"]].rename(columns={"s":nm}); W=d if W is None else W.join(d[[nm]])
    W=W.join(P[["m12","spr","spr_f"]]); W.to_pickle("st_"+m.replace(">","_")+".pkl"); o=[m]
    for lab,V in(("all rows 2021+",W[W.yr>=2021]),("priced 2021+",W[(W.yr>=2021)&W.m12.notna()]),("no stock price 2021+",W[(W.yr>=2021)&W.m12.isna()]),("no price, has spread 2021+",W[(W.yr>=2021)&W.m12.isna()&W.spr.notna()])):
        if V.y.sum()<10: o.append("  %-26s too few (%d rows, %d events)"%(lab,len(V),V.y.sum())); continue
        o.append("  %-26s n=%6d cos=%4d ev=%4d"%(lab,len(V),V.cik.nunique(),V.y.sum()))
        for c in list(SETS)[1:]:
            ci=boot(V,"y",["now",c],n=200,diff=(c,"now"))["diff"]
            o.append("     %-24s %.3f -> %.3f  gain CI [%+.3f, %+.3f]  top tenth %.2f -> %.2f"%(c,auc(V.y.values,V["now"].values),auc(V.y.values,V[c].values),ci[0],ci[1],lift(V.y.values,V["now"].values)[1],lift(V.y.values,V[c].values)[1]))
    return "\n".join(o)
if __name__=="__main__":
    with Pool(4) as p:
        for s in p.imap_unordered(job,MOVES): print(s,flush=True)
