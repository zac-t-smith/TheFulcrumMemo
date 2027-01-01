"""
Three free data sets for the phase-backtest companies, cut down to small files.

  insider  SEC Insider Transactions Data Sets (Forms 3/4/5): open-market buys and sales,
           by company and filing month.          -> insider.csv.gz
  short    FINRA equity short interest files, twice a month.  -> short.csv.gz
  nport    SEC Form N-PORT Data Sets: what funds say each company's bonds and loans are
           worth (value against face amount).    -> debt_marks.csv.gz

Runs in GitHub Actions (www.sec.gov and finra.org refuse cloud sessions).
Needs SEC_USER_AGENT and quant/.cache/sec/submissions.zip (names and tickers).
"""
import csv, gzip, io, os, re, sys, tempfile, time, urllib.error, urllib.request, zipfile
from array import array
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_prices import D, UA, companies, get, norm  # noqa: E402

csv.field_size_limit(10**9)
SEC = "https://www.sec.gov"
BROWSER = "Mozilla/5.0 (X11; Linux x86_64)"  # FINRA gets no contact details


def when(s):
    s = (s or "").strip().split(" ")[0].split("T")[0]
    for f in ("%d-%b-%Y", "%Y-%m-%d", "%Y%m%d", "%m/%d/%Y", "%d-%b-%y"):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def links(page_url, pat, first):
    page = get(page_url).decode("utf-8", "replace")
    out = sorted({(q, h if h.startswith("http") else SEC + h) for h, q in re.findall(r'href="([^"]*?(\d{4}q\d)' + pat + r')"', page) if q >= first})
    print(len(out), "files", out[0][0], "to", out[-1][0], flush=True)
    return out


def member(z, stem):
    return next(m for m in z.namelist() if m.upper().split("/")[-1].startswith(stem) and m.lower().endswith((".tsv", ".txt")))


def rows(z, stem):
    with z.open(member(z, stem)) as f:
        r = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"), delimiter="\t", quoting=csv.QUOTE_NONE)
        head = [h.strip().upper() for h in next(r)]
        yield head
        yield from r


