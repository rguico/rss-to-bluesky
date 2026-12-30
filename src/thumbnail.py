"""Fetch bounded WordPress image files without forwarding credentials or following redirects."""

from hashlib import sha256
from http.client import HTTPSConnection
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

MAX_BYTES = 1_000_000
HOST = "www.onallbands.com"


def eligible(url):
    parts = urlsplit(url)
    return (
        parts.scheme == "https"
        and parts.netloc == HOST
        and parts.path.startswith("/wp-content/uploads/")
        and ".." not in parts.path.split("/")
    )


def load_image(url, cache=Path("pages/thumbnails")):
    if not eligible(url):
        raise ValueError("Unsupported thumbnail origin")
    path = cache / sha256(url.encode()).hexdigest()
    if path.exists():
        with path.open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
    else:
        parts = urlsplit(url)
        target = parts.path + ("?" + parts.query if parts.query else "")
        connection = HTTPSConnection(HOST, timeout=15)
        try:
            connection.request("GET", target)
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError(f"Image HTTP {response.status}")
            data = response.read(MAX_BYTES + 1)
        finally:
            connection.close()
    if len(data) > MAX_BYTES:
        raise ValueError("Thumbnail exceeds 1 MB")
    if data.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    else:
        raise ValueError("Expected a JPEG or PNG")
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=cache, delete=False) as temp:
            temp.write(data)
        Path(temp.name).replace(path)
    return data, mime
