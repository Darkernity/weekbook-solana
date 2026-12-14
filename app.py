#!/usr/bin/env python3
"""Weekbook entry point. Python standard library only.
HOST (127.0.0.1), PORT (8404), COINGECKO_API_KEY from env. Upstream failures
are returned loudly; sample data is never substituted for live data."""
import csv
import io
import json, os, re, sys, threading, time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse, quote
from coingecko import Client, NotFound, UpstreamError, is_address, now_iso
from engine import MAX_CHECKUP, RULES_VERSION, bought_tokens, build, in_window, snapshot_hash
import quotes
import contracts
from snapshots import ID_PATTERN, SnapshotError, Store

ROOT=Path(__file__).parent; CACHE,LOCK={},threading.Lock()
CACHE_TTL=int(os.environ.get("CACHE_TTL_SECONDS","300")); HITS=defaultdict(deque)
RATE=int(os.environ.get("RATE_LIMIT_PER_5MIN","30"))
SAVE_RATE = int(os.environ.get("SNAPSHOT_WRITES_PER_5MIN", "6"))
QUOTE_RATE = int(os.environ.get("QUOTES_PER_5MIN", "10"))
STORE = Store(os.environ.get("WEEKBOOK_SNAPSHOT_DB") or ROOT / "state" / "snapshots.sqlite3")
QUOTE_URL = quotes.endpoint(os.environ.get("JUPITER_QUOTE_URL", quotes.DEFAULT_URL))
QUOTE_GATE = quotes.QuoteGate()
SAVED = threading.Event()
ACTIVE_WEEK = "J8DF274FN8GHueeaYAAkU4Nk8awP4ZJeVozsJH7ATLxs"


def active_week_status():
    """A cache hint for the fixed, published example. No scan, lookup or wallet parameter."""
    with LOCK:
        item = CACHE.get("w:" + ACTIVE_WEEK)
        if not item or not 0 <= time.time() - item[0] < CACHE_TTL:
            return None
        report = item[1]
        if (not isinstance(report, dict) or report.get("address") != ACTIVE_WEEK
                or any(report.get(k) for k in ("demo", "synthetic", "replay", "snapshot"))
                or not isinstance(report.get("swaps"), list)):
            return None
        stamp = report.get("as_of")
        try:
            if not isinstance(stamp, str) or not datetime.fromisoformat(stamp.replace("Z", "+00:00")).tzinfo:
                return None
        except ValueError:
            return None
        return {"as_of": stamp, "loaded_legs": len(report["swaps"])}


def prune_memory(now):
    """Drop unused wallets and inactive rate buckets even when no one returns."""
    with LOCK:
        for key in [k for k, (t, _) in CACHE.items() if now - t >= CACHE_TTL]:
            del CACHE[key]
        for key in [k for k, hits in HITS.items() if not hits or now - hits[-1] >= 300]:
            del HITS[key]


def expire_snapshots():
    while True:
        SAVED.clear()
        prune_memory(time.time())
        delay = 60
        try:
            deadline = STORE.purge()
            if deadline is not None:
                delay = min(delay, max(0, deadline - time.time()))
        except (SnapshotError, OSError):
            print("Weekbook snapshot cleanup unavailable. Check storage.", file=sys.stderr, flush=True)
        SAVED.wait(delay)


def public_report(report):
    visible = {k: v for k, v in report.items() if k != "all_direct_transfers"}
    return {**visible, "quote_enabled": bool(QUOTE_URL)}


def cached_report(address, fingerprint):
    """An expired save must never trigger a new provider read."""
    if not is_address(address) or not re.fullmatch("[0-9a-f]{64}", fingerprint):
        raise SnapshotError(400, "A complete address and report fingerprint are required.")
    with LOCK:
        item = CACHE.get("w:" + address)
        if item and 0 <= time.time() - item[0] < CACHE_TTL:
            report = item[1]
            if report.get("address") == address and report.get("snapshot_sha256") == fingerprint:
                return report
    raise SnapshotError(409, "This report is no longer in cache. Reload the rolling week to continue.")

