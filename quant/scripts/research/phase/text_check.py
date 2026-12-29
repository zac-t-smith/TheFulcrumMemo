#!/usr/bin/env python3
"""
text_check.py: reads the filings that matched a distress phrase in EDGAR
full-text search and decides whether the sentence STATES the event or only
describes a hypothetical or a policy ("we evaluate whether there is substantial
doubt..."). Runs in GitHub Actions, where the SEC contact user agent lives.

in : quant/research/phase_backtest/hits.csv.gz   signal, cik, filed, form, file_type, url
out: quant/research/phase_backtest/checked_<shard>.csv.gz  same keys + cls (yes / alleviated / no / error), snippet
Rule-based only, no model calls.
"""
import csv, gzip, html, os, re, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

D = Path(__file__).resolve().parents[3] / "research" / "phase_backtest"
UA = os.environ["SEC_USER_AGENT"].strip()
SHARD, SHARDS = int(os.environ.get("SHARD", 0)), int(os.environ.get("SHARDS", 1))
# all shards together stay under SEC's 10 requests/second
GAP, LOCK, NEXT = SHARDS / 8.0, threading.Lock(), [0.0]


def get(url):
    err = ""
    for a in range(6):
        with LOCK:
            t = max(time.monotonic(), NEXT[0]); NEXT[0] = t + GAP
        time.sleep(max(0, t - time.monotonic()))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"}), timeout=60) as r:
                b = r.read()
                return (gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            err = str(e.code)
            if e.code == 404:
                break
        except Exception as e:  # noqa: BLE001
            err = type(e).__name__
        time.sleep(2 ** a)
    raise RuntimeError(err)


HYPO = re.compile(r"\b(whether|could|(?-i:may)|might|would|if|unless|evaluat\w+|assess\w*|requires?|required|in the event|ASU|Accounting Standards Update|ASC|no assurance|potential(ly)?|should|until|hypothetical|no substantial doubt|not (raise|have|believe|give)|any substantial doubt|no conditions)\b", re.I)
LEND = re.compile(r"covenant|lender|credit|loan|note|indenture|facility|agent", re.I)
RULES = {
    "gc": (r"substantial doubt", r"(rais\w+|there (is|was|exists)|exist\w*|cast\w*|express\w+|conclud\w+|includ\w+|contain\w+|created?|resulted in|indicat\w+)\b", None),
    "covrel": (r"covenant (relief|holiday|waiver)|(obtained|received) a waiver|waiver of the financial covenant", r"(obtain\w*|receiv\w+|enter\w+|amend\w+|grant\w*|provid\w+|agreed|waived?)\b", LEND),
    "forbQ": (r"forbearance agreement", r"(enter\w+|execut\w+|expir\w+|extend\w+|amend\w+|agreed|terminat\w+|pursuant|under the)\b", None),
    "forb8k": (r"forbear(ance|s|ing)?\b", r"(enter\w+|execut\w+|expir\w+|extend\w+|amend\w+|agreed|pursuant|under the)\b", None),
    "rsa": (r"(restructuring|transaction|plan) support agreement|lock-?up agreement", r"(enter\w+|execut\w+|amend\w+|agreed|terminat\w+|pursuant|under the)\b", None),
    "missed": (r"grace period|interest payment", r"(elect\w+|did not|fail\w+|not (to )?mak\w+|defer\w*|default\w*)\b", re.compile(r"interest", re.I)),
}


DEF = re.compile(r"event of default|default(ed)? (under|on|in)|cross-default|accelerat\w+ (of|the|all)|failure to (pay|make|comply|satisfy)|failed to|did not (make|pay)|not in compliance|notice of default|breach", re.I)
NOTDEF = re.compile(r"fundamental change|change (of|in) control|merger|conver(t|sion) (right|rate|price|trigger|period)|convertible at the option|holders? may convert|sale price (condition|trigger)|redeem|redemption", re.I)


def classify_204(text):
    """Item 2.04 8-K: a default or acceleration, or a merger / conversion trigger?"""
    m = re.search(r"Item\s*2\.04", text, re.I)
    if not m:
        return "no", 0, ""
    s = text[m.end():m.end() + 6000]
    e = re.search(r"Item\s*[2-9]\.0\d", s)
    s = s[:e.start()] if e and e.start() > 150 else s
    d, x = DEF.search(s), NOTDEF.findall(s)
    if d and len(DEF.findall(s)) >= len(x):
        return "yes", 1, s[max(0, d.start() - 120):d.end() + 120]
    return "no", 1, s[:240]


def classify(sig, text):
    if sig == "i204":
        return classify_204(text)
    pat, act, need = RULES[sig]
    n, best, allev = 0, "", ""
    for m in re.finditer(pat, text, re.I):
        n += 1
        a = max(text.rfind(". ", 0, m.start()), m.start() - 700) + 1
        b = text.find(". ", m.end())
        b = min(b if b > 0 else len(text), m.end() + 400)
        s = text[a:b].strip()
        if sig == "gc" and re.search(r"alleviat\w+", s, re.I):
            allev = allev or s
            continue
        # judge the words close to the phrase; long sentences carry unrelated "may"s
        near = text[max(a, m.start() - 260):min(b, m.end() + 160)]
        if HYPO.search(near) or not re.search(act, near, re.I) or (need and not need.search(s)):
            continue
        if not best:
            best = text[max(a, m.start() - 170):min(b, m.end() + 110)].strip()
    return ("yes", n, best) if best else ("alleviated", n, allev[:280]) if allev else ("no", n, "")


def one(r):
    try:
        t = get(r["url"])
    except Exception as e:  # noqa: BLE001
        return dict(r, cls="error", n=0, snippet=str(e)[:60])
    t = re.sub(r"(?is)<(script|style|ix:header)\b.*?</\1>", " ", t)
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", t)))
    c, n, s = classify(r["signal"], t)
    return dict(r, cls=c, n=n, snippet=s)


def main():
    rows = list(csv.DictReader(gzip.open(D / "hits.csv.gz", "rt")))[SHARD::SHARDS]
    t0, out = time.time(), []
    with ThreadPoolExecutor(12) as p:
        for i, r in enumerate(p.map(one, rows)):
            out.append(r)
            if i % 500 == 0:
                print(i, len(rows), round(time.time() - t0), flush=True)
    with gzip.open(D / f"checked_{SHARD}.csv.gz", "wt", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["signal", "cik", "filed", "form", "file_type", "url", "cls", "n", "snippet"])
        w.writeheader(); w.writerows(out)
    from collections import Counter
    print(Counter((r["signal"], r["cls"]) for r in out))


if __name__ == "__main__":
    sys.exit(main())
