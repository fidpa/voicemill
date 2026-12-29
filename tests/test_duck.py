"""
test_duck.py - Watch for ducking other sound sources (tools/duck.py)

Lock probe, state file, child list and clock are replaceable: the tests check debouncing,
run-on, exemptions and lines without macOS. The real probe with F_GETLK against a flock lock
exists only on macOS; its test expects something else depending on the platform and does not
skip itself. On top comes a coupling test against speech_service.py (word and field that the
watch reads).

Usage:
    .venv/bin/python -m unittest tests.test_duck -v
"""

import fcntl
import io
import json
import os
import plistlib
import re
import shutil
import string
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import duck  # noqa: E402

LIVE_ACTIVITIES_OFF = duck.live_activities_off
_live_default = mock.patch.object(duck, "live_activities_off", lambda: False)


def setUpModule():
    """The switch for live activities counts as on in all tests, as by default, independent of
    the Mac they run on; path_on switches it off per test."""
    _live_default.start()


def tearDownModule():
    _live_default.stop()


class Clock:
    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self):
        return self.t


def path_on(test: unittest.TestCase) -> None:
    """Turn the ducking over SoundSource on for this test: SOUNDSOURCE_DUCKS on and live
    activities for Shortcuts off."""
    for switch in (mock.patch.object(duck, "SOUNDSOURCE_DUCKS", True),
                   mock.patch.object(duck, "live_activities_off", lambda: True)):
        switch.start()
        test.addCleanup(switch.stop)


class PathLog:
    """Path over SoundSource for the tests of the watch: records the wishes."""

    def __init__(self):
        self.wishes = []
        self.lines = []

    def want(self, state, pids, share, soundsource):
        wish = (state, tuple(pids), share, soundsource)
        if not self.wishes or self.wishes[-1] != wish:
            self.wishes.append(wish)

    def collect(self):
        lines, self.lines = self.lines, []
        return lines


READ_ID, SET_ID = "ID-READ", "ID-SET"


class SoundSourceFake:
    """Stands for `shortcuts` together with SoundSource: active sources with volume, list, run,
    sign and open. As measured, "set" reports rc 1 but works; a read can be lost (rc None, no
    file), a set can be made ineffective. Never starts a real program."""

    def __init__(self, sources=None, present=True):
        self.sources = dict(sources or {})
        # Shortcuts keeps names in NFD; the watch compares NFC
        self.listing = ({unicodedata.normalize("NFD", duck.SHORTCUT_READ): READ_ID,
                         duck.SHORTCUT_SET: SET_ID} if present else {})
        self.calls = []
        self.lose = 0
        self.set_works = True
        self.on_set = None
        self.import_on_open = True
        self.signing_works = True

    def runs(self, run_id=None):
        return [a for a in self.calls if a[:2] == ["shortcuts", "run"]
                and (run_id is None or a[2] == run_id)]

    def __call__(self, argv, input_text, deadline):
        self.calls.append(list(argv))
        if argv[:2] == ["shortcuts", "list"]:
            return 0, "".join(f"Other ({n})\n{n} ({k})\n" for n, k in self.listing.items())
        if argv[:2] == ["shortcuts", "run"]:
            target = Path(argv[argv.index("-o") + 1])
            if argv[2] == READ_ID:
                if self.lose:
                    self.lose -= 1
                    return None, ""
                target.write_text(duck.HEADER_LINE + "\n" + "".join(
                    f"{n}\t{v}\n" for n, v in self.sources.items()), encoding="utf-8")
                return 0, ""
            if argv[2] == SET_ID:
                if self.on_set:
                    self.on_set()
                values = json.loads(input_text)
                if any("." in n for n in values):
                    return 1, ""  # as measured: a dot in the key aborts
                for name, value in values.items():
                    name = name.replace(duck.DOT, ".")
                    if name in self.sources and self.set_works:
                        self.sources[name] = value
                return 1, ""
            return None, ""
        if argv[:2] == ["shortcuts", "sign"]:
            if self.signing_works:
                Path(argv[argv.index("--output") + 1]).write_bytes(b"AEA1 signed")
                return 0, ""
            return 1, ""
        if argv[:1] == ["open"]:
            name = Path(argv[1]).name[:-len(".shortcut")]
            if self.import_on_open:
                self.listing[name] = "ID-" + name.upper()
                if name == duck.SHORTCUT_READ:
                    self.listing[name] = READ_ID
                elif name == duck.SHORTCUT_SET:
                    self.listing[name] = SET_ID
            return 0, ""
        raise AssertionError(f"unexpected call {argv}")


