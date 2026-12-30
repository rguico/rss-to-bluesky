import unicodedata
import unittest

from src.feed import Entry
from src.formatter import format_post


@unittest.skipUnless(hasattr(unicodedata, "iter_graphemes"), "Previews require Python 3.15")
class FormatterTests(unittest.TestCase):
    def preview(self, title="News", **kwargs):
        return format_post(Entry("1", title, "https://example.org/story", **kwargs))

    def test_preserves_graphemes_and_keeps_card_url_separate(self):
        emoji = "👩‍💻"
        post = self.preview("a" * 298 + emoji + "bc")
        self.assertEqual(post.text, "a" * 298 + emoji + "…")
        self.assertEqual(post.url, "https://example.org/story")
        self.assertEqual(self.preview("é" * 300).text, "é" * 300)

    def test_enforces_byte_limit(self):
        title = "a" + "\u0301" * 2000
        self.assertEqual(self.preview(title).text, "…")

    def test_html_cleanup_and_thumbnail_selection(self):
        post = self.preview(
            description="<p>Radio &amp; TV</p><script>hide()</script><p>Updates</p>",
            content='<img width="1" src="/pixel"><img src="javascript:void"><img src="/photo.jpg">',
        )
        self.assertEqual(post.description, "Radio & TV Updates")
        self.assertEqual(post.thumbnail, "https://example.org/photo.jpg")

    def test_fallbacks(self):
        self.assertEqual(self.preview("").text, "New article")
        self.assertEqual(self.preview("", content="<p>Hello</p>").text, "Hello")
