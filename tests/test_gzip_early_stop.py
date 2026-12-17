"""Raw blocking sources must not be filled past an available bad record."""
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


class OpenSource(io.BytesIO):
    def read(self, size=-1):
        if self.tell() == len(self.getvalue()):
            raise AssertionError("read past available invalid record")
        return super().read(size)


class GzipEarlyStopTests(unittest.TestCase):
    def test_invalid_or_oversized_record_stops_without_filling_body_read(self):
        for payload, limit, message in (
            (b'not-json\n', None, 'JSON Lines line 1'),
            (b'"long record"\n', 3, 'Line exceeds 3 bytes'),
        ):
            with self.subTest(limit=limit):
                source = OpenSource(gzip.compress(payload))
                with self.assertRaisesRegex(ValueError, message):
                    toolkit.validate_gzip_json_lines(source, max_line_bytes=limit)
                self.assertFalse(source.closed)

    def test_cli_reports_record_error_without_count_or_extra_read(self):
        source = OpenSource(gzip.compress(b'{}\nnot-json\n'))
        output, errors = io.StringIO(), io.StringIO()
        with patch('sys.stdin', type('Input', (), {'buffer': source})()):
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                self.assertEqual(toolkit.main(['jsonl', '--gzip', '--count']), 1)
        self.assertEqual(output.getvalue(), '')
        self.assertIn('JSON Lines line 2', errors.getvalue())
        self.assertFalse(source.closed)

    @unittest.skipUnless(os.name == 'posix', 'Raw inherited pipe test requires POSIX')
    def test_raw_pipe_fails_while_writer_remains_open(self):
        for limit in (None, 3):
            with self.subTest(limit=limit):
                reader, writer = os.pipe()
                process = None
                try:
                    os.write(writer, gzip.compress(b'not-json\n'))
                    code = (
                        'import toolkit\n'
                        'source = open(0, "rb", buffering=0)\n'
                        'try:\n'
                        f' toolkit.validate_gzip_json_lines(source, max_line_bytes={limit!r})\n'
                        'except ValueError as error:\n'
                        ' print(error)\n'
                        ' raise SystemExit(1)\n'
                    )
                    process = subprocess.Popen(
                        [sys.executable, '-c', code], cwd=ROOT, stdin=reader,
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    )
                    os.close(reader)
                    reader = None
                    # Keep the writer open through communicate to distinguish
                    # prompt rejection from validation after a producer's EOF.
                    output, errors = process.communicate(timeout=10)
                    self.assertEqual(process.returncode, 1, errors)
                    self.assertIn(b'JSON Lines line 1', output)
                    self.assertEqual(errors, b'')
                finally:
                    if process is not None and process.poll() is None:
                        process.kill()
                        process.communicate()
                    if reader is not None:
                        os.close(reader)
                    os.close(writer)
