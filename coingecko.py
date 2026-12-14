"""CoinGecko Pro REST client for Weekbook. Key only from COINGECKO_API_KEY
env, sent only as x-cg-pro-api-key header, never logged or returned.
Generic client shape adapted from our team's TailCheck (built 2026-12-11)."""
from __future__ import annotations
import json, os, re, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

BASE = os.environ.get("COINGECKO_BASE_URL", "https://pro-api.coingecko.com/api/v3")
ADDR_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
def is_address(q):
    if not isinstance(q, str) or not ADDR_RE.fullmatch(q): return False
    n = 0
    for c in q: n = n*58 + _B58.index(c)
    return len(n.to_bytes((n.bit_length()+7)//8, "big") if n else b"") + (len(q)-len(q.lstrip("1"))) == 32

class UpstreamError(Exception):
    def __init__(self, status, path, detail=""):
        super().__init__(f"CoinGecko {status} for {path} {detail}".strip()); self.status, self.path = status, path
class NotFound(UpstreamError): pass
def now_iso(): return datetime.now(timezone.utc).isoformat().replace("+00:00","Z")

def _valid_activity(row):
    if not isinstance(row,dict) or not isinstance(row.get("attributes"),dict):
        return False
    timestamp=row["attributes"].get("block_timestamp")
    if not isinstance(timestamp,str):
        return False
    try:
        parsed=datetime.fromisoformat(timestamp.replace("Z","+00:00"))
        if parsed.tzinfo is None:
            return False
        parsed.astimezone(timezone.utc)  # Ensure the UTC instant is representable.
        return True
    except (ValueError, OverflowError):
        return False

class Client:
    def __init__(self, key=None, timeout=30):
        self.key = key if key is not None else os.environ.get("COINGECKO_API_KEY","")
        self.timeout = timeout; self.calls = []
    def get(self, path):
        if not self.key: raise UpstreamError(503, path, "(COINGECKO_API_KEY not configured)")
        req = urllib.request.Request(BASE+path, headers={
            "accept":"application/json", "user-agent":"Weekbook/1.0"})
        req.add_unredirected_header("x-cg-pro-api-key", self.key)
        t0=time.time()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data=json.load(r)
                self.calls.append({"endpoint":path.split("?")[0],"status":r.status,
                    "ms":int((time.time()-t0)*1000),"fetched_at":now_iso()}); return data
        except urllib.error.HTTPError as e:
            self.calls.append({"endpoint":path.split("?")[0],"status":e.code,
                "ms":int((time.time()-t0)*1000),"fetched_at":now_iso()})
            if e.code==404: raise NotFound(404,path.split("?")[0]) from None
            raise UpstreamError(e.code,path.split("?")[0]) from None
        except Exception as e:
            self.calls.append({"endpoint":path.split("?")[0],"status":"network_error",
                "ms":int((time.time()-t0)*1000),"fetched_at":now_iso()})
            raise UpstreamError(502,path.split("?")[0],f"({type(e).__name__})") from None
    def paginate(self, base_path, max_pages=3, per_page=300):
        """Cursor pagination. Returns (rows, truncated, pages). Truncated is
        True only when a next_cursor still exists after max_pages."""
        rows, cursor, pages = [], None, 0
        while pages < max_pages:
            sep = "&" if "?" in base_path else "?"
            p = f"{base_path}{sep}per_page={per_page}"
            if cursor: p += "&cursor=" + urllib.parse.quote(cursor, safe="")
            d = self.get(p); pages += 1
            page = d.get("data") if isinstance(d,dict) else None
            if not isinstance(page,list) or not all(_valid_activity(r) for r in page):
                raise UpstreamError(502,base_path.split("?")[0],"(invalid activity feed)")
            rows += [r["attributes"] for r in page]
            cursor = (d.get("meta") or {}).get("next_cursor")
            if not cursor: return rows, False, pages
        return rows, True, pages
    def token(self, mint):
        try: d=self.get(f"/onchain/networks/solana/tokens/{mint}")
        except NotFound: return None
        return (d.get("data") or {}).get("attributes") or {}
    def tokens_parallel(self, mints):
        mints=list(dict.fromkeys(mints))
        if not mints: return {}
        with ThreadPoolExecutor(max_workers=8) as ex:
            return dict(zip(mints, ex.map(self.token, mints)))
    def checkup_raw(self, mint):
        paths={"pools":f"/onchain/networks/solana/tokens/{mint}/pools?page=1",
               "info":f"/onchain/networks/solana/tokens/{mint}/info",
               "top_holders":f"/onchain/networks/solana/tokens/{mint}/top_holders"}
        def fetch(item):
            n,p=item
            try: return n,self.get(p),now_iso()
            except NotFound: return n,None,now_iso()
        raw,fetched={},{}
        with ThreadPoolExecutor(max_workers=3) as ex:
            for n,d,t in ex.map(fetch, paths.items()): raw[n],fetched[n]=d,t
        pools=[]
        for p in (raw["pools"] or {}).get("data") or []:
            a=dict(p.get("attributes") or {})
            a["dex"]=(((p.get("relationships") or {}).get("dex") or {}).get("data") or {}).get("id"); pools.append(a)
        return {"pools":pools,"endpoints":{k:v.split("?")[0] for k,v in paths.items()},"fetched":fetched,
                "info":((raw["info"] or {}).get("data") or {}).get("attributes"),
                "top_holders":((raw["top_holders"] or {}).get("data") or {}).get("attributes")}
