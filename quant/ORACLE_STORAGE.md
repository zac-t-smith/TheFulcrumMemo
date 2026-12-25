# Oracle Object Storage for the Distress Radar

The bucket is private and holds pipeline data. It does not serve the website: GitHub Pages still
does, from the tables committed in this repo.

## What lives where

| Data | Size (Dec 25, 2026) | GitHub | Oracle |
|---|---|---|---|
| Cached filing text, `quant/data/distress_text/` | 52 MB, 3,240 files | yes, until the cutover below | `filings/text/YYYY-MM.jsonl.gz`, 11 MB zipped |
| List of 8-Ks already read | small | yes, until the cutover | `filings/checked_8k.txt.gz` |
| Filings, scores, issuers, debt tables | 8 MB | **yes**: the site build reads them and the daily pull request shows them | daily copy in `snapshots/YYYY-MM-DD/`, deleted after 365 days |
| Claude's verdicts, last copy of each month | 5 MB | current version only | `scores/filings/YYYY-MM.csv.gz`, kept |
| Weekly watchlist, `src/data/distressRadar.json` | small | current version only | `scores/watchlist/YYYY-MM-DD.json.gz`, kept |

The two `scores/` sets are the point-in-time record of what the Radar said and when. They must not go
under `snapshots/`, because the bucket's lifecycle rule deletes that folder's objects after a year.

SEC bulk files (about 3 GB) and satellite bands stay in the Actions cache. They can be downloaded
again at any time, so storing them would only use up the free space.

## Limits

A paid Oracle account gets 10 GB of Standard storage and 50,000 requests a month free
([Oracle's list](https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm)). Every run of
`oracle_store.py` prints how much it used. Filing text is bundled by month to keep requests low.

## Commands

    pip install -r quant/requirements-storage.txt
    python quant/scripts/oracle_store.py push      # upload what is new or changed
    python quant/scripts/oracle_store.py verify    # download and compare with this checkout
    python quant/scripts/oracle_store.py pull      # rebuild quant/data/distress_text/

They need `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` (an Oracle customer secret key; the names are
what S3 tools expect) plus `ORACLE_S3_ENDPOINT`, `ORACLE_S3_REGION` and `ORACLE_BUCKET`, whose values
are in `.github/workflows/oracle-store.yml`.

## Cutover, after the copy is verified

1. In `distress-filings.yml`, run `pull` before the fetch, stop committing `quant/data/distress_text`,
   and make a failed upload fail the run, since Oracle then holds the only copy.
2. Remove `quant/data/distress_text/` from git and add it to `.gitignore`.
3. Update `AGENTS.md`: Codex reads filing text from the repo today and has no key for the bucket, so a
   second-read request has to include the text of the filings it lists.

Old commits keep the 52 MB already in git history. The cutover stops the growth; it does not shrink
the history.
