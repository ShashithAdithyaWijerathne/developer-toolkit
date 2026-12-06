"""Byte limits reject oversized physical lines before parsing full records."""
import contextlib
import gzip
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


class LineLimitTests(unittest.TestCase):
    def run_cli(self, payload, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / 'toolkit.py'), 'jsonl', *args],
            input=payload, capture_output=True, timeout=10,
            env={**os.environ, 'PYTHONIOENCODING': 'ascii:strict'},
        )

    def test_boundaries_count_utf8_bytes_and_line_terminators(self):
        for payload in (b'{}\n', b'{}\r\n', b'42', '"පොල්"\n'.encode('utf-8')):
            with self.subTest(payload=payload):
                self.assertEqual(toolkit.validate_json_lines(
                    io.BytesIO(payload), max_line_bytes=len(payload)), 1)
                with self.assertRaisesRegex(ValueError, 'JSON Lines line 1:.*exceeds'):
                    toolkit.validate_json_lines(io.BytesIO(payload), max_line_bytes=len(payload)-1)

    def test_plain_gzip_file_and_stdin_report_same_oversized_line(self):
        payload = b'{}\n"larger record"\n'
        for compressed in (False, True):
            data = gzip.compress(payload) if compressed else payload
            extra = ['--gzip'] if compressed else []
            with self.subTest(compressed=compressed), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'input with spaces'
                path.write_bytes(data)
                for args in ([], ['-'], [str(path)]):
                    result = self.run_cli(data, *args, *extra, '--max-line-bytes', '8')
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, b'')
                    self.assertIn(b'JSON Lines line 2:', result.stderr)
                    self.assertIn(b'exceeds', result.stderr)
                    self.assertNotIn(b'Traceback', result.stderr)
                self.assertEqual(path.read_bytes(), data)

    def test_oversized_stream_reads_only_limit_plus_one_before_parsing(self):
        class LimitedReads(io.BytesIO):
            def readline(self, size=-1):
                if size != 33:
                    raise AssertionError('readline must be bounded by limit + 1')
                return super().readline(size)

            def __iter__(self):
                raise AssertionError('unbounded line iteration')

        source = LimitedReads(b'"' + b'x' * 100000 + b'"\n')
        with patch('toolkit.parse_json', side_effect=AssertionError('oversized line parsed')):
            with self.assertRaisesRegex(ValueError, 'exceeds'):
                toolkit.validate_json_lines(source, max_line_bytes=32)
        self.assertEqual(source.tell(), 33)
        self.assertFalse(source.closed)

    def test_gzip_limit_is_on_decompressed_bytes_and_preserves_source(self):
        source = io.BytesIO(gzip.compress(b'"' + b'x' * 100000 + b'"\n'))
        with patch('toolkit.parse_json', side_effect=AssertionError('oversized line parsed')):
            with self.assertRaisesRegex(ValueError, 'JSON Lines line 1:.*exceeds'):
                toolkit.validate_gzip_json_lines(source, max_line_bytes=32)
        self.assertFalse(source.closed)

    def test_invalid_limits_are_argument_errors_before_stdin_access(self):
        class UnreadableInput:
            @property
            def buffer(self):
                raise AssertionError('stdin accessed before argument validation')

        for limit in ('0', '-1', 'abc', '1.5', str(sys.maxsize), '9' * 100):
            with self.subTest(limit=limit), patch('sys.stdin', UnreadableInput()):
                errors = io.StringIO()
                with contextlib.redirect_stderr(errors), self.assertRaises(SystemExit) as raised:
                    toolkit.main(['jsonl', '--max-line-bytes', limit])
                self.assertEqual(raised.exception.code, 2)
                self.assertIn('positive byte limit', errors.getvalue())

    def test_api_rejects_invalid_limits_and_requires_binary_readline(self):
        for limit in (0, -1, True, 1.5, '4', sys.maxsize):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                toolkit.validate_json_lines(io.BytesIO(), max_line_bytes=limit)
        with self.assertRaisesRegex(ValueError, 'binary'):
            toolkit.validate_json_lines(iter([b'{}\n']), max_line_bytes=4)
        with self.assertRaisesRegex(ValueError, 'binary'):
            toolkit.validate_json_lines(io.StringIO('{}\n'), max_line_bytes=4)
        self.assertEqual(toolkit.validate_json_lines(iter(['{}\n'])), 1)

    def test_valid_limited_stdin_is_silent_without_touching_stdout(self):
        class UntouchedOutput:
            def write(self, value):
                raise AssertionError('stdout written')

            def flush(self):
                raise AssertionError('stdout flushed')

        source = type('Input', (), {'buffer': io.BytesIO(b'{}\n42')})()
        errors = io.StringIO()
        with patch('sys.stdin', source), contextlib.redirect_stdout(UntouchedOutput()):
            with contextlib.redirect_stderr(errors):
                self.assertEqual(toolkit.main(['jsonl', '--max-line-bytes', '4']), 0)
        self.assertEqual(errors.getvalue(), '')
        self.assertFalse(source.buffer.closed)

    def test_limits_keep_empty_stream_and_strict_validation_rules(self):
        self.assertEqual(toolkit.validate_json_lines(io.BytesIO(), max_line_bytes=1), 0)
        for payload in (b'NaN\n', b'{"x":1,"x":2}\n', b'\xef\xbb\xbf{}\n', b'"\xff"\n', b'\n'):
            result = self.run_cli(payload, '--max-line-bytes', '64')
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, b'')
            self.assertIn(b'JSON Lines line 1:', result.stderr)
        result = self.run_cli(b'{}\n', '--max-line-bytes', '3')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout + result.stderr, b'')


if __name__ == '__main__':
    unittest.main()
