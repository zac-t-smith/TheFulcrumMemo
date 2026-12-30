"""Company-quarter panel, point-in-time (facts used only once FILED)."""
import json,gzip,os,sys,math,csv,bisect
from datetime import date,timedelta
from multiprocessing import Pool
T=dict(
 assets=["Assets"],ac=["AssetsCurrent"],lc=["LiabilitiesCurrent"],liab=["Liabilities"],lse=["LiabilitiesAndStockholdersEquity"],
 eq=["StockholdersEquity","StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],re=["RetainedEarningsAccumulatedDeficit"],
 cash=["CashAndCashEquivalentsAtCarryingValue","CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents","Cash","CashCashEquivalentsAndShortTermInvestments"],
 ltd=["LongTermDebt","LongTermDebtAndCapitalLeaseObligations","DebtAndCapitalLeaseObligations","DebtLongtermAndShorttermCombinedAmount"],
 ltdn=["LongTermDebtNoncurrent","LongTermDebtAndCapitalLeaseObligationsNoncurrent"],
 ltdc=["LongTermDebtCurrent","LongTermDebtAndCapitalLeaseObligationsCurrent","DebtCurrent"],
 st=["ShortTermBorrowings","CommercialPaper","LinesOfCreditCurrent"],
 i1=["SeniorNotes"],i2=["ConvertibleNotesPayable"],i3=["SecuredDebt"],i4=["NotesPayable"],i5=["DebtInstrumentCarryingAmount"],
 rev_=["LineOfCredit","LongTermLineOfCredit"],m1=["LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths"],m2=["LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo"],
 ap=["AccountsPayableCurrent","AccountsPayableTradeCurrent"],inv=["InventoryNet"],
 avail=["LineOfCreditFacilityRemainingBorrowingCapacity"],
 ebit=["OperatingIncomeLoss"],pre=["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest","IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"],
 rev=["Revenues","RevenueFromContractWithCustomerExcludingAssessedTax","SalesRevenueNet","RevenueFromContractWithCustomerIncludingAssessedTax"],cost=["CostsAndExpenses"],
 int=["InterestExpense","InterestAndDebtExpense","InterestExpenseNonoperating","InterestExpenseDebt","InterestExpenseDebtExcludingAmortization","InterestPaidNet","InterestPaid"],
 ipaid=["InterestPaidNet","InterestPaid"],
 da=["DepreciationDepletionAndAmortization","DepreciationAmortizationAndAccretionNet","DepreciationAndAmortization","Depreciation"],
 cfo=["NetCashProvidedByUsedInOperatingActivities","NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
 capex=["PaymentsToAcquirePropertyPlantAndEquipment","PaymentsToAcquireProductiveAssets"],ni=["NetIncomeLoss","ProfitLoss"],
 imp=["AssetImpairmentCharges","GoodwillImpairmentLoss","ImpairmentOfLongLivedAssetsHeldForUse"])
FLOW={"ebit","pre","rev","cost","int","ipaid","da","cfo","capex","ni","imp"}
O=lambda s:date.fromisoformat(s).toordinal()
QE=[date(y,m,d).toordinal() for y in range(2011,2027) for m,d in((3,31),(6,30),(9,30),(12,31))][:-1]+[date(2026,12,28).toordinal()]
def load(facts):
    out={}
    for k,tags in T.items():
        m={}  # (start,end)->[(filed,val)]
        seen=set()
        for t in tags:
            new={}
            for tx in("us-gaap","ifrs-full"):
                for o in facts.get(tx,{}).get(t,{}).get("units",{}).get("USD",[]):
                    p=(O(o["start"]) if o.get("start") else None,O(o["end"]))
                    if p in seen or o["val"] is None: continue
                    new.setdefault(p,[]).append((O(o["filed"]),float(o["val"])))
            m.update(new); seen|=set(new)
        L=[]
        for (s,e),v in m.items():
            v.sort(); last=None
            for f,x in v:
                if x!=last: L.append((f,s,e,x)); last=x
        L.sort(key=lambda r:r[0]); out[k]=L
    fl=[]
    for o in facts.get("dei",{}).get("EntityPublicFloat",{}).get("units",{}).get("USD",[]): fl.append((O(o["filed"]),None,O(o["end"]),float(o["val"])))
    out["float"]=sorted(fl); return out
class St:
    fl=None
    def __init__(s,L,flow): s.L=L;s.i=0;s.flow=flow;s.best=None;s.d={}
    def adv(s,t):
        L=s.L
        while s.i<len(L) and L[s.i][0]<=t:
            f,a,e,x=L[s.i]; s.i+=1
            if s.flow:
                if a is not None: s.d[(a,e)]=x
            elif s.best is None or e>=s.best[0]: s.best=(e,x)
    def val(s,t):
        if not s.flow: return s.best[1] if s.best and t-s.best[0]<=(640 if s.L is s.fl else 460) else None
        return s.ttm(t)[0]
    def ttm(s,t):
        """latest FY + this year's YTD - last year's same YTD; returns (ttm, fy only, end)"""
        fy=None
        for (a,e),x in s.d.items():
            if 345<=e-a<=385 and t-e<=460 and (fy is None or e>fy[1]): fy=(a,e,x)
        if fy is None: 
            q=sorted(((e,x) for (a,e),x in s.d.items() if 75<=e-a<=105 and t-e<=460),reverse=True)
            u=[]
            for e,x in q:
                if not u or u[-1][0]-e>75: u.append((e,x))
            if len(u)>=4 and u[0][0]-u[3][0]<=300: return sum(x for _,x in u[:4]),None,u[0][0]
            return None,None,None
        a0,e0,v=fy; y=None
        for (a,e),x in s.d.items():
            if abs(a-e0)<=12 and 60<=e-a<=300 and (y is None or e>y[1]): y=(a,e,x)
        if y:
            for (a,e),x in s.d.items():
                if abs(a-a0)<=12 and abs((e-a)-(y[1]-y[0]))<=10: return v+y[2]-x,v,y[1]
        return v,v,e0
def div(a,b): return None if a is None or b is None or b==0 else a/b
def z(x): return x or 0.0
PER=("10-K","10-Q","10-KT","10-K/A","10-Q/A","20-F")
def feats(S,t):
    g={k:s.val(t) for k,s in S.items()}
    r={}
    liab=g["liab"]
    if liab is None and g["lse"] is not None and g["eq"] is not None: liab=g["lse"]-g["eq"]
    inst=sum(z(g[k]) for k in("i1","i2","i3","i4","i5")); c=[]
    if z(g["ltd"])>0: c.append(g["ltd"])
    if g["ltdn"] is not None or g["ltdc"] is not None: c.append(z(g["ltdn"])+z(g["ltdc"]))
    if inst>0 and not c: c.append(inst)
    elif inst>0 and inst<=z(liab): c.append(inst)
    debt=(max(c) if c else None)
    if g["st"] is not None: debt=z(debt)+g["st"]
    if debt is not None and liab is not None and debt>1.05*liab: debt=liab
    def fl(fy):
        v={k:(S[k].ttm(t)[1] if fy else g[k]) for k in("ebit","pre","rev","cost","int","da","cfo","capex")}
        e=v["ebit"]
        if e is None and v["pre"] is not None and v["int"] is not None: e=v["pre"]+v["int"]
        if e is None and v["rev"] is not None and v["cost"] is not None: e=v["rev"]-v["cost"]
        return v,e,(e+v["da"] if e is not None and v["da"] is not None else None)
    def ratios(v,e,eb,sfx):
        i=v["int"]; r["cov"+sfx]=div(e,i) if i and i>0 else None
        nd=z(debt)-z(g["cash"]); r["lev"+sfx]=None if debt is None or eb is None else (0. if nd<=0 else (nd/eb if eb>0 else 999.)); 
        a=g["assets"]; r["z"+sfx]=None
        if a and liab and None not in(g["ac"],g["lc"],g["re"],e,g["eq"]): r["z"+sfx]=6.56*(g["ac"]-g["lc"])/a+3.26*g["re"]/a+6.72*e/a+1.05*g["eq"]/liab
    v,e,eb=fl(False); ratios(v,e,eb,""); v2,e2,eb2=fl(True); ratios(v2,e2,eb2,"_fy")
    a=g["assets"]; fcf=None if v["cfo"] is None else v["cfo"]-abs(z(v["capex"]))
    r.update(assets=a,liab=liab,debt=debt,cash=g["cash"],rev=v["rev"],ebit=e,ebitda=eb,intr=v["int"],
      runway=(None if fcf is None or g["cash"] is None else (999. if fcf>=0 else min(999.,g["cash"]/(-fcf/12)))),
      curr=div(g["ac"],g["lc"]),eq_a=div(g["eq"],a),debt_a=div(debt,a),cash_a=div(g["cash"],a),ebitda_a=div(eb,a),fcf_debt=div(fcf,debt) if debt else None,
      cur_share=min(1.,(z(g["ltdc"])+z(g["st"]))/debt) if debt and (g["ltdc"] is not None or g["st"] is not None) else None,
      mat=(None if g["m1"] is None and g["m2"] is None else min(99.,(z(g["m1"])+z(g["m2"]))/max(1e6,z(g["cash"])+max(0,z(fcf))))),
      cashint=min(3.,div(S["ipaid"].ttm(t)[0],v["int"])) if v["int"] and v["int"]>1e6 and S["ipaid"].ttm(t)[0] is not None else None,
      revolver=g["rev_"],float_debt=(min(50.,g["float"]/debt) if g["float"] is not None and debt else None),flt=g["float"],
      imp_a=div(abs(g["imp"]),a) if g["imp"] is not None else None,ap_rev=div(g["ap"],v["rev"]) if v["rev"] and v["rev"]>0 else None,avail_debt=div(g["avail"],debt) if debt else None)
    return r
def one(p):
    c=int(os.path.basename(p).split(".")[0])
    try: facts=json.load(gzip.open(p)).get("facts",{}); s=json.load(gzip.open(f"subs/{c}.json.gz"))
    except Exception as x: return []
    L=load(facts); St.fl=L["float"]; S={k:St(v,k in FLOW) for k,v in L.items()}
    per=sorted(O(r[1]) for r in s["rows"] if r[0] in PER); out=[];H={}
    for t in QE:
        for x in S.values(): x.adv(t)
        i=bisect.bisect_right(per,t)
        if i==0 or t-per[i-1]>270: continue
        r=feats(S,t); H[t]=r
        if not(z(r["liab"])>=100e6 or z(r["debt"])>=100e6): continue
        o=H.get(QE[QE.index(t)-4]) if QE.index(t)>=4 else None
        d=lambda k,s=1: None if not o or r[k] is None or o[k] is None else r[k]-o[k]
        r["d_ebitda_a"]=d("ebitda_a"); r["d_debt_a"]=d("debt_a"); r["d_cash_a"]=d("cash_a"); r["d_z"]=d("z"); r["d_eq_a"]=d("eq_a"); r["d_ap_rev"]=d("ap_rev")
        r["d_rev"]=(r["rev"]/o["rev"]-1) if o and o["rev"] and o["rev"]>0 and r["rev"] is not None else None
        r["d_float"]=(r["flt"]/o["flt"]-1) if o and o["flt"] and r["flt"] is not None else None
        r["revdraw"]=None if not o or r["revolver"] is None or o["revolver"] is None else float(r["revolver"]-o["revolver"]>=1e7 and r["revolver"]>=1.25*max(1,o["revolver"]))
        r.update(cik=c,t=date.fromordinal(t).isoformat(),sic=s["sic"],name=s["name"],days_rep=t-per[i-1]); out.append(r)
    return out
if __name__=="__main__":
    import glob,pandas as pd
    fs=sorted(glob.glob("facts/*.gz")); 
    if len(sys.argv)>1: fs=fs[:int(sys.argv[1])]
    with Pool(4) as p: rows=[r for x in p.imap_unordered(one,fs,8) for r in x]
    d=pd.DataFrame(rows); d.to_pickle("panel.pkl"); print(len(d),d.cik.nunique()); print(d.notna().mean().round(2).to_string())
