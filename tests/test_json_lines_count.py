"""Counts are emitted only for completely validated JSON Lines streams."""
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


class JsonLinesCountTests(unittest.TestCase):
    def run_cli(self, payload, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / 'toolkit.py'), 'jsonl', *args, '--count'],
            input=payload, capture_output=True, timeout=10,
            env={**os.environ, 'PYTHONIOENCODING': 'ascii:strict'},
        )

    def test_file_stdin_and_gzip_counts_include_unterminated_unicode_records(self):
        cases = [(b'', 0), (b'{}\n', 1),
                 ('{"name":"පොල්"}\r\n[1,true]\r\n"escaped\\ntext"\r\n42'.encode('utf-8'), 4)]
        for payload, count in cases:
            for compressed in (False, True):
                data = gzip.compress(payload) if compressed else payload
                extra = ['--gzip'] if compressed else []
                with self.subTest(count=count, gzip=compressed), tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / 'records with spaces'
                    path.write_bytes(data)
                    for source in ([], ['-'], [str(path)]):
                        result = self.run_cli(data, *source, *extra, '--max-line-bytes', '128')
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(result.stdout, str(count).encode('ascii') + os.linesep.encode('ascii'))
                        self.assertEqual(result.stderr, b'')
                    self.assertEqual(path.read_bytes(), data)

    def test_require_records_for_files_and_stdin_in_plain_and_gzip_mode(self):
        for payload in (b'', b'null', b'{}\nNaN\n'):
            for compressed in (False, True):
                data = gzip.compress(payload) if compressed else payload
                options = ['--gzip'] if compressed else []
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / 'export.jsonl'
                    path.write_bytes(data)
                    for source in ('-', str(path)):
                        with self.subTest(payload=payload, gzip=compressed, source=source):
                            result = self.run_cli(data, source, *options, '--require-records')
                            if payload == b'null':
                                self.assertEqual(result.returncode, 0, result.stderr)
                                self.assertEqual(result.stdout.splitlines(), [b'1'])
                                self.assertEqual(result.stderr, b'')
                            else:
                                self.assertEqual(result.returncode, 1, result.stderr)
                                self.assertEqual(result.stdout, b'')
                                diagnostic = (b'Expected at least one JSON Lines record'
                                              if not payload else b'JSON Lines line 2')
                                self.assertIn(diagnostic, result.stderr)

    def test_expected_count_matches_or_rejects_complete_exports(self):
        for payload, actual in ((b'', 0), (b'{}\r\n42', 2)):
            for compressed in (False, True):
                data = gzip.compress(payload) if compressed else payload
                options = ['--gzip'] if compressed else []
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / 'export.jsonl'
                    path.write_bytes(data)
                    for source in ('-', str(path)):
                        for expected in {0, actual, actual + 1}:
                            with self.subTest(actual=actual, expected=expected,
                                              gzip=compressed, source=source):
                                result = self.run_cli(data, source, *options,
                                                      '--expect-records', str(expected))
                                if expected == actual:
                                    self.assertEqual(result.returncode, 0, result.stderr)
                                    self.assertEqual(result.stdout.splitlines(),
                                                     [str(actual).encode('ascii')])
                                    self.assertEqual(result.stderr, b'')
                                else:
                                    self.assertEqual(result.returncode, 1, result.stderr)
                                    self.assertEqual(result.stdout, b'')
                                    self.assertIn(
                                        f'Expected {expected} JSON Lines records, got {actual}'.encode('ascii'),
                                        result.stderr,
                                    )

    def test_expected_count_preserves_validation_errors_and_silent_success(self):
        result = self.run_cli(b'{}\nNaN', '--expect-records', '0')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b'JSON Lines line 2', result.stderr)
        self.assertEqual(result.stdout, b'')
        result = self.run_cli(gzip.compress(b'{}\n')[:-1], '--gzip',
                              '--expect-records', '0')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b'Invalid gzip input', result.stderr)
        self.assertEqual(result.stdout, b'')
        with patch('sys.stdin', io.StringIO('{}\n')), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(toolkit.main(['jsonl', '--expect-records', '1']), 0)
        self.assertEqual(output.getvalue(), '')

    def test_contradictory_record_counts_fail_before_input_access(self):
        for source in ("-", "export.jsonl"):
            for gzip_args in ([], ["--gzip"]):
                with self.subTest(source=source, gzip=gzip_args):
                    with patch("toolkit.Path.open", side_effect=AssertionError("opened input")), \
                         patch("toolkit.sys.stdin", object()), \
                         contextlib.redirect_stdout(io.StringIO()) as stdout, \
                         contextlib.redirect_stderr(io.StringIO()) as stderr:
                        with self.assertRaises(SystemExit) as error:
                            toolkit.main(["jsonl", source, *gzip_args, "--count",
                                          "--require-records", "--expect-records", "0"])
                    self.assertEqual(error.exception.code, 2)
                    self.assertEqual(stdout.getvalue(), "")
                    self.assertIn("--expect-records 0 cannot be combined with --require-records",
                                  stderr.getvalue())

    def test_invalid_expected_counts_are_argument_errors(self):
        for invalid in ('-1', '1.5', 'abc', '1_000'):
            with self.subTest(invalid=invalid):
                result = self.run_cli(None, 'missing.jsonl', '--expect-records', invalid)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b'')
                self.assertIn(b'expected a nonnegative integer', result.stderr)

    def test_invalid_records_limits_and_gzip_trailers_never_print_partial_counts(self):
        cases = [(b'{}\nNaN\n', []), (b'{}\n\n', []),
                 (b'{}\n{"x":1,"x":2}', []), (b'{}\n"\xff"', []),
                 (b'{}\n\xef\xbb\xbf{}', []), (b'{}\n"too large"', ['--max-line-bytes', '4'])]
        for payload, options in cases:
            for compressed in (False, True):
                data = gzip.compress(payload) if compressed else payload
                result = self.run_cli(data, *(['--gzip'] if compressed else []), *options)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertEqual(result.stdout, b'')
                self.assertIn(b'error:', result.stderr)
        valid = gzip.compress(b'{}\n42\n')
        corrupt = bytearray(valid)
        corrupt[-8] ^= 1  # Fail the CRC after otherwise valid records.
        for payload in (valid[:-1], bytes(corrupt)):
            result = self.run_cli(payload, '--gzip')
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, b'')
            self.assertIn(b'error:', result.stderr)
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_cli(None, str(Path(directory) / 'missing'))
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, b'')

    def test_incremental_count_waits_until_eof_and_keeps_caller_streams_open(self):
        output, errors = io.StringIO(), io.StringIO()
        class Lines:
            def __iter__(self):
                for _ in range(10000):
                    if output.getvalue():
                        raise AssertionError('count emitted before EOF')
                    yield '{}\n'
        with patch('sys.stdin', Lines()), contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            self.assertEqual(toolkit.main(['jsonl', '--count']), 0)
        self.assertEqual(output.getvalue(), '10000\n')
        self.assertEqual(errors.getvalue(), '')
        for source in (io.StringIO('{}\n42'), io.BytesIO(b'{}\n42')):
            stdin = source if isinstance(source, io.StringIO) else type('Input', (), {'buffer': source})()
            output = io.StringIO()
            with patch('sys.stdin', stdin), contextlib.redirect_stdout(output):
                self.assertEqual(toolkit.main(['jsonl', '--count']), 0)
            self.assertEqual(output.getvalue(), '2\n')
            self.assertFalse(source.closed)

    def test_read_failure_after_valid_record_has_no_count(self):
        class BrokenLines:
            def __iter__(self):
                yield '{}\n'
                raise OSError('record source failed')
        output, errors = io.StringIO(), io.StringIO()
        with patch('sys.stdin', BrokenLines()), contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            self.assertEqual(toolkit.main(['jsonl', '--count']), 1)
        self.assertEqual(output.getvalue(), '')
        self.assertIn('record source failed', errors.getvalue())


if __name__ == '__main__':
    unittest.main()
