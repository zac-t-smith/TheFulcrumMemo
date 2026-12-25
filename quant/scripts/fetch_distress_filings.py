#!/usr/bin/env python3
"""
fetch_distress_filings.py: daily feed of SEC filings that signal distress.
==========================================================================

Pulls filings from EDGAR full-text search (efts.sec.gov), classifies them
into distress signals, and writes:

  quant/data/distress_filings.csv   full history, append-only
  src/data/distressRadarFeed.ts     last 180 days, typed, for the site

No LLM calls. Standard library only.

Signals (see quant/DEFERRED.md for the ones left out and why):

  Tier 1  8k_1.03                    8-K Item 1.03, bankruptcy or receivership
          t3                         Form T-3, indenture qualification (exchange offers)
  Tier 2  8k_2.04                    8-K Item 2.04, acceleration / triggering event
          8k_3.01                    8-K Item 3.01, delisting notice
          8k_4.02                    8-K Item 4.02, non-reliance on prior financials
          auditor_change             8-K Item 4.01, change of certifying accountant. Stays
                                     Tier 2; enrich_distress_filings.py records why a change
                                     needs attention (tier_reason) or looks routine (risk flag)
          nt_10k, nt_10q             late annual / quarterly report notice
          going_concern              10-K / 10-Q containing both "substantial doubt" and
                                     "going concern" (a text match, NOT a judgement)
          8k_missed_payment          8-K (1.01/2.04/7.01/8.01) saying a payment was skipped,
                                     deferred, or is inside a grace period
          8k_cro                     8-K Item 5.02 naming a Chief Restructuring Officer
          8k_restructuring_advisor   8-K naming restructuring advisors or counsel
  Tier 3  8k_2.06                    8-K Item 2.06, material impairment
          8k_forbearance             8-K Item 1.01 / 2.03 mentioning forbearance
          8k_rsa                     8-K mentioning a restructuring support agreement
          8k_credit_amendment        8-K Item 1.01 / 2.03 amending, waiving or restating a
                                     credit or loan agreement
          8k_unrestricted_sub        8-K whose own text designates, or moves value into, an
                                     unrestricted or non-guarantor subsidiary
          8k_consent_solicitation    8-K on a consent solicitation or exit consents
          8k_supplemental_indenture  8-K on a supplemental indenture tied to consents,
                                     waivers or stripped covenants

Nothing is dropped for looking like a false alarm. Rows that are probably
routine get a risk flag from enrich_distress_filings.py and stay in the feed.

How it finds them (verified against the live endpoint, Dec 2026):
  - Item-based 8-K signals come from listing EVERY 8-K in the window with
    no search text and reading the `items` field of each hit. That is exact
    (EDGAR's own item tags), not a text match.
  - NT forms and T-3 are listed by form type.
  - going_concern, forbearance and RSA are text searches. The search API
    returns no matched text, so the matched document is fetched to cut a
    snippet.

SEC fair access:
  - User-Agent comes from the SEC_USER_AGENT env var. Never hardcoded.
  - Hard cap of 8 requests/second (one shared throttle for every request).
  - 429 and 5xx are retried with exponential backoff; a request that still
    fails after the last retry stops the run with a non-zero exit.

Usage:
    export SEC_USER_AGENT="Your Name your.email@example.com"
    python quant/scripts/fetch_distress_filings.py                 # last 3 business days, or back
                                                                   # to the newest saved filing
    python quant/scripts/fetch_distress_filings.py --since 2026-09-24 --until 2026-12-22
"""

from __future__ import annotations

import argparse
import csv
import gzip
import html
import json
import os
import re
import sys
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from distress_text import ARCHIVES, MAX_DOC_BYTES, FetchError, Http, split_items, to_text  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CSV_PATH = REPO / "quant" / "data" / "distress_filings.csv"
SCORES_PATH = CSV_PATH.parent / "distress_scores.csv"
CHECKED_PATH = REPO / "quant" / "data" / "distress_text" / "_checked_8k.txt"
TS_PATH = REPO / "src" / "data" / "distressRadarFeed.ts"

