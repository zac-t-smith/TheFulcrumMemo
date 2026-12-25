#!/usr/bin/env python3
"""
enrich_distress_filings.py: full text, false-alarm risk flags, issuer roll-up.
=============================================================================

Runs after fetch_distress_filings.py. No model calls.

1. Full text. For every filing in quant/data/distress_filings.csv that has no
   entry in quant/data/distress_text/, fetch and store the relevant text once:
   every 8-K item section, the going-concern passages of a 10-K/10-Q, the
   Form 12b-25 narrative, and the EX-10 / EX-4 / EX-99 exhibits of an 8-K.
   Each piece is capped, and the cap is recorded where it cut.

2. Risk flags. Deterministic rules that mark a row as a likely false alarm so
   it is read more carefully later. A flag never removes a row.

     spac_or_shell              SIC 6770, or the cover page ticks "shell company"
     bid_price_only             Item 3.01 about the minimum bid price and nothing else
     acquired_delisting         Item 3.01 filed with a change in control (Item 5.01)
     impairment_only            Item 2.06 in an 8-K with no debt or liquidity language
     early_stage_going_concern  going-concern language at a company reporting under
                                $1M of funded debt in XBRL
     routine_auditor_rotation   Item 4.01 dismissal with no disagreement, reportable
                                event, pending letter, repeat change or nearby stress filing
     auditor_firm_event         Item 4.01 caused by the audit firm itself (merger, closure,
                                regulatory bar), which hits many clients at once
     routine_amendment          credit-agreement change with no waiver, forbearance,
                                default, pricing step-up, maturity or collateral change
     exhibit_only_mention       the signal's phrase is only in an exhibit
     abs_vehicle                asset-backed issuer: SIC 6189 or a securitization-trust name
     fund_or_bdc                BDC, closed-end or interval fund, by name (these carry no SIC code)
     etf                        exchange-traded fund or commodity/crypto trust, by name

3. Issuer roll-up. quant/data/distress_issuers.csv groups rows by company and
   marks a cluster when an issuer has 2+ signals inside 90 days.

Usage:
    python quant/scripts/enrich_distress_filings.py [--limit N] [--max-minutes M] [--report out.json]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_distress_filings as feed  # noqa: E402
from distress_text import (CAP_MATCH_WINDOW, FetchError, Http, build_entry, cache_path,  # noqa: E402
                           entry_text, load_cache, save_cache, to_text)

REPO = Path(__file__).resolve().parents[2]
ISSUERS_CSV = REPO / "quant" / "data" / "distress_issuers.csv"
DEBT_JSON = REPO / "quant" / "data" / "distress_debt_lookup.json"
FRAMES = "https://data.sec.gov/api/xbrl/frames/us-gaap"

FUNDED_DEBT_FLOOR = 1_000_000      # below this, a company is treated as having no funded debt
DEBT_REFRESH_DAYS = 7
CLUSTER_DAYS = 90
TIER_WEIGHT = {"1": 6.0, "2": 3.0, "3": 1.0}

# Balance-sheet tags that carry borrowed money. Related-party and lease tags are left out.
DEBT_TAGS = [
    "LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtCurrent", "DebtInstrumentCarryingAmount",
    "DebtLongtermAndShorttermCombinedAmount", "NotesPayable", "NotesPayableCurrent", "LongTermNotesPayable",
    "ConvertibleNotesPayable", "ConvertibleNotesPayableCurrent", "ConvertibleLongTermNotesPayable",
    "LineOfCredit", "LongTermLineOfCredit", "SecuredDebt", "SeniorNotes", "LoansPayable",
    "ShortTermBorrowings", "OtherLongTermDebt",
]

BID_RE = re.compile(r"bid price|5550\(a\)\(2\)|5450\(a\)\(1\)|5810\(c\)\(3\)\(A\)|802\.01C"
                    r"|\$1\.00 per share|average closing price", re.I)
OTHER_DEFICIENCY_RE = re.compile(
    r"stockholders.{0,2} equity|shareholders.{0,2} equity|market value of (listed|publicly held)|MVLS|MVPHS"
    r"|net income from continuing|5550\(b\)|5450\(b\)|periodic (financial )?reports?|delinquen|5250\(c\)"
    r"|timely fil|annual meeting|audit committee|independent director|5605|going concern"
    r"|bankrupt|chapter 11|1003\(a\)|802\.01B|public interest|5101|total assets", re.I)
MERGER_CLOSE_RE = re.compile(
    r"(consummation|completion|closing|effective time) of the (merger|acquisition|transaction|arrangement|offer)", re.I)
DEBT_LIQUIDITY_RE = re.compile(
    r"\bdebt\b|indebted|credit (agreement|facility)|\blenders?\b|covenant|liquidity|going concern|\bdefault"
    r"|borrow|notes? due|refinanc|forbear|waiver|bankrupt|restructuring support|substantial doubt", re.I)
NONROUTINE_RE = re.compile(
    r"waiv|forbear|\bdefault|covenant (relief|holiday|suspension)|(suspend|relax|loosen)\w*.{0,60}covenant"
    r"|(increas\w+|step-?up|higher).{0,80}(applicable margin|interest rate|\bmargin\b|\bspread\b)"
    r"|(extend\w*|extension).{0,80}matur|matur\w+.{0,80}(extend|extension)|accelerat"
    r"|(additional|new|grant\w*|pledg\w*|releas\w*).{0,80}(collateral|\bliens?\b|security interest)"
    r"|minimum liquidity|going concern|paid[- ]in[- ]kind|\bPIK\b|restructuring|substantial doubt"
    r"|(reduc\w+|decreas\w+).{0,60}(commitment|borrowing base)", re.I)


# Second-reviewer additions (Dec 23): language that negates or qualifies the signal. Flags only.
GC_NEGATED_RE = re.compile(
    r"substantial doubt[^.]{0,250}(does not exist|did not exist|no longer exists?"
    r"|(?<!not )(?<!not yet )(has|have) been (alleviated|mitigated|resolved)|(?<!not )(is|was|were) (alleviated|mitigated|resolved))"
    r"|conditions that (previously )?raised substantial doubt[^.]{0,200}no longer exist"
    r"|(do|does|did) not (raise|believe there is|have) substantial doubt|no substantial doubt (exists|existed|about|regarding)"
    r"|substantial doubt[^.]{0,120}(is|was|has been) not (raised|present)", re.I)
REGAINED_RE = re.compile(
    r"(has|have|had) (now )?regained compliance|\bregained compliance with"
    r"|(company|trust|fund) (is|was) (now |back )in compliance|matter (is|has been) (now )?closed", re.I)
# "…until Nasdaq determines that the Company has regained compliance" describes the cure, not a cure that happened.
REGAIN_HYPOTHETICAL_RE = re.compile(
    r"(determin(e|es|ing) (that|whether|if)|\b(if|until|unless|once|whether|would|will|must|may|can|to|not|fails?)\b)[^.]{0,60}$", re.I)


def regained(text: str) -> bool:
    return any(not REGAIN_HYPOTHETICAL_RE.search(text[max(0, m.start() - 90):m.start()])
               for m in REGAINED_RE.finditer(text))


TRANSFER_RE = re.compile(
    r"voluntar(y|ily)[^.]{0,80}(withdraw|delist|transfer)\w*[^.]{0,120}(listing|common stock|securities|shares|units|warrants)"
    r"|(intends?|determined|approved|authorized|elected|decided)[^.]{0,80}to (transfer|move|switch)[^.]{0,60}listing"
    r"|(approved|granted)[^.]{0,80}(application|request) to transfer"
    r"|transfer(red)? (the |its )?listing[^.]{0,120}(became|will become|was) effective", re.I)
HOLDER_RE = re.compile(
    r"5550\(a\)\(3\)|5450\(a\)\(2\)|5450\(b\)\(1\)\(B\)|total holders|round lot holders|public holders"
    r"|minimum (number of )?(public |round lot |total )?(share|stock)holders (requirement|rule)|beneficial holders"
    r"|(300|400) (public|round lot|total|beneficial) (share|stock)?holders|802\.01A|1003\(b\)", re.I)
HOLDER_OTHER_RE = re.compile(
    r"bid price|5550\(a\)\(2\)|stockholders.{0,2} equity|shareholders.{0,2} equity|market value of (listed|publicly held)"
    r"|MVLS|MVPHS|5550\(b\)|periodic (financial )?reports?|delinquen|5250\(c\)|timely fil|audit committee"
    r"|going concern|bankrupt|chapter 11|public interest", re.I)
DISPUTED_RE = re.compile(
    r"(disputes?|disputed|contests?|denies|rejects?|disagrees? with|does not (agree|believe))[^.]{0,200}"
    r"(events? of default|\bdefaults?\b|accelerat\w+|notice|assert\w+|claims?|amounts? demanded)"
    r"|(events? of default|\bdefaults?\b|accelerat\w+)[^.]{0,200}(which|that) the (company|registrant|borrower) (disputes|contests|denies)"
    r"|(purport\w+|alleg\w+)[^.]{0,120}(events? of default|\bdefault|accelerat)"
    r"|vigorously (contest|defend|dispute)", re.I)
# A filing that says the company may have to file: Tier 3 rows are raised to Tier 2.
BK_WARNING_RE = re.compile(
    r"seek(ing)? (protection|relief) under[^.]{0,100}(bankruptcy|insolvency|chapter (7|11))"
    r"|(may|could|might|would) (be (required|forced)|have|need) to[^.]{0,80}(file for|seek)[^.]{0,60}(bankruptcy|chapter (7|11)|insolvency)", re.I)

# Item 1.03 rows: a new petition, or an update in a case that already exists?
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
DATE_PAT = r"([A-Z][a-z]+ \d{1,2}, 20\d\d)"
PETITION_DEF_RE = re.compile(r"[Oo]n " + DATE_PAT + r"\s*\((?:the )?[“\"]\s*Petition Date\s*[”\"]\)")
NO_YEAR = r"(?:(?!\b20\d\d\b).)"     # stay inside one dated statement
PETITION_RE = re.compile(
    r"[Oo]n " + DATE_PAT + r",?" + NO_YEAR + r"{0,400}?(?:(?:filed|commenced)" + NO_YEAR + r"{0,250}?"
    r"(?:voluntary petitions?|voluntary cases?|chapter (?:11|7))"
    r"|(?:executed|entered into)" + NO_YEAR + r"{0,200}?assignments? for the benefit of creditors)", re.I | re.S)
CASE_END_RE = re.compile(
    r"confirmation order|order confirming|confirmed the[^.]{0,80}plan|plan[^.]{0,60}(became|went) effective"
    r"|effective date of the plan|emerg\w+ from (chapter 11|bankruptcy)|on the effective date, in accordance with the plan", re.I)
NEW_PETITION_DAYS = 7     # an 8-K is due four business days after the event


def parse_date(s: str):
    m = re.match(r"([A-Za-z]+) (\d{1,2}), (20\d\d)", s)
    if not m or m.group(1).lower() not in MONTHS:
        return None
    try:
        return date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))
    except ValueError:
        return None


def petition_date(text: str):
    """Earliest date the filing gives for the petition (or assignment / receivership), if it gives one."""
    hits = [parse_date(m.group(1)) for m in PETITION_DEF_RE.finditer(text)]
    if not any(hits):
        hits = [parse_date(m.group(1)) for m in PETITION_RE.finditer(text)]
    hits = [h for h in hits if h]
    return min(hits) if hits else None


def case_status(r: dict, entry: dict | None, earlier_103: bool) -> tuple[str, str]:
    """('new' | 'update' | 'unknown', why) for an 8-K Item 1.03 row."""
    if not entry:
        return "unknown", "no text"
    t = entry_text(entry)
    filed = date.fromisoformat(r["filed_date"])
    pd = petition_date(t)
    if earlier_103:
        return "update", "follows an earlier Item 1.03 8-K from the same issuer"
    if pd and 0 <= (filed - pd).days <= NEW_PETITION_DAYS:
        return "new", f"petition {pd.isoformat()}"
    if pd and (filed - pd).days > NEW_PETITION_DAYS:
        return "update", f"petition {pd.isoformat()}, {(filed - pd).days} days before the 8-K"
    if CASE_END_RE.search(t):
        return "update", "plan confirmation or effective date"
    return "new", "no earlier petition date found"


# Issuer types whose filings use distress vocabulary as routine contract language.
ABS_NAME_RE = re.compile(
    r"\bTrust,? 20\d\d\b|\b20\d\d-[A-Z0-9]{1,6}\b|\b(Auto|Equipment|Card|Loan|Lease|Mortgage)\b.{0,30}\b(Trust|Receivables|Funding|Leasing|Depositor)\b"
    r"|\bReceivables\b.{0,20}\b(LLC|Corp|Co)\b|\bSecuritization\b|\bMaster (Note|Owner) Trust\b", re.I)
ETF_NAME_RE = re.compile(r"\bETFs?\b|\bExchange[- ]Traded\b|\biShares\b|\bSPDR\b|\bProShares\b|\b(Bitcoin|Ethereum|Ether|Gold|Silver) (Trust|Fund)\b", re.I)
FUND_STRONG_RE = re.compile(
    r"\bBDC\b|\bPrivate Credit\b|\bLending Fund\b|\bInterval Fund\b|\bClosed[- ]End\b|\bCredit (Income|Solutions|Fund|Opportunities)\b"
    r"|\b(Income|Investment|Credit|Capital|Opportunities|Lending|Infrastructure|Equity) Fund\b|\bFund [IVX]+\b|\bFund,? (LLC|L\.?P\.?|Inc)\b"
    r"|\bMiddle Market (Credit|Lending)\b|\bSpecialty Lending\b|\bDirect Lending\b|\bCapital Trust\b", re.I)
FUND_WEAK_RE = re.compile(
    r"\b(Capital|Investment|Credit|Lending) (Corp|Corporation|Co|Company|Ltd|Solutions)\b|\bInvestors Corp\b|\bIncome (Corp|Trust)\b"
    r"|\bVenture Credit\b|\bEvergreen Credit\b|\bTotal Return\b|\bStrategic Lending\b", re.I)


def issuer_type_flags(r: dict) -> list[str]:
    name, sic = r["company"], r["sic"]
    if ETF_NAME_RE.search(name):
        return ["etf"]
    if sic == "6189" or (ABS_NAME_RE.search(name) and not re.search(r"\b(Inc|Corp|Corporation)\.?$", name, re.I)):
        return ["abs_vehicle"]
    # BDCs and registered funds carry no SIC code (or 6726); operating companies almost always have one.
    if FUND_STRONG_RE.search(name) or (sic in ("", "6726") and FUND_WEAK_RE.search(name)):
        return ["fund_or_bdc"]
    return []


# ----------------------------------------------------------------- funded debt lookup

def recent_instants(today: date, n: int = 4) -> list[str]:
    """The last n completed calendar quarter-ends as XBRL frame names, newest first."""
    y, q = today.year, (today.month - 1) // 3      # q = number of completed quarters this year
    out = []
    while len(out) < n:
        if q == 0:
            y, q = y - 1, 4
        out.append(f"CY{y}Q{q}I")
        q -= 1
    return out


def load_debt(http: Http, today: date, force: bool = False) -> dict:
    """{cik: {"debt": max value, "tag", "period"}} plus the set of CIKs that report in XBRL."""
    if DEBT_JSON.exists() and not force:
        d = json.loads(DEBT_JSON.read_text(encoding="utf-8"))
        if (today - date.fromisoformat(d["generated"])).days < DEBT_REFRESH_DAYS:
            return d
    periods = recent_instants(today)
    by_cik: dict[str, dict] = {}
    has_xbrl: set[str] = set()
    frames_read = 0
    for period in periods:
        j = http.json(f"{FRAMES}/Assets/USD/{period}.json", ok_missing=True)
        if j:
            frames_read += 1
            has_xbrl.update(str(x["cik"]) for x in j.get("data", []))
        for tag in DEBT_TAGS:
            j = http.json(f"{FRAMES}/{tag}/USD/{period}.json", ok_missing=True)
            if not j:
                continue
            frames_read += 1
            for x in j.get("data", []):
                cik, val = str(x["cik"]), float(x.get("val") or 0)
                if val > by_cik.get(cik, {}).get("debt", 0):
                    by_cik[cik] = {"debt": val, "tag": tag, "period": period}
    d = {"generated": today.isoformat(), "periods": periods, "frames_read": frames_read,
         "has_xbrl": sorted(has_xbrl), "by_cik": by_cik}
    return d


# ----------------------------------------------------------------- risk flags

def row_flags(r: dict, entry: dict | None, shell_ciks: set, debt: dict, xbrl: set,
              earlier_103: bool = False) -> list[str]:
    flags = []
    sig = r["signal"]
    items = set(r["items"].split(",")) if r["items"] else set()
    if r["sic"] == "6770" or r["cik"] in shell_ciks:
        flags.append("spac_or_shell")
    flags.extend(issuer_type_flags(r))
    if r.get("match_in") and r["match_in"] != "filing":
        flags.append("exhibit_only_mention")
    if sig == "8k_3.01":
        t = entry_text(entry, ("3.01",)) if entry else r["snippet"]
        if "5.01" in items and "1.03" not in items:
            flags.append("acquired_delisting")
        elif entry and MERGER_CLOSE_RE.search(t) and "1.03" not in items and "2.01" in items:
            flags.append("acquired_delisting")
        if entry and BID_RE.search(t) and not OTHER_DEFICIENCY_RE.search(t):
            flags.append("bid_price_only")
        if entry and HOLDER_RE.search(t) and not HOLDER_OTHER_RE.search(t):
            flags.append("holder_count_only")
        if entry and regained(t):
            flags.append("regained_compliance")
        if entry and TRANSFER_RE.search(t):
            flags.append("voluntary_listing_transfer")
    if sig == "going_concern" and entry:
        if any(GC_NEGATED_RE.search(w) for w in gc_windows(entry)):
            flags.append("going_concern_negated")
    if sig in ("8k_2.04", "8k_missed_payment") and entry:
        if DISPUTED_RE.search(entry_text(entry)):
            flags.append("disputed_default")
    if sig == "8k_1.03":
        if case_status(r, entry, earlier_103)[0] == "update":
            flags.append("existing_case_update")
    if sig == "8k_2.06" and entry:
        if not DEBT_LIQUIDITY_RE.search(entry_text(entry)):
            flags.append("impairment_only")
    if sig == "going_concern" and r["cik"] in xbrl:
        if debt.get(r["cik"], {}).get("debt", 0) < FUNDED_DEBT_FLOOR:
            flags.append("early_stage_going_concern")
    if sig == "8k_credit_amendment" and entry:
        t = entry_text(entry, ("1.01", "2.03")) or entry_text(entry)
        if not NONROUTINE_RE.search(t):
            flags.append("routine_amendment")
    return flags


def gc_windows(entry: dict) -> list[str]:
    return [w["text"] if isinstance(w, dict) else str(w) for w in (entry.get("primary", {}).get("going_concern") or [])]


def bankruptcy_warning(entry: dict | None) -> bool:
    return bool(entry and BK_WARNING_RE.search(entry_text(entry)))



# ----------------------------------------------------------------- auditor changes (8-K Item 4.01)

AUD_RESIGNED_RE = re.compile(
    r"\bresign(ed|ation|s|ing)?\b|declin\w+ to stand for re-?(election|appointment)|"
    r"(will|would|does|did) not (stand|seek|be standing) for re-?(election|appointment)", re.I)
AUD_TOPIC_RE = re.compile(r"reportable events?|disagreements?", re.I)
AUD_POSITIVE_RE = re.compile(
    r"except|other than|with the exception|came to (its|their|the firm'?s) attention|advised the (company|audit committee|board)|"
    r"informed the (company|audit committee|board)|material weakness|unable to (rely|complete)|"
    r"unwilling to (rely|be associated)|expand(ed)? (significantly )?the scope|illegal act", re.I)
AUD_LETTER_PENDING_RE = re.compile(
    r"(file|filed|furnish)\w* (by|as an|in an) amendment|by amendment to this|upon (its )?receipt|"
    r"when (it is |it has been )?received|has not yet (received|provided|furnished)|"
    r"(letter|exhibit 16(\.1)?)[^.]{0,120}(will be|to be) (filed|furnished)", re.I)
AUD_FIRM_EVENT_RE = re.compile(
    r"(combin|merg)\w+ (its |their )?(practice|with|into)|practice (was |has been )?(acquired|combined|merged)|"
    r"(ceas|discontinu)\w+ (its |their )?(operations|audit(ing)? (services|practice)|providing audit)|"
    r"joined [A-Z][^.]{0,60}(LLP|LLC|P\.?C\.?|PLLC)|deregister|no longer registered with the PCAOB|"
    r"(SEC|Commission|PCAOB)[^.]{0,80}(barr|suspend|revok|order)", re.I)
# Going-concern language is in about half the feed, so it gets its own, weaker reason.
AUD_STRESS_SIGNALS = {"nt_10k", "nt_10q", "8k_4.02", "8k_1.03", "8k_2.04", "8k_missed_payment"}
AUD_STRESS_DAYS = 90
AUD_REPEAT_DAYS = 365
AUD_SAME_EVENT_DAYS = 14     # an 8-K/A or follow-up 8-K about the same change is not a second change


def auditor_reasons(r: dict, entry: dict | None, issuer_rows: list[dict]) -> tuple[list[str], list[str]]:
    """Why an Item 4.01 row needs attention (reasons, kept in tier_reason) and why it may be
    routine (flags). Text rules read the 8-K's own Item 4.01 section; history rules read the
    issuer's other rows in the feed. Nothing here drops or hides the row."""
    reasons, flags = [], []
    t = (entry_text(entry, ("4.01",)) or entry_text(entry)) if entry else (r.get("snippet") or "")
    if t:
        if AUD_RESIGNED_RE.search(t):
            reasons.append("auditor_resigned")
        for sent in re.split(r"(?<=[.;])\s+", t):
            if AUD_TOPIC_RE.search(sent) and AUD_POSITIVE_RE.search(sent):
                reasons.append("auditor_reportable_event")
                break
        if AUD_LETTER_PENDING_RE.search(t):
            reasons.append("auditor_letter_pending")
        if AUD_FIRM_EVENT_RE.search(t):
            flags.append("auditor_firm_event")
    d0 = date.fromisoformat(r["filed_date"])
    for o in issuer_rows:
        if o["accession_no"] == r["accession_no"]:
            continue
        gap = (d0 - date.fromisoformat(o["filed_date"])).days
        if o["signal"] == "auditor_change" and AUD_SAME_EVENT_DAYS < gap <= AUD_REPEAT_DAYS:
            reasons.append("auditor_second_change")
        if o["signal"] in AUD_STRESS_SIGNALS and abs(gap) <= AUD_STRESS_DAYS:
            reasons.append("auditor_change_near_stress")
        if o["signal"] == "going_concern" and abs(gap) <= AUD_STRESS_DAYS:
            reasons.append("auditor_change_near_going_concern")
    reasons = sorted(set(reasons))
    if t and not reasons and "auditor_firm_event" not in flags:
        flags.append("routine_auditor_rotation")
    return reasons, flags

