"""
check.py - check a text for typical problem spots before narrating and estimate the duration

Usage:
    .venv/bin/python tools/check.py file_readaloud.txt [more.txt ...]

Prints per file:
    - words, estimated audiobook length (at tempo 1.20) and compute time
    - acronyms in capitals (the voice reads most of them correctly as letters;
      listen to proper names like "LAION" on a test run)
    - characters that are not punctuation (bullets, slashes, formulas)
    - wrongly detected lists ("Number 19: c.")
    - torn words in capitals ("GENERA-TED")
    - sentences over 450 characters (split at a comma; mostly long quotes, harmless)

The reference values come from four non-fiction texts on a Mac mini M4 Pro (2026-10-24,
German texts, not yet repeated in English): about 125 words per minute at tempo 1.0,
compute about 2.6 times faster than real time.
"""

import re
import sys
from collections import Counter
from pathlib import Path

WPM_RAW = 125
TEMPO = 1.20
REALTIME_FACTOR = 2.6
CONTEXT = 35


def spots(text: str, pattern: str, n: int = 8) -> list[str]:
    out = []
    for m in re.finditer(pattern, text):
        a, b = max(0, m.start() - CONTEXT), min(len(text), m.end() + CONTEXT)
        out.append("…" + text[a:b].replace("\n", " ") + "…")
        if len(out) >= n:
            break
    return out


def check_file(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    words = len(text.split())
    audio_min = words / (WPM_RAW * TEMPO)
    compute_min = words / WPM_RAW / REALTIME_FACTOR
    print(f"\n=== {path.name}: {words} words")
    print(f"Audiobook about {audio_min:.0f} min at tempo {TEMPO}, "
          f"compute time about {compute_min:.0f} min (M4 Pro; older chips slower)")

    acronyms = Counter(re.findall(r"(?<![\w-])[A-Z]{2,}[a-z]?(?!\w)", text))
    if acronyms:
        print("Acronyms (count):", ", ".join(f"{k} {n}" for k, n in acronyms.most_common(30)))

    for title, pattern in [
        ("Characters that are not punctuation", r"[•◦▪➢►✓/+=<>|_#*]"),
        ("Wrongly detected list", r"\bNumber \d+: \S+"),
        ("Torn words in capitals", r"\b[A-Z]{2,}-[A-Z]{2,}\b"),
    ]:
        hits = spots(text, pattern)
        if hits:
            print(f"{title}:")
            for t in hits:
                print("   ", t)

    long = [s for s in re.split(r"(?<=[.!?:])\s+", text) if len(s) > 450]
    if long:
        print(f"Sentences over 450 characters: {len(long)} (split at a semicolon or comma)")


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    for arg in sys.argv[1:]:
        check_file(Path(arg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
