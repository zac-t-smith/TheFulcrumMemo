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

  Tier 1  8k_1.03          8-K Item 1.03, bankruptcy or receivership
          t3               Form T-3, indenture qualification (exchange offers)
  Tier 2  8k_2.04          8-K Item 2.04, acceleration / triggering event
          8k_3.01          8-K Item 3.01, delisting notice
          8k_4.02          8-K Item 4.02, non-reliance on prior financials
          nt_10k, nt_10q   late annual / quarterly report notice
          going_concern    10-K / 10-Q containing both "substantial doubt"
                           and "going concern" (text match, NOT a judgement
                           that doubt exists; read the snippet)
  Tier 3  8k_2.06          8-K Item 2.06, material impairment
          8k_forbearance   8-K with Item 1.01 or 2.03 whose own text (not just
                           an exhibit) mentions forbearance
          8k_rsa           same, mentioning a restructuring support agreement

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

REPO = Path(__file__).resolve().parents[2]
CSV_PATH = REPO / "quant" / "data" / "distress_filings.csv"
TS_PATH = REPO / "src" / "data" / "distressRadarFeed.ts"

SEARCH_URL = "https://efts.sec.gov/LATEST/search-index"
ARCHIVES = "https://www.sec.gov/Archives/edgar"
PAGE_SIZE = 100            # the endpoint ignores larger sizes
RESULT_CAP = 9000          # the endpoint errors near 10,000 results; split below this
MIN_INTERVAL = 1.0 / 7.0   # ~7 requests/second, under the 8/s cap
MAX_ATTEMPTS = 7           # 1 try + 6 retries: waits 2, 4, 8, 16, 32, 60 s
MAX_DOC_BYTES = 25_000_000
SNIPPET_MAX = 300
TS_WINDOW_DAYS = 180

FIELDS = [
    "accession_no", "cik", "company", "ticker", "form", "items", "signal",
    "severity_tier", "filed_date", "filing_url", "doc_url", "sic", "snippet",
    "fetched_at",
]

ITEM_SIGNALS = {            # 8-K item -> (signal, tier)
    "1.03": ("8k_1.03", 1),
    "2.04": ("8k_2.04", 2),
    "3.01": ("8k_3.01", 2),
    "4.02": ("8k_4.02", 2),
    "2.06": ("8k_2.06", 3),
}
FORM_SIGNALS = {            # root form -> (signal, tier)
    "T-3": ("t3", 1),
    "NT 10-K": ("nt_10k", 2),
    "NT 10-Q": ("nt_10q", 2),
}
TEXT_8K = {                 # signal -> (search text, regex for the snippet)
    "8k_forbearance": ('"forbearance"', r"forbearance"),
    "8k_rsa": ('"restructuring support agreement"', r"restructuring\s+support\s+agreement"),
}
TEXT_8K_ITEMS = {"1.01", "2.03"}


class FetchError(RuntimeError):
    pass


# ----------------------------------------------------------------- HTTP

class Http:
    """One throttle and one retry policy for every request the script makes."""

    def __init__(self, user_agent: str):
        self.ua = user_agent
        self.count = 0
        self.retries = 0
        self.by_host: Counter = Counter()
        self._last = 0.0

    def get(self, url: str, ok_missing: bool = False, missing: tuple = (404,)) -> bytes | None:
        host = url.split("/")[2]
        last_err = ""
        for attempt in range(MAX_ATTEMPTS):
            wait = MIN_INTERVAL - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            self.count += 1
            self.by_host[host] += 1
            try:
                req = Request(url, headers={"User-Agent": self.ua, "Accept-Encoding": "gzip"})
                with urlopen(req, timeout=90) as r:
                    body = r.read(MAX_DOC_BYTES + 1)
                    if r.headers.get("Content-Encoding", "").lower() == "gzip":
                        body = gzip.decompress(body) if len(body) <= MAX_DOC_BYTES else body
                    return body
            except HTTPError as e:
                if ok_missing and e.code in missing:
                    return None
                last_err = f"HTTP {e.code}"
                if e.code not in (429, 500, 502, 503, 504):
                    break
            except (URLError, TimeoutError, ConnectionError, OSError) as e:
                last_err = f"{type(e).__name__}: {e}"
            if attempt < MAX_ATTEMPTS - 1:
                self.retries += 1
                time.sleep(min(60, 2 ** (attempt + 1)))
        raise FetchError(f"giving up on {url} after {attempt + 1} attempt(s): {last_err}")

    def json(self, url: str) -> dict:
        body = self.get(url)
        try:
            return json.loads(body)
        except (ValueError, TypeError) as e:
            raise FetchError(f"non-JSON response from {url}: {e}")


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

_DROP_RE = re.compile(r"(?is)<(script|style|ix:header)\b.*?</\1>")
_TAG_RE = re.compile(r"(?s)<[^>]+>")


def to_text(raw: bytes) -> str:
    t = raw.decode("utf-8", errors="replace")
    t = _DROP_RE.sub(" ", t)
    t = _TAG_RE.sub(" ", t)
    t = html.unescape(t).replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip()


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