# ------------------------------------------------------------------ insider
def insider():
    want = {int(x) for x in (D / "ciks.txt").read_text().split()}
    A = defaultdict(lambda: [0, set(), 0.0, 0.0])  # (cik, ym, code, role) -> tx, owners, usd, shares
    for q, u in links(SEC + "/data-research/sec-markets-data/insider-transactions-data-sets", r"_form345\.zip", "2011q1"):
        z = zipfile.ZipFile(io.BytesIO(get(u)))
        it = rows(z, "SUBMISSION"); h = next(it); ia, ic, idt = h.index("ACCESSION_NUMBER"), h.index("ISSUERCIK"), h.index("FILING_DATE")
        sub = {}
        for r in it:
            c = num(r[ic])
            if c and int(c) in want:
                d = when(r[idt])
                if d:
                    sub[r[ia]] = (int(c), d.year * 100 + d.month)
        it = rows(z, "REPORTINGOWNER"); h = next(it); ia, io_, ir = h.index("ACCESSION_NUMBER"), h.index("RPTOWNERCIK"), h.index("RPTOWNER_RELATIONSHIP")
        own = defaultdict(lambda: [set(), set()])
        for r in it:
            if r[ia] in sub:
                own[r[ia]][0].add(r[io_]); own[r[ia]][1].update(x.strip().upper() for x in r[ir].split(","))
        it = rows(z, "NONDERIV_TRANS"); h = next(it)
        ia, ico, ish, ipx = h.index("ACCESSION_NUMBER"), h.index("TRANS_CODE"), h.index("TRANS_SHARES"), h.index("TRANS_PRICEPERSHARE")
        n = 0
        for r in it:
            if r[ia] not in sub or r[ico] not in ("P", "S"):
                continue
            sh, px = num(r[ish]), num(r[ipx])
            if not sh or not px or sh <= 0 or px <= 0 or px > 2e5 or sh * px > 5e10:
                continue
            c, ym = sub[r[ia]]; who, rel = own.get(r[ia], (set(), set()))
            role = "O" if "OFFICER" in rel else "D" if "DIRECTOR" in rel else "T"  # officer, director only, 10% holder or other
            a = A[(c, ym, r[ico], role)]
            a[0] += 1; a[1].update(who); a[2] += sh * px; a[3] += sh; n += 1
        print(q, len(sub), "filings", n, "buys and sales", flush=True)
    with gzip.open(D / "insider.csv.gz", "wt", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow("cik,ym,code,role,tx,owners,usd,shares".split(","))
        for (c, ym, code, role), a in sorted(A.items()):
            w.writerow([c, ym, code, role, a[0], len(a[1]), round(a[2]), round(a[3])])
    print(len(A), "rows")


# -------------------------------------------------------------------- short
def short():
    sym, _ = companies()
    one = {s: next(iter(c)) for s, c in sym.items() if len(c) == 1}
    days = []
    d = date(2014, 1, 1)
    while d <= date.today():
        nxt = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
        for target in (d.replace(day=15), nxt - timedelta(days=1)):
            days.append([target - timedelta(days=k) for k in range(5)])  # the settlement date is that day or the business day before
        d = nxt

    def fetch(cands):
        for x in cands:
            if x.weekday() > 4:
                continue
            u = f"https://cdn.finra.org/equity/otcmarket/biweekly/shrt{x:%Y%m%d}.csv"
            for a in range(4):
                try:
                    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": BROWSER}), timeout=90) as r:
                        return x, r.read()
                except urllib.error.HTTPError as e:
                    if e.code in (403, 404):
                        break
                    time.sleep(2 * (a + 1))
                except Exception:  # noqa: BLE001
                    time.sleep(2 * (a + 1))
        return cands[0], None

    out, seen = [], defaultdict(lambda: defaultdict(int))
    with ThreadPoolExecutor(4) as pool:
        for x, raw in pool.map(fetch, days):
            if not raw:
                continue
            txt = raw.decode("utf-8", "replace").splitlines()
            delim = "|" if txt[0].count("|") > txt[0].count(",") else ","
            r = csv.reader(txt, delimiter=delim); h = [c.strip() for c in next(r)]
            if not seen:
                print("columns:", h, flush=True)
            col = lambda *keys: next((i for i, c in enumerate(h) if any(k.lower() in c.lower() for k in keys)), None)  # noqa: E731
            isym, ish, iadv, idtc, imk = col("symbolCode", "issueSymbol"), col("currentShort"), col("averageDaily", "averageShort"), col("daysToCover"), col("marketClass", "marketCategoryCode")
            for p in r:
                if len(p) <= max(isym, ish):
                    continue
                mk = p[imk].strip() if imk is not None else ""
                seen[x.year][mk] += 1
                c = one.get(p[isym].strip().upper().replace("-", "").replace(".", "").replace("/", ""))
                if c:
                    out.append([c, p[isym].strip(), f"{x:%Y%m%d}", p[ish].strip(), p[iadv].strip() if iadv is not None else "", p[idtc].strip() if idtc is not None else "", mk])
    for y in sorted(seen):
        print(y, "rows by market code:", dict(sorted(seen[y].items(), key=lambda kv: -kv[1])[:8]), flush=True)
    with gzip.open(D / "short.csv.gz", "wt", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow("cik,sym,date,short,adv,dtc,mkt".split(",")); w.writerows(sorted(out))
    print(len(out), "rows", len({r[2] for r in out}), "dates")


# -------------------------------------------------------------------- nport
KEEP_CAT = {"DBT", "LON"}
_name = _cusip = _curve = None
FRED = Path(__file__).resolve().parents[3] / "data"


def curve():
    """Month-end Treasury yields (3 months, 2 years, 10 years) from the FRED files in quant/data."""
    def load(nm):
        o = {}
        for r in csv.DictReader(open(FRED / f"fred_{nm}.csv")):
            v = num(r.get("value") or r.get(nm))
            d = r.get("date") or r.get("DATE") or r.get("observation_date")
            if v is not None and d:
                o[int(d[:4]) * 100 + int(d[5:7])] = v  # the last day of the month wins
        return o
    t10, s2, s3 = load("DGS10"), load("T10Y2Y"), load("T10Y3M")
    return {ym: (t10[ym] - s3[ym], t10[ym] - s2[ym], t10[ym]) for ym in t10 if ym in s2 and ym in s3}


def treasury(ym, t):
    c = _curve.get(ym) or _curve[max(k for k in _curve if k <= ym)]
    if t <= 0.25:
        return c[0]
    if t <= 2:
        return c[0] + (c[1] - c[0]) * (t - 0.25) / 1.75
    if t <= 10:
        return c[1] + (c[2] - c[1]) * (t - 2) / 8
    return c[2]


def med(a):
    p = sorted(a)
    return p[len(p) // 2] if p else ""


def nport_one(job):
    q, u = job
    tmp = Path(tempfile.gettempdir()) / f"{q}_nport.zip"
    for a in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=300) as r, open(tmp, "wb") as f:
                while True:
                    b = r.read(1 << 22)
                    if not b:
                        break
                    f.write(b)
            break
        except Exception as e:  # noqa: BLE001
            print(q, "retry", e, flush=True); time.sleep(5 * (a + 1))
    z = zipfile.ZipFile(tmp)
    it = rows(z, "SUBMISSION"); h = next(it); ia, ir, ifd = h.index("ACCESSION_NUMBER"), h.index("REPORT_DATE"), h.index("FILING_DATE")
    sub = {}
    for r in it:
        d, fd = when(r[ir]), when(r[ifd])
        if d:
            sub[r[ia]] = (d.year * 100 + d.month, f"{fd:%Y%m%d}" if fd else "", d)
    it = rows(z, "FUND_REPORTED_HOLDING"); h = next(it)
    g = {k: h.index(k) for k in ("ACCESSION_NUMBER", "HOLDING_ID", "ISSUER_NAME", "ISSUER_CUSIP", "BALANCE", "UNIT", "CURRENCY_CODE", "CURRENCY_VALUE", "ASSET_CAT", "ISSUER_TYPE", "FAIR_VALUE_LEVEL")}
    hold, cats, total, how = {}, defaultdict(int), 0, defaultdict(int)
    for r in it:
        total += 1
        if len(r) < len(h):
            continue
        cat = r[g["ASSET_CAT"]]
        cats[(cat, r[g["ISSUER_TYPE"]], r[g["UNIT"]])] += 1
        if cat not in KEEP_CAT or (cat == "DBT" and r[g["ISSUER_TYPE"]] != "CORP") or r[g["UNIT"]] != "PA" or r[g["CURRENCY_CODE"]] != "USD" or r[g["ACCESSION_NUMBER"]] not in sub:
            continue
        c = _name.get(norm(r[g["ISSUER_NAME"]]))
        via = "name"
        if c is None:
            c, via = _cusip.get(r[g["ISSUER_CUSIP"]][:6]), "cusip"
        if c is None:
            continue
        bal, val = num(r[g["BALANCE"]]), num(r[g["CURRENCY_VALUE"]])
        if not bal or val is None or bal < 1000 or val < 0:
            continue
        px = 100 * val / bal
        if px > 130:  # convertibles trading on the stock, or a unit error
            continue
        how[via] += 1
        hold[r[g["HOLDING_ID"]]] = [c, sub[r[g["ACCESSION_NUMBER"]]], cat, bal, val, px, r[g["FAIR_VALUE_LEVEL"]] == "3", r[g["ACCESSION_NUMBER"]], 0, 0, 0, None, None]
    it = rows(z, "DEBT_SECURITY"); h = next(it)
    ih, idf, iar, ipk = h.index("HOLDING_ID"), h.index("IS_DEFAULT"), h.index("ARE_ANY_INTEREST_PAYMENT"), h.index("IS_ANY_PORTION_INTEREST_PAID")
    imt, ict, irt = h.index("MATURITY_DATE"), h.index("COUPON_TYPE"), h.index("ANNUALIZED_RATE")
    kinds = defaultdict(int)
    for r in it:
        x = hold.get(r[ih])
        if x:
            x[8], x[9], x[10] = int(r[idf].strip().upper() == "Y"), int(r[iar].strip().upper() == "Y"), int(r[ipk].strip().upper() == "Y")
            # Spread over Treasuries: what the mark implies the debt yields, less the Treasury yield
            # for the same term (3-month bills for floating-rate debt). Takes the interest-rate
            # effect out of the price.
            kind, mat, rate = r[ict].strip().lower(), when(r[imt]), num(r[irt])
            kinds[kind] += 1
            if mat and rate is not None and 0 <= rate < 40 and kind in ("fixed", "floating", "variable") and x[5] > 0.5:
                t = min(max((mat - x[1][2]).days / 365.25, 1.0), 30.0)
                y = 100 * (rate + (100 - x[5]) / t) / ((100 + x[5]) / 2)
                x[11] = max(-5.0, min(60.0, y - treasury(x[1][0], 0.25 if kind != "fixed" else t)))
                x[12] = t
    try:  # convertibles trade on the stock, so their spread says nothing
        it = rows(z, "CONVERTIBLE_SECURITY_CURRENCY"); h = next(it); ih = h.index("HOLDING_ID")
        for r in it:
            x = hold.get(r[ih])
            if x:
                x[11] = None
    except (StopIteration, ValueError):
        pass
    z.close(); tmp.unlink()
    A = {}
    for c, (ym, fd, _), cat, bal, val, px, l3, acc, df, ar, pk, sp, t in hold.values():
        for k in (cat, "ALL"):
            a = A.setdefault((c, ym, k), [array("f"), set(), 0.0, 0.0, 0, 0, 0, 0, fd or "99999999", array("f"), array("f"), fd or "0"])
            a[0].append(px); a[1].add(acc); a[2] += bal; a[3] += val; a[4] += df; a[5] += ar; a[6] += pk; a[7] += l3
            if fd and fd < a[8]:
                a[8] = fd
            if fd and fd > a[11]:
                a[11] = fd
            if sp is not None:
                a[9].append(sp); a[10].append(t)
    print(q, "coupon kinds:", dict(kinds), flush=True)
    print(q, f"{total:,} holdings, {len(hold):,} matched ({dict(how)}), {len(A):,} company-months; top kinds:", sorted(cats.items(), key=lambda kv: -kv[1])[:6], flush=True)
    return A


def nport():
    global _name, _cusip, _curve
    _curve = curve()
    print(len(_curve), "months of Treasury yields, last", max(_curve), _curve[max(_curve)], flush=True)
    _, name = companies()
    _name = {n: next(iter(c)) for n, c in name.items() if len(c) == 1}
    cu = defaultdict(set)
    for r in csv.DictReader(gzip.open(D / "prices.csv.gz", "rt")):
        if len(r["cusip"]) >= 6:
            cu[r["cusip"][:6]].add(int(r["cik"]))
    _cusip = {k: next(iter(v)) for k, v in cu.items() if len(v) == 1}
    print(len(_name), "names", len(_cusip), "issuer codes", flush=True)
    jobs = links(SEC + "/data-research/sec-markets-data/form-n-port-data-sets", r"_nport\.zip", "2019q4")
    M = {}
    with Pool(3) as pool:
        for A in pool.imap_unordered(nport_one, jobs):
            for k, a in A.items():
                m = M.get(k)
                if m is None:
                    M[k] = a
                else:
                    m[0].extend(a[0]); m[1] |= a[1]
                    for i in range(2, 8):
                        m[i] += a[i]
                    m[8] = min(m[8], a[8]); m[9].extend(a[9]); m[10].extend(a[10]); m[11] = max(m[11], a[11])
    with gzip.open(D / "debt_marks.csv.gz", "wt", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow("cik,ym,cat,n,funds,face,value,p_med,p_min,p_max,n_default,n_arrears,n_pik,n_level3,first_filed,last_filed,s_n,s_med,s_max,term".split(","))
        for (c, ym, cat), a in sorted(M.items()):
            p = sorted(a[0])
            w.writerow([c, ym, cat, len(p), len(a[1]), round(a[2]), round(a[3]), round(p[len(p) // 2], 2), round(p[0], 2), round(p[-1], 2), a[4], a[5], a[6], a[7], a[8], a[11], len(a[9]),
                        round(med(a[9]), 2) if a[9] else "", round(max(a[9]), 2) if a[9] else "", round(med(a[10]), 1) if a[10] else ""])
    print(len(M), "rows", len({k[0] for k in M}), "companies")


if __name__ == "__main__":
    {"insider": insider, "short": short, "nport": nport}[sys.argv[1]]()
