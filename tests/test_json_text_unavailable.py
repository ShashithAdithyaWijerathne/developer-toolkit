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

    def test_known_nonblocking_text_is_rejected_without_consuming_input(self):
        class NonblockingText(io.StringIO):
            def fileno(self):
                return 37

            def read(self, *args):
                raise AssertionError("must reject before consuming a prefix")

        for flags in ([], ["--check"], ["--compact"], ["--ascii"]):
            source = NonblockingText("{}")
            output, errors = io.StringIO(), io.StringIO()
            with patch("sys.stdin", source), patch("os.get_blocking", return_value=False, create=True):
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                    self.assertEqual(toolkit.main(["json", *flags]), 1)
            self.assertEqual(source.tell(), 0)
            self.assertFalse(source.closed)
            self.assertEqual(output.getvalue(), "")
            self.assertIn("JSON stdin requires a blocking input stream", errors.getvalue())

    def test_blocking_text_descriptor_accepts_bom(self):
        source = io.StringIO('\\ufeff{}')
        with patch("sys.stdin", source), patch.object(source, "fileno", return_value=37):
            with patch("os.get_blocking", return_value=True, create=True):
                self.assertEqual(toolkit.read_json_stdin(), "{}")
        self.assertFalse(source.closed)

    def test_valid_text_bom_still_formats(self):
        source = io.StringIO('\ufeff{"name":"සිංහල"}')
        output = io.StringIO()
        with patch("sys.stdin", source), contextlib.redirect_stdout(output):
            self.assertEqual(toolkit.main(["json", "--compact"]), 0)
        self.assertEqual(output.getvalue(), '{"name":"සිංහල"}\n')
        self.assertFalse(source.closed)
