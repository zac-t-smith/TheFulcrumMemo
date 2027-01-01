"""Does what a late-filing notice says matter? Wording kinds vs (1) when the report arrives, (2) the next phase move."""
exec(open("../phase/phase_lib.py").read())
import re,glob,gzip,json
from multiprocessing import Pool
T=pd.read_csv("../../../research/nt_wording/nt_text.csv.gz"); T=T[T.how=="ok"].copy(); T["d"]=pd.to_datetime(T.filed); tl=T.text.str.lower()
K={"aud":r"audit|independent registered|independent accountant|accounting firm|review by|\bauditors?\b",
   "nodate":r"as soon as (reasonably )?(practicable|possible)",
   "effort":r"best efforts|reasonable efforts|diligently",
   "event":r"restat|investigation|material weakness|going concern|bankruptcy|chapter 11|impairment|non-reliance|forbearance|default|covenant|refinanc",
   "deal":r"acquisition|merger|spin-off|business combination|divestiture",
   "xbrl":r"xbrl|edgar|filing agent|financial printer|edgariz",
   "staff":r"limited (staff|personnel|resources)|turnover|resign|departure of|new (chief financial|cfo|controller)"}
for k,p in K.items(): T[k]=tl.str.contains(p,regex=True)
T["plain"]=~T[list(K)].any(axis=1); T["long"]=T.text.str.len()>=1500; KS=list(K)+["plain","long"]
if __name__=="__main__": print(len(T),"notices; share by kind:",{k:round(T[k].mean(),2) for k in KS})
# ---- (1) when the report arrives
S={}
for p in glob.glob("subs/*.gz"):
    j=json.loads(gzip.open(p).read())
    if "rows" in j: S[int(j["cik"])]=[(r[0],r[1],r[2]) for r in j["rows"] if r[0] in("10-K","10-Q","10-KT","10-QT")]
def lag(r):
    base=r.form[3:]; c=[x for x in S.get(r.cik,[]) if x[0].startswith(base) and x[1]>=r.filed and (not isinstance(r.period,str) or not x[2] or x[2]==r.period)]
    return (pd.Timestamp(min(x[1] for x in c))-r.d).days if c else np.nan
T["lag"]=[lag(r) for r in T.itertuples()]
T["ext"]=np.where(T.form=="NT 10-K",15,5)+2  # two days of slack for weekends
A=T[(T.d<="2026-11-15")].copy(); A["on"]=A.lag<=A.ext; A["in30"]=A.lag<=30; A["in90"]=A.lag<=90
def boot_diff(A,k,y,n=400):
    rng=np.random.default_rng(1); g=list(A.groupby("cik").indices.values()); a=A[k].values; v=A[y].values.astype(float); o=[]
    for _ in range(n):
        i=np.concatenate([g[j] for j in rng.integers(0,len(g),len(g))]); o.append(v[i][a[i]].mean()-v[i][~a[i]].mean())
    return np.percentile(o,[2.5,97.5])
if __name__=="__main__":
    print("\n(1) report arrival, %d notices 2012-2026, %d companies: on time %.2f, within 30 days %.2f, within 90 days %.2f"%(len(A),A.cik.nunique(),A.on.mean(),A.in30.mean(),A.in90.mean()))
    for k in KS:
        a,b=A[A[k]],A[~A[k]]; c1=boot_diff(A,k,"on"); c2=boot_diff(A,k,"in30")
        print("   %-7s n=%4d | on time %.2f vs %.2f (diff CI %+.2f,%+.2f) | within 30d %.2f vs %.2f (%+.2f,%+.2f) | within 90d %.2f vs %.2f"%(k,len(a),a.on.mean(),b.on.mean(),c1[0],c1[1],a.in30.mean(),b.in30.mean(),c2[0],c2[1],a.in90.mean(),b.in90.mean()))
    e=A.d.dt.year<=2019
    for k in("aud","nodate","event"): print("   %-7s within 30d, 2012-19: %.2f vs %.2f | 2020-26: %.2f vs %.2f"%(k,A[e&A[k]].in30.mean(),A[e&~A[k]].in30.mean(),A[~e&A[k]].in30.mean(),A[~e&~A[k]].in30.mean()))
# ---- (2) phase moves: counts by kind in the 365 days before each quarter-end
P=P.reset_index(drop=True); P["rid"]=P.index
L=P[["rid","cik","t"]].merge(T[["cik","d"]+KS],on="cik"); L=L[(L.d<=L.t)&(L.d>L.t-pd.Timedelta(days=365))]
C=L.groupby("rid")[KS].sum().add_prefix("s_nt_"); C["s_ntx"]=L.groupby("rid").size()
P=P.join(C,on="rid"); 
for c in C.columns: P[c]=P[c].fillna(0)
NEW=["s_nt_"+k for k in KS]
BASE=list(ALL)+[k for k in PRICE if "p_"+k in P]
def job(m):
    a=walk(m,12,BASE,"gb")[["cik","t","y","s","yr"]].rename(columns={"s":"now"}); b=walk(m,12,BASE+NEW,"gb")[["s"]].rename(columns={"s":"split"})
    c=walk(m,12,BASE+["s_nt_aud","s_nt_nodate","s_nt_event"],"gb")[["s"]].rename(columns={"s":"three"})
    W=a.join(b).join(c).join(P[NEW+["s_ntx","s_nt"]]); o=[m]
    V=W[W.s_ntx>0]
    o.append("  rows with a notice in the last 12 months: %d, companies %d, events %d, rate %.3f (no notice: %.3f)"%(len(V),V.cik.nunique(),V.y.sum(),V.y.mean(),W[W.s_ntx==0].y.mean()))
    for k in KS:
        x=V["s_nt_"+k]>0
        if x.sum()<30 or (~x).sum()<30: continue
        rng=np.random.default_rng(1); g=list(V.reset_index(drop=True).groupby("cik").indices.values()); xv=x.values; yv=V.y.values.astype(float); d=[]
        for _ in range(300):
            i=np.concatenate([g[j] for j in rng.integers(0,len(g),len(g))]); d.append(yv[i][xv[i]].mean()-yv[i][~xv[i]].mean())
        ci=np.percentile(d,[2.5,97.5])
        # same comparison among rows the current model scores alike: rate within top-half / bottom-half of the current score
        hi=V.now>=V.now.median()
        o.append("     %-7s rows %4d: rate %.3f vs %.3f without (diff CI %+.3f,%+.3f) | in riskier half by current score %.3f vs %.3f | safer half %.3f vs %.3f"%(k,x.sum(),V.y[x].mean(),V.y[~x].mean(),ci[0],ci[1],V.y[x&hi].mean(),V.y[~x&hi].mean(),V.y[x&~hi].mean(),V.y[~x&~hi].mean()))
    for lab,U in(("all rows",W),("rows with a notice",V)):
        if U.y.sum()<15: continue
        for c in("split","three"):
            ci=boot(U,"y",["now",c],n=200,diff=(c,"now"))["diff"]
            o.append("  %-18s %-6s AUC %.3f -> %.3f gain CI [%+.3f,%+.3f] top tenth %.2f -> %.2f"%(lab,c,auc(U.y.values,U["now"].values),auc(U.y.values,U[c].values),ci[0],ci[1],lift(U.y.values,U["now"].values)[1],lift(U.y.values,U[c].values)[1]))
    return "\n".join(o)
if __name__=="__main__":
    print("\n(2) phase moves within 12 months")
    with Pool(4) as p:
        for s in p.imap_unordered(job,MOVES): print(s,flush=True)
