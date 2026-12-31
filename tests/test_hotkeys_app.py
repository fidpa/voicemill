"""
test_hotkeys_app.py - keyboard shortcuts of the Mac app: switch, recording, what is taken

Compiles app/Sources/voicemill/Hotkeys.swift with the checks from tests/hotkeys_check.swift and
starts them. The registration at macOS is a fake there, the settings lie in a directory of their
own. Needs a Mac with swiftc; in the CI the test therefore runs in the build of the app (app.yml).

Call: .venv/bin/python -m unittest tests.test_hotkeys_app
"""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SOURCES = REPO / "app" / "Sources" / "voicemill"


@unittest.skipUnless(sys.platform == "darwin", "Swift and Carbon exist only on the Mac")
class Hotkeys(unittest.TestCase):
    def test_checks_in_swift(self):
        with tempfile.TemporaryDirectory(prefix="hotkeys") as dir:
            program = Path(dir) / "check"
            build = subprocess.run(
                ["xcrun", "swiftc", "-parse-as-library", "-o", str(program),
                 *(str(SOURCES / f"{name}.swift") for name in ("Hotkeys", "Identity", "Texts")),
                 str(REPO / "tests" / "hotkeys_check.swift")],
                capture_output=True, text=True, encoding="utf-8", timeout=300)
            self.assertEqual(build.returncode, 0, build.stderr)
            # With a path as the name the UserDefaults stay out of ~/Library/Preferences
            run = subprocess.run([str(program), str(Path(dir) / "settings")],
                                 capture_output=True, text=True, encoding="utf-8",
                                 timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertRegex(run.stdout, re.compile(r"^[1-9]\d* checked, 0 wrong$", re.M))


if __name__ == "__main__":
    unittest.main()
