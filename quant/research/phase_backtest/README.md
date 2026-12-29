# Phase backtest: can filings tell which company moves to the next stage of distress?

_Dec 29 2026. 5,000 non-financial companies with $100m+ of liabilities, 2013 to 2025, data known on each quarter-end only._

**Yes, and better than the current Distress Radar score.** Adding what companies file (listing notices, late filings, going-concern doubt) and how their ratios are moving improves the prediction of every step within 12 months. The biggest gain is the step the radar score handles worst: a strained company tipping into real distress.

![Chart](phase_auc.png)

| Move | Companies that moved | Radar score today | Ratios only | Ratios, changes, filings | Caught in riskiest 10%: radar | Caught in riskiest 10%: phase model |
|---|---:|---:|---:|---:|---:|---:|
| Healthy to strained | 1,980 | 0.68 | 0.75 | **0.77** (0.76 to 0.78) | 21% | 32% |
| Strained to distressed | 563 | 0.60 | 0.70 | **0.75** (0.73 to 0.77) | 12% | 32% |
| Distressed to restructuring | 236 | 0.67 | 0.66 | **0.71** (0.67 to 0.74) | 17% | 23% |
| Restructuring to court | 106 | 0.68 | 0.70 | **0.76** (0.71 to 0.82) | 13% | 26% |
| Any phase to court | 337 | 0.83 | 0.89 | **0.92** (0.90 to 0.93) | 47% | 76% |

AUC is the chance the score ranks a company that moved above one that did not: 0.50 is a coin flip, 1.00 is perfect. Every model was scored only on years after the ones it learned from (2015 to 2025). The range in brackets resamples whole companies. "Radar score today" is the average rank of Altman Z'', coverage and net leverage on last-fiscal-year numbers, the live formula, computed on these same rows. The older 0.87 figure was measured on a different set of companies.

## The phases

| Phase | A company is here when | Reached court within 12 / 24 months |
|---|---|---:|
| Healthy | None of the below | 0.2% / 0.6% |
| Strained | EBIT under 1x interest, or net debt over 6x EBITDA (or negative EBITDA), with debt at 10%+ of assets | 2.2% / 5.0% |
| Distressed | A filing in the last 15 months states going-concern doubt, or a covenant waiver or relief | 7.7% / 12.4% |
| Restructuring | Forbearance, support agreement with creditors, missed interest, default or acceleration in the last 15 months | 11.8% / 16.0% |
| Court | Bankruptcy or receivership (8-K Item 1.03, registrant is the debtor) | |

- The phases order risk correctly, but companies skip steps. Of companies that went to court, 7% still looked healthy at the last quarter-end before filing, 27% were only strained, 36% distressed and 30% restructuring. A year before filing, 24% looked healthy.
- Strain is often not a path anywhere: 26% of strained companies were back to healthy a year later and 53% were still just strained.

## What the signals say at each step

### Healthy to strained

Base rate: 9.6% within 12 months.

| Financial signal | AUC alone | 95% range | 2013-18 / 2019-25 |
|---|---:|---:|---:|
| EBIT / interest | 0.70 | 0.69 to 0.71 | 0.72 / 0.69 |
| Free cash flow / debt | 0.66 | 0.65 to 0.68 | 0.66 / 0.67 |
| Altman Z'' | 0.65 | 0.64 to 0.66 | 0.66 / 0.65 |
| Net debt / EBITDA | 0.64 | 0.63 to 0.65 | 0.65 / 0.62 |
| Market value of float / debt | 0.63 | 0.62 to 0.64 | 0.63 / 0.63 |
| EBITDA / assets | 0.63 | 0.62 to 0.64 | 0.65 / 0.62 |
| Equity / assets | 0.59 | 0.58 to 0.60 | 0.60 / 0.59 |

| Filing in the last 12 months | Moved, with it | Moved, without | Companies with it |
|---|---:|---:|---:|
| Restatement (4.02) | 23.7% | 9.4% | 375 |
| Chief restructuring officer named | 23.9% | 9.6% | 36 |
| Late-filing notice (NT 10-K/Q) | 22.1% | 9.2% | 666 |
| Unregistered share sale (3.02) | 20.0% | 8.6% | 1,605 |
| Exchange listing notice (8-K 3.01) | 19.9% | 9.4% | 602 |
| Auditor change (4.01) | 16.6% | 9.4% | 835 |
| Impairment 8-K (2.06) | 16.4% | 9.5% | 363 |

