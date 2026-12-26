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

Standard library only, except the `anthropic` package inside AnthropicBackend.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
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
}
EFFORT = {"extract": "low", "synth": "medium", "escalate": "medium", "whole": "medium", "smoke": "low"}
EXPECTED_OUT = {"extract": 3000, "synth": 7000, "escalate": 4000, "whole": 8000, "smoke": 300}   # tokens, for pre-flight pricing
MAX_TOKENS = 32000                  # includes the model's thinking; room for 20 answers with quotes, twice over
RESEND_ON = ("schema_enforcement_failed", "unreadable answer")   # failures a second try can fix

CHUNK_CHARS = 80_000                # about 24,000 tokens: a quarter of Haiku's 100,000-token price step
OVERLAP_CHARS = 2_000
PREFLIGHT_CHARS_PER_TOKEN = 3.0     # pessimistic on purpose (legal English runs about 3.3 to 4)
BUDGET_MARGIN = 1.15
MIN_QUOTE_CHARS = 20
ESCALATE_CHARS = 100_000            # raw text sent in one repair request, all its questions together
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


def chunk_text(text: str, size: int = CHUNK_CHARS, overlap: int = OVERLAP_CHARS) -> list[Chunk]:
    """Cut at line ends, preferring the last ARTICLE/Section heading in the final 40% of
    a chunk. Each chunk starts `overlap` characters before the previous one ended."""
    chunks, start, n = [], 0, len(text)
    while start < n:
        end = min(n, start + size)
        if end < n:
            floor = start + int(size * 0.6)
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


def numbers(text: str, words: bool = False) -> set[str]:
    """The numbers written in a text, as canonical strings: "$350 million" and
    "$350,000,000" both give 350000000; "2.50%" gives 2.5; "250 bps" gives 250 and 2.5.
    With words=True, spelled-out numbers up to ninety-nine and "hundred" count too."""
    out = set()
    for m in _NUM_RE.finditer(text):
        try:
            v = Decimal(m.group(1).replace(",", "") + (m.group(2) or ""))
        except InvalidOperation:
            continue
        unit = (m.group(3) or "").lower()
        if unit in _MULT:
            v *= _MULT[unit]
        out.add(_canon(v))
        if unit in ("bps", "basis points"):
            out.add(_canon(v / 100))
    if words:
        low = text.lower()
        for m in _TENS_RE.finditer(low):
            out.add(str(_WORDS[m.group(1)] + _UNITS[m.group(2)]))
        for m in _WORD_RE.finditer(low):
            out.add(str(_WORDS[m.group(1)]))
    return out


def missing_numbers(answer: str, figures: list[str], quotes: list[str]) -> list[str]:
    """Numbers the answer relies on that none of its quotes contains.

    Everything in `figures` is checked. In the answer's prose, section references and
    bare whole numbers up to ten (list counts, "two facilities") are let through.
    """
    have = numbers(" ".join(quotes), words=True)
    need = numbers(" ".join(figures))
    prose = _SECTION_RE.sub(" ", answer)
    for m in _NUM_RE.finditer(prose):
        if not m.group(2) and not m.group(3) and "," not in m.group(1) and int(m.group(1)) <= 10 \
                and not prose[m.end():m.end() + 2].lstrip().startswith("%"):
            continue
        need |= numbers(m.group(0))
    return sorted(need - have, key=lambda s: (len(s), s))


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
            return Reply(json.loads(path.read_text()), cached=True)
        problem, usd = "", 0.0
        for _ in range(2):                      # one re-send, and only for failures a second try can fix
            est = self.gov.estimate(call.stage, call.model, len(call.system) + len(call.user))
            if not self.gov.admit(call.stage, call.model, call.key, est):
                return Reply(None, problem or "shed: budget cap reached", usd)
            try:
                data, problem, usage, served = self._send(call)
            except Exception as e:              # network, API and SDK errors: recorded, never fatal to the run
                self.gov.settle(call.stage, call.model, est, None)
                return Reply(None, f"{type(e).__name__}: {str(e)[:300]}", usd)
            priced_as = served if served in PRICES else call.model
            usd += self.gov.settle(call.stage, priced_as, est, usage)
            if data is not None:
                if path:
                    path.write_text(json.dumps(data))
                return Reply(data, "", usd, served)
            if not problem.startswith(RESEND_ON):
                break
        return Reply(None, problem, usd)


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

ANSWER_RULES = """- answer: at most 60 words, plain English, with numbers and dates exactly as written in your quotes.
- figures: every number, date and percentage your answer relies on, copied as written.
- where: the section numbers or defined terms the answer comes from.
- confidence: high when the quotes state the answer directly, medium when you had to combine passages, low when the text is thin or ambiguous.
- gaps: what a complete answer still needs that your source does not contain, in a few words (for example "the later step-down levels" or "the definition of Prepayment Event"). Leave it empty when the answer is complete.
- When the text shows that a feature is absent (for example a clause saying no mandatory repayments are required), set found to true and quote it. When there is simply nothing on the point, set found to false.
- Give exactly one answer for each question id asked."""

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

