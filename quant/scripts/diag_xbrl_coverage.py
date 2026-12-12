"""
diag_xbrl_coverage.py — why can't the Distress Radar score a company?

For every non-financial filer in today's panel (debt or liabilities >= $250m,
filed XBRL in the last 7 months), reports which inputs to the three score
features are missing, and which candidate us-gaap tags those companies DO
report with recent facts. Used to pick XBRL fallbacks from data, not guesses.

Writes quant/research/xbrl_coverage_diag.md.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_distress_panel as bdp  # noqa: E402

PATTERNS = {
    "operating_income": re.compile(r"OperatingIncome|IncomeLossFromContinuingOperationsBefore|OperatingExpenses$|CostsAndExpenses$|Revenues?$"),
    "interest_expense": re.compile(r"Interest(Expense|Paid)"),
    "depreciation_amortization": re.compile(r"Depreciation|Amortization"),
    "assets_current": re.compile(r"AssetsCurrent"),
    "liabilities_current": re.compile(r"LiabilitiesCurrent"),
    "retained_earnings": re.compile(r"RetainedEarnings|AccumulatedDeficit"),
    "stockholders_equity": re.compile(r"StockholdersEquity|PartnersCapital|MembersEquity"),
    "liabilities": re.compile(r"^Liabilities"),
}


def recent_tags(facts: dict, as_of: date, pat: re.Pattern) -> list[str]:
    out = []
    for tx in ("us-gaap", "ifrs-full"):
        for tag, node in (facts.get(tx) or {}).items():
            if not pat.search(tag):
                continue
            obs = (node.get("units") or {}).get("USD") or []
            if any((o.get("filed") or "") >= (as_of - timedelta(days=420)).isoformat() for o in obs):
                out.append(tag)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache-dir", default="quant/.cache/sec")
    ap.add_argument("--out", default="quant/research/xbrl_coverage_diag.md")
    args = ap.parse_args()
    today = date.today()
    cache = Path(args.cache_dir)
    sic_map = bdp.load_sic_map(cache / "submissions.zip")

    n_panel = 0
    feat_missing = Counter()
    key_missing = Counter()
    neg_ebitda = 0
    tag_counts: dict[str, Counter] = {k: Counter() for k in PATTERNS}
    examples: dict[str, list[str]] = {k: [] for k in PATTERNS}

    for cik, facts in bdp.iter_companyfacts(cache / "companyfacts.zip"):
        sic, name = sic_map.get(cik, (None, ""))
        if bdp.is_excluded_sic(sic, "v3"):
            continue
        packed = bdp.prepack_cik_facts(facts)
        if not packed:
            continue
        last = max((f.filed for fs in packed.values() for f in fs), default=None)
        if last is None or (today - last).days > 210:
            continue
        row = bdp.compute_row(today, cik, sic, name, packed)
        if row is None:
            continue
        n_panel += 1
        miss_feats = [k for k, v in (("altman", row.altman_z_double_prime), ("coverage", row.coverage),
                                     ("net_leverage", row.net_leverage)) if v is None]
        if not miss_feats:
            continue
        for k in miss_feats:
            feat_missing[k] += 1
        if row.ebitda is not None and row.ebitda <= 0:
            neg_ebitda += 1
        for key in PATTERNS:
            if bdp.extract_pit(packed, key, today) is None:
                key_missing[key] += 1
                tags = recent_tags(facts, today, PATTERNS[key])
                for t in set(tags):
                    tag_counts[key][t] += 1
                if len(examples[key]) < 8:
                    examples[key].append(f"{name} ({cik})")

    lines = [
        f"# XBRL coverage diagnostic — {today}",
        "",
        f"Panel rows today (non-financial, $250m+ debt or liabilities, filed in last 7 months): **{n_panel}**",
        "",
        "## Score features missing",
        "",
        *[f"- {k}: {v}" for k, v in feat_missing.most_common()],
        f"- of which net_leverage missing because EBITDA <= 0: {neg_ebitda}",
        "",
        "## Inputs missing (rows with at least one feature missing)",
        "",
    ]
    for key, cnt in key_missing.most_common():
        lines += [f"### {key}: {cnt} rows", "", "Examples: " + "; ".join(examples[key]), "",
                  "Tags these companies do report (recent facts), most common first:", ""]
        lines += [f"- `{t}`: {c}" for t, c in tag_counts[key].most_common(25)]
        lines.append("")
    Path(args.out).write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:60]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
