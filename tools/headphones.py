"""
headphones.py - on which device the sound lands and whether it is headphones (Core Audio, macOS)

Only the standard library and ctypes, from Python 3.9 on, and without an import from this repo: the
hook script sends the text of this file over ssh to a device without a clone and runs it there with
python3 -c. Used by the speech service (follows the default device, switch "only with headphones"),
by the holder of the player lock (LOCK_PY in the hook script) and by the command headphones.

A device counts as headphones if its output reports itself as such (HEADPHONES), or if the user
confirmed its UID (file DEVICES). Measured on Stimmwerk on 2026-12-29 with macOS 27.3: AirPods Pro
over Bluetooth report 'hdph', a cable in the jack 0x302 with the data source 'hdpn', the built-in
speaker 0x301 with 'ispk', a speaker on USB 'spkr'. Bluetooth alone says nothing, speakers and cars
use it too. What cannot be determined does not count as headphones.

If coreaudiod hangs, every call here hangs too. Whoever needs a deadline asks in a process or
thread of its own.

Usage:
    python3 -I tools/headphones.py [FOLDER]
        One line of JSON on the default device: name, uid, headphones, index (place in the device
        list, as ffmpeg -audio_device_index counts). FOLDER contains DEVICES. Exit 0; 1 if there is
        no device or the query does not work here; 2 on a wrong call.
    python3 -I tools/headphones.py --watch UID INDEX
        Writes a dot every WATCH_ROUND seconds as long as the device is there, and ends with exit 1
        as soon as it is missing or, in the first WATCH_INDEX seconds, stands at another place.
        Also ends with its parent process.
"""

from __future__ import annotations

import ctypes
import json
import os
import struct
import sys
import time
from collections.abc import Collection
from typing import Any, NamedTuple

DEVICES = "headphones-devices"  # one UID per line, next to player.lock
WATCH_ROUND = 0.3
WATCH_INDEX = 3.0

_COREAUDIO = "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
_COREFOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
_SYSTEM = 1  # kAudioObjectSystemObject
_UTF8 = 0x08000100  # kCFStringEncodingUTF8


def _fourcc(code: str) -> int:
    """Four-character code of Core Audio as a number, for example "glob"."""
    return int(struct.unpack(">I", code.encode("ascii"))[0])


_GLOBAL = _fourcc("glob")
_OUTPUT = _fourcc("outp")
# kAudioStreamTerminalTypeHeadphones, plus the terminal types of USB: headphones and headset
HEADPHONES = frozenset({_fourcc("hdph"), 0x302, 0x402})
# Data sources of a built-in output. Older laptops have only one device for jack and speaker, then
# the source alone tells them apart
_SOURCE_HEADPHONES = _fourcc("hdpn")
_SOURCE_SPEAKER = _fourcc("ispk")


class Device(NamedTuple):
    """An output device. Core Audio assigns id anew when the device comes back; uid stays."""

    id: int
    uid: str
    name: str
    place: int
    headphones: bool


class _Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32),
                ("element", ctypes.c_uint32)]


_libraries: tuple[Any, Any] | None = None


def _load() -> tuple[Any, Any] | None:
    """(CoreAudio, CoreFoundation) or None where they do not exist. Loaded once."""
    global _libraries
    if sys.platform != "darwin":
        return None
    if _libraries is None:
        try:
            ca, cf = ctypes.CDLL(_COREAUDIO), ctypes.CDLL(_COREFOUNDATION)
        except OSError:
            return None
        pointer = ctypes.POINTER(_Address)
        u32p = ctypes.POINTER(ctypes.c_uint32)
        ca.AudioObjectGetPropertyDataSize.argtypes = [
            ctypes.c_uint32, pointer, ctypes.c_uint32, ctypes.c_void_p, u32p]
        ca.AudioObjectGetPropertyDataSize.restype = ctypes.c_int32
        ca.AudioObjectGetPropertyData.argtypes = [
            ctypes.c_uint32, pointer, ctypes.c_uint32, ctypes.c_void_p, u32p, ctypes.c_void_p]
        ca.AudioObjectGetPropertyData.restype = ctypes.c_int32
        cf.CFStringGetCString.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        cf.CFStringGetCString.restype = ctypes.c_ubyte
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        cf.CFRelease.restype = None
        _libraries = (ca, cf)
    return _libraries


def _raw(obj: int, code: str, scope: int = _GLOBAL) -> bytes | None:
    """Value of a property, None on an error (for example a device that just disappeared)."""
    libs = _load()
    if libs is None:
        return None
    address = _Address(_fourcc(code), scope, 0)
    size = ctypes.c_uint32(0)
    if libs[0].AudioObjectGetPropertyDataSize(obj, ctypes.byref(address), 0, None,
                                              ctypes.byref(size)):
        return None
    buffer = ctypes.create_string_buffer(size.value)
    if libs[0].AudioObjectGetPropertyData(obj, ctypes.byref(address), 0, None,
                                          ctypes.byref(size), buffer):
        return None
    return buffer.raw[:size.value]


