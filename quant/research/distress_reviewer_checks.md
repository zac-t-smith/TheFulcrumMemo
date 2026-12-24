# Second-reviewer claims on the first automatic pull request: what held up

A second reviewer (ChatGPT) read PR #15 against the filings. Each claim was re-checked against the cached filing
text in `quant/data/distress_text/` before anything was changed. All five held up.

| # | Claim | Checked against | Result | What changed |
|---|---|---|---|---|
| 1 | PR #15 listed filings dated Sep 17 to 23 as new | The PR itself: it was a manual run for that date range | Held up | PR body is split into "Filed in the last 5 business days" and a collapsed "Newly ingested, older filings"; the title counts only the recent ones |
| 2 | Sangamo's Item 1.03 8-K is an asset sale in a case begun June 23, not a new petition | Sangamo 8-K filed 2026-09-21, Item 2.01: "As previously disclosed, on June 23, 2026, Sangamo Therapeutics, Inc. ... filed a voluntary petition for relief (Case No. 26-10989)" | Held up | New flag `existing_case_update` (10 rows). Also caught: Lipella (petition March 30, plan confirmed), BX Liquidation / BioXcel (petition August 27, plan effective), Cumulus (plan effective date), and six follow-up 1.03 8-Ks from issuers that had already filed one |
| 3 | Negating language is not recognised | Samples of each pattern read in the text | Held up | Flags: `going_concern_negated` 88 rows, `regained_compliance` 19, `voluntary_listing_transfer` 19 (General Motors, Dillard's and Nextdoor moving exchanges among them), `holder_count_only` 8. Flags only; no row dropped |
| 4 | America's Car-Mart was Tier 3 while its text warned of bankruptcy | Car-Mart 8-Ks of Sep 18 to Oct 15: "the potential need to seek protection under applicable bankruptcy or insolvency laws" | Held up | Tier 3 rows with that language go to Tier 2 with `tier_reason = bankruptcy_warning`. 10 rows, all Car-Mart. The phrase is in the forward-looking-statements paragraph, so it raises the tier but is barred as a key quote |
| 5 | Dalrada disputes the asserted events of default | Dalrada 8-K filed 2026-09-22, Item 2.04: "The Company disputes the Events of Default asserted by IBS and the amounts demanded in the Default Notices." | Held up | New flag `disputed_default` (7 rows); the scorer is told to treat these as asserted and contingent |

## Lead times, counting only new petitions

19 issuers filed an Item 1.03 8-K in the window. Four only reported steps in a case that began before the window
(Sangamo, Lipella, BX Liquidation, Cumulus) and are left out.

| | Before | Now |
|---|---:|---:|
| Issuers counted | 19 | 15 |
| With an earlier signal in the feed | 12 | 11 |
| No warning | 7 | 4 |
| Median lead, all | 28 days | 39 days |
| Median lead, those with a warning | 42 days | 41 days |

Of the seven "no warning" issuers, three were existing cases and drop out: Sangamo, Lipella and BX Liquidation. The
four that remain: Petros Pharmaceuticals and Leslie's (both on September 30, only 13 days after the feed begins, so
the window could not have shown a warning), Greenlane (assignments for the benefit of creditors by four
subsidiaries) and Kartoon Studios (a Canadian subsidiary's proposal proceeding; the parent is not in the case).
Cumulus, also an existing case, had been counted among those with a warning.

The window is still about 98 days, so every lead is a lower bound. Full table: `distress_feed_addenda.md`, section 3.
