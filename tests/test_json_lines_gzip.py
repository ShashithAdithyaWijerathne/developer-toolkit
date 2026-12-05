"""Compressed log validation with binary input and explicit stream ownership."""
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


class GzipJsonLinesTests(unittest.TestCase):
    def run_jsonl(self, payload, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / 'toolkit.py'), 'jsonl', *args],
            input=payload, capture_output=True, timeout=10,
            env={**os.environ, 'PYTHONIOENCODING': 'ascii:strict'},
        )

    def test_file_and_stdin_validate_same_unicode_records_without_modification(self):
        payload = gzip.compress('{"name":"පොල් 🚀"}\r\n[1,true,null]\r\n42'.encode('utf-8'))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'events with spaces.jsonl.gz'
            path.write_bytes(payload)
            for args in ((), ('-',), (str(path),)):
                with self.subTest(args=args):
                    result = self.run_jsonl(payload, *args, '--gzip')
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout + result.stderr, b'')
            self.assertEqual(path.read_bytes(), payload)

    def test_gzip_is_explicit_and_plain_mode_is_unchanged(self):
        compressed = gzip.compress(b'{}\n')
        self.assertEqual(self.run_jsonl(compressed).returncode, 1)
        self.assertEqual(self.run_jsonl(b'{}\n').returncode, 0)
        self.assertEqual(self.run_jsonl(b'{}\n', '--gzip').returncode, 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'plain.jsonl.gz'
            path.write_bytes(b'{}\n')
            self.assertEqual(self.run_jsonl(None, str(path)).returncode, 0)

    def test_strict_errors_keep_decompressed_line_numbers(self):
        for bad in (b'NaN', b'{"x":1,"x":2}', b'[1e999]', b'"\xff"',
                    b'\xef\xbb\xbf{}', b''):
            with self.subTest(bad=bad):
                result = self.run_jsonl(gzip.compress(b'{}\n' + bad + b'\n'), '--gzip')
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, b'')
                self.assertIn(b'JSON Lines line 2:', result.stderr)
                self.assertNotIn(b'Traceback', result.stderr)

    def test_corrupt_and_truncated_gzip_fail_without_traceback(self):
        valid = gzip.compress(b'{}\n')
        bad_crc = bytearray(valid)
        bad_crc[-8] ^= 1
        bad_deflate = bytearray(valid)
        bad_deflate[10] = 7  # Final block with reserved DEFLATE block type.
        for payload in (b'not gzip', valid[:5], valid[:-1], bytes(bad_crc),
                        bytes(bad_deflate), valid + b'invalid trailing data'):
            with self.subTest(payload=payload):
                result = self.run_jsonl(payload, '--gzip')
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertEqual(result.stdout, b'')
                self.assertIn(b'error:', result.stderr)
                self.assertNotIn(b'Traceback', result.stderr)

    def test_members_form_one_log_and_empty_member_has_zero_records(self):
        source = io.BytesIO(gzip.compress(b'{}\n') + gzip.compress(b'42\n'))
        self.assertEqual(toolkit.validate_gzip_json_lines(source), 2)
        self.assertFalse(source.closed)
        self.assertEqual(toolkit.validate_gzip_json_lines(io.BytesIO(gzip.compress(b''))), 0)
        self.assertEqual(toolkit.validate_gzip_json_lines(io.BytesIO()), 0)
        with self.assertRaisesRegex(ValueError, 'JSON Lines line 2:'):
            toolkit.validate_gzip_json_lines(io.BytesIO(
                gzip.compress(b'{}\n') + gzip.compress(b'NaN\n')))

    def test_api_uses_bounded_reads_and_keeps_source_open_after_failure(self):
        class BoundedSource(io.BytesIO):
            def read(self, size=-1):
                if size < 0:
                    raise AssertionError('unbounded compressed read')
                return super().read(size)

        source = BoundedSource(gzip.compress(b'{}\n' * 30000))
        self.assertEqual(toolkit.validate_gzip_json_lines(source), 30000)
        self.assertFalse(source.closed)
        for payload in (gzip.compress(b'NaN\n'), gzip.compress(b'{}\n')[:-1]):
            source = BoundedSource(payload)
            with self.assertRaises(ValueError):
                toolkit.validate_gzip_json_lines(source)
            self.assertFalse(source.closed)

    def test_embedded_binary_stdin_stays_open_and_text_stdin_is_rejected(self):
        binary = io.BytesIO(gzip.compress(b'{}\n'))
        source = type('Input', (), {'buffer': binary})()
        output, errors = io.StringIO(), io.StringIO()
        with patch('sys.stdin', source), contextlib.redirect_stdout(output):
            with contextlib.redirect_stderr(errors):
                self.assertEqual(toolkit.main(['jsonl', '-', '--gzip']), 0)
        self.assertFalse(binary.closed)
        self.assertEqual(output.getvalue() + errors.getvalue(), '')
        errors = io.StringIO()
        with patch('sys.stdin', io.StringIO('{}\n')), contextlib.redirect_stderr(errors):
            self.assertEqual(toolkit.main(['jsonl', '--gzip']), 1)
        self.assertIn('binary input stream', errors.getvalue())

    def test_missing_file_keeps_handled_error(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_jsonl(None, str(Path(directory) / 'missing.gz'), '--gzip')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, b'')
        self.assertIn(b'error:', result.stderr)


if __name__ == '__main__':
    unittest.main()
