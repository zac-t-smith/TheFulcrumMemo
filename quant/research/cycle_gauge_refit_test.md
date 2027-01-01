# Credit-cycle gauge: refit and accuracy test (29 Dec 2026)

Script: `quant/scripts/research/cycle_gauge_refit_test.py`. Numbers: `cycle_gauge_refit_test.json`.

## What was checked

1. **Reproduction.** A fresh fit on the repo's data gives the shipped numbers exactly: walk-forward AUC 0.732 on 249 scored months, base rate 13.7%.
2. **Staleness (a bug, fixed).** `build_monthly_table` stopped the month grid at the newest EBP date. EBP is dated the first of its month, so the grid ended a month early, and with the 31-day publication lag the "current" reading for October used the September EBP (-0.38) while the November print (-0.07) was already public. The grid now runs to the newest complete month. Backtest numbers are unchanged because only an unlabelled row is added.
3. **Nowcast (new).** Same model, fit on all labelled months, read with the newest EBP and the curve to the last trading day.

| Reading | EBP used | Probability | Band |
|---|---|---|---|
| Shipped (Oct month-end) | Sep, -0.38 | 9.6% | Moderate |
| Nov month-end (after fix) | Oct, -0.26 | 11.8% (12.1% walk-forward) | Moderate |
| Nowcast, 24 Dec | Nov, -0.07 | 15.6%, range 6% to 32% | Moderate |

At today's curve input (18-month low of 10Y-3M is -0.17) EBP would need to reach about +0.11 for Elevated and +0.68 for High. EBP has risen three months running.

## How far to trust it

- Six separate upturn starts since 2000 (2000-01, 2006-09, 2015-01, 2018-12, 2022-06, 2022-09).
- AUC with years resampled: 0.55 to 0.86 (5th to 95th percentile).
- By era: 0.88 in 2000-09, 0.75 in 2010-19, 0.16 since 2020 (2 positive months of 63). Charge-offs did rise from 0.16% to 0.55% over the 2022-26 red stretch, but slowly, so the 12-month +0.25pp label rarely fired. The test cannot separate "years early" from "wrong".
- Calibration is poor: Brier skill -0.61 against the base rate. Months scored above 41% saw an onset 17.5% of the time. The output ranks; it is not a probability.

## Exploratory inputs (not adopted)

Walk-forward AUC on the same 249 months, baseline 0.732:

| Added input | With baseline | Alone |
|---|---|---|
| 12-month change in the 3-month bill | 0.713 | 0.193 |
| 3-month change in EBP | 0.729 | 0.526 |
| 6-month change in BAA spread | 0.722 | 0.589 |

None helps. The bill change alone is strongly inverse: charge-off upturns follow rate cuts, not hikes, at a 12-month horizon. The high-yield and CCC series in the repo go back only three years (FRED's licence limit), so they cannot be backtested here. For context, on 24 Dec HY OAS was 353 bps (92nd percentile of three years; 284 a year earlier) and CCC 1,336 bps (96th; 875 a year earlier).

## The label today

CORBLACBS was 0.55% in Q3 2026, down 0.02 over four quarters. No upturn is under way in bank business-loan charge-offs as of the last print.
