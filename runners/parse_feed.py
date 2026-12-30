"""Inspect the entries parsed from a local RSS or Atom file."""

import argparse
import sys
from pathlib import Path
from textwrap import fill
from xml.etree.ElementTree import ParseError

# Direct script execution puts runners/ on the import path. Add its parent for src.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.feed import LIMIT, parse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--full", action="store_true", help="Include description and content HTML")
    args = parser.parse_args()
    try:
        with args.file.open("rb") as source:
            channel, entries = parse(source.read(LIMIT + 1), "")
    except (OSError, ValueError, ParseError, LookupError) as error:
        parser.exit(1, f"Cannot parse {args.file}: {error}\n")

    name = channel.findtext("{*}title") or args.file.name
    print(fill(f"{name} — {len(entries)} entries", width=120))
    for number, entry in enumerate(entries, 1):
        print()
        print(fill(f"{number}. {entry.title or '(untitled)'}", width=120))
        fields = {
            "ID": entry.entry_id,
            "URL": entry.article_url,
            "Author": entry.author,
            "Published": entry.published_at.isoformat() if entry.published_at else "",
            "Categories": ", ".join(entry.categories),
            "Description": entry.description if args.full else f"{len(entry.description)} characters",
            "Content": entry.content if args.full else f"{len(entry.content)} characters",
        }
        for label, value in fields.items():
            print(fill(f"{label}: {value or '(missing)'}", width=120, subsequent_indent="  "))


if __name__ == "__main__":
    main()
