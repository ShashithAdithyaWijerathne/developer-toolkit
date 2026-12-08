"""Descriptor-backed JSON Lines input must not confuse would-block with EOF."""
import contextlib
import gzip
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import toolkit

ROOT = Path(__file__).resolve().parents[1]


class JsonLinesBlockingTests(unittest.TestCase):
    def test_nonblocking_descriptor_is_rejected_before_any_read(self):
        class UnreadableSource:
            closed = False

            def fileno(self):
                return 37

            def read(self, *args):
                raise AssertionError('read from nonblocking source')

            def readline(self, *args):
                raise AssertionError('readline from nonblocking source')

            def __iter__(self):
                raise AssertionError('iterated nonblocking source')

        for validate in (toolkit.validate_json_lines, toolkit.validate_gzip_json_lines):
            for limit in (None, 64):
                source = UnreadableSource()
                with self.subTest(validate=validate.__name__, limit=limit):
                    with patch('os.get_blocking', return_value=False, create=True) as probe:
                        with self.assertRaisesRegex(BlockingIOError, 'blocking input stream'):
                            validate(source, max_line_bytes=limit)
                    probe.assert_called_once_with(37)
                    self.assertFalse(source.closed)

    def test_cli_reports_handled_error_and_keeps_stdin_open(self):
        source = io.BytesIO()
        stdin = type('Input', (), {'buffer': source})()
        for extra in ([], ['--gzip'], ['--max-line-bytes', '64'],
                      ['--gzip', '--max-line-bytes', '64']):
            output, errors = io.StringIO(), io.StringIO()
            with patch('sys.stdin', stdin), patch('os.get_blocking', return_value=False, create=True):
                with patch.object(source, 'fileno', return_value=37):
                    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                        self.assertEqual(toolkit.main(['jsonl', *extra]), 1)
            self.assertEqual(output.getvalue(), '')
            self.assertIn('error: JSON Lines requires a blocking input stream', errors.getvalue())
            self.assertFalse(source.closed)

    def test_streams_without_probe_support_retain_validation(self):
        for probe in (None, unittest.mock.Mock(side_effect=OSError('unsupported descriptor'))):
            for compressed in (False, True):
                payload = gzip.compress(b'{}\n') if compressed else b'{}\n'
                source = io.BytesIO(payload)
                validate = toolkit.validate_gzip_json_lines if compressed else toolkit.validate_json_lines
                with patch('os.get_blocking', probe, create=True):
                    with patch.object(source, 'fileno', return_value=37):
                        self.assertEqual(validate(source, max_line_bytes=64), 1)
                self.assertFalse(source.closed)
        self.assertEqual(toolkit.validate_json_lines(iter(['{}\n', '42\n'])), 2)

    @unittest.skipUnless(os.name == 'posix' and hasattr(os, 'set_blocking'),
                         'requires POSIX nonblocking pipes')
    def test_real_open_pipes_fail_cleanly_before_or_after_available_records(self):
        for compressed in (False, True):
            for limit in (None, 64):
                for available in (False, True):
                    args = ['jsonl'] + (['--gzip'] if compressed else [])
                    if limit is not None:
                        args += ['--max-line-bytes', str(limit)]
                    payload = (gzip.compress(b'{}\n') if compressed else b'{}\n') if available else b''
                    with self.subTest(args=args, available=available):
                        read_fd, write_fd = os.pipe()
                        try:
                            os.set_blocking(read_fd, False)
                            if payload:
                                os.write(write_fd, payload)
                            with os.fdopen(read_fd, 'rb') as source:
                                result = subprocess.run(
                                    [sys.executable, str(ROOT / 'toolkit.py'), *args],
                                    stdin=source, capture_output=True, timeout=10,
                                )
                                self.assertEqual(result.returncode, 1)
                                self.assertEqual(result.stdout, b'')
                                self.assertIn(b'blocking input stream', result.stderr)
                                self.assertNotIn(b'Traceback', result.stderr)
                                self.assertNotIn(b'Exception ignored', result.stderr)
                                if payload:
                                    self.assertEqual(os.read(source.fileno(), len(payload)), payload)
                        finally:
                            os.close(write_fd)


if __name__ == '__main__':
    unittest.main()
