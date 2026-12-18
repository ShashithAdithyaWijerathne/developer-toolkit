"""Handled errors remain usable with caller-supplied strict stderr codecs."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest

import toolkit


class ErrorEncodingTests(unittest.TestCase):
    def test_unicode_missing_file_errors_preserve_exit_and_stream_ownership(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = str(Path(directory) / 'missing-අ-😀.json')
            for command in ('json', 'jsonl', 'sha256'):
                for encoding in ('ascii', 'cp1252', 'utf-8'):
                    with self.subTest(command=command, encoding=encoding):
                        sink = io.BytesIO()
                        errors = io.TextIOWrapper(sink, encoding=encoding, errors='strict')
                        output = io.StringIO()
                        try:
                            with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(output):
                                self.assertEqual(toolkit.main([command, missing]), 1)
                            errors.flush()
                            diagnostic = sink.getvalue().decode(encoding)
                            self.assertTrue(diagnostic.startswith('error: '))
                            self.assertEqual(output.getvalue(), '')
                            self.assertNotIn('Traceback', diagnostic)
                            if encoding == 'utf-8':
                                self.assertIn('අ', diagnostic)
                            else:
                                self.assertIn('\\u0d85', diagnostic)
                                self.assertIn('\\U0001f600', diagnostic)
                            self.assertFalse(errors.closed)
                            self.assertFalse(output.closed)
                        finally:
                            errors.detach()
