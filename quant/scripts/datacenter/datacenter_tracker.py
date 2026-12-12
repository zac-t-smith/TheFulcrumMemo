"""
datacenter_tracker.py — AI data-center construction from Sentinel-2
====================================================================

Measures construction progress at large data-center campuses from free
Sentinel-2 L2A imagery (10 m), one clear scene per month since Jan 2024.

Per site and month it records:
  cleared  hectares that lost vegetation (NDVI < 0.22) and stayed bare in
           every later scene, if the pixel was green at some point in 2024.
           Farm fields that were bare about a year earlier are excluded.
  built    hectares that turned bright (mean visible reflectance > 0.20)
           and stayed bright: roofs, concrete and gravel pads.

Imagery: AWS open-data bucket sentinel-cogs (no key). Only a small window
around each site is read from each COG, via GDAL /vsicurl range requests.

Stages (all run by default):
  pull     fetch new months into the cache dir (npz bands + png chip)
  metrics  stack all months, compute first-cleared / first-built per pixel
  build    write src/data/datacenterTracker.json and the site images in
           public/trackers/datacenters/ (monthly jpgs + one change mask)

The cache dir holds about 130 MB per site and is NOT committed. In CI it
is kept between runs with actions/cache, so a weekly run only downloads
the new month.

Run locally:
    pip install rasterio numpy pillow
    python quant/scripts/datacenter/datacenter_tracker.py --cache /tmp/dc-cache

Run in CI: .github/workflows/datacenter-tracker.yml
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif")
os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "3")
os.environ.setdefault("GDAL_HTTP_RETRY_DELAY", "2")

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from PIL import Image  # noqa: E402
from rasterio.warp import transform  # noqa: E402
from rasterio.windows import from_bounds  # noqa: E402

BUCKET = "https://sentinel-cogs.s3.us-west-2.amazonaws.com"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]

NDVI_BARE = 0.22
NDVI_GREEN = 0.45
BRIGHT = 0.20
MAX_CLOUD = 0.08
HA_PER_PX = 0.01  # 10 m pixel
RETRY_MONTHS = 3  # months this recent with no clear scene are retried each run


# ----------------------------------------------------------------- pull ---

def s3_prefixes(prefix: str) -> list[str]:
    url = f"{BUCKET}/?list-type=2&prefix={prefix}&delimiter=/"
    xml = urllib.request.urlopen(url, timeout=60).read()
    ns = {"s": "http://s3.amazonaws.com/doc/2006-03-01/"}
    return [p.text for p in ET.fromstring(xml).findall("s:CommonPrefixes/s:Prefix", ns)]


def month_list(start: str, end: str) -> list[str]:
    y, m = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    out = []
    while (y, m) <= (ey, em):
        out.append(f"{y}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def months_ago(ym: str, today: date) -> int:
    y, m = map(int, ym.split("-"))
    return (today.year - y) * 12 + today.month - m


def pull_site(key: str, cfg: dict, months: list[str], cache: Path, today: date) -> dict:
    out = cache / key
    out.mkdir(parents=True, exist_ok=True)
    meta_path = out / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    lat, lon, half = cfg["lat"], cfg["lon"], cfg["half_km"] * 1000
    z, band, sq = re.match(r"(\d+)([A-Z])([A-Z]{2})", cfg["tile"]).groups()

    def window(src):
        xs, ys = transform("EPSG:4326", src.crs, [lon], [lat])
        return from_bounds(xs[0] - half, ys[0] - half, xs[0] + half, ys[0] + half, src.transform)

    def read(scene: str, b: str):
        with rasterio.open(f"/vsicurl/{BUCKET}/{scene}{b}.tif") as s:
            return s.read(1, window=window(s), boundless=True, fill_value=0)

    for ym in months:
        have = meta.get(ym)
        if have and (out / f"{ym}.npz").exists():
            continue
        if ym in meta and have is None and months_ago(ym, today) > RETRY_MONTHS:
            continue  # old month with no clear scene: don't keep re-scanning
        y, m = ym.split("-")
        scenes = s3_prefixes(f"sentinel-s2-l2a-cogs/{z}/{band}/{sq}/{y}/{int(m)}/")
        best = None
        for sc in scenes:
            try:
                scl = read(sc, "SCL")
            except Exception as e:  # noqa: BLE001
                print("  skip", sc, e)
                continue
            valid = scl > 0
            if valid.mean() < 0.95:
                continue  # site not fully inside this scene's footprint
            bad = np.isin(scl, [1, 3, 8, 9, 10, 11])
            cf = float(bad[valid].mean())
            if best is None or cf < best[1]:
                best = (sc, cf)
            if cf < 0.01:
                break
        if not best or best[1] > MAX_CLOUD:
            print(f"  {key} {ym}: no clear scene", best and round(best[1], 3))
            meta[ym] = None
            meta_path.write_text(json.dumps(meta, indent=1))
            continue
        sc = best[0]
        b2, b3, b4, b8 = (read(sc, b).astype("float32") / 10000 for b in ("B02", "B03", "B04", "B08"))
        np.savez_compressed(out / f"{ym}.npz", b2=b2, b3=b3, b4=b4, b8=b8)
        rgb = np.clip((np.dstack([b4, b3, b2]) / 0.30) ** (1 / 1.6), 0, 1)
        Image.fromarray((rgb * 255).astype("uint8")).save(out / f"{ym}.png")
        d8 = re.search(r"_(\d{8})_", sc).group(1)
        meta[ym] = {
            "scene": sc.rstrip("/").split("/")[-1],
            "date": f"{d8[:4]}-{d8[4:6]}-{d8[6:]}",
            "cloud": round(best[1], 4),
        }
        print(f"  {key} {ym}: {meta[ym]}", flush=True)
        meta_path.write_text(json.dumps(meta, indent=1))
    return meta


# -------------------------------------------------------------- metrics ---

def first_persist(mask: np.ndarray) -> np.ndarray:
    """Index of the first scene after which the pixel stays True (1 miss allowed)."""
    T = mask.shape[0]
    out = np.full(mask.shape[1:], -1)
    for t in range(T - 1, -1, -1):
        rest = mask[t:]
        ok = (rest.sum(0) >= rest.shape[0] - (1 if rest.shape[0] >= 4 else 0)) & mask[t]
        out[ok] = t
    return out


def metrics_site(key: str, cfg: dict, meta: dict, cache: Path):
    d = cache / key
    months = sorted(k for k, v in meta.items() if v and (d / f"{k}.npz").exists())
    st = {m: np.load(d / f"{m}.npz") for m in months}
    ndvi = np.stack([(st[m]["b8"] - st[m]["b4"]) / (st[m]["b8"] + st[m]["b4"] + 1e-6) for m in months])
    bri = np.stack([(st[m]["b2"] + st[m]["b3"] + st[m]["b4"]) / 3 for m in months])
    T = len(months)
    base = [i for i, m in enumerate(months) if m.startswith("2024")]
    veg24 = ndvi[base].max(0) > NDVI_GREEN
    bare = ndvi < NDVI_BARE
    cl = first_persist(bare)
    cl[~veg24] = -1

    # Reject farm-field cycles: bare about a year before and green in between.
    idx = {m: i for i, m in enumerate(months)}

    def back(t: int, k: int):
        y, mo = map(int, months[t].split("-"))
        mo -= k
        while mo <= 0:
            mo += 12
            y -= 1
        for dm in (0, -1, 1):
            mm, yy = mo + dm, y
            if mm <= 0:
                mm, yy = mm + 12, yy - 1
            if mm > 12:
                mm, yy = mm - 12, yy + 1
            if f"{yy}-{mm:02d}" in idx:
                return idx[f"{yy}-{mm:02d}"]
        return None

    for t in range(T):
        j = back(t, 12)
        if j is None:
            continue
        field = (cl == t) & bare[j] & (ndvi[j:t].max(0) > NDVI_GREEN)
        cl[field] = -1

    H, W = cl.shape
    a = cfg.get("aoi", [0, 0, 1, 1])
    in_aoi = np.zeros((H, W), bool)
    in_aoi[int(a[1] * H):int(a[3] * H), int(a[0] * W):int(a[2] * W)] = True
    br = first_persist(bri > BRIGHT)
    br[~veg24] = -1
    cl[~in_aoi] = -1
    br[~in_aoi] = -1

    rows = []
    for t, m in enumerate(months):
        rows.append({
            "m": m,
            "date": meta[m]["date"],
            "cleared": round(float(((cl >= 0) & (cl <= t)).sum() * HA_PER_PX), 1),
            "built": round(float(((br >= 0) & (br <= t)).sum() * HA_PER_PX), 1),
            "scene": meta[m]["scene"],
        })
    return months, rows, cl, br


# ---------------------------------------------------------------- build ---

def build_site(key: str, cfg: dict, months: list[str], cl, br, cache: Path, img_dir: Path) -> None:
    px = cfg["px"]
    img_dir.mkdir(parents=True, exist_ok=True)
    for m in months:
        im = Image.open(cache / key / f"{m}.png").convert("RGB")
        if im.size != (px, px):
            im = im.resize((px, px), Image.LANCZOS)
        im.save(img_dir / f"{key}-{m}.jpg", quality=82, optimize=True)
    # Change mask: R = first-cleared index + 1, G = first-built index + 1, 0 = never.
    mask = np.zeros(cl.shape + (3,), "uint8")
    mask[..., 0] = (cl + 1).clip(0, 255)
    mask[..., 1] = (br + 1).clip(0, 255)
    Image.fromarray(mask).resize((px, px), Image.NEAREST).save(img_dir / f"{key}-change.png", optimize=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="Sentinel-2 data-center construction tracker")
    ap.add_argument("--cache", default=os.environ.get("DC_CACHE", "quant/.cache/datacenter"))
    ap.add_argument("--sites", default=str(HERE / "sites.json"))
    ap.add_argument("--json-out", default=str(REPO / "src/data/datacenterTracker.json"))
    ap.add_argument("--img-dir", default=str(REPO / "public/trackers/datacenters"))
    ap.add_argument("--end", default=None, help="Last month YYYY-MM (default: this month)")
    ap.add_argument("--skip-pull", action="store_true", help="Use the cache only")
    ap.add_argument("--summary-out")
    args = ap.parse_args()

    today = date.today()
    conf = json.loads(Path(args.sites).read_text())
    months = month_list(conf["start"], args.end or f"{today.year}-{today.month:02d}")
    cache = Path(args.cache)
    out: dict = {}
    summary: dict = {}
    for key, cfg in conf["sites"].items():
        print(f"[{key}]", flush=True)
        if args.skip_pull:
            meta = json.loads((cache / key / "meta.json").read_text())
        else:
            meta = pull_site(key, cfg, months, cache, today)
        ms, rows, cl, br = metrics_site(key, cfg, meta, cache)
        build_site(key, cfg, ms, cl, br, cache, Path(args.img_dir))
        out[key] = {"px": cfg["px"], "km": cfg["half_km"] * 2, "rows": rows}
        skipped = [m for m in months if not meta.get(m)]
        summary[key] = {"months": len(rows), "latest": rows[-1], "no_clear_scene": skipped}
        print(f"  latest {rows[-1]}  skipped {skipped}")

    Path(args.json_out).write_text(json.dumps(out, separators=(",", ":")) + "\n")
    if args.summary_out:
        Path(args.summary_out).write_text(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
