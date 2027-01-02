"""
test_actions_app.py - actions of the Mac app for Shortcuts and its service for selected text

Compiles Actions, ActionsRun and ReadSelection from app/Sources/voicemill with the checks from
tests/actions_check.swift and starts them next to a fake core, with a HOME of its own: nothing
speaks, switches or starts a service, and the Shortcuts app stays out. Needs a Mac with swiftc; in
the CI the test therefore runs in the build of the app (app.yml).
app/check_bundle.py checks whether the build writes the actions into the bundle.

Only one test method: lint.yml counts the skipped tests.

Call: .venv/bin/python -m unittest tests.test_actions_app
"""

import os
import plistlib
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SOURCES = REPO / "app" / "Sources" / "voicemill"

# Writes call and stdin to $HOME and then does what stands in behavior there. The two switch files
# reproduce a core that does not read stdin or prints a lot before it does
REPLACEMENT = """#!/bin/bash
echo "@CORE@ @KIND@ $*" >> "$HOME/calls"
if [ "@KIND@" = speak ] && [ ! -e "$HOME/unread" ]; then
    [ -e "$HOME/writefirst" ] && head -c 200000 /dev/zero | tr '\\0' x
    case "$*" in *--stop*) ;; *) cat > "$HOME/input" ;; esac
fi
. "$HOME/behavior"
"""


@unittest.skipUnless(sys.platform == "darwin", "Swift and App Intents exist only on the Mac")
class Actions(unittest.TestCase):
    def _fake_core(self, core: Path, python: Path) -> None:
        for file, kind in ((core / "speak.sh", "speak"), (python, "python")):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(REPLACEMENT.replace("@CORE@", core.name).replace("@KIND@", kind),
                            encoding="utf-8")
            file.chmod(0o755)

    def test_checks_in_swift(self):
        with tempfile.TemporaryDirectory(prefix="actions") as name:
            # Resolved, because Swift knows /var as /private/var
            dir = Path(name).resolve()
            program = dir / "check"
            # The bundle of a program without .app is its directory, there Core.bundle looks
            self._fake_core(dir / "voicemill", dir / "python" / "bin" / "python3")
            self._fake_core(dir / "clone", dir / "clone" / ".venv" / "bin" / "python")
            build = subprocess.run(
                ["xcrun", "swiftc", "-parse-as-library", "-o", str(program),
                 *(str(SOURCES / f"{file}.swift") for file in
                   ("Actions", "ActionsRun", "Quitting", "Core", "Identity", "Texts",
                    "ReadSelection")),
                 str(REPO / "tests" / "actions_check.swift")],
                capture_output=True, text=True, encoding="utf-8", timeout=300)
            self.assertEqual(build.returncode, 0, build.stderr)
            service = plistlib.loads((REPO / "app" / "Info.plist").read_bytes())["NSServices"][0]
            run = subprocess.run([str(program)], capture_output=True, text=True,
                                 encoding="utf-8", timeout=120,
                                 env={"PATH": os.defpath, "HOME": str(dir),
                                      "SERVICE": service["NSMessage"]})
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertRegex(run.stdout, re.compile(r"^[1-9]\d* checked, 0 wrong$", re.M))


if __name__ == "__main__":
    unittest.main()
