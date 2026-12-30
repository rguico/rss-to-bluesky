"""Inspect feed validators and article history without modifying the database."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path
from textwrap import fill


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    try:
        with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            feeds = db.execute("SELECT source, etag, last_modified FROM feeds ORDER BY source").fetchall()
            if not feeds:
                print("No initialized feeds.")
            for source, etag, modified in feeds:
                print(fill(f"Feed: {source}", width=120))
                print(fill(f"ETag: {etag or '-'}   Last modified: {modified or '-'}", width=120))
                rows = db.execute(
                    """SELECT status, published_at, entry_id, json_extract(payload, '$.title'), bluesky_uri
                       FROM articles WHERE source = ? ORDER BY published_at DESC, entry_id""",
                    (source,),
                )
                for status, date, guid, title, uri in rows:
                    print(fill(f"[{status}] {date or '-'} {title or '(untitled)'}", width=120))
                    print(fill(f"  ID: {guid}", width=120))
                    if uri:
                        print(fill(f"  Bluesky: {uri}", width=120))
    except (sqlite3.Error, OSError) as error:
        parser.exit(1, f"Cannot inspect {args.database}: {error}\n")


if __name__ == "__main__":
    main()
