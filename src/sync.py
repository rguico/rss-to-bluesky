"""Read one snapshot and record it only after a successful parse."""

from pathlib import Path

from .feed import LIMIT, Reader, parse, web_url
from .storage import FeedStore


class Sync:
    def __init__(self, source: str, store: FeedStore):
        self.remote = bool(web_url("", source))
        self.source = source if self.remote else Path(source).resolve().as_uri()
        self.store = store

    def fetch(self):
        if self.remote:
            reader = Reader(self.source)
            reader.validators = self.store.validators(self.source)
            entries = reader.fetch()
            if reader.not_modified:
                return []
            update = self.store.record(self.source, reader.validators, entries)
        else:
            with Path.from_uri(self.source).open("rb") as stream:
                _, entries = parse(stream.read(LIMIT + 1), "")
            update = self.store.record(self.source, {}, entries)
        if update.initialized:
            print(f"Initialized feed. Skipped {len(update.added)} existing articles.", flush=True)
            return []
        print(f"New pending articles: {len(update.added)}", flush=True)
        return update.added
