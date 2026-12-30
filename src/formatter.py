"""Build local post and link-card previews without fetching external resources."""

import unicodedata
from dataclasses import dataclass
from html.parser import HTMLParser

from .feed import Entry, web_url


class ArticleHTML(HTMLParser):
    def __init__(self, base):
        super().__init__()
        self.base = base
        self.parts = []
        self.image = ""
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        if self.hidden:
            return
        if tag in ("script", "style"):
            self.hidden = tag
        elif tag in ("p", "br", "div", "li", "h1", "h2", "h3"):
            self.parts.append(" ")
        elif tag == "img" and not self.image:
            values = dict(attrs)
            src = values.get("src") or ""
            dimensions = {values.get("width"), values.get("height")}
            if dimensions.intersection({"0", "1"}) or "track-rss-story-loaded" in src:
                return
            try:
                self.image = web_url(self.base, src.strip())
            except ValueError:
                pass

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None
        elif not self.hidden and tag in ("p", "div", "li", "h1", "h2", "h3"):
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def text(self):
        return " ".join("".join(self.parts).split())


@dataclass(frozen=True)
class Preview:
    text: str
    url: str
    description: str
    thumbnail: str


def shorten(text, count=300, byte_limit=3000):
    # Keep complete grapheme clusters, including emoji joined with ZWJ.
    if not hasattr(unicodedata, "iter_graphemes"):
        raise ValueError("Post previews require Python 3.15 or newer")
    parts = []
    used = 0
    for segment in unicodedata.iter_graphemes(text):
        part = str(segment)
        used += len(part.encode())
        if len(parts) == count or used > byte_limit:
            while parts and (len(parts) >= count or len("".join(parts).encode()) + 3 > byte_limit):
                parts.pop()
            return "".join(parts).rstrip() + "…"
        parts.append(part)
    return text


def format_post(entry: Entry) -> Preview:
    excerpt = ArticleHTML(entry.article_url)
    excerpt.feed(entry.description)
    excerpt.close()
    article = ArticleHTML(entry.article_url)
    article.feed(entry.content)
    article.close()
    description = excerpt.text() or article.text()
    title = entry.title.strip() or description or "New article"
    return Preview(
        text=shorten(title),
        url=entry.article_url,
        description=shorten(description),
        thumbnail=article.image or excerpt.image,
    )
