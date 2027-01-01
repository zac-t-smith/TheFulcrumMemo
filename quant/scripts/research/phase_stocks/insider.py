"""Insider-trade features known at each quarter-end (by filing month), then tests."""
exec(open("/home/user/fulcrummemo/quant/scripts/research/phase/phase_lib.py").read())
import sys
I=pd.read_csv("/home/user/fulcrummemo/quant/research/phase_stocks/insider.csv.gz")
I["mi"]=(I.ym//100)*12+I.ym%100-1; I["ins"]=I.role.isin(["O","D"])
print(len(I),I.cik.nunique(),I.groupby(["code","role"]).usd.agg(["size","sum"]).round(0).to_string())
def piv(sel,val,name): return I[sel].groupby(["cik","mi"])[val].sum().rename(name)
M=pd.concat([piv((I.code=="P")&I.ins,"usd","b_usd"),piv((I.code=="P")&I.ins,"owners","b_n"),piv((I.code=="S")&I.ins,"usd","s_usd"),piv((I.code=="S")&I.ins,"owners","s_n"),
             piv((I.code=="P")&~I.ins,"usd","tb_usd"),piv((I.code=="S")&~I.ins,"usd","ts_usd"),piv((I.code=="P")&(I.role=="O"),"owners","ob_n")],axis=1).fillna(0).reset_index()
G={c:g.set_index("mi").drop(columns="cik").sort_index() for c,g in M.groupby("cik")}
F=pd.read_pickle("pf.pkl")[["cik","t","mcap","px"]]; P=P.merge(F,on=["cik","t"],how="left",validate="1:1")
cols=["b_usd","b_n","s_usd","s_n","tb_usd","ts_usd","ob_n"]; Z=np.zeros((len(P),2*len(cols)))
for i,(c,t) in enumerate(zip(P.cik.values,P.t)):
    g=G.get(c)
    if g is None: continue
    m=t.year*12+t.month-1
    Z[i,:len(cols)]=g.loc[m-5:m].sum().values; Z[i,len(cols):]=g.loc[m-11:m].sum().values
for j,k in enumerate(cols): P["i6_"+k]=Z[:,j]; P["i12_"+k]=Z[:,len(cols)+j]
mc=P.mcap.where(P.mcap>1e6)
P["i_net6"]=(P.i6_b_usd-P.i6_s_usd)/(P.i6_b_usd+P.i6_s_usd).replace(0,np.nan); P["i_net6"]=P.i_net6.fillna(0)
P["i_net12"]=((P.i12_b_usd-P.i12_s_usd)/(P.i12_b_usd+P.i12_s_usd).replace(0,np.nan)).fillna(0)
P["i_sell_mc"]=P.i12_s_usd/mc; P["i_buy_mc"]=P.i12_b_usd/mc; P["i_tsell_mc"]=P.i12_ts_usd/mc
P["i_cluster"]=(P.i6_b_n>=3).astype(float); P["i_anybuy"]=(P.i6_b_n>=1).astype(float); P["i_nosell"]=(P.i12_s_n==0).astype(float)
INS=["i6_b_n","i12_b_n","i6_s_n","i12_s_n","i6_b_usd","i12_s_usd","i_net6","i_net12","i_sell_mc","i_buy_mc","i_tsell_mc","i6_ob_n","i12_tb_usd","i12_ts_usd"]
for k in INS: P["p_"+k]=P.groupby("t")[k].rank(pct=True)
P.to_pickle("P_ins.pkl")
PR=[k for k in PRICE]
from multiprocessing import Pool
def job(m):
    o=[]; r,y=label(m,12); D=P[r&(P.yr>=2013)].copy(); D["y"]=y[D.index]
    o.append("%s n=%d events=%d base %.3f"%(m,len(D),D.y.sum(),D.y.mean()))
    for k in ["i6_b_n","i12_s_n","i_net12","i_sell_mc","i_buy_mc","i12_tb_usd","i12_ts_usd"]: o.append("   %-11s auc %.3f"%(k,auc(D.y.values,D[k].values)))
    for lab,c in(("3+ insiders bought, 6m",D.i_cluster==1),("any insider bought, 6m",D.i_anybuy==1),("an officer bought, 6m",D.i6_ob_n>=1),("insiders sold, 12m",D.i12_s_n>=1),("3+ insiders sold, 12m",D.i12_s_n>=3),("10% holder sold, 12m",D.i12_ts_usd>0),("10% holder bought, 12m",D.i12_tb_usd>0)):
        o.append("   flag %-24s on %.3f firms %d rate on %.3f off %.3f"%(lab,c.mean(),D.cik[c].nunique(),D.y[c].mean(),D.y[~c].mean()))
    W=None
    for nm,fs in(("base",list(ALL)+PR),("+insider",list(ALL)+PR+INS)):
        d=walk(m,12,fs,"gb")[["cik","t","y","s","yr"]].rename(columns={"s":nm}); W=d if W is None else W.join(d[[nm]])
    ci=boot(W,"y",["base","+insider"],n=150,diff=("+insider","base"))
    o.append("   OOS n=%d ev=%d: filings+price %.3f, +insider %.3f, diff CI [%.3f, %.3f]; top tenth catches %.2f vs %.2f"%(len(W),W.y.sum(),auc(W.y.values,W["base"].values),auc(W.y.values,W["+insider"].values),*ci["diff"],lift(W.y.values,W["base"].values)[1],lift(W.y.values,W["+insider"].values)[1]))
    return "\n".join(o)
if __name__=="__main__":
    with Pool(4) as p:
        for s in p.imap(job,MOVES): print(s,flush=True)
    # returns and rebounds
    R=pd.read_pickle("ret.pkl").merge(P[["cik","t","i_cluster","i_anybuy","i6_b_n","i6_ob_n","i12_s_n","i6_b_usd","i_net6"]],on=["cik","t"],how="left"); R["y"]=R.t.dt.year
    U=R[(R.px>=1)&R.r12.notna()]
    def st(d): return "n=%d cos=%d | 3m mean %.3f | 12m median %.3f mean %.3f minus S&P %.3f | halved %.2f doubled %.2f"%(len(d),d.cik.nunique(),d.r3.mean(),d.r12.median(),d.r12.mean(),(d.r12-d.m12).mean(),(d.r12<-.5).mean(),(d.r12>1).mean())
    for nm,S in(("healthy",U[U.phase==0]),("strained",U[U.phase==1]),("distressed+restructuring",U[U.phase.isin([2,3])]),("phase1-3 & down 50%+",U[U.phase.isin([1,2,3])&(U.mom<-.5)]),("phase1-3 & down 50%+ ex2020",U[U.phase.isin([1,2,3])&(U.mom<-.5)&(U.y!=2020)])):
        print("\n"+nm)
        for l,c in(("no insider buying",S.i6_b_n==0),("1-2 insiders bought",S.i6_b_n.between(1,2)),("3+ insiders bought",S.i6_b_n>=3),("an officer bought",S.i6_ob_n>=1),("bought $250k+",S.i6_b_usd>=250e3),("3+ sold, none bought",(S.i12_s_n>=3)&(S.i6_b_n==0))): print("  %-22s"%l,st(S[c]))
    # quarterly long-short: cluster-buy vs none, within strained+ (3m holds)
    Q=R[(R.px>=1)&R.r3.notna()&(R.y>=2015)]
    for nm,S in(("healthy",Q[Q.phase==0]),("strained+",Q[Q.phase.isin([1,2,3])]),("strained+ down 50%",Q[Q.phase.isin([1,2,3])&(Q.mom<-.5)])):
        for l,c in(("3+ buyers",S.i6_b_n>=3),("any buyer",S.i6_b_n>=1)):
            a=S[c].groupby("t").r3.mean(); b=S[S.i6_b_n==0].groupby("t").r3.mean(); n=S[c].groupby("t").size(); s=(a-b).dropna(); m=(a-S.groupby("t").m3.first()).dropna()
            print("%s %s: n/q %.0f, buy minus no-buy %.1f%%/yr t=%.2f | buy minus S&P %.1f%%/yr t=%.2f (q=%d)"%(nm,l,n.mean(),s.mean()*400,s.mean()/s.std()*np.sqrt(len(s)),m.mean()*400,m.mean()/m.std()*np.sqrt(len(m)),len(s)))
