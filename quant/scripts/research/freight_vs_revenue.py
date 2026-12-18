#!/usr/bin/env python3
"""
Freight data vs. company revenue: lead, coincident or lagging?

Question (Zac, Dec 18 2026): does commercial freight activity tell us anything
about Home Depot / Lowe's / CAT / Deere / GM results before the 10-Q, and is it
a leading, coincident or lagging signal?

Method
------
1. Revenue: SEC XBRL companyfacts (data.sec.gov). Quarterly facts (80-100 day
   duration) across the common revenue tags; Q4 is derived as fiscal year
   minus the three reported quarters inside it. Latest-filed value wins.
2. Freight + housing: monthly FRED series (truck tonnage, Cass shipments,
   rail carloads, BTS freight TSI, housing starts, building permits).
3. Alignment: each company quarter uses ITS OWN fiscal window (HD's quarter
   ends late Apr/Jul/Oct/Jan, Deere's fiscal year ends Oct). The freight value
   for a quarter is the mean YoY % change over the calendar months that fall
   inside that window, shifted by k quarters (k>0 = freight measured k
   quarters EARLIER, i.e. freight leads revenue).
4. Two tests per (company, series, lag):
   - level:  corr(revenue YoY, freight YoY)
   - accel:  corr(change in revenue YoY, change in freight YoY)  <- the
     stricter test; strips the shared trend that makes everything correlate.
   Run on 2011+ with the COVID base-effect quarters (2020Q2-2021Q2 period ends)
   excluded, and again with them included as a robustness line.
5. Out-of-sample check for the best lag: fit revenue YoY ~ freight YoY on
   quarters ending before 2019, score on quarters ending 2022+; report the
   share of quarters where the sign of the revenue-YoY change is called right.

Timing note: a quarter's last freight print lands ~3-4 weeks after month end;
10-Qs land ~4-6 weeks after quarter end. So a lag-0 (coincident) signal is
still a pre-print nowcast.

Outputs: quant/research/freight_vs_revenue.md and freight_vs_revenue.csv.
Env: FRED_API_KEY, SEC_USER_AGENT.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from datetime import date, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

COMPANIES = {
    "HD": {"cik": 354950, "name": "Home Depot"},
    "LOW": {"cik": 60667, "name": "Lowe's"},
    "CAT": {"cik": 18230, "name": "Caterpillar"},
    "DE": {"cik": 315189, "name": "Deere"},
    "GM": {"cik": 1467858, "name": "General Motors"},
}

REVENUE_TAGS = [
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "SalesRevenueNet",
    "SalesRevenueGoodsNet",
]

SERIES = {
    "TRUCKD11": "ATA truck tonnage index (SA)",
    "FRGSHPUSM649NCIS": "Cass Freight Index: shipments",
    "RAILFRTCARLOADSD11": "Rail freight carloads",
    "TSIFRGHT": "BTS Freight Transportation Services Index",
    "HOUST": "Housing starts",
    "PERMIT": "Building permits",
}

LAGS = [-2, -1, 0, 1, 2]
START_YEAR = 2011
COVID_ENDS = (pd.Timestamp("2020-03-15"), pd.Timestamp("2021-07-15"))


# ---------------------------------------------------------------- fetching
def _get_json(url: str, headers: dict, retries: int = 3) -> dict:
    last = None
    for a in range(retries):
        try:
            with urlopen(Request(url, headers=headers), timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError) as e:
            last = e
            time.sleep(2 ** a)
    raise RuntimeError(f"fetch failed: {url.split('?')[0]}: {last}")


def fetch_fred(series_id: str, key: str) -> pd.Series:
    q = urlencode({"series_id": series_id, "api_key": key, "file_type": "json",
                   "observation_start": "2008-01-01"})
    data = _get_json(f"https://api.stlouisfed.org/fred/series/observations?{q}",
                     {"User-Agent": "fulcrum-memo-research/1.0"})
    rows = [(r["date"], r["value"]) for r in data.get("observations", []) if r["value"] not in (".", "")]
    s = pd.Series({pd.Timestamp(d): float(v) for d, v in rows}).sort_index()
    # monthly mean (a few series are weekly/daily on FRED)
    return s.resample("MS").mean().dropna()


def fetch_companyfacts(cik: int, ua: str) -> dict:
    return _get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json",
                     {"User-Agent": ua, "Accept-Encoding": "identity"})


# ------------------------------------------------------- revenue quarters
def quarterly_revenue(facts: dict) -> pd.DataFrame:
    """Return DataFrame[start, end, revenue] of fiscal quarters."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    recs = []
    for tag in REVENUE_TAGS:
        for unit, arr in gaap.get(tag, {}).get("units", {}).items():
            if unit != "USD":
                continue
            for f in arr:
                if "start" not in f or f.get("form") not in ("10-Q", "10-K", "10-Q/A", "10-K/A"):
                    continue
                recs.append({"start": pd.Timestamp(f["start"]), "end": pd.Timestamp(f["end"]),
                             "val": float(f["val"]), "filed": f.get("filed", ""), "tag": tag})
    if not recs:
        return pd.DataFrame(columns=["start", "end", "revenue"])
    df = pd.DataFrame(recs)
    df["days"] = (df["end"] - df["start"]).dt.days
    # latest-filed wins per exact period; prefer earlier tag in list on ties
    df["tag_rank"] = df["tag"].map({t: i for i, t in enumerate(REVENUE_TAGS)})
    df = df.sort_values(["filed", "tag_rank"], ascending=[True, False])
    df = df.drop_duplicates(["start", "end"], keep="last")

    q = df[(df["days"] >= 80) & (df["days"] <= 100)][["start", "end", "val"]].copy()
    fy = df[(df["days"] >= 350) & (df["days"] <= 380)]
    derived = []
    for _, y in fy.iterrows():
        inside = q[(q["start"] >= y["start"] - pd.Timedelta(days=3)) & (q["end"] <= y["end"] + pd.Timedelta(days=3))]
        if len(inside) == 3 and not (inside["end"] >= y["end"] - pd.Timedelta(days=3)).any():
            q4_start = inside["end"].max() + pd.Timedelta(days=1)
            derived.append({"start": q4_start, "end": y["end"], "val": y["val"] - inside["val"].sum()})
    if derived:
        q = pd.concat([q, pd.DataFrame(derived)], ignore_index=True)
    q = q.drop_duplicates(["end"], keep="first").sort_values("end").reset_index(drop=True)
    q = q.rename(columns={"val": "revenue"})
    # YoY: match the quarter ending ~1 year earlier
    prev = q.set_index("end")["revenue"]
    def yoy(row):
        target = row["end"] - pd.Timedelta(days=364)
        cands = prev[(prev.index >= target - pd.Timedelta(days=12)) & (prev.index <= target + pd.Timedelta(days=12))]
        if cands.empty or cands.iloc[0] <= 0:
            return np.nan
        return (row["revenue"] / cands.iloc[0] - 1) * 100
    q["rev_yoy"] = q.apply(yoy, axis=1)
    return q


