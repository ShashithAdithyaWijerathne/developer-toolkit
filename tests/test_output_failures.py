"""Buffered output failures must be reported before interpreter shutdown."""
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


class DeferredFailure:
    def __init__(self):
        self.buffer = io.StringIO()
        self.flush_calls = 0

    def write(self, text):
        return self.buffer.write(text)

    def flush(self):
        self.flush_calls += 1
        raise OSError('simulated delayed output failure')

    def close(self):
        self.buffer.close()


class OutputFailureTests(unittest.TestCase):
    def test_json_flush_failure_returns_error_without_closing_caller_stream(self):
        for options in ((), ('--ascii',), ('--compact',)):
            with self.subTest(options=options):
                output, errors = DeferredFailure(), io.StringIO()
                with patch('sys.stdin', io.StringIO('{"x":1}')):
                    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                        result = toolkit.main(['json', *options])
                self.assertEqual(result, 1)
                self.assertIn('error: simulated delayed output failure', errors.getvalue())
                self.assertEqual(output.flush_calls, 1)
                self.assertFalse(output.buffer.closed)

    def test_checksum_flush_failure_returns_error_without_closing_caller_stream(self):
        output, errors = DeferredFailure(), io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'sample.bin'
            path.write_bytes(b'abc')
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                result = toolkit.main(['sha256', str(path)])
        self.assertEqual(result, 1)
        self.assertIn('error: simulated delayed output failure', errors.getvalue())
        self.assertEqual(output.flush_calls, 1)
        self.assertFalse(output.buffer.closed)

    def test_jsonl_count_output_errors_preserve_caller_streams(self):
        class ImmediateFailure(DeferredFailure):
            def write(self, text):
                raise BrokenPipeError('simulated count write failure')

        for compressed in (False, True):
            for failure in (ImmediateFailure, DeferredFailure):
                source = io.BytesIO(gzip.compress(b'{}\n42') if compressed else b'{}\n42')
                output, errors = failure(), io.StringIO()
                stdin = type('Input', (), {'buffer': source})()
                options = ['--gzip'] if compressed else []
                with patch('sys.stdin', stdin), contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                    self.assertEqual(toolkit.main(['jsonl', '--count', *options]), 1)
                self.assertIn('error:', errors.getvalue())
                self.assertFalse(source.closed)
                self.assertFalse(output.buffer.closed)
                self.assertEqual(output.flush_calls, 0 if failure is ImmediateFailure else 1)

    def test_short_writes_fail_without_retrying_or_closing_caller_stdout(self):
        class ShortOutput(io.StringIO):
            def write(self, text):
                return super().write(text[:1])

        for args, data in (
            (['json', '--compact'], b'{"ok":true}'),
            (['jsonl', '--count'], b'{}\n'),
            (['sha256', '-'], b'abc'),
        ):
            with self.subTest(args=args):
                source = io.BytesIO(data)
                stdin = type('Input', (), {'buffer': source})()
                output, errors = ShortOutput(), io.StringIO()
                with patch('sys.stdin', stdin), contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                    self.assertEqual(toolkit.main(args), 1)
                self.assertIn('Incomplete write to stdout', errors.getvalue())
                self.assertEqual(len(output.getvalue()), 1)
                self.assertFalse(output.closed)
                self.assertFalse(source.closed)

    def test_silent_check_does_not_touch_or_flush_stdout(self):
        output, errors = DeferredFailure(), io.StringIO()
        with patch('sys.stdin', io.StringIO('{"x":1}')):
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                result = toolkit.main(['json', '--check'])
        self.assertEqual(result, 0)
        self.assertEqual(output.buffer.getvalue() + errors.getvalue(), '')
        self.assertEqual(output.flush_calls, 0)
        self.assertFalse(output.buffer.closed)

    def assert_output_error(self, result):
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b'error:', result.stderr)
        self.assertNotIn(b'Exception ignored', result.stderr)
        self.assertNotIn(b'Traceback', result.stderr)

    def test_real_closed_pipe_has_clean_error_exit(self):
        for arguments, payload in ((['json'], b'{}'), (['json', '--compact'], b'{}'),
                                   (['sha256', '-'], b'abc'), (['jsonl', '--count'], b'{}\n')):
            with self.subTest(arguments=arguments):
                read_fd, write_fd = os.pipe()
                os.close(read_fd)
                with os.fdopen(write_fd, 'wb') as destination:
                    result = subprocess.run(
                        [sys.executable, str(ROOT / 'toolkit.py'), *arguments],
                        input=payload, stdout=destination, stderr=subprocess.PIPE,
                        timeout=10, check=False,
                    )
                self.assert_output_error(result)

    @unittest.skipUnless(Path('/dev/full').exists(), '/dev/full is unavailable')
    def test_full_destination_has_clean_error_exit(self):
        for arguments, payload in ((['json'], b'{}'), (['json', '--compact'], b'{}'),
                                   (['sha256', '-'], b'abc'), (['jsonl', '--count'], b'{}\n')):
            with self.subTest(arguments=arguments), open('/dev/full', 'wb') as destination:
                result = subprocess.run(
                    [sys.executable, str(ROOT / 'toolkit.py'), *arguments],
                    input=payload, stdout=destination, stderr=subprocess.PIPE,
                    timeout=10, check=False,
                )
                self.assert_output_error(result)


if __name__ == '__main__':
    unittest.main()
