#!/usr/bin/env python3
"""
distress_clock.py: shared definitions for the Distress Radar "filing clock".

The radar score says WHO is stressed. The clock counts balance-sheet flags that
become more common as a Chapter 11 filing approaches (quant/research/
deeper_signals.md, section C). Both the research backtest and the live
watchlist import from here so the definitions cannot drift.

Everything is point-in-time: a fact counts only if FILED on or before as_of.
"""
from __future__ import annotations

import math
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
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



def cash_interest(px: dict[str, list[bdp.Fact]], as_of: date) -> tuple[float | None, float | None, date | None]:
    """(cash interest paid / interest expense, PIK / interest expense, fiscal-year end), same FY for each leg."""
    exp = fy_series(px.get("x_int_expense"), as_of)
    paid = fy_series(px.get("x_int_paid"), as_of)
    pik = fy_series(px.get("x_pik"), as_of)
    ends = sorted((e for e in exp if as_of - e <= timedelta(days=500)), reverse=True)
    if not ends:
        return (None, None, None)
    e = ends[0]
    ex = exp[e]
    ratio = share = None
    if ex is not None and ex >= MIN_INTEREST:
        pk = near_key(paid, e, 5)
        if pk is not None and paid[pk] >= 0:
            ratio = min(paid[pk] / ex, 3.0)
        kk = near_key(pik, e, 5)
        if kk is not None and pik[kk] >= 0:
            share = min(pik[kk] / ex, 3.0)
    return (ratio, share, e)


# Flags that climb into a filing; the clock is how many are on.
CLOCK_FLAGS = {
    "f_runway_lt12": "Burning cash, under 12 months of runway",
    "f_neg_equity": "Negative book equity",
    "f_current_ratio_lt1": "Current ratio below 1",
    "f_revolver_draw": "Revolver balance up 25%+ in a year",
    "f_cashint": "Cash interest under 75% of expense",
}


def clock_count(fl: dict[str, int | None]) -> int:
    return sum(1 for k in CLOCK_FLAGS if fl.get(k) == 1)


def flags(row: bdp.PanelRow, sig: dict, packed: dict, px: dict, as_of: date) -> dict[str, int | None]:
    """1 = on, 0 = off, None = inputs missing."""
    def b(cond):
        return None if cond is None else int(cond)

    st = sig.get("stretch") if sig.get("stretch") is not None else sig.get("d_dpo")
    f_stretch = None if st is None else st >= STRETCH_DAYS
    qst = sig.get("q_stretch")
    f_q_stretch = None if qst is None else qst >= STRETCH_DAYS
    cir = sig.get("cash_int_ratio")
    f_cashint = None if cir is None else cir < CASH_INT_FLOOR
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
    return {"f_stretch": b(f_stretch), "f_q_stretch": b(f_q_stretch), "f_cashint": b(f_cashint), "f_cov_lt1": b(f_cov),
            "f_runway_lt12": b(f_runway), "f_neg_equity": b(f_negeq), "f_current_ratio_lt1": b(f_cr),
            "f_debt_reclass": b(f_reclass), "f_revolver_draw": b(f_rev)}


