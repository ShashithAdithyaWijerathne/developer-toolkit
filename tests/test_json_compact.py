"""Compact payloads retain strict validation and decoded JSON values."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import toolkit

ROOT = Path(__file__).resolve().parents[1]


class JsonCompactTests(unittest.TestCase):
    def run_json(self, payload, *args, encoding="utf-8:strict"):
        return subprocess.run(
            [sys.executable, str(ROOT / "toolkit.py"), "json", *args],
            input=payload, capture_output=True, timeout=10,
            env={**os.environ, "PYTHONIOENCODING": encoding},
        )

    def test_api_removes_structural_whitespace_without_changing_strings(self):
        text = '{ "z": [1, true, null], "message": "space : , and\\nline", "a": {} }'
        result = toolkit.format_json(text, compact=True)
        self.assertEqual(result, '{"z":[1,true,null],"message":"space : , and\\nline","a":{}}\n')
        self.assertEqual(json.loads(result), json.loads(text))
        self.assertEqual(toolkit.format_json('{"x":1}'), '{\n  "x": 1\n}\n')
        self.assertEqual(toolkit.format_json('{"z":0,"a":1}', True, compact=True),
                         '{"a":1,"z":0}\n')

    def test_cli_bom_file_and_stdin_match_without_modifying_input(self):
        payload = '\ufeff{ "z": ["පොල් 🚀", "a b"], "a": -0.0 }'.encode("utf-8")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input with spaces.json"
            path.write_bytes(payload)
            for options in (("--compact",), ("--compact", "--sort-keys"),
                            ("--compact", "--ascii", "--sort-keys")):
                with self.subTest(options=options):
                    results = [self.run_json(payload, *args, *options)
                               for args in ((str(path),), (), ("-",))]
                    for result in results:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(result.stderr, b"")
                        self.assertEqual(json.loads(result.stdout), json.loads(payload.decode("utf-8-sig")))
                        self.assertEqual(len(result.stdout.splitlines()), 1)
                    self.assertEqual(results[0].stdout, results[1].stdout)
                    self.assertEqual(results[0].stdout, results[2].stdout)
                    if "--sort-keys" in options:
                        self.assertTrue(results[0].stdout.startswith(b'{"a":-0.0,"z":['))
            self.assertEqual(path.read_bytes(), payload)

    def test_ascii_output_and_scalar_documents(self):
        result = self.run_json(' {"name":"පොල් 🚀"} '.encode("utf-8"),
                               "--compact", "--ascii", encoding="ascii:strict")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.isascii())
        self.assertEqual(json.loads(result.stdout), {"name": "පොල් 🚀"})
        self.assertIn(b"\\ud83d\\ude80", result.stdout)
        for text in ("null", "true", "42", "-0.0", '"a b"', "[]", "{}"):
            with self.subTest(text=text):
                self.assertEqual(toolkit.format_json(text, compact=True), text + "\n")

    def test_compact_check_does_not_render_write_or_flush(self):
        class UntouchedOutput:
            def write(self, text):
                raise AssertionError("check wrote stdout")

            def flush(self):
                raise AssertionError("check flushed stdout")

        errors = io.StringIO()
        with patch("toolkit.format_json", side_effect=AssertionError("check rendered")):
            with patch("sys.stdin", io.StringIO('{"name":"පොල්"}')):
                with contextlib.redirect_stdout(UntouchedOutput()), contextlib.redirect_stderr(errors):
                    self.assertEqual(toolkit.main(["json", "--compact", "--ascii",
                                                  "--sort-keys", "--check"]), 0)
        self.assertEqual(errors.getvalue(), "")

    def test_compact_retains_strict_validation_and_read_errors(self):
        for payload in (b"{", b'{"x":1,"x":2}', b"NaN", b"Infinity",
                        b'{"nested":[1e999]}', b'{"x":"\xff"}',
                        b'\xef\xbb\xbf\xef\xbb\xbf{}'):
            for extra in ((), ("--check",)):
                with self.subTest(payload=payload, extra=extra):
                    result = self.run_json(payload, "--compact", *extra)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, b"")
                    self.assertIn(b"error:", result.stderr)
                    self.assertNotIn(b"Traceback", result.stderr)
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_json(None, str(Path(directory) / "missing.json"), "--compact")
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, b"")
            self.assertIn(b"error:", result.stderr)


if __name__ == "__main__":
    unittest.main()
