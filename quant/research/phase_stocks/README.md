# What the stock does in each distress phase

Tested Dec 29, 2026. Research only, not investment advice.

**Answer:** the phases predict which companies fail much better than they predict which stocks to short. Bad news is largely in the price already, and the shorts lose to a few huge rebounds.

## 12-month stock return by phase
Entry is the first price after each quarter-end, 2013 to 2025, share price $1 or more. Same company appears in several quarters, so rows are not independent.

| Phase | Company-quarters | Companies | Median | Average | S&P 500 fund | Fell 50%+ | Rose 50%+ |
|---|---|---|---|---|---|---|---|
| Healthy | 76,613 | 3,551 | +5% | +11% | +15% | 7% | 13% |
| Strained | 19,718 | 2,117 | 0% | +14% | +15% | 15% | 19% |
| Strained, riskiest fifth | 3,155 | 794 | -5% | +18% | +15% | 23% | 23% |
| Distressed | 3,831 | 675 | -11% | +7% | +15% | 26% | 19% |
| Restructuring | 994 | 201 | -7% | +15% | +15% | 25% | 19% |
| In court | 454 | 89 | -5% | +4% | +12% | 19% | 15% |

Averages lean on 2020. Starting 2015 and leaving out 2020: strained +5%, distressed -1%, restructuring -2%, against 12-13% for the S&P 500 fund.

## If the company then gets worse within 12 months (known only afterward)
Strained that moved on: median -54%. Strained that went to court: median -97% (129 companies). Strained that did not move: median +2%. Only 1,298 of 19,718 strained quarters (7%) moved on.

## Shorting (3-month holds, equal weight, 2015 on)
Short strained and buy the S&P 500 fund: +4% a year before any costs (t = 0.8). Distressed: +8% (t = 1.2). Riskiest strained fifth: -2% (t = -0.3), worst quarter -39%. None is distinguishable from zero. No historical stock-borrow fees were available; any ordinary fee and trading cost removes the gain.

## Options (modelled, NOT real option prices)
Priced with Black-Scholes at the stock's own trailing volatility; stocks $3 and up, float $100M and up. Real premiums on such stocks are usually richer. The test treats premiums as fair to generous.

| Return on premium, 12 months | At-the-money put | 30% out-of-the-money put | At-the-money call |
|---|---|---|---|
| Strained | -20% | -19% | +31% |
| Strained, riskiest fifth | -24% | -27% | +35% |
| Distressed | -15% | -15% | +7% |
| Restructuring | -12% | -12% | +33% |

Raise the volatility paid by a fifth and strained puts lose 33% to 41%, and calls earn +11%. Call gains lean on 2020: without it, 12-month strained calls earn +6% at trailing volatility and lose 10% at a fifth more. Without 2020, puts are close to break-even at trailing volatility (strained -8%, distressed -1%) and lose 17% to 29% at a fifth more.

## Strained stocks already under $1 (like Teads)
671 company-quarters, 300 companies: median -33% over 12 months, 42% fell by half or more, 23% went to court, but 30% doubled at some month-end. Under $0.25 the sample is 54 companies: median -35%, 23% doubled at some point.

## Limits
- Prices come from SEC fails-to-deliver files (includes delisted and over-the-counter shares). About 77% of strained quarters and 81% of distressed quarters had a price; missing ones may differ.
- Splits were adjusted by rule; the biggest winners were only partly checked by hand, so trust medians and shares over averages.
- The S&P 500 fund return includes dividends and the stock returns do not, which flatters the shorts by the dividend yield (a short seller also pays the dividend).
- Risk fifths come from out-of-sample scores.

## Rerun
Scripts in `quant/scripts/research/phase_stocks/`: `build_prices.py`, `shares.py`, `adj.py`, `ret.py`, `returns_table.py`, `robustness.py`. The last ones read the scratch panel from the phase backtest (`rows.pkl`, `w_*.pkl`).
