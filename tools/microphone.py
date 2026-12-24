"""
microphone.py - whether another program is using the microphone, asked through Core Audio (macOS)

Standard library and ctypes only, so that it runs with every Python from 3.9 on, also with the
system Python of macOS. Used by the speech service (pause while the microphone is busy) and by
`check` in the hook script.

The query has two stages, because the second one is expensive:
1. Device: Is a device with an input stream running (kAudioDevicePropertyDeviceIsRunningSomewhere)?
   About 1.5 ms for all devices. If none runs, the microphone is free.
2. Processes: Which processes are recording right now (kAudioProcessPropertyIsRunningInput, from
   macOS 14.2 on)? About 5 ms per process, 280 ms for 55 processes; every second this puts a
   noticeable load on coreaudiod and tccd (Minutes, issue 1127). A device with input and output
   also runs when it only plays; only the processes tell whether someone is recording.

Measured on Stimmwerk on 2026-12-03 on a Mac mini with macOS 27.2.

Usage:
    python3 -I tools/microphone.py [--json] [--ignore "BUNDLE_OR_NAME ..."]
        Device, processes with input and the result; always asks the processes, also without a
        running device. Exit 0, also when the microphone is busy; exit 1 when the query does not
        work here (not macOS, macOS before 14.2); exit 2 on a wrong call.
    python3 -I tools/microphone.py --probe [PID]
        Whether Core Audio responds: asks only for the list of the devices, healthy in 0.3 to 0.4 s
        (measured on Stimmwerk). Exit 0 with at least one device, otherwise 1; without a deadline,
        if coreaudiod hangs, so does the call. With PID it ends with exit 1 as soon as this process
        is no longer its parent process.
"""

# Without this import the annotations with X | None fail under Python 3.9 (the system Python of
# macOS), because there they are evaluated as soon as the function is defined
from __future__ import annotations

import argparse
import ctypes
import json
import os
import struct
import sys
import threading
import time
from typing import NamedTuple

# Processes that hold the microphone permanently without anyone speaking. arkaudiod (Audio
# Routing Kit by Rogue Amoeba, comes with Audio Hijack, Loopback, SoundSource) reports input all
# the time without a device. The Mac app reports input while it ducks other sounds (it then reads
# a process tap, duck.py); without the exception the pause would stop, the ducking would end, the
# service would speak on, and everything would start over (measured on Stimmwerk, 2026-12-05)
IGNORE_DEFAULT = frozenset({"com.rogueamoeba.arkaudiod", "io.github.fidpa.voicemill"})

_COREAUDIO = "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
_COREFOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
_SYSTEM = 1  # kAudioObjectSystemObject
PARENT_ROUND = 0.5  # seconds between two looks of the probe at its parent process
_UTF8 = 0x08000100  # kCFStringEncodingUTF8


def _fourcc(code: str) -> int:
    """Four-character code of Core Audio as a number, such as "glob"."""
    return struct.unpack(">I", code.encode("ascii"))[0]


_GLOBAL = _fourcc("glob")
_INPUT = _fourcc("inpt")
_DEVICES = _fourcc("dev#")  # kAudioHardwarePropertyDevices
_PROCESSES = _fourcc("prs#")  # kAudioHardwarePropertyProcessObjectList
_STREAMS = _fourcc("stm#")  # kAudioDevicePropertyStreams
_RUNNING_SOMEWHERE = _fourcc("gone")  # kAudioDevicePropertyDeviceIsRunningSomewhere
_DEVICE_NAME = _fourcc("lnam")  # kAudioObjectPropertyName
_PID = _fourcc("ppid")  # kAudioProcessPropertyPID
_BUNDLE = _fourcc("pbid")  # kAudioProcessPropertyBundleID
_IS_RECORDING = _fourcc("piri")  # kAudioProcessPropertyIsRunningInput


class Process(NamedTuple):
    """A process that is recording right now. bundle is empty for command line programs."""

    pid: int
    bundle: str
    name: str


class _Address(ctypes.Structure):
    _fields_ = [
        ("selector", ctypes.c_uint32),
        ("scope", ctypes.c_uint32),
        ("element", ctypes.c_uint32),
    ]


_libraries: tuple | None = None


