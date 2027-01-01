# Deferred work — Fulcrum Memo

Maintenance memory for things the project knows it needs to do later but
isn't doing now. Each entry should explain *what* to do, *why* it's
deferred (not just "future work"), and *what triggers* the work.

---

## Sector rotation backtest — original workbook LOST, rebuild scoped

**Status (2026-11-14):** the original sector-rotation workbook
(`quant/data/fulcrum_sector_rotation_backtest.xlsx`) and its driver
script (`quant/scripts/backtest_sector_rotation.py`) are **not present
on the author's machine and not in the repo history**. A home-directory
search across `C:\Users\Amber` returned no file matching
`*sector_rotation*`, `*rotation_backtest*`, or
`backtest_sector_rotation.py`. The only remaining `.xlsx` in the quant
tree is `v4_weight_backtest.xlsx`, which does NOT contain the
Sharpe / drawdown / CAGR / GFC-case-study numbers that previously
sat on the page.

The Panel 2 hardcoded constants (`BACKTEST_METRICS`) have been
**removed from `src/pages/FulcrumIndex.tsx`** rather than left to rot
without a reproducible source. The page copy for Panel 2 now reads
"Backtest being rebuilt from committed code" and shows only the
qualitative Validated / Conditional / Not retained position lists.

**Numbers previously displayed (for reference during rebuild):**
- Window: 2006–2026 (20 years)
- Fulcrum Rotation Portfolio: Sharpe 0.51 / Max DD -31% / CAGR 9.6%
- SPY Buy-and-Hold: Sharpe 0.41 / Max DD -55% / CAGR 11.0%
- GFC case study: Fulcrum +9.6% vs SPY -19.8% (Oct 2007 → Mar 2010)

These are documentation of what was there; the rebuild must re-derive
them from first principles, not target them.

**Rebuild scope.** Land `quant/scripts/backtest_sector_rotation.py`.
It should reconstruct the regime-rotation portfolio from committed
data (quant/data/etf_*.csv + the regime bands from the composite),
using the Validated / Conditional positions already on the page.
Document at the top of the file:

- which ETF is held in each regime (Complacency / Latent Stress /
  Transmission Active / Cycle Imminent)
- rebalance timing (e.g., end-of-month quarter-trigger, or
  immediately-on-regime-change)
- how cash sleeves and transaction costs are handled

Report Sharpe, max drawdown, CAGR, and the Oct 2007 → Mar 2010 window
performance against SPY, with the exact start and end dates driving
the numbers. Zac reviews before any number returns to the page.

**Why removed rather than frozen:** the page's old headline was
"Validated against 20-year backtest," an accuracy claim tied to a
workbook that no longer exists. Leaving the claim in place while
the numbers can't be reproduced is exactly the artifact that erodes
trust when a careful reader asks to see the workbook.

---

## v4 weight rebalance (workbook-pending)

The composite uses v3-style weights (0.40 credit / 0.30 Brent / 0.30 VIX)
with BAA10Y substituted for HY OAS. The v4 weight backtest at
`quant/data/v4_weight_backtest.xlsx` validated this choice against the
proposed alternative weights (0.30 baa / 0.10 baa-velocity / 0.15 brent
/ 0.15 vix / 0.05 dgs10 / 0.10 yield-curve / 0.05 inflation / 0.10
dispersion).

**Status:** v3-style retained based on backtest. The MD callout's
methodology footnote cites this finding.

**When to revisit:** if a new cycle reveals a structural failure of the
current weights (e.g., a credit cycle that fires without VIX or Brent
participation, or a regime where the credit slot saturates while the
composite reads benign), revisit the alternative weights with fresh
backtest evidence.

---

## DGS10 stress component (parked)

`DGS10_BASELINES` is computed (rolling 10y median + 95th percentile) and
exported from `src/data/fulcrumIndex.ts` but not consumed by the
composite calculation. Wiring it in would be a v4 weight rebalance,
which is out of scope per the workbook backtest.

**When to act:** if the v4 weight rebalance is ever revisited (see
above), DGS10 stress would naturally come along with it. Until then,
the export stays as a hook for downstream callers (e.g., the workbook
session) without changing live page behavior.

---

## CCC-BB structural finding (analytical project)

The CCC-BB ratio has sat above the 3.5× canary threshold for the entire
3-year FRED window (median 4.48×). Two competing explanations:

