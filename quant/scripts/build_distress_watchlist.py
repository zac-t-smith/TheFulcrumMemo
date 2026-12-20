"""
build_distress_watchlist.py — Distress Radar, live edition
===========================================================

Turns the backtested Distress Radar into a current watchlist for the site.

Score: the plain average of three within-date percentile ranks, which the
Phase 4 backtest picked as the best model on 12-month lift
(quant/research/distress_backtest.md, "Combined score — fair v4
comparison"):
    Altman Z'' (lower = riskier), EBIT / interest (lower = riskier),
    net debt / EBITDA (higher = riskier).
No fitting, so nothing here can be tuned to the answer.

Point in time, exactly like the backtest panel: every fact must have been
FILED on or before the as-of date. Rows come from build_distress_panel's
compute_row(), so the metric definitions cannot drift from the backtest.

As-of dates: today, plus the last five quarter-ends (used for "new this
quarter" and for checking whether recent filers were flagged in advance).

Filters on top of the backtest panel:
  - v3 SIC rule (financials 6000-6499 and REITs 6798 out)
  - stale filers out: no XBRL filing in the 7 months before the as-of
    date (missed a 10-Q: acquired, deregistered or dark companies)
  - companies already in a case out: an Item 1.03 8-K naming the
    registrant as debtor in the 24 months before the as-of date

Inputs
  quant/.cache/sec/companyfacts.zip, submissions.zip   (fetch_sec_bulk.py)
  quant/research/ch11_recent_classified.csv            (fetch + classify)
  quant/research/distress_backtest.md                  (headline stats)
  quant/research/deeper_signals_clock.json             (filing-clock backtest)

Filing clock (Dec 2026): for each company on today's list, how many of five
balance-sheet flags are on (definitions in distress_clock.py, shared with the
backtest in quant/scripts/research/). The score ranks who is stressed; the
clock marks who looks late-stage.
Output
  src/data/distressRadar.json
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_distress_panel as bdp  # noqa: E402
import distress_clock as dc  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

TOP_SHARE = 0.10           # watchlist = top decile of the combined score
STALE_DAYS = 210           # ~7 months: misses more than one 10-Q = dark, acquired or delisted
IN_CASE_DAYS = 730         # 24 months
LOOKBACK_FLAG_DAYS = 400   # "flagged before filing" window (~13 months)
DEBTOR_CHAPTERS = {"chapter_11", "chapter_15", "chapter_7"}


def load_submissions(path: Path) -> dict[str, dict]:
    """{cik: {sic, name, tickers}} in one pass over submissions.zip."""
    out: dict[str, dict] = {}
    with zipfile.ZipFile(path) as zf:
        for member in zf.namelist():
            if not member.startswith("CIK") or not member.endswith(".json") or "-submissions-" in member:
                continue
            try:
                with zf.open(member) as f:
                    j = json.loads(f.read().decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if j.get("cik") is None:
                continue
            try:
                sic = int(j.get("sic")) if j.get("sic") not in (None, "") else None
            except (TypeError, ValueError):
                sic = None
            out[str(j["cik"]).zfill(10)] = {
                "sic": sic,
                "name": j.get("name") or j.get("entityName") or "",
                "tickers": [t for t in (j.get("tickers") or []) if t],
                "sic_desc": j.get("sicDescription") or "",
            }
    return out


def load_filings(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if str(r.get("registrant_is_debtor", "True")).lower() == "false":
                continue
            r["date"] = date.fromisoformat(r["filing_date"])
            rows.append(r)
    return rows


def backtest_stats(md_path: Path) -> dict:
    """Pull the 'Avg of 3 pctl ranks' row from the backtest report."""
    if not md_path.exists():
        return {}
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("| Avg of 3 pctl ranks"):
            c = [x.strip() for x in line.strip("|").split("|")]
            num = lambda s: float(re.sub(r"[^0-9.]", "", s)) if re.search(r"\d", s) else None
            return {
                "auc_12m": num(c[1]), "lift_12m": num(c[2]), "auc_6m": num(c[3]),
                "lift_6m": num(c[4]), "top_decile_precision_12m_pct": num(c[5]),
                "base_rate_12m_pct": num(c[6]), "source": "quant/research/distress_backtest.md",
            }
    return {}


LATE_FLAGS = 3   # flags on for the "late-stage" marker; the backtest's only clear break
CLOCK_SHORT = {
    "f_runway_lt12": "Under 12 months of cash runway",
    "f_neg_equity": "Negative book equity",
    "f_current_ratio_lt1": "Current ratio below 1",
    "f_revolver_draw": "Revolver up 25%+ in a year",
    "f_cashint": "Cash interest under 75% of expense",
}


def clock_backtest(path: Path) -> dict:
    """Watchlist filing rates for 3+ flags vs fewer, from the research run."""
    if not path.exists():
        return {}
    j = json.loads(path.read_text(encoding="utf-8"))
    rows = [r for r in j.get("rows", []) if r["group"].startswith("Radar watchlist") and r.get("rate12") is not None]
    hi = [r for r in rows if r["clock"] == "3+"]
    lo = [r for r in rows if r["clock"] != "3+"]
    if not hi or not lo:
        return {}
    n_lo = sum(r["n"] for r in lo)
    wavg = lambda key: sum(r[key] * r["n"] for r in lo if r.get(key) is not None) / n_lo
    return {
        "flags": [CLOCK_SHORT[k] for k in dc.CLOCK_FLAGS],
        "lateThreshold": LATE_FLAGS,
        "rate12LatePct": round(hi[0]["rate12"] * 100, 1), "rate12OtherPct": round(wavg("rate12") * 100, 1),
        "rate24LatePct": round(hi[0]["rate24"] * 100, 1) if hi[0].get("rate24") is not None else None,
        "rate24OtherPct": round(wavg("rate24") * 100, 1),
        "nLate": hi[0]["n"], "nOther": n_lo,
        "aucWatchlist": round(j.get("auc_watchlist"), 2) if j.get("auc_watchlist") is not None else None,
        "source": "quant/research/deeper_signals.md",
    }


def finite(v) -> bool:
    return v is not None and not (isinstance(v, float) and (math.isnan(v) or math.isinf(v)))


def pct_ranks(items: list[tuple[str, float]], higher_is_riskier: bool) -> dict[str, float]:
    """Backtest semantics: 0 = calmest, 1 = riskiest, rank-average on ties."""
    xs = sorted(((v if higher_is_riskier else -v), k) for k, v in items)
    n, out, i = len(xs), {}, 0
    while i < n:
        j = i
        while j + 1 < n and xs[j + 1][0] == xs[i][0]:
            j += 1
        p = ((i + j) / 2 + 0.5) / n
        for k in range(i, j + 1):
            out[xs[k][1]] = p
        i = j + 1
    return out


def score_date(rows: dict[str, bdp.PanelRow]) -> dict[str, dict]:
    ra = pct_ranks([(k, r.altman_z_double_prime) for k, r in rows.items() if finite(r.altman_z_double_prime)], False)
    rc = pct_ranks([(k, r.coverage) for k, r in rows.items() if finite(r.coverage)], False)
    rl = pct_ranks([(k, r.net_leverage) for k, r in rows.items() if finite(r.net_leverage)], True)
    scored = {k: (ra[k] + rc[k] + rl[k]) / 3 for k in rows if k in ra and k in rc and k in rl}
    rank = pct_ranks(list(scored.items()), True)
    out = {}
    for k, s in scored.items():
        r = rows[k]
        distressed = finite(r.coverage) and r.coverage < 1.0 and finite(r.runway_months) and r.runway_months < 12.0
        out[k] = {
            "score": s, "pctl": rank[k], "flag": rank[k] >= 1 - TOP_SHARE,
            "altman_pctl": ra[k], "coverage_pctl": rc[k], "leverage_pctl": rl[k],
            "tier": "Distressed" if distressed else ("Stressed" if ra[k] >= 0.95 else None),
        }
    return out


def rnd(v, n=2):
    return round(v, n) if finite(v) else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--cache-dir", default="quant/.cache/sec")
    ap.add_argument("--filings", default="quant/research/ch11_recent_classified.csv")
    ap.add_argument("--backtest-md", default="quant/research/distress_backtest.md")
    ap.add_argument("--clock-json", default="quant/research/deeper_signals_clock.json")
    ap.add_argument("--out", default="src/data/distressRadar.json")
    ap.add_argument("--as-of", default=date.today().isoformat())
    ap.add_argument("--limit", type=int, default=0, help="debug: stop after N CIKs")
    args = ap.parse_args()

    today = date.fromisoformat(args.as_of)
    qends = bdp.quarter_ends(today - timedelta(days=460), today)[-5:]
    as_ofs = sorted(set(qends + [today]))
    print(f"As-of dates: {[d.isoformat() for d in as_ofs]}", flush=True)

    cache = Path(args.cache_dir)
    subs = load_submissions(cache / "submissions.zip")
    print(f"  {len(subs):,} CIKs in submissions", flush=True)
    filings = load_filings(Path(args.filings))
    case_dates: dict[str, list[date]] = defaultdict(list)
    for f in filings:
        case_dates[f["cik"].zfill(10)].append(f["date"])

    rows_by_date: dict[date, dict[str, bdp.PanelRow]] = {d: {} for d in as_ofs}
    clock_today: dict[str, dict] = {}
    last_filed_by: dict[str, list[date]] = {}
    n = 0
    for cik, facts in bdp.iter_companyfacts(cache / "companyfacts.zip"):
        n += 1
        if args.limit and n > args.limit:
            break
        meta = subs.get(cik, {"sic": None, "name": ""})
        if bdp.is_excluded_sic(meta["sic"], "v3"):
            continue
        packed = bdp.prepack_cik_facts(facts)
        if not packed:
            continue
        filed_dates = sorted({f.filed for fs in packed.values() for f in fs})
        for d in as_ofs:
            seen = [x for x in filed_dates if x <= d]
            if not seen or (d - seen[-1]).days > STALE_DAYS:
                continue
            if any(0 <= (d - cd).days <= IN_CASE_DAYS for cd in case_dates.get(cik, [])):
                continue
            row = bdp.compute_row(d, cik, meta["sic"], meta["name"], packed)
            if row is None or row.sic_excluded_new:
                continue
            rows_by_date[d][cik] = row
            if d == today:
                px = dc.pack_extra(facts)
                ratio, _, _ = dc.cash_interest(px, d)
                fl = dc.flags(row, {"cash_int_ratio": ratio}, packed, px, d)
                clock_today[cik] = {
                    "count": dc.clock_count(fl),
                    "on": [k for k in dc.CLOCK_FLAGS if fl.get(k) == 1],
                    "measured": sum(1 for k in dc.CLOCK_FLAGS if fl.get(k) is not None),
                }
        last_filed_by[cik] = filed_dates
        if n % 2000 == 0:
            print(f"    {n:,} CIKs scanned; today rows {len(rows_by_date[today]):,}", flush=True)

    scores = {d: score_date(rows_by_date[d]) for d in as_ofs}
    for d in as_ofs:
        print(f"  {d}: {len(rows_by_date[d]):,} rows, {len(scores[d]):,} scored, "
              f"{sum(v['flag'] for v in scores[d].values())} flagged", flush=True)

    prev_q = max(q for q in qends if q < today) if any(q < today for q in qends) else None
    S = scores[today]
    watch = []
    for cik, s in S.items():
        if not s["flag"]:
            continue
        r = rows_by_date[today][cik]
        meta = subs.get(cik, {})
        watch.append({
            "cik": cik,
            "name": meta.get("name") or r.name,
            "tickers": meta.get("tickers", [])[:3],
            "sector": meta.get("sic_desc", ""),
            "score": rnd(s["score"], 3),
            "pctl": rnd(s["pctl"], 3),
            "tier": s["tier"],
            "new": bool(prev_q and not scores[prev_q].get(cik, {}).get("flag")),
            "altman": rnd(r.altman_z_double_prime),
            "coverage": rnd(r.coverage),
            "netLeverage": rnd(r.net_leverage),
            "runwayMonths": rnd(r.runway_months, 1),
            "totalDebtM": rnd(r.total_debt / 1e6, 0) if finite(r.total_debt) else None,
            "maturities24mM": rnd(((r.maturities_12m or 0) + (r.maturities_13_24m or 0)) / 1e6, 0)
            if finite(r.maturities_12m) or finite(r.maturities_13_24m) else None,
            "lastFiled": max(x for x in last_filed_by[cik] if x <= today).isoformat(),
            "clock": clock_today.get(cik, {}).get("count"),
            "clockFlags": [CLOCK_SHORT[k] for k in clock_today.get(cik, {}).get("on", [])],
            "clockMeasured": clock_today.get(cik, {}).get("measured"),
        })
    watch.sort(key=lambda w: -w["score"])

    # Recent filings, one per company (the first Item 1.03 in the window is the
    # case start; later 8-Ks are amendments or follow-ups). Was the filer on
    # the list at a quarter-end in the ~13 months before?
    first_by_cik: dict[str, dict] = {}
    for f in sorted(filings, key=lambda f: f["date"]):
        if (today - f["date"]).days > 365 or f.get("chapter") not in DEBTOR_CHAPTERS:
            continue
        first_by_cik.setdefault(f["cik"].zfill(10), f)
    recent = []
    for f in sorted(first_by_cik.values(), key=lambda f: f["date"], reverse=True):
        cik = f["cik"].zfill(10)
        prior = [d for d in qends if 0 < (f["date"] - d).days <= LOOKBACK_FLAG_DAYS]
        in_universe = any(cik in scores[d] for d in prior)
        in_panel = any(cik in rows_by_date[d] for d in prior)
        flagged = [d for d in prior if scores[d].get(cik, {}).get("flag")]
        recent.append({
            "date": f["date"].isoformat(),
            "name": re.sub(r"\s*\(CIK \d+\)\s*$", "", f["name"]).strip(),
            "cik": cik,
            "chapter": f["chapter"],
            "url": f.get("filing_url", ""),
            "inUniverse": in_universe,
            "status": "flagged" if flagged else "scored" if in_universe else "missing" if in_panel else "outside",
            "flaggedBefore": bool(flagged),
            "firstFlag": min(flagged).isoformat() if flagged else None,
            "leadMonths": round((f["date"] - min(flagged)).days / 30.4, 1) if flagged else None,
        })

    covered = [r for r in recent if r["inUniverse"]]
    out = {
        "asOf": today.isoformat(),
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "universe": len(rows_by_date[today]),
        "scored": len(S),
        "flagged": len(watch),
        "newThisQuarter": sum(w["new"] for w in watch),
        "prevQuarterEnd": prev_q.isoformat() if prev_q else None,
        "backtest": backtest_stats(Path(args.backtest_md)),
        "clock": clock_backtest(Path(args.clock_json)),
        "lateStage": sum(1 for w in watch if (w["clock"] or 0) >= LATE_FLAGS),
        "liveRecord": {
            "filings12m": len(recent),
            "inUniverse": len(covered),
            "flaggedBefore": sum(r["flaggedBefore"] for r in covered),
        },
        "watchlist": watch,
        "recentFilings": recent,
    }
    Path(args.out).write_text(json.dumps(out, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k not in ("watchlist", "recentFilings")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
