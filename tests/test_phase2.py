"""Local references only. Provider traffic is injected at the transport boundary."""
import io
import json
import shutil
import subprocess
import sys
from unittest import skipUnless
from unittest.mock import Mock, patch
from zipfile import ZipFile

import app
from app import week as build_week
import quotes
from test_engine import SOL, MEME
from test_quotes import BODY
from test_records_csv import WEEK, get
from test_snapshots import IsolatedHTTP, post

PLAN = "/api/cleanup-plan"
URL = "https://lite-api.jup.ag/swap/v1/quote"


class PhaseTwo(IsolatedHTTP):
    def test_default_override_and_blank_disable(self):
        for setting, expected in [(None, URL), ("https://other.invalid/quote", "https://other.invalid/quote"),
                                  ("", None), ("https://host.invalid/quote?key=bad", None)]:
            env = {} if setting is None else {"JUPITER_QUOTE_URL": setting}
            output = subprocess.check_output([sys.executable, "-B", "-c",
                "import app,json;print(json.dumps(app.QUOTE_URL))"], cwd=app.ROOT, env=env, timeout=8)
            self.assertEqual(json.loads(output), expected)

    def test_plan_exact_order_untouched_records_and_zero_provider_reads(self):
        before = app.records_csv(self.report)
        with patch("app.QUOTE_URL", URL), patch("quotes.read_once", side_effect=AssertionError):
            status, plan = post(PLAN, self.ref)
            self.assertEqual(status, 200)
            self.assertEqual([r["group"] for r in plan["rows"]], ["quotable", "unpriced"])
            self.assertEqual([r["can_quote"] for r in plan["rows"]], [True, False])
            self.assertEqual([r["mint"] for r in plan["rows"]], [h["mint"] for h in self.report["holdings"]])
            self.assertEqual(plan["snapshot_sha256"], self.ref["snapshot_sha256"])
            self.assertEqual(plan["balance_page_limit"], 1)
            self.assertEqual(self.store.path.exists(), False)
            self.assertEqual(before, app.records_csv(self.report))
            self.assertEqual(self.week.call_count, 1)
            demo = json.loads(get("/api/demo")[2])
            self.assertTrue(all(not row["can_quote"] for row in demo["cleanup_plan"]["rows"]))

    def test_major_by_mint_unknown_amount_unpriced_and_duplicates(self):
        first, second = self.report["holdings"]
        holdings = [dict(first, mint=SOL), dict(first, mint=quotes.USDC), dict(first, symbol="SOL"),
                    dict(second, amount_atomic="8", decimals=0)]
        plan = quotes.plan(dict(self.report, holdings=holdings), URL)
        self.assertEqual([r["group"] for r in plan["rows"]], ["keep","keep","quotable","unpriced"])
        self.assertEqual([r["can_quote"] for r in plan["rows"]], [False,False,True,True])
        for rows in ([first, first], [dict(first, amount_atomic=None)], [dict(first, amount=0)]):
            plan = quotes.plan(dict(self.report, holdings=rows), URL)
            self.assertTrue(all(r["group"]=="unknown" and not r["can_quote"] for r in plan["rows"]))

    def test_frozen_plan_bound_to_saved_reference_and_expiry(self):
        snapshot = {"snapshot_id":self.saved()["id"]}
        app.CACHE.clear()
        self.assertEqual(post(PLAN,self.ref)[0],409)
        self.assertEqual(post(PLAN,snapshot)[1],quotes.plan(self.report,None))
        self.now += 8*86400
        self.assertEqual(post(PLAN,snapshot)[0],404)
        self.week.assert_called_once()

    def test_plan_limits_are_independent_and_no_custom_inputs(self):
        with patch.object(app, "RATE", 3):
            for key in ("mint","amount","url"):
                self.assertEqual(post(PLAN,{**self.ref, key:"test"})[0],400)
            self.assertEqual(post(PLAN,self.ref)[0],429)
            self.assertEqual(get(WEEK)[0],200)
            self.assertEqual(post("/api/quote", {**self.ref,"mint":MEME})[0],200)

    def test_quote_cache_preserves_time_across_live_and_saved_reference(self):
        with patch("app.QUOTE_URL", URL), patch("quotes.read_once", return_value=(200,BODY)) as read:
            first=post("/api/quote", {**self.ref,"mint":MEME})[1]
            saved=self.saved()
            second=post("/api/quote", {"snapshot_id":saved["id"],"mint":MEME})[1]
            read.assert_called_once()
            self.assertTrue(read.call_args.args[0].startswith(URL+"?"))
            self.assertFalse(first["cached"])
            self.assertEqual(second,{**first,"cached":True})
            self.assertEqual(first["output_usdc"],"12.340056")
            self.assertEqual(self.store.load(saved["id"])[1],self.report)

    def test_explicit_no_route_is_distinct_from_unknown_or_inconsistent_data(self):
        for code in ("COULD_NOT_FIND_ANY_ROUTE","NO_ROUTES_FOUND"):
            result=quotes.indication(self.report,MEME,URL,lambda _: (400,{"errorCode":code}))
            self.assertEqual((result["status"],result["code"]),("unknown","no_route"))
        for response in [(200,dict(BODY,routePlan=[])),(400,{"error":"timeout"}),
                         (200,dict(BODY,swapMode="ExactOut")),(429,{"errorCode":"NO_ROUTES_FOUND"}),
                         (200,dict(BODY,errorCode="NO_ROUTES_FOUND"))]:
            result=quotes.indication(self.report,MEME,URL,lambda _: response)
            self.assertEqual(result["status"],"unknown")
            self.assertNotIn("code",result)
            self.assertNotIn("output_usdc",result)

    def test_bounded_no_route_response_transport(self):
        with patch("quotes.http.client.HTTPSConnection") as mock:
            response=mock.return_value.getresponse.return_value.__enter__.return_value
            response.status=400
            response.read.return_value=b'{"errorCode":"NO_ROUTES_FOUND"}'
            result=quotes.indication(self.report,MEME,URL)
            self.assertEqual(result["code"],"no_route")
            response.read.assert_called_once_with(quotes.MAX_RESPONSE+1)
            mock.return_value.request.assert_called_once()

    def test_timeout_negative_cache_cooldown_and_recovery(self):
        now=0
        gate=quotes.QuoteGate(lambda:now)
        upstream=Mock(side_effect=[TimeoutError(),(200,BODY)])
        def quote(url=URL):
            return quotes.indication(self.report,MEME,url,upstream,gate=gate)
        self.assertEqual(quote()["status"],"unknown")
        self.assertTrue(quote()["cached"])
        self.assertIn("paused",quote("https://other.invalid/quote")["reason"])
        now=45
        self.assertTrue(quote()["cached"])
        now=61
        self.assertEqual(quote()["status"],"ok")
        self.assertEqual(upstream.call_count,2)

    def test_global_guard_429_and_distinct_keys(self):
        now=0
        gate=quotes.QuoteGate(lambda:now)
        blocked=Mock(return_value={"status":"unknown","provider_status":429})
        good=Mock(return_value={"status":"ok"})
        gate.get("first",blocked)
        now=299
        self.assertEqual(gate.get("second",good)["status"],"unknown")
        good.assert_not_called()
        now=301
        for i in range(30):
            self.assertEqual(gate.get(i,good)["status"],"ok")
        self.assertTrue(gate.get(0,good)["cached"])
        self.assertEqual(gate.get(30,good)["status"],"unknown")
        self.assertEqual(good.call_count,30)

    @skipUnless(shutil.which("node"), "JS checks need Node 18+")
    def test_archive_round_trip_filenames_payloads_crc(self):
        script = """
const html=require('fs').readFileSync('static/index.html','utf8');
const make=new Function(html.slice(html.indexOf('function storyArchive('),html.indexOf('function storyUrl('))+';return storyArchive')();
const files=['week','day','leg','token','held'].map((k,i)=>({name:'0'+(i+1)+'-'+k+'.png',bytes:Uint8Array.of(i,0,255)}));
make(files).arrayBuffer().then(b=>process.stdout.write(Buffer.from(b)));
"""
        data=subprocess.check_output(["node","-e",script], cwd=app.ROOT, timeout=8)
        with ZipFile(io.BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(len(archive.namelist()),5)
            self.assertEqual(archive.read("05-held.png"),bytes([4,0,255]))

    def test_cross_wallet_or_other_network_has_no_quote_input(self):
        for wallet, network in ((SOL,"solana"),(self.report["address"],"eth")):
            client=Mock(calls=[])
            client.paginate.return_value=([],False,1)
            client.tokens_parallel.return_value={}
            row={"network":network, "balance":"1.23", "address":MEME, "balance_raw":"123","decimals":2}
            client.get.return_value={"data":{"attributes":{"wallet_address":wallet,"balances":[row]}}}
            report=build_week(self.report["address"],client=client)
            self.assertNotIn("amount_atomic",report["holdings"][0])
            with patch("quotes.read_once",side_effect=AssertionError):
                self.assertEqual(quotes.indication(report,MEME,URL)["status"],"unknown")