1. **Structural shift in HY composition** — reach-for-yield era diluted
   the BB tier with downgraded former-IG, narrowing BB beta and raising
   the ratio mechanically.
2. **Sustained early-warning of a default cycle that hasn't fully
   materialized** — the framework is correctly flagging stress that the
   headline index has not priced.

**Status:** the page acknowledges both possibilities in the Canary
banner copy. Resolving which is correct requires academic CDS-tier
data and DealStats — not bundled in the current pipeline.

**When to act:** during a workbook session that has access to the
extended data sources. Outcome would be a fifth Finding in the v4
backtest workbook, not a page change.

---

## Brent forward-fill in pipeline

`brentSpotHistory.ts` lags BAA10Y / VIX by 2–3 trading days. The page
truncates `indexData` to `min(latest BAA, latest VIX, latest Brent)` to
avoid a misleadingly low credit-only readout for the latest rows.

**Cleaner alternative:** add a forward-fill rule (≤2 trading days) in
`quant/scripts/fetch_fred_data.py` so Brent's last observation can be
carried into the next BAA observation date.

**Why deferred:** cosmetic. Current truncation handles the case
correctly; the page just shows "as of N-3" instead of "as of N." Not
worth a pipeline change today.

---

## Distress filings feed (daily EDGAR pull): what is not built yet

The feed (`quant/scripts/fetch_distress_filings.py` →
`quant/data/distress_filings.csv` + `src/data/distressRadarFeed.ts`) is a
data layer only. Deliberately left out:

**Wiring the feed into the Distress Radar page.** No component imports
`distressRadarFeed.ts` yet, so it adds nothing to the site bundle. The
page still shows only the weekly balance-sheet watchlist.

**Claude API scoring.** Planned: score each row for how real the distress
is. The feed is shaped for it: `(accession_no, signal)` is a stable key,
`doc_url` points at the one document to read, and `snippet` is a 300-char
excerpt so a first pass can score without opening the filing. Scores
should live in a separate file keyed on that pair, not in the feed.
Token use: score the snippet first and only fetch the document for rows
the snippet cannot settle; never re-score a key that already has a score.

