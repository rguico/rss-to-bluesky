"""Record one feed snapshot in SQLite and preview newly pending entries."""

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.__main__ import ERRORS, preview
from src.storage import SQLiteStore
from src.sync import Sync


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Local XML file or HTTP(S) feed")
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()
    try:
        with closing(SQLiteStore(args.db)) as store:
            preview(Sync(args.source, store).fetch())
    except ERRORS + (sqlite3.Error,) as error:
        parser.exit(1, f"Cannot sync feed: {error}\n")


if __name__ == "__main__":
    main()
