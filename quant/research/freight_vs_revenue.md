# Freight data vs. company revenue: lead, coincident or lagging?

_Generated 2026-12-18 by `quant/scripts/research/freight_vs_revenue.py`._

Revenue: SEC XBRL quarterly facts (Q4 derived from fiscal year). Freight and housing: monthly FRED series, YoY %, averaged over each company's own fiscal quarter, shifted by the lag. Sample: quarters ending 2011+, COVID base-effect quarters (period ends Mar 2020 to Jul 2021) excluded unless noted.

**Two tests.** *Level* correlates revenue YoY with freight YoY; it is flattered by shared trends. *Accel* correlates the quarter-to-quarter change in each YoY; that is the test that matters for calling a beat or a slowdown. |t| ≥ 2 is roughly significant, but with ~50 quarters and 6 series x 5 lags per company, expect a few false positives by chance.

## Coverage

| Ticker | Quarters | First | Last |
|---|---|---|---|
| HD | 64 | 2011-01-30 | 2026-11-01 |
| LOW | 64 | 2011-01-28 | 2026-10-30 |
| CAT | 64 | 2011-03-30 | 2026-09-30 |
| DE | 66 | 2011-01-31 | 2026-11-01 |
| GM | 63 | 2011-03-31 | 2026-09-30 |

## Best lag per company and series (accel test, ex-COVID)

| Ticker | Series | Best lag | r accel | t | r level | n |
|---|---|---|---|---|---|---|
| HD | TRUCKD11 | freight lags 1Q | +0.24 | +1.8 | +0.45 | 56 |
| HD | FRGSHPUSM649NCIS | freight leads 2Q | +0.29 | +1.6 | +0.45 | 30 |
| HD | RAILFRTCARLOADSD11 | freight leads 1Q | +0.12 | +0.9 | +0.06 | 57 |
| HD | TSIFRGHT | freight leads 2Q | +0.17 | +1.3 | +0.06 | 57 |
| HD | HOUST | freight lags 2Q | -0.17 | -1.3 | +0.08 | 55 |
| HD | PERMIT | freight lags 2Q | -0.10 | -0.7 | +0.10 | 55 |
| LOW | TRUCKD11 | freight lags 2Q | -0.21 | -1.6 | +0.27 | 55 |
| LOW | FRGSHPUSM649NCIS | freight leads 2Q | +0.28 | +1.6 | +0.18 | 31 |
| LOW | RAILFRTCARLOADSD11 | freight lags 1Q | +0.20 | +1.5 | +0.13 | 56 |
| LOW | TSIFRGHT | freight leads 2Q | +0.17 | +1.3 | +0.09 | 57 |
| LOW | HOUST | freight lags 1Q | -0.26 | -2.0 | +0.08 | 56 |
| LOW | PERMIT | freight lags 1Q | -0.22 | -1.6 | +0.12 | 56 |
| CAT | TRUCKD11 | freight leads 1Q | +0.26 | +2.0 | +0.27 | 56 |
| CAT | FRGSHPUSM649NCIS | freight lags 2Q | +0.27 | +1.5 | +0.46 | 32 |
| CAT | RAILFRTCARLOADSD11 | coincident | +0.25 | +1.9 | +0.56 | 56 |
| CAT | TSIFRGHT | freight leads 1Q | +0.25 | +1.9 | +0.49 | 56 |
| CAT | HOUST | coincident | -0.25 | -1.9 | -0.31 | 56 |
| CAT | PERMIT | coincident | -0.30 ** | -2.3 | -0.30 | 56 |
| DE | TRUCKD11 | coincident | +0.20 | +1.5 | +0.39 | 59 |
| DE | FRGSHPUSM649NCIS | coincident | +0.30 | +1.7 | +0.60 | 32 |
| DE | RAILFRTCARLOADSD11 | freight lags 1Q | +0.23 | +1.7 | +0.33 | 58 |
| DE | TSIFRGHT | coincident | +0.18 | +1.3 | +0.45 | 59 |
| DE | HOUST | freight lags 2Q | -0.23 | -1.7 | -0.06 | 57 |
| DE | PERMIT | freight lags 1Q | -0.28 ** | -2.2 | -0.09 | 58 |
| GM | TRUCKD11 | freight lags 2Q | +0.29 ** | +2.2 | -0.10 | 53 |
| GM | FRGSHPUSM649NCIS | coincident | +0.32 | +1.8 | -0.05 | 31 |
| GM | RAILFRTCARLOADSD11 | freight lags 2Q | +0.30 ** | +2.2 | +0.29 | 53 |
| GM | TSIFRGHT | freight lags 2Q | +0.29 ** | +2.2 | +0.00 | 53 |
| GM | HOUST | coincident | -0.20 | -1.5 | -0.39 | 55 |
| GM | PERMIT | freight lags 1Q | -0.24 | -1.8 | -0.37 | 55 |

## Full lag profile (accel r, ex-COVID)

Columns run from freight lagging 2 quarters to freight leading 2 quarters.

