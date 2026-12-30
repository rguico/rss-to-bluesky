import unicodedata
import unittest

from src.feed import Entry
from src.formatter import BlueskyFormatter, format_post
from src.posts import Preview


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

    def test_inline_link_survives_truncation(self):
        entry = Entry("id", "é" * 320, "https://example.org/link")
        post = format_post(entry, BlueskyFormatter(inline_link=True))
        self.assertEqual(len(list(unicodedata.iter_graphemes(post.text))), 300)
        self.assertTrue(post.text.endswith("…\n\n" + entry.article_url))
        self.assertEqual((post.card_title, post.description, post.thumbnail), ("", "", ""))

    def test_inline_link_respects_byte_limit_with_joined_emoji(self):
        entry = Entry("id", "👩‍💻" * 320, "https://example.org/link")
        post = format_post(entry, BlueskyFormatter(inline_link=True))
        self.assertLessEqual(len(post.text.encode()), 3000)
        self.assertGreater(len(post.text.encode()) + len("👩‍💻".encode()), 3000)
        self.assertTrue(post.text.endswith("👩‍💻…\n\n" + entry.article_url))

    def test_oversized_link_fails_without_cutting_url(self):
        entry = Entry("id", "Title", "https://example.org/" + "x" * 300)
        with self.assertRaisesRegex(ValueError, "card mode"):
            format_post(entry, BlueskyFormatter(inline_link=True))
        self.assertEqual(format_post(entry).url, entry.article_url)

    def test_optional_metadata_preserves_headline(self):
        entry = Entry("id", "News", "https://example.org", author="Ada",
                      categories=("Ham Radio", "ham-radio", "123", "Youth"))
        post = format_post(entry, BlueskyFormatter(include_author=True, include_tags=True))
        self.assertEqual(post.text, "News\nBy Ada\n#HamRadio #Youth")
        self.assertEqual(post.card_title, "News")
        self.assertEqual(format_post(entry).text, "News")
        long = Entry("id", "A" * 299, entry.article_url, author="Ada", categories=("Youth",))
        formatter = BlueskyFormatter(include_author=True, include_tags=True)
        self.assertEqual(format_post(long, formatter).text, long.title)


class DraftTests(unittest.TestCase):
    def test_custom_formatter_receives_untruncated_draft(self):
        class PlainText:
            def format(self, draft):
                return Preview(draft.title, draft.url, draft.description, draft.thumbnail)

        entry = Entry("id", "A" * 400, "https://example.org", description="<p>Hello &amp; goodbye</p>")
        post = format_post(entry, PlainText())
        self.assertEqual(post.text, entry.title)
        self.assertEqual(post.description, "Hello & goodbye")
