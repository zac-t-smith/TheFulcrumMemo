"""
opportunity_fetch.py: read-only EDGAR lookups for quant/research/opportunity_lists.md.

For each candidate CIK (quant/research/opportunity_candidates.json) it reads:
  - data.sec.gov/submissions: business-address state, SIC description, list of 10-K / 10-Q filings
  - data.sec.gov/api/xbrl/companyfacts: trailing revenue and debt classified as current
and, only for companies with at least $5M of trailing revenue:
  - efts full-text search for "substantial doubt" in the company's 10-K / 10-Q filings
  - the latest 10-K's signature page, for the CEO and CFO names

Standard library only. No model calls. Writes quant/research/opportunity_raw.json.
Run in GitHub Actions (sec.gov is not reachable from cloud sessions).
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from distress_text import FetchError, Http, to_text  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
CANDS = REPO / "quant" / "research" / "opportunity_candidates.json"
OUT = REPO / "quant" / "research" / "opportunity_raw.json"
MIN_REVENUE = 5_000_000

REV_TAGS = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
            "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
            "RevenuesNetOfInterestExpense", "SalesRevenueGoodsNet", "SalesRevenueServicesNet",
            "RegulatedAndUnregulatedOperatingRevenue", "HealthCareOrganizationRevenue",
            "OilAndGasRevenue", "RealEstateRevenueNet", "InterestAndDividendIncomeOperating"]
CUR_TOTAL = ["DebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"]
CUR_PARTS = ["LongTermDebtCurrent", "NotesPayableCurrent", "ShortTermBorrowings", "ConvertibleNotesPayableCurrent",
             "LinesOfCreditCurrent", "NotesPayableRelatedPartiesClassifiedCurrent", "SecuredDebtCurrent",
             "ConvertibleDebtCurrent", "LoansPayableCurrent", "OtherLoansPayableCurrent", "ShortTermBankLoansAndNotesPayable"]
NEXT12 = "LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths"


def d(s: str) -> date:
    return date.fromisoformat(s)


def ttm(facts: dict) -> dict | None:
    """Trailing twelve months of revenue from the freshest revenue tag. None when no tag is usable."""
    best = None
    for tag in REV_TAGS:
        rows = [r for r in facts.get(tag, {}).get("units", {}).get("USD", []) if r.get("start") and r.get("end")]
        if not rows:
            continue
        by = {}
        for r in rows:                                  # later filings restate earlier periods: keep the last filed
            k = (r["start"], r["end"])
            if k not in by or r.get("filed", "") >= by[k].get("filed", ""):
                by[k] = r
        end = max(k[1] for k in by)
        span = lambda k: (d(k[1]) - d(k[0])).days
        res = None
        full = [k for k in by if k[1] == end and 350 <= span(k) <= 380]
        if full:
            res = {"value": by[full[0]]["val"], "basis": "12 months", "end": end}
        else:
            ytd = max((k for k in by if k[1] == end and span(k) < 350), key=span, default=None)
            if ytd:
                fy = [k for k in by if 350 <= span(k) <= 380 and abs((d(k[1]) - (d(ytd[0]) - timedelta(days=1))).days) <= 7]
                prior = [k for k in by if abs((d(k[1]) - (d(end) - timedelta(days=365))).days) <= 7
                         and abs(span(k) - span(ytd)) <= 7]
                if fy and prior:
                    res = {"value": by[fy[0]]["val"] + by[ytd]["val"] - by[prior[0]]["val"],
                           "basis": "last fiscal year + year to date - prior year to date", "end": end}
            if res is None:
                ann = [k for k in by if 350 <= span(k) <= 380]
                if ann:
                    k = max(ann, key=lambda k: k[1])
                    res = {"value": by[k]["val"], "basis": "last fiscal year only", "end": k[1]}
        if res is None:
            continue
        res["tag"] = tag
        if best is None or (res["end"], res["value"]) > (best["end"], best["value"]):
            best = res
    return best


def latest_instant(facts: dict, tag: str) -> tuple[str, float] | None:
    rows = [r for r in facts.get(tag, {}).get("units", {}).get("USD", []) if r.get("end") and not r.get("start")]
    if not rows:
        return None
    r = max(rows, key=lambda r: (r["end"], r.get("filed", "")))
    return r["end"], float(r["val"])


def current_debt(facts: dict) -> dict:
    """Debt the balance sheet classifies as due within 12 months, at the latest balance-sheet date."""
    seen = {t: latest_instant(facts, t) for t in CUR_TOTAL + CUR_PARTS + [NEXT12]}
    ends = [v[0] for v in seen.values() if v]
    if not ends:
        return {}
    newest = max(ends)
    fresh = {t: v[1] for t, v in seen.items() if v and v[0] == newest}
    total = next((fresh[t] for t in CUR_TOTAL if t in fresh), None)
    parts = {t: fresh[t] for t in CUR_PARTS if t in fresh and fresh[t]}
    return {"as_of": newest, "current_debt": total if total is not None else (sum(parts.values()) if parts else None),
            "basis": "total tag" if total is not None else ("sum of " + ", ".join(parts) if parts else None),
            "next_12_months_principal": fresh.get(NEXT12)}


SIG_RE = re.compile(r"/s/\s*([A-Z][A-Za-z.\-’']*(?:\s+[A-Z][A-Za-z.\-’']*){1,4})")
CEO_RE = re.compile(r"(?i)chief\s+executive\s+officer|principal\s+executive\s+officer|\bCEO\b")
CFO_RE = re.compile(r"(?i)chief\s+financial\s+officer|principal\s+financial(?:\s+and\s+accounting)?\s+officer|\bCFO\b")
STOP = {"Chief", "President", "Director", "Chairman", "Principal", "Executive", "Vice", "Senior", "Name", "Title", "By",
        "Date", "Interim", "Co", "Chair", "Chairperson", "Founder", "Treasurer", "Secretary", "Controller", "Member"}


def officers(text: str) -> dict:
    """CEO and CFO from the 10-K signature page: the name after '/s/' whose title follows it."""
    tail = text[-150000:]
    out = {}
    hits = list(SIG_RE.finditer(tail))
    for i, m in enumerate(hits):
        words = []
        for w in m.group(1).split():
            if w.strip(".") in STOP:
                break
            words.append(w)
        for k in range(2, len(words)):                  # "/s/ Jane Doe Jane Doe": keep the name once
            if words[k:] == words[:len(words) - k]:
                words = words[:k]
                break
        if words and words[0].isupper() and len(words[0]) > 2:   # "/s/ JANE DOE Jane Doe": keep the capitals run
            words = [x for i, x in enumerate(words) if all(y.isupper() or len(y.strip(".")) == 1 for y in words[:i + 1])]
        if len(words) < 2:
            continue
        name = " ".join(words[:4])
        nxt = hits[i + 1].start() if i + 1 < len(hits) else len(tail)
        after = tail[m.start():min(nxt, m.start() + 450)]
        if "ceo" not in out and CEO_RE.search(after):
            out["ceo"] = name
        if "cfo" not in out and CFO_RE.search(after):
            out["cfo"] = name
    if "ceo" not in out or "cfo" not in out:          # fallback: a sentence in the body that names the officer
        for key, title in (("ceo", r"Chief\s+Executive\s+Officer"), ("cfo", r"Chief\s+Financial\s+Officer")):
            if key in out:
                continue
            m = re.search(r"\b([A-Z][a-z]+(?:\s+[A-Z]\.)?\s+[A-Z][a-zA-Z’'\-]+),?\s+(?:\d{2},?\s+)?(?:has\s+served\s+as|serves\s+as|is|was\s+appointed(?:\s+as)?)?"
                          r"\s*(?:our|the\s+Company[’']s)?\s*(?:(?:President|Chairman|Founder|Chair)(?:,|\s+and)?\s+){0,3}" + title, text)
            if m and m.group(1).split()[0] not in STOP | {"The", "Our", "Former", "Interim", "New", "Acting"}:
                out[key] = m.group(1) + " (from the text, not the signature page)"
    return out


def gc_hits(http: Http, cik10: str, today: str) -> set[str]:
    """Accession numbers of the company's 10-K / 10-Q filings whose text contains 'substantial doubt'."""
    found, start = set(), 0
    while start < 300:
        url = (f"https://efts.sec.gov/LATEST/search-index?q={quote('\"substantial doubt\"')}&ciks={cik10}"
               f"&forms=10-K,10-Q&dateRange=custom&startdt=2016-01-01&enddt={today}&from={start}")
        j = http.json(url)
        hits = j.get("hits", {}).get("hits", [])
        found.update(h["_source"]["adsh"] for h in hits if h.get("_source", {}).get("adsh"))
        if len(hits) < 100:
            break
        start += 100
    return found


