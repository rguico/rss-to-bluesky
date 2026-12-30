import argparse
import sqlite3
import sys
from contextlib import closing
from http.client import HTTPException
from pathlib import Path
from time import sleep
from xml.etree.ElementTree import ParseError

from .feed import LIMIT, Reader, parse, web_url

from .storage import SQLiteStore
from .sync import Sync

INTERVAL = 1800
ERRORS = (OSError, HTTPException, ValueError, ParseError, LookupError)


def preview(entries):
    for entry in entries:
        print(entry.title, entry.article_url, "", sep="\n", flush=True)


def watch(reader):
    while True:
        try:
            preview(reader.fetch())
        except ERRORS as error:
            print(f"Fetch failed: {type(error).__name__}", file=sys.stderr)
        sleep(INTERVAL)


def main():
    parser = argparse.ArgumentParser(description="Preview RSS or Atom entries locally")
    parser.add_argument("source", help="Feed URL or local XML file")
    parser.add_argument("--watch", action="store_true", help="Poll every 30 minutes")
    parser.add_argument("--db", type=Path, help="Track articles across runs in a SQLite file")
    args = parser.parse_args()
    if args.watch and not web_url("", args.source):
        parser.error("--watch requires an HTTP(S) feed URL")
    try:
        if args.db:
            with closing(SQLiteStore(args.db)) as store:
                sync = Sync(args.source, store)
                if args.watch:
                    watch(sync)
                else:
                    preview(sync.fetch())
        elif web_url("", args.source):
            reader = Reader(args.source)
            if args.watch:
                watch(reader)
            else:
                preview(reader.fetch())
        else:
            with Path(args.source).open("rb") as source:
                preview(parse(source.read(LIMIT + 1), "")[1])
    except sqlite3.Error as error:
        parser.exit(1, f"Database error: {error}\n")
    except ERRORS as error:
        parser.exit(1, f"Cannot read feed: {error}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