# ---------------------------------------------------------- alignment
def window_value(yoy: pd.Series, start: pd.Timestamp, end: pd.Timestamp, lag_q: int) -> float:
    shift = pd.DateOffset(months=3 * lag_q)
    s, e = start - shift, end - shift
    months = yoy[(yoy.index >= pd.Timestamp(s.year, s.month, 1)) & (yoy.index <= e)]
    # require at least 2 of the ~3 months to be present
    return float(months.mean()) if len(months.dropna()) >= 2 else np.nan


def corr(a: pd.Series, b: pd.Series) -> tuple[float, int]:
    m = a.notna() & b.notna()
    n = int(m.sum())
    if n < 12:
        return (np.nan, n)
    return (float(np.corrcoef(a[m], b[m])[0, 1]), n)


def t_stat(r: float, n: int) -> float:
    if not np.isfinite(r) or n < 4 or abs(r) >= 1:
        return np.nan
    return r * math.sqrt((n - 2) / (1 - r * r))


def analyse(revq: dict[str, pd.DataFrame], series: dict[str, pd.Series]) -> pd.DataFrame:
    rows = []
    for tkr, q in revq.items():
        q = q[q["end"].dt.year >= START_YEAR].copy()
        for sid, lvl in series.items():
            yoy = (lvl / lvl.shift(12) - 1) * 100
            for lag in LAGS:
                fv = q.apply(lambda r: window_value(yoy, r["start"], r["end"], lag), axis=1)
                d = pd.DataFrame({"end": q["end"].values, "rev": q["rev_yoy"].values, "fr": fv.values})
                d["drev"], d["dfr"] = d["rev"].diff(), d["fr"].diff()
                covid = (d["end"] >= COVID_ENDS[0]) & (d["end"] <= COVID_ENDS[1])
                # a change whose prior quarter was a COVID quarter is contaminated too
                covid_acc = covid | covid.shift(1, fill_value=False)
                for label, sub, sub_acc in (("ex_covid", d[~covid], d[~covid_acc]), ("all", d, d)):
                    r_lvl, n_lvl = corr(sub["rev"], sub["fr"])
                    r_acc, n_acc = corr(sub_acc["drev"], sub_acc["dfr"])
                    rows.append({"ticker": tkr, "series": sid, "lag_q": lag, "sample": label,
                                 "r_level": r_lvl, "n_level": n_lvl, "t_level": t_stat(r_lvl, n_lvl),
                                 "r_accel": r_acc, "n_accel": n_acc, "t_accel": t_stat(r_acc, n_acc)})
    return pd.DataFrame(rows)


