"""Silent JSON Lines validation without collecting the complete input."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import toolkit

ROOT = Path(__file__).resolve().parents[1]


class JsonLinesTests(unittest.TestCase):
    def run_jsonl(self, payload, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "toolkit.py"), "jsonl", *args],
            input=payload, capture_output=True, timeout=10,
            env={**os.environ, "PYTHONIOENCODING": "ascii:strict"},
        )

    def test_file_and_stdin_accept_same_unicode_values_and_crlf(self):
        payload = '{"event":"පොල් 🚀"}\r\n[1,true,null]\r\n"a b"\r\n42'.encode("utf-8")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events with spaces.jsonl"
            path.write_bytes(payload)
            for args in ((), ("-",), (str(path),)):
                with self.subTest(args=args):
                    result = self.run_jsonl(payload, *args)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout + result.stderr, b"")
            self.assertEqual(path.read_bytes(), payload)

    def test_blank_lines_bom_and_bad_utf8_report_physical_line(self):
        for payload in (b"\xef\xbb\xbf{}\n", b"\xff\n", b"\n"):
            result = self.run_jsonl(payload)
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"JSON Lines line 1:", result.stderr)
        for bad in (b"\n", b" \t\r\n", b"\xef\xbb\xbf{}\n", b'"\xff"\n'):
            with self.subTest(bad=bad):
                payload = b"{}\n" + bad
                pipe = self.run_jsonl(payload)
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "bad.jsonl"
                    path.write_bytes(payload)
                    file = self.run_jsonl(None, str(path))
                for result in (pipe, file):
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, b"")
                    self.assertIn(b"JSON Lines line 2:", result.stderr)
                    self.assertNotIn(b"Traceback", result.stderr)
                self.assertEqual(pipe.stderr, file.stderr)

    def test_strict_validation_and_one_value_per_line(self):
        for bad in (b'{"x":1,"x":2}', b"NaN", b"Infinity", b"[1e999]",
                    b"{} {}", b"{\n", b'"raw\rcontrol"'):
            with self.subTest(bad=bad):
                result = self.run_jsonl(b"null\n" + bad)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, b"")
                self.assertIn(b"JSON Lines line 2:", result.stderr)
        # An escaped newline is string content, not a record separator.
        self.assertEqual(self.run_jsonl(b'"escaped\\nline"\n{}\n').returncode, 0)

    def test_empty_stream_and_optional_final_newline(self):
        for payload in (b"", b"{}", b"{}\n", b"null\r\n", b"1\n2\n3"):
            with self.subTest(payload=payload):
                result = self.run_jsonl(payload)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout + result.stderr, b"")
        self.assertEqual(self.run_jsonl(b"{}\n\n").returncode, 1)

    def test_api_iterates_without_whole_stream_read_or_closing_source(self):
        class LineStream(io.BytesIO):
            def read(self, *args):
                raise AssertionError("whole-stream read")

        source = LineStream(b"{}\ntrue\n42\n")
        self.assertEqual(toolkit.validate_json_lines(source), 3)
        self.assertFalse(source.closed)
        source = io.StringIO('"පොල්"\n[]\n')
        self.assertEqual(toolkit.validate_json_lines(source), 2)
        self.assertFalse(source.closed)

    def test_first_error_stops_before_reading_later_records(self):
        def source():
            yield b"{}\n"
            yield b"NaN\n"
            raise AssertionError("read beyond first invalid record")

        with self.assertRaisesRegex(ValueError, "JSON Lines line 2:"):
            toolkit.validate_json_lines(source())

    def test_embedded_text_stdin_does_not_touch_stdout(self):
        class UntouchedOutput:
            def write(self, value):
                raise AssertionError("unexpected stdout write")

            def flush(self):
                raise AssertionError("unexpected stdout flush")

        errors = io.StringIO()
        source = io.StringIO('{}\n"පොල්"\n')
        with patch("sys.stdin", source), contextlib.redirect_stdout(UntouchedOutput()):
            with contextlib.redirect_stderr(errors):
                self.assertEqual(toolkit.main(["jsonl"]), 0)
        self.assertFalse(source.closed)
        self.assertEqual(errors.getvalue(), "")

    def test_read_and_missing_file_errors_are_handled(self):
        class BrokenSource:
            def __iter__(self):
                raise OSError("simulated record read failure")

        errors = io.StringIO()
        with patch("sys.stdin", BrokenSource()), contextlib.redirect_stderr(errors):
            self.assertEqual(toolkit.main(["jsonl"]), 1)
        self.assertIn("simulated record read failure", errors.getvalue())
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_jsonl(None, str(Path(directory) / "missing"))
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, b"")
            self.assertIn(b"error:", result.stderr)
            self.assertNotIn(b"Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
