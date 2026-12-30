#!/bin/sh
# Cache the first snapshot and retain later conditional responses separately.
set -eu
cd "$(dirname "$0")/.."
mkdir -p pages
dir=$(mktemp -d pages/wordpress-check.XXXXXXXX)
echo "Saving responses in $dir"
url=https://www.onallbands.com/feed/
headers=pages/wordpress-headers.txt
if [ ! -s "$headers" ] || [ ! -s pages/wordpress.rss ]; then
    curl -sSf --max-time 30 -D "$dir/initial.headers" -o "$dir/initial.body" "$url"
    python3 -m src "$dir/initial.body" >/dev/null
    cp "$dir/initial.body" pages/wordpress.rss
    cp "$dir/initial.headers" "$headers"
fi
for attempt in 1 2; do
    etag=$(grep -i '^etag:' "$headers" | tail -1 | cut -d ' ' -f2- | tr -d '\r')
    modified=$(grep -i '^last-modified:' "$headers" | tail -1 | cut -d ' ' -f2- | tr -d '\r')
    if [ -z "$etag$modified" ]; then
        echo "No validators available" >&2
        exit 1
    fi
    headers="$dir/$attempt.headers"
    status=$(curl -sS --max-time 30 -D "$headers" -o "$dir/$attempt.body" -w '%{http_code}' \
        -H "If-None-Match: $etag" -H "If-Modified-Since: $modified" "$url")
    echo "HTTP $status"
    case "$status" in
        304) exit 0 ;;
        200) python3 -m src "$dir/$attempt.body" >/dev/null ;;
        *) exit 1 ;;
    esac
done
echo "No HTTP 304 observed" >&2
exit 1
