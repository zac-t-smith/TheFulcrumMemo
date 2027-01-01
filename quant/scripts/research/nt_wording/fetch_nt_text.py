"""
The filer's own explanation (Part III) from each late-filing notice (Form 12b-25) of the
phase-backtest companies, 2012 on.  nt_list.csv.gz -> nt_text.csv.gz

Runs in GitHub Actions (www.sec.gov refuses cloud sessions). Needs SEC_USER_AGENT.
"""
import csv, gzip, os, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

Q = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Q / "scripts"))
from distress_text import nt_narrative, to_text  # noqa: E402

D = Q / "research/nt_wording"
UA = os.environ["SEC_USER_AGENT"]
CAP = 6000


def one(r):
    url = f"https://www.sec.gov/Archives/edgar/data/{int(r['cik'])}/{r['acc'].replace('-', '')}/{r['acc']}.txt"
    for a in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=60) as f:
                raw = f.read(3_000_000)
                if f.headers.get("Content-Encoding", "").lower() == "gzip":
                    raw = gzip.decompress(raw)
            break
        except urllib.error.HTTPError as e:
            if e.code in (403, 404) and a >= 1:
                return r, "", "missing"
            time.sleep(2 * (a + 1))
        except Exception:  # noqa: BLE001
            time.sleep(2 * (a + 1))
    else:
        return r, "", "failed"
    doc = raw.decode("utf-8", "replace")
    m = re.search(r"(?is)<TEXT>(.*?)</TEXT>", doc)  # the first document is the notice itself
    text = to_text((m.group(1) if m else doc).encode())
    nt = nt_narrative(text)
    return r, re.sub(r"\s+", " ", nt)[:CAP], "ok" if nt else "no part iii"


def main():
    rows = list(csv.DictReader(gzip.open(D / "nt_list.csv.gz", "rt")))
    out, n = [], {}
    t0 = time.time()

    def paced(args):
        i, r = args
        wait = t0 + i / 7.0 - time.time()  # about 7 requests a second, under the SEC's limit of 10
        if wait > 0:
            time.sleep(wait)
        return one(r)

    with ThreadPoolExecutor(8) as pool:
        for i, (r, text, how) in enumerate(pool.map(paced, enumerate(rows))):
            n[how] = n.get(how, 0) + 1
            out.append([r["cik"], r["acc"], r["form"], r["filed"], r["period"], how, text])
            if i % 500 == 0:
                print(i, n, flush=True)
    print(n)
    with gzip.open(D / "nt_text.csv.gz", "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["cik", "acc", "form", "filed", "period", "how", "text"])
        w.writerows(out)


if __name__ == "__main__":
    main()
