import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class RunnerTests(unittest.TestCase):
    def run_script(self, *args):
        return subprocess.run(
            [sys.executable, ROOT / "runners/parse_feed.py", *args],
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
