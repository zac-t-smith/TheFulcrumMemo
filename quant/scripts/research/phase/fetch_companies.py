"""Step 2. Filing history and XBRL facts for each non-financial filer with $100m+ liabilities. Resumable.
Run from the work folder (see README.md)."""
# subs (all pages) then companyfacts for non-financial filers; resumable
import json,os,gzip,sys,net,zlib
from concurrent.futures import ThreadPoolExecutor
mx=json.load(open("universe.json"))
def big(m):
    L,A=m.get("Liabilities",0),m.get("LiabilitiesAndStockholdersEquity",0); return L>=100e6 or (L==0 and A>=100e6)
ciks=[int(c) for c,m in mx.items() if big(m)]
def excl(s):
    s=int(s) if s else None
    return s is not None and (6000<=s<=6499 or s in(6798,6770,6726,6189))
def one(c):
    p=f"subs/{c}.json.gz"
    if os.path.exists(p): j=json.load(gzip.open(p))
    else:
        b=net.get(f"https://data.sec.gov/submissions/CIK{c:010d}.json")
        if b is None: return "nosub"
        s=json.loads(b); j={k:s.get(k) for k in("cik","name","sic","tickers","formerNames","entityType")}
        if not excl(s.get("sic")):
            rows=[]
            pages=[s["filings"]["recent"]]
            for f in s["filings"]["files"]:
                if f["filingTo"]>="2009-06-01": pages.append(json.loads(net.get("https://data.sec.gov/submissions/"+f["name"])))
            for r in pages:
                for f,d,rp,it,a in zip(r["form"],r["filingDate"],r["reportDate"],r["items"],r["accessionNumber"]):
                    if f not in("3","4","5","3/A","4/A","5/A","144","424B2","FWP"): rows.append([f,d,rp,it,a])
            j["rows"]=rows
        with gzip.open(p,"wt") as g: json.dump(j,g)
    if excl(j["sic"]): return "excl"
    p=f"facts/{c}.json.gz"
    if not os.path.exists(p):
        b=net.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c:010d}.json")
        open(p+".t","wb").write(gzip.compress(b or b"{}",3)); os.rename(p+".t",p)
    return "ok"
from collections import Counter
n=Counter()
with ThreadPoolExecutor(14) as p:
    for i,r in enumerate(p.map(one,ciks)):
        n[r]+=1
        if i%250==0: print(i,len(ciks),dict(n),flush=True)
print("DONE",dict(n))