SEARCH_URL = "https://efts.sec.gov/LATEST/search-index"
PAGE_SIZE = 100            # the endpoint ignores larger sizes
RESULT_CAP = 9000          # the endpoint errors near 10,000 results; split below this
SNIPPET_MAX = 300
TS_WINDOW_DAYS = 180

FIELDS = [
    "accession_no", "cik", "company", "ticker", "form", "items", "signal",
    "severity_tier", "filed_date", "filing_url", "doc_url", "sic", "snippet",
    "fetched_at", "match_in", "risk_flags", "tier_reason",
]

ITEM_SIGNALS = {            # 8-K item -> (signal, tier)
    "1.03": ("8k_1.03", 1),
    "2.04": ("8k_2.04", 2),
    "3.01": ("8k_3.01", 2),
    "4.01": ("auditor_change", 2),
    "4.02": ("8k_4.02", 2),
    "2.06": ("8k_2.06", 3),
}
FORM_SIGNALS = {            # root form -> (signal, tier)
    "T-3": ("t3", 1),
    "NT 10-K": ("nt_10k", 2),
    "NT 10-Q": ("nt_10q", 2),
}

# 8-K signals found by phrase search, then confirmed by a pattern in the matched
# document. `items`: the 8-K must carry one of these (None = any). `exhibits`:
# which exhibit types may carry the match when the 8-K's own text does not
# ("" = none). A row matched only in an exhibit is kept and marked, never dropped.
_PAY = r"(scheduled |semi-?annual |quarterly |required )?"
TEXT_SIGNALS = [
    dict(signal="8k_forbearance", tier=3, items={"1.01", "2.03"}, exhibits=r"^EX-",
         queries=['"forbearance"'], pattern=r"forbearance"),
    dict(signal="8k_rsa", tier=3, items=None, exhibits=r"^EX-",
         queries=['"restructuring support agreement"'], pattern=r"restructuring\s+support\s+agreement"),
    dict(signal="8k_missed_payment", tier=2, items={"1.01", "2.04", "7.01", "8.01"}, exhibits=r"^EX-99",
         queries=['"grace period" "interest payment"', '"elected not to make"',
                  '"deferred the interest payment"', '"not make the interest payment"'],
         pattern=(r"(elected|determined|decided|chose|chosen) not to (make|pay)\b[^.]{0,120}"
                  r"(interest|principal|coupon|payments? (due|on|under)|notes|loans?|debentures)"
                  r"|deferr\w+ (the |its |such )?" + _PAY + r"interest payment"
                  r"|(did|will|would) not (make|pay) (the |its |a |such )?" + _PAY + r"(interest|principal|coupon)"
                  r"|grace period.{0,250}(interest payment|payment of interest)"
                  r"|(interest payment|payment of interest).{0,250}grace period")),
    dict(signal="8k_cro", tier=2, items={"5.02"}, exhibits=r"^EX-99",
         queries=['"Chief Restructuring Officer"'], pattern=r"chief restructuring officer"),
    dict(signal="8k_restructuring_advisor", tier=2, items=None, exhibits=r"^EX-99",
         queries=['"restructuring advisor"', '"restructuring advisors"', '"restructuring counsel"'],
         pattern=r"restructuring (advisors?|advisers?|counsel)"),
    dict(signal="8k_unrestricted_sub", tier=3, items=None, exhibits="",
         queries=['"unrestricted subsidiary"', '"unrestricted subsidiaries"',
                  '"non-guarantor subsidiary"', '"non-guarantor subsidiaries"'],
         # An actual designation or transfer, not the covenant list every indenture summary
         # carries ("the indenture limits the ability to ... designate unrestricted subsidiaries").
         pattern=(r"(designated|designation of)\b[^.]{0,140}\bas (an? )?[\"“”]?unrestricted subsidiar"
                  r"|(has|have|was|were|been) designated [^.]{0,60}unrestricted subsidiar"
                  r"|(transferred|contributed|assigned|conveyed|dropped down)\b[^.]{0,140}\b(to|into) "
                  r"(an? |one or more |certain |the |its |our )?(newly (formed|created) )?(unrestricted|non-guarantor) subsidiar")),
    dict(signal="8k_consent_solicitation", tier=3, items=None, exhibits=r"^EX-99",
         queries=['"consent solicitation"', '"exit consent"', '"exit consents"'],
         # Debt consents only: a "proxy statement/prospectus/consent solicitation statement"
         # is a shareholder vote on a merger, not a move against noteholders.
         pattern=(r"exit consents?"
                  r"|(?<!prospectus/)(?<!prospectus / )consent solicitations?(?! statement/).{0,300}"
                  r"(\bnotes\b|indenture|debentures|noteholders|holders of (the|its|our) )"
                  r"|(\bnotes\b|indenture|debentures|noteholders).{0,300}(?<!prospectus/)(?<!prospectus / )consent solicitations?")),
    dict(signal="8k_supplemental_indenture", tier=3, items=None, exhibits="",
         queries=['"supplemental indenture"'],
         pattern=(r"supplemental indenture.{0,400}(proposed amendments|requisite consents?|consent solicitation"
                  r"|exit consents?|eliminat\w+ (substantially all|certain|most)|waiv\w+ (of )?(certain |any |the )?(defaults?|events? of default|covenants?|provisions))"
                  r"|(proposed amendments|requisite consents?|consent solicitation|exit consents?"
                  r"|eliminat\w+ (substantially all|certain|most)|waiv\w+ (of )?(certain |any |the )?(defaults?|events? of default|covenants?|provisions)).{0,400}supplemental indenture")),
]

