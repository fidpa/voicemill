"""
test_core_audio_app.py - restart of Core Audio from the Mac app, against a stand-in process

The shell text from app/Sources/voicemill/CoreAudio.swift runs as root in the app. Here it runs
without elevated rights against fake processes; instead of pgrep a script names their PIDs. So no
test touches the real Core Audio, and it also runs in the CI under Linux.

Call: .venv/bin/python -m unittest tests.test_core_audio_app
"""

import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SOURCE = REPO / "app" / "Sources" / "voicemill" / "CoreAudio.swift"


def command() -> str:
    """The fixed text from the Swift file, put together as there."""
    text = SOURCE.read_text(encoding="utf-8")
    block = re.search(r"static let command = (.*?)\n\n", text, re.S).group(1)
    return "".join(re.findall(r'"([^"]*)"', block))


class Text(unittest.TestCase):
    def test_fits_into_the_applescript_unchanged(self):
        # A quotation mark or backslash would end the text that runs as root
        self.assertNotRegex(command(), r'["\\]')
        self.assertIn("coreaudiod", command())
        # SIGTERM before SIGKILL
        self.assertLess(command().index("-TERM"), command().index("-KILL"))


class Restart(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="restart"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.pids = self.dir / "pids"
        self.pids.touch()
        self.pgrep = self.dir / "pgrep"
        self.pgrep.write_text(f"#!/bin/sh\nfor p in $(cat '{self.pids}'); do "
                              "kill -0 $p 2>/dev/null && echo $p; done\n", encoding="utf-8")
        self.pgrep.chmod(0o755)

    def _fake(self, deaf=False) -> subprocess.Popen:
        trap = "trap '' TERM; " if deaf else ""
        process = subprocess.Popen(
            ["/bin/sh", "-c", f"{trap}echo ready; while :; do sleep 0.1; done"],
            stdout=subprocess.PIPE, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait, 5)
        self.addCleanup(process.kill)
        self.assertEqual(process.stdout.readline(), "ready\n")
        with open(self.pids, "a", encoding="utf-8") as file:
            file.write(f"{process.pid}\n")
        return process

    def _run(self, fakes=()) -> int:
        text = command().replace("/usr/bin/pgrep -x coreaudiod", str(self.pgrep))
        text = text.replace("/bin/kill", "kill")  # missing in slim Linux systems
        self.assertNotIn("coreaudiod", text)  # never the real one
        run = subprocess.Popen(["/bin/sh", "-c", text])
        while run.poll() is None:
            for process in fakes:
                process.poll()  # collect it, a zombie would still count as running
            time.sleep(0.05)
        return run.returncode

    def test_sigterm_is_enough(self):
        process = self._fake()
        begin = time.monotonic()
        self.assertEqual(self._run([process]), 0)
        self.assertEqual(process.wait(5), -15)
        self.assertLess(time.monotonic() - begin, 3)

    def test_deaf_ends_with_sigkill(self):
        process = self._fake(deaf=True)
        self.assertEqual(self._run([process]), 0)
        self.assertEqual(process.wait(5), -9)

    def test_no_signal_without_or_with_two_processes(self):
        self.assertEqual(self._run(), 3)
        both = [self._fake(), self._fake()]
        self.assertEqual(self._run(both), 3)
        self.assertEqual([p.poll() for p in both], [None, None])


if __name__ == "__main__":
    unittest.main()
