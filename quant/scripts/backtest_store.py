"""
backtest_store.py: keep the phase-backtest dataset and every test result in the private Oracle bucket.

Run from the backtest work folder (see quant/scripts/research/phase/README.md):

    python .../backtest_store.py save-panel              store rows.pkl, pf.pkl and events.json
    python .../backtest_store.py load-panel [--id ID]    fetch them (default: the newest)
    python .../backtest_store.py record --label "..."    store results.json and compare it with
                                                         earlier runs on the same dataset

In the bucket:
    scores/backtests/panels/<id>/     rows.parquet.gz, pf.parquet.gz, events.json.gz, manifest.json.gz
    scores/backtests/runs/<time>.json.gz

A dataset id is its last date plus a hash of its contents, so a stored dataset is never overwritten
by a different one, and two AUCs are only compared when they come from identical data.

Needs the same settings as oracle_store.py.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oracle_store import Store, require_settings  # noqa: E402

PANELS = "scores/backtests/panels/"
RUNS = "scores/backtests/runs/"
TABLES = ("rows", "pf")
MOVES = {"H>S+": "Healthy to strained", "S>D+": "Strained to distressed", "D>R+": "Distressed to restructuring",
         "R>C": "Restructuring to court", "ANY>C": "Any phase to court"}
MODELS = {"base3_fy": "Old ratio score", "all|gb": "Filings", "all+price|gb": "Filings + price (live)"}


def save_panel(store: Store, _args) -> int:
    import pandas as pd

    frames = {t: pd.read_pickle(f"{t}.pkl").sort_values(["cik", "t"]).reset_index(drop=True) for t in TABLES}
    events = json.dumps(json.load(open("events.json")), sort_keys=True).encode()
    h = hashlib.sha256(events)
    for t in TABLES:
        h.update(",".join(frames[t].columns).encode())
        h.update(pd.util.hash_pandas_object(frames[t], index=False).values.tobytes())
    rows = frames["rows"]
    pid = f"{rows.t.max():%Y-%m-%d}_{h.hexdigest()[:8]}"
    if f"{PANELS}{pid}/manifest.json.gz" in store.sizes:
        print(f"Dataset {pid} is already stored.")
    else:
        for t, df in frames.items():
            buf = io.BytesIO()
            df.to_parquet(buf, index=False)
            store.put(f"{PANELS}{pid}/{t}.parquet.gz", buf.getvalue())
        store.put(f"{PANELS}{pid}/events.json.gz", events)
        # Last, so a dataset without a manifest is an upload that did not finish.
        store.put(f"{PANELS}{pid}/manifest.json.gz", json.dumps({
            "id": pid, "built_at": now(), "commit": os.environ.get("GITHUB_SHA", ""),
            "rows": len(rows), "companies": int(rows.cik.nunique()),
            "rows_with_price": int(frames["pf"].m12.notna().sum()),
            "first": f"{rows.t.min():%Y-%m-%d}", "last": f"{rows.t.max():%Y-%m-%d}"}).encode())
    Path("panel_id.txt").write_text(pid)
    return 0


def load_panel(store: Store, args) -> int:
    import pandas as pd

    manifests = [json.loads(store.get(k)) for k in store.sizes
                 if k.startswith(PANELS) and k.endswith("/manifest.json.gz")]
    if args.id:
        manifests = [m for m in manifests if m["id"] == args.id]
    if not manifests:
        print(f"::error::No stored dataset{' ' + args.id if args.id else ''}. Run the workflow with rebuild on.")
        return 1
    m = max(manifests, key=lambda m: m["built_at"])
    for t in TABLES:
        pd.read_parquet(io.BytesIO(store.get(f"{PANELS}{m['id']}/{t}.parquet.gz"))).to_pickle(f"{t}.pkl")
    Path("events.json").write_bytes(store.get(f"{PANELS}{m['id']}/events.json.gz"))
    Path("panel_id.txt").write_text(m["id"])
    print(f"Loaded dataset {m['id']}: {m['rows']:,} rows, {m['companies']:,} companies, {m['first']} to {m['last']}.")
    return 0


def record(store: Store, args) -> int:
    import numpy
    import pandas
    import sklearn

    results = json.load(open("results.json"))
    run = {
        "at": now(), "label": args.label, "panel": Path("panel_id.txt").read_text().strip(),
        "commit": os.environ.get("GITHUB_SHA", ""), "branch": os.environ.get("GITHUB_REF_NAME", ""),
        "versions": {"python": platform.python_version(), "pandas": pandas.__version__,
                     "numpy": numpy.__version__, "scikit-learn": sklearn.__version__},
        "results": results,
    }
    earlier = [json.loads(store.get(k)) for k in sorted(store.sizes) if k.startswith(RUNS)]
    earlier = [r for r in earlier if r["panel"] == run["panel"]]
    store.put(f"{RUNS}{run['at'].replace(':', '')}.json.gz", json.dumps(run).encode())
    report = render(run, earlier)
    print(report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(report + "\n")
    return 0


def models(run: dict, move: str, months: int = 12) -> dict[str, dict]:
    return {m["m"]: m for m in run["results"].get(f"{move}|{months}", {}).get("mod", [])}


def render(run: dict, earlier: list[dict]) -> str:
    last = earlier[-1] if earlier else None
    out = [f"## Phase backtest: {run['label'] or 'no label'}", "",
           f"Dataset `{run['panel']}`. Out-of-sample AUC, 12 months ahead, with its 95% range. "
           + (f"Change is against \"{last['label'] or 'no label'}\" ({last['at'][:10]}) on the same dataset."
              if last else "First run stored on this dataset."), "",
           "| Move | " + " | ".join(MODELS.values()) + " |", "|---|" + "---|" * len(MODELS)]
    for move, name in MOVES.items():
        new, old = models(run, move), models(last, move) if last else {}
        cells = []
        for m in MODELS:
            if m not in new:
                cells.append("not run")
                continue
            c = f"{new[m]['auc']:.3f} ({new[m]['lo']:.3f} to {new[m]['hi']:.3f})"
            if m in old:
                c += f", {new[m]['auc'] - old[m]['auc']:+.3f}"
            cells.append(c)
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    out += ["", f"Runs stored on this dataset, this one included: {len(earlier) + 1}. The more ideas tried on one "
                "dataset, the more likely a small gain is luck."]
    return "\n".join(out)


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("save-panel")
    sub.add_parser("load-panel").add_argument("--id", default="")
    sub.add_parser("record").add_argument("--label", default="")
    args = ap.parse_args()
    if not require_settings():
        return 1
    store = Store()
    code = {"save-panel": save_panel, "load-panel": load_panel, "record": record}[args.command](store, args)
    store.report()
    return code


if __name__ == "__main__":
    sys.exit(main())