class Watch(unittest.TestCase):
    def test_silent_in_every_pause_of_the_service(self):
        self.holder = (True, f"{duck.LOCK_HOLDER} 1999999 500 {duck.PLAYING}")
        self.assertTrue(self.watch.sounding()[0])
        for field in ("pause", "microphone_busy"):
            self.state = {"pid": 500, field: {}}
            self.assertFalse(self.watch.sounding()[0], field)

    def setUp(self):
        path_on(self)
        self.tmp = Path(tempfile.mkdtemp(prefix="duck"))
        self.addCleanup(shutil.rmtree, self.tmp)
        (self.tmp / duck.SWITCH).touch()
        self.lines = []
        self.holder = (False, "")
        self.state = {"pid": 500}
        self.clock = Clock()
        self.soundsource = False
        self.watch = duck.Watch(
            self.tmp, self.tmp / "player.lock", self.tmp / "z", self.lines.append,
            probe=lambda: self.holder, state_source=lambda: self.state,
            children_source=lambda pid: {700: [701, 702]}.get(pid, []), clock=self.clock,
            wall_clock=lambda: 2_000_000.0, parent=400,
            soundsource_source=lambda: self.soundsource)

    def rounds(self, n: int) -> None:
        for _ in range(n):
            self.watch.round()
            self.clock.t += duck.ROUND

    def messages(self):
        return [z for z in self.lines if "duck" in z]

    def test_only_after_three_hits(self):
        self.holder = (True, "700 1999990")
        self.rounds(duck.HITS - 1)
        self.assertEqual(self.messages(), [])
        self.rounds(1)
        # Sorted: in a container the test process has a small PID
        exempt = sorted([400, 500, 700, 701, 702, os.getpid()])
        self.assertEqual(self.messages(),
                         [{"duck": True, "exempt": exempt, "factor": 0.25}])

    def test_short_hold_without_sound_does_not_duck(self):
        # LOCK_PY with empty sound (project muted over ssh): measured about 210 ms on Stimmwerk
        for _ in range(5):
            self.holder = (True, "700 1999990")
            self.rounds(1)
            self.holder = (False, "")
            self.rounds(2)
        self.assertEqual(self.messages(), [])

    def test_run_on_without_pumping(self):
        self.holder = (True, "service 1999990 500 playing")
        self.rounds(5)
        self.holder = (False, "")
        self.rounds(int(duck.RUN_ON / duck.ROUND) - 2)
        self.holder = (True, "700 1999995")
        self.rounds(3)
        self.holder = (False, "")
        self.rounds(int(duck.RUN_ON / duck.ROUND) + 2)
        on = [z["duck"] for z in self.messages()]
        self.assertEqual(on[0], True)
        self.assertEqual(on.count(False), 1, on)
        self.assertEqual(on[-1], False)

    def test_service_ducks_after_lead_in_or_at_the_first_audio(self):
        # The service locks before computing; without the mark only after LEAD_IN
        self.holder = (True, "service 1999990 500")
        self.rounds(int(duck.LEAD_IN / duck.ROUND))
        self.assertEqual(self.messages(), [])
        self.rounds(1)
        self.assertTrue(self.messages()[-1]["duck"])
        # With the mark at once after HITS rounds
        self.watch.back()
        self.holder = (False, "")
        self.rounds(1)
        self.lines.clear()
        self.holder = (True, f"service 1999990 500 {duck.PLAYING}")
        self.rounds(duck.HITS)
        self.assertTrue(self.messages()[-1]["duck"])

    def test_microphone_pause_is_silent(self):
        self.state = {"pid": 500, duck.MICROPHONE_BUSY: ["zoom.us"]}
        self.holder = (True, "service 1999990 500")
        self.rounds(10)
        self.assertEqual(self.messages(), [])

    def test_hung_holder_is_silent(self):
        self.holder = (True, f"700 {2_000_000 - duck.LOCK_AGE - 5}")
        self.rounds(10)
        self.assertEqual(self.messages(), [])
        # The service holds long lectures, no deadline applies to it
        self.holder = (True, f"service {2_000_000 - 3600} 500 playing")
        self.rounds(3)
        self.assertTrue(self.messages())

    def test_pid_of_the_service_from_the_lock_file(self):
        self.state = None
        self.holder = (True, "service 1999990 812 playing")
        self.rounds(3)
        self.assertIn(812, self.messages()[0]["exempt"])

    def test_level_also_applies_while_speaking(self):
        self.holder = (True, "700 1999990")
        self.rounds(3)
        (self.tmp / duck.LEVEL).write_text("80\n")
        self.rounds(1)
        self.assertEqual([z["factor"] for z in self.messages()], [0.25, 0.64])

    def test_sign_of_life_every_second(self):
        self.rounds(int(5 / duck.ROUND))
        self.assertEqual(sum(1 for z in self.lines if z == {"alive": True}), 5)

    def test_soundsource_reports_once(self):
        self.rounds(int(5 / duck.ROUND))
        self.assertEqual([z for z in self.lines if "soundsource" in z], [{"soundsource": False}])

    def with_path(self):
        """Watch with a path that only records the wishes and hands out lines."""
        path = PathLog()
        self.watch.path = path
        return path

    def test_with_soundsource_no_tap(self):
        # SoundSource plays the voice itself; a tap ducked it too (measured on Stimmwerk,
        # 2026-12-05)
        path = self.with_path()
        self.soundsource = True
        self.holder = (True, "700 1999990")
        self.rounds(10)
        self.assertEqual(self.messages(), [])
        self.assertEqual(self.lines[0], {"soundsource": True})
        self.assertIn({"alive": True}, self.lines)
        state, pids, share, soundsource = path.wishes[-1]
        self.assertEqual((state, share, soundsource), ("duck", 0.25, True))
        self.assertIn(701, pids)

    def test_soundsource_starts_while_ducking(self):
        path = self.with_path()
        self.holder = (True, "700 1999990")
        self.rounds(3)
        self.assertTrue(self.messages()[-1]["duck"])
        self.soundsource = True
        self.rounds(int(duck.SOUNDSOURCE_ROUND / duck.ROUND) + 1)
        self.assertEqual(self.messages()[-1], {"duck": False})
        self.assertIn({"soundsource": True}, self.lines)
        self.assertEqual(path.wishes[-1][0], "duck")
        # SoundSource ends: the tap ducks again, the path rests
        self.soundsource = False
        self.rounds(int(duck.SOUNDSOURCE_ROUND / duck.ROUND) + duck.HITS + 1)
        self.assertTrue(self.messages()[-1]["duck"])
        self.assertEqual(path.wishes[-1][3], False)

    def test_gap_between_question_and_answer_holds(self):
        path = self.with_path()
        self.soundsource = True
        self.holder = (True, "service 1999990 500 playing")
        self.rounds(5)
        self.holder = (False, "")
        self.rounds(int(duck.RUN_ON / duck.ROUND) - 2)
        self.holder = (True, "service 1999995 500 playing")
        self.rounds(3)
        states = [w[0] for w in path.wishes]
        self.assertIn("hold", states)
        self.assertNotIn("back", states[states.index("duck"):])
        self.holder = (False, "")
        self.rounds(int(duck.RUN_ON / duck.ROUND) + 2)
        self.assertEqual(path.wishes[-1][0], "back")

    def test_new_watch_does_not_restore_while_speaking(self):
        # After kill -9 of the old watch a backup is lying there; the new one sees the service
        # speaking
        path = self.with_path()
        self.soundsource = True
        self.holder = (True, "service 1999990 500")
        self.rounds(int(duck.LEAD_IN / duck.ROUND))
        self.assertEqual({w[0] for w in path.wishes}, {"hold"})
        self.rounds(1)
        self.assertEqual(path.wishes[-1][0], "duck")

    def test_lines_of_the_path_go_through_the_round(self):
        path = self.with_path()
        path.lines.append({"soundsource_ducks": True})
        self.rounds(1)
        self.assertIn({"soundsource_ducks": True}, self.lines)
        self.assertEqual(path.lines, [])

    def test_back_reports_only_after_ducking(self):
        self.watch.back()
        self.assertEqual(self.messages(), [])
        self.holder = (True, "700 1999990")
        self.rounds(3)
        self.watch.back()
        self.assertEqual(self.messages()[-1], {"duck": False})


