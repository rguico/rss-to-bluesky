"""One-shot Bluesky publishing via the hosted AT Protocol API."""

import json
import secrets
import time
import sys
from datetime import datetime, timezone
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlencode

from .formatter import format_post
from .thumbnail import eligible, load_image

COLLECTION = "app.bsky.feed.post"


class PublishError(Exception):
    pass


def record_key():
    # AT Protocol TID: microseconds followed by a 10-bit clock identifier.
    alphabet = "234567abcdefghijklmnopqrstuvwxyz"
    value = ((time.time_ns() // 1000) << 10) | secrets.randbits(10)
    return "".join(alphabet[(value >> shift) & 31] for shift in range(60, -1, -5))


def make_record(entry):
    return card_record(format_post(entry))


def card_record(post):
    return {
        "$type": COLLECTION,
        "text": post.text,
        "createdAt": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "embed": {
            "$type": "app.bsky.embed.external",
            "external": {
                "uri": post.url,
                "title": post.card_title,
                "description": post.description,
            },
        },
    }


def request(method, *, body=None, query=None, token=None, mime=None):
    path = "/xrpc/" + method
    if query:
        path += "?" + urlencode(query)
    headers = {"Content-Type": mime or "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    connection = HTTPSConnection("bsky.social", timeout=20)
    try:
        if body is not None and mime is None:
            body = json.dumps(body).encode()
        connection.request("POST" if body is not None else "GET", path, body, headers)
        response = connection.getresponse()
        data = response.read()
        if response.status == 400 and method == "com.atproto.repo.getRecord":
            if json.loads(data).get("error") == "RecordNotFound":
                return None
        if response.status != 200:
            raise PublishError(f"{method} returned HTTP {response.status}")
        return json.loads(data)
    finally:
        connection.close()


def publish(store, source, entry, handle, password):
    destination = "bluesky:" + handle
    known = store.delivery_uri(destination, entry.entry_id)
    if known:
        return known
    session = request("com.atproto.server.createSession", body={"identifier": handle, "password": password()})
    if session["handle"].lower() != handle or not session["did"].startswith("did:"):
        raise PublishError("Unexpected Bluesky account")
    did = session["did"]
    token = session["accessJwt"]
    post = format_post(entry)
    key, record, retry = store.reserve_delivery(
        destination, entry.entry_id, did, record_key(), card_record(post)
    )
    params = {"repo": did, "collection": COLLECTION, "rkey": key}
    expected = f"at://{did}/{COLLECTION}/{key}"
    result = None
    if retry:
        result = request("com.atproto.repo.getRecord", query=params, token=token)
        if result is not None and result["value"] != record:
            raise PublishError("Remote record differs from saved post. Check the account before retrying.")
    if result is None:
        card = record["embed"]["external"]
        if post.thumbnail and eligible(post.thumbnail):
            try:
                data, mime = load_image(post.thumbnail)
                upload = request("com.atproto.repo.uploadBlob", body=data, mime=mime, token=token)
                blob = upload["blob"]
                if "thumb" in card and card["thumb"] != blob:
                    raise PublishError("Thumbnail changed since the original attempt")
                card["thumb"] = blob
                store.save_delivery_record(destination, entry.entry_id, key, record)
            except (ValueError, HTTPException, OSError, PublishError, KeyError) as error:
                if "thumb" in card:
                    raise PublishError("Cannot restore the original thumbnail") from error
                print("Thumbnail unavailable. Posting the link card without an image.", file=sys.stderr)
        result = request("com.atproto.repo.createRecord", body={**params, "record": record}, token=token)
    if result["uri"] != expected:
        raise PublishError("Unexpected post URI. Check the account before retrying.")
    store.finish_delivery(destination, source, entry.entry_id, expected)
    return expected
