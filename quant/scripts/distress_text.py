"""
distress_text.py: shared pieces for the distress filings pipeline.

  - Http: the one throttle and retry policy for every SEC request.
  - Text extraction: 8-K item sections, going-concern passages, the Form
    12b-25 narrative, and exhibit lists from a filing's index page.
  - The full-text cache under quant/data/distress_text/ (kept in the Oracle bucket, not in git; run
    `oracle_store.py pull` to fill it), one JSON file per
    accession number, so a filing's text is fetched from EDGAR once.

Standard library only. No model calls.
"""

from __future__ import annotations

import gzip
import hashlib
import html
import json
import os
import re
import time
from collections import Counter
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REPO = Path(__file__).resolve().parents[2]
TEXT_DIR = REPO / "quant" / "data" / "distress_text"
ARCHIVES = "https://www.sec.gov/Archives/edgar"

MIN_INTERVAL = 1.0 / 7.0   # ~7 requests/second, under SEC's cap and our own 8/s limit
MAX_ATTEMPTS = 7           # 1 try + 6 retries: waits 2, 4, 8, 16, 32, 60 s
MAX_DOC_BYTES = 25_000_000

# Length caps, in characters. Every cut is recorded beside the text it cut.
CAP_ITEM = 8_000           # one 8-K item section
CAP_PRIMARY_TOTAL = 30_000 # all item sections of one 8-K together
CAP_GC_WINDOW = 2_400      # one going-concern passage
CAP_GC_TOTAL = 7_200       # up to three passages
CAP_NT = 4_000             # Form 12b-25 Part III narrative
CAP_HEAD = 6_000           # fallback: start of a document with no recognisable section
CAP_EXHIBIT = 15_000       # one exhibit
MAX_EXHIBITS = 6           # per filing
CAP_MATCH_WINDOW = 3_000   # text around a phrase matched inside an exhibit


class FetchError(RuntimeError):
    pass


class Http:
    """One throttle and one retry policy for every request the pipeline makes.

    Documents under /Archives/ are also kept on local disk for the length of a
    job (EDGAR_RAW_CACHE, default: none), so two scripts in one workflow run
    never download the same file twice.
    """

    def __init__(self, user_agent: str):
        self.ua = user_agent
        self.count = 0
        self.retries = 0
        self.cache_hits = 0
        self.by_host: Counter = Counter()
        self._last = 0.0
        raw = os.environ.get("EDGAR_RAW_CACHE", "").strip()
        self.raw_dir = Path(raw) if raw else None
        if self.raw_dir:
            self.raw_dir.mkdir(parents=True, exist_ok=True)

    def _raw_path(self, url: str) -> Path | None:
        if not self.raw_dir or "/Archives/edgar/data/" not in url:
            return None
        return self.raw_dir / hashlib.sha1(url.encode()).hexdigest()

    def get(self, url: str, ok_missing: bool = False, missing: tuple = (404,)) -> bytes | None:
        rp = self._raw_path(url)
        if rp and rp.exists():
            self.cache_hits += 1
            return rp.read_bytes()
        host = url.split("/")[2]
        last_err = ""
        attempt = 0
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
                    if rp and len(body) <= MAX_DOC_BYTES:
                        rp.write_bytes(body)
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

    def json(self, url: str, ok_missing: bool = False) -> dict | None:
        body = self.get(url, ok_missing=ok_missing)
        if body is None:
            return None
        try:
            return json.loads(body)
        except (ValueError, TypeError) as e:
            raise FetchError(f"non-JSON response from {url}: {e}")


# ----------------------------------------------------------------- text

_DROP_RE = re.compile(r"(?is)<(script|style|ix:header)\b.*?</\1>")
_TAG_RE = re.compile(r"(?s)<[^>]+>")
_SHELL_RE = re.compile(r'(?is)<ix:nonNumeric[^>]*name="dei:EntityShellCompany"[^>]*>(.*?)</ix:nonNumeric>')


def to_text(raw: bytes | None) -> str:
    if not raw or len(raw) > MAX_DOC_BYTES:
        return ""
    t = raw.decode("utf-8", errors="replace")
    t = _DROP_RE.sub(" ", t)
    t = _TAG_RE.sub(" ", t)
    t = html.unescape(t).replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip()