class Resting(unittest.TestCase):
    """SOUNDSOURCE_DUCKS off: with SoundSource nothing ducks, no line about the shortcuts, a
    backup lying there is restored rarely. Under macOS 27 every `shortcuts run` takes memory in
    WidgetRenderer_Activities that macOS does not release (measured on Stimmwerk, 2026-12-06).
    Also with live activities switched off, which RestingLive checks."""

    def setUp(self):
        for switch in (mock.patch.object(duck, "SOUNDSOURCE_DUCKS", False),
                       mock.patch.object(duck, "live_activities_off", lambda: True)):
            switch.start()
            self.addCleanup(switch.stop)
        self.dir = Path(tempfile.mkdtemp(prefix="duck"))
        self.addCleanup(shutil.rmtree, self.dir)
        self.fake = SoundSourceFake({"Safari": 25, "Music": 50})
        self.clock = Clock()
        self.path = duck.SoundSourcePath(self.dir, self.fake,
                                         names_source=lambda pids: set(), clock=self.clock,
                                         soundsource_source=lambda: True)

    def test_watch_never_wishes_duck(self):
        path = PathLog()
        holder = (True, "700 1999990")
        watch = duck.Watch(self.dir, self.dir / "player.lock", self.dir / "z",
                           lambda _: None, probe=lambda: holder,
                           state_source=lambda: {}, children_source=lambda pid: [],
                           clock=self.clock, wall_clock=lambda: 2_000_000.0, parent=400,
                           soundsource_source=lambda: True, path=path)
        for _ in range(20):
            watch.round()
            self.clock.t += duck.ROUND
        self.assertNotIn("duck", {w[0] for w in path.wishes})

    def test_no_line_about_the_shortcuts_and_no_ducking(self):
        self.path.want("duck", (812,), 0.25, True)
        self.path.step()
        self.assertEqual(self.path.collect(), [])
        self.assertEqual(self.fake.runs(), [])

    def test_backup_is_restored_rarely(self):
        duck.backup_write(self.dir, {"ducked": {
            "Safari": {"normal": 100, "target": 25}, "Edge": {"normal": 100, "target": 25}}})
        self.path.want("back", (), 1.0, True)
        self.path.step()
        self.assertEqual(self.fake.sources["Safari"], 100)
        runs = len(self.fake.runs())
        # Edge is not playing: caught up only after CATCH_UP_RESTING
        self.clock.t += duck.CATCH_UP
        self.path.step()
        self.assertEqual(len(self.fake.runs()), runs)
        self.clock.t += duck.CATCH_UP_RESTING
        self.path.step()
        self.assertGreater(len(self.fake.runs()), runs)


class RestingLive(Resting):
    """SOUNDSOURCE_DUCKS on, but live activities for Shortcuts on (the default): the same applies
    as with Resting. Measured on Stimmwerk on 2026-12-16 under macOS 27.3: with the switch on
    1.8 MB per call, with it off no growth."""

    def setUp(self):
        super().setUp()
        for switch in (mock.patch.object(duck, "SOUNDSOURCE_DUCKS", True),
                       mock.patch.object(duck, "live_activities_off", lambda: False)):
            switch.start()
            self.addCleanup(switch.stop)


