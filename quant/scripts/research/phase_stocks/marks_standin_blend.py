import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"marks_standin.py")).read().split('BASE=list(ALL)')[0])
def bt(V,a,b,n=400):
    V=V.reset_index(drop=True); ks=list(V.groupby("cik").indices.values()); rng=np.random.default_rng(1); y=V.y.values; o=[]
    for _ in range(n):
        i=np.concatenate([ks[j] for j in rng.integers(0,len(ks),len(ks))])
        if 0<y[i].sum()<len(i): o.append(roc_auc_score(y[i],V[b].values[i])-roc_auc_score(y[i],V[a].values[i]))
    return np.percentile(o,[2.5,97.5])
X=P[["spr","spr_f","mark","s_max"]]
for m in MOVES:
    W=pd.read_pickle("st_"+m.replace(">","_")+".pkl")[["cik","t","y","yr","now","m12"]].join(X); print(m)
    for lab,V in(("no stock price",W[(W.yr>=2020)&W.m12.isna()]),("priced",W[(W.yr>=2020)&W.m12.notna()])):
        for f,fl in(("spr","spread, data-set timing"),("spr_f","spread, filing-date timing"),("mark","raw mark, data-set timing")):
            S=V[V[f].notna()].copy()
            if S.y.sum()<12: print("   %-14s %-28s too few (%d rows, %d events)"%(lab,fl,len(S),S.y.sum())); continue
            rb=S.groupby("t")["now"].rank(pct=True); rs=S.groupby("t")[f].rank(pct=True)*(-1 if f=="mark" else 1); S["b"]=rb
            for w in(.5,1):
                S["c"]=rb+w*rs; ci=bt(S,"b","c")
                print("   %-14s %-28s w=%.1f n=%5d cos=%4d ev=%3d | alone %.3f | %.3f -> %.3f CI [%+.3f,%+.3f] | top tenth %.2f -> %.2f"%(lab,fl,w,len(S),S.cik.nunique(),S.y.sum(),auc(S.y.values,(rs).values),auc(S.y.values,S.b.values),auc(S.y.values,S.c.values),ci[0],ci[1],lift(S.y.values,S.b.values)[1],lift(S.y.values,S.c.values)[1]))
