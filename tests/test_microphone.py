"""
test_microphone.py - detection of a busy microphone (tools/microphone.py) without a microphone

The query to Core Audio can be swapped: the tests replace device_running and raw_processes
and check evaluation, stages and output. They run on Linux too and do not skip themselves
there; the real query is checked by a test that expects something different per platform.

Usage:
    .venv/bin/python -m unittest tests.test_microphone -v
"""

import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import microphone  # noqa: E402
from microphone import Process  # noqa: E402

ARK = Process(5144, "com.rogueamoeba.arkaudiod", "arkaudiod")
MEMOS = Process(27998, "com.apple.VoiceMemos", "VoiceMemos")
CLAUDE = Process(8893, "com.anthropic.claude-code", "2.1.334")
SOX = Process(4242, "", "rec")


class Evaluate(unittest.TestCase):
    def test_default_and_own_pid_drop_out(self):
        raw = [ARK, MEMOS, Process(os.getpid(), "", "python3")]
        self.assertEqual(microphone.evaluate(raw, (), os.getpid()), [MEMOS])

    def test_ignore_by_bundle_and_by_name(self):
        raw = [MEMOS, CLAUDE, SOX]
        self.assertEqual(microphone.evaluate(raw, {"com.apple.VoiceMemos", "rec"}), [CLAUDE])

    def test_ignore_only_exactly(self):
        # A part of the bundle ID excludes nothing, otherwise "com.apple" would drop everything
        self.assertEqual(microphone.evaluate([MEMOS], {"com.apple", "Voice"}), [MEMOS])

    def test_corespeechd_counts(self):
        # The dictation of macOS runs via corespeechd (measured on Stimmwerk on 2026-12-03)
        dictation = Process(1234, "com.apple.CoreSpeech", "corespeechd")
        self.assertEqual(microphone.evaluate([dictation]), [dictation])


class DisplayName(unittest.TestCase):
    def test_name(self):
        self.assertEqual(microphone.display_name(MEMOS), "VoiceMemos")

    def test_version_as_name_takes_bundle(self):
        self.assertEqual(microphone.display_name(CLAUDE), "claude-code")

    def test_without_bundle(self):
        self.assertEqual(microphone.display_name(SOX), "rec")
        self.assertEqual(microphone.display_name(Process(7, "", "")), "pid 7")


class Stages(unittest.TestCase):
    def setUp(self):
        self.device = mock.patch.object(microphone, "device_running")
        self.raw = mock.patch.object(microphone, "raw_processes")
        self.running = self.device.start()
        self.processes = self.raw.start()
        self.addCleanup(self.device.stop)
        self.addCleanup(self.raw.stop)

    def test_without_device_free_without_process_query(self):
        self.running.return_value = False
        self.assertEqual(microphone.busy(), [])
        self.processes.assert_not_called()

    def test_device_unknown(self):
        self.running.return_value = None
        self.assertIsNone(microphone.busy())
        self.processes.assert_not_called()

    def test_device_runs_only_for_ignored(self):
        # A headset runs while playing too; without a recording process it is free
        self.running.return_value = True
        self.processes.return_value = [ARK]
        self.assertEqual(microphone.busy(), [])

    def test_device_runs_with_recording(self):
        self.running.return_value = True
        self.processes.return_value = [ARK, MEMOS]
        self.assertEqual(microphone.busy(), [MEMOS])

    def test_own_pid_as_default(self):
        self.running.return_value = True
        self.processes.return_value = [Process(os.getpid(), "", "python3")]
        self.assertEqual(microphone.busy(), [])

    def test_processes_unknown(self):
        self.running.return_value = True
        self.processes.return_value = None
        self.assertIsNone(microphone.busy())

    def test_hey_siri_without_device_free(self):
        # corespeechd holds the input permanently with "Hey Siri", without a device running
        self.running.return_value = False
        self.processes.return_value = [Process(1234, "com.apple.CoreSpeech", "corespeechd")]
        self.assertEqual(microphone.busy(), [])


class Output(unittest.TestCase):
    def run_main(self, argv, devices, raw):
        out = io.StringIO()
        with mock.patch.object(microphone, "devices", return_value=devices), \
                mock.patch.object(microphone, "raw_processes", return_value=raw), \
                contextlib.redirect_stdout(out):
            code = microphone.main(argv)
        return code, out.getvalue()

    def test_json_busy(self):
        code, out = self.run_main(["--json", "--ignore", "rec"], ["marcPods"], [ARK, MEMOS, SOX])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertTrue(data["available"])
        self.assertEqual(data["devices"], ["marcPods"])
        self.assertEqual([p["display"] for p in data["busy"]], ["VoiceMemos"])
        self.assertEqual({p["name"]: p["ignored"] for p in data["processes"]},
                         {"arkaudiod": True, "VoiceMemos": False, "rec": True})

    def test_json_without_device_free(self):
        _, out = self.run_main(["--json"], [], [MEMOS])
        self.assertEqual(json.loads(out)["busy"], [])

    def test_json_unknown_ends_with_1(self):
        code, out = self.run_main(["--json"], None, None)
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertFalse(data["available"])
        self.assertIsNone(data["busy"])

    def test_text(self):
        _, out = self.run_main([], ["Logi"], [CLAUDE])
        self.assertIn("Device: Logi", out)
        self.assertIn("Result: in use by claude-code", out)

    def test_probe(self):
        for devices_there, code in ((True, 0), (False, 1)):
            with mock.patch.object(microphone, "answers", return_value=devices_there):
                self.assertEqual(microphone.main(["--probe"]), code)

    def test_probe_without_device_or_with_error_does_not_answer(self):
        for raw, expected in ((b"", False), (None, False), (b"\x01\x00\x00\x00", True)):
            with mock.patch.object(microphone, "_load", return_value=(None, None, None)), \
                    mock.patch.object(microphone, "_raw", return_value=raw):
                self.assertIs(microphone.answers(), expected)
        with mock.patch.object(microphone, "_load", return_value=None):
            self.assertFalse(microphone.answers())

    def test_wrong_call(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as e:
            microphone.main(["--unknown"])
        self.assertEqual(e.exception.code, 2)


class Platform(unittest.TestCase):
    def test_outside_of_macos_unknown(self):
        with mock.patch.object(microphone.sys, "platform", "linux"):
            self.assertFalse(microphone.available())
            self.assertIsNone(microphone.devices())
            self.assertIsNone(microphone.raw_processes())
            self.assertIsNone(microphone.busy())

    def test_real_query(self):
        # On macOS this really asks Core Audio, elsewhere it must be None; no skip, so that the
        # test runs in the CI on Linux
        running = microphone.device_running()
        if sys.platform == "darwin":
            self.assertIsInstance(running, bool)
            self.assertIsInstance(microphone.raw_processes(), list)
        else:
            self.assertIsNone(running)

    def test_numbers(self):
        self.assertEqual(microphone._numbers(b"\x01\x00\x00\x00\x02\x00\x00\x00"), [1, 2])
        self.assertIsNone(microphone._numbers(None))
        self.assertEqual(microphone._fourcc("glob"), 0x676C6F62)


if __name__ == "__main__":
    unittest.main()
