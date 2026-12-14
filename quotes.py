"""Optional one-shot price indications for exact, server-observed holdings."""
import http.client
import json
import re
import threading
import time
from collections import Counter, defaultdict, deque
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode, urlsplit

from coingecko import is_address, now_iso
from engine import MAJORS

USDC = next(m for m, symbol in MAJORS.items() if symbol == "USDC")
DEFAULT_URL = "https://lite-api.jup.ag/swap/v1/quote"
TIMEOUT = 3
MAX_RESPONSE = 128 * 1024


def endpoint(value):
    """An operator supplies the whole verified HTTPS quote URL, without parameters."""
    if not value or re.search(r"[\s\\?#@%]", value):
        return None
    try:
        url = urlsplit(value)
        if (url.scheme == "https" and url.hostname and url.port in (None, 443)
                and url.path.rstrip("/").split("/")[-1] == "quote"
                and ".." not in url.path):
            return value
    except ValueError:
        pass
    return None


def uint(value, maximum):
    if type(value) not in (int, str) or not re.fullmatch(r"0|[1-9][0-9]{0,19}", str(value)):
        return None
    number = int(value)
    return number if number <= maximum else None


def units(amount, decimals):
    """Insert the point without going through a float or rounding a large integer."""
    digits = str(amount).zfill(decimals + 1)
    if not decimals:
        return digits
    return (digits[:-decimals] + "." + digits[-decimals:]).rstrip("0").rstrip(".")


def attach_amounts(holdings, balances):
    """Pass through explicit atomic fields only. Missing and ambiguous stay missing."""
    by_mint = defaultdict(list)
    for row in balances:
        by_mint[row.get("address")].append(row)
    for holding in holdings:
        rows = by_mint[holding["mint"]]
        if len(rows) != 1 or not (holding.get("amount") or 0) > 0:
            continue
        row = rows[0]
        if row.get("network", "solana") != "solana":
            continue
        atoms = uint(row.get("balance_raw"), 2**64 - 1)
        decimals = uint(row.get("decimals"), 255)
        if not atoms or decimals is None:
            continue
        try:
            if Decimal(str(row["balance"])) != Decimal(units(atoms, decimals)):
                continue
        except (InvalidOperation, ValueError):
            continue
        holding.update(amount_atomic=str(atoms), decimals=decimals)


def read_once(url):
    """One GET. No redirect following, retries, credentials or wallet parameters."""
    parsed = urlsplit(url)
    conn = http.client.HTTPSConnection(parsed.hostname, timeout=TIMEOUT)
    try:
        conn.request("GET", parsed.path + "?" + parsed.query, headers={"Accept": "application/json"})
        with conn.getresponse() as response:
            if response.status not in (200, 400):
                return response.status, None
            body = response.read(MAX_RESPONSE + 1)
            if len(body) > MAX_RESPONSE:
                raise ValueError("response too large")
            return response.status, json.loads(body)
    finally:
        conn.close()


def unknown(reason):
    return {"status": "unknown", "reason": reason}


def eligible(holding, frequencies, report, enabled):
    mint = holding.get("mint")
    if not enabled:
        return "Read-only quotes are not configured."
    if (not is_address(mint) or mint == USDC or frequencies[mint] != 1
            or report.get("demo") or report.get("synthetic") or report.get("replay")):
        return "No unique eligible holding in this report."
    if (not uint(holding.get("amount_atomic"), 2**64 - 1)
            or uint(holding.get("decimals"), 255) is None or (holding.get("amount") or 0) <= 0):
        return "Exact atomic amount or decimals unavailable."
    return None


DRY_RUN = "balance-review-v1"


def review_gate(holding, group, report, checks):
    """Report-time comparison gate. It never grants a trading permission."""
    if group == "keep":
        return "keep", "Excluded major mint."
    if report.get("demo") or report.get("synthetic") or report.get("replay"):
        return "blocked", "Example or replay. No live action."
    if not report["review"].get("balances_available"):
        return "unknown", "Balance coverage unavailable."
    if group == "unpriced":
        return "blocked", "Verify the mint and missing price."
    if group != "quotable":
        return "unknown", "Exact quote inputs unavailable."
    flags = holding.get("review_reasons")
    if flags:
        return "blocked", "Thin reported reserve." if "thin_reserve" in flags else "Balance needs review."
    if flags != [] or len(checks) != 1:
        return "unknown", "No unique report-time check-up."
    check = checks[0]
    if check.get("tier") in ("headsup", "caution"):
        labels = [v.get("label") for v in (check.get("checks") or []) if isinstance(v, dict)
                  and v.get("tier") in ("headsup", "caution") and isinstance(v.get("label"), str)]
        return "blocked", "Check-up flagged " + (", ".join(labels) if labels else "this mint") + "."
    details = check.get("checks")
    required = {"Pool reserves", "Who holds it", "Mint controls"}
    if (check.get("tier") != "typical" or check.get("gaps") != [] or not isinstance(details, list)
            or len(details) != len(required) or any(not isinstance(d, dict) or d.get("tier") != "typical"
                                                  for d in details)
            or {d.get("check") for d in details} != required):
        return "unknown", "Incomplete report-time checks."
    return "review_only", "Three typical checks at report time. A fresh check is still required."


