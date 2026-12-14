"""Recorded fields and synthetic neighbors. No network or wallet."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import time
from unittest.mock import patch

import app
import contracts
import quotes
from engine import checkup
from test_engine import NOW, MEME, SOL
from test_snapshots import IsolatedHTTP, post
from test_records_csv import get

ARCHIVE = json.loads((Path(__file__).parent/"recorded-week-fields.json").read_text())
PLAN = "/api/cleanup-plan"


def typical():
    raw = {"info":{"holders":{"distribution_percentage":{"top_10":12}, "last_updated":NOW.isoformat()},
                   "mint_authority":"no","freeze_authority":"no"}}
    return checkup(MEME, {"usd":1,"swaps":1}, {"total_reserve_in_usd":110000}, raw, NOW)


class DryRun(IsolatedHTTP):
    def test_public_example_health_requires_an_unexpired_exact_match_and_never_reads_upstream(self):
        now = time.time()
        key = "w:" + app.ACTIVE_WEEK
        row = {**ARCHIVE, "address":app.ACTIVE_WEEK, "swaps":ARCHIVE["selected_swaps"]}
        def read():
            status, _, body = get("/api/health?address=" + SOL)
            self.assertEqual(status, 200)
            self.assertNotIn(SOL.encode(), body)
            return json.loads(body)["active_week_cache"]

        self.week.reset_mock()
        app.CACHE.clear()
        app.CACHE["w:" + SOL] = (now, dict(row, address=SOL))
        self.assertIsNone(read())
        app.CACHE[key] = (now, row)
        self.assertEqual(read(), {"as_of":row["as_of"], "loaded_legs":4})
        for bad in ({"synthetic":True}, {"demo":True}, {"replay":True}, {"snapshot":{"id":"x"}},
                    {"address":SOL}, {"as_of":None}, {"as_of":"yesterday"}, {"swaps":None}):
            app.CACHE[key] = (now, dict(row, **bad))
            self.assertIsNone(read())
        for stale in (now-301,now+60):
            app.CACHE[key] = (stale,row)
            self.assertIsNone(read())
        self.week.assert_not_called()

    def test_actual_ant_gate_independent_of_quote(self):
        result = quotes.plan(ARCHIVE, quotes.DEFAULT_URL)
        self.assertEqual(ARCHIVE["quote"]["mint"], result["rows"][0]["mint"])
        self.assertEqual(ARCHIVE["quote"]["output_usdc"], "1.236012")
        self.assertEqual(result["rows"][0]["risk_gate"], "blocked")
        self.assertTrue(result["rows"][0]["can_quote"])
        self.assertFalse(result["dry_run"]["trade_authorized"])

    def test_empty_unavailable_and_synthetic(self):
        for available in (True, False):
            report = deepcopy(self.report)
            report["holdings"] = []
            report["review"]["balances_available"] = available
            result = quotes.plan(report, quotes.DEFAULT_URL)
            self.assertEqual(result["balances_available"], available)
            self.assertEqual(result["dry_run"]["gate_counts"], {})
            self.assertEqual(result["rows"], [])
        demo = app.offline_demo()["cleanup_plan"]
        self.assertFalse(any(r["can_quote"] or r["risk_gate"]=="review_only" for r in demo["rows"]))

    def test_typical_requires_unique_complete_checks(self):
        report = deepcopy(self.report)
        h = report["holdings"][0]
        h["review_reasons"] = []
        check = typical()
        self.assertEqual(check["tier"], "typical")
        def gate(checks):
            return quotes.plan(dict(report,checkups=checks),quotes.DEFAULT_URL)["rows"][0]["risk_gate"]
        self.assertEqual(gate([check]), "review_only")
        for change in ({"tier":"future"}, {"checks":None}, {"checks":[]}, {"gaps":["unverified"]},
                       {"checks":check["checks"][:1]*3}, {"checks":[None]*3}):
            self.assertEqual(gate([{**check, **change}]), "unknown")
        for checks in ([], None, [check,check], [dict(check,mint=SOL)]):
            self.assertEqual(gate(checks), "unknown")
        self.assertEqual(gate([dict(check,tier="caution")]),"blocked")
        h["review_reasons"] = ["thin_reserve"]
        self.assertEqual(gate([check]), "blocked")

    def test_counts_reconcile_with_kept_duplicate_and_unknown(self):
        first, second = self.report["holdings"]
        d = dict(self.report, holdings=[dict(first,mint=SOL),first,first,second])
        result = quotes.plan(d, quotes.DEFAULT_URL)
        counts = Counter(r["risk_gate"] for r in result["rows"])
        self.assertEqual(dict(counts), result["dry_run"]["gate_counts"])
        self.assertEqual(dict(counts), {"keep":1,"unknown":2,"blocked":1})
        self.assertTrue(all(not r["can_quote"] for r in result["rows"]))

    def test_store_reopen_and_forged_permission_rejected(self):
        with patch("quotes.read_once", side_effect=AssertionError) as outbound, patch("app.QUOTE_URL",quotes.DEFAULT_URL):
            first = post(PLAN,self.ref)
            self.assertEqual(first[0],200)
            ref={"snapshot_id":self.saved()["id"]}
            app.CACHE.clear()
            self.assertEqual(post(PLAN,ref),first)
            for field in ["risk_gate","sign","broadcast","amount","destination"]:
                self.assertEqual(post(PLAN,{**ref,field:"yes"})[0],400)
            self.assertFalse(outbound.called)
            self.assertEqual(self.store.load(ref["snapshot_id"])[1],self.report)
        self.assertIn("risk_gate",contracts.OPENAPI["paths"][PLAN]["post"]["summary"])
        self.assertIn("trade_authorized=false",contracts.LLMS)

    def test_browser_exports_risk_exclusion_390_and_story_boundaries(self):
        payload = {"recorded":ARCHIVE,"plan":quotes.plan(ARCHIVE,quotes.DEFAULT_URL),
                   "example":app.offline_demo()}
        subprocess.run(["node","tests/dry_ui.cjs"],cwd=app.ROOT,input=json.dumps(payload),
                       text=True,check=True,timeout=10)
