"""Render local post previews. No authentication or publishing."""

import unicodedata
from dataclasses import dataclass

from .feed import Entry
from .posts import PostDraft, PostFormatter, Preview, prepare_post


def graphemes(text):
    if not hasattr(unicodedata, "iter_graphemes"):
        raise ValueError("Post previews require Python 3.15 or newer")
    return unicodedata.iter_graphemes(text)


def shorten(text, count, byte_limit):
    if count < 1 or byte_limit < len("…".encode()):
        raise ValueError("Link leaves too little room for a headline. Use card mode.")
    parts = []
    used = 0
    for segment in graphemes(text):
        part = str(segment)
        size = len(part.encode())
        if len(parts) == count or used + size > byte_limit:
            while parts and (len(parts) >= count or used + 3 > byte_limit):
                used -= len(parts.pop().encode())
            return "".join(parts).rstrip() + "…"
        parts.append(part)
        used += size
    return text


def hashtags(categories):
    seen = set()
    for category in categories:
        tag = "".join(c for c in category if c.isalnum() or c == "_")
        if tag and not tag.isdecimal() and tag.casefold() not in seen:
            seen.add(tag.casefold())
            yield "#" + tag


@dataclass(frozen=True)
class BlueskyFormatter(PostFormatter):
    inline_link: bool = False
    include_author: bool = False
    include_tags: bool = False

    def format(self, draft: PostDraft) -> Preview:
        # Always reserve the complete inline URL before budgeting optional lines.
        suffix = "\n\n" + draft.url if self.inline_link else ""
        count = 300 - sum(1 for _ in graphemes(suffix))
        byte_limit = 3000 - len(suffix.encode())
        text = shorten(draft.title, count, byte_limit)
        if self.include_author and draft.author:
            candidate = f"{text}\nBy {draft.author}"
            if shorten(candidate, count, byte_limit) == candidate:
                text = candidate
        if self.include_tags:
            separator = "\n"
            for tag in hashtags(draft.categories):
                candidate = text + separator + tag
                if shorten(candidate, count, byte_limit) == candidate:
                    text = candidate
                    separator = " "
        if self.inline_link:
            return Preview(text + suffix, draft.url, "", "")
        return Preview(
            text=text,
            url=draft.url,
            description=shorten(draft.description, 300, 3000),
            thumbnail=draft.thumbnail,
            card_title=shorten(draft.title, 300, 3000),
        )


def format_post(entry: Entry, formatter: PostFormatter = BlueskyFormatter()) -> Preview:
    return formatter.format(prepare_post(entry))
