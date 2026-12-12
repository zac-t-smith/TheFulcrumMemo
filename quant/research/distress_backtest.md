# Fulcrum v5 Phase 4 — Distress Radar backtest (v4)

_Generated 2026-12-12T17:31:45.249384+00:00. Panel (before SIC filter): 240,514 rows; v2 SIC rule: 161,148 rows; v3 SIC rule: 167,760 rows (after in-case drop: 165,448; 2,312 dropped). Filings (2012-2026): 1,592 raw → after registrant-is-debtor filter and case-start collapse: **880 cases** (24 Chapter 22)._

## Label-set composition

Classifier output (all 1,665 Item 1.03 filings before case collapse):

- **Chapter 11:** 1,413
- **Chapter 15 (foreign proceedings):** 12
- **Chapter 7:** 87
- **Receivership:** 151
- **Registrant NOT debtor (parent about subsidiary):** 73 — dropped

After dropping parent-about-subsidiary filings, collapsing to case starts (first Item 1.03 per CIK, with Chapter 22 refilings opening a new case at ≥24-month gap), and the chapter-classifier:

- chapter_11: 710
- chapter_15: 7
- chapter_7: 73
- receivership: 89
- unknown: 1

## Coverage by company — both SIC exclusion rules side-by-side

### v2 rule — exclude SIC 6000-6799

Overall: **287 / 856 (33.5%)** of distinct bankrupt companies appear in the panel in the 24 months before their first petition.
Liabilities ≥ $250m subset: **274 / 308 (89.0%)** covered.

### v3 rule — exclude SIC 6000-6499 and 6798 only

Overall: **292 / 856 (34.1%)** of distinct bankrupt companies appear in the panel in the 24 months before their first petition.
Liabilities ≥ $250m subset: **279 / 308 (90.6%)** covered.

### v3 rule — misses with liabilities ≥ $250m (29 companies)