def main() -> int:
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua:
        print("SEC_USER_AGENT is not set", file=sys.stderr)
        return 2
    http = Http(ua)
    today = date.today().isoformat()
    out, errors = {}, []
    prev = json.loads(OUT.read_text())["companies"] if OUT.exists() else {}   # reuse full-text search results from an earlier run
    ciks = json.loads(CANDS.read_text())
    for n, cik in enumerate(ciks, 1):
        cik10 = cik.zfill(10)
        rec: dict = {}
        try:
            sub = http.json(f"https://data.sec.gov/submissions/CIK{cik10}.json", ok_missing=True) or {}
            biz = (sub.get("addresses") or {}).get("business") or {}
            rec.update(name=sub.get("name"), state=biz.get("stateOrCountry"), state_description=biz.get("stateOrCountryDescription"), city=biz.get("city"),
                       sic_description=sub.get("sicDescription"), state_of_incorporation=sub.get("stateOfIncorporation"))
            rf = (sub.get("filings") or {}).get("recent") or {}
            periodic = [{"form": f, "acc": a, "filed": dt, "doc": doc}
                        for f, a, dt, doc in zip(rf.get("form", []), rf.get("accessionNumber", []),
                                                 rf.get("filingDate", []), rf.get("primaryDocument", []))
                        if f in ("10-K", "10-Q")]
            rec["periodic_filings_listed"] = len(periodic)
            cf = http.json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json", ok_missing=True)
            facts = (cf or {}).get("facts", {}).get("us-gaap", {})
            rec["xbrl"] = bool(facts)
            rec["revenue"] = ttm(facts)
            rec["current_debt"] = current_debt(facts)
            if rec["revenue"] and rec["revenue"]["value"] >= MIN_REVENUE:
                old = (prev.get(cik) or {}).get("going_concern")
                hits = gc_hits(http, cik10, today) if not old else set()
                streak = []
                for p in periodic:                      # newest first
                    if p["acc"] not in hits:
                        break
                    streak.append(p)
                rec["going_concern"] = old or {
                    "filings_with_phrase": sum(1 for p in periodic if p["acc"] in hits),
                    "consecutive_latest": len(streak),
                    "streak_from": streak[-1]["filed"] if streak else None,
                    "streak_to": streak[0]["filed"] if streak else None,
                    "latest_periodic": periodic[0]["filed"] if periodic else None}
                tenk = next((p for p in periodic if p["form"] == "10-K"), None)
                if tenk and tenk["doc"]:
                    url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{tenk['acc'].replace('-', '')}/{tenk['doc']}"
                    raw = http.get(url, ok_missing=True)
                    rec["latest_10k"] = {"filed": tenk["filed"], "url": url, **officers(to_text(raw))}
        except FetchError as e:
            errors.append(f"{cik}: {e}")
            rec["error"] = str(e)
        out[cik] = rec
        if n % 25 == 0:
            print(f"{n}/{len(ciks)} companies, {http.count} requests, {http.retries} retries", flush=True)
    OUT.write_text(json.dumps({"generated": today, "requests": http.count, "retries": http.retries,
                               "errors": errors, "companies": out}, indent=1))
    kept = [r for r in out.values() if (r.get("revenue") or {}).get("value", 0) >= MIN_REVENUE]
    print(f"{len(out)} companies read, {len(kept)} with $5M+ revenue, "
          f"{sum(1 for r in kept if (r.get('latest_10k') or {}).get('ceo'))} with a CEO name, "
          f"{http.count} requests, {http.retries} retries, {len(errors)} errors")
    if len(errors) > len(ciks) * 0.1:
        print("Too many errors:", *errors[:10], sep="\n", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