def _load():
    """(CoreAudio, CoreFoundation, libproc) or None outside macOS. Loaded once."""
    global _libraries
    if sys.platform != "darwin":
        return None
    if _libraries is None:
        ca = ctypes.CDLL(_COREAUDIO)
        pointer = ctypes.POINTER(_Address)
        u32p = ctypes.POINTER(ctypes.c_uint32)
        ca.AudioObjectHasProperty.argtypes = [ctypes.c_uint32, pointer]
        ca.AudioObjectHasProperty.restype = ctypes.c_ubyte
        ca.AudioObjectGetPropertyDataSize.argtypes = [
            ctypes.c_uint32, pointer, ctypes.c_uint32, ctypes.c_void_p, u32p]
        ca.AudioObjectGetPropertyDataSize.restype = ctypes.c_int32
        ca.AudioObjectGetPropertyData.argtypes = [
            ctypes.c_uint32, pointer, ctypes.c_uint32, ctypes.c_void_p, u32p, ctypes.c_void_p]
        ca.AudioObjectGetPropertyData.restype = ctypes.c_int32
        cf = ctypes.CDLL(_COREFOUNDATION)
        cf.CFStringGetCString.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        cf.CFStringGetCString.restype = ctypes.c_ubyte
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        cf.CFRelease.restype = None
        libproc = ctypes.CDLL("/usr/lib/libproc.dylib")
        libproc.proc_name.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        libproc.proc_name.restype = ctypes.c_int
        _libraries = (ca, cf, libproc)
    return _libraries


def _raw(ca, obj: int, selector: int, scope: int = _GLOBAL) -> bytes | None:
    """Value of a property as bytes, None on an error (such as a process that has ended)."""
    address = _Address(selector, scope, 0)
    size = ctypes.c_uint32(0)
    if ca.AudioObjectGetPropertyDataSize(obj, ctypes.byref(address), 0, None,
                                         ctypes.byref(size)):
        return None
    buffer = ctypes.create_string_buffer(size.value)
    if ca.AudioObjectGetPropertyData(obj, ctypes.byref(address), 0, None,
                                     ctypes.byref(size), buffer):
        return None
    return buffer.raw[:size.value]


def _numbers(data: bytes | None) -> list[int] | None:
    if data is None:
        return None
    count = len(data) // 4
    return list(struct.unpack(f"<{count}I", data[:count * 4]))


def _text(ca, cf, obj: int, selector: int) -> str:
    """CFString property as str, empty on an error. The caller of Core Audio owns the string and
    releases it."""
    data = _raw(ca, obj, selector)
    if not data or len(data) < ctypes.sizeof(ctypes.c_void_p):
        return ""
    pointer = struct.unpack("<Q", data[:8])[0]
    if not pointer:
        return ""
    try:
        buffer = ctypes.create_string_buffer(1024)
        if not cf.CFStringGetCString(pointer, buffer, len(buffer), _UTF8):
            return ""
        return buffer.value.decode("utf-8", "replace")
    finally:
        cf.CFRelease(pointer)


def _program_name(libproc, pid: int) -> str:
    buffer = ctypes.create_string_buffer(256)
    if libproc.proc_name(pid, buffer, len(buffer)) <= 0:
        return ""
    return buffer.value.decode("utf-8", "replace")


def available() -> bool:
    """Can this system ask the processes? Only macOS from 14.2 on knows the process list."""
    try:
        libs = _load()
    except OSError:
        return False
    if libs is None:
        return False
    address = _Address(_PROCESSES, _GLOBAL, 0)
    return bool(libs[0].AudioObjectHasProperty(_SYSTEM, ctypes.byref(address)))


def devices() -> list[str] | None:
    """Names of the devices with an input stream that are running right now; None when unknown.
    A device with input and output also counts when it only plays: Core Audio reports both
    together."""
    try:
        libs = _load()
    except OSError:
        return None
    if libs is None:
        return None
    ca, cf, _ = libs
    entries = _numbers(_raw(ca, _SYSTEM, _DEVICES))
    if entries is None:
        return None
    running = []
    for device in entries:
        if not _raw(ca, device, _STREAMS, _INPUT):
            continue  # no input, or the device has just disappeared
        value = _numbers(_raw(ca, device, _RUNNING_SOMEWHERE))
        if value and value[0]:
            running.append(_text(ca, cf, device, _DEVICE_NAME) or str(device))
    return running


def answers() -> bool:
    """Does Core Audio name at least one device? Does not return while coreaudiod hangs; the speech
    service therefore asks in a process of its own (standstill.CoreAudio)."""
    try:
        libs = _load()
    except OSError:
        return False
    return libs is not None and bool(_numbers(_raw(libs[0], _SYSTEM, _DEVICES)))


def _end_with_parent(pid: int) -> None:
    """Thread of its own in the probe: ends it as soon as pid is no longer its parent process. The
    main thread can hang in Core Audio and does not notice it itself; this way even a SIGKILL of the
    service leaves no probe behind."""
    while os.getppid() == pid:
        time.sleep(PARENT_ROUND)
    os._exit(1)