class LiveActivities(unittest.TestCase):
    """live_activities_off() reads AppAuthorizationRecords from the plist of liveactivitiesd."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="duck"))
        self.addCleanup(shutil.rmtree, self.dir)
        self.path = self.dir / "com.apple.liveactivitiesd.plist"
        duck._live_state = (None, None)
        self.addCleanup(setattr, duck, "_live_state", (None, None))

    def write(self, content, mtime_ns: int) -> None:
        with open(self.path, "wb") as file:
            plistlib.dump(content, file, fmt=plistlib.FMT_BINARY)
        os.utime(self.path, ns=(mtime_ns, mtime_ns))

    def test_values(self):
        for nr, (content, expected) in enumerate((
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": 0}}, True),
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": False}}, True),
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": 1}}, False),
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": True}}, False),
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": "0"}}, False),
                ({"AppAuthorizationRecords": {"com.apple.chronod": 0}}, False),
                ({"AppAuthorizationRecords": [0]}, False),
                ({"KnownClients": ["com.apple.shortcuts"]}, False),
                (["com.apple.shortcuts"], False))):
            with self.subTest(content=content):
                self.write(content, 1_000_000_000 * (nr + 1))
                self.assertIs(LIVE_ACTIVITIES_OFF(self.path), expected)

    def test_missing_or_broken_counts_as_on(self):
        self.assertIs(LIVE_ACTIVITIES_OFF(self.path), False)
        self.path.write_bytes(b"bplist00broken")
        self.assertIs(LIVE_ACTIVITIES_OFF(self.path), False)

    def test_three_states(self):
        """live_activities(): False off, True on, None without a switch (before macOS 27.3); the
        messages in check distinguish by it."""
        self.assertIsNone(duck.live_activities(self.path))
        for nr, (content, expected) in enumerate((
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": 0}}, False),
                ({"AppAuthorizationRecords": {"com.apple.shortcuts": 1}}, True),
                ({"AppAuthorizationRecords": {"com.apple.chronod": 0}}, None),
                ({"KnownClients": []}, None))):
            with self.subTest(content=content):
                self.write(content, 1_000_000_000 * (nr + 1))
                self.assertIs(duck.live_activities(self.path), expected)

    def test_reads_only_after_a_new_timestamp(self):
        self.write({"AppAuthorizationRecords": {"com.apple.shortcuts": 0}}, 5_000_000_000)
        self.assertTrue(LIVE_ACTIVITIES_OFF(self.path))
        with mock.patch.object(duck.plistlib, "load", side_effect=AssertionError):
            self.assertTrue(LIVE_ACTIVITIES_OFF(self.path))
        self.write({"AppAuthorizationRecords": {"com.apple.shortcuts": 1}}, 6_000_000_000)
        self.assertFalse(LIVE_ACTIVITIES_OFF(self.path))

    def test_soundsource_ducks_needs_both(self):
        for on, off, expected in ((True, True, True), (True, False, False),
                                  (False, True, False)):
            with mock.patch.object(duck, "SOUNDSOURCE_DUCKS", on), \
                    mock.patch.object(duck, "live_activities_off", lambda a=off: a):
                self.assertIs(duck.soundsource_ducks(), expected)


class Shortcuts(unittest.TestCase):
    """Structure of the plists and the parsing of the output. The identifiers of the actions of
    SoundSource are checked against its metadata if it is installed, otherwise against fixed
    values."""

    METADATA = Path("/Applications/SoundSource.app/Contents/Resources/Metadata.appintents"
                    "/extract.actionsdata")

    def actions(self, plist):
        return [(a["WFWorkflowActionIdentifier"], a["WFWorkflowActionParameters"])
                for a in plist["WFWorkflowActions"]]

    def test_plists_can_be_written(self):
        for name, build in duck.SHORTCUTS.items():
            plist = build()
            self.assertEqual(plistlib.loads(plistlib.dumps(plist)), plist, name)
            self.assertFalse(set(name) - set(string.printable), "name without umlauts")
        self.assertFalse(duck.shortcut_read()["WFWorkflowHasShortcutInputVariables"])
        self.assertTrue(duck.shortcut_set()["WFWorkflowHasShortcutInputVariables"])

    def test_loops_and_condition_are_closed(self):
        for build in duck.SHORTCUTS.values():
            pending = []
            for identifier, p in self.actions(build()):
                if "WFControlFlowMode" not in p:
                    continue
                if p["WFControlFlowMode"] == 0:
                    pending.append((identifier, p["GroupingIdentifier"]))
                else:
                    self.assertEqual(p["WFControlFlowMode"], 2)
                    self.assertEqual(pending.pop(), (identifier, p["GroupingIdentifier"]))
            self.assertEqual(pending, [])

    def first(self, actions, suffix):
        """Parameters of the first action whose identifier ends like this."""
        return next(p for b, p in actions if b.endswith(suffix))

    def test_set_only_with_value_and_without_getsource(self):
        actions = self.actions(duck.shortcut_set())
        value = self.first(actions, ".conditional")["WFConditions"]["Value"]
        self.assertEqual(value["WFActionParameterFilterPrefix"], 1)
        self.assertEqual([t["WFCondition"] for t in value["WFActionParameterFilterTemplates"]],
                         [100])
        self.assertNotIn(f"{duck.SOUNDSOURCE_BUNDLE}.GetSource", [b for b, _ in actions])
        self.assertEqual(self.first(actions, ".SetSourceVolumeIntent")["operation"], "set")

    def test_output_with_header_line(self):
        for build in duck.SHORTCUTS.values():
            output = self.actions(build())[-1][1]["WFOutput"]["Value"]["string"]
            self.assertTrue(output.startswith(duck.HEADER_LINE + "\n"))

    def test_identifiers_of_soundsource(self):
        used = {(b.rsplit(".", 1)[1], tuple(sorted(set(p) - {"UUID", "AppIntentDescriptor"})))
                for build in duck.SHORTCUTS.values()
                for b, p in self.actions(build())
                if b.startswith(duck.SOUNDSOURCE_BUNDLE + ".")}
        self.assertEqual({n for n, _ in used},
                         {"GetActiveApplications", "SetSourceVolumeIntent"})
        if self.METADATA.exists():
            actions = json.loads(self.METADATA.read_text(encoding="utf-8"))["actions"]
            known = {n: {p["name"] for p in a.get("parameters", [])} for n, a in actions.items()}
        else:
            known = {"GetActiveApplications": set(),
                     "SetSourceVolumeIntent": {"operation", "source", "volume", "percent"}}
        for name, params in used:
            self.assertLessEqual(set(params), known[name], name)

    def test_output_parse(self):
        k = duck.HEADER_LINE
        self.assertIsNone(duck.output_parse(""))
        self.assertIsNone(duck.output_parse("Safari\t100\n"))
        self.assertEqual(duck.output_parse(k + "\n"), {})
        self.assertEqual(duck.output_parse(f"{k}\nSafari\t100\nT3 Code (Beta)\t37,5\n"
                                           "broken\nMusic\tnan\n"),
                         {"Safari": 100, "T3 Code (Beta)": 37.5})

    def test_ids_in_nfc(self):
        sc = duck.Shortcuts(SoundSourceFake())
        self.assertEqual(sc.ids()[duck.SHORTCUT_READ], READ_ID)
        self.assertTrue(sc.present())
        self.assertFalse(duck.Shortcuts(SoundSourceFake(present=False)).present())

    def test_read_repeats_and_gives_up(self):
        fake = SoundSourceFake({"Safari": 100})
        fake.lose = 2
        self.assertEqual(duck.Shortcuts(fake).read(), {"Safari": 100})
        fake.lose = duck.READ_ATTEMPTS
        self.assertIsNone(duck.Shortcuts(fake).read())

    def test_dot_in_the_name(self):
        fake = SoundSourceFake({"zoom.us": 100, "python3.12": 100})
        duck.Shortcuts(fake).set({"zoom.us": 25})
        self.assertEqual(fake.sources["zoom.us"], 25)
        self.assertEqual(json.loads(duck.set_input({"zoom.us": 25.0})),
                         {f"zoom{duck.DOT}us": 25})
        actions = self.actions(duck.shortcut_set())
        replace = self.first(actions, ".text.replace")
        self.assertEqual((replace["WFReplaceTextFind"], replace["WFReplaceTextReplace"],
                          replace["WFReplaceTextRegularExpression"]),
                         (".", duck.DOT, False))
        lookup = self.first(actions, ".getvalueforkey")
        key = lookup["WFDictionaryKey"]["Value"]["attachmentsByRange"]
        self.assertEqual([w["OutputUUID"] for w in key.values()], [replace["UUID"]])

    def test_output_only_through_a_file(self):
        fake = SoundSourceFake({"Safari": 100})
        duck.Shortcuts(fake).set({"Safari": 50.0})
        run = fake.runs(SET_ID)[0]
        self.assertEqual(run[3], "-o")
        self.assertEqual(fake.sources, {"Safari": 50})


class SoundSource(unittest.TestCase):
    """Ducking and restoring through the fake: targets, backup, verification."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="duck"))
        self.addCleanup(shutil.rmtree, self.dir)
        self.fake = SoundSourceFake(
            {"Safari": 100, "Music": 50, "T3 Code (Beta)": 100, "Boost": 150})
        self.sc = duck.Shortcuts(self.fake)

    def backup(self):
        return duck.backup_read(self.dir).get("ducked", {})

    def duck(self, share=0.25, exemptions=("T3 Code (Beta)", "voicemill")):
        return duck.duck_soundsource(self.sc, self.dir, set(exemptions), share,
                                     lambda: 1_000_000.0)

    def test_targets(self):
        to_set, new = duck.targets({"A": 100, "B": 50, "C": 2, "D": 150, "E": 0, "S": 80},
                                   {}, {"S"}, 0.25)
        self.assertEqual(to_set, {"A": 25, "B": 13, "C": 1})
        self.assertEqual(new["B"], {"normal": 50, "target": 13})
        self.assertNotIn("D", new)
        # Factor 0 means 1 %, not muted
        self.assertEqual(duck.targets({"A": 100}, {}, set(), 0.0)[0], {"A": 1})
        # 64.00000000000001 stays 64
        self.assertEqual(duck.targets({"A": 100}, {}, set(), 0.64)[0], {"A": 64})
        # Slider at 100: nothing to set, nothing to back up
        self.assertEqual(duck.targets({"A": 100}, {}, set(), 1.0), ({}, {}))

    def test_targets_from_the_backup(self):
        backed_up = {"A": {"normal": 100, "target": 25}, "S": {"normal": 80, "target": 20}}
        to_set, new = duck.targets({"A": 25, "S": 20}, backed_up, {"S"}, 0.25)
        # A is ducked already and stays backed up at 100; S is the voice now
        self.assertEqual(to_set, {"S": 80})
        self.assertEqual(new, backed_up)
        to_set, new = duck.targets({"A": 25}, backed_up, set(), 1.0)
        self.assertEqual(to_set, {"A": 100})

    def test_duck_and_back(self):
        self.assertEqual(self.duck(), duck.OK)
        self.assertEqual(self.fake.sources,
                         {"Safari": 25, "Music": 13, "T3 Code (Beta)": 100, "Boost": 150})
        self.assertEqual(self.backup(), {"Safari": {"normal": 100, "target": 25},
                                         "Music": {"normal": 50, "target": 13}})
        self.assertEqual(duck.restore(self.sc, self.dir), (duck.OK, 0))
        self.assertEqual(self.fake.sources,
                         {"Safari": 100, "Music": 50, "T3 Code (Beta)": 100, "Boost": 150})
        self.assertFalse((self.dir / duck.BACKUP).exists())

    def test_backup_before_setting(self):
        seen = []
        self.fake.on_set = lambda: seen.append(self.backup())
        self.duck()
        self.assertEqual(seen[0]["Safari"], {"normal": 100, "target": 25})

    def test_second_ducking_does_not_back_up_anew(self):
        self.duck()
        self.assertEqual(self.duck(), duck.NOTHING)
        self.assertEqual(self.fake.sources["Safari"], 25)
        self.assertEqual(self.backup()["Safari"]["normal"], 100)
        # New slider while speaking: target from the backed up normal value
        self.assertEqual(self.duck(share=0.64), duck.OK)
        self.assertEqual((self.fake.sources["Safari"], self.fake.sources["Music"]),
                         (64, 32))

    def test_rc_of_set_does_not_count_the_verification_does(self):
        # The fake always reports rc 1 for "set", as in the prototype
        self.assertEqual(self.duck(), duck.OK)
        self.fake.sources["Safari"] = 100
        self.fake.set_works = False
        self.assertEqual(self.duck(), duck.ERROR)

    def test_lost_read_sets_nothing(self):
        self.fake.lose = duck.READ_ATTEMPTS
        self.assertEqual(self.duck(), duck.ERROR)
        self.assertEqual(self.fake.runs(SET_ID), [])
        self.assertFalse((self.dir / duck.BACKUP).exists())

    def test_out_of_the_backup_only_after_verification(self):
        self.duck()
        self.fake.set_works = False
        self.assertEqual(duck.restore(self.sc, self.dir), (duck.ERROR, 2))
        self.fake.lose = 1 + duck.READ_ATTEMPTS  # verification lost
        self.fake.set_works = True
        self.assertEqual(duck.restore(self.sc, self.dir)[1], 2)

    def test_paused_source_stays_backed_up(self):
        self.duck()
        del self.fake.sources["Music"]  # silent for longer than 60 s: no longer active
        self.assertEqual(duck.restore(self.sc, self.dir), (duck.OK, 1))
        self.assertEqual(list(self.backup()), ["Music"])
        self.fake.sources["Music"] = 13
        self.assertEqual(duck.restore(self.sc, self.dir), (duck.OK, 0))
        self.assertEqual(self.fake.sources["Music"], 50)

    def test_user_moved_the_slider(self):
        self.duck()
        self.fake.sources["Music"] = 70
        duck.restore(self.sc, self.dir)
        self.assertEqual(self.fake.sources["Music"], 70)
        self.assertEqual(self.backup(), {})

    def test_description_for_check(self):
        self.assertIsNone(duck.backup_describe(self.dir, True))
        self.duck()
        sentence = duck.backup_describe(self.dir, False, now=1_000_100.0)
        self.assertIn("Music (50 %), Safari (100 %)", sentence)
        self.assertIn("duck off", sentence)
        del self.fake.sources["Music"]
        duck.restore(self.sc, self.dir, lambda: 1_000_000.0)
        sentence = duck.backup_describe(self.dir, True,
                                        now=1_000_000.0 + duck.GIVE_UP)
        self.assertTrue(sentence.startswith("Check the sliders in SoundSource: Music (50 %)"),
                        sentence)

    def test_broken_backup_is_empty(self):
        (self.dir / duck.BACKUP).write_text('{"ducked": {"A": {"normal": true}}}')
        self.assertEqual(self.backup(), {})
        (self.dir / duck.BACKUP).write_text("[1]")
        self.assertEqual(duck.backup_read(self.dir), {})


