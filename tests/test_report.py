"""Offline regressions for weekly totals, source labels and export boundaries."""
import json
import unittest
from collections import defaultdict, deque
from unittest.mock import patch

import app
from coingecko import Client, UpstreamError
from engine import build, checkup
from test_engine import MEME, NOW, T, snap
from test_records_csv import CSV, WEEK, csv_rows, get


class ReportTests(unittest.TestCase):
    def test_single_leg_and_missing_checks_do_not_look_clean(self):
        report = app.offline_demo()
        self.assertEqual(report["hero"], "1 swap")
        self.assertIn("1 reported leg ·", report["hero_sub"])
        story = " ".join(report["sentences"])
        self.assertIn("1 direct transfer shown", story)
        self.assertNotIn("1 swaps", story)
        self.assertIn("check-up data is missing", story)
        self.assertNotIn("No flags found", story)

    def test_largest_loaded_leg_is_not_a_routed_sum(self):
        legs = [T, {**T, "volume_in_usd":"80"}, {**T, "tx_hash":"b", "volume_in_usd":"150"},
                {**T, "tx_hash":"missing", "volume_in_usd":None},
                {**T, "block_timestamp":"2026-12-01T06:00:00Z", "volume_in_usd":"900"}]
        report = build(snap(trades=legs), now=NOW)
        metrics = report["metrics"]
        self.assertEqual(metrics["swap_count"]["value"], 3)
        self.assertEqual(metrics["swap_legs"]["value"], 4)
        self.assertEqual(metrics["swap_usd"]["value"], 350)
        self.assertIn("at least $350", report["hero_sub"])
        self.assertEqual(metrics["largest_swap_leg_usd"]["value"], 150)
        self.assertEqual(report["largest_swap_leg"]["tx_hash"], "b")
        for invalid in (None,False,True,"NaN",""):
            unpriced = build(snap(trades=[{**T,"volume_in_usd":invalid}]), now=NOW)
            self.assertIsNone(unpriced["largest_swap_leg"])

    def test_review_only_for_positive_balances_and_known_reasons(self):
        def holding(symbol, amount, usd, reserve):
            return dict(symbol=symbol,balance=amount,value_usd=usd,total_reserve_in_usd=reserve)
        balances = [holding("Both", 1, None, 0), holding("Thin", 1, 4, 24999),
                    holding("Unvalued", 1, None, None), holding("Boundary", 1, 3, 25000),
                    holding("Zero", 0, None, 0), holding("Unknown", 1, 0, None)]
        report = build(snap(balances={"balances":balances}), now=NOW)
        self.assertEqual(report["metrics"]["holdings_to_review"]["value"], 3)
        by_symbol = {r["symbol"]:r["review_reasons"] for r in report["holdings"]}
        self.assertEqual(by_symbol, {"Both":["unvalued","thin_reserve"], "Thin":["thin_reserve"],
            "Unvalued":["unvalued"], "Boundary":[], "Zero":[], "Unknown":[]})
        self.assertEqual(report["holdings_usd"], 7)

    def test_missing_empty_and_unpriced_balances_are_distinct(self):
        missing = build(snap(), now=NOW)
        self.assertIsNone(missing["holdings_usd"])
        self.assertIsNone(missing["metrics"]["holdings_to_review"]["value"])
        empty = build(snap(balances={"balances":[]}), now=NOW)
        self.assertEqual(empty["holdings_usd"], 0)
        self.assertEqual(empty["metrics"]["holdings_to_review"]["value"], 0)
        unpriced = build(snap(balances={"balances":[{"balance":"1"}]}), now=NOW)
        self.assertIsNone(unpriced["holdings_usd"])
        self.assertEqual(unpriced["metrics"]["holdings_to_review"]["value"], 1)

    def test_pool_fallback_preserves_zero_and_source(self):
        raw = {"pools":[{"reserve_in_usd":"0"}, {"reserve_in_usd":None}],
               "fetched":{"pools":T["block_timestamp"]}, "endpoints":{"pools":"/pools"}}
        buy = {"usd":120, "swaps":1}
        fallback = checkup(MEME,buy,{},raw,NOW)["checks"][0]
        self.assertEqual((fallback["value"],fallback["tier"],fallback["endpoint"]), (0,"headsup","/pools"))
        self.assertIn("max(data[].attributes.reserve_in_usd)", fallback["field"])
        self.assertEqual(fallback["fetched_at"], T["block_timestamp"])
        meta = {"total_reserve_in_usd":"100000","reserve_source":{
            "endpoint":"/balances","field":"balances[].total_reserve_in_usd","fetched_at":"balance fetch"}}
        primary = checkup(MEME,buy,meta,raw,NOW)["checks"][0]
        self.assertEqual((primary["value"],primary["endpoint"],primary["fetched_at"]), (100000,"/balances","balance fetch"))
        self.assertEqual(checkup(MEME,buy,{}, {},NOW)["checks"][0]["tier"],"unknown")

    def test_holder_freshness_and_partial_mint_permissions(self):
        buy = {"usd":120, "swaps":1}
        for date, expected in [(None,"unknown"), ("2026-12-01T03:00:00Z","unknown"),
                               ("2026-12-11T04:00:00Z","headsup"),("2030-12-11T04:00:00Z","unknown"),
                               ("2026-12-11T06:00:30Z","headsup")]:
            with self.subTest(date=date):
                raw = {"info":{"holders":{"last_updated":date,"distribution_percentage":{"top_10":"70"}},
                               "mint_authority":"yes","freeze_authority":None}}
                checks = checkup(MEME,buy,{},raw,NOW)["checks"]
                self.assertEqual(checks[1]["tier"],expected)
                self.assertEqual(checks[2]["tier"],"headsup")
                self.assertNotIn("creator",checks[2]["detail"].lower())