RECORD_COLUMNS = (
    "record_type", "timestamp_utc", "tx_hash", "direction", "kind",
    "from_mint", "from_symbol", "from_amount", "to_mint", "to_symbol", "to_amount",
    "token_mint", "token_symbol", "token_amount", "usd_value", "valuation_basis", "solscan_url",
)

def records_csv(report):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=RECORD_COLUMNS)
    writer.writeheader()
    transfers = report.get("all_direct_transfers", report["transfers"])
    for record_type, rows in (("swap", report["swaps"]), ("transfer", transfers)):
        for row in rows:
            timestamp = row.get("time")
            if timestamp:
                try:
                    utc = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).astimezone(timezone.utc)
                    timestamp = utc.isoformat().replace("+00:00", "Z")
                except (ValueError, TypeError):
                    pass  # keep upstream string verbatim rather than 500
            tx_hash = row.get("tx_hash")
            record = {
                "record_type": record_type,
                "timestamp_utc": timestamp,
                "tx_hash": tx_hash,
                "solscan_url": f"https://solscan.io/tx/{quote(tx_hash, safe='')}" if tx_hash else None,
            }
            if record_type == "swap":
                record.update(
                    kind=row.get("kind"),
                    from_mint=row.get("from_mint"), from_symbol=row.get("from_symbol"),
                    from_amount=row.get("from_amount"),
                    to_mint=row.get("to_mint"), to_symbol=row.get("to_symbol"),
                    to_amount=row.get("to_amount"),
                    usd_value=row.get("usd"), valuation_basis="CoinGecko-reported trade USD",
                )
            else:
                record.update(
                    direction=row.get("direction"),
                    token_mint=row.get("mint"), token_symbol=row.get("symbol"), token_amount=row.get("amount"),
                    usd_value=row.get("usd_at_todays_price"), valuation_basis="Today's token price",
                )
            # On-chain labels can contain spreadsheet formulas. Keep numbers numeric.
            for column, value in record.items():
                if isinstance(value, str) and (
                    value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))
                ):
                    record[column] = "'" + value
            writer.writerow(record)
    return output.getvalue()

