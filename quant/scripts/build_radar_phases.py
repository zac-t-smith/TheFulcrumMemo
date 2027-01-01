"""
build_radar_phases.py: phase and rank within phase for the Distress Radar.

Phases (first rule that fits, from the bottom up):
  4 Court          Item 1.03 8-K naming the registrant as debtor, last 24 months
  3 Restructuring  forbearance, support agreement, missed interest, default or
                   acceleration 8-K, or a T-3, last 15 months
  2 Distressed     going-concern doubt or covenant relief, last 15 months
  1 Strained       EBIT under 1x interest, or net debt over 6x EBITDA (or
                   negative EBITDA), with debt at 10%+ of assets
  0 Healthy        none of these
Rank: order of the backtested model for the next move down, inside each phase.
It uses the filings and three stock-price measures (one-year change, one-year
swings, drop from the three-year high); a company with no traded stock is
ranked on filings alone.
The models are frozen (quant/data/phase_models.json, written by
scripts/research/phase/freeze_models.py), so a weekly run never refits.
Definitions, tests and limits: quant/research/phase_backtest/README.md.

  python build_radar_phases.py events   # read new filings into phase_events.csv
  python build_radar_phases.py prices   # three price measures into phase_prices.csv
  python build_radar_phases.py marks    # what funds value each company's debt at, into phase_marks.csv
  python build_radar_phases.py score    # write src/data/distressPhases.json

Standard library only. Needs quant/.cache/sec/{companyfacts,submissions}.zip;
`events` and `marks` also need SEC_USER_AGENT and www.sec.gov; `prices` needs Yahoo Finance.
The fund marks are shown on company pages only. They are not in the rank: tested, they
added nothing to it (quant/research/phase_stocks/insider_short_debt_marks.md).
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import math
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUANT = HERE.parent
sys.path.insert(0, str(HERE / "research" / "phase"))
import panel  # noqa: E402  (the backtest's own point-in-time feature code)
from event_rules import keep, misread  # noqa: E402

MODELS = QUANT / "data/phase_models.json"
EVENTS = QUANT / "data/phase_events.csv"
REVIEWED = QUANT / "data/phase_reviewed.csv"
PRICES = QUANT / "data/phase_prices.csv"
PRICE_FIELDS = ["cik", "ticker", "through", "m12", "vol", "dd"]
PRICE_STALE, PRICE_MAX_AGE = 45, 35  # days: a stock that last traded longer ago is gone; an older price file is not used
MARKS = QUANT / "data/phase_marks.csv"
MARK_FIELDS = ["cik", "asof", "holdings", "funds", "face", "mark", "low", "spread", "defaulted"]
MARK_MAX_AGE, MARK_WINDOW, MARK_MIN = 400, 3, 2  # days a mark may be old; months of fund reports pooled; holdings needed
NPORT_PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets"
COURT = [QUANT / "research/ch11_filings_classified.csv", QUANT / "research/ch11_recent_classified.csv"]
OUT = QUANT.parent / "src/data/distressPhases.json"
FIELDS = ["cik", "signal", "filed", "form", "url", "sentence"]

LOOK, COURT_LOOK, COUNT_LOOK, KEEP_DAYS = 455, 730, 365, 735
RESTRUCTURING, DISTRESSED = ("forb", "rsa", "missed", "default", "t3"), ("gc", "covrel")
RENAMED = {"i204": "default", "forb8k": "forb", "forbQ": "forb"}
ITEMS = {"3.01": "i301", "4.01": "i401", "4.02": "i402", "2.05": "i205", "2.06": "i206", "5.02": "i502", "1.02": "i102", "1.01": "i101", "2.03": "i203", "3.02": "i302"}
MIN_USD, MAX_REPORT_AGE, MAX_DEBT_USD = 100e6, 270, 1e12  # nobody here owes $1tn: a bigger figure is a mis-scaled tag


# ------------------------------------------------------------- company files
def covered(sic: str | None) -> bool:
    """Non-financial operating companies. No SIC code means mostly BDCs and funds."""
    s = int(sic) if sic and str(sic).isdigit() else 0
    return s > 0 and not (6000 <= s <= 6499 or s in (6798, 6770, 6726, 6189))


def slim(j: dict) -> dict | None:
    """Keep what the phases need from one submissions file (either layout)."""
    if not covered(j.get("sic")):
        return None
    if "rows" in j:  # the backtest's own slim files
        rows = j["rows"]
    else:
        r = j["filings"]["recent"]
        rows = [list(x) for x in zip(r["form"], r["filingDate"], r["reportDate"], r["items"], r["accessionNumber"])]
    return {"cik": int(j["cik"]), "name": j.get("name") or "", "sic": j["sic"], "desc": j.get("sicDescription") or "",
            "tickers": [t for t in (j.get("tickers") or []) if t][:3], "rows": rows}


def load_companies(src: Path, today: date) -> dict[int, dict]:
    """Covered companies with a periodic report in the last 270 days."""
    lo, out = (today - timedelta(days=MAX_REPORT_AGE)).isoformat(), {}

    def files():
        if (src / "subs").is_dir():
            for p in (src / "subs").glob("*.gz"):
                yield gzip.open(p).read()
        else:
            with zipfile.ZipFile(src / "submissions.zip") as z:
                for m in z.namelist():
                    if m.startswith("CIK") and "-submissions-" not in m:
                        yield z.read(m)

    for raw in files():
        j = slim(json.loads(raw))
        if j and any(r[0] in panel.PER and lo <= r[1] <= today.isoformat() for r in j["rows"]):
            out[j["cik"]] = j
    return out


_zip = None


def read_facts(src: Path, cik: int) -> dict:
    global _zip
    try:
        if (src / "facts").is_dir():
            return json.load(gzip.open(src / f"facts/{cik}.json.gz")).get("facts", {})
        _zip = _zip or zipfile.ZipFile(src / "companyfacts.zip")
        return json.loads(_zip.read(f"CIK{cik:010d}.json")).get("facts", {})
    except (KeyError, FileNotFoundError, json.JSONDecodeError):
        return {}


# -------------------------------------------------------------------- events
def read_events() -> list[dict]:
    return list(csv.DictReader(EVENTS.open(encoding="utf-8")))


def reviewed() -> list[dict]:
    return list(csv.DictReader(REVIEWED.open(encoding="utf-8"))) if REVIEWED.exists() else []


def usable(e: dict, notes: list[dict]) -> bool:
    """Drop events a person checked and found wrong. A 10-Q repeats old history each
    quarter, so the note covers later periodic reports for a year, but never a later 8-K."""
    if misread(e["signal"], e["sentence"]):
        return False
    for n in notes:
        if n["cik"] == e["cik"] and n["signal"] == e["signal"]:
            until = n["checked"] if e["form"].startswith("8-K") else (date.fromisoformat(n["checked"]) + timedelta(days=365)).isoformat()
            if e["filed"] <= until:
                return False
    return True


def update_events(src: Path, today: date) -> int:
    """Search EDGAR for new distress phrases, read each filing, keep the stated events."""
    import html
    import tempfile
    import urllib.parse
    import net
    import search_filings as sf
    import text_check as tc

    through = date.fromisoformat(json.loads(OUT.read_text())["eventsThrough"])
    since = through - timedelta(days=7)  # EDGAR's search index can lag a few days
    have = load_companies(src, today)
    events = read_events()
    seen = {(e["cik"], e["signal"], e["filed"], e["url"]) for e in events}
    jobs = [(s, forms, q, since, today) for s, (forms, qs) in sf.Q.items() if s != "stratalt" for q in qs]
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "efts").mkdir()
        sf.CACHE = f"{tmp}/efts"
        with ThreadPoolExecutor(6) as pool:
            hits = [h for r in pool.map(sf.run, jobs) for h in r]
    todo, new = {}, []
    for s, _q, i, ciks, filed, form, ftype, _items, _pe in hits:
        c = [int(x) for x in ciks if int(x) in have]
        if not c:
            continue
        main, exhibit = ftype == form, (ftype or "")
        if s in ("cro", "rxadv"):  # counted, not read, as in the backtest
            if main or exhibit.startswith("EX-99"):
                new += [dict(cik=str(x), signal=s, filed=filed, form=form, url="", sentence="") for x in c]
            continue
        if not main and not ((s == "gc" and exhibit.startswith("EX-13")) or (s in ("rsa", "missed") and exhibit.startswith("EX-99"))):
            continue
        acc, doc = i.split(":", 1)
        url = f"https://www.sec.gov/Archives/edgar/data/{c[0]}/{acc.replace('-', '')}/{doc}"
        todo[(s, url)] = dict(signal=s, ciks=c, filed=filed, form=form, url=url)
    for c, j in have.items():
        for form, filed, _rp, items, acc in j["rows"]:
            if form in ("8-K", "8-K/A") and filed >= since.isoformat() and "2.04" in items and "2.01" not in items and "5.01" not in items:
                url = f"https://www.sec.gov/Archives/edgar/data/{c}/{acc.replace('-', '')}/{acc}.txt"
                todo[("i204", url)] = dict(signal="i204", ciks=[c], filed=filed, form=form, url=url)
    known = {(e["signal"], e["url"]) for e in events}
    todo = [r for (s, url), r in todo.items() if (RENAMED.get(s, s), url) not in known]
    print(f"{since} to {today}: {len(hits)} search hits, {len(todo)} filings to read", flush=True)

    def read(r):
        try:
            b = net.get(r["url"])
        except Exception as e:  # noqa: BLE001
            return r, "error", str(e)[:80]
        if b is None:
            return r, "no", ""
        t = re.sub(r"(?is)<(script|style|ix:header)\b.*?</\1>", " ", b.decode("utf-8", "replace"))
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", t)))
        cls, _n, sentence = tc.classify(r["signal"], t)
        return r, cls, sentence

    tally = Counter()
    with ThreadPoolExecutor(8) as pool:
        for r, cls, sentence in pool.map(read, todo):
            tally[r["signal"], cls] += 1
            row = dict(signal=r["signal"], form=r["form"], filed=r["filed"], cls=cls, snippet=sentence)
            if cls not in ("yes", "alleviated") or not keep(row) or (cls == "yes" and r["signal"] == "gc" and r["form"].endswith("/A")):
                continue
            k = "gc_allev" if cls == "alleviated" else RENAMED.get(r["signal"], r["signal"])
            new += [dict(cik=str(c), signal=k, filed=r["filed"], form=r["form"], url=r["url"], sentence=sentence if cls == "yes" else "") for c in r["ciks"]]
    errors = sum(n for (_, cls), n in tally.items() if cls == "error")
    print(dict(tally), flush=True)
    for e in new:
        k = (e["cik"], e["signal"], e["filed"], e["url"])
        if k not in seen:
            seen.add(k)
            events.append(e)
            if e["signal"] in RESTRUCTURING:
                print(f"  new {e['signal']}: {have[int(e['cik'])]['name']} {e['filed']} | {e['sentence'][:200]}")
    lo = (today - timedelta(days=KEEP_DAYS)).isoformat()
    events = sorted((e for e in events if e["filed"] >= lo), key=lambda e: (e["filed"], int(e["cik"]), e["signal"], e["url"]))
    with EVENTS.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(events)
    if errors:  # leave the date alone, so next week reads this window again
        print(f"::warning::{errors} filings could not be read; the window stays open")
        return 0
    d = json.loads(OUT.read_text())
    d["eventsThrough"] = today.isoformat()
    OUT.write_text(json.dumps(d, separators=(",", ":")) + "\n", encoding="utf-8")
    return 0


# ------------------------------------------------------------------ features
def quarter_ends(today: date) -> tuple[date, date, date]:
    """Quarter-end nearest one year back, last completed quarter-end, and its own year-back date."""
    q = [date(y, m, d) for y in range(today.year - 3, today.year + 1) for m, d in ((3, 31), (6, 30), (9, 30), (12, 31))]
    near = lambda t: min(q, key=lambda x: abs((t - timedelta(days=365) - x).days))  # noqa: E731
    last = max(x for x in q if x < today)
    return near(today), last, near(last)


def features(job) -> tuple[int, dict | None, dict | None]:
    """(cik, features today, features at the last quarter-end). Same arithmetic as panel.one()."""
    src, j, today = job
    facts = panel.load(read_facts(src, j["cik"]))
    panel.St.fl = facts["float"]
    S = {k: panel.St(v, k in panel.FLOW) for k, v in facts.items()}
    reports = sorted(panel.O(r[1]) for r in j["rows"] if r[0] in panel.PER)
    year_ago, last_q, last_q_ago = quarter_ends(today)
    H = {}
    for d in sorted({year_ago, last_q, last_q_ago, today}):
        t = d.toordinal()
        for s in S.values():
            s.adv(t)
        filed = [x for x in reports if x <= t]
        if filed and t - filed[-1] <= MAX_REPORT_AGE:
            H[d] = panel.feats(S, t)
            H[d]["reported"] = date.fromordinal(filed[-1]).isoformat()

    def row(d, back):
        r, o = H.get(d), H.get(back)
        if not r or not (panel.z(r["liab"]) >= MIN_USD or panel.z(r["debt"]) >= MIN_USD):
            return None
        r = dict(r)
        for k in ("ebitda_a", "debt_a", "cash_a", "z", "eq_a", "ap_rev"):
            r["d_" + k] = None if not o or r[k] is None or o[k] is None else r[k] - o[k]
        r["d_rev"] = r["rev"] / o["rev"] - 1 if o and o["rev"] and o["rev"] > 0 and r["rev"] is not None else None
        r["d_float"] = r["flt"] / o["flt"] - 1 if o and o["flt"] and r["flt"] is not None else None
        r["revdraw"] = None if not o or r["revolver"] is None or o["revolver"] is None else float(
            r["revolver"] - o["revolver"] >= 1e7 and r["revolver"] >= 1.25 * max(1, o["revolver"]))
        return r

    return j["cik"], row(today, year_ago), row(last_q, last_q_ago)


# -------------------------------------------------------------------- prices
def price_measures(days: list[tuple[date, float]], today: date) -> dict | None:
    """The three measures the models were tested on (research/phase_stocks/pf.py), from daily closes.
    m12  change from the close a year before the last one
    vol  squared daily log changes over the last year, per calendar day, as a yearly figure
    dd   last close against the highest month-end close of the last three years
    """
    days = sorted((d, p) for d, p in days if p and p > 0)
    if len(days) < 2 or (today - days[-1][0]).days > PRICE_STALE:
        return None
    end, last = days[-1]
    ago = [p for d, p in days if timedelta(days=365) <= end - d <= timedelta(days=440)]
    year = [(d, p) for d, p in days if end - d <= timedelta(days=365)]
    span = (year[-1][0] - year[0][0]).days
    vol = None
    if span > 120:
        vol = math.sqrt(sum(math.log(b[1] / a[1]) ** 2 for a, b in zip(year, year[1:])) / span * 365)
    month_end = {}
    for d, p in days:
        if end - d <= timedelta(days=36 * 30.44 + 31):
            month_end[(d.year, d.month)] = p
    return dict(through=end.isoformat(), m12=last / ago[-1] - 1 if ago else None, vol=vol, dd=last / max(month_end.values()) - 1)


def yahoo_days(ticker: str) -> list[tuple[date, float]] | None:
    """Daily closes for five years, adjusted for splits but not dividends. None if Yahoo has no such ticker."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}?range=5y&interval=1d"
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            r = json.loads(urllib.request.urlopen(req, timeout=30).read())["chart"]["result"][0]
            closes = r["indicators"]["quote"][0]["close"]
            return [(date.fromtimestamp(t), c) for t, c in zip(r.get("timestamp") or [], closes) if c]
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return None
            time.sleep(3 * (attempt + 1))
        except Exception:  # noqa: BLE001  (timeouts, resets, a half-sent body)
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Yahoo gave no answer for {ticker}")


