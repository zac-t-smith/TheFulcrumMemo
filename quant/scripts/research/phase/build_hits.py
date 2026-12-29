"""Step 5. Filings to read, limited to companies in the panel at the time. Writes hits.csv.gz for text_check.py.
Run from the work folder (see README.md)."""
import json,gzip,csv,glob,os
mx=json.load(open("universe.json")); subs={}
for f in glob.glob("subs/*.gz"):
    j=json.load(gzip.open(f))
    if "rows" in j: subs[int(j["cik"])]=j
seen=set();out=[]
for s,q,i,ciks,d,form,ft,items,pe in json.load(open("efts_hits.json")):
    if s in("cro","rxadv","stratalt"): continue
    c=[int(x) for x in ciks if int(x) in subs]
    if not c: continue
    ad,doc=i.split(":",1)
    main=ft==form
    if s in("gc","covrel","forbQ") and not main and not (s=="gc" and (ft or"").startswith("EX-13")): continue
    if not main and not(s in("rsa","missed") and (ft or"").startswith("EX-99")): continue
    u=f"https://www.sec.gov/Archives/edgar/data/{c[0]}/{ad.replace('-','')}/{doc}"
    if (s,u) in seen: continue
    seen.add((s,u)); out.append([s,"|".join(map(str,c)),d,form,ft,u])
for c,j in subs.items():
    for f,d,rp,it,a in j["rows"]:
        if f in("8-K","8-K/A") and "2.04" in it and d>="2011" and "2.01" not in it and "5.01" not in it:
            out.append(["i204",str(c),d,f,f,f"https://www.sec.gov/Archives/edgar/data/{c}/{a.replace('-','')}/{a}.txt"])
import pandas as pd,bisect
P=pd.read_pickle("panel.pkl"); D={c:sorted(pd.to_datetime(g.t).map(pd.Timestamp.toordinal)) for c,g in P.groupby("cik")}
def near(c,d):
    L=D.get(int(c),[]); t=pd.Timestamp(d).toordinal(); i=bisect.bisect_left(L,t-200); return i<len(L) and L[i]<=t+470
out=[r for r in out if any(near(c,r[2]) for c in r[1].split("|"))]
from collections import Counter; print(len(subs),Counter(r[0] for r in out),len(out))
fh=gzip.open(str(__import__("pathlib").Path(__file__).resolve().parents[3]/"research/phase_backtest/hits.csv.gz"),"wt",newline=""); w=csv.writer(fh); w.writerow(["signal","cik","filed","form","file_type","url"]); w.writerows(sorted(out))

fh.close()
