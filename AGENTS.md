# Repository Guidelines

## Project Structure

Use Python 3.15 for the full suite. The reader supports 3.13+. Keep parsing in `src/feed.py`, synchronization in
`src/sync.py`, and the FeedStore protocol and SQLite implementation in `src/storage.py`. Keep shared drafts in
`src/posts.py` and preview formatting in `src/formatter.py`. Keep development scripts in `runners/`, offline tests in `tests/`, and small sample feeds in `tests/fixtures/`. Keep downloaded responses
in the ignored `pages/` directory. Never rely on cached files in tests.

## Development Commands

Run from the repository root. No dependency installation is required.

- `python3 -m src tests/fixtures/news.xml` previews a local feed.
- `python3 runners/sync_feed.py tests/fixtures/wordpress.xml --db demo.sqlite3` records a snapshot.
- `python3 runners/inspect_db.py demo.sqlite3` shows article history read-only.
- `python3 -m unittest discover -s tests -v` runs the offline suite.

Keep the first successful snapshot marked skipped. Persist new entries and validators in one transaction.
Keep formatting independent of publishing. Document new commands in `README.md`.

## Coding Style

Use the chosen language’s standard formatter and default indentation. Check in formatter and linter configuration when introducing those tools. Use descriptive names that distinguish a feed entry’s identifier from its article URL and the resulting Bluesky post identifier.

## Testing

Use unittest and temporary SQLite files. Name tests after observable behavior, such as `skips_previously_published_entry`. Cover malformed feeds, missing fields, duplicate entries, and failed publishing attempts. Simulate Bluesky responses so the suite can run without credentials. No coverage threshold is configured.

## Commits and Pull Requests

Use short, imperative commit subjects such as `Skip duplicate feed entries`. In pull requests, describe the behavior change, link related issues, and list the checks you ran. For formatting changes, include sample feed input and the expected post text.

## Credentials

Keep credentials out of source files, fixtures, and logs. Document required environment variables with placeholder values and ignore local secrets files before adding credentials.
