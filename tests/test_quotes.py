"""SYNTHETIC transport only. No real endpoint, key or upstream request."""
import json
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import app
import quotes
from test_engine import MEME, SOL
from test_records_csv import ADDRESS, WEEK, get
from test_snapshots import IsolatedHTTP, post
from app import week as build_week

URL = "https://synthetic.invalid/quote"
BODY = {"inputMint": MEME, "outputMint": quotes.USDC, "inAmount": "9007199254740993",
        "outAmount": "12340056", "priceImpactPct": "0.017", "routePlan": [{"test": "synthetic"}]}


class QuoteTests(IsolatedHTTP):
    def test_one_request_exact_above_js_safe_integer_and_no_wallet_or_key(self):
        with patch("app.QUOTE_URL", URL), patch("quotes.read_once", return_value=(200, BODY)) as transport:
            self.assertTrue(json.loads(get(WEEK)[2])["quote_enabled"])
            transport.assert_not_called()
            status, answer = post("/api/quote", {**self.ref, "mint": MEME})
        self.assertEqual((status, answer["status"]), (200, "ok"))
        self.assertEqual(answer["input_units"], "9007199254.740993")
        self.assertEqual(answer["output_usdc"], "12.340056")
        self.assertEqual(answer["price_impact_pct"], "0.017")
        self.assertTrue(answer["quoted_at"].endswith("Z"))
        transport.assert_called_once()
        url = transport.call_args.args[0]
        self.assertNotIn(ADDRESS, url)
        self.assertEqual(parse_qs(urlsplit(url).query), {
            "inputMint": [MEME], "outputMint": [quotes.USDC], "amount": ["9007199254740993"]})

    def test_injected_timeout_403_429_no_route_bad_json_and_mismatched_amount(self):
        for failure in (TimeoutError(), ValueError(), (403, None), (429, None), (302, None),
                        (200, {"error": "NO_ROUTE"}), (200, None), (200, dict(BODY, routePlan=[])),
                        (200, dict(BODY, outAmount=1.25)), (200, dict(BODY, outAmount="0")),
                        (200, dict(BODY, inputMint=SOL)), (200, dict(BODY, outputMint=SOL)),
                        (200, dict(BODY, inAmount="9007199254740992"))):
            with self.subTest(failure=failure):
                transport = Mock(side_effect=[failure])
                result = quotes.indication(self.report, MEME, URL, transport)
                self.assertEqual(result["status"], "unknown")
                self.assertNotIn("output_usdc", result)
                transport.assert_called_once()

    def test_bad_or_absent_configuration_never_calls_transport(self):
        transport = Mock()
        for endpoint in (None, "", "http://synthetic.invalid/quote", URL + "?extra=1",
                         URL + "#fragment", URL + "/build", "https://user@synthetic.invalid/quote"):
            self.assertEqual(quotes.indication(self.report, MEME, endpoint, transport)["status"], "unknown")
        self.assertEqual(post("/api/quote", dict(self.ref, mint=MEME))[1]["status"], "unknown")
        transport.assert_not_called()

    def test_missing_invalid_or_duplicate_holdings_never_reconstruct_amounts(self):
        transport = Mock()
        holding = self.report["holdings"][0]
        for holdings in ([], [holding, holding], [dict(holding, amount_atomic=None)],
                         [dict(holding, amount_atomic=1.0)], [dict(holding, amount_atomic=2**64)],
                         [dict(holding, decimals=None)], [dict(holding, decimals=-1)],
                         [dict(holding, decimals=6.0)], [dict(holding, decimals=True)],
                         [dict(holding, amount=0)], [dict(holding, mint=SOL)]):
            result = quotes.indication(dict(self.report, holdings=holdings), MEME, URL, transport)
            self.assertEqual(result["status"], "unknown")
        transport.assert_not_called()

    def test_balance_input_contract_preserves_raw_integer_only_on_exact_match(self):
        base = {"address": MEME, "balance": "0.010528", "balance_raw": "10528", "decimals": 6}
        for change, expected in (({}, "10528"), ({"balance_raw": None}, None),
                                     ({"balance_raw": 10529}, None), ({"balance_raw": 10528.0}, None),
                                     ({"decimals": None}, None), ({"decimals": 0, "balance": "10528"}, "10528")):
            c = Mock(calls=[])
            c.paginate.return_value = ([], False, 1)
            c.get.return_value = {"data": {"attributes": {"balances": [{**base, **change}]}}}
            c.tokens_parallel.return_value = {}
            holding = build_week(ADDRESS, client=c)["holdings"][0]
            self.assertEqual(holding.get("amount_atomic"), expected)
            self.assertEqual("decimals" in holding, expected is not None)

    def test_snapshot_quote_uses_saved_quantity_and_keeps_impact_optional(self):
        meta = self.saved()
        app.CACHE.clear()
        data = {k: v for k, v in BODY.items() if k != "priceImpactPct"}
        data["outAmount"] = "1"
        with patch("app.QUOTE_URL", URL), patch("quotes.read_once", return_value=(200, data)) as transport:
            status, result = post("/api/quote", {"mint": MEME, "snapshot_id": meta["id"]})
            self.assertEqual((status, result["output_usdc"]), (200, "0.000001"))
            self.assertNotIn("price_impact_pct", result)
            self.now += 8 * 86400
            self.assertEqual(post("/api/quote", {"mint": MEME, "snapshot_id": meta["id"]})[0], 404)
            transport.assert_called_once()

    def test_quote_limit_and_rejection_of_client_amounts_and_url(self):
        with patch("app.QUOTE_URL", URL), patch("app.QUOTE_RATE", 3), patch("quotes.read_once") as transport:
            ref = {**self.ref, "mint": MEME}
            for key in ("amount", "taker", "url"):
                self.assertEqual(post("/api/quote", {**ref, key: "invalid"})[0], 400)
            code, result = post("/api/quote", ref)
            self.assertEqual((code, result["status"]), (429, "unknown"))
            self.saved()
            transport.assert_not_called()

    def test_transport_performs_one_bounded_get_without_redirect(self):
        with patch("quotes.http.client.HTTPSConnection") as connection:
            conn = connection.return_value
            conn.getresponse.return_value.__enter__.return_value.status = 302
            self.assertEqual(quotes.read_once(URL + "?amount=1"), (302, None))
            connection.assert_called_once_with("synthetic.invalid", timeout=3)
            conn.request.assert_called_once_with("GET", "/quote?amount=1", headers={"Accept": "application/json"})
            conn.close.assert_called_once()