# 8-K Item 1.01 / 2.03 filings are read directly for credit-agreement changes,
# because the wording varies too much for a phrase search.
AMEND_ITEMS = {"1.01", "2.03"}
AMEND_RE = re.compile(
    r"(amendment|amended and restated|amend(s|ing)|amended (the|its|that certain|certain)|waiver|modification|forbearance)\b.{0,140}\b"
    r"(credit agreement|credit facility|loan agreement|loan and security agreement|term loan"
    r"|revolving (credit|loan)|note purchase agreement|financing agreement)", re.I)


# ----------------------------------------------------------------- search

def search(http: Http, since: date, until: date, forms: str, q: str | None = None) -> list[dict]:
    """Every hit for a query, splitting the date window if it nears the result cap."""
    params = {"forms": forms, "dateRange": "custom",
              "startdt": since.isoformat(), "enddt": until.isoformat()}
    if q:
        params["q"] = q
    first = http.json(SEARCH_URL + "?" + urlencode(params))
    if "hits" not in first:
        raise FetchError(f"unexpected search response for {params}: {str(first)[:300]}")
    total = int(first["hits"]["total"]["value"])
    relation = first["hits"]["total"].get("relation", "eq")
    if total >= RESULT_CAP or relation != "eq":
        if since >= until:
            raise FetchError(f"{total}+ results on a single day for {params}; cannot page past the cap")
        mid = since + (until - since) // 2
        return search(http, since, mid, forms, q) + search(http, mid + timedelta(days=1), until, forms, q)
    hits = list(first["hits"]["hits"])
    while len(hits) < total:
        page = http.json(SEARCH_URL + "?" + urlencode(dict(params, **{"from": len(hits)})))
        got = page.get("hits", {}).get("hits", [])
        if not got:
            break
        hits.extend(got)
    if len(hits) != total:
        raise FetchError(f"search said {total} results but returned {len(hits)} for {params}")
    return hits


_TICKER_RE = re.compile(r"\(([A-Z0-9][A-Z0-9.\-]*(?:,\s*[A-Z0-9][A-Z0-9.\-]*)*)\)\s*\(CIK")


