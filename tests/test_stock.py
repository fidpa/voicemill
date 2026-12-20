"""
test_stock.py - Stock of fixed announcements (tools/stock.py) and its use in the speech service

Without a model: an artificial sound (silence, sine, silence) that passes the check before
storing replaces the computed one. Without numpy and soundfile the test is skipped.

Usage:
    .venv/bin/python -m unittest tests.test_stock -v
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

DEPENDENCIES = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))
START = "Claude is waiting for your approval for a command:"
DESCRIPTION = "List the files in the directory."


def _sound(seconds: float = 2.5, silent_front: float = 0.4, silent_back: float = 0.2,
           cut_off: bool = False):
    """Artificial recording: silence, sine at 220 Hz, silence; cut_off ends in the sound."""
    import numpy as np
    rate = 24000
    t = np.arange(int(seconds * rate)) / rate
    loud = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    parts = [np.zeros(int(silent_front * rate), np.float32), loud]
    if not cut_off:
        parts.append(np.zeros(int(silent_back * rate), np.float32))
    return np.concatenate(parts)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile are missing")
class Key(unittest.TestCase):
    def setUp(self):
        import stock
        self.v = stock
        self.args = dict(text=START, voice="narrator", tempo=1.2, louder=8.0, keep_breath=False,
                         tempo_path="ffmpeg", breath_ident="abc")

    def test_every_part_changes_the_key(self):
        base = self.v.key(**self.args)
        for name, value in (("text", "Other text."), ("voice", "lecturer"), ("tempo", 1.1),
                            ("louder", 6.0), ("keep_breath", True), ("tempo_path", "wsola"),
                            ("breath_ident", "def")):
            self.assertNotEqual(self.v.key(**{**self.args, name: value}), base, name)

    def test_keep_breath_without_ident_of_the_detection(self):
        # Without lowering, the state of the detection plays no role
        keep = {**self.args, "keep_breath": True}
        self.assertEqual(self.v.key(**keep),
                         self.v.key(**{**keep, "breath_ident": "other"}))

    def test_text_of_the_voice_counts(self):
        dir = Path(tempfile.mkdtemp(prefix="voices"))
        self.addCleanup(shutil.rmtree, dir, True)
        for suffix in (".wav", ".txt"):
            shutil.copy(REPO / "voices" / f"narrator{suffix}", dir / f"narrator{suffix}")
        with unittest.mock.patch.object(self.v.qwen, "VOICES_DIR", dir):
            previous = self.v.key(**self.args)
            (dir / "narrator.txt").write_text("Another reference text.", encoding="utf-8")
            self.assertNotEqual(self.v.key(**self.args), previous)

    def test_run_on_does_not_change_the_key(self):
        # The speech service computes without run-on; the filler word of qwen.py must not make
        # the stock compute anew
        previous = self.v.key(**self.args)
        with unittest.mock.patch.object(self.v.qwen, "RUN_ON", "Other."):
            self.assertEqual(self.v.key(**self.args), previous)

    def test_without_mlx_audio_the_key_stays_computable(self):
        self.v.compute_path.cache_clear()
        self.addCleanup(self.v.compute_path.cache_clear)
        missing = self.v.metadata.PackageNotFoundError
        with unittest.mock.patch.object(self.v.metadata, "version", side_effect=missing):
            self.assertEqual(self.v.compute_path(), "")
            self.assertEqual(len(self.v.key(**self.args)), 64)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile are missing")
class Check(unittest.TestCase):
    def setUp(self):
        import stock
        self.v = stock

    def test_clean_recording_is_fit(self):
        self.assertEqual(self.v.check(_sound(), START, 1.0), "")

    def test_cut_off_end(self):
        self.assertIn("end", self.v.check(_sound(cut_off=True), START, 1.0))

    def test_wrong_duration(self):
        self.assertIn("duration", self.v.check(_sound(seconds=12.0), START, 1.0))
        self.assertIn("duration", self.v.check(_sound(seconds=0.5, silent_front=0.1), START, 1.0))

    def test_long_silence_at_the_start(self):
        self.assertIn("silence",
                      self.v.check(_sound(seconds=2.0, silent_front=2.0), START, 1.0))

    def test_empty(self):
        import numpy as np
        self.assertEqual(self.v.check(np.zeros(0, np.float32), START, 1.0), "empty")

    def test_trim_leaves_a_rest_of_silence(self):
        sound = self.v.trim(_sound(silent_front=0.6))
        rate = self.v.qwen.SAMPLE_RATE
        self.assertAlmostEqual(len(_sound(silent_front=0.6)) - len(sound), int(0.45 * rate),
                               delta=int(0.02 * rate))
        self.assertTrue((sound[:int(0.14 * rate)] == 0).all())


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile are missing")
class Storage(unittest.TestCase):
    def setUp(self):
        import stock
        self.v = stock
        self.tmp = Path(tempfile.mkdtemp(prefix="stock"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.stock = stock.Stock(self.tmp / "stock", self.tmp / "stock-off")
        self.key = "a" * 64

    def test_store_and_read(self):
        import numpy as np
        sound = _sound(silent_front=0.1)
        self.assertTrue(self.stock.store(self.key, sound))
        read_back = self.stock.sound(self.key)
        self.assertEqual(read_back.dtype, np.float32)
        np.testing.assert_array_equal(read_back, sound)  # FLOAT: bit-identical
        self.assertIsNot(self.stock.sound(self.key), read_back)
        file = next((self.tmp / "stock").glob("*.wav"))
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.tmp / "stock").stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.tmp / "stock" / "last").read_text(encoding="utf-8").strip(),
                         file.name)

    def test_switch_off(self):
        self.stock.store(self.key, _sound())
        (self.tmp / "stock-off").touch()
        self.assertIsNone(self.stock.sound(self.key))
        self.assertFalse(self.stock.store("b" * 64, _sound()))

    def test_unfit_files(self):
        import numpy as np
        import soundfile as sf
        (self.tmp / "stock").mkdir()
        for name, data, rate in (("stereo", np.zeros((2400, 2), np.float32), 24000),
                                 ("rate", np.zeros(2400, np.float32), 16000)):
            key = name.ljust(64, "x")
            sf.write(str(self.tmp / "stock" / f"{key[:32]}.wav"), data, rate,
                     subtype="FLOAT")
            self.assertIsNone(self.stock.sound(key), name)
        broken = "k" * 64
        (self.tmp / "stock" / f"{broken[:32]}.wav").write_bytes(b"RIFF broken")
        self.assertIsNone(self.stock.sound(broken))
        self.assertIsNone(self.stock.sound("f" * 64))  # missing

    def test_old_recordings_go(self):
        self.stock.store(self.key, _sound())
        old = next((self.tmp / "stock").glob("*.wav"))
        long_ago = time.time() - self.v.STOCK_AGE - 60
        os.utime(old, (long_ago, long_ago))
        self.stock.store("b" * 64, _sound())
        self.assertFalse(old.exists())
        # Reading does not refresh: a recording is computed anew even if it plays often
        new = self.stock._path("b" * 64)
        os.utime(new, (long_ago, long_ago))
        self.stock.sound("b" * 64)
        self.assertLess(new.stat().st_mtime, time.time() - self.v.STOCK_AGE)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile are missing")
class InTheService(unittest.TestCase):
    """Plan with a fixed part, storing after computing and playing from the stock."""

    def setUp(self):
        import speech_service
        self.s = speech_service
        self.tmp = Path(tempfile.mkdtemp(prefix="stock-service"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        self.service.stock = speech_service.stock.Stock(self.tmp / "stock",
                                                        self.tmp / "stock-off")
        self.computed: list[str] = []
        self.played: list = []
        test = self

        def compute(model, sentence, *args, **kwargs):
            test.computed.append(sentence)
            return _sound()

        class Player:
            playing = False

            def queue_audio(_, audio):
                test.played.append(audio)

            def buffered_samples(_):
                return 0

            def start_stream(_):
                _.playing = True

            def wait_for_drain(_):
                pass

            def stop_stream(_, *, abort=False):
                _.playing = False

            def flush(_):
                pass

        self.service.player = Player()
        for patch in (unittest.mock.patch.object(speech_service, "LAST_PCM",
                                                 self.tmp / "last.pcm"),
                      unittest.mock.patch.object(speech_service, "LOCK_ROUND", 0.02),
                      unittest.mock.patch.object(speech_service.qwen, "synthesize_chunk",
                                                 side_effect=compute)):
            patch.start()
            self.addCleanup(patch.stop)

    def _job(self, text: str, fixed: str, **extra):
        return self.s.Job(text=text, voice="narrator", tempo=1.0, keep_breath=True,
                          round=self.service.round, source="session-a", fixed_text=fixed,
                          **extra)

    def _speak(self, job):
        job.plan = self.service._plan_with_stock(job)
        if job.plan is not None:
            job.plan = self.s.plan_with_announcement(job, self.service.last_source,
                                                     self.service._stock_for(job))
        self.service.current = job
        worker = threading.Thread(target=self.service._speak,
                                  args=(None, job, None, "", None), daemon=True)
        worker.start()
        worker.join(10)
        self.assertFalse(worker.is_alive())
        return job

    def test_fixed_start_own_chunk_with_sentence_pause(self):
        marker = "I am now deleting the directory with the old builds."
        job = self._job(f"{marker} {START} {DESCRIPTION}", START)
        plan = self.service._plan_with_stock(job)
        self.assertEqual([(e[0], e[1]) for e in plan],
                         [(marker, False), (START, False), (DESCRIPTION, True)])
        self.assertIn(START, job.fixed)

    def test_fixed_sentence_at_the_end(self):
        sentence = "Claude is waiting for your approval."
        job = self._job(f"I am checking briefly before I go on. {sentence}", sentence)
        plan = self.service._plan_with_stock(job)
        self.assertEqual(plan[-1][:2], (sentence, True))
        self.assertEqual(plan[0][1], False)

    def test_as_before(self):
        # Not found, short description, switch off: a text as without fixed
        self.assertIsNone(self.service._plan_with_stock(
            self._job("Entirely different text.", START)))
        self.assertIsNone(self.service._plan_with_stock(
            self._job(f"{START} Show list.", START)))
        (self.tmp / "stock-off").touch()
        self.assertIsNone(self.service._plan_with_stock(
            self._job(f"{START} {DESCRIPTION}", START)))

    def test_empty_fixed_as_without(self):
        reply = self.service._handle({"cmd": "speak", "text": "Hello you.", "fixed": "  ",
                                      "voice": "narrator"})
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(self.service.jobs.get_nowait().fixed_text, "")

    def test_first_compute_and_store_then_from_the_stock(self):
        text = f"{START} {DESCRIPTION}"
        self._speak(self._job(text, START))
        self.assertEqual(self.computed, [START, DESCRIPTION])
        self.assertEqual(len(list((self.tmp / "stock").glob("*.wav"))), 1)
        self.computed.clear()
        self.played.clear()
        self._speak(self._job(text, START))
        self.assertEqual(self.computed, [DESCRIPTION])
        # Played with shortened silence at the start and a sentence pause after it
        rate = self.s.qwen.SAMPLE_RATE
        expected = len(_sound()) - int(0.25 * rate) + int(self.s.PAUSE_SENTENCE * rate)
        self.assertAlmostEqual(len(self.played[0]), expected, delta=int(0.02 * rate))

    def test_ducking_gets_lead_in(self):
        text = f"{START} {DESCRIPTION}"
        self._speak(self._job(text, START))
        self.played.clear()
        self._speak(self._job(text, START))
        without = len(self.played[0])
        (self.tmp / "duck").touch()
        self.played.clear()
        self._speak(self._job(text, START))
        self.assertEqual(len(self.played[0]) - without,
                         int(self.s.DUCK_LEAD_IN * self.s.qwen.SAMPLE_RATE))

    def test_cut_off_recording_does_not_go_into_the_stock(self):
        self.s.qwen.synthesize_chunk.side_effect = lambda *a, **k: _sound(cut_off=True)
        self._speak(self._job(f"{START} {DESCRIPTION}", START))
        self.assertEqual(list((self.tmp / "stock").glob("*.wav")), [])

    def test_announcement_joins_the_fixed_chunk(self):
        sentence = "Claude is waiting for your approval."
        self.service.last_source = "session-b"
        job = self._job(sentence, sentence, announce="From voicemill.")
        self._speak(job)
        self.assertEqual(self.computed, [f"From voicemill. {sentence}"])
        self.assertIn(f"From voicemill. {sentence}", job.fixed)
        self.assertEqual(len(list((self.tmp / "stock").glob("*.wav"))), 1)

    def test_continuation_keeps_fixed(self):
        job = self._job(f"{START} {DESCRIPTION}", START)
        job.fixed[START] = "c" * 64
        self.service._pause(job, [(DESCRIPTION, True)], [], self.s.MICROPHONE)
        self.assertEqual(self.service.jobs.get_nowait().fixed, job.fixed)


if __name__ == "__main__":
    unittest.main()
