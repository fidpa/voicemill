"""
test_headphones.py - whether an output device counts as headphones (tools/headphones.py), without
a device

Only _raw is replaced, the one place where the module asks Core Audio. The values of the devices
were read on Stimmwerk on 2026-12-29 with macOS 27.3 (AirPods Pro, cable in the jack, built-in
speaker, speaker on USB, BlackHole), the UID of the AirPods is made up.

Usage:
    .venv/bin/python -m unittest tests.test_headphones -v
"""

import contextlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import headphones as h  # noqa: E402

AIRPODS = "00-00-00-00-00-01:output"
# ID: (name, UID, terminal type per stream, data source or None); streams empty: input only
DEVICES = {
    184: ("nubert xCore USB Audio ", "AppleUSBAudioEngine:nubert", ["spkr"], None),
    131: ("BlackHole 2ch", "BlackHole2ch_UID", ["spkr"], None),
    314: ("External Headphones", "BuiltInHeadphoneOutputDevice", [0x302], "hdpn"),
    125: ("Built-in Speakers", "BuiltInSpeakerDevice", [0x301], "ispk"),
    90: ("AirPods Pro", "00-00-00-00-00-01:input", [], None),
    226: ("AirPods Pro", AIRPODS, ["hdph"], None),
}


def number(value) -> int:
    return h._fourcc(value) if isinstance(value, str) else value


