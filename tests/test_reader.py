import unittest
from datetime import datetime, timezone
from email.message import Message
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from xml.etree.ElementTree import ParseError

from src.__main__ import watch
from src.feed import Reader, parse

FIXTURES = Path(__file__).parent / "fixtures"
RSS = (FIXTURES / "news.xml").read_bytes()
WORDPRESS = (FIXTURES / "wordpress.xml").read_bytes()
URL = "https://www.onallbands.com/feed/"


def response(body, **headers):
    result = BytesIO(body)
    result.url = URL
    result.headers = Message()
    for name, value in headers.items():
        result.headers[name] = value
    return result


class FeedTests(unittest.TestCase):
    def test_wordpress_metadata(self):
        entry, = parse(WORDPRESS, URL)[1]
        self.assertEqual(entry.entry_id, "https://www.onallbands.com/?p=16962")
        self.assertTrue(entry.article_url.endswith("/youth-insights-how-to-handle-amateur-radio-burnout/"))
        self.assertIn("Insights—How", entry.title)
        self.assertEqual(entry.author, "Katie Campbell, KE8LQR")
        self.assertEqual(entry.categories, ("HAM Radio 101", "Youth"))
        self.assertEqual(entry.published_at, datetime(2026, 12, 29, 15, 3, 8, tzinfo=timezone.utc))
        self.assertEqual(entry.description, "<p>Taking a break &#8230;</p>")
        self.assertEqual(entry.content, "<p>Taking a break can help.</p>")

    def test_missing_metadata(self):
        entry, = parse(RSS, URL)[1]
        self.assertEqual(entry.entry_id, "42")
        self.assertIsNone(entry.published_at)
        self.assertEqual(entry.categories, ())
        self.assertEqual((entry.author, entry.description, entry.content), ("", "", ""))

    def test_bad_date_keeps_article(self):
        body = WORDPRESS.replace(b"29 Dec", b"99 Dec")
        self.assertIsNone(parse(body, URL)[1][0].published_at)

    def test_deduplicates_by_guid_even_after_url_change(self):
        entries = parse(WORDPRESS, URL)[1]
        reader = Reader(URL)
        self.assertEqual(reader.unseen(entries * 2), entries)
        changed = WORDPRESS.replace(b"youth-insights", b"updated")
        self.assertEqual(reader.unseen(parse(changed, URL)[1]), [])

    def test_atom_missing_title_id_and_link(self):
        body = b"""<feed xmlns="http://www.w3.org/2005/Atom">
        <entry/><entry><link href="/story"/><category term="News"/>
        <published>2026-12-29T10:00:00-05:00</published>
        <author><name>Writer</name></author></entry></feed>"""
        entry, = parse(body, URL)[1]
        self.assertEqual(entry.entry_id, "https://www.onallbands.com/story")
        self.assertEqual(entry.title, "")
        self.assertEqual(entry.categories, ("News",))
        self.assertEqual(entry.author, "Writer")
        self.assertEqual(entry.published_at.hour, 15)

    def test_rejects_malformed_or_unexpected_feed(self):
        for body in (b"<rss>", b"<html/>", b"<!DOCTYPE rss><rss/>"):
            with self.assertRaises((ParseError, ValueError)):
                parse(body, URL)

    @patch("src.feed.urlopen")
    def test_conditional_fetch_and_changed_feed(self, fetch):
        modified = "Tue, 29 Dec 2026 15:03:08 GMT"
        headers = {"ETag": '"v1"', "Last-Modified": modified}
        fetch.side_effect = [
            response(WORDPRESS, **headers),
            HTTPError(URL, 304, "", {}, None),
            response(RSS, ETag='"v2"'),
        ]
        reader = Reader(URL)
        self.assertEqual(len(reader.fetch()), 1)
        self.assertEqual(reader.fetch(), [])
        self.assertEqual(reader.fetch()[0].entry_id, "42")
        for call in fetch.call_args_list[1:]:
            request = call.args[0]
            self.assertEqual(request.get_header("If-none-match"), '"v1"')
            self.assertEqual(request.get_header("If-modified-since"), modified)
        self.assertEqual(reader.validators, {"If-None-Match": '"v2"'})

    @patch("src.feed.urlopen")
    def test_malformed_update_preserves_validators(self, fetch):
        fetch.side_effect = [response(RSS, ETag='"good"'), response(b"<rss>", ETag='"bad"')]
        reader = Reader(URL)
        reader.fetch()
        with self.assertRaises(ParseError):
            reader.fetch()
        self.assertEqual(reader.validators, {"If-None-Match": '"good"'})

    @patch("src.__main__.sleep", side_effect=KeyboardInterrupt)
    def test_watch_polls_immediately_then_waits_half_an_hour(self, sleep):
        reader = Mock()
        reader.fetch.return_value = []
        with self.assertRaises(KeyboardInterrupt):
            watch(reader)
        reader.fetch.assert_called_once()
        sleep.assert_called_once_with(1800)
