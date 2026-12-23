#!/usr/bin/env python3
"""
score_distress_filings.py: two-pass Claude scoring of the distress filings feed.
===============================================================================

One verdict per FILING (accession number), covering every signal row that
filing produced. Reads only what is already in the repo:

    quant/data/distress_filings.csv     signal rows and risk flags
    quant/data/distress_text/*.json     cached filing text (never refetched here)
    quant/data/distress_issuers.csv     issuer roll-up, for context in pass 2

Pass 1 scores every filing from the filing's own text. Pass 2 re-scores, with
every cached exhibit and the issuer's other signals, when pass 1 has any
false-alarm risk flag, low confidence, an "unclear" verdict, or any playbook
tag. Both passes use the same model.

Core rule: nothing is dropped. "likely_false_alarm" is a label on a row that
stays in the output with its reason.

Every key_quote is checked against the text that was sent. A quote that is
not found verbatim makes the verdict invalid: it is re-run once, and if the
second quote also fails the filing is recorded as "unclear" with
quote_verified = no.

Environment:
    ANTHROPIC_API_KEY            required
    DISTRESS_SCORING_MODEL       optional, default claude-opus-5-6

Usage:
    python quant/scripts/score_distress_filings.py --estimate
    python quant/scripts/score_distress_filings.py --only-file keys.txt --out quant/research/test.csv --budget 6
    python quant/scripts/score_distress_filings.py --budget 25        # backlog, resumable
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from distress_text import load_cache  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
FEED_CSV = REPO / "quant" / "data" / "distress_filings.csv"
ISSUERS_CSV = REPO / "quant" / "data" / "distress_issuers.csv"
SCORES_CSV = REPO / "quant" / "data" / "distress_scores.csv"

DEFAULT_MODEL = "claude-opus-5-6"
PROMPT_VERSION = "b1"
MAX_TOKENS = 6000            # includes the model's thinking
EFFORT = {1: "low", 2: "medium"}
WORKERS = 4

# USD per million tokens. Cache prices are set on the high side so the budget errs safe.
PRICES = {
    "claude-opus-5-6": {"in": 4.00, "out": 20.00, "cache_write": 5.00, "cache_read": 0.40},
    "claude-sonnet-5-6": {"in": 2.00, "out": 10.00, "cache_write": 2.50, "cache_read": 0.20},
    "claude-haiku-5-5": {"in": 0.10, "out": 0.50, "cache_write": 0.125, "cache_read": 0.01},
}

# Character budgets for what is sent.
P1_SECTION, P1_TOTAL = 5_000, 10_000
P2_SECTION, P2_TOTAL = 15_000, 90_000

VERDICTS = ["real_distress", "lme_or_restructuring_move", "watch", "likely_false_alarm", "unclear"]
CONFIDENCE = ["high", "medium", "low"]
PLAYBOOK_TAGS = [
    "drop_down", "uptier_priming", "double_dip", "pari_plus", "non_pro_rata_exchange", "distressed_exchange",
    "amend_and_extend", "forbearance", "rsa", "dip_or_chapter11", "cro_appointment", "missed_coupon",
    "covenant_breach_or_waiver", "sponsor_new_money", "asset_sale_for_liquidity", "going_concern",
]
CHECKLIST = ["drop_down", "uptier_priming", "double_dip", "pari_plus", "amend_and_extend", "exchange_offer",
             "exit_consents", "forbearance", "rsa", "sponsor_rescue"]

FIELDS = [
    "accession_no", "cik", "company", "ticker", "form", "filed_date", "signals", "severity_tier",
    "verdict", "confidence", "playbook_tags", "false_alarm_risk_flags", "reason", "key_quote",
    "key_quote_source", "quote_verified", "next_check", "passes_run", "pass1_verdict", "pass1_confidence",
    "pass1_playbook_tags", "escalated_because", "pass2_change", "quote_retries", "playbook_review",
    "model", "prompt_version", "scored_at", "input_tokens", "output_tokens", "cache_read_tokens",
    "cache_write_tokens", "cost_usd", "pass1_cost_usd", "pass2_cost_usd",
]

SYSTEM = """You review SEC filings for a restructuring analyst who tracks companies heading into distress, liability management exercises (LMEs) and bankruptcy. Each request gives you one filing that a keyword screen picked up, the signals that fired, any deterministic "this may be a false alarm" risk flags, and text taken from the filing. Judge what the filing actually shows.

How to judge

1. Read the text before the labels. The signals and risk flags are leads from a keyword screen, not conclusions. A risk flag means "look harder", never "dismiss".