| Petition | Chapter | Name | CIK | Liabilities | Last debt / source | SIC | Reason |
|---|---|---|---|---:|---|---:|---|
| 2015-03-02 | receivership | DORAL FINANCIAL CORP  (CIK 0000840889) | 0000840889 | $7.8B | $7.4B / total | 6029 | excluded SIC 6029 |
| 2015-09-17 | receivership | AFFIRMATIVE INSURANCE HOLDINGS INC  (CIK 0001282543) | 0001282543 | $448M | $287M / instruments(secured_debt+notes_payable+debt_instrument_carrying) | 6331 | excluded SIC 6331 |
| 2016-02-04 | chapter_11 | RCS Capital Corp  (CIK 0001568832) | 0001568832 | $1.4B | $785M / total | 6211 | excluded SIC 6211 |
| 2017-04-24 | chapter_11 | ADAMS RESOURCES & ENERGY, INC.  (AE)  (CIK 0000002178) | 0000002178 | $291M | — / — | 5172 | no row in 24m pre-petition window |
| 2017-05-04 | receivership | First NBC Bank Holding Co  (CIK 0001496631) | 0001496631 | $4.4B | $302M / total+st | 6022 | excluded SIC 6022 |
| 2017-12-01 | chapter_11 | WALTER INVESTMENT MANAGEMENT CORP  (CIK 0001040719) | 0001040719 | $15.7B | $2.7B / instruments(secured_debt+debt_instrument_carrying) | 6162 | excluded SIC 6162 |
| 2017-12-12 | chapter_11 | J.G. Wentworth Co  (CIK 0001580185) | 0001580185 | $5.1B | — / — | 6199 | excluded SIC 6199 |
| 2018-12-14 | chapter_11 | EMERGENT CAPITAL, INC.  (CIK 0001494448) | 0001494448 | $466M | $167M / instruments(secured_debt+notes_payable)+st | 6311 | excluded SIC 6311 |
| 2019-07-25 | chapter_11 | LendingTree, Inc.  (TREE)  (CIK 0001434621) | 0001434621 | $640M | $439M / split | 6163 | excluded SIC 6163 |
| 2019-09-03 | chapter_11 | RAIT Financial Trust  (CIK 0001045425) | 0001045425 | $665M | $643M / instruments(debt_instrument_carrying) | 6798 | excluded SIC 6798 |
| 2020-11-03 | chapter_11 | PENNSYLVANIA REAL ESTATE INVESTMENT TRUST  (CIK 0000077281) | 0000077281 | $2.0B | $1.0B / instruments(convertible_notes+secured_debt) | 6798 | excluded SIC 6798 |
| 2021-05-19 | chapter_11 | Hospitality Investors Trust, Inc.  (CIK 0001583077) | 0001583077 | $1.4B | $3.7B / instruments(secured_debt+debt_instrument_carrying)+st | 6798 | excluded SIC 6798 |
| 2021-06-14 | chapter_11 | WASHINGTON PRIME GROUP INC.  (CIK 0001594686) | 0001594686 | $3.5B | $5.3B / instruments(senior_notes+secured_debt+notes_payable+debt_instrument_carrying) | 6798 | excluded SIC 6798 |
| 2021-08-12 | chapter_11 | CBL & ASSOCIATES PROPERTIES INC  (CBL)  (CIK 0000910612) | 0000910612 | $4.0B | $3.4B / instruments(debt_instrument_carrying) | 6798 | excluded SIC 6798 |
| 2022-03-01 | chapter_15 | Atlas Financial Holdings, Inc.  (AFHIF)  (CIK 0001539894) | 0001539894 | $406M | $67M / instruments(notes_payable+debt_instrument_carrying)+st | 6331 | excluded SIC 6331 |
| 2022-04-20 | chapter_11 | GWG Holdings, Inc.  (CIK 0001522690) | 0001522690 | $2.1B | $2.4B / instruments(senior_notes+secured_debt+notes_payable)+st | 6311 | excluded SIC 6311 |
| 2022-12-12 | chapter_11 | FedNat Holding Co  (CIK 0001069996) | 0001069996 | $1.2B | $126M / instruments(debt_instrument_carrying)+st | 6331 | excluded SIC 6331 |
| 2022-12-21 | chapter_11 | Core Scientific, Inc./tx  (CORZ, CORZR, CORZW, CORZZ)  (CIK 0001839341) | 0001839341 | $1.4B | — / — | 6199 | excluded SIC 6199 |
| 2023-03-10 | receivership | SVB FINANCIAL GROUP  (SIVBQ)  (CIK 0000719739) | 0000719739 | $197.1B | $16.9B / total+st | 6022 | excluded SIC 6022 |
| 2023-10-13 | chapter_11 | RVL Pharmaceuticals plc  (RVLPQ)  (CIK 0001739426) | 0001739426 | $267M | $434M / split | 2834 | no row in 24m pre-petition window |
| 2024-02-26 | chapter_11 | CorEnergy Infrastructure Trust, Inc.  (CIK 0001347652) | 0001347652 | $254M | $326M / instruments(secured_debt+debt_instrument_carrying) | 6798 | excluded SIC 6798 |
| 2024-03-25 | chapter_11 | CURO Group Holdings Corp.  (CIK 0001711291) | 0001711291 | $2.2B | $2.6B / instruments(debt_instrument_carrying) | 6199 | excluded SIC 6199 |
| 2024-04-29 | receivership | REPUBLIC FIRST BANCORP INC  (FRBK, FRBKQ)  (CIK 0000834285) | 0000834285 | $5.8B | $646M / st_only | 6022 | excluded SIC 6022 |
| 2024-12-03 | chapter_11 | Independence Contract Drilling, Inc.  (ICDI)  (CIK 0001537028) | 0001537028 | $251M | $150M / instruments(debt_instrument_carrying)+st | 1381 | no row in 24m pre-petition window |
| 2024-12-30 | chapter_11 | BIORA THERAPEUTICS, INC.  (BIOR)  (CIK 0001580063) | 0001580063 | $275M | $1M / instruments(other_ltd_noncurrent) | 2834 | no row in 24m pre-petition window |
| 2025-09-17 | receivership | SPI Energy Co., Ltd.  (SPIEF)  (CIK 0001210618) | 0001210618 | $415M | $126M / total+st | 3674 | no row in 24m pre-petition window |
| 2026-05-18 | chapter_11 | Bitcoin Depot Inc.  (BTM, BTMWW)  (CIK 0001901799) | 0001901799 | $333M | — / — | 6199 | excluded SIC 6199 |
| 2026-06-08 | chapter_11 | GoHealth, Inc.  (GOCO)  (CIK 0001808220) | 0001808220 | $993M | $688M / instruments(debt_instrument_carrying) | 6411 | excluded SIC 6411 |
| 2026-06-23 | chapter_11 | SANGAMO THERAPEUTICS, INC  (SGMO)  (CIK 0001001233) | 0001001233 | $268M | — / — | 2836 | no row in 24m pre-petition window |