def device_running() -> bool | None:
    """Is any device with an input stream running? None when unknown."""
    entries = devices()
    return None if entries is None else bool(entries)


def raw_processes() -> list[Process] | None:
    """All processes with a running input, unfiltered; None when unknown."""
    if not available():
        return None
    ca, cf, libproc = _load()
    entries = _numbers(_raw(ca, _SYSTEM, _PROCESSES))
    if entries is None:
        return None
    found = []
    for obj in entries:
        value = _numbers(_raw(ca, obj, _IS_RECORDING))
        if not value or not value[0]:
            continue
        pid = _numbers(_raw(ca, obj, _PID))
        if not pid:
            continue
        found.append(Process(pid[0], _text(ca, cf, obj, _BUNDLE),
                             _program_name(libproc, pid[0])))
    return found


def display_name(process: Process) -> str:
    """Name for status and menu. proc_name cuts at 32 characters, and some programs are named
    after their version (Claude Code as "2.1.334"); then the last part of the bundle ID."""
    name = process.name
    if name and not name[0].isdigit():
        return name
    if process.bundle:
        return process.bundle.rsplit(".", 1)[-1]
    return name or f"pid {process.pid}"


def evaluate(raw: list[Process], ignore=(), except_pid: int | None = None) -> list[Process]:
    """Processes without our own and without the ignored ones (bundle ID or program name,
    exactly; IGNORE_DEFAULT always applies)."""
    gone = IGNORE_DEFAULT | set(ignore)
    return [p for p in raw
            if p.pid != except_pid and p.bundle not in gone and p.name not in gone]


def processes(ignore=(), except_pid: int | None = None) -> list[Process] | None:
    """Processes that are recording right now, without our own and the ignored ones; None when
    unknown. Expensive, see the docstring of the module."""
    raw = raw_processes()
    return None if raw is None else evaluate(raw, ignore, except_pid)


def busy(ignore=(), except_pid: int | None = None) -> list[Process] | None:
    """Who is using the microphone: an empty list means free, None means unknown. Asks the
    processes only when a device is running. Without a running device even a process with input
    does not count: corespeechd holds one permanently with "Hey Siri" (heard, issue 31), and
    AirPods report themselves as running (measured on Stimmwerk on 2026-12-03)."""
    if except_pid is None:
        except_pid = os.getpid()
    is_running = device_running()
    if is_running is None:
        return None
    if not is_running:
        return []
    return processes(ignore, except_pid)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="microphone.py", description="Whether another program is using the microphone "
                                          "(macOS).")
    parser.add_argument("--json", action="store_true", help="output as JSON")
    parser.add_argument("--ignore", default="",
                        help="bundle IDs or program names, separated by spaces")
    parser.add_argument("--probe", type=int, nargs="?", const=0, metavar="PID",
                        help="only check whether Core Audio responds; ends with the parent process "
                             "PID")
    args = parser.parse_args(argv)
    if args.probe is not None:
        if args.probe:
            threading.Thread(target=_end_with_parent, args=(args.probe,), daemon=True).start()
        return 0 if answers() else 1
    ignore = set(args.ignore.split())
    begin = time.perf_counter()
    running = devices()
    raw = raw_processes()
    duration_ms = round((time.perf_counter() - begin) * 1000)
    if raw is None:
        result = None
    else:
        result = evaluate(raw, ignore, os.getpid()) if running else []
    filtered = set(evaluate(raw or [], ignore, os.getpid()))
    if args.json:
        print(json.dumps({
            "available": raw is not None,
            "devices": running,
            "processes": [dict(p._asdict(), display=display_name(p), ignored=p not in filtered)
                          for p in raw or []],
            "busy": None if result is None else [dict(p._asdict(), display=display_name(p))
                                                 for p in result],
            "duration_ms": duration_ms,
        }, ensure_ascii=False))
    else:
        if running is None:
            print("Device: unknown")
        else:
            print("Device: " + (", ".join(running) if running else "none running"))
        if raw is None:
            print("Processes: the query does not work here (macOS from 14.2 on only)")
        for p in raw or []:
            note = "" if p in filtered else " (ignored)"
            print(f"Process: {display_name(p)} {p.bundle or '-'} pid {p.pid}{note}")
        if result is not None:
            names = ", ".join(display_name(p) for p in result)
            print("Result: " + ("in use by " + names if result else "free"))
        print(f"Duration: {duration_ms} ms")
    return 0 if raw is not None else 1


if __name__ == "__main__":
    sys.exit(main())
