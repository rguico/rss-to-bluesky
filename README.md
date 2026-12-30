# RSS to Bluesky

This local reader previews RSS 2.0 and Atom entries in the terminal. It never contacts Bluesky or AWS. Use Python 3.13 or newer. All dependencies are in the standard library.

## Run locally

From the repository root, preview the sample feed and run the offline tests.

```sh
python3 -m src tests/fixtures/news.xml
python3 -m unittest discover -s tests -v
```

Expected preview

```text
Library extends weekend hours
https://example.org/library
```

Preview the cached WordPress feed, fetch once, or watch until Ctrl-C.

```sh
python3 -m src pages/wordpress.rss
python3 -m src https://www.onallbands.com/feed/
python3 -m src https://www.onallbands.com/feed/ --watch
```

Watch mode reads immediately and waits 30 minutes between checks. It sends conditional requests when validators
are available. HTTP 304 produces no preview. Without `--db`, restarting clears validators and seen IDs, so existing items appear again.

The CLI prints headlines and article links. Each parsed entry also exposes its ID, author, category tuple,
UTC publication time, description and content. WordPress HTML is preserved as untrusted text.
Missing or invalid publication dates produce `None`. Items without a usable HTTP(S) link are skipped.
The reader accepts well-formed XML up to 4 MiB without a DTD.

## Optional live validator check

Run `sh pages/check-wordpress.sh` to test the validators saved in `pages/wordpress-headers.txt`.
If WordPress returns updated RSS, the script tries once more with the new validators.
It saves responses under `pages/wordpress-check.*/` and exits successfully only on HTTP 304.

## Inspect a saved feed

Run the parser directly from the repository root with no network requests or package installation.

```sh
python3 runners/parse_feed.py pages/wordpress.rss
python3 runners/parse_feed.py tests/fixtures/wordpress.xml --full
```

The runner lists every parsed entry before deduplication. It shows character counts for the description and
article content by default. Use `--full` to see the HTML wrapped for terminal display.
Local files have no base URL, so entries with only relative links are skipped.

## Track articles across runs

Pass the same SQLite file on each run. The database is created automatically. Try the cached feed twice offline.

```sh
python3 -m src pages/wordpress.rss --db demo.sqlite3
python3 -m src pages/wordpress.rss --db demo.sqlite3
```

The first successful read marks existing articles as skipped. The second reports zero new articles.
To test a new arrival, use a copy of the feed and change one GUID between runs at the same file path.

For live polling, use the same command with a URL. Omit `--watch` for one check.

```sh
python3 -m src https://www.onallbands.com/feed/ --db feeds.sqlite3 --watch
```

Each URL or absolute file path has independent history. A cached file does not initialize the live URL.
The database saves ETag and Last-Modified with article data in one transaction. HTTP 304 leaves history unchanged.
New IDs are previewed once and stored as pending, including their HTML, even after they leave the feed.
No posts are sent. Only a later publisher can mark pending articles published and record the Bluesky URI.

Inspect the local queue with the SQLite CLI.

```sh
sqlite3 demo.sqlite3 'SELECT source, status, count(*) FROM articles GROUP BY source, status;'
```

Without `--db`, previews keep no history after exit.