def parse_hit(hit: dict) -> dict:
    """Flatten one search hit into the fields this feed uses."""
    s = hit["_source"]
    adsh = s["adsh"]
    doc = hit["_id"].split(":", 1)[1] if ":" in hit["_id"] else ""
    cik = (s.get("ciks") or [""])[0]
    name = (s.get("display_names") or [""])[0]
    m = _TICKER_RE.search(name)
    ticker = m.group(1).split(",")[0].strip() if m else ""
    company = re.sub(r"\s+", " ", re.split(r"\s+\((?:[A-Z0-9.\-, ]+\)\s+\()?CIK", name)[0]).strip()
    base = f"{ARCHIVES}/data/{cik.lstrip('0') or '0'}/{adsh.replace('-', '')}"
    form = s.get("form") or ""
    return {
        "accession_no": adsh,
        "cik": cik.lstrip("0") or "0",
        "company": company,
        "ticker": ticker,
        "form": form,
        "root_form": (s.get("root_forms") or [form])[0],
        "items": [i for i in (s.get("items") or []) if i],
        "filed_date": s.get("file_date") or "",
        "filing_url": f"{base}/{adsh}-index.htm",
        "doc_url": f"{base}/{doc}" if doc else "",
        "sic": (s.get("sics") or [""])[0],
        "file_type": s.get("file_type") or "",
        "is_primary": (s.get("file_type") or "") == form,
    }


def by_filing(hits: list[dict]) -> dict[str, dict]:
    """One entry per accession number, preferring the filing's main document."""
    out: dict[str, dict] = {}
    for h in hits:
        p = parse_hit(h)
        cur = out.get(p["accession_no"])
        if cur is None or (p["is_primary"] and not cur["is_primary"]):
            out[p["accession_no"]] = p
    return out


# ----------------------------------------------------------------- snippets

def clip(text: str, start: int) -> str:
    """Up to SNIPPET_MAX characters from the start of the sentence holding `start`."""
    lo = max(0, start - 160)
    back = text[lo:start]
    cut = max(back.rfind(". "), back.rfind("; "))
    begin = lo + cut + 2 if cut >= 0 else start
    s = text[begin:begin + SNIPPET_MAX].strip()
    if len(text) > begin + SNIPPET_MAX and len(s) == SNIPPET_MAX:
        s = s[:SNIPPET_MAX - 1].rstrip() + "…"
    return s


_XREF_RE = re.compile(r"^[.:]?\s*(of|above|below|is|are|and|or|hereof|herein|in)\b|^\s*[,)”\"]", re.I)


def snippet_item(text: str, item: str) -> str:
    """Text under the 'Item X.XX' heading, skipping cross-references to it."""
    ms = list(re.finditer(r"(?i)\bitem\s*" + re.escape(item) + r"\b", text))
    if not ms:
        return ""
    m = next((x for x in ms if not _XREF_RE.match(text[x.end():x.end() + 12])), ms[0])
    s = text[m.start():m.start() + SNIPPET_MAX].strip()
    return s[:SNIPPET_MAX - 1].rstrip() + "…" if len(text) > m.start() + SNIPPET_MAX else s


def snippet_regex(text: str, pattern: str) -> str:
    m = re.search("(?i)" + pattern, text)
    return clip(text, m.start()) if m else ""


def snippet_going_concern(text: str) -> str:
    """The first 'substantial doubt' that sits near 'going concern'."""
    low = text.lower()
    for m in re.finditer(r"substantial doubt", low):
        if "going concern" in low[max(0, m.start() - 250):m.end() + 250]:
            return clip(text, m.start())
    return ""


_NT_RE = re.compile(r"(?is)part\s+iii\b.{0,40}?narrative\b(.{0,500}?prescribed\s+time\s+period\.?\)?)?")


def snippet_nt(text: str) -> str:
    """The filer's own explanation: what follows the Part III instruction on Form 12b-25."""
    m = _NT_RE.search(text)
    if not m:
        return ""
    s = re.sub(r"^[\s:.\-–—)]+", "", text[m.end():m.end() + SNIPPET_MAX + 20])[:SNIPPET_MAX].strip()
    return s[:SNIPPET_MAX - 1].rstrip() + "…" if len(s) == SNIPPET_MAX else s


# ----------------------------------------------------------------- collect

