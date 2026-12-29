"""
duck.py - Watch for ducking other sound sources while voicemill speaks (macOS)

Standard library and ctypes only, so that it runs with every Python from 3.9. The Mac app starts
the watch via `claude_speak.py duck watch` as long as the switch is on, and reads its lines on
stdout. This file decides when to duck and who is exempt. Ducking takes one of two paths:

- Without SoundSource the app ducks itself (Ducker.swift): a process tap of Core Audio takes the
  sound of all other programs and plays it back quieter.
- With SoundSource (Rogue Amoeba) the watch ducks itself through two shortcuts that operate
  SoundSource (SoundSourcePath). A tap does not work then: SoundSource intercepts the sound of
  other programs and plays it out through its own service arkaudiod, the voice included. A tap on
  everything except voicemill ducked the voice too, one without arkaudiod did not run at all, one
  only on Safari left Safari loud (measured on Stimmwerk, 2026-12-05). This path rests as long as
  live activities for Shortcuts are on (soundsource_ducks(), reason at SOUNDSOURCE_DUCKS): then
  nothing ducks with SoundSource, and the watch only restores what is ducked and backed up in
  SoundSource.

When: sound of voicemill plays on a device only under player.lock, from the service that plays
itself and from LOCK_PY in the hook script (sound of other computers, replay). The watch asks
every ROUND seconds with fcntl(F_GETLK) whether someone holds the lock, and never takes it itself:
if it held it even briefly, waiting players would read the content of the last holder and send
SIGTERM to a PID that no longer exists (STOP_PY). On macOS F_GETLK sees a flock lock, on Linux it
does not (measured on Stimmwerk, 2026-12-05).

- Ducking starts only after HITS rounds in a row. LOCK_PY holds the lock without sound too
  (project muted over ssh), 204 to 216 ms measured on Stimmwerk; two rounds missed that at times.
- The service locks before it computes the first sentence, about 2.5 s before the first audio
  (measured on Stimmwerk, 2026-12-05). For it the watch therefore waits LEAD_IN seconds, unless the
  first audio is already with the player: then PLAYING is in the lock file, and it ducks at once.
- Silent means: the service holds the lock in a pause (microphone_busy or pause in
  speech_service.state), or a holder with a PID holds it longer than
  LOCK_AGE: that one hangs (broken connection) and releases it only when someone else wants to
  play.
- Back only after RUN_ON seconds without sound, so that the music does not pump between a
  question and the answer or between two answers; in between the lock is free briefly.
- Exempt are the app (parent process), the watch, the service (PID from the lock file or the
  state file) and the holder of the lock, each with its children: the player of LOCK_PY is a
  child. Two taps that tap each other paralysed Core Audio (measured on Stimmwerk, 2026-12-05);
  that is why the app always exempts itself, and only one watch runs.
- The factor comes from LEVEL next to player.lock (slider of the app, 0 to 100 percent, without a
  file LEVEL_DEFAULT), quadratic like the slider of the volume.

The path over SoundSource, measured in the prototype of 2026-12-05 on Stimmwerk (SoundSource
6.2.0, macOS 27.2):

- "voicemill read" outputs the active sources (sound in the last 60 s), header line HEADER_LINE,
  then name and volume per source. "voicemill set" gets {name: value} on stdin and sets every
  active source whose name is in it. The computing happens here, not in the shortcut.
- Called by the identifier from `shortcuts list`, because Shortcuts keeps names in NFD; output
  only through -o into a file, because a shortcut with input writes nothing to stdout.
- Nothing relies on the reply of "set": it was missing in 11 of 12 runs although the actions
  ran. Therefore read first, back up the normal values (BACKUP), then set and verify with a second
  read. A name leaves the backup only when a read shows that it is back or that the user moved its
  slider.
- The names of the voice in SoundSource (source_names): the name of the app if the responsible
  process lies in an app bundle ("T3 Code (Beta)"), otherwise the file name of the program
  ("python3.12" for the service from the terminal and from the app, "ffmpeg" for the sound of
  other computers). Foreign programs with the same file name therefore stay loud.
- Every end path of the watch restores. Only a hard crash leaves other programs quiet until the
  watch runs again and catches up.

Usage:
    python3 -I tools/duck.py --lock PATH --state PATH
        For tests and the terminal; the app calls the hook script, which knows the paths.

Lines on stdout, one JSON line each:
    {"watch": "ready", "version": 4}
    {"shortcuts": true|false|null}    at every change: both shortcuts present; null as soon as the
                                      path over SoundSource rests (from VERSION 4), before no line
    {"duck": true, "exempt": [PID, ...], "factor": 0.25}   again as soon as something changes
    {"duck": false}
    {"soundsource": true|false}       at the start and at every change; while true, no tap
    {"soundsource_ducks": true|false}     the path over SoundSource ducked or restored
    {"shortcuts_error": true|false}       ERROR_LIMIT calls in a row failed, or fine again
    {"alive": true}                                                 every second

Exit codes: 0 end (switch off, parent process gone, SIGTERM, stdout closed), 1 not possible here
(no macOS) or error, 2 wrong call, 3 another watch still runs after WATCH_WAIT seconds.
"""

# Without the import the annotations with X | None fail under Python 3.9 (system Python of macOS)
from __future__ import annotations

import argparse
import contextlib
import ctypes
import json
import math
import os
import plistlib
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import uuid
from pathlib import Path

ROUND = 0.2  # seconds between two queries of the lock, as LOCK_ROUND in the service
HITS = 3  # rounds in a row before ducking (0.4 s, above the hold without sound)
RUN_ON = 1.0  # seconds without sound before the sound comes back; covers the gap between answers
LEAD_IN = 1.0  # seconds after the service locked before ducking, without PLAYING
ALIVE = 1.0  # seconds between two signs of life; the app drops the tap after 3 s without one
LOCK_AGE = 600  # as in the hook script: a holder with a PID that holds longer hangs
LEVEL_DEFAULT = 50  # percent, quadratic about -12 dB; slider of the app
SOUNDSOURCE_ROUND = 2.0  # seconds between two looks at the process list
VERSION = 4  # state of the lines; the app does not check it, it is there for debugging
# Up to this long a new watch waits until the old one has restored: a running ducking (read three
# times with a deadline, set, verify) and the restoring after it
WATCH_WAIT = 40.0

# Program file of SoundSource, at the end of the path; wherever the app lies
SOUNDSOURCE = "/SoundSource.app/Contents/MacOS/SoundSource"
SOUNDSOURCE_BUNDLE = "com.rogueamoeba.soundsource"

