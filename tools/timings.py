"""
timings.py - timings of qwen.py --timings in seconds, as they lie in the MP3

Called by narrate.sh -z after the finished MP3.

Usage:
    python3 tools/timings.py --voice NAME --tempo T RAW.json TEXT.txt TARGET.json

qwen.py counts the samples of the WAV before narrate.sh changes the tempo with atempo. atempo
shortens the length by the factor 1/T, so every value is divided by T. At tempo 1.0 atempo does
not run at all, and the values are exact.

The result includes voice, tempo, total duration (with the pause after the last chunk) and the
checksum of the input text (SHA-256 over the bytes of the file). With it a consumer recognizes a
timings file that no longer belongs to the text. Needs only the standard library.
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path


def convert(raw: dict, tempo: float, voice: str, text: bytes) -> dict:
    """Raw timings in samples (qwen.py) -> seconds in the MP3, rounded to milliseconds."""
    rate = raw["sample_rate"]

    def seconds(samples: int) -> float:
        return round(samples / rate / tempo, 3)

    return {
        "voice": voice,
        "tempo": tempo,
        "duration": seconds(raw["total"]),
        "checksum": hashlib.sha256(text).hexdigest(),
        "chunks": [{"text": s["text"], "paragraph_end": s["paragraph_end"],
                    "start": seconds(s["start"]), "end": seconds(s["end"])}
                   for s in raw["chunks"]],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert the timings of qwen.py to seconds")
    parser.add_argument("--voice", required=True)
    parser.add_argument("--tempo", type=float, required=True)
    parser.add_argument("raw", type=Path, help="output of qwen.py --timings")
    parser.add_argument("text", type=Path, help="input text of qwen.py")
    parser.add_argument("target", type=Path, help="timings file (JSON)")
    args = parser.parse_args()
    if not 0.5 <= args.tempo <= 2.0:
        print(f"Tempo {args.tempo} is not between 0.5 and 2.0", file=sys.stderr)
        return 1

    result = convert(json.loads(args.raw.read_text(encoding="utf-8")), args.tempo,
                     args.voice, args.text.read_bytes())
    # Via a temporary file: an abort while writing would otherwise leave half a timings file
    # next to a finished MP3.
    tmp = args.target.with_name(args.target.name + ".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, args.target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
