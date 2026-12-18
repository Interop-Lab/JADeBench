"""Regression tests for the release scanner using synthetic files only."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check_release_safety as scanner


class ReleaseSafetyTest(unittest.TestCase):
    def scan(self, suffix, text):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ("sample" + suffix)).write_text(text, encoding="utf-8")
            errors = io.StringIO()
            with patch.object(scanner, "ROOT", root), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(errors):
                status = scanner.main()
            return status, errors.getvalue()

    def test_artifact_formats(self):
        for suffix in (".log", ".csv", ".json", ".txt"):
            for item, diagnostic in (
                ("sk" + "-" + "x" * 32, "possible credential"),
                ("Bearer " + "a" * 32, "possible credential"),
                ("api_key=" + '"' + "x" * 24 + '"', "possible credential"),
                ("/home/" + "sample/project", "machine-specific absolute path"),
                ("/Users/" + "sample/project", "machine-specific absolute path"),
                ("C:" + r"\\Users\\sample\\work", "machine-specific absolute path"),
                ("LAPTOP-" + "ABCD1234", "machine identifier"),
                ("USERNAME=" + "sample", "machine identifier"),
                ("sample" + "@node:/work", "machine identifier"),
            ):
                with self.subTest(suffix=suffix, diagnostic=diagnostic):
                    status, errors = self.scan(suffix, item)
                    self.assertEqual(status, 1)
                    self.assertIn(diagnostic, errors)
                    self.assertNotIn(item, errors)

    def test_redacted_examples(self):
        for suffix in (".log", ".csv"):
            status, errors = self.scan(suffix, 'OPENAI_API_KEY=[redacted]\nuser@example.com\n')
            self.assertEqual((status, errors), (0, ""))


if __name__ == "__main__":
    unittest.main()
