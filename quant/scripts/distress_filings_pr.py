#!/usr/bin/env python3
"""
distress_filings_pr.py: title and body for the daily Distress Radar pull request.

Compares quant/data/distress_filings.csv against the copy on the base branch
and lists the rows that are new, grouped by severity tier.

    python quant/scripts/distress_filings_pr.py --base-csv /tmp/base.csv \\
        --title-out /tmp/title.txt --body-out /tmp/body.md
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

CSV_PATH = Path(__file__).resolve().parents[2] / "quant" / "data" / "distress_filings.csv"
MAX_ROWS_PER_GROUP = 120
BODY_LIMIT = 60_000   # GitHub rejects PR bodies over 65,536 characters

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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-csv", required=True)
    ap.add_argument("--title-out", required=True)
    ap.add_argument("--body-out", required=True)
    a = ap.parse_args()

    have = {(r["accession_no"], r["signal"]) for r in load(Path(a.base_csv))}
    new = [r for r in load(CSV_PATH) if (r["accession_no"], r["signal"]) not in have]
    new.sort(key=lambda r: (r["severity_tier"], r["signal"], r["filed_date"], r["company"]))
    t1 = sum(1 for r in new if r["severity_tier"] == "1")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    title = f"Distress Radar: {today} ({len(new)} new filings, {t1} critical)"

    dates = sorted({r["filed_date"] for r in new})
    body = [
        f"**{len(new)} new distress-signal rows** from SEC EDGAR"
        + (f", filed {dates[0]} to {dates[-1]}." if dates else "."),
        "",
        "| Tier | Rows |", "|---|---|",
    ]
    for t, label in TIERS.items():
        body.append(f"| {label} | {sum(1 for r in new if r['severity_tier'] == t)} |")
    body += ["", "Merging adds these rows to `quant/data/distress_filings.csv` and refreshes "
             "`src/data/distressRadarFeed.ts`. Nothing on the site reads the feed yet.", ""]
    for t, label in TIERS.items():
        rows_t = [r for r in new if r["severity_tier"] == t]
        if not rows_t:
            continue
        body += [f"## {label}", ""]
        for sig in LABELS:
            rows_s = [r for r in rows_t if r["signal"] == sig]
            if not rows_s:
                continue
            head = f"{LABELS[sig]}: {len(rows_s)}"
            if sig == "going_concern" or len(rows_s) > 25:
                body += [f"<details><summary>{head}</summary>", "", *table(rows_s), "", "</details>", ""]
            else:
                body += [f"### {head}", "", *table(rows_s), ""]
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