def oos_check(q: pd.DataFrame, lvl: pd.Series, lag: int) -> dict:
    yoy = (lvl / lvl.shift(12) - 1) * 100
    q = q[q["end"].dt.year >= START_YEAR].copy()
    q["fr"] = q.apply(lambda r: window_value(yoy, r["start"], r["end"], lag), axis=1)
    q = q.dropna(subset=["rev_yoy", "fr"]).reset_index(drop=True)
    train = q[q["end"] < "2019-01-01"]
    test = q[q["end"] >= "2022-01-01"].copy()
    if len(train) < 12 or len(test) < 6:
        return {"n_test": len(test), "hit_rate": np.nan, "beta": np.nan}
    beta, alpha = np.polyfit(train["fr"], train["rev_yoy"], 1)
    test["pred"] = alpha + beta * test["fr"]
    # direction of change vs prior quarter's ACTUAL rev YoY
    prior = q.set_index("end")["rev_yoy"].shift(1).reindex(test["end"]).values
    actual_dir = np.sign(test["rev_yoy"].values - prior)
    pred_dir = np.sign(test["pred"].values - prior)
    ok = ~np.isnan(prior)
    hit = float((actual_dir[ok] == pred_dir[ok]).mean()) if ok.any() else np.nan
    return {"n_test": int(ok.sum()), "hit_rate": hit, "beta": float(beta)}


# ------------------------------------------------------------- report
def lag_word(lag: int) -> str:
    return {0: "coincident"}.get(lag, f"freight leads {lag}Q" if lag > 0 else f"freight lags {-lag}Q")


