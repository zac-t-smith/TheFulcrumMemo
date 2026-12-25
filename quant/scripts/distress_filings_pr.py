#!/usr/bin/env python3
"""
distress_filings_pr.py: title and body for the daily Distress Radar pull request.

Compares quant/data/distress_filings.csv against the copy on the base branch
and lists the filings that are new, one line per filing, in the order a reader
should take them, using Claude's verdicts from quant/data/distress_scores.csv:

    1. Critical and LME / restructuring moves
    2. Real distress
    3. Watch
    4. Needs a human look (unclear, low confidence, or the two passes disagreed)
    5. Likely false alarms (collapsed, each with its reason)
    then: not scored (daily spend cap or an error), and older filings that
    were only ingested now (a backfill or catch-up), collapsed.

The body ends with a JSON block of the same filings for a second reviewer.
Nothing is dropped: a likely false alarm stays in the list with its reason.

    python quant/scripts/distress_filings_pr.py --base-csv /tmp/base.csv \\
        --title-out /tmp/title.txt --body-out /tmp/body.md
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

CSV_PATH = Path(__file__).resolve().parents[2] / "quant" / "data" / "distress_filings.csv"
SCORES_PATH = CSV_PATH.parent / "distress_scores.csv"
MAX_ROWS_PER_GROUP = 120
BODY_LIMIT = 60_000   # GitHub rejects PR bodies over 65,536 characters
RECENT_BUSINESS_DAYS = 5

LABELS = {
    "8k_1.03": "Bankruptcy or receivership (8-K 1.03)",
    "t3": "Form T-3 (indenture for an exchange or plan)",
    "8k_2.04": "Acceleration or default trigger (8-K 2.04)",
    "8k_3.01": "Delisting notice (8-K 3.01)",
    "auditor_change": "Auditor change (8-K 4.01)",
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


def business_days_back(today: date, n: int) -> date:
    d = today
    while n > 0:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


VERDICT_LABEL = {"real_distress": "Real distress", "lme_or_restructuring_move": "LME / restructuring move",
                 "watch": "Watch", "likely_false_alarm": "Likely false alarm", "unclear": "Unclear"}
SECTIONS = [
    ("critical_or_lme", "1. Critical and LME / restructuring moves"),
    ("real_distress", "2. Real distress"),
    ("watch", "3. Watch"),
    ("needs_human", "4. Needs a human look"),
    ("likely_false_alarm", "5. Likely false alarms"),
    ("not_scored", "Not scored"),
]


def filings(rows: list[dict], scores: dict[str, dict]) -> list[dict]:
    """One record per filing, with its signals, flags, score and the section it belongs in."""
    by_acc: dict[str, list[dict]] = {}
    for r in rows:
        by_acc.setdefault(r["accession_no"], []).append(r)
    out = []
    for acc, rs in by_acc.items():
        r0, sc = rs[0], scores.get(acc)
        tier = min(int(r["severity_tier"]) for r in rs)
        f = {
            "accession_no": acc, "cik": r0["cik"], "company": r0["company"], "ticker": r0["ticker"],
            "form": r0["form"], "items": r0["items"], "filed_date": r0["filed_date"], "tier": tier,
            "signals": sorted({r["signal"] for r in rs}),
            "risk_flags": sorted({x for r in rs for x in (r.get("risk_flags") or "").split(";") if x}),
            "filing_url": r0["filing_url"], "snippet": next((r["snippet"] for r in rs if r["snippet"]), ""),
            "verdict": None, "confidence": None, "playbook_tags": [], "key_quote": "", "key_quote_source": "",
            "reason": "", "next_check": "", "why_human": [],
        }
        if sc:
            f.update(verdict=sc["verdict"], confidence=sc["confidence"],
                     playbook_tags=[t for t in sc["playbook_tags"].split(";") if t], key_quote=sc["key_quote"],
                     key_quote_source=sc["key_quote_source"], reason=sc["reason"], next_check=sc["next_check"],
                     model=sc["model"], prompt_version=sc["prompt_version"])
            if sc["verdict"] == "unclear":
                f["why_human"].append("unclear")
            if sc["confidence"] == "low":
                f["why_human"].append("low confidence")
            if sc.get("passes_run") == "2" and sc.get("pass1_verdict") not in ("", "error", sc["verdict"]):
                f["why_human"].append(f"passes disagreed (first read: {VERDICT_LABEL.get(sc['pass1_verdict'], sc['pass1_verdict'])})")
            if sc.get("quote_verified") == "no":
                f["why_human"].append("quote not verified")
        # Tier 1 and LME moves always lead; otherwise anything doubtful goes to a person before its verdict's list.
        if not sc:
            f["section"] = "not_scored"
        elif tier == 1 or sc["verdict"] == "lme_or_restructuring_move":
            f["section"] = "critical_or_lme"
        elif f["why_human"]:
            f["section"] = "needs_human"
        else:
            f["section"] = sc["verdict"] if sc["verdict"] in ("real_distress", "watch", "likely_false_alarm") else "needs_human"
        out.append(f)
    out.sort(key=lambda f: (f["tier"], f["filed_date"], f["company"]))
    return out


def table(fs: list[dict], reason: bool = False, why: bool = False) -> list[str]:
    last = "Reason" if reason else "Key quote"
    out = [f"| Company | Form / items | Verdict | Playbook tags | {last} | Filing |", "|---|---|---|---|---|---|"]
    for f in fs[:MAX_ROWS_PER_GROUP]:
        name = cell(f["company"], 48) + (f" ({f['ticker']})" if f["ticker"] else "")
        form = f["form"] + (f" {f['items']}" if f["items"] else "")
        if f["verdict"]:
            verdict = f"{VERDICT_LABEL[f['verdict']]} ({f['confidence']})"
            if why and f["why_human"]:
                verdict += "<br>" + cell("; ".join(f["why_human"]), 90)
            text = cell(f["reason"], 230) if reason else (
                "“" + cell(f["key_quote"], 230) + "”" + (f" [{cell(f['key_quote_source'], 28)}]" if f["key_quote_source"] else "")
                if f["key_quote"] else cell(f["reason"], 230))
        else:
            verdict, text = "not scored", cell(f["snippet"], 170)
        flags = f"<br>flags: {', '.join(f['risk_flags'])}" if f["risk_flags"] else ""
        out.append(f"| {name}<br>Tier {f['tier']}, filed {f['filed_date']}{flags} | {form} | {verdict} | "
                   f"{', '.join(f['playbook_tags']) or 'none'} | {text} | [EDGAR]({f['filing_url']}) |")
    if len(fs) > MAX_ROWS_PER_GROUP:
        out.append(f"\n…and {len(fs) - MAX_ROWS_PER_GROUP} more in the CSV.")
    return out


def verdict_sections(fs: list[dict], level: str, cap_note: str) -> list[str]:
    out = []
    for key, label in SECTIONS:
        sec = [f for f in fs if f["section"] == key]
        if key == "not_scored":
            if sec:
                out += [f"{level} {label}: {len(sec)}", "", cap_note, "", *table(sec), ""]
            continue
        out += [f"{level} {label}: {len(sec)}", ""]
        if not sec:
            out += ["None.", ""]
        elif key == "likely_false_alarm":
            out += [f"<details><summary>{len(sec)} filings, each with the reason it looks like a false alarm</summary>", "",
                    *table(sec, reason=True), "", "</details>", ""]
        else:
            out += [*table(sec, why=key in ("needs_human", "critical_or_lme")), ""]
    return out


def machine_block(fs: list[dict], meta: dict, room: int) -> list[str]:
    """JSON for a second reviewer. Full records while they fit, then verdict-only records."""
    keys = ["accession_no", "cik", "company", "ticker", "form", "items", "filed_date", "tier", "signals", "risk_flags",
            "section", "recent", "verdict", "confidence", "playbook_tags", "key_quote", "key_quote_source", "reason",
            "next_check", "filing_url"]
    short = ["accession_no", "cik", "company", "form", "filed_date", "tier", "section", "verdict", "confidence"]
    order = {k: n for n, (k, _) in enumerate(SECTIONS)}
    fs = sorted(fs, key=lambda f: (not f["recent"], order[f["section"]], f["tier"]))
    recs, trimmed = [], 0
    left = room - 290 * len(fs)          # what full records may use beyond the short record each filing is owed
    for f in fs:
        full = json.dumps({k: f.get(k) for k in keys}, ensure_ascii=False, separators=(",", ":"))
        tiny = json.dumps({k: (cell(f.get(k), 40) if k == "company" else f.get(k)) for k in short},
                          ensure_ascii=False, separators=(",", ":"))
        if len(full) - 290 <= left:
            recs.append(full)
            left -= len(full) - 290
        else:
            recs.append(tiny)
            trimmed += 1
    meta = dict(meta, filings=len(fs), records_trimmed_to_fit=trimmed)
    doc = '{"meta":' + json.dumps(meta, ensure_ascii=False, separators=(",", ":")) + ',"filings":[\n' + ",\n".join(recs) + "\n]}"
    return ["## Machine-readable summary", "",
            "<details><summary>JSON for a second reviewer (one record per filing, same order as above)</summary>", "",
            "```json", doc, "```", "", "</details>", ""]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-csv", required=True)
    ap.add_argument("--title-out", required=True)
    ap.add_argument("--body-out", required=True)
    ap.add_argument("--score-report", help="JSON run summary written by score_distress_filings.py --report")
    ap.add_argument("--today", help="YYYY-MM-DD, for tests; default is today in UTC")
    a = ap.parse_args()

    have = {(r["accession_no"], r["signal"]) for r in load(Path(a.base_csv))}
    new_rows = [r for r in load(CSV_PATH) if (r["accession_no"], r["signal"]) not in have]
    scores: dict[str, dict] = {}
    for r in sorted(load(SCORES_PATH), key=lambda r: r.get("scored_at", "")):
        scores[r["accession_no"]] = r
    fs = filings(new_rows, scores)
    today_d = date.fromisoformat(a.today) if a.today else datetime.now(timezone.utc).date()
    cutoff = business_days_back(today_d, RECENT_BUSINESS_DAYS).isoformat()
    for f in fs:
        f["recent"] = f["filed_date"] >= cutoff
    recent, older = [f for f in fs if f["recent"]], [f for f in fs if not f["recent"]]

    rep = {}
    if a.score_report and Path(a.score_report).exists():
        rep = json.loads(Path(a.score_report).read_text())
    unscored = sum(1 for f in fs if f["section"] == "not_scored")
    if rep.get("key_missing"):
        cap_note = "**Scoring did not run: the ANTHROPIC_API_KEY secret is missing.** These filings are unscored."
    elif unscored and rep.get("budget_hit"):
        cap_note = (f"**Daily scoring cap reached** (${rep.get('daily_budget_usd') or rep.get('budget_usd', 0):.2f}). "
                    f"{unscored} filings are unscored and will be scored on the next run.")
    elif unscored:
        cap_note = (f"{unscored} filings are unscored"
                    + (f" ({rep.get('error_count', 0)} request errors, or the batch ran out of time)" if rep else "")
                    + ". They will be scored on the next run.")
    else:
        cap_note = ""

    n_crit = sum(1 for f in recent if f["section"] == "critical_or_lme")
    title = f"Distress Radar: {today_d.isoformat()} ({len(recent)} new filings, {n_crit} critical or LME"
    title += f"; {len(older)} older ingested)" if older else ")"

    body = [f"**{len(recent)} filings with a distress signal, filed in the last {RECENT_BUSINESS_DAYS} business days** "
            f"(on or after {cutoff}), from SEC EDGAR, read by Claude."]
    if older:
        od = sorted({f["filed_date"] for f in older})
        body.append(f"**{len(older)} more are older filings ingested now** (filed {od[0]} to {od[-1]}). "
                    "They are not news; they are listed near the bottom, collapsed.")
    if rep:
        spent = (rep.get("spent_usd") or 0) + (rep.get("spent_today_before_usd") or 0)
        cap = rep.get("daily_budget_usd") or rep.get("budget_usd") or 0
        body.append(f"Scoring: {rep.get('model', '')}, prompt {rep.get('prompt_version', '')}; "
                    f"${spent:.2f} spent today of the ${cap:.2f} daily cap; {rep.get('scored', 0)} scored this run.")
    if cap_note:
        body.append(cap_note)
    body += ["", "| Section | Last 5 business days | Older, newly ingested |", "|---|---:|---:|"]
    for key, label in SECTIONS:
        n_r, n_o = sum(1 for f in recent if f["section"] == key), sum(1 for f in older if f["section"] == key)
        if key != "not_scored" or n_r or n_o:
            body.append(f"| {label} | {n_r} | {n_o} |")
    body += ["", "Merging adds these filings to `quant/data/distress_filings.csv`, their scores to "
             "`quant/data/distress_scores.csv`, and refreshes `src/data/distressRadarFeed.ts`. "
             "A likely false alarm is a label, not a removal: every filing stays in the data.", "",
             f"## Filed in the last {RECENT_BUSINESS_DAYS} business days", ""]
    body += verdict_sections(recent, "###", cap_note) if recent else ["None.", ""]
    older_full = ["## Newly ingested, older filings", "",
                  f"<details><summary>{len(older)} filings filed before {cutoff}</summary>", "",
                  *verdict_sections(older, "###", cap_note), "</details>", ""] if older else []
    older_note = ["## Newly ingested, older filings", "",
                  f"{len(older)} filings filed before {cutoff}. The tables are left out to keep this page under "
                  "GitHub's size limit; the counts are in the summary table above, the verdicts are in the JSON block "
                  "below and in `quant/data/distress_scores.csv`.", ""] if older else []
    foot = ["---", "_Opened automatically by the Distress filings workflow. Verdicts are Claude's reading of the cached "
            "filing text; each key quote was checked verbatim against that text by a program._"]
    # GitHub caps the body. Every filing keeps at least a short JSON record, so that space is reserved first.
    reserve = 900 + 290 * len(fs)
    limit = BODY_LIMIT - reserve
    human = "\n".join(body + older_full)
    if len(human) > limit:
        human = "\n".join(body + older_note)
    if len(human) > limit:
        human = human[:max(limit, 4_000)].rsplit("\n", 1)[0] + "\n\n…list cut for length. Every filing is in the JSON block below.\n"
    meta = {"generated": today_d.isoformat(), "recent_cutoff": cutoff, "scoring": {
        k: rep.get(k) for k in ("model", "prompt_version", "scored", "left_unscored", "spent_usd", "daily_budget_usd",
                                "budget_hit", "key_missing", "error_count")} if rep else None}
    block = "\n".join(machine_block(fs, meta, BODY_LIMIT - len(human) - 900))
    text = human + "\n" + block + "\n" + "\n".join(foot)
    Path(a.title_out).write_text(title + "\n", encoding="utf-8")
    Path(a.body_out).write_text(text + "\n", encoding="utf-8")
    print(title)
    print(f"body: {len(text):,} characters")
    return 0


if __name__ == "__main__":
    sys.exit(main())