def shell_company_flag(raw: bytes | None) -> str:
    """The cover-page 'shell company' checkbox from inline XBRL: 'true', 'false' or ''."""
    if not raw or len(raw) > MAX_DOC_BYTES:
        return ""
    m = _SHELL_RE.search(raw.decode("utf-8", errors="replace"))
    if not m:
        return ""
    tag = m.group(0).lower()
    inner = to_text(m.group(1).encode()).lower()
    opening = tag[:tag.index(">") + 1]
    # A fixed-value format wins: "No ☒" is tagged fixed-false, and the ticked box is the No box.
    if re.search(r"fixed-false|booleanfalse", opening):
        return "false"
    if re.search(r"fixed-true|booleantrue", opening):
        return "true"
    if inner in ("true", "yes", "☒", "☑", "x"):
        return "true"
    if inner in ("false", "no", "☐", "¨", ""):
        return "false"
    return ""


def cut(text: str, cap: int) -> dict:
    """Text capped at `cap` characters, with the original length and whether it was cut."""
    return {"text": text[:cap], "chars_total": len(text), "truncated": len(text) > cap}


_ITEM_RE = re.compile(r"\bItem\s*(\d\.\d\d)\b", re.I)
_XREF_RE = re.compile(r"^[.:]?\s*(of|above|below|is|are|and|or|hereof|herein|in|to)\b|^\s*[,)”\"]", re.I)
_SIG_RE = re.compile(r"\bSIGNATURES?\b\s+Pursuant to the requirements", re.I)


def split_items(text: str) -> dict[str, str]:
    """An 8-K's text by item number. A heading is 'Item X.XX' not used as a cross-reference."""
    heads = [(m.start(), m.group(1)) for m in _ITEM_RE.finditer(text)
             if not _XREF_RE.match(text[m.end():m.end() + 12])]
    end_all = len(text)
    sig = _SIG_RE.search(text)
    if sig:
        end_all = sig.start()
    out: dict[str, str] = {}
    for i, (pos, item) in enumerate(heads):
        if pos >= end_all:
            break
        stop = heads[i + 1][0] if i + 1 < len(heads) else end_all
        body = text[pos:min(stop, end_all)].strip()
        if len(body) > len(out.get(item, "")):      # keep the fullest section for an item
            out[item] = body
    return out