class CoreAudio:
    """Answers like _raw from DEVICES; texts come through _text, which otherwise resolves the
    pointer."""

    def __init__(self, default: int, devices: dict | None = None):
        self.default = default
        self.devices = dict(DEVICES if devices is None else devices)

    def raw(self, obj, code, scope=h._GLOBAL):
        def pack(*numbers):
            return struct.pack(f"<{len(numbers)}I", *numbers)
        if obj == h._SYSTEM:
            return pack(*self.devices) if code == "dev#" else pack(self.default)
        if obj >= 10_000:  # a stream: device times 10 000 plus number
            return pack(number(self.devices[obj // 10_000][2][obj % 10_000]))
        if obj not in self.devices:
            return None
        _, _, streams, source = self.devices[obj]
        if code == "stm#":
            return pack(*(obj * 10_000 + i for i in range(len(streams))))
        return None if source is None else pack(number(source))

    def text(self, obj, code):
        entry = self.devices.get(obj)
        return "" if entry is None else entry[0 if code == "lnam" else 1]


class WithDevices(unittest.TestCase):
    def _devices(self, default: int, devices: dict | None = None) -> CoreAudio:
        ca = CoreAudio(default, devices)
        for name, replacement in (("_raw", ca.raw), ("_text", ca.text)):
            patch = mock.patch.object(h, name, replacement)
            patch.start()
            self.addCleanup(patch.stop)
        return ca


class Recognizing(WithDevices):
    def test_measured_devices(self):
        ca = self._devices(184)
        for ident, expected in ((184, False), (131, False), (314, True), (125, False),
                                (226, True)):
            with self.subTest(device=DEVICES[ident][0]):
                ca.default = ident
                device = h.output()
                self.assertEqual((device.id, device.uid, device.headphones),
                                 (ident, DEVICES[ident][1], expected))

    def test_place_counts_all_devices(self):
        # ffmpeg also counts those that only record
        self._devices(226)
        self.assertEqual((h.output().place, h.place_of(AIRPODS)), (5, 5))
        self.assertIsNone(h.place_of("gone"))

    def test_aggregate_device_with_speaker_is_none(self):
        headphones, speaker = h._fourcc("hdph"), h._fourcc("spkr")
        self.assertTrue(h.is_headphones([headphones, 0x402], [], "x", ()))
        self.assertTrue(h.is_headphones([0x302], [], "x", ()))
        self.assertFalse(h.is_headphones([headphones, speaker], [], "x", ()))
        self.assertFalse(h.is_headphones([], [], "x", ()))

    def test_one_device_for_jack_and_speaker(self):
        # Older laptops: only the data source says what is playing right now
        self.assertTrue(h.is_headphones([h._fourcc("spkr")], [h._fourcc("hdpn")], "x", ()))
        self.assertFalse(h.is_headphones([h._fourcc("hdph")], [h._fourcc("ispk")], "x", ()))

    def test_confirmed_device_counts(self):
        self._devices(184)
        self.assertFalse(h.output(confirmed={"other"}).headphones)
        self.assertTrue(h.output(confirmed={"AppleUSBAudioEngine:nubert"}).headphones)


class Choice(WithDevices):
    def test_by_name(self):
        self._devices(184)
        self.assertEqual(h.output("blackhole 2CH").id, 131)
        self.assertEqual(h.output("External").id, 314)
        # The input of the same name does not count
        self.assertEqual(h.output("AirPods Pro").id, 226)

    def test_undeterminable(self):
        self._devices(184)
        for wish in ("Does not exist", "e", "4"):  # missing, ambiguous, number of sounddevice
            with self.subTest(wish=wish):
                self.assertIsNone(h.output(wish))

    def test_default_device_just_disappeared(self):
        self._devices(999)
        self.assertIsNone(h.output())
        self._devices(0, {})
        self.assertIsNone(h.output())


class Confirmed(unittest.TestCase):
    def test_file(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(h.confirmed_devices(folder), frozenset())
            (Path(folder) / h.DEVICES).write_text("one\n\n two \n", encoding="utf-8")
            self.assertEqual(h.confirmed_devices(folder), {"one", "two"})


class Call(WithDevices):
    def _main(self, *arguments: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            return h.main(list(arguments)), out.getvalue()

    def test_json(self):
        self._devices(226)
        rc, out = self._main()
        self.assertEqual((rc, json.loads(out)), (0, {"name": "AirPods Pro", "uid": AIRPODS,
                                                     "headphones": True, "index": 5}))
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / h.DEVICES).write_text("BlackHole2ch_UID\n", encoding="utf-8")
            self._devices(131)
            self.assertFalse(json.loads(self._main()[1])["headphones"])
            self.assertTrue(json.loads(self._main(folder)[1])["headphones"])

    def test_without_device_and_wrong_call(self):
        self._devices(0, {})
        self.assertEqual(self._main(), (1, ""))
        for arguments in (("--foo",), ("a", "b"), ("--watch", "uid"), ("--watch", "uid", "x")):
            with self.subTest(arguments=arguments):
                self.assertEqual(self._main(*arguments), (2, ""))

    def _watch(self, sequence: list, place: int = 5) -> tuple[int, int]:
        """Exit code and number of dots if place_of returns sequence one after the other."""
        dots = []
        with mock.patch.object(h, "place_of", side_effect=sequence), \
                mock.patch.object(h, "WATCH_ROUND", 0), \
                mock.patch.object(h.os, "write", lambda _, b: dots.append(b)):
            return h.main(["--watch", AIRPODS, str(place)]), len(dots)

    def test_watch_ends_with_the_device(self):
        self.assertEqual(self._watch([5, 5, 5, None]), (1, 3))
        self.assertEqual(self._watch([None]), (1, 0))

    def test_watch_sees_the_shifted_list_only_at_the_start(self):
        # Until ffmpeg has opened the device, the same place would hit another one
        self.assertEqual(self._watch([5, 4]), (1, 1))
        with mock.patch.object(h, "WATCH_INDEX", 0):
            self.assertEqual(self._watch([5, 4, 4, None]), (1, 3))

    def test_watch_ends_without_a_reader(self):
        with mock.patch.object(h, "place_of", return_value=5), \
                mock.patch.object(h.os, "write", side_effect=BrokenPipeError):
            self.assertEqual(h.main(["--watch", AIRPODS, "5"]), 1)


class Portable(unittest.TestCase):
    def test_runs_as_text_without_this_repo(self):
        # This is how it gets over ssh to a device without a clone
        text = (REPO / "tools" / "headphones.py").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as folder:
            run = subprocess.run([sys.executable, "-I", "-c", text, "--foo"], cwd=folder,
                                 capture_output=True, timeout=30, check=False,
                                 env={"PATH": os.environ["PATH"]})
        self.assertEqual((run.returncode, run.stdout), (2, b""), run.stderr)

    def test_unknown_outside_of_macos(self):
        with mock.patch.object(h.sys, "platform", "linux"):
            self.assertIsNone(h.output())
            self.assertIsNone(h.place_of("x"))


if __name__ == "__main__":
    unittest.main()
