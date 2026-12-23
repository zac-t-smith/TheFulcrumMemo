#!/usr/bin/env python3
"""
score_distress_filings.py: have Claude judge each row of the distress feed.
===========================================================================

The feed (quant/data/distress_filings.csv) is built from form types, 8-K item
tags and phrase matches. It cannot tell "raise substantial doubt" from
"substantial doubt was alleviated", or a lender forbearance from a legal
settlement. This script reads each row's 300-character snippet and records a
verdict in quant/data/distress_scores.csv, keyed on (accession_no, signal).

Token discipline:
  - Only the snippet is sent, never the filing.
  - A key that already has a score is never sent again.
  - More than BATCH_OVER rows go through the Message Batches API (half price).
  - --estimate prints the expected cost and calls nothing.

Usage:
    python quant/scripts/score_distress_filings.py --estimate
    python quant/scripts/score_distress_filings.py --limit 50      # sample
    python quant/scripts/score_distress_filings.py                 # everything unscored

Credentials: ANTHROPIC_API_KEY in the environment. Model: --model or
DISTRESS_SCORING_MODEL.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FEED_CSV = REPO / "quant" / "data" / "distress_filings.csv"
SCORES_CSV = REPO / "quant" / "data" / "distress_scores.csv"

DEFAULT_MODEL = "claude-opus-5-6"   # Zac chose Opus 5.6 on Dec 22 2026
BATCH_OVER = 100            # above this many rows, use the Batches API
MAX_TOKENS = 2000           # room for brief thinking plus a ~100-token JSON answer
BATCH_POLL_SECONDS = 30
BATCH_MAX_WAIT_SECONDS = 3 * 3600

# $ per million tokens (input, output), from Anthropic's price list, Dec 2026.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-opus-5-6": (4.00, 20.00),
}

SCORE_FIELDS = [
    "accession_no", "signal", "verdict", "stage", "confidence", "reason",
    "model", "scored_at", "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens",
]

SYSTEM = """You review short excerpts from SEC filings for a restructuring research site. \
Each excerpt was flagged automatically as a possible sign of corporate financial distress. \
The flag comes from a form type, an 8-K item number or a phrase match, so many flags are wrong \
or trivial. Your job is to say what the excerpt actually shows.

You see only the excerpt (up to 300 characters, often cut mid-sentence), the company, the form \
and the reason it was flagged. Judge from what is written. Do not use outside knowledge of the \
company, and do not assume facts the excerpt does not state.

verdict:
- "distress": the excerpt states a real sign of financial distress at this company. Examples: a \
bankruptcy petition; a missed payment, default or acceleration; lender forbearance; a \
restructuring support agreement; management or the auditor saying there IS substantial doubt \
about continuing as a going concern; a late filing blamed on liquidity, lender talks or a \
going-concern review; a restatement tied to debt or liquidity.
- "not_distress": the flag is a false alarm. Examples: substantial doubt was alleviated or does \
not exist; a delisting because the company was acquired or chose to move exchanges; a late \
filing for a routine administrative reason; "forbearance" used in a legal settlement or in loan \
boilerplate; a restatement of a technical accounting item; an impairment from a rebrand or \
reorganisation at an otherwise healthy company.
- "unclear": the excerpt is boilerplate, a cross-reference ("incorporated by reference"), or cut \
off before saying anything that decides it.

stage, when the verdict is "distress":
- "in_court": already in bankruptcy, receivership or liquidation.
- "default": payment missed, debt accelerated, forbearance or a restructuring agreement in place.
- "going_concern": stated doubt about survival without a default yet.
- "listing": a stock-exchange deficiency (bid price, equity, late reports) with no stated debt problem.
- "reporting": late or unreliable financial statements with no stated debt problem.
Use "none" when the verdict is not "distress".

A shell or blank-check company saying it has doubt because it has no operations is "distress" \
with stage "going_concern": report what the excerpt says, and let the reader weigh the company.

confidence: "high" when the excerpt states it outright, "medium" when it strongly implies it, \
"low" when you are inferring.

