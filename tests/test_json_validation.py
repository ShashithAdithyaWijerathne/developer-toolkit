"""Strict validation independent of JSON output rendering."""
import contextlib
import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import toolkit

ROOT = Path(__file__).resolve().parents[1]


class JsonValidationTests(unittest.TestCase):
    def run_json(self, payload, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / 'toolkit.py'), 'json', *args],
            input=payload, capture_output=True, timeout=10,
            env={**os.environ, 'PYTHONIOENCODING': 'ascii:strict'},
        )

    def test_check_does_not_render_a_formatted_document(self):
        # Prevent a future regression that allocates discarded output in --check.
        for options in ((), ('--sort-keys', '--ascii')):
            with self.subTest(options=options):
                output, errors = io.StringIO(), io.StringIO()
                with patch('toolkit.format_json', side_effect=AssertionError('unneeded rendering')):
                    with patch('sys.stdin', io.StringIO('{"x":[1.25,true,null]}')):
                        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                            self.assertEqual(toolkit.main(['json', '--check', *options]), 0)
                self.assertEqual(output.getvalue() + errors.getvalue(), '')

    def test_finite_float_boundaries_keep_numeric_semantics(self):
        text = '[1.7976931348623157e308,-1.7976931348623157e308,5e-324,-0.0,1e-999,2.5]'
        values = toolkit.parse_json(text)
        self.assertEqual(values, json.loads(text))
        self.assertTrue(all(math.isfinite(value) for value in values))
        self.assertEqual(math.copysign(1, values[3]), -1)
        self.assertEqual(json.loads(toolkit.format_json(text)), values)

    def test_overflow_is_rejected_during_parsing_at_any_position(self):
        for token in ('1e999', '-1e999', '1.7976931348623159e308'):
            for text in (token, '[' + token + ']', '{"nested":{"value":' + token + '}}'):
                with self.subTest(text=text):
                    with self.assertRaisesRegex(ValueError, 'float range'):
                        toolkit.parse_json(text)
                    with self.assertRaises(ValueError):
                        toolkit.format_json(text)

    def test_invalid_inputs_remain_errors_in_format_and_check_modes(self):
        payloads = (b'{', b'NaN', b'Infinity', b'-Infinity', b'{"x":1,"x":2}',
                    b'{"x":[1e999]}', b'{"x":"\xff"}', b'\xef\xbb\xbf\xef\xbb\xbf{}')
        for payload in payloads:
            for options in ((), ('--check',), ('--check', '--ascii', '--sort-keys')):
                with self.subTest(payload=payload, options=options):
                    result = self.run_json(payload, *options)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, b'')
                    self.assertIn(b'error:', result.stderr)
                    self.assertNotIn(b'Traceback', result.stderr)

    def test_file_and_stdin_checks_accept_same_bom_unicode_and_scalars(self):
        for text in ('null', 'true', '42', '[1.25,-0.0]', '{"name":"පොල් 🚀"}'):
            payload = b'\xef\xbb\xbf' + text.encode('utf-8')
            with self.subTest(text=text), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'input.json'
                path.write_bytes(payload)
                for args in ((str(path),), (), ('-',)):
                    result = self.run_json(payload, *args, '--check')
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout + result.stderr, b'')
                self.assertEqual(path.read_bytes(), payload)


if __name__ == '__main__':
    unittest.main()
