"""
Pilot: is there buying pressure into the tenth straight close at or above $1?

Nasdaq sends a deficiency notice after 30 straight closes under $1, and a company regains
compliance with 10 straight closes at $1 or more. If anyone leans on the close to finish that
streak, day 10 should look different from days 7 to 9: closing at $1 or more too often, closing
near the day's high, on heavier volume, and giving it back the next morning.

Daily prices for every Nasdaq ticker come from Yahoo Finance, with reverse splits undone so the
$1 line is the one that applied on the day. Only summary tables are written (results.md,
results.json); no price data is saved. Runs in GitHub Actions (Yahoo and www.sec.gov refuse
cloud sessions).  `python tenth_close.py selftest` checks the streak logic on made-up prices.
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[3] / "research/tenth_close"
NEAR = (0.80, 1.30)  # yesterday's close must be this near $1 for the day to count


def yahoo(ticker):
    """Daily open, high, low, close, volume as traded (reverse splits undone). None if Yahoo has no such ticker."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}?range=max&interval=1d&events=split"
    for a in range(4):
        try:
            r = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40).read())["chart"]["result"][0]
            q = r["indicators"]["quote"][0]
            d = pd.DataFrame({"ts": r.get("timestamp") or [], "o": q["open"], "h": q["high"], "l": q["low"], "c": q["close"], "v": q["volume"]}).dropna()
            f = np.ones(len(d))
            d["a"] = d.c.values  # split-adjusted close, for returns across a split
            d["rs"] = 0          # 1 on the first day after a reverse split
            for s in ((r.get("events") or {}).get("splits") or {}).values():
                if s.get("numerator") and s.get("denominator"):
                    f[d.ts.values < s["date"]] *= s["numerator"] / s["denominator"]
                    if s["numerator"] < s["denominator"] and (d.ts.values >= s["date"]).any():
                        d.loc[d.index[d.ts.values >= s["date"]][0], "rs"] = 1
            for k in "ohlc":
                d[k] = d[k].values * f
            return d[d.ts >= 1262304000].reset_index(drop=True)  # 2010 on
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return None
            time.sleep(3 * (a + 1))
        except Exception:  # noqa: BLE001
            time.sleep(3 * (a + 1))
    return None


def days(d, tk):
    """One row per day that starts near $1, with where the streak stood coming into it and what the day did."""
    c, o, h, l, v = (d[k].values for k in "cohlv")
    a = d["a"].values if "a" in d else c
    rs = d["rs"].values if "rs" in d else np.zeros(len(c), int)
    n = len(c)
    if n < 60 or c.min() >= 1:
        return None
    ok = c >= 1.0
    under = np.zeros(n, int)   # straight closes under $1, ending today
    streak = np.zeros(n, int)  # straight closes at $1 or more, ending today
    dips = np.zeros(n, int)    # for the placebo: streak after any close under $1
    state = np.zeros(n, int)   # after today's close: 0 no notice, 1 deficient, 2 regained within the last 15 days
    since = np.full(n, -1)
    cur, left, age = 0, 0, 0
    for i in range(n):
        under[i] = 0 if ok[i] else (under[i - 1] + 1 if i else 1)
        streak[i] = (streak[i - 1] + 1 if i else 1) if ok[i] else 0
        if cur == 0 and under[i] >= 30:
            cur, age = 1, 0
        elif cur == 1:
            age += 1
            if streak[i] >= 10:
                cur, left = 2, 15
            elif age > 380 or c[i] > 3:  # delisting clock ran out, or a reverse split moved it far from $1
                cur = 0
        elif cur == 2:
            left -= 1
            if not ok[i] or left <= 0:
                cur = 0
        state[i] = cur
    rv = pd.Series(v).rolling(20).median().shift(1).values
    rows, urows, events = [], [], []
    fwd = lambda i, k: a[i + k] / a[i] - 1 if i + k < n and a[i] > 0 else np.nan  # noqa: E731
    for i in range(30, n - 3):
        p = c[i - 1]
        before = state[i - 1]
        if before == 0 and state[i] == 1:  # the 30th straight close under $1
            nxt = state[i + 1:i + 251]
            cure = int((nxt == 2).any())
            events.append((tk, d.ts.values[i], "notice", c[i], fwd(i, 60), fwd(i, 120), fwd(i, 250), cure, int(rs[i + 1:i + 251].any()), int(i + 250 < n)))
        if before == 1 and state[i] == 2:  # the tenth straight close at $1 or more
            events.append((tk, d.ts.values[i], "regained", c[i], fwd(i, 20), fwd(i, 60), fwd(i, 120), int((c[i + 1:i + 61] < 1).any()), 0, int(i + 60 < n)))
        if rs[i] and c[i - 1] < 2:  # a reverse split by a stock under $2
            events.append((tk, d.ts.values[i], "reverse split", c[i - 1], fwd(i, 20), fwd(i, 60), fwd(i, 120), int(before == 1), 0, int(i + 60 < n)))
        if before == 0 and 1 <= under[i - 1] <= 29 and 0.85 <= p < 1.0 and h[i] > l[i] and o[i] > 0 and under[max(0, i - 250):i - under[i - 1]].max(initial=0) < 30:
            urows.append((tk, d.ts.values[i], under[i - 1], p, int(ok[i]), c[i] / o[i] - 1, (c[i] - l[i]) / (h[i] - l[i]), v[i] / rv[i] if rv[i] and rv[i] > 0 else np.nan, c[i] / p - 1))
        if not (NEAR[0] <= p <= NEAR[1]) or h[i] <= l[i] or o[i] <= 0:
            continue
        s = state[i - 1]
        if s == 0 and under[max(0, i - 250):i].max() >= 30:
            continue  # a stale or lapsed notice: neither a clean case nor a clean placebo
        rows.append((tk, d.ts.values[i], s, streak[i - 1], p, int(ok[i]), c[i] / o[i] - 1, (c[i] - l[i]) / (h[i] - l[i]),
                     v[i] / rv[i] if rv[i] and rv[i] > 0 else np.nan, int(l[i] < 1 <= h[i]), c[i], o[i + 1] / c[i] - 1, c[i + 1] / c[i] - 1, c[i + 3] / c[i] - 1, c[i] / p - 1))
    return rows, urows, events


