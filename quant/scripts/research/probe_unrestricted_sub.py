#!/usr/bin/env python3
"""
probe_unrestricted_sub.py: where do unrestricted-subsidiary designations and
drop-downs actually show up on EDGAR? One-off research probe (Dec 2026).

The feed's 8k_unrestricted_sub signal reads only the 8-K's own text. This
checks what that misses: 8-K exhibits, and 10-Q / 10-K text (subsequent-events
and debt notes). For each place it counts the filings that contain the phrase,
then reads up to MAX_DOCS of the matching documents and counts how many carry
an actual designation or transfer (the same pattern the feed uses), with a
snippet of each.

Usage: python quant/scripts/research/probe_unrestricted_sub.py --since 2026-09-17 --until 2026-12-23 --out quant/research/unrestricted_sub_probe.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fetch_distress_filings as feed  # noqa: E402
from distress_text import FetchError, Http, to_text  # noqa: E402

MAX_DOCS = 400
QUERIES = ['"unrestricted subsidiary"', '"unrestricted subsidiaries"',
           '"non-guarantor subsidiary"', '"non-guarantor subsidiaries"']
ACTION = re.compile("(?i)" + next(c["pattern"] for c in feed.TEXT_SIGNALS if c["signal"] == "8k_unrestricted_sub"))
SUBSEQUENT = re.compile(r"(?i)subsequent events?")


def windows(since: date, until: date, days: int = 14):
    d = since
    while d <= until:
        e = min(until, d + timedelta(days=days - 1))
        yield d, e
        d = e + timedelta(days=1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    http = Http(os.environ.get("SEC_USER_AGENT", "").strip())
    since, until = date.fromisoformat(a.since), date.fromisoformat(a.until)
    out: dict = {"window": [a.since, a.until], "groups": {}}
    try:
        for name, forms in (("8-K", "8-K"), ("10-Q / 10-K", "10-Q,10-K")):
            docs: dict[str, dict] = {}          # doc url -> parsed hit
            failed: list[str] = []
            for s, e in windows(since, until, 7):
                for q in QUERIES:
                    try:
                        found = feed.search(http, s, e, forms, q)
                    except FetchError as err:
                        failed.append(f"{forms} {s}..{e} {q}: {str(err)[-40:]}")
                        continue
                    for h in found:
                        p = feed.parse_hit(h)
                        if p["doc_url"]:
                            docs.setdefault(p["doc_url"], p)
            by_type = Counter(("the filing's own text" if p["is_primary"] else re.sub(r"\..*", "", p["file_type"] or "other"))
                              for p in docs.values())
            # Read primary documents and press releases first, then agreements.
            order = sorted(docs.values(), key=lambda p: (0 if p["is_primary"] else 1 if p["file_type"].upper().startswith("EX-99") else 2,
                                                         p["filed_date"]))
            read, hits = 0, []
            read_by_type: Counter = Counter()
            for p in order[:MAX_DOCS]:
                t = to_text(http.get(p["doc_url"], ok_missing=True))
                read += 1
                kind = "the filing's own text" if p["is_primary"] else re.sub(r"\..*", "", p["file_type"] or "other")
                read_by_type[kind] += 1
                for m in list(ACTION.finditer(t))[:2]:
                    before = t[max(0, m.start() - 6000):m.start()]
                    hits.append({"company": p["company"], "form": p["form"], "filed": p["filed_date"], "where": kind,
                                 "after_subsequent_events_heading": bool(SUBSEQUENT.search(before)),
                                 "url": p["doc_url"], "filing_url": p["filing_url"],
                                 "snippet": " ".join(t[max(0, m.start() - 200):m.end() + 300].split())})
            out["groups"][name] = {
                "searches_that_failed": failed, "documents_with_phrase": len(docs), "filings_with_phrase": len({p["accession_no"] for p in docs.values()}),
                "documents_by_type": dict(by_type.most_common()), "documents_read": read,
                "documents_read_by_type": dict(read_by_type.most_common()),
                "filings_with_action_wording": len({h["filing_url"] for h in hits}), "action_hits": hits,
            }
    except FetchError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    out["requests"] = http.count
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: {x: y for x, y in v.items() if x != "action_hits"} for k, v in out["groups"].items()}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