def going_concern_windows(text: str) -> list[str]:
    """Up to three passages where 'substantial doubt' sits near 'going concern'."""
    low = text.lower()
    out: list[str] = []
    last_end = -1
    for m in re.finditer(r"substantial doubt", low):
        if m.start() < last_end:
            continue
        if "going concern" not in low[max(0, m.start() - 250):m.end() + 250]:
            continue
        a = max(0, m.start() - CAP_GC_WINDOW // 2)
        b = min(len(text), m.start() + CAP_GC_WINDOW // 2)
        out.append(text[a:b].strip())
        last_end = b
        if len(out) == 3:
            break
    return out


_NT_RE = re.compile(r"(?is)part\s+iii\b.{0,40}?narrative\b(.{0,500}?prescribed\s+time\s+period\.?\)?)?")
_NT_END_RE = re.compile(r"(?i)part\s+iv\b")


def nt_narrative(text: str) -> str:
    """The filer's own explanation on Form 12b-25: Part III up to Part IV."""
    m = _NT_RE.search(text)
    if not m:
        return ""
    rest = text[m.end():]
    e = _NT_END_RE.search(rest)
    body = rest[:e.start()] if e else rest
    return re.sub(r"^[\s:.\-–—)]+", "", body).strip()


_ROW_RE = re.compile(r"(?is)<tr[^>]*>(.*?)</tr>")
_CELL_RE = re.compile(r"(?is)<td[^>]*>(.*?)</td>")
_HREF_RE = re.compile(r'(?i)href="([^"]+)"')


def parse_index(raw: bytes | None) -> list[dict]:
    """Documents listed on a filing's -index.htm page: [{type, url, description}]."""
    if not raw:
        return []
    page = raw.decode("utf-8", errors="replace")
    docs = []
    for row in _ROW_RE.findall(page):
        cells = _CELL_RE.findall(row)
        if len(cells) < 4:
            continue
        href = None
        for c in cells:
            h = _HREF_RE.search(c)
            if h and "/Archives/edgar/data/" in h.group(1):
                href = h.group(1)
                break
        if not href:
            continue
        href = href.replace("/ix?doc=", "")
        plain = [to_text(c.encode()) for c in cells]
        typ = next((p for p in plain if re.match(r"^(EX-|8-K|10-|NT |T-3|SC )", p)), "")
        docs.append({"type": typ, "url": "https://www.sec.gov" + href if href.startswith("/") else href,
                     "description": plain[1] if len(plain) > 1 else ""})
    return docs


def wanted_exhibit(doc: dict) -> bool:
    """EX-10 (agreements), EX-4 (indentures) and EX-99 (press releases), as readable text."""
    t = doc["type"].upper()
    return bool(re.match(r"^EX-(10|4|99)(\.|$)", t)) and doc["url"].lower().endswith((".htm", ".html", ".txt"))


# ----------------------------------------------------------------- cache

def cache_path(accession_no: str) -> Path:
    return TEXT_DIR / f"{accession_no}.json"


def load_cache(accession_no: str) -> dict | None:
    p = cache_path(accession_no)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return None


def save_cache(entry: dict) -> None:
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    cache_path(entry["accession_no"]).write_text(
        json.dumps(entry, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def primary_url(index_docs: list[dict], form: str) -> str:
    base = form.replace("/A", "")
    for d in index_docs:
        if d["type"].replace("/A", "") == base and d["url"].lower().endswith((".htm", ".html", ".txt")):
            return d["url"]
    return ""


def build_entry(http: Http, row: dict, now: str) -> dict:
    """Fetch and extract the text for one filing. `row` is any feed row for the accession."""
    form = row["form"]
    is_8k = form.startswith("8-K")
    index_docs = parse_index(http.get(row["filing_url"], ok_missing=True))
    p_url = primary_url(index_docs, form) or (row["doc_url"] if is_8k or not index_docs else "")
    raw = http.get(p_url, ok_missing=True) if p_url else None
    text = to_text(raw)
    entry: dict = {
        "accession_no": row["accession_no"], "cik": row["cik"], "company": row["company"],
        "form": form, "filed_date": row["filed_date"], "extracted_at": now,
        "primary": {"url": p_url, "chars_total": len(text)},
        "exhibits_listed": [{"type": d["type"], "url": d["url"], "description": d["description"]}
                            for d in index_docs if d["type"].upper().startswith("EX-")],
        "exhibits": [],
    }
    pri = entry["primary"]
    if is_8k:
        items = split_items(text)
        used = 0
        pri["items"] = {}
        for item in sorted(items):
            if item == "9.01":
                continue
            room = max(0, min(CAP_ITEM, CAP_PRIMARY_TOTAL - used))
            pri["items"][item] = cut(items[item], room)
            used += len(pri["items"][item]["text"])
        if not pri["items"]:
            pri["head"] = cut(text, CAP_HEAD)
    elif form.startswith("NT "):
        nt = nt_narrative(text)
        pri["nt_narrative"] = cut(nt, CAP_NT) if nt else None
        if not nt:
            pri["head"] = cut(text, CAP_HEAD)
    elif form.startswith(("10-K", "10-Q")):
        wins = going_concern_windows(text)
        pri["going_concern"] = [w[:CAP_GC_WINDOW] for w in wins]
        pri["shell_company"] = shell_company_flag(raw)
    else:
        pri["head"] = cut(text, CAP_HEAD)

    if is_8k:
        wanted = [d for d in index_docs if wanted_exhibit(d)]
        # Agreements and indentures first, then press releases.
        wanted.sort(key=lambda d: (0 if re.match(r"^EX-(10|4)", d["type"].upper()) else 1, d["type"]))
        entry["exhibits_skipped"] = max(0, len(wanted) - MAX_EXHIBITS)
        for d in wanted[:MAX_EXHIBITS]:
            ex = to_text(http.get(d["url"], ok_missing=True))
            entry["exhibits"].append({"type": d["type"], "url": d["url"],
                                      "description": d["description"], **cut(ex, CAP_EXHIBIT)})
    return entry


def entry_text(entry: dict, items: tuple[str, ...] | None = None, exhibits: bool = False) -> str:
    """Flatten a cache entry to one string, optionally limited to some 8-K items."""
    pri = entry.get("primary", {})
    parts: list[str] = []
    for item, sec in (pri.get("items") or {}).items():
        if items is None or item in items:
            parts.append(sec["text"])
    for key in ("nt_narrative", "head"):
        if pri.get(key):
            parts.append(pri[key]["text"])
    parts.extend(pri.get("going_concern") or [])
    if exhibits:
        parts.extend(ex["text"] for ex in entry.get("exhibits", []))
    return " ".join(parts)
