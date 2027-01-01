"""
cycle_gauge_refit_test.py — Dec 2026 check of the credit-cycle gauge.

Research only. Reuses fit_cycle_probability.py unchanged and answers:
  1. Does a fresh fit reproduce the shipped numbers?
  2. How stale is the shipped reading, and what does the same model say
     with every input that is public today (a "nowcast")?
  3. How much should the 0.73 AUC be trusted (events, eras, calibration)?
  4. Would market-stress inputs (HY, CCC, the policy-rate move) have
     improved it out of sample? Exploratory: nothing here changes the model.

Usage: python quant/scripts/research/cycle_gauge_refit_test.py
Writes quant/research/cycle_gauge_refit_test.json and prints a summary.
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "quant" / "scripts"))
import fit_cycle_probability as fcp  # noqa: E402

DATA = ROOT / "quant" / "data"
OUT = ROOT / "quant" / "research" / "cycle_gauge_refit_test.json"
PRIMARY = fcp.PRIMARY_TARGET
LAG = fcp.TRAINING_LAG_MONTHS[PRIMARY]


def load(name: str):
    return fcp._load_date_value_csv(DATA / f"fred_{name}.csv", name)


def last(series, d):
    return fcp._last_on_or_before(series, d)


def main() -> int:
    s, _ = fcp.load_all(DATA)
    dates, X, ys = fcp.build_monthly_table(s)
    y = ys[PRIMARY]
    pidx = fcp.feature_idx(fcp.PRIMARY_FEATURES)
    res: dict = {}

    # ---- 1. reproduce ------------------------------------------------------
    preds, act, od = fcp.walk_forward(dates, X, y, LAG, pidx)
    valid = ~np.isnan(act)
    auc = roc_auc_score(act[valid].astype(int), preds[valid])
    res["reproduce"] = {"auc": round(float(auc), 3), "n": int(valid.sum()),
                        "base_rate": round(float(act[valid].mean()), 3),
                        "last_table_month": dates[-1].isoformat()}

    # ---- 2. staleness and nowcast -----------------------------------------
    PF = fcp.PRIMARY_FEATURES
    final = fcp.fit_final(X, y, pidx, PF)
    coef = np.array([final["coefficients"][n] for n in PF]); icpt = float(final["coefficients"]["intercept"])
    mu = np.array([final["standardization"][n]["mean"] for n in PF])
    sd = np.array([final["standardization"][n]["std"] for n in PF])

    def prob(ebp, yc):
        z = icpt + float(coef @ ((np.array([ebp, yc]) - mu) / sd))
        return 1 / (1 + np.exp(-z))

    shipped = fcp.compute_features(dates[-1], s)
    last_daily = max(dt for dt, _ in s.t10y3m)
    ebp_latest_date, ebp_latest = s.ebp[-1]
    yc_now = fcp._t10y3m_min_18m(s.t10y3m, last_daily)
    # month-end rule applied to the newest complete month
    me = date(last_daily.year, last_daily.month, 1) - timedelta(days=1)
    f_me = fcp.compute_features(me, s)
    res["staleness"] = {
        "shipped_month": dates[-1].isoformat(),
        "shipped_ebp_used": shipped["ebp_level"],
        "shipped_ebp_is_for": next(d.isoformat() for d, v in reversed(s.ebp) if d <= dates[-1] - timedelta(days=fcp.EBP_LAG_DAYS)),
        "shipped_p": round(prob(shipped["ebp_level"], shipped["t10y3m_min_18m"]), 4),
        "latest_complete_month": me.isoformat(),
        "latest_complete_month_ebp": f_me["ebp_level"],
        "latest_complete_month_p": round(prob(f_me["ebp_level"], f_me["t10y3m_min_18m"]), 4),
        "nowcast_date": last_daily.isoformat(),
        "nowcast_ebp": ebp_latest, "nowcast_ebp_is_for": ebp_latest_date.isoformat(),
        "nowcast_yc_min18m": yc_now, "yc_today": s.t10y3m[-1][1],
        "nowcast_p": round(prob(ebp_latest, yc_now), 4),
    }
    # bootstrap band for the nowcast
    boots = fcp.block_bootstrap_coefs(X, y, pidx, PF, final["standardization"])
    ps = []
    for b in boots:
        z = b["intercept"] + float(np.array([b[n] for n in PF]) @ ((np.array([ebp_latest, yc_now]) - mu) / sd))
        ps.append(1 / (1 + np.exp(-z)))
    res["staleness"]["nowcast_band_5_95"] = [round(float(np.percentile(ps, 5)), 3), round(float(np.percentile(ps, 95)), 3)]
    # what EBP would it take, at today's curve, to cross each band cut
    base = float(act[valid].mean())
    need = {}
    for name, mult in (("Elevated", 1.5), ("High", 3.0)):
        target = mult * base
        grid = np.linspace(-1.5, 4, 2201)
        hit = [e for e in grid if prob(e, yc_now) >= target]
        need[name] = None if not hit else round(float(hit[0]), 2)
    res["staleness"]["ebp_needed_at_todays_curve"] = need
    res["coef_std"] = {n: round(float(c), 3) for n, c in zip(fcp.PRIMARY_FEATURES, coef)}

    # ---- 3. how far to trust the AUC --------------------------------------
    od_arr = np.array(od)
    onsets = fcp._onset_indices(act)
    res["events"] = [od[k].isoformat()[:7] for k in onsets]
    eras = {}
    for name, a, b in (("2000-2009", date(2000, 1, 1), date(2009, 12, 31)),
                       ("2010-2019", date(2010, 1, 1), date(2019, 12, 31)),
                       ("2020-on", date(2020, 1, 1), date(2100, 1, 1))):
        m = valid & (od_arr >= a) & (od_arr <= b)
        yy = act[m].astype(int)
        eras[name] = {"n": int(m.sum()), "positives": int(yy.sum()),
                      "auc": None if len(np.unique(yy)) < 2 else round(float(roc_auc_score(yy, preds[m])), 3)}
    res["eras"] = eras
    # year-block bootstrap of the AUC (months inside a year are not independent)
    rng = np.random.default_rng(7)
    years = sorted({d.year for d in od_arr[valid]})
    by_year = {yr: np.where(valid & np.array([d.year == yr for d in od_arr]))[0] for yr in years}
    aucs = []
    for _ in range(2000):
        pick = rng.choice(years, len(years))
        ii = np.concatenate([by_year[p] for p in pick])
        yy = act[ii].astype(int)
        if len(np.unique(yy)) == 2:
            aucs.append(roc_auc_score(yy, preds[ii]))
    res["auc_year_block_ci"] = [round(float(np.percentile(aucs, 5)), 3), round(float(np.percentile(aucs, 95)), 3)]
    brier = float(np.mean((preds[valid] - act[valid]) ** 2))
    brier_base = float(np.mean((base - act[valid]) ** 2))
    res["calibration"] = {"brier": round(brier, 4), "brier_base_rate": round(brier_base, 4),
                          "skill": round(1 - brier / brier_base, 3)}
    bins = []
    for lo, hi in ((0, .07), (.07, .14), (.14, .21), (.21, .41), (.41, 1.01)):
        m = valid & (preds >= lo) & (preds < hi)
        if m.sum():
            bins.append({"p_range": [lo, hi], "months": int(m.sum()),
                         "mean_p": round(float(preds[m].mean()), 3), "realized": round(float(act[m].mean()), 3)})
    res["calibration"]["bins"] = bins

    # ---- 4. exploratory: market-stress inputs ------------------------------
    # The repo's ICE BofA high-yield series only go back three years (FRED's
    # licence limit), so HY and CCC cannot be backtested here. They are shown
    # as context only. What can be tested over the full sample: the move in
    # the policy rate, the recent change in EBP, and the change in BAA.
    hy = load("BAMLH0A0HYM2"); ccc = load("BAMLH0A3HYC"); bb = load("BAMLH0A1HYBB")
    dgs10 = load("DGS10")

    def bill(d):
        a, b = last(dgs10, d), last(s.t10y3m, d)
        return None if a is None or b is None else a - b

    def extra(d):
        b0, b12 = bill(d), bill(d - timedelta(days=365))
        e0 = last(s.ebp, d - timedelta(days=fcp.EBP_LAG_DAYS))
        e3 = last(s.ebp, d - timedelta(days=fcp.EBP_LAG_DAYS + 92))
        a0, a6 = last(s.baa, d), last(s.baa, d - timedelta(days=183))
        return {"bill_chg_12m": None if b0 is None or b12 is None else b0 - b12,
                "ebp_chg_3m": None if e0 is None or e3 is None else e0 - e3,
                "baa_chg_6m": None if a0 is None or a6 is None else a0 - a6}

    names = ["bill_chg_12m", "ebp_chg_3m", "baa_chg_6m"]
    rows = [extra(d) for d in dates]
    E = np.array([[np.nan if r[n] is None else r[n] for n in names] for r in rows], dtype=float)
    ok = ~np.isnan(E).any(axis=1)
    d2 = [d for d, k in zip(dates, ok) if k]
    Xb = X[ok][:, pidx]; y2 = y[ok]

    def wf(M):
        p, a, o = fcp.walk_forward(d2, M, y2, LAG, list(range(M.shape[1])))
        v = ~np.isnan(a)
        return round(float(roc_auc_score(a[v].astype(int), p[v])), 3), int(v.sum())

    b_auc, b_n = wf(Xb)
    expl = {"baseline_same_sample": b_auc, "n": b_n}
    for j, n in enumerate(names):
        expl[f"baseline+{n}"] = wf(np.column_stack([Xb, E[ok][:, j]]))[0]
        expl[f"{n}_alone"] = wf(E[ok][:, [j]])[0]
    res["exploratory_features"] = expl
    now = extra(last_daily)
    res["today"] = {k: round(float(v), 2) for k, v in now.items()}
    res["today"]["bill_chg_12m_pctl"] = round(float((E[ok][:, 0] <= now["bill_chg_12m"]).mean()), 3)

    def ctx(series):
        v = np.array([x for _, x in series])
        return {"last": series[-1][1], "date": series[-1][0].isoformat(), "from": series[0][0].isoformat(),
                "min": float(v.min()), "max": float(v.max()), "one_year_ago": last(series, series[-1][0] - timedelta(days=365)),
                "pctl_in_3y": round(float((v <= v[-1]).mean()), 3)}
    res["hy_context_3y_only"] = {"hy_oas": ctx(hy), "ccc_oas": ctx(ccc), "bb_oas": ctx(bb)}
    res["label_series"] = {"corblacbs_last": list(map(str, s.corblacbs[-1])),
                           "chg_4q": round(s.corblacbs[-1][1] - s.corblacbs[-5][1], 2)}

    OUT.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