UCOLS = ["tk", "ts", "u", "prev", "ok", "oc", "loc", "relvol", "ret"]
ECOLS = ["tk", "ts", "kind", "price", "r1", "r2", "r3", "flag", "flag2", "full"]
COLS = ["tk", "ts", "state", "k", "prev", "ok", "oc", "loc", "relvol", "straddle", "close", "next_gap", "next_day", "next3", "ret"]


def kb(k):
    return "0" if k == 0 else "1-3" if k <= 3 else "4-6" if k <= 6 else "7-8" if k <= 8 else "9" if k == 9 else "10+"


def boot(D, a, b, col, n=500):
    """Mean of col where a, less where b, with a 95% range from resampling tickers."""
    x = D[a | b]
    g = [ix for ix in x.groupby("tk").indices.values()]
    av, val = a[a | b].values, x[col].values
    rng, o = np.random.default_rng(1), []
    for _ in range(n):
        i = np.concatenate([g[j] for j in rng.integers(0, len(g), len(g))])
        if av[i].any() and (~av[i]).any():
            o.append(np.nanmean(val[i][av[i]]) - np.nanmean(val[i][~av[i]]))
    lo, hi = np.percentile(o, [2.5, 97.5])
    return dict(a=float(np.nanmean(val[av])), b=float(np.nanmean(val[~av])), n_a=int(av.sum()), n_b=int((~av).sum()), tickers_a=int(x.tk[av].nunique()), lo=float(lo), hi=float(hi))


def ub(u):
    return "1-5" if u <= 5 else "6-15" if u <= 15 else "16-24" if u <= 24 else "25-27" if u <= 27 else str(u)


