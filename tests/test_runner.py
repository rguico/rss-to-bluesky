import json
import subprocess
import sys
import unittest
import unicodedata
from tempfile import TemporaryDirectory
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class RunnerTests(unittest.TestCase):
    def run_script(self, *args, script="parse_feed.py"):
        return subprocess.run(
            [sys.executable, ROOT / "runners" / script, *args],
            cwd=ROOT / "tests",
            capture_output=True,
            text=True,
        )

    def test_direct_execution_from_another_directory(self):
        result = self.run_script("fixtures/wordpress.xml")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Author: Katie Campbell, KE8LQR", result.stdout)
        self.assertIn("Categories: HAM Radio 101, Youth", result.stdout)
        self.assertNotIn("<p>", result.stdout)

    def test_full_includes_html(self):
        result = self.run_script("fixtures/wordpress.xml", "--full")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Content: <p>Taking a break can help.</p>", result.stdout)

    def test_invalid_file_reports_error_without_traceback(self):
        result = self.run_script("test_runner.py")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Cannot parse", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_sync_and_read_only_inspection(self):
        with TemporaryDirectory() as folder:
            db = Path(folder) / "demo.sqlite3"
            feed = Path(folder) / "feed.xml"
            missing = self.run_script(db, script="inspect_db.py")
            self.assertEqual(missing.returncode, 1)
            self.assertFalse(db.exists())
            for fixture in ("wordpress", "news", "news"):
                feed.write_bytes((ROOT / "tests/fixtures" / f"{fixture}.xml").read_bytes())
                result = self.run_script(feed, "--db", db, script="sync_feed.py")
                self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("New pending articles: 0", result.stdout)
            before = db.read_bytes()
            result = self.run_script(db, script="inspect_db.py")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(db.read_bytes(), before)
            self.assertEqual(result.stdout.count("[skipped]"), 1)
            self.assertEqual(result.stdout.count("[pending]"), 1)

            if hasattr(unicodedata, "iter_graphemes"):
                preview = self.run_script(feed, "--db", db, script="preview_posts.py")
                self.assertEqual(preview.returncode, 0, preview.stderr)
                self.assertIn("Library extends weekend hours", preview.stdout)
                self.assertNotIn("Youth Insights", preview.stdout)
                self.assertEqual(db.read_bytes(), before)

    @unittest.skipUnless(hasattr(unicodedata, "iter_graphemes"), "Previews require Python 3.15")
    def test_json_preview_preserves_post_line_breaks(self):
        result = self.run_script(
            "fixtures/wordpress.xml", "--json", "--author", "--tags", "--inline-link",
            script="preview_posts.py",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        post, = json.loads(result.stdout)
        self.assertIn("\nBy Katie Campbell, KE8LQR\n#HAMRadio101 #Youth", post["text"])
        self.assertTrue(post["text"].endswith("\n\n" + post["url"]))
