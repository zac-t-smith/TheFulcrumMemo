# where price and filings disagree: who is right?
import pandas as pd,numpy as np
pd.set_option("display.width",250)
for m,nm in(("H_S+","healthy -> worse"),("S_D+","strained -> worse")):
    W=pd.read_pickle(f"pw_{m}_12.pkl"); W=W[W.px.notna()].copy()
    W["qf"]=W.groupby("t")["filings|gb"].rank(pct=True); W["qp"]=W.groupby("t")["price only|gb"].rank(pct=True)
    W["F"]=pd.cut(W.qf,[0,.5,.8,.9,1],labels=["filings: safest half","50-80","80-90","riskiest tenth"]); W["Pp"]=pd.cut(W.qp,[0,.5,.8,.9,1],labels=["price: safest half","50-80","80-90","riskiest tenth"])
    print("\n",nm,"base %.3f"%W.y.mean()); print(W.pivot_table(index="F",columns="Pp",values="y",aggfunc="mean").round(3).to_string()); print(W.pivot_table(index="F",columns="Pp",values="y",aggfunc="size").to_string())
