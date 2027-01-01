"""
oracle_store.py: copy the Distress Radar's data to the private Oracle bucket.

    python quant/scripts/oracle_store.py pull      write the filing text to quant/data/distress_text/
    python quant/scripts/oracle_store.py push      upload what is new or changed
    python quant/scripts/oracle_store.py verify    check the bucket against this checkout

The bucket holds the only full copy of the filing text; quant/data/distress_text/*.json is not in git.

What goes where (all gzipped):
    filings/text/YYYY-MM.jsonl.gz     cached filing text, one line per filing, by month filed
    filings/checked_8k.txt.gz         backup of _checked_8k.txt, which stays in git
    scores/filings/YYYY-MM.csv.gz     Claude's verdicts; the month's last copy is kept for good
    scores/watchlist/YYYY-MM-DD.json.gz   weekly balance-sheet watchlist, kept for good
    snapshots/YYYY-MM-DD/...          daily copy of the pipeline tables (the bucket deletes these
                                      after 365 days)

Filing text is bundled by month because the free tier counts requests: one object per filing would
cost over 3,000 requests for each full read, against 50,000 free a month.

A push never drops a filing. Each bundle is merged with the copy already in the bucket, because the
daily branch can be rebuilt from main and then holds fewer filings than an earlier run uploaded.

Settings come from the environment: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY (an Oracle customer
secret key), ORACLE_S3_ENDPOINT, ORACLE_S3_REGION, ORACLE_BUCKET.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from distress_text import REPO, TEXT_DIR, save_cache  # noqa: E402

CHECKED = TEXT_DIR / "_checked_8k.txt"
CHECKED_KEY = "filings/checked_8k.txt.gz"
TEXT_PREFIX = "filings/text/"
DATA = REPO / "quant" / "data"
FEED = DATA / "distress_filings.csv"
SCORES = DATA / "distress_scores.csv"
WATCHLIST = REPO / "src" / "data" / "distressRadar.json"
SNAPSHOT_FILES = ["distress_filings.csv", "distress_scores.csv", "distress_issuers.csv",
                  "distress_debt_lookup.json"]


def pack(body: bytes) -> bytes:
    return gzip.compress(body, mtime=0)  # no timestamp, so equal content gives equal bytes


class Store:
    def __init__(self) -> None:
        import boto3
        from botocore.config import Config

        self.bucket = os.environ["ORACLE_BUCKET"]
        self.s3 = boto3.client(
            "s3",
            endpoint_url=os.environ["ORACLE_S3_ENDPOINT"],
            region_name=os.environ["ORACLE_S3_REGION"],
            config=Config(s3={"addressing_style": "path"},
                          retries={"max_attempts": 5, "mode": "standard"},
                          request_checksum_calculation="when_required",
                          response_checksum_validation="when_required"),
        )
        self.requests = 0
        self.sizes: dict[str, int] = {}
        for page in self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket):
            self.requests += 1
            for o in page.get("Contents", []):
                self.sizes[o["Key"]] = o["Size"]

    def get(self, key: str) -> bytes | None:
        """The unzipped object, or None if the listing does not have it. A listed object that cannot
        be read raises, so a permission problem can never look like an empty bucket."""
        if key not in self.sizes:
            return None
        self.requests += 1
        return gzip.decompress(self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read())

    def put(self, key: str, body: bytes) -> None:
        z = pack(body)
        self.requests += 1
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=z, ContentType="application/gzip")
        self.sizes[key] = len(z)
        print(f"  uploaded {key} ({len(z) / 1e6:.2f} MB)")

    def put_if_changed(self, key: str, body: bytes) -> bool:
        if self.get(key) == body:
            return False
        self.put(key, body)
        return True

    def report(self) -> None:
        print(f"Bucket: {len(self.sizes)} objects, {sum(self.sizes.values()) / 1e6:.1f} MB of 10,000 MB free. "
              f"This run made {self.requests} requests of 50,000 free a month.")


# ----------------------------------------------------------------- filing text

def local_months() -> dict[str, dict[str, dict]]:
    """{month filed: {accession number: cached entry}} for this checkout."""
    months: dict[str, dict[str, dict]] = defaultdict(dict)
    for p in sorted(TEXT_DIR.glob("*.json")):
        e = json.loads(p.read_text(encoding="utf-8"))
        months[e["filed_date"][:7]][e["accession_no"]] = e
    return months


def to_jsonl(entries: dict[str, dict]) -> bytes:
    return "".join(json.dumps(entries[k], ensure_ascii=False) + "\n"
                   for k in sorted(entries)).encode("utf-8")


def from_jsonl(body: bytes | None) -> dict[str, dict]:
    # Split on "\n" only: filing text can contain other characters that splitlines() breaks on.
    entries = (json.loads(ln) for ln in (body or b"").decode("utf-8").split("\n") if ln)
    return {e["accession_no"]: e for e in entries}


def merge(remote: dict[str, dict], local: dict[str, dict]) -> dict[str, dict]:
    """Every filing from both sides. The later extraction wins; on a tie, this checkout does."""
    out = dict(remote)
    for acc, e in local.items():
        if acc not in out or e.get("extracted_at", "") >= out[acc].get("extracted_at", ""):
            out[acc] = e
    return out


def checked_set(body: bytes | None) -> set[str]:
    return {ln.strip() for ln in (body or b"").decode("utf-8").splitlines() if ln.strip()}


# ----------------------------------------------------------------- commands

def push(store: Store) -> int:
    now = datetime.now(timezone.utc)
    changed = 0
    for month, local in sorted(local_months().items()):
        key = f"{TEXT_PREFIX}{month}.jsonl.gz"
        old = store.get(key)
        new = to_jsonl(merge(from_jsonl(old), local))
        if new != old:
            store.put(key, new)
            changed += 1

    if CHECKED.exists():
        ids = checked_set(CHECKED.read_bytes()) | checked_set(store.get(CHECKED_KEY))
        changed += store.put_if_changed(CHECKED_KEY, ("\n".join(sorted(ids)) + "\n").encode())

    if SCORES.exists():
        changed += store.put_if_changed(f"scores/filings/{now:%Y-%m}.csv.gz", SCORES.read_bytes())
    if WATCHLIST.exists():
        body = WATCHLIST.read_bytes()
        changed += store.put_if_changed(f"scores/watchlist/{json.loads(body)['asOf']}.json.gz", body)
    for name in SNAPSHOT_FILES:
        p = DATA / name
        if p.exists():
            changed += store.put_if_changed(f"snapshots/{now:%Y-%m-%d}/{name}.gz", p.read_bytes())
    print(f"{changed} object(s) uploaded.")
    return 0


def verify(store: Store) -> int:
    """Every filing in the feed must have its text in the bucket, and any text in this checkout must be
    there word for word or as a later extraction."""
    local = {acc: e for m in local_months().values() for acc, e in m.items()}
    with FEED.open(encoding="utf-8", newline="") as f:
        feed = {r["accession_no"] for r in csv.DictReader(f)}
    remote: dict[str, dict] = {}
    for key in sorted(k for k in store.sizes if k.startswith(TEXT_PREFIX)):
        month = from_jsonl(store.get(key))
        print(f"  {key}: {len(month)} filings")
        remote.update(month)
    missing = feed - set(remote)
    wrong = {acc for acc, e in local.items()
             if remote.get(acc) != e
             and remote.get(acc, {}).get("extracted_at", "") <= e.get("extracted_at", "")}
    bad = sorted(missing | wrong)
    print(f"  feed: {len(feed)} filings, {len(missing)} without text in the bucket")
    print(f"  this checkout: {len(local)} filing texts, {len(wrong)} missing from the bucket or different")
    if CHECKED.exists():
        lost = checked_set(CHECKED.read_bytes()) - checked_set(store.get(CHECKED_KEY))
        if lost:
            bad += sorted(lost)
            print(f"  checked 8-K list: {len(lost)} missing")
    if bad:
        print(f"::error::Oracle copy does not match: {len(bad)} problem(s), first {bad[:5]}")
        return 1
    print(f"Verified: the bucket has the text of all {len(feed)} filings in the feed.")
    return 0


def pull(store: Store) -> int:
    """Write the bucket's filing text into the checkout, keeping any later local extraction."""
    written = 0
    local = {acc: e for m in local_months().values() for acc, e in m.items()}
    for key in sorted(k for k in store.sizes if k.startswith(TEXT_PREFIX)):
        remote = from_jsonl(store.get(key))
        for acc, e in remote.items():
            if merge({acc: e}, {acc: local[acc]} if acc in local else {})[acc] != local.get(acc):
                save_cache(e)
                written += 1
    # _checked_8k.txt is left alone. It must match the feed CSV on the same branch: marking an 8-K as read
    # when its rows were on a branch that was thrown away would skip that filing for good.
    if not any(k.startswith(TEXT_PREFIX) for k in store.sizes):
        print("::error::The bucket has no filing text.")
        return 1
    print(f"{written} filing(s) written to {TEXT_DIR.relative_to(REPO)}.")
    return 0


def require_settings() -> bool:
    missing = [v for v in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "ORACLE_S3_ENDPOINT",
                           "ORACLE_S3_REGION", "ORACLE_BUCKET") if not os.environ.get(v)]
    if missing:
        print(f"::error::Not set: {', '.join(missing)}")
    return not missing


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["push", "verify", "pull"])
    command = ap.parse_args().command
    if not require_settings():
        return 1
    store = Store()
    code = {"push": push, "verify": verify, "pull": pull}[command](store)
    store.report()
    return code


if __name__ == "__main__":
    sys.exit(main())