## Score metrics — v3 SIC rule, full sample

| Score | n rows | base 12m | AUC 12m | AUC 6m | Top-10% prec 12m | Lift 12m | Top-10% prec 6m | Lift 6m | Co. flagged | Median lead (mo) | ≥6m ahead |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Altman Z'' | 130,508 | 0.78% | 0.816 | 0.840 | 3.44% | 4.44× | 2.03% | 5.03× | 158 | 12.5 | 71.52% |
| Coverage (EBIT / Interest) | 127,573 | 0.79% | 0.797 | 0.814 | 2.18% | 2.76× | 1.20% | 2.92× | 127 | 16.3 | 81.89% |
| Net leverage (NetDebt / EBITDA) | 116,642 | 0.82% | 0.823 | 0.842 | 3.62% | 4.44× | 1.98% | 4.75× | 163 | 14.5 | 84.66% |
| Liquidity runway (months) | 22,052 | 2.59% | 0.597 | 0.595 | 3.06% | 1.18× | 1.42% | 1.10× | 38 | 14.0 | 81.58% |
| 24m maturity pressure | 100,974 | 0.72% | 0.598 | 0.611 | 1.40% | 1.94× | 0.69% | 1.86× | 61 | 13.9 | 85.25% |

## Score metrics — v3 SIC rule, common 4-score subset (69,843 rows where altman + coverage + net leverage + maturity pressure are all finite)

Runway excluded from the common subset per spec — it only exists for cash-burners, so requiring it would bias the subset.

| Score | n rows | base 12m | AUC 12m | AUC 6m | Top-10% prec 12m | Lift 12m | Top-10% prec 6m | Lift 6m | Co. flagged | Median lead (mo) | ≥6m ahead |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Altman Z'' | 69,843 | 0.88% | 0.848 | 0.872 | 4.90% | 5.58× | 2.79% | 6.28× | 123 | 12.2 | 77.24% |
| Coverage (EBIT / Interest) | 69,843 | 0.88% | 0.839 | 0.856 | 3.97% | 4.52× | 2.08% | 4.69× | 107 | 15.2 | 84.11% |
| Net leverage (NetDebt / EBITDA) | 69,843 | 0.88% | 0.852 | 0.866 | 4.25% | 4.85× | 2.30% | 5.18× | 110 | 14.6 | 86.36% |
| Liquidity runway (months) | 11,158 | 3.32% | 0.578 | 0.575 | 3.94% | 1.19× | 1.74% | 1.05× | 21 | 11.6 | 85.71% |
| 24m maturity pressure | 69,843 | 0.88% | 0.609 | 0.624 | 2.00% | 2.28× | 1.05% | 2.36× | 60 | 13.1 | 78.33% |

## Score metrics — v2 SIC rule (comparison)