class PathOverSoundSource(unittest.TestCase):
    """SoundSourcePath step by step, with fake and false clock, without a thread."""

    def setUp(self):
        path_on(self)
        self.dir = Path(tempfile.mkdtemp(prefix="duck"))
        self.addCleanup(shutil.rmtree, self.dir)
        self.fake = SoundSourceFake({"Safari": 100, "Music": 50, "python3.12": 100})
        self.clock = Clock()
        self.wall_clock = Clock(1_000_000.0)
        self.names = {"python3.12", "voicemill"}
        self.soundsource = True
        self.path = duck.SoundSourcePath(self.dir, self.fake,
                                         names_source=lambda pids: set(self.names),
                                         clock=self.clock, wall_clock=self.wall_clock,
                                         soundsource_source=self.running)

    def running(self):
        return self.soundsource

    def test_without_running_soundsource_no_call(self):
        # A shortcut started a SoundSource that had just quit again (measured on Stimmwerk,
        # 2026-12-05); the watch notices the end only up to SOUNDSOURCE_ROUND later
        self.step("duck")
        calls = len(self.fake.runs())
        self.soundsource = False
        self.step("back")
        self.assertEqual(len(self.fake.runs()), calls)
        self.soundsource = True
        self.clock.t += duck.CATCH_UP
        self.step("back")
        self.assertEqual(self.fake.sources["Safari"], 100)

    def step(self, state, share=0.25, soundsource=True, seconds=1.0):
        self.path.want(state, (812,), share, soundsource)
        self.path.step()
        self.clock.t += seconds
        self.wall_clock.t += seconds

    def lines(self):
        return self.path.collect()

    def test_duck_hold_back(self):
        self.step("duck")
        self.assertEqual(self.fake.sources, {"Safari": 25, "Music": 13, "python3.12": 100})
        self.assertEqual(self.lines(), [{"shortcuts": True}, {"soundsource_ducks": True}])
        runs = len(self.fake.runs())
        self.step("duck")
        self.step("hold")
        self.assertEqual(len(self.fake.runs()), runs)
        self.step("back")
        self.assertEqual(self.fake.sources, {"Safari": 100, "Music": 50, "python3.12": 100})
        self.assertEqual(self.lines(), [{"soundsource_ducks": False}])

    def test_without_soundsource_no_call(self):
        duck.backup_write(self.dir, {"ducked": {"Safari": {"normal": 100,
                                                           "target": 25}}})
        self.step("duck", soundsource=False)
        self.step("back", soundsource=False)
        self.assertEqual(self.fake.calls, [])

    def test_without_shortcuts_no_call(self):
        self.fake.listing = {}
        self.step("duck")
        self.assertEqual(self.lines(), [{"shortcuts": False}])
        self.assertEqual(self.fake.runs(), [])

    def test_switch_for_live_activities_changes(self):
        """Live activities for Shortcuts on: no call, the app gets shortcuts null and shows
        "resting"; off again: shortcuts true, and it ducks again."""
        self.step("back")
        self.assertEqual(self.lines(), [{"shortcuts": True}])
        live = {"off": False}
        with mock.patch.object(duck, "live_activities_off", lambda: live["off"]):
            self.clock.t += duck.SHORTCUTS_ROUND
            self.step("back")
            self.assertEqual(self.lines(), [{"shortcuts": None}])
            runs = len(self.fake.runs())
            self.step("duck")
            self.assertEqual(len(self.fake.runs()), runs)
            self.assertEqual(self.fake.sources["Safari"], 100)
            live["off"] = True
            self.clock.t += duck.SHORTCUTS_ROUND
            self.step("back")
            self.assertEqual(self.lines(), [{"shortcuts": True}])
            self.step("duck")
            self.assertEqual(self.fake.sources["Safari"], 25)

    def test_slider_100_without_call(self):
        self.step("back")
        self.step("duck", share=1.0)
        self.assertEqual(self.fake.runs(), [])

    def test_voice_changes_while_speaking(self):
        self.step("duck")
        self.names = {"Music", "voicemill"}
        self.step("duck")
        self.assertEqual(self.fake.sources["Music"], 50)
        self.assertEqual(self.fake.sources["Safari"], 25)

    @mock.patch("sys.stderr", new_callable=io.StringIO)
    def test_catch_up_every_five_seconds_until_giving_up(self, _):
        self.step("duck")
        del self.fake.sources["Music"]
        self.step("back")
        self.assertEqual(self.fake.sources["Safari"], 100)
        runs = len(self.fake.runs())
        self.step("back", seconds=1.0)
        self.assertEqual(len(self.fake.runs()), runs)
        self.clock.t += duck.CATCH_UP
        self.step("back")
        self.assertEqual(len(self.fake.runs()), runs + 1)
        self.wall_clock.t += duck.GIVE_UP
        self.clock.t += duck.CATCH_UP
        self.step("back")
        self.assertTrue(self.path.given_up)
        runs = len(self.fake.runs())
        self.clock.t += duck.CATCH_UP
        self.step("back")
        self.assertEqual(len(self.fake.runs()), runs)
        # A new ducking starts over
        self.fake.sources["Music"] = 13
        self.step("duck")
        self.step("back")
        self.assertEqual(self.fake.sources["Music"], 50)

    def test_error_counter(self):
        self.fake.lose = 100
        for _ in range(duck.ERROR_LIMIT):
            self.step("duck", seconds=duck.CATCH_UP)
        self.assertIn({"shortcuts_error": True}, self.lines())
        self.fake.lose = 0
        self.step("duck")
        self.assertEqual(self.lines(), [{"shortcuts_error": False},
                                        {"soundsource_ducks": True}])

    def test_error_waits_before_the_next_attempt(self):
        self.fake.lose = duck.READ_ATTEMPTS
        self.step("duck")
        runs = len(self.fake.runs())
        self.step("duck")
        self.assertEqual(len(self.fake.runs()), runs)
        self.clock.t += duck.CATCH_UP
        self.step("duck")
        self.assertEqual(self.fake.sources["Safari"], 25)

    def test_thread_follows_the_latest_wish(self):
        path = duck.SoundSourcePath(self.dir, self.fake, soundsource_source=self.running,
                                    names_source=lambda pids: {"python3.12"})
        path.start()
        self.addCleanup(path.stop)
        path.want("duck", (812,), 0.25, True)
        self.wait(lambda: self.fake.sources["Music"] == 13)
        path.want("back", (), 1.0, True)
        self.wait(lambda: self.fake.sources["Music"] == 50)
        self.assertIn({"soundsource_ducks": False}, path.collect())

    def wait(self, condition, deadline=5.0):
        end = time.monotonic() + deadline
        while not condition():
            self.assertLess(time.monotonic(), end, "thread did not react")
            time.sleep(0.02)

    def test_stop_aborts_a_running_call(self):
        aborted = threading.Event()

        class Hangs(SoundSourceFake):
            def __call__(self, argv, input_text, deadline):
                if argv[:2] == ["shortcuts", "run"]:
                    aborted.wait(10)
                    return None, ""
                return super().__call__(argv, input_text, deadline)

            def cancel(self):
                aborted.set()

        path = duck.SoundSourcePath(self.dir, Hangs({"Safari": 100}),
                                    names_source=lambda pids: set(),
                                    soundsource_source=self.running)
        path.start()
        path.want("duck", (812,), 0.25, True)
        time.sleep(0.2)
        begin = time.monotonic()
        path.stop()
        self.assertLess(time.monotonic() - begin, 2)
        self.assertTrue(aborted.is_set())


