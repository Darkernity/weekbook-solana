import sys, unittest
from datetime import datetime, timezone
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent.parent))
from coingecko import is_address
from engine import build, bought_tokens, checkup, dedupe_transfers, snapshot_hash

SOL="So11111111111111111111111111111111111111112"; MEME="7jHGjfwer6d7eMjvPuHJdxpRxsQk7TDZ7BxVyHEFpump"
NOW=datetime(2026,12,11,6,tzinfo=timezone.utc)
def snap(trades=(),transfers=(),balances=None,pnl=None,meta=None,checkups=None,**kw):
    ep={k:f"/{k}" for k in ("trades","transfers","balances","pnl")}
    return {"address":"J8DF274FN8GHueeaYAAkU4Nk8awP4ZJeVozsJH7ATLxs",
      "window":{"start":"2026-12-04T06:00:00Z","end":"2026-12-11T06:00:00Z","days":7},
      "endpoints":ep,"fetched":{k:"2026-12-11T06:00:00Z" for k in ep},
      "trades":list(trades),"transfers":list(transfers),"balances":balances or {},
      "pnl":pnl or {},"token_meta":meta or {MEME:{"symbol":"MEME","name":"Meme","price_usd":"0.01","total_reserve_in_usd":"10000"}},
      "checkups":checkups or {},"gaps":[],**kw}
T={"block_timestamp":"2026-12-10T00:00:00Z","tx_hash":"tx1","kind":"buy","pool_dex":"pumpswap",
   "from_token_address":SOL,"to_token_address":MEME,"from_token_amount":"2","to_token_amount":"1000","volume_in_usd":"120"}
class Tst(unittest.TestCase):
    def test_address(self):
        self.assertTrue(is_address("J8DF274FN8GHueeaYAAkU4Nk8awP4ZJeVozsJH7ATLxs"))
        for bad in ("0x123","", "1111","J8DF274FN8GHueeaYAAkU4Nk8awP4ZJeVozsJH7ATLxsX"*2,"O0Il"): self.assertFalse(is_address(bad))
    def test_dedupe_by_tx(self):
        kept,removed=dedupe_transfers([{"tx_hash":"tx1"},{"tx_hash":"tx2"},{}],[T])
        self.assertEqual((len(kept),removed),(2,1))
    def test_window_excludes_old(self):
        old={**T,"block_timestamp":"2026-12-01T00:00:00Z","tx_hash":"old"}
        r=build(snap(trades=[T,old]),now=NOW); self.assertEqual(r["metrics"]["swap_count"]["value"],1)
    def test_empty_wallet(self):
        r=build(snap(),now=NOW); self.assertEqual(r["hero"],"A quiet week"); self.assertEqual(len(r["sentences"]),3)
        self.assertIn("no swaps",r["sentences"][0])
    def test_no_weekly_pnl_and_alltime_label(self):
        r=build(snap(trades=[T],pnl={"total_realized_pnl_usd":"500","total_unrealized_pnl_usd":"-20"}),now=NOW)
        self.assertEqual(r["all_time_pnl"]["label"],"ALL-TIME · NOT THIS WEEK")
        self.assertTrue(any("Weekly profit/loss is intentionally omitted" in g for g in r["gaps"]))
        self.assertNotIn("profit"," ".join(r["sentences"]).lower())
    def test_truncation_says_at_least(self):
        r=build(snap(trades=[T],trades_truncated=True),now=NOW)
        self.assertIn("at least",r["sentences"][0]); self.assertTrue(any("more swaps" in g for g in r["gaps"]))
    def test_unpriced_not_zero(self):
        r=build(snap(trades=[{**T,"volume_in_usd":None}]),now=NOW)
        self.assertIsNone(r["metrics"]["swap_usd"]["value"]); self.assertTrue(any("never counted as $0" in g for g in r["gaps"]))
    def test_bought_excludes_majors(self):
        sell={**T,"tx_hash":"t2","from_token_address":MEME,"to_token_address":SOL}
        self.assertEqual([m for m,_ in bought_tokens([T,sell])],[MEME])
    def test_checkup_flags_and_unknown(self):
        raw={"pools":[],"endpoints":{},"fetched":{},"info":{"holders":{"distribution_percentage":{"top_10":"70"}},
             "mint_authority":"yes","freeze_authority":"no"},"top_holders":{}}
        c=checkup(MEME,{"usd":120,"swaps":1},{"symbol":"MEME","total_reserve_in_usd":"10000"},raw,NOW)
        self.assertEqual(c["tier"],"headsup"); self.assertIn("not CoinGecko fields",c["note"])
        c2=checkup(MEME,{"usd":1,"swaps":1},{},{},NOW); self.assertEqual(c2["tier"],"unknown")
    def test_transfer_spam_hidden_and_provenance(self):
        tf=[{"block_timestamp":"2026-12-10T01:00:00Z","tx_hash":"a","direction":"in","token_address":MEME,"amount":"1000","symbol":"MEME"},
            {"block_timestamp":"2026-12-10T02:00:00Z","tx_hash":"b","direction":"in","token_address":MEME,"amount":"1","symbol":"MEME"},
            {"block_timestamp":"2026-12-10T03:00:00Z","tx_hash":"tx1","direction":"in","token_address":MEME,"amount":"1000"}]
        r=build(snap(trades=[T],transfers=tf),now=NOW)
        self.assertEqual((len(r["transfers"]),r["transfers_hidden"],r["swap_transfers_removed"]),(1,1,1))
        for v in r["metrics"].values(): self.assertTrue(v["endpoint"] and v["field"] and v["fetched_at"])
    def test_hash_deterministic(self):
        s=snap(trades=[T]); self.assertEqual(snapshot_hash(s),snapshot_hash(dict(reversed(list(s.items())))))
        self.assertEqual(len(snapshot_hash(s)),64)
    def test_quiet_with_holdings(self):
        b={"total_value_usd":"100","balances":[{"symbol":"SOL","address":SOL,"balance":"2","value_usd":"100"}]}
        r=build(snap(balances=b),now=NOW); self.assertIn("nothing moved",r["sentences"][0])
if __name__=="__main__": unittest.main()
