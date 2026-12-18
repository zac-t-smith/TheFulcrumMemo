# Deeper distress signals: what holds up

_Generated 2026-12-18 by `quant/scripts/research/deeper_signals_build.py` and `deeper_signals_analyze.py`. Point-in-time SEC XBRL facts; Chapter 11 labels from 8-K Item 1.03._

Panel: 240,514 company-quarters, 6,570 companies, 2014-12-31 to 2026-09-30. Label set: 880 cases.

Signal coverage (share of radar-universe rows where the signal can be computed):

- Cash interest paid / interest expense: 54%
- PIK interest / interest expense: 3%
- Change in days payable: 32%
- Payables stretch (dDPO - dDIO): 24%
- Change in cash conversion cycle: 17%
- Quarterly: change in days payable: 31%
- Quarterly: payables stretch (dDPO - dDIO): 24%
- Quarterly: change in cash conversion cycle: 16%
- Finished goods vs raw materials growth: 14%
- Supplier finance / payables: 1%

## A. Do the new ratios predict Chapter 11 within 12 months?

Universe: 43,989 company-quarters, 2,324 companies, 2017 to 2025-09-29; 569 quarters fall within 12 months of a filing (168 filers). Baseline is the live radar score (average of three percentile ranks): AUC 0.784 on 30,326 rows.

AUC 0.50 is a coin flip; well below 0.50 means the signal points the other way. 'Added to baseline' averages the signal's rank in as a fourth rank, on the rows where both exist; the change column is the gain over the baseline on those same rows, with a 95% interval from resampling companies. 'Inside top decile' asks whether the signal sorts filers from non-filers among names the radar already flags.

| Signal | Rows | Filer-quarters | AUC alone | Baseline same rows | Added to baseline | Change (95% CI) | Inside top decile AUC (n, filers) |
|---|---|---|---|---|---|---|---|
| Cash interest paid / interest expense | 23,426 | 373 | 0.587 | 0.806 | 0.794 | -0.011 (-0.026 to +0.002) | 0.500 (1,753, 124) |
| PIK interest / interest expense | 1,497 | 54 | 0.635 | 0.763 | 0.780 | +0.017 (-0.055 to +0.071) | 0.516 (274, 26) |
| Change in days payable | 13,659 | 303 | 0.494 | 0.813 | 0.799 | -0.014 (-0.032 to +0.003) | 0.530 (975, 90) |
| Payables stretch (dDPO - dDIO) | 10,150 | 245 | 0.522 | 0.831 | 0.812 | -0.020 (-0.032 to -0.004) | 0.642 (690, 76) |
| Change in cash conversion cycle | 7,107 | 161 | 0.471 | 0.838 | 0.814 | -0.024 (-0.044 to -0.002) | 0.373 (523, 52) |
| Quarterly: change in days payable | 13,698 | 284 | 0.559 | 0.818 | 0.824 | +0.006 (-0.007 to +0.018) | 0.573 (954, 78) |
| Quarterly: payables stretch (dDPO - dDIO) | 10,223 | 224 | 0.536 | 0.831 | 0.813 | -0.018 (-0.034 to -0.004) | 0.660 (682, 64) |
| Quarterly: change in cash conversion cycle | 6,970 | 139 | 0.508 | 0.843 | 0.837 | -0.006 (-0.026 to +0.014) | 0.451 (501, 42) |
| Finished goods vs raw materials growth | 5,924 | 102 | 0.522 | 0.848 | 0.838 | -0.010 (-0.032 to +0.011) | 0.482 (449, 35) |
| Supplier finance / payables | 283 | 1 | too few | - | - | - | - |

Filing rate within 12 months by flag (same universe):

| Flag | Quarters on | Filing rate when on | Filing rate when off | Ratio |
|---|---|---|---|---|
| Payables stretched 10+ days vs inventory | 3,070 | 2.3% | 2.2% | 1.0x |
| Quarterly: payables stretched 10+ days vs inventory | 2,461 | 2.5% | 2.1% | 1.2x |
| Cash interest under 75% of expense | 4,200 | 2.5% | 1.4% | 1.8x |
| EBIT / interest below 1x | 22,703 | 2.2% | 0.3% | 8.7x |
| Burning cash, under 12 months runway | 4,016 | 4.5% | 1.5% | 3.0x |
| Negative book equity | 8,739 | 3.0% | 0.9% | 3.4x |
| Current ratio below 1 | 13,890 | 1.8% | 1.1% | 1.6x |
| Over half of debt classified current | 1,420 | 2.0% | 1.3% | 1.6x |
| Revolver balance up 25%+ in a year | 873 | 2.2% | 1.3% | 1.6x |

## D. The filing clock

Clock = how many of these are on: Burning cash, under 12 months of runway; Negative book equity; Current ratio below 1; Revolver balance up 25%+ in a year; Cash interest under 75% of expense. The flags were chosen because section C shows them climbing into a filing, so this table is partly in-sample; treat the pattern, not the exact rates, as the finding.

| Group | Clock | Company-quarters | Filed within 12 months | Filed within 24 months |
|---|---|---|---|---|
| Whole stressed universe | 0 | 21,033 | 0.5% | 1.2% |
| Whole stressed universe | 1 | 15,340 | 1.4% | 2.9% |
| Whole stressed universe | 2 | 6,581 | 2.6% | 4.3% |
| Whole stressed universe | 3+ | 1,035 | 8.0% | 12.0% |
| Radar watchlist (top decile) | 0 | 523 | 3.8% | 7.2% |
| Radar watchlist (top decile) | 1 | 1,033 | 4.6% | 7.8% |
| Radar watchlist (top decile) | 2 | 1,084 | 4.2% | 6.1% |
| Radar watchlist (top decile) | 3+ | 411 | 9.5% | 14.8% |

