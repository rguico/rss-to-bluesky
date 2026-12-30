"""Preview or publish one dated OnAllBands article, counting from the oldest, in local SQLite."""

import argparse
import getpass
import os
import sqlite3
import sys
from contextlib import closing
from http.client import HTTPException
from pathlib import Path
from textwrap import fill
from urllib.parse import urlsplit

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.bluesky import PublishError, publish
from src.formatter import format_post
from src.thumbnail import eligible
from src.storage import SQLiteStore
from src.sync import Sync

HANDLE = "onallbandsmirror.bsky.social"


def password():
    value = os.environ.get("BSKY_APP_PASSWORD")
    if not value and sys.stdin.isatty():
        value = getpass.getpass(f"App password for @{HANDLE}: ")
    if not value:
        raise PublishError("Set BSKY_APP_PASSWORD or run interactively with an app password.")
    return value.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", default="pages/wordpress.rss")
    parser.add_argument("--db", type=Path, default=Path("demo.sqlite3"))
    parser.add_argument(
        "--oldest-offset", type=int, default=0,
        help="Position among all dated articles, including published ones (0 = oldest, 1 = next-oldest)",
    )
    parser.add_argument("--publish", action="store_true", help="Publish the selected article publicly")
    args = parser.parse_args()
    try:
        if not args.db.is_file():
            raise ValueError("Missing database. Sync the feed first.")
        with closing(SQLiteStore(args.db, read_only=not args.publish)) as store:
            source = Sync(args.source, store).source
            entry, uri = store.oldest(source, offset=args.oldest_offset)
            url = urlsplit(entry.article_url)
            if url.scheme != "https" or url.netloc != "www.onallbands.com":
                raise ValueError("Expected an OnAllBands HTTPS article")
            print(f"@{HANDLE} | {entry.published_at.isoformat()}")
            post = format_post(entry)
            print(fill(post.text, 120))
            print(post.url)
            print(fill(post.description, 120))
            if post.thumbnail and eligible(post.thumbnail):
                print(fill(f"Thumbnail candidate: {post.thumbnail}", 120))
            if uri:
                print(f"Already published: {uri}")
                return
            if not args.publish:
                print("Preview only. Use --publish to post this article.")
                return
            uri = publish(store, source, entry, HANDLE, password)
            print(f"https://bsky.app/profile/{HANDLE}/post/{uri.rsplit('/', 1)[1]}")
    except (PublishError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")
    except (HTTPException, OSError, KeyError, TypeError, AttributeError, UnicodeError):
        parser.exit(1, "Bluesky request failed. Retry with the same database to reconcile delivery.\n")


if __name__ == "__main__":
    main()