def collect(http: Http, since: date, until: date) -> tuple[list[dict], dict]:
    """All signal rows for the window, with snippets. Returns (rows, stats)."""
    stats: dict = {"window": [since.isoformat(), until.isoformat()], "listed": {},
                   "no_snippet": Counter(), "skipped": Counter()}
    per_day: Counter = Counter()
    found: dict[tuple[str, str], dict] = {}      # (accession, signal) -> row
    need_doc: list[tuple[tuple[str, str], str, str]] = []   # (key, kind, arg)

    def add(p: dict, signal: str, tier: int, kind: str, arg: str = "") -> None:
        key = (p["accession_no"], signal)
        if key in found:
            return
        found[key] = {
            "accession_no": p["accession_no"], "cik": p["cik"], "company": p["company"],
            "ticker": p["ticker"], "form": p["form"], "items": ",".join(p["items"]),
            "signal": signal, "severity_tier": tier, "filed_date": p["filed_date"],
            "filing_url": p["filing_url"], "doc_url": p["doc_url"], "sic": p["sic"],
            "snippet": "", "fetched_at": "",
        }
        if kind and p["doc_url"]:
            need_doc.append((key, kind, arg))

    # 1. Every 8-K in the window; item tags decide the signal.
    eightk = by_filing(search(http, since, until, "8-K"))
    stats["listed"]["8-K filings"] = len(eightk)
    for p in eightk.values():
        per_day[p["filed_date"]] += 1
        for item in p["items"]:
            if item in ITEM_SIGNALS:
                # Item 3.01 filed with Item 5.01 (change in control) and no 1.03 is a
                # company delisting because it was acquired, not a listing failure.
                if item == "3.01" and "5.01" in p["items"] and "1.03" not in p["items"]:
                    stats["skipped"]["8k_3.01 filed with a change in control (acquired)"] += 1
                    continue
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

    # 3. 8-K text matches, kept only when the filing carries Item 1.01 or 2.03.
    for sig, (q, pattern) in TEXT_8K.items():
        hits = by_filing(search(http, since, until, "8-K", q))
        kept = 0
        for acc, p in hits.items():
            tagged = eightk.get(acc, p)
            if TEXT_8K_ITEMS & set(tagged["items"]):
                # Keep only when the 8-K itself uses the term. A match that sits
                # only in an attached exhibit is usually credit-agreement boilerplate.
                if not p["is_primary"]:
                    stats["skipped"][f"{sig} term only in an exhibit"] += 1
                    continue
                kept += 1
                add(dict(p, items=tagged["items"]), sig, 3, "regex", pattern)
        stats["listed"][f"8-K filings matching {q}"] = len(hits)
        stats["listed"][f"8-K filings matching {q} with Item 1.01 or 2.03, term in the 8-K itself"] = kept

    # 4. Going-concern language in annual and quarterly reports.
    gc = by_filing(search(http, since, until, "10-K,10-Q", '"substantial doubt" "going concern"'))
    stats["listed"]["10-K / 10-Q filings with both phrases"] = len(gc)
    for p in gc.values():
        add(p, "going_concern", 2, "gc")

    # 5. Snippets: one document fetch per (filing, document), shared across signals.
    cache: dict[str, str] = {}
    for key, kind, arg in need_doc:
        row = found[key]
        url = row["doc_url"]
        if url not in cache:
            raw = http.get(url, ok_missing=True)
            cache[url] = to_text(raw) if raw and len(raw) <= MAX_DOC_BYTES else ""
            if len(cache) > 40:                      # keep memory flat on long backfills
                cache.pop(next(iter(cache)))
        text = cache.get(url, "")
        if kind == "item":
            row["snippet"] = snippet_item(text, arg)
        elif kind == "regex":
            row["snippet"] = snippet_regex(text, arg)
        elif kind == "gc":
            row["snippet"] = snippet_going_concern(text)
        elif kind == "nt":
            row["snippet"] = snippet_nt(text)
        if not row["snippet"]:
            stats["no_snippet"][row["signal"]] += 1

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
        return list(csv.DictReader(f))


def append_csv(new_rows: list[dict]) -> None:
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    fresh = not CSV_PATH.exists()
    with CSV_PATH.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        if fresh:
            w.writeheader()
        w.writerows(new_rows)


def write_ts(rows: list[dict]) -> int:
    """Rewrite the site feed from the CSV: the 180 days up to the newest filing."""
    if not rows:
        return 0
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
        "import type { DistressFiling } from './types';",
        "",
        f"export const distressRadarFeedGeneratedAt = {json.dumps(generated)};",
        "",
        "export const distressRadarFeed: DistressFiling[] = [",
    ]
    for r in keep:
        obj = {
            "accessionNo": r["accession_no"], "cik": r["cik"], "company": r["company"],
            "ticker": r["ticker"] or None, "form": r["form"],
            "items": [i for i in r["items"].split(",") if i], "signal": r["signal"],
            "severityTier": int(r["severity_tier"]), "filedDate": r["filed_date"],
            "filingUrl": r["filing_url"], "docUrl": r["doc_url"] or None,
            "sic": r["sic"] or None, "snippet": r["snippet"], "fetchedAt": r["fetched_at"],
        }
        lines.append("  " + json.dumps(obj, ensure_ascii=False) + ",")
    lines += ["];", ""]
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
    try:
        rows, stats = collect(http, since, until)
        index = index_counts(http, since, until) if a.verify_index else {}
    except FetchError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        print(f"Stopped after {http.count} requests. Nothing was written.", file=sys.stderr)
        return 1

    existing = read_csv()
    have = {(r["accession_no"], r["signal"]) for r in existing}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new = [dict(r, fetched_at=now) for r in rows if (r["accession_no"], r["signal"]) not in have]

    ts_rows = 0
    if not a.dry_run:
        if new:
            append_csv(new)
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