def update_prices(src: Path, today: date, limit: int = 0) -> int:
    """Write the three price measures for every covered company with a ticker. Keeps the old file if Yahoo mostly fails."""
    companies = [j for j in load_companies(src, today).values() if j["tickers"]][: limit or None]

    def one(j):
        failed = False
        for t in j["tickers"]:
            try:
                days = yahoo_days(t.replace(".", "-"))
            except RuntimeError:
                failed = True
                continue
            m = days and price_measures(days, today)
            if m:
                return dict(cik=j["cik"], ticker=t, **m), False
        return None, failed

    with ThreadPoolExecutor(6) as pool:
        got = list(pool.map(one, companies))
    rows, failed = [r for r, _ in got if r], sum(f for r, f in got if not r)
    print(f"{len(companies):,} companies with a ticker: {len(rows):,} priced, {failed:,} unanswered, {len(companies) - len(rows) - failed:,} not trading")
    if not companies or failed > 0.1 * len(companies) or len(rows) < 0.5 * len(companies):
        print("::warning::Too many prices missing. Keeping the old price file.")
        return 1
    if limit:
        return 0
    rnd = lambda v: "" if v is None else round(v, 4)  # noqa: E731
    with PRICES.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(PRICE_FIELDS)
        w.writerows([r["cik"], r["ticker"], r["through"], rnd(r["m12"]), rnd(r["vol"]), rnd(r["dd"])] for r in sorted(rows, key=lambda r: r["cik"]))
    return 0


