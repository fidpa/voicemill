"""
test_check_bundle.py - app/check_bundle.py: the actions for the Shortcuts app in the bundle

The directory of the test is not called *.app on purpose, otherwise LaunchServices would register it
as an app. Runs everywhere, also without a Mac.

Call: .venv/bin/python -m unittest tests.test_check_bundle
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# From extract.actionsdata of a build of 2026-12-31 (Xcode 27.3), cut down to the fields that are
# read; the build lists MuteChoice first
RECORDED = {
    "actions": {
        "SetVolume": {"identifier": "SetVolume",
                      "parameters": [{"name": "percent"}]},
        "SetPause": {"identifier": "SetPause", "parameters": [{"name": "choice"}]},
        "StopSpeaking": {"identifier": "StopSpeaking", "parameters": []},
        "SetMute": {"identifier": "SetMute",
                    "parameters": [{"name": "choice"}, {"name": "duration"}]},
        "SpeakText": {"identifier": "SpeakText",
                      "parameters": [{"name": "text"}, {"name": "wait"}]},
    },
    "enums": [
        {"identifier": "PauseChoice", "cases": [{"identifier": "pause"}, {"identifier": "resume"},
                                                {"identifier": "toggle"}]},
        {"identifier": "MuteChoice", "cases": [{"identifier": "mute"}, {"identifier": "unmute"}]},
    ],
    "version": 1,
}


class ActionsInTheBundle(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(REPO / "app"))
        self.addCleanup(sys.path.remove, str(REPO / "app"))
        import check_bundle
        self.b = check_bundle
        dir = tempfile.TemporaryDirectory(prefix="bundle")
        self.addCleanup(dir.cleanup)
        self.bundle = Path(dir.name)
        self.file = self.bundle / self.b.METADATA
        self.data = json.loads(json.dumps(RECORDED))

    def _findings(self) -> list:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(self.data), encoding="utf-8")
        return self.b.check_actions(self.bundle)

    def test_complete(self):
        self.assertEqual(self._findings(), [])

    def test_missing_metadata_fail_in_the_whole_check_too(self):
        [finding] = self.b.check(self.bundle, "15.0")
        self.assertIn("not readable", finding)

    def test_empty_metadata(self):
        self.data.update(actions={}, enums=[])
        self.assertEqual(len(self._findings()), 7)

    def test_every_mismatch_is_a_finding(self):
        actions, choices = self.data["actions"], self.data["enums"]
        cases = {
            "SpeakText": lambda: actions.pop("SpeakText"),
            "New": lambda: actions.update(New={"parameters": []}),
            "duration": lambda: actions["SetMute"]["parameters"][1].update(name="deadline"),
            "toggle": lambda: choices[0]["cases"].pop(),
            "MuteChoice": lambda: choices[1].update(identifier="Switch"),
        }
        for name, change in cases.items():
            with self.subTest(name=name):
                self.data = json.loads(json.dumps(RECORDED))
                actions, choices = self.data["actions"], self.data["enums"]
                change()
                self.assertIn(name, " ".join(self._findings()))

    def test_unknown_form(self):
        self.file.parent.mkdir(parents=True)
        for content in ("", "[]", '{"actions": []}', '{"actions": {}}'):
            with self.subTest(content=content):
                self.file.write_text(content, encoding="utf-8")
                [finding] = self.b.check_actions(self.bundle)
                self.assertIn("unknown form", finding)


if __name__ == "__main__":
    unittest.main()
