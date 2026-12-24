# Distress Radar v2: mockup note

Static mockup on real data (filings through Dec 23, 2026; ratios as of Dec 21). Nothing here is wired into the site, and nothing in `quant/scripts`, `quant/data`, `src` or the workflows changed.

Run it: `python3 build_data.py && python3 -m http.server 8123`, then open http://localhost:8123. Screenshots of every screen are in `quant/screenshots/ui_v2/`; shots of today's live page are in its `current/` folder.

## Decisions for you

1. **Fix stale earnings before the company page ships.** The Radar scores EBIT, interest and EBITDA from the last full fiscal year. JELD-WEN shows -6.2x coverage; its four quarters to September 2026 come to -0.9x. In Q3 2024 the error ran the other way: the Radar read +2.0x while trailing four quarters was -1.1x. Moving to trailing four quarters changes the score, so it needs a new backtest in the pipeline.
2. **Use a five-step level, not a letter rating.** A letter implies a tested default rate and reads like an agency grade. The top tenth files 4.25% of the time within a year, which can't support one. The proposed level says how far along a company is, and the rules are printed on the card. They are untested.
3. **Skip DuckDB for v1.** See the test below.

## What is wrong on today's page

- **Phone:** the table is 820px wide in a 332px box. Names scroll away from their numbers and the Flag column is cut off. The page is 7,972px tall.
- **Raw outliers:** coverage prints as -45514.0x (Syndax), -3730x (Clarus) and -1243x (Joby).
- **Stale filings with no warning:** Scilex, LivePerson and SunPower were read from August filings.
- **Tickers:** 21 names mix warrants, units or preferreds with the common stock.
- **Empty or repeated cells:** 135 of 156 rows show no meaningful leverage, 87 have no flag, 69 no runway and 43 no maturities.
- **No depth:** names link only to EDGAR.

## What we have but don't show

- All 3,236 scored filings from 2,131 companies: verdict, confidence, tags, reason, key quote, what to check next, caution flags.
- 729 filing clusters, and lead times (11 of 15 new petitions had an earlier signal, median 41 days).
- Debt figures for the filing feed, score percentiles, and the 6-month backtest.
- Computed but never published: the other 1,401 scored companies, each ratio's own percentile, and the quarterly ratio history (it sits in a build artifact that expires).

## Data problems the page would expose

- **Debt disagrees by more than 2x for 12 companies** in both files. NEXGEL is $1,358m in one and $1.3m in the other; Healthcare Triangle is $1,024m and $10.7m. These look like unit errors, so some names may not belong in the $250m universe.
- **73 distress or restructuring filings have no debt figure**, so a $25m filter hides them. The mockup says how many it hides.
- **An Item 1.03 8-K can cover only a subsidiary.** Olenox and Amaze read as "In court" although the parent did not file. The scorer should record who filed.
- **Deal stage is a keyword guess** from the filing summary.

## Design choices

- **Today leads with what was filed**, not with a ranked table. $25m+ of debt is the default and the hidden count is always shown.
- **The level sits beside its inputs**, so a reader can see which source drove it.
- **Company page order:** level, what to check next, ratios, filings, debt, peers. The question comes before the evidence.
- **Quotes sit next to the verdict** so a claim can be checked without leaving the page.
- **Explore keeps every filter in the address**, so any view can be shared. On phones, tables become cards.
- **Gaps are labelled.** JELD-WEN is the only company with full ratio charts; I rebuilt its quarters from SEC data. Others say that only today's reading is published.
- **Second-review slots are empty placeholders** on the card, each filing, Explore and Method.

## DuckDB test

One filter over all 3,236 filings (going concern, $100m+ of debt), in the same browser and on this machine:

| | Plain JavaScript | DuckDB-WASM |
|---|---|---|
| Download, compressed | 0.1 MB (index only) | 8.3 MB engine, plus data |
| Ready after, from local disk | 11 ms | 827 ms |
| Each filter | 0.2 ms | 4.3 ms |

DuckDB was timed on a table loaded from CSV. Reading Parquet makes it fetch an extension from another server, which was blocked here. Plain JavaScript still took 2.8 ms at 97,000 rows. Bring DuckDB in if readers need to write their own SQL.

## v1

**Keep:** Today, company page, Explore with five saved queries, Method.

**Cut:**
- Deals as its own page, until the scorer records stage, amount and participation. The "Uptiers and drop-downs" query covers most of it.
- Second-review slots, until that review has run.
- Year-by-year maturities and full peer ratios, until the pipeline publishes them.
- Custom SQL.

**Needs from the pipeline:** quarterly ratio history, all scored companies, each ratio's percentile, and small per-company files so a phone doesn't download everything.
