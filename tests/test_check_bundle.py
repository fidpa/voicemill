"""
test_check_bundle.py - app/check_bundle.py: actions for Shortcuts and the service in the bundle

The directory of the test is not called *.app on purpose, otherwise LaunchServices would register it
as an app. Runs everywhere, also without a Mac.

Call: .venv/bin/python -m unittest tests.test_check_bundle
"""

import json
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# From extract.actionsdata of a build of 2026-12-31 (Xcode 27.3), cut down to the fields that are
# read; the build lists MuteChoice first. The metadata of percent and duration match a build of
# 2027-01-02
RECORDED = {
    "actions": {
        "SetVolume": {"identifier": "SetVolume",
                      "parameters": [{"name": "percent", "typeSpecificMetadata": [
                          "LNValueTypeMetadataKeyNumberControlStyle",
                          {"int": {"wrapper": 1}},
                          "LNValueTypeSpecificMetadataKeyDefaultValue",
                          {"double": {"wrapper": 50}}]}]},
        "SetPause": {"identifier": "SetPause", "parameters": [{"name": "choice"}]},
        "StopSpeaking": {"identifier": "StopSpeaking", "parameters": []},
        "SetMute": {"identifier": "SetMute",
                    "parameters": [{"name": "choice"}, {"name": "duration", "typeSpecificMetadata": [
                        "LNValueTypeSpecificMetadataKeyDefaultValue",
                        {"double": {"wrapper": 120}},
                        "LNValueTypeMetadataKeyMeasurementDefaultUnitSymbol",
                        {"string": {"wrapper": "min"}}]}]},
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
        actions, service = self.b.check(self.bundle, "15.0")
        self.assertIn("actions not readable", actions)
        self.assertIn("Info.plist not readable", service)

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

    def test_fixed_range_at_the_volume(self):
        # This is how the limits stood in v0.21.0
        for limit in ("Lower", "Upper"):
            with self.subTest(limit=limit):
                self.data = json.loads(json.dumps(RECORDED))
                [percent] = self.data["actions"]["SetVolume"]["parameters"]
                percent["typeSpecificMetadata"] += [
                    f"LNValueTypeMetadataKeyNumber{limit}Bound", {"double": {"wrapper": 0}}]
                [finding] = self._findings()
                self.assertIn("percent has a fixed range", finding)

    def test_slider_at_the_volume(self):
        [percent] = self.data["actions"]["SetVolume"]["parameters"]
        percent["typeSpecificMetadata"][1] = {"int": {"wrapper": 2}}
        [finding] = self._findings()
        self.assertIn("not a number field", finding)

    def test_without_metadata_no_range_is_not_proven(self):
        for metadata in (None, [], {}, ["other", {}],
                         ["LNValueTypeMetadataKeyNumberControlStyle"]):
            with self.subTest(metadata=metadata):
                self.data = json.loads(json.dumps(RECORDED))
                [percent] = self.data["actions"]["SetVolume"]["parameters"]
                if metadata is None:
                    del percent["typeSpecificMetadata"]
                else:
                    percent["typeSpecificMetadata"] = metadata
                [finding] = self._findings()
                self.assertIn("unknown form", finding)

    def test_default_of_the_duration_not_in_minutes(self):
        # This is how it stood in v0.21.0: 2 hours, in Shortcuts they became 2 minutes
        duration = self.data["actions"]["SetMute"]["parameters"][1]
        duration["typeSpecificMetadata"][1] = {"double": {"wrapper": 2}}
        duration["typeSpecificMetadata"][3] = {"string": {"wrapper": "hr"}}
        [finding] = self._findings()
        self.assertIn("duration does not have its default in minutes", finding)

    def test_without_metadata_the_unit_is_not_proven(self):
        for metadata in (None, [], {}, ["LNValueTypeMetadataKeyMeasurementDefaultUnitSymbol"]):
            with self.subTest(metadata=metadata):
                self.data = json.loads(json.dumps(RECORDED))
                duration = self.data["actions"]["SetMute"]["parameters"][1]
                if metadata is None:
                    del duration["typeSpecificMetadata"]
                else:
                    duration["typeSpecificMetadata"] = metadata
                [finding] = self._findings()
                self.assertIn("unknown form", finding)

    def test_unknown_form(self):
        self.file.parent.mkdir(parents=True)
        for content in ("", "[]", '{"actions": []}', '{"actions": {}}'):
            with self.subTest(content=content):
                self.file.write_text(content, encoding="utf-8")
                [finding] = self.b.check_actions(self.bundle)
                self.assertIn("unknown form", finding)


class ServiceInTheBundle(unittest.TestCase):
    """app/Info.plist, as build.sh fills it in, against check_service."""

    def setUp(self):
        sys.path.insert(0, str(REPO / "app"))
        self.addCleanup(sys.path.remove, str(REPO / "app"))
        import check_bundle
        self.b = check_bundle
        dir = tempfile.TemporaryDirectory(prefix="bundle")
        self.addCleanup(dir.cleanup)
        self.bundle = Path(dir.name)
        self.file = self.bundle / "Contents" / "Info.plist"
        self.file.parent.mkdir()
        self.text = (REPO / "app" / "Info.plist").read_text(encoding="utf-8").replace(
            "@NAME@", "Sample")

    def _findings(self, plist: dict) -> list:
        self.file.write_bytes(plistlib.dumps(plist))
        return self.b.check_service(self.bundle)

    def test_the_info_plist_of_the_repo(self):
        self.assertEqual(self._findings(plistlib.loads(self.text.encode())), [])

    def test_every_mismatch_is_a_finding(self):
        for field, value in (("NSRequiredContext", None), ("NSMessage", "readSelction"),
                             ("NSPortName", "voicemill"), ("NSSendTypes", ["NSStringPboardType"]),
                             ("NSMenuItem", {"default": "Read aloud"})):
            with self.subTest(field=field):
                plist = plistlib.loads(self.text.encode())
                if value is None:
                    del plist["NSServices"][0][field]
                else:
                    plist["NSServices"][0][field] = value
                [finding] = self._findings(plist)
                self.assertIn(field, finding)

    def test_without_service_or_unreadable(self):
        plist = plistlib.loads(self.text.encode())
        for services in ([], plist["NSServices"] * 2):
            with self.subTest(count=len(services)):
                self.assertEqual(len(self._findings({**plist, "NSServices": services})), 1)
        del plist["NSServices"]
        self.assertEqual(len(self._findings(plist)), 1)
        for content in (b"", b"<plist><dict>", b"no plist"):
            with self.subTest(content=content):
                self.file.write_bytes(content)
                self.assertEqual(len(self.b.check_service(self.bundle)), 1)


if __name__ == "__main__":
    unittest.main()