# Shortcuts for SoundSource. Names without umlauts: "shortcuts run" did not find a name with an
# umlaut (measured on Stimmwerk). A new format version gets new names, so old shortcuts do not answer
# wrongly
SHORTCUT_READ = "voicemill read"
SHORTCUT_SET = "voicemill set"
HEADER_LINE = "voicemill 1"
# Always exempt: the name of the app and the names under which SoundSource lists the sound of
# other computers (measured "ffmpeg" and "sshd-session", depending on the ssh session). It stays
# active for 60 s after speaking and would otherwise be ducked here at the next speaking
# (measured on Stimmwerk, 2026-12-05)
VOICE_NAMES = ("voicemill", "ffmpeg", "sshd", "sshd-session")
# "Get Value for Key" reads a dot in the key as a path and aborts the whole shortcut on a missing
# key such as "python3.12" (measured on Stimmwerk, 2026-12-05). That is why "set" and
# Shortcuts.set() swap the dot for this character before the lookup: U+2024 ONE DOT LEADER,
# which looks like a dot
DOT = "\U00002024"
READ_DEADLINE = 3.0  # seconds; warm 0.29 to 0.38 s on Stimmwerk
READ_ATTEMPTS = 3  # a read without a header line counts as lost and is repeated
SET_DEADLINE = 2.0  # seconds; the actions take 0.5 s on Stimmwerk, the reply is mostly missing
CATCH_UP = 5.0  # seconds between two attempts to restore a source
GIVE_UP = 1800  # seconds without success, after that only check names the source
# Whether the watch may duck over SoundSource; effective only together with
# live_activities_off(), together soundsource_ducks(). Under macOS 27 every `shortcuts run`
# creates a live activity that the system process WidgetRenderer_Activities never releases: 1 to
# 2 MB per call, also without SoundSource and over "Shortcuts Events"; after a day of testing
# 10.7 GB and two full cores at idle, the whole Mac reacted sluggishly (measured on Stimmwerk,
# 2026-12-06 under 27.2). Since 27.3 live activities can be switched off per app (System Settings
# > Menu Bar > Live Activities). With the switch for Shortcuts off the renderer stayed the same
# over 20 calls, with it on it grew by 1.8 MB per call (measured on Stimmwerk, 2026-12-16). It is
# on by default. While the path rests, the watch only restores a backup that is lying there, and
# rarely
SOUNDSOURCE_DUCKS = True
# State of the switch: AppAuthorizationRecords, key LIVE_SHORTCUTS, 0 means off. Before
# macOS 27.3 the entry is missing; then the path rests, because nobody measured there without loss
LIVE_ACTIVITIES = Path.home() / "Library" / "Preferences" / "com.apple.liveactivitiesd.plist"
LIVE_SHORTCUTS = "com.apple.shortcuts"
LIVE_HINT = ("in System Settings under Menu Bar > Live Activities turn off the switch for "
             "Shortcuts")
CATCH_UP_RESTING = 60.0  # seconds between two attempts while the path rests
SHORTCUTS_ROUND = 10.0  # seconds between two looks at the shortcuts
ERROR_LIMIT = 3  # failed calls in a row before the app shows "disturbed"
SETUP_DEADLINE = 30.0  # seconds per call during setup; the first ones after the import hang
SETUP_ATTEMPTS = 5
SETUP_WAIT = 300.0  # seconds until the user has confirmed the import

# Names of the files next to player.lock, as in the hook script (DUCK, DUCK_LEVEL)
SWITCH = "duck"
LEVEL = "duck-level"
WATCH_LOCK = "duck.watch"
BACKUP = "duck.soundsource"
BACKUP_LOCK = "duck.soundsource.lock"
LOCK_HOLDER = "service"  # as in speech_service.py: the service writes a word instead of a PID
PLAYING = "playing"  # as LOCK_PLAYING in speech_service.py: the first audio is with the player
# Fields of the state file in the pause for a busy microphone and in the one by hand
MICROPHONE_BUSY = "microphone_busy"
PAUSE_BY_HAND = "pause"

RC_ALREADY_RUNNING = 3

# Result of a step on the path over SoundSource
OK, NOTHING, ERROR = "ok", "nothing", "error"

# struct flock on macOS: off_t l_start, off_t l_len, pid_t l_pid, short l_type, short l_whence
_FLOCK_DARWIN = "qqihh"


def level_read(dir: Path) -> int:
    """Percent from LEVEL: without a file, unreadable or without a number in the first line
    LEVEL_DEFAULT, above 100 counts as 100 (100 means: not quieter)."""
    try:
        content = (dir / LEVEL).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return LEVEL_DEFAULT
    line = (content.splitlines()[:1] or [""])[0].strip()
    if not line or line.strip("0123456789"):
        return LEVEL_DEFAULT
    return min(int(line), 100)


def factor(percent: int) -> float:
    """Amplitude of the ducked sound, quadratic like volume_factor in the service."""
    return round((max(0, min(percent, 100)) / 100.0) ** 2, 4)


def lock_check(path: Path) -> tuple[bool, str]:
    """(held, content) via F_GETLK, without taking the lock. macOS only: the format of
    struct flock is the one of Darwin, and on Linux F_GETLK does not see a flock lock."""
    import fcntl

    try:
        fd = os.open(path, os.O_RDWR)
    except OSError:
        return False, ""
    try:
        request = struct.pack(_FLOCK_DARWIN, 0, 0, 0, fcntl.F_WRLCK, 0)
        lock_type = struct.unpack(_FLOCK_DARWIN, fcntl.fcntl(fd, fcntl.F_GETLK, request))[3]
        if lock_type == fcntl.F_UNLCK:
            return False, ""
        return True, os.pread(fd, 200, 0).decode("utf-8", "replace")
    except OSError:
        return False, ""
    finally:
        os.close(fd)


def state_read(path: Path) -> dict | None:
    """State file of the service, None if it is missing or broken."""
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return content if isinstance(content, dict) else None


_libproc = None


def _proc():
    """libproc with the signatures needed here (macOS only)."""
    global _libproc
    if _libproc is None:
        lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        lib.proc_listchildpids.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
        lib.proc_listchildpids.restype = ctypes.c_int
        lib.proc_listallpids.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.proc_listallpids.restype = ctypes.c_int
        lib.proc_pidpath.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        lib.proc_pidpath.restype = ctypes.c_int
        _libproc = lib
    return _libproc


def children(pid: int) -> list[int]:
    """All descendants of a process via proc_listchildpids (macOS); elsewhere empty."""
    if sys.platform != "darwin" or pid <= 0:
        return []
    buffer = (ctypes.c_int * 256)()
    count = _proc().proc_listchildpids(pid, buffer, ctypes.sizeof(buffer))
    direct = [buffer[i] for i in range(max(0, min(count, 256))) if buffer[i] > 0]
    return direct + [n for c in direct for n in children(c)]


def process_paths() -> dict[int, str]:
    """Program path per PID via proc_listallpids and proc_pidpath (macOS); elsewhere empty.
    Processes whose path is not readable (another user) are missing."""
    if sys.platform != "darwin":
        return {}
    lib = _proc()
    buffer = (ctypes.c_int * 8192)()
    count = lib.proc_listallpids(buffer, ctypes.sizeof(buffer))
    path = ctypes.create_string_buffer(4096)
    paths = {}
    for i in range(max(0, min(count, 8192))):
        if buffer[i] > 0 and lib.proc_pidpath(buffer[i], path, ctypes.sizeof(path)) > 0:
            paths[buffer[i]] = path.value.decode("utf-8", "replace")
    return paths


