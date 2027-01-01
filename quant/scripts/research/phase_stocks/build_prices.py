"""
Monthly stock prices for the phase-backtest companies, dead ones included.

Source: SEC fails-to-deliver files, which carry each security's prior close for
every day it had a fail. They keep delisted and OTC names that free price sites
drop, so returns are not flattered by survivors. Prices are raw (not split adjusted).

Runs in GitHub Actions (www.sec.gov refuses cloud sessions).
out: quant/research/phase_stocks/prices.csv.gz  cik,sym,cusip,ym,first,last,last_day,hi,lo,n,ssq,days
     quant/research/phase_stocks/splits.csv     sym,date,ratio   (current tickers, for checking)
"""
import csv, gzip, io, json, math, os, re, sys, time, urllib.request, zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

R = Path(__file__).resolve().parents[3]
D = R / "research/phase_stocks"
UA = os.environ["SEC_USER_AGENT"].strip()


def get(u, ua=UA):
    for a in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": ua}), timeout=90) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(2 ** a)
    raise RuntimeError(f"{u}: {err}")


STOP = re.compile(r"\b(INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|PLC|LP|LLC|LLP|NV|SA|AG|THE|HOLDINGS?|HLDGS?|HLDG|GROUP|GRP|COM|COMMON|STOCK|STK|CL|CLASS|A|B|C|NEW|DE|DEL|NEV|NY|MD|SHS|SHARES|ORD|ORDINARY|PAR|\d+)\b")
BAD = re.compile(r"\b(WT|WTS|WARRANTS?|WARR|UNITS?|UTS?|RTS?|RIGHTS?|PFD|PREF|PREFERRED|NOTES?|NTS?|DEB|DEP(OSITARY)? SHS?|CVT|\d+(\.\d+)?%|ETF|FUND)\b")


def norm(s):
    s = re.sub(r"/[A-Z]{2,3}/?|\\[A-Z]{2,3}\\?", " ", s.upper())
    s = re.sub(r"[^A-Z0-9 ]", " ", s.replace("&", " AND ").replace("'", ""))
    return " ".join(STOP.sub(" ", s).split())


def companies():
    """cik -> tickers and names, from submissions.zip. iXBRL file names carry the ticker of the day."""
    want = {int(x) for x in (D / "ciks.txt").read_text().split()}
    sym, name = defaultdict(set), defaultdict(set)
    with zipfile.ZipFile(R / ".cache/sec/submissions.zip") as z:
        for m in z.namelist():
            g = re.match(r"CIK(\d{10})(-submissions-\d+)?\.json", m)
            if not g or int(g[1]) not in want:
                continue
            c, j = int(g[1]), json.loads(z.read(m))
            f = j if g[2] else j["filings"]["recent"]
            if not g[2]:
                for t in j.get("tickers") or []:
                    sym[t.replace("-", "").upper()].add(c)
                for n in [j["name"]] + [x["name"] for x in j.get("formerNames") or []]:
                    if len(norm(n)) >= 4:
                        name[norm(n)].add(c)
            for fm, doc in zip(f["form"], f["primaryDocument"]):
                if fm in ("10-K", "10-Q"):
                    k = re.match(r"([a-z]{1,5})[-_]?\d{6,8}(x?10[kq])?\w*\.htm", doc.lower())
                    if k:
                        sym[k[1].upper()].add(c)
    return sym, name