class Names(unittest.TestCase):
    """Names of the voice in SoundSource (source_names) and the responsible process."""

    def test_naming_rule(self):
        paths = {812: "/Nowhere/voicemill.app/Contents/Resources/python/bin/python3.12",
                 900: "/usr/bin/ffmpeg", 901: "/usr/sbin/sshd",
                 950: "/Programs/T3 Code (Beta).app/Contents/MacOS/T3 Code (Beta)",
                 951: "/opt/node/bin/node"}
        in_charge = {812: 812, 900: 901, 951: 950}
        names = duck.source_names([812, 900, 951, 4242], paths, in_charge.get)
        self.assertEqual(names, {"voicemill", "python3.12", "ffmpeg", "sshd", "sshd-session",
                                 "node", "T3 Code (Beta)"})
        # Sound of other computers stays exempt also when the service is speaking here
        self.assertLessEqual({"ffmpeg", "sshd-session"}, duck.source_names([], {}))

    def test_bundle_names_from_info_plist(self):
        tmp = Path(tempfile.mkdtemp(prefix="duck"))
        self.addCleanup(shutil.rmtree, tmp)
        # No directory with .app: LaunchServices registered a test bundle on 2026-12-05
        (tmp / "Sample" / "Contents").mkdir(parents=True)
        (tmp / "Sample" / "Contents" / "Info.plist").write_bytes(plistlib.dumps(
            {"CFBundleName": "Short", "CFBundleDisplayName": "Long Name"}))
        self.assertEqual(duck._bundle_names(str(tmp / "Sample")),
                         {"Sample", "Short", "Long Name"})

    def test_responsible(self):
        if sys.platform != "darwin":
            self.assertIsNone(duck.responsible(os.getpid()))
            return
        r = duck.responsible(os.getpid())
        self.assertIsInstance(r, int)
        self.assertGreater(r, 1)
        self.assertIsNone(duck.responsible(0))


