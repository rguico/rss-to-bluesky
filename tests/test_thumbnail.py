import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.thumbnail import MAX_BYTES, load_image

URL = "https://www.onallbands.com/wp-content/uploads/sample.png"


@patch("src.thumbnail.HTTPSConnection")
class ThumbnailTests(unittest.TestCase):
    def test_cached_png_downloaded_once_without_auth(self, connect):
        response = connect.return_value.getresponse.return_value
        response.status = 200
        data = b"\x89PNG\r\n\x1a\nimage"
        response.read.return_value = data
        with TemporaryDirectory() as folder:
            for _ in range(2):
                self.assertEqual(load_image(URL, Path(folder)), (data, "image/png"))
        connect.return_value.request.assert_called_once_with("GET", "/wp-content/uploads/sample.png")
        response.read.assert_called_once_with(MAX_BYTES + 1)

    def test_rejects_untrusted_sources(self, connect):
        for url in ("http://www.onallbands.com/wp-content/uploads/x", "https://example.org/a.jpg"):
            with self.assertRaises(ValueError):
                load_image(url)
        connect.assert_not_called()

    def test_rejects_redirect_html_and_oversized_images(self, connect):
        response = connect.return_value.getresponse.return_value
        with TemporaryDirectory() as folder:
            for status, body in [(302, b""), (200, b"<html>"), (200, b"\xff\xd8\xff" + bytes(MAX_BYTES))]:
                response.status = status
                response.read.return_value = body
                with self.assertRaises(ValueError):
                    load_image(URL, Path(folder))
            self.assertEqual(list(Path(folder).iterdir()), [])
