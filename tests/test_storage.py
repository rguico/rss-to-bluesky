import sqlite3
import unittest
from contextlib import closing, redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from xml.etree.ElementTree import ParseError

from src.feed import Entry
from src.storage import SQLiteStore
from src.sync import Sync

URL = "https://www.onallbands.com/feed/"
XML = (Path(__file__).parent / "fixtures/wordpress.xml").read_bytes()
ENTRY = Entry("42", "Title", "https://example.org/item")
VALIDATORS = {"If-None-Match": '"v1"', "If-Modified-Since": "Tue, 29 Dec 2026 15:03:08 GMT"}


class StorageTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "state.sqlite3"
        self.feed = self.path.with_name("feed.xml")
        self.feed.write_bytes(XML)

    def sync(self, source=None):
        with closing(SQLiteStore(self.path)) as store, redirect_stdout(StringIO()):
            return Sync(source or str(self.feed), store).fetch()

    def test_restart_skips_history_and_detects_new_guid_once(self):
        self.assertEqual(self.sync(), [])
        self.feed.write_bytes(XML.replace(b"16962", b"20000"))
        self.assertEqual(len(self.sync()), 1)
        self.assertEqual(self.sync(), [])
        with closing(SQLiteStore(self.path)) as store:
            rows = store.db.execute(
                "SELECT status, published_at FROM articles ORDER BY entry_id"
            ).fetchall()
            date = "2026-12-29T15:03:08+00:00"
            self.assertEqual(rows, [("skipped", date), ("pending", date)])

    def test_failed_parse_does_not_initialize(self):
        self.feed.write_bytes(b"<rss>")
        with self.assertRaises(ParseError):
            self.sync()
        self.feed.write_bytes(XML)
        self.assertEqual(self.sync(), [])

    def test_ids_are_scoped_to_the_feed(self):
        with closing(SQLiteStore(self.path)) as store:
            store.record(URL, {}, [])
            self.assertEqual(store.record(URL, {}, [ENTRY, ENTRY]).added, [ENTRY])
            other = store.record("other", {}, [ENTRY])
            self.assertTrue(other.initialized)
            self.assertEqual(other.added, [ENTRY])

    def test_published_uri_survives_duplicate_and_restart(self):
        with closing(SQLiteStore(self.path)) as store:
            store.record(URL, {}, [])
            store.record(URL, {}, [ENTRY])
            store.mark_published(URL, "42", "at://example/post/42")
        with closing(SQLiteStore(self.path)) as store:
            self.assertEqual(store.record(URL, {}, [ENTRY]).added, [])
            with self.assertRaises(ValueError):
                store.mark_published(URL, "42", "at://example/post/43")
            self.assertEqual(store.pending(URL), [])
            row = store.db.execute("SELECT status, bluesky_uri FROM articles").fetchone()
            self.assertEqual(row, ("published", "at://example/post/42"))

    def test_write_failure_rolls_back_validators_and_articles(self):
        with closing(SQLiteStore(self.path)) as store:
            store.record(URL, VALIDATORS, [])
            store.db.execute("""CREATE TRIGGER fail BEFORE INSERT ON articles
                WHEN NEW.entry_id = 'bad' BEGIN SELECT RAISE(ABORT, 'failure'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                store.record(URL, {}, [ENTRY, Entry("bad", "Bad", URL)])
            self.assertEqual(store.validators(URL), VALIDATORS)
            self.assertEqual(store.record(URL, {}, [ENTRY]).added, [ENTRY])
            self.assertEqual(store.validators(URL), {})

    @patch("src.feed.urlopen")
    def test_restart_sends_validators_and_preserves_pending_on_304(self, fetch):
        response = BytesIO(XML)
        response.url = URL
        response.headers = {"ETag": '"v1"', "Last-Modified": VALIDATORS["If-Modified-Since"]}
        fetch.side_effect = [response, HTTPError(URL, 304, "", {}, None)]
        with closing(SQLiteStore(self.path)) as store:
            store.record(URL, {}, [])
        added = self.sync(URL)
        self.assertEqual(len(added), 1)
        self.assertEqual(self.sync(URL), [])
        self.assertEqual(fetch.call_args.args[0].headers,
                         {key.capitalize(): value for key, value in VALIDATORS.items()})
        with closing(SQLiteStore(self.path)) as store:
            self.assertEqual(store.validators(URL), VALIDATORS)
            self.assertEqual(store.pending(URL), added)
