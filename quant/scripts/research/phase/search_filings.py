"""Step 3. EDGAR full-text searches for distress phrases, 2011 on.
Run from the work folder (see README.md)."""
import json,os,net,urllib.parse,hashlib,sys
from datetime import date,timedelta
from concurrent.futures import ThreadPoolExecutor
U="https://efts.sec.gov/LATEST/search-index?"
Q={ # signal: (forms, [queries])
"gc":("10-K,10-Q",['"substantial doubt about its ability"','"substantial doubt about our ability"','"substantial doubt about the Company\'s ability"','"substantial doubt as to"','"substantial doubt regarding"']),
"forb8k":("8-K",['"forbearance agreement"','"agreed to forbear"','"forbearance period"']),
"rsa":("8-K",['"restructuring support agreement"','"transaction support agreement"','"plan support agreement"','"lock-up agreement" "restructuring"']),
"missed":("8-K",['"elected not to make" "interest payment"','"did not make the" "interest payment"','"elected to defer" "interest payment"','"30-day grace period" "interest payment"','"failure to make" "interest payment" "grace period"','"elected to utilize" "grace period"','"elected to exercise" "grace period"','"not to make the" "interest payment"']),
"covrel":("8-K,10-Q,10-K",['"covenant relief"','"covenant holiday"','"covenant waiver"','"obtained a waiver"','"received a waiver"','"waiver of the financial covenant"']),
"forbQ":("10-K,10-Q",['"forbearance agreement"']),
"cro":("8-K",['"chief restructuring officer"']),
"rxadv":("8-K",['"restructuring advisor"','"alvarez & marsal"','"ftI consulting" "restructuring"','"alixpartners"','"pjt partners"','"houlihan lokey" "restructuring"','"evercore" "restructuring"','"moelis" "restructuring"','"lazard" "restructuring"']),
"stratalt":("8-K",['"strategic alternatives" "indebtedness" "liquidity"']),
}
CACHE="efts"
def page(p):
    h=hashlib.md5(json.dumps(p,sort_keys=True).encode()).hexdigest(); f=f"{CACHE}/{h}.json"
    if os.path.exists(f): return json.load(open(f))
    j=json.loads(net.get(U+urllib.parse.urlencode(p))); hs=j["hits"]
    o={"n":hs["total"]["value"],"rel":hs["total"]["relation"],"h":[[x["_id"],x["_source"].get("ciks"),x["_source"].get("file_date"),x["_source"].get("form"),x["_source"].get("file_type"),x["_source"].get("items"),x["_source"].get("period_ending")] for x in hs["hits"]]}
    json.dump(o,open(f,"w")); return o
def run(a):
    s,forms,q,d0,d1=a; p=dict(q=q,forms=forms,dateRange="custom",startdt=d0.isoformat(),enddt=d1.isoformat())
    o=page(p); out=list(o["h"])
    if o["n"]>=9000 or o["rel"]!="eq":
        m=d0+(d1-d0)//2; return run((s,forms,q,d0,m))+run((s,forms,q,m+timedelta(1),d1))
    while len(out)<o["n"]:
        g=page(dict(p,**{"from":len(out)}))["h"]
        if not g: print("short",a,len(out),o["n"]); break
        out+=g
    return [[s,q]+x for x in out]
if __name__=="__main__":
    jobs=[]
    for s,(f,qs) in Q.items():
        for q in qs:
            for y in range(2011,2027):
                if s in("gc",): jobs+=[(s,f,q,date(y,1,1),date(y,3,31)),(s,f,q,date(y,4,1),date(y,6,30)),(s,f,q,date(y,7,1),date(y,9,30)),(s,f,q,date(y,10,1),date(y,12,31))]
                else: jobs.append((s,f,q,date(y,1,1),date(y,12,31)))
    allr=[];n=0
    with ThreadPoolExecutor(6) as p:
        for r in p.map(run,jobs):
            allr+=r;n+=1
            if n%50==0: print(n,len(jobs),len(allr),flush=True)
    json.dump(allr,open("efts_hits.json","w")); print("DONE",len(allr))