### Strained to distressed

Base rate: 7.9% within 12 months.

| Financial signal | AUC alone | 95% range | 2013-18 / 2019-25 |
|---|---:|---:|---:|
| Altman Z'' | 0.67 | 0.65 to 0.69 | 0.68 / 0.67 |
| Equity / assets | 0.65 | 0.62 to 0.66 | 0.65 / 0.65 |
| Drop in equity / assets | 0.63 | 0.61 to 0.65 | 0.62 / 0.64 |
| Size (smaller = riskier) | 0.63 | 0.61 to 0.65 | 0.61 / 0.64 |
| Cash runway | 0.62 | 0.60 to 0.64 | 0.60 / 0.63 |
| Market value of float / debt | 0.62 | 0.59 to 0.64 | 0.62 / 0.62 |
| Net debt / EBITDA | 0.61 | 0.59 to 0.63 | 0.65 / 0.59 |

| Filing in the last 12 months | Moved, with it | Moved, without | Companies with it |
|---|---:|---:|---:|
| Exchange listing notice (8-K 3.01) | 25.5% | 6.6% | 492 |
| Late-filing notice (NT 10-K/Q) | 18.9% | 7.1% | 459 |
| Restatement (4.02) | 15.3% | 7.7% | 224 |
| Restructuring adviser named | 12.9% | 7.7% | 251 |
| Auditor change (4.01) | 12.7% | 7.6% | 437 |
| Executive or director change (5.02) | 8.4% | 5.2% | 2,420 |
| Impairment 8-K (2.06) | 5.8% | 8.0% | 239 |

### Distressed to restructuring

Base rate: 11.5% within 12 months.

| Financial signal | AUC alone | 95% range | 2013-18 / 2019-25 |
|---|---:|---:|---:|
| Drop in Altman Z'' | 0.68 | 0.65 to 0.71 | 0.65 / 0.69 |
| Altman Z'' | 0.67 | 0.64 to 0.71 | 0.70 / 0.65 |
| Drop in equity / assets | 0.65 | 0.62 to 0.69 | 0.65 / 0.66 |
| Net debt / EBITDA | 0.65 | 0.62 to 0.69 | 0.69 / 0.62 |
| Rise in debt / assets | 0.65 | 0.61 to 0.69 | 0.67 / 0.64 |
| Equity / assets | 0.63 | 0.59 to 0.68 | 0.71 / 0.60 |
| Cash runway | 0.63 | 0.60 to 0.67 | 0.56 / 0.65 |

| Filing in the last 12 months | Moved, with it | Moved, without | Companies with it |
|---|---:|---:|---:|
| Going-concern doubt | 16.3% | 4.8% | 656 |
| Exchange listing notice (8-K 3.01) | 23.2% | 8.2% | 357 |
| Late-filing notice (NT 10-K/Q) | 18.0% | 9.4% | 340 |
| Chief restructuring officer named | 21.3% | 11.3% | 32 |
| Restructuring adviser named | 20.5% | 10.9% | 108 |
| Restatement (4.02) | 18.6% | 10.9% | 147 |
| Impairment 8-K (2.06) | 18.2% | 11.3% | 40 |
| Covenant relief or waiver | 6.7% | 14.2% | 338 |

### Restructuring to court

Base rate: 11.8% within 12 months.

| Financial signal | AUC alone | 95% range | 2013-18 / 2019-25 |
|---|---:|---:|---:|
| Altman Z'' | 0.75 | 0.70 to 0.80 | 0.77 / 0.73 |
| Drop in Altman Z'' | 0.73 | 0.68 to 0.78 | 0.76 / 0.69 |
| EBITDA / assets | 0.72 | 0.67 to 0.77 | 0.75 / 0.70 |
| Drop in equity / assets | 0.72 | 0.66 to 0.76 | 0.75 / 0.69 |
| Rise in debt / assets | 0.72 | 0.66 to 0.78 | 0.72 / 0.71 |
| Net debt / EBITDA | 0.71 | 0.64 to 0.76 | 0.72 / 0.69 |
| EBIT / interest | 0.70 | 0.66 to 0.74 | 0.75 / 0.68 |