def soundsource_running(paths=None) -> bool:
    """Whether SoundSource runs, by the program paths of all processes; outside macOS False.
    It asks for the app, not for arkaudiod: the service also belongs to other programs of Rogue
    Amoeba and keeps running when SoundSource has quit."""
    paths = process_paths() if paths is None else paths
    return any(p.endswith(SOUNDSOURCE) for p in paths.values())


_live_state: tuple = (None, None)


def live_activities(path: Path | None = None) -> bool | None:
    """Switch for live activities of Shortcuts (LIVE_ACTIVITIES): False means off, True on, None
    no switch (file or entry missing, for example before macOS 27.3, or not readable). The watch
    asks every round; the file is read only when its timestamp changes. It reads the file, not
    cfprefsd: on 2026-12-16 a flip of the switch showed up there within two minutes, before the next
    measuring run (measured on Stimmwerk); faster has not been measured."""
    path = path or LIVE_ACTIVITIES
    global _live_state
    try:
        stamp = (str(path), path.stat().st_mtime_ns)
    except OSError:
        return None
    if _live_state[0] == stamp:
        return _live_state[1]
    try:
        with open(path, "rb") as file:
            content = plistlib.load(file)
    except (OSError, plistlib.InvalidFileException, ValueError):
        return None
    entries = content.get("AppAuthorizationRecords") if isinstance(content, dict) else None
    value = entries.get(LIVE_SHORTCUTS) if isinstance(entries, dict) else None
    # 0 and False mean off; True is == 1, but never == 0
    state = None if not isinstance(value, (int, bool)) else value != 0
    _live_state = (stamp, state)
    return state


def live_activities_off(path: Path | None = None) -> bool:
    """Whether live activities for Shortcuts are off; without a switch False."""
    return live_activities(path) is False


def soundsource_ducks() -> bool:
    """Whether the watch may duck over SoundSource: SOUNDSOURCE_DUCKS and the switch for live
    activities of Shortcuts off."""
    return SOUNDSOURCE_DUCKS and live_activities_off()


_responsible_fn = None


def responsible(pid: int) -> int | None:
    """PID of the process to which macOS attributes the process (privacy, sound in SoundSource),
    via responsibility_get_pid_responsible_for_pid from libSystem. The function is not public;
    if it is missing, outside macOS and for processes of other users None."""
    global _responsible_fn
    if sys.platform != "darwin" or pid <= 0:
        return None
    if _responsible_fn is None:
        try:
            lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
            fn = lib.responsibility_get_pid_responsible_for_pid
        except (OSError, AttributeError):
            return None
        fn.argtypes = [ctypes.c_int]
        fn.restype = ctypes.c_int
        _responsible_fn = fn
    r = _responsible_fn(pid)
    return r if r > 0 else None


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _bundle_names(bundle: str) -> set[str]:
    """Directory name, CFBundleName and CFBundleDisplayName of an app bundle."""
    names = {Path(bundle).stem}
    try:
        info = plistlib.loads((Path(bundle) / "Contents" / "Info.plist").read_bytes())
    except (OSError, ValueError):
        return names
    if isinstance(info, dict):
        for k in ("CFBundleName", "CFBundleDisplayName"):
            value = info.get(k)
            if isinstance(value, str) and value:
                names.add(value)
    return names


def source_names(pids, paths=None, responsible_source=None) -> set[str]:
    """Names under which the sound of these PIDs can appear in SoundSource, NFC-normalized: per
    PID the file name of its program, the file name of the program of the responsible process
    and, if that lies in an app bundle, its names; always VOICE_NAMES as well. Measured on
    Stimmwerk, 2026-12-05: service from T3 Code "T3 Code (Beta)", from the terminal and from the
    app "python3.12", sound of other computers "ffmpeg" or "sshd-session"."""
    paths = process_paths() if paths is None else paths
    responsible_source = responsible_source or responsible
    names = set(VOICE_NAMES)
    for pid in pids:
        own = paths.get(pid)
        if own:
            names.add(Path(own).name)
        r = responsible_source(pid)
        in_charge = paths.get(r) if r else None
        if in_charge:
            names.add(Path(in_charge).name)
            if ".app/" in in_charge:
                names |= _bundle_names(in_charge[:in_charge.index(".app/") + 4])
    return {_nfc(n) for n in names if n}


# Shortcuts as a plist. Encoding after the source code of Cherri (shortcut.go): condition 100
# means "has any value", prefix 1 "all conditions"; loop and condition consist of a start
# (WFControlFlowMode 0) and an end (2) with the same GroupingIdentifier; properties of an item
# via WFPropertyVariableAggrandizement. Import without a red action on 2026-12-05 (Stimmwerk).

_PLACEHOLDER = "\U0000fffc"  # U+FFFC OBJECT REPLACEMENT CHARACTER: stands for an inserted value


def _id() -> str:
    return str(uuid.uuid4()).upper()


def _action(identifier: str, params: dict) -> dict:
    return {"WFWorkflowActionIdentifier": identifier, "WFWorkflowActionParameters": params}


def _soundsource(intent: str, params: dict) -> dict:
    descriptor = {"AppIntentIdentifier": intent, "BundleIdentifier": SOUNDSOURCE_BUNDLE,
                  "Name": "SoundSource"}
    return _action(f"{SOUNDSOURCE_BUNDLE}.{intent}",
                   dict(params, AppIntentDescriptor=descriptor))


def _attachment(value: dict) -> dict:
    return {"Value": value, "WFSerializationType": "WFTextTokenAttachment"}


def _output(name: str, output_id: str) -> dict:
    return {"OutputName": name, "OutputUUID": output_id, "Type": "ActionOutput"}


def _variable(name: str) -> dict:
    return {"Type": "Variable", "VariableName": name}


def _item(prop: str | None = None) -> dict:
    """The item of the running loop, on request a property of it."""
    value = _variable("Repeat Item")
    if prop:
        value["Aggrandizements"] = [{"Type": "WFPropertyVariableAggrandizement",
                                     "PropertyName": prop}]
    return value


def _text(*parts) -> dict:
    """Text from strings and inserted values; positions in UTF-16 units."""
    s, values = "", {}
    for t in parts:
        if isinstance(t, str):
            s += t
        else:
            values[f"{{{len(s.encode('utf-16-le')) // 2}, 1}}"] = t
            s += _PLACEHOLDER
    return {"Value": {"string": s, "attachmentsByRange": values},
            "WFSerializationType": "WFTextTokenString"}


def _end(identifier: str, group: str, action_id: str | None = None) -> dict:
    return _action(identifier, {"GroupingIdentifier": group, "WFControlFlowMode": 2,
                                "UUID": action_id or _id()})


