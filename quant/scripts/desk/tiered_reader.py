#!/usr/bin/env python3
"""Tiered reader: a cheap model reads every page, a strong model reasons over
what was verified, and code checks both.

How one document is read (the "cascade"):

  1. Code      splits the document into chunks. Free.
  2. Reader    (Claude Haiku 5.5) reads every chunk and pulls out the facts that
               bear on the questions, each with a word-for-word quote.
  3. Code      looks every quote up in the document. A quote that is not there
               is rejected and logged. What survives is the fact ledger.
  4. Analyst   (Claude Opus 5.6) answers the questions from the ledger alone.
  5. Code      checks each answer: its quotes must be in the document and its
               numbers must be in its quotes.
  6. Repair    an answer that fails, comes back "not found", or that the analyst
               says is incomplete, is escalated: the analyst gets the raw passages
               around the ledger facts and keyword hits for that question.
  7. What still fails is kept and marked unverified, with the reason. Nothing
     is dropped.

The Governor holds the money. Every request is priced before it is sent and
refused ("shed") when it would break the cap; every response is priced from
the token counts the API reports. Answers are cached by the hash of the
request, so the same text is never paid for twice.

`read_whole` is the simple alternative the cascade has to beat: the strong
model reads the whole document in one request. `bakeoff.py` runs both.

Routes under test (none is a default; `bakeoff.py` measures them):

  double_read      a second, independent reader pass makes an inventory of what
                   each section sets, on shifted chunk boundaries. Facts from the
                   two passes are matched by where their quotes sit in the text,
                   and the overlap gives a capture-recapture estimate of how many
                   facts both passes missed.
  doubt            the cheap model answers three times from the ledger, in three
                   orders. Code compares the three (found or not, yes or no, the
                   figures, where the quotes sit). Only a question whose answers
                   fail a check, disagree, or say they are incomplete goes to the
                   stronger model with raw passages.
  doubt_hard       the same, and questions marked "hard" in the template always go
                   to the stronger model.
  combined         double_read and doubt_hard together.
  best_of_three    two reader passes and three first answers, the best one kept,
                   and no stronger model at all.
  checks_only      the same, and the stronger model sees only a question where no
                   first answer passed the code checks.
  parts_unchecked  control: reading in parts, with the ledger's quote check off.
  whole_ledger     control: the ledger's quote check, without reading in parts.

Every second look, extra try and escalation is logged with whether it changed
the answer, so the report can show what was spent on checks that changed nothing.

Standard library only, except the `anthropic` package inside AnthropicBackend.
"""

from __future__ import annotations

import copy
import hashlib
import html
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from functools import cached_property
from math import sqrt
from pathlib import Path

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-6"
OPUS = "claude-opus-5-6"
FABLE = "claude-fable-5-2"

# USD per million tokens (Anthropic price list, read 2026-12-26). Haiku 5.5 has a second,
# dearer rate card for prompts over 100,000 tokens, so chunks are sized to stay far below it.
PRICES = {
    HAIKU: {"in": 0.10, "out": 0.50, "cache_read": 0.1, "long_over": 100_000, "long_in": 0.50, "long_out": 2.50},
    SONNET: {"in": 2.00, "out": 10.00, "cache_read": 0.05},
    OPUS: {"in": 4.00, "out": 20.00, "cache_read": 0.05},
    FABLE: {"in": 8.00, "out": 40.00, "cache_read": 0.025},
}
CACHE_WRITE = 1.25                  # 5-minute cache write, as a multiple of the input price

ROUTES = {
    "cascade": {"extract": HAIKU, "synth": OPUS, "escalate": OPUS},
    "haiku_only": {"extract": HAIKU, "synth": HAIKU, "escalate": HAIKU},
    "whole": {"whole": OPUS},
    "whole_sonnet": {"whole": SONNET},
    "whole_haiku": {"whole": HAIKU},       # one prompt over 100,000 tokens: Haiku's dearer rate card applies
    # Under test. reads: reader passes; tries: first answers compared in code; hard: questions
    # marked hard in the template always go to the "escalate" model; raw_chars: the raw text the
    # stronger model may be sent for one document, which is what bounds its cost.
    "double_read": {"extract": HAIKU, "synth": HAIKU, "escalate": HAIKU, "reads": 2},
    "doubt": {"extract": HAIKU, "synth": HAIKU, "escalate": SONNET, "tries": 3, "raw_chars": 60_000},
    "doubt_hard": {"extract": HAIKU, "synth": HAIKU, "escalate": SONNET, "tries": 3, "hard": True, "raw_chars": 60_000},
    "combined": {"extract": HAIKU, "synth": HAIKU, "escalate": SONNET, "tries": 3, "hard": True, "reads": 2,
                 "raw_chars": 60_000},
    # send: which doubts go to the stronger model (hard, checks, disagree, gaps, terms). Left out, all do.
    # Run 4 raised a doubt on 52 of 60 answers, so these two cut the stronger model back or out.
    "best_of_three": {"extract": HAIKU, "synth": HAIKU, "tries": 3, "reads": 2, "send": ()},
    "checks_only": {"extract": HAIKU, "synth": HAIKU, "escalate": SONNET, "tries": 3, "reads": 2, "send": ("checks",),
                    "raw_chars": 60_000},
    # Controls, to tell reading in parts from the ledger's quote check. Neither gets a second look.
    "parts_unchecked": {"extract": HAIKU, "synth": HAIKU, "verify": False, "repair": False},
    "whole_ledger": {"extract": HAIKU, "synth": HAIKU, "split": False, "repair": False},
}
EFFORT = {"extract": "low", "inventory": "low", "extract_whole": "low", "synth": "medium", "escalate": "medium",
          "whole": "medium", "smoke": "low"}
EXPECTED_OUT = {"extract": 3000, "inventory": 8000, "extract_whole": 25000, "synth": 7000, "escalate": 4000,
                "whole": 8000, "smoke": 300}   # tokens, for pre-flight pricing
MAX_TOKENS = 32000                  # includes the model's thinking; room for 20 answers with quotes, twice over
RESEND_ON = ("schema_enforcement_failed", "unreadable answer")   # failures a second try can fix

CHUNK_CHARS = 80_000                # about 24,000 tokens: a quarter of Haiku's 100,000-token price step
OVERLAP_CHARS = 2_000
PREFLIGHT_CHARS_PER_TOKEN = 3.0     # pessimistic on purpose (legal English runs about 3.3 to 4)
BUDGET_MARGIN = 1.15
MIN_QUOTE_CHARS = 20
ESCALATE_CHARS = 100_000            # raw text sent in one repair request, all its questions together
ROUNDING_ROOM = Decimal("0.05")     # a rounded figure may sit at most this far (as a share) from the quoted one
MIN_RECAPTURES = 7                  # fewer facts caught by both reads than this: the missed-fact estimate is not reliable
FALLBACK_BETA = "server-side-fallback-2026-07-01"
FALLBACK_OK = {OPUS, SONNET, FABLE}  # Haiku 5.5 has no server-side fallback


# ----------------------------------------------------------------- text

_DROP_RE = re.compile(r"(?is)<(script|style|head|ix:header)\b.*?</\1>")
_INLINE_RE = re.compile(r"(?i)</?(?:b|i|u|em|strong|font|span|a|sup|sub|small|big|ins|del|s|strike|ix:[a-z]+)\b[^>]*>")
_BREAK_RE = re.compile(r"(?i)<(?:br|hr|/p|/div|/tr|/li|/h[1-6]|/table|/title)\b[^>]*>")
_TAG_RE = re.compile(r"(?s)<[^>]+>")


def html_to_text(raw: bytes) -> str:
    """HTML to plain text, one line per block.

    Inline tags are removed without a space, because EDGAR documents split words
    across them ("A<font>RTICLE</font>"); block ends become line breaks so that
    chunks can be cut between paragraphs.
    """
    try:
        t = raw.decode("utf-8")
    except UnicodeDecodeError:
        t = raw.decode("cp1252", errors="replace")
    t = _DROP_RE.sub(" ", t)
    t = re.sub(r"\s+", " ", t)          # line breaks in HTML source mean nothing
    t = _INLINE_RE.sub("", t)
    t = _BREAK_RE.sub("\n", t)
    t = _TAG_RE.sub(" ", t)
    t = html.unescape(t).replace("\xa0", " ")
    lines = (" ".join(line.split()) for line in t.split("\n"))
    return "\n".join(line for line in lines if line)


