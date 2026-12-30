"""Read RSS 2.0 and Atom feeds without publishing anything."""

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

LIMIT = 4 * 1024 * 1024


@dataclass(frozen=True)
class Entry:
    entry_id: str
    title: str
    article_url: str
    author: str = ""
    categories: tuple[str, ...] = ()
    published_at: datetime | None = None
    description: str = ""
    content: str = ""


def web_url(base, value):
    if not value:
        return ""
    url = urljoin(base, value.strip())
    parts = urlsplit(url)
    return url if parts.scheme in ("http", "https") and parts.hostname else ""


def publication_date(value, atom):
    if not value:
        return None
    try:
        date = datetime.fromisoformat(value) if atom else parsedate_to_datetime(value)
        return date.astimezone(timezone.utc) if date.tzinfo else None
    except (ValueError, OverflowError):
        return None


def make_entry(item, atom, url):
    def field(name):
        return item.findtext("{*}" + name, "").strip()

    title = item.find("{*}title")
    categories = []
    for node in item.findall("{*}category"):
        category = (node.get("term") or node.text or "").strip()
        if category:
            categories.append(category)
    if atom:
        author = item.findtext("{*}author/{*}name", "").strip()
    else:
        author = field("creator") or field("author")
    return Entry(
        entry_id=field("id" if atom else "guid") or url,
        title=" ".join("".join(title.itertext()).split()) if title is not None else "",
        article_url=url,
        author=author,
        categories=tuple(categories),
        published_at=publication_date(field("published" if atom else "pubDate"), atom),
        description=field("summary" if atom else "description"),
        content=field("content" if atom else "encoded"),
    )


def parse(data, base):
    if len(data) > LIMIT or b"<!DOCTYPE" in data.replace(b"\x00", b""):
        raise ValueError("Oversized feed or unsupported DTD")
    root = ET.fromstring(data)
    atom = root.tag.split("}")[-1] == "feed"
    channel = root if atom else root.find("{*}channel")
    if channel is None or not atom and root.tag.split("}")[-1] != "rss":
        raise ValueError("Expected RSS or Atom")
    entries = []
    for item in channel.findall("{*}entry" if atom else "{*}item"):
        for link in item.findall("{*}link"):
            if link.get("rel", "alternate") == "alternate":
                url = web_url(base, link.get("href") or link.text)
                if url:
                    entries.append(make_entry(item, atom, url))
                    break
    return channel, entries


class Reader:
    def __init__(self, url):
        self.url = url
        self.validators = {}
        self.seen = set()

    def unseen(self, entries):
        result = []
        for entry in entries:
            if entry.entry_id not in self.seen:
                self.seen.add(entry.entry_id)
                result.append(entry)
        return result

    def fetch(self):
        self.not_modified = False
        try:
            response = urlopen(Request(self.url, headers=self.validators), timeout=15)
        except HTTPError as error:
            if error.code != 304:
                raise
            self.not_modified = True
            error.close()
            return []
        with response:
            _, entries = parse(response.read(LIMIT + 1), response.url)
            self.validators = {
                request: response.headers[key]
                for key, request in (("ETag", "If-None-Match"),
                                     ("Last-Modified", "If-Modified-Since"))
                if key in response.headers
            }
            return self.unseen(entries)
