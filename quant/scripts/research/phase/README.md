# Phase backtest: how to rerun

**Short way:** run the "Phase backtest" workflow on GitHub. It fetches the dataset (`rows.pkl`, `pf.pkl`, `events.json`) from the Oracle bucket, runs step 8 and compares the result with earlier runs on the same dataset. Tick "rebuild" to redo steps 1 to 4, 7 and 10b first. Steps 5 and 6 are only needed for new filings; their output is committed. The dataset's end date is fixed in `panel.py` and `states.py`.

**By hand:**

Work in a scratch folder outside git (about 1.5 GB). Needs `SEC_USER_AGENT`, plus pandas, numpy, scikit-learn, matplotlib.

    P=$PWD/quant/scripts/research/phase; mkdir -p ~/phase-work/{subs,facts,efts}; cd ~/phase-work
    python $P/fetch_universe.py        # 1. seconds
    python $P/fetch_companies.py       # 2. about 35 min (SEC rate limit), resumable
    python $P/search_filings.py        # 3. about 20 min, cached
    python $P/panel.py                 # 4. 1 min
    python $P/build_hits.py            # 5. writes quant/research/phase_backtest/hits.csv.gz
    # 6. commit hits.csv.gz, then run the "Phase backtest text check" workflow (about 35 min)
    python $P/states.py                # 7. phases
    python $P/run_tests.py             # 8. 4 min
    python $P/run_checks.py            # 9. 2 min
    python $P/run_summary.py           # 10. 1 min
    # 10b. optional, for the price measures in the rank: build prices.csv.gz with the "Phase stock prices" workflow,
    #      then run ../phase_stocks/shares.py, adj.py and pf.py here (writes pf.pkl)
    python $P/freeze_models.py         # 11. trees, test rates and recent events for the weekly run
    #      (`freeze_models.py models` refits the trees only and leaves phase_events.csv to the weekly run)

The rank uses three stock-price measures when `pf.pkl` is in the work folder (tests: `quant/research/phase_stocks/price_signal_and_due_dates.md`). The weekly run computes the same three from Yahoo Finance closes (`build_radar_phases.py prices`, `price_measures()`); keep that function in step with `pf.py`.

The weekly Radar run (`quant/scripts/build_radar_phases.py`) imports `panel.py`, `search_filings.py`, `text_check.py` and `event_rules.py` from here, so its numbers use the tested code. A change to those files changes the live Radar: rerun the tests and step 11 first. Wrong reads found by hand go in `quant/data/phase_reviewed.csv`.

Do not commit `live.pkl` or other lists of today's companies: the repo is public. The one published list is the Radar's own `src/data/distressPhases.json`.
