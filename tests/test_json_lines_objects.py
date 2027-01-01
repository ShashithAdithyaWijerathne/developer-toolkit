"""Check object-only imports without changing generic JSON Lines validation."""
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "toolkit.py"


class JsonLinesObjectsTests(unittest.TestCase):
    def test_files_and_stdin_report_first_non_object_for_plain_and_gzip(self):
        for compressed in (False, True):
            options = ["--gzip"] if compressed else []
            for raw, expected in ((b'{"nested":[null]}\r\n{}', 0),
                                  (b'{}\nnull\n[]', 1)):
                payload = gzip.compress(raw) if compressed else raw
                with tempfile.TemporaryDirectory() as temp:
                    path = Path(temp) / "records.jsonl"
                    path.write_bytes(payload)
                    for source in ("-", str(path)):
                        with self.subTest(compressed=compressed, source=source, raw=raw):
                            result = subprocess.run(
                                [sys.executable, str(CLI), "jsonl", source,
                                 "--objects-only", "--count", "--expect-records", "2",
                                 "--max-line-bytes", "32", *options],
                                input=payload, capture_output=True, timeout=10,
                            )
                            self.assertEqual(result.returncode, expected, result.stderr)
                            if expected:
                                self.assertEqual(result.stdout, b"")
                                self.assertIn(b"JSON Lines line 2: Expected a JSON object",
                                              result.stderr)
                            else:
                                self.assertEqual(result.stdout.splitlines(), [b"2"])
                                self.assertEqual(result.stderr, b"")

    def test_default_still_accepts_non_objects(self):
        result = subprocess.run(
            [sys.executable, str(CLI), "jsonl", "--count"],
            input=b"[]\nnull\n42", capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [b"3"])


if __name__ == "__main__":
    unittest.main()
