"""Unavailable embedded line reads must not produce counts or tracebacks."""
import contextlib
import io
import unittest
from unittest.mock import patch

import toolkit


class PendingLines:
    """A caller-owned binary line source without a queryable descriptor."""

    def __init__(self, records):
        self.records = iter(records)
        self.reads = []
        self.closed = False

    def __iter__(self):
        return self

    def __next__(self):
        self.reads.append(None)
        return next(self.records)

    def readline(self, size):
        self.reads.append(size)
        return next(self.records)

    def close(self):
        self.closed = True


class UnavailableJsonLinesTests(unittest.TestCase):
    def test_api_unavailable_lines_fail_before_or_after_valid_records(self):
        for limit in (None, 64):
            for prefix in ([], [b'{}\n']):
                with self.subTest(limit=limit, prefix=prefix):
                    source = PendingLines([*prefix, None, b'42\n'])
                    with self.assertRaisesRegex(BlockingIOError, 'Input read would block'):
                        toolkit.validate_json_lines(source, max_line_bytes=limit)
                    self.assertEqual(source.reads, [None if limit is None else 65]
                                     * (len(prefix) + 1))
                    self.assertFalse(source.closed)

    def test_cli_reports_unavailable_input_without_a_partial_count(self):
        for limited in (False, True):
            for count in (False, True):
                for prefix in ([], [b'{}\n']):
                    with self.subTest(limited=limited, count=count, prefix=prefix):
                        source = PendingLines([*prefix, None, b'42\n'])
                        stdin = type('Input', (), {'buffer': source})()
                        output, errors = io.StringIO(), io.StringIO()
                        args = ['jsonl']
                        if limited:
                            args += ['--max-line-bytes', '64']
                        if count:
                            args += ['--count']
                        with patch('sys.stdin', stdin), contextlib.redirect_stdout(output):
                            with contextlib.redirect_stderr(errors):
                                self.assertEqual(toolkit.main(args), 1)
                        self.assertEqual(output.getvalue(), '')
                        self.assertIn('error: Input read would block', errors.getvalue())
                        self.assertEqual(len(source.reads), len(prefix) + 1)
                        self.assertFalse(source.closed)

    def test_empty_byte_line_result_remains_eof_with_a_limit(self):
        source = PendingLines([b'{}\n', b''])
        self.assertEqual(toolkit.validate_json_lines(source, max_line_bytes=64), 1)
        self.assertFalse(source.closed)


if __name__ == '__main__':
    unittest.main()
