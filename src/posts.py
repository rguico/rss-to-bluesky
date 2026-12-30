"""Prepare platform-independent article drafts without network or storage access."""

from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Protocol

from .feed import Entry, web_url


@dataclass(frozen=True)
class PostDraft:
    entry_id: str
    title: str
    url: str
    description: str
    thumbnail: str
    author: str
    categories: tuple[str, ...]


@dataclass(frozen=True)
class Preview:
    text: str
    url: str
    description: str
    thumbnail: str
    card_title: str = ""


class PostFormatter(Protocol):
    def format(self, draft: PostDraft) -> Preview: ...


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


def prepare_post(entry: Entry) -> PostDraft:
    excerpt = ArticleHTML(entry.article_url)
    excerpt.feed(entry.description)
    excerpt.close()
    article = ArticleHTML(entry.article_url)
    article.feed(entry.content)
    article.close()
    description = excerpt.text() or article.text()
    # WordPress appends a self-link and attribution after the actual excerpt.
    footer = f" The post {entry.title} appeared first on "
    if entry.title and footer in description:
        description = description.rsplit(footer, 1)[0].rstrip()
    title = entry.title.strip() or description or "New article"
    return PostDraft(
        entry_id=entry.entry_id,
        title=title,
        url=entry.article_url,
        description=description,
        thumbnail=article.image or excerpt.image,
        author=" ".join(entry.author.split()),
        categories=entry.categories,
    )
