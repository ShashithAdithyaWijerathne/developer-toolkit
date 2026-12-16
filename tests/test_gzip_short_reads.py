"""Blocking streams can return short positive reads even for valid gzip."""
import contextlib
import gzip
import io
import unittest
from unittest.mock import patch

import toolkit


class ShortInput(io.BytesIO):
    def read(self, size=-1):
        return super().read(min(size, 1) if size >= 0 else 1)


class GzipShortReadsTests(unittest.TestCase):
    def test_valid_members_and_limits(self):
        data = gzip.compress(b'{}\n') + gzip.compress(b'42\n')
        for limit in (None, 3):
            source = ShortInput(data)
            self.assertEqual(toolkit.validate_gzip_json_lines(source, max_line_bytes=limit), 2)
            self.assertFalse(source.closed)

    def test_cli_count_after_full_success(self):
        source = ShortInput(gzip.compress(b'{}\n42'))
        output, errors = io.StringIO(), io.StringIO()
        with patch('sys.stdin', type('Input', (), {'buffer': source})()):
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                self.assertEqual(toolkit.main(['jsonl', '--gzip', '--count']), 0)
        self.assertEqual(output.getvalue(), '2\n')
        self.assertEqual(errors.getvalue(), '')
        self.assertFalse(source.closed)

    def test_truncated_trailer_is_still_rejected(self):
        source = ShortInput(gzip.compress(b'{}\n')[:-1])
        with self.assertRaises(ValueError):
            toolkit.validate_gzip_json_lines(source)
        self.assertFalse(source.closed)

    def test_pending_after_partial_header_is_not_retried(self):
        source = type('Pending', (), {'read': unittest.mock.Mock(side_effect=[b'\x1f', None])})()
        with self.assertRaises(BlockingIOError):
            toolkit.validate_gzip_json_lines(source)
        self.assertEqual(source.read.call_count, 2)

    def test_oversized_and_invalid_records_remain_errors(self):
        for data in (b'{}\n', b'x\n'):
            source = ShortInput(gzip.compress(data))
            with self.assertRaises(ValueError):
                toolkit.validate_gzip_json_lines(source, max_line_bytes=2)
            self.assertFalse(source.closed)
