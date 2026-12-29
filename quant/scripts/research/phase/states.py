"""Attach dated events and phases to the panel -> rows.pkl"""
import pandas as pd,numpy as np,json,gzip,glob,csv,bisect
R=str(__import__("pathlib").Path(__file__).resolve().parents[3]/"research")+"/"
P=pd.read_pickle("panel.pkl"); P["t"]=pd.to_datetime(P.t); P=P[pd.to_numeric(P.sic,errors="coerce").fillna(0)>0]; # no SIC code = mostly BDCs and funds
P=P.sort_values(["cik","t"]).reset_index(drop=True)
ev={} # cik->type->sorted ordinals
def add(c,k,d): ev.setdefault(int(c),{}).setdefault(k,set()).add(pd.Timestamp(d).toordinal())
deb=set()
for f in("ch11_filings_classified","ch11_recent_classified"):
    for r in csv.DictReader(open(R+f+".csv")):
        if r["registrant_is_debtor"]=="True": add(r["cik"],"court",r["filing_date"])
import sys
if len(sys.argv)>1: CH=[dict(r,cls="yes") for r in csv.DictReader(gzip.open(R+"phase_backtest/hits.csv.gz","rt"))]
else: CH=[r for f in sorted(glob.glob(R+"phase_backtest/checked_*.csv.gz")) for r in csv.DictReader(gzip.open(f,"rt"))]
import re
def keep(r):
    if r["cls"]!="yes" or len(sys.argv)>1: return True
    x=r["snippet"]; s=r["signal"]
    if s in("covrel","forbQ","rsa","forb8k","missed"):
        y=[int(v) for v in re.findall(r"\b(20[012]\d)\b",x)]   # only old dates in the sentence = history, not news
        if y and max(y)<int(r["filed"][:4])-1: return False
    # share lock-ups and merger support agreements are not restructurings
    if s=="rsa" and not re.search(r"restructuring support|plan support",x,re.I):
        if re.search(r"stockholder|shareholder|seller|sponsor|registration rights|merger|underwrit|Tether|offering",x,re.I): return False
        if not re.search(r"transaction support",x,re.I) and not re.search(r"noteholder|creditor|lender|restructur|bondholder",x,re.I): return False
    # the company as the lender, manager or franchisor, not the borrower
    if s in("forbQ","forb8k") and re.search(r"(the company|\bwe) (have |has )?agreed (not|to forbear)|franchis|investment|lending group|as manager|lenders have executed|our (tenant|borrower|customer)",x,re.I): return False
    if s=="rsa" and re.search(r"as manager|in its capacity as",x,re.I): return False
    if s in("missed","i204") and re.search(r"\bshall\b|either identify|\bwould,? ",x): return False
    if s=="covrel" and (not re.search(r"covenant|default|violat|non-?compliance",x,re.I) or re.search(r"investment income|hedg",x,re.I)): return False
    if s=="forbQ" and re.search(r"third.part|Private Company|borrower'?s? (is|was)|tenant",x,re.I): return False
    if s=="missed" and (re.search(r"\bmeans\b|in-kind|PIK Election|insurance proceeds",x) or not re.search(r"(elect\w*|decision|determined|fail\w*|did not|not (to )?(make|pay)|defer\w*).{0,140}(interest|payment|grace)",x,re.I)): return False
    return True
print("dropped by sentence filter",sum(not keep(r) for r in CH)); CH=[r for r in CH if keep(r)]
for r in CH:
    if r["cls"]!="yes": 
        if r["cls"]=="alleviated":
            for c in r["cik"].split("|"): add(c,"gc_allev",r["filed"])
        continue
    if r["signal"]=="gc" and r["form"].endswith("/A"): continue
    k={"i204":"default","forb8k":"forb","forbQ":"forb"}.get(r["signal"],r["signal"])
    for c in r["cik"].split("|"): add(c,k,r["filed"])
IT={"3.01":"i301","4.01":"i401","4.02":"i402","2.05":"i205","2.06":"i206","5.02":"i502","1.02":"i102","1.01":"i101","2.03":"i203","3.02":"i302"}
last={}
for f in glob.glob("subs/*.gz"):
    j=json.load(gzip.open(f))
    if "rows" not in j: continue
    c=int(j["cik"])
    for fm,d,rp,it,a in j["rows"]:
        if d<"2010-01-01": continue
        if fm=="8-K":
            its=set(it.split(","))
            for i,k in IT.items():
                if i in its and not(i=="3.01" and ({"2.01","5.01"}&its)): add(c,k,d)
        elif fm in("NT 10-K","NT 10-Q"): add(c,"nt",d)
        elif fm=="T-3": add(c,"t3",d)
        elif fm in("424B5","424B3"): add(c,"atm",d)
        elif fm.startswith("15-") or fm=="25": add(c,"exit",d)
        elif fm in("SC 13D","SCHEDULE 13D"): add(c,"s13d",d)
        elif fm in("10-K/A","10-Q/A"): add(c,"amend",d)
for s,q,i,ciks,d,form,ft,items,pe in json.load(open("efts_hits.json")):
    if s in("cro","rxadv") and ((ft==form) or (ft or"").startswith("EX-99")):
        for x in ciks: add(x,s,d)
ev={c:{k:sorted(v) for k,v in e.items()} for c,e in ev.items()}
json.dump({str(c):e for c,e in ev.items()},open("events.json","w"))
D=("gc","covrel"); RR=("forb","rsa","missed","default","t3"); 
LOOK=455
def n_in(L,a,b): return bisect.bisect_right(L,b)-bisect.bisect_right(L,a)  # (a,b]
def nxt(e,ks,t):
    m=None
    for k in ks:
        L=e.get(k,()); i=bisect.bisect_right(L,t)
        if i<len(L) and (m is None or L[i]<m): m=L[i]
    return m
SIG=["nt","i301","i401","i402","i205","i206","i502","i102","i101","i203","i302","atm","s13d","amend","cro","rxadv","gc_allev","gc","covrel","forb","rsa","missed","default"]
end=pd.Timestamp("2026-12-28").toordinal()
st=[];rec=[]
P["strained"]=((P["cov"]<1)|(P["lev"]>6))&(P.debt_a>=0.10)
for r in P[["cik","t","strained"]].itertuples(index=False):
    t=r.t.toordinal(); e=ev.get(r.cik,{}); o={}
    c=e.get("court",()); 
    if n_in(c,t-730,t): s=4
    elif any(n_in(e.get(k,()),t-LOOK,t) for k in RR): s=3
    elif any(n_in(e.get(k,()),t-LOOK,t) for k in D): s=2
    else: s=1 if r.strained else 0
    o["phase"]=s
    for k,ks in(("nD",D),("nR",RR),("nC",("court",))): 
        x=nxt(e,ks,t); o[k]=(x-t) if x else np.nan
    o["left"]=end-t; x=nxt(e,("exit",),t); o["nX"]=(x-t) if x else np.nan
    for k in SIG: o["s_"+k]=n_in(e.get(k,()),t-365,t)
    rec.append(o)
P=pd.concat([P,pd.DataFrame(rec)],axis=1)
def fx(s):
    try: return int(s)
    except: return 0
P["sic"]=P.sic.map(fx)
P.to_pickle("rows.pkl")
print(P.phase.value_counts().sort_index()); print(P[P.t.dt.month==12].groupby([P.t.dt.year,"phase"]).size().unstack())
print({k:sum(k in e for e in ev.values()) for k in SIG+["court"]})