def read_prices(today: date) -> tuple[dict[int, dict], str | None]:
    """Price measures by company, and the latest trading day in the file. Nothing if the file is missing or old."""
    if not PRICES.exists():
        return {}, None
    num = lambda v: float(v) if v else None  # noqa: E731
    rows = list(csv.DictReader(PRICES.open(encoding="utf-8")))
    through = max((r["through"] for r in rows), default=None)
    if not through or (today - date.fromisoformat(through)).days > PRICE_MAX_AGE:
        return {}, None
    return {int(r["cik"]): dict(m12=num(r["m12"]), vol=num(r["vol"]), dd=num(r["dd"])) for r in rows
            if (today - date.fromisoformat(r["through"])).days <= PRICE_STALE + PRICE_MAX_AGE}, through


# ------------------------------------------------------------- fund marks
_STOP = re.compile(r"\b(INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|PLC|LP|LLC|LLP|NV|SA|AG|THE|HOLDINGS?|HLDGS?|HLDG|GROUP|GRP|NEW|DE|DEL|NEV|NY|MD|\d+)\b")


def plain_name(s: str) -> str:
    s = re.sub(r"/[A-Z]{2,3}/?|\\[A-Z]{2,3}\\?", " ", s.upper())
    s = re.sub(r"[^A-Z0-9 ]", " ", s.replace("&", " AND ").replace("'", ""))
    return " ".join(_STOP.sub(" ", s).split())


