# Second-read request E1 (test)

This file asks a second reviewer to read eight SEC filings independently. It is a test of whether a
reviewer triggered from a GitHub pull request can return structured verdicts. No other reviewer's
verdicts are in this file on purpose. Please do not open `quant/data/distress_scores.csv` or
`src/data/distressRadarFeed.ts` before answering: they hold another reviewer's answers.

## What to read

For each accession number below, read `quant/research/codex_e1/text/<accession_no>.json`. It holds the text that
was extracted from the filing (8-K item sections under `primary.items`, exhibits under `exhibits`, passages
under `primary.going_concern`, the Form 12b-25 narrative under `primary.nt_narrative`). Do not fetch anything
from sec.gov. The matching rows in `quant/data/distress_filings.csv` give the signals and risk flags.

| Accession number | Company | Form |
|---|---|---|
| 0001171843-26-006742 | America's Car-Mart | 8-K |
| 0001674335-26-000126 | JELD-WEN Holding | 8-K |
| 0001683168-26-007291 | Dalrada Technology Group | 8-K |
| 0001193125-26-432602 | General Motors | 8-K |
| 0001213900-26-129690 | Maison Solutions | NT 10-Q |
| 0001193125-26-405576 | Sabre | 8-K |
| 0001493152-26-051403 | ARC Group Acquisition I | 10-Q |
| 0001193125-26-500402 | Pyxus International | 8-K |

## What to answer

One JSON array in a fenced `json` block, one object per filing, with exactly these fields:

- `accession_no`
- `verdict`: one of `real_distress` (distress now: default, missed payment, bankruptcy, forbearance after a
  default, real going-concern doubt), `lme_or_restructuring_move` (the filing shows a liability-management or
  restructuring transaction or a step toward one), `watch` (stress signs short of distress),
  `likely_false_alarm` (the signal fired on routine language or an ordinary event), `unclear`.
- `confidence`: `high`, `medium` or `low`.
- `playbook_tags`: any of `drop_down`, `uptier_priming`, `double_dip`, `pari_plus`, `non_pro_rata_exchange`,
  `distressed_exchange`, `amend_and_extend`, `forbearance`, `rsa`, `dip_or_chapter11`, `cro_appointment`,
  `missed_coupon`, `covenant_breach_or_waiver`, `sponsor_new_money`, `asset_sale_for_liquidity`,
  `going_concern`. Tag a tactic only when this filing's text shows it happening. An empty list is fine.
- `reason`: one or two sentences.
- `key_quote`: copied character for character from one contiguous passage of the cached text, 40 words at
  most. Not from forward-looking statements, risk factors or safe-harbor text.
- `key_quote_source`: where the quote is, for example `8-K Item 2.04` or `Exhibit EX-10.1`.

A program will check every `key_quote` against the cached text. A quote that is not found verbatim
invalidates that answer.
