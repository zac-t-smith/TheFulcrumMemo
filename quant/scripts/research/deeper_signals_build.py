#!/usr/bin/env python3
"""
deeper_signals_build.py: one pass over SEC companyfacts.zip that writes

  1. quant/.cache/deeper/signals_panel.csv
     One row per (quarter-end, CIK) kept by the Distress Radar panel builder
     (bdp.compute_row), carrying the baseline scores plus the new signals and
     the on/off flags used for the signal-order timeline.
  2. quant/.cache/deeper/inventory_annual.csv
     One row per (CIK, fiscal-year end) for every filer that tags finished
     goods and raw materials: FG, RM, total inventory, revenue.

Everything in (1) is point-in-time: a fact is used only if it was FILED on or
before the quarter-end. (2) uses latest-filed values (restatements included)
and is only used for the revenue test, where that matters little.

New signals (all from annual 10-K facts so numerator and denominator cover the
same fiscal year):
  cash_int_ratio   cash interest paid / interest expense. Below 1 means part of
                   the interest bill was not paid in cash (PIK, accretion,
                   capitalised interest, or deferral).
  pik_share        PaidInKindInterest / interest expense (sparse, direct).
  d_dpo            change in days payable outstanding vs prior fiscal year.
  d_dio, d_dso     same for inventory and receivables.
  stretch          d_dpo - d_dio: payables stretched faster than inventory grew.
  d_ccc            d_dio + d_dso - d_dpo (cash conversion cycle change).
  fg_rm_gap        dln(finished goods) - dln(raw materials).
  scf_share        supplier-finance programme obligation / accounts payable.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import math
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_distress_panel as bdp  # noqa: E402
import distress_clock as dc  # noqa: E402
from distress_clock import fy_series, stock_near, near_key, pack_extra, flags  # noqa: E402

def days(stock: float | None, flow: float | None) -> float | None:
    if stock is None or flow is None or flow <= 0 or stock < 0:
        return None
    return stock / flow * 365.0


def dlog(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or a <= 0 or b <= 0:
        return None
    return math.log(a / b)


def sub(a, b):
    return None if a is None or b is None else a - b


def quarterly_flows(facts: list[bdp.Fact] | None, as_of: date) -> dict[date, float]:
    """
    {quarter end: three-month value}, point-in-time. Uses reported three-month
    facts; the fourth quarter (never reported on its own) is the fiscal year
    minus the nine-month year-to-date figure, or minus the three quarters.
    """
    q: dict[date, tuple[date, float]] = {}
    ytd9: dict[date, tuple[date, date, float]] = {}
    fy: dict[date, tuple[date, date, float]] = {}
    for f in facts or ():
        if f.span_days is None or f.start is None or f.filed > as_of or f.end > as_of:
            continue
        if 80 <= f.span_days <= 100:
            if f.end not in q or f.filed > q[f.end][0]:
                q[f.end] = (f.filed, f.value)
        elif 260 <= f.span_days <= 290:
            if f.end not in ytd9 or f.filed > ytd9[f.end][0]:
                ytd9[f.end] = (f.filed, f.start, f.value)
        elif 350 <= f.span_days <= 380:
            if f.end not in fy or f.filed > fy[f.end][0]:
                fy[f.end] = (f.filed, f.start, f.value)
    out = {e: v for e, (_, v) in q.items()}
    for e, (_, start, total) in fy.items():
        if e in out:
            continue
        nine = [v for ye, (_, ys, v) in ytd9.items() if abs((ys - start).days) <= 5 and 80 <= (e - ye).days <= 100]
        if nine:
            out[e] = total - nine[0]
            continue
        inside = [v for qe, v in out.items() if start < qe < e - timedelta(days=60)]
        if len(inside) == 3:
            out[e] = total - sum(inside)
    return out


def quarterly_signals(px: dict[str, list[bdp.Fact]], as_of: date) -> dict[str, float | None]:
    """Same-quarter year-over-year change in payables / inventory / receivable days (annualised quarter flows)."""
    out: dict[str, float | None] = {k: None for k in ("q_d_dpo", "q_d_dio", "q_d_dso", "q_stretch", "q_d_ccc")}
    cogs = quarterly_flows(px.get("x_cogs"), as_of)
    ends = sorted((e for e in cogs if (as_of - e).days <= 200), reverse=True)
    if not ends:
        return out
    e = ends[0]
    ep = near_key(cogs, e - timedelta(days=365), 10)
    if ep is None or cogs[e] <= 0 or cogs[ep] <= 0:
        return out
    c0, c1 = cogs[e] * 4, cogs[ep] * 4
    d_dpo = sub(days(stock_near(px.get("x_ap"), e, as_of, 5), c0), days(stock_near(px.get("x_ap"), ep, as_of, 5), c1))
    d_dio = sub(days(stock_near(px.get("x_inv"), e, as_of, 5), c0), days(stock_near(px.get("x_inv"), ep, as_of, 5), c1))
    rev = quarterly_flows(px.get("x_revenue"), as_of)
    r0, r1 = near_key(rev, e, 5), near_key(rev, ep, 5)
    d_dso = None
    if r0 is not None and r1 is not None and rev[r0] > 0 and rev[r1] > 0:
        d_dso = sub(days(stock_near(px.get("x_ar"), e, as_of, 5), rev[r0] * 4),
                    days(stock_near(px.get("x_ar"), ep, as_of, 5), rev[r1] * 4))
    out["q_d_dpo"], out["q_d_dio"], out["q_d_dso"] = d_dpo, d_dio, d_dso
    if d_dpo is not None and d_dio is not None:
        out["q_stretch"] = d_dpo - d_dio
        if d_dso is not None:
            out["q_d_ccc"] = d_dio + d_dso - d_dpo
    return out


def new_signals(px: dict[str, list[bdp.Fact]], as_of: date) -> dict[str, float | None]:
    out: dict[str, float | None] = {k: None for k in (
        "cash_int_ratio", "pik_share", "d_dpo", "d_dio", "d_dso", "stretch", "d_ccc",
        "fg_rm_gap", "scf_share", "fy_end")}
    out.update(quarterly_signals(px, as_of))
    max_stale = timedelta(days=500)

    # --- cash interest gap (shared definition)
    out["cash_int_ratio"], out["pik_share"], _ = dc.cash_interest(px, as_of)

    # --- working-capital days, latest FY vs prior FY
    cogs = fy_series(px.get("x_cogs"), as_of)
    rev = fy_series(px.get("x_revenue"), as_of)
    ends = sorted((e for e in cogs if as_of - e <= max_stale), reverse=True)
    if ends:
        e = ends[0]
        ep = near_key(cogs, e - timedelta(days=365), 15)
        out["fy_end"] = e.toordinal()
        if ep is not None:
            ap0, ap1 = stock_near(px.get("x_ap"), e, as_of), stock_near(px.get("x_ap"), ep, as_of)
            iv0, iv1 = stock_near(px.get("x_inv"), e, as_of), stock_near(px.get("x_inv"), ep, as_of)
            d_dpo = sub(days(ap0, cogs[e]), days(ap1, cogs[ep]))
            d_dio = sub(days(iv0, cogs[e]), days(iv1, cogs[ep]))
            re_, rp_ = near_key(rev, e, 5), near_key(rev, ep, 5)
            d_dso = None
            if re_ is not None and rp_ is not None:
                ar0, ar1 = stock_near(px.get("x_ar"), e, as_of), stock_near(px.get("x_ar"), ep, as_of)
                d_dso = sub(days(ar0, rev[re_]), days(ar1, rev[rp_]))
            out["d_dpo"], out["d_dio"], out["d_dso"] = d_dpo, d_dio, d_dso
            if d_dpo is not None and d_dio is not None:
                out["stretch"] = d_dpo - d_dio
                if d_dso is not None:
                    out["d_ccc"] = d_dio + d_dso - d_dpo
            fg = dlog(stock_near(px.get("x_fg"), e, as_of), stock_near(px.get("x_fg"), ep, as_of))
            rm = dlog(stock_near(px.get("x_rm"), e, as_of), stock_near(px.get("x_rm"), ep, as_of))
            if fg is not None and rm is not None:
                out["fg_rm_gap"] = fg - rm
        scf, ap = stock_near(px.get("x_scf"), e, as_of), stock_near(px.get("x_ap"), e, as_of)
        if scf is not None and ap is not None and ap > 0:
            out["scf_share"] = scf / ap
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache-dir", default="quant/.cache/sec")
    ap.add_argument("--out-dir", default="quant/.cache/deeper")
    ap.add_argument("--start", default="2014-12-31")
    ap.add_argument("--end", default=date.today().isoformat())
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    cf_zip = Path(args.cache_dir) / "companyfacts.zip"
    sub_zip = Path(args.cache_dir) / "submissions.zip"
    qends = bdp.quarter_ends(bdp._parse_date(args.start), bdp._parse_date(args.end))
    sic_map = bdp.load_sic_map(sub_zip)
    out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)

    base_cols = ["as_of_date", "cik", "sic", "name", "total_debt", "coverage", "net_leverage",
                 "altman_z_double_prime", "runway_months", "universe_pass", "sic_excluded_new"]
    sig_cols = ["cash_int_ratio", "pik_share", "d_dpo", "d_dio", "d_dso", "stretch", "d_ccc",
                "fg_rm_gap", "scf_share", "fy_end",
                "q_d_dpo", "q_d_dio", "q_d_dso", "q_stretch", "q_d_ccc"]
    flag_cols = ["f_stretch", "f_q_stretch", "f_cashint", "f_cov_lt1", "f_runway_lt12", "f_neg_equity",
                 "f_current_ratio_lt1", "f_debt_reclass", "f_revolver_draw"]
    n_rows = n_inv = seen = 0
    with (out_dir / "signals_panel.csv").open("w", newline="", encoding="utf-8") as fp, \
         (out_dir / "inventory_annual.csv").open("w", newline="", encoding="utf-8") as fi:
        wp = csv.writer(fp); wp.writerow(base_cols + sig_cols + flag_cols)
        wi = csv.writer(fi); wi.writerow(["cik", "sic", "name", "fy_end", "fg", "rm", "inventory", "revenue"])
        for cik, facts in bdp.iter_companyfacts(cf_zip):
            seen += 1
            if args.limit and seen > args.limit:
                break
            packed = bdp.prepack_cik_facts(facts)
            if not packed:
                continue
            px = pack_extra(facts)
            sic, name = sic_map.get(cik, (None, ""))

            # (2) annual inventory composition, all filers that tag FG and RM
            if "x_fg" in px and "x_rm" in px and "x_revenue" in px:
                rev = fy_series(px["x_revenue"], None)
                for e in sorted(rev):
                    fg, rm = stock_near(px["x_fg"], e, None), stock_near(px["x_rm"], e, None)
                    if fg is None or rm is None:
                        continue
                    wi.writerow([cik, sic if sic is not None else "", name, e.isoformat(), fg, rm,
                                 stock_near(px.get("x_inv"), e, None) or "", rev[e]])
                    n_inv += 1

            # (1) point-in-time quarterly panel
            # The annual signals only change when a new filing lands, so reuse
            # the last result until the count of facts filed by the as-of date moves.
            filed_dates = sorted(f.filed for fl_ in px.values() for f in fl_)
            last_n, last_sig = -1, None
            for qe in qends:
                row = bdp.compute_row(qe, cik, sic, name, packed)
                if row is None:
                    continue
                n_filed = bisect.bisect_right(filed_dates, qe)
                stale = last_sig is not None and last_sig["fy_end"] is not None and \
                    qe.toordinal() - last_sig["fy_end"] > 480
                if n_filed != last_n or last_sig is None or stale:
                    last_sig, last_n = new_signals(px, qe), n_filed
                sig = last_sig
                fl = flags(row, sig, packed, px, qe)
                d = row.__dict__
                wp.writerow([("" if d[c] is None else d[c]) for c in base_cols]
                            + [("" if sig[c] is None else (f"{sig[c]:.5g}" if c != "fy_end" else sig[c])) for c in sig_cols]
                            + [("" if fl[c] is None else fl[c]) for c in flag_cols])
                n_rows += 1
            if seen % 1000 == 0:
                print(f"  scanned {seen:,} CIKs; {n_rows:,} panel rows; {n_inv:,} inventory rows", flush=True)
    print(f"done: {seen:,} CIKs, {n_rows:,} panel rows, {n_inv:,} inventory-year rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