_TRANS = {0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0x2010: "-", 0x2011: "-", 0x2013: "-", 0x2014: "-",
          0x00A0: " "}


class NormText:
    """A text and its normalised form (straight quotes, plain hyphens, single spaces,
    lower case), with a map back, so a quote found in the normal form can be
    located in the original."""

    def __init__(self, text: str):
        out, idx, space = [], [], True
        for i, ch in enumerate(text):
            ch = _TRANS.get(ord(ch), ch)
            if ch.isspace():
                if not space:
                    out.append(" ")
                    idx.append(i)
                    space = True
                continue
            low = ch.lower()
            out.append(low if len(low) == 1 else ch)
            idx.append(i)
            space = False
        if out and out[-1] == " ":
            out.pop()
            idx.pop()
        self.text, self.norm, self.idx = text, "".join(out), idx

    def find(self, quote: str) -> tuple[int, int] | None:
        """(start, end) of the quote in the original text, or None."""
        q = norm(quote).strip("\"' ")
        if len(q) < MIN_QUOTE_CHARS:
            return None
        k = self.norm.find(q)
        if k < 0:
            return None
        return self.idx[k], self.idx[k + len(q) - 1] + 1

    def hits(self, term: str, limit: int) -> list[int]:
        """Original offsets of the first `limit` places the term appears."""
        t, out, k = norm(term), [], 0
        while t and len(out) < limit:
            k = self.norm.find(t, k)
            if k < 0:
                break
            out.append(self.idx[k])
            k += len(t)
        return out


def norm(s: str) -> str:
    return NormText(s).norm


@dataclass
class Chunk:
    idx: int
    start: int
    end: int
    text: str


_HEAD_RE = re.compile(r"(?i)^(article|section)\s+[ivxlc\d]")


def chunk_text(text: str, size: int = CHUNK_CHARS, overlap: int = OVERLAP_CHARS, first: int | None = None) -> list[Chunk]:
    """Cut at line ends, preferring the last ARTICLE/Section heading in the final 40% of
    a chunk. Each chunk starts `overlap` characters before the previous one ended.
    `first` gives the first chunk its own size, which shifts every later boundary."""
    chunks, start, n = [], 0, len(text)
    while start < n:
        want = first if first and not chunks else size
        end = min(n, start + want)
        if end < n:
            floor = start + int(want * 0.6)
            cut = -1
            for m in re.finditer(r"\n", text[floor:end]):
                line_start = floor + m.end()
                if _HEAD_RE.match(text[line_start:line_start + 20]):
                    cut = line_start
            if cut < 0:
                nl = text.rfind("\n", floor, end)
                cut = nl + 1 if nl > 0 else end
            end = cut
        chunks.append(Chunk(len(chunks), start, end, text[start:end]))
        if end >= n:
            break
        start = max(end - overlap, start + 1)
        nl = text.find("\n", start, end)          # begin the overlap on a line start when there is one
        if nl > 0:
            start = nl + 1
    return chunks


# ----------------------------------------------------------------- number check

