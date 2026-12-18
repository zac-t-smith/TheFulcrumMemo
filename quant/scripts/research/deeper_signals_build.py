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

EXTRA_TAGS: dict[str, list[str]] = {
    # expense only: no cash-paid tags here (bdp's interest key mixes them in)
    "x_int_expense": ["InterestExpense", "InterestAndDebtExpense", "InterestExpenseNonoperating",
                      "InterestExpenseDebt"],
    "x_int_paid": ["InterestPaidNet", "InterestPaid"],
    "x_pik": ["PaidInKindInterest"],
    "x_cogs": ["CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold",
               "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization"],
    "x_revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"],
    "x_ap": ["AccountsPayableCurrent", "AccountsPayableTradeCurrent"],
    "x_inv": ["InventoryNet"],
    "x_ar": ["AccountsReceivableNetCurrent"],
    "x_fg": ["InventoryFinishedGoodsNetOfReserves", "InventoryFinishedGoods"],
    "x_rm": ["InventoryRawMaterialsNetOfReserves", "InventoryRawMaterials",
             "InventoryRawMaterialsAndSuppliesNetOfReserves", "InventoryRawMaterialsAndSupplies"],
    "x_scf": ["SupplierFinanceProgramObligation", "SupplierFinanceProgramObligationCurrent"],
    "x_revolver": ["LineOfCredit", "LongTermLineOfCredit"],
}
FLOW_X = {"x_int_expense", "x_int_paid", "x_pik", "x_cogs", "x_revenue"}

# flag thresholds for the signal-order timeline
STRETCH_DAYS = 10.0
CASH_INT_FLOOR = 0.75
MIN_INTEREST = 1_000_000.0


def pack_extra(cf_facts: dict) -> dict[str, list[bdp.Fact]]:
    saved = bdp.TAG_FALLBACKS
    try:
        bdp.TAG_FALLBACKS = EXTRA_TAGS
        return bdp.prepack_cik_facts(cf_facts)
    finally:
        bdp.TAG_FALLBACKS = saved


def fy_series(facts: list[bdp.Fact] | None, as_of: date | None) -> dict[date, float]:
    """{fiscal-year end: value} for ~12-month facts, latest-filed wins; PIT if as_of given."""
    out: dict[date, tuple[date, float]] = {}
    for f in facts or ():
        if f.span_days is None or not (350 <= f.span_days <= 380):
            continue
        if as_of is not None and (f.filed > as_of or f.end > as_of):
            continue
        prev = out.get(f.end)
        if prev is None or f.filed > prev[0]:
            out[f.end] = (f.filed, f.value)
    return {k: v[1] for k, v in out.items()}


def stock_near(facts: list[bdp.Fact] | None, target: date, as_of: date | None, tol: int = 10) -> float | None:
    best = None
    for f in facts or ():
        if as_of is not None and f.filed > as_of:
            continue
        gap = abs((f.end - target).days)
        if gap > tol:
            continue
        key = (-gap, f.filed)
        if best is None or key > best[0]:
            best = (key, f.value)
    return best[1] if best else None


def near_key(d: dict[date, float], target: date, tol: int = 15) -> date | None:
    best = None
    for k in d:
        g = abs((k - target).days)
        if g <= tol and (best is None or g < best[0]):
            best = (g, k)
    return best[1] if best else None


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


def new_signals(px: dict[str, list[bdp.Fact]], as_of: date) -> dict[str, float | None]:
    out: dict[str, float | None] = {k: None for k in (
        "cash_int_ratio", "pik_share", "d_dpo", "d_dio", "d_dso", "stretch", "d_ccc",
        "fg_rm_gap", "scf_share", "fy_end")}
    max_stale = timedelta(days=500)

    # --- cash interest gap (same fiscal year for both legs)
    exp = fy_series(px.get("x_int_expense"), as_of)
    paid = fy_series(px.get("x_int_paid"), as_of)
    pik = fy_series(px.get("x_pik"), as_of)
    ends = sorted((e for e in exp if as_of - e <= max_stale), reverse=True)
    if ends:
        e = ends[0]
        ex = exp[e]
        if ex is not None and ex >= MIN_INTEREST:
            pk = near_key(paid, e, 5)
            if pk is not None and paid[pk] >= 0:
                out["cash_int_ratio"] = min(paid[pk] / ex, 3.0)
            kk = near_key(pik, e, 5)
            if kk is not None and pik[kk] >= 0:
                out["pik_share"] = min(pik[kk] / ex, 3.0)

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


def flags(row: bdp.PanelRow, sig: dict, packed: dict, px: dict, as_of: date) -> dict[str, int | None]:
    """1 = on, 0 = off, None = inputs missing."""
    def b(cond):
        return None if cond is None else int(cond)

    st = sig["stretch"] if sig["stretch"] is not None else sig["d_dpo"]
    f_stretch = None if st is None else st >= STRETCH_DAYS
    f_cashint = None if sig["cash_int_ratio"] is None else sig["cash_int_ratio"] < CASH_INT_FLOOR
    f_cov = None if row.coverage is None else row.coverage < 1.0
    f_runway = None
    if row.fcf_ltm is not None:
        f_runway = row.fcf_ltm < 0 and row.runway_months is not None and row.runway_months < 12
    eq = bdp.extract_pit(packed, "stockholders_equity", as_of)
    f_negeq = None if eq is None else eq < 0
    ac = bdp.extract_pit(packed, "assets_current", as_of)
    lc = bdp.extract_pit(packed, "liabilities_current", as_of)
    f_cr = None if ac is None or lc is None or lc <= 0 else ac / lc < 1.0
    cur = bdp.extract_pit(packed, "ltd_current_only", as_of)
    f_reclass = None
    if cur is not None and row.total_debt:
        f_reclass = cur / row.total_debt > 0.5
    # revolver balance up >= 25% and >= $10m vs a year earlier
    f_rev = None
    rv = px.get("x_revolver")
    if rv:
        now = bdp._select_pit_stock(rv, as_of)
        then = bdp._select_pit_stock(rv, as_of - timedelta(days=365))
        if now is not None and then is not None:
            f_rev = (now - then) >= 10_000_000 and now >= 1.25 * max(then, 1.0)
    return {"f_stretch": b(f_stretch), "f_cashint": b(f_cashint), "f_cov_lt1": b(f_cov),
            "f_runway_lt12": b(f_runway), "f_neg_equity": b(f_negeq), "f_current_ratio_lt1": b(f_cr),
            "f_debt_reclass": b(f_reclass), "f_revolver_draw": b(f_rev)}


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
                "fg_rm_gap", "scf_share", "fy_end"]
    flag_cols = ["f_stretch", "f_cashint", "f_cov_lt1", "f_runway_lt12", "f_neg_equity",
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
