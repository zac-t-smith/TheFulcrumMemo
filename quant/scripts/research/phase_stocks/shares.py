import gzip,json,glob,os,csv
from multiprocessing import Pool
W={int(x) for x in open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"../../../research/phase_stocks/ciks.txt")).read().split()}
def f(p):
    c=int(os.path.basename(p).split(".")[0])
    if c not in W: return []
    try: F=json.load(gzip.open(p)).get("facts",{})
    except Exception: return []
    o=[]
    for u in F.get("dei",{}).get("EntityCommonStockSharesOutstanding",{}).get("units",{}).values():
        d={}
        for r in u: d.setdefault((r["end"],r["filed"]),0); d[(r["end"],r["filed"])]=max(d[(r["end"],r["filed"])],r["val"])
        o+=[(c,"sh",e,fl,v) for (e,fl),v in d.items()]
    for t in("StockholdersEquityNoteStockSplitConversionRatio1","StockholdersEquityReverseStockSplit"):
        for u in F.get("us-gaap",{}).get(t,{}).get("units",{}).values():
            o+=[(c,"sp",r["end"],r["filed"],r["val"]) for r in u]
    return o
if __name__=="__main__":
    with Pool(4) as p: R=[x for y in p.imap_unordered(f,glob.glob("facts/*.gz"),32) for x in y]
    csv.writer(open("shares.csv","w")).writerows(R); print(len(R),len({r[0] for r in R}),sum(r[1]=="sp" for r in R))
