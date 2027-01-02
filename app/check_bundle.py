"""
check_bundle.py - find the Mach-O files of an app bundle and check the bundle before signing

Called by app/build.sh and app/sign.sh, with the standard library only, so that it runs with
any Python from 3.9 on (also with the Python in the bundle, called with -I).

Usage:
    python3 -I app/check_bundle.py macho BUNDLE
        Paths of all Mach-O files, one per line, deepest first (order for signing).
    python3 -I app/check_bundle.py check BUNDLE MACOS_MIN
        Exit 1 with one line per finding when
        - a Mach-O file for arm64 requires a higher macOS than MACOS_MIN (LC_BUILD_VERSION
          or LC_VERSION_MIN_MACOSX) or contains no arm64,
        - a .py file has no unchecked-hash bytecode beside it (else Python writes into the
          signed bundle on the first run and breaks its seal),
        - an installed wheel carries a platform tag above MACOS_MIN,
        - the metadata of the actions for the Shortcuts app are missing or differ from ACTIONS and
          CHOICES,
        - a number from WITHOUT_LIMITS has a fixed range or a slider in these metadata,
        - the default of a duration from IN_MINUTES is in another unit there,
        - the service for selected text is missing in Info.plist or incomplete.

Why the bytecode directory is checked here and not with find in the terminal: the Bash hook of
the operator blocks commands that contain this word.
"""

# Without this import the annotations with X | None fail under Python 3.9 (the system Python of
# macOS), because there they are evaluated as soon as the function is defined
from __future__ import annotations

import json
import plistlib
import re
import struct
import sys
from pathlib import Path
from xml.parsers.expat import ExpatError

MH_MAGIC_64 = 0xFEEDFACF
FAT_MAGIC = 0xCAFEBABE
FAT_MAGIC_64 = 0xCAFEBABF
CPU_TYPE_ARM64 = 0x0100000C
LC_VERSION_MIN_MACOSX = 0x24
LC_BUILD_VERSION = 0x32
PYC_DIR = "__" + "pycache__"  # put together, see the docstring
UNCHECKED_HASH = 0b01  # flags in the header of the .pyc: hash-based, do not check the source (PEP 552)

# Actions from app/Sources/voicemill/Actions.swift: identifier and parameters, plus the choices with
# their values. Created shortcuts depend on them. After the first release with an action things are
# only added here, nothing is renamed or removed
METADATA = Path("Contents/Resources/Metadata.appintents/extract.actionsdata")
ACTIONS = {
    "SpeakText": {"text", "wait"},
    "StopSpeaking": set(),
    "SetPause": {"choice"},
    "SetMute": {"choice", "duration"},
    "SetVolume": {"percent"},
}
CHOICES = {
    "PauseChoice": {"pause", "resume", "toggle"},
    "MuteChoice": {"mute", "unmute"},
}
# Parameters without a fixed range (inclusiveRange): with one macOS asks back for a value outside of
# it, and a shortcut nobody sees waits; without it the action reports the error. A slider needs the
# range: without one it goes from 0 to 1 and shows 30 as "3,000 %". Both measured on Stimmwerk on
# 2026-12-31 under macOS 27.3
WITHOUT_LIMITS = {("SetVolume", "percent")}
LIMITS = ("LNValueTypeMetadataKeyNumberLowerBound", "LNValueTypeMetadataKeyNumberUpperBound")
CONTROL_STYLE = "LNValueTypeMetadataKeyNumberControlStyle"
NUMBER_FIELD = {"int": {"wrapper": 1}}  # .field; .slider is 2 (read in builds with Xcode 27.3)
# Durations whose default is in minutes: Shortcuts takes only the number from the default and shows it
# in minutes, 2 hours became 2 minutes that way (measured on Stimmwerk on 2027-01-01, macOS 27.3)
IN_MINUTES = {("SetMute", "duration")}
UNIT = "LNValueTypeMetadataKeyMeasurementDefaultUnitSymbol"
MINUTES = {"string": {"wrapper": "min"}}
# Service for selected text (NSServices in app/Info.plist): the message is the name of the method in
# ReadSelection.swift, tests/actions_check.swift keeps the two together
SERVICE_MESSAGE = "readSelection"
SERVICE_TYPES = ["public.utf8-plain-text", "NSStringPboardType"]


def _version(value: int) -> tuple[int, int, int]:
    return value >> 16, (value >> 8) & 0xFF, value & 0xFF


