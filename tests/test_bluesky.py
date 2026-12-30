import unittest
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import Mock, patch

from src.bluesky import COLLECTION, PublishError, publish
from src.feed import Entry
from src.storage import SQLiteStore

HANDLE = "example.bsky.social"
SESSION = {"handle": HANDLE, "did": "did:plc:example", "accessJwt": "test-token"}
SOURCE = "fixture"


@patch("src.bluesky.request")
class PublishTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "state.sqlite3"
        self.store = SQLiteStore(self.path)
        self.addCleanup(self.store.close)
        self.store.record(SOURCE, {}, [
            Entry("new", "New", "https://example.org/new", published_at=datetime(2026, 12, 20, tzinfo=timezone.utc)),
            Entry("unknown", "Unknown", "https://example.org/unknown"),
            Entry("old", "Old", "https://example.org/old", published_at=datetime(2026, 12, 14, tzinfo=timezone.utc),
                  description="<p>Summary.</p><p>The post Old appeared first on Blog.</p>"),
        ])
        self.entry, _ = self.store.oldest(SOURCE)
        self.password = Mock(return_value="test-only")

    def send(self):
        return publish(self.store, SOURCE, self.entry, HANDLE, self.password)

    def test_oldest_only_and_repeat_does_not_log_in(self, api):
        def respond(method, *, body, token=None):
            if method == "com.atproto.server.createSession":
                return SESSION
            self.assertEqual(method, "com.atproto.repo.createRecord")
            self.assertEqual(token, SESSION["accessJwt"])
            self.assertEqual(body["repo"], SESSION["did"])
            self.assertRegex(body["rkey"], "^[2-7a-z]{13}$")
            self.assertEqual(body["record"]["text"], "Old")
            card = body["record"]["embed"]["external"]
            self.assertEqual(card["description"], "Summary.")
            self.assertEqual(card["uri"], "https://example.org/old")
            return {"uri": f"at://{SESSION['did']}/{COLLECTION}/{body['rkey']}"}

        api.side_effect = respond
        uri = self.send()
        self.assertEqual(self.send(), uri)
        self.assertEqual(api.call_count, 2)
        self.assertEqual(self.store.oldest(SOURCE)[1], uri)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM articles WHERE status='skipped'").fetchone(), (2,))

    def test_wrong_account_cannot_post(self, api):
        api.return_value = {**SESSION, "handle": "other.bsky.social"}
        with self.assertRaises(PublishError):
            self.send()
        self.assertEqual(api.call_count, 1)

    def test_timeout_reconciles_saved_key_after_restart(self, api):
        api.side_effect = [SESSION, TimeoutError()]
        with self.assertRaises(TimeoutError):
            self.send()
        body = api.call_args.kwargs["body"]
        self.store.close()
        self.store = SQLiteStore(self.path)
        self.addCleanup(self.store.close)
        self.assertIsNone(self.store.oldest(SOURCE)[1])
        uri = f"at://{SESSION['did']}/{COLLECTION}/{body['rkey']}"
        api.side_effect = [SESSION, {"uri": uri, "value": body["record"]}]
        self.assertEqual(self.send(), uri)
        self.assertEqual(api.call_args.args[0], "com.atproto.repo.getRecord")

    def test_failed_create_reuses_original_record(self, api):
        api.side_effect = [SESSION, PublishError("rejected")]
        with self.assertRaises(PublishError):
            self.send()
        original = api.call_args.kwargs["body"]
        uri = f"at://{SESSION['did']}/{COLLECTION}/{original['rkey']}"
        api.side_effect = [SESSION, None, {"uri": uri}]
        self.assertEqual(self.send(), uri)
        self.assertEqual(api.call_args.kwargs["body"], original)

    def test_thumbnail_saved_before_post_and_reconciled_without_reupload(self, api):
        from dataclasses import replace

        self.entry = replace(self.entry, content='<img src="https://www.onallbands.com/wp-content/uploads/a.jpg">')
        blob = {"$type": "blob", "ref": {"$link": "example"}, "mimeType": "image/jpeg", "size": 3}
        api.side_effect = [SESSION, {"blob": blob}, TimeoutError()]
        with patch("src.bluesky.load_image", return_value=(b"jpg", "image/jpeg")) as image:
            with self.assertRaises(TimeoutError):
                self.send()
            upload = api.call_args_list[1]
            self.assertEqual(upload.args[0], "com.atproto.repo.uploadBlob")
            self.assertEqual(upload.kwargs["body"], b"jpg")
            self.assertEqual(upload.kwargs["mime"], "image/jpeg")
            body = api.call_args.kwargs["body"]
            self.assertEqual(body["record"]["embed"]["external"]["thumb"], blob)
            uri = f"at://{SESSION['did']}/{COLLECTION}/{body['rkey']}"
            api.side_effect = [SESSION, {"uri": uri, "value": body["record"]}]
            self.assertEqual(self.send(), uri)
            image.assert_called_once()

    def test_image_failure_keeps_link_card(self, api):
        from dataclasses import replace

        self.entry = replace(self.entry, content='<img src="https://www.onallbands.com/wp-content/uploads/a.png">')
        api.side_effect = [SESSION, PublishError("stop before post")]
        with patch("src.bluesky.load_image", side_effect=ValueError()), patch("sys.stderr"):
            with self.assertRaisesRegex(PublishError, "stop before post"):
                self.send()
        self.assertEqual(api.call_args.args[0], "com.atproto.repo.createRecord")
        self.assertNotIn("thumb", api.call_args.kwargs["body"]["record"]["embed"]["external"])

    def test_offset_counts_published_articles_and_ignores_undated_entries(self, api):
        self.store.finish_delivery("bluesky:" + HANDLE, SOURCE, "old", "at://example/old")
        self.entry, uri = self.store.oldest(SOURCE, offset=1)
        self.assertEqual(self.entry.entry_id, "new")
        self.assertIsNone(uri)
        with patch("src.bluesky.record_key", return_value="3n5tzp5nq5xcn"):
            expected = f"at://{SESSION['did']}/{COLLECTION}/3n5tzp5nq5xcn"
            api.side_effect = [SESSION, {"uri": expected}]
            self.assertEqual(self.send(), expected)
            self.assertEqual(self.store.oldest(SOURCE, 1)[1], expected)
            self.assertEqual(self.send(), expected)
        self.assertEqual(api.call_count, 2)
        self.assertEqual(self.store.oldest(SOURCE)[1], "at://example/old")

    def test_invalid_offsets_do_not_select_a_different_article(self, api):
        for offset in (-1, 2, 2**63):
            with self.assertRaises(ValueError):
                self.store.oldest(SOURCE, offset)
        api.assert_not_called()
