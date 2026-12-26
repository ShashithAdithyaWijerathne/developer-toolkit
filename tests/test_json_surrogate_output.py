import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


TOOLKIT = Path(__file__).resolve().parents[1] / "toolkit.py"


class JsonSurrogateOutputTests(unittest.TestCase):
    def test_utf8_output_preserves_escaped_surrogates_and_readable_unicode(self):
        source = r'{"\ud800":["café","\udfff","\ud83d\ude80","\\ud800"]}'
        for flags in ([], ["--compact", "--sort-keys"], ["--ascii"]):
            with self.subTest(flags=flags):
                result = subprocess.run(
                    [sys.executable, "-X", "utf8", str(TOOLKIT), "json", *flags],
                    input=source.encode("utf-8"), capture_output=True, check=False,
                    env={**os.environ, "PYTHONIOENCODING": "utf-8:strict"},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, b"")
                decoded = result.stdout.decode("utf-8")
                self.assertEqual(json.loads(decoded), json.loads(source))
                self.assertIn(r"\ud800", decoded)
                self.assertIn(r"\udfff", decoded)
                if "--ascii" not in flags:
                    self.assertIn("café", decoded)
                    self.assertIn("🚀", decoded)
