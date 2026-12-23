# Distress scoring build, Phase A: results

Window: filings from 2026-09-17 to 2026-12-23. No model calls. Generated from `quant/data/distress_filings.csv` and `quant/data/distress_issuers.csv`.

## Signal rows before and after

| Signal | Before | After |
|---|---:|---:|
| going_concern | 1594 | 1597 |
| 8k_credit_amendment | 0 | 468 |
| 8k_3.01 | 383 | 433 |
| 8k_forbearance | 19 | 302 |
| nt_10q | 299 | 299 |
| 8k_consent_solicitation | 0 | 51 |
| nt_10k | 48 | 48 |
| 8k_4.02 | 43 | 43 |
| 8k_2.04 | 34 | 34 |
| 8k_1.03 | 24 | 25 |
| 8k_supplemental_indenture | 0 | 23 |
| 8k_rsa | 12 | 19 |
| 8k_2.06 | 18 | 18 |
| 8k_missed_payment | 0 | 9 |
| 8k_cro | 0 | 7 |
| 8k_restructuring_advisor | 0 | 6 |
| t3 | 3 | 3 |
| 8k_unrestricted_sub | 0 | 1 |
| **Total rows** | **2477** | **3386** |

Filings: 3207. Issuers: 2120. Issuers with a cluster (2+ signals within 90 days): 721, of which 602 have two or more different signal types.

## Risk flags

Rows with at least one flag: 1689 of 3386. A flag never removes a row.

### early_stage_going_concern: 1003 rows (1003 filings)