def render(res: pd.DataFrame, revq: dict, series: dict, oos: list[dict], missing: list[str]) -> str:
    L = ["# Freight data vs. company revenue: lead, coincident or lagging?", "",
         f"_Generated {date.today().isoformat()} by `quant/scripts/research/freight_vs_revenue.py`._", "",
         "Revenue: SEC XBRL quarterly facts (Q4 derived from fiscal year). Freight and housing: monthly FRED series, "
         "YoY %, averaged over each company's own fiscal quarter, shifted by the lag. Sample: quarters ending "
         f"{START_YEAR}+, COVID base-effect quarters (period ends Mar 2020 to Jul 2021) excluded unless noted.", "",
         "**Two tests.** *Level* correlates revenue YoY with freight YoY; it is flattered by shared trends. "
         "*Accel* correlates the quarter-to-quarter change in each YoY; that is the test that matters for "
         "calling a beat or a slowdown. |t| ≥ 2 is roughly significant, but with ~50 quarters and 6 series x 5 lags "
         "per company, expect a few false positives by chance.", ""]
    if missing:
        L += [f"Series that failed to load: {', '.join(missing)}.", ""]
    L += ["## Coverage", "", "| Ticker | Quarters | First | Last |", "|---|---|---|---|"]
    for t, q in revq.items():
        qq = q.dropna(subset=["rev_yoy"])
        qq = qq[qq["end"].dt.year >= START_YEAR]
        if len(qq):
            L.append(f"| {t} | {len(qq)} | {qq['end'].min().date()} | {qq['end'].max().date()} |")
        else:
            L.append(f"| {t} | 0 | - | - |")
    ex = res[res["sample"] == "ex_covid"]
    L += ["", "## Best lag per company and series (accel test, ex-COVID)", "",
          "| Ticker | Series | Best lag | r accel | t | r level | n |", "|---|---|---|---|---|---|---|"]
    for t in revq:
        for sid in series:
            sub = ex[(ex.ticker == t) & (ex.series == sid)].dropna(subset=["r_accel"])
            if sub.empty:
                continue
            b = sub.loc[sub["r_accel"].abs().idxmax()]
            flag = " **" if abs(b.t_accel) >= 2 else ""
            L.append(f"| {t} | {sid} | {lag_word(int(b.lag_q))} | {b.r_accel:+.2f}{flag} | {b.t_accel:+.1f} | "
                     f"{b.r_level:+.2f} | {int(b.n_accel)} |")
    L += ["", "## Full lag profile (accel r, ex-COVID)", "",
          "Columns run from freight lagging 2 quarters to freight leading 2 quarters.", "",
          "| Ticker | Series | " + " | ".join(lag_word(l) for l in LAGS) + " |",
          "|---|---|" + "---|" * len(LAGS)]
    for t in revq:
        for sid in series:
            sub = ex[(ex.ticker == t) & (ex.series == sid)].set_index("lag_q")
            if sub.empty:
                continue
            cells = [f"{sub.loc[l,'r_accel']:+.2f}" if l in sub.index and np.isfinite(sub.loc[l, 'r_accel']) else "-" for l in LAGS]
            L.append(f"| {t} | {sid} | " + " | ".join(cells) + " |")
    L += ["", "## Out-of-sample direction check", "",
          "For each ticker's strongest *leading-or-coincident* freight series (lag 0..+2, accel test), fit on quarters "
          "ending before 2019 and score 2022+ quarters: did the model call whether revenue growth sped up or slowed "
          "down vs. the prior quarter? 50% is a coin flip.", "",
          "| Ticker | Series | Lag | Test quarters | Direction hit rate |", "|---|---|---|---|---|"]
    for o in oos:
        hr = "-" if not np.isfinite(o["hit_rate"]) else f"{o['hit_rate']*100:.0f}%"
        L.append(f"| {o['ticker']} | {o['series']} | {lag_word(o['lag'])} | {o['n_test']} | {hr} |")
    L += ["", "## Robustness: COVID quarters included (accel r at lag 0)", "",
          "| Ticker | " + " | ".join(series) + " |", "|---|" + "---|" * len(series)]
    allq = res[(res["sample"] == "all") & (res["lag_q"] == 0)]
    for t in revq:
        cells = []
        for sid in series:
            v = allq[(allq.ticker == t) & (allq.series == sid)]["r_accel"]
            cells.append(f"{v.iloc[0]:+.2f}" if len(v) and np.isfinite(v.iloc[0]) else "-")
        L.append(f"| {t} | " + " | ".join(cells) + " |")
    L += ["", "## Series", ""] + [f"- `{k}`: {v}" for k, v in SERIES.items()]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-md", default="quant/research/freight_vs_revenue.md")
    ap.add_argument("--out-csv", default="quant/research/freight_vs_revenue.csv")
    ap.add_argument("--cache", default="quant/.cache/freight_test")
    args = ap.parse_args()
    key, ua = os.environ.get("FRED_API_KEY", ""), os.environ.get("SEC_USER_AGENT", "")
    if not key or not ua:
        print("FRED_API_KEY and SEC_USER_AGENT are required", file=sys.stderr)
        return 2
    cache = Path(args.cache); cache.mkdir(parents=True, exist_ok=True)

    series, missing = {}, []
    for sid in SERIES:
        try:
            s = fetch_fred(sid, key)
            s.to_csv(cache / f"{sid}.csv")
            series[sid] = s
            print(f"FRED {sid}: {len(s)} months, last {s.index.max().date()}")
        except Exception as e:  # keep going; report the gap
            print(f"FRED {sid} failed: {e}")
            missing.append(sid)

    revq = {}
    for t, meta in COMPANIES.items():
        facts = fetch_companyfacts(meta["cik"], ua)
        q = quarterly_revenue(facts)
        q.to_csv(cache / f"rev_{t}.csv", index=False)
        revq[t] = q
        print(f"SEC {t}: {q['rev_yoy'].notna().sum()} quarters with YoY, last {q['end'].max().date() if len(q) else '-'}")
        time.sleep(0.3)

    res = analyse(revq, series)
    oos = []
    ex = res[(res["sample"] == "ex_covid") & (res["lag_q"] >= 0)].dropna(subset=["r_accel"])
    for t in revq:
        sub = ex[ex.ticker == t]
        if sub.empty:
            continue
        b = sub.loc[sub["r_accel"].abs().idxmax()]
        o = oos_check(revq[t], series[b.series], int(b.lag_q))
        oos.append({"ticker": t, "series": b.series, "lag": int(b.lag_q), **o})

    Path(args.out_md).parent.mkdir(parents=True, exist_ok=True)
    res.to_csv(args.out_csv, index=False, float_format="%.4f")
    Path(args.out_md).write_text(render(res, revq, series, oos, missing))
    print(Path(args.out_md).read_text()[:6000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
