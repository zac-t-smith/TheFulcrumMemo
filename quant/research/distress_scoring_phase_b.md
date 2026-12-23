# Distress scoring, Phase B: two-pass test on 77 filings

Model: claude-opus-5-6 for both passes. Prompt version b1. Run in GitHub Actions on 2026-12-23 against the cached filing text; no EDGAR requests. Raw output: `quant/research/distress_scoring_test.csv`. Test set: `quant/research/distress_scoring_test_set.csv`.

The first test scored 50 signal rows from a 300-character snippet. Those 50 rows come from 47 filings, and this scorer gives one verdict per filing, so the test set is 47 + 30 = 77 filings.

## Verdict mix

| Verdict | Original 47 | Added 30 | All 77 |
|---|---:|---:|---:|
| real_distress | 19 | 5 | 24 |
| lme_or_restructuring_move | 1 | 3 | 4 |
| watch | 12 | 4 | 16 |
| likely_false_alarm | 13 | 18 | 31 |
| unclear | 2 | 0 | 2 |

Confidence: high 55, medium 20, low 2.

## Against the first (snippet-only) test

Each of the original 50 rows, old verdict to new verdict:

| Old verdict | New verdict | Rows |
|---|---|---:|
| distress | real_distress | 19 |
| distress | watch | 5 |
| distress | likely_false_alarm | 1 |
| distress | lme_or_restructuring_move | 1 |
| not_distress | likely_false_alarm | 10 |
| not_distress | watch | 3 |
| not_distress | unclear | 1 |
| unclear | watch | 4 |
| unclear | real_distress | 3 |
| unclear | likely_false_alarm | 2 |
| unclear | unclear | 1 |

**The 10 rows that were "unclear" on the snippet: 9 resolved, 1 still unclear.**