| Score | n rows | base 12m | AUC 12m | AUC 6m | Top-10% prec 12m | Lift 12m | Top-10% prec 6m | Lift 6m | Co. flagged | Median lead (mo) | ≥6m ahead |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Altman Z'' | 129,227 | 0.77% | 0.817 | 0.843 | 3.40% | 4.41× | 2.03% | 5.05× | 155 | 12.8 | 71.61% |
| Coverage (EBIT / Interest) | 124,353 | 0.79% | 0.797 | 0.815 | 2.21% | 2.78× | 1.22% | 2.96× | 125 | 16.3 | 82.40% |
| Net leverage (NetDebt / EBITDA) | 113,599 | 0.82% | 0.825 | 0.845 | 3.76% | 4.58× | 2.06% | 4.92× | 163 | 14.7 | 85.28% |
| Liquidity runway (months) | 21,487 | 2.62% | 0.592 | 0.592 | 3.10% | 1.19× | 1.50% | 1.15× | 37 | 12.1 | 78.38% |
| 24m maturity pressure | 98,592 | 0.72% | 0.594 | 0.606 | 1.36% | 1.90× | 0.69% | 1.87× | 59 | 13.9 | 81.36% |

## Tier rules — v4 (v3 SIC rule, full sample)

Watch tier dropped from v3 — its 0.72% precision was below the base rate, so it was anti-signal. Stressed rebuilt on Altman Z'' percentile rank per quarter (top 5%, excluding Distressed) — floating threshold auto-targets the intended share of universe rows. Distressed unchanged.

| Tier | Rule | Avg rows/qtr | Prec 12m | Lift 12m | Prec 6m | Lift 6m | Co. flagged | Co. in universe | Recall | Median lead (mo) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| distressed | `coverage < 1.0 AND runway < 12m` | 101 | 6.42% | 9.69× | 3.38% | 9.85× | 124 | 294 | 42.18% | 9.4 |
| stressed | `Altman Z'' top 5% within quarter, excluding Distressed` | 112 | 2.30% | 3.48× | 1.49% | 4.33× | 57 | 294 | 19.39% | 5.5 |
| any_tier | `Distressed OR Stressed` | 213 | 4.25% | 6.42× | 2.38% | 6.95× | 168 | 294 | 57.14% | 9.2 |

## Combined score — fair v4 comparison

Three models evaluated on the IDENTICAL rows (79,682 rows from scoring years 2017+ with Altman + Coverage + Net Leverage all present). Features are within-quarter percentile ranks, which handles the heavy outliers in raw coverage/leverage ratios. The logistic's training rule is strict: a training row's 12-month label window must close by January 1 of the prediction year.

| Model | AUC 12m | Lift 12m | AUC 6m | Lift 6m | Top-10% prec 12m | Base rate 12m |
|---|---:|---:|---:|---:|---:|---:|
| Altman Z'' (pctl rank) | 0.839 | 4.91× | 0.860 | 5.58× | 4.05% | 0.83% |
| Avg of 3 pctl ranks (no-fit) | 0.868 | 5.15× | 0.885 | 5.61× | 4.25% | 0.83% |
| Logistic (3 pctl ranks) | 0.863 | 5.08× | 0.883 | 5.70× | 4.19% | 0.83% |

**Best on 12m lift:** Avg of 3 pctl ranks (no-fit) (5.15×).

### Read conventions / caveats

- Lead with **lift**. AUC changes from v2 → v3 are partly a universe change: expanded debt-tag coverage pulled many large-debt names into the panel, including some that were high-signal (Hertz, EFH, Peabody, Caesars Operating). That shifts the base rate and inflates AUC. Lift is base-rate-normalized and travels with the same meaning across panel changes.
- Sign on net leverage and maturity-pressure is flipped so "top decile" always means riskiest.
- `Base 12m/6m` = share of rows in scope whose CIK files a bankruptcy within the forward window.
- `Lift` = top-decile precision ÷ base rate. 1× is random.
- `Recall` (tier table) = fraction of distinct bankrupt companies present in the panel's 24m pre-petition windows whose rows crossed the tier rule.
- `Avg rows/qtr` divides tier rows fired by the 48 quarters in sample.
- Tier rules use only signals the backtest has. Merton PD (>20% → Distressed, 5-20% → Stressed) and EDGAR event flags (Item 1.03 / 2.04 / going concern / RSA / T-3) go on the live radar, not here.
