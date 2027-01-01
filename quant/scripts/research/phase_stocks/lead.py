import pandas as pd,numpy as np
pd.set_option("display.width",250)
W=pd.read_pickle("pw_ANY_C_12.pkl"); P=pd.read_pickle("rows.pkl")[["cik","t","nC","phase","name"]]
W=W.merge(P,on=["cik","t"],how="left")
for sub,V in(("all companies",W),("companies with a price",W[W.px.notna()])):
    V=V.copy(); print("\n",sub,len(V),"court filers",V.cik[V.nC.notna()&(V.nC<1200)].nunique())
    for c in("filings|gb","price only|gb","filings+price|gb"): V["r_"+c]=V.groupby("t")[c].rank(pct=True,ascending=False)
    V["mb"]=np.ceil(V.nC/91.3)*3   # months before court, quarter buckets
    for top in(.05,.10):
        rows=[]
        for mb in(3,6,9,12,18,24,36):
            d=V[V.mb==mb]; rows.append(dict(months_before=mb,filers=d.cik.nunique(),filings=(d["r_filings|gb"]<=top).mean(),price=(d["r_price only|gb"]<=top).mean(),both=(d["r_filings+price|gb"]<=top).mean(),phase_healthy=(d.phase==0).mean()))
        print("top %.0f%% list"%(top*100)); print(pd.DataFrame(rows).round(2).to_string(index=False))
    # first flag lead (top 5%), among filers with >=8 quarters of history before court
    f=V[V.nC.notna()&(V.nC<1100)]
    for c in("filings|gb","filings+price|gb"):
        g=f[f["r_"+c]<=.05].groupby("cik").nC.max()/30.44; n=f.cik.nunique(); print(c,"ever flagged %.2f, median first-flag lead %.1f months, 25th-75th %.1f-%.1f"%(len(g)/n,g.median(),g.quantile(.25),g.quantile(.75)))
    # precision: of names on the top-5% list, share in court within 12m / 24m
    for c in("filings|gb","filings+price|gb"):
        d=V[V["r_"+c]<=.05]; print(c,"top 5%% list: court within 12m %.3f, list size per quarter %.0f"%(d.y.mean(),d.groupby("t").size().mean()))
