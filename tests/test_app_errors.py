"""
test_app_errors.py - setup, choice of the core, quitting, dialogs, socket and ducking of the Mac app

Compiles all sources of the app except main.swift with the checks from
tests/app_errors_check.swift and tests/ducker_check.swift and starts them next to a fake
core: no service, no Shortcuts app, no window on the screen, no real Core
Audio, and the menu never comes into being. Identity.home takes the real home directory, HOME does
not change that; the test therefore compiles a copy of Identity.swift that follows HOME and waits
for a shorter time. Needs a Mac with swiftc; in the CI the test runs in the build of the app (app.yml).

Only one test method of it needs the Mac: lint.yml counts the skipped tests.

Call: .venv/bin/python -m unittest tests.test_app_errors
Pictures of the setup: PICTURES=DIR in front writes one PNG per step there.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SOURCES = REPO / "app" / "Sources" / "voicemill"
# Places in Identity.swift and their replacement in the test: without the first it would read and
# write in the home of the operator, without the others it would take minutes
IDENTITY_IN_TEST = {
    "let home = FileManager.default.homeDirectoryForCurrentUser":
        'let home = URL(fileURLWithPath: ProcessInfo.processInfo.environment["HOME"]!)',
    "duckStable: TimeInterval = 60": "duckStable: TimeInterval = 1",
    "duckHangs: TimeInterval = 60": "duckHangs: TimeInterval = 1",
    "duckRestart: TimeInterval = 5": "duckRestart: TimeInterval = 0.3",
}

# Writes the call to $HOME and then does what stands in behavior there; $N is its number
REPLACEMENT = """#!/bin/bash
echo "$*" >> "$HOME/calls"
N=$(grep -c '' "$HOME/calls")
. "$HOME/behavior"
"""


class Dialogs(unittest.TestCase):
    def test_every_dialog_from_a_result_goes_through_the_runloop(self):
        """runModal may only stand in an action of the menu (@objc) or in a function that
        Dialog.open calls; otherwise the main queue stands still until the user closes it."""
        text = (SOURCES / "MenuBar.swift").read_text(encoding="utf-8")
        functions = re.findall(r"^    ((?:@objc )?(?:private )?func (\w+)\(.*?)^    }$", text,
                               re.M | re.S)
        with_dialog = [(name, body) for body, name in functions if "runModal()" in body]
        self.assertGreater(len(with_dialog), 3)
        for name, body in with_dialog:
            with self.subTest(function=name):
                if not body.startswith("@objc"):
                    self.assertRegex(text, r"Dialog\.open \{\s*self\." + name + r"\(")
                # In a block of an action it would be the main queue again
                before = body.split("runModal()")[0]
                self.assertNotIn("Call.start", before)
                self.assertNotIn("{ run in", before)


@unittest.skipUnless(sys.platform == "darwin", "Swift and AppKit exist only on the Mac")
class AppErrors(unittest.TestCase):
    def test_checks_in_swift(self):
        # Short directory: the path of a Unix socket may be at most 103 bytes long
        with tempfile.TemporaryDirectory(prefix="ae", dir="/tmp") as name:
            dir = Path(name).resolve()
            identity = (SOURCES / "Identity.swift").read_text(encoding="utf-8")
            for line, replacement in IDENTITY_IN_TEST.items():
                self.assertEqual(identity.count(line), 1, line)
                identity = identity.replace(line, replacement)
            (dir / "Identity.swift").write_text(identity, encoding="utf-8")
            # The bundle of a program without .app is its directory, there Core.bundle looks;
            # without the directory of the core no call starts. The second run has everything to itself
            second = dir / "sound"
            for core in (dir, second):
                (core / "voicemill").mkdir(parents=True)
            for python in (dir / "python" / "bin" / "python3",
                           dir / "clone" / ".venv" / "bin" / "python",
                           second / "python" / "bin" / "python3"):
                python.parent.mkdir(parents=True)
                python.write_text(REPLACEMENT, encoding="utf-8")
                python.chmod(0o755)
            program = dir / "check"
            sources = [p for p in sorted(SOURCES.glob("*.swift"))
                       if p.name not in ("main.swift", "Identity.swift")]
            self.assertGreater(len(sources), 10)
            build = subprocess.run(
                ["xcrun", "swiftc", "-parse-as-library", "-o", str(program),
                 *map(str, sources), str(dir / "Identity.swift"),
                 str(REPO / "tests" / "app_errors_check.swift"),
                 str(REPO / "tests" / "ducker_check.swift")],
                capture_output=True, text=True, encoding="utf-8", timeout=300)
            self.assertEqual(build.returncode, 0, build.stderr)
            environment = {"PATH": os.defpath}
            if "PICTURES" in os.environ:
                environment["PICTURES"] = os.environ["PICTURES"]
            shutil.copy2(program, second)

            def start(home: Path, *arguments: str) -> subprocess.CompletedProcess:
                return subprocess.run([str(home / program.name), *arguments],
                                      capture_output=True, text=True, encoding="utf-8",
                                      timeout=120, env={**environment, "HOME": str(home)})

            # Side by side, because both mostly wait
            with ThreadPoolExecutor(2) as runs:
                results = [runs.submit(start, dir),
                           runs.submit(start, second, "ducker")]
        for result in results:
            run = result.result()
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertRegex(run.stdout, re.compile(r"^[1-9]\d* checked, 0 wrong$", re.M))


if __name__ == "__main__":
    unittest.main()