def treasury_curve() -> dict[int, tuple[float, float, float]]:
    """Month-end Treasury yields for 3 months, 2 years and 10 years, from the FRED files the daily run keeps."""
    def load(name):
        out = {}
        for r in csv.DictReader((QUANT / f"data/fred_{name}.csv").open(encoding="utf-8")):
            try:
                out[int(r["date"][:4]) * 100 + int(r["date"][5:7])] = float(r[name])  # the last day of the month wins
            except (ValueError, KeyError):
                pass
        return out
    t10, s2, s3 = load("DGS10"), load("T10Y2Y"), load("T10Y3M")
    return {ym: (t10[ym] - s3[ym], t10[ym] - s2[ym], t10[ym]) for ym in t10 if ym in s2 and ym in s3}


def treasury(curve: dict, ym: int, years: float) -> float:
    c = curve.get(ym) or curve[max(k for k in curve if k <= ym)]
    if years <= 0.25:
        return c[0]
    if years <= 2:
        return c[0] + (c[1] - c[0]) * (years - 0.25) / 1.75
    return c[1] + (c[2] - c[1]) * (min(years, 10) - 2) / 8


def nport_date(s: str) -> date | None:
    s = (s or "").strip().split(" ")[0].split("T")[0]
    for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%Y%m%d", "%m/%d/%Y"):
        try:
            return time.strptime(s, fmt) and date(*time.strptime(s, fmt)[:3])
        except ValueError:
            pass
    return None