def _shortcut(actions: list, has_input: bool) -> dict:
    return {
        "WFWorkflowActions": actions,
        "WFWorkflowClientVersion": "4711.1.1",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowHasShortcutInputVariables": has_input,
        "WFWorkflowInputContentItemClasses": ["WFStringContentItem"],
        "WFWorkflowOutputContentItemClasses": ["WFStringContentItem"],
        "WFWorkflowTypes": [],
        "WFWorkflowImportQuestions": [],
        "WFQuickActionSurfaces": [],
        "WFWorkflowIcon": {"WFWorkflowIconGlyphNumber": 59511,
                           "WFWorkflowIconStartColor": 4282601983},
    }


def shortcut_read() -> dict:
    """"voicemill read": HEADER_LINE, then per active source name, tab, volume."""
    sources, group, loop, merged = (_id() for _ in range(4))
    return _shortcut([
        _soundsource("GetActiveApplications", {"UUID": sources}),
        _action("is.workflow.actions.repeat.each",
                {"GroupingIdentifier": group, "WFControlFlowMode": 0,
                 "WFInput": _attachment(_output("Active Applications", sources))}),
        _action("is.workflow.actions.gettext",
                {"UUID": _id(),
                 "WFTextActionText": _text(_item("Name"), "\t", _item("Volume"))}),
        _end("is.workflow.actions.repeat.each", group, loop),
        _action("is.workflow.actions.text.combine",
                {"UUID": merged, "WFTextSeparator": "New Lines",
                 "text": _attachment(_output("Repeat Results", loop))}),
        _action("is.workflow.actions.output",
                {"WFOutput": _text(HEADER_LINE + "\n", _output("Combined Text", merged)),
                 "WFNoOutputSurfaceBehavior": "Respond"}),
    ], False)


def shortcut_set() -> dict:
    """"voicemill set": input {name: value}, DOT instead of a dot in the name; sets every active
    source whose name is in it. No GetSource by name, that hung in the prototype until it was
    aborted."""
    dictionary, sources, value, name, merged, key = (_id() for _ in range(6))
    loop, condition = _id(), _id()
    has_value = {"WFCondition": 100, "WFInput": {
        "Type": "Variable", "Variable": _attachment(_output("Dictionary Value", value))}}
    return _shortcut([
        _action("is.workflow.actions.detect.dictionary",
                {"UUID": dictionary, "WFInput": _attachment({"Type": "ExtensionInput"})}),
        _soundsource("GetActiveApplications", {"UUID": sources}),
        _action("is.workflow.actions.repeat.each",
                {"GroupingIdentifier": loop, "WFControlFlowMode": 0,
                 "WFInput": _attachment(_output("Active Applications", sources))}),
        _action("is.workflow.actions.text.replace",
                {"UUID": key, "WFInput": _text(_item("Name")),
                 "WFReplaceTextFind": ".", "WFReplaceTextReplace": DOT,
                 "WFReplaceTextCaseSensitive": True, "WFReplaceTextRegularExpression": False}),
        _action("is.workflow.actions.getvalueforkey",
                {"UUID": value, "WFDictionaryKey": _text(_output("Updated Text", key)),
                 "WFInput": _attachment(_output("Dictionary", dictionary))}),
        _action("is.workflow.actions.conditional", {
            "GroupingIdentifier": condition, "WFControlFlowMode": 0,
            "WFConditions": {"Value": {"WFActionParameterFilterPrefix": 1,
                                       "WFActionParameterFilterTemplates": [has_value]},
                             "WFSerializationType": "WFContentPredicateTableTemplate"}}),
        _soundsource("SetSourceVolumeIntent",
                     {"UUID": _id(), "operation": "set", "source": _attachment(_item()),
                      "volume": _attachment(_output("Dictionary Value", value))}),
        _action("is.workflow.actions.gettext",
                {"UUID": name, "WFTextActionText": _text(_item("Name"))}),
        _action("is.workflow.actions.appendvariable",
                {"WFVariableName": "applied", "WFInput": _attachment(_output("Text", name))}),
        _end("is.workflow.actions.conditional", condition),
        _end("is.workflow.actions.repeat.each", loop),
        _action("is.workflow.actions.text.combine",
                {"UUID": merged, "WFTextSeparator": "New Lines",
                 "text": _attachment(_variable("applied"))}),
        _action("is.workflow.actions.output",
                {"WFOutput": _text(HEADER_LINE + "\n", _output("Combined Text", merged)),
                 "WFNoOutputSurfaceBehavior": "Respond"}),
    ], True)


SHORTCUTS = {SHORTCUT_READ: shortcut_read, SHORTCUT_SET: shortcut_set}


def _number(value: float):
    """Whole number where it is one: SoundSource gets 50, not 50.0."""
    return int(value) if float(value).is_integer() else value


def _equal(a: float, b: float) -> bool:
    return abs(a - b) < 0.5


def output_parse(text: str) -> dict | None:
    """Volume per name from the output of "read"; None without a header line (output lost,
    not "no source"). Names stay as SoundSource delivers them, because "set" compares exactly
    them. Numbers also with a decimal comma."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != HEADER_LINE:
        return None
    values = {}
    for line in lines[1:]:
        name, _, value = line.rpartition("\t")
        try:
            number = float(value.strip().replace(",", "."))
        except ValueError:
            continue
        if name and math.isfinite(number):
            values[name] = _number(number)
    return values


def set_input(values: dict) -> str:
    """Input for "set": JSON, DOT instead of a dot in the name, whole numbers without ".0"."""
    return json.dumps({n.replace(".", DOT): _number(v) for n, v in values.items()},
                      ensure_ascii=False)


class Runner:
    """Starts a program with input on stdin and a deadline; cancel() ends the running call from
    another thread. Own process group, so that a SIGINT in the terminal does not hit it; stderr
    goes where the one of the watch goes (log of the app)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._process = None

    def __call__(self, argv: list, input_text: str | None,
                 deadline: float) -> tuple[int | None, str]:
        try:
            p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 start_new_session=True)
        except OSError as e:
            print(f"{argv[0]} cannot be started: {e}", file=sys.stderr)
            return None, ""
        with self._lock:
            self._process = p
        try:
            out, _ = p.communicate((input_text or "").encode("utf-8"), timeout=deadline)
            return p.returncode, out.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            return None, ""
        finally:
            with self._lock:
                self._process = None

    def cancel(self) -> None:
        with self._lock:
            p = self._process
        if p is not None and p.poll() is None:
            p.kill()


