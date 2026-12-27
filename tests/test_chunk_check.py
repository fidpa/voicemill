"""
test_chunk_check.py - --check-voice and --check-command in qwen.py: a rejected chunk is made anew,
otherwise the best version stays. Without a model; sounds and voice vectors are built.

Usage:
    .venv/bin/python -m unittest tests.test_chunk_check -v
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import types
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

DEPENDENCIES = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing (qwen.py needs them)")
class BestVersion(unittest.TestCase):
    def setUp(self):
        import qwen
        self.qwen = qwen

    def _run(self, *versions, attempts=3):
        """Versions are (name, rank); rank 9 is without a flaw."""
        rest = list(versions)
        return self.qwen.best_version(lambda: rest.pop(0),
                                      lambda v: ([] if v[1] == 9 else ["flaw"], v[1]), attempts)

    def test_without_a_flaw_it_stays_at_one(self):
        self.assertEqual(self._run(("a", 9), ("b", 9)), (("a", 9), [], 1))

    def test_a_flaw_brings_a_new_version(self):
        self.assertEqual(self._run(("a", 1), ("b", 9), ("c", 9)), (("b", 9), [], 2))

    def test_after_all_attempts_the_best(self):
        self.assertEqual(self._run(("a", 1), ("b", 3), ("c", 2), ("d", 0)), (("b", 3), ["flaw"], 4))

    def test_without_audio(self):
        self.assertIsNone(self._run(None)[0])
        # If only the second one fails, the first stays
        self.assertEqual(self._run(("a", 1), None)[:2], (("a", 1), ["flaw"]))


@unittest.skipUnless(DEPENDENCIES and os.name == "posix", "needs numpy, soundfile and a shell")
class Run(unittest.TestCase):
    """main() with a stand-in for the model: the level per version stands for the voice."""

    def setUp(self):
        import numpy as np
        import qwen
        self.np, self.qwen = np, qwen
        self.tmp = Path(tempfile.mkdtemp(prefix="chunkcheck"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.text = self.tmp / "text.txt"
        self.text.write_text("One sentence.\n", encoding="utf-8")

    def _sound(self, level, seconds=2.0):
        return self.np.full(int(seconds * self.qwen.SAMPLE_RATE), level, self.np.float32)

    def _main(self, sounds, *options):
        """A run over one sentence; returns exit code, the level of the chunk and the log."""
        import soundfile as sf
        rest = list(sounds)
        self.generated = 0

        def generate(_generate, chunk):
            self.generated += 1
            return rest.pop(0), False

        # Level 0.5 is the voice of the reference, everything else foreign
        def vector(model, audio):
            return self.np.array([1.0, 0.0] if abs(audio[0] - 0.5) < 0.01 else [0.9, 0.436])

        target = self.tmp / "out.wav"
        argv = ["qwen.py", "--keep-breath", *options, str(self.text), str(target)]
        with unittest.mock.patch.object(sys, "argv", argv), \
                unittest.mock.patch.multiple(
                    self.qwen, WINDOWS=False, load_tts_model=lambda: types.SimpleNamespace(),
                    load_reference=lambda m, v: (self._sound(0.5), "Reference."),
                    chunk_generate=generate, voice_vector=vector), \
                self.assertLogs("qwen", "INFO") as log:
            rc = self.qwen.main()
        level = float(sf.read(target)[0][0]) if rc == 0 else None
        return rc, level, "\n".join(log.output)

    def test_narrating_passes_the_temperature_to_the_model(self):
        """Through main(), chunk_generate and synthesize_chunk down to model.generate."""
        calls = []

        def generate(**values):
            calls.append(values)
            yield types.SimpleNamespace(audio=self._sound(0.2), token_count=1)

        model = types.SimpleNamespace(generate=generate)
        argv = ["qwen.py", "--keep-breath", str(self.text), str(self.tmp / "out.wav")]
        with unittest.mock.patch.object(sys, "argv", argv), \
                unittest.mock.patch.multiple(
                    self.qwen, WINDOWS=False, IN_PARTS=False, load_tts_model=lambda: model,
                    load_reference=lambda m, v: (self._sound(0.5), "Reference."),
                    run_on_trim=lambda audio: audio), \
                self.assertLogs("qwen", "INFO"):
            self.assertEqual(self.qwen.main(), 0)
            # The speech service calls without a value and keeps the default of the model
            self.qwen.synthesize_chunk(model, "One sentence.", None, "Reference.")
        self.assertEqual([a.get("temperature", "missing") for a in calls],
                         [self.qwen.TEMPERATURE, "missing"])

    def _program(self, content):
        path = self.tmp / "checker.sh"
        path.write_text(f"#!/bin/bash\n{content}\n", encoding="utf-8")
        path.chmod(0o755)
        return str(path)

    def test_without_an_option_nothing_is_checked(self):
        rc, level, _ = self._main([self._sound(0.2), self._sound(0.5)])
        self.assertEqual((rc, self.generated), (0, 1))
        self.assertAlmostEqual(level, 0.2, places=3)

    def test_foreign_voice_is_replaced(self):
        rc, level, log = self._main([self._sound(0.2), self._sound(0.5)], "--check-voice", "0.95")
        self.assertEqual((rc, self.generated), (0, 2))
        self.assertAlmostEqual(level, 0.5, places=3)
        self.assertIn("1 chunks replaced, 0 still flagged", log)

    def test_short_chunk_stays(self):
        rc, _, _ = self._main([self._sound(0.2, 1.0)], "--check-voice", "0.95")
        self.assertEqual((rc, self.generated), (0, 1))

    def test_stays_flagged_and_runs_through(self):
        rc, _, log = self._main([self._sound(0.2)] * 4, "--check-voice", "0.95")
        self.assertEqual((rc, self.generated), (0, 4))
        self.assertIn("0 chunks replaced, 1 still flagged", log)

    def test_check_command_gets_text_and_sound(self):
        # Rejects the first time; checks both arguments meanwhile
        counter = self.tmp / "counter"
        command = self._program(
            f'[[ -s "$1" && "$(cat "$2")" == "One sentence." ]] || exit 7\n'
            f'[[ -e "{counter}" ]] && exit 0\ntouch "{counter}"; exit 1')
        rc, level, log = self._main([self._sound(0.2), self._sound(0.3)], "--check-command", command)
        self.assertEqual((rc, self.generated), (0, 2))
        self.assertAlmostEqual(level, 0.3, places=3)
        self.assertNotIn("failed", log)

    def test_right_voice_goes_before_the_check_command(self):
        command = self._program("exit 1")
        rc, level, _ = self._main(
            [self._sound(0.2), self._sound(0.5), self._sound(0.3), self._sound(0.4)],
            "--check-voice", "0.95", "--check-command", command)
        self.assertEqual((rc, self.generated), (0, 4))
        self.assertAlmostEqual(level, 0.5, places=3)

    def test_failed_check_command_stands_in_the_log(self):
        rc, _, log = self._main([self._sound(0.2)], "--check-command", self._program("exit 3"))
        self.assertEqual((rc, self.generated), (0, 1))
        self.assertIn("Check command ended with 3", log)
        self.assertIn("check command failed 1 times", log)

    def test_wrong_values_abort_beforehand(self):
        for options in (["--check-voice", "95"], ["--check-command", str(self.tmp / "missing")]):
            with self.subTest(options=options):
                self.assertEqual(self._main([], *options)[0], 1)
                self.assertEqual(self.generated, 0)

    def test_key_of_the_chunks_knows_the_check(self):
        wav = REPO / "voices" / "narrator.wav"
        without = self.qwen.sound_key(wav, "Text", False)
        self.assertEqual(self.qwen.sound_key(wav, "Text", False, check=""), without)
        self.assertNotEqual(self.qwen.sound_key(wav, "Text", False, check="0.95|"), without)


if __name__ == "__main__":
    unittest.main()
