"""
fetch_cuba_migration.py — Cuban migration toward the United States
===================================================================

Two public sources, both free and keyless. Stdlib only.

1. U.S. Customs and Border Protection, "Nationwide Encounters" (monthly CSV).
   Every person CBP meets without papers to enter, by citizenship, month and
   place. Published around the middle of the following month, so it runs
   two to six weeks behind. The file covers the last four fiscal years; this
   script merges each pull into its own CSV so older months are kept when
   CBP's window rolls forward.

2. U.S. Coast Guard news releases (GovDelivery feed). The Coast Guard has
   no dataset for interdictions at sea. It announces each repatriation in a
   release, usually with a running fiscal-year count of Cubans interdicted.
   The feed holds only the newest 100 bulletins (about three days), so this
   script must run at least daily and keeps its own log. It is the fast
   signal: a boat surge shows up here weeks before CBP's monthly file.

Why it matters for the Memo: a migration wave is the one way the Cuba
crisis reaches U.S. soil. It drives detention and charter-flight demand,
Florida politics, and Havana's bargaining position (Mariel 1980, the
rafters of 1994).

What neither source shows: people leaving Cuba for anywhere else, people
going back voluntarily, removal flights, or landings nobody caught.

Outputs
  quant/data/cuba_migration_cbp.csv     one row per month
  quant/data/cuba_migration_uscg.csv    one row per Coast Guard release
  src/data/cubaMigration.json           what the site page reads

Each source fails soft: if one is down, the other still updates and the
old rows stay.

Run locally:
    python scripts/fetch_cuba_migration.py --data-dir data --json-out ../src/data/cubaMigration.json
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
import sys
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

CBP_PAGE = "https://www.cbp.gov/document/stats/nationwide-encounters"
CBP_HOST = "https://www.cbp.gov"
USCG_FEED = "https://content.govdelivery.com/accounts/USDHSCG/feed.rss"
# cbp.gov turns away clients without a browser-style agent string.
UA = "Mozilla/5.0 (X11; Linux x86_64) fulcrum-memo-pipeline/1.0"

MONTHS = ["OCT", "NOV", "DEC", "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP"]
CBP_COLS = ["month", "total", "southwest_land", "northern_land", "other",
            "usbp_miami_sector", "ofo_miami", "usbp", "ofo"]
USCG_COLS = ["date", "title", "url", "cubans_repatriated", "fy_start", "cubans_fy_to_date"]

# Coast Guard fiscal-year totals of Cubans interdicted at sea, as printed in
# its own release of Aug 27, 2022 (bulletin 329eca7). Later years are not
# hard-coded: they come from the running count in new releases.
USCG_FY_HISTORY = {2016: 5396, 2017: 1468, 2018: 259, 2019: 313, 2020: 49, 2021: 838}
USCG_FY_SOURCE = "https://content.govdelivery.com/accounts/USDHSCG/bulletins/329eca7"

RELEASE_HINT = re.compile(r"cuba|migrant|repatriat|interdict", re.I)


def get(url: str, *, accept: str = "*/*", retries: int = 3, timeout: int = 120) -> bytes:
    last: Exception | None = None
    for i in range(retries):
        try:
            req = Request(url, headers={"User-Agent": UA, "Accept": accept})
            with urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001 - network errors of any kind retry
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"GET {url} failed: {last}")


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(rows: list[dict], cols: list[str], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


# --------------------------------------------------------------------------
# CBP
# --------------------------------------------------------------------------

def cbp_latest_csv_url() -> str:
    page = get(CBP_PAGE, accept="text/html").decode("utf-8", "replace")
    links = re.findall(r'href="([^"]*nationwide-encounters[^"]*-aor\.csv)"', page)
    if not links:
        raise RuntimeError("no -aor.csv link on the CBP page")
    # Paths look like /sites/default/files/2026-12/...; newest folder wins.
    def key(u: str) -> str:
        m = re.search(r"/files/(\d{4}-\d{2})/", u)
        return m.group(1) if m else ""
    best = max(links, key=key)
    return best if best.startswith("http") else CBP_HOST + best


def cbp_month(fy_label: str, mon: str) -> str:
    fy = int(fy_label[:4])
    i = MONTHS.index(mon.strip().upper())
    year = fy - 1 if i < 3 else fy
    month = (i + 9) % 12 + 1
    return f"{year:04d}-{month:02d}"


def fetch_cbp() -> tuple[list[dict], str]:
    url = cbp_latest_csv_url()
    text = get(url).decode("utf-8-sig", "replace")
    agg: dict[str, dict[str, int]] = {}
    for r in csv.DictReader(io.StringIO(text)):
        if r.get("Citizenship", "").strip().upper() != "CUBA":
            continue
        m = cbp_month(r["Fiscal Year"], r["Month (abbv)"])
        n = int(float(r["Encounter Count"] or 0))
        a = agg.setdefault(m, {c: 0 for c in CBP_COLS[1:]})
        a["total"] += n
        region = r.get("Land Border Region", "")
        a["southwest_land" if region.startswith("Southwest") else
          "northern_land" if region.startswith("Northern") else "other"] += n
        usbp = r.get("Component", "").startswith("U.S. Border Patrol")
        a["usbp" if usbp else "ofo"] += n
        aor = r.get("AOR (Abbv)", "").strip()
        if usbp and aor == "MIP":
            a["usbp_miami_sector"] += n
        if not usbp and aor == "Miami":
            a["ofo_miami"] += n
    if not agg:
        raise RuntimeError("CBP file has no rows for Cuba")
    return [{"month": m, **v} for m, v in sorted(agg.items())], url


# --------------------------------------------------------------------------
# Coast Guard
# --------------------------------------------------------------------------

def plain(markup: str) -> str:
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", markup, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def to_int(s: str) -> int:
    return int(s.replace(",", ""))


def parse_release(title: str, body: str) -> dict:
    out = {"cubans_repatriated": "", "fy_start": "", "cubans_fy_to_date": ""}
    for text in (title, body):
        m = re.search(r"repatriat\w*\s+([\d,]+)\s+(?:people|Cubans?|Cuban migrants|migrants)\s+to\s+Cuba", text, re.I)
        if m:
            out["cubans_repatriated"] = to_int(m.group(1))
            break
    m = re.search(r"Since Oct\.? 1, (\d{4}),? Coast Guard crews (?:have )?interdicted ([\d,]+) Cubans", body, re.I)
    if m:
        out["fy_start"] = int(m.group(1))
        out["cubans_fy_to_date"] = to_int(m.group(2))
    return out


def fetch_uscg(seen: set[str]) -> list[dict]:
    feed = get(USCG_FEED, accept="application/rss+xml, application/xml, text/xml").decode("utf-8", "replace")
    rows: list[dict] = []
    for item in re.findall(r"<item>(.*?)</item>", feed, re.S):
        def tag(name: str) -> str:
            m = re.search(rf"<{name}>(.*?)</{name}>", item, re.S)
            return html.unescape(m.group(1)).strip() if m else ""
        title, link, desc = tag("title"), tag("link"), plain(tag("description"))
        if not link or link in seen:
            continue
        # Notices to mariners make up most of the feed; skip them cheaply.
        if not RELEASE_HINT.search(title):
            continue
        try:
            body = plain(get(link, accept="text/html", timeout=60).decode("utf-8", "replace"))
        except Exception:  # noqa: BLE001
            body = desc
        if not re.search(r"\bCuban?s?\b", title + " " + body):
            continue
        try:
            date = parsedate_to_datetime(tag("pubDate")).astimezone(timezone.utc).strftime("%Y-%m-%d")
        except Exception:  # noqa: BLE001
            date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        rows.append({"date": date, "title": title, "url": link, **parse_release(title, body)})
    return rows


# --------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--json-out", default="../src/data/cubaMigration.json")
    ap.add_argument("--summary-out", default="")
    a = ap.parse_args()

    data_dir = Path(a.data_dir)
    cbp_path = data_dir / "cuba_migration_cbp.csv"
    uscg_path = data_dir / "cuba_migration_uscg.csv"
    summary: dict = {"ran": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}

    # CBP: new pull overwrites the months it covers (CBP revises), keeps the rest.
    cbp = {r["month"]: r for r in read_csv(cbp_path)}
    cbp_source = ""
    try:
        fresh, cbp_source = fetch_cbp()
        for r in fresh:
            cbp[r["month"]] = r
        summary["cbp"] = {"ok": True, "source": cbp_source, "months": len(fresh), "latest": fresh[-1]["month"]}
    except Exception as e:  # noqa: BLE001
        summary["cbp"] = {"ok": False, "error": str(e)}
        print(f"WARNING: CBP pull failed, keeping old rows: {e}", file=sys.stderr)
    cbp_rows = [cbp[m] for m in sorted(cbp)]

    uscg_rows = read_csv(uscg_path)
    try:
        new = fetch_uscg({r["url"] for r in uscg_rows})
        uscg_rows = sorted(uscg_rows + new, key=lambda r: (r["date"], r["url"]))
        summary["uscg"] = {"ok": True, "new": len(new)}
    except Exception as e:  # noqa: BLE001
        summary["uscg"] = {"ok": False, "error": str(e)}
        print(f"WARNING: Coast Guard pull failed, keeping old rows: {e}", file=sys.stderr)

    if not cbp_rows:
        print("ERROR: no CBP data at all", file=sys.stderr)
        return 1

    write_csv(cbp_rows, CBP_COLS, cbp_path)
    write_csv(uscg_rows, USCG_COLS, uscg_path)

    old = {}
    out_path = Path(a.json_out)
    if out_path.exists():
        try:
            old = json.loads(out_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            old = {}

    def num(v: object) -> int | None:
        return int(v) if str(v).strip() != "" else None

    payload = {
        "cbp": {
            "source": cbp_source or old.get("cbp", {}).get("source", ""),
            "page": CBP_PAGE,
            "checked": summary["ran"] if summary["cbp"]["ok"] else old.get("cbp", {}).get("checked", ""),
            "rows": [{
                "m": r["month"], "total": int(r["total"]), "sw": int(r["southwest_land"]),
                "north": int(r["northern_land"]), "other": int(r["other"]),
                "miamiSector": int(r["usbp_miami_sector"]), "miamiPorts": int(r["ofo_miami"]),
            } for r in cbp_rows],
        },
        "uscg": {
            "feed": USCG_FEED,
            "checked": summary["ran"] if summary["uscg"]["ok"] else old.get("uscg", {}).get("checked", ""),
            "watchingSince": old.get("uscg", {}).get("watchingSince") or summary["ran"][:10],
            "releases": [{
                "date": r["date"], "title": r["title"], "url": r["url"],
                "repatriated": num(r.get("cubans_repatriated", "")),
                "fyStart": num(r.get("fy_start", "")),
                "fyToDate": num(r.get("cubans_fy_to_date", "")),
            } for r in uscg_rows],
            "fyHistory": [{"fy": fy, "cubans": n} for fy, n in sorted(USCG_FY_HISTORY.items())],
            "fyHistorySource": USCG_FY_SOURCE,
        },
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    if a.summary_out:
        Path(a.summary_out).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
