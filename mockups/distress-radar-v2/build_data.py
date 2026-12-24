#!/usr/bin/env python3
"""
build_data.py: turn the Radar's published data into the files the v2 mockup loads.

Reads only. Inputs (never written):
  quant/data/distress_filings.csv, distress_scores.csv, distress_issuers.csv
  src/data/distressRadar.json
  jeld_xbrl_facts.json (beside this script; see its "source" field)
Outputs, all under ./data/ (gitignored, rebuild any time):
  meta.json, companies.json, filings.json, text-00..31.json, jeld_ratios.json

    python3 mockups/distress-radar-v2/build_data.py
"""
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE / "data"
SHARDS = 32
WINDOW_DAYS = 90

REAL, LME, WATCH, UNCLEAR, FALSE = (
    "real_distress", "lme_or_restructuring_move", "watch", "unclear", "likely_false_alarm")
# Tactics that mean a restructuring is being negotiated or carried out.
DEAL_TAGS = {"distressed_exchange", "non_pro_rata_exchange", "uptier_priming", "drop_down",
             "double_dip", "pari_plus", "rsa", "forbearance"}
EXCHANGE_TAGS = DEAL_TAGS - {"rsa", "forbearance"}

# Broad industry groups, from the SIC code (feed) or the SIC description (watchlist).
GROUPS = [
    ("Biotech and pharma", [(2833, 2836), (8731, 8731)], r"pharma|biological|diagnostic subst"),
    ("Medical devices and health services", [(3840, 3851), (8000, 8099)], r"medical|dental|orthopedic|health serv|laboratory anal"),
    ("Software and IT services", [(7370, 7379)], r"computer (prog|integ|proc)|prepackaged"),
    ("Tech hardware and semiconductors", [(3570, 3579), (3600, 3699), (3812, 3839), (3860, 3873)],
     r"semicond|computer storage|calculating|electric|photographic|broadcasting & comm|industrial instr"),
    ("Media, cable and telecom", [(2700, 2799), (4800, 4899), (7810, 7849)], r"radio(?! & tv)|television|cable|telephone|radiotele|motion pic|video tape"),
    ("Energy", [(1200, 1399), (2900, 2999), (3533, 3533), (4600, 4699), (4922, 4925), (5171, 5172)], r"petroleum|drilling|oil|natural gas"),
    ("Utilities", [(4900, 4991)], r"electric services|gas & other"),
    ("Building products and construction", [(1500, 1799), (2400, 2499), (3200, 3299), (3430, 3449), (5030, 5039), (5200, 5211)],
     r"construct|millwood|prefabricated|fabricated struct|glass"),
    ("Autos and transport", [(3700, 3799), (4000, 4799), (5500, 5599), (7500, 7549)], r"motor|aircraft|air trans|transport|automotive"),
    ("Consumer products", [(2000, 2199), (2200, 2399), (2500, 2599), (2840, 2844), (3630, 3639), (3900, 3999), (100, 999), (3100, 3199)],
     r"food|beverag|household|housewares|sporting|agric|canned|groceries & rel"),
    ("Retail and restaurants", [(5000, 5029), (5040, 5170), (5180, 5199), (5300, 5499), (5600, 5999)], r"retail|wholesale"),
    ("Leisure and lodging", [(7000, 7299), (7900, 7999)], r"amusement|hotel|personal serv"),
    ("Chemicals, paper and materials", [(1000, 1199), (1400, 1499), (2600, 2699), (2800, 2832), (2850, 2899), (3000, 3099), (3300, 3399)],
     r"chemical|plastic|paper"),
    ("Industrials", [(3400, 3429), (3450, 3569), (3580, 3599)], r"pumps|machinery"),
    ("Business services", [(7300, 7369), (7380, 7399), (8100, 8730), (8732, 8999)], r"services"),
    ("Shells and blank checks", [(6770, 6770)], None),
    ("Financials and real estate", [(6000, 6999)], r"real estate"),
]


def group_from_sic(sic):
    if not sic or not sic.isdigit():
        return None
    n = int(sic)
    return next((g for g, rs, _ in GROUPS if any(a <= n <= b for a, b in rs)), None)


def group_from_desc(desc):
    return next((g for g, _, rx in GROUPS if rx and re.search(rx, desc, re.I)), None)


