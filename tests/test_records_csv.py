import csv
import io
import json
import unittest
from collections import defaultdict, deque
from http.client import HTTPResponse
from unittest.mock import Mock, patch

import app
from engine import build
from test_engine import MEME, NOW, SOL, T, snap

ADDRESS = snap()["address"]
WEEK = f"/api/week?address={ADDRESS}"
CSV = f"/api/week.csv?address={ADDRESS}"


def get(path):
    output = io.BytesIO()
    connection = Mock()
    connection.makefile.return_value = io.BytesIO(f"GET {path} HTTP/1.0\r\n\r\n".encode("ascii"))
    connection.sendall.side_effect = output.write
    app.H(connection, ("127.0.0.1", 12345), None)
    output.seek(0)
    client = Mock()
    client.makefile.return_value = output
    response = HTTPResponse(client)
    response.begin()
    return response.status, response.headers, response.read()


def csv_rows(body):
    return list(csv.DictReader(io.StringIO(body.decode("utf-8"), newline="")))


class RecordsCsvTests(unittest.TestCase):
    def setUp(self):
        isolated = patch.multiple(app, CACHE={}, HITS=defaultdict(deque), CACHE_TTL=300, RATE=30)
        isolated.start()
        self.addCleanup(isolated.stop)
        offline = patch("app.week", return_value=build(snap(), now=NOW))
        self.week = offline.start()
        self.addCleanup(offline.stop)

    def test_csv_reuses_report_and_includes_hidden_direct_transfers(self):
        transfer = {"block_timestamp": "2026-12-10T03:00:00+02:00", "tx_hash": "direct",
                    "direction": "out", "token_address": MEME, "amount": "1000"}
        transfers = [
            transfer,
            {**transfer, "tx_hash": "small", "direction": "in", "amount": "1"},
            {**transfer, "tx_hash": None, "token_address": "unpriced-token", "amount": "7"},
            {**transfer, "tx_hash": T["tx_hash"]},
            {**transfer, "tx_hash": "old", "block_timestamp": "2026-12-01T00:00:00Z"},
        ]
        leg = {**T, "kind": "sell", "volume_in_usd": None, "to_token_amount": None}
        self.week.return_value = build(snap(trades=[T, leg], transfers=transfers), now=NOW)

        status, _, report_body = get(WEEK)
        self.assertEqual(status, 200)
        report = json.loads(report_body)
        self.assertEqual([row["tx_hash"] for row in report["transfers"]], ["direct"])
        self.assertNotIn("all_direct_transfers", report)
        self.assertFalse(report["cached"])

        status, _, body = get(CSV)
        self.assertEqual(status, 200)
        self.week.assert_called_once_with(ADDRESS)
        swap, unpriced_swap, direct, small, unpriced = csv_rows(body)
        self.assertEqual(swap, {
            "record_type": "swap", "timestamp_utc": "2026-12-10T00:00:00Z", "tx_hash": "tx1",
            "direction": "", "kind": "buy", "from_mint": SOL, "from_symbol": "SOL",
            "from_amount": "2.0", "to_mint": MEME, "to_symbol": "MEME", "to_amount": "1000.0",
            "token_mint": "", "token_symbol": "", "token_amount": "", "usd_value": "120.0",
            "valuation_basis": "CoinGecko-reported trade USD", "solscan_url": "https://solscan.io/tx/tx1",
        })
        self.assertEqual(unpriced_swap["tx_hash"], swap["tx_hash"])
        self.assertEqual(unpriced_swap["usd_value"], "")
        self.assertEqual(unpriced_swap["to_amount"], "")
        self.assertEqual(direct, {
            "record_type": "transfer", "timestamp_utc": "2026-12-10T01:00:00Z", "tx_hash": "direct",
            "direction": "out", "kind": "", "from_mint": "", "from_symbol": "", "from_amount": "",
            "to_mint": "", "to_symbol": "", "to_amount": "", "token_mint": MEME,
            "token_symbol": "MEME", "token_amount": "1000.0", "usd_value": "10.0",
            "valuation_basis": "Today's token price", "solscan_url": "https://solscan.io/tx/direct",
        })
        self.assertEqual((small["tx_hash"], small["direction"], small["usd_value"]), ("small", "in", "0.01"))
        self.assertEqual((unpriced["token_amount"], unpriced["usd_value"]), ("7.0", ""))
        self.assertEqual((unpriced["tx_hash"], unpriced["solscan_url"]), ("", ""))

    def test_download_headers_and_utf8_csv_quoting(self):
        symbol = 'Mémé, "token"\n第二行'
        self.week.return_value = build(snap(trades=[T], meta={MEME: {"symbol": symbol}}), now=NOW)
        status, headers, body = get(CSV)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/csv; charset=utf-8")
        self.assertEqual(headers["Content-Disposition"], f'attachment; filename="weekbook-{ADDRESS}-records.csv"')
        self.assertEqual(int(headers["Content-Length"]), len(body))
        self.assertIn('"Mémé, ""token""\n第二行"', body.decode("utf-8"))
        self.assertEqual(csv_rows(body)[0]["to_symbol"], symbol)

    def test_formula_like_text_is_escaped_and_numeric_amounts_are_preserved(self):
        symbol = " \t=1+1"
        trade = {**T, "from_token_amount": "-2.5"}
        self.week.return_value = build(snap(trades=[trade], meta={MEME: {"symbol": symbol}}), now=NOW)
        status, _, body = get(CSV)
        self.assertEqual(status, 200)
        row = csv_rows(body)[0]
        self.assertEqual(row["to_symbol"], "'" + symbol)
        self.assertEqual(row["from_amount"], "-2.5")

    def test_empty_week_has_only_the_header(self):
        status, _, body = get(CSV)
        self.assertEqual(status, 200)
        self.assertEqual(body.decode("utf-8"),
                         "record_type,timestamp_utc,tx_hash,direction,kind,from_mint,from_symbol,from_amount,"
                         "to_mint,to_symbol,to_amount,token_mint,token_symbol,token_amount,usd_value,"
                         "valuation_basis,solscan_url\r\n")

    def test_invalid_address_matches_json(self):
        for query in ("", "?address=invalid", "?address=0x123"):
            with self.subTest(query=query):
                status, headers, body = get("/api/week.csv" + query)
                json_status, _, json_body = get("/api/week" + query)
                self.assertEqual((status, body), (json_status, json_body))
                self.assertEqual(status, 400)
                self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
                self.assertNotIn("Content-Disposition", headers)
                self.assertIn("error", json.loads(body))
        self.week.assert_not_called()

    def test_failed_reports_keep_the_json_error(self):
        self.week.side_effect = app.UpstreamError(503, "/trades")
        week_status, _, week_body = get(WEEK)
        csv_status, csv_headers, csv_body = get(CSV)
        self.assertEqual((csv_status, csv_body), (week_status, week_body))
        self.assertEqual(csv_status, 503)
        self.assertNotIn("Content-Disposition", csv_headers)

    def test_csv_and_json_share_the_rate_limit(self):
        with patch.object(app, "RATE", 1):
            self.assertEqual(get(WEEK)[0], 200)
            status, _, body = get(CSV)
        self.assertEqual(status, 429)
        self.assertIn("error", json.loads(body))
        self.week.assert_called_once_with(ADDRESS)