2. Run the playbook checklist. Many filings that look routine are early moves in a restructuring. For each tactic below, decide whether the text shows it, and for every tactic that is plausibly relevant to this filing say in one sentence why it applies or why it does not:
   - drop_down: assets, IP or subsidiaries moved to an unrestricted or non-guarantor subsidiary, or a subsidiary designated unrestricted, so new debt can be raised against them.
   - uptier_priming: a majority of lenders amends the documents to let new or exchanged debt rank ahead of existing debt (super-priority tranches, lien subordination by amendment, open-market-purchase exchanges).
   - double_dip: new debt structured to hold two claims against the same obligors, typically a loan to a financing subsidiary backed by both a guarantee and a pledged intercompany loan.
   - pari_plus: new debt that ranks equally with existing debt but adds guarantees or collateral from entities the existing debt cannot reach.
   - amend_and_extend: maturities pushed out, often with a fee, higher margin, paydown, added collateral or tighter covenants.
   - exchange_offer: bonds or loans exchanged for new instruments, especially at a discount, into longer maturity, PIK interest or equity (Form T-3, SC TO-I, "exchange offer"). Offered to some holders but not others means non-pro-rata.
   - exit_consents: holders who tender also vote to strip covenants or release collateral from the debt left behind (consent solicitations, supplemental indentures removing covenants).
   - forbearance: lenders agree not to exercise remedies after a default or expected default.
   - rsa: a restructuring support or transaction support agreement with creditors.
   - sponsor_rescue: the sponsor or an insider puts in new money, often as senior or structurally senior debt.
   A filing that looks routine but fits a tactic is "lme_or_restructuring_move", never "likely_false_alarm".

3. Tell ordinary corporate finance from stress. Investment-grade companies exchange a target's notes after a merger, refinance early, and amend facilities to cut pricing or add capacity. Those are not distress. Stress shows in the terms: waivers, defaults, covenant relief, higher pricing, shorter leashes, added collateral, minimum liquidity tests, paid-in-kind interest, grace periods, going-concern doubt, advisors, a CRO.

4. Issuer type matters. Securitization trusts, BDCs, funds and ETFs use words like "forbearance" as routine contract terms. SPAC shells carry going-concern language by design. Say so when that is what you see, but still check whether this one is different.