def week(address, client=None):
    c=client or Client(); end=datetime.now(timezone.utc).replace(second=0,microsecond=0)
    start=end-timedelta(days=7); fmt=lambda t:t.strftime("%Y-%m-%dT%H:%M")
    win=f"from={fmt(start)}&to={fmt(end)}"
    ep={"trades":f"/onchain/networks/solana/wallets/{address}/trades",
        "transfers":f"/onchain/networks/solana/wallets/{address}/transfers",
        "balances":f"/onchain/wallets/{address}/balances",
        "pnl":f"/onchain/wallets/{address}/pnl"}
    fetched={}; gaps=[]
    def trades():
        r=c.paginate(f"{ep['trades']}?{win}",max_pages=3); fetched["trades"]=now_iso(); return r
    def transfers():
        r=c.paginate(f"{ep['transfers']}?{win}",max_pages=3); fetched["transfers"]=now_iso(); return r
    def simple(name):
        try: d=c.get(f"{ep[name]}?networks=solana")
        except NotFound: d=None; gaps.append(f"{name} endpoint returned 404 for this wallet.")
        except UpstreamError as exc:
            if name != "balances" or exc.status not in (500, 502, 503, 504):
                raise
            d = None
            gaps.append("Balance lookup failed. Current amounts are unknown.")
        fetched[name] = now_iso()
        record = d.get("data") if isinstance(d, dict) else None
        attrs = record.get("attributes") if isinstance(record, dict) else None
        if name == "balances" and (not isinstance(attrs, dict)
                or not isinstance(attrs.get("balances"), list)
                or not all(isinstance(b, dict) for b in attrs["balances"])):
            gaps.append("No usable balance list. Swap records alone cannot establish holdings.")
            return {}
        return attrs if isinstance(attrs, dict) else {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        f=[ex.submit(trades),ex.submit(transfers),ex.submit(simple,"balances"),ex.submit(simple,"pnl")]
        (tr,trunc,tp),(tf,ttrunc,fp),bal,pnl=[x.result() for x in f]
    tr_w=in_window(tr,start,end)
    # token names/prices: balances + pnl stats first, then CoinGecko token endpoint for the rest
    meta={}
    for b in bal.get("balances") or []:
        meta[b.get("address")]={"name":b.get("name"),"symbol":b.get("symbol"),"price_usd":b.get("price_usd"),
                                "total_reserve_in_usd":b.get("total_reserve_in_usd"),
                                "reserve_source":{"endpoint":ep["balances"],"fetched_at":fetched["balances"],
                                                  "field":"data.attributes.balances[].total_reserve_in_usd"}}
    for s in pnl.get("token_stats") or []:
        meta.setdefault(s.get("address"),{"name":s.get("name"),"symbol":s.get("symbol")})
    mints=[]
    for t in tr_w: mints += [t.get("from_token_address"),t.get("to_token_address")]
    for t in tf: mints.append(t.get("token_address"))
    tf_mints={t.get("token_address") for t in tf}
    need=[m for m in dict.fromkeys(mints) if m and (m not in meta or not meta[m].get("symbol") or (m in tf_mints and not meta[m].get("price_usd")))]
    if len(need)>60:
        gaps.append(f"{len(need)-60} less-recent tokens were not looked up by name (60-token lookup limit); their addresses are shown shortened.")
        need=need[:60]
    for m,d in c.tokens_parallel(need).items():
        if not d: continue
        meta[m]={**(meta.get(m) or {}),**{k:d.get(k) for k in ("name","symbol","price_usd","total_reserve_in_usd","image_url") if d.get(k) is not None}}
        if d.get("total_reserve_in_usd") is not None:
            endpoint=f"/onchain/networks/solana/tokens/{m}"
            fetched_at=next((row["fetched_at"] for row in c.calls if row["endpoint"]==endpoint),None)
            meta[m]["reserve_source"]={"endpoint":endpoint,"field":"data.attributes.total_reserve_in_usd","fetched_at":fetched_at}
    buys=bought_tokens(tr_w)[:MAX_CHECKUP]; checkups={}
    if buys:
        with ThreadPoolExecutor(max_workers=5) as ex:
            checkups=dict(zip([m for m,_ in buys], ex.map(lambda m:c.checkup_raw(m),[m for m,_ in buys])))
    snap={"address":address,"window":{"start":start.isoformat().replace("+00:00","Z"),
        "end":end.isoformat().replace("+00:00","Z"),"days":7,"timezone":"UTC"},
        "endpoints":ep,"fetched":fetched,"trades":tr,"transfers":tf,"trades_truncated":trunc,
        "transfers_truncated":ttrunc,"balances":bal,"pnl":pnl,"token_meta":meta,"checkups":checkups,"gaps":gaps}
    r=build(snap,now=end)
    if bal.get("wallet_address", address) == address:
        quotes.attach_amounts(r["holdings"], bal.get("balances", []))
    return {"product":"Weekbook","address":address,"as_of":now_iso(),**r,
        "snapshot_sha256":snapshot_hash(snap),"pages_loaded":{"trades":tp,"transfers":fp},
        "tools_called":c.calls,"attribution":"Data by CoinGecko API",
        "disclaimer":"Check-up labels are Weekbook's own rules, not CoinGecko fields or ratings. Not financial advice. Read-only; Weekbook never asks you to connect or sign anything."}

def offline_demo():
    snapshot = json.loads((ROOT / "fixtures/sample_week.json").read_text())
    end = datetime.fromisoformat(snapshot["window"]["end"].replace("Z","+00:00"))
    report = {"product": "Weekbook", "demo": True, "address": snapshot["address"],
            "as_of": snapshot["window"]["end"], **build(snapshot, now=end),
            "snapshot_sha256": snapshot_hash(snapshot), "tools_called": [],
            "attribution": "Synthetic replay; production data by CoinGecko API"}
    return {**report, "cleanup_plan": quotes.plan(report, None)}


def demo_csv(report):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(("dataset", "window_start_utc", "window_end_utc", "metric", "value", "source_field"))
    for name, metric in sorted(report["metrics"].items()):
        writer.writerow(("synthetic", report["window"]["start"], report["window"]["end"],
                         name, metric["value"], metric["field"]))
    return buf.getvalue()


class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send_body(self,code,body,ctype="application/json",*,filename=None):
        b=body if isinstance(body,bytes) else body.encode("utf-8")
        self.send_response(code); self.send_header("Content-Type",ctype if ctype == "image/png" else ctype+"; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        if code == 429:
            self.send_header("Retry-After", "300")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            if filename.endswith("-records.csv"):
                # Attribute the source without changing the record columns or the synthetic CSV.
                self.send_header("Link", '<https://www.coingecko.com/en/api>; rel="via"; title="Powered by CoinGecko API"')
        self.send_header("Content-Length",str(len(b))); self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers(); self.wfile.write(b)
    def json(self,code,obj): self.send_body(code,json.dumps(obj))

    def rate_ok(self, scope="week", limit=None):
        ip = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()
        with LOCK:
            q, now = HITS[scope, ip], time.time()
            while q and q[0] <= now - 300:
                q.popleft()
            if len(q) >= (RATE if limit is None else limit):
                return False
            q.append(now)
            return True

    def read_reference(self):
        if (self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding")
                or len(self.headers.get_all("Content-Length", [])) != 1
                or self.headers.get("Sec-Fetch-Site") == "cross-site"):
            raise SnapshotError(400, "Use a small same-origin JSON reference.")
        length = int(self.headers["Content-Length"])
        if not 0 < length <= 1024:
            raise SnapshotError(413, "Send the report reference only.")

        def unique_fields(items):
            if len(dict(items)) != len(items):
                raise ValueError("duplicate field")
            return dict(items)

        data = json.loads(self.rfile.read(length), object_pairs_hook=unique_fields)
        if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
            raise ValueError("invalid reference")
        return data

    def do_POST(self):
        saving = self.path == "/api/snapshots"
        planning = self.path == "/api/cleanup-plan"
        if not saving and not planning and self.path != "/api/quote":
            return self.json(404, {"error": "not found"})
        try:
            scope, limit = ("save", SAVE_RATE) if saving else ("plan", RATE) if planning else ("quote", QUOTE_RATE)
            if not self.rate_ok(scope, limit):
                raise SnapshotError(429, "Request limit reached. Try again in five minutes.")
            ref = self.read_reference()
            if not saving and not planning:
                mint = ref.pop("mint", "")
                if not is_address(mint):
                    raise ValueError("invalid mint")
            if set(ref) == {"address", "snapshot_sha256"}:
                report = cached_report(ref["address"], ref["snapshot_sha256"])
            elif not saving and set(ref) == {"snapshot_id"} and re.fullmatch(ID_PATTERN, ref["snapshot_id"]):
                _, report, _ = STORE.load(ref["snapshot_id"])
            else:
                raise ValueError("unexpected fields")
            if saving:
                meta = STORE.save(report, records_csv(report).encode())
                SAVED.set()
                return self.json(200, meta)
            if planning:
                return self.json(200, quotes.plan(report, QUOTE_URL))
            return self.json(200, quotes.indication(report, mint, QUOTE_URL, gate=QUOTE_GATE))
        except SnapshotError as exc:
            return self.json(exc.status, {"error": str(exc)} if saving or planning else quotes.unknown(str(exc)))
        except (ValueError, RecursionError):
            message = "Invalid reference. Send only the required identifiers."
            return self.json(400, {"error": message} if saving or planning else quotes.unknown(message))

    def cached(self,key,fn):
        with LOCK:
            h=CACHE.get(key)
            if h and time.time()-h[0]<CACHE_TTL: return h[1],True
        v=fn()
        with LOCK: CACHE[key]=(time.time(),v)
        return v,False
    def do_GET(self):
        u=urlparse(self.path)
        try:
            if u.path == "/static/share.png":
                return self.send_body(200, (ROOT / "static/share.png").read_bytes(), "image/png")
            if u.path=="/": return self.send_body(200,(ROOT/"static/index.html").read_bytes(),"text/html")
            if u.path == "/llms.txt":
                return self.send_body(200, contracts.LLMS, "text/plain")
            if u.path == "/api/openapi.json":
                return self.json(200, contracts.OPENAPI)
            if u.path=="/api/health":
                return self.json(200,{"ok":True,"product":"Weekbook","rules_version":RULES_VERSION,
                    "quote_enabled":bool(QUOTE_URL),
                    "active_week_cache":active_week_status(),
                    "coingecko_key_configured":bool(os.environ.get("COINGECKO_API_KEY")),"time":now_iso()})
            if u.path=="/api/demo":
                return self.json(200, offline_demo())
            if u.path=="/api/demo.csv":
                return self.send_body(200, demo_csv(offline_demo()), "text/csv", filename="weekbook-synthetic.csv")
            saved = re.fullmatch(r"/api/snapshots/(" + ID_PATTERN + r")(\.csv)?", u.path)
            if saved:
                if not self.rate_ok("read-snapshot"):
                    raise SnapshotError(429, "Snapshot read limit reached. Try again in five minutes.")
                meta, report, records = STORE.load(saved[1])
                if saved[2]:
                    return self.send_body(200, records, "text/csv", filename=f"weekbook-{saved[1]}-records.csv")
                return self.json(200, {**public_report(report), "snapshot": meta})
            if u.path.startswith("/api/snapshots"):
                raise SnapshotError(404, "Snapshot link is missing or invalid. No rolling week was loaded.")
            if u.path in ("/api/week", "/api/week.csv"):
                query=parse_qs(u.query)
                a=(query.get("address") or [""])[0].strip()
                if a.lower().startswith("0x"):
                    return self.json(400,{"error":"That looks like an Ethereum address (starts with 0x). Weekbook reads Solana wallets only."})
                if not is_address(a):
                    return self.json(400,{"error":"That doesn't look like a complete Solana address. Check that you copied the whole address with no extra words or spaces."})
                if not self.rate_ok(): return self.json(429,{"error":"A lot of people are checking their week right now. Wait a few minutes and try again."})
                report, hit = self.cached("w:"+a, lambda: week(a))
                if u.path == "/api/week.csv":
                    # A download requested from the UI must match the week on screen.
                    expected=(query.get("snapshot") or [None])[0]
                    if expected and expected != report.get("snapshot_sha256"):
                        return self.json(409,{"error":"The week has refreshed. Reload this page before downloading the latest records."})
                    return self.send_body(
                        200, records_csv(report), "text/csv", filename=f"weekbook-{a}-records.csv"
                    )
                return self.json(200, {**public_report(report), "cached": hit})
            return self.json(404,{"error":"not found"})
        except SnapshotError as e:
            return self.json(e.status, {"error": str(e)})
        except UpstreamError as e:
            if e.status==429:
                return self.json(429,{"error":"CoinGecko is limiting requests. Wait a few minutes before trying again."})
            if e.status==503 and not os.environ.get("COINGECKO_API_KEY"):
                return self.json(503,{"error":"Live reports are unavailable on this server. You can open the offline example below."})
            return self.json(503 if e.status==503 else 429 if e.status==429 else 502,
                {"error":"CoinGecko could not return this report. Please try again later."})
        except Exception as e:
            return self.json(500,{"error":"internal error","detail":type(e).__name__})

if __name__=="__main__":
    host,port=os.environ.get("HOST","127.0.0.1"),int(os.environ.get("PORT","8404"))
    with ThreadingHTTPServer((host, port), H) as server:
        threading.Thread(target=expire_snapshots, daemon=True).start()
        print(f"Weekbook on http://{host}:{server.server_port}", flush=True)
        server.serve_forever()
