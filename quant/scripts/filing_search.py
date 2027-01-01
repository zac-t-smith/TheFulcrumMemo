"""
filing_search.py: search the text of every filing in the Distress Radar feed, for a person or an LLM.

    python quant/scripts/filing_search.py "going concern waiver" "missed interest payment" \\
        [--company NAME|TICKER|CIK] [--form 8-K] [--since 2026-11-01] [--verdict real_distress] \\
        [--limit 8] [--json] [--local]

Each query returns the best-matching passages, word for word, each with its filing, date, section and SEC
link, so an answer can quote its source. Put a phrase in double quotes to match it exactly. Most
word endings are ignored (waive finds waived, but not waiver). Matching is on words, not meaning: give
several wordings of the same question.

The index is built in memory on every run (a few seconds) from the filing text in the Oracle bucket, so
there is no second copy to fall out of date. --local uses quant/data/distress_text/ instead. Settings:
see oracle_store.py. No API key and no cost.

The text is what the daily run keeps of each filing (8-K items, press releases, going-concern and
late-filing passages), cut at the lengths set in distress_text.py. It is not the whole filing: no match
here does not mean the filing does not say it.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oracle_store import FEED, SCORES, TEXT_PREFIX, Store, from_jsonl, local_months, require_settings  # noqa: E402

PASSAGE = 1200   # characters, about 200 words: enough to quote from, small enough to read 20 of
STOPWORDS = set("a an and any are as at be been by can could did do does for from had has have how in into is it "
                "its of on or that the their them they this to was were what when where which who whom why will "
                "with would company companies filing filings".split())


# ----------------------------------------------------------------- index

def sections(entry: dict):
    """Every (section name, link, text) in a cached filing."""
    def walk(node, name: str, url: str):
        if isinstance(node, list):
            for x in node:
                if isinstance(x, str):   # going-concern passages are plain strings
                    yield name, url, x
                else:
                    yield from walk(x, name, url)
        elif isinstance(node, dict):
            url = node.get("url") or url
            name = node.get("type") or name
            if isinstance(node.get("text"), str):
                yield name, url, node["text"]
            for k, v in node.items():
                if k == "exhibits_listed":
                    continue
                if isinstance(v, (dict, list)):
                    label = {"items": name, "primary": "", "exhibits": "Exhibit", "matched": "Excerpt",
                             "going_concern": "Going concern", "nt_narrative": "Reason for late filing"}.get(k)
                    if label is None:
                        label = f"Item {k}" if re.fullmatch(r"\d+\.\d+", k) else name or k
                    yield from walk(v, label, url)
    yield from walk(entry, "", "")


def split(text: str) -> list[str]:
    """Passages of up to PASSAGE characters, cut at sentence ends where there is one."""
    text, out = " ".join(text.split()), []
    while len(text) > PASSAGE:
        cut = max(text.rfind(s, PASSAGE // 2, PASSAGE) for s in (". ", "; ", "• "))
        cut = cut + 1 if cut > 0 else max(text.rfind(" ", 0, PASSAGE), 0) or PASSAGE
        out.append(text[:cut].strip())
        text = text[cut:].strip()
    return out + [text] if text else out


def build(entries: dict[str, dict]) -> sqlite3.Connection:
    feed: dict[str, dict] = {}
    with FEED.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            feed.setdefault(r["accession_no"], r)
    verdicts = {}
    if SCORES.exists():
        with SCORES.open(encoding="utf-8", newline="") as f:
            verdicts = {r["accession_no"]: r["verdict"] for r in csv.DictReader(f)}

    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        create table filing(acc primary key, cik, company, ticker, form, filed, verdict, link);
        create table passage(id integer primary key, acc, section, url, body);
        create virtual table words using fts5(body, company, content='', tokenize='porter unicode61');
    """)
    n = 0
    for acc, e in entries.items():
        r = feed.get(acc, {})
        db.execute("insert into filing values(?,?,?,?,?,?,?,?)",
                   (acc, str(e["cik"]).lstrip("0"), e["company"], r.get("ticker", ""), e["form"], e["filed_date"],
                    verdicts.get(acc, ""), r.get("filing_url", "")))
        seen: list[str] = []
        # Longest first, so an excerpt that repeats part of an exhibit is dropped and the exhibit kept.
        for name, url, text in sorted(sections(e), key=lambda s: -len(s[2])):
            flat = " ".join(text.split())
            if not flat or any(flat in s for s in seen):
                continue
            seen.append(flat)
            for body in split(flat):
                n += 1
                db.execute("insert into passage values(?,?,?,?,?)", (n, acc, name, url, body))
                db.execute("insert into words(rowid, body, company) values(?,?,?)", (n, body, e["company"]))
    return db


