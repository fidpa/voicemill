"""
test_timings.py - timings per chunk: conversion in timings.py and the wiring in qwen.py,
without a model (qwen.py loads it only if chunks are missing; here they all lie ready)

Usage:
    .venv/bin/python -m unittest tests.test_timings -v
"""

import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

DEPENDENCIES = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))

RAW = {"sample_rate": 24000, "total": 72000,
       "chunks": [{"text": "One.", "paragraph_end": False, "start": 0, "end": 24000},
                  {"text": "Two.", "paragraph_end": True, "start": 32400, "end": 52800}]}


class Convert(unittest.TestCase):
    def setUp(self):
        import timings
        self.t = timings

    def test_tempo_one_is_exact(self):
        r = self.t.convert(RAW, 1.0, "devotional", b"One. Two.\n")
        self.assertEqual(r["duration"], 3.0)
        self.assertEqual([(s["start"], s["end"]) for s in r["chunks"]], [(0.0, 1.0), (1.35, 2.2)])
        self.assertEqual(r["voice"], "devotional")
        self.assertEqual(r["checksum"], hashlib.sha256(b"One. Two.\n").hexdigest())

    def test_tempo_divides_all_values(self):
        r = self.t.convert(RAW, 1.2, "devotional", b"")
        self.assertEqual(r["duration"], 2.5)
        self.assertEqual([(s["start"], s["end"]) for s in r["chunks"]], [(0.0, 0.833), (1.125, 1.833)])
        self.assertEqual([s["paragraph_end"] for s in r["chunks"]], [False, True])


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing (qwen.py needs them)")
class Wiring(unittest.TestCase):
    """Every timing from a real run of main(), with finished chunks in --chunks."""

    def test_every_marker_with_pauses(self):
        import numpy as np
        import qwen
        import soundfile as sf

        tmp = Path(tempfile.mkdtemp(prefix="timings"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        text = tmp / "text.txt"
        text.write_text("First sentence. Second sentence.\n\nThird sentence.\n", encoding="utf-8")
        chunks = tmp / "chunks"
        chunks.mkdir()

        voice = "narrator"
        ref_text = (qwen.VOICES_DIR / f"{voice}.txt").read_text(encoding="utf-8").strip()
        key = qwen.sound_key(qwen.VOICES_DIR / f"{voice}.wav", ref_text, False)
        plan = [c for p in qwen.read_paragraphs(text.read_text(encoding="utf-8"))
                for c in qwen.split_paragraph(p)]
        lengths = [12000, 30000]
        self.assertEqual(plan, ["First sentence. Second sentence.", "Third sentence."])
        for n, (chunk, length) in enumerate(zip(plan, lengths, strict=True), 1):
            sf.write(chunks / qwen.chunk_file(n, chunk, key), np.zeros(length, np.float32),
                     qwen.SAMPLE_RATE, subtype="PCM_16", format="WAV")

        target = tmp / "timings.json"
        argv = ["qwen.py", "--voice", voice, "--chunks", str(chunks), "--timings", str(target),
                str(text), str(tmp / "audio.wav")]
        with unittest.mock.patch.object(sys, "argv", argv):
            self.assertEqual(qwen.main(), 0)

        raw = json.loads(target.read_text(encoding="utf-8"))
        paragraph_pause = int(qwen.SAMPLE_RATE * qwen.PAUSE_PARAGRAPH)
        self.assertEqual(raw["chunks"], [
            {"text": plan[0], "paragraph_end": True, "start": 0, "end": 12000},
            {"text": plan[1], "paragraph_end": True, "start": 12000 + paragraph_pause,
             "end": 12000 + paragraph_pause + 30000},
        ])
        self.assertEqual(raw["total"], 12000 + 30000 + 2 * paragraph_pause)
        self.assertEqual(sf.info(tmp / "audio.wav").frames, raw["total"])


if __name__ == "__main__":
    unittest.main()
