import csv, io, unittest
from collections import defaultdict, deque
from unittest.mock import patch
from app import offline_demo, demo_csv

class DemoTest(unittest.TestCase):
    def test_full_report_and_csv_use_one_frozen_fixture_without_upstream(self):
        with patch("app.Client",side_effect=AssertionError("unexpected live request")):
            a,b=offline_demo(),offline_demo()
        self.assertEqual(a,b)
        self.assertTrue(a["demo"])
        self.assertEqual(a["metrics"]["swap_count"]["value"],1)
        self.assertEqual(a["tools_called"],[])
        rows={r["metric"]:r for r in csv.DictReader(io.StringIO(demo_csv(a)))}
        self.assertEqual(set(rows),set(a["metrics"]))
        self.assertEqual(rows["swap_count"]["value"],"1")
        self.assertTrue(all(r["dataset"]=="synthetic" and r["window_start_utc"]==a["window"]["start"] for r in rows.values()))

    def test_sample_csv_never_invokes_the_records_route(self):
        from test_records_csv import get, CSV, ADDRESS
        from app import RECORD_COLUMNS
        from test_engine import NOW, snap, T
        from engine import build
        with patch("app.Client",side_effect=AssertionError("network forbidden")), patch("app.CACHE", {}), patch("app.HITS", defaultdict(deque)):
            report=build(snap(trades=[T]), now=NOW)
            with patch("app.week", return_value=report) as week:
                status, sample_headers, data=get("/api/demo.csv?address="+ADDRESS)
                self.assertEqual(status,200)
                self.assertEqual(sample_headers["Content-Type"],"text/csv; charset=utf-8")
                self.assertEqual(sample_headers["Content-Disposition"],'attachment; filename="weekbook-synthetic.csv"')
                self.assertIsNone(sample_headers.get("Link"))
                self.assertTrue(data.startswith(b"dataset,window_start_utc,"))
                week.assert_not_called()
                status, headers, records=get(CSV)
                self.assertEqual(status,200)
                self.assertEqual(headers["Content-Type"],"text/csv; charset=utf-8")
                self.assertEqual(headers["Content-Disposition"],f'attachment; filename="weekbook-{ADDRESS}-records.csv"')
                self.assertIn("https://www.coingecko.com/en/api",headers["Link"])
                self.assertEqual(tuple(csv.DictReader(io.StringIO(records.decode())).fieldnames),RECORD_COLUMNS)
                week.assert_called_once_with(ADDRESS)