class Shortcuts:
    """Calls of "read" and "set" via `shortcuts`. The runner is replaceable, so that no test
    starts a real `shortcuts`. halt() says whether no call should begin anymore."""

    def __init__(self, runner=None, halt=None):
        self.runner = runner or Runner()
        self.halt = halt or (lambda: False)

    def ids(self) -> dict:
        """Identifier per name (NFC) from `shortcuts list --show-identifiers`, lines "Name (UUID)"."""
        rc, out = self.runner(["shortcuts", "list", "--show-identifiers"], None, 10.0)
        if rc != 0:
            return {}
        result = {}
        for line in out.splitlines():
            name, _, rest = line.rstrip().rpartition(" (")
            if name and rest.endswith(")"):
                result[_nfc(name)] = rest[:-1]
        return result

    def present(self) -> bool:
        available = self.ids()
        return all(n in available for n in SHORTCUTS)

    def run(self, name: str, input_text: str | None, deadline: float) -> tuple[int | None, str]:
        """rc and content of the file behind -o; (None, "") without a shortcut or after halt."""
        if self.halt():
            return None, ""
        shortcut_id = self.ids().get(name)
        if not shortcut_id:
            return None, ""
        with tempfile.TemporaryDirectory(prefix="voicemill-shortcut") as tmp:
            target = Path(tmp) / "output.txt"
            rc, _ = self.runner(["shortcuts", "run", shortcut_id, "-o", str(target)], input_text,
                                deadline)
            try:
                return rc, target.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return rc, ""

    def read(self, deadline: float = READ_DEADLINE, attempts: int = READ_ATTEMPTS) -> dict | None:
        """Active sources with volume; None if no attempt delivered a header line."""
        for _ in range(attempts):
            if self.halt():
                return None
            values = output_parse(self.run(SHORTCUT_READ, None, deadline)[1])
            if values is not None:
                return values
        return None

    def set(self, values: dict, deadline: float = SET_DEADLINE) -> None:
        """Sets the sources and ends the call after the deadline. Reply and rc do not count
        (mostly missing in the prototype although it worked); read() verifies."""
        if values:
            self.run(SHORTCUT_SET, set_input(values), deadline)

    def cancel(self) -> None:
        cancel = getattr(self.runner, "cancel", None)
        if cancel:
            cancel()


@contextlib.contextmanager
def backup_lock(dir: Path):
    """flock on BACKUP_LOCK around every read, set and write of the backup: the watch and
    `duck off` in the hook script could otherwise restore at the same time."""
    import fcntl

    dir.mkdir(parents=True, exist_ok=True)
    with open(dir / BACKUP_LOCK, "a+") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        yield