| Ticker | Series | freight lags 2Q | freight lags 1Q | coincident | freight leads 1Q | freight leads 2Q |
|---|---|---|---|---|---|---|
| HD | TRUCKD11 | +0.16 | +0.24 | +0.07 | -0.08 | +0.03 |
| HD | FRGSHPUSM649NCIS | +0.01 | +0.18 | +0.03 | +0.10 | +0.29 |
| HD | RAILFRTCARLOADSD11 | +0.10 | +0.07 | -0.10 | +0.12 | +0.10 |
| HD | TSIFRGHT | +0.08 | +0.17 | -0.02 | +0.00 | +0.17 |
| HD | HOUST | -0.17 | +0.11 | -0.01 | +0.02 | +0.11 |
| HD | PERMIT | -0.10 | -0.05 | +0.10 | +0.03 | +0.09 |
| LOW | TRUCKD11 | -0.21 | +0.05 | +0.14 | +0.18 | +0.15 |
| LOW | FRGSHPUSM649NCIS | -0.05 | -0.03 | +0.02 | +0.20 | +0.28 |
| LOW | RAILFRTCARLOADSD11 | +0.07 | +0.20 | +0.01 | +0.16 | +0.04 |
| LOW | TSIFRGHT | -0.15 | +0.16 | -0.10 | +0.14 | +0.17 |
| LOW | HOUST | -0.01 | -0.26 | +0.02 | +0.04 | +0.11 |
| LOW | PERMIT | +0.05 | -0.22 | -0.13 | +0.08 | +0.17 |
| CAT | TRUCKD11 | -0.01 | +0.01 | +0.13 | +0.26 | -0.01 |
| CAT | FRGSHPUSM649NCIS | +0.27 | +0.14 | +0.27 | +0.16 | +0.07 |
| CAT | RAILFRTCARLOADSD11 | -0.02 | +0.18 | +0.25 | +0.16 | +0.18 |
| CAT | TSIFRGHT | +0.07 | +0.14 | +0.23 | +0.25 | +0.04 |
| CAT | HOUST | +0.15 | -0.12 | -0.25 | -0.06 | -0.08 |
| CAT | PERMIT | +0.03 | +0.05 | -0.30 | -0.10 | -0.05 |
| DE | TRUCKD11 | -0.11 | +0.13 | +0.20 | +0.14 | +0.14 |
| DE | FRGSHPUSM649NCIS | -0.02 | +0.26 | +0.30 | +0.16 | -0.26 |
| DE | RAILFRTCARLOADSD11 | +0.15 | +0.23 | +0.04 | +0.11 | -0.02 |
| DE | TSIFRGHT | +0.04 | +0.11 | +0.18 | +0.14 | +0.06 |
| DE | HOUST | -0.23 | -0.06 | -0.02 | -0.07 | +0.04 |
| DE | PERMIT | -0.18 | -0.28 | +0.04 | +0.03 | -0.01 |
| GM | TRUCKD11 | +0.29 | -0.13 | +0.09 | +0.24 | -0.06 |
| GM | FRGSHPUSM649NCIS | +0.22 | -0.17 | +0.32 | -0.22 | -0.11 |
| GM | RAILFRTCARLOADSD11 | +0.30 | -0.17 | +0.23 | -0.20 | -0.10 |
| GM | TSIFRGHT | +0.29 | -0.22 | +0.16 | +0.07 | -0.05 |
| GM | HOUST | +0.02 | -0.17 | -0.20 | -0.06 | -0.04 |
| GM | PERMIT | -0.09 | -0.24 | +0.02 | -0.21 | -0.04 |

## Out-of-sample direction check

For each ticker's strongest *leading-or-coincident* freight series (lag 0..+2, accel test), fit on quarters ending before 2019 and score 2022+ quarters: did the model call whether revenue growth sped up or slowed down vs. the prior quarter? 50% is a coin flip.

| Ticker | Series | Lag | Test quarters | Direction hit rate |
|---|---|---|---|---|
| HD | FRGSHPUSM649NCIS | freight leads 2Q | 20 | - |
| LOW | FRGSHPUSM649NCIS | freight leads 2Q | 20 | - |
| CAT | PERMIT | coincident | 19 | 53% |
| DE | FRGSHPUSM649NCIS | coincident | 20 | - |
| GM | FRGSHPUSM649NCIS | coincident | 19 | - |

## Robustness: COVID quarters included (accel r at lag 0)

| Ticker | TRUCKD11 | FRGSHPUSM649NCIS | RAILFRTCARLOADSD11 | TSIFRGHT | HOUST | PERMIT |
|---|---|---|---|---|---|---|
| HD | +0.01 | -0.02 | -0.13 | +0.00 | +0.03 | +0.22 |
| LOW | -0.06 | -0.32 | -0.33 | -0.26 | -0.13 | -0.05 |
| CAT | +0.29 | +0.50 | +0.41 | +0.40 | +0.07 | +0.03 |
| DE | +0.31 | +0.47 | +0.24 | +0.35 | +0.12 | +0.21 |
| GM | +0.45 | +0.82 | +0.75 | +0.63 | +0.61 | +0.53 |

## Series

- `TRUCKD11`: ATA truck tonnage index (SA)
- `FRGSHPUSM649NCIS`: Cass Freight Index: shipments
- `RAILFRTCARLOADSD11`: Rail freight carloads
- `TSIFRGHT`: BTS Freight Transportation Services Index
- `HOUST`: Housing starts
- `PERMIT`: Building permits