# ----------------------------------------------------------------- issuer roll-up

def rollup(rows: list[dict], debt: dict, newest: str) -> list[dict]:
    by_cik: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_cik[r["cik"]].append(r)
    out = []
    for cik, rs in by_cik.items():
        rs.sort(key=lambda r: r["filed_date"])
        best = None
        for i, start in enumerate(rs):
            end_date = (date.fromisoformat(start["filed_date"]) + timedelta(days=CLUSTER_DAYS)).isoformat()
            win = [r for r in rs[i:] if r["filed_date"] <= end_date]
            types: dict[str, list[dict]] = defaultdict(list)
            for r in win:
                types[r["signal"]].append(r)
            strength = 0.0
            for sig, trs in types.items():
                w = TIER_WEIGHT[str(trs[0]["severity_tier"])]
                # A signal type whose every row carries a risk flag counts half.
                strength += w * (0.5 if all(r["risk_flags"] for r in trs) else 1.0)
            n_filings = len({r["accession_no"] for r in win})
            strength += min(3.0, 0.5 * (n_filings - 1))
            cand = (strength, len(win), win, types, n_filings)
            if best is None or cand[:2] > best[:2]:
                best = cand
        strength, n, win, types, n_filings = best
        latest = rs[-1]
        d = debt.get(cik, {})
        out.append({
            "cik": cik, "company": latest["company"], "ticker": latest["ticker"], "sic": latest["sic"],
            "cluster": "yes" if n >= 2 else "no",
            "cluster_strength": f"{strength:.1f}",
            "signals_in_window": n, "filings_in_window": n_filings,
            "signal_types": ";".join(sorted(types)),
            "unflagged_signals": sum(1 for r in win if not r["risk_flags"]),
            "risk_flags": ";".join(sorted({f for r in win for f in r["risk_flags"].split(";") if f})),
            "window_start": win[0]["filed_date"], "window_end": win[-1]["filed_date"],
            "active": "yes" if (date.fromisoformat(newest) - date.fromisoformat(win[-1]["filed_date"])).days <= CLUSTER_DAYS else "no",
            "total_signals": len(rs), "last_filed": latest["filed_date"],
            "funded_debt_usd": f"{d['debt']:.0f}" if d else "",
            "first_signal": rs[0]["signal"], "first_signal_date": rs[0]["filed_date"],
            "bankruptcy_8k_date": next((r["filed_date"] for r in rs if r["signal"] == "8k_1.03"), ""),
            # First Item 1.03 8-K that reports a new petition, not an update in a case that already existed.
            "new_petition_8k_date": next((r["filed_date"] for r in rs if r["signal"] == "8k_1.03"
                                          and "existing_case_update" not in r["risk_flags"].split(";")), ""),
        })
    out.sort(key=lambda x: (x["cluster"] == "yes", float(x["cluster_strength"]), x["signals_in_window"]), reverse=True)
    return out


