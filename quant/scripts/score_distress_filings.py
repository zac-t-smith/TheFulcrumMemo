#!/usr/bin/env python3
"""
score_distress_filings.py: two-pass Claude scoring of the distress filings feed.
===============================================================================

One verdict per FILING (accession number), covering every signal row that
filing produced. Reads only what is already in the repo:

    quant/data/distress_filings.csv     signal rows and risk flags
    quant/data/distress_text/*.json     cached filing text (never refetched here)
    quant/data/distress_issuers.csv     issuer roll-up, for context in both passes

Pass 1 scores every filing from the filing's own text plus a list of the
issuer's other signals in the feed. Pass 2 re-scores with every cached exhibit
when pass 1 is "unclear", has low confidence, or gives a distress or LME
verdict to a filing that carries a false-alarm risk flag (the verdict
contradicts the flag). Both passes use the same model.

Two ways to send the requests:
    default     one request at a time, for the small daily run
    --batch     Message Batches API, half price, for the backlog. Work goes out
                in chunks in priority order (Tier 1, then stronger clusters,
                then the rest); spend is added up from token usage after every
                batch and no chunk is sent that is projected to pass --budget.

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
    python quant/scripts/score_distress_filings.py --batch --budget 40   # backlog, resumable
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import threading
import time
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
PROMPT_VERSION = "c1"
MAX_TOKENS = 6000            # includes the model's thinking
EFFORT = {1: "low", 2: "medium"}
WORKERS = 4
BATCH_DISCOUNT = 0.5
BATCH_POLL_SECONDS = 30
BATCH_MAX_WAIT_SECONDS = 100 * 60     # a batch still running after this is cancelled; finished requests are kept
FIRST_CHUNK, MAX_CHUNK, SYNC_CHUNK = 250, 1500, 12
BUDGET_MARGIN = 1.15                  # projected cost of a chunk is padded by this before it is compared to the budget
EST_OUT_TOKENS = {1: 900, 2: 1600}    # starting guess per request, replaced by the running average
EST_P2_RATE = 0.20                    # starting guess for the share of filings that need pass 2
CHARS_PER_TOKEN = 3.3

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
    "cache_write_tokens", "cost_usd", "pass1_cost_usd", "pass2_cost_usd", "sent_as",
]

SYSTEM = """You review SEC filings for a restructuring analyst who tracks companies heading into distress, liability management exercises (LMEs) and bankruptcy. Each request gives you one filing that a keyword screen picked up, the signals that fired, any deterministic "this may be a false alarm" risk flags, and text taken from the filing. Judge what the filing actually shows.

How to judge

1. Read the text before the labels. The signals and risk flags are leads from a keyword screen, not conclusions. A risk flag means "look harder", never "dismiss". You are also given the issuer's other signals in the feed. Use them to judge how seriously to read this filing (a late 10-Q weeks after a restatement 8-K is not a routine delay), but the verdict, the tags and the quote must rest on this filing's own text.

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
   A filing that looks routine but whose text shows a tactic is "lme_or_restructuring_move", never "likely_false_alarm".

3. Tell ordinary corporate finance from stress. Investment-grade companies exchange a target's notes after a merger, refinance early, and amend facilities to cut pricing or add capacity. Those are not distress. Stress shows in the terms: waivers, defaults, covenant relief, higher pricing, shorter leashes, added collateral, minimum liquidity tests, paid-in-kind interest, grace periods, going-concern doubt, advisors, a CRO.

4. Some risk flags change what a signal means. disputed_default: the company contests the lender's default or acceleration notice, so treat the default as asserted and contingent, not as a confirmed payment default, and say so. existing_case_update: the Item 1.03 8-K reports a step in a bankruptcy case that already existed (a sale, a confirmation order, an effective date), not a new petition; it is still distress, but say it is an update. going_concern_negated: the filing says substantial doubt does not exist or was alleviated; check whether that is the current conclusion or a statement about a prior period. regained_compliance, voluntary_listing_transfer, holder_count_only: the delisting item may report a cure, a chosen move between exchanges or tiers, or a shareholder-count rule rather than financial weakness. A "Tier note: bankruptcy_warning" line means the filing's own text says the company may have to seek bankruptcy protection.