def plan(report, configured_url):
    """Project the report only. No quote, wallet refresh or persistent choices."""
    enabled = bool(endpoint(configured_url))
    counts = Counter(h.get("mint") for h in report["holdings"])
    rows = []
    by_mint = defaultdict(list)
    for check in report.get("checkups") or []:
        if isinstance(check, dict) and isinstance(check.get("mint"), str):
            by_mint[check["mint"]].append(check)
    for i, holding in enumerate(report["holdings"]):
        mint = holding.get("mint")
        gap = eligible(holding, counts, report, enabled)
        if mint in MAJORS:
            group, reason = "keep", "SOL, USDC and USDT are excluded by default."
        elif (holding.get("amount") or 0) <= 0:
            group, reason = "unknown", "No verified positive balance."
        elif not (holding.get("usd") or 0) > 0 and not (holding.get("price_usd") or 0) > 0:
            group, reason = "unpriced", "No positive USD value or price on the balance page."
        elif gap:
            group, reason = "unknown", gap
        else:
            group, reason = "quotable", "Exact report amount available. Route unchecked."
        gate, detail = review_gate(holding, group, report, by_mint[mint])
        rows.append({"index": i, "risk_gate": gate, "gate_reason": detail, "mint": mint, "group": group, "reason": reason,
                     "can_quote": not gap and group != "keep", "quote_gap": gap})
    return {"rows": rows, "snapshot_sha256": report["snapshot_sha256"],
            "dry_run": {"policy": DRY_RUN, "trade_authorized": False,
                        "gate_counts": dict(Counter(r["risk_gate"] for r in rows))},
            "balance_fetched_at": report["review"]["balance_fetched_at"],
            "balances_available": report["review"]["balances_available"], "balance_page_limit": 1}


class QuoteGate:
    """One provider call at a time. Reuse timestamps, including across report views."""
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.recent = deque()
        self.cache = {}
        self.resume = 0
        self.busy = False

    def get(self, key, fetch):
        with self.lock:
            now = self.clock()
            while self.recent and self.recent[0] <= now - 300:
                self.recent.popleft()
            self.cache = {k: item for k, item in self.cache.items() if item[0] > now}
            if key in self.cache:
                return {**self.cache[key][1], "cached": True}
            if self.busy or now < self.resume or len(self.recent) >= 30:
                return unknown("Provider requests paused. Try later.")
            self.recent.append(now)
            self.busy = True
        try:
            result = fetch()
            success = result["status"] == "ok"
            with self.lock:
                now = self.clock()
                self.cache[key] = (now + (30 if success else 60), result)
                if not success and result.get("code") != "no_route":
                    self.resume = now + (300 if result.get("provider_status") == 429 else 30)
            return {**result, "cached": False}
        finally:
            with self.lock:
                self.busy = False


def indication(report, mint, configured_url, transport=None, *, gate=None):
    url = endpoint(configured_url)
    matches = [h for h in report["holdings"] if h.get("mint") == mint]
    if not matches:
        return unknown("No matching holding in this report.")
    holding = matches[0]
    reason = eligible(holding, {mint: len(matches)}, report, bool(url))
    if reason:
        return unknown(reason)
    amount = uint(holding["amount_atomic"], 2**64 - 1)
    decimals = uint(holding["decimals"], 255)

    def fetch():
        return _fetch(url, mint, amount, decimals, transport)

    return gate.get((url, mint, amount, decimals), fetch) if gate else fetch()


def _fetch(url, mint, amount, decimals, transport):
    query = urlencode({"inputMint": mint, "outputMint": USDC, "amount": amount})
    try:
        status, data = (transport or read_once)(url + "?" + query)
        if (status in (200, 400) and isinstance(data, dict)
                and data.get("errorCode") in ("COULD_NOT_FIND_ANY_ROUTE", "NO_ROUTES_FOUND")
                and not data.get("routePlan") and not data.get("outAmount")):
            return {**unknown("Provider reported no route for this amount."), "code": "no_route"}
        if status != 200:
            return {**unknown(f"Quote provider returned HTTP {status}."), "provider_status": status}
        if (not isinstance(data, dict) or data.get("error") or data.get("errorCode")
                or data.get("swapMode", "ExactIn") != "ExactIn"):
            return unknown("No usable quote returned.")
        route = data.get("routePlan")
        if not isinstance(route, list) or not route or not all(isinstance(r, dict) and r for r in route):
            return unknown("No verifiable route data returned.")
        out = uint(data.get("outAmount"), 2**64 - 1)
        if (not out or data.get("outputMint") != USDC or data.get("inputMint") != mint
                or uint(data.get("inAmount"), 2**64 - 1) != amount):
            return unknown("Quote amounts or mints could not be verified.")
        result = {"status": "ok", "mint": mint, "input_units": units(amount, decimals),
                  "output_usdc": units(out, 6), "quoted_at": now_iso()}
        impact = data.get("priceImpactPct")
        if type(impact) in (str, int, float) and re.fullmatch(r"-?[0-9]{1,10}(?:\.[0-9]{1,24})?", str(impact)):
            result["price_impact_pct"] = str(impact)
        return result
    except TimeoutError:
        return unknown("Quote request timed out.")
    except (http.client.HTTPException, OSError, ValueError, TypeError, RecursionError):
        return unknown("Unreadable quote or network failure.")
