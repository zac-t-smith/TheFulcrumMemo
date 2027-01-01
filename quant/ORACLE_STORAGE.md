# Oracle Object Storage for the Distress Radar

The bucket is private and holds pipeline data. It does not serve the website: GitHub Pages still
does, from the tables committed in this repo.

## What lives where

| Data | Size (Dec 25, 2026) | GitHub | Oracle |
|---|---|---|---|
| Cached filing text, `quant/data/distress_text/` | 52 MB, 3,240 files | no (removed Dec 2026) | `filings/text/YYYY-MM.jsonl.gz`, 10 MB zipped. **The only full copy.** |
| List of 8-Ks already read | small | **yes**: it must match the feed on the same branch | backup in `filings/checked_8k.txt.gz` |
| Filings, scores, issuers, debt tables | 8 MB | **yes**: the site build reads them and the daily pull request shows them | daily copy in `snapshots/YYYY-MM-DD/`, deleted after 365 days |
| Claude's verdicts, last copy of each month | 5 MB | current version only | `scores/filings/YYYY-MM.csv.gz`, kept |
| Weekly watchlist, `src/data/distressRadar.json` | small | current version only | `scores/watchlist/YYYY-MM-DD.json.gz`, kept |
| Backtest datasets (ratios, filings, prices, phases by company and quarter) | about 1.5 GB of SEC downloads to rebuild | no | `scores/backtests/panels/<id>/`, kept |
| Every backtest result | small | latest report only | `scores/backtests/runs/<time>.json.gz`, kept |

The `scores/` sets are the record of what the Radar said and when, and of how each test scored. They must not go
under `snapshots/`, because the bucket's lifecycle rule deletes that folder's objects after a year.

SEC bulk files (about 3 GB) and satellite bands stay in the Actions cache. They can be downloaded
again at any time, so storing them would only use up the free space.

## Limits

A paid Oracle account gets 10 GB of Standard storage and 50,000 requests a month free
([Oracle's list](https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm)). Every run of
`oracle_store.py` prints how much it used. Filing text is bundled by month to keep requests low.

## Commands

    pip install -r quant/requirements-storage.txt
    python quant/scripts/oracle_store.py pull      # write filing text to quant/data/distress_text/
    python quant/scripts/oracle_store.py push      # upload what is new or changed
    python quant/scripts/oracle_store.py verify    # check the bucket against this checkout

They need `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` (an Oracle customer secret key; the names are
what S3 tools expect) plus `ORACLE_S3_ENDPOINT`, `ORACLE_S3_REGION` and `ORACLE_BUCKET`, whose values
are in `.github/workflows/oracle-store.yml`.

## Backtests

Run the "Phase backtest" workflow with a few words on what is being tested. It fetches the stored
dataset, runs the tests on that branch's code, stores the result, and prints each AUC with its change from
the previous run on the same dataset. Results on different datasets are never compared.

The stored files are Parquet, so they can also be read with pandas or DuckDB after
`backtest_store.py load-panel`. Code: `quant/scripts/backtest_store.py`.

## Searching the filing text

Run the "Search filings" workflow, with queries separated by `|`. It prints the best passages word for word,
each with its company, date, section and SEC link, in about half a minute. It uses no Claude API credit.
The run and its queries are public, like the repo.

A Claude session cannot reach the bucket, but it can use the same workflow (`gh api` with the workflow's
`dispatches` URL, then read the job log). With the bucket key at hand, run the script directly:
`quant/scripts/filing_search.py`. Its header explains the options and what text is covered.

Rules for an LLM answering from it: try several wordings, quote the passage and give its SEC link, and treat
no match as "not in the text we keep", never as "the filing does not say it".

## Working with filing text

Run `pull` before anything that reads filing text: `enrich_distress_filings.py`,
`score_distress_filings.py` and the research scripts that load it. The daily workflow does this itself,
and stops if the bucket cannot be read.

Agents without a key, such as Codex, cannot read the bucket. A second-read request includes the text of
the filings it lists; see `quant/research/codex_e1/`.

If the bucket were ever lost, the text up to December 24, 2026 is in git history (commit `c9acbf3`), and
later filings can be read from SEC again.