Answer every question from the passages and the ledger. Where a question says what a first answer lacked, look for exactly that."""


def extract_schema(qids: list[str]) -> dict:
    fact = {"type": "object", "additionalProperties": False, "required": ["qid", "fact", "quote", "where"],
            "properties": {"qid": {"type": "string", "enum": qids}, "fact": {"type": "string"},
                           "quote": {"type": "string"}, "where": {"type": "string"}}}
    return {"type": "object", "additionalProperties": False, "required": ["facts"],
            "properties": {"facts": {"type": "array", "items": fact}}}


def answer_schema(qids: list[str]) -> dict:
    ans = {"type": "object", "additionalProperties": False,
           "required": ["qid", "found", "answer", "figures", "quotes", "where", "confidence", "gaps"],
           "properties": {"qid": {"type": "string", "enum": qids}, "found": {"type": "boolean"},
                          "answer": {"type": "string"}, "figures": {"type": "array", "items": {"type": "string"}},
                          "quotes": {"type": "array", "items": {"type": "string"}}, "where": {"type": "string"},
                          "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                          "gaps": {"type": "string"}}}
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


def check_answer(raw: dict, doc: Doc, path: str) -> dict:
    """One model answer, with the verdict of the code checks.

    status: verified   found, every quote is in the document, every number is in a quote
            unverified found, but a check failed (the answer is kept, with the reasons)
            not_found  the model says the text does not settle it
    """
    quotes = [q for q in raw.get("quotes", []) if q.strip()]
    spans = [doc.ntext.find(q) for q in quotes]
    ans = {"qid": raw["qid"], "found": bool(raw.get("found")), "answer": raw.get("answer", ""),
           "figures": raw.get("figures", []), "quotes": quotes, "where": raw.get("where", ""),
           "confidence": raw.get("confidence", "low"), "gaps": (raw.get("gaps") or "").strip(), "path": path,
           "problems": [], "notes": [], "quote_spans": [list(s) if s else None for s in spans]}
    if not ans["found"]:
        ans["status"] = "not_found"
        return ans
    if not quotes:
        ans["problems"].append("no quote given")
    for q, s in zip(quotes, spans):
        if s is None:
            ans["problems"].append(f"quote not in document: \"{q[:120]}\"")
    good = [q for q, s in zip(quotes, spans) if s]
    miss = missing_numbers(ans["answer"], ans["figures"], good)
    if miss:
        ans["problems"].append("numbers not in the quotes: " + ", ".join(miss))
    ans["status"] = "unverified" if ans["problems"] else "verified"
    return ans


def _unanswered(qid: str, why: str, path: str) -> dict:
    return {"qid": qid, "found": False, "answer": "", "figures": [], "quotes": [], "where": "", "confidence": "low",
            "gaps": "", "path": path, "problems": [why], "notes": [], "quote_spans": [], "status": "unverified"}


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


def extract(backend: Backend, doc: Doc, questions: list[dict], model: str) -> dict:
    """Reader pass: every chunk, every question. Returns the verified ledger and what was rejected."""
    chunks = chunk_text(doc.text, CHUNK_CHARS, OVERLAP_CHARS)
    system = EXTRACT_SYSTEM.format(questions=_questions_block(questions))
    schema = extract_schema([q["id"] for q in questions])
    calls = [Call(f"{doc.id}:x{c.idx}", "extract", model, system,
                  EXTRACT_USER.format(title=doc.title, part=c.idx + 1, parts=len(chunks), text=c.text), schema)
             for c in chunks]
    replies = backend.run(calls)
    facts, rejected, unread, seen, usd = [], [], [], set(), 0.0
    for c in chunks:
        r = replies[f"{doc.id}:x{c.idx}"]
        usd += r.usd
        if r.data is None:
            unread.append({"part": c.idx + 1, "chars": [c.start, c.end], "problem": r.problem})
            continue
        for f in r.data.get("facts", []):
            span = doc.ntext.find(f.get("quote", ""))
            if span is None:
                rejected.append({"part": c.idx + 1, "qid": f.get("qid"), "quote": f.get("quote", "")[:300]})
                continue
            if (f["qid"], span) in seen:      # the overlap between chunks yields the same fact twice
                continue
            seen.add((f["qid"], span))
            facts.append({"qid": f["qid"], "fact": f["fact"], "quote": " ".join(doc.text[span[0]:span[1]].split()),
                          "where": f["where"],
                          "part": c.idx + 1, "span": list(span)})
    facts.sort(key=lambda f: f["span"][0])
    for n, f in enumerate(facts, 1):
        f["n"] = n
    return {"facts": facts, "rejected": rejected, "unread": unread, "parts": len(chunks), "usd": usd}


def render_ledger(facts: list[dict]) -> str:
    return "\n".join(f"[F{f['n']}] (question: {f['qid']}; where: {f['where']}; part {f['part']}) {f['fact']}\n"
                     f"    quote: \"{f['quote']}\"" for f in facts)


def passages_for(doc: Doc, question: dict, facts: list[dict], budget: int) -> list[tuple[int, int]]:
    """Raw-text windows for one question: around its ledger facts first, then around keyword hits."""
    wins = [(f["span"][0] - 3000, f["span"][1] + 3000) for f in facts if f["qid"] == question["id"]]
    for term in question.get("hints", []):
        wins += [(p - 2000, p + 2000) for p in doc.ntext.hits(term, 6)]
    out, used = [], 0
    for a, b in wins:                           # in priority order, until the budget is used
        a, b = max(0, a), min(len(doc.text), b)
        if used + (b - a) > budget and out:
            break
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


def read_cascade(backend: Backend, doc: Doc, questions: list[dict], route: dict, arm: str = "cascade") -> dict:
    """Steps 1 to 7 of the module docstring for one document."""
    t0 = time.monotonic()
    qids = [q["id"] for q in questions]
    ex = extract(backend, doc, questions, route["extract"])
    usd = {"extract": ex["usd"], "synth": 0.0, "escalate": 0.0}

    user = SYNTH_USER.format(title=doc.title, ledger=render_ledger(ex["facts"]), questions=_questions_block(questions))
    reply = backend.run([Call(f"{doc.id}:{arm}:synth", "synth", route["synth"], SYNTH_SYSTEM, user,
                              answer_schema(qids))])[f"{doc.id}:{arm}:synth"]
    usd["synth"] = reply.usd
    answers = _collect(reply, questions, doc, "ledger")
    first = {qid: a["status"] for qid, a in answers.items()}

    # Repair: an answer that is not verified, or that the analyst says is incomplete, gets one look at the raw text.
    todo = [q for q in questions if answers[q["id"]]["status"] != "verified" or answers[q["id"]]["gaps"]]
    per_q = max(7_000, min(40_000, ESCALATE_CHARS // max(1, len(todo))))
    wins, asked = [], []
    for q in todo:
        w = passages_for(doc, q, ex["facts"], per_q)
        if w:
            wins += w
            asked.append(q)
        elif answers[q["id"]]["status"] == "not_found":
            answers[q["id"]]["notes"].append("no ledger fact and no keyword hit: left as not found")
    if asked:
        merged, used, kept = _merge(wins), 0, []
        for a, b in merged:
            if used + (b - a) > ESCALATE_CHARS and kept:
                break
            kept.append((a, b))
            used += b - a
        passages = "\n\n".join(f"[passage {i}, characters {a:,} to {b:,}]\n{doc.text[a:b]}"
                               for i, (a, b) in enumerate(kept, 1))
        asked_ids = {q["id"] for q in asked}
        block = "\n".join(f"{q['id']}: {q['question']}" + (f" [the first answer lacked: {answers[q['id']]['gaps']}]"
                                                           if answers[q["id"]]["gaps"] else "") for q in asked)
        user = ESCALATE_USER.format(title=doc.title, passages=passages, questions=block,
                                    ledger=render_ledger([f for f in ex["facts"] if f["qid"] in asked_ids]))
        key = f"{doc.id}:{arm}:escalate"
        reply = backend.run([Call(key, "escalate", route["escalate"], READ_SYSTEM, user,
                                  answer_schema([q["id"] for q in asked]))])[key]
        usd["escalate"] = reply.usd
        second = _collect(reply, asked, doc, "ledger+raw")
        for q in asked:
            old, new = answers[q["id"]], second[q["id"]]
            why = "; ".join(new["problems"] or [new["status"]])
            if new["status"] == "verified" or (new["status"] == "not_found" and old["status"] == "not_found"):
                answers[q["id"]] = new
            elif old["status"] == "verified":   # the ledger answer stands; the fuller one did not pass the checks
                old["notes"].append("a fuller answer from the raw text did not verify, so the ledger answer is kept: " + why)
            elif new["status"] == "unverified" and old["status"] == "not_found" and new["found"]:
                answers[q["id"]] = new          # found something on the raw text, but it failed a check: keep it, flagged
            else:
                old["problems"].append("repair did not verify: " + why)
    for qid, a in answers.items():
        a["first_status"] = first[qid]
    return {"doc": doc.id, "arm": arm, "route": route, "answers": [answers[q] for q in qids],
            "ledger": {"facts": len(ex["facts"]), "rejected_quotes": len(ex["rejected"]), "parts": ex["parts"],
                       "unread_parts": ex["unread"]},
            "facts": ex["facts"], "rejected": ex["rejected"],
            "usd": {k: round(v, 4) for k, v in usd.items()}, "usd_total": round(sum(usd.values()), 4),
            "seconds": round(time.monotonic() - t0, 1)}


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
            "usd": {"whole": round(reply.usd, 4)}, "usd_total": round(reply.usd, 4),
            "seconds": round(time.monotonic() - t0, 1)}