def extra(U, E):
    """Two added tests: is the 30th close under $1 avoided, and what follows a notice, a regained listing and a reverse split."""
    md, R = [], {}
    U = U.copy()
    U["ub"] = U.u.map(ub)
    U["pb"] = pd.cut(U.prev, [0.85, 0.95, 1.0001], right=False).astype(str)
    g = U.groupby(["pb", "ub"], observed=True).agg(days=("ok", "size"), tickers=("tk", "nunique"), closed_at_1_plus=("ok", "mean"), day_return=("ret", "mean"), day_return_med=("ret", "median"),
                                                   close_in_range=("loc", "mean"), rel_volume_med=("relvol", "median")).round(4)
    md.extend(["", "## Before a notice: straight closes under $1 coming into the day (29 = today would be the 30th)", "", "```", g.to_string(), "```"])
    t = {}
    for lo, hi in ((0.85, 0.95), (0.95, 1.0001), (0.85, 1.0001)):
        S = U[(U.prev >= lo) & (U.prev < hi)]
        for col, lab in (("ok", "closed at $1 or more"), ("ret", "day's return"), ("loc", "close within the day's range"), ("relvol", "volume against the 20-day median")):
            if (S.u >= 28).sum() >= 20:
                t[f"{lab}, yesterday {lo:.2f} to {min(hi, 1):.2f}"] = boot(S, S.u >= 28, (S.u >= 16) & (S.u <= 27), col)
    R["days 29-30 against days 17-28 under $1"] = t
    md.extend(["", "## Days 29 and 30 under $1 against days 17 to 28 (no notice yet)", "", "| measure | days 29-30 | days 17-28 | gap | 95% range | days | tickers |", "|---|---|---|---|---|---|---|"])
    for lab, x in t.items():
        md.append(f"| {lab} | {x['a']:.4f} | {x['b']:.4f} | {x['a'] - x['b']:+.4f} | {x['lo']:+.4f} to {x['hi']:+.4f} | {x['n_a']} | {x['tickers_a']} |")
    N = E[(E.kind == "notice") & (E.full == 1)]
    # Medians and shares only: about 1 split in 100 is mis-dated in Yahoo's adjusted closes, which wrecks a mean.
    q = lambda s: f"median {s.dropna().median():+.1%}, lost half or more {(s.dropna() <= -0.5).mean():.0%}, gained {(s.dropna() > 0).mean():.0%} ({s.notna().sum():,} cases)"  # noqa: E731
    md.extend(["", "## What follows", "", f"After the 30th close under $1 ({len(N):,} cases with a year of prices after, {N.tk.nunique():,} tickers):",
               f"- within a year: {N.flag2.mean():.0%} did a reverse split, {(N.flag.eq(1) & N.flag2.eq(0)).mean():.0%} regained with 10 straight closes at $1 or more and no reverse split, {(N.flag.eq(0) & N.flag2.eq(0)).mean():.0%} did neither",
               f"- stock over the next 60 trading days: {q(N.r1)}", f"- over 120 days: {q(N.r2)}", f"- over 250 days: {q(N.r3)}"])
    for kind, lab, fl in (("regained", "After the tenth straight close at $1 or more", "closed under $1 again within 60 days"), ("reverse split", "After a reverse split by a stock under $2", "was under a notice at the time")):
        X = E[(E.kind == kind) & (E.full == 1)]
        md.extend(["", f"{lab} ({len(X):,} cases, {X.tk.nunique():,} tickers):", f"- {fl}: {X.flag.mean():.0%}", f"- stock over the next 20 trading days: {q(X.r1)}", f"- over 60 days: {q(X.r2)}", f"- over 120 days: {q(X.r3)}"])
        R[kind] = dict(n=len(X), flag=float(X.flag.mean()), med20=float(X.r1.median()), med60=float(X.r2.median()), med120=float(X.r3.median()))
    G = E[(E.kind == "regained") & (E.full == 1)]
    if len(G) >= 40:
        md.extend(["", "Regained, by the price of the tenth close:", "", "```", G.groupby(pd.cut(G.price, [0, 1.1, 1.5, 3, 1e9]), observed=True).agg(cases=("r1", "size"), back_under_1_in_60d=("flag", "mean"), med_20d=("r1", "median"), med_60d=("r2", "median"), med_120d=("r3", "median")).round(3).to_string(), "```"])
    R["notice"] = dict(n=len(N), regained=float(N.flag.mean()), med60=float(N.r1.median()), med250=float(N.r3.median()))
    return R, "\n".join(md) + "\n"