def collect(http: Http, since: date, until: date, have: set, checked: set) -> tuple[list[dict], dict]:
    """All signal rows for the window, with snippets. Returns (rows, stats).

    `have`: (accession, signal) keys already saved; their documents are not fetched again.
    `checked`: 8-K accessions already read for credit-agreement changes; updated in place.
    """
    stats: dict = {"window": [since.isoformat(), until.isoformat()], "listed": {},
                   "no_snippet": Counter(), "skipped": Counter()}
    per_day: Counter = Counter()
    found: dict[tuple[str, str], dict] = {}      # (accession, signal) -> row
    need_doc: list[tuple[tuple[str, str], str, str]] = []   # (key, kind, arg)

    def add(p: dict, signal: str, tier: int, kind: str, arg: str = "", match_in: str = "filing") -> None:
        key = (p["accession_no"], signal)
        if key in found:
            return
        found[key] = {
            "accession_no": p["accession_no"], "cik": p["cik"], "company": p["company"],
            "ticker": p["ticker"], "form": p["form"], "items": ",".join(p["items"]),
            "signal": signal, "severity_tier": tier, "filed_date": p["filed_date"],
            "filing_url": p["filing_url"], "doc_url": p["doc_url"], "sic": p["sic"],
            "snippet": "", "fetched_at": "", "match_in": match_in, "risk_flags": "", "tier_reason": "",
        }
        if kind and p["doc_url"] and key not in have:
            need_doc.append((key, kind, arg))

    # 1. Every 8-K in the window; item tags decide the signal.
    eightk = by_filing(search(http, since, until, "8-K"))
    stats["listed"]["8-K filings"] = len(eightk)
    for p in eightk.values():
        per_day[p["filed_date"]] += 1
        for item in p["items"]:
            if item in ITEM_SIGNALS:
                sig, tier = ITEM_SIGNALS[item]
                add(p, sig, tier, "item", item)
    stats["search_8k_by_day"] = dict(per_day)

    # 2. Late-filing notices and T-3, by form type.
    forms = by_filing(search(http, since, until, "NT 10-K,NT 10-Q,T-3"))
    stats["listed"]["NT 10-K / NT 10-Q / T-3 filings"] = len(forms)
    for p in forms.values():
        root = p["root_form"] if p["root_form"] in FORM_SIGNALS else p["form"].replace("/A", "")
        if root in FORM_SIGNALS:
            sig, tier = FORM_SIGNALS[root]
            add(p, sig, tier, "nt" if root.startswith("NT") else "")

    # 3. 8-K phrase searches. Each match is confirmed against the document below.
    for cfg in TEXT_SIGNALS:
        sig = cfg["signal"]
        hits_by_acc: dict[str, list[dict]] = {}
        for q in cfg["queries"]:
            for h in search(http, since, until, "8-K", q):
                p = parse_hit(h)
                hits_by_acc.setdefault(p["accession_no"], []).append(p)
        stats["listed"][f"{sig}: 8-K filings matching the phrase"] = len(hits_by_acc)
        for acc, plist in hits_by_acc.items():
            tagged = eightk.get(acc, plist[0])
            if cfg["items"] and not (cfg["items"] & set(tagged["items"])):
                stats["skipped"][f"{sig}: phrase present, 8-K lacks the required item"] += 1
                continue
            pick = next((p for p in plist if p["is_primary"]), None)
            where = "filing"
            if pick is None and cfg["exhibits"]:
                pick = next((p for p in plist if re.match(cfg["exhibits"], p["file_type"], re.I)), None)
                where = pick["file_type"] if pick else ""
            if pick is None:
                stats["skipped"][f"{sig}: phrase only in an exhibit type that is boilerplate for this signal"] += 1
                continue
            add(dict(pick, items=tagged["items"]), sig, cfg["tier"], "confirm", cfg["pattern"], where)

    # 4. Going-concern language in annual and quarterly reports.
    gc = by_filing(search(http, since, until, "10-K,10-Q", '"substantial doubt" "going concern"'))
    stats["listed"]["10-K / 10-Q filings with both phrases"] = len(gc)
    for p in gc.values():
        add(p, "going_concern", 2, "gc")

    # 5. Snippets: one document fetch per (filing, document), shared across signals.
    cache: dict[str, str] = {}

    def doc_text(url: str) -> str:
        if url not in cache:
            cache[url] = to_text(http.get(url, ok_missing=True))
            if len(cache) > 40:                      # keep memory flat on long backfills
                cache.pop(next(iter(cache)))
        return cache[url]

    for key, kind, arg in need_doc:
        row = found[key]
        text = doc_text(row["doc_url"])
        if kind == "item":
            row["snippet"] = snippet_item(text, arg)
        elif kind == "confirm":
            row["snippet"] = snippet_regex(text, arg)
            if not row["snippet"]:
                # The phrase is in the document but not in the shape that makes it this signal.
                stats["skipped"][f"{row['signal']}: phrase present, confirming pattern absent"] += 1
                del found[key]
                continue
        elif kind == "gc":
            row["snippet"] = snippet_going_concern(text)
        elif kind == "nt":
            row["snippet"] = snippet_nt(text)
        if not row["snippet"]:
            stats["no_snippet"][row["signal"]] += 1

    # 6. Credit-agreement changes: read each new Item 1.01 / 2.03 8-K once.
    read = 0
    for acc, p in eightk.items():
        if not (AMEND_ITEMS & set(p["items"])) or acc in checked or (acc, "8k_credit_amendment") in have:
            continue
        text = doc_text(p["doc_url"]) if p["doc_url"] else ""
        sections = split_items(text)
        body = " ".join(sections[i] for i in sorted(AMEND_ITEMS) if i in sections) or text
        m = AMEND_RE.search(body)
        read += 1
        checked.add(acc)
        if m:
            add(p, "8k_credit_amendment", 3, "")
            found[(acc, "8k_credit_amendment")]["snippet"] = clip(body, m.start())
    stats["listed"]["8-K Item 1.01 / 2.03 filings read for credit-agreement changes"] = read

    rows = sorted(found.values(), key=lambda r: (r["filed_date"], r["accession_no"], r["signal"]))
    return rows, stats