def backup_read(dir: Path) -> dict:
    """{"since", "ducked": {name: {"normal", "target"}}, "back_since"}; without a file empty.
    Entries without two numbers are dropped."""
    try:
        data = json.loads((dir / BACKUP).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    raw = data.get("ducked")
    ducked = {}
    for name, entry in (raw.items() if isinstance(raw, dict) else ()):
        if isinstance(entry, dict) and all(
                isinstance(entry.get(k), (int, float)) and not isinstance(entry.get(k), bool)
                for k in ("normal", "target")):
            ducked[name] = {"normal": entry["normal"], "target": entry["target"]}
    data["ducked"] = ducked
    return data


def backup_write(dir: Path, data: dict) -> None:
    """Atomic via os.replace; without a ducked source the file is deleted."""
    path = dir / BACKUP
    if not data.get("ducked"):
        path.unlink(missing_ok=True)
        return
    tmp = path.with_name(f".{BACKUP}.{os.getpid()}")
    tmp.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def targets(active: dict, ducked: dict, exemptions, share: float) -> tuple[dict, dict]:
    """(to set, new backup) for a ducking to share (factor from factor()).

    - The target is max(1, normal value times share, rounded up); 0 would mean muted in
      SoundSource.
    - The normal value is the read value, or the backed up one if the name is backed up already:
      otherwise a second ducking backed up the ducked value and ducked 100 to 25 to 6.
    - Sources below 0 or above 100 % (boost) stay untouched.
    - Exempt names that are backed up (the voice now runs under this name), and names whose
      target is not below the normal value (slider at 100), get their normal value and stay
      backed up until the restoring has verified them."""
    exempt = {_nfc(n) for n in exemptions}
    new = {n: dict(e) for n, e in ducked.items()}
    to_set = {}
    for name, value in active.items():
        old = ducked.get(name)
        normal = old["normal"] if old else value
        target = max(1, math.ceil(round(normal * share, 6)))
        if _nfc(name) in exempt or target >= normal:
            if old and not _equal(value, normal):
                to_set[name] = normal
            continue
        if not 0 < normal <= 100:
            continue
        new[name] = {"normal": normal, "target": target}
        if not _equal(value, target):
            to_set[name] = target
    return to_set, new


def duck_soundsource(sc: Shortcuts, dir: Path, exemptions, share: float,
                     wall_clock=None) -> str:
    """One ducking: read, write the backup, set, verify with read. OK if the verification shows
    the targets, NOTHING without a change, ERROR without a header line or if a target is missing.
    The result of the verification never changes the backup: only the restoring deletes entries."""
    wall_clock = wall_clock or time.time
    with backup_lock(dir):
        active = sc.read()
        if active is None:
            return ERROR
        data = backup_read(dir)
        to_set, new = targets(active, data["ducked"] if data else {}, exemptions, share)
        if new and not data.get("ducked"):
            data["since"] = round(wall_clock())
        data["ducked"] = new
        data.pop("back_since", None)
        backup_write(dir, data)  # before setting: if it aborts, it is backed up
        if not to_set:
            return NOTHING
        sc.set(to_set)
        checked = sc.read()
    if checked is None:
        return ERROR
    return OK if all(_equal(checked[n], v) for n, v in to_set.items() if n in checked) \
        else ERROR


def restore(sc: Shortcuts, dir: Path, wall_clock=None) -> tuple[str, int]:
    """One attempt to restore the backed up sources: read, set only sources that still show their
    target, verify with read. Returns (result, number of sources that stay backed up).

    A name leaves the backup only when a read shows its normal value or a third value: then the
    user moved the slider, and their value counts. Inactive sources (paused, program quit) and
    everything after a lost read stay."""
    wall_clock = wall_clock or time.time
    with backup_lock(dir):
        data = backup_read(dir)
        ducked = data.get("ducked") or {}
        if not ducked:
            return NOTHING, 0
        data.setdefault("back_since", round(wall_clock()))
        result = NOTHING
        active = sc.read()
        if active is None:
            result = ERROR
        else:
            to_set = {}
            for name in [n for n in ducked if n in active]:
                if _equal(active[name], ducked[name]["target"]):
                    to_set[name] = ducked[name]["normal"]
                else:
                    del ducked[name]
                    result = OK
            if to_set:
                sc.set(to_set)
                checked = sc.read()
                if checked is None:
                    result = ERROR
                else:
                    result = OK
                    for name in to_set:
                        if name not in checked:
                            continue
                        if _equal(checked[name], ducked[name]["target"]):
                            result = ERROR
                        else:
                            del ducked[name]
        data["ducked"] = ducked
        backup_write(dir, data)
        return result, len(ducked)


def backup_describe(dir: Path, watch: bool, now: float | None = None) -> str | None:
    """Sentence for check when a backup is lying there: which sources with which normal value,
    who restores (watch: a watch is running) and whether the watch gave up after GIVE_UP
    seconds. Without a backup None."""
    data = backup_read(dir)
    ducked = data.get("ducked")
    if not ducked:
        return None
    now = time.time() if now is None else now
    names = ", ".join(f"{n} ({_number(e['normal'])} %)" for n, e in sorted(ducked.items()))
    back = data.get("back_since")
    if isinstance(back, (int, float)) and now - back >= GIVE_UP:
        return (f"Check the sliders in SoundSource: {names} could not be restored; in brackets "
                "the value before the ducking")
    since = data.get("since")
    when = (f" since {time.strftime('%H:%M', time.localtime(since))}"
            if isinstance(since, (int, float)) else "")
    who = ("the watch restores them as soon as they play again" if watch
           else "duck off restores them when SoundSource is running and they play")
    return (f"ducked in SoundSource{when}: {names}, in brackets the value before the ducking; "
            f"{who}")


def _sign(sc: Shortcuts, dir: Path, name: str) -> Path | None:
    """Write the plist and sign it, first for contacts only (without an upload to Apple), then
    for anyone. The signed file carries identifiers of the Apple ID: never into the repo, never
    into the log."""
    raw = dir / f"{name}.raw.shortcut"
    done = dir / f"{name}.shortcut"
    raw.write_bytes(plistlib.dumps(SHORTCUTS[name](), fmt=plistlib.FMT_XML))
    try:
        for mode in ("people-who-know-me", "anyone"):
            done.unlink(missing_ok=True)
            rc, _ = sc.runner(["shortcuts", "sign", "--mode", mode, "--input", str(raw),
                               "--output", str(done)], None, 60.0)
            try:
                if rc == 0 and done.read_bytes()[:4] == b"AEA1":
                    return done
            except OSError:
                pass
        done.unlink(missing_ok=True)
        return None
    finally:
        raw.unlink(missing_ok=True)


def setup(sc: Shortcuts, dir: Path, report=None, clock=None, sleep=None,
          wait: float = SETUP_WAIT) -> tuple[bool, str]:
    """Create the shortcuts, sign them, open them for the import and call them once in the
    foreground. Returns (set up, sentence for the user). If only one is missing, only that one
    comes. Then "read" with a long deadline until it answers (the first calls after an import
    hang), and "set" with an effect (_set_verify): a question of Shortcuts whether it may access
    SoundSource comes now and not while speaking."""
    report = report or (lambda text: print(text, file=sys.stderr))
    clock = clock or time.monotonic
    sleep = sleep or time.sleep
    missing = [n for n in SHORTCUTS if n not in sc.ids()]
    if missing:
        try:
            dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return False, f"Directory {dir} cannot be created: {e}"
        try:
            files = []
            for name in missing:
                file = _sign(sc, dir, name)
                if file is None:
                    return False, (f'"{name}" could not be signed (shortcuts sign); without '
                                   "the shortcuts the ducking rests while SoundSource is running")
                files.append(file)
            for file in files:
                sc.runner(["open", str(file)], None, 10.0)
            report('Shortcuts shows the import: click "Add Shortcut" for each shortcut')
            end = clock() + wait
            while True:
                available = sc.ids()
                missing = [n for n in SHORTCUTS if n not in available]
                if not missing or clock() >= end:
                    break
                sleep(1.0)
        finally:
            for name in SHORTCUTS:
                (dir / f"{name}.shortcut").unlink(missing_ok=True)
        if missing:
            return False, (f"Not imported: {', '.join(missing)}. duck shortcuts "
                           "tries again")
    report("First call of the shortcuts; after an import it often takes longer")
    values = None
    for _ in range(SETUP_ATTEMPTS):
        values = sc.read(deadline=SETUP_DEADLINE, attempts=1)
        if values is not None:
            break
    if values is None:
        return False, (f'"{SHORTCUT_READ}" does not answer. Is SoundSource running? duck '
                       "shortcuts tries again")
    return _set_verify(sc, values)


def _set_verify(sc: Shortcuts, values: dict) -> tuple[bool, str]:
    """Part of setup(): call "set" once with an effect. A source between 2 and 100 % goes down
    by one point and straight back; nobody hears that. A call with unchanged values proved
    nothing: on 2026-12-05 the newly imported "set" of Stimmwerk lacked access to SoundSource,
    and the setup reported success anyway. The first question for the access waits for the user,
    hence several attempts with a long deadline."""
    name = next((n for n, v in sorted(values.items()) if 1 < v <= 100), None)
    if name is None:
        sc.run(SHORTCUT_SET, set_input({}), SETUP_DEADLINE)
        return True, ("Shortcuts for SoundSource set up. No program is playing right now; the "
                      f'first ducking shows whether "{SHORTCUT_SET}" works')
    normal = values[name]
    worked = False
    try:
        for _ in range(SETUP_ATTEMPTS):
            sc.run(SHORTCUT_SET, set_input({name: normal - 1}), SETUP_DEADLINE)
            checked = sc.read(deadline=SETUP_DEADLINE)
            if checked is not None and _equal(checked.get(name, normal), normal - 1):
                worked = True
                break
    finally:
        sc.run(SHORTCUT_SET, set_input({name: normal}), SETUP_DEADLINE)
    back = sc.read(deadline=SETUP_DEADLINE)
    if back is not None and not _equal(back.get(name, normal), normal):
        return False, (f'"{name}" is at {_number(back[name])} instead of '
                       f"{_number(normal)} % in SoundSource; please move the slider back there")
    if not worked:
        return False, (f'"{SHORTCUT_SET}" has no effect. May the shortcut access SoundSource? '
                       "In the Shortcuts app under the details of the shortcut, Privacy; "
                       "then duck shortcuts once more")
    return True, ("Shortcuts for SoundSource set up; other sounds get quieter through "
                  "SoundSource while voicemill speaks")


class SoundSourcePath:
    """Ducking via the shortcuts of SoundSource in a thread of its own, so that the round of the
    watch never waits for `shortcuts`. The watch says with want() what it wants; the latest wish
    counts. The thread leaves lines for stdout, the watch collects them with collect().

    - "duck": only while the lock is held. It ducks anew when the names of the voice or the
      factor change; after an error at the earliest after CATCH_UP seconds.
    - "hold": run-on, do nothing; the gap between a question and the answer does not restore.
    - "back": restore while a backup is lying there and SoundSource is running, every CATCH_UP
      seconds, until GIVE_UP seconds have passed without success.

    Before every call the path asks whether SoundSource is running (2.7 ms): a shortcut with an
    action of SoundSource starts it, and the watch looks only every SOUNDSOURCE_ROUND seconds.
    A SoundSource that had just quit ran again after 5 s (measured on Stimmwerk, 2026-12-05).
    """

    def __init__(self, dir: Path, runner=None, names_source=None, clock=None, wall_clock=None,
                 soundsource_source=None):
        self.dir = dir
        self._stop = threading.Event()
        soundsource_source = soundsource_source or soundsource_running
        self.sc = Shortcuts(runner,
                            halt=lambda: self._stop.is_set() or not soundsource_source())
        self.names_source = names_source or source_names
        self.clock = clock or time.monotonic
        self.wall_clock = wall_clock or time.time
        self._condition = threading.Condition()
        self._wanted = ("back", (), 1.0, False)
        self._new = False
        self._lines: list = []
        self._thread: threading.Thread | None = None
        self.shortcuts: bool | None = None
        self.shortcuts_reported: bool | None = None
        self.shortcuts_last: float | None = None
        self.applied = None
        self.pause_until: float | None = None
        self.catch_up_last: float | None = None
        self.given_up = False
        self.errors = 0
        self.error_reported = False
        self.ducks: bool | None = None

    def want(self, state: str, pids, share: float, soundsource: bool) -> None:
        wanted = (state, tuple(pids), share, bool(soundsource))
        with self._condition:
            if wanted != self._wanted:
                self._wanted = wanted
                self._new = True
                self._condition.notify()

    def collect(self) -> list:
        with self._condition:
            lines, self._lines = self._lines, []
        return lines

    def _report(self, line: dict) -> None:
        with self._condition:
            self._lines.append(line)

    def shortcuts_check(self) -> None:
        present = self.sc.present()
        self.shortcuts_last = self.clock()
        # Without ducking over SoundSource shortcuts stands at null: the app then shows "resting,
        # SoundSource is running" as with a core that does not know the shortcuts, and no entry
        # to set them up. It also asks when only the switch for live activities changes
        self.shortcuts = present
        reported = present if soundsource_ducks() else None
        if reported != self.shortcuts_reported:
            self.shortcuts_reported = reported
            self._report({"shortcuts": reported})

    def _count(self, result: str) -> None:
        if result == ERROR:
            self.errors += 1
            if self.errors >= ERROR_LIMIT and not self.error_reported:
                self.error_reported = True
                self._report({"shortcuts_error": True})
        elif result == OK:
            self.errors = 0
            if self.error_reported:
                self.error_reported = False
                self._report({"shortcuts_error": False})

    def _ducks(self, value: bool) -> None:
        if value != self.ducks:
            self.ducks = value
            self._report({"soundsource_ducks": value})

    def step(self) -> None:
        """One pass after the latest wish; the thread calls it after every wish and otherwise
        every second."""
        with self._condition:
            state, pids, share, soundsource = self._wanted
        now = self.clock()
        if not soundsource:
            self.applied = None
            return
        # While ducking only if it never happened: `shortcuts list` should not delay it
        if self.shortcuts_last is None or (
                state != "duck" and now - self.shortcuts_last >= SHORTCUTS_ROUND):
            self.shortcuts_check()
        if not self.shortcuts:
            return
        if state == "duck" and soundsource_ducks():
            self.given_up = False
            self.catch_up_last = None
            if self.pause_until is not None and now < self.pause_until:
                return
            names = self.names_source(pids)
            key = (frozenset(names), share)
            if key == self.applied:
                return
            self.applied = key
            if share >= 1 and not backup_read(self.dir).get("ducked"):
                return  # slider at 100: nothing to do, no call
            result = duck_soundsource(self.sc, self.dir, names, share, self.wall_clock)
            self._count(result)
            if result == ERROR:
                self.applied = None
                self.pause_until = now + CATCH_UP
            else:
                self.pause_until = None
                if result == OK:
                    self._ducks(True)
        elif state == "back":
            self.applied = None
            self.pause_until = None
            interval = CATCH_UP if soundsource_ducks() else CATCH_UP_RESTING
            if self.given_up or (self.catch_up_last is not None
                                 and now - self.catch_up_last < interval):
                return
            if not backup_read(self.dir).get("ducked"):
                if self.ducks:
                    self._ducks(False)
                return
            self.catch_up_last = now
            result, rest = restore(self.sc, self.dir, self.wall_clock)
            self._count(result)
            if not rest:
                self._ducks(False)
                self.catch_up_last = None
                return
            since = backup_read(self.dir).get("back_since")
            if isinstance(since, (int, float)) and self.wall_clock() - since >= GIVE_UP:
                self.given_up = True
                print(f"{rest} source(s) in SoundSource not restored, giving up; "
                      "claude_speak.py check names them", file=sys.stderr)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.step()
            # Broad: the thread should report and keep running, not end silently and leave the
            # music quiet (for example OSError while writing the backup)
            except Exception as e:
                print(f"Path over SoundSource: {e!r}", file=sys.stderr)
                self._count(ERROR)
            with self._condition:
                if not self._new and not self._stop.is_set():
                    self._condition.wait(timeout=1.0)
                self._new = False

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="soundsource", daemon=True)
        self._thread.start()

    def stop(self, deadline: float = 5.0) -> None:
        """End the thread; a running call ends at once, no new one begins."""
        self._stop.set()
        with self._condition:
            self._condition.notify_all()
        self.sc.cancel()
        if self._thread is not None:
            self._thread.join(timeout=deadline)


