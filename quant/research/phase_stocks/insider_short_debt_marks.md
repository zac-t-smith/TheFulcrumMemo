# Insider trades, short interest and fund marks on debt as distress signals

Run January 1, 2027. Question: do any of three free data sets improve the Distress Radar ranking beyond filings plus stock price, or pick the beaten-down names that rebound?

**Answer: none of the three improves the ranking. Fund marks on debt looked helpful for companies with no traded stock in a first test, but that did not survive a stricter re-test (section 4). None of them finds rebounds reliably.**

## Data

| Data set | Source | Coverage here |
|---|---|---|
| Insider trades (open-market buys and sells, Forms 4) | SEC Insider Transactions Data Sets | 4,539 companies, 2011 to 2026 |
| Short interest (twice a month) | FINRA equity short interest files | 3,446 companies, 2018 to 2026 |
| Fund marks on bonds and loans | SEC Form N-PORT Data Sets | 2,173 companies, late 2019 to 2026 |

Every measure uses only what was public at the quarter-end being scored (insider trades by filing month, short interest 11 days after settlement, fund marks from the date the fund report was filed). The benchmark is the out-of-sample filings-plus-price score from `price_signal_and_due_dates.md`.

## 1. Ranking who gets worse (12 months ahead, out of sample)

AUC of filings plus price, then with the new data added. The bracket is the 95% range of the gain.

| Move | Insider trades | Short interest | Fund debt marks |
|---|---|---|---|
| Healthy gets worse | no gain | 0.838 to 0.826 (-0.015 to -0.007) | 0.835 to 0.834 (-0.006 to +0.004) |
| Strained gets worse | 0.771 to 0.775 (-0.004 to +0.010) | 0.827 to 0.820 (-0.018 to +0.003) | 0.861 to 0.849 (-0.035 to +0.014) |
| Distressed to restructuring or court | no gain | 0.789 to 0.734 (-0.074 to -0.039) | too few cases |
| Restructuring to court | 0.792 to 0.791 (-0.013 to +0.007) | too few cases | too few cases |
| Anyone to court | 0.944 to 0.946 (0.000 to +0.004) | 0.962 to 0.943 (-0.028 to -0.013) | 0.985 to 0.962 (-0.034 to -0.012) |

Why: each of these is mostly a restatement of the stock price. Heavy short interest and low debt marks sit on companies whose stock has already fallen. Insider selling marks healthy companies (executives with valuable stock sell it), and insider buying is too rare in troubled names to move a ranking.

Debt marks are informative on their own. Among strained companies, 43% got worse within a year when the lowest fund mark was under 60, against 2% when it was above 99. The stock already says the same thing.

## 2. Fund marks as a stand-in where there is no stock price

About one ranked company in twelve has no traded stock (private companies with public debt, subsidiaries). For those the ranking uses filings only. In the 2020 to 2025 test:

| Move, companies with no stock price | Filings only | Filings plus fund mark | 95% range of gain |
|---|---|---|---|
| Strained gets worse (630 rows, 150 companies, 37 cases) | 0.809 | 0.889 | +0.023 to +0.140 |
| Anyone to court (2,414 rows, 381 companies, 23 cases) | 0.968 | 0.985 | +0.006 to +0.031 |

Court within 12 months, no stock price: 23% when the lowest mark was 70 or less (16 of 70), 0.2% above 85. The case counts are small, so treat this as promising, not proven.

A real build needs one fix first. The raw mark also falls when interest rates rise, so long low-coupon bonds of sound companies show marks in the 50s to 70s. The mark has to be compared with a same-maturity Treasury or with the mark a year earlier before it goes on the radar. Loan coverage is also thin (about 450 companies a year) because most loans are tagged with a different issuer type in the fund reports; widening that filter would add names.

Lead time before court (51 filers with fund marks since mid-2021): the stock was down 50% first in 48% of cases, the mark was under 90 first in 24%, same quarter in 29%. Debt marks do not see trouble earlier than the stock.

## 4. Re-test of the stand-in with the interest-rate fix (later on January 1)

The fund reports were pulled again with each holding's coupon and maturity, and loans of any issuer type (833 companies with loans, up from about 450). Each mark became a spread over Treasuries: the yield the mark implies, less the Treasury yield for the same term (3-month bills for floating-rate debt). Two stricter rules were also applied: a mark counts only once the SEC's quarterly data-set file holding it is out (what the weekly job would really see, 5 to 8 months old), and the model was refit each year on earlier years only.

**The gain in section 2 did not hold up.** Companies with no stock price, 2021 to 2025, model refit with the spread as an input:

| Move | Now | With spread | 95% range of gain |
|---|---|---|---|
| Healthy gets worse (4,945 rows, 520 cases) | 0.777 | 0.776 | -0.003 to +0.001 |
| Strained gets worse (1,516 rows, 106 cases) | 0.755 | 0.756 | -0.003 to +0.007 |
| Anyone to court (7,106 rows, 72 cases) | 0.919 | 0.920 | 0.000 to +0.003 |

A simple unfitted blend of the current score with the spread also showed no reliable gain (strained gets worse 0.756 to 0.763, range -0.051 to +0.056, 39 cases). The raw unadjusted mark still showed a gain in the blend (0.765 to 0.816), but a measure that works only before the interest-rate effect is removed, on 46 cases, is not one to rank on.

Conclusion: keep fund marks out of the ranking. The mark remains a useful fact to show for a company with no stock (section 2: 23% reached court within a year at 70 or less).

Scripts: `marks_standin.py` (refit), `marks_standin_blend.py` (blend).

## 3. Rebounds (strained or worse, stock down 50% or more in a year)

| Group | Doubled in a year | Halved in a year |
|---|---|---|
| No insider buying in last 6 months | 14% | 35% |
| 3 or more insiders bought | 21% | 28% |
| Same, leaving out 2020: no buying / 3 or more bought | 8% / 11% | 39% / 33% |
| Short interest under 5% of shares | 21% | 27% |
| Short interest over 20% of shares | 14% | 46% |

Cluster insider buying tilts the odds a little, but the quarterly return spread (29% a year, t 1.8, 18 companies a quarter) is not reliable and most of it is 2020. Heavy short interest is not squeeze fuel on average: the most-shorted beaten-down names did worst. GameStop was the exception, not the pattern.

Returns: buying what insiders bought lagged the S&P 500 in every phase. Shorting the most-shorted fifth earned nothing reliable (t under 1).

## What this means for the radar

1. Leave insider trades and short interest out of the ranking.
2. Keep fund debt marks out of the ranking too (section 4). They are worth showing as a fact on pages of companies with no stock.
3. Three tests now agree (price, debt due dates, these): for listed companies the stock price already holds what these market data sets know. Anything earlier has to come from somewhere the market does not watch closely.

## Scripts

`quant/scripts/research/phase_stocks/`: `fetch_signals.py` (downloads, run by the `phase-signals` workflow), `insider.py`, `short_debt.py`, `short_debt_fit.py`. Data: `insider.csv.gz`, `short.csv.gz`, `debt_marks.csv.gz` in this folder.