class EndPaths(unittest.TestCase):
    """Waiting for the lock of the watch and restoring at the end, without ties to macOS."""

    def setUp(self):
        path_on(self)
        self.dir = Path(tempfile.mkdtemp(prefix="duck"))
        self.addCleanup(shutil.rmtree, self.dir)

    def test_lock_take_waits(self):
        path = self.dir / duck.WATCH_LOCK
        with open(path, "a+") as old, open(path, "a+") as new:
            fcntl.flock(old, fcntl.LOCK_EX)
            clock = Clock()
            sleeps = []

            def sleep(s):
                sleeps.append(s)
                clock.t += s
                if len(sleeps) == 5:
                    fcntl.flock(old, fcntl.LOCK_UN)

            self.assertTrue(duck.lock_take(new, 40, clock, sleep))
            self.assertEqual(len(sleeps), 5)
        with open(path, "a+") as old, open(path, "a+") as new:
            fcntl.flock(old, fcntl.LOCK_EX)
            clock = Clock()
            self.assertFalse(duck.lock_take(new, 1.0, clock,
                                            lambda s: setattr(clock, "t", clock.t + s)))

    def test_finish_restores(self):
        fake = SoundSourceFake({"Safari": 100})
        path = duck.SoundSourcePath(self.dir, fake, names_source=lambda p: set(),
                                    soundsource_source=lambda: True)
        path.want("duck", (1,), 0.25, True)
        path.step()
        self.assertEqual(fake.sources["Safari"], 25)
        # Without SoundSource the end touches nothing
        duck.finish(path, self.dir, soundsource_source=lambda: False)
        self.assertEqual(fake.sources["Safari"], 25)
        duck.finish(path, self.dir, soundsource_source=lambda: True)
        self.assertEqual(fake.sources["Safari"], 100)
        self.assertFalse((self.dir / duck.BACKUP).exists())


