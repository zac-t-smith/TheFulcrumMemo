# The tenth close above $1, and two tests added to it

Run January 1, 2027. The first test is idea #11 from an outside brainstorm; the other two were added here.

Nasdaq sends a deficiency notice after 30 straight closes under $1. A company regains compliance with 10 straight closes at $1 or more.

## Answers

1. **Is the tenth close pushed over $1?** No sign of it, but the test is weak: only 35 tenth-day attempts near $1. On that day the stock closed at $1 or more 71% of the time, against 78% on days 7 to 9, closed no nearer the day's high, on no heavier volume, and showed no reversal the next morning.
2. **Is the 30th close under $1 defended?** No sign either, on 43 cases. The stock got back to $1 on 21% of those days against 16% on days 17 to 28; the gap is well inside the noise.
3. **What follows?** This is the finding. Regaining compliance is not a recovery, and a reverse split is worse:

| Event | Cases | Median stock move, next 60 trading days | Lost half or more | Other |
|---|---|---|---|---|
| 30th close under $1 (the notice trigger) | 60 | -27% (-85% over a year) | 22% (72% over a year) | 83% did a reverse split within a year; 8% regained without one |
| Tenth straight close at $1 or more | 167 | -53% | 51% | 76% closed under $1 again within 60 days |
| Reverse split by a stock under $2 | 993 | -77% | 67% | 43% had lost half within 20 days |

## Why the first two tests are weak

Most companies cure a notice with a reverse split, which lifts the price far above $1 at once, so a tenth-day attempt near $1 is rare. A fair test needs delisted companies and several times the cases, and the closing-auction data the idea really calls for is not free.

## Limits

- Only companies still listed on Nasdaq today (1,463 that ever closed under $1), so the worst outcomes, the delistings, are missing. Most cases are from 2023 to 2026.
- Prices are Yahoo Finance daily bars with reverse splits undone; checked on 700 reverse splits (the adjusted close moves a median -6% on the split day, the raw close jumps 12 times). About 1 split in 100 is mis-dated, so medians and shares are reported, not means.
- The notice is inferred from prices (30 straight closes under $1), not read from filings.
- These are tiny stocks. The falls are not a trading result: borrowing them to short is costly or impossible, and that cost is not measured here.

Full tables: `results.md`. Script: `quant/scripts/research/tenth_close/tenth_close.py` (run by the `tenth-close` workflow; only summary tables are saved).
