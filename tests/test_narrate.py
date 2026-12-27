"""
test_narrate.py - narrate.sh loses no finished MP3

Runs against a copy of the script in a directory of its own. The Python of the .venv and ffmpeg
are fakes, nothing is computed or played.

Usage: .venv/bin/python -m unittest tests.test_narrate
"""

import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "narrate.sh"

# qwen.py ... TEXT WAV: the "sound" is the text itself
PYTHON = """#!/bin/bash
echo "$1" >> "$CALLS"
while [[ $# -gt 2 ]]; do shift; done
cp "$1" "$2"
"""
# ffmpeg ... -i WAV ... TARGET; MODE says what goes wrong while writing
FFMPEG = """#!/bin/bash
for a; do [[ "$before" == -i ]] && wav="$a"; before="$a"; done
case "$MODE" in
    aborts) printf half > "$a"; exit 1;;
    hangs) printf half > "$a"; touch "$READY"; exec sleep 30;;
esac
cp "$wav" "$a"
"""


@unittest.skipUnless(os.name == "posix", "the fakes are shell scripts")
class Narrate(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="narrate"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        repo, self.texts = self.tmp / "repo", self.tmp / "texts"
        for dir in (repo / ".venv" / "bin", repo / "voices", self.tmp / "bin", self.texts):
            dir.mkdir(parents=True)
        self.script = repo / "narrate.sh"
        shutil.copy(SCRIPT, self.script)
        (repo / "voices" / "narrator.wav").touch()
        for path, content in ((repo / ".venv" / "bin" / "python", PYTHON),
                              (self.tmp / "bin" / "ffmpeg", FFMPEG)):
            path.write_text(content, encoding="utf-8")
            path.chmod(0o755)
        self.calls, self.ready = self.tmp / "calls", self.tmp / "ready"
        self.env = {"PATH": f"{self.tmp / 'bin'}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "TMPDIR": str(self.tmp), "LC_ALL": "en_US.UTF-8",
                    "CALLS": str(self.calls), "READY": str(self.ready)}

    def _text(self, name: str, content: str = "new") -> Path:
        path = self.texts / name
        path.write_text(content, encoding="utf-8")
        return path

    def _run(self, *arguments, **env) -> subprocess.CompletedProcess:
        return subprocess.run(["/bin/bash", str(self.script), *map(str, arguments)], text=True,
                              capture_output=True, timeout=30, env={**self.env, **env})

    def _mp3s(self) -> dict[str, str]:
        return {p.name: p.read_text(encoding="utf-8")
                for p in self.texts.iterdir() if ".mp3" in p.name}

    def test_new_mp3_replaces_the_old_one(self):
        text = self._text("book.txt")
        self._text("book.mp3", "old")
        run = self._run(text)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self._mp3s(), {"book.mp3": "new"})
        self.assertFalse((self.texts / "book.chunks").exists())

    def test_checks_reach_qwen(self):
        python = self.script.parent / ".venv" / "bin" / "python"
        python.write_text(PYTHON.replace('echo "$1"', 'echo "$*"'), encoding="utf-8")
        text = self._text("book.txt")
        self.assertEqual(self._run(text).returncode, 0)
        self.assertNotIn("check", self.calls.read_text(encoding="utf-8"))
        run = self._run("--check-voice", "0.95", "--check-command", "/a/program", text)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("--check-voice 0.95 --check-command /a/program",
                      self.calls.read_text(encoding="utf-8"))

    def test_old_mp3_stays_when_ffmpeg_aborts(self):
        text = self._text("book.txt")
        self._text("book.mp3", "old")
        run = self._run(text, MODE="aborts")
        self.assertEqual(run.returncode, 1)
        self.assertIn("MP3 failed", run.stderr)
        self.assertEqual(self._mp3s(), {"book.mp3": "old"})

    def test_old_mp3_stays_when_the_run_is_ended(self):
        text = self._text("book.txt")
        self._text("book.mp3", "old")
        # A process group of its own, so that the signal reaches ffmpeg as well, as with Ctrl+C. In
        # a background process SIGINT would be ignored, hence SIGTERM
        run = subprocess.Popen(["/bin/bash", str(self.script), str(text)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               start_new_session=True, env={**self.env, "MODE": "hangs"})
        end = time.monotonic() + 10
        while not self.ready.exists() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertEqual(len(self._mp3s()), 2)  # the old one and the one begun
        os.killpg(run.pid, signal.SIGTERM)
        self.assertEqual(run.wait(10), 130)
        self.assertEqual(self._mp3s(), {"book.mp3": "old"})

    def test_two_inputs_for_the_same_mp3(self):
        one, two = self._text("chapter.txt", "one"), self._text("chapter.text", "two")
        run = self._run(self._text("beginning.txt"), one, two)
        self.assertEqual(run.returncode, 1)
        self.assertIn("chapter.txt", run.stderr)
        self.assertIn("chapter.text", run.stderr)
        self.assertFalse(self.calls.exists(), "computed before the abort")
        self.assertEqual(self._mp3s(), {})

    def test_same_name_except_for_upper_case(self):
        one, two = self._text("Chapter.txt", "one"), self._text("chapter.text", "two")
        equals = (self.texts / "CHAPTER.TXT").exists()  # file system without upper and lower case
        run = self._run(one, two)
        self.assertEqual(run.returncode, 1 if equals else 0, run.stderr)
        self.assertEqual(self._mp3s(), {} if equals else {"Chapter.mp3": "one",
                                                          "chapter.mp3": "two"})

    def test_allowed_inputs(self):
        (self.texts / "part2").mkdir()
        one, two = self._text("chapter.txt", "one"), self._text("part2/chapter.txt", "two")
        # The same name in two directories, and the same file twice: nothing gets lost
        run = self._run(one, two, self.texts / "part2" / ".." / "chapter.txt")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((self.texts / "chapter.mp3").read_text(encoding="utf-8"), "one")
        self.assertEqual((self.texts / "part2" / "chapter.mp3").read_text(encoding="utf-8"),
                         "two")


if __name__ == "__main__":
    unittest.main()