class ContractTests(unittest.TestCase):
    def setUp(self):
        isolated = patch.multiple(app, CACHE={}, HITS=defaultdict(deque), CACHE_TTL=300, RATE=30)
        isolated.start()
        self.addCleanup(isolated.stop)

    def test_csv_snapshot_guard_and_legacy_download(self):
        report = {**build(snap(trades=[T]),now=NOW), "snapshot_sha256":"current"}
        with patch("app.week",return_value=report) as week:
            self.assertEqual(get(WEEK)[0],200)
            status,headers,body = get(CSV+"&snapshot=stale")
            self.assertEqual(status,409)
            self.assertIn("Reload",json.loads(body)["error"])
            self.assertNotIn("Content-Disposition",headers)
            status,_,records = get(CSV+"&snapshot=current")
            self.assertEqual(status,200)
            self.assertEqual(csv_rows(records)[0]["tx_hash"],T["tx_hash"])
            self.assertEqual(get(CSV)[2],records)
            self.assertEqual(week.call_count,1)

    def test_rate_limit_errors_never_become_fixture_or_cached_success(self):
        with patch("app.week",side_effect=UpstreamError(429,"/trades","private details")) as week:
            for path in (WEEK,CSV):
                status,_,body = get(path)
                self.assertEqual(status,429)
                self.assertNotIn(b"private details",body)
                self.assertIn("Wait",json.loads(body)["error"])
                self.assertNotIn("demo",json.loads(body))
            self.assertEqual(week.call_count,2)

    def test_bad_activity_payload_does_not_look_like_a_quiet_week(self):
        client = Client(key="")
        malformed = [{"data":[{"attributes":{"block_timestamp":t}}]}
                     for t in ("not-a-timestamp","2026-12-11T04:00:00",None,False)]
        for body in ({}, {"data":None}, {"data":[{}]}, {"data":[{"attributes":{}}]}, *malformed):
            with self.subTest(body=body), patch.object(client,"get",return_value=body):
                with self.assertRaises(UpstreamError):
                    client.paginate("/trades")
        with patch.object(client,"get",return_value={"data":[],"unknown":True}):
            self.assertEqual(client.paginate("/trades"),([],False,1))
        with patch.object(client,"get",return_value={"data":[{"attributes":T}]}):
            self.assertEqual(client.paginate("/trades"),([T],False,1))

    def test_key_is_not_in_redirectable_headers_or_call_trace(self):
        client = Client(key="offline-placeholder")
        with patch("coingecko.urllib.request.urlopen",side_effect=TimeoutError) as opener:
            with self.assertRaises(UpstreamError):
                client.get("/trades")
            request = opener.call_args.args[0]
            self.assertEqual(request.get_header("X-cg-pro-api-key"),client.key)
            self.assertNotIn(client.key,str(request.headers))
            self.assertNotIn(client.key,str(client.calls))
