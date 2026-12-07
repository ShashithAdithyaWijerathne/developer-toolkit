"""Would-block reads are errors, not EOF or unhandled implementation failures."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import toolkit

ROOT = Path(__file__).resolve().parents[1]


class ScriptedSource(io.BytesIO):
    def __init__(self, responses):
        super().__init__()
        self.responses = iter(responses)
        self.sizes = []

    def read(self, size=-1):
        self.sizes.append(size)
        result = next(self.responses)
        if isinstance(result, Exception):
            raise result
        return result


class InputReadinessTests(unittest.TestCase):
    def test_checksum_api_rejects_none_before_or_after_data_without_retrying(self):
        for responses in ([None], [b'abc', None]):
            with self.subTest(responses=responses):
                source = ScriptedSource(responses)
                with self.assertRaisesRegex(BlockingIOError, 'Input read would block'):
                    toolkit.sha256_stream(source)
                self.assertEqual(source.sizes, [1024 * 1024] * len(responses))
                self.assertFalse(source.closed)

    def test_checksum_cli_reports_error_without_digest_or_closing_stdin(self):
        for extra in ([], ['--expect', 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855']):
            source = ScriptedSource([None])
            stdin = type('Input', (), {'buffer': source})()
            output, errors = io.StringIO(), io.StringIO()
            with patch('sys.stdin', stdin), contextlib.redirect_stdout(output):
                with contextlib.redirect_stderr(errors):
                    self.assertEqual(toolkit.main(['sha256', '-', *extra]), 1)
            self.assertEqual(output.getvalue(), '')
            self.assertIn('error: Input read would block', errors.getvalue())
            self.assertEqual(len(source.sizes), 1)
            self.assertFalse(source.closed)

    def test_json_none_read_has_handled_error_in_format_and_check_modes(self):
        for extra in ([], ['--check'], ['--compact', '--ascii']):
            source = ScriptedSource([None])
            stdin = type('Input', (), {'buffer': source})()
            output, errors = io.StringIO(), io.StringIO()
            with patch('sys.stdin', stdin), contextlib.redirect_stdout(output):
                with contextlib.redirect_stderr(errors):
                    self.assertEqual(toolkit.main(['json', '-', *extra]), 1)
            self.assertEqual(output.getvalue(), '')
            self.assertIn('error: Input read would block', errors.getvalue())
            self.assertEqual(source.sizes, [-1])
            self.assertFalse(source.closed)

    def test_existing_blocking_io_errors_remain_handled_without_retry(self):
        for args in (['json'], ['json', '--check'], ['sha256', '-']):
            source = ScriptedSource([BlockingIOError('simulated pending input')])
            stdin = type('Input', (), {'buffer': source})()
            output, errors = io.StringIO(), io.StringIO()
            with patch('sys.stdin', stdin), contextlib.redirect_stdout(output):
                with contextlib.redirect_stderr(errors):
                    self.assertEqual(toolkit.main(args), 1)
            self.assertEqual(output.getvalue(), '')
            self.assertIn('simulated pending input', errors.getvalue())
            self.assertEqual(len(source.sizes), 1)
            self.assertFalse(source.closed)

    @unittest.skipUnless(os.name == 'posix' and hasattr(os, 'set_blocking'),
                         'requires POSIX nonblocking pipes')
    def test_real_nonblocking_pipe_has_clean_error_exit(self):
        for args in (['json'], ['json', '--check'], ['sha256', '-']):
            with self.subTest(args=args):
                read_fd, write_fd = os.pipe()
                try:
                    # Keep the writer open: no bytes available is not EOF.
                    with os.fdopen(read_fd, 'rb') as source:
                        os.set_blocking(read_fd, False)
                        result = subprocess.run(
                            [sys.executable, str(ROOT / 'toolkit.py'), *args],
                            stdin=source, capture_output=True, timeout=10,
                        )
                finally:
                    os.close(write_fd)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, b'')
                self.assertIn(b'error:', result.stderr)
                self.assertNotIn(b'Traceback', result.stderr)
                self.assertNotIn(b'Exception ignored', result.stderr)


if __name__ == '__main__':
    unittest.main()
