// Shared types for the Fulcrum Memo data layer.
//
// Pipeline-emitted files (baaSpreadHistory.ts, hyOasHistory.ts, hygHistory.ts, etc.)
// import DailyDataPoint from here as a type-only import, so the interface is
// declared once and stripped from the bundle by Vite.

export interface DailyDataPoint {
  date: string;   // YYYY-MM-DD
  value: number;  // units depend on the source series — see file header
}

// One distress signal found in one SEC filing. Emitted by
// quant/scripts/fetch_distress_filings.py into distressRadarFeed.ts.
// A filing that trips two signals appears as two rows; the pair
// (accessionNo, signal) is unique and is the key later scoring attaches to.
export type DistressSignal =
  | '8k_1.03'         // 8-K Item 1.03: bankruptcy or receivership
  | 't3'              // Form T-3: indenture qualification (exchange offers, plan debt)
  | '8k_2.04'         // 8-K Item 2.04: acceleration / triggering event on an obligation
  | '8k_3.01'         // 8-K Item 3.01: delisting notice or listing-rule failure
  | 'auditor_change'  // 8-K Item 4.01: the certifying accountant changed
  | '8k_4.02'         // 8-K Item 4.02: prior financials can no longer be relied on
  | 'nt_10k'          // NT 10-K: annual report will be late
  | 'nt_10q'          // NT 10-Q: quarterly report will be late
  | 'going_concern'   // 10-K/10-Q containing "substantial doubt" and "going concern" (text match)
  | '8k_2.06'         // 8-K Item 2.06: material impairment
  | '8k_forbearance'            // 8-K Item 1.01/2.03 mentioning forbearance
  | '8k_rsa'                    // 8-K mentioning a restructuring support agreement
  | '8k_missed_payment'         // 8-K saying a payment was skipped, deferred, or is in a grace period
  | '8k_cro'                    // 8-K Item 5.02 naming a Chief Restructuring Officer
  | '8k_restructuring_advisor'  // 8-K naming restructuring advisors or counsel
  | '8k_credit_amendment'       // 8-K Item 1.01/2.03 amending, waiving or restating a credit agreement
  | '8k_unrestricted_sub'       // 8-K designating, or moving value into, an unrestricted or non-guarantor subsidiary
  | '8k_consent_solicitation'   // 8-K on a consent solicitation or exit consents
  | '8k_supplemental_indenture'; // 8-K on a supplemental indenture tied to consents, waivers or stripped covenants

// Deterministic "this may be a false alarm" markers. A flag never removes a
// filing from the feed; it marks the row for a closer read.
export type DistressRiskFlag =
  | 'spac_or_shell'              // SIC 6770, or the filing's cover page ticks "shell company"
  | 'bid_price_only'             // Item 3.01 about the minimum bid price and nothing else
  | 'acquired_delisting'         // Item 3.01 filed with a change in control (Item 5.01)
  | 'impairment_only'            // Item 2.06 in an 8-K with no debt or liquidity language
  | 'early_stage_going_concern'  // going-concern language at a company reporting under $1M of funded debt
  | 'routine_auditor_rotation'   // Item 4.01 dismissal with nothing else pointing to trouble
  | 'auditor_firm_event'         // Item 4.01 caused by the audit firm's own merger, closure or bar
  | 'routine_amendment'          // credit-agreement change with no waiver, default, pricing, maturity or collateral change
  | 'abs_vehicle'                // asset-backed issuer: SIC 6189 or a securitization-trust name
  | 'fund_or_bdc'                // BDC, closed-end or interval fund, matched by name
  | 'etf'                        // exchange-traded fund or commodity/crypto trust, matched by name
  | 'exhibit_only_mention'       // the signal's phrase is only in an exhibit, not the 8-K's own text
  | 'going_concern_negated'      // the filing says substantial doubt does not exist or was alleviated
  | 'regained_compliance'        // Item 3.01 reporting that a listing deficiency was cured
  | 'voluntary_listing_transfer' // Item 3.01 for a chosen move between exchanges or listing tiers
  | 'holder_count_only'          // Item 3.01 about a minimum-holders rule and nothing else
  | 'disputed_default'           // the company contests the default or acceleration it is reporting
  | 'existing_case_update';      // Item 1.03 for a step in a case that already existed, not a new petition

// Claude's read of a filing. One verdict per filing (accession number); every
// signal row from that filing carries the same score. Written by
// quant/scripts/score_distress_filings.py into quant/data/distress_scores.csv.
// 'likely_false_alarm' is a label, never a removal: the row stays in the feed.
export type DistressVerdict =
  | 'real_distress'              // distress now: default, missed payment, bankruptcy, real going-concern doubt
  | 'lme_or_restructuring_move'  // a liability-management or restructuring step shown in the filing
  | 'watch'                      // stress signs short of distress, or an early-stage funding-runway doubt
  | 'likely_false_alarm'         // the signal fired on routine language or an ordinary event
  | 'unclear';                   // the text does not settle it, or the key quote failed its check

// Tagged only when the filing's own text shows the tactic happening.
export type DistressPlaybookTag =
  | 'drop_down' | 'uptier_priming' | 'double_dip' | 'pari_plus' | 'non_pro_rata_exchange'
  | 'distressed_exchange' | 'amend_and_extend' | 'forbearance' | 'rsa' | 'dip_or_chapter11'
  | 'cro_appointment' | 'missed_coupon' | 'covenant_breach_or_waiver' | 'sponsor_new_money'
  | 'asset_sale_for_liquidity' | 'going_concern';

export interface DistressScore {
  verdict: DistressVerdict;
  confidence: 'high' | 'medium' | 'low';
  playbookTags: DistressPlaybookTag[];
  reason: string;             // one or two sentences
  keyQuote: string;           // copied from the filing, 40 words at most
  keyQuoteSource: string;     // section or exhibit the quote came from, e.g. '8-K Item 2.04'
  quoteVerified: boolean;     // true when a program found the quote verbatim in the cached filing text
  nextCheck: string;          // the most useful thing to look at next
  passesRun: 1 | 2;           // 2 when the filing got the deeper second read with exhibits
  model: string;              // e.g. 'claude-opus-5-6'
  promptVersion: string;      // scoring prompt version, e.g. 'c1'
  scoredAt: string;           // ISO timestamp
}

export interface DistressFiling {
  accessionNo: string;        // EDGAR accession number, dashed
  cik: string;                // no leading zeros
  company: string;
  ticker: string | null;      // null when EDGAR lists none
  form: string;               // as filed, e.g. '8-K', 'NT 10-Q', '10-K/A'
  items: string[];            // 8-K item codes; empty for other forms
  signal: DistressSignal;
  severityTier: 1 | 2 | 3;    // 1 = critical, 2 = elevated, 3 = watch
  filedDate: string;          // YYYY-MM-DD
  filingUrl: string;          // EDGAR filing index page
  docUrl: string | null;      // the document the signal was read from
  sic: string | null;         // SIC industry code
  snippet: string;            // up to 300 chars from the document; may be ''
  fetchedAt: string;          // ISO timestamp of the run that first saw it
  matchIn: string;            // 'filing', or the exhibit type (e.g. 'EX-99.1') that carried the match
  riskFlags: DistressRiskFlag[]; // empty when no false-alarm rule fired
  tierReason: string | null;  // 'bankruptcy_warning' when a Tier 3 row was raised to Tier 2 because its text warns of a filing; for auditor_change, the reasons it needs attention, joined by ';'
  score: DistressScore | null; // null until the filing has been scored
}