# ----------------------------------------------------------------- daily index cross-check

def index_counts(http: Http, since: date, until: date) -> dict[str, dict[str, int]]:
    """Distinct filings per form type per day from EDGAR's daily form index."""
    want = {"8-K", "8-K/A", "NT 10-K", "NT 10-K/A", "NT 10-Q", "NT 10-Q/A", "T-3", "T-3/A"}
    out: dict[str, dict[str, int]] = {}
    d = since
    while d <= until:
        if d.weekday() < 5:
            q = (d.month - 1) // 3 + 1
            # A day with no index (holiday, or not posted yet: it lands about 10 PM
            # Eastern) answers 403 on this path, not 404.
            raw = http.get(f"{ARCHIVES}/daily-index/{d.year}/QTR{q}/form.{d:%Y%m%d}.idx",
                           ok_missing=True, missing=(403, 404))
            if raw:
                seen: dict[str, set] = {}
                for line in raw.decode("latin-1").splitlines():
                    m = re.match(r"^(\S+(?: \S+)*)\s{2,}.*\s(edgar/data/\S+)\s*$", line)
                    if m and m.group(1) in want:
                        seen.setdefault(m.group(1), set()).add(m.group(2).rsplit("/", 1)[-1])
                out[d.isoformat()] = {k: len(v) for k, v in seen.items()}
        d += timedelta(days=1)
    return out


# ----------------------------------------------------------------- outputs

def read_csv() -> list[dict]:
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in FIELDS:
            r.setdefault(k, "")
    return rows


def write_csv(rows: list[dict]) -> None:
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def append_csv(new_rows: list[dict]) -> None:
    """Append rows. If the file predates a column, rewrite it once with the current header."""
    header = []
    if CSV_PATH.exists():
        with CSV_PATH.open(newline="", encoding="utf-8") as f:
            header = next(csv.reader(f), [])
    if header != FIELDS:
        write_csv(read_csv() + new_rows)
        return
    with CSV_PATH.open("a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n").writerows(new_rows)


def read_checked() -> set:
    if not CHECKED_PATH.exists():
        return set()
    return {ln.strip() for ln in CHECKED_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()}