Clock as a sorter: AUC 0.709 across the stressed universe; AUC 0.568 inside the watchlist (95% interval 0.475 to 0.652, resampling companies).

- 2017 to 2020, inside the watchlist: AUC 0.520; filing rate 7.0% with 2+ flags (610 quarters) vs 5.8% with none (274).
- 2021 onward, inside the watchlist: AUC 0.649; filing rate 4.7% with 2+ flags (885 quarters) vs 1.6% with none (249).

## B. Do finished goods piling up faster than raw materials call a revenue slowdown?

11,041 company-years, 1,633 companies that tag both inventory lines, fiscal years 2011+, revenue of $50m or more. For each year, companies are ranked on the signal and on the next year's outcome; the table shows the average yearly rank correlation and its t-stat across years. A working signal is NEGATIVE here (more finished goods relative to raw materials, weaker revenue next year).

| Signal | Outcome | Avg yearly rank corr | t-stat | Years |
|---|---|---|---|---|
| FG growth minus RM growth | Next-year revenue growth change | -0.007 | -0.7 | 15 |
| FG growth minus RM growth | Next-year revenue growth | -0.014 | -1.2 | 15 |
| Inventory growth minus sales growth (the well-known version) | Next-year revenue growth change | +0.314 | +15.9 | 15 |
| Inventory growth minus sales growth (the well-known version) | Next-year revenue growth | +0.076 | +4.3 | 15 |
| FG minus RM, after removing inventory-to-sales | Next-year revenue growth change | -0.025 | -2.4 | 15 |

Median next-year change in revenue growth by signal quintile (1 = raw materials growing faster, 5 = finished goods growing faster): Q1 -2.6 pts, Q2 -1.1 pts, Q3 -0.5 pts, Q4 -0.7 pts, Q5 -2.9 pts.

Single-company time-series correlation of the signal with next-year revenue growth change: CAT +0.22 (n=16); DE -0.21 (n=13). Small samples; read as colour only.

## C. In what order do the warnings show up before a filing?

199 past filers with at least a year of quarterly history before the petition (liabilities or debt of $250m+). Each cell is the share of those filers with the flag ON at that many months before filing, among filers where the flag could be measured. The last two columns show how common the flag is among companies that never filed: all large-liability companies, and the stressed subset the radar scores. A flag is useful when the filer columns sit well above both.

| Flag | 36m | 24m | 18m | 12m | 6m | 3m | Measured filers | Never-filed, all | Never-filed, stressed | Median first seen (months before) |
|---|---|---|---|---|---|---|---|---|---|---|
| Payables stretched 10+ days vs inventory | 26% | 26% | 31% | 25% | 23% | 25% | 112 | 19% | 22% | 22 |
| Quarterly: payables stretched 10+ days vs inventory | 19% | 31% | 30% | 29% | 26% | 31% | 90 | 20% | 23% | 25 |
| Cash interest under 75% of expense | 17% | 26% | 28% | 30% | 31% | 29% | 132 | 17% | 16% | 28 |
| EBIT / interest below 1x | 76% | 75% | 81% | 82% | 88% | 88% | 186 | 29% | 51% | 34 |
| Burning cash, under 12 months runway | 19% | 20% | 28% | 37% | 40% | 38% | 179 | 11% | 16% | 20 |
| Negative book equity | 17% | 30% | 30% | 35% | 43% | 46% | 195 | 11% | 17% | 25 |
| Current ratio below 1 | 24% | 28% | 32% | 37% | 44% | 49% | 197 | 23% | 31% | 25 |
| Over half of debt classified current | 3% | 1% | 2% | 3% | 4% | 7% | 162 | 4% | 2% | 8 |
| Revolver balance up 25%+ in a year | - | 7% | 13% | 14% | 16% | 14% | 70 | 8% | 7% | 20 |

'First seen' is capped by the 36-month window, so a median near 36 means the flag was usually already on three years out. Annual-report inputs (payables, cash interest) can only change once a year, so their timing is coarser than the quarterly flags.

Lift at 12 months before filing (filer share divided by the never-filed stressed share):

- Burning cash, under 12 months runway: 2.4x (37% of filers vs 16%); ever on in the window for 57% of filers.
- Negative book equity: 2.1x (35% of filers vs 17%); ever on in the window for 56% of filers.
- Revolver balance up 25%+ in a year: 1.8x (14% of filers vs 7%); ever on in the window for 38% of filers.
- Cash interest under 75% of expense: 1.8x (30% of filers vs 16%); ever on in the window for 47% of filers.
- EBIT / interest below 1x: 1.6x (82% of filers vs 51%); ever on in the window for 95% of filers.
- Over half of debt classified current: 1.6x (3% of filers vs 2%); ever on in the window for 18% of filers.
- Quarterly: payables stretched 10+ days vs inventory: 1.3x (29% of filers vs 23%); ever on in the window for 75% of filers.
- Current ratio below 1: 1.2x (37% of filers vs 31%); ever on in the window for 63% of filers.
- Payables stretched 10+ days vs inventory: 1.1x (25% of filers vs 22%); ever on in the window for 50% of filers.

