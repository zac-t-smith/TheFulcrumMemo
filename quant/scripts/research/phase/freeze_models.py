"""Step 11. Freeze what the weekly Radar run needs: the four phase models as plain trees, how often
each fifth of a phase moved in the walk-forward tests, and the last two years of dated events.
Writes quant/data/phase_models.json and quant/data/phase_events.csv.
Run from the work folder (see README.md). With pf.pkl there, the models also use the three
price measures. `freeze_models.py models` leaves phase_events.csv alone: use it for a refit
once the weekly run owns that file."""
import os,json,csv,gzip,glob,datetime as dt
HERE=os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(HERE,"phase_lib.py")).read())
from event_rules import keep
Q=os.path.join(HERE,"..","..","..")
day=P.t.max(); F=list(ALL)+[k for k in PRICE if "p_"+k in P]; SIGN={**ALL,**PRICE}
X=lambda D:pd.DataFrame({f:(D["p_"+f] if "p_"+f in D else np.log1p(D[f])) for f in F})
out={"trained_through":day.date().isoformat(),"features":[[f,"rank" if "p_"+f in P else "count",SIGN[f]] for f in F],"moves":{}}
for ph,m in enumerate(MOVES[:4]):
    r,y=label(m,12); D=P[r&(P.yr>=2012)]
    H=HistGradientBoostingClassifier(max_depth=3,learning_rate=.05,max_iter=150,min_samples_leaf=60,l2_regularization=5,random_state=0).fit(X(D),y[D.index])
    trees=[[[1,round(float(n["value"]),7)] if n["is_leaf"] else [0,int(n["feature_idx"]),float(n["num_threshold"]),int(n["missing_go_to_left"]),int(n["left"]),int(n["right"])] for n in it[0].nodes] for it in H._predictors]
    w=walk(m,12,F,"gb"); n=w.groupby("t").s.transform("size"); k=w.groupby("t").s.rank(ascending=False,method="first")
    w["fifth"]=np.ceil(k/n*5).astype(int); g=w.groupby("fifth").y
    out["moves"][str(ph)]={"base":round(float(np.ravel(H._baseline_prediction)[0]),7),"trees":trees,"fifth_rate_pct":[round(100*v,1) for v in g.mean()],
        "all_rate_pct":round(100*w.y.mean(),1),"auc":round(float(auc(w.y,w.s)),2),"auc_filings":round(float(auc(w.y,walk(m,12,list(ALL),"gb").s.reindex(w.index))),2),"auc_ratio_score":round(float(auc(w.y,w.base3_fy)),2),"companies":int(w.cik.nunique()),"rows":len(w)}
    print(m,{a:b for a,b in out["moves"][str(ph)].items() if a!="trees"})
json.dump(out,open(os.path.join(Q,"data/phase_models.json"),"w"),separators=(",",":"))
if "models" in sys.argv: sys.exit()
lo=(day-pd.Timedelta(days=735)).date().isoformat(); rows=set()
K={"i204":"default","forb8k":"forb","forbQ":"forb"}
for f in glob.glob(os.path.join(Q,"research/phase_backtest/checked_*.csv.gz")):
    for r in csv.DictReader(gzip.open(f,"rt")):
        if r["filed"]<lo or r["cls"] not in("yes","alleviated") or not keep(r) or (r["cls"]=="yes" and r["signal"]=="gc" and r["form"].endswith("/A")): continue
        for c in r["cik"].split("|"): rows.add((c,"gc_allev" if r["cls"]=="alleviated" else K.get(r["signal"],r["signal"]),r["filed"],r["form"],r["url"],r["snippet"] if r["cls"]=="yes" else ""))
have=set(P.cik)
for s,q,i,ciks,d,form,ft,items,pe in json.load(open("efts_hits.json")):
    if s in("cro","rxadv") and d>=lo and (ft==form or (ft or"").startswith("EX-99")):
        for x in ciks:
            if int(x) in have: rows.add((str(int(x)),s,d,form,"",""))
with open(os.path.join(Q,"data/phase_events.csv"),"w",newline="") as f:
    w=csv.writer(f,lineterminator="\n"); w.writerow(["cik","signal","filed","form","url","sentence"]); w.writerows(sorted(rows,key=lambda r:(r[2],int(r[0]),r)))
print(len(rows),"events since",lo)
