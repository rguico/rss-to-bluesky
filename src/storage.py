"""Persistent state for a feed and its articles."""

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from .feed import Entry


@dataclass(frozen=True)
class Update:
    initialized: bool
    added: list[Entry]


class FeedStore(Protocol):
    def validators(self, source: str) -> dict[str, str]: ...

    def record(self, source: str, validators: dict[str, str], entries: list[Entry]) -> Update: ...

    def pending(self, source: str) -> list[Entry]: ...

    def mark_published(self, source: str, entry_id: str, bluesky_uri: str) -> None: ...


class SQLiteStore(FeedStore):
    def __init__(self, path, *, read_only=False):
        if read_only:
            self.db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
            return
        self.db = sqlite3.connect(path)
        try:
            self.db.executescript("""
                PRAGMA foreign_keys = ON;
                CREATE TABLE IF NOT EXISTS feeds (
                    source TEXT PRIMARY KEY,
                    etag TEXT,
                    last_modified TEXT
                );
                CREATE TABLE IF NOT EXISTS deliveries (
                    destination TEXT NOT NULL,
                    entry_id TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    record_key TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    uri TEXT,
                    PRIMARY KEY (destination, entry_id)
                );
                CREATE TABLE IF NOT EXISTS articles (
                    source TEXT NOT NULL REFERENCES feeds(source),
                    entry_id TEXT NOT NULL,
                    published_at TEXT,
                    status TEXT NOT NULL CHECK(status IN ('skipped', 'pending', 'published')),
                    bluesky_uri TEXT,
                    payload TEXT NOT NULL,
                    PRIMARY KEY (source, entry_id),
                    CHECK ((status = 'published') = (bluesky_uri IS NOT NULL))
                );
            """)
        except sqlite3.Error:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def validators(self, source):
        row = self.db.execute(
            "SELECT etag, last_modified FROM feeds WHERE source = ?", (source,)
        ).fetchone()
        keys = ("If-None-Match", "If-Modified-Since")
        return {key: value for key, value in zip(keys, row or ()) if value}

    def record(self, source, validators, entries):
        # Lock before checking initialization. Never advance validators without the articles.
        added = []
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            first = self.db.execute(
                "INSERT INTO feeds(source) VALUES (?) ON CONFLICT(source) DO NOTHING",
                (source,),
            ).rowcount == 1
            self.db.execute(
                "UPDATE feeds SET etag = ?, last_modified = ? WHERE source = ?",
                (validators.get("If-None-Match"), validators.get("If-Modified-Since"), source),
            )
            for entry in entries:
                date = entry.published_at.isoformat() if entry.published_at else None
                payload = asdict(entry)
                payload["published_at"] = date
                result = self.db.execute(
                    """INSERT INTO articles(source, entry_id, published_at, status, payload)
                       VALUES (?, ?, ?, ?, ?) ON CONFLICT(source, entry_id) DO NOTHING""",
                    (source, entry.entry_id, date, "skipped" if first else "pending",
                     json.dumps(payload, ensure_ascii=False)),
                )
                if result.rowcount:
                    added.append(entry)
        return Update(first, added)

    def pending(self, source):
        rows = self.db.execute(
            """SELECT payload FROM articles WHERE source = ? AND status = 'pending'
               ORDER BY published_at NULLS LAST, entry_id""",
            (source,),
        )
        return [self._decode(payload) for (payload,) in rows]

    @staticmethod
    def _decode(payload):
        fields = json.loads(payload)
        fields["categories"] = tuple(fields["categories"])
        if fields["published_at"]:
            fields["published_at"] = datetime.fromisoformat(fields["published_at"])
        return Entry(**fields)

    def oldest(self, source, offset=0):
        # Published articles keep their positions so repeating an offset cannot advance the queue.
        if not 0 <= offset <= 2**63 - 1:
            raise ValueError("Expected a nonnegative SQLite offset.")
        row = self.db.execute(
            """SELECT payload, bluesky_uri FROM articles
               WHERE source = ? AND published_at IS NOT NULL
               ORDER BY published_at, entry_id LIMIT 1 OFFSET ?""",
            (source, offset),
        ).fetchone()
        if not row and offset:
            raise ValueError(f"No dated article at offset {offset} for this source.")
        if not row:
            raise ValueError("No dated articles for this source. Sync the feed first.")
        return self._decode(row[0]), row[1]

    def delivery_uri(self, destination, entry_id):
        row = self.db.execute(
            "SELECT uri FROM deliveries WHERE destination = ? AND entry_id = ?",
            (destination, entry_id),
        ).fetchone()
        return row[0] if row else None

    def reserve_delivery(self, destination, entry_id, account_id, key, record):
        # Commit the exact post and key before sending. Retries must reuse them.
        with self.db:
            inserted = self.db.execute(
                """INSERT INTO deliveries(destination, entry_id, account_id, record_key, record_json)
                   VALUES (?, ?, ?, ?, ?) ON CONFLICT(destination, entry_id) DO NOTHING""",
                (destination, entry_id, account_id, key, json.dumps(record)),
            ).rowcount
            saved_id, saved_key, payload = self.db.execute(
                "SELECT account_id, record_key, record_json FROM deliveries WHERE destination = ? AND entry_id = ?",
                (destination, entry_id),
            ).fetchone()
            if saved_id != account_id:
                raise ValueError("Destination account changed")
            return saved_key, json.loads(payload), not inserted

    def save_delivery_record(self, destination, entry_id, key, record):
        # Persist the uploaded blob reference before creating the public record.
        with self.db:
            updated = self.db.execute(
                """UPDATE deliveries SET record_json = ?
                   WHERE destination = ? AND entry_id = ? AND record_key = ? AND uri IS NULL""",
                (json.dumps(record), destination, entry_id, key),
            )
            if updated.rowcount != 1:
                raise ValueError("Delivery is no longer pending")

    def finish_delivery(self, destination, source, entry_id, uri):
        with self.db:
            self.db.execute(
                "UPDATE deliveries SET uri = ? WHERE destination = ? AND entry_id = ?",
                (uri, destination, entry_id),
            )
            self.db.execute(
                "UPDATE articles SET status = 'published', bluesky_uri = ? WHERE source = ? AND entry_id = ?",
                (uri, source, entry_id),
            )

    def mark_published(self, source, entry_id, bluesky_uri):
        if not bluesky_uri.strip():
            raise ValueError("Missing Bluesky URI")
        with self.db:
            result = self.db.execute(
                """UPDATE articles SET status = 'published', bluesky_uri = ?
                   WHERE source = ? AND entry_id = ? AND status = 'pending'""",
                (bluesky_uri, source, entry_id),
            )
            if not result.rowcount:
                raise ValueError("Article is not pending")