_NUM_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*(million|billion|thousand|mm|bn|bps|basis points)?", re.I)
_MULT = {"thousand": 10 ** 3, "million": 10 ** 6, "mm": 10 ** 6, "billion": 10 ** 9, "bn": 10 ** 9}
_UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9}
_WORDS = {**_UNITS, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
          "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
          "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100}
_TENS_RE = re.compile(r"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[- ](one|two|three|four|five|six|seven|eight|nine)\b")
_WORD_RE = re.compile(r"\b(" + "|".join(_WORDS) + r")\b")
_REF = r"[\dIVXLC]+(?:\.\d+)*(?:\([a-z0-9]+\))*"
_REF_MORE = r"(?:\s*(?:,|,?\s*and|,?\s*or)\s+\d+\.\d{2}(?:\([a-z0-9]+\))*(?![\d.,]*\d|\s*(?:%|:|to\s+1|x\b|per\s*cent)))*"
# "Section 2.13 or 8.03", "Sections 7.02, 2.16(c)", "Schedule 6.23" and a bare "2.01(a)": citations, not figures.
_SECTION_RE = re.compile(r"(?i)\b(?:sections?|articles?|clauses?|schedules?|exhibits?|annex(?:es)?|§+)\s*" + _REF + _REF_MORE + r"|(?<![\w.$])\d+\.\d{2}(?:\([a-z0-9]+\))+")


def _canon(v: Decimal) -> str:
    return format(v.normalize(), "f")


_APPROX_RE = re.compile(r"(?i)(?:approximately|approx\.?|about|around|roughly|nearly|circa|~)\s*[$€£]?\s*$")


@dataclass(frozen=True)
class Num:
    """One number as written. `alts` are the canonical strings that count as this number
    ("250 bps" is 250 and 2.5). `step` is set when the figure was written rounded
    ("$1.2 billion", "about 4.5x"): the size of one unit in its last written place."""
    value: Decimal
    alts: tuple[str, ...]
    step: Decimal | None = None


def _nums(text: str) -> list[tuple[Num, re.Match]]:
    out = []
    for m in _NUM_RE.finditer(text):
        try:
            v = Decimal(m.group(1).replace(",", "") + (m.group(2) or ""))
        except InvalidOperation:
            continue
        unit = (m.group(3) or "").lower()
        places = len(m.group(2)) - 1 if m.group(2) else 0
        step = None
        if unit in _MULT:
            v *= _MULT[unit]
            step = Decimal(_MULT[unit]).scaleb(-places)
        elif _APPROX_RE.search(text[max(0, m.start() - 20):m.start()]):
            digits = m.group(1).replace(",", "")
            step = Decimal(1).scaleb(-places) if places else Decimal(10) ** (len(digits) - len(digits.rstrip("0")))
        alts = (_canon(v), _canon(v / 100)) if unit in ("bps", "basis points") else (_canon(v),)
        out.append((Num(v, alts, step), m))
    return out


def numbers(text: str, words: bool = False) -> set[str]:
    """The numbers written in a text, as canonical strings: "$350 million" and
    "$350,000,000" both give 350000000; "2.50%" gives 2.5; "250 bps" gives 250 and 2.5.
    With words=True, spelled-out numbers up to ninety-nine and "hundred" count too."""
    out = {alt for n, _ in _nums(text) for alt in n.alts}
    if words:
        low = text.lower()
        for m in _TENS_RE.finditer(low):
            out.add(str(_WORDS[m.group(1)] + _UNITS[m.group(2)]))
        for m in _WORD_RE.finditer(low):
            out.add(str(_WORDS[m.group(1)]))
    return out


def rounds_to(exact: Decimal, n: Num) -> bool:
    """`exact` is what the rounded figure `n` stands for: it rounds to n at n's written
    precision, and sits within ROUNDING_ROOM of it. "$1.2 billion" stands for
    $1,235,000,000; "$1 billion" does not stand for $1,400,000,000."""
    if n.step is None:
        return False
    gap = abs(exact - n.value)
    return gap * 2 <= n.step and gap <= ROUNDING_ROOM * abs(n.value)


def number_check(answer: str, figures: list[str], quotes: list[str]) -> tuple[list[str], list[str]]:
    """(numbers the answer relies on that none of its quotes contains, rounded figures let through).

    Everything in `figures` is checked. In the answer's prose, section references and
    bare whole numbers up to ten (list counts, "two facilities") are let through.
    A figure in basis points matches the same rate written as a percentage. A figure
    written rounded matches a quoted number that rounds to it.
    """
    have = numbers(" ".join(quotes), words=True)
    exact = [Decimal(h) for h in have]
    need = [n for n, _ in _nums(" ; ".join(figures))]
    prose = _SECTION_RE.sub(" ", answer)
    for n, m in _nums(prose):
        if not m.group(2) and not m.group(3) and "," not in m.group(1) and int(m.group(1)) <= 10 \
                and not prose[m.end():m.end() + 2].lstrip().startswith("%"):
            continue
        need.append(n)
    missing, rounded = set(), set()
    for n in need:
        if any(alt in have for alt in n.alts):
            continue
        near = [h for h in exact if rounds_to(h, n)]
        if near:
            rounded.add(f"{_canon(n.value)} stands for {_canon(min(near, key=lambda h: abs(h - n.value)))}")
        else:
            missing.add(n.alts[0])
    return sorted(missing, key=lambda x: (len(x), x)), sorted(rounded)


def missing_numbers(answer: str, figures: list[str], quotes: list[str]) -> list[str]:
    """Numbers the answer relies on that none of its quotes contains (see number_check)."""
    return number_check(answer, figures, quotes)[0]


# ----------------------------------------------------------------- money

class Governor:
    """Prices every request before it is sent and after it returns, against one cap."""

    def __init__(self, cap_usd: float, margin: float = BUDGET_MARGIN):
        self.cap, self.margin = cap_usd, margin
        self.spent, self.reserved = 0.0, 0.0
        self.lock = threading.Lock()
        self.lines: dict[tuple[str, str], dict] = {}
        self.shed: list[str] = []

    def _line(self, stage: str, model: str) -> dict:
        return self.lines.setdefault((stage, model), {"requests": 0, "cached": 0, "shed": 0, "in": 0, "out": 0,
                                                      "cache_read": 0, "cache_write": 0, "usd": 0.0})

    @staticmethod
    def price(model: str, i: int, o: int, cr: int = 0, cw: int = 0) -> float:
        p = PRICES[model]
        p_in, p_out = p["in"], p["out"]
        if i + cr + cw > p.get("long_over", float("inf")):
            p_in, p_out = p["long_in"], p["long_out"]
        return (i * p_in + o * p_out + cr * p_in * p["cache_read"] + cw * p_in * CACHE_WRITE) / 1e6

    def estimate(self, stage: str, model: str, prompt_chars: int) -> float:
        tokens = int(prompt_chars / PREFLIGHT_CHARS_PER_TOKEN)
        return self.price(model, tokens, EXPECTED_OUT.get(stage, 4000)) * self.margin

    def admit(self, stage: str, model: str, key: str, est: float) -> bool:
        with self.lock:
            if self.spent + self.reserved + est > self.cap:
                self._line(stage, model)["shed"] += 1
                self.shed.append(f"{stage} {key}: needs about ${est:.3f}, ${self.cap - self.spent - self.reserved:.3f} left")
                return False
            self.reserved += est
            return True

    def settle(self, stage: str, model: str, est: float, usage: dict | None) -> float:
        """Release the reservation and book what the request really cost."""
        cost = 0.0
        with self.lock:
            self.reserved = max(0.0, self.reserved - est)
            if usage:
                cost = self.price(model, usage["in"], usage["out"], usage["cache_read"], usage["cache_write"])
                line = self._line(stage, model)
                line["requests"] += 1
                for k in ("in", "out", "cache_read", "cache_write"):
                    line[k] += usage[k]
                line["usd"] += cost
                self.spent += cost
        return cost

    def cached(self, stage: str, model: str) -> None:
        with self.lock:
            self._line(stage, model)["cached"] += 1

    def report(self) -> dict:
        with self.lock:
            return {"cap_usd": self.cap, "spent_usd": round(self.spent, 4),
                    "lines": [{"stage": s, "model": m, **{k: (round(v, 4) if k == "usd" else v) for k, v in line.items()}}
                              for (s, m), line in sorted(self.lines.items())],
                    "shed": list(self.shed)}


# ----------------------------------------------------------------- model calls

@dataclass
class Call:
    key: str
    stage: str
    model: str
    system: str
    user: str
    schema: dict
    max_tokens: int = MAX_TOKENS

    @property
    def effort(self) -> str:
        return EFFORT[self.stage]

    def digest(self) -> str:
        body = json.dumps([self.model, self.effort, self.system, self.user, self.schema], sort_keys=True)
        return hashlib.sha256(body.encode()).hexdigest()


@dataclass
class Reply:
    data: dict | None
    problem: str = ""
    usd: float = 0.0
    served_by: str = ""
    cached: bool = False
    worth: float = 0.0          # what the request cost when it was paid for: equal to usd, except for a reply from the cache


NO_USAGE = {"in": 0, "out": 0, "cache_read": 0, "cache_write": 0}


class Backend:
    """Cache, budget and one retry around `_send`, which subclasses provide."""

    def __init__(self, governor: Governor, cache_dir: Path | None = None, workers: int = 4):
        self.gov, self.cache_dir, self.workers = governor, cache_dir, workers
        self.notes: list[str] = []
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    def _send(self, call: Call) -> tuple[dict | None, str, dict, str]:
        """(answer or None, problem, usage, model that served it)"""
        raise NotImplementedError

    def run(self, calls: list[Call]) -> dict[str, Reply]:
        out: dict[str, Reply] = {}
        lock = threading.Lock()

        def one(call: Call) -> None:
            reply = self._one(call)
            with lock:
                out[call.key] = reply

        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            list(pool.map(one, calls))
        return out

    def _one(self, call: Call) -> Reply:
        path = self.cache_dir / f"{call.digest()}.json" if self.cache_dir else None
        if path and path.exists():
            self.gov.cached(call.stage, call.model)
            saved = json.loads(path.read_text())
            if set(saved) == {"reply", "usd"}:
                return Reply(saved["reply"], cached=True, worth=saved["usd"])
            return Reply(saved, cached=True)    # a cache file written before the cost was kept with the reply
        problem, usd = "", 0.0
        for _ in range(2):                      # one re-send, and only for failures a second try can fix
            est = self.gov.estimate(call.stage, call.model, len(call.system) + len(call.user))
            if not self.gov.admit(call.stage, call.model, call.key, est):
                return Reply(None, problem or "shed: budget cap reached", usd, worth=usd)
            try:
                data, problem, usage, served = self._send(call)
            except Exception as e:              # network, API and SDK errors: recorded, never fatal to the run
                self.gov.settle(call.stage, call.model, est, None)
                return Reply(None, f"{type(e).__name__}: {str(e)[:300]}", usd, worth=usd)
            priced_as = served if served in PRICES else call.model
            usd += self.gov.settle(call.stage, priced_as, est, usage)
            if data is not None:
                if path:
                    path.write_text(json.dumps({"reply": data, "usd": usd}))
                return Reply(data, "", usd, served, worth=usd)
            if not problem.startswith(RESEND_ON):
                break
        return Reply(None, problem, usd, worth=usd)


class AnthropicBackend(Backend):
    """The Claude API through the official SDK. Reads ANTHROPIC_API_KEY from the environment."""

    def __init__(self, governor: Governor, cache_dir: Path | None = None, workers: int = 4, fallbacks: bool = True,
                 client=None):
        super().__init__(governor, cache_dir, workers)
        import anthropic
        self.anthropic = anthropic
        self.client = client or anthropic.Anthropic(max_retries=4, timeout=1200.0)
        self.fallbacks = fallbacks

    def _send(self, call: Call):
        kwargs = dict(
            model=call.model, max_tokens=call.max_tokens, system=call.system,
            messages=[{"role": "user", "content": call.user}],
            output_config={"effort": call.effort, "format": {"type": "json_schema", "schema": call.schema}},
        )
        msg = self._message(call.model, kwargs)
        u = msg.usage
        usage = {"in": u.input_tokens or 0, "out": u.output_tokens or 0,
                 "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
                 "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0}
        served = getattr(msg, "model", "") or call.model
        if msg.stop_reason != "end_turn":       # refusal, max_tokens, schema_enforcement_failed: nothing to parse
            return None, str(msg.stop_reason), usage, served
        try:
            return json.loads(next(b.text for b in reversed(msg.content) if b.type == "text")), "", usage, served
        except (StopIteration, ValueError) as e:
            return None, f"unreadable answer: {e}", usage, served

    def _message(self, model: str, kwargs: dict):
        """Streamed, so a long document cannot hit an idle timeout. Opus-class requests ask
        the API to re-run a safety decline on its recommended fallback model."""
        if self.fallbacks and model in FALLBACK_OK:
            try:
                with self.client.beta.messages.stream(betas=[FALLBACK_BETA], fallbacks="default", **kwargs) as stream:
                    return stream.get_final_message()
            except self.anthropic.BadRequestError as e:
                self.fallbacks = False
                self.notes.append(f"fallbacks switched off after a 400: {str(e)[:200]}")
        with self.client.messages.stream(**kwargs) as stream:
            return stream.get_final_message()


class MockBackend(Backend):
    """Offline stand-in for tests: `responder(call)` returns the answer dict, or a
    string to simulate a stop reason. Tokens are counted from characters."""

    def __init__(self, governor: Governor, responder, cache_dir: Path | None = None):
        super().__init__(governor, cache_dir, workers=1)
        self.responder = responder
        self.calls: list[Call] = []

    def _send(self, call: Call):
        self.calls.append(call)
        res = self.responder(call)
        usage = {**NO_USAGE, "in": int((len(call.system) + len(call.user)) / 3.3)}
        if isinstance(res, str):
            return None, res, usage, call.model
        usage["out"] = int(len(json.dumps(res)) / 3.3)
        return res, "", usage, call.model


# ----------------------------------------------------------------- prompts

def _questions_block(questions: list[dict]) -> str:
    return "\n".join(f"{q['id']}: {q['question']}" for q in questions)


EXTRACT_SYSTEM = """You are reading one excerpt of a longer legal or financial document for a restructuring analyst. Pull out every statement in this excerpt that bears on the questions below.

Other readers cover the rest of the document, and the analyst will answer the questions only from what the readers pull out. Anything you leave out is lost to the analyst, and anything you add that the excerpt does not say becomes an error in the analyst's work.

Rules
- Report only what this excerpt states. Never answer from how such documents usually work.
- One entry per fact: the id of the question it bears on, the fact in one plain sentence with its numbers, dates and names exactly as written, a quote, and where it sits (section number or defined term).
- The quote is copied word for word from the excerpt: one continuous passage, as long as it needs to be to hold the numbers, dates or names in your fact, up to about 120 words. No ellipses, no stitching passages together, no corrections of typos.
- Definitions count as much as operative clauses. When the answer to a question turns on a defined term (for example "Applicable Margin", "Maturity Date", "Required Lenders"), pull out the definition.
- When a table, grid or schedule carries the answer (pricing levels, covenant step-downs, an amortization schedule, a list of triggers), give one entry for each row, step or limb, so that every level and every date sits inside some quote. Do not stop at the first row.
- A statement that something is not required or does not exist (for example "no mandatory repayments") is a fact worth an entry.
- Several entries for one question are expected. If the excerpt has nothing on a question, give no entry for it; an empty list is a valid answer.
- A table-of-contents line, a bare cross-reference or a heading with no content is not a fact.
- The document label in the request is the analyst's own description, not text from the document. Never quote it.

Questions
{questions}"""

EXTRACT_USER = """Document label (the analyst's description, not part of the text): {title}

<excerpt part="{part} of {parts}">
{text}
</excerpt>

Pull out the facts in this excerpt that bear on the questions."""

INVENTORY_SYSTEM = """You are making an inventory of one excerpt of a longer legal or financial document for a restructuring analyst. Go through the excerpt section by section, in the order it is written, and record every term it sets: each amount, rate, ratio, percentage, date, deadline, threshold, party, condition and trigger, and each definition that sets one.

Another reader has already gone through this text looking for answers to a list of questions. Your inventory is the cross-check on that reader, so work from the text and not from the questions: record what a section sets whether or not it looks important. Anything you leave out cannot be cross-checked, and anything you add that the excerpt does not say becomes an error in the analyst's work.

Rules
- Report only what this excerpt states. Never fill in from how such documents usually work.
- One entry per term: the fact in one plain sentence with its numbers, dates and names exactly as written, a quote, and where it sits (section number or defined term).
- The quote is copied word for word from the excerpt: one continuous passage, as long as it needs to be to hold the numbers, dates or names in your fact, up to about 120 words. No ellipses, no stitching passages together, no corrections of typos.
- When a table, grid or schedule sets terms (pricing levels, covenant step-downs, an amortization schedule, a list of triggers), give one entry for each row, step or limb. Do not stop at the first row.
- A statement that something is not required or does not exist (for example "no mandatory repayments") is a term worth an entry.
- Skip what sets nothing: notice mechanics, a table-of-contents line, a bare cross-reference, a heading with no content.
- Tag each entry last, after you have written it: the id of the topic below that it bears on most closely, or "other" when it bears on none. The tag must never decide whether an entry is recorded.
- The document label in the request is the analyst's own description, not text from the document. Never quote it.

Topics
{questions}"""

INVENTORY_USER = """Document label (the analyst's description, not part of the text): {title}

<excerpt part="{part} of {parts}">
{text}
</excerpt>

Make the inventory of this excerpt, section by section."""

ANSWER_RULES = """- answer: at most 60 words, plain English, with numbers and dates exactly as written in your quotes.
- figures: every number, date and percentage your answer relies on, copied as written.
- where: the section numbers or defined terms the answer comes from.
- confidence: high when the quotes state the answer directly, medium when you had to combine passages, low when the text is thin or ambiguous.
- gaps: what a complete answer still needs that your source does not contain, in a few words (for example "the later step-down levels" or "the definition of Prepayment Event"). Leave it empty when the answer is complete.
- When the text shows that a feature is absent (for example a clause saying no mandatory repayments are required), set found to true and quote it. When there is simply nothing on the point, set found to false.
- Give exactly one answer for each question id asked."""

VERDICT_RULE = """
- verdict: for a question that asks whether something exists or applies ("Is there ...", "Can the borrower ...", "Does the agreement ..."), yes or no as the text settles it. n/a for every other question, and whenever found is false."""

# The control route that skips the ledger's quote check must not tell the analyst the quotes were checked.
UNCHECKED = ("Every quote in the ledger was checked by code and appears word for word in the document.",
             "The quotes in the ledger have not been checked against the document.")

SYNTH_SYSTEM = """You are a restructuring analyst answering a fixed set of questions about one document.

You have not read the document. You have a ledger of facts that readers pulled from it. Every quote in the ledger was checked by code and appears word for word in the document. The ledger is all you may rely on.

Rules
- Answer each question from ledger entries only. If the ledger does not settle a question, set found to false and say in `answer` what is missing. Never fill a gap from how such agreements usually work.
- Each entry is tagged with the question a reader thought it bears on. Use any entry for any question.
- Entries can overlap or conflict, because each reader saw only part of the document and a term can be defined in one place and qualified in another. Prefer the operative definition or clause, and say so when two entries disagree.
- The readers covered every part of the document. When no entry touches a topic, say that no reader found it: that is evidence the document has nothing on it, though not proof.
- quotes: one to four ledger quotes, each copied exactly (the whole quote or one continuous part of it), which together contain every figure in your answer. Empty when found is false.
""" + ANSWER_RULES

SYNTH_USER = """Document: {title}

<ledger>
{ledger}
</ledger>

<questions>
{questions}
</questions>

Answer every question from the ledger."""

READ_SYSTEM = """You are a restructuring analyst answering a fixed set of questions about one document.

Rules
- Answer only from the text you are given. If it does not settle a question, set found to false and say in `answer` what is missing. Never fill a gap from how such agreements usually work.
- quotes: one to four passages copied word for word from the text, each one continuous passage of up to about 120 words, which together contain every figure in your answer. No ellipses, no stitching passages together, no corrections of typos. Empty when found is false.
""" + ANSWER_RULES

WHOLE_USER = """<document title="{title}">
{text}
</document>

<questions>
{questions}
</questions>

Answer every question from the document."""

ESCALATE_USER = """These are passages from "{title}", cut from the places most likely to hold the answers, and the ledger entries that readers already pulled out for these questions. The passages are not the whole document. Every ledger quote was checked by code and appears word for word in the document, so you may quote from the ledger as well as from the passages.

<ledger>
{ledger}
</ledger>

<passages>
{passages}
</passages>

<questions>
{questions}
</questions>

Answer every question from the passages and the ledger. {ask}"""

ESCALATE_ASK = "Where a question says what a first answer lacked, look for exactly that."
DOUBT_ASK = ("Each question went to a first reader several times. Where a question says how those first answers "
             "differed or what they lacked, settle exactly that from the text.")


def extract_schema(qids: list[str]) -> dict:
    fact = {"type": "object", "additionalProperties": False, "required": ["qid", "fact", "quote", "where"],
            "properties": {"qid": {"type": "string", "enum": qids}, "fact": {"type": "string"},
                           "quote": {"type": "string"}, "where": {"type": "string"}}}
    return {"type": "object", "additionalProperties": False, "required": ["facts"],
            "properties": {"facts": {"type": "array", "items": fact}}}


def answer_schema(qids: list[str], verdict: bool = False) -> dict:
    """The answer format. With verdict=True each answer also carries a yes / no / n/a field,
    so that several answers to a yes-or-no question can be compared in code."""
    ans = {"type": "object", "additionalProperties": False,
           "required": ["qid", "found", "answer", "figures", "quotes", "where", "confidence", "gaps"],
           "properties": {"qid": {"type": "string", "enum": qids}, "found": {"type": "boolean"},
                          "answer": {"type": "string"}, "figures": {"type": "array", "items": {"type": "string"}},
                          "quotes": {"type": "array", "items": {"type": "string"}}, "where": {"type": "string"},
                          "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                          "gaps": {"type": "string"}}}
    if verdict:
        ans["required"] = ans["required"] + ["verdict"]
        ans["properties"]["verdict"] = {"type": "string", "enum": ["yes", "no", "n/a"]}
    return {"type": "object", "additionalProperties": False, "required": ["answers"],
            "properties": {"answers": {"type": "array", "items": ans}}}


# ----------------------------------------------------------------- reading

@dataclass
class Doc:
    id: str
    title: str
    text: str
    ntext: NormText = field(init=False, repr=False)

    def __post_init__(self):
        self.ntext = NormText(self.text)

    @cached_property
    def numset(self) -> set[str]:
        """Every number written anywhere in the document."""
        return numbers(self.text)


_ELLIPSIS_RE = re.compile(r"\s*(?:\.{3,}|…|\[\s*(?:\.{3}|…)\s*\])\s*")


def quote_kind(ntext: NormText, quote: str) -> str:
    """Why a quote is not in the document, as far as code can tell: too_short; stitched
    (real passages joined or trimmed with an ellipsis); reworded (most of its wording is
    in the document); invented (most of it is not)."""
    q = norm(quote).strip("\"' ")
    if len(q) < MIN_QUOTE_CHARS:
        return "too_short"
    pieces = [x for x in (piece.strip("\"' ") for piece in _ELLIPSIS_RE.split(q)) if x]
    if pieces and pieces != [q] and all(len(x) >= 8 and x in ntext.norm for x in pieces):
        return "stitched"
    words = q.split()
    runs = [" ".join(words[i:i + 6]) for i in range(max(1, len(words) - 5))]
    return "reworded" if 2 * sum(r in ntext.norm for r in runs) >= len(runs) else "invented"


def check_answer(raw: dict, doc: Doc, path: str) -> dict:
    """One model answer, with the verdict of the code checks.

    status: verified   found, every quote is in the document, every number is in a quote
            unverified found, but a check failed (the answer is kept, with the reasons)
            not_found  the model says the text does not settle it

    Two fields count what was made up, apart from what was merely left out:
    bad_quotes  why each quote that is not in the document failed (see quote_kind)
    unsupported the numbers in no quote, split into those the document has somewhere
                else (a citation failure) and those it has nowhere (invented or computed)
    """
    quotes = [q for q in raw.get("quotes", []) if q.strip()]
    spans = [doc.ntext.find(q) for q in quotes]
    ans = {"qid": raw["qid"], "found": bool(raw.get("found")), "answer": raw.get("answer", ""),
           "figures": raw.get("figures", []), "quotes": quotes, "where": raw.get("where", ""),
           "confidence": raw.get("confidence", "low"), "gaps": (raw.get("gaps") or "").strip(), "path": path,
           "problems": [], "notes": [], "quote_spans": [list(s) if s else None for s in spans],
           "bad_quotes": [], "unsupported": {"elsewhere": [], "nowhere": []}}
    if "verdict" in raw:
        ans["verdict"] = raw["verdict"]
    if not ans["found"]:
        ans["status"] = "not_found"
        return ans
    if not quotes:
        ans["problems"].append("no quote given")
    for q, s in zip(quotes, spans):
        if s is None:
            ans["bad_quotes"].append(quote_kind(doc.ntext, q))
            ans["problems"].append(f"quote not in document: \"{q[:120]}\"")
    good = [q for q, s in zip(quotes, spans) if s]
    miss, rounded = number_check(ans["answer"], ans["figures"], good)
    if rounded:
        ans["notes"].append("rounded figures let through: " + "; ".join(rounded))
    if miss:
        ans["problems"].append("numbers not in the quotes: " + ", ".join(miss))
        ans["unsupported"] = {"elsewhere": [n for n in miss if n in doc.numset],
                              "nowhere": [n for n in miss if n not in doc.numset]}
    ans["status"] = "unverified" if ans["problems"] else "verified"
    return ans


def _unanswered(qid: str, why: str, path: str) -> dict:
    return {"qid": qid, "found": False, "answer": "", "figures": [], "quotes": [], "where": "", "confidence": "low",
            "gaps": "", "path": path, "problems": [why], "notes": [], "quote_spans": [], "status": "unverified",
            "bad_quotes": [], "unsupported": {"elsewhere": [], "nowhere": []}}


def _collect(reply: Reply, questions: list[dict], doc: Doc, path: str) -> dict[str, dict]:
    """Checked answers by question id. A question the model skipped, or a failed request,
    becomes an unverified placeholder that says why."""
    out: dict[str, dict] = {}
    if reply.data is not None:
        for raw in reply.data.get("answers", []):
            if raw.get("qid") not in out:
                out[raw["qid"]] = check_answer(raw, doc, path)
    why = f"request failed: {reply.problem}" if reply.data is None else "the model gave no answer for this question"
    return {q["id"]: out.get(q["id"]) or _unanswered(q["id"], why, path) for q in questions}


# ----------------------------------------------------------------- comparing answers in code

def _fig_nums(a: dict) -> list[Num]:
    return [n for n, _ in _nums(" ; ".join(a.get("figures", [])))]


def _covered(xs: list[Num], ys: list[Num]) -> bool:
    """Every number in xs has a counterpart in ys: the same value, or one that is the other rounded."""
    have = {alt for y in ys for alt in y.alts}
    return all(any(alt in have for alt in x.alts) or any(rounds_to(y.value, x) or rounds_to(x.value, y) for y in ys)
               for x in xs)


def same_figures(a: dict, b: dict) -> bool:
    """The two answers list the same figures: "$1.2 billion" equals "1,200 million", with room for rounding."""
    xs, ys = _fig_nums(a), _fig_nums(b)
    return _covered(xs, ys) and _covered(ys, xs)


def same_place(a: dict, b: dict) -> bool:
    """Some quote of one answer overlaps some quote of the other in the document."""
    return any(x[0] < y[1] and y[0] < x[1] for x in a["quote_spans"] if x for y in b["quote_spans"] if y)


def same_answer(a: dict, b: dict) -> bool:
    """Two checked answers say the same thing, as far as code can tell: the same verdict from
    the checks, the same yes or no, the same figures; answers without figures must quote the
    same place. Wording is never compared."""
    if (a["status"], a["found"], a.get("verdict", "n/a")) != (b["status"], b["found"], b.get("verdict", "n/a")):
        return False
    if not same_figures(a, b):
        return False
    return bool(a.get("figures") or b.get("figures")) or not a["found"] or same_place(a, b)


def doubts(tries: list[dict]) -> list[str]:
    """Why several first answers to one question do not agree. Compared in code, never by a
    model: found or not, yes or no, the figures after normalising, where the quotes sit.
    An empty list means they agree."""
    if len({t["found"] for t in tries}) > 1:
        return ["the first answers disagree on whether the text settles it"]
    if not tries[0]["found"]:
        return []
    pairs = [(a, b) for i, a in enumerate(tries) for b in tries[i + 1:]]
    out = []
    if len({t.get("verdict", "n/a") for t in tries}) > 1:
        out.append("the first answers disagree on yes or no")
    if not all(same_figures(a, b) for a, b in pairs):
        out.append("the first answers disagree on the figures")
    if not all(same_place(a, b) for a, b in pairs):
        out.append("the first answers quote different places")
    return out


def _event(doc: Doc, qid: str, step: str, why: str, changed: bool, usd: float) -> dict:
    """One check beyond the first answer, and whether it changed anything. Unchanged ones are
    money spent for nothing, which is what the report adds up."""
    return {"doc": doc.id, "qid": qid, "step": step, "why": why, "changed": bool(changed), "usd": round(usd, 5)}


# ----------------------------------------------------------------- the ledger

def extract(backend: Backend, doc: Doc, questions: list[dict], model: str, mode: str = "questions",
            verify: bool = True, split: bool = True) -> dict:
    """Reader pass over the whole document. Returns the ledger and what was rejected.

    mode "questions"  pulls out the facts that bear on the questions (the normal read)
    mode "sections"   the second, independent read: an inventory of what each section sets,
                      on chunk boundaries shifted by half a chunk
    verify=False      keeps facts whose quote is not in the document (a control)
    split=False       sends the whole document in one request (a control)
    """
    inventory = mode == "sections"
    if split:
        chunks = chunk_text(doc.text, CHUNK_CHARS, OVERLAP_CHARS, first=CHUNK_CHARS // 2 if inventory else None)
    else:
        chunks = [Chunk(0, 0, len(doc.text), doc.text)]
    stage, tag = ("inventory", "s") if inventory else ("extract", "x") if split else ("extract_whole", "w")
    system = (INVENTORY_SYSTEM if inventory else EXTRACT_SYSTEM).format(questions=_questions_block(questions))
    schema = extract_schema([q["id"] for q in questions] + (["other"] if inventory else []))
    user = INVENTORY_USER if inventory else EXTRACT_USER
    calls = [Call(f"{doc.id}:{tag}{c.idx}", stage, model, system,
                  user.format(title=doc.title, part=c.idx + 1, parts=len(chunks), text=c.text), schema)
             for c in chunks]
    replies = backend.run(calls)
    facts, rejected, unread, seen, usd, worth = [], [], [], set(), 0.0, 0.0
    for c in chunks:
        r = replies[f"{doc.id}:{tag}{c.idx}"]
        usd += r.usd
        worth += r.worth
        if r.data is None:
            unread.append({"part": c.idx + 1, "chars": [c.start, c.end], "problem": r.problem})
            continue
        for f in r.data.get("facts", []):
            quote = f.get("quote", "")
            span = doc.ntext.find(quote)
            if span is None:
                rejected.append({"part": c.idx + 1, "qid": f.get("qid"), "quote": quote[:300],
                                 "kind": quote_kind(doc.ntext, quote)})
                if not verify:
                    facts.append({"qid": f["qid"], "fact": f["fact"], "quote": " ".join(quote.split()), "where": f["where"],
                                  "part": c.idx + 1, "span": None, "at": c.start})
                continue
            if (f["qid"], span) in seen:      # the overlap between chunks yields the same fact twice
                continue
            seen.add((f["qid"], span))
            facts.append({"qid": f["qid"], "fact": f["fact"], "quote": " ".join(doc.text[span[0]:span[1]].split()),
                          "where": f["where"],
                          "part": c.idx + 1, "span": list(span)})
    facts.sort(key=lambda f: f["span"][0] if f["span"] else f["at"])
    for n, f in enumerate(facts, 1):
        f["n"] = n
    return {"facts": facts, "rejected": rejected, "unread": unread, "parts": len(chunks), "usd": usd, "worth": worth}


def chapman(n1: int, n2: int, both: int) -> dict:
    """Capture-recapture: from what two reads each caught and what both caught, how many
    facts there probably are, and so how many both missed (the Chapman estimator, which
    stays defined when the overlap is zero).

    Two reads by the same model tend to miss the same hard clauses, so the estimate is a
    floor, not a count. With fewer than MIN_RECAPTURES facts caught by both it is marked
    unreliable and should not be acted on.
    """
    total = (n1 + 1) * (n2 + 1) / (both + 1) - 1
    seen = n1 + n2 - both
    var = (n1 + 1) * (n2 + 1) * (n1 - both) * (n2 - both) / ((both + 1) ** 2 * (both + 2))
    return {"read_1": n1, "read_2": n2, "both": both, "seen": seen, "estimated_total": round(total, 1),
            "estimated_missed": round(max(0.0, total - seen), 1), "sd": round(sqrt(max(0.0, var)), 1),
            "reliable": both >= MIN_RECAPTURES}


def _shared(a: list[int], b: list[int]) -> int:
    return min(a[1], b[1]) - max(a[0], b[0])


def _same_catch(a: list[int], b: list[int]) -> bool:
    """Two quotes are the same catch when they share at least half of the shorter one."""
    o = _shared(a, b)
    return o >= MIN_QUOTE_CHARS and 2 * o >= min(a[1] - a[0], b[1] - b[0])


def merge_reads(first: list[dict], second: list[dict], qids: list[str]) -> dict:
    """Join two reads of the same document.

    Facts are matched by where their quotes sit in the text, never by wording. Quotes that
    overlap form one catch; a catch belongs to the questions its facts are tagged with, and
    catches tagged only "other" are left out of the counts. Returns the joined ledger (all of
    the first read, and what the second read adds for a question) and the counts.
    """
    first = [f for f in first if f.get("span")]             # a fact that code could not locate cannot be matched
    items = [dict(f, read=1) for f in first] + [dict(f, read=2) for f in second if f.get("span")]
    parent = list(range(len(items)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    order = sorted(range(len(items)), key=lambda i: items[i]["span"][0])
    for x, i in enumerate(order):
        for j in order[x + 1:]:
            if items[j]["span"][0] >= items[i]["span"][1]:
                break
            if _same_catch(items[i]["span"], items[j]["span"]):
                parent[find(i)] = find(j)
    catches: dict[int, dict] = {}
    for i, f in enumerate(items):
        c = catches.setdefault(find(i), {"reads": set(), "tags": set()})
        c["reads"].add(f["read"])
        if f["qid"] in qids:
            c["tags"].add(f["qid"])

    def count(cs: list[dict]) -> dict:
        return chapman(sum(1 in c["reads"] for c in cs), sum(2 in c["reads"] for c in cs),
                       sum(len(c["reads"]) == 2 for c in cs))

    tagged = [c for c in catches.values() if c["tags"]]
    keep, added = [f for f in items if f["read"] == 1], {}
    for f in items:
        if f["read"] == 2 and f["qid"] in qids and not any(
                g["qid"] == f["qid"] and 5 * _shared(f["span"], g["span"]) >= 4 * (f["span"][1] - f["span"][0])
                for g in first):
            keep.append(f)
            added[f["qid"]] = added.get(f["qid"], 0) + 1
    keep.sort(key=lambda f: f["span"][0])
    for n, f in enumerate(keep, 1):
        f["n"] = n
    return {"facts": keep,
            "stats": {"all": count(tagged), "by_question": {q: count([c for c in tagged if q in c["tags"]]) for q in qids},
                      "added_by_second_read": added}}


def build_ledger(backend: Backend, doc: Doc, questions: list[dict], route: dict) -> dict:
    """The fact ledger for one document, the way the route asks for it: one read or two,
    quotes checked or not, in parts or in one request."""
    one = extract(backend, doc, questions, route["extract"], verify=route.get("verify", True),
                  split=route.get("split", True))
    stage = "extract" if route.get("split", True) else "extract_whole"
    out = {"facts": one["facts"], "rejected": one["rejected"], "unread": one["unread"], "parts": one["parts"],
           "cost": Cost({stage: one["usd"]}, {stage: one["worth"]})}
    if route.get("reads", 1) > 1:
        two = extract(backend, doc, questions, route["extract"], mode="sections")
        joined = merge_reads(one["facts"], two["facts"], [q["id"] for q in questions])
        out.update(facts=joined["facts"], double_read=joined["stats"],
                   rejected=one["rejected"] + [dict(r, read=2) for r in two["rejected"]],
                   unread=one["unread"] + [dict(u, read=2) for u in two["unread"]])
        out["cost"].add("inventory", two["usd"], two["worth"])
    return out


class Cost:
    """What one document's read cost, by stage, two ways: `usd` is what this run paid; `alone`
    is what the read costs on its own, counting replies that came from the cache at the price
    paid for them the first time. A test that runs several routes over the same text shares
    requests through the cache, so only `alone` compares routes fairly."""

    def __init__(self, usd: dict[str, float] | None = None, alone: dict[str, float] | None = None):
        self.usd, self.alone = dict(usd or {}), dict(alone or {})

    def add(self, stage: str, usd: float, worth: float) -> None:
        self.usd[stage] = self.usd.get(stage, 0.0) + usd
        self.alone[stage] = self.alone.get(stage, 0.0) + worth

    def reply(self, stage: str, *replies: Reply) -> None:
        self.add(stage, sum(r.usd for r in replies), sum(r.worth for r in replies))

    def fields(self) -> dict:
        return {"usd": {k: round(v, 4) for k, v in self.usd.items()}, "usd_total": round(sum(self.usd.values()), 4),
                "usd_alone": {k: round(v, 4) for k, v in self.alone.items()},
                "usd_alone_total": round(sum(self.alone.values()), 4)}


def render_ledger(facts: list[dict]) -> str:
    return "\n".join(f"[F{f['n']}] (question: {f['qid']}; where: {f['where']}; part {f['part']}) {f['fact']}\n"
                     f"    quote: \"{f['quote']}\"" for f in facts)


def _ledger_summary(led: dict) -> dict:
    kinds: dict[str, int] = {}
    for r in led["rejected"]:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    out = {"facts": len(led["facts"]), "rejected_quotes": len(led["rejected"]), "rejected_kinds": kinds,
           "parts": led["parts"], "unread_parts": led["unread"]}
    if "double_read" in led:
        out["double_read"] = led["double_read"]
    return out


# ----------------------------------------------------------------- the second look

_TERM_RE = re.compile(r"\"([^\"]{3,60})\"|\b([A-Z][A-Za-z]+(?:[ -][A-Z][A-Za-z]+){0,3})\b")
DEFINED_AS = ('"{}" means', '"{}" shall mean', '"{}" has the meaning', '"{}" is defined')


def terms_in(note: str) -> list[str]:
    """Defined-term candidates named in a note: quoted phrases and runs of capitalised words."""
    out: list[str] = []
    for m in _TERM_RE.finditer(norm_quotes(note)):
        term = (m.group(1) or m.group(2)).strip()
        if term and term not in out:
            out.append(term)
    return out[:8]


def norm_quotes(s: str) -> str:
    return s.translate({0x201C: '"', 0x201D: '"'})


def definitions(doc: Doc, terms: list[str], limit: int) -> list[tuple[int, int]]:
    """Windows on the places where the document defines these terms ('"Floor" means ...')."""
    wins: list[tuple[int, int]] = []
    for term in terms:
        hit = next((p for pat in DEFINED_AS for p in doc.ntext.hits(pat.format(term.strip('"')), 1)), None)
        if hit is not None:
            wins.append((hit - 100, hit + 1900))
            if len(wins) >= limit:
                break
    return wins


def passages_for(doc: Doc, question: dict, facts: list[dict], budget: int, terms: list[str] | None = None) -> list[tuple[int, int]]:
    """Raw-text windows for one question, in order of priority: the definitions of terms a
    first answer said it lacked, the text around the question's ledger facts, the definitions
    of the question's own search terms, then keyword hits."""
    hints = question.get("hints", [])
    wins = definitions(doc, terms or [], 2)
    wins += [(f["span"][0] - 3000, f["span"][1] + 3000) for f in facts if f["qid"] == question["id"] and f.get("span")]
    wins += definitions(doc, hints, 3)
    for term in hints:
        wins += [(p - 2000, p + 2000) for p in doc.ntext.hits(term, 6)]
    out, used = [], 0
    for a, b in wins:                           # in priority order; a window that does not fit is skipped
        a, b = max(0, a), min(len(doc.text), b)
        if used + (b - a) > budget and out:
            continue
        out.append((a, b))
        used += b - a
    return out


def _merge(wins: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[list[int]] = []
    for a, b in sorted(wins):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def raw_look(backend: Backend, doc: Doc, key: str, model: str, todo: list[dict], facts: list[dict],
             notes: dict[str, str], system: str = READ_SYSTEM, ask: str = ESCALATE_ASK,
             verdict: bool = False, budget: int | None = None) -> tuple[dict[str, dict], Reply | None, dict[str, str]]:
    """One request on raw passages for the questions in `todo`, taken in that order until the
    text budget is used. `notes` says, per question id, what the first answer lacked.
    Returns the checked answers of the questions that were asked, the reply (None when nothing
    was asked), and the questions left out with the reason."""
    budget = min(budget or ESCALATE_CHARS, ESCALATE_CHARS)
    per_q = max(7_000, min(40_000, budget // max(1, len(todo))))
    kept: list[tuple[int, int]] = []
    asked, left = [], {}
    for q in todo:
        wins = passages_for(doc, q, facts, per_q, terms_in(notes.get(q["id"], "")))
        if not wins:
            left[q["id"]] = "no ledger fact and no keyword hit"
            continue
        merged = _merge(kept + wins)
        if asked and sum(b - a for a, b in merged) > budget:
            left[q["id"]] = "the raw-text budget was used up"
            continue
        kept = merged
        asked.append(q)
    if not asked:
        return {}, None, left
    passages = "\n\n".join(f"[passage {i}, characters {a:,} to {b:,}]\n{doc.text[a:b]}"
                           for i, (a, b) in enumerate(kept, 1))
    asked_ids = {q["id"] for q in asked}
    block = "\n".join(f"{q['id']}: {q['question']}" + (f" [{notes[q['id']]}]" if notes.get(q["id"]) else "")
                      for q in asked)
    user = ESCALATE_USER.format(title=doc.title, passages=passages, questions=block, ask=ask,
                                ledger=render_ledger([f for f in facts if f["qid"] in asked_ids]))
    reply = backend.run([Call(key, "escalate", model, system, user,
                              answer_schema([q["id"] for q in asked], verdict))])[key]
    return _collect(reply, asked, doc, "ledger+raw"), reply, left


def _settle(old: dict, new: dict) -> dict:
    """Which answer stands after a second look. A fuller answer replaces the first one only
    when it passes the checks; a first answer is never thrown away for a worse one."""
    why = "; ".join(new["problems"] or [new["status"]])
    if new["status"] == "verified" or (new["status"] == "not_found" and old["status"] == "not_found"):
        return new
    if old["status"] == "verified":             # the ledger answer stands; the fuller one did not pass the checks
        old["notes"].append("a fuller answer from the raw text did not verify, so the ledger answer is kept: " + why)
    elif new["status"] == "unverified" and old["status"] == "not_found" and new["found"]:
        return new                              # found something on the raw text, but it failed a check: keep it, flagged
    else:
        old["problems"].append("repair did not verify: " + why)
    return old


def read_cascade(backend: Backend, doc: Doc, questions: list[dict], route: dict, arm: str = "cascade") -> dict:
    """Steps 1 to 7 of the module docstring for one document."""
    t0 = time.monotonic()
    qids = [q["id"] for q in questions]
    led = build_ledger(backend, doc, questions, route)
    facts, cost = led["facts"], led["cost"]
    events = _second_read_events(doc, led, qids)

    system = SYNTH_SYSTEM if route.get("verify", True) else SYNTH_SYSTEM.replace(*UNCHECKED)
    user = SYNTH_USER.format(title=doc.title, ledger=render_ledger(facts), questions=_questions_block(questions))
    reply = backend.run([Call(f"{doc.id}:{arm}:synth", "synth", route["synth"], system, user,
                              answer_schema(qids))])[f"{doc.id}:{arm}:synth"]
    cost.reply("synth", reply)
    answers = _collect(reply, questions, doc, "ledger")
    first = {qid: a["status"] for qid, a in answers.items()}

    # Repair: an answer that is not verified, or that the analyst says is incomplete, gets one look at the raw text.
    todo = [q for q in questions if answers[q["id"]]["status"] != "verified" or answers[q["id"]]["gaps"]]
    if todo and route.get("repair", True):
        notes = {q["id"]: "the first answer lacked: " + answers[q["id"]]["gaps"] for q in todo if answers[q["id"]]["gaps"]}
        second, reply, left = raw_look(backend, doc, f"{doc.id}:{arm}:escalate", route["escalate"], todo, facts, notes)
        if reply:
            cost.reply("escalate", reply)
        for qid, why in left.items():
            if answers[qid]["status"] == "not_found":
                answers[qid]["notes"].append(f"{why}: left as not found")
            else:
                answers[qid]["notes"].append(f"no second look: {why}")
        for qid, new in second.items():
            old = answers[qid]
            before = dict(old)
            why = "not verified" if old["status"] == "unverified" else "not found" if old["status"] == "not_found" \
                else "the answer said it was incomplete"
            answers[qid] = _settle(old, new)
            events.append(_event(doc, qid, "second_look", why, not same_answer(before, answers[qid]),
                                 reply.worth / len(second)))
    for qid, a in answers.items():
        a["first_status"] = first[qid]
    return {"doc": doc.id, "arm": arm, "route": route, "answers": [answers[q] for q in qids],
            "ledger": _ledger_summary(led), "facts": facts, "rejected": led["rejected"], "events": events,
            **cost.fields(), "seconds": round(time.monotonic() - t0, 1)}


def _second_read_events(doc: Doc, led: dict, qids: list[str]) -> list[dict]:
    """For a ledger built from two reads: per question, whether the second read added a fact."""
    if "double_read" not in led:
        return []
    added = led["double_read"]["added_by_second_read"]
    share = led["cost"].alone["inventory"] / len(qids)
    return [_event(doc, q, "second_read", "added facts for this question" if added.get(q) else "added nothing",
                   added.get(q, 0) > 0, share) for q in qids]


def _pick(tries: list[dict]) -> dict:
    """The first answer to carry forward: a verified one before a flagged one before "not found",
    then the one with the most figures, then the earliest."""
    return max(tries, key=lambda t: (t["status"] == "verified", t["found"], len(_fig_nums(t))))


def _unshared(tries: list[dict]) -> list[str]:
    """Figures some of the first answers gave and others did not, as written."""
    out: list[str] = []
    for t in tries:
        for fig in t.get("figures", []):
            n = {"figures": [fig]}
            if fig not in out and not all(_covered(_fig_nums(n), _fig_nums(u)) for u in tries):
                out.append(fig)
    return out[:10]


def read_doubt(backend: Backend, doc: Doc, questions: list[dict], route: dict, arm: str = "doubt") -> dict:
    """Escalate on doubt.

    The cheap model answers every question several times from the ledger, each time with
    the ledger in a different order (the models take no sampling settings, so the order is
    what varies). Code compares the answers. A question goes to the
    stronger model, with raw passages, when one of these holds, in this order of priority:

      1. the template marks it hard (routes with "hard")
      2. no first answer passed the checks
      3. the first answers disagree
      4. the answer carried forward says it is incomplete
      5. every first answer says "not found", yet the document uses the question's terms

    The order matters when the raw-text budget runs out: the last ones are left out, and
    the answer says so. A route can name the doubts it sends on with "send" (hard, checks,
    disagree, gaps, terms, in the order above); an answer with only other doubts stays as
    the cheap model gave it, and says so. Every first answer is returned under "tries_all",
    so a different rule for sending can be weighed later without paying for the tries again.
    """
    t0 = time.monotonic()
    qids = [q["id"] for q in questions]
    led = build_ledger(backend, doc, questions, route)
    facts, cost = led["facts"], led["cost"]
    events = _second_read_events(doc, led, qids)

    # Three arrangements of the same ledger: document order, reversed, and the second half first.
    # A different request each time, so the cache cannot hand back the first answer.
    half = len(facts) // 2
    orders = [facts, facts[::-1], facts[half:] + facts[:half]][:route["tries"]]
    schema = answer_schema(qids, verdict=True)
    calls = [Call(f"{doc.id}:{arm}:try{i}", "synth", route["synth"], SYNTH_SYSTEM + VERDICT_RULE,
                  SYNTH_USER.format(title=doc.title, ledger=render_ledger(o), questions=_questions_block(questions)), schema)
             for i, o in enumerate(orders, 1)]
    replies = backend.run(calls)
    tries = [_collect(replies[c.key], questions, doc, "ledger") for c in calls]
    cost.reply("synth", *(replies[c.key] for c in calls))
    extra = sum(replies[c.key].worth for c in calls[1:]) / len(qids)

    answers, plan, notes = {}, [], {}
    send = route.get("send")                    # None: every doubt goes to the stronger model
    tries_all = {q["id"]: [copy.deepcopy(t[q["id"]]) for t in tries] for q in questions}
    for q in questions:
        ts = [t[q["id"]] for t in tries]
        best = _pick(ts)
        split = doubts(ts) if len(ts) > 1 else []
        why: list[tuple[int, str, str]] = []
        if route.get("hard") and q.get("hard"):
            why.append((1, "hard", "the question is marked hard"))
        if best["status"] == "unverified":
            why.append((2, "checks", "no first answer passed the checks"))
        why += [(3, "disagree", s) for s in split]
        if best["gaps"]:
            why.append((4, "gaps", "the answer said it was incomplete"))
        if best["status"] == "not_found" and not split and any(doc.ntext.hits(h, 1) for h in q.get("hints", [])):
            why.append((5, "terms", "every first answer said not found, but the document uses the question's terms"))
        sent = [p for p, kind, _ in why if send is None or kind in send]
        best["first_status"] = best["status"]
        best["tries"] = {"statuses": [t["status"] for t in ts], "agree": not split, "doubts": split,
                         "picked": next(i for i, t in enumerate(ts, 1) if t is best)}
        best["escalated"] = [w for _, _, w in why]
        if why and not sent:
            best["notes"].append("not escalated: this route does not send that kind of doubt to a stronger model")
        answers[q["id"]] = best
        # What the extra tries bought: a doubt that the first try alone did not show.
        alone = ts[0]["status"] != "verified" or bool(ts[0]["gaps"])
        if len(ts) > 1:
            events.append(_event(doc, q["id"], "extra_tries", "; ".join(split) or "the first answers agree",
                                 bool(split) and not alone, extra))
        if sent:
            plan.append((min(sent), q))
            said = []
            if split:
                said.append("the first answers disagreed" + (": some gave " + ", ".join(_unshared(ts)) + " and others did not"
                                                             if _unshared(ts) else ""))
            if best["gaps"]:
                said.append("the first answer lacked: " + best["gaps"])
            if said:
                notes[q["id"]] = "; ".join(said)

    todo = [q for _, q in sorted(plan, key=lambda x: x[0])]
    if todo:
        second, reply, left = raw_look(backend, doc, f"{doc.id}:{arm}:escalate", route["escalate"], todo, facts,
                                       notes, READ_SYSTEM + VERDICT_RULE, DOUBT_ASK, verdict=True,
                                       budget=route.get("raw_chars"))
        if reply:
            cost.reply("escalate", reply)
        for qid, why_not in left.items():
            answers[qid]["notes"].append(f"not escalated: {why_not}")
        for qid, new in second.items():
            old = answers[qid]
            before = dict(old)
            kept = _settle(old, new)
            for k in ("first_status", "tries", "escalated"):
                kept[k] = old[k]
            answers[qid] = kept
            events.append(_event(doc, qid, "escalate", "; ".join(old["escalated"]), not same_answer(before, kept),
                                 reply.worth / len(second)))
    return {"doc": doc.id, "arm": arm, "route": route, "answers": [answers[q] for q in qids],
            "ledger": _ledger_summary(led), "facts": facts, "rejected": led["rejected"], "events": events,
            "tries_all": tries_all, **cost.fields(), "seconds": round(time.monotonic() - t0, 1)}


def read_whole(backend: Backend, doc: Doc, questions: list[dict], model: str = OPUS, arm: str = "whole") -> dict:
    """The simple alternative: one model reads the whole document in one request."""
    t0 = time.monotonic()
    user = WHOLE_USER.format(title=doc.title, text=doc.text, questions=_questions_block(questions))
    key = f"{doc.id}:{arm}"
    reply = backend.run([Call(key, "whole", model, READ_SYSTEM, user, answer_schema([q["id"] for q in questions]))])[key]
    answers = _collect(reply, questions, doc, "whole document")
    for a in answers.values():
        a["first_status"] = a["status"]
    return {"doc": doc.id, "arm": arm, "route": {"whole": model}, "answers": [answers[q["id"]] for q in questions],
            "events": [], **Cost({"whole": reply.usd}, {"whole": reply.worth}).fields(),
            "seconds": round(time.monotonic() - t0, 1)}


def read(backend: Backend, doc: Doc, questions: list[dict], name: str) -> dict:
    """Read one document by a route from ROUTES."""
    route = ROUTES[name]
    if "whole" in route:
        return read_whole(backend, doc, questions, route["whole"], name)
    if route.get("tries"):
        return read_doubt(backend, doc, questions, route, name)
    return read_cascade(backend, doc, questions, route, name)