def analyse(D):
    D = D.copy()
    D["kb"] = D.k.map(kb)
    D["grp"] = np.where(D.state == 1, "notice", np.where(D.state == 2, "just regained", "no notice"))
    D["at1"] = (D.close >= 1.0) & (D.close < 1.02)
    D["just_under"] = (D.close >= 0.97) & (D.close < 1.0)
    D["pb"] = pd.cut(D.prev, [0.8, 0.95, 1.0, 1.05, 1.15, 1.3001], right=False).astype(str)
    R, md = {}, ["# The tenth close: results", ""]
    md.append(f"{len(D):,} stock-days near $1 from {D.tk.nunique():,} Nasdaq tickers, {pd.to_datetime(D.ts.min(), unit='s').date()} to {pd.to_datetime(D.ts.max(), unit='s').date()}.")
    md.append("`notice` = after 30 straight closes under $1 and before 10 straight at $1 or more. `k` = straight closes at $1 or more coming into the day, so k 9 is the day that would complete the streak.")

    def table(title, sub, by):
        g = sub.groupby(by, observed=True).agg(days=("ok", "size"), tickers=("tk", "nunique"), closed_at_1_plus=("ok", "mean"), open_to_close=("oc", "mean"), open_to_close_med=("oc", "median"),
                                               close_in_range=("loc", "mean"), rel_volume_med=("relvol", "median"), close_1_00_to_1_02=("at1", "mean"), close_0_97_to_1_00=("just_under", "mean"),
                                               next_gap=("next_gap", "mean"), next_day=("next_day", "mean"), next3=("next3", "mean")).round(4)
        md.extend(["", f"## {title}", "", "```", g.to_string(), "```"])
        return g

    base = D[(D.prev >= 1.0) & (D.prev < 1.15)]
    table("Days that start between $1.00 and $1.15, by group and streak", base[base.k >= 1], ["grp", "kb"])
    table("Same, only days that traded on both sides of $1", base[(base.k >= 1) & (base.straddle == 1)], ["grp", "kb"])
    table("Notice group by yesterday's close", D[(D.grp == "notice") & (D.k >= 7) & (D.k <= 9)], ["pb", "kb"])
    won = D[(D.ok == 1) & (D.prev >= 1.0) & (D.prev < 1.15)]
    table("What follows a close at $1 or more (k is the streak coming in; k 9 = the tenth close)", won[won.k >= 4], ["grp", "kb"])
    N = base[base.grp == "notice"]
    t = {}
    for col, lab in (("ok", "closed at $1 or more"), ("loc", "close within the day's range (1 = at the high)"), ("oc", "open-to-close return"), ("relvol", "volume against the 20-day median"), ("at1", "closed $1.00 to $1.02")):
        t[lab] = boot(N, N.k == 9, N.k.isin([6, 7, 8]), col)
        S = N[N.straddle == 1]
        if (S.k == 9).sum() >= 20:
            t[lab + ", traded both sides of $1"] = boot(S, S.k == 9, S.k.isin([6, 7, 8]), col)
    W = won[won.grp == "notice"]
    for col, lab in (("next_gap", "next morning's gap after the close"), ("next_day", "next day's return"), ("next3", "next three days' return")):
        t[lab + " (tenth close vs closes 7 to 9)"] = boot(W, W.k == 9, W.k.isin([6, 7, 8]), col)
    P = base[base.grp == "no notice"]
    if (P.k == 9).sum() >= 20:
        for col, lab in (("ok", "placebo, no notice: closed at $1 or more"), ("loc", "placebo, no notice: close within the day's range")):
            t[lab] = boot(P, P.k == 9, P.k.isin([6, 7, 8]), col)
    R["day 10 against days 7 to 9"] = t
    md.extend(["", "## Day 10 against days 7 to 9 (notice group, days starting $1.00 to $1.15)", "", "| measure | day 10 | days 7-9 | gap | 95% range | day-10 days | tickers |", "|---|---|---|---|---|---|---|"])
    for lab, x in t.items():
        md.append(f"| {lab} | {x['a']:.4f} | {x['b']:.4f} | {x['a'] - x['b']:+.4f} | {x['lo']:+.4f} to {x['hi']:+.4f} | {x['n_a']} | {x['tickers_a']} |")
    yr = pd.to_datetime(N.ts, unit="s").dt.year
    md.extend(["", "## Day-10 attempts by period (notice group)", "", "```", N[N.k == 9].groupby(pd.cut(yr[N.k == 9], [2009, 2015, 2019, 2022, 2030]), observed=True).agg(days=("ok", "size"), closed_at_1_plus=("ok", "mean"), close_in_range=("loc", "mean")).round(3).to_string(), "```"])
    return R, "\n".join(md) + "\n"


