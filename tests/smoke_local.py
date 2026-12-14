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


def exercise(in_process):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import app
    from test_records_csv import get
    with tempfile.TemporaryDirectory(dir=app.ROOT) as folder:
        app.STORE = app.Store(Path(folder) / "empty.sqlite3")
        if in_process:
            print("In-process HTTP handler only")
            check(get)
            return
        with ThreadingHTTPServer(("127.0.0.1", 0), app.H) as server:
            print("Local HTTP listener", server.server_address)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def read(path):
                conn = HTTPConnection(*server.server_address, timeout=4)
                try:
                    conn.request("GET", path)
                    response = conn.getresponse()
                    return response.status, response.headers, response.read()
                finally:
                    conn.close()

            try:
                check(read)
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
