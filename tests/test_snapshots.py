"""All report inputs here are SYNTHETIC. Temporary databases only."""
import io
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPResponse
from pathlib import Path
from unittest.mock import Mock, patch

import app
import snapshots
from engine import build, snapshot_hash
from test_engine import T, MEME, SOL, snap
from test_records_csv import ADDRESS, CSV, WEEK, csv_rows, get

SAVE = "/api/snapshots"


def post(path, payload, content_type="application/json"):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    headers = (f"POST {path} HTTP/1.0\r\nContent-Type: {content_type}\r\n"
               f"Content-Length: {len(body)}\r\n\r\n").encode()
    data = io.BytesIO()
    app.H(Mock(makefile=Mock(return_value=io.BytesIO(headers + body)), sendall=data.write),
          ("127.0.0.1", 12345), None)
    data.seek(0)
    response = HTTPResponse(Mock(makefile=Mock(return_value=data)))
    response.begin()
    return response.status, json.loads(response.read())


def synthetic_report():
    """Stand-in for week() with a split route, same-symbol holding and omitted rows."""
    stamped = T["block_timestamp"]
    transfer = dict(block_timestamp=stamped, token_address=MEME, direction="out")
    second = "3eaGDGV3BAMPB6ugruzMgjz8eH5jXrbGkskRHCEfVhwW"
    raw = snap(
        trades=[T, dict(T, from_token_address=MEME, to_token_address=SOL),
                dict(T, from_token_address=MEME, to_token_address=second)],
        transfers=[dict(transfer, amount=500, tx_hash="shown"),
                   dict(transfer, amount=1, tx_hash="tiny"),
                   dict(transfer, amount=1, tx_hash="missing", token_address=second),
                   dict(transfer, amount=1, tx_hash=T["tx_hash"])],
        balances={"balances": [
            dict(address=MEME, symbol="MEME", balance="9007199254.740993",
                 balance_raw="9007199254740993", decimals=6, value_usd="11", total_reserve_in_usd="0"),
            dict(address=second, symbol="MEME", balance="8")]},
        checkups={MEME: {"info": {"holders": {"last_updated": "2026-12-11T04:00:00Z",
                   "distribution_percentage": {"top_10": "78"}}}}, second: {}},
    )
    report = build(raw)
    app.quotes.attach_amounts(report["holdings"], raw["balances"]["balances"])
    return {**report, "address": ADDRESS, "as_of": raw["window"]["end"],
            "snapshot_sha256": snapshot_hash(raw), "attribution": "SYNTHETIC TEST ONLY"}


class IsolatedHTTP(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=app.ROOT)
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "state" / "synthetic.sqlite3"
        self.now = 1800000000
        self.store = snapshots.Store(self.path, lambda: self.now)
        self.report = synthetic_report()
        self.ref = {"address": ADDRESS, "snapshot_sha256": self.report["snapshot_sha256"]}
        self.week = Mock(return_value=self.report)
        overrides = patch.multiple(app, STORE=self.store, HITS=defaultdict(deque), CACHE={},
                                   RATE=30, SAVE_RATE=30, QUOTE_RATE=10, CACHE_TTL=300,
                                   week=self.week, QUOTE_URL=None, QUOTE_GATE=app.quotes.QuoteGate())
        overrides.start()
        self.addCleanup(overrides.stop)
        self.assertEqual(get(WEEK)[0], 200)

    def saved(self):
        code, meta = post(SAVE, self.ref)
        self.assertEqual(code, 200, meta)
        self.assertRegex(meta["id"], "^" + snapshots.ID_PATTERN + "$")
        return meta

    def sql(self, query):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(query).fetchone()[0]