KEEP_UPPER = {"US", "USA", "II", "III", "IV", "REIT", "PLC", "LP", "LLC", "FMC", "TTEC", "DSS", "BRC", "SPAR", "QVC", "CEO",
              "IT", "AI", "3D", "DLH", "ESS", "FTC", "BX", "XBP", "PMGC", "NN", "ADC", "AIAI", "W&T", "KVH", "CBL", "SA", "NV"}


def tidy(name):
    """EDGAR conformed names mix ALL CAPS and state suffixes. For display only."""
    name = re.sub(r"\s*/[A-Z]{2,4}/?\s*$", "", name).strip()
    letters = re.sub(r"[^A-Za-z]", "", name)
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.8:
        name = " ".join(w if w.strip(".,") in KEEP_UPPER else w.capitalize() for w in name.split())
        name = re.sub(r"-(\w)", lambda m: "-" + m.group(1).upper(), name)
        name = re.sub(r"\bInc\b\.?", "Inc.", name)
        name = re.sub(r"(?<=\w )(Of|And|The|For)(?= )", lambda m: m.group(1).lower(), name)
    name = re.sub(r",?\s+(Inc\.?|INC\.?|Corp\.?|Corporation|CORP\.?|Ltd\.?|PLC|plc|L\.P\.|Co\.?|LLC)$", "", name.strip())
    return {"Americas Carmart": "America's Car-Mart", "Childrens Place": "Children's Place",
            "Community Health Systems": "Community Health Systems"}.get(name, name)


def headline(reason, cap=230):
    """First sentence of the scorer's reason, cut at a word if long."""
    first = re.split(r"(?<=[a-z0-9)%”\"])\. (?=[A-Z])", reason)[0].rstrip(".")
    return first + "." if len(first) <= cap else first[:cap].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def split_tickers(ts):
    """Common stock first; warrants, units, rights and preferreds apart."""
    base = ts[0] if ts else None
    other = [t for t in ts[1:]]
    warrant = [t for t in other if re.search(r"(WT|W|WW|U|R)$", t) and len(t) > 4 or "-WT" in t]
    return base, [t for t in other if t not in warrant], warrant


