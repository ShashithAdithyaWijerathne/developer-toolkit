"""Compressed sources must report unavailable input without decoder tracebacks."""
import contextlib
import gzip
import io
import unittest
from unittest.mock import patch

import toolkit


class PendingCompressed:
    def __init__(self, prefix):
        self.prefix = io.BytesIO(prefix)
        self.pending_reads = 0
        self.closed = False

    def read(self, size=-1):
        data = self.prefix.read(size)
        if data:
            return data
        self.pending_reads += 1
        return None


class GzipUnavailableTests(unittest.TestCase):
    def test_api_rejects_pending_header_or_input_after_complete_member(self):
        for prefix in (b'', gzip.compress(b'{}\n')):
            for limit in (None, 64):
                with self.subTest(prefix=prefix, limit=limit):
                    source = PendingCompressed(prefix)
                    with self.assertRaisesRegex(BlockingIOError, 'Input read would block'):
                        toolkit.validate_gzip_json_lines(source, max_line_bytes=limit)
                    self.assertEqual(source.pending_reads, 1)
                    self.assertFalse(source.closed)

    def test_cli_never_prints_partial_count(self):
        for prefix in (b'', gzip.compress(b'{}\n')):
            for count in (False, True):
                source = PendingCompressed(prefix)
                output, errors = io.StringIO(), io.StringIO()
                args = ['jsonl', '--gzip', '--max-line-bytes', '64']
                if count:
                    args.append('--count')
                with patch('sys.stdin', type('Input', (), {'buffer': source})()):
                    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                        self.assertEqual(toolkit.main(args), 1)
                self.assertEqual(output.getvalue(), '')
                self.assertIn('error: Input read would block', errors.getvalue())
                self.assertEqual(source.pending_reads, 1)
                self.assertFalse(source.closed)

    def test_empty_bytes_still_mean_eof_and_sources_remain_open(self):
        for content, count in ((b'', 0), (gzip.compress(b'{}\n42\n'), 2)):
            source = io.BytesIO(content)
            self.assertEqual(toolkit.validate_gzip_json_lines(source), count)
            self.assertFalse(source.closed)