def main():
    sym, name = companies()
    print(len(sym), "symbols", len(name), "names", flush=True)
    page = "".join(get(u).decode("utf-8", "replace") for u in ["https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data"])
    links = sorted({l for l in re.findall(r'href="([^"]*cnsfails(\d{6})[ab][^"]*\.zip)"', page) if l[1] >= "201201"}, key=lambda l: l[0].split("cnsfails")[1])
    print(len(links), "files", links[0][0], links[-1][0], flush=True)
    M, prev, who = {}, {}, {}

    def fetch(l):
        return get(l[0] if l[0].startswith("http") else "https://www.sec.gov" + l[0])

    def match(s, n, cu):
        k = (s, n, cu)
        if k not in who:
            a = name.get(norm(n), set())
            b = sym.get(s, set()) | (sym.get(s[:-1], set()) if len(s) == 5 and s[-1] in "QEDFY" else set())
            x = a & b
            c = x or (a if len(a) == 1 else set())
            if not c and len(b) == 1:  # ticker match needs the first word of the name to agree (tickers get reused)
                w = norm(n).split()[:1]
                own = [q for q, cs in name.items() if b & cs] if w else []
                if any(q.split()[0][:5] == w[0][:5] for q in own):
                    c = b
            who[k] = tuple(sorted(c)) if not BAD.search(n.upper()) else ()
        return who[k]

    with ThreadPoolExecutor(3) as pool:
        for i in range(0, len(links), 12):
            for l, raw in zip(links[i:i + 12], pool.map(fetch, links[i:i + 12])):
                z = zipfile.ZipFile(io.BytesIO(raw))
                rows = []
                for ln in z.read(z.namelist()[0]).decode("latin-1").splitlines()[1:]:
                    p = ln.split("|")
                    if len(p) < 6:
                        continue
                    try:
                        px = float(p[-1])
                    except ValueError:
                        continue
                    if px > 0:
                        rows.append((p[0], p[1], p[2].strip(), "|".join(p[4:-1]).strip(), px))
                rows.sort()
                for d, cu, s, n, px in rows:
                    for c in match(s, n, cu):
                        k = (c, s, cu, d[:6])
                        m = M.setdefault(k, [px, px, d, px, px, 0, 0.0, 0])
                        q = prev.get((c, s, cu))
                        if q and d > q[0]:
                            t = (time.mktime(time.strptime(d, "%Y%m%d")) - time.mktime(time.strptime(q[0], "%Y%m%d"))) / 86400
                            if t <= 10:
                                m[6] += math.log(px / q[1]) ** 2
                                m[7] += round(t)
                        if not q or d >= q[0]:
                            prev[(c, s, cu)] = (d, px)
                        m[1], m[2], m[3], m[4], m[5] = px, d, max(m[3], px), min(m[4], px), m[5] + 1
            print(i, len(M), flush=True)
    with gzip.open(D / "prices.csv.gz", "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow("cik,sym,cusip,ym,first,last,last_day,hi,lo,n,ssq,days".split(","))
        for (c, s, cu, ym), m in sorted(M.items()):
            w.writerow([c, s, cu, ym] + m[:3] + [m[3], m[4], m[5], round(m[6], 5), m[7]])
    print(len({k[0] for k in M}), "companies priced,", len(M), "rows", flush=True)

    # split dates for tickers that still trade (facts, used to check the split rule)
    live = sorted({s for (c, s, cu, ym) in M if ym >= "202610"})
    out = []

    def sp(s):
        try:
            u = f"https://query1.finance.yahoo.com/v8/finance/chart/{s}?period1=1293840000&period2=1798500000&interval=3mo&events=split"
            e = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())
            ev = e["chart"]["result"][0].get("events", {}).get("splits", {})
            return [(s, time.strftime("%Y-%m-%d", time.gmtime(x["date"])), x["numerator"] / x["denominator"]) for x in ev.values()]
        except Exception as e:  # noqa: BLE001
            return type(e).__name__
    with ThreadPoolExecutor(4) as pool:
        res = list(pool.map(sp, live))
    bad = sum(isinstance(r, str) for r in res)
    for r in res:
        if not isinstance(r, str):
            out += r
    print(len(live), "live tickers", bad, "failed", len(out), "splits")
    with open(D / "splits.csv", "w", newline="") as f:
        csv.writer(f).writerows([("sym", "date", "ratio")] + sorted(out))


if __name__ == "__main__":
    sys.exit(main())