def main():
    OUT.mkdir(exist_ok=True)
    rows = list(csv.DictReader((REPO / "quant/data/distress_filings.csv").open(encoding="utf-8")))
    scores = list(csv.DictReader((REPO / "quant/data/distress_scores.csv").open(encoding="utf-8")))
    issuers = {r["cik"]: r for r in csv.DictReader((REPO / "quant/data/distress_issuers.csv").open(encoding="utf-8"))}
    radar = json.loads((REPO / "src/data/distressRadar.json").read_text(encoding="utf-8"))
    watch = {w["cik"].lstrip("0"): w for w in radar["watchlist"]}
    cases = {}
    for r in radar["recentFilings"]:
        cases[r["cik"].lstrip("0")] = r

    by_acc = defaultdict(list)
    for r in rows:
        by_acc[r["accession_no"]].append(r)

    newest = max(s["filed_date"] for s in scores)
    cutoff = (date.fromisoformat(newest) - timedelta(days=WINDOW_DAYS)).isoformat()

    # ---------------------------------------------------------------- filings
    filings, text = [], defaultdict(dict)
    for s in sorted(scores, key=lambda s: (s["filed_date"], s["accession_no"]), reverse=True):
        rs = by_acc[s["accession_no"]]
        flags = sorted({f for r in rs for f in r["risk_flags"].split(";") if f})
        filings.append({
            "a": s["accession_no"], "c": s["cik"], "f": s["form"], "d": s["filed_date"],
            "s": s["signals"].split(";"), "t": int(s["severity_tier"]), "v": s["verdict"],
            "h": headline(s["reason"]) if s["verdict"] in (REAL, LME) else None,
            "k": s["confidence"], "g": [t for t in s["playbook_tags"].split(";") if t], "r": flags,
        })
        tactics = [{"t": t["tactic"], "w": t["why"]} for t in json.loads(s["playbook_review"] or "[]") if t["applies"]]
        text[int(s["cik"]) % SHARDS][s["accession_no"]] = {
            "reason": s["reason"], "quote": s["key_quote"], "src": s["key_quote_source"],
            "ok": s["quote_verified"] == "yes", "next": s["next_check"], "tactics": tactics,
            "url": rs[0]["filing_url"], "doc": rs[0]["doc_url"], "passes": int(s["passes_run"]),
        }
    mine = defaultdict(list)
    for f in filings:
        mine[f["c"]].append(f)

    # -------------------------------------------------------------- companies
    companies = []
    for cik in sorted(set(issuers) | set(watch), key=int):
        i, w, fs = issuers.get(cik), watch.get(cik), mine.get(cik, [])
        recent = [f for f in fs if f["d"] >= cutoff]
        real = [f for f in recent if f["v"] == REAL and f["k"] != "low"]
        deal = [f for f in recent if f["v"] == LME or (f["v"] == REAL and set(f["g"]) & DEAL_TAGS)]
        strength = float(i["cluster_strength"]) if i and i["cluster"] == "yes" else 0.0
        court = (i["bankruptcy_8k_date"] if i else "") or (cases[cik]["date"] if cik in cases else "")
        # The proposed ladder. First rule that fits wins; `why` is shown to the reader.
        if court:
            level, why = 5, f"Item 1.03 bankruptcy 8-K dated {court}. Read it to see whether the parent or only a subsidiary filed"
        elif deal:
            d = deal[0]
            level, why = 4, "Restructuring move in a filing dated " + d["d"]
        elif real and (w or strength >= 5):
            level, why = 3, "Distress verdict, confirmed by " + ("the ratio watchlist" if w else f"a filing cluster of strength {strength:g}")
        elif real or (w and w["tier"] == "Distressed") or strength >= 8:
            level = 2
            why = ("Distress verdict on a filing, nothing else confirms it" if real else
                   "Coverage below 1x and under 12 months of cash" if w and w["tier"] == "Distressed" else
                   f"Filing cluster of strength {strength:g}, no distress verdict")
        elif w or any(f["v"] in (WATCH, UNCLEAR, REAL) for f in recent):
            level, why = 1, "On the ratio watchlist, no filing signal" if w and not recent else \
                "Ratio watchlist or a watch verdict only"
        else:
            level, why = 0, "Every scored filing read as a likely false alarm"
        feed_debt = float(i["funded_debt_usd"]) / 1e6 if i and i["funded_debt_usd"] else None
        ratio_debt = w["totalDebtM"] if w else None
        base, other, warrant = split_tickers(w["tickers"]) if w else (i["ticker"] or None, [], [])
        companies.append({
            "c": cik, "n": tidy(w["name"] if w else i["company"]), "tk": base, "tko": other, "tkw": warrant,
            "ind": group_from_sic(i["sic"] if i else "") or (group_from_desc(w["sector"]) if w else None) or "Not classified",
            "sic": w["sector"] if w else None,
            "lv": level, "why": why, "st": strength, "sig": int(i["total_signals"]) if i else 0,
            "types": i["signal_types"].split(";") if i else [], "ws": i["window_start"] if i else None, "we": i["window_end"] if i else None,
            "nf": len(fs), "last": fs[0]["d"] if fs else None, "lastv": fs[0]["v"] if fs else None,
            "worst": next((v for v in (REAL, LME, WATCH, UNCLEAR, FALSE) if any(f["v"] == v for f in recent)), None),
            "debt": feed_debt if feed_debt is not None else ratio_debt,
            "debtSrc": "feed" if feed_debt is not None else "ratio" if ratio_debt is not None else None,
            "debtR": ratio_debt, "court": court or None,
            "tags": sorted({t for f in recent for t in f["g"] if f["v"] in (REAL, LME)}),
            "ratio": {k: w[k] for k in ("score", "pctl", "tier", "new", "altman", "coverage", "netLeverage",
                                        "runwayMonths", "maturities24mM", "lastFiled")} if w else None,
        })
    # Stage of a deal, read from the newest filing's own summary with keywords.
    def stage(cik, fs):
        t = text[int(cik) % SHARDS][fs[0]["a"]]["reason"].lower()
        first = t[:260]
        for rx, lab in ((r"\bclos(ed|ing of)|\bcomplet|final settlement|\bissued\b|\bconfirmed\b|\bamended\b|\bextended\b", "Closed"),
                        (r"\bsigned|commitment|support agreement|\bagreed\b|entered into|\bnew (amendment|waiver)", "Signed"),
                        (r"launch|offering to|is (swapping|exchanging|chang)|solicit|\bplans\b|\bnegotiat|in talks|exploring", "Launched or in talks")):
            if re.search(rx, first):
                return lab
        return "Stage not stated"

    comp = {c["c"]: c for c in companies}
    deals = []
    for cik, fs in mine.items():
        d = [f for f in fs if f["v"] == LME or (f["v"] == REAL and set(f["g"]) & EXCHANGE_TAGS)]
        if not d:
            continue
        tags = sorted({t for f in d for t in f["g"] if t != "going_concern"})
        kind = "exchange" if set(tags) & EXCHANGE_TAGS else "amend"
        deals.append({"c": cik, "kind": kind, "tags": tags, "first": d[-1]["d"], "last": d[0]["d"], "stage": stage(cik, d),
                      "filings": [f["a"] for f in d], "debt": comp[cik]["debt"]})
    deals.sort(key=lambda d: (d["debt"] is not None, d["debt"] or 0), reverse=True)

    lead = []
    for i in issuers.values():
        if i["new_petition_8k_date"]:
            days = (date.fromisoformat(i["new_petition_8k_date"]) - date.fromisoformat(i["first_signal_date"])).days
            lead.append({"c": i["cik"], "n": tidy(i["company"]), "d": i["new_petition_8k_date"], "lead": days,
                         "sig": i["first_signal"] if days else None})
    lead.sort(key=lambda r: -r["lead"])

    def dump(name, obj):
        p = OUT / name
        if isinstance(obj, list):
            p.write_text("[\n" + ",\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in obj) + "\n]\n", encoding="utf-8")
        else:
            p.write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  {name:18s} {p.stat().st_size/1024:8.0f} KB")

    dump("companies.json", companies)
    dump("filings.json", filings)
    for k in range(SHARDS):
        dump(f"text-{k:02d}.json", text[k])
    dump("jeld_ratios.json", jeld_ratios())
    dump("meta.json", {
        "newest": newest, "oldest": min(f["d"] for f in filings), "cutoff": cutoff,
        "nFilings": len(filings), "nRows": len(rows), "nIssuers": len(issuers),
        "verdicts": Counter(f["v"] for f in filings), "flags": Counter(x for f in filings for x in f["r"]).most_common(),
        "signals": Counter(x for f in filings for x in f["s"]).most_common(), "tags": Counter(x for f in filings for x in f["g"]).most_common(),
        "levels": Counter(c["lv"] for c in companies), "quoteFail": sum(s["quote_verified"] != "yes" for s in scores),
        "passes2": sum(s["passes_run"] == "2" for s in scores),
        "radar": {k: radar[k] for k in ("asOf", "universe", "scored", "flagged", "newThisQuarter", "backtest", "liveRecord")},
        "recent": [{k: r[k] for k in ("date", "name", "cik", "status", "flaggedBefore", "leadMonths")} for r in radar["recentFilings"]],
        "deals": deals, "lead": lead,
    })
    print("levels", sorted(Counter(c["lv"] for c in companies).items()))
    return companies, deals