def nport_table(z: zipfile.ZipFile, stem: str):
    """Rows of one tab-separated table in an N-PORT data-set file; the header comes first, upper-cased."""
    member = next(m for m in z.namelist() if m.upper().split("/")[-1].startswith(stem) and m.lower().endswith((".tsv", ".txt")))
    with z.open(member) as f:
        r = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"), delimiter="\t", quoting=csv.QUOTE_NONE)
        yield [h.strip().upper() for h in next(r)]
        yield from r


def nport_holdings(path: Path, names: dict[str, int], curve: dict) -> list[tuple]:
    """(cik, report month, fund report, face, price per 100, spread or None, in default) for each bond or loan of a covered company.

    Price is the fund's value over the face amount. Spread is the yield that price implies less the Treasury
    yield for the same term (3-month bills for floating-rate debt), which takes the interest-rate effect out."""
    num = lambda v: float(v) if v not in ("", None, "N/A") else None  # noqa: E731
    with zipfile.ZipFile(path) as z:
        it = nport_table(z, "SUBMISSION"); h = next(it); ia, ir = h.index("ACCESSION_NUMBER"), h.index("REPORT_DATE")
        sub = {r[ia]: d for r in it if (d := nport_date(r[ir]))}
        it = nport_table(z, "FUND_REPORTED_HOLDING"); h = next(it)
        g = {k: h.index(k) for k in ("ACCESSION_NUMBER", "HOLDING_ID", "ISSUER_NAME", "BALANCE", "UNIT", "CURRENCY_CODE", "CURRENCY_VALUE", "ASSET_CAT", "ISSUER_TYPE")}
        hold = {}
        for r in it:
            if len(r) < len(h):
                continue
            cat = r[g["ASSET_CAT"]]
            if cat not in ("DBT", "LON") or (cat == "DBT" and r[g["ISSUER_TYPE"]] != "CORP") or r[g["UNIT"]] != "PA" or r[g["CURRENCY_CODE"]] != "USD":
                continue
            c, d = names.get(plain_name(r[g["ISSUER_NAME"]])), sub.get(r[g["ACCESSION_NUMBER"]])
            if c is None or d is None:
                continue
            try:
                face, value = num(r[g["BALANCE"]]), num(r[g["CURRENCY_VALUE"]])
            except ValueError:
                continue
            if not face or value is None or face < 1000 or value < 0 or 100 * value / face > 130:  # over 130: a convertible trading on the stock, or a unit error
                continue
            hold[r[g["HOLDING_ID"]]] = [c, d, r[g["ACCESSION_NUMBER"]], face, 100 * value / face, None, 0]
        it = nport_table(z, "DEBT_SECURITY"); h = next(it)
        ih, idf, im, ik, irt = (h.index(k) for k in ("HOLDING_ID", "IS_DEFAULT", "MATURITY_DATE", "COUPON_TYPE", "ANNUALIZED_RATE"))
        for r in it:
            x = hold.get(r[ih])
            if not x:
                continue
            x[6] = int(r[idf].strip().upper() == "Y")
            kind, mat = r[ik].strip().lower(), nport_date(r[im])
            try:
                rate = num(r[irt])
            except ValueError:
                rate = None
            if mat and rate is not None and 0 <= rate < 40 and kind in ("fixed", "floating", "variable") and x[4] > 0.5:
                years = min(max((mat - x[1]).days / 365.25, 1.0), 30.0)
                implied = 100 * (rate + (100 - x[4]) / years) / ((100 + x[4]) / 2)
                x[5] = max(-5.0, min(60.0, implied - treasury(curve, x[1].year * 100 + x[1].month, years if kind == "fixed" else 0.25)))
        try:  # a convertible trades on the stock, so its spread says nothing about credit
            it = nport_table(z, "CONVERTIBLE_SECURITY_CURRENCY"); h = next(it); ih = h.index("HOLDING_ID")
            for r in it:
                if r[ih] in hold:
                    hold[r[ih]][5] = None
        except (StopIteration, ValueError):
            pass
    return [tuple(x) for x in hold.values()]