# ----------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--limit", type=int, help="fetch text for at most this many filings")
    ap.add_argument("--max-minutes", type=float, default=40, help="stop fetching text after this long; rerun to resume")
    ap.add_argument("--refresh-debt", action="store_true")
    ap.add_argument("--recheck-shell", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--report", help="write a JSON run report to this path")
    a = ap.parse_args()

    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua:
        print('ERROR: SEC_USER_AGENT is not set. Format: "Your Name your.email@example.com"', file=sys.stderr)
        return 2
    http = Http(ua)
    t0 = time.monotonic()
    today = datetime.now(timezone.utc).date()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = feed.read_csv()
    if not rows:
        print("No feed rows. Nothing to do.")
        return 0

    # 1. Full text, once per accession.
    by_acc: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_acc[r["accession_no"]].append(r)
    todo = [acc for acc in by_acc if not cache_path(acc).exists()]
    todo.sort(key=lambda acc: (min(int(r["severity_tier"]) for r in by_acc[acc]), by_acc[acc][0]["filed_date"]))
    if a.limit:
        todo = todo[:a.limit]
    patterns = {c["signal"]: c["pattern"] for c in feed.TEXT_SIGNALS}
    fetched, stopped_early = 0, False
    try:
        for acc in todo:
            if (time.monotonic() - t0) / 60 > a.max_minutes:
                stopped_early = True
                break
            entry = build_entry(http, by_acc[acc][0], now)
            # A phrase matched deep inside an exhibit: keep the passage around it.
            for r in by_acc[acc]:
                if r.get("match_in") and r["match_in"] != "filing" and r["signal"] in patterns and r["doc_url"]:
                    t = to_text(http.get(r["doc_url"], ok_missing=True))
                    m = re.search("(?i)" + patterns[r["signal"]], t)
                    if m:
                        a0 = max(0, m.start() - CAP_MATCH_WINDOW // 2)
                        entry.setdefault("matched", {})[r["signal"]] = {
                            "type": r["match_in"], "url": r["doc_url"], "offset": m.start(),
                            "chars_total": len(t), "text": t[a0:a0 + CAP_MATCH_WINDOW]}
            save_cache(entry)
            fetched += 1
        if a.recheck_shell:
            # One-off repair: re-read the cover page of filings whose stored shell answer is "true".
            from distress_text import shell_company_flag
            for acc in by_acc:
                e = load_cache(acc)
                if e and e.get("primary", {}).get("shell_company") == "true" and e["primary"].get("url"):
                    e["primary"]["shell_company"] = shell_company_flag(http.get(e["primary"]["url"], ok_missing=True))
                    save_cache(e)
        debt_doc = load_debt(http, today, a.refresh_debt)
    except FetchError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        print(f"Stopped after {http.count} requests; {fetched} filings cached. Rerun to resume.", file=sys.stderr)
        return 1
    DEBT_JSON.write_text(json.dumps(debt_doc) + "\n", encoding="utf-8")
    debt, xbrl = debt_doc["by_cik"], set(debt_doc["has_xbrl"])

    # 2. Risk flags for every row, recomputed from the cache each run.
    entries = {acc: load_cache(acc) for acc in by_acc}
    shell_ciks = {e["cik"] for e in entries.values() if e and e.get("primary", {}).get("shell_company") == "true"}
    counts: Counter = Counter()
    first_103: dict[str, str] = {}
    for r in rows:
        if r["signal"] == "8k_1.03":
            first_103[r["cik"]] = min(first_103.get(r["cik"], r["filed_date"]), r["filed_date"])
    raised = auditor_attention = 0
    rows_by_cik: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        rows_by_cik[r["cik"]].append(r)
    for r in rows:
        e = entries[r["accession_no"]]
        flags = row_flags(r, e, shell_ciks, debt, xbrl,
                          earlier_103=r["signal"] == "8k_1.03" and first_103[r["cik"]] < r["filed_date"])
        r["risk_flags"] = ";".join(flags)
        counts.update(flags)
        # Tier 3 rows whose own text warns of a possible bankruptcy filing move to Tier 2.
        if str(r["severity_tier"]) == "3" and bankruptcy_warning(e):
            r["severity_tier"], r["tier_reason"] = "2", "bankruptcy_warning"
        if r["signal"] == "auditor_change":
            reasons, aflags = auditor_reasons(r, e, rows_by_cik[r["cik"]])
            r["tier_reason"] = ";".join(reasons)
            if aflags:
                r["risk_flags"] = ";".join(flags + aflags)
                counts.update(aflags)
            auditor_attention += bool(reasons)
        r.setdefault("tier_reason", "")
        raised += r["tier_reason"] == "bankruptcy_warning"
    feed.write_csv(rows)
    feed.write_ts(rows)

    # 3. Issuer roll-up.
    newest = max(r["filed_date"] for r in rows)
    issuers = rollup(rows, debt, newest)
    with ISSUERS_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(issuers[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(issuers)

    truncated = Counter()
    for e in entries.values():
        if not e:
            continue
        for sec in (e["primary"].get("items") or {}).values():
            truncated["8-K item sections cut"] += sec["truncated"]
        truncated["exhibits cut"] += sum(1 for x in e.get("exhibits", []) if x["truncated"])
        truncated["exhibits stored"] += len(e.get("exhibits", []))
        truncated["exhibits over the per-filing limit, not fetched"] += e.get("exhibits_skipped", 0)
    report = {
        "rows": len(rows), "filings": len(by_acc),
        "filings_with_text": sum(1 for e in entries.values() if e),
        "text_fetched_this_run": fetched, "text_still_missing": sum(1 for e in entries.values() if not e),
        "stopped_early": stopped_early,
        "rows_by_signal": dict(Counter(r["signal"] for r in rows).most_common()),
        "rows_by_tier": dict(sorted(Counter(str(r["severity_tier"]) for r in rows).items())),
        "risk_flag_rows": dict(counts.most_common()),
        "rows_raised_to_tier2_bankruptcy_warning": raised,
        "auditor_changes_needing_attention": auditor_attention,
        "rows_with_any_flag": sum(1 for r in rows if r["risk_flags"]),
        "issuers": len(issuers), "clusters": sum(1 for i in issuers if i["cluster"] == "yes"),
        "shell_ciks_from_cover_page": len(shell_ciks),
        "debt_lookup": {"generated": debt_doc["generated"], "periods": debt_doc["periods"],
                        "frames_read": debt_doc["frames_read"], "ciks_with_debt": len(debt),
                        "ciks_in_xbrl": len(xbrl)},
        "truncation": dict(truncated),
        "requests": http.count, "requests_by_host": dict(http.by_host), "retries": http.retries,
        "raw_cache_hits": http.cache_hits, "runtime_seconds": round(time.monotonic() - t0, 1),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
