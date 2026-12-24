# AGENTS.md

Guidance for coding and review agents working in this repository. Project conventions for people and for
Claude Code are in `CLAUDE.md`; this file covers only what a second, independent reviewer needs.

## Repository layout

- `src/` is the React / TypeScript site. `quant/` is Python analysis and data; nothing in `quant/` is bundled.
- `quant/data/distress_filings.csv` is the daily feed of SEC filings that signal distress.
- `quant/data/distress_text/<accession_no>.json` is the cached text of each filing. Read filings from here.
  This environment has no access to sec.gov.
- `quant/data/distress_scores.csv` holds the first reviewer's verdict for each filing.

## Code Review Rules

### Second-read requests

- When a pull request adds or changes a file named `second_read_request.md`, follow that file: read the
  cached filing text it lists and answer in the format it asks for, in the review body.
- Answer from the cached text only. Do not read `quant/data/distress_scores.csv` or
  `src/data/distressRadarFeed.ts` first; the second read must be independent.
- Every `key_quote` must be copied exactly from the cached text.

### Data pull requests from the daily workflow

- Never suggest deleting a filing because it looks like a false alarm. Filings are labelled, not removed.
- Flag as P1 a verdict in `quant/data/distress_scores.csv` whose `key_quote` does not appear in the cached
  text of that filing.

### Code

- Python or spreadsheets belong in `quant/`, never in `src/`.
- No secret, API key or email address may be hardcoded; they come from environment variables.