def jeld_ratios():
    """Quarterly ratios for the one worked example, two ways: the Radar's rule and trailing four quarters."""
    x = json.loads((HERE / "jeld_xbrl_facts.json").read_text(encoding="utf-8"))
    q, fy, ytd = x["quarters"], x["fy"], x["ytd"]
    out = []
    for p in q:
        b, y, n = x["balance"][p], int(p[:4]), int(p[-1])
        fy_used = str(y) if n == 4 else str(y - 1)
        def ltm(k):
            if n == 4:
                return fy[str(y)][k]
            a, c = ytd.get(p, {}).get(k), ytd.get(f"{y-1}Q{n}", {}).get(k)
            return None if a is None or c is None else fy[str(y - 1)][k] - c + a
        def calc(f):
            ebit, intr, da, cfo, capex = (f(k) for k in ("ebit", "interest", "da", "cfo", "capex"))
            z = None if ebit is None else (6.56 * (b["ac"] - b["cl"]) + 3.26 * b["re"] + 6.72 * ebit) / b["ta"] + 1.05 * (b["ta"] - b["tl"]) / b["tl"]
            ebitda = None if ebit is None or da is None else ebit + da
            nd = None if b["cash"] is None else b["debt"] - b["cash"]
            fcf = None if cfo is None or capex is None else cfo - capex
            return {"z": z, "cov": None if ebit is None else ebit / intr, "ebitda": ebitda,
                    "lev": None if ebitda is None or nd is None else (nd / ebitda if ebitda > 0 else 999),
                    "run": None if fcf is None or b["cash"] is None else (b["cash"] / (-fcf / 12) if fcf < 0 else 99)}
        out.append({"q": p, "end": b["end"], "radar": calc(lambda k: fy[fy_used][k]), "ltm": calc(ltm), "debt": b["debt"], "cash": b["cash"]})
    return out


if __name__ == "__main__":
    main()