def write_checked(checked: set) -> None:
    CHECKED_PATH.parent.mkdir(parents=True, exist_ok=True)
    CHECKED_PATH.write_text("\n".join(sorted(checked)) + "\n", encoding="utf-8")


def load_scores() -> dict[str, dict]:
    """Latest score per accession number from quant/data/distress_scores.csv, shaped for the site feed."""
    if not SCORES_PATH.exists():
        return {}
    out: dict[str, dict] = {}
    with SCORES_PATH.open(newline="", encoding="utf-8") as f:
        for r in sorted(csv.DictReader(f), key=lambda r: r.get("scored_at", "")):
            out[r["accession_no"]] = {
                "verdict": r["verdict"], "confidence": r["confidence"],
                "playbookTags": [x for x in r["playbook_tags"].split(";") if x],
                "reason": r["reason"], "keyQuote": r["key_quote"], "keyQuoteSource": r["key_quote_source"],
                "quoteVerified": r["quote_verified"] == "yes", "nextCheck": r["next_check"],
                "passesRun": int(r["passes_run"] or 1), "model": r["model"],
                "promptVersion": r["prompt_version"], "scoredAt": r["scored_at"],
            }
    return out


def write_ts(rows: list[dict]) -> int:
    """Rewrite the site feed from the CSV: the 180 days up to the newest filing."""
    if not rows:
        return 0
    scores = load_scores()
    newest = max(r["filed_date"] for r in rows)
    cutoff = (date.fromisoformat(newest) - timedelta(days=TS_WINDOW_DAYS)).isoformat()
    keep = sorted((r for r in rows if r["filed_date"] > cutoff),
                  key=lambda r: (int(r["severity_tier"]), r["accession_no"], r["signal"]))
    keep.sort(key=lambda r: r["filed_date"], reverse=True)   # newest first, most severe first within a day
    generated = max(r["fetched_at"] for r in rows)
    lines = [
        "// AUTO-GENERATED by quant/scripts/fetch_distress_filings.py. Do not edit by hand.",
        "// SEC filings that signal distress, newest first, last 180 days.",
        "// Full history: quant/data/distress_filings.csv. Source: SEC EDGAR.",
        "",
        "// Scores are stored once per filing and joined onto the rows below; one array literal holding",
        "// both is more than the TypeScript checker will take.",
        "",
        "import type { DistressFiling, DistressScore } from './types';",
        "",
        f"export const distressRadarFeedGeneratedAt = {json.dumps(generated)};",
        "",
        "// Claude's verdict per filing, keyed by accession number. See quant/data/distress_scores.csv.",
        "export const distressRadarScores: Record<string, DistressScore> = {",
    ]
    for acc in sorted({r["accession_no"] for r in keep}):
        if acc in scores:
            lines.append(f"  {json.dumps(acc)}: " + json.dumps(scores[acc], ensure_ascii=False) + ",")
    lines += ["};", "", "const rows: Omit<DistressFiling, 'score'>[] = ["]
    for r in keep:
        obj = {
            "accessionNo": r["accession_no"], "cik": r["cik"], "company": r["company"],
            "ticker": r["ticker"] or None, "form": r["form"],
            "items": [i for i in r["items"].split(",") if i], "signal": r["signal"],
            "severityTier": int(r["severity_tier"]), "filedDate": r["filed_date"],
            "filingUrl": r["filing_url"], "docUrl": r["doc_url"] or None,
            "sic": r["sic"] or None, "snippet": r["snippet"], "fetchedAt": r["fetched_at"],
            "matchIn": r.get("match_in") or "filing",
            "riskFlags": [x for x in (r.get("risk_flags") or "").split(";") if x],
            "tierReason": r.get("tier_reason") or None,
        }
        lines.append("  " + json.dumps(obj, ensure_ascii=False) + ",")
    lines += ["];", "",
              "export const distressRadarFeed: DistressFiling[] = rows.map((r) => ({",
              "  ...r,", "  score: distressRadarScores[r.accessionNo] ?? null,", "}));", ""]
    TS_PATH.write_text("\n".join(lines), encoding="utf-8")
    return len(keep)


# ----------------------------------------------------------------- main