def update_marks(src: Path, today: date, files: int = 2) -> int:
    """Write what funds say each covered company's bonds and loans are worth, from the SEC's newest N-PORT data sets."""
    csv.field_size_limit(10**9)
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        print("::error::SEC_USER_AGENT is not set")
        return 1
    by_name = defaultdict(set)
    for j in load_companies(src, today).values():
        if len(plain_name(j["name"])) >= 4:
            by_name[plain_name(j["name"])].add(j["cik"])
    names = {n: next(iter(c)) for n, c in by_name.items() if len(c) == 1}  # a name two companies share matches neither

    def get(url, to=None):
        for attempt in range(5):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua}), timeout=300) as r:
                    if to is None:
                        return r.read()
                    with to.open("wb") as f:
                        while chunk := r.read(1 << 22):
                            f.write(chunk)
                    return b""
            except Exception as e:  # noqa: BLE001
                print("retry", type(e).__name__, flush=True)
                time.sleep(5 * (attempt + 1))
        raise RuntimeError(f"no answer from {url}")

    page = get(NPORT_PAGE).decode("utf-8", "replace")
    found = sorted({(q, h if h.startswith("http") else "https://www.sec.gov" + h) for h, q in re.findall(r'href="([^"]*?(\d{4}q\d)_nport\.zip)"', page)})[-files:]
    if not found:
        print("::warning::No N-PORT data sets listed. Keeping the old marks file.")
        return 1
    curve, rows = treasury_curve(), []
    for q, url in found:
        tmp = Path(tempfile.gettempdir()) / f"{q}_nport.zip"
        get(url, tmp)
        got = nport_holdings(tmp, names, curve)
        tmp.unlink()
        print(f"{q}: {len(got):,} holdings of {len({x[0] for x in got}):,} covered companies", flush=True)
        rows += got
    by = defaultdict(list)
    for x in rows:
        by[x[0]].append(x)
    out = []
    for c, xs in sorted(by.items()):
        last = max(x[1] for x in xs)
        keep_from = last.year * 12 + last.month - (MARK_WINDOW - 1)
        xs = [x for x in xs if x[1].year * 12 + x[1].month >= keep_from]
        if len(xs) < MARK_MIN or (today - last).days > MARK_MAX_AGE:
            continue
        px, sp = sorted(x[4] for x in xs), sorted(x[5] for x in xs if x[5] is not None)
        out.append([c, last.isoformat(), len(xs), len({x[2] for x in xs}), round(sum(x[3] for x in xs)), round(px[len(px) // 2], 1), round(px[0], 1),
                    round(sp[len(sp) // 2], 1) if sp else "", sum(x[6] for x in xs)])
    print(f"{len(out):,} companies with fund marks, newest report {max((r[1] for r in out), default=None)}")
    if len(out) < 300:
        print("::warning::Too few marks. Keeping the old marks file.")
        return 1
    with MARKS.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(MARK_FIELDS)
        w.writerows(out)
    return 0


def read_marks(today: date) -> dict[int, dict]:
    if not MARKS.exists():
        return {}
    out = {}
    for r in csv.DictReader(MARKS.open(encoding="utf-8")):
        if (today - date.fromisoformat(r["asof"])).days <= MARK_MAX_AGE:
            out[int(r["cik"])] = dict(asOf=r["asof"], mark=float(r["mark"]), low=float(r["low"]), spread=float(r["spread"]) if r["spread"] else None,
                                      funds=int(r["funds"]), holdings=int(r["holdings"]), faceM=round(float(r["face"]) / 1e6, 1), defaulted=int(r["defaulted"]))
    return out


# ------------------------------------------------------------ phase and rank
def dated(companies: dict[int, dict]) -> dict[int, dict[str, list[tuple[str, dict | None]]]]:
    """cik -> signal -> [(filed, evidence)]"""
    ev: dict = defaultdict(lambda: defaultdict(dict))
    notes = reviewed()
    for e in read_events():
        if usable(e, notes):
            ev[int(e["cik"])][e["signal"]].setdefault(e["filed"], e)
    for p in COURT:
        for r in csv.DictReader(p.open(encoding="utf-8")):
            if r["registrant_is_debtor"] == "True":
                ev[int(r["cik"])]["court"].setdefault(r["filing_date"], dict(form="8-K", url=r.get("filing_url", ""), sentence=""))
    for c, j in companies.items():
        for form, filed, _rp, items, acc in j["rows"]:
            its, k = set(items.split(",")), None
            if form == "8-K":
                for i, name in ITEMS.items():
                    if i in its and not (i == "3.01" and {"2.01", "5.01"} & its):
                        ev[c][name].setdefault(filed, None)
            elif form in ("NT 10-K", "NT 10-Q"):
                k = "nt"
            elif form in ("424B5", "424B3"):
                k = "atm"
            elif form in ("SC 13D", "SCHEDULE 13D"):
                k = "s13d"
            elif form in ("10-K/A", "10-Q/A"):
                k = "amend"
            elif form == "T-3":
                ev[c]["t3"].setdefault(filed, dict(form="T-3", sentence="", url=f"https://www.sec.gov/Archives/edgar/data/{c}/{acc.replace('-', '')}/"))
            if k:
                ev[c][k].setdefault(filed, None)
    return ev


def within(e: dict, signals, day: date, days: int) -> list[tuple[str, str]]:
    """(filed, signal) inside the window, newest first."""
    lo, hi = (day - timedelta(days=days)).isoformat(), day.isoformat()
    return sorted(((d, k) for k in signals for d in e.get(k, ()) if lo < d <= hi), reverse=True)


def phase_of(r: dict, e: dict, day: date) -> tuple[int, tuple[str, str] | None]:
    for ph, signals, days in ((4, ("court",), COURT_LOOK), (3, RESTRUCTURING, LOOK), (2, DISTRESSED, LOOK)):
        hit = within(e, signals, day, days)
        if hit:  # show an 8-K where there is one: a 10-Q often only repeats the history
            return ph, next((h for h in hit if (e[h[1]][h[0]] or {}).get("form", "").startswith("8-K")), hit[0])
    weak = (r["cov"] is not None and r["cov"] < 1) or (r["lev"] is not None and r["lev"] > 6)
    return int(weak and (r["debt_a"] or 0) >= 0.10), None


def pct_rank(rows: dict[int, dict], k: str) -> dict[int, float]:
    """pandas rank(pct=True): average rank on ties, blanks left out."""
    xs = sorted((r[k], c) for c, r in rows.items() if r[k] is not None)
    out, i = {}, 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[j + 1][0] == xs[i][0]:
            j += 1
        for n in range(i, j + 1):
            out[xs[n][1]] = ((i + j) / 2 + 1) / len(xs)
        i = j + 1
    return out


def predict(move: dict, x: list[float | None]) -> float:
    s = move["base"]
    for tree in move["trees"]:
        n = tree[0]
        while not n[0]:
            v = x[n[1]]
            n = tree[n[4] if (n[3] if v is None else v <= n[2]) else n[5]]
        s += n[1]
    return s


def rank(rows: dict[int, dict], ev: dict, day: date, models: dict) -> dict[int, dict]:
    F = models["features"]
    P = {k: pct_rank(rows, k) for k, kind, _ in F if kind == "rank"}
    out, groups = {}, defaultdict(list)
    for c, r in rows.items():
        e = ev.get(c, {})
        ph, why = phase_of(r, e, day)
        counts = {k[2:]: len(within(e, (k[2:],), day, COUNT_LOOK)) for k, kind, _ in F if kind == "count"}
        out[c] = dict(phase=ph, why=why, counts=counts, rank=None, of=None)
        if ph < 4:
            x = [(P[k][c] * sign if c in P[k] else None) if kind == "rank" else math.log1p(counts[k[2:]]) for k, kind, sign in F]
            groups[ph].append((-predict(models["moves"][str(ph)], x), c))
        else:
            groups[ph].append((0, c))
    for ph, g in groups.items():
        for n, (_, c) in enumerate(sorted(g), 1):
            out[c]["of"] = len(g)
            if ph < 4:
                out[c]["rank"] = n
    return out


def score(src: Path, today: date, through: str, limit: int = 0) -> dict:
    models = json.loads(MODELS.read_text())
    companies = load_companies(src, today)
    print(f"{len(companies):,} covered companies with a recent report", flush=True)
    jobs = [(src, j, today) for j in list(companies.values())[: limit or None]]
    now, before = {}, {}
    with Pool() as pool:
        for c, a, b in pool.imap_unordered(features, jobs, 16):
            if a:
                now[c] = a
            if b:
                before[c] = b
    ev = dated(companies)
    last_q = quarter_ends(today)[1]
    prices, prices_through = read_prices(today)
    for c, r in now.items():
        r.update(prices.get(c) or dict(m12=None, vol=None, dd=None))
    print(f"{sum(c in prices for c in now):,} of {len(now):,} ranked with a stock price (through {prices_through})", flush=True)
    R = rank(now, ev, today, models)
    marks = read_marks(today)
    print(f"{sum(c in marks for c in now):,} with fund marks on their debt (shown, not ranked on)", flush=True)
    rnd = lambda v, n: None if v is None or not math.isfinite(v) else round(v, n)  # noqa: E731
    out = []
    for c, r in now.items():
        j, x = companies[c], R[c]
        why = ev[c][x["why"][1]][x["why"][0]] if x["why"] else None
        row = dict(cik=c, name=j["name"], tickers=j["tickers"], sic=str(j["sic"]), sicName=j["desc"], phase=x["phase"], rank=x["rank"],
                   was=phase_of(before[c], ev.get(c, {}), last_q)[0] if c in before else None,
                   cov=rnd(r["cov"], 2), lev=rnd(r["lev"], 1), z=rnd(r["z"], 2), runway=rnd(r["runway"], 1),
                   debtM=rnd(r["debt"] / 1e6, 1) if r["debt"] is not None and r["debt"] < MAX_DEBT_USD else None, reported=r["reported"],
                   signals={k: n for k, n in x["counts"].items() if n})
        if r["m12"] is not None:
            row["chg12"] = rnd(100 * r["m12"], 0)  # stock price change over 12 months, percent
        if c in marks:
            row["marks"] = marks[c]  # what funds value the debt at: shown on the page, not used in the rank
        if x["phase"] == 2 and not within(ev[c], ("gc",), today, LOOK):
            row["reliefOnly"] = True  # covenant relief halves the odds of a restructuring, so say so
        if why:
            row["why"] = dict(signal=x["why"][1], filed=x["why"][0], form=why["form"], url=why["url"], text=why["sentence"])
        out.append(row)
    out.sort(key=lambda r: (-r["phase"], r["rank"] or 0, r["name"]))
    counts = Counter(r["phase"] for r in out)
    return dict(asOf=today.isoformat(), eventsThrough=through, pricesThrough=prices_through, priced=sum(c in prices for c in now),
                prevQuarterEnd=last_q.isoformat(), counts=[counts[i] for i in range(5)],
                tests=[{k: v for k, v in models["moves"][str(i)].items() if k not in ("trees", "base")} for i in range(4)], companies=out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("step", choices=["events", "prices", "marks", "score"])
    ap.add_argument("--cache-dir", type=Path, default=QUANT / ".cache/sec")
    ap.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    ap.add_argument("--events-through", help="only for the first run, before the output exists")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    if a.step == "events":
        return update_events(a.cache_dir, a.as_of)
    if a.step == "prices":
        return update_prices(a.cache_dir, a.as_of, a.limit)
    if a.step == "marks":
        return update_marks(a.cache_dir, a.as_of)
    old = json.loads(a.out.read_text()) if a.out.exists() else {}
    d = score(a.cache_dir, a.as_of, a.events_through or old["eventsThrough"], a.limit)
    print("healthy, strained, distressed, restructuring, court:", d["counts"])
    if not a.limit and old.get("counts") and sum(d["counts"]) < 0.7 * sum(old["counts"]):
        print("::error::30% fewer companies than last time. Keeping the old file.")
        return 1
    a.out.write_text(json.dumps(d, separators=(",", ":")) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