| Filing in the last 12 months | Moved, with it | Moved, without | Companies with it |
|---|---:|---:|---:|
| Exchange listing notice (8-K 3.01) | 25.4% | 6.3% | 189 |
| Going-concern doubt | 22.2% | 7.1% | 176 |
| Executive or director change (5.02) | 12.8% | 5.7% | 368 |
| Missed interest payment | 23.0% | 10.2% | 77 |
| Restructuring adviser named | 19.4% | 10.3% | 105 |
| Restructuring charges (2.05) | 20.7% | 11.0% | 54 |
| Covenant relief or waiver | 12.0% | 11.8% | 41 |

What stands out:

1. **An exchange listing notice is the most useful filing flag from strained onward.** Strained companies with one moved to distress four times as often as those without. The radar does not use it in its score.
2. **Direction matters more once a company is in trouble.** The drop in Altman Z'' or equity over the past year is about as good as the level itself from the distressed phase on. For healthy companies the change adds almost nothing.
3. **Covenant relief is not going-concern doubt.** Distressed companies with covenant relief moved to restructuring half as often as the rest. They should not sit on the same rung.
4. **EBIT / interest is the best signal for healthy companies (0.70) and loses power right after** (0.60 for strained, 0.62 for distressed). Most strained companies already fail it.
5. **Little or no use at any step (AUC 0.55 or less):** payables stretch, cash interest paid versus expense, change in cash, revolver draws (sparse data).

## By horizon (phase model vs radar score)

| Move | 6 months | 12 months | 24 months |
|---|---:|---:|---:|
| Healthy to strained | 0.80 vs 0.69 | 0.77 vs 0.68 | n/a |
| Strained to distressed | 0.75 vs 0.60 | 0.75 vs 0.60 | 0.74 vs 0.60 |
| Distressed to restructuring | 0.75 vs 0.67 | 0.71 vs 0.67 | 0.65 vs 0.66 |
| Restructuring to court | 0.81 vs 0.68 | 0.76 vs 0.68 | 0.73 vs 0.67 |
| Any phase to court | 0.94 vs 0.84 | 0.92 vs 0.83 | 0.88 vs 0.81 |

The closer the event, the better the signals. Past 12 months, distressed to restructuring is no better than the radar score.

## Checks

- Giving each company another company's signals drops every step to a coin flip (0.46 to 0.49), so the test itself is not leaking answers.
- Results hold without 2019 and 2020, for first-time moves only, for $250m+ debt, for companies with a public float, and without biotech. The weak spot is distressed to restructuring: its gain over the radar score is small (0.01 to 0.07 on resampling) and nearly gone for first-time moves (0.70 vs 0.69).
- Company level: 90% of bankrupt companies were in the riskiest 10% at some quarter-end in the year before filing, median 292 days ahead. For strained to distressed it is 44%.

## Limits

- **The last two steps rest on few companies** (236 and 106). Their predicted percentages ran too high: the riskiest tenth was given 45% and 54%, and 26% and 32% actually moved. Use the ranking, not the percentage.
- **Event dates come from rules reading filing text**, not from a person. A hand check of the restructuring names on Dec 28 found about a quarter were wrong (share lock-ups, companies that were the lender). I tightened the rules and reran; the scores barely moved. About one in ten of those names still looks wrong. Covenant relief is the noisiest event, and one that is only described in other words is missed.
- **Distressed exchanges** are caught only when a support agreement, forbearance or missed payment was filed. Exchanges done quietly are missed.
- No share prices or bond prices. The only market input is public float, reported once a year. Prices would probably help most in the last two steps.
- 12% to 20% of companies stop filing within a year (mergers, going private). They count as not moving, so some private-company distress is missed.
- Healthy to strained is partly mechanical: a company near the line is likelier to cross it.

## What this would change on the radar

Replace the single score with a phase plus a rank within that phase; add listing notices, late filings, going-concern doubt and one-year change in Altman Z'' to the score; and separate covenant relief from going-concern doubt. Not built.

Code and rerun steps: `quant/scripts/research/phase/README.md`. Matched filings and how each was read: `hits.csv.gz`, `checked_*.csv.gz`.
