"""Debt maturity schedule from XBRL, point-in-time: latest schedule FILED by t, aged to t."""
import json,gzip,os,pandas as pd,numpy as np
from multiprocessing import Pool
B=[("LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths",0,1),("LongTermDebtMaturitiesRepaymentsOfPrincipalRemainderOfFiscalYear",None,None),
   ("LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo",1,2),("LongTermDebtMaturitiesRepaymentsOfPrincipalInYearThree",2,3),
   ("LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFour",3,4),("LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFive",4,5),
   ("LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive",5,8)]
def one(f):
    c=int(f.split(".")[0])
    try: G=json.load(gzip.open("facts/"+f)).get("facts",{}).get("us-gaap",{})
    except Exception: return []
    S={}  # (end,filed)->{bucket:val}; keep the first filing of each balance date
    for i,(t,a,b) in enumerate(B):
        for o in G.get(t,{}).get("units",{}).get("USD",[]):
            if o.get("val") is None or o.get("start"): continue
            S.setdefault(o["end"],{}).setdefault(i,(o["filed"],float(o["val"]),o.get("fp"),o.get("form")))
    out=[]
    for end,d in S.items():
        filed=min(v[0] for v in d.values()); fp=next(iter(d.values()))[2]
        v={i:x[1] for i,x in d.items() if x[0]<=filed or True}
        out.append((c,end,filed,fp,*[v.get(i,np.nan) for i in range(7)]))
    return out
if __name__=="__main__":
    fs=sorted(os.listdir("facts"))
    with Pool(2) as p: R=[x for r in p.imap_unordered(one,fs,chunksize=50) for x in r]
    M=pd.DataFrame(R,columns=["cik","end","filed","fp","y1","rem","y2","y3","y4","y5","y6"]); M["end"]=pd.to_datetime(M.end); M["filed"]=pd.to_datetime(M.filed)
    M.to_pickle("matsched.pkl"); print(len(M),M.cik.nunique(),M.notna().mean().round(2).to_dict()); print(M.fp.value_counts().to_dict())
