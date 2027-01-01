"""Throttled SEC requests (user agent from SEC_USER_AGENT).
Run from the work folder (see README.md)."""
import os,time,threading,gzip,json,urllib.request,urllib.error
UA=os.environ["SEC_USER_AGENT"].strip(); _l=threading.Lock(); _n=[0.0]; GAP=float(os.environ.get("GAP","0.1333"))
def get(url,missing=(404,)):
    for a in range(8):
        with _l:
            now=time.monotonic(); t=max(now,_n[0]); _n[0]=t+GAP
        time.sleep(max(0,t-now))
        try:
            r=urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":UA,"Accept-Encoding":"gzip"}),timeout=90)
            b=r.read(); return gzip.decompress(b) if r.headers.get("Content-Encoding")=="gzip" else b
        except urllib.error.HTTPError as e:
            if e.code in missing: return None
            if e.code==403: raise
        except Exception: pass
        time.sleep(min(45,2**a))
    raise RuntimeError("fail "+url)