def selftest():
    c = np.r_[np.full(40, 1.5), np.full(35, 0.8), np.full(9, 1.05), 1.02, np.full(20, 1.1), np.full(5, 0.9), np.full(12, 1.05), np.full(10, 1.2)]
    d = pd.DataFrame({"ts": np.arange(len(c)) * 86400 + 1300000000, "o": c, "h": c * 1.02, "l": c * 0.98, "c": c, "v": 1000.0})
    rows, urows, events = days(d, "T")
    D, E = pd.DataFrame(rows, columns=COLS), pd.DataFrame(events, columns=ECOLS)
    assert list(E.kind) == ["notice", "regained"], E
    assert E.ts[0] == d.ts[40 + 29] and E.ts[1] == d.ts[40 + 35 + 9]
    U = pd.DataFrame(urows, columns=UCOLS)
    assert U.empty  # made-up closes of 0.80 are not within 15 cents of $1
    i = 40 + 35 + 9  # the day that would make ten
    x = D[D.ts == d.ts[i]].iloc[0]
    assert (x.state, x.k, x.ok) == (1, 9, 1), x
    assert D[D.ts == d.ts[i + 1]].iloc[0].state == 2
    assert D[D.ts == d.ts[40 + 35]].iloc[0].k == 0 and D[D.ts == d.ts[40 + 35]].iloc[0].state == 1
    later = D[D.ts == d.ts[40 + 35 + 10 + 20 + 5 + 9]]  # a nine-day streak after a five-day dip, inside 250 days of the old notice: left out
    assert later.empty, later
    print("selftest ok", len(D), "rows")


def main():
    ua = os.environ["SEC_USER_AGENT"]
    j = json.loads(urllib.request.urlopen(urllib.request.Request("https://www.sec.gov/files/company_tickers_exchange.json", headers={"User-Agent": ua}), timeout=60).read())
    f = j["fields"]
    tickers = sorted({r[f.index("ticker")] for r in j["data"] if r[f.index("exchange")] == "Nasdaq" and r[f.index("ticker")]})
    if len(sys.argv) > 1:
        tickers = tickers[: int(sys.argv[1])]
    print(len(tickers), "Nasdaq tickers", flush=True)

    if os.environ.get("CHECK_SPLITS"):  # how do Yahoo's closes behave on a reverse-split day? Ratios only.
        out = []
        for t in tickers[:1500]:
            d = yahoo(t.replace(".", "-"))
            if d is None or not d.rs.any():
                continue
            for i in np.flatnonzero(d.rs.values):
                if 5 < i < len(d) - 5:
                    out.append((d.a[i] / d.a[i - 1], d.c[i] / d.c[i - 1], d.c[i - 1], d.a[i + 5] / d.a[i - 5], d.ts[i] >= 1735689600))
        X = pd.DataFrame(out, columns=["adj_jump", "raw_jump", "raw_before", "adj_10d", "recent"])
        print(len(X), "reverse splits")
        print(X.describe(percentiles=[.05, .25, .5, .75, .95]).round(3).to_string())
        print("adjusted close jumps 3x or more on the day:", (X.adj_jump >= 3).mean().round(3), "| falls to a third or less:", (X.adj_jump <= 1 / 3).mean().round(3))
        print("raw close jumps 3x or more:", (X.raw_jump >= 3).mean().round(3), "| raw roughly flat (0.5-2x):", X.raw_jump.between(0.5, 2).mean().round(3))
        print(X.groupby("recent")[["adj_jump", "raw_jump"]].median().round(3).to_string())
        return

    def one(t):
        d = yahoo(t.replace(".", "-"))
        return None if d is None else days(d, t)

    rows, urows, events, got, used = [], [], [], 0, 0
    with ThreadPoolExecutor(6) as pool:
        for i, r in enumerate(pool.map(one, tickers)):
            got += r is not None
            if r:
                used += 1
                rows += r[0]; urows += r[1]; events += r[2]
            if i % 1000 == 0:
                print(i, used, len(rows), flush=True)
    D = pd.DataFrame(rows, columns=COLS)
    print(len(D), "days from", used, "tickers that ever closed under $1;", got, "of", len(tickers), "tickers answered")
    R, md = analyse(D)
    R2, md2 = extra(pd.DataFrame(urows, columns=UCOLS), pd.DataFrame(events, columns=ECOLS))
    R.update(R2); md += md2
    md += f"\n{got:,} of {len(tickers):,} Nasdaq tickers had prices; {used:,} ever closed under $1. Only companies still listed today are included.\n"
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.md").write_text(md, encoding="utf-8")
    (OUT / "results.json").write_text(json.dumps(R, indent=1), encoding="utf-8")
    print(md)


if __name__ == "__main__":
    selftest() if sys.argv[1:] == ["selftest"] else main()
