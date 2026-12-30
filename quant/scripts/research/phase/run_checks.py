"""Step 9. Stress tests, including shuffled companies.
Run from the work folder (see README.md)."""
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"phase_lib.py")).read())
from multiprocessing import Pool
BASE=P
def go(a):
    global P
    m,k=a; P=BASE.copy(); r,y=label(m,12)
    if k=="no2020": P=P[~P.yr.isin([2019,2020])]
    if k=="first":   # companies with no earlier event of the target level or worse on record
        import json,bisect
        ev=json.load(open("events.json")); ks={"S>D+":("gc","covrel","forb","rsa","missed","default","t3","court"),"D>R+":("forb","rsa","missed","default","t3","court"),"R>C":("court",),"ANY>C":("court",),"H>S+":("gc","covrel","forb","rsa","missed","default","t3","court")}[m]
        f={int(c):min([v[0] for q,v in e.items() if q in ks] or [9**9]) for c,e in ev.items()}
        P=P[[f.get(c,9**9)>t.toordinal() for c,t in zip(P.cik,P.t)]]
    if k=="debt250": P=P[P.debt>=250e6]
    if k=="listed": P=P[P.flt>0]
    if k=="nobio": P=P[~P.sic.isin([2834,2836,8731,2835])]
    if k=="shuffle":
        rng=np.random.default_rng(0); q=P.cik.unique(); mp=dict(zip(q,rng.permutation(q)))
        # give each company another company's features
        X=P.set_index(["cik","t"]); 
        fc=[c for c in P if c.startswith(("p_","s_"))]+["revdraw"]
        o=P[["cik","t"]].assign(cik=P.cik.map(mp)).merge(P[["cik","t"]+fc],on=["cik","t"],how="left"); o.index=P.index
        P=P.copy(); P[fc]=o[fc]; P[[c for c in fc if c.startswith("s_")]]=P[[c for c in fc if c.startswith("s_")]].fillna(0)
    d=walk(m,12,list(ALL),"gb"); d["b"]=d.base3_fy
    l,c=lift(d.y.values,d.s.values); return m,k,len(d),int(d.cik[d.y==1].nunique()),auc(d.y.values,d.s.values),l,c,auc(d.y.values,d.b.values)
J=[(m,k) for k in("full","no2020","first","debt250","listed","nobio","shuffle") for m in MOVES]
with Pool(4) as p:
    for r in p.imap(go,J): print("%-6s %-8s n %d evf %d auc %.3f lift %.2f cap %.2f radar %.3f"%r,flush=True)
