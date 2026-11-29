"""
test_readaloud.py - read-aloud text and check against expected output

Produces the test PDF (sample_pdf.py), sends it through readaloud.py like narrate.sh
does, then through check.py, and compares both outputs character by character with
tests/expected/. Narration stays out: it needs MLX and about 3 GB of models, the
read-aloud text only PyMuPDF.

Usage:
    .venv/bin/python -m unittest discover -s tests -v
    UPDATE_EXPECTED=1 .venv/bin/python -m unittest discover -s tests

UPDATE_EXPECTED=1 rewrites the expected output after an intended change to the
read-aloud text. Read the difference with git diff afterwards: every changed line
must be exactly that change, otherwise it is a bug.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from sample_pdf import generate

REPO = Path(__file__).resolve().parent.parent
EXPECTED = REPO / "tests" / "expected"
UPDATE = os.environ.get("UPDATE_EXPECTED") == "1"


def _tool(name: str, *args: str) -> str:
    run = subprocess.run([sys.executable, str(REPO / "tools" / name), *args],
                         capture_output=True, text=True, check=False)
    if run.returncode != 0:
        raise AssertionError(f"{name} ended with {run.returncode}:\n{run.stderr}")
    return run.stdout


class ReadAloud(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        pdf = tmp / "sample.pdf"
        generate(pdf)
        cls.readaloud_path = tmp / "sample_readaloud.txt"
        _tool("readaloud.py", str(pdf), "-o", str(cls.readaloud_path))

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def _compare(self, actual: str, file: str) -> None:
        path = EXPECTED / file
        if UPDATE:
            path.write_text(actual, encoding="utf-8")
            return
        self.assertEqual(path.read_text(encoding="utf-8"), actual)

    def test_readaloud(self) -> None:
        self._compare(self.readaloud_path.read_text(encoding="utf-8"), "readaloud.txt")

    def test_check(self) -> None:
        self._compare(_tool("check.py", str(self.readaloud_path)), "check.txt")


if __name__ == "__main__":
    unittest.main()