Verdicts
- real_distress: the filing shows financial distress now: default, acceleration, missed payment, bankruptcy, forbearance after a default, substantial doubt at a company with real debt or a real cash shortfall, a restructuring in progress.
- lme_or_restructuring_move: the filing shows a liability management or restructuring transaction or a step toward one (any checklist tactic, a CRO, an RSA, a distressed exchange), whether or not a default has happened.
- watch: stress signs that are not yet distress, or an early-stage company whose going-concern doubt is about funding runway rather than debt.
- likely_false_alarm: the text shows the signal fired on routine language or an ordinary event (boilerplate, a healthy refinancing, a delisting caused by an acquisition, a shell company's standard disclosure). Give the reason.
- unclear: the text does not let you decide. Use this instead of guessing, for example when the item only incorporates other material by reference or the excerpt is cut off before the substance.

Playbook tags
Use only tags the text supports. Map the checklist to tags like this: drop_down, uptier_priming, double_dip, pari_plus, amend_and_extend, forbearance, rsa as named; exchange_offer becomes distressed_exchange (and non_pro_rata_exchange when not offered to all holders); exit_consents becomes distressed_exchange unless the context is plainly a healthy merger-related exchange, in which case use no tag; sponsor_rescue becomes sponsor_new_money. Also available: dip_or_chapter11, cro_appointment, missed_coupon, covenant_breach_or_waiver, asset_sale_for_liquidity, going_concern. An empty list is correct for a routine filing.

Key quote
key_quote must be copied character for character from one contiguous passage of the text provided, at most 40 words, with no ellipsis, no paraphrase and no stitching of separate passages. Pick the passage that best supports your verdict. key_quote_source is the bracketed section label it came from, for example "8-K Item 2.04" or "Exhibit EX-10.1". The quote is checked by a program against the text; a quote that is not found exactly invalidates your answer.

Other fields
- false_alarm_risk_flags: copy the risk flags you were given, unchanged.
- reason: one or two sentences, plain English, specific to this filing.
- next_check: the single most useful thing to look at next (a named exhibit, the next 10-Q's liquidity section, the docket, a maturity date).
- playbook_review: one entry for each checklist tactic that is plausibly relevant, with applies true or false and a one-sentence why. Leave it empty only when no tactic is even plausibly relevant."""

_BASE_PROPS = {
    "verdict": {"type": "string", "enum": VERDICTS},
    "confidence": {"type": "string", "enum": CONFIDENCE},
    "playbook_tags": {"type": "array", "items": {"type": "string", "enum": PLAYBOOK_TAGS}},
    "false_alarm_risk_flags": {"type": "array", "items": {"type": "string"}},
    "reason": {"type": "string"},
    "key_quote": {"type": "string"},
    "key_quote_source": {"type": "string"},
    "next_check": {"type": "string"},
    "playbook_review": {"type": "array", "items": {
        "type": "object",
        "properties": {"tactic": {"type": "string", "enum": CHECKLIST}, "applies": {"type": "boolean"},
                       "why": {"type": "string"}},
        "required": ["tactic", "applies", "why"], "additionalProperties": False}},
}
SCHEMA_P1 = {"type": "object", "properties": _BASE_PROPS, "required": list(_BASE_PROPS), "additionalProperties": False}
_P2_PROPS = dict(_BASE_PROPS, change_from_first_pass={"type": "string"})
SCHEMA_P2 = {"type": "object", "properties": _P2_PROPS, "required": list(_P2_PROPS), "additionalProperties": False}


# ----------------------------------------------------------------- text assembly

def sections(entry: dict | None, rows: list[dict], deep: bool) -> list[tuple[str, str]]:
    """Labelled text sections for one filing: (label, text)."""
    out: list[tuple[str, str]] = []
    if entry:
        pri = entry.get("primary", {})
        form = entry.get("form", "")
        for item, sec in sorted((pri.get("items") or {}).items()):
            out.append((f"8-K Item {item}", sec["text"]))
        if pri.get("nt_narrative"):
            out.append(("Form 12b-25 narrative", pri["nt_narrative"]["text"]))
        for i, w in enumerate(pri.get("going_concern") or [], 1):
            out.append((f"{form} going-concern passage {i}", w))
        if pri.get("head"):
            out.append((f"{form} opening text", pri["head"]["text"]))
        for sig, m in (entry.get("matched") or {}).items():
            out.append((f"Matched passage in exhibit {m['type']}", m["text"]))
        if deep:
            for ex in entry.get("exhibits", []):
                out.append((f"Exhibit {ex['type']}", ex["text"]))
    if not any(t.strip() for _, t in out):
        for r in rows:
            if r["snippet"]:
                out.append((f"Excerpt for signal {r['signal']}", r["snippet"]))
    return [(label, t) for label, t in out if t and t.strip()]


def render(secs: list[tuple[str, str]], per_section: int, total: int) -> tuple[str, list[str]]:
    """Sections as one prompt block, capped. Returns (text, notes about what was cut)."""
    parts, notes, used = [], [], 0
    for label, t in secs:
        room = min(per_section, total - used)
        if room <= 200:
            notes.append(f"{label}: not sent (prompt size limit)")
            continue
        piece = t[:room]
        if len(t) > room:
            notes.append(f"{label}: first {room:,} of {len(t):,} characters sent")
        parts.append(f"[{label}]\n{piece}")
        used += len(piece)
    return "\n\n".join(parts), notes


def filing_header(rows: list[dict], flags: list[str], notes: list[str]) -> str:
    r = rows[0]
    lines = [
        f"Company: {r['company']}" + (f" ({r['ticker']})" if r["ticker"] else ""),
        f"SIC code: {r['sic'] or 'none'}",
        f"Form: {r['form']}" + (f", items {r['items']}" if r["items"] else ""),
        f"Filed: {r['filed_date']}",
        "Signals that fired: " + ", ".join(sorted({x['signal'] for x in rows})),
        "False-alarm risk flags: " + (", ".join(flags) if flags else "none"),
    ]
    where = sorted({x["match_in"] for x in rows if x.get("match_in") and x["match_in"] != "filing"})
    if where:
        lines.append("Signal phrase found only in: " + ", ".join(where))
    if notes:
        lines.append("Text limits: " + "; ".join(notes))
    return "\n".join(lines)


def issuer_context(cik: str, acc: str, by_cik: dict, issuers: dict) -> str:
    others = [r for r in by_cik.get(cik, []) if r["accession_no"] != acc]
    i = issuers.get(cik)
    lines = []
    if i:
        debt = f"${float(i['funded_debt_usd']):,.0f}" if i.get("funded_debt_usd") else "none found in XBRL"
        lines.append(f"Issuer roll-up: {i['total_signals']} signal rows in the feed; cluster = {i['cluster']}; "
                     f"funded debt (latest XBRL) = {debt}.")
    if others:
        seen = sorted({(r["filed_date"], r["form"], r["signal"]) for r in others})[:40]
        lines.append("Other filings by this issuer in the feed (date, form, signal):")
        lines += [f"  {d}  {f}  {s}" for d, f, s in seen]
    else:
        lines.append("No other filings by this issuer are in the feed.")
    return "\n".join(lines)


def norm(s: str) -> str:
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    return " ".join(s.split()).lower()


def quote_ok(quote: str, sent_text: str) -> bool:
    q = norm(quote).strip('"\' ')
    return bool(q) and q in norm(sent_text)


# ----------------------------------------------------------------- API

class Spend:
    def __init__(self, model: str, budget: float):
        self.p = PRICES.get(model, PRICES[DEFAULT_MODEL])
        self.budget, self.total, self.lock = budget, 0.0, threading.Lock()
        self.tokens = Counter()

    def add(self, usage) -> float:
        i, o = usage.input_tokens or 0, usage.output_tokens or 0
        cr = getattr(usage, "cache_read_input_tokens", 0) or 0
        cw = getattr(usage, "cache_creation_input_tokens", 0) or 0
        cost = (i * self.p["in"] + o * self.p["out"] + cr * self.p["cache_read"] + cw * self.p["cache_write"]) / 1e6
        with self.lock:
            self.total += cost
            self.tokens.update({"input": i, "output": o, "cache_read": cr, "cache_write": cw})
        return cost

    def exhausted(self) -> bool:
        return self.total >= self.budget


def ask(client, model: str, pass_no: int, user: str, spend: Spend) -> tuple[dict | None, str, dict]:
    """One request. Returns (answer or None, problem text, usage dict)."""
    msg = client.messages.create(
        model=model, max_tokens=MAX_TOKENS,
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
        output_config={"effort": EFFORT[pass_no],
                       "format": {"type": "json_schema", "schema": SCHEMA_P1 if pass_no == 1 else SCHEMA_P2}},
    )
    cost = spend.add(msg.usage)
    use = {"in": msg.usage.input_tokens or 0, "out": msg.usage.output_tokens or 0,
           "cr": getattr(msg.usage, "cache_read_input_tokens", 0) or 0,
           "cw": getattr(msg.usage, "cache_creation_input_tokens", 0) or 0, "cost": cost}
    if msg.stop_reason != "end_turn":
        return None, f"no usable answer (stop_reason={msg.stop_reason})", use
    try:
        return json.loads(next(b.text for b in reversed(msg.content) if b.type == "text")), "", use
    except (StopIteration, ValueError) as e:
        return None, f"unreadable answer: {e}", use


def ask_checked(client, model, pass_no, user, sent_text, spend) -> tuple[dict | None, str, list[dict], int]:
    """Ask, verify the key quote, re-run once if it is not verbatim. Returns (answer, problem, usages, retries)."""
    uses, retries = [], 0
    ans, problem, use = ask(client, model, pass_no, user, spend)
    uses.append(use)
    if ans is not None and not quote_ok(ans["key_quote"], sent_text):
        retries = 1
        note = ("\n\nYour previous answer's key_quote was not found verbatim in the text above:\n"
                f"\"{ans['key_quote']}\"\nAnswer again. Copy one contiguous passage exactly as it appears.")
        ans2, problem2, use2 = ask(client, model, pass_no, user + note, spend)
        uses.append(use2)
        if ans2 is not None and quote_ok(ans2["key_quote"], sent_text):
            return ans2, "", uses, retries
        bad = ans2 or ans
        bad["_quote_failed"] = True
        return bad, problem2 or "key_quote not found verbatim after one re-run", uses, retries
    return ans, problem, uses, retries


def why_escalate(ans: dict, flags: list[str]) -> list[str]:
    why = []
    if flags:
        why.append("risk flag")
    if ans["confidence"] == "low":
        why.append("low confidence")
    if ans["verdict"] == "unclear":
        why.append("unclear")
    if ans["playbook_tags"]:
        why.append("playbook tag")
    return why


def score_filing(client, model, acc, rows, by_cik, issuers, spend, now) -> dict:
    r0 = rows[0]
    flags = sorted({f for r in rows for f in r["risk_flags"].split(";") if f})
    entry = load_cache(acc)
    base = {
        "accession_no": acc, "cik": r0["cik"], "company": r0["company"], "ticker": r0["ticker"],
        "form": r0["form"], "filed_date": r0["filed_date"],
        "signals": ";".join(sorted({r["signal"] for r in rows})),
        "severity_tier": min(int(r["severity_tier"]) for r in rows),
        "false_alarm_risk_flags": ";".join(flags), "model": model, "prompt_version": PROMPT_VERSION,
        "scored_at": now,
    }
    tot = Counter()

    def tally(uses):
        for u in uses:
            tot.update(u)
        return sum(u["cost"] for u in uses)

    # Pass 1: the filing's own text.
    text1, notes1 = render(sections(entry, rows, deep=False), P1_SECTION, P1_TOTAL)
    user1 = filing_header(rows, flags, notes1) + "\n\nText from the filing:\n\n" + (text1 or "(no text could be extracted)")
    a1, problem1, uses1, retries1 = ask_checked(client, model, 1, user1, text1, spend)
    cost1 = tally(uses1)
    if a1 is None:
        return dict(base, verdict="unclear", confidence="low", playbook_tags="", reason=problem1[:300],
                    key_quote="", key_quote_source="", quote_verified="no", next_check="Re-run this filing.",
                    passes_run=1, pass1_verdict="error", pass1_confidence="", pass1_playbook_tags="",
                    escalated_because="", pass2_change="", quote_retries=retries1, playbook_review="[]",
                    input_tokens=tot["in"], output_tokens=tot["out"], cache_read_tokens=tot["cr"],
                    cache_write_tokens=tot["cw"], cost_usd=f"{cost1:.5f}", pass1_cost_usd=f"{cost1:.5f}",
                    pass2_cost_usd="0")
    p1_failed = bool(a1.pop("_quote_failed", False))
    why = why_escalate(a1, flags) + (["quote check failed"] if p1_failed else [])
    final, final_text, final_failed, retries, cost2, change = a1, text1, p1_failed, retries1, 0.0, ""

    # Pass 2: every cached exhibit plus the issuer's other filings.
    if why and not spend.exhausted():
        text2, notes2 = render(sections(entry, rows, deep=True), P2_SECTION, P2_TOTAL)
        first = {k: a1[k] for k in ("verdict", "confidence", "playbook_tags", "reason", "key_quote")}
        user2 = (filing_header(rows, flags, notes2)
                 + "\n\nThis is a second, deeper review. Reason for the second look: " + ", ".join(why) + "."
                 + "\nFirst-pass answer (from the filing's own text only):\n" + json.dumps(first, ensure_ascii=False)
                 + "\n\n" + issuer_context(r0["cik"], acc, by_cik, issuers)
                 + "\n\nJudge again from scratch with the fuller text below. Keep the first answer only if the "
                   "fuller text supports it. In change_from_first_pass, say in one sentence what changed and why, "
                   "or write \"no change\"."
                 + "\n\nText from the filing and its exhibits:\n\n" + (text2 or "(no text could be extracted)"))
        a2, problem2, uses2, retries2 = ask_checked(client, model, 2, user2, text2, spend)
        cost2 = tally(uses2)
        retries += retries2
        if a2 is not None:
            final_failed = bool(a2.pop("_quote_failed", False))
            final, final_text = a2, text2
            change = a2.get("change_from_first_pass", "")

    verdict, confidence, reason = final["verdict"], final["confidence"], final["reason"]
    if final_failed:
        verdict, confidence = "unclear", "low"
        reason = "Key quote could not be verified against the filing text after one re-run. Model's reason: " + reason
    return dict(
        base, verdict=verdict, confidence=confidence, playbook_tags=";".join(final["playbook_tags"]),
        reason=" ".join(reason.split())[:600], key_quote=" ".join(final["key_quote"].split()),
        key_quote_source=final["key_quote_source"], quote_verified="no" if final_failed else "yes",
        next_check=" ".join(final["next_check"].split())[:300], passes_run=2 if final is not a1 else 1,
        pass1_verdict=a1["verdict"], pass1_confidence=a1["confidence"],
        pass1_playbook_tags=";".join(a1["playbook_tags"]), escalated_because=", ".join(why),
        pass2_change=" ".join(change.split())[:400], quote_retries=retries,
        playbook_review=json.dumps(final["playbook_review"], ensure_ascii=False),
        input_tokens=tot["in"], output_tokens=tot["out"], cache_read_tokens=tot["cr"],
        cache_write_tokens=tot["cw"], cost_usd=f"{cost1 + cost2:.5f}", pass1_cost_usd=f"{cost1:.5f}",
        pass2_cost_usd=f"{cost2:.5f}")


# ----------------------------------------------------------------- io and main

def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def append_scores(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows(rows)


def priority(rows: list[dict], issuers: dict) -> tuple:
    """Backlog order: critical tiers first, then stronger clusters, then newest."""
    tier = min(int(r["severity_tier"]) for r in rows)
    strength = float(issuers.get(rows[0]["cik"], {}).get("cluster_strength") or 0)
    return (tier, -strength, -int(rows[0]["filed_date"].replace("-", "")))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(SCORES_CSV), help="scores file to append to")
    ap.add_argument("--only-file", help="score only the accession numbers listed in this file")
    ap.add_argument("--since", help="score only filings filed on or after this date")
    ap.add_argument("--limit", type=int, help="score at most this many filings")
    ap.add_argument("--budget", type=float, default=1.0, help="stop starting new filings at this spend, USD")
    ap.add_argument("--model", default=os.environ.get("DISTRESS_SCORING_MODEL") or DEFAULT_MODEL)
    ap.add_argument("--estimate", action="store_true", help="count what would be scored; no API calls")
    ap.add_argument("--report", help="write a JSON run summary to this path")
    a = ap.parse_args()

    feed = read_csv(FEED_CSV)
    issuers = {i["cik"]: i for i in read_csv(ISSUERS_CSV)}
    by_acc: dict[str, list[dict]] = defaultdict(list)
    by_cik: dict[str, list[dict]] = defaultdict(list)
    for r in feed:
        by_acc[r["accession_no"]].append(r)
        by_cik[r["cik"]].append(r)
    out_path = Path(a.out)
    done = {(r["accession_no"]) for r in read_csv(out_path)
            if r.get("prompt_version") == PROMPT_VERSION and r.get("model") == a.model}
    todo = [acc for acc in by_acc if acc not in done]
    if a.only_file:
        want = {ln.strip() for ln in Path(a.only_file).read_text().splitlines() if ln.strip()}
        todo = [acc for acc in todo if acc in want]
    if a.since:
        todo = [acc for acc in todo if by_acc[acc][0]["filed_date"] >= a.since]
    todo.sort(key=lambda acc: priority(by_acc[acc], issuers))
    if a.limit:
        todo = todo[:a.limit]
    print(f"{len(by_acc)} filings in the feed, {len(done)} already scored with {a.model} / prompt {PROMPT_VERSION}, "
          f"{len(todo)} to score, budget ${a.budget:.2f}")
    if a.estimate or not todo:
        return 0
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ERROR: ANTHROPIC_API_KEY is not set.", file=sys.stderr)
        return 2

    import anthropic
    client = anthropic.Anthropic(max_retries=5, timeout=300)
    spend = Spend(a.model, a.budget)
    scored, errors, lock = [], [], threading.Lock()

    def work(acc: str) -> None:
        if spend.exhausted():
            return
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            row = score_filing(client, a.model, acc, by_acc[acc], by_cik, issuers, spend, now)
        except anthropic.APIError as e:
            with lock:
                errors.append(f"{acc}: {type(e).__name__}: {str(e)[:200]}")
            return
        with lock:
            scored.append(row)
            append_scores(out_path, [row])        # written as it goes, so a stopped run loses nothing
            if len(scored) % 20 == 0:
                print(f"  {len(scored)}/{len(todo)} scored, ${spend.total:.2f} spent", flush=True)

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        list(pool.map(work, todo))

    left = len(todo) - len(scored)
    summary = {
        "model": a.model, "prompt_version": PROMPT_VERSION, "scored": len(scored), "left_unscored": left,
        "budget_usd": a.budget, "spent_usd": round(spend.total, 4), "budget_hit": spend.exhausted(),
        "tokens": dict(spend.tokens), "errors": errors[:20],
        "verdicts": dict(Counter(r["verdict"] for r in scored)),
        "second_pass_run": sum(1 for r in scored if str(r["passes_run"]) == "2"),
        "quote_retries": sum(int(r["quote_retries"]) for r in scored),
        "quote_unverified": sum(1 for r in scored if r["quote_verified"] == "no"),
    }
    print(json.dumps(summary, indent=2))
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if spend.exhausted() and left:
        print(f"Budget of ${a.budget:.2f} reached. {left} filings left unscored; rerun to continue.")
    return 1 if errors and not scored else 0


if __name__ == "__main__":
    sys.exit(main())
