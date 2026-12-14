"""Immutable, opt-in Weekbook reports. No provider or browser dependencies."""
import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

TTL = 7 * 86400
MAX_ROWS = 500
MAX_ITEM_BYTES = 4 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
ID_PATTERN = r"[A-Za-z0-9_-]{22}"  # token_urlsafe(16)


class SnapshotError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def metadata(row):
    identifier, saved, expires = row

    def stamp(seconds):
        return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace("+00:00", "Z")

    return {"id": identifier, "saved_at": stamp(saved), "expires_at": stamp(expires)}


class Store:
    def __init__(self, path, clock=time.time):
        self.path = Path(path)
        self.clock = clock

    @contextmanager
    def transaction(self):
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
            except FileExistsError:
                pass
            with closing(sqlite3.connect(self.path, timeout=0.4)) as db, db:
                db.execute("PRAGMA secure_delete=ON")
                db.execute("BEGIN IMMEDIATE")
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version == 0:
                    db.execute("""CREATE TABLE snapshots (
                        id TEXT PRIMARY KEY NOT NULL,
                        fingerprint TEXT UNIQUE NOT NULL,
                        saved INTEGER NOT NULL, expires INTEGER NOT NULL,
                        report BLOB NOT NULL, records BLOB NOT NULL,
                        digest BLOB NOT NULL, CHECK (expires > saved)
                    )""")
                    db.execute("CREATE INDEX expiry ON snapshots(expires)")
                    db.execute("PRAGMA user_version=1")
                elif version != 1:
                    raise sqlite3.DatabaseError("Unsupported schema")
                now = int(self.clock())
                db.execute("DELETE FROM snapshots WHERE expires <= ?", (now,))
                yield db, now
        except (sqlite3.Error, OSError, ValueError) as exc:
            raise SnapshotError(503, "Snapshot storage is unavailable. Try again later. "
                                     "Rolling reports still work independently.") from exc

    def purge(self):
        if self.path.exists():
            with self.transaction() as (db, _):
                return db.execute("SELECT min(expires) FROM snapshots").fetchone()[0]

    def save(self, report, records):
        if any(report.get(flag) for flag in ("demo", "synthetic", "replay")):
            raise SnapshotError(400, "Synthetic examples and replays cannot be saved.")
        body = json.dumps(report, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
        size = len(body) + len(records)
        if size > MAX_ITEM_BYTES:
            raise SnapshotError(413, "This report is too large to save. Use the file exports.")
        fingerprint = report["snapshot_sha256"]
        digest = hashlib.sha256(body + records).digest()
        with self.transaction() as (db, now):
            old = db.execute("SELECT id, saved, expires, digest FROM snapshots WHERE fingerprint=?",
                             (fingerprint,)).fetchone()
            if old:
                if old[3] != digest:
                    raise SnapshotError(409, "Report contents changed. Reload the week before saving.")
                return metadata(old[:3])
            count, used = db.execute(
                "SELECT count(*), coalesce(sum(length(report)+length(records)),0) FROM snapshots"
            ).fetchone()
            if count >= MAX_ROWS or used + size > MAX_TOTAL_BYTES:
                raise SnapshotError(507, "Snapshot storage is full. Use the file exports.")
            identifier = secrets.token_urlsafe(16)
            db.execute("""INSERT INTO snapshots
                          (id, fingerprint, saved, expires, report, records, digest)
                          VALUES (?, ?, ?, ?, ?, ?, ?)""",
                       (identifier, fingerprint, now, now + TTL, body, records, digest))
            return metadata((identifier, now, now + TTL))

    def load(self, identifier):
        with self.transaction() as (db, _):
            row = db.execute("""SELECT id, saved, expires, report, records, digest
                                FROM snapshots WHERE id=?""", (identifier,)).fetchone()
        # Only signal a missing record after committing any expiry deletions.
        if not row:
            raise SnapshotError(404, "Snapshot not found or expired. No rolling week was loaded.")
        if hashlib.sha256(row[3] + row[4]).digest() != row[5]:
            raise SnapshotError(503, "Snapshot integrity check failed. No report or CSV was returned.")
        return metadata(row[:3]), json.loads(row[3]), row[4]