reason: one plain sentence, 25 words or fewer, quoting or paraphrasing the words that decided it."""

SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["distress", "not_distress", "unclear"]},
        "stage": {"type": "string",
                  "enum": ["in_court", "default", "going_concern", "listing", "reporting", "none"]},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "reason": {"type": "string"},
    },
    "required": ["verdict", "stage", "confidence", "reason"],
    "additionalProperties": False,
}

FLAG_REASON = {
    "8k_1.03": "8-K tagged Item 1.03 (bankruptcy or receivership)",
    "t3": "Form T-3 (indenture qualification)",
    "8k_2.04": "8-K tagged Item 2.04 (triggering event that accelerates an obligation)",
    "8k_3.01": "8-K tagged Item 3.01 (delisting notice or listing-rule failure)",
    "8k_4.02": "8-K tagged Item 4.02 (non-reliance on prior financial statements)",
    "nt_10k": "Form NT 10-K (annual report will be late)",
    "nt_10q": "Form NT 10-Q (quarterly report will be late)",
    "going_concern": "10-K/10-Q containing the phrases 'substantial doubt' and 'going concern'",
    "8k_2.06": "8-K tagged Item 2.06 (material impairment)",
    "8k_forbearance": "8-K tagged Item 1.01 or 2.03 whose text mentions forbearance",
    "8k_rsa": "8-K tagged Item 1.01 or 2.03 whose text mentions a restructuring support agreement",
}


def user_prompt(r: dict) -> str:
    return (f"Company: {r['company']}\nForm: {r['form']}"
            + (f" (items {r['items']})" if r["items"] else "")
            + f"\nFlagged because: {FLAG_REASON.get(r['signal'], r['signal'])}"
            + f"\nExcerpt: {r['snippet']}")


def params(r: dict, model: str) -> dict:
    return {
        "model": model,
        "max_tokens": MAX_TOKENS,
        # The instructions are identical on every request, so mark them cacheable.
        "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": user_prompt(r)}],
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
    }


def custom_id(r: dict) -> str:
    return f"{r['accession_no']}__{r['signal'].replace('.', '-')}"   # batch ids allow [A-Za-z0-9_-]


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def to_score(r: dict, message, model: str, now: str) -> dict:
    """Turn one API message into a score row. A response with no usable JSON is recorded as an error."""
    base = {"accession_no": r["accession_no"], "signal": r["signal"], "model": model, "scored_at": now,
            "input_tokens": message.usage.input_tokens, "output_tokens": message.usage.output_tokens,
            "cache_read_tokens": getattr(message.usage, "cache_read_input_tokens", 0) or 0,
            "cache_write_tokens": getattr(message.usage, "cache_creation_input_tokens", 0) or 0}
    if message.stop_reason != "end_turn":
        return dict(base, verdict="error", stage="none", confidence="low",
                    reason=f"no usable answer (stop_reason={message.stop_reason})")
    try:
        text = next(b.text for b in reversed(message.content) if b.type == "text")
        d = json.loads(text)
        return dict(base, verdict=d["verdict"], stage=d["stage"], confidence=d["confidence"],
                    reason=" ".join(str(d["reason"]).split())[:300])
    except (StopIteration, ValueError, KeyError) as e:
        return dict(base, verdict="error", stage="none", confidence="low", reason=f"unreadable answer: {e}")


def score_sync(client, rows: list[dict], model: str) -> list[dict]:
    import anthropic
    out = []
    for i, r in enumerate(rows, 1):
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            out.append(to_score(r, client.messages.create(**params(r, model)), model, now))
        except anthropic.BadRequestError as e:
            out.append({"accession_no": r["accession_no"], "signal": r["signal"], "verdict": "error",
                        "stage": "none", "confidence": "low", "reason": f"request rejected: {e.message}"[:300],
                        "model": model, "scored_at": now, "input_tokens": 0, "output_tokens": 0,
                        "cache_read_tokens": 0, "cache_write_tokens": 0})
        if i % 25 == 0:
            print(f"  scored {i}/{len(rows)}", flush=True)
    return out


def score_batch(client, rows: list[dict], model: str) -> list[dict]:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    by_id = {custom_id(r): r for r in rows}
    batch = client.messages.batches.create(requests=[
        Request(custom_id=cid, params=MessageCreateParamsNonStreaming(**params(r, model)))
        for cid, r in by_id.items()])
    print(f"batch {batch.id} submitted with {len(by_id)} requests", flush=True)
    waited = 0
    while True:
        batch = client.messages.batches.retrieve(batch.id)
        if batch.processing_status == "ended":
            break
        if waited >= BATCH_MAX_WAIT_SECONDS:
            raise RuntimeError(f"batch {batch.id} still running after {waited // 60} minutes; "
                               "rerun later, already-scored rows are skipped")
        time.sleep(BATCH_POLL_SECONDS)
        waited += BATCH_POLL_SECONDS
        if waited % 300 == 0:
            print(f"  waiting, {batch.request_counts.processing} still processing", flush=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = []
    for res in client.messages.batches.results(batch.id):
        r = by_id.get(res.custom_id)
        if r is None:
            continue
        if res.result.type == "succeeded":
            out.append(to_score(r, res.result.message, model, now))
        else:
            # errored / canceled / expired: leave unscored so the next run retries it
            print(f"  {res.custom_id}: {res.result.type}", flush=True)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--model", default=os.environ.get("DISTRESS_SCORING_MODEL") or DEFAULT_MODEL)
    ap.add_argument("--limit", type=int, help="score at most this many rows (a spread across signals)")
    ap.add_argument("--estimate", action="store_true", help="print the expected cost and stop")
    ap.add_argument("--no-batch", action="store_true", help="never use the Batches API")
    a = ap.parse_args()

    feed = read_csv(FEED_CSV)
    done = {(s["accession_no"], s["signal"]) for s in read_csv(SCORES_CSV) if s["verdict"] != "error"}
    todo = [r for r in feed if (r["accession_no"], r["signal"]) not in done and r["snippet"].strip()]
    no_text = sum(1 for r in feed if not r["snippet"].strip())
    if a.limit and len(todo) > a.limit:
        # Round-robin across signals so a sample covers every kind of row.
        groups: dict[str, list[dict]] = {}
        for r in sorted(todo, key=lambda r: r["filed_date"], reverse=True):
            groups.setdefault(r["signal"], []).append(r)
        picked: list[dict] = []
        while len(picked) < a.limit and any(groups.values()):
            for g in groups.values():
                if g and len(picked) < a.limit:
                    picked.append(g.pop(0))
        todo = picked

    use_batch = len(todo) > BATCH_OVER and not a.no_batch
    pin, pout = PRICES.get(a.model, (None, None))
    est_in = sum((len(SYSTEM) + len(user_prompt(r))) / 3.6 + 350 for r in todo)   # +350: schema overhead seen in the sample
    est_out = 220 * len(todo)
    print(f"feed rows: {len(feed)} | already scored: {len(done)} | no snippet (skipped): {no_text} | to score: {len(todo)}")
    if pin is not None:
        est = (est_in * pin + est_out * pout) / 1e6 * (0.5 if use_batch else 1.0)
        print(f"model: {a.model} | {'batch (half price)' if use_batch else 'direct'} | "
              f"estimated ~{est_in / 1e6:.2f}M input + ~{est_out / 1e6:.2f}M output tokens, about ${est:.2f}")
    else:
        print(f"model: {a.model} (no price on file, cost not estimated)")
    if a.estimate or not todo:
        return 0

    import anthropic
    client = anthropic.Anthropic()
    try:
        scores = score_batch(client, todo, a.model) if use_batch else score_sync(client, todo, a.model)
    except anthropic.AuthenticationError:
        print("ERROR: the Anthropic API key was rejected. Check the ANTHROPIC_API_KEY secret.", file=sys.stderr)
        return 1
    except anthropic.RateLimitError as e:
        print(f"ERROR: rate limited after retries: {e.message}", file=sys.stderr)
        return 1
    except anthropic.APIStatusError as e:
        print(f"ERROR: Anthropic API returned {e.status_code}: {e.message}", file=sys.stderr)
        return 1
    except anthropic.APIConnectionError as e:
        print(f"ERROR: could not reach the Anthropic API: {e}", file=sys.stderr)
        return 1

    # Replace any earlier error rows for the same key, then append.
    fresh = {(s["accession_no"], s["signal"]) for s in scores}
    kept = [s for s in read_csv(SCORES_CSV) if (s["accession_no"], s["signal"]) not in fresh]
    SCORES_CSV.parent.mkdir(parents=True, exist_ok=True)
    with SCORES_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SCORE_FIELDS, lineterminator="\n", restval="0")
        w.writeheader()
        w.writerows(kept + scores)

    tin = sum(int(s["input_tokens"]) for s in scores)
    tout = sum(int(s["output_tokens"]) for s in scores)
    tread = sum(int(s["cache_read_tokens"]) for s in scores)
    twrite = sum(int(s["cache_write_tokens"]) for s in scores)
    print(f"scored {len(scores)} rows | verdicts: {dict(Counter(s['verdict'] for s in scores))}")
    line = f"actual tokens: {tin:,} input + {tread:,} cache-read + {twrite:,} cache-write + {tout:,} output"
    if pin is not None:
        # Cache reads bill at about a tenth of the input rate, cache writes at 1.25x.
        cost = (tin * pin + tread * pin * 0.1 + twrite * pin * 1.25 + tout * pout) / 1e6
        line += f" = about ${cost * (0.5 if use_batch else 1.0):.2f}"
    print(line)
    print(f"SCORED={len(scores)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
