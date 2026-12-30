"""Step 1. Every filer that ever tagged liabilities, from XBRL frames.
Run from the work folder (see README.md)."""
import json,net
from concurrent.futures import ThreadPoolExecutor
mx={}
def f(a):
    y,q,t=a; b=net.get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{t}/USD/CY{y}Q{q}I.json")
    return t,[(d["cik"],d["val"],d["entityName"]) for d in json.loads(b)["data"]] if b else []
jobs=[(y,q,t) for y in range(2010,2027) for q in (1,2,3,4) for t in("Liabilities","LiabilitiesAndStockholdersEquity")]
with ThreadPoolExecutor(8) as p:
    for t,d in p.map(f,jobs):
        for c,v,n in d:
            m=mx.setdefault(c,{"name":n}); m[t]=max(m.get(t,0),v)
json.dump(mx,open("universe.json","w"))
L=lambda m:m.get("Liabilities",0); A=lambda m:m.get("LiabilitiesAndStockholdersEquity",0)
for x in(50e6,100e6,250e6): print(x,sum(L(m)>=x or (L(m)==0 and A(m)>=x) for m in mx.values()),len(mx))