# ----------------------------------------------------------------- search

def terms(query: str) -> tuple[list[str], list[str]]:
    """(search terms, pairs of neighbouring words) as FTS5 strings. The pairs only lift the rank of passages
    that use the words together. Everything is quoted, so no input can be read as query syntax."""
    out, pairs, last = [], [], ""
    for phrase, word in re.findall(r'"([^"]+)"|([^\s"]+)', query.replace("“", '"').replace("”", '"')):
        toks = re.findall(r"\w+", phrase or word)
        if phrase:
            out += ['"' + " ".join(toks) + '"'] if toks else []
            last = ""
            continue
        for t in toks:
            if t.lower() in STOPWORDS:
                last = ""
                continue
            out.append(f'"{t}"')
            if last:
                pairs.append(f'"{last} {t}"')
            last = t
    return list(dict.fromkeys(out)), pairs


def search(db: sqlite3.Connection, query: str, limit: int = 8, company: str = "", form: str = "",
           since: str = "", verdict: str = "") -> list[dict]:
    """Best passages, one per filing: those with the most of the query's terms first, then by BM25."""
    ts, pairs = terms(query)
    if not ts:
        return []
    where, args = "", []
    if company:
        where += " and (f.ticker = ? collate nocase or f.cik = ? or instr(lower(f.company), ?))"
        args += [company, company.lstrip("0"), company.lower()]
    for col, op, v in (("form", "=", form), ("filed", ">=", since), ("verdict", "=", verdict)):
        if v:
            where += f" and f.{col} {op} ?"
            args.append(v)
    has: Counter = Counter()
    for t in ts:
        has.update(r[0] for r in db.execute("select rowid from words where words match ?", (t,)))
    rows = db.execute(f"""
        select p.id, f.acc, f.filed, bm25(words, 1.0, 0.5) as score from words
        join passage p on p.id = words.rowid join filing f on f.acc = p.acc
        where words match ? {where}""", [" OR ".join(ts + pairs), *args]).fetchall()
    rows.sort(key=lambda r: r["filed"], reverse=True)
    rows.sort(key=lambda r: (-has[r["id"]], r["score"]))
    out: dict[str, dict] = {}
    for r in rows:
        if r["acc"] not in out:
            h = db.execute("""select f.*, p.section, p.url, p.body from passage p join filing f on f.acc = p.acc
                              where p.id = ?""", (r["id"],)).fetchone()
            out[r["acc"]] = {**dict(h), "matched": f"{has[r['id']]} of {len(ts)} terms"}
            if len(out) >= limit:
                break
    return list(out.values())


def render(query: str, hits: list[dict]) -> str:
    out = [f"## {query}", ""]
    if not hits:
        return "\n".join(out + ["No matching passage. Try other wording, or check the filing itself on SEC."])
    for i, h in enumerate(hits, 1):
        tags = [h["form"], h["filed"], h["section"], h["verdict"].replace("_", " "),
                h["matched"]]
        out += [f"**{i}. {h['company']}{' (' + h['ticker'] + ')' if h['ticker'] else ''}**, "
                + ", ".join(t for t in tags if t), f"<{h['url'] or h['link']}>", "", f"> {h['body']}", ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("query", nargs="+")
    for f in ("company", "form", "since", "verdict"):
        ap.add_argument(f"--{f}", default="")
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--local", action="store_true")
    a = ap.parse_args()
    if a.local:
        entries = {acc: e for m in local_months().values() for acc, e in m.items()}
    else:
        if not require_settings():
            return 1
        store = Store()
        entries = {}
        for key in sorted(k for k in store.sizes if k.startswith(TEXT_PREFIX)):
            entries.update(from_jsonl(store.get(key)))
    if not entries:
        print("::error::No filing text found.", file=sys.stderr)
        return 1
    db = build(entries)
    found = {q.strip(): search(db, q, a.limit, a.company, a.form, a.since, a.verdict) for q in a.query}
    if a.json:
        print(json.dumps(found, ensure_ascii=False, indent=1))
    else:
        print("\n".join(render(q, h) for q, h in found.items()))
        print(f"Searched {len(entries):,} filings, {min(e['filed_date'] for e in entries.values())} to "
              f"{max(e['filed_date'] for e in entries.values())}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
