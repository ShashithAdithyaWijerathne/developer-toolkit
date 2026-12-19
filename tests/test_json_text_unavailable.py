import contextlib
import io
import unittest
from unittest.mock import patch
import toolkit


class TextInputTests(unittest.TestCase):
    def test_unavailable_text_input_is_handled_without_closing_stream(self):
        class Unavailable(io.StringIO):
            def read(self, *args):
                return None

        for flags in ([], ["--check"]):
            source = Unavailable()
            output, errors = io.StringIO(), io.StringIO()
            with patch("sys.stdin", source), contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                self.assertEqual(toolkit.main(["json", *flags]), 1)
            self.assertEqual(output.getvalue(), "")
            self.assertIn("Input read would block", errors.getvalue())
            self.assertFalse(source.closed)

    def test_valid_text_bom_still_formats(self):
        source = io.StringIO('\ufeff{"name":"සිංහල"}')
        output = io.StringIO()
        with patch("sys.stdin", source), contextlib.redirect_stdout(output):
            self.assertEqual(toolkit.main(["json", "--compact"]), 0)
        self.assertEqual(output.getvalue(), '{"name":"සිංහල"}\n')
        self.assertFalse(source.closed)