class SnapshotTests(IsolatedHTTP):
    def test_idle_wallet_eviction_leaves_fresh_entries_and_saved_report(self):
        meta = self.saved()
        now = time.time()
        app.CACHE["w:" + SOL] = (now + 1, {"address": SOL})
        app.prune_memory(now + 300)
        self.assertEqual(list(app.CACHE), ["w:" + SOL])
        self.assertFalse(app.HITS)
        self.assertEqual(get(SAVE + "/" + meta["id"])[0], 200)
        self.assertEqual(post(SAVE, self.ref)[0], 409)

    def test_new_python_process_serves_frozen_csv_without_a_key_or_cache(self):
        route = SAVE + "/" + self.saved()["id"] + ".csv"
        script = """
import sys, app, snapshots
sys.path.insert(0, 'tests')
from test_records_csv import get
app.STORE = snapshots.Store(sys.argv[1], lambda: int(sys.argv[2]))
assert not app.CACHE
status, _, body = get(sys.argv[3])
assert status == 200
sys.stdout.buffer.write(body)
"""
        result = subprocess.run([sys.executable, "-B", "-c", script, str(self.path),
                                 str(self.now + 86400), route], env={}, cwd=app.ROOT,
                                stdout=subprocess.PIPE, check=True, timeout=10)
        self.assertEqual(result.stdout, app.records_csv(self.report).encode())

    def test_idle_cleanup_targets_next_expiry(self):
        self.saved()
        self.assertEqual(self.store.purge(), self.now + snapshots.TTL)
        self.now += snapshots.TTL
        self.assertIsNone(self.store.purge())
        self.assertEqual(self.sql("SELECT count(*) FROM snapshots"), 0)

    def test_reopen_across_window_roll_cache_change_and_writer_upgrade(self):
        before = get(CSV + "&snapshot=" + self.ref["snapshot_sha256"])[2]
        meta = self.saved()
        self.assertEqual(self.sql("PRAGMA user_version"), 1)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(json.loads(self.sql("SELECT report FROM snapshots"))["all_direct_transfers"]), 3)
        self.now += 5 * 86400
        app.CACHE["w:" + ADDRESS] = (time.time(), {"address": ADDRESS, "snapshot_sha256": "changed"})
        route = SAVE + "/" + meta["id"]
        with patch.object(app, "STORE", snapshots.Store(self.path, lambda: self.now)):
            code, headers, raw = get(route)
            self.assertEqual((code, headers["Cache-Control"]), (200, "no-store"))
            result = json.loads(raw)
            self.assertEqual(result.pop("snapshot"), meta)
            self.assertNotIn("all_direct_transfers", result)
            self.assertEqual(result, app.public_report(self.report))
            app.CACHE.clear()
            with patch("app.records_csv", side_effect=AssertionError("unexpected recomputation")):
                code, headers, after = get(route + ".csv")
            self.assertEqual(code, 200)
            self.assertIn("attachment", headers["Content-Disposition"])
            self.assertEqual(before, after)
            self.assertEqual([r["tx_hash"] for r in csv_rows(after)],
                             ["tx1", "tx1", "tx1", "shown", "tiny", "missing"])
            self.assertEqual(csv_rows(after)[-1]["usd_value"], "")
            self.week.assert_called_once_with(ADDRESS)

    def test_lost_reply_and_concurrent_retries_share_one_row_without_extending_ttl(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(lambda _: self.saved(), range(5)))
        self.now += 15
        self.assertEqual(results, [self.saved()] * 5)
        self.assertEqual(self.sql("SELECT count(*) FROM snapshots"), 1)
        self.report["hero"] = "different bytes"
        self.assertEqual(post(SAVE, self.ref)[0], 409)

    def test_expiry_at_cutoff_commits_deletion_and_never_falls_back(self):
        route = SAVE + "/" + self.saved()["id"]
        self.now += snapshots.TTL - 1
        self.assertEqual(get(route)[0], 200)
        self.now += 1
        for path in (route, route + ".csv", SAVE + "/", SAVE + "/invalid"):
            code, headers, body = get(path)
            self.assertEqual(code, 404)
            self.assertIn("error", json.loads(body))
            self.assertNotIn("Content-Disposition", headers)
        self.assertEqual(self.sql("SELECT count(*) FROM snapshots"), 0)
        self.week.assert_called_once()

    def test_idle_cleanup_and_new_report_after_quota_released(self):
        with patch("snapshots.MAX_ROWS", 1):
            old = self.saved()
            self.assertEqual(old, self.saved())
            self.ref["snapshot_sha256"] = self.report["snapshot_sha256"] = "f" * 64
            self.assertEqual(post(SAVE, self.ref)[0], 507)
            self.now += snapshots.TTL
            self.store.purge()
            self.assertEqual(self.sql("SELECT count(*) FROM snapshots"), 0)
            self.assertNotEqual(old["id"], self.saved()["id"])

    def test_size_caps_and_distinct_write_limit(self):
        with patch("snapshots.MAX_ITEM_BYTES", 64):
            self.assertEqual(post(SAVE, self.ref)[0], 413)
        with patch("snapshots.MAX_TOTAL_BYTES", 64):
            self.assertEqual(post(SAVE, self.ref)[0], 507)
        with patch("app.SAVE_RATE", 2):
            self.assertEqual(post(SAVE, self.ref)[0], 429)
            self.assertEqual(get(WEEK)[0], 200)

    def test_stale_missing_mismatched_or_forged_reference_never_refetches(self):
        for bad in (b"{}", b"no", b'{"address":"a","address":"b"}', self.report,
                    {**self.ref, "report": {}}, {**self.ref, "extra": "x"},
                    {**self.ref, "address": None}, {"address": ADDRESS}):
            self.assertIn(post(SAVE, bad)[0], (400, 413))
        self.assertEqual(post(SAVE, self.ref, "text/plain")[0], 400)
        self.assertEqual(post(SAVE, {**self.ref, "snapshot_sha256": "f" * 64})[0], 409)
        self.assertEqual(post(SAVE, {**self.ref, "address": SOL})[0], 409)
        app.CACHE["w:" + ADDRESS] = (time.time() - 301, self.report)
        self.assertEqual(post(SAVE, self.ref)[0], 409)
        self.week.assert_called_once()
        self.assertFalse(self.path.exists())

    def test_demo_and_replays_cannot_be_promoted(self):
        for flag in ("demo", "synthetic", "replay"):
            app.CACHE["w:" + ADDRESS] = (time.time(), dict(self.report, **{flag: True}))
            self.assertEqual(post(SAVE, self.ref)[0], 400)
        self.assertEqual(post(SAVE, app.offline_demo())[0], 413)
        self.assertFalse(self.path.exists())

    def test_locked_storage_is_loud_without_poisoning_reports(self):
        route = SAVE + "/" + self.saved()["id"]
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN EXCLUSIVE")
            status, response = post(SAVE, self.ref)
            self.assertEqual(status, 503)
            self.assertNotIn(str(self.path), response["error"])
            self.assertEqual(get(route)[0], 503)
            app.CACHE.clear()
            for path in (WEEK, CSV, "/api/demo"):
                self.assertEqual(get(path)[0], 200)
        self.assertEqual(get(route)[0], 200)

    def test_changed_bytes_and_future_schema_fail_closed(self):
        route = SAVE + "/" + self.saved()["id"]
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE snapshots SET records=x'01'")
        self.assertEqual(get(route + ".csv")[0], 503)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA user_version=2")
        self.assertEqual(get(route)[0], 503)
        self.assertEqual(self.sql("PRAGMA user_version"), 2)
