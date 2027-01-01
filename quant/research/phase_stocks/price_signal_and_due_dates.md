# Price signal and debt due dates: out-of-sample tests

Tested Dec 31, 2026. Research only, not investment advice.

Method: each year 2015-2025 is scored by a model trained only on earlier years. "Price" means 11 measures known at the quarter-end: price level, 1/3/6/12-month change, drop from 3-year high, price swings over 3 and 12 months, market value, debt to debt-plus-market-value, and a simple distance-to-default. AUC is ranking skill (0.5 coin flip, 1.0 perfect). Ranges are 95% intervals for the gain, resampling whole companies.

## 1. Price signal: holds in every phase
Companies that have a price:

| Move within 12 months | Quarters | Events | Filings only | Price only | Filings + price | Gain (95% range) | Riskiest tenth catches |
|---|---|---|---|---|---|---|---|
| Healthy gets worse | 65,413 | 6,512 | 0.778 | 0.759 | 0.814 | +0.031 to +0.041 | 33% to 39% |
| Strained gets worse | 18,468 | 1,471 | 0.750 | 0.799 | 0.810 | +0.048 to +0.075 | 32% to 44% |
| Distressed to restructuring or court | 4,342 | 472 | 0.717 | 0.815 | 0.808 | +0.071 to +0.113 | 24% to 38% |
| Restructuring to court | 1,059 | 129 | 0.761 | 0.824 | 0.798 | +0.012 to +0.062 | 23% to 29% |
| Anyone to court | 89,282 | 972 | 0.926 | 0.954 | 0.960 | +0.027 to +0.042 | 79% to 89% |

The gain is about the same in 2015-19 and 2020-25. Three measures (12-month change, swings, drop from high) give almost all of it. Including companies with no price (about 16% of rows) the gains are a little smaller but all positive.

## 2. How much earlier
A watchlist of the riskiest 5% each quarter (about 100 names), companies with a price, 294 later court filers:

| Months before court | On list: filings only | On list: filings + price |
|---|---|---|
| 3 | 80% | 91% |
| 6 | 65% | 81% |
| 12 | 46% | 65% |
| 18 | 33% | 44% |
| 24 | 28% | 32% |
| 36 | 20% | 26% |

Median first appearance: 14.3 months before court with filings, 16.0 with price added. Ever flagged: 82% vs 92%. Of names on the list, 13.5% vs 16.7% were in court within 12 months.

## 3. When price and filings disagree
Healthy companies, share that got worse within 12 months (average 10%):

| | Price: safest half | Price: riskiest tenth |
|---|---|---|
| Filings: safest half | 1.7% | 15.8% |
| Filings: riskiest tenth | 19.9% | 47.8% |

Strained companies (average 8%): 1.6% when both say safe, 13.5% when only price says risky, 4.6% when only filings say risky, 43.9% when both do.

## 4. Debt due dates: a readable flag, no gain in ranking
Built from repayment schedules in annual and quarterly reports (3,181 companies; about half of company-quarters have one), aged to each quarter.

- Debt due within 24 months greater than cash, unused credit line and two years of free cash flow: strained companies got worse 11.0% of the time vs 5.8% without the flag; distressed 19.8% vs 8.1%; court within a year, any phase, 2.9% vs 0.7%.
- Added to the filing model, the ranking did not improve in any phase (changes within +/-0.01). The model's cash runway, current share of debt and coverage already carry it.

## 5. Other follow-ups
- Settlement fails (how often a stock fails to deliver, a rough proxy for short pressure): alone it ranks court filers at 0.73, but adds nothing once price is in, and shorting high-fail names shows no reliable return after controlling for momentum.
- Shorting the riskiest tenth by filings + price vs the S&P 500 fund, before costs: strained +6.5% a year (t = 0.6), healthy +8.4% (t = 1.3). Still not distinguishable from zero. Price makes the watchlist better, not the trade.

## Limits
- Prices come from SEC fails-to-deliver files with rule-based split adjustment; models use ranks and trees, which blunts bad values.
- The same company appears in many quarters; intervals resample companies to allow for that.
- About 16% of rows have no price (debt-only and unlisted issuers) and fall back to filings.
- Not testable here: bond and loan prices, short interest, insider trades.
