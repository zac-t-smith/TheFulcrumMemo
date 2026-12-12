"""
build_rx_risk_gauge.py — data for /trackers/credit-cycle (the RX risk gauge).

Writes src/data/rxRiskGauge.json: one row per month-end from 2000, with
  baa        BAA-Treasury spread, bps (month average)
  p          walk-forward out-of-sample Cycle Probability (EBP + 18m min of
             10Y-3M; same model, lags and training rules as
             fit_cycle_probability.py), probability of a business-loan
             charge-off upturn within 12 months
  ebp        Excess Bond Premium, percentile vs history to that date (0-1)
  corb       business-loan charge-off rate, % (quarterly, carried forward)
  ch11       public-company Chapter 11 filings that month (EDGAR 8-K Item
             1.03, registrant is the debtor), from 2012

plus band cut-offs (multiples of the target's base rate) and a band ladder
computed from the same rows, so every number on the page comes from data.
Research behind the choice of signal: quant/research/rx_risk_gauge_test.md.

Usage: python quant/scripts/build_rx_risk_gauge.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "quant" / "scripts"))
import fit_cycle_probability as fcp  # noqa: E402

DATA = ROOT / "quant" / "data"
RESEARCH = ROOT / "quant" / "research"
OUT = ROOT / "src" / "data" / "rxRiskGauge.json"
START = "2000-01-31"
BAND_MULTS = (0.5, 1.5, 3.0)  # cut-offs as multiples of the base rate
BAND_NAMES = ["Low", "Moderate", "Elevated", "High"]


def expanding_pctl(vals: np.ndarray, min_obs: int) -> np.ndarray:
    out = np.full(len(vals), np.nan)
    for i in range(len(vals)):
        h = vals[: i + 1]
        h = h[~np.isnan(h)]
        if len(h) >= min_obs and not np.isnan(vals[i]):
            out[i] = (h <= vals[i]).mean()
    return out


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
    # Full history from the backtest label set, topped up with the weekly
    # Distress Radar pull (last 3 years) when that file exists.
    frames = [pd.read_csv(RESEARCH / "ch11_filings_classified.csv", dtype=str)]
    recent = RESEARCH / "ch11_recent_classified.csv"
    if recent.exists():
        frames.append(pd.read_csv(recent, dtype=str))
    df = pd.concat(frames).drop_duplicates("accession")
    df = df[(df["chapter"] == "chapter_11") & (df["registrant_is_debtor"] == "True")]
    df["filing_date"] = pd.to_datetime(df["filing_date"])
    df = dedupe_cases(df)
    m = df.set_index("filing_date").resample("ME").size()
    return m.reindex(pd.date_range("2012-01-31", m.index.max(), freq="ME"), fill_value=0)


def main() -> int:
    s, _ = fcp.load_all(DATA)
    dates, X, ys = fcp.build_monthly_table(s)
    y = ys[fcp.PRIMARY_TARGET]
    preds, _, out_dates = fcp.walk_forward(
        dates, X, y, lag_months=fcp.TRAINING_LAG_MONTHS[fcp.PRIMARY_TARGET],
        feature_idx=fcp.feature_idx(fcp.PRIMARY_FEATURES),
    )
    idx = pd.to_datetime(dates)
    tab = pd.DataFrame(index=idx)
    tab["p"] = pd.Series(preds, index=pd.to_datetime(out_dates))
    tab["onset"] = y
    ebp_col = fcp.ALL_FEATURES.index("ebp_level")
    tab["ebp"] = expanding_pctl(X[:, ebp_col], min_obs=60)
    tab["baa_pctl"] = X[:, fcp.ALL_FEATURES.index("baa_pctl")]

    baa = pd.Series(dict(s.baa)); baa.index = pd.to_datetime(baa.index)
    tab["baa"] = (baa.resample("ME").mean() * 100).reindex(tab.index)
    corb = pd.Series(dict(s.corblacbs)); corb.index = pd.to_datetime(corb.index)
    corb_m = corb.resample("ME").last().ffill()
    tab["corb"] = corb_m.reindex(tab.index, method="ffill")
    tab["corb_chg"] = (corb_m.shift(-12) - corb_m).reindex(tab.index)
    tab.loc[tab.index + pd.DateOffset(months=12) > corb.index.max() + pd.DateOffset(days=92), "corb_chg"] = np.nan

    ch = ch11_monthly()
    tab["ch11"] = ch.reindex(tab.index)
    fwd = ch[::-1].rolling(12, min_periods=12).sum()[::-1].shift(-1)
    tab["ch11_fwd"] = fwd.reindex(tab.index)
    tab.loc[tab.index + pd.DateOffset(months=12) > ch.index.max(), "ch11_fwd"] = np.nan

    tab = tab[(tab.index >= START) & tab["p"].notna()]

    lab = tab["onset"].dropna()
    base = float(lab.mean())
    cuts = [m * base for m in BAND_MULTS]
    band = np.digitize(tab["p"].values, cuts)
    tab["band"] = band
    auc = float(roc_auc_score(lab.astype(int), tab.loc[lab.index, "p"]))
    # Same test for the BAA spread percentile (the v4 composite's core).
    baa_auc = float(roc_auc_score(lab.astype(int), tab.loc[lab.index, "baa_pctl"]))

    ladder = []
    for b, name in enumerate(BAND_NAMES):
        sel = tab[tab["band"] == b]
        on = sel["onset"].dropna(); cc = sel["corb_chg"].dropna(); cf = sel["ch11_fwd"].dropna()
        ladder.append({
            "band": name, "months": int(len(sel)),
            "onsetRate": None if on.empty else round(float(on.mean()), 3), "onsetN": int(len(on)),
            "corbChg": None if cc.empty else round(float(cc.mean()), 2), "corbN": int(len(cc)),
            "ch11Fwd": None if cf.empty else round(float(cf.mean()), 1), "ch11N": int(len(cf)),
        })

    ebp_ladder = []
    for lo, hi, name in [(0, .25, "Bottom quartile"), (.25, .5, "Second"), (.5, .75, "Third"), (.75, 1.01, "Top quartile")]:
        sel = tab[(tab["ebp"] >= lo) & (tab["ebp"] < hi)]
        cf = sel["ch11_fwd"].dropna()
        ebp_ladder.append({"band": name, "ch11Fwd": None if cf.empty else round(float(cf.mean()), 1), "n": int(len(cf))})

    def r(v, nd):
        return None if pd.isna(v) else round(float(v), nd)

    rows = [{
        "m": d.strftime("%Y-%m"), "baa": r(row.baa, 0), "p": r(row.p, 3), "ebp": r(row.ebp, 3),
        "corb": r(row.corb, 2), "ch11": None if pd.isna(row.ch11) else int(row.ch11),
    } for d, row in tab.iterrows()]

    latest_baa_date = baa.index.max()
    out = {
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asOf": tab.index.max().strftime("%Y-%m"),
        "baseRate": round(base, 3),
        "cuts": [round(c, 3) for c in cuts],
        "bandNames": BAND_NAMES,
        "auc": round(auc, 3),
        "baaAuc": round(baa_auc, 3),
        "nLabeled": int(len(lab)),
        "ladder": ladder,
        "ebpLadder": ebp_ladder,
        "ch11Through": ch.index.max().strftime("%Y-%m"),
        "corbThrough": corb.index.max().strftime("%Y-%m"),
        "latestBaa": {"date": latest_baa_date.strftime("%Y-%m-%d"), "bps": round(float(baa.iloc[-1]) * 100)},
        "rows": rows,
    }
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    print(f"wrote {OUT.relative_to(ROOT)}: {len(rows)} months, {rows[0]['m']}..{rows[-1]['m']}, "
          f"AUC {auc:.3f}, base {base:.3f}, latest p {rows[-1]['p']}")
    for l in ladder:
        print("  ", l)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
