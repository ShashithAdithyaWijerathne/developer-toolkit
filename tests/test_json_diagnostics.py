"""Readable duplicate-key diagnostics without changing key comparison."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from toolkit import format_json

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "Duplicate JSON key: "


def duplicate_document(key):
    encoded = json.dumps(key, ensure_ascii=True)
    return "{" + encoded + ":1," + encoded + ":2}"


class DuplicateKeyDiagnosticTests(unittest.TestCase):
    def run_json(self, payload, *arguments, encoding="ascii:strict"):
        return subprocess.run(
            [sys.executable, str(ROOT / "toolkit.py"), "json", *arguments],
            input=payload, capture_output=True, timeout=10,
            env={**os.environ, "PYTHONIOENCODING": encoding},
        )

    def test_api_diagnostic_quotes_key_and_round_trips_unusual_characters(self):
        keys = ("simple", "", "line\nbreak", "carriage\rreturn", "tab\tkey",
                "escape\x1b[31m", 'a"quote', "back\\slash", "පොල් 🚀", "line\u2028separator")
        for key in keys:
            with self.subTest(key=key), self.assertRaises(ValueError) as raised:
                format_json(duplicate_document(key))
            message = str(raised.exception)
            self.assertTrue(message.startswith(PREFIX))
            self.assertTrue(message.isascii())
            self.assertEqual(message.splitlines(), [message])
            self.assertEqual(json.loads(message[len(PREFIX):]), key)

    def test_newline_key_has_explicit_json_escape(self):
        with self.assertRaises(ValueError) as raised:
            format_json('{"line\\nbreak":1,"line\\nbreak":2}')
        self.assertEqual(str(raised.exception), 'Duplicate JSON key: "line\\nbreak"')

    def test_cli_errors_stay_single_line_under_restricted_encodings(self):
        for key in ("line\nbreak", 'quote"\\key', "පොල් 🚀"):
            payload = duplicate_document(key).encode("utf-8")
            for encoding in ("ascii:strict", "cp1252:strict"):
                for options in ((), ("--check",), ("--ascii",)):
                    with self.subTest(key=key, encoding=encoding, options=options):
                        result = self.run_json(payload, *options, encoding=encoding)
                        self.assertEqual(result.returncode, 1)
                        self.assertEqual(result.stdout, b"")
                        lines = result.stderr.decode("ascii").splitlines()
                        self.assertEqual(len(lines), 1)
                        prefix = "error: " + PREFIX
                        self.assertTrue(lines[0].startswith(prefix))
                        self.assertEqual(json.loads(lines[0][len(prefix):]), key)

    def test_bom_file_diagnostic_matches_stdin_without_modifying_file(self):
        payload = b"\xef\xbb\xbf" + duplicate_document("tab\tkey").encode("utf-8")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            path.write_bytes(payload)
            for options in ((), ("--check",)):
                with self.subTest(options=options):
                    from_file = self.run_json(None, str(path), *options)
                    from_pipe = self.run_json(payload, "-", *options)
                    self.assertEqual(from_file.returncode, 1)
                    self.assertEqual(from_pipe.returncode, 1)
                    self.assertEqual(from_file.stdout + from_pipe.stdout, b"")
                    self.assertEqual(from_file.stderr, from_pipe.stderr)
                    self.assertEqual(len(from_file.stderr.splitlines()), 1)
            self.assertEqual(path.read_bytes(), payload)

    def test_file_and_stdin_preserve_original_syntax_error_positions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            for payload in (b"\r\n{bad}", b"\xef\xbb\xbf\r{bad}"):
                path.write_bytes(payload)
                with self.assertRaises(json.JSONDecodeError) as raised:
                    json.loads(payload.decode("utf-8-sig"))
                error = raised.exception
                location = f"line {error.lineno} column {error.colno} (char {error.pos})"

                for options in ((), ("--check",)):
                    with self.subTest(payload=payload, options=options):
                        from_file = self.run_json(None, str(path), *options)
                        from_stdin = self.run_json(payload, "-", *options)
                        self.assertEqual(from_file.returncode, 1)
                        self.assertEqual(from_stdin.returncode, 1)
                        self.assertEqual(from_file.stdout + from_stdin.stdout, b"")
                        self.assertEqual(from_file.stderr, from_stdin.stderr)
                        self.assertIn(location.encode("ascii"), from_file.stderr)
                self.assertEqual(path.read_bytes(), payload)

    def test_comparison_uses_decoded_key_not_diagnostic_representation(self):
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            format_json('{"a":1,"\\u0061":2}')
        distinct = {"line\nbreak": 1, "line\\nbreak": 2}
        payload = json.dumps(distinct)
        self.assertEqual(json.loads(format_json(payload)), distinct)


if __name__ == "__main__":
    unittest.main()
