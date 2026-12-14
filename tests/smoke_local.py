"""No-key HTTP smoke check. All requests stay on loopback, all storage is temporary."""
import argparse
import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch


def check(request):
    for path, expected in [
        ("/", 200), ("/api/health", 200), ("/api/demo", 200), ("/api/demo.csv", 200),
        ("/api/snapshots/", 404), ("/api/snapshots/abcdefghijklmnopqrstuv", 404),
        ("/api/week?address=J8DF274FN8GHueeaYAAkU4Nk8awP4ZJeVozsJH7ATLxs", 503)
    ]:
        status, headers, data = request(path)
        assert status == expected, (path, status)
        assert headers["Cache-Control"] == "no-store"
        if path == "/":
            assert b"Weekbook" in data and b"Save snapshot" in data
        elif path == "/api/health":
            assert not json.loads(data)["coingecko_key_configured"]
        elif path == "/api/demo":
            assert json.loads(data)["demo"] and json.loads(data)["tools_called"] == []
        elif path == "/api/demo.csv":
            assert data.count(b"synthetic,") == 12
        else:
            assert json.loads(data)["error"]
        print(status, path.split("?")[0], len(data), "bytes")


def phase_two(read, send):
    import app
    import quotes
    from test_snapshots import synthetic_report, WEEK
    from test_quotes import BODY
    home = read("/")[2]
    assert b'#draft?mint=' in home and b'&amount_atomic=' in home and b'Share current story' in home
    assert b'/api/quote' in read("/llms.txt")[2]
    assert "post" in json.loads(read("/api/openapi.json")[2])["paths"]["/api/cleanup-plan"]
    assert read("/static/share.png")[2] == (app.ROOT / "static/share.png").read_bytes()
    report = synthetic_report()
    ref = {"address": report["address"], "snapshot_sha256": report["snapshot_sha256"]}
    with patch("app.week", return_value=report), patch("quotes.read_once", return_value=(200, BODY)) as upstream:
        assert read(WEEK)[0] == 200
        records = read("/api/week.csv?address="+ref["address"])[2]
        status, plan = send("/api/cleanup-plan", ref)
        assert status == 200 and plan["rows"][0]["group"] == "quotable"
        assert plan["dry_run"]["trade_authorized"] is False
        assert plan["rows"][0]["risk_gate"] == "blocked"
        assert b"export-plan" in home and b"dry_run" in home
        status, meta = send("/api/snapshots", ref)
        assert status == 200
        app.CACHE.clear()
        key = {"snapshot_id":meta["id"]}
        saved = "/api/snapshots/"+meta["id"]
        assert read(saved+".csv")[2] == records
        assert json.loads(read(saved)[2])["snapshot"]["id"] == key["snapshot_id"]
        assert send("/api/cleanup-plan",key) == (200,plan)
        upstream.assert_not_called()
        status, quote = send("/api/quote", {**key, "mint":plan["rows"][0]["mint"]})
        assert status == 200 and quote["output_usdc"] == "12.340056"
        upstream.assert_called_once()
        assert upstream.call_args.args[0].startswith(quotes.DEFAULT_URL+"?")
    print("PASS · injected rolling report, same CSV, saved snapshot, plan, one injected Jupiter indication")


def exercise(in_process):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import app
    from test_records_csv import get
    with tempfile.TemporaryDirectory(dir=app.ROOT) as folder:
        app.STORE = app.Store(Path(folder) / "empty.sqlite3")
        if in_process:
            print("In-process HTTP handler only")
            from test_snapshots import post
            check(get)
            phase_two(get, post)
            return
        with ThreadingHTTPServer(("127.0.0.1", 0), app.H) as server:
            print("Local HTTP listener", server.server_address)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def read(path, body=None):
                conn = HTTPConnection(*server.server_address, timeout=4)
                try:
                    if body is None:
                        conn.request("GET", path)
                    else:
                        conn.request("POST", path, json.dumps(body), {"Content-Type":"application/json"})
                    response = conn.getresponse()
                    return response.status, response.headers, response.read()
                finally:
                    conn.close()

            def send(path, body):
                status, _, data = read(path, body)
                return status, json.loads(data)

            try:
                check(read)
                phase_two(read, send)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--in-process", action="store_true")
    args = parser.parse_args()
    # Import the application in a fresh, empty environment.
    command = [sys.executable, "-B", "-c",
               "from smoke_local import exercise; exercise(" + str(args.in_process) + ")"]
    sys.exit(subprocess.call(command, cwd=Path(__file__).resolve().parent, env={}))