class Watch:
    """Decides per round whether to duck and reports that via output. Everything it asks the
    system is replaceable, so that the tests run without macOS and without a real clock. With
    path the path over SoundSource takes over while SoundSource is running."""

    def __init__(self, dir: Path, lock: Path, state: Path, output,
                 probe=None, state_source=None, children_source=None, clock=None,
                 wall_clock=None, parent: int | None = None, soundsource_source=None, path=None):
        self.dir = dir
        self.lock = lock
        self.state = state
        self.output = output
        self.probe = probe or (lambda: lock_check(self.lock))
        self.state_source = state_source or (lambda: state_read(self.state))
        self.children_source = children_source or children
        self.soundsource_source = soundsource_source or soundsource_running
        self.path = path
        self.soundsource: bool | None = None
        self.soundsource_last: float | None = None
        self.clock = clock or time.monotonic
        self.wall_clock = wall_clock or time.time
        self.parent = os.getppid() if parent is None else parent
        self.hits = 0
        self.sound_since: float | None = None
        self.free_since: float | None = None
        self.ducked = False
        self.last: dict | None = None
        self.alive_last: float | None = None

    def switch_on(self) -> bool:
        return (self.dir / SWITCH).exists()

    def sounding(self) -> tuple[bool, str]:
        """Whether sound of voicemill is playing here right now, and the content of the lock
        file."""
        held, content = self.probe()
        if not held:
            return False, ""
        parts = content.split()
        if parts[:1] == [LOCK_HOLDER]:
            state = self.state_source() or {}
            return MICROPHONE_BUSY not in state and PAUSE_BY_HAND not in state, content
        if len(parts) >= 2 and parts[0].isdigit():
            try:
                if self.wall_clock() - float(parts[1]) > LOCK_AGE:
                    return False, content
            except ValueError:
                pass
        return True, content

    def lead_in_over(self, content: str, now: float) -> bool:
        """For the service only LEAD_IN seconds after the first hit or as soon as PLAYING is in
        the lock file; every other holder (LOCK_PY) locks only when it plays."""
        parts = content.split()
        if parts[:1] != [LOCK_HOLDER] or PLAYING in parts[3:]:
            return True
        return self.sound_since is not None and now - self.sound_since >= LEAD_IN

    def exempt(self, content: str) -> list[int]:
        """PIDs whose sound is not ducked: app, watch, service and holder with children."""
        roots = {self.parent, os.getpid()}
        parts = content.split()
        if parts[:1] == [LOCK_HOLDER]:
            if len(parts) >= 3 and parts[2].isdigit():
                roots.add(int(parts[2]))
        elif parts[:1] and parts[0].isdigit():
            roots.add(int(parts[0]))
        pid = (self.state_source() or {}).get("pid")
        if isinstance(pid, int):
            roots.add(pid)
        every = set(roots)
        for r in roots:
            every.update(self.children_source(r))
        return sorted(p for p in every if p > 1)

    def round(self) -> None:
        now = self.clock()
        last = self.soundsource_last
        if last is None or now - last >= SOUNDSOURCE_ROUND:
            self.soundsource_last = now
            running = bool(self.soundsource_source())
            if running != self.soundsource:
                self.soundsource = running
                self.output({"soundsource": running})
                if running and self.last is not None:
                    # If SoundSource starts while ducking, the tap ends at once
                    self.output({"duck": False})
                    self.last = None
        sound, content = self.sounding()
        if sound:
            if self.hits == 0:
                self.sound_since = now
            self.hits += 1
            self.free_since = None
        else:
            self.hits = 0
            if self.free_since is None:
                self.free_since = now
        if not self.ducked and self.hits >= HITS and self.lead_in_over(content, now):
            self.ducked = True
        elif self.ducked and not sound and now - self.free_since >= RUN_ON:
            self.back()
        if not self.soundsource:
            self.tap_report(sound, content)
        self.path_want(sound, content)
        self.lines_collect()
        self.alive(now)

    def tap_report(self, sound: bool, content: str) -> None:
        """Lines for the tap of the app."""
        if self.ducked and sound:
            message = {"duck": True, "exempt": self.exempt(content),
                       "factor": factor(level_read(self.dir))}
            if message != self.last:
                self.output(message)
                self.last = message
        elif self.ducked and self.last is not None:
            # During the run-on a new slider value counts at once, the exemptions stay
            new = dict(self.last, factor=factor(level_read(self.dir)))
            if new != self.last:
                self.output(new)
                self.last = new

    def path_want(self, sound: bool, content: str) -> None:
        """Wish to the path over SoundSource; without SoundSource it does nothing."""
        if self.path is None:
            return
        if not self.ducked and sound:
            # Hits or lead-in are still running: do not restore what gets ducked again soon (a new
            # watch after kill -9 of the old one pumped like that once, measured on Stimmwerk,
            # 2026-12-05)
            self.path.want("hold", (), 1.0, bool(self.soundsource))
        elif not self.ducked:
            self.path.want("back", (), 1.0, bool(self.soundsource))
        elif sound and self.soundsource and soundsource_ducks():
            self.path.want("duck", self.exempt(content), factor(level_read(self.dir)),
                           True)
        else:
            self.path.want("hold", (), 1.0, bool(self.soundsource))

    def lines_collect(self) -> None:
        if self.path is not None:
            for line in self.path.collect():
                self.output(line)

    def alive(self, now: float) -> None:
        if self.alive_last is None or now - self.alive_last >= ALIVE:
            self.output({"alive": True})
            self.alive_last = now

    def back(self) -> None:
        if self.last is not None:
            self.output({"duck": False})
        self.ducked = False
        self.last = None
        self.hits = 0

    def parent_gone(self) -> bool:
        return os.getppid() != self.parent or os.getppid() == 1


