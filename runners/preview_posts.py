"""Preview all entries in local XML or pending entries from a SQLite feed."""

import argparse
import json
from dataclasses import asdict
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from textwrap import fill
from xml.etree.ElementTree import ParseError

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.feed import LIMIT, parse
from src.formatter import BlueskyFormatter, format_post
from src.storage import SQLiteStore
from src.sync import Sync


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Local file or original feed identifier when using --db")
    parser.add_argument("--db", type=Path, help="Only show pending articles in this existing database")
    parser.add_argument("--inline-link", action="store_true", help="Put the article URL in the post instead of a card")
    parser.add_argument("--author", action="store_true", help="Include the byline when it fits")
    parser.add_argument("--tags", action="store_true", help="Generate hashtags from categories")
    parser.add_argument("--json", action="store_true", help="Print exact preview fields as a JSON array")
    args = parser.parse_args()
    formatter = BlueskyFormatter(
        inline_link=args.inline_link, include_author=args.author, include_tags=args.tags
    )
    try:
        if args.db:
            with closing(SQLiteStore(args.db, read_only=True)) as store:
                entries = store.pending(Sync(args.source, store).source)
        else:
            with Path(args.source).open("rb") as stream:
                _, entries = parse(stream.read(LIMIT + 1), "")
        if args.json:
            print(json.dumps([asdict(format_post(entry, formatter)) for entry in entries], ensure_ascii=False, indent=2))
            return
        if not entries:
            print("No articles to preview.")
        for entry in entries:
            post = format_post(entry, formatter)
            for line in post.text.splitlines():
                print(fill(line, width=120))
            if post.card_title:
                print(fill(f"Card title: {post.card_title}", width=120))
                print(fill(f"Card URL: {post.url}", width=120))
            if post.description:
                print(fill(f"Description: {post.description}", width=120))
            if post.thumbnail:
                print(fill(f"Thumbnail: {post.thumbnail}", width=120))
            print()
    except (OSError, ValueError, LookupError, ParseError, sqlite3.Error) as error:
        parser.exit(1, f"Cannot preview posts: {error}\n")


if __name__ == "__main__":
    main()
