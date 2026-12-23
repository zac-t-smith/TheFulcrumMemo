#!/usr/bin/env python3
"""
distress_filings_pr.py: title and body for the daily Distress Radar pull request.

Compares quant/data/distress_filings.csv against the copy on the base branch
and lists the rows that are new, grouped by severity tier. Rows are split by
filing date: filed in the last five business days, and older filings that were
only ingested now (a backfill, a catch-up after an outage, a new signal).

    python quant/scripts/distress_filings_pr.py --base-csv /tmp/base.csv \\
        --title-out /tmp/title.txt --body-out /tmp/body.md
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

CSV_PATH = Path(__file__).resolve().parents[2] / "quant" / "data" / "distress_filings.csv"
MAX_ROWS_PER_GROUP = 120
BODY_LIMIT = 60_000   # GitHub rejects PR bodies over 65,536 characters
RECENT_BUSINESS_DAYS = 5

LABELS = {
    "8k_1.03": "Bankruptcy or receivership (8-K 1.03)",
    "t3": "Form T-3 (indenture for an exchange or plan)",
    "8k_2.04": "Acceleration or default trigger (8-K 2.04)",
    "8k_3.01": "Delisting notice (8-K 3.01)",
    "8k_4.02": "Prior financials unreliable (8-K 4.02)",
    "nt_10k": "Late annual report (NT 10-K)",
    "nt_10q": "Late quarterly report (NT 10-Q)",
    "going_concern": "Going-concern language (10-K / 10-Q, unscored text match)",
    "8k_2.06": "Material impairment (8-K 2.06)",
    "8k_forbearance": "Forbearance (8-K 1.01 / 2.03)",
    "8k_rsa": "Restructuring support agreement (8-K)",
    "8k_missed_payment": "Missed or deferred payment, grace period (8-K)",
    "8k_cro": "Chief Restructuring Officer named (8-K 5.02)",
    "8k_restructuring_advisor": "Restructuring advisors or counsel named (8-K)",
    "8k_credit_amendment": "Credit agreement amended, waived or restated (8-K 1.01 / 2.03)",
    "8k_unrestricted_sub": "Unrestricted or non-guarantor subsidiary designation or transfer (8-K)",
    "8k_consent_solicitation": "Consent solicitation or exit consents (8-K)",
    "8k_supplemental_indenture": "Supplemental indenture tied to consents or waivers (8-K)",
}
TIERS = {"1": "Tier 1: critical", "2": "Tier 2: elevated", "3": "Tier 3: watch"}


def load(path: Path) -> list[dict]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def cell(text: str, limit: int) -> str:
    t = " ".join((text or "").split()).replace("|", "\\|").replace("<", "&lt;").replace("@", "@\u200b")
    return t if len(t) <= limit else t[:limit - 1].rstrip() + "…"


def table(rows: list[dict]) -> list[str]:
    out = ["| Filed | Company | Form | Excerpt |", "|---|---|---|---|"]
    for r in rows[:MAX_ROWS_PER_GROUP]:
        name = cell(r["company"], 60) + (f" ({r['ticker']})" if r["ticker"] else "")
        out.append(f"| {r['filed_date']} | [{name}]({r['filing_url']}) | {r['form']} | {cell(r['snippet'], 170)} |")
    if len(rows) > MAX_ROWS_PER_GROUP:
        out.append(f"\n…and {len(rows) - MAX_ROWS_PER_GROUP} more in the CSV.")
    return out


def business_days_back(today: date, n: int) -> date:
    d = today
    while n > 0:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def tier_sections(rows: list[dict], level: str) -> list[str]:
    out = []
    for t, label in TIERS.items():
        rows_t = [r for r in rows if str(r["severity_tier"]) == t]
        if not rows_t:
            continue
        out += [f"{level} {label}", ""]
        for sig in LABELS:
            rows_s = [r for r in rows_t if r["signal"] == sig]
            if not rows_s:
                continue
            head = f"{LABELS[sig]}: {len(rows_s)}"
            if sig == "going_concern" or len(rows_s) > 25:
                out += [f"<details><summary>{head}</summary>", "", *table(rows_s), "", "</details>", ""]
            else:
                out += [f"**{head}**", "", *table(rows_s), ""]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-csv", required=True)
    ap.add_argument("--title-out", required=True)
    ap.add_argument("--body-out", required=True)
    ap.add_argument("--today", help="YYYY-MM-DD, for tests; default is today in UTC")
    a = ap.parse_args()

    have = {(r["accession_no"], r["signal"]) for r in load(Path(a.base_csv))}
    new = [r for r in load(CSV_PATH) if (r["accession_no"], r["signal"]) not in have]
    new.sort(key=lambda r: (str(r["severity_tier"]), r["signal"], r["filed_date"], r["company"]))
    today_d = date.fromisoformat(a.today) if a.today else datetime.now(timezone.utc).date()
    cutoff = business_days_back(today_d, RECENT_BUSINESS_DAYS).isoformat()
    recent = [r for r in new if r["filed_date"] >= cutoff]
    older = [r for r in new if r["filed_date"] < cutoff]
    t1 = sum(1 for r in recent if str(r["severity_tier"]) == "1")
    title = f"Distress Radar: {today_d.isoformat()} ({len(recent)} new filings, {t1} critical"
    title += f"; {len(older)} older ingested)" if older else ")"

    body = [f"**{len(recent)} distress-signal rows filed in the last {RECENT_BUSINESS_DAYS} business days** "
            f"(on or after {cutoff}), from SEC EDGAR."]
    if older:
        od = sorted({r["filed_date"] for r in older})
        body.append(f"**{len(older)} more rows are older filings ingested now** (filed {od[0]} to {od[-1]}). "
                    "They are not news; they are listed at the bottom, collapsed.")
    body += ["", "| Tier | Filed in the last 5 business days | Older, newly ingested |", "|---|---:|---:|"]
    for t, label in TIERS.items():
        body.append(f"| {label} | {sum(1 for r in recent if str(r['severity_tier']) == t)} | "
                    f"{sum(1 for r in older if str(r['severity_tier']) == t)} |")
    body += ["", "Merging adds these rows to `quant/data/distress_filings.csv` and refreshes "
             "`src/data/distressRadarFeed.ts`. Nothing on the site reads the feed yet.", "",
             f"## Filed in the last {RECENT_BUSINESS_DAYS} business days", ""]
    body += tier_sections(recent, "###") or ["None.", ""]
    if older:
        body += ["## Newly ingested, older filings", "",
                 f"<details><summary>{len(older)} rows filed before {cutoff}</summary>", "",
                 *tier_sections(older, "###"), "</details>", ""]
    body += ["---", "_Opened automatically by the Distress filings workflow. "
             "Text matches are unscored; read the excerpt before relying on a row._"]
    text = "\n".join(body)
    if len(text) > BODY_LIMIT:
        text = text[:BODY_LIMIT].rsplit("\n", 1)[0] + "\n\n…list cut for length. The full set is in the CSV diff."
    Path(a.title_out).write_text(title + "\n", encoding="utf-8")
    Path(a.body_out).write_text(text + "\n", encoding="utf-8")
    print(title)
    return 0


if __name__ == "__main__":
    sys.exit(main())
