#!/usr/bin/env python3
"""Phase 0 recon probe (throwaway): show what three EDGAR endpoints really return."""
import json, os, sys, time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

UA = os.environ["SEC_USER_AGENT"]
N = 0
def get(url, raw=False):
    global N
    N += 1
    time.sleep(0.25)
    try:
        with urlopen(Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"}), timeout=60) as r:
            b = r.read()
            print(f"[{r.status}] {url}  ({len(b):,} bytes)")
            return b.decode("latin-1") if raw else json.loads(b)
    except HTTPError as e:
        print(f"[HTTP {e.code}] {url}  {e.read()[:200]!r}")
        return None

print("\n===== 1. DAILY INDEX =====")
j = get("https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/index.json")
if j:
    items = j["directory"]["item"]
    print("entries:", len(items), "| last 6:", [(i["name"], i["last-modified"], i["size"]) for i in items[-6:]])
    forms = sorted(i["name"] for i in items if i["name"].startswith("form.") and i["name"].endswith(".idx"))
    for name in forms[-3:]:
        t = get(f"https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/{name}", raw=True)
        if not t: continue
        lines = t.splitlines()
        print("--- header + first rows of", name)
        print("\n".join(lines[:14]))
        from collections import Counter
        c = Counter()
        for ln in lines[11:]:
            f = ln[:12].strip() if False else ln.split("  ")[0].strip()
            c[f] += 1
        want = ["8-K", "8-K/A", "NT 10-K", "NT 10-Q", "T-3", "SC TO-I", "SC TO-I/A", "10-K", "10-Q", "NT 20-F", "25", "15-12G", "15-12B"]
        print("rows:", len(lines) - 11, "| counts:", {w: c.get(w, 0) for w in want})
        for w in ("NT 10-K", "NT 10-Q", "T-3", "SC TO-I"):
            ex = [ln for ln in lines[11:] if ln.startswith(w + " ")][:2]
            for e in ex: print("   sample:", e)

print("\n===== 2. SUBMISSIONS API =====")
j = get("https://data.sec.gov/submissions/CIK0001333274.json")  # Mercer International (filed 1.03 in Nov 2026)
if j:
    print("top-level keys:", list(j.keys()))
    print({k: j.get(k) for k in ("cik", "name", "tickers", "exchanges", "sic", "sicDescription", "category", "stateOfIncorporation")})
    rec = j["filings"]["recent"]
    print("filings.recent columns:", list(rec.keys()), "| rows:", len(rec["form"]))
    shown = 0
    for i, f in enumerate(rec["form"]):
        if f.startswith("8-K") and shown < 4:
            print({k: rec[k][i] for k in rec})
            shown += 1
    print("older files:", j["filings"].get("files"))

print("\n===== 3. FULL-TEXT SEARCH (efts) =====")
def fts(label, **p):
    j = get("https://efts.sec.gov/LATEST/search-index?" + urlencode(p))
    if not j: return None
    h = j.get("hits", {})
    print(f"--- {label}: total={h.get('total')} returned={len(h.get('hits', []))} | top keys={list(j.keys())}")
    if h.get("hits"):
        first = h["hits"][0]
        print("hit keys:", list(first.keys()))
        print("_source:", json.dumps(first["_source"])[:900])
        if "highlight" in first: print("highlight:", json.dumps(first["highlight"])[:500])
        print("_id:", first.get("_id"))
    return j
rng = dict(dateRange="custom", startdt="2026-12-14", enddt="2026-12-18")
fts("8-K, q='Item 1.03' phrase", q='"Item 1.03"', forms="8-K", **rng)
fts("8-K, NO q (does it list all 8-Ks with items?)", forms="8-K", **rng)
fts("8-K, q=forbearance", q="forbearance", forms="8-K", **rng)
fts("10-K/10-Q going concern", q='"substantial doubt" "going concern"', forms="10-K,10-Q", **rng)
fts("NT 10-K / NT 10-Q no q", forms="NT 10-K,NT 10-Q", **rng)
fts("T-3 no q (90d)", forms="T-3", dateRange="custom", startdt="2026-09-20", enddt="2026-12-18")
fts("SC TO-I no q (90d)", forms="SC TO-I", dateRange="custom", startdt="2026-09-20", enddt="2026-12-18")
j = fts("paging: from=100 size=100", q='"going concern"', forms="10-K,10-Q", dateRange="custom", startdt="2026-11-01", enddt="2026-12-18", **{"from": 100, "size": 100})
j = fts("paging: size=200 honoured?", q='"going concern"', forms="10-K,10-Q", dateRange="custom", startdt="2026-11-01", enddt="2026-12-18", size=200)
j = fts("deep page from=9900", q='"going concern"', forms="10-K,10-Q", dateRange="custom", startdt="2026-01-01", enddt="2026-12-18", **{"from": 9900})
j = fts("deep page from=10000", q='"going concern"', forms="10-K,10-Q", dateRange="custom", startdt="2026-01-01", enddt="2026-12-18", **{"from": 10000})
# 90-day volumes, to size the request budget
for label, p in {
    "8-K 1.03": dict(q='"Item 1.03"', forms="8-K"), "8-K 2.04": dict(q='"Item 2.04"', forms="8-K"),
    "8-K 3.01": dict(q='"Item 3.01"', forms="8-K"), "8-K 4.02": dict(q='"Item 4.02"', forms="8-K"),
    "8-K 2.06": dict(q='"Item 2.06"', forms="8-K"),
    "8-K forbearance|RSA|waiver": dict(q='forbearance OR "restructuring support agreement" OR "waiver"', forms="8-K"),
    "going concern 10-K/Q": dict(q='"substantial doubt" "going concern"', forms="10-K,10-Q"),
    "NT": dict(forms="NT 10-K,NT 10-Q"), "all 8-K": dict(forms="8-K"),
}.items():
    j = get("https://efts.sec.gov/LATEST/search-index?" + urlencode(dict(p, dateRange="custom", startdt="2026-09-20", enddt="2026-12-18")))
    if j: print(f"   90d volume {label}: {j['hits']['total']}")
print("\nrequests made:", N)
