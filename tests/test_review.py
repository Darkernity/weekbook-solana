import csv
import io
import json
import unittest
from unittest.mock import patch

import app
from engine import build
from test_engine import T, MEME, SOL, snap
from test_records_csv import WEEK, get


def trade(sig, source, target):
    return dict(T, tx_hash=sig, from_token_address=source, to_token_address=target)


def token(report, mint=MEME):
    return next(t for t in report["review"]["tokens"] if t["mint"] == mint)


class ReviewTest(unittest.TestCase):
    def test_one_receipt_two_outputs_and_an_unrelated_leg_keep_order(self):
        trades = [trade("abc", SOL, MEME), trade("abd", SOL, MEME), trade("abc", MEME, SOL),
                  trade("abc", MEME, "B"), trade("abc", "B", SOL)]
        r = build(snap(trades=trades))
        self.assertEqual(r["review"]["transactions"][0], {"tx_hash": "abc", "legs": [0, 2, 3, 4]})
        self.assertEqual(token(r)["appearances"][0], {"group": 0, "received": 1, "sent": 2, "both_sides": True})
        self.assertEqual(token(r)["received_legs"], 2)
        self.assertEqual(token(r)["both_sides_count"], 1)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(app.records_csv(r))))), 5)

    def test_same_short_signature_and_symbol_never_join(self):
        r = build(snap(trades=[trade("abcd1xyz", SOL, MEME), trade("abcd2xyz", MEME, "B")],
                       balances={"balances": [{"address": "B", "balance": "2", "symbol": "same"}]},
                       meta={MEME: {"symbol": "same"}, "B": {"symbol": "same"}}))
        self.assertEqual(r["smaller_tokens_bought"], 2)
        self.assertEqual(token(r)["balance"]["status"], "not_returned")
        self.assertEqual(token(r)["both_sides_count"], 0)
        self.assertEqual(token(r,"B")["balance"]["amount"], 2)

    def test_missing_hash_never_groups_nulls_or_claims_a_route(self):
        r = build(snap(trades=[trade(None, SOL, MEME), trade(None, MEME, SOL)],trades_truncated=True))
        self.assertTrue(r["review"]["partial_swaps"])
        self.assertEqual(len(r["review"]["transactions"]), 2)
        self.assertEqual([a["both_sides"] for a in token(r)["appearances"]], [None, None])

    def test_balance_absence_null_zero_duplicates_and_positive_are_distinct(self):
        holding = {"address": MEME}
        for balances, state in (({}, "unknown"), ({"balances": []}, "not_returned"),
                ({"balances": [holding]}, "unknown"), ({"balances": [dict(holding,balance=0)]}, "zero"),
                ({"balances": [dict(holding,balance=1)]}, "positive"),
                ({"balances": [holding,dict(holding,balance=1)]}, "unknown")):
            with self.subTest(balances=balances):
                t = token(build(snap(trades=[T], balances=balances)))
                self.assertEqual(t["balance"]["status"], state)
                self.assertIsNone(t["balance"]["usd"])

    def test_held_intermediate_combines_reasons_once(self):
        r = build(snap(trades=[T,trade("tx1",MEME,SOL)], checkups={MEME:{}},
                       balances={"balances":[dict(address=MEME,balance="0.010528", total_reserve_in_usd=2)]}))
        t = token(r)
        self.assertEqual(t["check_tier"], "headsup")
        self.assertEqual(t["both_sides_count"], 1)
        self.assertEqual(t["balance"]["amount"], 0.010528)
        self.assertEqual(t["holding_reasons"], ["thin_reserve","unvalued"])
        self.assertEqual((r["review"]["review_count"],r["review"]["flagged_in_balances"]), (1,1))
        self.assertTrue(t["next_step"])

    def test_unchecked_has_no_tier_and_no_extra_checkups(self):
        mints = list("ABCDEFG")
        r = build(snap(trades=[trade(m,SOL,m) for m in mints], checkups={m:{} for m in mints},
                       balances={"balances":[dict(address="G",balance=1,value_usd=3)]}))
        self.assertEqual(len(r["checkups"]),5)
        self.assertIsNone(token(r,"G")["check_tier"])
        self.assertEqual(token(r,"G")["balance"]["status"],"positive")

    def test_hidden_rows_keep_dates_and_blank_price_in_public_report_and_csv(self):
        transfers = [dict(block_timestamp=T["block_timestamp"],token_address=m,amount=1,direction="in")
                     for m in [MEME,SOL]]
        r = build(snap(transfers=transfers))
        self.assertNotIn("quiet",r["hero"].lower())
        with patch("app.week",return_value=r),patch("app.CACHE",{}):
            public=json.loads(get(WEEK)[2])
        self.assertEqual(public["transfers"],[])
        self.assertNotIn("all_direct_transfers",public)
        extra = public["review"]["omitted_transfers"]
        self.assertEqual([x["csv_row"] for x in extra], [2,3])
        self.assertEqual([x["time"] for x in extra], [T["block_timestamp"]]*2)
        self.assertEqual([x["usd_at_todays_price"] for x in extra], [0.01,None])
        self.assertEqual([x["usd_value"] for x in csv.DictReader(io.StringIO(app.records_csv(r)))],["0.01",""])

    def test_no_mint_never_links_an_unknown_balance(self):
        r = build(snap(trades=[trade("a",SOL,None)], balances={"balances":[{"balance":1}]}))
        self.assertEqual(r["review"]["tokens"], [])
        self.assertEqual(r["metrics"]["holdings_to_review"]["value"],1)

    def test_live_shape_failed_balance_preserves_activity_without_assuming_zero(self):
        from datetime import datetime, timedelta, timezone
        from unittest.mock import Mock
        from test_records_csv import ADDRESS

        timestamp = (datetime.now(timezone.utc)-timedelta(hours=1)).isoformat()
        for bad in (app.UpstreamError(502,"/balances"), {"data":{"attributes":{"balances":"broken"}}}):
            client = Mock(calls=[])
            client.paginate.side_effect=lambda path,**kw: (
                [dict(T,block_timestamp=timestamp)] if "/trades?" in path else [], False,1)
            def get_response(path):
                if "/balances?" not in path:
                    return {"data":{"attributes":{}}}
                if isinstance(bad,Exception):
                    raise bad
                return bad
            client.get.side_effect=get_response
            client.tokens_parallel.return_value={}
            client.checkup_raw.return_value={}
            r=app.week(ADDRESS,client=client)
            self.assertEqual(r["metrics"]["swap_count"]["value"],1)
            self.assertEqual(token(r)["balance"]["status"],"unknown")
            self.assertFalse(r["review"]["balances_available"])
            self.assertIsNone(r["holdings_usd"])
            self.assertEqual(token(r)["received_transactions"],1)
