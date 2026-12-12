# RX risk gauge: does the reading lead default waves?

Run 2026-12-12. Monthly, Jan 2000 to Oct 2026. Every reading uses only data published by that month-end.

## How well each reading ranks the next 12 months

| Gauge | AUC: charge-off rise onset | Spearman: charge-off change | Spearman: public Ch11 filings | Spearman: Ch11 acceleration | n (Ch11) |
|---|---|---|---|---|---|
| Cycle Probability, raw (bands at base-rate multiples) | 0.732 | +0.47 | -0.09 | +0.01 | 167 |
| Cycle Probability, expanding percentile | 0.639 | +0.53 | -0.01 | +0.06 | 167 |
| BAA spread percentile (v4 composite core) | 0.484 | -0.22 | +0.50 | +0.21 | 167 |
| Excess Bond Premium percentile | 0.651 | +0.21 | +0.57 | +0.40 | 167 |

## Bands: Cycle Probability, raw (bands at base-rate multiples)

| Band | Months | Share of months | Charge-off onset rate | Avg charge-off change, pp | Avg public Ch11 filings, next 12m | Avg Ch11 acceleration |
|---|---|---|---|---|---|---|
| Low (0.00-0.07) | 146 | 45% | 3% (n=138) | -0.21 (n=146) | 51 (n=85) | -4 |
| Moderate (0.07-0.20) | 29 | 9% | 5% (n=21) | +0.08 (n=22) | 27 (n=12) | -6 |
| Elevated (0.20-0.41) | 34 | 11% | 67% (n=27) | +0.23 (n=26) | 35 (n=15) | -0 |
| High (0.41-1.00) | 113 | 35% | 17% (n=63) | +0.19 (n=113) | 49 (n=55) | -2 |

## Bands: Cycle Probability, expanding percentile

| Band | Months | Share of months | Charge-off onset rate | Avg charge-off change, pp | Avg public Ch11 filings, next 12m | Avg Ch11 acceleration |
|---|---|---|---|---|---|---|
| Low (0.00-0.25) | 54 | 18% | 2% (n=47) | -0.58 (n=54) | 46 (n=4) | +6 |
| Moderate (0.25-0.50) | 81 | 27% | 4% (n=73) | -0.05 (n=80) | 55 (n=48) | +1 |
| Elevated (0.50-0.75) | 115 | 38% | 23% (n=83) | +0.15 (n=101) | 37 (n=75) | -10 |
| High (0.75-1.00) | 49 | 16% | 5% (n=37) | +0.10 (n=49) | 56 (n=40) | +5 |

## Bands: BAA spread percentile (v4 composite core)

| Band | Months | Share of months | Charge-off onset rate | Avg charge-off change, pp | Avg public Ch11 filings, next 12m | Avg Ch11 acceleration |
|---|---|---|---|---|---|---|
| Low (0.00-0.25) | 49 | 15% | 18% (n=39) | +0.12 (n=38) | 40 (n=26) | -14 |
| Moderate (0.25-0.50) | 78 | 24% | 8% (n=74) | +0.06 (n=74) | 40 (n=56) | -1 |
| Elevated (0.50-0.75) | 74 | 23% | 20% (n=71) | -0.08 (n=74) | 45 (n=51) | -7 |
| High (0.75-1.00) | 121 | 38% | 11% (n=65) | -0.05 (n=121) | 68 (n=34) | +13 |

## Bands: Excess Bond Premium percentile

| Band | Months | Share of months | Charge-off onset rate | Avg charge-off change, pp | Avg public Ch11 filings, next 12m | Avg Ch11 acceleration |
|---|---|---|---|---|---|---|
| Low (0.00-0.25) | 69 | 21% | 9% (n=66) | -0.10 (n=66) | 27 (n=27) | -19 |
| Moderate (0.25-0.50) | 105 | 33% | 9% (n=90) | -0.09 (n=93) | 45 (n=70) | -7 |
| Elevated (0.50-0.75) | 67 | 21% | 16% (n=62) | -0.07 (n=67) | 52 (n=49) | +3 |
| High (0.75-1.00) | 81 | 25% | 32% (n=31) | +0.21 (n=81) | 68 (n=21) | +18 |

## Reading 6 and 12 months before each charge-off peak (rise ≥ 0.15pp off the prior-3y low)

| Charge-off peak | Rate | cycle_raw t-12 / t-6 | cycle_prob t-12 / t-6 | baa_pctl t-12 / t-6 | ebp_pctl t-12 / t-6 |
|---|---|---|---|---|---|
| Jul 2002 | 2.24% | 0.99 / 0.35 | n/a / 0.12 | 0.92 / 0.95 | 0.92 / 0.44 |
| Jul 2009 | 2.57% | 0.90 / 1.00 | 0.69 / 0.87 | 0.94 / 1.00 | 0.86 / 1.00 |
| Jul 2016 | 0.45% | 0.00 / 0.01 | 0.33 / 0.46 | 0.79 / 0.91 | 0.63 / 0.83 |
| Apr 2020 | 0.59% | 0.40 / 0.57 | 0.74 / 0.76 | 0.54 / 0.50 | 0.68 / 0.41 |
| Jan 2026 | 0.59% | 0.66 / 0.45 | 0.73 / 0.64 | 0.02 / 0.24 | 0.37 / 0.40 |

## Latest reading

As of Oct 2026:

- Cycle Probability, raw (bands at base-rate multiples): 0.10
- Cycle Probability, expanding percentile: 0.48
- BAA spread percentile (v4 composite core): 0.07
- Excess Bond Premium percentile: 0.13

## Caveats

- Charge-offs are bank business loans (FRED CORBLACBS), a proxy for corporate defaults, not a bond default rate.
- Public Chapter 11 filings come from our EDGAR 8-K pull and start in 2012, so they cover about three default waves (2015-16 energy, 2020 COVID, 2023-24).
- Months overlap (12-month forward windows), so the effective sample is far smaller than the month count.
