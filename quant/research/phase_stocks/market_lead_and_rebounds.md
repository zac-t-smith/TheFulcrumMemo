# How early the market moves, and what rebounders had in common

Tested Dec 31, 2026 on the phase panel (2013-2025 company-quarters with a price). Research only, not investment advice.

## 1. The stock falls before our flag
Median price change in the 12 months (24 months) before the quarter a company first enters a phase:

| First enters | Companies | 12 months before | 24 months before | 12 months after |
|---|---|---|---|---|
| Strained | 1,279 | -17% | -22% | -1% |
| Distressed | 433 | -46% | -59% | -2% |
| Restructuring | 213 | -67% | -85% | -7% |
| In court | 226 | -96% | -99% | n/a (few still trade) |

Filings reach EDGAR a median 54 days after the quarter ends.

## 2. Price as an input: it sharpens the watchlist
Skill at ranking who gets worse within 12 months (AUC; 0.5 is a coin flip, 1.0 perfect). "With price" adds the one-year price drop and price swings to the filing model by simple rank averaging, with no fitted weights.

| Starting phase | Quarters | Filing model | Price drop alone | With price | Reaches court: model | Reaches court: with price |
|---|---|---|---|---|---|---|
| Healthy | 57,400 | 0.78 | 0.66 | 0.80 | 0.85 | 0.94 |
| Strained | 15,884 | 0.74 | 0.74 | 0.81 | 0.80 | 0.90 |
| Distressed | 3,301 | 0.70 | 0.76 | 0.78 | 0.74 | 0.83 |
| Restructuring | 759 | 0.77 | 0.80 | 0.85 | 0.77 | 0.85 |

Among strained companies, the riskiest tenth caught 31% of those that got worse with the filing model and 41% with price added.

## 3. Rebounders vs failures
Sample: strained, distressed or restructuring, stock down 50%+ over the prior year, price $1+: 3,916 quarters, 1,238 companies. Over the next 12 months 16% doubled, 32% lost half again, median -17%.

- The year mattered most: 59% doubled from 2020 starting points, 3% from 2021. Without 2020: 9% doubled, 37% lost half.
- No balance-sheet measure separated doublers from losers well (best AUC about 0.63-0.65: free cash flow to debt, cash runway, size, Altman Z). Without 2020 even those fade to 0.55-0.59.
- Cash runway under 4 quarters: 9% doubled, 48% lost half. Runway over 8 quarters: 18% and 28%.
- Companies selling stock through at-the-market programs and signing many new material agreements rebounded less (AUC 0.39-0.41 against doubling).
- Shrinking revenue did not hurt the odds; fast-growing revenue did slightly.
- Activist stakes (13D filings) did not help in this sample.
- Not measured: short interest, retail ownership, debt trading prices.

Limits: rule-based split adjustment, overlapping quarters from the same company, 2020 dominates the rebound sample, and about a fifth of strained quarters have no price.
