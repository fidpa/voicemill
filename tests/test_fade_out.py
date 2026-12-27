"""
test_fade_out.py - run-on in qwen.py: filler word behind the chunk, cut in the pause before it,
fallback without the filler word, fade-out. Without a model; generate() returns built sounds.

Usage:
    .venv/bin/python -m unittest tests.test_fade_out -v
"""

import importlib.util
import sys
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

DEPENDENCIES = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))


def _sound(*parts):
    """Sequence of (seconds, loud): loud is a sine with amplitude 0.5, otherwise silence."""
    import numpy as np
    import qwen
    pieces = []
    for seconds, loud in parts:
        n = int(seconds * qwen.SAMPLE_RATE)
        t = np.arange(n) * 2 * np.pi * 220 / qwen.SAMPLE_RATE
        pieces.append((0.5 * np.sin(t) if loud else np.zeros(n)).astype(np.float32))
    return np.concatenate(pieces)


SENTENCE = (1.0, True)
SILENT_START = (0.15, False)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile are missing (qwen.py needs them)")
class RunOn(unittest.TestCase):
    def setUp(self):
        import qwen
        self.qwen = qwen

    def test_cut_in_the_pause_before_the_filler_word(self):
        sound = _sound(SILENT_START, SENTENCE, (0.40, False), (0.25, True), (0.10, False))
        out = self.qwen.run_on_trim(sound)
        self.assertIsNotNone(out)
        # Sentence end at 1.15 s, cut RUN_ON_CUT behind it, in the middle of the pause
        expected = 1.15 + self.qwen.RUN_ON_CUT
        self.assertAlmostEqual(len(out) / self.qwen.SAMPLE_RATE, expected, delta=0.011)
        self.assertGreater(float(abs(out[:int(1.1 * self.qwen.SAMPLE_RATE)]).max()), 0.4)
        self.assertEqual(float(abs(out[-int(0.1 * self.qwen.SAMPLE_RATE):]).max()), 0.0)

    def test_short_pause_cuts_in_the_middle(self):
        sound = _sound(SILENT_START, SENTENCE, (0.20, False), (0.25, True))
        out = self.qwen.run_on_trim(sound)
        self.assertAlmostEqual(len(out) / self.qwen.SAMPLE_RATE, 1.25, delta=0.011)

    def test_pattern_does_not_fit(self):
        # no pause before the filler word
        self.assertIsNone(self.qwen.run_on_trim(_sound(SILENT_START, (1.3, True))))
        # pause too short
        self.assertIsNone(self.qwen.run_on_trim(_sound(SENTENCE, (0.05, False), (0.25, True))))
        # "filler word" too long: probably a sentence end after a comma, a cut would hit text
        self.assertIsNone(self.qwen.run_on_trim(_sound(SENTENCE, (0.3, False), (0.8, True))))
        # only silence
        self.assertIsNone(self.qwen.run_on_trim(_sound((0.5, False))))

    def _generate(self, *sounds):
        rest = list(sounds)
        texts = []

        def generate(text):
            texts.append(text)
            return rest.pop(0)
        return generate, texts

    def test_first_with_filler_word(self):
        good = _sound(SILENT_START, SENTENCE, (0.40, False), (0.25, True))
        generate, texts = self._generate(good)
        audio, without = self.qwen.chunk_generate(generate, "Amen.")
        self.assertEqual(texts, [f"Amen. {self.qwen.RUN_ON}"])
        self.assertFalse(without)
        self.assertLess(len(audio), len(good))

    def test_new_attempt_then_fallback(self):
        bad = _sound(SILENT_START, (1.3, True))
        alone = _sound(SENTENCE)
        generate, texts = self._generate(bad, None, bad, alone)
        audio, without = self.qwen.chunk_generate(generate, "Amen.", run_on_attempts=3)
        self.assertEqual(len(texts), 4)
        self.assertEqual(texts[-1], "Amen.")
        self.assertTrue(without)
        self.assertIs(audio, alone)

    def test_without_audio_none(self):
        generate, _ = self._generate(None, None, None, None)
        audio, without = self.qwen.chunk_generate(generate, "Amen.", attempts=2,
                                                  run_on_attempts=2)
        self.assertIsNone(audio)
        self.assertTrue(without)

    def test_key_of_the_chunks_knows_the_run_on(self):
        # A folder *.chunks/ from before the run-on is not taken over, the stock is
        wav = REPO / "voices" / "narrator.wav"
        with_run_on = self.qwen.sound_key(wav, "Text", False)
        self.assertNotEqual(self.qwen.sound_key(wav, "Text", False, run_on=False), with_run_on)
        with unittest.mock.patch.object(self.qwen, "RUN_ON", "Other."):
            self.assertNotEqual(self.qwen.sound_key(wav, "Text", False), with_run_on)

    def test_key_knows_the_temperature_only_when_narrating(self):
        wav = REPO / "voices" / "narrator.wav"

        def key(temperature, windows=False, **extra):
            with unittest.mock.patch.multiple(self.qwen, TEMPERATURE=temperature, WINDOWS=windows), \
                    unittest.mock.patch.object(self.qwen, "model_id", return_value="m"):
                return self.qwen.sound_key(wav, "Text", False, **extra)

        self.assertNotEqual(key(0.5), key(0.7))
        # Speech service and Windows compute without it, their keys stay
        self.assertEqual(key(0.5, run_on=False), key(0.7, run_on=False))
        self.assertEqual(key(0.5, windows=True), key(0.7, windows=True))

    def test_fade_out_fades_only_the_end(self):
        sound = _sound(SENTENCE)
        out = self.qwen.fade_out(sound)
        n = int(self.qwen.FADE_OUT * self.qwen.SAMPLE_RATE)
        self.assertEqual(float(out[-1]), 0.0)
        self.assertTrue((out[:-n] == sound[:-n]).all())
        self.assertIsNot(out, sound)


if __name__ == "__main__":
    unittest.main()