| Company | Signal | Now | Confidence | Why |
|---|---|---|---|---|
| [Kartoon Studios, Inc.](https://www.sec.gov/Archives/edgar/data/1355848/000168316826009450/0001683168-26-009450-index.htm) | 8k_1.03 | real_distress | high | Kartoon's Canadian subsidiary WOW Unlimited Media filed a Notice of Intention to Make a Proposal under Canada's Bankruptcy and Insolvency Act on December 7, 2026, with PwC as proposal trustee, which is a formal insolvenc |
| [BioRestorative Therapies, Inc.](https://www.sec.gov/Archives/edgar/data/1505497/000121390026130203/0001213900-26-130203-index.htm) | 8k_4.02 | watch | medium | The Audit Committee withdrew reliance on the 2025 audited financials after a re-audit found an unrecorded lease liability, a missed license impairment, omitted accruals and misclassified professional fees. That is a real |
| [BioRestorative Therapies, Inc.](https://www.sec.gov/Archives/edgar/data/1505497/000121390026130310/0001213900-26-130310-index.htm) | 8k_4.02 | watch | medium | The filing shows an accounting restatement (missing lease liability, unrecorded license impairment, omitted accruals, misclassified offering costs) at a small clinical-stage company, not a default, creditor negotiation o |
| [Maison Solutions Inc.](https://www.sec.gov/Archives/edgar/data/1892292/000121390026129690/0001213900-26-129690-index.htm) | nt_10q | likely_false_alarm | medium | This is a standard late-filing notice: the grocery company says it and its auditor need more time to finish the October 31, 2026 quarter and expects to file within the five-day extension. The excerpt mentions no default, |
| [Maison Solutions Inc.](https://www.sec.gov/Archives/edgar/data/1892292/000121390026129070/0001213900-26-129070-index.htm) | 8k_4.02 | watch | medium | The audit committee withdrew reliance on four fiscal years of audited financials plus interim periods through January 2026 because suppliers and other entities presented as third parties were actually related parties, an |
| [Ocean Power Technologies, Inc.](https://www.sec.gov/Archives/edgar/data/1378140/000149315226057671/0001493152-26-057671-index.htm) | 8k_4.02 | watch | medium | The restatement itself is benign: a double-counted $2.7 million accrual overstated the net loss, with no effect on cash. But the filing also shows $10.2 million of quarterly operating cash burn against restated equity of |
| [Pineapple Financial Inc.](https://www.sec.gov/Archives/edgar/data/1938109/000149315226054841/0001493152-26-054841-index.htm) | nt_10k | unclear | medium | The notice gives only a generic reason for the late 10-K (more time to finalize the financial statements and finish the audit) and says nothing about liquidity, defaults, going-concern doubt or lender talks. The later 8- |
| [Transcode Therapeutics, Inc.](https://www.sec.gov/Archives/edgar/data/1829635/000110465926139365/0001104659-26-139365-index.htm) | 8k_2.04 | real_distress | high | TransCode paid Yorkville $400,000 for a second waiver that suspends monthly cash amortization on about $3.7 million of convertible notes only until January 31, 2027, after which payments of roughly $0.7 million a month p |
| [COLLECTIVE ACQUISITION CORP.](https://www.sec.gov/Archives/edgar/data/2041047/000121390026131716/0001213900-26-131716-index.htm) | 8k_3.01 | likely_false_alarm | high | A blank-check shell (SIC 6770) received a Nasdaq notice for having fewer than 400 total holders, a shareholder-count listing rule that says nothing about solvency. The filing shows no debt, default or creditor talks, and |
| [Future FinTech Group Inc.](https://www.sec.gov/Archives/edgar/data/1066923/000121390026131954/0001213900-26-131954-index.htm) | 8k_forbearance | real_distress | high | On the day a $1,045,714 payment to judgment creditor FT Global fell due, Future FinTech had to ask for more time and got only a split deferral: $500,000 by December 31, 2026 and $545,714 by March 31, 2027. Four federal-c |

## Second pass

Pass 2 ran on 56 of 77 filings. Triggers (a filing can have several): playbook tag 31, risk flag 29, unclear 5, low confidence 2.

It changed the verdict on 3 and only the confidence on 3. Every verdict change:

| Company | Signal | Pass 1 | Pass 2 | Why it changed (model's words) |
|---|---|---|---|---|
| [Concrete Leveling Systems Inc](https://www.sec.gov/Archives/edgar/data/1414382/000147793226007564/0001477932-26-007564-index.htm) | nt_10q | unclear | watch | Moved from unclear to watch because of the issuer's filing history (a prior late 10-K notice and a going-concern signal on the 2026-12-11 10-K), not the filing text, which adds nothing of substance to the first pass. |
| [Kindcard, Inc.](https://www.sec.gov/Archives/edgar/data/1696025/000147793226007577/0001477932-26-007577-index.htm) | nt_10q | unclear | watch | Moved from unclear to watch because the issuer's two 10-Q going-concern signals, including one filed the same day, add stress context that the unchanged boilerplate late-filing text does not show on its own. |
| [AI Era Corp.](https://www.sec.gov/Archives/edgar/data/1605331/000166357726000373/0001663577-26-000373-index.htm) | nt_10k | unclear | watch | Verdict moved from unclear to watch because the issuer roll-up shows a going-concern signal in the 10-K filed about two weeks later; the filing text itself is unchanged and adds no new evidence, so confidence stays low. |

All three moved from unclear to watch because pass 2 sees the issuer's other filings, not because the extra filing text added anything.

## Cost

- Total: $4.44 for 77 filings ($0.058 per filing).
- Pass 1: $0.020 per filing on average.
- Pass 2: $0.052 per filing it ran on (73% of filings).
- Cache prices are assumed on the high side, so true spend is at or below this.

**What this means for the backlog.** The feed has 3,207 filings. At $0.058 each the full backlog is about $185, well over the $25 cap. $25 buys about 433 filings with both passes, or about 1,245 with pass 1 only. Pass 2 was 65% of the spend and changed 3 of 56 verdicts.

## Key-quote check

Every key_quote was compared with the text that was sent (whitespace, curly quotes and dashes normalised, case ignored). Failures on first try: 0. Re-runs: 0. Marked unclear for an unverifiable quote: 0. So it happened 0 times in 133 model answers.

The check proves the words are in the filing. It does not prove they are the right words: see Olenox in the spot-checks, where the quote is verbatim but comes from the forward-looking-statements boilerplate.

## Playbook tags

| Tag | Filings |
|---|---:|
| going_concern | 11 |
| dip_or_chapter11 | 10 |
| forbearance | 9 |
| rsa | 6 |
| distressed_exchange | 6 |
| missed_coupon | 5 |
| covenant_breach_or_waiver | 4 |
| sponsor_new_money | 2 |
| drop_down | 1 |
| cro_appointment | 1 |
| asset_sale_for_liquidity | 1 |
| uptier_priming | 1 |
| non_pro_rata_exchange | 1 |

Not seen in this sample: double_dip, pari_plus, amend_and_extend.

## Risk flags against verdicts

| Risk flag | Verdicts |
|---|---|
| abs_vehicle | likely_false_alarm 2 |
| acquired_delisting | likely_false_alarm 1 |
| bid_price_only | watch 3 |
| early_stage_going_concern | watch 3, likely_false_alarm 1, real_distress 1 |
| etf | likely_false_alarm 1 |
| exhibit_only_mention | likely_false_alarm 6, real_distress 5 |
| fund_or_bdc | likely_false_alarm 1 |
| impairment_only | likely_false_alarm 4 |
| routine_amendment | likely_false_alarm 4 |
| spac_or_shell | likely_false_alarm 3 |

## Ten spot-checks against the filing text

I read each verdict against the cached text of the filing. Seven hold up, three are weak or wrong.

| # | Filing | Verdict | My read |
|---:|---|---|---|
| 1 | [JELD-WEN, 8-K Oct 29](https://www.sec.gov/Archives/edgar/data/1674335/000167433526000132/0001674335-26-000132-index.htm) | lme_or_restructuring_move; distressed_exchange, uptier_priming, non_pro_rata_exchange | **Right, and the best catch in the set.** The keyword screen saw only "consent solicitation". The press release says loans left behind are subordinated "in right of payment and lien priority" to the new notes, with covenant stripping and a backstopped new-money piece. That is an uptier. |
| 2 | [NexGel, 8-K Nov 12](https://www.sec.gov/Archives/edgar/data/1468929/000149315226051238/0001493152-26-051238-index.htm) | lme_or_restructuring_move; distressed_exchange, forbearance, waiver, sponsor_new_money | **Right.** Holders of $14.1M of $14.9M converts waived existing defaults, stopped enforcement to March 31, 2027 and agreed to swap into stock. Quote is from Item 1.01 and says exactly that. |
| 3 | [LiveWire, 8-K Oct 26](https://www.sec.gov/Archives/edgar/data/1898795/000189879526000096/0001898795-26-000096-index.htm) | lme_or_restructuring_move; cro_appointment | **Right.** Special Restructuring Committee appoints an Ankura senior managing director as CRO and principal executive officer. LiveWire filed 45 days later. |
| 4 | [Cable One, 8-K Oct 30](https://www.sec.gov/Archives/edgar/data/1632127/000095015726001140/0000950157-26-001140-index.htm) | lme_or_restructuring_move, medium, no tag | **Defensible.** The CRO keyword hit a director's biography, and the model said so. It still called it an early move because he joins a special committee on strategic alternatives at $40,000 a month. Cable One skipped a coupon 17 days later. |
| 5 | [Mercer, 8-K Nov 10](https://www.sec.gov/Archives/edgar/data/1333274/000119312526454094/0001193125-26-454094-index.htm) | real_distress; rsa, dip_or_chapter11 | **Right.** Prepackaged chapter 11. It correctly set aside the exhibit_only_mention flag because Item 1.03 itself reports the filing. |
| 6 | [Processa, 8-K Dec 22](https://www.sec.gov/Archives/edgar/data/1533743/000114036126049236/0001140361-26-049236-index.htm) | likely_false_alarm (snippet test said distress) | **Right, and a correction of the first test.** The Nasdaq notice is a public-float shortfall caused by the company's own reverse split ahead of a merger. |
| 7 | [Solesence, 8-K Dec 22](https://www.sec.gov/Archives/edgar/data/883107/000117184326008213/0001171843-26-008213-index.htm) | likely_false_alarm | **Right.** Audit committee vacancy, already filled. |
| 8 | [Optimum, 8-K Dec 17](https://www.sec.gov/Archives/edgar/data/1702780/000121390026130300/0001213900-26-130300-index.htm) | real_distress; rsa, dip_or_chapter11, missed_coupon, forbearance, **drop_down** | **Verdict right, one tag overreaches.** The drop_down tag rests on the model's own inference that a non-debtor subsidiary group is "the result of an earlier drop-down"; it admits the transfer is not described in the text. The tag rules should require the text to show the move. |
| 9 | [Olenox, 8-K Dec 18](https://www.sec.gov/Archives/edgar/data/1023994/000121390026130985/0001213900-26-130985-index.htm) | watch; going_concern | **Verdict fine, quote weak.** The quote passes the verbatim check but is from the forward-looking-statements boilerplate ("the risks that: (i) the Company does not have sufficient cash..."), not from a statement of fact. |
| 10 | [Maison Solutions, NT 10-Q Dec 15](https://www.sec.gov/Archives/edgar/data/1892292/000121390026129690/0001213900-26-129690-index.htm) | likely_false_alarm, medium | **Wrong.** The same company filed an 8-K withdrawing reliance on four years of audited financials. Pass 1 never saw that, and nothing triggered pass 2 (no flag, no tag, medium confidence), so a late 10-Q at a company mid-restatement was called routine. |

### What the wrong calls say about the design

- **Pass 1 is blind to the issuer's other filings.** Maison is the cost. All three pass-2 verdict changes also came from issuer history rather than extra text. The cheap fix is to give pass 1 the short list of the issuer's other signals (about 100 tokens), which needs a prompt change and your sign-off.
- **Pass 2 for 10-Q and NT filings has no extra text to read.** The cache holds only the going-concern passages and the 12b-25 narrative for those forms, so pass 2 adds issuer context and nothing else. Two NT filings stayed unclear for that reason.
- **A tag can be an inference.** The Optimum drop_down tag is the example. Tightening the instruction to "tag only what this filing's text shows happening" fixes it.
- **Quote relevance is not checked**, only presence. An instruction not to quote risk-factor or forward-looking boilerplate would help.