**Second-opinion review (ChatGPT, or the tool Zac called "OpenAI
Astra").** Same key, separate file. Name of the product to be confirmed
when that build starts.

**Signals the endpoint cannot detect reliably:**

- *SC TO-I for debt.* Form type alone does not say whether a tender is
  for debt or equity, and in a 90-day sample every SC TO-I checked was an
  interval or closed-end fund repurchasing its own shares. Needs either a
  fund filter plus a read of the offer document, or the scoring step.
- *8-K 1.01 / 2.03 mentioning "waiver".* The word appears in thousands of
  routine 8-Ks (6,497 matches in 90 days together with the other terms).
  Not a usable signal without reading the text.
- *Going concern, confirmed.* The feed catches 10-K/10-Qs that contain
  both "substantial doubt" and "going concern". It cannot tell "raise
  substantial doubt" from "substantial doubt has been alleviated", and
  it is dominated by shell companies. Rows are kept with the snippet for
  the scoring step to judge.
- *T-3 and NT snippets.* T-3 rows carry no snippet. NT 10-K / NT 10-Q
  snippets are the text that follows the Part III narrative heading of
  Form 12b-25, and are blank when the form is laid out differently.

**Scoring build, Phase A (Dec 2026): what was added, and what stayed out.**

Added: full-text cache (`quant/data/distress_text/`, one JSON per filing),
seven new 8-K signals, false-alarm risk flags, and an issuer roll-up
(`quant/data/distress_issuers.csv`). Rule from Zac: a filing is never
dropped because it looks like a false alarm. It gets a flag and stays.
The two old skip rules (Item 3.01 with a change in control; forbearance
or RSA mentioned only in an exhibit) are gone: those rows are back in the
feed with `acquired_delisting` and `exhibit_only_mention`.

Still out of scope, by Zac's instruction: the Distress Radar page UI, the
ChatGPT / "Astra" second review, and alerts or email.

Signals and flags that are weaker than their names suggest:

- *Unrestricted-subsidiary designations and drop-downs
  (`8k_unrestricted_sub`).* EDGAR 8-K text does not support this well.
  202 8-Ks in the 98-day backfill contain the phrase; almost all are the
  covenant list every indenture summary carries ("limits the ability to
  ... designate unrestricted subsidiaries"). A looser pattern returned 7
  rows, 6 of them that boilerplate. The pattern now requires an actual
  designation or transfer and returns 1 row (Silgan, a lender consent to
  designate a subsidiary). Real drop-downs are rarely announced in these
  words in an 8-K; they surface in 10-Q footnotes, lender litigation and
  press coverage. Treat an empty result as "not visible here", not "not
  happening".
- *Consent solicitations and supplemental indentures.* The matches are
  real, but most are investment-grade exchange offers tied to mergers
  (acquirer swaps the target's notes into its own). The feed cannot tell
  those from a coercive exit consent; that is the scoring step's job.
- *Chief Restructuring Officer (`8k_cro`).* Item 5.02 plus the phrase.
  Catches appointments and departures, but also biographies of new
  directors who once held the title elsewhere.
- *Restructuring advisors (`8k_restructuring_advisor`).* Low volume (6).
  Includes definitions inside plan documents and one company denying a
  press report. Companies rarely disclose an advisor engagement before
  filing.
- *Missed payment (`8k_missed_payment`).* 433 further 8-Ks contain
  "grace period" language only inside credit agreements and indentures
  (exhibits other than EX-99). Those are contract terms, not events, and
  are not made into rows. They are counted in the fetch report.
- *Credit agreement amendments (`8k_credit_amendment`).* Every 8-K with
  Item 1.01 or 2.03 is read once (3,076 in the backfill; the list of
  those already read is `quant/data/distress_text/_checked_8k.txt`). 468
  matched. `routine_amendment` marks the 125 with no waiver, default,
  forbearance, pricing step-up, maturity or collateral wording. It is a
  keyword test on the 8-K's own summary, so an amendment whose real terms
  sit only in the exhibit can be flagged routine wrongly.
- *`early_stage_going_concern`.* "No funded debt" means under $1M across
  18 us-gaap debt tags in the last four calendar-quarter XBRL frames.
  Related-party loans and leases are not counted. A company that tags
  debt with a custom element, or whose fiscal quarter-end falls outside
  the frame window, can be flagged wrongly: 166 of the 698 flagged
  non-shell rows mention a note, lender or credit facility in the
  going-concern passage itself (mostly small convertible or promissory
  notes).
- *`bid_price_only`.* Fires when the Item 3.01 text mentions the bid
  price rule and none of the other deficiency types. A later-stage
  notice (delisting determination, panel hearing) about the same bid
  price problem is still flagged.
- *`impairment_only`.* Looks at the whole 8-K, not just Item 2.06, for
  debt or liquidity words.
- *SC TO-I.* Still not in the feed, for the reason above.
- *Text caps.* 8-K item sections are capped at 8,000 characters, exhibits
  at 15,000, six exhibits per filing (EX-10 and EX-4 first). 209 item
  sections and 1,211 of 1,804 stored exhibits were cut; 204 exhibits were
  over the per-filing limit and not fetched. Each cache entry records
  the original length and whether it was cut.

**Scoring build, Phase B (Dec 2026): test results and open items.**

Two-pass scorer: `quant/scripts/score_distress_filings.py`. Test report:
`quant/research/distress_scoring_phase_b.md` (77 filings, $4.44 on
claude-opus-5-6, $0.058 per filing). Open items it surfaced:

- *Cost against the $25 backlog cap.* 3,207 filings at $0.058 is about
  $185. Pass 2 is 65% of spend and changed 3 of 56 verdicts in the test.
  Decide before Phase C: narrower pass-2 triggers, the Batches API (half
  price, results within a day), or scoring only the highest-priority
  filings until the cap.
- *Pass 1 cannot see the issuer's other filings.* A late 10-Q notice at a
  company that had just withdrawn four years of financials was called a
  likely false alarm. Proposed fix: include the issuer's other signals in
  pass 1.
- *Pass 2 has no extra text for 10-Q, 10-K and NT filings.* The cache
  holds only going-concern passages and the 12b-25 narrative for those.
  A liquidity-section extract would be the next thing to cache.
- *Tags by inference, and boilerplate quotes.* One drop_down tag rested
  on an inferred earlier transaction; one key quote came from
  forward-looking-statements boilerplate. Both are prompt fixes.
- *The verbatim quote check* proves presence, not relevance.

**Unrestricted subsidiaries as an issuer attribute.** The probe in
`quant/research/distress_feed_addenda.md` (section 4) shows 10-Q and 10-K
notes state existing designations as facts (Carvana, Bausch Health,
Optimum, Uniti, EchoStar and others). Not built: a quarterly search that
marks those issuers in `distress_issuers.csv`.

**Pre-engagement footprint (idea from Zac, Dec 23 2026; not built).**
Signals that a company or its lenders have hired restructuring help
before anyone says so. Candidates, in rough order of value per effort:
restructuring counsel named in the "with a copy to" notice blocks of
credit amendments and forbearances (already in the cached exhibits);
agent resignation with Wilmington Savings, GLAS, Alter Domus or Acquiom
as successor; Item 5.02 directors and interim officers with serial
restructuring backgrounds or advisory-firm employers; prepaid retention
bonuses; claims-agent case pages (Kroll, Epiq, Stretto) appearing for a
watchlist name; distressed funds in 13D / 13G filings; new Texas or New
Jersey entities; TRACE bond prices. Website traffic, pitch activity and
LinkedIn moves are not observable.

**Daily workflow notes** (`.github/workflows/distress-filings.yml`):
runs weekdays 13:20 UTC, opens or updates one pull request from
`distress-radar/auto`, never pushes to main. Left for later: a heads-up
(email or issue) when the run fails, beyond the red mark GitHub already
shows; and auto-merging the pull request once the scoring step exists
and the feed is trusted.

**Scoring build, Phase C (Dec 2026): backlog scored, second-reviewer fixes, open items.**

Report: `quant/research/distress_scoring_phase_c.md`. Scorer changes
(prompt version c1): pass 1 sees the issuer's other signals; pass 2 runs
only on unclear, low confidence, or a distress/LME verdict on a filing
that carries a false-alarm flag; the backlog goes through the Message
Batches API in priority order with a cumulative `--total-budget`.

A second reviewer (ChatGPT) checked the first automatic pull request
against the filings. All five of its points held up when re-read against
the cached text, and each is now handled:

- *Old filings listed as new.* The pull-request body now has "Filed in
  the last 5 business days" and a collapsed "Newly ingested, older
  filings".
- *Item 1.03 for a case that already existed.* `existing_case_update`
  flags an Item 1.03 8-K whose petition date is more than 7 days before
  the 8-K, that reports a plan confirmation or effective date, or that
  follows an earlier Item 1.03 8-K from the same issuer.
  `distress_issuers.csv` has a `new_petition_8k_date` column. Limits:
  the petition date is read with a pattern; a subsidiary-only or foreign
  proceeding (Kartoon Studios' Canadian subsidiary, Greenlane's
  subsidiaries' assignments) counts as a new event for the parent.
- *Negating language.* `going_concern_negated`, `regained_compliance`,
  `voluntary_listing_transfer`, `holder_count_only`. Keyword tests on the
  cached text; a filing can say doubt was alleviated about a prior period
  and still raise it now, which is why these are flags and not drops.
- *Bankruptcy warning.* A Tier 3 row whose own text says the company may
  seek protection under bankruptcy or insolvency law is raised to Tier 2
  (`tier_reason = bankruptcy_warning`). Only America's Car-Mart's ten
  forbearance and amendment rows matched in the backfill. The phrase sits
  in the forward-looking-statements paragraph, so it raises the tier but
  the scorer is told not to use it as the key quote.
- *Disputed defaults.* `disputed_default` on Item 2.04 and missed-payment
  rows where the company contests the notice (7 rows).

Still open after Phase C:

- *Strength halving and the new flags.* The issuer roll-up halves a
  signal type's weight when every row of that type carries a flag. That
  now applies to `existing_case_update` and `disputed_default` too, which
  is arguable for an issuer that really is in chapter 11.
- *Cache-read price.* Spend is computed from token usage with the cache
  read price set on the high side, so recorded spend is an upper bound.
- *Feed file size.* `src/data/distressRadarFeed.ts` now holds one score
  per filing in `distressRadarScores` and joins it onto the rows, and is
  about 6.5 MB. Fine while no page imports it; when the page is built,
  load it lazily or ship a trimmed file.
- *Seven 10-Qs with no extracted text* are "unclear" with an unverified
  quote (American Resources x3, Q/C Technologies, KRAKacquisition, Beyond
  Air, Norris Industries). The text cache found no going-concern passage
  to store for them; they need a re-extract, not a re-score.
- *No liquidity-section extract for 10-Q / 10-K / NT filings* (carried
  over from Phase B): pass 2 has little extra text for those forms.
- *Phase D (daily scoring step, $1.00 a day cap, verdict-ordered pull
  request body) is not built.* Waiting on sign-off of Phase C.

Out of scope, unchanged: the Distress Radar page UI, wiring the ChatGPT
review in as an automatic step, alerts or email.

## Phase E, step 1: Codex as the second reader (Dec 24, 2026)

**What was tested.** PR #22 carries `AGENTS.md` (review rules) and
`quant/research/codex_e1/second_read_request.md` (eight filings to read blind from
`quant/data/distress_text/`, with the answer format). One comment, `@codex review for the second-read
request ...`, was posted on the PR at about 8:00 AM Central.

**Result.** No reaction, comment or review from Codex in the seven minutes watched. A working Codex
review acknowledges the comment with an eyes reaction first. So the request did not reach Codex.

**Needs Zac, in ChatGPT settings (not doable from this repo):**

- Open chatgpt.com/settings/code-review, choose `zac-t-smith/TheFulcrumMemo`, and switch on
  "Automatic review" under "Review code". This is what makes Codex answer `@codex review` on a pull
  request. Then comment `@codex review` on PR #22 again (or ask Claude to).

**Open questions the test could not answer until that is on:**

- Whether Codex returns the JSON array a second read needs, or only code-review findings. In GitHub it
  is documented to report P0 and P1 issues only, so it may answer "no issues" and ignore the format.
- Whether Codex answers a comment posted by the workflow's bot account. The test comment was posted
  under Zac's own login. If bot comments are ignored, the daily workflow cannot trigger it unattended.
- Whether the read is blind. A review of the daily filings PR sees Claude's verdicts in the diff and the
  PR body. The test request file keeps them out, but `quant/data/distress_scores.csv` is in the repo
  and only an instruction stops Codex opening it.
- A community report says `@codex` mentions outside of `@codex review` stopped working around
  Dec 14, 2026, with no official reply. Only the review trigger is relied on here.

**Not built.** The compare script, adjudication pass, `distress_reviews.csv` and
`review_agreement.csv` from the Phase E spec wait on a second reader that returns verdicts, from
Codex or from the OpenAI API (needs the `OPENAI_API_KEY` secret and a model choice).

## Auditor changes (8-K Item 4.01), added Dec 24, 2026

Signal `auditor_change`, Tier 2, from the 8-K item tags (exact, not a text match). A 90-day count
before building (Sept 25 to Dec 24, 2026, EDGAR full-text search item tags): 105 filings market-wide,
75 of them at issuers already in the feed, about 6 a week.

The tier never moves. `enrich_distress_filings.py` writes the reasons a change needs attention into
`tier_reason` (joined by `;`): `auditor_resigned`, `auditor_reportable_event`,
`auditor_letter_pending`, `auditor_second_change` (another 4.01 in the prior 12 months, ignoring
follow-ups within 14 days), `auditor_change_near_stress` (a late-filing notice, 4.02, 1.03, 2.04 or
missed payment within 90 days), `auditor_change_near_going_concern` (going-concern language within
90 days, kept separate because it is in about half the feed: in the first test window it alone
marked 18 of 26 changes). Rows with none of these get the risk flag
`routine_auditor_rotation`; a change caused by the audit firm's own merger, closure or bar gets
`auditor_firm_event`. No row is dropped.

**Left out on purpose**
- The scoring prompt is unchanged (still `c1`). Changing it would re-score every filing in the feed.
  The scorer sees the reasons through the existing "Tier note" line. Auditor-specific fields (former
  and new firm, who decided, prior-report qualifications) wait for the next prompt version.
- The "reportable event" rule is sentence-level pattern matching. It will miss an event described
  without the words "reportable event" or "disagreement", and it reads only the 8-K's own text, not
  the Exhibit 16.1 letter.
- The 90-day count was not reconciled against the EDGAR daily index.
