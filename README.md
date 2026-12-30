# RSS to Bluesky

This local reader previews RSS 2.0 and Atom entries in the terminal. It never contacts Bluesky or AWS. Use Python 3.15 for all features. The reader also works on 3.13 and 3.14. All dependencies are in the standard library.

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

Run `sh runners/check-wordpress.sh` to test the validators saved in `pages/wordpress-headers.txt`.
On a fresh clone it first downloads the missing snapshot and headers.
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

Use a disposable copy so the fixture remains unchanged. The first sync skips existing articles.
The second reports zero new articles. Replacing the copy with another feed simulates a new ID at the same path.

```sh
mkdir -p pages
cp tests/fixtures/wordpress.xml pages/demo.xml
python3 runners/sync_feed.py pages/demo.xml --db demo.sqlite3
python3 runners/sync_feed.py pages/demo.xml --db demo.sqlite3
cp tests/fixtures/news.xml pages/demo.xml
python3 runners/sync_feed.py pages/demo.xml --db demo.sqlite3
python3 runners/inspect_db.py demo.sqlite3
```

Inspection opens the existing database read-only. The demo should show one skipped and one pending article
when starting with a new database.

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

## Preview Bluesky posts locally

Use Python 3.15 or later for Unicode grapheme segmentation. Preview every entry in a fixture or only the
pending articles from the SQLite demo above.

```sh
python3 runners/preview_posts.py tests/fixtures/wordpress.xml
python3 runners/preview_posts.py pages/demo.xml --db demo.sqlite3
```

The headline is the post text, limited to 300 graphemes and 3,000 UTF-8 bytes. The link belongs to the card.
The preview extracts plain text from the excerpt or article and suggests a thumbnail URL without downloading it.
These commands never publish, update article status, or contact Bluesky.

### Post formatting options

```sh
python3 runners/preview_posts.py tests/fixtures/wordpress.xml --author --tags --inline-link
python3 runners/preview_posts.py tests/fixtures/wordpress.xml --json
```

The first command produces this post text.

```text
Youth Insights—How to Handle Amateur Radio Burnout
By Katie Campbell, KE8LQR
#HAMRadio101 #Youth

https://www.onallbands.com/youth-insights-how-to-handle-amateur-radio-burnout/
```

Use any combination of these flags with local XML or pending SQLite articles.

- `--author` adds a byline if it fits.
- `--tags` converts categories to distinct hashtags and skips tags that do not fit.
- `--inline-link` reserves space for the full URL before shortening the headline and omits the card.
- `--json` outputs local preview fields with exact line breaks, without terminal wrapping.

`src/posts.py` prepares a platform-independent `PostDraft` from a feed entry. It preserves the full title,
cleaned description, author, categories and image URL. Each formatter implements `PostFormatter.format(draft)`
and returns a `Preview`. Only `BlueskyFormatter` is implemented. The card is a local preview with a candidate
image URL. No media upload, link facets or publishing requests are generated.

## Publish one historical OnAllBands article locally

Use Python 3.15 and the database already synced from `pages/wordpress.rss`. If starting fresh, first run
`python3 runners/sync_feed.py pages/wordpress.rss --db demo.sqlite3`. Preview before publishing.

```sh
python3 runners/post_oldest.py
python3 runners/post_oldest.py --publish
```

The second command posts publicly as `@onallbandsmirror.bsky.social`. Create a dedicated app password at
[Bluesky App Passwords](https://bsky.app/settings/app-passwords) while signed into that account.
Enter it at the hidden terminal prompt or supply `BSKY_APP_PASSWORD` through your environment.
Keep credentials out of shell arguments and source files. The script does not load .env files.

Use `--oldest-offset 1` to preview and then publish the second-oldest dated article.

```sh
python3 runners/post_oldest.py --oldest-offset 1
python3 runners/post_oldest.py --oldest-offset 1 --publish
```

Positions start at 0 (the default) and include skipped and published articles. Ties are ordered by entry ID.
If the selected article is already published, the runner shows its URI and stops. It never skips ahead.
Backfilled articles can change positions, so preview again after syncing. Posts use a headline and external link card.

For new posts, the runner tries the first article image selected by the formatter. Only HTTPS JPEG or PNG
files under www.onallbands.com/wp-content/uploads/ up to 1,000,000 bytes are accepted. The image is cached
under `pages/thumbnails/` and uploaded as a Bluesky card thumbnail. If unavailable, the card can still post
without an image. Previews show the candidate URL without downloading it. Existing posts are never edited.
Use the same database and source for retries. The deliveries table retains a record key and payload per account
and GUID so a retry can look up an uncertain result. A confirmed success records the AT URI and marks the
article published. This single-account workflow cannot detect independent posts made outside this database.
