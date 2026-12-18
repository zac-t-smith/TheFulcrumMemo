#!/usr/bin/env python3
"""
deeper_signals_analyze.py: score the new signals and build the signal-order
timeline. Reads the two CSVs from deeper_signals_build.py plus the classified
Chapter 11 label set; writes quant/research/deeper_signals.md (+ small CSVs).

Tests
  A. Distress: does each signal separate companies that file within 12 months?
     Same universe as the live Distress Radar (universe_pass, v3 SIC rule,
     in-case rows dropped, 2017+, label window closed). Reported standalone,
     added to the 3-rank baseline, and inside the baseline's top decile.
     Confidence intervals: bootstrap resampling whole companies.
  B. Revenue: does finished-goods-vs-raw-materials growth call next year's
     revenue acceleration? Yearly rank correlations, averaged across years.
  C. Signal order: for past filers, how common is each flag at 36/24/18/12/6/3
     months before the petition, against how common it is among non-filers.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import backtest_distress as bd  # noqa: E402
import distress_clock as dc  # noqa: E402

RNG = np.random.default_rng(7)
SIGNALS = {  # name: (label, higher_is_riskier)
    "cash_int_ratio": ("Cash interest paid / interest expense", False),
    "pik_share": ("PIK interest / interest expense", True),
    "d_dpo": ("Change in days payable", True),
    "stretch": ("Payables stretch (dDPO - dDIO)", True),
    "d_ccc": ("Change in cash conversion cycle", True),
    "q_d_dpo": ("Quarterly: change in days payable", True),
    "q_stretch": ("Quarterly: payables stretch (dDPO - dDIO)", True),
    "q_d_ccc": ("Quarterly: change in cash conversion cycle", True),
    "fg_rm_gap": ("Finished goods vs raw materials growth", True),
    "scf_share": ("Supplier finance / payables", True),
}
FLAGS = {
    "f_stretch": "Payables stretched 10+ days vs inventory",
    "f_q_stretch": "Quarterly: payables stretched 10+ days vs inventory",
    "f_cashint": "Cash interest under 75% of expense",
    "f_cov_lt1": "EBIT / interest below 1x",
    "f_runway_lt12": "Burning cash, under 12 months runway",
    "f_neg_equity": "Negative book equity",
    "f_current_ratio_lt1": "Current ratio below 1",
    "f_debt_reclass": "Over half of debt classified current",
    "f_revolver_draw": "Revolver balance up 25%+ in a year",
}
HORIZONS = [36, 24, 18, 12, 6, 3]


def auc(score: np.ndarray, y: np.ndarray) -> float:
    pos = y == 1
    n1, n0 = int(pos.sum()), int((~pos).sum())
    if n1 == 0 or n0 == 0:
        return np.nan
    r = pd.Series(score).rank().to_numpy()
    return float((r[pos].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def boot_ci(df: pd.DataFrame, fn, n: int = 300) -> tuple[float, float]:
    """Cluster bootstrap by company."""
    groups = {k: g.index.to_numpy() for k, g in df.groupby("cik")}
    keys = np.array(list(groups))
    vals = []
    for _ in range(n):
        pick = RNG.choice(keys, size=len(keys), replace=True)
        idx = np.concatenate([groups[k] for k in pick])
        v = fn(df.loc[idx])
        if np.isfinite(v):
            vals.append(v)
    if len(vals) < 30:
        return (np.nan, np.nan)
    return (float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5)))


def pct_rank(df: pd.DataFrame, col: str, riskier_high: bool) -> pd.Series:
    r = df.groupby("as_of_date")[col].rank(pct=True)
    return r if riskier_high else 1 - r


def load_cases(path: Path):
    filings = [f for f in bd.load_classified_filings(path) if f.registrant_is_debtor]
    cases, _ = bd.collapse_to_cases(filings)
    return cases


def f3(x):
    return "-" if x is None or not np.isfinite(x) else f"{x:.3f}"


def pc(x, d=0):
    return "-" if x is None or not np.isfinite(x) else f"{x*100:.{d}f}%"


# ----------------------------------------------------------------- test A
def test_distress(panel: pd.DataFrame, cases, L: list[str]) -> None:
    cik_cases = bd.build_cik_case_dates(cases)
    last = panel["as_of_date"].max()
    cutoff = last - timedelta(days=366)
    u = panel[(panel["universe_pass"]) & (~panel["sic_excluded_new"])].copy()
    # drop rows inside a case window (24 months after petition)
    win = {c: [(d, d + timedelta(days=int(30.44 * bd.IN_CASE_WINDOW_MONTHS))) for d in ds] for c, ds in cik_cases.items()}
    in_case = [any(s <= a <= e for s, e in win.get(c, ())) for c, a in zip(u["cik"], u["as_of_date"])]
    u = u[~np.array(in_case)]
    u = u[(u["as_of_date"].map(lambda d: d.year) >= 2017) & (u["as_of_date"] <= cutoff)].reset_index(drop=True)
    u["y"] = [int(bd.label_within(cik_cases, c, a, 12)) for c, a in zip(u["cik"], u["as_of_date"])]

    u["rk_alt"] = pct_rank(u, "altman_z_double_prime", False)
    u["rk_cov"] = pct_rank(u, "coverage", False)
    u["rk_lev"] = pct_rank(u, "net_leverage", True)
    base = u.dropna(subset=["rk_alt", "rk_cov", "rk_lev"]).copy()
    base["base"] = base[["rk_alt", "rk_cov", "rk_lev"]].mean(axis=1)
    base["base_top"] = base.groupby("as_of_date")["base"].rank(pct=True) >= 0.9
    b_auc = auc(base["base"].to_numpy(), base["y"].to_numpy())

    L += ["## A. Do the new ratios predict Chapter 11 within 12 months?", "",
          f"Universe: {len(u):,} company-quarters, {u['cik'].nunique():,} companies, 2017 to {cutoff}; "
          f"{int(u['y'].sum()):,} quarters fall within 12 months of a filing "
          f"({u.loc[u.y == 1, 'cik'].nunique()} filers). Baseline is the live radar score "
          f"(average of three percentile ranks): AUC {f3(b_auc)} on {len(base):,} rows.", "",
          "AUC 0.50 is a coin flip; well below 0.50 means the signal points the other way. 'Added to baseline' averages the signal's rank in as a fourth rank, on the rows "
          "where both exist; the change column is the gain over the baseline on those same rows, with a 95% interval "
          "from resampling companies. 'Inside top decile' asks whether the signal sorts filers from non-filers among "
          "names the radar already flags.", "",
          "| Signal | Rows | Filer-quarters | AUC alone | Baseline same rows | Added to baseline | Change (95% CI) | Inside top decile AUC (n, filers) |",
          "|---|---|---|---|---|---|---|---|"]
    out_rows = []
    for col, (label, hi) in SIGNALS.items():
        s = u.dropna(subset=[col]).copy()
        if len(s) < 200 or s["y"].sum() < 5:
            L.append(f"| {label} | {len(s):,} | {int(s['y'].sum())} | too few | - | - | - | - |")
            continue
        s["rk"] = pct_rank(s, col, hi)
        a_alone = auc(s["rk"].to_numpy(), s["y"].to_numpy())
        both = base.merge(s[["as_of_date", "cik", "rk"]], on=["as_of_date", "cik"]).reset_index(drop=True)
        if len(both) < 200 or both["y"].sum() < 5:
            L.append(f"| {label} | {len(s):,} | {int(s['y'].sum())} | {f3(a_alone)} | - | - | - | - |")
            continue
        both["plus"] = (both["base"] * 3 + both["rk"]) / 4
        a_b = auc(both["base"].to_numpy(), both["y"].to_numpy())
        a_p = auc(both["plus"].to_numpy(), both["y"].to_numpy())
        lo, hi_ = boot_ci(both, lambda d: auc(d["plus"].to_numpy(), d["y"].to_numpy()) - auc(d["base"].to_numpy(), d["y"].to_numpy()))
        top = both[both["base_top"]]
        a_top = auc(top["rk"].to_numpy(), top["y"].to_numpy()) if top["y"].sum() >= 5 else np.nan
        L.append(f"| {label} | {len(s):,} | {int(s['y'].sum())} | {f3(a_alone)} | {f3(a_b)} | {f3(a_p)} | "
                 f"{a_p - a_b:+.3f} ({lo:+.3f} to {hi_:+.3f}) | {f3(a_top)} ({len(top):,}, {int(top['y'].sum())}) |")
        out_rows.append({"signal": col, "rows": len(s), "pos": int(s["y"].sum()), "auc_alone": a_alone,
                         "auc_base": a_b, "auc_plus": a_p, "ci_lo": lo, "ci_hi": hi_, "auc_in_top_decile": a_top})
    L.append("")

    # hit-rate view for the headline flags
    L += ["Filing rate within 12 months by flag (same universe):", "",
          "| Flag | Quarters on | Filing rate when on | Filing rate when off | Ratio |", "|---|---|---|---|---|"]
    for col, label in FLAGS.items():
        s = u.dropna(subset=[col])
        on, off = s[s[col] == 1], s[s[col] == 0]
        if len(on) < 50 or len(off) < 50:
            L.append(f"| {label} | {len(on):,} | too few | - | - |")
            continue
        r1, r0 = on["y"].mean(), off["y"].mean()
        L.append(f"| {label} | {len(on):,} | {pc(r1, 1)} | {pc(r0, 1)} | {r1 / r0:.1f}x |" if r0 > 0 else
                 f"| {label} | {len(on):,} | {pc(r1, 1)} | {pc(r0, 1)} | - |")
    L.append("")
    pd.DataFrame(out_rows).to_csv("quant/research/deeper_signals_auc.csv", index=False, float_format="%.4f")

    # ---- D. the clock: how many of the climbing flags are on
    u["clock"] = sum((u[c] == 1).astype(int) for c in dc.CLOCK_FLAGS)
    base = base.merge(u[["as_of_date", "cik", "clock"]], on=["as_of_date", "cik"])
    cik_next = lambda c, a: bd.next_case_after(cik_cases, c, a)
    L += ["## D. The filing clock", "",
          "Clock = how many of these are on: " + "; ".join(dc.CLOCK_FLAGS.values()) + ". "
          "The flags were chosen because section C shows them climbing into a filing, so this table is partly "
          "in-sample; treat the pattern, not the exact rates, as the finding.", "",
          "| Group | Clock | Company-quarters | Filed within 12 months | Filed within 24 months |", "|---|---|---|---|---|"]
    clock_rows = []
    for gname, g in (("Whole stressed universe", u), ("Radar watchlist (top decile)", base[base["base_top"]])):
        g = g.copy()
        g["y24"] = [int(bd.label_within(cik_cases, c, a, 24)) for c, a in zip(g["cik"], g["as_of_date"])]
        closed24 = g["as_of_date"] <= last - timedelta(days=731)
        for k, lab in ((0, "0"), (1, "1"), (2, "2"), (3, "3+")):
            m = (g["clock"] >= 3) if k == 3 else (g["clock"] == k)
            s12, s24 = g[m], g[m & closed24]
            L.append(f"| {gname} | {lab} | {len(s12):,} | {pc(s12['y'].mean(), 1) if len(s12) else '-'} | "
                     f"{pc(s24['y24'].mean(), 1) if len(s24) else '-'} |")
            clock_rows.append({"group": gname, "clock": lab, "n": len(s12),
                               "rate12": float(s12["y"].mean()) if len(s12) else None,
                               "rate24": float(s24["y24"].mean()) if len(s24) else None})
    top = base[base["base_top"]]
    a_clock_top = auc(top["clock"].to_numpy(dtype=float), top["y"].to_numpy())
    a_clock_all = auc(u["clock"].to_numpy(dtype=float), u["y"].to_numpy())
    both = base.copy()
    both["plus"] = both["base"] + both["clock"] / 10.0
    lo, hi_ = boot_ci(top.reset_index(drop=True), lambda d: auc(d["clock"].to_numpy(dtype=float), d["y"].to_numpy()))
    L += ["", f"Clock as a sorter: AUC {f3(a_clock_all)} across the stressed universe; AUC {f3(a_clock_top)} "
          f"inside the watchlist (95% interval {f3(lo)} to {f3(hi_)}, resampling companies).", ""]
    # split-sample check: early vs late years
    for lab, m in (("2017 to 2020", top["as_of_date"].map(lambda d: d.year) <= 2020), ("2021 onward", top["as_of_date"].map(lambda d: d.year) >= 2021)):
        t = top[m]
        hi3, lo0 = t[t["clock"] >= 2], t[t["clock"] == 0]
        L.append(f"- {lab}, inside the watchlist: AUC {f3(auc(t['clock'].to_numpy(dtype=float), t['y'].to_numpy()))}; "
                 f"filing rate {pc(hi3['y'].mean(), 1) if len(hi3) else '-'} with 2+ flags ({len(hi3):,} quarters) vs "
                 f"{pc(lo0['y'].mean(), 1) if len(lo0) else '-'} with none ({len(lo0):,}).")
    L.append("")
    import json
    Path("quant/research/deeper_signals_clock.json").write_text(json.dumps({
        "flags": dc.CLOCK_FLAGS, "rows": clock_rows,
        "auc_watchlist": a_clock_top, "auc_universe": a_clock_all}, indent=1))


# ----------------------------------------------------------------- test B
def test_revenue(inv: pd.DataFrame, L: list[str]) -> None:
    inv = inv.sort_values(["cik", "fy_end"]).copy()
    inv = inv[(inv["fg"] > 0) & (inv["rm"] > 0) & (inv["revenue"] > 0)]
    g = inv.groupby("cik")
    gap_days = g["fy_end"].diff().dt.days
    ok = gap_days.between(350, 380)
    inv["d_fg"] = np.where(ok, np.log(inv["fg"] / g["fg"].shift(1)), np.nan)
    inv["d_rm"] = np.where(ok, np.log(inv["rm"] / g["rm"].shift(1)), np.nan)
    inv["rev_g"] = np.where(ok, np.log(inv["revenue"] / g["revenue"].shift(1)), np.nan)
    inv["inv_g"] = np.where(ok & (inv["inventory"] > 0), np.log(inv["inventory"] / g["inventory"].shift(1)), np.nan)
    inv["sig_comp"] = inv["d_fg"] - inv["d_rm"]
    inv["sig_inv_sales"] = inv["inv_g"] - inv["rev_g"]
    g = inv.groupby("cik")
    nxt_ok = (g["fy_end"].shift(-1) - inv["fy_end"]).dt.days.between(350, 380)
    inv["rev_g_next"] = np.where(nxt_ok, g["rev_g"].shift(-1), np.nan)
    inv["accel_next"] = inv["rev_g_next"] - inv["rev_g"]
    inv["year"] = inv["fy_end"].dt.year
    d = inv[(inv["year"] >= 2011) & (inv["revenue"] >= 50e6)].copy()

    def yearly_ic(sig: str, tgt: str, frame: pd.DataFrame):
        ics = []
        for _, y in frame.dropna(subset=[sig, tgt]).groupby("year"):
            if len(y) >= 40:
                ics.append(y[sig].rank().corr(y[tgt].rank()))
        ics = np.array(ics)
        if len(ics) < 5:
            return (np.nan, np.nan, len(ics))
        return (float(ics.mean()), float(ics.mean() / (ics.std(ddof=1) / np.sqrt(len(ics)))), len(ics))

    usable = d.dropna(subset=["sig_comp", "accel_next"])
    L += ["## B. Do finished goods piling up faster than raw materials call a revenue slowdown?", "",
          f"{len(usable):,} company-years, {usable['cik'].nunique():,} companies that tag both inventory lines, "
          "fiscal years 2011+, revenue of $50m or more. For each year, companies are ranked on the signal and on "
          "the next year's outcome; the table shows the average yearly rank correlation and its t-stat across years. "
          "A working signal is NEGATIVE here (more finished goods relative to raw materials, weaker revenue next year).", "",
          "| Signal | Outcome | Avg yearly rank corr | t-stat | Years |", "|---|---|---|---|---|"]
    for sig, sl in (("sig_comp", "FG growth minus RM growth"), ("sig_inv_sales", "Inventory growth minus sales growth (the well-known version)")):
        for tgt, tl in (("accel_next", "Next-year revenue growth change"), ("rev_g_next", "Next-year revenue growth")):
            ic, t, n = yearly_ic(sig, tgt, d)
            L.append(f"| {sl} | {tl} | {ic:+.3f} | {t:+.1f} | {n} |")
    # does composition add beyond inventory-to-sales? residualise within year
    both = d.dropna(subset=["sig_comp", "sig_inv_sales", "accel_next"]).copy()
    if len(both) > 500:
        both["comp_resid"] = np.nan
        for yv, y in both.groupby("year"):
            if len(y) >= 40:
                x = y["sig_inv_sales"].rank(); z = y["sig_comp"].rank()
                beta = np.cov(x, z)[0, 1] / np.var(x, ddof=1)
                both.loc[y.index, "comp_resid"] = z - beta * x
        ic, t, n = yearly_ic("comp_resid", "accel_next", both)
        L.append(f"| FG minus RM, after removing inventory-to-sales | Next-year revenue growth change | {ic:+.3f} | {t:+.1f} | {n} |")
    # quintile view
    q = usable.copy()
    q["q"] = q.groupby("year")["sig_comp"].transform(lambda s: pd.qcut(s.rank(method="first"), 5, labels=False) if len(s) >= 40 else np.nan)
    qq = q.dropna(subset=["q"]).groupby("q")["accel_next"].median()
    if len(qq) == 5:
        L += ["", "Median next-year change in revenue growth by signal quintile (1 = raw materials growing faster, "
              "5 = finished goods growing faster): " + ", ".join(f"Q{int(k)+1} {v*100:+.1f} pts" for k, v in qq.items()) + "."]
    names = {"CAT": 18230, "DE": 315189, "GM": 1467858}
    rows = []
    for t, c in names.items():
        s = inv[inv["cik"] == c].dropna(subset=["sig_comp", "accel_next"])
        if len(s) >= 6:
            rows.append(f"{t} {s['sig_comp'].corr(s['accel_next']):+.2f} (n={len(s)})")
    if rows:
        L += ["", "Single-company time-series correlation of the signal with next-year revenue growth change: " + "; ".join(rows) + ". Small samples; read as colour only."]
    L.append("")


# ----------------------------------------------------------------- test C
def test_sequence(panel: pd.DataFrame, cases, L: list[str]) -> None:
    first, last = panel["as_of_date"].min(), panel["as_of_date"].max()
    by_cik = {c: g.sort_values("as_of_date") for c, g in panel[~panel["sic_excluded_new"]].groupby("cik")}
    filers = [c for c in cases if c.cik in by_cik and first + timedelta(days=365 * 3) <= c.petition_date <= last + timedelta(days=120)]
    recs, leads = [], {f: [] for f in FLAGS}
    for c in filers:
        g = by_cik[c.cik]
        pre = g[(g["as_of_date"] < c.petition_date) & (g["as_of_date"] >= c.petition_date - timedelta(days=int(30.44 * 37)))]
        if len(pre) < 4 or (c.petition_date - pre["as_of_date"].max()).days > 270:
            continue  # need a real pre-filing history that runs close to the petition
        months = ((c.petition_date - pre["as_of_date"]).map(lambda x: x.days) / 30.44).to_numpy()
        for f in FLAGS:
            v = pre[f].to_numpy(dtype=float)
            for h in HORIZONS:
                # state at the last quarter-end at or before h months ahead of the petition
                m = months >= h
                idx = np.where(m)[0]
                state = np.nan
                if len(idx):
                    j = idx[-1]
                    if months[j] - h <= 4:
                        state = v[j]
                recs.append({"cik": c.cik, "flag": f, "h": h, "state": state})
            on = np.where(v == 1)[0]
            if np.isfinite(v).any():
                leads[f].append(months[on[0]] if len(on) else np.nan)
    r = pd.DataFrame(recs)
    n_filers = r["cik"].nunique() if len(r) else 0
    cik_cases = bd.build_cik_case_dates(cases)
    non = panel[(~panel["sic_excluded_new"]) & (~panel["cik"].isin(set(cik_cases)))]
    non_u = non[non["universe_pass"]]

    L += ["## C. In what order do the warnings show up before a filing?", "",
          f"{n_filers} past filers with at least a year of quarterly history before the petition (liabilities or debt of "
          "$250m+). Each cell is the share of those filers with the flag ON at that many months before filing, among "
          "filers where the flag could be measured. The last two columns show how common the flag is among companies "
          "that never filed: all large-liability companies, and the stressed subset the radar scores. A flag is useful "
          "when the filer columns sit well above both.", "",
          "| Flag | " + " | ".join(f"{h}m" for h in HORIZONS) + " | Measured filers | Never-filed, all | Never-filed, stressed | Median first seen (months before) |",
          "|---|" + "---|" * (len(HORIZONS) + 4)]
    order = []
    for f, label in FLAGS.items():
        s = r[r["flag"] == f]
        cells, measured = [], 0
        for h in HORIZONS:
            x = s[(s["h"] == h)]["state"].dropna()
            measured = max(measured, len(x))
            cells.append(pc(x.mean()) if len(x) >= 15 else "-")
        ld = np.array(leads[f], dtype=float)
        ever = np.isfinite(ld)
        med = float(np.median(ld[ever])) if ever.sum() >= 10 else np.nan
        base_all = non[f].dropna().mean() if non[f].notna().sum() > 100 else np.nan
        base_u = non_u[f].dropna().mean() if non_u[f].notna().sum() > 100 else np.nan
        x12 = s[s["h"] == 12]["state"].dropna()
        order.append((label, x12.mean() if len(x12) >= 15 else np.nan, base_u, med, ever.mean() if len(ld) else np.nan))
        L.append(f"| {label} | " + " | ".join(cells) + f" | {measured} | {pc(base_all)} | {pc(base_u)} | "
                 + ("-" if not np.isfinite(med) else f"{med:.0f}") + " |")
    L += ["", "'First seen' is capped by the 36-month window, so a median near 36 means the flag was usually already on "
          "three years out. Annual-report inputs (payables, cash interest) can only change once a year, so their "
          "timing is coarser than the quarterly flags.", ""]
    L += ["Lift at 12 months before filing (filer share divided by the never-filed stressed share):", ""]
    for label, x12, bu, med, ever in sorted(order, key=lambda t: -(t[1] / t[2]) if np.isfinite(t[1]) and np.isfinite(t[2]) and t[2] > 0 else 0):
        if np.isfinite(x12) and np.isfinite(bu) and bu > 0:
            L.append(f"- {label}: {x12 / bu:.1f}x ({pc(x12)} of filers vs {pc(bu)}); ever on in the window for {pc(ever)} of filers.")
    L.append("")
    r.to_csv("quant/research/deeper_signals_sequence.csv", index=False)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-dir", default="quant/.cache/deeper")
    ap.add_argument("--classified", default="quant/research/ch11_filings_classified.csv")
    ap.add_argument("--out", default="quant/research/deeper_signals.md")
    args = ap.parse_args()

    panel = pd.read_csv(Path(args.in_dir) / "signals_panel.csv", dtype={"cik": str}, low_memory=False)
    panel["as_of_date"] = pd.to_datetime(panel["as_of_date"]).dt.date
    for b in ("universe_pass", "sic_excluded_new"):
        panel[b] = panel[b].astype(str).str.lower().eq("true")
    inv = pd.read_csv(Path(args.in_dir) / "inventory_annual.csv", dtype={"cik": str})
    inv["fy_end"] = pd.to_datetime(inv["fy_end"])
    inv["cik"] = inv["cik"].astype(int)
    cases = load_cases(Path(args.classified))

    L = ["# Deeper distress signals: what holds up", "",
         f"_Generated {date.today().isoformat()} by `quant/scripts/research/deeper_signals_build.py` and "
         "`deeper_signals_analyze.py`. Point-in-time SEC XBRL facts; Chapter 11 labels from 8-K Item 1.03._", "",
         f"Panel: {len(panel):,} company-quarters, {panel['cik'].nunique():,} companies, "
         f"{panel['as_of_date'].min()} to {panel['as_of_date'].max()}. Label set: {len(cases):,} cases.", "",
         "Signal coverage (share of radar-universe rows where the signal can be computed):", ""]
    u = panel[panel["universe_pass"] & ~panel["sic_excluded_new"]]
    for col, (label, _) in SIGNALS.items():
        L.append(f"- {label}: {pc(u[col].notna().mean())}")
    L.append("")
    test_distress(panel, cases, L)
    test_revenue(inv, L)
    test_sequence(panel, cases, L)
    Path(args.out).write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
