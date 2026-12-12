"""
fetch_portwatch.py — Strait of Hormuz daily transits (IMF PortWatch)
====================================================================

Pulls daily vessel transit counts through the Strait of Hormuz from IMF
PortWatch's public "Daily Chokepoints Data" ArcGIS feature service. Counts
are derived by the IMF from AIS position data and published with a lag of
roughly one week (refreshed on Tuesdays).

Why it matters for the Memo: Hormuz is closed by insurance withdrawal, not
by a naval blockade. Transit counts are the ground truth for whether ships
are actually moving, independent of headlines and ceasefire claims.

No API key. Stdlib only.

Outputs
  quant/data/portwatch_hormuz.csv          full daily history
  src/data/hormuzTransitsHistory.ts        typed array for the site

Run locally:
    python scripts/fetch_portwatch.py --ts-dir ../src/data --data-dir data

Run in CI: see .github/workflows/fetch-portwatch.yml
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

# Public IMF PortWatch feature service (the one behind portwatch.imf.org's
# chokepoint pages). Layer 0 = one row per chokepoint per day.
SERVICE_URL = (
    "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/"
    "Daily_Chokepoints_Data/FeatureServer/0/query"
)
WHERE = "portname LIKE '%Hormuz%'"
PAGE = 1000

# Output column -> candidate source field names (first match wins). Kept
# tolerant because the IMF has renamed fields between releases.
FIELD_MAP: dict[str, list[str]] = {
    "total": ["n_total"],
    "tanker": ["n_tanker"],
    "container": ["n_container"],
    "dry_bulk": ["n_dry_bulk"],
    "general_cargo": ["n_general_cargo"],
    "roro": ["n_roro"],
    "capacity_total": ["capacity"],
    "capacity_tanker": ["capacity_tanker"],
}


def get_json(params: dict[str, str | int], *, retries: int = 3) -> dict:
    url = SERVICE_URL + "?" + urlencode(params)
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = Request(url, headers={"User-Agent": "fulcrum-memo-pipeline/1.0"})
            with urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8"))
            if "error" in data:
                raise RuntimeError(f"ArcGIS error: {data['error']}")
            return data
        except (HTTPError, URLError, TimeoutError, RuntimeError) as e:
            last = e
            time.sleep(2 ** attempt)
    raise RuntimeError(f"PortWatch request failed after {retries} tries: {last}")


def to_iso(v: object) -> str:
    """ArcGIS dates arrive as epoch ms; some layers use strings."""
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    s = str(v)
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s[:19], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"Unparseable date: {v!r}")


def fetch_all() -> tuple[list[dict], list[str], str]:
    rows: list[dict] = []
    offset = 0
    fields: list[str] = []
    while True:
        data = get_json({
            "where": WHERE,
            "outFields": "*",
            "orderByFields": "date ASC",
            "resultOffset": offset,
            "resultRecordCount": PAGE,
            "f": "json",
        })
        if not fields:
            fields = [f["name"] for f in data.get("fields", [])]
        feats = data.get("features", [])
        rows.extend(f["attributes"] for f in feats)
        if not feats or not data.get("exceededTransferLimit"):
            break
        offset += len(feats)
    names = sorted({str(r.get("portname")) for r in rows})
    return rows, fields, ", ".join(names)


def normalise(raw: list[dict], fields: list[str]) -> tuple[list[dict], dict[str, str]]:
    lower = {f.lower(): f for f in fields}
    used: dict[str, str] = {}
    for out, cands in FIELD_MAP.items():
        for c in cands:
            if c in lower:
                used[out] = lower[c]
                break
    if "total" not in used:
        raise RuntimeError(f"No total-transit field found. Fields: {fields}")

    by_date: dict[str, dict] = {}
    for r in raw:
        d = to_iso(r[lower.get("date", "date")])
        row = {"date": d}
        for out, src in used.items():
            v = r.get(src)
            row[out] = None if v is None else float(v)
        by_date[d] = row  # last wins if the service ever duplicates a day
    return [by_date[d] for d in sorted(by_date)], used


def write_csv(rows: list[dict], cols: list[str], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", *cols])
        w.writeheader()
        for r in rows:
            w.writerow({"date": r["date"], **{k: ("" if r.get(k) is None else num(r[k])) for k in cols}})


def num(v: float | None) -> str:
    if v is None:
        return "null"
    return str(int(v)) if float(v).is_integer() else f"{v:.1f}"


def write_ts(rows: list[dict], cols: list[str], path: Path, portname: str) -> None:
    first, last = rows[0]["date"], rows[-1]["date"]
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    lines = [
        "// AUTO-GENERATED by quant/scripts/fetch_portwatch.py — DO NOT EDIT BY HAND.",
        "// Source: IMF PortWatch, Daily Chokepoints Data (AIS-derived transit counts).",
        f"//   Chokepoint: {portname}",
        "//   https://portwatch.imf.org/",
        "//   Full history since 2019 is in quant/data/portwatch_hormuz.csv.",
        f"// Coverage: {first} → {last} ({len(rows)} obs). Published with ~1 week lag.",
        f"// Generated: {now}",
        "",
        "export interface HormuzTransitPoint {",
        "  /** YYYY-MM-DD (UTC). */",
        "  date: string;",
        "  /** All vessel transits that day. */",
        "  total: number;",
    ]
    docs = {
        "tanker": "Tanker transits.",
        "container": "Container ship transits.",
        "dry_bulk": "Dry bulk transits.",
        "general_cargo": "General cargo transits.",
        "roro": "Ro-ro transits.",
        "capacity_total": "Deadweight tonnage through the strait (metric tons).",
        "capacity_tanker": "Tanker deadweight tonnage (metric tons).",
    }
    camel = lambda s: s.split("_")[0] + "".join(p.title() for p in s.split("_")[1:])
    for c in cols:
        if c == "total":
            continue
        lines += [f"  /** {docs.get(c, c)} */", f"  {camel(c)}: number | null;"]
    lines += ["}", "", "export const hormuzTransitsHistory: HormuzTransitPoint[] = ["]
    for r in rows:
        parts = [f"date: '{r['date']}'", f"total: {num(r['total'])}"]
        parts += [f"{camel(c)}: {num(r.get(c))}" for c in cols if c != "total"]
        lines.append("  { " + ", ".join(parts) + " },")
    lines += ["];", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--ts-dir", default="../src/data")
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--summary-out", help="Write JSON summary for CI")
    ap.add_argument("--ts-start", default="2025-01-01",
                    help="First date written to the TS file (CSV keeps full history). "
                         "Keeps the site bundle small; 2025 is the pre-war baseline year.")
    args = ap.parse_args()

    summary: dict[str, object] = {"source": SERVICE_URL, "where": WHERE}
    try:
        raw, fields, portname = fetch_all()
        if not raw:
            raise RuntimeError("Query returned no rows")
        rows, used = normalise(raw, fields)
    except Exception as e:  # keep CI green on a one-off IMF outage
        print(f"[portwatch] ERROR: {e}", file=sys.stderr)
        summary.update(status="error", error=str(e))
        if args.summary_out:
            Path(args.summary_out).write_text(json.dumps(summary, indent=2))
        return 0

    cols = list(used)
    csv_path = Path(args.data_dir) / "portwatch_hormuz.csv"
    ts_path = Path(args.ts_dir) / "hormuzTransitsHistory.ts"
    write_csv(rows, cols, csv_path)
    write_ts([r for r in rows if r["date"] >= args.ts_start], cols, ts_path, portname)

    tail = rows[-7:]
    summary.update(
        status="ok",
        chokepoint=portname,
        fields_available=fields,
        fields_used=used,
        row_count=len(rows),
        first_date=rows[0]["date"],
        latest_date=rows[-1]["date"],
        last_7_days=[{"date": r["date"], "total": r["total"], "tanker": r.get("tanker")} for r in tail],
        completed_at=datetime.now(timezone.utc).isoformat(),
    )
    print(json.dumps(summary, indent=2))
    if args.summary_out:
        Path(args.summary_out).write_text(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
