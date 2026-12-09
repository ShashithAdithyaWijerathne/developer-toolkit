"""A valid available prefix does not prove EOF on a nonblocking JSON pipe."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import toolkit

ROOT = Path(__file__).resolve().parents[1]


class JsonStdinBlockingTests(unittest.TestCase):
    def test_known_nonblocking_stdin_is_rejected_before_read_or_output(self):
        class UnreadableSource(io.BytesIO):
            def fileno(self):
                return 37

            def read(self, *args):
                raise AssertionError('nonblocking source consumed')

        for extra in ([], ['--check'], ['--compact'], ['--ascii', '--sort-keys']):
            with self.subTest(extra=extra):
                source = UnreadableSource(b'{}')
                stdin = type('Input', (), {'buffer': source})()
                output, errors = io.StringIO(), io.StringIO()
                with patch('sys.stdin', stdin), patch('os.get_blocking', return_value=False, create=True) as probe:
                    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                        self.assertEqual(toolkit.main(['json', *extra]), 1)
                probe.assert_called_once_with(37)
                self.assertEqual(output.getvalue(), '')
                self.assertIn('error: JSON stdin requires a blocking input stream', errors.getvalue())
                self.assertEqual(source.tell(), 0)
                self.assertFalse(source.closed)

    def test_blocking_or_unqueryable_streams_keep_utf8_bom_behavior(self):
        payload = '\ufeff{"message":"පොල්"}'.encode('utf-8')
        for probe in (None, Mock(return_value=True), Mock(side_effect=OSError('unsupported descriptor'))):
            source = io.BytesIO(payload)
            stdin = type('Input', (), {'buffer': source})()
            with self.subTest(probe=probe), patch('sys.stdin', stdin):
                with patch.object(source, 'fileno', return_value=37), patch('os.get_blocking', probe, create=True):
                    self.assertEqual(toolkit.read_json_stdin(), payload.decode('utf-8-sig'))
            self.assertFalse(source.closed)
        text = io.StringIO('\ufeff{"message":"පොල්"}')
        with patch('sys.stdin', text):
            self.assertEqual(toolkit.read_json_stdin(), '{"message":"පොල්"}')
        self.assertFalse(text.closed)

    @unittest.skipUnless(os.name == 'posix' and hasattr(os, 'set_blocking'),
                         'requires POSIX nonblocking pipes')
    def test_open_pipe_never_reports_an_available_prefix_as_complete(self):
        for extra in ([], ['--check'], ['--compact']):
            for payload in (b'', b'{}', b'null', b'\xef\xbb\xbf{}'):
                with self.subTest(extra=extra, payload=payload):
                    read_fd, write_fd = os.pipe()
                    try:
                        os.set_blocking(read_fd, False)
                        if payload:
                            os.write(write_fd, payload)
                        with os.fdopen(read_fd, 'rb') as source:
                            result = subprocess.run(
                                [sys.executable, str(ROOT / 'toolkit.py'), 'json', *extra],
                                stdin=source, capture_output=True, timeout=10,
                            )
                            self.assertEqual(result.returncode, 1)
                            self.assertEqual(result.stdout, b'')
                            self.assertIn(b'JSON stdin requires a blocking input stream', result.stderr)
                            self.assertNotIn(b'Traceback', result.stderr)
                            self.assertNotIn(b'Exception ignored', result.stderr)
                            if payload:
                                self.assertEqual(os.read(source.fileno(), len(payload)), payload)
                    finally:
                        os.close(write_fd)


if __name__ == '__main__':
    unittest.main()