5. Issuer type matters. Securitization trusts, BDCs, funds and ETFs use words like "forbearance" as routine contract terms. SPAC shells carry going-concern language by design. Say so when that is what you see, but still check whether this one is different.

Verdicts
- real_distress: the filing shows financial distress now: default, acceleration, missed payment, bankruptcy, forbearance after a default, substantial doubt at a company with real debt or a real cash shortfall, a restructuring in progress.
- lme_or_restructuring_move: the filing shows a liability management or restructuring transaction or a step toward one (any checklist tactic, a CRO, an RSA, a distressed exchange), whether or not a default has happened.
- watch: stress signs that are not yet distress, or an early-stage company whose going-concern doubt is about funding runway rather than debt.
- likely_false_alarm: the text shows the signal fired on routine language or an ordinary event (boilerplate, a healthy refinancing, a delisting caused by an acquisition, a shell company's standard disclosure). Give the reason.
- unclear: the text does not let you decide. Use this instead of guessing, for example when the item only incorporates other material by reference or the excerpt is cut off before the substance.

Playbook tags
Tag a tactic only when this filing's text shows it happening: done, agreed, launched or announced in this filing. Do not tag a tactic because the structure would permit it, because the issuer's other filings suggest it, or because it is the usual next step. A suspicion that is not shown in the text goes in next_check (for example "check whether the new borrower is an unrestricted subsidiary"), not in playbook_tags. Use only tags the text supports. Map the checklist to tags like this: drop_down, uptier_priming, double_dip, pari_plus, amend_and_extend, forbearance, rsa as named; exchange_offer becomes distressed_exchange (and non_pro_rata_exchange when not offered to all holders); exit_consents becomes distressed_exchange unless the context is plainly a healthy merger-related exchange, in which case use no tag; sponsor_rescue becomes sponsor_new_money. Also available: dip_or_chapter11, cro_appointment, missed_coupon, covenant_breach_or_waiver, asset_sale_for_liquidity, going_concern. An empty list is correct for a routine filing.

Key quote
key_quote must be copied character for character from one contiguous passage of the text provided, at most 40 words, with no ellipsis, no paraphrase and no stitching of separate passages. Pick the passage that best supports your verdict. Never take key_quote from forward-looking-statement disclaimers, risk factors or safe-harbor boilerplate (lists of things that "may" or "could" happen, "risks include"). Quote the operative statement of what happened or what was agreed. If boilerplate is the only support there is, quote the nearest statement of fact, lower your confidence and say so in reason. key_quote_source is the bracketed section label it came from, for example "8-K Item 2.04" or "Exhibit EX-10.1". The quote is checked by a program against the text; a quote that is not found exactly invalidates your answer.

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
    if any(x.get("tier_reason") for x in rows):
        lines.append("Tier note: " + ", ".join(sorted({x["tier_reason"] for x in rows if x.get("tier_reason")})))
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
        seen = sorted({(r["filed_date"], r["form"], r["signal"], r["risk_flags"]) for r in others})
        more = len(seen) - 30
        lines.append("Other signals from this issuer in the feed (date, form, signal, risk flags)"
                     + (f", newest 30 of {len(seen)}:" if more > 0 else ":"))
        lines += [f"  {d}  {f}  {s}" + (f"  [{fl.replace(';', ', ')}]" if fl else "") for d, f, s, fl in seen[-30:]]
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
    def __init__(self, model: str, budget: float, discount: float = 1.0):
        self.p = PRICES.get(model, PRICES[DEFAULT_MODEL])
        self.budget, self.total, self.lock = budget, 0.0, threading.Lock()
        self.discount = discount
        self.tokens = Counter()
        self.out_seen = {1: [0, 0], 2: [0, 0]}       # pass -> [requests, output tokens]
        self.calib = 1.0                             # actual / projected cost of finished chunks, set by main()

    def price(self, i: int, o: int, cr: int = 0, cw: int = 0) -> float:
        return (i * self.p["in"] + o * self.p["out"] + cr * self.p["cache_read"]
                + cw * self.p["cache_write"]) / 1e6 * self.discount

    def add(self, usage, pass_no: int) -> dict:
        i, o = usage.input_tokens or 0, usage.output_tokens or 0
        cr = getattr(usage, "cache_read_input_tokens", 0) or 0
        cw = getattr(usage, "cache_creation_input_tokens", 0) or 0
        cost = self.price(i, o, cr, cw)
        with self.lock:
            self.total += cost
            self.tokens.update({"input": i, "output": o, "cache_read": cr, "cache_write": cw})
            self.out_seen[pass_no][0] += 1
            self.out_seen[pass_no][1] += o
        return {"in": i, "out": o, "cr": cr, "cw": cw, "cost": cost}

    def estimate(self, pass_no: int, user: str) -> float:
        """Projected cost of one request, from its size and the average answer length so far."""
        n, o = self.out_seen[pass_no]
        out = o / n if n >= 20 else EST_OUT_TOKENS[pass_no]
        return self.price(int((len(SYSTEM) + len(user)) / CHARS_PER_TOKEN), int(out)) * BUDGET_MARGIN * self.calib

    def room(self) -> float:
        return self.budget - self.total

    def exhausted(self) -> bool:
        return self.total >= self.budget


def params(model: str, pass_no: int, user: str) -> dict:
    return dict(
        model=model, max_tokens=MAX_TOKENS,
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
        output_config={"effort": EFFORT[pass_no],
                       "format": {"type": "json_schema", "schema": SCHEMA_P1 if pass_no == 1 else SCHEMA_P2}},
    )


def read_message(msg, pass_no: int, spend: Spend) -> tuple[dict | None, str, dict]:
    """(answer or None, problem text, usage dict) from one response."""
    use = spend.add(msg.usage, pass_no)
    if msg.stop_reason != "end_turn":
        return None, f"no usable answer (stop_reason={msg.stop_reason})", use
    try:
        return json.loads(next(b.text for b in reversed(msg.content) if b.type == "text")), "", use
    except (StopIteration, ValueError) as e:
        return None, f"unreadable answer: {e}", use


NO_USE = {"in": 0, "out": 0, "cr": 0, "cw": 0, "cost": 0.0}


class Sender:
    """Sends a set of requests {key: user prompt} for one pass and returns {key: (answer, problem, usage)}."""

    def __init__(self, client, model: str, spend: Spend, batch: bool):
        self.client, self.model, self.spend, self.batch = client, model, spend, batch
        self.errors: list[str] = []
        self.batches: list[dict] = []
        self.stop = False                 # set when a batch had to be cancelled; no more work is sent
        self.deadline: float | None = None   # time.monotonic() after which nothing new is sent

    def send(self, pass_no: int, prompts: dict[str, str], label: str) -> dict:
        if self.deadline is not None and time.monotonic() > self.deadline:
            self.stop = True
        if not prompts or self.stop:
            return {}
        return self._batch(pass_no, prompts, label) if self.batch else self._sync(pass_no, prompts)

    def _sync(self, pass_no: int, prompts: dict[str, str]) -> dict:
        import anthropic
        out, lock = {}, threading.Lock()

        def one(key: str) -> None:
            try:
                msg = self.client.messages.create(**params(self.model, pass_no, prompts[key]))
            except anthropic.APIError as e:
                with lock:
                    self.errors.append(f"{key}: {type(e).__name__}: {str(e)[:200]}")
                return
            res = read_message(msg, pass_no, self.spend)
            with lock:
                out[key] = res

        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            list(pool.map(one, prompts))
        return out

    def _batch(self, pass_no: int, prompts: dict[str, str], label: str) -> dict:
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
        from anthropic.types.messages.batch_create_params import Request

        ids = {f"p{pass_no}_{key}": key for key in prompts}       # batch ids allow [A-Za-z0-9_-]
        batch = self.client.messages.batches.create(requests=[
            Request(custom_id=cid, params=MessageCreateParamsNonStreaming(**params(self.model, pass_no, prompts[key])))
            for cid, key in ids.items()])
        print(f"  batch {batch.id} ({label}): {len(ids)} requests submitted", flush=True)
        waited, cancelled = 0, False
        while True:
            batch = self.client.messages.batches.retrieve(batch.id)
            if batch.processing_status == "ended":
                break
            late = self.deadline is not None and time.monotonic() > self.deadline + 600
            if (waited >= BATCH_MAX_WAIT_SECONDS or late) and not cancelled:
                print(f"  batch {batch.id} still running after {waited // 60} minutes: cancelling, keeping what finished",
                      flush=True)
                self.client.messages.batches.cancel(batch.id)
                cancelled, self.stop = True, True
            time.sleep(BATCH_POLL_SECONDS)
            waited += BATCH_POLL_SECONDS
            if waited % 300 == 0:
                print(f"    waiting {waited // 60} min, {batch.request_counts.processing} still processing", flush=True)
        out, before = {}, self.spend.total
        for res in self.client.messages.batches.results(batch.id):
            key = ids.get(res.custom_id)
            if key is None:
                continue
            if res.result.type == "succeeded":
                out[key] = read_message(res.result.message, pass_no, self.spend)
            else:
                # errored / canceled / expired: left unscored, so the next run retries it
                self.errors.append(f"{key}: batch result {res.result.type}")
        self.batches.append({"id": batch.id, "what": label, "requests": len(ids), "succeeded": len(out),
                             "minutes": round(waited / 60, 1), "cost_usd": round(self.spend.total - before, 4),
                             "spent_after_usd": round(self.spend.total, 4)})
        print(f"  batch {batch.id} done: {len(out)}/{len(ids)} answered, ${self.spend.total - before:.2f} this batch, "
              f"${self.spend.total:.2f} of ${self.spend.budget:.2f} spent", flush=True)
        return out


def why_escalate(ans: dict, flags: list[str]) -> list[str]:
    """Reasons for a second pass: unclear, low confidence, or a verdict that contradicts a false-alarm flag."""
    why = []
    if ans["verdict"] == "unclear":
        why.append("unclear")
    if ans["confidence"] == "low":
        why.append("low confidence")
    if flags and ans["verdict"] in ("real_distress", "lme_or_restructuring_move"):
        why.append("verdict contradicts risk flag")
    return why


RETRY_NOTE = ("\n\nYour previous answer's key_quote was not found verbatim in the text above:\n\"{q}\"\n"
              "Answer again. Copy one contiguous passage exactly as it appears.")


def fits(spend: Spend, costs: dict[str, float], order: list[str]) -> list[str]:
    """The leading keys, in order, whose projected cost fits in the budget that is left."""
    keep, used = [], 0.0
    for k in order:
        if used + costs[k] > spend.room():
            break
        keep.append(k)
        used += costs[k]
    return keep


def run_pass(sender: Sender, pass_no: int, prompts: dict[str, str], texts: dict[str, str], label: str) -> dict:
    """One pass with the quote check. Returns {key: {ans, problem, uses, retries, failed}} for answered keys."""
    spend = sender.spend
    order = fits(spend, {k: spend.estimate(pass_no, u) for k, u in prompts.items()}, list(prompts))
    got = sender.send(pass_no, {k: prompts[k] for k in order}, label)
    res = {k: {"ans": a, "problem": pr, "uses": [u], "retries": 0, "failed": False} for k, (a, pr, u) in got.items()}
    bad = [k for k, v in res.items() if v["ans"] is not None and not quote_ok(v["ans"]["key_quote"], texts[k])]
    if bad:
        again = {k: prompts[k] + RETRY_NOTE.format(q=res[k]["ans"]["key_quote"]) for k in bad}
        order2 = fits(spend, {k: spend.estimate(pass_no, u) for k, u in again.items()}, bad)
        got2 = sender.send(pass_no, {k: again[k] for k in order2}, label + ", quote re-run")
        for k in bad:
            v = res[k]
            v["retries"] = 1 if k in got2 else 0
            a2, pr2, u2 = got2.get(k, (None, "re-run not sent", NO_USE))
            if k in got2:
                v["uses"].append(u2)
            if a2 is not None and quote_ok(a2["key_quote"], texts[k]):
                v["ans"], v["problem"] = a2, ""
            else:
                v["ans"] = a2 or v["ans"]
                v["failed"] = True
                v["problem"] = pr2 or "key_quote not found verbatim after one re-run"
    return res


def score_chunk(sender: Sender, accs: list[str], by_acc, by_cik, issuers, now_fn) -> list[dict]:
    """Both passes for a set of filings. Returns finished score rows (filings with no pass 1 answer are left out)."""
    model, spend = sender.model, sender.spend
    ctx, prompts1, texts1 = {}, {}, {}
    for acc in accs:
        rows = by_acc[acc]
        flags = sorted({f for r in rows for f in r["risk_flags"].split(";") if f})
        entry = load_cache(acc)
        text1, notes1 = render(sections(entry, rows, deep=False), P1_SECTION, P1_TOTAL)
        ctx[acc] = (rows, flags, entry)
        texts1[acc] = text1
        prompts1[acc] = (filing_header(rows, flags, notes1) + "\n\n"
                         + issuer_context(rows[0]["cik"], acc, by_cik, issuers)
                         + "\n\nText from the filing:\n\n" + (text1 or "(no text could be extracted)"))
    r1 = run_pass(sender, 1, prompts1, texts1, f"pass 1, {len(accs)} filings")

    prompts2, texts2, whys = {}, {}, {}
    for acc, v in r1.items():
        if v["ans"] is None:
            continue
        rows, flags, entry = ctx[acc]
        why = why_escalate(v["ans"], flags) + (["quote check failed"] if v["failed"] else [])
        whys[acc] = why
        if not why:
            continue
        text2, notes2 = render(sections(entry, rows, deep=True), P2_SECTION, P2_TOTAL)
        first = {k: v["ans"][k] for k in ("verdict", "confidence", "playbook_tags", "reason", "key_quote")}
        texts2[acc] = text2
        prompts2[acc] = (
            filing_header(rows, flags, notes2)
            + "\n\nThis is a second, deeper review. Reason for the second look: " + ", ".join(why) + "."
            + "\nFirst-pass answer (from the filing's own text only):\n" + json.dumps(first, ensure_ascii=False)
            + "\n\n" + issuer_context(rows[0]["cik"], acc, by_cik, issuers)
            + "\n\nJudge again from scratch with the fuller text below. Keep the first answer only if the "
              "fuller text supports it. In change_from_first_pass, say in one sentence what changed and why, "
              "or write \"no change\"."
            + "\n\nText from the filing and its exhibits:\n\n" + (text2 or "(no text could be extracted)"))
    r2 = run_pass(sender, 2, prompts2, texts2, f"pass 2, {len(prompts2)} filings") if prompts2 else {}

    out = []
    for acc in accs:
        if acc not in r1:
            continue
        rows, flags, _ = ctx[acc]
        r0, v1, v2 = rows[0], r1[acc], r2.get(acc)
        cost1 = sum(u["cost"] for u in v1["uses"])
        cost2 = sum(u["cost"] for u in v2["uses"]) if v2 else 0.0
        tot = Counter()
        for u in v1["uses"] + (v2["uses"] if v2 else []):
            tot.update({k: u[k] for k in ("in", "out", "cr", "cw")})
        base = {
            "accession_no": acc, "cik": r0["cik"], "company": r0["company"], "ticker": r0["ticker"],
            "form": r0["form"], "filed_date": r0["filed_date"],
            "signals": ";".join(sorted({r["signal"] for r in rows})),
            "severity_tier": min(int(r["severity_tier"]) for r in rows),
            "false_alarm_risk_flags": ";".join(flags), "model": model, "prompt_version": PROMPT_VERSION,
            "scored_at": now_fn(), "sent_as": "batch" if sender.batch else "direct",
            "input_tokens": tot["in"], "output_tokens": tot["out"], "cache_read_tokens": tot["cr"],
            "cache_write_tokens": tot["cw"], "cost_usd": f"{cost1 + cost2:.5f}",
            "pass1_cost_usd": f"{cost1:.5f}", "pass2_cost_usd": f"{cost2:.5f}",
        }
        a1 = v1["ans"]
        if a1 is None:
            out.append(dict(base, verdict="unclear", confidence="low", playbook_tags="", reason=v1["problem"][:300],
                            key_quote="", key_quote_source="", quote_verified="no", next_check="Re-run this filing.",
                            passes_run=1, pass1_verdict="error", pass1_confidence="", pass1_playbook_tags="",
                            escalated_because="", pass2_change="", quote_retries=v1["retries"], playbook_review="[]"))
            continue
        why = whys.get(acc, [])
        used2 = bool(v2 and v2["ans"] is not None)
        final, failed = (v2["ans"], v2["failed"]) if used2 else (a1, v1["failed"])
        if why and not used2:
            why = why + ["second pass not run (budget or batch stopped)"]
        verdict, confidence, reason = final["verdict"], final["confidence"], final["reason"]
        if failed:
            verdict, confidence = "unclear", "low"
            reason = "Key quote could not be verified against the filing text after one re-run. Model's reason: " + reason
        out.append(dict(
            base, verdict=verdict, confidence=confidence, playbook_tags=";".join(final["playbook_tags"]),
            reason=" ".join(reason.split())[:600], key_quote=" ".join(final["key_quote"].split()),
            key_quote_source=final["key_quote_source"], quote_verified="no" if failed else "yes",
            next_check=" ".join(final["next_check"].split())[:300], passes_run=2 if used2 else 1,
            pass1_verdict=a1["verdict"], pass1_confidence=a1["confidence"],
            pass1_playbook_tags=";".join(a1["playbook_tags"]), escalated_because=", ".join(why),
            pass2_change=" ".join((final.get("change_from_first_pass", "") if used2 else "").split())[:400],
            quote_retries=v1["retries"] + (v2["retries"] if v2 else 0),
            playbook_review=json.dumps(final["playbook_review"], ensure_ascii=False)))
    return out


# ----------------------------------------------------------------- io and main

def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def append_scores(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    old = read_csv(path)
    if old and list(old[0].keys()) != FIELDS:          # a column was added: rewrite with the new header
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore", restval="")
            w.writeheader()
            w.writerows(old)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows(rows)


def priority(rows: list[dict], issuers: dict) -> tuple:
    """Backlog order: Tier 1 filings, then clustered issuers by strength, then the rest; newest first within each."""
    i = issuers.get(rows[0]["cik"], {})
    tier = min(int(r["severity_tier"]) for r in rows)
    clustered = i.get("cluster") == "yes"
    strength = float(i.get("cluster_strength") or 0) if clustered else 0.0
    group = 0 if tier == 1 else (1 if clustered else 2)
    return (group, -strength, tier, -int(rows[0]["filed_date"].replace("-", "")))


def rough_prompt_chars(rows: list[dict], deep: bool) -> int:
    text, _ = render(sections(load_cache(rows[0]["accession_no"]), rows, deep=deep),
                     P2_SECTION if deep else P1_SECTION, P2_TOTAL if deep else P1_TOTAL)
    return len(text) + 1500


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(SCORES_CSV), help="scores file to append to")
    ap.add_argument("--only-file", help="score only the accession numbers listed in this file")
    ap.add_argument("--since", help="score only filings filed on or after this date")
    ap.add_argument("--limit", type=int, help="score at most this many filings")
    ap.add_argument("--budget", type=float, default=1.0, help="hard spend limit for this run, USD")
    ap.add_argument("--total-budget", type=float,
                    help="hard limit on this run plus every cost already recorded in the scores file, USD "
                         "(overrides --budget; use for a backlog that takes several runs)")
    ap.add_argument("--daily-budget", type=float,
                    help="hard limit on this run plus every cost recorded today (UTC) in the scores file, USD "
                         "(overrides --budget; use for the daily workflow)")
    ap.add_argument("--refresh-feed", action="store_true",
                    help="rewrite src/data/distressRadarFeed.ts with the scores when done")
    ap.add_argument("--max-minutes", type=float, help="send nothing new after this many minutes")
    ap.add_argument("--batch", action="store_true", help="use the Message Batches API (half price, slower)")
    ap.add_argument("--model", default=os.environ.get("DISTRESS_SCORING_MODEL") or DEFAULT_MODEL)
    ap.add_argument("--estimate", action="store_true", help="count and price what would be scored; no API calls")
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
    existing = read_csv(out_path)
    done = {(r["accession_no"]) for r in existing
            if r.get("prompt_version") == PROMPT_VERSION and r.get("model") == a.model}
    already_spent = sum(float(r.get("cost_usd") or 0) for r in existing)
    if a.total_budget is not None:
        a.budget = max(0.0, a.total_budget - already_spent)
        print(f"Total budget ${a.total_budget:.2f}; ${already_spent:.2f} already recorded in {out_path.name}; "
              f"${a.budget:.2f} left for this run.")
    todo = [acc for acc in by_acc if acc not in done]
    if a.only_file:
        want = {ln.strip() for ln in Path(a.only_file).read_text().splitlines() if ln.strip()}
        todo = [acc for acc in todo if acc in want]
    if a.since:
        todo = [acc for acc in todo if by_acc[acc][0]["filed_date"] >= a.since]
    todo.sort(key=lambda acc: priority(by_acc[acc], issuers))
    if a.limit:
        todo = todo[:a.limit]
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    spent_today = sum(float(r.get("cost_usd") or 0) for r in existing if (r.get("scored_at") or "").startswith(today))
    if a.daily_budget is not None:
        a.budget = max(0.0, a.daily_budget - spent_today)
        print(f"Daily budget ${a.daily_budget:.2f}; ${spent_today:.2f} already recorded today; ${a.budget:.2f} left.")
    spend = Spend(a.model, a.budget, BATCH_DISCOUNT if a.batch else 1.0)

    def finish(summary: dict) -> None:
        print(json.dumps(summary, indent=2))
        if a.report:
            Path(a.report).parent.mkdir(parents=True, exist_ok=True)
            Path(a.report).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        if a.refresh_feed:
            import fetch_distress_filings as feed_mod
            print(f"feed rewritten with scores: {feed_mod.write_ts(feed_mod.read_csv())} rows")

    print(f"{len(by_acc)} filings in the feed, {len(done)} already scored with {a.model} / prompt {PROMPT_VERSION}, "
          f"{len(todo)} to score, budget ${a.budget:.2f}, {'batch' if a.batch else 'direct'} requests")
    if a.estimate:
        p1 = sum(spend.estimate(1, "x" * rough_prompt_chars(by_acc[acc], False)) for acc in todo)
        print(f"Projected pass 1 cost for all {len(todo)}: ${p1:.2f} (padded {BUDGET_MARGIN}x). Pass 2 is extra, "
              f"on roughly {EST_P2_RATE:.0%} of filings.")
        groups = Counter(priority(by_acc[acc], issuers)[0] for acc in todo)
        print(f"Order: {groups[0]} Tier 1 filings, {groups[1]} from clustered issuers, {groups[2]} others.")
        return 0
    base_summary = {"model": a.model, "prompt_version": PROMPT_VERSION, "sent_as": "batch" if a.batch else "direct",
                    "daily_budget_usd": a.daily_budget, "spent_today_before_usd": round(spent_today, 4)}
    if not todo:
        finish(dict(base_summary, scored=0, left_unscored=0, spent_usd=0, budget_usd=a.budget, budget_hit=False,
                    key_missing=False, errors=[], error_count=0))
        return 0
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ERROR: ANTHROPIC_API_KEY is not set.", file=sys.stderr)
        finish(dict(base_summary, scored=0, left_unscored=len(todo), spent_usd=0, budget_usd=a.budget,
                    budget_hit=False, key_missing=True, errors=["ANTHROPIC_API_KEY is not set"], error_count=1))
        return 2

    import anthropic
    client = anthropic.Anthropic(max_retries=5, timeout=300)
    sender = Sender(client, a.model, spend, a.batch)
    if a.max_minutes:
        sender.deadline = time.monotonic() + a.max_minutes * 60
    now_fn = lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    scored: list[dict] = []
    p2_seen, pos, chunk_no = [0, 0], 0, 0          # [filings scored, filings that got pass 2]
    calib, proj_sum, actual_sum = 1.0, 0.0, 0.0    # projections are scaled by what earlier chunks really cost

    while todo and not spend.exhausted() and not sender.stop:
        # Size the next chunk so that pass 1 plus the expected pass 2 work fits in what is left of the budget.
        p2_rate = p2_seen[1] / p2_seen[0] if p2_seen[0] >= 50 else EST_P2_RATE
        cap = SYNC_CHUNK if not a.batch else (FIRST_CHUNK if chunk_no == 0 else MAX_CHUNK)
        chunk, projected = [], 0.0
        for acc in todo[:cap]:
            rows = by_acc[acc]
            est = (spend.estimate(1, "x" * rough_prompt_chars(rows, False))
                   + p2_rate * spend.estimate(2, "x" * rough_prompt_chars(rows, True)))
            if projected + est > spend.room():
                break
            chunk.append(acc)
            projected += est
        if not chunk or (a.batch and len(chunk) < 10 and len(chunk) < len(todo)):
            print(f"Next chunk is projected to pass the budget (${spend.total:.2f} of ${a.budget:.2f} spent). Stopping.")
            break
        chunk_no += 1
        print(f"chunk {chunk_no}: {len(chunk)} filings, projected ${projected:.2f}, ${spend.total:.2f} spent so far",
              flush=True)
        before = spend.total
        rows_out = score_chunk(sender, chunk, by_acc, by_cik, issuers, now_fn)
        proj_sum, actual_sum = proj_sum + projected / calib, actual_sum + spend.total - before
        if len(rows_out) >= 0.9 * len(chunk):
            calib = spend.calib = min(1.2, max(0.5, actual_sum / proj_sum))
        append_scores(out_path, rows_out)          # written after every chunk, so a stopped run loses nothing
        scored += rows_out
        p2_seen[0] += len(rows_out)
        p2_seen[1] += sum(1 for r in rows_out if str(r["passes_run"]) == "2")
        got = {r["accession_no"] for r in rows_out}
        todo = [acc for acc in todo if acc not in got]     # a filing the budget cut from a batch stays in line
        if not got:
            break
        print(f"  {len(scored)} scored, {len(todo)} to go, ${spend.total:.2f} of ${a.budget:.2f} spent", flush=True)

    left = len(todo)
    summary = {
        **base_summary,
        "scored": len(scored), "left_unscored": left,
        "budget_usd": a.budget, "spent_usd": round(spend.total, 4),
        "spent_before_this_run_usd": round(already_spent, 4), "total_budget_usd": a.total_budget,
        "budget_hit": (bool(left) and not sender.stop and not sender.errors) or spend.exhausted(),
        "key_missing": False,
        "stopped_on_slow_batch": sender.stop,
        "tokens": dict(spend.tokens), "errors": sender.errors[:20], "error_count": len(sender.errors),
        "batches": sender.batches,
        "verdicts": dict(Counter(r["verdict"] for r in scored)),
        "second_pass_run": sum(1 for r in scored if str(r["passes_run"]) == "2"),
        "quote_retries": sum(int(r["quote_retries"]) for r in scored),
        "quote_unverified": sum(1 for r in scored if r["quote_verified"] == "no"),
    }
    finish(summary)
    if left:
        print(f"{left} filings left unscored (${spend.total:.2f} of ${a.budget:.2f} spent); rerun to continue.")
    return 1 if sender.errors and not scored else 0


if __name__ == "__main__":
    sys.exit(main())