def _numbers(obj: int, code: str, scope: int = _GLOBAL) -> list[int]:
    data = _raw(obj, code, scope) or b""
    count = len(data) // 4
    return list(struct.unpack(f"<{count}I", data[:count * 4]))


def _text(obj: int, code: str) -> str:
    """CFString property as str, empty on an error. The caller owns it and releases it."""
    libs = _load()
    data = _raw(obj, code)
    if libs is None or not data or len(data) < 8:
        return ""
    pointer = struct.unpack("<Q", data[:8])[0]
    if not pointer:
        return ""
    try:
        buffer = ctypes.create_string_buffer(1024)
        if not libs[1].CFStringGetCString(pointer, buffer, len(buffer), _UTF8):
            return ""
        return buffer.value.decode("utf-8", "replace")
    finally:
        libs[1].CFRelease(pointer)


def is_headphones(terminals: Collection[int], sources: Collection[int], uid: str,
                  confirmed: Collection[str]) -> bool:
    """terminals: terminal type per output stream, sources: the chosen data source, empty without
    one. Every stream must report itself as headphones: an aggregate device of headphones and a
    speaker is none."""
    if uid in confirmed or _SOURCE_HEADPHONES in sources:
        return True
    return (_SOURCE_SPEAKER not in sources and bool(terminals)
            and all(t in HEADPHONES for t in terminals))


def confirmed_devices(folder: str) -> frozenset[str]:
    """UIDs the user confirmed as headphones. Without the file or if it is unreadable none: then it
    stays silent in case of doubt."""
    try:
        with open(os.path.join(folder, DEVICES), encoding="utf-8", errors="replace") as file:
            return frozenset(line.strip() for line in file if line.strip())
    except OSError:
        return frozenset()


def output(wish: str = "", confirmed: Collection[str] = ()) -> Device | None:
    """The default device or the one with the name wish (SPEAK_OUTPUT); None if there is no single
    such device. sounddevice counts a number in a list of its own, that one stays open."""
    every = _numbers(_SYSTEM, "dev#")
    if wish:
        names = {d: _text(d, "lnam").lower() for d in every if _raw(d, "stm#", _OUTPUT)}
        hits = ([d for d, name in names.items() if name == wish.lower()]
                or [d for d, name in names.items() if wish.lower() in name])
        if wish.isdigit() or len(hits) != 1:
            return None
        wanted = hits[0]
    else:
        wanted = (_numbers(_SYSTEM, "dOut") or [0])[0]
    if wanted not in every:
        return None
    uid = _text(wanted, "uid ")
    streams = _numbers(wanted, "stm#", _OUTPUT)
    if not uid or not streams:
        return None
    terminals = [(_numbers(s, "term") or [0])[0] for s in streams]
    return Device(wanted, uid, _text(wanted, "lnam"), every.index(wanted),
                  is_headphones(terminals, _numbers(wanted, "ssrc", _OUTPUT), uid, confirmed))


def place_of(uid: str) -> int | None:
    """Place of the device in the device list, None if it is missing."""
    for place, device in enumerate(_numbers(_SYSTEM, "dev#")):
        if _text(device, "uid ") == uid:
            return place
    return None


def _watch(uid: str, place: int) -> int:
    parent = os.getppid()
    start = time.monotonic()
    while os.getppid() == parent:
        found = place_of(uid)
        # ffmpeg gets the place, not the UID: if the list shifts before it opens the device, the
        # sound would land on another one
        if found is None or (time.monotonic() - start < WATCH_INDEX and found != place):
            return 1
        try:
            os.write(1, b".")
        except OSError:
            return 1
        time.sleep(WATCH_ROUND)
    return 1


def main(argv: list[str]) -> int:
    if argv[:1] == ["--watch"] and len(argv) == 3 and argv[2].isdigit():
        return _watch(argv[1], int(argv[2]))
    if len(argv) > 1 or (argv and argv[0].startswith("-")):
        print("headphones.py: usage [FOLDER] | --watch UID INDEX", file=sys.stderr)
        return 2
    device = output(confirmed=confirmed_devices(argv[0]) if argv else ())
    if device is None:
        print("headphones.py: no output device, or the query does not work here",
              file=sys.stderr)
        return 1
    print(json.dumps({"name": device.name, "uid": device.uid, "headphones": device.headphones,
                      "index": device.place}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