- [American Clean Resources Group, Inc.](https://www.sec.gov/Archives/edgar/data/773717/000121390026120297/0001213900-26-120297-index.htm), 10-Q , 2026-11-16, signal `going_concern`
- [Atara Biotherapeutics, Inc.](https://www.sec.gov/Archives/edgar/data/1604464/000110465926125192/0001104659-26-125192-index.htm), 10-Q , 2026-11-10, signal `going_concern`
- [SDR Drone, Inc.](https://www.sec.gov/Archives/edgar/data/1331421/000149315226052636/0001493152-26-052636-index.htm), 10-Q , 2026-11-16, signal `going_concern`
- [SELLAS Life Sciences Group, Inc.](https://www.sec.gov/Archives/edgar/data/1390478/000139047826000020/0001390478-26-000020-index.htm), 10-Q , 2026-11-12, signal `going_concern`
- [Ranger Gold Corp.](https://www.sec.gov/Archives/edgar/data/1434740/000147793226007083/0001477932-26-007083-index.htm), 10-Q , 2026-11-17, signal `going_concern`

### spac_or_shell: 438 rows (437 filings)

- [INTEGRAL TECHNOLOGIES INC](https://www.sec.gov/Archives/edgar/data/1018281/000143774926037377/0001437749-26-037377-index.htm), NT 10-Q , 2026-11-17, signal `nt_10q`
- [Black Hawk Acquisition Corp](https://www.sec.gov/Archives/edgar/data/2000775/000182912626010385/0001829126-26-010385-index.htm), 8-K items 1.01,3.02,9.01, 2026-09-24, signal `8k_forbearance`
- [Spark I Acquisition Corp](https://www.sec.gov/Archives/edgar/data/1884046/000110465926130772/0001104659-26-130772-index.htm), 8-K items 4.02, 2026-11-23, signal `8k_4.02`
- [Pioneer Acquisition I Corp](https://www.sec.gov/Archives/edgar/data/2040381/000182912626012517/0001829126-26-012517-index.htm), 10-Q , 2026-11-16, signal `going_concern`
- [Quantum Leap Acquisition Corp](https://www.sec.gov/Archives/edgar/data/2102155/000121390026120615/0001213900-26-120615-index.htm), 10-Q , 2026-11-16, signal `going_concern`

### exhibit_only_mention: 314 rows (309 filings)

- [Volkswagen Auto Lease Trust 2026-B](https://www.sec.gov/Archives/edgar/data/2149941/000110465926108499/0001104659-26-108499-index.htm), 8-K items 1.01,8.01,9.01, 2026-09-17, signal `8k_forbearance`
- [Franklin BSP Capital Corp](https://www.sec.gov/Archives/edgar/data/1825248/000121390026123058/0001213900-26-123058-index.htm), 8-K items 1.01,2.03,9.01, 2026-11-23, signal `8k_forbearance`
- [Mercedes-Benz Auto Lease Trust 2026-B](https://www.sec.gov/Archives/edgar/data/2151670/000114036126039887/0001140361-26-039887-index.htm), 8-K items 1.01,8.01,9.01, 2026-10-16, signal `8k_forbearance`
- [COLUMBUS MCKINNON CORP](https://www.sec.gov/Archives/edgar/data/1005229/000119312526397298/0001193125-26-397298-index.htm), 8-K items 1.01,2.03,7.01,9.01, 2026-09-22, signal `8k_forbearance`
- [Zcash ETF](https://www.sec.gov/Archives/edgar/data/1720265/000119312526414257/0001193125-26-414257-index.htm), 8-K items 1.01,9.01, 2026-10-05, signal `8k_forbearance`

### routine_amendment: 125 rows (125 filings)

- [LAGO Evergreen Credit](https://www.sec.gov/Archives/edgar/data/2043759/000119312526406949/0001193125-26-406949-index.htm), 8-K items 1.01,2.03,9.01, 2026-09-29, signal `8k_credit_amendment`
- [Silver Point Specialty Lending Fund](https://www.sec.gov/Archives/edgar/data/1646614/000119312526436119/0001193125-26-436119-index.htm), 8-K items 1.01,2.03,8.01,9.01, 2026-10-28, signal `8k_credit_amendment`
- [Workhorse Group Inc.](https://www.sec.gov/Archives/edgar/data/1425287/000162828026068874/0001628280-26-068874-index.htm), 8-K items 1.01,2.03,9.01, 2026-11-02, signal `8k_credit_amendment`
- [Veradigm Inc.](https://www.sec.gov/Archives/edgar/data/1124804/000162828026079722/0001628280-26-079722-index.htm), 8-K items 1.01,2.03,3.03, 2026-12-16, signal `8k_credit_amendment`
- [IES Holdings, Inc.](https://www.sec.gov/Archives/edgar/data/1048268/000149315226045939/0001493152-26-045939-index.htm), 8-K items 1.01,2.01,7.01,9.01, 2026-10-06, signal `8k_credit_amendment`

### bid_price_only: 64 rows (64 filings)

- [ACTUATE THERAPEUTICS, INC.](https://www.sec.gov/Archives/edgar/data/1652935/000168316826009417/0001683168-26-009417-index.htm), 8-K items 3.01, 2026-12-10, signal `8k_3.01`
- [Lucid Diagnostics Inc.](https://www.sec.gov/Archives/edgar/data/1799011/000149315226047404/0001493152-26-047404-index.htm), 8-K items 3.01,9.01, 2026-10-16, signal `8k_3.01`
- [Lakewood-Amedex Biotherapeutics Inc.](https://www.sec.gov/Archives/edgar/data/2079272/000121390026120724/0001213900-26-120724-index.htm), 8-K items 3.01,9.01, 2026-11-16, signal `8k_3.01`
- [HAIN CELESTIAL GROUP INC](https://www.sec.gov/Archives/edgar/data/910406/000119312526405350/0001193125-26-405350-index.htm), 8-K items 3.01,5.02, 2026-09-28, signal `8k_3.01`
- [Datavault AI Inc.](https://www.sec.gov/Archives/edgar/data/1682149/000110465926127230/0001104659-26-127230-index.htm), 8-K items 3.01,8.01,9.01, 2026-11-13, signal `8k_3.01`

### acquired_delisting: 50 rows (50 filings)

- [CBIZ, Inc.](https://www.sec.gov/Archives/edgar/data/944148/000119312526442819/0001193125-26-442819-index.htm), 8-K items 1.02,2.01,3.01,3.03,5.01,5.02,5.03,8.01,9.01, 2026-11-02, signal `8k_3.01`
- [Atkore Inc.](https://www.sec.gov/Archives/edgar/data/1666138/000166613826000041/0001666138-26-000041-index.htm), 8-K items 1.02,2.01,3.01,3.03,5.01,5.02,5.03,9.01, 2026-10-19, signal `8k_3.01`
- [BIOLIFE SOLUTIONS INC](https://www.sec.gov/Archives/edgar/data/834365/000119312526415012/0001193125-26-415012-index.htm), 8-K items 2.01,3.01,3.03,5.01,5.02,5.03,5.07,9.01, 2026-10-06, signal `8k_3.01`
- [Cherry Hill Mortgage Investment Corp](https://www.sec.gov/Archives/edgar/data/1571776/000114036126049043/0001140361-26-049043-index.htm), 8-K items 2.01,3.01,3.03,5.01,5.02,5.03,9.01, 2026-12-21, signal `8k_3.01`
- [LiveRamp Holdings, Inc.](https://www.sec.gov/Archives/edgar/data/733269/000110465926121353/0001104659-26-121353-index.htm), 8-K items 2.01,3.01,3.03,5.01,5.02,5.03,9.01, 2026-11-02, signal `8k_3.01`

### impairment_only: 10 rows (10 filings)

- [Azenta, Inc.](https://www.sec.gov/Archives/edgar/data/933974/000162828026065292/0001628280-26-065292-index.htm), 8-K items 2.05,2.06,9.01, 2026-10-07, signal `8k_2.06`
- [PLAYSTUDIOS, Inc.](https://www.sec.gov/Archives/edgar/data/1823878/000182387826000065/0001823878-26-000065-index.htm), 8-K items 2.06,9.01, 2026-10-06, signal `8k_2.06`
- [PLAYSTUDIOS, Inc.](https://www.sec.gov/Archives/edgar/data/1823878/000182387826000057/0001823878-26-000057-index.htm), 8-K items 2.06,9.01, 2026-09-23, signal `8k_2.06`
- [PLAYSTUDIOS, Inc.](https://www.sec.gov/Archives/edgar/data/1823878/000182387826000076/0001823878-26-000076-index.htm), 8-K items 2.05,2.06, 2026-12-04, signal `8k_2.06`
- [INTERNATIONAL PAPER CO /NEW/](https://www.sec.gov/Archives/edgar/data/51434/000162828026078650/0001628280-26-078650-index.htm), 8-K items 2.01,2.06,5.02,7.01,9.01, 2026-12-11, signal `8k_2.06`

## Top 15 issuers by cluster strength

Strength = 6 per Tier 1 signal type, 3 per Tier 2, 1 per Tier 3 inside the best 90-day window (half weight when every row of that type is flagged), plus 0.5 per extra filing up to 3.

| Issuer | Ticker | Strength | Signals | Types |
|---|---|---:|---:|---|
| MERCER INTERNATIONAL INC. | MERCQ | 29.5 | 15 | 8k_1.03, 8k_3.01, 8k_credit_amendment, 8k_forbearance, 8k_missed_payment, 8k_restructuring_advisor, 8k_rsa, 8k_supplemental_indenture, going_concern, t3 |
| Getty Images Holdings, Inc. | GETYQ | 26.5 | 14 | 8k_1.03, 8k_2.04, 8k_3.01, 8k_credit_amendment, 8k_forbearance, 8k_missed_payment, 8k_restructuring_advisor, 8k_rsa, going_concern, nt_10q |
| Optimum Communications, Inc. | OPTU | 22.5 | 14 | 8k_1.03, 8k_2.04, 8k_4.02, 8k_forbearance, 8k_missed_payment, 8k_rsa, going_concern |
| Childrens Place, Inc. | PLCEQ | 22.5 | 7 | 8k_1.03, 8k_2.04, 8k_3.01, 8k_credit_amendment, 8k_cro, going_concern, nt_10q |
| LiveWire Group, Inc. | LVWR | 22.0 | 9 | 8k_1.03, 8k_2.04, 8k_3.01, 8k_cro, 8k_forbearance, 8k_restructuring_advisor, going_concern |
| AMERICAS CARMART INC | CRMT | 21.5 | 26 | 8k_1.03, 8k_2.04, 8k_3.01, 8k_credit_amendment, 8k_forbearance, 8k_restructuring_advisor, nt_10q |
| Leslie's, Inc. | LESLQ | 21.5 | 15 | 8k_1.03, 8k_2.04, 8k_2.06, 8k_3.01, 8k_credit_amendment, 8k_forbearance, 8k_restructuring_advisor, 8k_rsa, going_concern |
| Karyopharm Therapeutics Inc. | KPTIQ | 19.5 | 10 | 8k_1.03, 8k_2.04, 8k_3.01, 8k_forbearance, 8k_rsa, nt_10q |
| Exyn Technologies, Inc. | EXYN | 15.5 | 7 | 8k_3.01, 8k_4.02, 8k_credit_amendment, going_concern, nt_10q |
| American Resources Corp | AREC | 15.0 | 9 | 8k_3.01, 8k_4.02, going_concern, nt_10q |
| GoPro, Inc. | GPRO | 15.0 | 7 | 8k_3.01, 8k_4.02, going_concern, nt_10q |
| Sports Entertainment Gaming Global Corp | SEGG | 14.5 | 6 | 8k_3.01, 8k_4.02, going_concern, nt_10q |
| OLENOX INDUSTRIES INC. | OLOX | 14.0 | 5 | 8k_3.01, 8k_4.02, going_concern, nt_10q |
| OZ VISION INC. | OZVN | 13.5 | 9 | 8k_4.02, going_concern, nt_10k, nt_10q |
| BX Liquidation, Inc. | BTAIQ | 13.5 | 5 | 8k_1.03, 8k_cro, 8k_rsa, nt_10q |