def lock_take(file, wait: float, clock=None, sleep=None) -> bool:
    """flock on an open file, up to wait seconds long: a watch that is just ending may still be
    restoring. False if another one still holds it after that."""
    import fcntl

    clock = clock or time.monotonic
    sleep = sleep or time.sleep
    end = clock() + wait
    while True:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            if clock() >= end:
                return False
            sleep(ROUND)


def finish(path: SoundSourcePath | None, dir: Path, soundsource_source=None) -> None:
    """End path of the watch, however it ends: end the thread together with a running call, then
    restore once if a backup is lying there and SoundSource is running (without SoundSource a
    shortcut might start it). Writes nothing to stdout, the reader may be gone. What does not
    come back (source paused), the next watch catches up."""
    if path is None:
        return
    path.stop()
    if not backup_read(dir).get("ducked"):
        return
    if not (soundsource_source or soundsource_running)():
        return
    try:
        _, rest = restore(Shortcuts(path.sc.runner), dir, path.wall_clock)
    except OSError as e:
        print(f"Restoring via SoundSource failed: {e}", file=sys.stderr)
        return
    if rest:
        print(f"{rest} source(s) still ducked in SoundSource; the next watch restores "
              "them", file=sys.stderr)


def watch_run(dir: Path, lock: Path, state: Path, output=None, runner=None,
              wait: float = WATCH_WAIT) -> int:
    """Main loop; output writes one JSON line (default: stdout), runner starts `shortcuts`
    (default: Runner). Every end path restores through finish before the lock of the watch
    becomes free."""
    if sys.platform != "darwin":
        print("Ducking works only on macOS", file=sys.stderr)
        return 1
    try:
        dir.mkdir(parents=True, exist_ok=True)
        single = open(dir / WATCH_LOCK, "a+")
    except OSError as e:
        print(f"Lock of the watch not usable: {e}", file=sys.stderr)
        return 1
    if not lock_take(single, wait):
        single.close()
        print("Another watch is already running", file=sys.stderr)
        return RC_ALREADY_RUNNING

    def write(line: dict) -> None:
        try:
            sys.stdout.write(json.dumps(line) + "\n")
            sys.stdout.flush()
        except BrokenPipeError:
            # Without a reader: stdout into the void, otherwise flushing at exit fails as well
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            raise

    output = output or write
    end = []
    # SIGINT and SIGHUP for the start from the terminal; the old handlers come back at the end.
    # A signal while restoring only lands in end and does not abort it
    before = {s: signal.signal(s, lambda *_: end.append(True))
              for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
    path = SoundSourcePath(dir, runner)
    watch = Watch(dir, lock, state, output, path=path)
    try:
        output({"watch": "ready", "version": VERSION})
        path.shortcuts_check()
        watch.lines_collect()
        path.start()
        while not end and watch.switch_on() and not watch.parent_gone():
            watch.round()
            time.sleep(ROUND)
        watch.back()
    except BrokenPipeError:
        pass  # the app no longer reads; without a reader there is no tap either
    finally:
        finish(path, dir)
        single.close()
        for s, handler in before.items():
            signal.signal(s, handler)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="duck.py", description="Watch for ducking other sound sources (macOS).")
    parser.add_argument("--lock", required=True, help="path of player.lock")
    parser.add_argument("--state", required=True, help="path of speech_service.state")
    args = parser.parse_args(argv)
    lock = Path(args.lock).expanduser()
    return watch_run(lock.parent, lock, Path(args.state).expanduser())


if __name__ == "__main__":
    sys.exit(main())