class Setup(unittest.TestCase):
    """duck shortcuts: sign, open, wait for the import, first call."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="duck")) / "shortcuts"
        self.addCleanup(shutil.rmtree, self.dir.parent)
        self.fake = SoundSourceFake({"Safari": 100, "Boost": 150}, present=False)
        self.sc = duck.Shortcuts(self.fake)
        self.clock = Clock()

    def setup(self):
        return duck.setup(self.sc, self.dir, report=lambda _: None, clock=self.clock,
                          sleep=lambda s: setattr(self.clock, "t", self.clock.t + s))

    def test_setup(self):
        ok, message = self.setup()
        self.assertTrue(ok, message)
        signed = [a for a in self.fake.calls if a[:2] == ["shortcuts", "sign"]]
        self.assertEqual([a[3] for a in signed], ["people-who-know-me"] * 2)
        self.assertEqual(sorted(self.dir.iterdir()), [], "signed files do not stay")
        # "set" with an effect: one point down and back, the source above 100 % never
        self.assertEqual(len(self.fake.runs(SET_ID)), 2)
        self.assertEqual(self.fake.sources, {"Safari": 100, "Boost": 150})

    def test_set_without_access_to_soundsource(self):
        self.fake.set_works = False
        ok, message = self.setup()
        self.assertFalse(ok)
        self.assertIn("has no effect", message)
        self.assertEqual(len(self.fake.runs(SET_ID)), duck.SETUP_ATTEMPTS + 1)

    def test_without_a_playing_program(self):
        self.fake.sources = {}
        ok, message = self.setup()
        self.assertTrue(ok)
        self.assertIn("first ducking", message)

    def test_already_present_without_import(self):
        self.fake.listing = SoundSourceFake().listing
        self.assertTrue(self.setup()[0])
        self.assertFalse([a for a in self.fake.calls if a[:1] == ["open"]])

    def test_signing_fails(self):
        self.fake.signing_works = False
        ok, message = self.setup()
        self.assertFalse(ok)
        self.assertIn("signed", message)
        self.assertEqual(sorted(self.dir.iterdir()), [])

    def test_import_does_not_happen(self):
        self.fake.import_on_open = False
        ok, message = self.setup()
        self.assertFalse(ok)
        self.assertIn("Not imported", message)
        self.assertGreaterEqual(self.clock.t - 1000.0, duck.SETUP_WAIT)

    def test_read_does_not_answer(self):
        self.fake.lose = duck.SETUP_ATTEMPTS
        ok, message = self.setup()
        self.assertFalse(ok)
        self.assertIn("does not answer", message)


class Values(unittest.TestCase):
    def test_level_and_factor(self):
        tmp = Path(tempfile.mkdtemp(prefix="duck"))
        self.addCleanup(shutil.rmtree, tmp)
        self.assertEqual(duck.level_read(tmp), duck.LEVEL_DEFAULT)
        for content, expected in (("30\n", 30), ("250\n", 100), ("x\n", 50), ("", 50)):
            (tmp / duck.LEVEL).write_text(content)
            self.assertEqual(duck.level_read(tmp), expected, content)
        self.assertEqual([duck.factor(p) for p in (0, 50, 100, 120)], [0.0, 0.25, 1.0, 1.0])

    def test_broken_state_is_none(self):
        tmp = Path(tempfile.mkdtemp(prefix="duck"))
        self.addCleanup(shutil.rmtree, tmp)
        self.assertIsNone(duck.state_read(tmp / "missing"))
        (tmp / "z").write_text("{broken")
        self.assertIsNone(duck.state_read(tmp / "z"))
        (tmp / "z").write_text("[1]")
        self.assertIsNone(duck.state_read(tmp / "z"))


class RealLock(unittest.TestCase):
    """On macOS: F_GETLK sees a flock lock of another process without taking it, and a second
    watch ends with RC_ALREADY_RUNNING. Elsewhere the watch ends with 1."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="duck"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.lock = self.tmp / "player.lock"
        self.lock.write_text("4242 1999990")

    def test_probe_and_second_watch(self):
        if sys.platform != "darwin":
            with mock.patch("sys.stderr", io.StringIO()):
                self.assertEqual(duck.watch_run(self.tmp, self.lock, self.tmp / "z",
                                                output=lambda _: None,
                                                runner=SoundSourceFake()), 1)
            return
        self.assertEqual(duck.lock_check(self.lock), (False, ""))
        holder = subprocess.Popen(
            [sys.executable, "-c", "import fcntl, sys, time\n"
             "f = open(sys.argv[1], 'a+'); fcntl.flock(f, fcntl.LOCK_EX)\n"
             "print('ok', flush=True); time.sleep(30)", str(self.lock)],
            stdout=subprocess.PIPE, text=True)
        self.addCleanup(holder.stdout.close)
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        self.assertEqual(holder.stdout.readline().strip(), "ok")
        self.assertEqual(duck.lock_check(self.lock), (True, "4242 1999990"))
        # The probe does not take the lock: a flock here keeps failing
        with open(self.lock) as f, self.assertRaises(OSError):
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with open(self.tmp / duck.WATCH_LOCK, "a+") as single:
            fcntl.flock(single, fcntl.LOCK_EX)
            with mock.patch("sys.stderr", io.StringIO()):
                begin = time.monotonic()
                rc = duck.watch_run(self.tmp, self.lock, self.tmp / "z",
                                    output=lambda _: None,
                                    runner=SoundSourceFake(), wait=0.5)
        self.assertEqual(rc, duck.RC_ALREADY_RUNNING)
        self.assertGreaterEqual(time.monotonic() - begin, 0.5)

    def test_process_paths(self):
        """On macOS the own process is in the list with its program; elsewhere it is empty. A
        copy of a program under the path of SoundSource is no use as a fake: macOS kills copied
        system programs at once (signal 9, measured on Stimmwerk, 2026-12-05)."""
        paths = duck.process_paths()
        if sys.platform != "darwin":
            self.assertEqual(paths, {})
            self.assertFalse(duck.soundsource_running())
            return
        self.assertEqual(os.path.realpath(paths[os.getpid()]), os.path.realpath(sys.executable))

    def test_soundsource_recognized_by_path(self):
        app = "/Applications/SoundSource.app/Contents/MacOS/SoundSource"
        self.assertTrue(duck.soundsource_running({1: "/sbin/launchd", 2: app}))
        elsewhere = "/Volumes/Programs" + duck.SOUNDSOURCE
        self.assertTrue(duck.soundsource_running({2: elsewhere}))
        self.assertFalse(duck.soundsource_running(
            {3: "/Library/Application Support/Rogue Amoeba/arkaudiod",
             4: "/Applications/SoundSource.app/Contents/MacOS/Helper"}))

    def test_watch_ends_without_switch(self):
        if sys.platform != "darwin":
            return  # on Linux test_probe_and_second_watch covers the abort
        lines = []
        begin = time.monotonic()
        rc = duck.watch_run(self.tmp, self.lock, self.tmp / "z", output=lines.append,
                            runner=SoundSourceFake(present=False))
        self.assertEqual(rc, 0)
        self.assertLess(time.monotonic() - begin, 2)
        # As long as the ducking over SoundSource rests, the watch does not report the shortcuts
        expected = [{"watch": "ready", "version": duck.VERSION}]
        if duck.soundsource_ducks():
            expected.append({"shortcuts": False})
        self.assertEqual(lines, expected)
        import signal
        self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)

    def test_restored_even_without_a_reader(self):
        """stdout closed: the watch ends without a message and restores over SoundSource if it
        is running. Here it runs only if it runs on this Mac; otherwise everything stays."""
        if sys.platform != "darwin":
            return
        (self.tmp / duck.SWITCH).touch()
        duck.backup_write(self.tmp, {"ducked": {"Safari": {"normal": 100,
                                                           "target": 25}}})
        fake = SoundSourceFake({"Safari": 25})

        def output(line):
            if "alive" in line:
                raise BrokenPipeError

        with mock.patch.object(duck, "soundsource_running", return_value=True):
            rc = duck.watch_run(self.tmp, self.lock, self.tmp / "z", output=output,
                                runner=fake)
        self.assertEqual(rc, 0)
        self.assertEqual(fake.sources, {"Safari": 100})
        self.assertFalse((self.tmp / duck.BACKUP).exists())


class Coupling(unittest.TestCase):
    """What the watch reads from speech_service.py: the word in the lock file, the field of the
    PID behind it and the field of the microphone pause in the state file."""

    def test_word_field_and_pid(self):
        source = (REPO / "tools" / "speech_service.py").read_text(encoding="utf-8")
        word = re.search(r'^LOCK_HOLDER = "([^"]+)"', source, re.M)
        self.assertEqual(word.group(1), duck.LOCK_HOLDER)
        self.assertIn('file.write(f"{LOCK_HOLDER} {int(time.time())} {os.getpid()}")', source)
        playing = re.search(r'^LOCK_PLAYING = "([^"]+)"', source, re.M)
        self.assertEqual(playing.group(1), duck.PLAYING)
        self.assertIn('self._file.write(f" {LOCK_PLAYING}")', source)
        self.assertIn(f'content["{duck.MICROPHONE_BUSY}"]', source)

    def test_app_is_exempt_from_the_microphone(self):
        import microphone
        identity = (REPO / "app" / "identity.sh").read_text(encoding="utf-8")
        bundle = re.search(r'^readonly IDENTIFIER="([^"]+)"', identity, re.M).group(1)
        self.assertIn(bundle, microphone.IGNORE_DEFAULT)


if __name__ == "__main__":
    unittest.main()