def last_business_days(n: int, today: date) -> date:
    d, left = today, n - 1
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    while left > 0:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            left -= 1
    return d


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--since", help="first filing date, YYYY-MM-DD (default: 3 business days back)")
    ap.add_argument("--until", help="last filing date, YYYY-MM-DD (default: today, UTC)")
    ap.add_argument("--verify-index", action="store_true",
                    help="cross-check filing counts against EDGAR's daily form index")
    ap.add_argument("--report", help="write a JSON run report to this path")
    ap.add_argument("--dry-run", action="store_true", help="fetch and report, write nothing")
    a = ap.parse_args()

    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua:
        print('ERROR: SEC_USER_AGENT is not set. Format: "Your Name your.email@example.com"', file=sys.stderr)
        return 2

    today = datetime.now(timezone.utc).date()
    until = date.fromisoformat(a.until) if a.until else today
    if a.since:
        since = date.fromisoformat(a.since)
    else:
        since = last_business_days(3, until)
        # Catch up after missed runs: reach back to the newest filing already saved,
        # but never more than 30 days (use --since for anything longer).
        saved = [r["filed_date"] for r in read_csv() if r["filed_date"] <= until.isoformat()]
        if saved:
            since = max(min(since, date.fromisoformat(max(saved))), until - timedelta(days=30))
    if since > until:
        print("ERROR: --since is after --until", file=sys.stderr)
        return 2

    http = Http(ua)
    t0 = time.monotonic()
    existing = read_csv()
    have = {(r["accession_no"], r["signal"]) for r in existing}
    checked = read_checked()
    try:
        rows, stats = collect(http, since, until, have, checked)
        index = index_counts(http, since, until) if a.verify_index else {}
    except FetchError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        print(f"Stopped after {http.count} requests. Nothing was written.", file=sys.stderr)
        return 1

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new = [dict(r, fetched_at=now) for r in rows if (r["accession_no"], r["signal"]) not in have]

    ts_rows = 0
    if not a.dry_run:
        if new:
            append_csv(new)
        write_checked(checked)
        if new or not TS_PATH.exists():
            ts_rows = write_ts(read_csv())

    runtime = round(time.monotonic() - t0, 1)
    tiers = Counter(int(r["severity_tier"]) for r in new)
    signals = Counter(r["signal"] for r in new)
    companies = Counter((r["company"], r["ticker"]) for r in new)
    report = {
        "window": stats["window"], "found": len(rows), "new": len(new),
        "new_by_tier": {str(k): tiers[k] for k in (1, 2, 3)},
        "new_by_signal": dict(signals.most_common()),
        "new_with_ticker": sum(1 for r in new if r["ticker"]),
        "top_companies": [{"company": c, "ticker": t, "rows": n} for (c, t), n in companies.most_common(10)],
        "listed": stats["listed"], "skipped": dict(stats["skipped"]), "no_snippet": dict(stats["no_snippet"]),
        "requests": http.count, "requests_by_host": dict(http.by_host), "retries": http.retries,
        "runtime_seconds": runtime, "csv_rows_total": len(existing) + (0 if a.dry_run else len(new)),
        "ts_rows": ts_rows, "index_check": index,
    }
    if a.verify_index and index:
        mine = stats["search_8k_by_day"]
        diffs = {d: {"index": c.get("8-K", 0) + c.get("8-K/A", 0), "search": mine.get(d, 0)}
                 for d, c in index.items() if c.get("8-K", 0) + c.get("8-K/A", 0) != mine.get(d, 0)}
        report["index_days_checked"] = len(index)
        report["index_8k_total"] = sum(c.get("8-K", 0) + c.get("8-K/A", 0) for c in index.values())
        report["search_8k_total_same_days"] = sum(mine.get(d, 0) for d in index)
        report["index_days_that_disagree"] = diffs
    print(json.dumps({k: v for k, v in report.items() if k != "index_check"}, indent=2, ensure_ascii=False))
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # Machine-readable line for the workflow.
    print(f"NEW_FILINGS={len(new)} NEW_T1={tiers[1]} NEW_T2={tiers[2]} NEW_T3={tiers[3]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
