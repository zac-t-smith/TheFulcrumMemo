# Phase backtest: how to rerun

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

Do not commit `live.pkl` or any list of today's companies: the repo is public.