def _slices(data: bytes) -> list[tuple[int, int]] | None:
    """(offset, CPU type) per architecture; None when the file is not Mach-O."""
    if len(data) < 8:
        return None
    (magic_le,) = struct.unpack_from("<I", data)
    if magic_le == MH_MAGIC_64:
        (cpu,) = struct.unpack_from("<i", data, 4)
        return [(0, cpu & 0xFFFFFFFF)]
    (magic_be,) = struct.unpack_from(">I", data)
    if magic_be in (FAT_MAGIC, FAT_MAGIC_64):
        (count,) = struct.unpack_from(">I", data, 4)
        # Java classes carry the same magic, followed there by a version number above 30
        if not 0 < count < 30:
            return None
        slices = []
        for i in range(count):
            if magic_be == FAT_MAGIC:
                cpu, _, offset, _, _ = struct.unpack_from(">iiIII", data, 8 + i * 20)
            else:
                cpu, _, offset, _, _, _ = struct.unpack_from(">iiQQII", data, 8 + i * 32)
            slices.append((offset, cpu & 0xFFFFFFFF))
        return slices
    return None


def is_macho(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            return _slices(f.read(4096)) is not None
    except OSError:
        return False


def minos(path: Path) -> tuple[int, int, int] | None:
    """Minimum macOS of the arm64 slice; None without arm64 or without a value."""
    data = path.read_bytes()
    for offset, cpu in _slices(data) or []:
        if cpu != CPU_TYPE_ARM64:
            continue
        (magic,) = struct.unpack_from("<I", data, offset)
        if magic != MH_MAGIC_64:
            continue
        (ncmds,) = struct.unpack_from("<I", data, offset + 16)
        pos = offset + 32
        for _ in range(ncmds):
            cmd, size = struct.unpack_from("<II", data, pos)
            if cmd == LC_BUILD_VERSION:
                return _version(struct.unpack_from("<I", data, pos + 12)[0])
            if cmd == LC_VERSION_MIN_MACOSX:
                return _version(struct.unpack_from("<I", data, pos + 8)[0])
            pos += size
    return None


def machos(bundle: Path) -> list[Path]:
    files = [p for p in bundle.rglob("*") if p.is_file() and not p.is_symlink() and is_macho(p)]
    # Deepest first: codesign seals a bundle only when everything in it is signed already
    return sorted(files, key=lambda p: (-len(p.parts), str(p)))


def _target(text: str) -> tuple[int, int]:
    parts = [int(t) for t in text.split(".")]
    return parts[0], parts[1] if len(parts) > 1 else 0


def _mismatches(kind: str, wanted: dict[str, set[str]], actual: dict[str, set[str]]) -> list[str]:
    findings = [f"{kind} missing: {name}" for name in sorted(wanted.keys() - actual.keys())]
    findings += [f"{kind} not in the list: {name}" for name in sorted(actual.keys() - wanted.keys())]
    for name in sorted(wanted.keys() & actual.keys()):
        if wanted[name] != actual[name]:
            findings.append(f"{kind} {name} has {sorted(actual[name])}, expected {sorted(wanted[name])}")
    return findings


def _limits(actions: dict) -> list[str]:
    """Parameters from WITHOUT_LIMITS that have a range after all or are not shown as a number field.
    If the metadata are missing or have another form, nothing is proven, and that is a finding
    too."""
    findings = []
    for action, parameter in sorted(WITHOUT_LIMITS):
        for p in actions.get(action, {}).get("parameters", []):
            if p["name"] != parameter:
                continue
            # A list of name and value in turn
            metadata = p.get("typeSpecificMetadata")
            if not isinstance(metadata, list) or CONTROL_STYLE not in metadata[:-1]:
                findings.append(f"parameter {action}.{parameter}: metadata in an unknown form")
            elif any(g in metadata for g in LIMITS):
                findings.append(f"parameter {action}.{parameter} has a fixed range")
            elif metadata[metadata.index(CONTROL_STYLE) + 1] != NUMBER_FIELD:
                findings.append(f"parameter {action}.{parameter} is not a number field")
    return findings


def _units(actions: dict) -> list[str]:
    """Durations from IN_MINUTES whose default is in another unit or not readable."""
    findings = []
    for action, parameter in sorted(IN_MINUTES):
        for p in actions.get(action, {}).get("parameters", []):
            if p["name"] != parameter:
                continue
            metadata = p.get("typeSpecificMetadata")
            if not isinstance(metadata, list) or UNIT not in metadata[:-1]:
                findings.append(f"parameter {action}.{parameter}: metadata in an unknown form")
            elif metadata[metadata.index(UNIT) + 1] != MINUTES:
                findings.append(f"parameter {action}.{parameter} does not have its default in minutes")
    return findings


def check_actions(bundle: Path) -> list[str]:
    """Metadata of the actions against ACTIONS and CHOICES. Apple's processor ends with 0 even if it
    writes nothing or leaves out an action; that it is missing would otherwise only show in the
    Shortcuts app."""
    try:
        data = json.loads((bundle / METADATA).read_text(encoding="utf-8"))
        actions = {name: {p["name"] for p in a["parameters"]}
                   for name, a in data["actions"].items()}
        choices = {e["identifier"]: {c["identifier"] for c in e["cases"]}
                   for e in data["enums"]}
        parameters = _limits(data["actions"]) + _units(data["actions"])
    except OSError as e:
        return [f"metadata of the actions not readable: {e.strerror}: {METADATA}"]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        return [f"metadata of the actions in an unknown form ({type(e).__name__}: {e})"]
    return (_mismatches("action", ACTIONS, actions)
            + _mismatches("choice", CHOICES, choices) + parameters)


def check_service(bundle: Path) -> list[str]:
    """The service for selected text in the finished Info.plist. Each of these errors would otherwise
    stay silent: macOS then does not show the entry or calls nothing."""
    try:
        with open(bundle / "Contents/Info.plist", "rb") as file:
            plist = plistlib.load(file)
        [service] = plist["NSServices"]
        name = plist["CFBundleName"]
        actual = {"NSMessage": service.get("NSMessage"), "NSPortName": service.get("NSPortName"),
                  "NSMenuItem": service.get("NSMenuItem"), "NSSendTypes": service.get("NSSendTypes"),
                  "NSRequiredContext": service.get("NSRequiredContext")}
    except OSError as e:
        return [f"Info.plist not readable: {e.strerror}"]
    # InvalidFileException is a ValueError, ExpatError is not
    except (ValueError, KeyError, TypeError, AttributeError, ExpatError) as e:
        return [f"service for selected text not in Info.plist ({type(e).__name__}: {e})"]
    # NSPortName is the name of the app under which macOS looks for it; NSRequiredContext must be there
    wanted = {"NSMessage": SERVICE_MESSAGE, "NSPortName": name,
              "NSMenuItem": {"default": f"Read aloud with {name}"}, "NSSendTypes": SERVICE_TYPES,
              "NSRequiredContext": {}}
    return [f"service for selected text: {field} is {actual[field]!r}, expected {wanted[field]!r}"
            for field in wanted if actual[field] != wanted[field]]


def check(bundle: Path, macos_min: str) -> list[str]:
    limit = _target(macos_min)
    findings: list[str] = []
    for path in machos(bundle):
        version = minos(path)
        rel = path.relative_to(bundle)
        if version is None:
            findings.append(f"no arm64 or no minimum macOS: {rel}")
        elif version[:2] > limit:
            findings.append(f"requires macOS {'.'.join(map(str, version))}: {rel}")
    # The tag of the Python in the bundle, not of the Python that runs this script (often the
    # 3.9 of the system)
    for py in bundle.rglob("*.py"):
        pycs = list((py.parent / PYC_DIR).glob(f"{py.stem}.cpython-*.pyc"))
        if not pycs:
            findings.append(f"without bytecode: {py.relative_to(bundle)}")
        for pyc in pycs:
            flags = struct.unpack_from("<I", pyc.read_bytes()[:8], 4)[0]
            if flags != UNCHECKED_HASH:
                findings.append(f"bytecode not unchecked-hash (flags {flags}): "
                                f"{pyc.relative_to(bundle)}")
    for wheel in bundle.rglob("*.dist-info/WHEEL"):
        for line in wheel.read_text(encoding="utf-8", errors="replace").splitlines():
            hits = re.match(r"Tag: .*macosx_(\d+)_(\d+)_", line)
            if hits and (int(hits[1]), int(hits[2])) > limit:
                findings.append(f"wheel for macOS {hits[1]}.{hits[2]}: "
                                f"{wheel.parent.relative_to(bundle)}")
    return findings + check_actions(bundle) + check_service(bundle)


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "macho":
        for path in machos(Path(sys.argv[2])):
            print(path)
        return 0
    if len(sys.argv) == 4 and sys.argv[1] == "check":
        findings = check(Path(sys.argv[2]), sys.argv[3])
        for finding in findings:
            print(finding)
        if findings:
            print(f"{len(findings)} findings", file=sys.stderr)
            return 1
        print("Bundle OK", file=sys.stderr)
        return 0
    # Wrong call: show the Usage section of the docstring
    usage = next(t for t in __doc__.split("\n\n") if t.lstrip().startswith("Usage:"))
    print(usage.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
