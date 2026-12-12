"""
rx_risk_gauge_test.py — does a credit "risk gauge" lead default waves?

Research script for the RX Risk Gauge (Trackers). Nothing here ships to the
site; it answers one question before any page is built: when the gauge reads
red, do defaults and Chapter 11 filings actually rise over the next 12 months?

Candidate gauges (all point-in-time at each month-end, publication lags as in
fit_cycle_probability.py):
  cycle_prob   walk-forward out-of-sample Cycle Probability (EBP + 18m min of
               10Y-3M), the model already on the Fulcrum Index page
  baa_pctl     BAA-Treasury spread, percentile vs all history up to that date
               (the v4 composite's main input)
  ebp_pctl     Excess Bond Premium, percentile vs history up to that date

Outcomes (forward 12 months from each month-end):
  corb_onset   business-loan charge-off rate rises >= 0.25pp (onset label,
               same as the Cycle Probability target), 2000-2025
  corb_chg     change in the charge-off rate, pp (continuous)
  ch11_12m     public-company Chapter 11 filings (EDGAR 8-K Item 1.03,
               chapter 11, registrant is debtor), 2012-2025

Each gauge is turned into a 0-1 "risk" reading by its own expanding
percentile (as BTC risk charts do), then cut into four bands.

Usage:  python quant/scripts/research/rx_risk_gauge_test.py
Writes: quant/research/rx_risk_gauge_test.md
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "quant" / "scripts"))
import fit_cycle_probability as fcp  # noqa: E402

DATA = ROOT / "quant" / "data"
RESEARCH = ROOT / "quant" / "research"
BANDS = [(0.0, 0.25, "Low"), (0.25, 0.5, "Moderate"), (0.5, 0.75, "Elevated"), (0.75, 1.01, "High")]


def expanding_pctl(s: pd.Series, min_obs: int = 36) -> pd.Series:
    vals = s.values
    out = np.full(len(vals), np.nan)
    for i in range(len(vals)):
        hist = vals[: i + 1]
        hist = hist[~np.isnan(hist)]
        if len(hist) >= min_obs and not np.isnan(vals[i]):
            out[i] = (hist <= vals[i]).mean()
    return pd.Series(out, index=s.index)


def dedupe_cases(df: pd.DataFrame) -> pd.DataFrame:
    """One case per filer per 12 months: later 8-Ks on the same case
    (amendments, DIP, plan updates) are dropped; a re-filing after a year
    counts as a new case (Chapter 22)."""
    df = df.sort_values(["cik", "filing_date"])
    keep, last = [], {}
    for i, row in df.iterrows():
        prev = last.get(row["cik"])
        if prev is None or (row["filing_date"] - prev).days > 365:
            keep.append(i)
            last[row["cik"]] = row["filing_date"]
    return df.loc[keep]


def ch11_monthly() -> pd.Series:
    df = pd.read_csv(RESEARCH / "ch11_filings_classified.csv", dtype=str)
    df = df[(df["chapter"] == "chapter_11") & (df["registrant_is_debtor"] == "True")]
    df["filing_date"] = pd.to_datetime(df["filing_date"])
    df = dedupe_cases(df)  # one case per filer
    m = df.set_index("filing_date").resample("ME").size()
    full = pd.date_range("2012-01-31", m.index.max(), freq="ME")
    return m.reindex(full, fill_value=0)


def main() -> int:
    s, _ = fcp.load_all(DATA)
    dates, X, ys = fcp.build_monthly_table(s)
    y = ys[fcp.PRIMARY_TARGET]
    preds, _, out_dates = fcp.walk_forward(
        dates, X, y, lag_months=fcp.TRAINING_LAG_MONTHS[fcp.PRIMARY_TARGET],
        feature_idx=fcp.feature_idx(fcp.PRIMARY_FEATURES),
    )
    idx = pd.to_datetime(dates)
    tab = pd.DataFrame(X, index=idx, columns=fcp.ALL_FEATURES)
    tab["corb_onset"] = y
    tab["cycle_prob"] = pd.Series(preds, index=pd.to_datetime(out_dates))
    tab["baa_raw"] = tab["baa_pctl"]
    tab["ebp_raw"] = tab["ebp_level"]

    corb = pd.Series(dict(s.corblacbs))
    corb.index = pd.to_datetime(corb.index)
    corb_m = corb.resample("ME").last().ffill()
    tab["corb_now"] = corb_m.reindex(tab.index, method="ffill")
    fut = corb_m.shift(-12)
    tab["corb_chg"] = (fut - corb_m).reindex(tab.index)
    # Horizon guard: charge-offs are quarterly with a lag; drop months whose
    # forward value would be a forward-filled stale print.
    last_corb = corb.index.max()
    tab.loc[tab.index + pd.DateOffset(months=12) > last_corb + pd.DateOffset(days=92), "corb_chg"] = np.nan

    ch = ch11_monthly()
    fwd = ch[::-1].rolling(12, min_periods=12).sum()[::-1].shift(-1)  # filings in (t, t+12m]
    tab["ch11_12m"] = fwd.reindex(tab.index)
    tab.loc[tab.index + pd.DateOffset(months=12) > ch.index.max(), "ch11_12m"] = np.nan
    trail = ch.rolling(12, min_periods=12).sum()  # filings in (t-12m, t]
    tab["ch11_accel"] = tab["ch11_12m"] - trail.reindex(tab.index)

    # 0-1 risk readings.
    tab["risk_cycle_prob"] = expanding_pctl(tab["cycle_prob"], min_obs=24)
    tab["risk_cycle_raw"] = tab["cycle_prob"]
    tab["risk_baa_pctl"] = tab["baa_raw"]  # already a true-historical percentile
    tab["risk_ebp_pctl"] = expanding_pctl(tab["ebp_raw"], min_obs=60)
    tab = tab[tab.index >= "2000-01-31"]

    gauges = {
        "cycle_raw": "Cycle Probability, raw (bands at base-rate multiples)",
        "cycle_prob": "Cycle Probability, expanding percentile",
        "baa_pctl": "BAA spread percentile (v4 composite core)",
        "ebp_pctl": "Excess Bond Premium percentile",
    }
    lines = ["# RX risk gauge: does the reading lead default waves?", "",
             f"Run {date.today().isoformat()}. Monthly, {tab.index.min():%b %Y} to {tab.index.max():%b %Y}. "
             "Every reading uses only data published by that month-end.", ""]

    # 1. AUC vs charge-off onset; Spearman vs continuous outcomes.
    lines += ["## How well each reading ranks the next 12 months", "",
              "| Gauge | AUC: charge-off rise onset | Spearman: charge-off change | Spearman: public Ch11 filings | Spearman: Ch11 acceleration | n (Ch11) |",
              "|---|---|---|---|---|---|"]
    summary = {}
    for g, label in gauges.items():
        r = tab[f"risk_{g}"]
        m1 = r.notna() & tab["corb_onset"].notna()
        auc = roc_auc_score(tab.loc[m1, "corb_onset"].astype(int), r[m1])
        m2 = r.notna() & tab["corb_chg"].notna()
        rho_c = r[m2].corr(tab.loc[m2, "corb_chg"], method="spearman")
        m3 = r.notna() & tab["ch11_12m"].notna()
        rho_ch = r[m3].corr(tab.loc[m3, "ch11_12m"], method="spearman")
        m4 = r.notna() & tab["ch11_accel"].notna()
        rho_a = r[m4].corr(tab.loc[m4, "ch11_accel"], method="spearman")
        summary[g] = (auc, rho_c, rho_ch)
        lines.append(f"| {label} | {auc:.3f} | {rho_c:+.2f} | {rho_ch:+.2f} | {rho_a:+.2f} | {int(m3.sum())} |")
    lines.append("")

    # 2. Band tables.
    base = float(tab["corb_onset"].dropna().mean())
    RAW_BANDS = [(0, 0.5 * base, "Low"), (0.5 * base, 1.5 * base, "Moderate"),
                 (1.5 * base, 3 * base, "Elevated"), (3 * base, 1.01, "High")]
    for g, label in gauges.items():
        r = tab[f"risk_{g}"]
        bands = RAW_BANDS if g == "cycle_raw" else BANDS
        lines += [f"## Bands: {label}", "",
                  "| Band | Months | Share of months | Charge-off onset rate | Avg charge-off change, pp | Avg public Ch11 filings, next 12m | Avg Ch11 acceleration |",
                  "|---|---|---|---|---|---|---|"]
        tot = r.notna().sum()
        for lo, hi, name in bands:
            sel = (r >= lo) & (r < hi)
            n = int(sel.sum())
            if n == 0:
                lines.append(f"| {name} ({lo:.2f}-{min(hi,1):.2f}) | 0 | 0% | | | | |")
                continue
            on = tab.loc[sel, "corb_onset"].dropna()
            cc = tab.loc[sel, "corb_chg"].dropna()
            ch = tab.loc[sel, "ch11_12m"].dropna()
            ac = tab.loc[sel, "ch11_accel"].dropna()
            lines.append(
                f"| {name} ({lo:.2f}-{min(hi,1):.2f}) | {n} | {n/tot:.0%} | "
                f"{(on.mean() if len(on) else float('nan')):.0%} (n={len(on)}) | "
                f"{(cc.mean() if len(cc) else float('nan')):+.2f} (n={len(cc)}) | "
                f"{(ch.mean() if len(ch) else float('nan')):.0f} (n={len(ch)}) | "
                f"{(ac.mean() if len(ac) else float('nan')):+.0f} |")
        lines.append("")

    # 3. Episode check: reading 12 months before each charge-off peak.
    corb_q = corb[corb.index >= "2000-01-01"]
    peaks = []
    for i in range(1, len(corb_q) - 1):
        w = corb_q.iloc[max(0, i - 8): i + 9]
        trough = corb_q.iloc[max(0, i - 12): i + 1].min()
        if corb_q.iloc[i] == w.max() and corb_q.iloc[i] - trough >= 0.15:
            peaks.append(corb_q.index[i])
    lines += ["## Reading 6 and 12 months before each charge-off peak (rise ≥ 0.15pp off the prior-3y low)", "",
              "| Charge-off peak | Rate | " + " | ".join(f"{g} t-12 / t-6" for g in gauges) + " |",
              "|---|---|" + "---|" * len(gauges)]
    for p in peaks:
        row = [f"{p:%b %Y}", f"{corb[p]:.2f}%"]
        for g in gauges:
            vals = []
            for k in (12, 6):
                t = p - pd.DateOffset(months=k)
                v = tab[f"risk_{g}"].asof(t) if t >= tab.index.min() else np.nan
                vals.append("n/a" if pd.isna(v) else f"{v:.2f}")
            row.append(" / ".join(vals))
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")

    # 4. Latest readings.
    last = tab.iloc[-1]
    lines += ["## Latest reading", "", f"As of {tab.index[-1]:%b %Y}:", ""]
    for g, label in gauges.items():
        lines.append(f"- {label}: {last[f'risk_{g}']:.2f}")
    lines.append("")
    lines += ["## Caveats", "",
              "- Charge-offs are bank business loans (FRED CORBLACBS), a proxy for corporate defaults, not a bond default rate.",
              "- Public Chapter 11 filings come from our EDGAR 8-K pull and start in 2012, so they cover about three default waves (2015-16 energy, 2020 COVID, 2023-24).",
              "- Months overlap (12-month forward windows), so the effective sample is far smaller than the month count.",
              ""]
    (RESEARCH / "rx_risk_gauge_test.md").write_text("\n".join(lines))
    tab.to_csv(RESEARCH / "rx_risk_gauge_monthly.csv", float_format="%.4f")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
