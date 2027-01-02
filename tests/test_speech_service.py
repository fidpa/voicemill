"""
test_speech_service.py - sentence splitting and protocol of the speech service, without a model

Speech itself stays out: it needs MLX, a GPU and about 3 GB of models. What is checked is
how the text falls into chunks and how the service replies over the socket. For that the
test replaces the speaker thread by one that loads nothing. Without numpy and soundfile
(CI run with PyMuPDF only) the test is skipped.

Usage:
    .venv/bin/python -m unittest discover -s tests -v
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

DEPENDENCIES = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))


def _mp3() -> bool:
    if not DEPENDENCIES:
        return False
    import soundfile
    return "MPEG_LAYER_III" in soundfile.available_subtypes("MP3")


MP3 = _mp3()


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class Chunks(unittest.TestCase):
    def setUp(self):
        import speech_service
        self.s = speech_service

    def test_short_sentences_are_merged(self):
        plan = self.s.chunks("Yes. Good. This is a sentence that is long enough to stand alone.")
        self.assertEqual(plan, [("Yes. Good. This is a sentence that is long enough to stand alone.",
                                 True)])

    def test_long_sentences_stay_separate(self):
        a = "The first sentence is long enough to form a chunk of its own."
        b = "The second sentence is also long enough for a chunk of its own."
        self.assertEqual(self.s.chunks(f"{a} {b}"), [(a, False), (b, True)])

    def test_short_final_sentence_joins_the_previous(self):
        a = "The first sentence is long enough to form a chunk of its own."
        b = "The second sentence is also long enough for a chunk of its own."
        self.assertEqual(self.s.chunks(f"{a} {b} Shall I prepare that?"),
                         [(a, False), (f"{b} Shall I prepare that?", True)])

    def test_paragraphs_mark_their_end(self):
        plan = self.s.chunks("First paragraph.\n\nSecond paragraph.")
        self.assertEqual(plan, [("First paragraph.", True), ("Second paragraph.", True)])

    def test_abbreviation_does_not_split_the_sentence(self):
        sentence = ("The meeting with Dr. Smith that we talked about yesterday is at ten "
                    "o'clock in the big room on the third floor.")
        self.assertEqual(self.s.chunks(sentence), [(sentence, True)])

    def test_only_whitespace_yields_nothing(self):
        self.assertEqual(self.s.chunks(""), [])
        self.assertEqual(self.s.chunks("  \n\n  "), [])
        self.assertEqual(self.s.chunks("Yes."), [("Yes.", True)])

    def test_overlong_sentences_are_split(self):
        sentence = ", ".join(["an item of the list"] * 40) + "."
        plan = self.s.chunks(sentence)
        self.assertGreater(len(plan), 1)
        self.assertTrue(all(len(t) <= self.s.qwen.MAX_CHARS for t, _ in plan))


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class Postprocessing(unittest.TestCase):
    def setUp(self):
        import speech_service
        self.s = speech_service

    def test_neutral_without_filter(self):
        self.assertEqual(self.s.filter_chain(1.0), "")

    def test_filter_chain(self):
        self.assertEqual(self.s.filter_chain(1.1), "atempo=1.1")

    def test_without_gain_unchanged(self):
        import numpy as np
        sound = np.linspace(-1, 1, 1000, dtype=np.float32)
        self.assertIs(self.s.amplify(sound, 0.0), sound)

    def test_louder_raises_and_limits_peaks(self):
        # Without ffmpeg: the app speaks as loud as the clone without Homebrew
        import numpy as np
        rate = self.s.qwen.SAMPLE_RATE
        t = np.arange(rate) / rate
        quiet = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        with unittest.mock.patch.dict(os.environ, {"PATH": ""}):
            loud = self.s.postprocess(quiet, 1.0, 12.0)
        limit = 10 ** (self.s.LIMIT_DB / 20)
        self.assertEqual(len(loud), len(quiet))
        self.assertGreater(np.sqrt(np.mean(loud ** 2)), 2 * np.sqrt(np.mean(quiet ** 2)))
        self.assertLessEqual(np.max(np.abs(loud)), limit + 1e-6)

    def test_quiet_spot_gets_the_full_gain(self):
        # The limiter lowers only around a peak: one second later +6 dB applies again
        import numpy as np
        rate = self.s.qwen.SAMPLE_RATE
        sound = np.full(2 * rate, 0.1, dtype=np.float32)
        sound[100] = 0.99
        loud = self.s.amplify(sound, 6.0)
        self.assertLessEqual(np.max(np.abs(loud)), 10 ** (self.s.LIMIT_DB / 20) + 1e-6)
        self.assertAlmostEqual(float(loud[rate]), 0.1 * 10 ** (6 / 20), places=4)

    def test_negative_makes_quieter(self):
        import numpy as np
        sound = np.full(1000, 0.5, np.float32)
        self.assertTrue(np.allclose(self.s.amplify(sound, -6.0), 0.5 * 10 ** (-6 / 20)))

    def test_loudness_after_ebu_r128(self):
        # A sine of 997 Hz at full scale has -3.01 LUFS in mono (ITU-R BS.1770)
        import numpy as np
        for rate in (24000, 48000):
            sine = np.sin(2 * np.pi * 997 * np.arange(2 * rate) / rate)
            for db in (0, -20):
                value = self.s.loudness((sine * 10 ** (db / 20)).astype(np.float32), rate)
                self.assertAlmostEqual(value, db - 3.01, delta=0.1)
            # Silence does not count, a low hum hardly does
            with_silence = np.concatenate([sine * 0.1, np.zeros(3 * rate)])
            self.assertAlmostEqual(self.s.loudness(with_silence, rate), -23.0, delta=0.6)
            hum = np.sin(2 * np.pi * 20 * np.arange(2 * rate) / rate)
            self.assertLess(self.s.loudness(hum, rate), -12)
        self.assertIsNone(self.s.loudness(np.zeros(24000, np.float32)))
        self.assertIsNone(self.s.loudness(np.zeros(0, np.float32)))
        self.assertIsNotNone(self.s.loudness(np.full(2400, 0.5, np.float32)))

    def test_tempo_without_ffmpeg_via_wsola_and_reports_it(self):
        import numpy as np
        sound = np.zeros(2400, dtype=np.float32)
        with unittest.mock.patch.dict(os.environ, {"PATH": ""}), \
                unittest.mock.patch.object(self.s, "_tempo_reported", False), \
                self.assertLogs("speech_service", "WARNING"):
            self.assertEqual(len(self.s.postprocess(sound, 1.2, 0.0)), 2000)

    def test_wsola_keeps_pitch_and_level(self):
        # A sine of 180 Hz stays 180 Hz and as loud as before, the length follows the tempo
        import numpy as np
        rate = self.s.qwen.SAMPLE_RATE
        t = np.arange(3 * rate) / rate
        sound = (0.5 * np.sin(2 * np.pi * 180 * t)).astype(np.float32)
        for tempo in (0.8, 1.1, 1.2, 1.5):
            fast = self.s.wsola(sound, tempo)
            self.assertEqual(len(fast), round(len(sound) / tempo))
            spectrum = np.abs(np.fft.rfft(fast))
            frequency = np.fft.rfftfreq(len(fast), 1 / rate)[np.argmax(spectrum)]
            self.assertAlmostEqual(frequency, 180, delta=1)
            middle = fast[rate // 2:-rate // 2]
            self.assertAlmostEqual(float(np.sqrt(np.mean(middle ** 2))), 0.5 / np.sqrt(2),
                                   delta=0.01)
        self.assertIs(self.s.wsola(sound, 1.0), sound)
        self.assertEqual(len(self.s.wsola(sound[:10], 1.2)), 8)  # shorter than one frame


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class StopPerSource(unittest.TestCase):
    """Without socket and model: the service directly, jobs put into the queue by hand."""

    def setUp(self):
        import speech_service
        self.s = speech_service
        self.service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)

    def _job(self, source: str):
        a = self.s.Job(text="Hello.", voice="narrator", tempo=1.0, keep_breath=False,
                       round=self.service.round, source=source)
        self.service.jobs.put(a)
        return a

    def test_stop_with_source_hits_only_that_source(self):
        a, b = self._job("session-a"), self._job("session-b")
        self.service.current = self.s.Job(text="x", voice="narrator", tempo=1.0,
                                          keep_breath=False, round=self.service.round,
                                          source="session-b")
        self.service._stop("session-a")
        self.assertTrue(a.over(self.service.round))
        self.assertFalse(b.over(self.service.round))
        self.assertFalse(self.service.current.over(self.service.round))

    def test_stop_with_source_aborts_the_running_job(self):
        running = self.s.Job(text="x", voice="narrator", tempo=1.0, keep_breath=False,
                             round=self.service.round, source="session-a")
        self.service.current = running
        self.service._stop("session-a")
        self.assertTrue(running.over(self.service.round))

    def test_stop_between_dequeue_and_take_applies(self):
        # The speaker has already taken the job from the queue but not yet set it as
        # current: the stop finds it at neither of the two places
        a = self._job("session-a")
        self.assertIs(self.service.jobs.get_nowait(), a)
        self.service._stop("session-a")
        self.assertFalse(self.service._take(a))
        self.assertTrue(a.done.is_set())
        self.assertIsNone(self.service.current)
        self.assertEqual(a.result, {"aborted": True})

    def test_job_after_the_stop_runs(self):
        self.service._stop("session-a")
        b = self._job("session-a")
        self.assertTrue(self.service._take(self.service.jobs.get_nowait()))
        self.assertIs(self.service.current, b)

    def test_announcement_only_when_the_source_changes(self):
        a = self.s.Job(text="Done.", voice="narrator", tempo=1.0, keep_breath=False,
                       round=0, source="session-a", announce="From Notes.")
        self.assertEqual(self.s.text_with_announcement(a, "session-b"), "From Notes. Done.")
        self.assertEqual(self.s.text_with_announcement(a, "session-a"), "Done.")
        self.assertEqual(self.s.text_with_announcement(a, ""), "Done.")  # first job

    def _running(self, source: str):
        self.service.current = self.s.Job(text="x", voice="narrator", tempo=1.0,
                                          keep_breath=False, round=self.service.round,
                                          source=source)
        return self.service.current

    def test_else_current_hits_the_running_foreign_output(self):
        # A stop word in the window with the focus, but another session spoke
        queued, running = self._job("session-b"), self._running("session-b")
        self.assertEqual(self.service._stop("session-a", else_current=True), "current")
        self.assertTrue(running.over(self.service.round))
        self.assertFalse(queued.over(self.service.round))

    def test_else_current_only_without_own_output(self):
        running = self._running("session-b")
        own = self._job("session-a")
        self.assertEqual(self.service._stop("session-a", else_current=True), "own")
        self.assertTrue(own.over(self.service.round))
        self.assertFalse(running.over(self.service.round))
        self._running("session-a")
        self.assertEqual(self.service._stop("session-a", else_current=True), "own")

    def test_else_current_hits_no_delivered_job(self):
        # What is delivered is often the next answer, still waiting for the lock at the device
        running = self._running("session-b")
        running.target = unittest.mock.Mock()
        self.assertEqual(self.service._stop("session-a", else_current=True), "none")
        self.assertFalse(running.over(self.service.round))
        running.target.shutdown.assert_not_called()

    def test_without_else_current_the_foreign_output_stays(self):
        running = self._running("session-b")
        self.assertEqual(self.service._stop("session-a"), "none")
        self.assertFalse(running.over(self.service.round))
        self.service.current = None
        self.assertEqual(self.service._stop("session-a", else_current=True), "none")

    def test_stop_replies_with_the_hit(self):
        self._running("session-b")
        reply = self.service._handle({"cmd": "stop", "source": "session-a",
                                      "else_current": True})
        self.assertEqual(reply, {"ok": True, "hit": "current"})
        self.assertFalse(self.service._handle({"cmd": "stop", "else_current": "yes"})["ok"])

    def test_stop_without_source_hits_all(self):
        a, b = self._job("session-a"), self._job("")
        self.assertEqual(self.service._stop(), "all")
        self.assertTrue(a.over(self.service.round))
        self.assertTrue(b.over(self.service.round))
        self.assertEqual(self.service.jobs.qsize(), 0)


MLX_AUDIO = DEPENDENCIES and all(importlib.util.find_spec(m) for m in ("mlx_audio", "sounddevice"))


def real_player() -> type:
    """The AudioPlayer of mlx-audio without touching Core Audio. Its module imports sounddevice,
    and that calls Pa_Initialize: if coreaudiod hangs, the import never returns, and every run of
    the suite registers one more client there, next to the service that is speaking right now. The
    stand-in has no OutputStream, so an access to a device shows up."""
    import mlx_audio.tts  # noqa: F401  (before the replacement: patch.dict would take the package along)

    sd = types.ModuleType("sounddevice")
    sd.CallbackStop = type("CallbackStop", (Exception,), {})
    name = "mlx_audio.tts.audio_player"
    with unittest.mock.patch.dict(sys.modules, {"sounddevice": sd}):
        sys.modules.pop(name, None)
        return importlib.import_module(name).AudioPlayer


@unittest.skipUnless(MLX_AUDIO, "mlx-audio missing (only in the .venv on the Mac)")
class PlayerOnlyUnderLock(unittest.TestCase):
    """The real AudioPlayer of mlx-audio, only without a device: whoever starts or closes the
    stream must hold the player lock, otherwise a stop from a connection thread closes the
    stream in the middle of starting."""

    def test_short_job_starts_the_stream_under_the_lock(self):
        import numpy as np
        import speech_service

        service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        without_lock: list[str] = []

        class NoDevice(real_player()):
            def start_stream(self):
                if not service._player_lock.locked():
                    without_lock.append("start_stream")
                # like a device that has played everything
                with self.buffer_lock:
                    self.audio_buffer.clear()
                self.playing = False
                self.drain_event.set()

            def stop_stream(self, *, abort=False):
                if not service._player_lock.locked():
                    without_lock.append("stop_stream")
                self.playing = False
                self.drain_event.set()

        service.player = NoDevice(sample_rate=speech_service.qwen.SAMPLE_RATE)
        short = np.zeros(speech_service.qwen.SAMPLE_RATE // 5, np.float32)  # below 1.5 s of buffer
        job = speech_service.Job(text="Yes.", voice="narrator", tempo=1.0,
                                 keep_breath=False, round=service.round)
        with tempfile.TemporaryDirectory() as dir, \
                unittest.mock.patch.object(speech_service, "LAST_PCM", Path(dir) / "l.pcm"), \
                unittest.mock.patch.object(speech_service.qwen, "synthesize_chunk",
                                           return_value=short):
            service._speak(None, job, None, "", None)
            # For "Replay": the sound including the pause, as the speaker got it
            self.assertGreater((Path(dir) / "l.pcm").stat().st_size, len(short) * 2)
        self.assertEqual(without_lock, [])
        self.assertFalse(job.result["aborted"])
        self.assertGreater(job.result["audio_s"], 0)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class LastOutput(unittest.TestCase):
    def test_writes_by_replacing_and_nothing_without_sound(self):
        import speech_service
        with tempfile.TemporaryDirectory() as dir:
            target = Path(dir) / "sub" / "last.pcm"
            with unittest.mock.patch.object(speech_service, "LAST_PCM", target):
                speech_service.last_write(b"")
                self.assertFalse(target.exists())
                speech_service.last_write(b"\x01\x00")
                speech_service.last_write(b"\x02\x00\x03\x00")
            self.assertEqual(target.read_bytes(), b"\x02\x00\x03\x00")
            if os.name == "posix":
                self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertEqual([p.name for p in target.parent.iterdir()], ["last.pcm"])

    def test_without_write_access_only_a_warning(self):
        import speech_service
        with tempfile.TemporaryDirectory() as dir:
            (Path(dir) / "file").write_text("", encoding="utf-8")
            target = Path(dir) / "file" / "last.pcm"
            with unittest.mock.patch.object(speech_service, "LAST_PCM", target), \
                    self.assertLogs("speech_service", "WARNING"):
                speech_service.last_write(b"\x01\x00")


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class IdleTime(unittest.TestCase):
    """SPEECH_SERVICE_IDLE from the environment or the settings file under
    XDG_CONFIG_HOME in the test directory."""

    def setUp(self):
        import speech_service
        self.s = speech_service
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "voicemill" / "speak.conf"
        self.file.parent.mkdir()
        environment = {k: v for k, v in os.environ.items() if k != "SPEECH_SERVICE_IDLE"}
        self.env = unittest.mock.patch.dict(os.environ, {**environment,
                                                         "XDG_CONFIG_HOME": self.tmp.name},
                                            clear=True)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_without_setting_the_default(self):
        self.assertEqual(self.s.idle_default(), self.s.IDLE)

    def test_from_the_file_and_the_environment_first(self):
        self.file.write_text("SPEAK_DEVICES='here office'\n"
                             "SPEECH_SERVICE_IDLE='3600'  # one hour\n", encoding="utf-8")
        self.assertEqual(self.s.idle_default(), 3600.0)
        os.environ["SPEECH_SERVICE_IDLE"] = "7200"
        self.assertEqual(self.s.idle_default(), 7200.0)

    def test_unusable_does_not_count(self):
        for value in ("30", "one hour", "nan", "-5", "inf", "1e400", "3600 7200"):
            self.file.write_text(f"SPEECH_SERVICE_IDLE={value}\n", encoding="utf-8")
            with self.assertLogs("speech_service", "WARNING"):
                self.assertEqual(self.s.idle_default(), self.s.IDLE, value)
        # A line that shlex cannot read counts as none
        self.file.write_text("SPEECH_SERVICE_IDLE='3600\n", encoding="utf-8")
        self.assertEqual(self.s.idle_default(), self.s.IDLE)

    def test_empty_counts_as_unset(self):
        # Empty in the file the hook sets as an empty environment; both without a warning
        self.file.write_text("SPEECH_SERVICE_IDLE=\n", encoding="utf-8")
        os.environ["SPEECH_SERVICE_IDLE"] = ""
        with self.assertNoLogs("speech_service", "WARNING"):
            self.assertEqual(self.s.idle_default(), self.s.IDLE)
        # Empty in the environment lets the file count
        self.file.write_text("SPEECH_SERVICE_IDLE=3600\n", encoding="utf-8")
        self.assertEqual(self.s.idle_default(), 3600.0)

    def test_not_a_file_at_the_path(self):
        self.file.mkdir()
        self.assertEqual(self.s.idle_default(), self.s.IDLE)
        self.file.rmdir()
        # A pipe would hold the start while reading
        os.mkfifo(self.file)
        self.assertEqual(self.s.idle_default(), self.s.IDLE)

    def test_same_line_gives_the_same_value_as_in_the_hook_script(self):
        sys.path.insert(0, str(REPO / "integrations" / "claude-code"))
        import claude_speak
        name = "SPEECH_SERVICE_IDLE"
        for text in ("SPEECH_SERVICE_IDLE=3600\n",
                     "﻿SPEECH_SERVICE_IDLE=3600\n",
                     "SPEECH_SERVICE_IDLE = \"3600\"  # one hour\n",
                     "SPEECH_SERVICE_IDLE=3600#x\n",
                     "SPEECH_SERVICE_IDLE=3600 7200\n",
                     "SPEECH_SERVICE_IDLE='36 00'\n",
                     "SPEECH_SERVICE_IDLE=\n",
                     "# SPEECH_SERVICE_IDLE=60\n",
                     "SPEECH_SERVICE_IDLE=600\nSPEECH_SERVICE_IDLE=3600\n",
                     "SPEECH_SERVICE_IDLE=600\nSPEECH_SERVICE_IDLE='3600\n",
                     "SPEECH_SERVICE_IDLE=600\nSPEECH_SERVICE_IDLE=36\x0000\n"):
            self.file.write_text(text, encoding="utf-8")
            self.assertEqual(self.s._from_config(name),
                             claude_speak.config_read(self.file)[0].get(name), repr(text))
        self.file.write_text("SPEECH_SERVICE_IDLE=3600\n", encoding="utf-8")
        self.assertEqual(claude_speak.config_read(self.file),
                         ({"SPEECH_SERVICE_IDLE": "3600"}, []))


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class MuteSwitch(unittest.TestCase):
    """If the file mute lies next to LAST_PCM, the service plays nothing itself, not even a
    job that arrived after the stop of the mute switch. Delivery goes on."""

    def setUp(self):
        import socket

        import numpy as np
        import speech_service
        self.s = speech_service
        self.service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        self.played: list[int] = []

        class Player:
            playing = False

            def queue_audio(_, audio):
                self.played.append(len(audio))

            def buffered_samples(_):
                return 0

            def start_stream(_):
                pass

            def wait_for_drain(_):
                pass

            def stop_stream(_, *, abort=False):
                pass

        self.service.player = Player()
        self.dir = Path(tempfile.mkdtemp(prefix="mute"))
        self.mute = self.dir / "mute"
        self.mute.write_text("1700000000\n", encoding="utf-8")
        self.service_end, self.caller = socket.socketpair()
        self.sound = np.zeros(speech_service.qwen.SAMPLE_RATE // 5, np.float32)
        self.patches = [
            unittest.mock.patch.object(speech_service, "LAST_PCM", self.dir / "last.pcm"),
            unittest.mock.patch.object(speech_service.qwen, "synthesize_chunk",
                                       return_value=self.sound)]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.service_end.close()
        self.caller.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def _job(self, **extra):
        return self.s.Job(text="A sentence that is long enough for a chunk of its own.",
                          voice="narrator", tempo=1.0, keep_breath=True,
                          round=self.service.round, **extra)

    def test_mute_plays_nothing(self):
        job = self._job()
        with self.assertLogs("speech_service", "INFO"):
            self.service._speak(None, job, None, "", None)
        self.assertEqual(self.played, [])
        self.assertTrue(job.result["aborted"])
        self.assertFalse((self.dir / "last.pcm").exists())
        self.mute.unlink()
        job = self._job()
        self.service._speak(None, job, None, "", None)
        self.assertNotEqual(self.played, [])
        self.assertFalse(job.result["aborted"])

    def test_deadline_in_the_second_line(self):
        # As mute_read in the hook script: over means unmuted, running or broken means muted.
        # The service does not clear the file away
        for content, muted in (("1700000000\n1700000100\n", False),
                               (f"1700000000\n{int(time.time()) + 600}\n", True),
                               ("1700000000\nsoon\n", True), ("", True)):
            with self.subTest(content=content):
                self.mute.write_text(content, encoding="utf-8")
                self.assertEqual(self.s._muted(), muted)
                self.assertTrue(self.mute.exists())
        self.mute.unlink()
        self.assertFalse(self.s._muted())

    def test_delivery_continues(self):
        job = self._job(target=self.service_end)
        # Read in a thread of its own as with deliver: the buffer of a socketpair holds only
        # a few KB
        received: list[bytes] = []

        def read():
            while part := self.caller.recv(65536):
                received.append(part)

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        self.service._speak(None, job, None, "", None)
        self.service_end.shutdown(2)
        reader.join(timeout=5)
        self.assertFalse(job.result["aborted"])
        self.assertGreater(len(b"".join(received)), 0)
        self.assertEqual(self.played, [])


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class Volume(unittest.TestCase):
    """The file volume next to LAST_PCM makes quieter what the service plays itself, only in
    the callback of the player: audio that lies in the buffer already gets quieter too."""

    def setUp(self):
        import speech_service
        self.s = speech_service
        self.dir = Path(tempfile.mkdtemp(prefix="volume"))
        self.addCleanup(shutil.rmtree, self.dir)
        patch = unittest.mock.patch.object(speech_service, "LAST_PCM",
                                           self.dir / "last.pcm")
        patch.start()
        self.addCleanup(patch.stop)

    def test_read_like_the_hook_script(self):
        sys.path.insert(0, str(REPO / "integrations" / "claude-code"))
        import claude_speak
        file = self.dir / self.s.VOLUME
        self.assertEqual(self.s.VOLUME, claude_speak.VOLUME)
        with unittest.mock.patch.object(claude_speak, "player_lock",
                                        return_value=self.dir / "player.lock"):
            for content in (None, "55\nRest", "", "loud", " 7 \n", "250", "-3", "0"):
                with self.subTest(content=content):
                    if content is None:
                        file.unlink(missing_ok=True)
                    else:
                        file.write_text(content, encoding="utf-8")
                    self.assertEqual(self.s.volume_read(),
                                     claude_speak.volume_read())

    def test_curve(self):
        self.assertEqual([self.s.volume_factor(p) for p in (0, 50, 100, 150, -5)],
                         [0.0, 0.25, 1.0, 1.0, 0.0])

    def _player(self):
        import numpy as np

        class End(Exception):
            pass

        class Base:
            """Like the callback of the AudioPlayer: fills the block, with the last one End."""

            def __init__(self, sample_rate=24000):
                self.last = False

            def callback(self, outdata, frames, time_info, status):
                outdata.fill(1.0)
                if self.last:
                    raise End()

        player = self.s.with_volume(Base)(sample_rate=24000)
        return player, End, np

    def test_callback_makes_quieter_and_crossfades(self):
        player, end, np = self._player()
        block = np.zeros((8, 1), np.float32)
        player.callback(block, 8, None, None)
        self.assertTrue(np.all(block == 1.0))
        player.factor = 0.25
        player.callback(block, 8, None, None)
        # Transition from 1 to 0.25 within the block, without a jump at the start
        self.assertAlmostEqual(float(block[0, 0]), 1.0)
        self.assertAlmostEqual(float(block[-1, 0]), 0.25)
        self.assertTrue(np.all(np.diff(block[:, 0]) < 0))
        player.callback(block, 8, None, None)
        self.assertTrue(np.allclose(block, 0.25))
        # The last block too, with which the callback ends
        player.last = True
        with self.assertRaises(end):
            player.callback(block, 8, None, None)
        self.assertTrue(np.allclose(block, 0.25))

    def test_read_before_every_job(self):
        player, _, _ = self._player()
        service = self.s.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        service.player = player
        (self.dir / self.s.VOLUME).write_text("50\n", encoding="utf-8")
        service._volume_set()
        self.assertEqual(player.factor, 0.25)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class PlayerLock(unittest.TestCase):
    """What the service plays itself it plays under the lock next to LAST_PCM, which the player
    of the hook script takes as well: answers of other computers on this device sound before
    or after, not over it. The test represents other holders with descriptors of its own."""

    def setUp(self):
        import fcntl
        import socket

        import numpy as np
        import speech_service
        self.s = speech_service
        self.fcntl = fcntl
        self.service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        self.played: list[int] = []
        self.while_playing: list[str] = []  # content of the lock file and whether it was held
        test = self

        class Player:
            playing = False

            def queue_audio(_, audio):
                test.played.append(len(audio))
                if test.lock.exists():
                    test.while_playing.append(test.lock.read_text(encoding="utf-8"))
                    test.while_playing.append("held" if test._locked() else "free")

            def buffered_samples(_):
                return 0

            def start_stream(_):
                pass

            def wait_for_drain(_):
                pass

            def stop_stream(_, *, abort=False):
                pass

            def flush(_):
                pass

        self.service.player = Player()
        self.dir = Path(tempfile.mkdtemp(prefix="lock"))
        self.lock = self.dir / "player.lock"
        self.service_end, self.caller = socket.socketpair()
        sound = np.zeros(speech_service.qwen.SAMPLE_RATE // 5, np.float32)
        self.patches = [
            unittest.mock.patch.object(speech_service, "LAST_PCM", self.dir / "last.pcm"),
            unittest.mock.patch.object(speech_service, "LOCK_ROUND", 0.02),
            unittest.mock.patch.object(speech_service.qwen, "synthesize_chunk", return_value=sound)]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.service_end.close()
        self.caller.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def _locked(self) -> bool:
        with open(self.lock, "a") as f:
            try:
                self.fcntl.flock(f, self.fcntl.LOCK_EX | self.fcntl.LOCK_NB)
                return False
            except BlockingIOError:
                return True

    def _hold(self, content: str = "4242 1700000000"):
        """Another player holds the lock; closing frees it."""
        f = open(self.lock, "a+")
        self.fcntl.flock(f, self.fcntl.LOCK_EX)
        f.seek(0)
        f.truncate()
        f.write(content)
        f.flush()
        self.addCleanup(f.close)
        return f

    def _job(self, **extra):
        return self.s.Job(text="A sentence that is long enough for a chunk of its own.",
                          voice="narrator", tempo=1.0, keep_breath=True,
                          round=self.service.round, source="session-a", **extra)

    def _in_background(self, job) -> threading.Thread:
        self.service.current = job
        worker = threading.Thread(target=self.service._speak,
                                  args=(None, job, None, "", None), daemon=True)
        worker.start()
        return worker

    def _wait_until(self, condition, deadline: float = 5.0) -> None:
        end = time.monotonic() + deadline
        while not condition():
            self.assertLess(time.monotonic(), end, "condition did not occur")
            time.sleep(0.01)

    def test_holds_the_lock_during_playback(self):
        job = self._job()
        self.service._speak(None, job, None, "", None)
        self.assertNotEqual(self.played, [])
        # A word instead of a PID: the stop word sends SIGTERM to the PID there
        self.assertEqual(self.while_playing[0].split()[0], self.s.LOCK_HOLDER)
        # Once the first audio is with the player, the watch ducks at once (duck.py, PLAYING)
        self.assertEqual(self.while_playing[0].split()[2:], [str(os.getpid()),
                                                              self.s.LOCK_PLAYING])
        self.assertEqual(self.while_playing[1], "held")
        self.assertFalse(self._locked())
        self.assertFalse(job.result["aborted"])

    def test_waits_until_the_other_player_is_done(self):
        holder = self._hold(f"4242 {int(time.time())}")
        job = self._job()
        with self.assertLogs("speech_service", "INFO") as log:
            worker = self._in_background(job)
            self._wait_until(lambda: job.waiting)
            time.sleep(0.1)
            self.assertEqual(self.played, [])
            # A stop word hits what plays, not the waiting answer
            self.assertEqual(self.service._stop("session-b", else_current=True), "none")
            self.assertFalse(job.over(self.service.round))
            holder.close()
            worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertNotEqual(self.played, [])
        self.assertFalse(job.waiting)
        self.assertTrue(any("for the player lock" in z for z in log.output))

    def test_stop_ends_the_wait(self):
        self._hold(f"4242 {int(time.time())}")
        job = self._job()
        worker = self._in_background(job)
        self._wait_until(lambda: job.waiting)
        self.assertEqual(self.service._stop("session-a"), "own")
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.played, [])
        self.assertTrue(job.result["aborted"])

    def test_hung_holder_is_ended(self):
        # A player whose connection broke: holds the lock, for longer than LOCK_AGE
        code = ("import fcntl, sys, time\n"
                "f = open(sys.argv[1], 'a+')\n"
                "fcntl.flock(f, fcntl.LOCK_EX)\n"
                "f.seek(0); f.truncate(); f.write('%d 1700000000' % __import__('os').getpid())\n"
                "f.flush(); print('ready', flush=True); time.sleep(30)\n")
        hung = subprocess.Popen([sys.executable, "-c", code, str(self.lock)],
                                stdout=subprocess.PIPE, text=True)
        self.addCleanup(hung.stdout.close)
        self.addCleanup(hung.kill)
        self.assertEqual(hung.stdout.readline().strip(), "ready")
        job = self._job()
        self.service._speak(None, job, None, "", None)
        self.assertEqual(hung.wait(timeout=5), -15)
        self.assertNotEqual(self.played, [])

    def test_the_service_as_holder_is_never_ended(self):
        # An old word in the file: int() fails, no signal to anyone
        holder = self._hold(f"{self.s.LOCK_HOLDER} 1700000000")
        job = self._job()
        with unittest.mock.patch.object(self.s.os, "kill") as kill:
            worker = self._in_background(job)
            self._wait_until(lambda: job.waiting)
            time.sleep(0.1)
            holder.close()
            worker.join(timeout=5)
        kill.assert_not_called()
        self.assertNotEqual(self.played, [])

    def test_delivery_runs_without_the_lock(self):
        # The delivered sound is played by a player under the lock, not by the service
        self._hold()
        job = self._job(target=self.service_end)
        received: list[bytes] = []

        def read():
            while part := self.caller.recv(65536):
                received.append(part)

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        self.service._speak(None, job, None, "", None)
        self.service_end.shutdown(2)
        reader.join(timeout=5)
        self.assertFalse(job.result["aborted"])
        self.assertGreater(len(b"".join(received)), 0)

    def test_without_lock_file_as_before(self):
        (self.dir / "file").write_text("", encoding="utf-8")
        with unittest.mock.patch.object(self.s, "LAST_PCM", self.dir / "file" / "l.pcm"), \
                self.assertLogs("speech_service", "WARNING"):
            job = self._job()
            self.service._speak(None, job, None, "", None)
        self.assertNotEqual(self.played, [])
        self.assertFalse(job.result["aborted"])


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class SpeakerSurvives(unittest.TestCase):
    """An error in a job (say no output device) must not end the speaker thread; the
    service would otherwise keep accepting jobs without ever speaking. The test replaces
    MLX and the breath model by empty modules."""

    def test_error_in_a_job_does_not_end_the_speaker(self):
        import types

        import numpy as np
        import speech_service

        class Player:
            def __init__(self, **_):
                pass

            def flush(self):
                pass

        def module(name, **content):
            m = types.ModuleType(name)
            m.__dict__.update(content)
            return m

        fakes = {
            "mlx_audio": module("mlx_audio"),
            "mlx_audio.tts": module("mlx_audio.tts"),
            "mlx_audio.tts.audio_player": module("mlx_audio.tts.audio_player", AudioPlayer=Player),
            "mlx_audio.tts.utils": module("mlx_audio.tts.utils", load_model=lambda _: object()),
            "mlx_audio.utils": module("mlx_audio.utils",
                                      load_audio=lambda *_, **__: np.zeros(10, np.float32)),
            "breath": module("breath", attenuate=None, load=lambda: None),
        }
        service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        spoken: list[str] = []

        def speak(_model, job, *_):
            if job.text == "broken":
                raise RuntimeError("no output device")
            spoken.append(job.text)
            job.result = {"aborted": False, "audio_s": 1.0}

        jobs = [speech_service.Job(text=t, voice="narrator", tempo=1.0,
                                   keep_breath=True, round=0) for t in ("broken", "good")]
        for a in jobs:
            service.jobs.put(a)
        with unittest.mock.patch.dict(sys.modules, fakes), \
                unittest.mock.patch.object(service, "_speak", speak), \
                self.assertLogs("speech_service", "ERROR"):
            thread = threading.Thread(target=service._speaker, daemon=True)
            thread.start()
            self.assertTrue(jobs[1].done.wait(5))
            service.end.set()
            thread.join(timeout=5)
        self.assertEqual(spoken, ["good"])
        self.assertTrue(jobs[0].result["aborted"])
        self.assertIn("no output device", jobs[0].result["error"])


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class Output(unittest.TestCase):
    """Audio output (error on Stimmwerk on 2026-12-10): if opening the stream fails, the service
    restarts PortAudio once per job and tries again. If OUTPUT_FAILING_AFTER local jobs in a row
    fail, status and state file report the output as failing until a stream opens again.
    Delivered jobs open no stream and do not count. The test replaces sounddevice, mlx-audio and
    the breath model; the jobs run through _speaker, the way the service wires the player."""

    def setUp(self):
        import types

        import numpy as np
        import speech_service
        self.s = speech_service
        self.dir = Path(tempfile.mkdtemp(prefix="output"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        # broken: opening fails as on 2026-12-10; heals: the restart of PortAudio fixes it
        # (dead device ID), else not (device missing)
        self.device = {"broken": False, "heals": False, "opened": 0, "restarts": 0}
        self.hangs = threading.Event()
        self.hangs.set()
        self.addCleanup(self.hangs.set)
        device, hangs = self.device, self.hangs

        class Base:
            """Like the AudioPlayer of mlx-audio, as far as start_stream and flush go."""

            def __init__(self, sample_rate=24000):
                self.sample_rate = sample_rate
                self.arrival_rate = sample_rate
                self.min_buffer_seconds = 1.5
                self.playing = False
                self.stream = None

            def buffered_samples(self):
                return 0

            def start_stream(self):
                if device["broken"]:
                    raise OSError("Error opening OutputStream: Internal PortAudio error "
                                  "[PaErrorCode -9986]")
                device["opened"] += 1
                self.playing = True
                self.stream = types.SimpleNamespace(latency=0.01, device=4)

            def stop_stream(self, *, abort=False):
                self.playing = False
                self.stream = None

            def flush(self):
                self.stop_stream()

        def initialize():
            hangs.wait()
            device["restarts"] += 1
            if device["heals"]:
                device["broken"] = False

        def module(name, **content):
            m = types.ModuleType(name)
            m.__dict__.update(content)
            return m

        self.base = Base
        self.sd = module("sounddevice", _terminate=lambda: None, _initialize=initialize,
                         default=types.SimpleNamespace(device=(None, None)),
                         query_devices=lambda *_: {"name": "Fake"})
        fakes = {
            "sounddevice": self.sd,
            "mlx_audio": module("mlx_audio"),
            "mlx_audio.tts": module("mlx_audio.tts"),
            "mlx_audio.tts.audio_player": module("mlx_audio.tts.audio_player", AudioPlayer=Base),
            "mlx_audio.tts.utils": module("mlx_audio.tts.utils", load_model=lambda _: object()),
            "mlx_audio.utils": module("mlx_audio.utils",
                                      load_audio=lambda *_, **__: np.zeros(10, np.float32)),
            "breath": module("breath", attenuate=None, load=lambda: None),
        }
        environment = {k: v for k, v in os.environ.items() if k != speech_service.OUTPUT_NAME}
        for patch in (unittest.mock.patch.dict(sys.modules, fakes),
                      unittest.mock.patch.dict(os.environ, environment, clear=True),
                      unittest.mock.patch.object(speech_service, "_from_config", lambda _: None),
                      unittest.mock.patch.object(speech_service, "PORTAUDIO_DEADLINE", 0.3)):
            patch.start()
            self.addCleanup(patch.stop)
        self.service = speech_service.Service(self.dir / "s.sock", 60)
        self.service.platform = "linux"  # without the watch of the microphone, which asks Core Audio

    def _speaker_start(self):
        service = self.service

        def speak(_model, job, *_):
            # Like _output, as far as it concerns the player: a delivered job opens no stream;
            # if it fails, then on something else
            if job.target is not None:
                if job.text == "broken":
                    raise BrokenPipeError("caller takes no more audio")
            else:
                service._player_measurement_reset()
                with service._player_lock:
                    service.player.start_stream()
                service.player.stop_stream()
            job.result = {"aborted": False, "audio_s": 1.0}

        patch = unittest.mock.patch.object(service, "_speak", speak)
        patch.start()
        self.addCleanup(patch.stop)
        thread = threading.Thread(target=service._speaker, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(service.end.set)
        self.assertTrue(_wait_until(lambda: service.state == "ready"))

    def _job(self, text="One sentence.", delivered=False):
        job = self.s.Job(text=text, voice="narrator", tempo=1.0, keep_breath=True,
                         round=self.service.round, source="session-a")
        if delivered:
            job.target = object()
        self.service.jobs.put(job)
        self.assertTrue(job.done.wait(5))
        return job

    def _status(self) -> dict:
        return self.service._handle({"cmd": "status"})["output"]

    def _file(self, failing: bool) -> dict:
        """State file, as soon as it shows failing: the speaker writes it only after the end of
        the job (done)."""
        file = self.service.state_file()

        def fits():
            try:
                content = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return False
            return ("output_failing" in content) == failing

        self.assertTrue(_wait_until(fits, 2))
        return json.loads(file.read_text(encoding="utf-8"))

    def test_dead_id_is_healed_by_the_restart(self):
        self._speaker_start()
        self.device.update(broken=True, heals=True)
        with self.assertLogs("speech_service", "INFO") as log:
            job = self._job()
        self.assertFalse(job.result["aborted"])
        self.assertEqual((self.device["restarts"], self.device["opened"]), (1, 1))
        self.assertEqual(self._status(), {"failing": False, "failures_in_row": 0,
                                          "since_ms": None, "message": "", "restarts": 1,
                                          "hung": False})
        self.assertTrue(any("PortAudio restarted" in z and "Fake" in z
                            for z in log.output))

    def test_failing_after_two_jobs_until_a_stream_opens(self):
        self._speaker_start()
        self.device["broken"] = True
        with self.assertLogs("speech_service", "INFO"):
            first = self._job()
        self.assertTrue(first.result["aborted"])
        self.assertIn("-9986", first.result["error"])
        status = self._status()
        self.assertEqual((status["failing"], status["failures_in_row"]), (False, 1))
        self.assertIsInstance(status["since_ms"], int)
        self._file(failing=False)
        with self.assertLogs("speech_service", "INFO") as log:
            self._job()
        self.assertTrue(any("ERROR" in z and "Audio output failing: 2 local jobs" in z
                            for z in log.output))
        self.assertEqual(self._file(failing=True)["output_failing"],
                         {"since_ms": status["since_ms"], "failures_in_row": 2})
        self.assertTrue(self._status()["failing"])
        # One restart per job, none helped
        self.assertEqual((self.device["restarts"], self.device["opened"]), (2, 0))
        self.device["broken"] = False
        with self.assertLogs("speech_service", "INFO") as log:
            self.assertFalse(self._job().result["aborted"])
        self.assertTrue(any("Audio output back after 2" in z for z in log.output))
        self._file(failing=False)
        self.assertEqual(self._status()["failures_in_row"], 0)

    def test_delivered_jobs_do_not_count(self):
        self._speaker_start()
        self.device["broken"] = True
        with self.assertLogs("speech_service", "INFO"):
            self._job()
            self._job("broken", delivered=True)
            self._job(delivered=True)
            self.assertEqual(self._status()["failures_in_row"], 1)
            self._job()
        self.assertTrue(self._status()["failing"])

    def test_one_restart_per_job(self):
        player = self.s.with_volume(self.base)(sample_rate=24000)
        restarts = []
        player.restart = lambda e: restarts.append(e) or True
        self.device["broken"] = True
        for _ in range(2):  # say a restart after an underrun in the same job
            with self.assertRaises(OSError):
                player.start_stream()
        self.assertEqual(len(restarts), 1)
        self.assertIs(player.open_error.__class__, OSError)
        self.service.player = player
        self.service._player_measurement_reset()
        self.assertIsNone(player.open_error)
        with self.assertRaises(OSError):
            player.start_stream()
        self.assertEqual(len(restarts), 2)

    def test_if_the_restart_hangs_portaudio_stays_untouched(self):
        self.hangs.clear()
        player = self.service.player = self.s.with_volume(self.base)(sample_rate=24000)
        player.restart = self.service._portaudio_restart
        self.device["broken"] = True
        with self.assertLogs("speech_service", "ERROR") as log, \
                self.assertRaises(OSError):
            player.start_stream()
        self.assertTrue(any("does not answer after 0.3 s" in z for z in log.output))
        self.assertTrue(self.service.portaudio_hung and player.blocked)
        self.assertTrue(self._status()["hung"])
        # Even a device that would be back does not open any more: PortAudio is stuck in the restart
        self.device["broken"] = False
        self.service._player_measurement_reset()
        with self.assertRaises(OSError) as error:
            player.start_stream()
        self.assertIn("speak.sh --quit", str(error.exception))
        self.assertIs(error.exception, player.open_error)
        self.assertEqual(self.device["opened"], 0)

    def test_without_switch_no_restart(self):
        self._speaker_start()
        self.device.update(broken=True, heals=True)
        with unittest.mock.patch.object(self.s, "OUTPUT_RESTART", False), \
                self.assertLogs("speech_service", "ERROR"):
            self.assertTrue(self._job().result["aborted"])
        self.assertEqual(self.device["restarts"], 0)


class Devices:
    """Stand-in for headphones.py in the service: now is the output device, None: none. With
    free cleared the query no longer answers, as with a hanging coreaudiod."""

    def __init__(self):
        from headphones import Device
        self.speaker = Device(184, "usb", "Speaker", 4, False)
        self.airpods = Device(226, "airpods", "AirPods", 5, True)
        self.now = self.speaker
        self.free = threading.Event()
        self.free.set()

    def output(self, wish="", confirmed=()):
        self.free.wait(20)
        return self.now

    def confirmed_devices(self, folder):
        return frozenset()


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class OutputFollow(Output):
    """The service follows the default device, and with HEADPHONES_ONLY it speaks only on
    headphones. Like Output, plus the real watch with Devices instead of Core Audio."""

    def setUp(self):
        super().setUp()
        self.g = Devices()
        self.addCleanup(self.g.free.set)
        for name, value in (("LAST_PCM", self.dir / "last.pcm"), ("OUTPUT_ROUND", 0.02),
                            ("OUTPUT_REST", 0.04), ("OUTPUT_FRESH", 0.5),
                            ("OUTPUT_WAIT", 1.0)):
            patch = unittest.mock.patch.object(self.s, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.service.platform = "darwin"
        self.service.headphones_query = self.g
        self.service.microphone_query = unittest.mock.Mock(device_running=lambda: False)
        self.service.core_audio.command = [sys.executable, "-c", ""]  # never the real probe
        self.switch = self.dir / self.s.HEADPHONES_ONLY
        self.noted = []
        patch = unittest.mock.patch.object(self.s, "_silent_note",
                                           lambda a, reason: self.noted.append((a.text, reason)))
        patch.start()
        self.addCleanup(patch.stop)

    def _ready(self):
        self._speaker_start()
        self.assertTrue(_wait_until(lambda: self.service._output_state is not None))

    def _change(self, device):
        self.g.now = device
        self.assertTrue(_wait_until(lambda: self.service._output_state.device == device))

    def test_after_the_reported_end_no_sound_comes_any_more(self):
        # If the device disappears, macOS may go on calling the callback for the speaker
        import numpy as np
        calls = []

        class Base(self.base):
            def callback(self, outdata, frames, time_info, status):
                calls.append(frames)
                outdata.fill(0.5)

            def _on_stream_finished(self):
                self.playing = False
        player = self.s.with_volume(Base)()
        player.start_stream()
        out = np.zeros((8, 1), np.float32)
        player.callback(out, 8, None, None)
        self.assertEqual((calls, float(out.max())), ([8], 0.5))
        player._on_stream_finished()
        player.callback(out, 8, None, None)
        self.assertEqual((calls, float(out.max()), player.after_end), ([8], 0.0, 1))
        # A new stream sounds again
        player.start_stream()
        player.callback(out, 8, None, None)
        self.assertEqual(float(out.max()), 0.5)

    def test_without_a_change_no_restart(self):
        self._ready()
        self._job()
        self._job()
        self.assertEqual((self.device["restarts"], self.device["opened"]), (0, 2))

    def test_follows_the_new_device_without_a_job(self):
        self._ready()
        self._change(self.g.airpods)
        self.assertTrue(_wait_until(lambda: self.device["restarts"] == 1))
        self._job()
        self.assertEqual(self.device["restarts"], 1)
        # The same device comes back with a new ID: PortAudio knows only the old one
        self._change(self.g.airpods._replace(id=300))
        self.assertTrue(_wait_until(lambda: self.device["restarts"] == 2))

    def test_short_flicker_and_open_stream_trigger_nothing(self):
        self._ready()
        self.service.end.set()  # only _output_follow, by hand
        now = time.monotonic()
        state = self.s.OutputState
        self.service._output_state = state(self.g.airpods, now, now)
        self.service._output_follow()
        self.assertEqual(self.device["restarts"], 0)
        self.service._output_state = state(self.g.airpods, now - 1, now)
        self.service.player.stream = object()
        self.service._output_follow()
        self.service.player.stream = None
        with unittest.mock.patch.object(self.service.core_audio, "open", lambda: True):
            self.service._output_follow()
        self.assertEqual(self.device["restarts"], 0)
        self.service._output_follow()
        self.assertEqual(self.device["restarts"], 1)

    def test_without_the_switch_it_speaks_even_if_core_audio_is_silent(self):
        self._ready()
        self.g.free.clear()
        time.sleep(0.6)
        self.assertFalse(self._job().result["aborted"])
        self.assertIsNone(self._headphones()["present"])

    def _headphones(self) -> dict:
        return self.service._handle({"cmd": "status"})["headphones"]

    def _stays_silent(self, text="One sentence.", **fields):
        job = self._job(text, **fields)
        self.assertEqual(job.result, {"aborted": True, "silent": "headphones"})
        self.assertEqual(self.noted[-1], (text, "headphones"))

    def test_only_with_headphones(self):
        self.switch.touch()
        self._ready()
        self._stays_silent()
        self.assertEqual((self.device["opened"], self.service.output_failures), (0, 0))
        self.assertEqual(self._headphones(), {"on": True, "present": False, "device": "Speaker"})
        file = self.service.state_file()

        def missing():
            return json.loads(file.read_text(encoding="utf-8")).get("headphones_missing")
        self.assertTrue(_wait_until(missing))
        # They are only just coming: the job waits for the rest and then sounds on them
        self.g.now = self.g.airpods
        self.assertTrue(_wait_until(lambda: self.service._output_state.device.headphones))
        self.assertFalse(self._job().result["aborted"])
        self.assertEqual((self.device["restarts"], self.device["opened"]), (1, 1))
        self.assertTrue(_wait_until(lambda: not missing()))
        self.assertEqual(self._headphones(), {"on": True, "present": True, "device": "AirPods"})
        # And gone again; a delivery sounds elsewhere and runs on
        self._change(self.g.speaker)
        self._stays_silent("Gone.")
        self.assertFalse(self._job(delivered=True).result["aborted"])
        self.switch.unlink()
        self.assertFalse(self._job().result["aborted"])
        self.assertEqual(len(self.noted), 2)

    def test_without_a_fresh_answer_silent(self):
        self.switch.touch()
        self.g.now = self.g.airpods
        self._ready()
        self.g.free.clear()
        self.assertTrue(_wait_until(lambda: self.service._output_fresh() is None))
        self._stays_silent()
        self.g.free.set()
        self.g.now = None
        self.assertTrue(_wait_until(lambda: self.service._output_state.device is None))
        self._stays_silent()

    def test_change_between_check_and_opening(self):
        self.switch.touch()
        self.g.now = self.g.airpods
        self._ready()
        self.service.headphones_query = self.g
        real = self.service._player_measurement_reset

        def then_gone():
            real()
            self.g.now = self.g.speaker
            self.assertTrue(_wait_until(
                lambda: not self.service._output_state.device.headphones))
        with unittest.mock.patch.object(self.service, "_player_measurement_reset", then_gone):
            self._stays_silent()
        self.assertEqual((self.device["opened"], self.service.output_failures), (0, 0))

    def test_if_they_disappear_before_the_next_sentence_it_closes_first(self):
        # The old stream is still there: emptying the buffer first would hang in Core Audio
        self._ready()
        player = self.service.player
        player.buffer_lock, player.audio_buffer = threading.Lock(), [[0.0] * 10]
        at_stop = []
        real = player.stop_stream

        def speak(*_):
            player.stream = object()
            raise self.s.NoHeadphones("gone")

        def stop(**kw):
            at_stop.append(len(player.audio_buffer))
            real(**kw)
        with unittest.mock.patch.object(self.service, "_speak", speak), \
                unittest.mock.patch.object(player, "stop_stream", stop):
            self._stays_silent()
            self.assertTrue(_wait_until(lambda: at_stop))
        self.assertGreater(at_stop[0], 1)

    def test_restart_while_opening_checks_once_more(self):
        # The headphones disappeared: the opening fails, and the new PortAudio would take the
        # speaker
        self.switch.touch()
        self.g.now = self.g.airpods
        self._ready()
        self.device.update(broken=True, heals=True)
        with unittest.mock.patch.object(self.service, "_output_read", lambda: (184, "usb")):
            self._stays_silent()
        self.assertEqual((self.device["restarts"], self.device["opened"]), (1, 0))
        self.assertIsNone(self.service.player.open_error)

    def test_stopped_job_does_not_wait_for_core_audio(self):
        self.switch.touch()
        self._ready()
        self.g.free.clear()
        self.assertTrue(_wait_until(lambda: self.service._output_fresh() is None))
        job = self.s.Job(text="x", voice="narrator", tempo=1.0, keep_breath=True,
                         round=self.service.round, source="a")
        job.abort.set()
        self.assertFalse(self.service._headphones_silent(job))
        self.assertEqual(self.noted, [])


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class LogRotate(unittest.TestCase):
    """speech_service.log without a limit: before the start of the service it becomes the
    generation .1 from LOG_LIMIT on, the older ones move up, more than LOG_KEEP drop away."""

    def setUp(self):
        import speech_service
        self.s = speech_service
        self.dir = Path(tempfile.mkdtemp(prefix="rotate"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.log = self.dir / "speech_service.log"

    def _generations(self) -> dict:
        return {p.name: p.read_text(encoding="utf-8") for p in sorted(self.dir.iterdir())
                if not p.name.endswith(".lock")}

    def test_generations_move_up(self):
        for name, content in (("speech_service.log", "now" * 10), ("speech_service.log.1", "one"),
                              ("speech_service.log.2", "two"), ("speech_service.log.3", "three")):
            (self.dir / name).write_text(content, encoding="utf-8")
        self.s.log_rotate(self.log, limit=20, keep=3)
        self.assertEqual(self._generations(), {"speech_service.log.1": "now" * 10,
                                               "speech_service.log.2": "one",
                                               "speech_service.log.3": "two"})

    def test_small_or_locked_stays(self):
        self.log.write_text("short", encoding="utf-8")
        self.s.log_rotate(self.log, limit=20)
        self.log.write_text("long" * 10, encoding="utf-8")
        with open(self.dir / "speech_service.log.lock", "a") as lock:
            self.assertTrue(self.s.file_lock.try_lock(lock))
            self.s.log_rotate(self.log, limit=20)
        self.assertEqual(self._generations(), {"speech_service.log": "long" * 10})
        self.s.log_rotate(self.dir / "missing.log", limit=20)

    def test_service_start_rotates_first(self):
        import functools
        self.log.write_text("old" * 10, encoding="utf-8")
        rotate = functools.partial(self.s.log_rotate, limit=20)
        with unittest.mock.patch.object(self.s, "DEFAULT_LOG", self.log), \
                unittest.mock.patch.object(self.s, "log_rotate", rotate), \
                unittest.mock.patch.object(self.s, "_reachable", lambda _: False), \
                unittest.mock.patch.object(self.s, "_service_process",
                                           lambda file: file.write("new\n")):
            self.assertTrue(self.s.service_start(wait=False))
        self.assertEqual(self._generations(), {"speech_service.log": "new\n",
                                               "speech_service.log.1": "old" * 10})


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class LogDetached(unittest.TestCase):
    """At a cold start the line Received of the first job was often missing. sounddevice
    redirects stderr to /dev/null on import (and at every restart of PortAudio) for the
    duration of Pa_Initialize; the service therefore writes its log via a copy. Counter-check
    without the copy: the line is missing."""

    SCRIPT = (
        "import logging, os, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import speech_service\n"
        "logging.basicConfig(stream=sys.stderr, level=logging.WARNING)\n"
        "if sys.argv[2] == 'yes':\n"
        "    speech_service._log_detach()\n"
        "old = os.dup(2)\n"
        "empty = os.open(os.devnull, os.O_WRONLY)\n"
        "os.dup2(empty, 2)\n"
        "speech_service.log.warning('Line in the window')\n"
        "os.dup2(old, 2)\n"
        "speech_service.log.warning('Line after')\n")

    def _run(self, detach: str) -> str:
        with tempfile.TemporaryFile("w+", encoding="utf-8") as errors:
            subprocess.run([sys.executable, "-c", self.SCRIPT, str(REPO / "tools"),
                            detach], stderr=errors, check=True, timeout=60)
            errors.seek(0)
            return errors.read()

    def test_line_in_the_window_arrives(self):
        self.assertIn("Line in the window", self._run("yes"))
        without = self._run("no")
        self.assertNotIn("Line in the window", without)
        self.assertIn("Line after", without)


class BufferPlayer:
    """Like the AudioPlayer of mlx-audio 0.6.1, as far as _pause and _drain use it: buffer as a
    deque under a lock, drain_event, stream. Played is only what the test plays: play_some cuts
    into the front sentence as the callback does, finish empties the buffer as the end of the
    stream does."""

    def __init__(self, starts_at_once: bool = False):
        import collections
        self.audio_buffer = collections.deque()
        self.buffer_lock = threading.Lock()
        self.drain_event = threading.Event()
        self.drain_event.set()
        self.stream = None
        self.playing = False
        self.starts_at_once = starts_at_once  # slow device: plays as soon as something is there
        # Like the subclass from with_volume and the stream of sounddevice, for the pause while
        # the microphone is busy (_buffer_take_back)
        self.fade = 1.0
        self.buffer_size = 2048

    def queue_audio(self, audio):
        with self.buffer_lock:
            self.audio_buffer.append(audio)
        if self.starts_at_once and not self.playing:
            self.start_stream()
            self.play_some()

    def play_some(self, n: int = 10):
        with self.buffer_lock:
            self.audio_buffer[0] = self.audio_buffer[0][n:]

    def finish(self):
        with self.buffer_lock:
            self.audio_buffer.clear()
        self.playing = False
        self.drain_event.set()

    def buffered_samples(self):
        with self.buffer_lock:
            return sum(map(len, self.audio_buffer))

    def start_stream(self):
        import types
        self.stream = types.SimpleNamespace(latency=0.0)
        self.playing = True
        self.drain_event.clear()

    def stop_stream(self, *, abort=False):
        self.stream = None
        self.playing = False
        self.drain_event.set()

    def wait_for_drain(self):
        self.drain_event.wait()

    def flush(self):
        with self.buffer_lock:
            self.audio_buffer.clear()
        self.stop_stream()


def _wait_until(condition, deadline: float = 5.0) -> bool:
    end = time.monotonic() + deadline
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.02)
    return False


def let_finish_off(dir: Path) -> Path:
    """Switch "Let answers finish" off for a test: the real switch file next to the moved LAST_PCM.
    Only this way the service pauses a running answer for a priority job."""
    file = dir / "let-finish-off"
    file.write_text("", encoding="utf-8")
    return file


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class Priority(unittest.TestCase):
    """Questions and approvals (priority) before queued answers of other sessions; with
    "let-finish off" an answer the service is playing itself right now pauses after the running
    sentence, and its rest follows as a continuation. The service computes faster than it speaks
    (M4 Pro 0.43 of the playing time, measured on Stimmwerk): what lies in the buffer already and
    has not started goes into the continuation. The default, that it finishes, is checked by
    LetFinish."""

    S1 = "Sentence one is long enough for a chunk of its own in the plan."
    S2 = "Sentence two is likewise long enough for a chunk of its own."
    S3 = "Sentence three ends the answer and is long enough as well."

    def setUp(self):
        import numpy as np
        import speech_service
        self.np = np
        self.s = speech_service
        self.service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        self.dir = Path(tempfile.mkdtemp(prefix="priority"))
        self.switch = let_finish_off(self.dir)
        self.patches = [unittest.mock.patch.object(speech_service, "LAST_PCM",
                                                   self.dir / "last.pcm")]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def _job(self, source: str, text: str = "", **extra):
        return self.s.Job(text=text or f"{self.S1}\n\n{self.S2} {self.S3}", voice="narrator",
                          tempo=1.0, keep_breath=True, round=self.service.round, source=source,
                          **extra)

    def _order(self) -> list:
        with self.service.jobs.mutex:
            return list(self.service.jobs.queue)

    # Queue

    def test_priority_takes_the_queued_ones_of_its_source_along(self):
        a1, b0 = self._job("a"), self._job("b")
        bv = self._job("b", "Claude asks.", priority=True)
        for x in (a1, b0, bv):
            self.service.jobs.put(x)
        # The question never before the answer of its session, both before the foreign one
        self.assertEqual(self._order(), [b0, bv, a1])

    def test_continuation_before_newer_jobs_of_its_source(self):
        a = self._job("a")
        self.service.jobs.put(a)
        self.assertIs(self.service.jobs.get_nowait(), a)
        a2, bv = self._job("a"), self._job("b", "Claude asks.", priority=True)
        self.service.jobs.put(a2)
        self.service.jobs.put(bv)
        rest = self._job("a", continuation=True, plan=[(self.S2, False)], number=a.number)
        self.service.jobs.put(rest)
        self.assertEqual(self._order(), [bv, rest, a2])

    def test_priority_without_source_takes_nothing_along(self):
        x, y = self._job(""), self._job("")
        self.service.jobs.put(x)
        self.service.jobs.put(y)
        v = self._job("", "Announcement.", priority=True)
        self.service.jobs.put(v)
        self.assertEqual(self._order(), [v, x, y])

    def test_stop_per_source_hits_a_queued_continuation(self):
        rest = self._job("a", continuation=True, plan=[(self.S2, False)])
        self.service.jobs.put(rest)
        self.service._stop("a")
        self.assertFalse(self.service._take(self.service.jobs.get_nowait()))
        self.assertTrue(rest.done.is_set())

    def test_dropped_continuation_reports_aborted_in_the_shared_result(self):
        a = self._job("a")
        a.result.clear()
        a.result.update({"aborted": False, "audio_s": 3.0, "paused": True})
        rest = self._job("a", continuation=True, plan=[(self.S2, False)], done=a.done,
                         result=a.result, received=a.received)
        self.service._stop("a")
        with self.assertLogs("speech_service", "INFO") as log:
            self.assertFalse(self.service._take(rest))
        self.assertTrue(a.result["aborted"])
        self.assertTrue(a.done.is_set())
        self.assertIn("Continuation dropped", "\n".join(log.output))

    def test_protocol_takes_priority_only_as_a_boolean(self):
        reply = self.service._handle({"cmd": "speak", "text": "Hello.", "priority": "yes"})
        self.assertFalse(reply["ok"])
        self.assertIn("priority", reply["error"])

    def test_announcement_before_the_first_sentence_of_the_continuation(self):
        rest = self._job("a", announce="From A.", continuation=True,
                         plan=[(self.S2, False), (self.S3, True)])
        self.assertEqual(self.s.plan_with_announcement(rest, "b")[0],
                         (f"From A. {self.S2}", False))
        self.assertEqual(self.s.plan_with_announcement(rest, "a"), rest.plan)
        long = "x" * self.s.qwen.MAX_CHARS
        rest.plan = [(long, True)]
        self.assertEqual(self.s.plan_with_announcement(rest, "b"),
                         [("From A.", False), (long, True)])

    # Pausing

    def _output(self, job, player, while_computing=None):
        """Output job in a thread; while_computing runs while the n-th sentence is computed."""
        self.service.player = player
        # As in the service over the queue, which assigns the arrival number
        self.service.jobs.put(job)
        self.assertIs(self.service.jobs.get_nowait(), job)
        calls = []

        def compute(*_, **__):
            calls.append(1)
            if while_computing:
                while_computing(len(calls))
            return self.np.ones(2400, self.np.float32)

        patch = unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", side_effect=compute)
        patch.start()
        self.addCleanup(patch.stop)
        worker = threading.Thread(target=self.service._output,
                                  args=(None, job, None, "", None), daemon=True)
        worker.start()
        return worker

    def test_while_draining_the_unstarted_rest_goes_back(self):
        # Fast device: everything computed, the player still plays the first sentence
        a, player = self._job("a", announce="From A."), BufferPlayer()
        worker = self._output(a, player)
        self.assertTrue(_wait_until(lambda: player.stream is not None))
        player.play_some()
        b = self._job("b", "Claude asks.", priority=True)
        self.service.jobs.put(b)
        self.assertTrue(_wait_until(lambda: a.paused))
        self.assertEqual(len(player.audio_buffer), 1)  # the started first sentence stays
        player.finish()
        worker.join(timeout=5)
        b_, rest = self._order()
        self.assertIs(b_, b)
        self.assertEqual([e[:2] for e in rest.plan], [(self.S2, False), (self.S3, True)])
        # The audio taken back goes along, the continuation does not compute it anew
        self.assertTrue(all(len(e) == 3 for e in rest.plan))
        self.assertTrue(rest.continuation)
        self.assertIs(rest.done, a.done)
        self.assertIs(rest.result, a.result)
        self.assertEqual(rest.number, a.number)
        self.assertTrue(a.result["paused"])
        self.assertFalse(a.result["aborted"])
        # For "Replay" only what the speaker got
        self.assertEqual((self.dir / "last.pcm").stat().st_size, a.result["audio_s"] *
                         self.s.qwen.SAMPLE_RATE * 2)

    def test_before_the_next_sentence_on_a_slow_device(self):
        # Slow device (M1, Arc A310): the player plays as soon as something is there, the
        # service still computes; the announcement comes while the first sentence is computed
        a, player = self._job("a"), BufferPlayer(starts_at_once=True)
        b = self._job("b", "Claude asks.", priority=True)
        worker = self._output(a, player,
                              lambda n: n == 1 and self.service.jobs.put(b))
        self.assertTrue(_wait_until(lambda: a.paused))
        player.finish()
        worker.join(timeout=5)
        self.assertEqual(self._order()[1].plan, [(self.S2, False), (self.S3, True)])
        self.assertEqual(self.service.jobs.qsize(), 2)  # only one pause per part

    def test_continuation_plays_the_audio_taken_back_without_computing_anew(self):
        sound = self.np.ones(4800, self.np.float32)
        rest = self._job("a", announce="From A.", continuation=True,
                         plan=[(self.S2, False, sound), (self.S3, True)])
        player = BufferPlayer()
        rest.plan = self.s.plan_with_announcement(rest, "b")
        # The announcement cannot go into a finished audio, it becomes a chunk of its own
        self.assertEqual(rest.plan[0], ("From A.", False))
        computed = []
        worker = self._output(rest, player, computed.append)
        self.assertTrue(_wait_until(lambda: len(player.audio_buffer) == 3))
        self.assertIs(player.audio_buffer[1], sound)
        player.finish()
        worker.join(timeout=5)
        self.assertEqual(len(computed), 2)  # announcement and third sentence, not the second

    def _without_pause(self, a, b):
        player = BufferPlayer(starts_at_once=True)
        worker = self._output(a, player, lambda n: n == 1 and self.service.jobs.put(b))
        finished = _wait_until(lambda: a.paused or len(player.audio_buffer) == 3)
        time.sleep(0.3)  # one round of _drain
        # First: whoever pauses never enqueues the third chunk
        self.assertFalse(a.paused)
        self.assertTrue(finished)
        player.finish()
        worker.join(timeout=5)
        self.assertFalse(a.paused)
        self.assertEqual(self._order(), [b])

    def test_no_pause_for_priority_of_the_same_source(self):
        self._without_pause(self._job("a"), self._job("a", "Question.", priority=True))

    def test_no_pause_for_a_stopped_priority(self):
        b = self._job("b", "Question.", priority=True)
        b.abort.set()
        self._without_pause(self._job("a"), b)

    def test_no_pause_of_a_running_announcement(self):
        self._without_pause(self._job("a", priority=True),
                            self._job("b", "Question.", priority=True))

    def test_speaker_sets_done_only_after_the_continuation(self):
        # Over _speaker with fakes instead of MLX: A pauses, B speaks, then the rest of A with
        # announcement, because B spoke last; whoever waits for A with --wait returns only then
        import types

        def module(name, **content):
            m = types.ModuleType(name)
            m.__dict__.update(content)
            return m

        class Player(BufferPlayer):
            # A class, not a factory: the service makes a subclass of it (with_volume)
            def __init__(self, **_):
                super().__init__()

        silence = self.np.zeros(10, self.np.float32)
        fakes = {
            "mlx_audio": module("mlx_audio"), "mlx_audio.tts": module("mlx_audio.tts"),
            "mlx_audio.tts.audio_player": module("mlx_audio.tts.audio_player",
                                                 AudioPlayer=Player),
            "mlx_audio.tts.utils": module("mlx_audio.tts.utils", load_model=lambda _: object()),
            "mlx_audio.utils": module("mlx_audio.utils", load_audio=lambda *_, **__: silence),
            "breath": module("breath", attenuate=None, load=lambda: None)}
        a = self._job("a", announce="From A.")
        b = self._job("b", "Claude asks.", announce="From B.", priority=True)
        spoken = []

        def speak(_model, job, *_):
            spoken.append((job.text if job.plan is None else job.plan, a.done.is_set()))
            if job is a:
                self.service.jobs.put(b)
                rest = self._job("a", announce="From A.", continuation=True,
                                 plan=[(self.S3, True)], done=a.done,
                                 result=a.result, number=a.number, received=a.received)
                self.service.jobs.put(rest)
                a.paused = True
            job.result.update({"aborted": False, "audio_s": 1.0})

        self.service.jobs.put(a)
        with unittest.mock.patch.dict(sys.modules, fakes), \
                unittest.mock.patch.object(self.service, "_speak", speak):
            worker = threading.Thread(target=self.service._speaker, daemon=True)
            worker.start()
            self.assertTrue(a.done.wait(5))
            self.service.end.set()
            worker.join(timeout=5)
        self.assertEqual(spoken, [
            (a.text, False), ("From B. Claude asks.", False),
            ([(f"From A. {self.S3}", True)], False)])


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class LetFinish(unittest.TestCase):
    """"Let answers finish": without the switch file a running answer finishes, the priority job
    follows directly after it and before queued foreign answers. The file works while the service
    runs, in both directions."""

    S1, S2, S3 = Priority.S1, Priority.S2, Priority.S3

    setUp = Priority.setUp
    tearDown = Priority.tearDown
    _job = Priority._job
    _order = Priority._order
    _output = Priority._output
    _without_pause = Priority._without_pause

    def test_default_does_not_pause_before_the_next_sentence(self):
        self.switch.unlink()
        self._without_pause(self._job("a"), self._job("b", "Question.", priority=True))

    def test_default_does_not_pause_while_draining_and_the_priority_follows_first(self):
        self.switch.unlink()
        a, player = self._job("a"), BufferPlayer()
        worker = self._output(a, player)
        self.assertTrue(_wait_until(lambda: player.stream is not None))
        player.play_some()
        c, b = self._job("c"), self._job("b", "Claude asks.", priority=True)
        self.service.jobs.put(c)
        self.service.jobs.put(b)
        time.sleep(3 * self.s.DRAIN_ROUND)
        self.assertFalse(a.paused)
        self.assertEqual(len(player.audio_buffer), 3)  # nothing taken back
        player.finish()
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertFalse(a.result["aborted"])
        self.assertEqual(self._order(), [b, c])

    def test_switching_off_pauses_while_the_priority_already_waits(self):
        self.switch.unlink()
        a, player = self._job("a"), BufferPlayer()
        worker = self._output(a, player)
        self.assertTrue(_wait_until(lambda: player.stream is not None))
        player.play_some()
        self.service.jobs.put(self._job("b", "Claude asks.", priority=True))
        time.sleep(3 * self.s.DRAIN_ROUND)
        self.assertFalse(a.paused)
        let_finish_off(self.dir)
        self.assertTrue(_wait_until(lambda: a.paused))
        player.finish()
        worker.join(timeout=5)

    def test_switching_on_prevents_the_next_pause(self):
        # setUp has set the switch to off; the change comes while sentence one is computed
        a, player = self._job("a"), BufferPlayer(starts_at_once=True)
        b = self._job("b", "Claude asks.", priority=True)

        def while_computing(n):
            if n == 1:
                self.switch.unlink()
                self.service.jobs.put(b)

        worker = self._output(a, player, while_computing)
        _wait_until(lambda: a.paused or len(player.audio_buffer) == 3)
        time.sleep(2 * self.s.DRAIN_ROUND)
        self.assertFalse(a.paused)
        player.finish()
        worker.join(timeout=5)
        self.assertEqual(self._order(), [b])

    def test_stop_without_own_jobs_ends_the_running_answer(self):
        # The way out when a long answer holds up the question: stop hits what is sounding
        self.switch.unlink()
        a, player = self._job("a"), BufferPlayer()
        self.service.current = a
        worker = self._output(a, player)
        self.assertTrue(_wait_until(lambda: player.stream is not None))
        b = self._job("b", "Claude asks.", priority=True)
        self.service.jobs.put(b)
        self.assertEqual(self.service._stop("d", True), "current")
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertTrue(a.abort.is_set())
        self.assertEqual(self._order(), [b])
        self.assertTrue(self.service._take(self.service.jobs.get_nowait()))

    def test_status_names_the_switch(self):
        self.assertIs(self.service._handle({"cmd": "status"})["let_finish"], False)
        self.switch.unlink()
        self.assertIs(self.service._handle({"cmd": "status"})["let_finish"], True)

    def test_locked_directory_counts_as_on_and_raises_nothing(self):
        # As root (Docker) chmod locks nothing, therefore only counts that no exception comes
        self.dir.chmod(0)
        try:
            let_finish = self.s._let_finish()
        finally:
            self.dir.chmod(0o700)
        if os.geteuid():
            self.assertTrue(let_finish)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class Supersede(unittest.TestCase):
    """A job with supersede (stop, question, approval, abort of a session) ends the older
    priority jobs of the same source: they are done. Ordinary answers, foreign sources,
    delivered and younger jobs stay."""

    T = 1_797_500_000_000  # epoch ms, start of a hook

    def setUp(self):
        import numpy as np
        import speech_service
        self.np = np
        self.s = speech_service
        self.service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        self.dir = Path(tempfile.mkdtemp(prefix="supersede"))
        let_finish_off(self.dir)
        patch = unittest.mock.patch.object(speech_service, "LAST_PCM", self.dir / "last.pcm")
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def _job(self, source: str = "a", moment: int = 0, priority: bool = False, **extra):
        """Job that came into being at the time T + moment (ms)."""
        return self.s.Job(text=extra.pop("text", "Claude asks which color it should be."),
                          voice="narrator", tempo=1.0, keep_breath=True,
                          round=self.service.round, source=source, priority=priority,
                          received_ms=self.T + 60_000, supersede_ms=self.T + moment, **extra)

    def _order(self) -> list:
        with self.service.jobs.mutex:
            return list(self.service.jobs.queue)

    def _end_lines(self, log) -> list[dict]:
        return [json.loads(z.split("Job: ", 1)[1]) for z in log.output
                if "Job: " in z]

    def test_hits_queued_fetched_and_running_priority_jobs_of_the_same_source(self):
        question = self._job(priority=True)
        answer = self._job(moment=1)  # ordinary, stays (decided in Stimmwerk v0.7.0)
        foreign = self._job("b", moment=2, priority=True)
        for x in (answer, question, foreign):
            self.service.jobs.put(x)
        # Ordinary, but pulled to level PRIORITY by the priority job of its source: does not count
        self.assertEqual(answer.level, self.s.PRIORITY)
        fetched = self.service.in_progress = self._job(moment=3, priority=True)
        running = self.service.current = self._job(moment=4, priority=True)
        player = self.service.player = BufferPlayer()
        player.queue_audio(self.np.ones(10, self.np.float32))
        player.start_stream()
        with self.assertLogs("speech_service", "INFO") as log:
            self.service._supersede(self._job(moment=10))
        for x in (question, fetched, running):
            self.assertTrue(x.superseded and x.over(self.service.round))
        for x in (answer, foreign):
            self.assertFalse(x.superseded or x.over(self.service.round))
        self.assertEqual(player.buffered_samples(), 0)  # the running one is silent
        self.assertIn("3 job(s)", "\n".join(log.output))

    def test_no_flush_without_own_running_job(self):
        # Another session is playing right now: its audio stays, even if queued ones are superseded
        self.service.jobs.put(self._job(priority=True))
        self.service.current = self._job("b", priority=True)
        player = self.service.player = BufferPlayer()
        player.queue_audio(self.np.ones(10, self.np.float32))
        self.service._supersede(self._job(moment=10))
        self.assertEqual(player.buffered_samples(), 10)

    def test_younger_and_delivered_stay(self):
        younger = self._job(moment=20, priority=True)
        self.service.jobs.put(younger)
        delivered = self.service.current = self._job(target=unittest.mock.Mock())
        self.service._supersede(self._job(moment=10))
        self.assertFalse(younger.over(self.service.round))
        self.assertFalse(delivered.over(self.service.round))
        delivered.target.shutdown.assert_not_called()

    def test_older_one_arriving_later_ends_at_the_take(self):
        # Two approvals of the same session overtook each other on the way
        self.service._supersede(self._job(moment=10))
        older = self._job(moment=5, priority=True)
        younger = self._job(moment=15, priority=True)
        ordinary = self._job(moment=5)
        with self.assertLogs("speech_service", "INFO") as log:
            self.assertFalse(self.service._take(older))
        self.assertTrue(older.done.is_set())
        self.assertEqual([z["reason"] for z in self._end_lines(log)], ["superseded"])
        self.assertTrue(self.service._take(younger))
        self.assertTrue(self.service._take(ordinary))
        # The boundary never goes back
        self.service._supersede(self._job(moment=1))
        self.assertEqual(self.service._superseded["a"], self.T + 10)

    def test_approval_of_a_subagent_stays_at_the_stop_of_the_main_thread(self):
        # The subagent is still waiting, even when Claude itself is done
        question = self._job(priority=True)
        queued = self._job(priority=True, subagent=True)
        for x in (question, queued):
            self.service.jobs.put(x)
        running = self.service.current = self._job(priority=True, subagent=True)
        player = self.service.player = BufferPlayer()
        player.queue_audio(self.np.ones(10, self.np.float32))
        self.service._supersede(self._job(moment=10))
        self.assertTrue(question.superseded)
        for x in (queued, running):
            self.assertFalse(x.superseded or x.over(self.service.round))
        self.assertEqual(player.buffered_samples(), 10)
        # Also at the take, if the stop has overtaken it
        self.assertTrue(self.service._take(self._job(moment=5, priority=True,
                                                     subagent=True)))
        # A younger approval from a subagent still supersedes it
        self.service.current = running
        self.service._supersede(self._job(moment=20, subagent=True))
        self.assertTrue(queued.superseded and running.superseded)
        self.assertEqual(player.buffered_samples(), 0)
        self.assertFalse(self.service._take(self._job(moment=15, priority=True,
                                                      subagent=True)))

    def test_paused_approval_stays_marked(self):
        question = self.service.current = self._job(subagent=True)
        self.service.player = BufferPlayer()
        self.service.jobs.put(self._job("b", priority=True))
        self.assertTrue(self.service._pause(question, [("Rest.", True, None)], []))
        self.assertTrue(question.rest.subagent)

    def test_gap_between_fetching_and_in_progress(self):
        question = self._job(priority=True)
        self.service.jobs.put(question)
        self.assertIs(self.service.jobs.get_nowait(), question)  # in no list
        self.service._supersede(self._job(moment=10))
        self.assertFalse(question.over(self.service.round))
        self.assertFalse(self.service._take(question))
        self.assertTrue(question.superseded)

    def test_continuation_shares_the_abort(self):
        question = self._job(priority=True)
        rest = self._job(priority=True, continuation=True, plan=[("Sentence.", True)],
                         abort=question.abort, done=question.done,
                         result=question.result)
        self.service.jobs.put(rest)
        self.service._supersede(self._job(moment=10))
        self.assertTrue(question.over(self.service.round) and rest.over(self.service.round))
        with self.assertLogs("speech_service", "INFO") as log:
            self.assertFalse(self.service._take(self.service.jobs.get_nowait()))
        line, = self._end_lines(log)
        self.assertEqual((line["reason"], line.get("continuation")), ("superseded", True))
        self.assertTrue(question.result["aborted"])

    def test_created_ms(self):
        a = self.s.Job(text="x", voice="narrator", tempo=1.0, keep_breath=True, round=0,
                       received_ms=self.T)
        self.assertEqual(a.created_ms, self.T)
        a.chain_call_ms = self.T - 5
        self.assertEqual(a.created_ms, self.T - 5)
        a.supersede_ms = self.T - 9
        self.assertEqual(a.created_ms, self.T - 9)
        a.supersede_ms = self.T + 9  # never after the receipt
        self.assertEqual(a.created_ms, self.T)

    def test_protocol_and_received(self):
        voice = self.s.qwen.DEFAULT_VOICE
        for value in ("1", True, -1, 1.5):
            reply = self.service._handle({"cmd": "speak", "text": "Hello.", "source": "a",
                                          "voice": voice, "supersede": value})
            self.assertFalse(reply["ok"], value)
        self.assertEqual(self.service.jobs.qsize(), 0)
        question = self._job(priority=True)
        self.service.jobs.put(question)
        with self.assertLogs("speech_service", "INFO") as log:
            reply = self.service._handle({"cmd": "speak", "text": "Done.", "source": "a",
                                          "voice": voice, "supersede": self.T + 10})
        self.assertTrue(reply["ok"])
        self.assertTrue(question.superseded)
        received = json.loads(next(z for z in log.output if "Received: " in z)
                              .split("Received: ", 1)[1])
        self.assertTrue(received["supersede"])
        # Without a source supersede does not act: there would be nothing it belongs to
        other = self._job("", priority=True)
        self.service.jobs.put(other)
        self.service._handle({"cmd": "speak", "text": "Done.", "voice": voice,
                              "supersede": self.T + 10})
        self.assertFalse(other.superseded)
        self.assertNotIn("", self.service._superseded)

    def test_while_a_priority_job_drains(self):
        # A priority job drains without checkpoints (wait_for_drain); flush ends the waiting
        question = self._job(priority=True,
                             text="Claude asks which color it should be. First, red.")
        player = self.service.player = BufferPlayer()
        self.service.jobs.put(question)
        self.assertIs(self.service.jobs.get_nowait(), question)
        self.service.current = question
        patch = unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                           return_value=self.np.ones(2400, self.np.float32))
        patch.start()
        self.addCleanup(patch.stop)
        with self.assertLogs("speech_service", "INFO") as log:
            worker = threading.Thread(target=self.service._output,
                                      args=(None, question, None, "", None), daemon=True)
            worker.start()
            self.assertTrue(_wait_until(lambda: player.stream is not None))
            self.service._supersede(self._job(moment=10))
            worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        line, = self._end_lines(log)
        self.assertEqual(line["reason"], "superseded")
        self.assertTrue(question.result["aborted"])
        self.assertEqual(player.buffered_samples(), 0)

    def test_played_to_the_end_stays_done(self):
        question = self._job(priority=True)
        question.superseded = True
        with self.assertLogs("speech_service", "INFO") as log:
            self.service._end(question, "done")
        self.assertEqual(self._end_lines(log)[0]["reason"], "done")

    def _interim(self, source: str = "a", moment: int = 0, **extra):
        return self.s.Job(text="I am taking a look.", voice="narrator", tempo=1.0,
                          keep_breath=True, round=self.service.round, source=source,
                          received_ms=self.T + 60_000, interim_ms=self.T + moment, **extra)

    def test_interim_dropped_when_the_session_has_moved_on(self):
        waiting, foreign = self._interim(), self._interim("b")
        for x in (waiting, foreign):
            self.service.jobs.put(x)
        # Taken, but still without audio: it is dropped too
        computing = self.service.current = self._interim(moment=1)
        self.service._supersede(self._job(moment=10))
        for x in (waiting, computing):
            self.assertTrue(x.superseded and x.over(self.service.round))
        self.assertFalse(foreign.over(self.service.round))
        # One that the stop has overtaken ends at the take
        late = self._interim(moment=5)
        with self.assertLogs("speech_service", "INFO") as log:
            self.assertFalse(self.service._take(late))
        self.assertEqual(self._end_lines(log)[0]["reason"], "superseded")

    def test_sounding_interim_plays_to_the_end(self):
        sounding = self.service.current = self._interim()
        sounding.times["enqueued"] = time.monotonic()
        player = self.service.player = BufferPlayer()
        player.queue_audio(self.np.ones(10, self.np.float32))
        self.service._supersede(self._job(moment=10))
        self.assertFalse(sounding.over(self.service.round))
        self.assertEqual(player.buffered_samples(), 10)

    def test_younger_interim_replaces_only_interim_sentences(self):
        old, question, answer = (self._interim(), self._job(priority=True),
                                 self._job(moment=1))
        for x in (old, question, answer):
            self.service.jobs.put(x)
        self.service._supersede(self._interim(moment=10))
        self.assertTrue(old.over(self.service.round))
        for x in (question, answer):
            self.assertFalse(x.over(self.service.round))
        self.assertTrue(self.service._take(question))  # no boundary for later questions

    def test_interim_expires(self):
        for age, taken in ((1, True), (self.s.INTERIM_MAX + 1, False)):
            with self.subTest(age=age), \
                    unittest.mock.patch.object(self.s, "_ms_epoch",
                                               return_value=self.T + age * 1000), \
                    self.assertLogs("speech_service", "INFO") as log:
                self.s.log.info("so that assertLogs has something without an end line too")
                self.assertEqual(self.service._take(self._interim()), taken)
                self.assertEqual([z["reason"] for z in self._end_lines(log)],
                                 [] if taken else ["expired"])
        # The same while waiting for the player of another computer
        self.service.device_lock = unittest.mock.Mock()
        self.service.device_lock.take.return_value = (False, "")
        sentence = self._interim()  # T is long ago
        self.assertFalse(self.service._lock_take(sentence))
        self.assertTrue(sentence.abort.is_set())

    def test_interim_in_the_protocol(self):
        request = {"cmd": "speak", "text": "I am taking a look.", "source": "a",
                   "voice": self.s.qwen.DEFAULT_VOICE}
        for value in ("1", True, -1):
            self.assertFalse(self.service._handle({**request, "interim": value})["ok"], value)
        with self.assertLogs("speech_service", "INFO") as log:
            self.assertTrue(self.service._handle({**request, "interim": self.T})["ok"])
        self.assertIn('"interim": true', "\n".join(log.output))
        self.service._handle({**request, "source": "", "interim": self.T})
        self.assertEqual([(a.interim_ms, a.level_match) for a in self._order()],
                         [(self.T, True), (0, False)])

    def test_delivered_interim_is_only_level_matched(self):
        # Whether it still applies is decided by the hook script; the service does not supersede it
        jobs = []
        with unittest.mock.patch.object(self.service, "_deliver",
                                        side_effect=lambda a, conn: jobs.append(a)):
            self.service._handle({"cmd": "speak", "text": "I am taking a look.", "source": "a",
                                  "voice": self.s.qwen.DEFAULT_VOICE, "deliver": True,
                                  "interim": self.T}, unittest.mock.Mock())
        self.assertEqual([(a.interim_ms, a.level_match) for a in jobs], [(0, True)])

    def test_moment_from_the_environment_only_with_deliver(self):
        def request(*args, value="1797000000000"):
            with unittest.mock.patch.object(self.s, "service_start", return_value=True), \
                    unittest.mock.patch.object(self.s, "note_foreign_job",
                                               return_value=""), \
                    unittest.mock.patch.object(self.s, "receive", return_value=0) as deliver, \
                    unittest.mock.patch.object(self.s, "send",
                                               return_value={"ok": True}) as play, \
                    unittest.mock.patch.dict(os.environ, {self.s.INTERIM_VARIABLE: value}), \
                    unittest.mock.patch.object(sys, "argv", ["speech_service.py", *args,
                                                             "I am taking a look."]):
                self.s.main()
            return (deliver if deliver.called else play).call_args.args[0]

        self.assertEqual(request("--source", "a", "--deliver")["interim"], 1797000000000)
        self.assertNotIn("interim", request("--source", "a"))
        self.assertNotIn("interim", request("--source", "a", "--deliver", value="tomorrow"))


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class Result(unittest.TestCase):
    """--until-result: a job ends as soon as the result of its tool call stands in the transcript,
    and only then. In the counter-checks it sounds on: an open question must never fall silent."""

    ID = "toolu_01Question"

    _end_lines = Supersede._end_lines

    def setUp(self):
        import numpy as np
        import speech_service
        self.np = np
        self.s = speech_service
        self.service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        self.service.state = "ready"
        self.dir = Path(tempfile.mkdtemp(prefix="result"))
        let_finish_off(self.dir)
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.addCleanup(self.service.end.set)
        self.file = self.dir / "session.jsonl"
        self._write(self._entry("assistant", {"type": "tool_use", "id": self.ID,
                                              "name": "AskUserQuestion", "input": {}}))
        for name, value in (("LAST_PCM", self.dir / "last.pcm"), ("RESULT_TICK", 0.01)):
            patch = unittest.mock.patch.object(speech_service, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    @staticmethod
    def _entry(kind: str, *blocks: dict) -> str:
        return json.dumps({"type": kind, "message": {"content": list(blocks)}},
                          ensure_ascii=False) + "\n"

    def _result(self, ident: str = ID, **extra) -> str:
        return self._entry("user", {"type": "tool_result", "tool_use_id": ident,
                                    "content": "Blue", **extra})

    def _write(self, text: str) -> None:
        with open(self.file, "a", encoding="utf-8") as file:
            file.write(text)

    def _job(self, source: str = "a", **extra):
        return self.s.Job(text="Claude asks which color it should be. First, red.",
                          voice="narrator", tempo=1.0, keep_breath=True,
                          round=self.service.round, source=source, priority=True, **extra)

    def _watch(self, job, success_only: bool = False) -> threading.Thread:
        worker = threading.Thread(target=self.service._result_await, daemon=True,
                                  args=(job, self.s.ResultReader(str(self.file), self.ID),
                                        success_only))
        worker.start()
        return worker

    def _sounds_on(self, job, worker, alive: bool = True) -> None:
        time.sleep(0.1)  # ten rounds
        self.assertFalse(job.over(self.service.round) or job.settled)
        self.assertEqual(worker.is_alive(), alive)

    def test_queued_job_is_dropped_only_itself(self):
        question, second, answer = self._job(), self._job(), self._job()
        answer.priority = False
        for x in (question, second, answer):
            self.service.jobs.put(x)
        foreign = self.service.current = self._job("b")
        player = self.service.player = BufferPlayer()
        player.queue_audio(self.np.ones(10, self.np.float32))
        worker = self._watch(question)
        self._sounds_on(question, worker)
        self._write(self._result())
        self.assertTrue(_wait_until(question.abort.is_set))
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        for x in (second, answer, foreign):
            self.assertFalse(x.over(self.service.round) or x.settled)
        self.assertEqual(player.buffered_samples(), 10)  # the foreign announcement sounds on
        with self.assertLogs("speech_service", "INFO") as log:
            self.assertFalse(self.service._take(question))
        line, = self._end_lines(log)
        self.assertEqual((line["reason"], line["settled"]), ("superseded", True))
        self.assertGreaterEqual(line["result_ms"], 0)

    def test_sounding_job_falls_silent(self):
        question = self.service.current = self._job()
        player = self.service.player = BufferPlayer()
        patch = unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                           return_value=self.np.ones(2400, self.np.float32))
        patch.start()
        self.addCleanup(patch.stop)
        with self.assertLogs("speech_service", "INFO") as log:
            player_thread = threading.Thread(target=self.service._output,
                                             args=(None, question, None, "", None), daemon=True)
            player_thread.start()
            self.assertTrue(_wait_until(lambda: player.stream is not None))
            self._watch(question)
            self._write(self._result())
            player_thread.join(timeout=5)
        self.assertFalse(player_thread.is_alive())
        self.assertEqual(player.buffered_samples(), 0)
        line, = self._end_lines(log)
        self.assertEqual((line["reason"], line.get("settled")), ("superseded", True))

    def test_fetched_job_ends_at_the_take(self):
        question = self._job()  # in no list, as between get and in_progress
        self._write(self._result())
        self._watch(question).join(timeout=5)
        self.assertFalse(self.service._take(question))
        self.assertTrue(question.done.is_set())

    def test_continuation_after_the_microphone_pause_falls_silent_too(self):
        question = self._job()
        rest = self._job(continuation=True, plan=[("Sentence.", True)], abort=question.abort,
                         done=question.done, result=question.result,
                         settled=question.settled)
        self.service.current = rest
        player = self.service.player = BufferPlayer()
        player.queue_audio(self.np.ones(10, self.np.float32))
        self._write(self._result())
        self._watch(question).join(timeout=5)
        self.assertEqual(player.buffered_samples(), 0)
        with self.assertLogs("speech_service", "INFO") as log:
            self.service._end(rest, "aborted")
        line, = self._end_lines(log)
        self.assertEqual((line["reason"], line["settled"], line["continuation"]),
                         ("superseded", True, True))

    def test_paused_job_passes_settled_on(self):
        # _pause creates the continuation itself; it must carry the same list
        question = self.service.current = self._job()
        question.priority = False
        self.service.player = BufferPlayer()
        self.service.jobs.put(self._job("b"))
        self.assertTrue(self.service._pause(question, [("Rest.", True, None)], []))
        self.assertIs(question.rest.settled, question.settled)

    def test_other_result_and_mere_mention_end_nothing(self):
        question = self._job()
        worker = self._watch(question)
        self._write(self._result("toolu_02Other"))
        self._write(self._result("toolu_02Other", content=f"names {self.ID}"))
        self._write(self._entry("user", {"type": "text", "text": self.ID}))
        self._write(self._entry("assistant", {"type": "tool_result",
                                              "tool_use_id": self.ID}))
        self._write(f"{self.ID} no JSON\n[\"{self.ID}\"]\n")
        self._sounds_on(question, worker)
        self._write(self._result())
        self.assertTrue(_wait_until(question.abort.is_set))

    def test_error_counts_except_with_success_only(self):
        # Plan in T3 Code: the call ends at once with an error, nothing is decided yet
        plan, question = self._job(), self._job()
        self._write(self._result(is_error=True))
        worker = self._watch(plan, success_only=True)
        self._sounds_on(plan, worker, alive=False)
        self._watch(question).join(timeout=5)  # question aborted with Esc
        self.assertTrue(question.settled)

    def test_unreadable_file_ends_only_the_watching(self):
        self.file.unlink()
        question = self._job()
        with self.assertLogs("speech_service", "ERROR") as log:
            self._sounds_on(question, self._watch(question), alive=False)
        self.assertNotIn(str(self.dir), "\n".join(log.output))

    def test_started_line_and_rewritten_file(self):
        reader = self.s.ResultReader(str(self.file), self.ID)
        self.assertEqual(reader.read(), "")
        line = self._result(content="Size “M”")
        self._write(line[:40])
        self.assertEqual(reader.read(), "")
        self._write(line[40:-1])
        self.assertEqual(reader.read(), "")  # not finished yet without the line end
        self._write("\n")
        self.assertEqual(reader.read(), "success")
        self.file.write_text(self._result(is_error=True), encoding="utf-8")
        self.assertEqual(reader.read(), "error")

    def test_window_at_the_end_of_large_files(self):
        with unittest.mock.patch.object(self.s, "RESULT_WINDOW", 400):
            self._write(self._entry("user", {"type": "text", "text": "é" * 1000}))
            self._write(self._result())
            self.assertEqual(self.s.ResultReader(str(self.file), self.ID).read(), "success")

    def test_worker_ends_with_job_service_and_load_error(self):
        done, end, error = self._job(), self._job(), self._job()
        worker = self._watch(done)
        done.done.set()
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        worker = self._watch(error)
        self.service.state = "error"
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.service.state = "ready"
        worker = self._watch(end)
        self.service.end.set()
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        for x in (done, end, error):
            self.assertFalse(x.settled)

    def test_id_supplied_later(self):
        # --id-from: the announcement already sounds, the ID comes later. An unusable one does not
        # count, and neither does a result without it
        ident = self.dir / "ident"
        question = self._job()
        self._write(self._result())
        worker = threading.Thread(target=self.service._result_await, daemon=True,
                                  args=(question, self.s.ResultReader(str(self.file), ""), False,
                                        str(ident)))
        worker.start()
        self._sounds_on(question, worker)
        for wrong in ("", "--stop\n", f"{self.ID} {self.ID}", "x" * 250):
            ident.write_text(wrong, encoding="utf-8")
            self._sounds_on(question, worker)
        ident.write_text(self.ID + "\n", encoding="utf-8")
        self.assertTrue(_wait_until(question.abort.is_set))
        self.assertTrue(question.settled)

    def test_request_with_an_id_supplied_later(self):
        ident = self.dir / "ident"
        with self.assertLogs("speech_service", "INFO") as log:
            self.assertTrue(self.service._handle({
                "cmd": "speak", "text": "Claude is waiting.", "source": "a",
                "voice": self.s.qwen.DEFAULT_VOICE, "result_file": str(self.file),
                "id_file": str(ident)})["ok"])
        self.assertIn('"watched": true', "\n".join(log.output))
        job = self.service.jobs.get_nowait()
        self._write(self._result())
        ident.write_text(self.ID, encoding="utf-8")
        self.assertTrue(_wait_until(job.abort.is_set))

    def test_request_starts_the_watching(self):
        request = {"cmd": "speak", "text": "Claude asks.", "source": "a",
                   "voice": self.s.qwen.DEFAULT_VOICE, "result_file": str(self.file),
                   "result_id": self.ID}
        with self.assertLogs("speech_service", "INFO") as log:
            self.assertTrue(self.service._handle(request)["ok"])
            without = {k: w for k, w in request.items() if k != "result_id"}
            self.assertTrue(self.service._handle(without)["ok"])
        lines = [json.loads(z.split("Received: ", 1)[1]) for z in log.output
                 if "Received: " in z]
        self.assertEqual([z.get("watched") for z in lines], [True, None])
        with_id, without = (self.service.jobs.get_nowait() for _ in range(2))
        self._write(self._result())
        self.assertTrue(_wait_until(with_id.abort.is_set))
        self.assertFalse(without.over(self.service.round))
        for field, value in (("result_id", 1), ("result_file", True), ("success_only", "no"),
                             ("result_from", "1"), ("result_from", -1), ("id_file", 1)):
            self.assertFalse(self.service._handle({**request, field: value})["ok"], field)

    def test_call_sends_the_fields_only_together(self):
        def request(*args):
            with unittest.mock.patch.object(self.s, "service_start", return_value=True), \
                    unittest.mock.patch.object(self.s, "send",
                                               return_value={"ok": True}) as play, \
                    unittest.mock.patch.object(sys, "argv", ["speech_service.py", *args,
                                                             "Question."]):
                self.s.main()
            return play.call_args.args[0]

        full = request("--until-result", self.ID, "--transcript", str(self.file), "--success-only")
        self.assertEqual((full["result_id"], full["result_file"], full["success_only"]),
                         (self.ID, str(self.file), True))
        self.assertEqual(full["result_from"], 0)
        pair = ("--until-result", self.ID, "--transcript", str(self.file))
        self.assertEqual(request(*pair, "--result-from", "1700000000000")["result_from"],
                         1700000000000)
        self.assertNotIn("result_id", request())
        out = ("--id-from", str(self.dir / "ident"))
        later = request(*out, *pair[2:])
        self.assertEqual((later["id_file"], later["result_file"]),
                         (out[1], str(self.file)))
        self.assertNotIn("result_id", later)
        # Incomplete or without effect: an error instead of an announcement that silently sounds on
        for wrong in (pair[:2], pair[2:], ("--success-only",), ("--result-from", "5"),
                      (*pair, "--deliver"), (*pair, "--file"), out, (*pair, *out),
                      (*out, *pair[2:], "--deliver")):
            with self.subTest(args=wrong), \
                    unittest.mock.patch.object(self.s, "service_start") as start, \
                    unittest.mock.patch.object(sys, "argv", ["speech_service.py", *wrong, "Q."]), \
                    self.assertLogs("speech_service", "ERROR"):
                self.assertEqual(self.s.main(), 1)
                start.assert_not_called()

    def test_result_from_before_the_approval_does_not_count(self):
        # The earlier equal command was done already at the start of the hook, its result only
        # comes into the file late: the open approval sounds on
        def result(moment) -> str:
            return json.dumps({**json.loads(self._result()), "timestamp": moment}) + "\n"

        start = 1766500000000  # 2025-12-23T14:26:40Z
        for moment, expected in (("2025-12-23T14:26:39.900Z", ""), (None, ""), ("yesterday", ""),
                                 ("2025-12-23T14:26:40.100Z", "success")):
            self.file.write_text(result(moment), encoding="utf-8")
            reader = self.s.ResultReader(str(self.file), self.ID, start)
            self.assertEqual(reader.read(), expected, moment)

    def test_rejection_shortly_before_the_approval_counts(self):
        # Claude Code rejects the command itself and calls the hook only after that. The hook does
        # not always see the rejection, it may reach the transcript only after it
        start = 1766500000000  # 2025-12-23T14:26:40Z
        for moment, error, expected in (("2025-12-23T14:26:39.940Z", True, "error"),
                                        ("2025-12-23T14:26:39.700Z", True, "error"),
                                        ("2025-12-23T14:26:39.699Z", True, ""),
                                        ("2025-12-23T14:26:39.940Z", False, ""),
                                        (None, True, "")):
            self.file.write_text(json.dumps({**json.loads(self._result(is_error=error)),
                                             "timestamp": moment}) + "\n", encoding="utf-8")
            reader = self.s.ResultReader(str(self.file), self.ID, start)
            self.assertEqual(reader.read(), expected, (moment, error))


class Query:
    """Stand-in for microphone.py in the watch: device and processes are set by the test. With
    once the process query returns its hit only the first time (a short access)."""

    def __init__(self, display_name):
        self.display_name = display_name
        self.device = False
        self.entries: list | None = []
        self.once = False
        self.device_asks = 0
        self.process_asks = 0
        self.ignored: set | None = None

    def device_running(self):
        self.device_asks += 1
        return self.device

    def processes(self, ignore, except_pid):
        self.process_asks += 1
        self.ignored = ignore
        if self.entries is None:
            return None
        found = [p for p in self.entries if p.bundle not in ignore and p.pid != except_pid]
        if self.once:
            self.entries = []
        return found


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class MicrophonePause(unittest.TestCase):
    """Pause while another program uses the microphone. The class Query stands in for
    microphone.py, the platform is set to darwin; so the tests run without a microphone on
    Linux too. The times are shortened."""

    S1, S2, S3 = Priority.S1, Priority.S2, Priority.S3

    def setUp(self):
        import numpy as np
        import speech_service
        from microphone import Process, display_name
        self.np = np
        self.s = speech_service
        self.memos = Process(27998, "com.apple.VoiceMemos", "VoiceMemos")
        self.dir = Path(tempfile.mkdtemp(prefix="microphone"))
        let_finish_off(self.dir)
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        values = {"LAST_PCM": self.dir / "last.pcm", "MICROPHONE_ROUND": 0.02,
                  "MICROPHONE_PROCESSES": 0.05, "MICROPHONE_DEBOUNCE": 0.05,
                  "MICROPHONE_RUN_ON": 0.1, "MICROPHONE_FADE_MAX": 0.01}
        for name, value in values.items():
            patch = unittest.mock.patch.object(speech_service, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        environment = unittest.mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.dir)})
        environment.start()
        self.addCleanup(environment.stop)
        self.service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        self.service.path = self.dir / "service.sock"  # for the state file
        self.service.platform = "darwin"
        self.query = self.service.microphone_query = Query(display_name)
        self.switch = self.dir / speech_service.MICROPHONE
        self.switch.write_text("", encoding="utf-8")
        self.workers: list[threading.Thread] = []
        self.addCleanup(self._clean_up)

    def _clean_up(self):
        # End the watch first: it reads LAST_PCM on every access, and a thread that runs into
        # the next test would take that test's lock
        self.service.end.set()
        for worker in self.workers:
            worker.join(timeout=5)
        for holder in list(self.service.device_lock.holders):
            self.service.device_lock.release(holder)

    def _watch(self) -> threading.Thread:
        worker = threading.Thread(target=self.service._microphone_watch, daemon=True)
        worker.start()
        self.workers.append(worker)
        return worker

    def _occupy(self):
        self.query.device = True
        self.query.entries = [self.memos]

    def _free(self):
        self.query.device = False
        self.query.entries = []

    def _job(self, source: str = "a", text: str = "", **extra):
        return self.s.Job(text=text or f"{self.S1}\n\n{self.S2} {self.S3}", voice="narrator",
                          tempo=1.0, keep_breath=True, round=self.service.round, source=source,
                          **extra)

    def _order(self) -> list:
        with self.service.jobs.mutex:
            return list(self.service.jobs.queue)

    def _output(self, job, player, while_computing=None) -> threading.Thread:
        self.service.player = player
        self.service.jobs.put(job)
        self.assertIs(self.service.jobs.get_nowait(), job)
        calls = []

        def compute(*_, **__):
            calls.append(1)
            if while_computing:
                while_computing(len(calls))
            return self.np.ones(2400, self.np.float32)

        patch = unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", side_effect=compute)
        patch.start()
        self.addCleanup(patch.stop)
        worker = threading.Thread(target=self.service._output,
                                  args=(None, job, None, "", None), daemon=True)
        worker.start()
        return worker

    def _busy_for_others(self) -> bool:
        """Whether a foreign player would get the lock; an own opening counts like a foreign
        process, because flock applies per open file."""
        import fcntl
        with open(self.dir / self.s.LOCK, "a") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return False
            except BlockingIOError:
                return True

    def _stream_breaks_off(self) -> tuple:
        """The stream ends while audio still lies in the buffer, as when pulling the cable."""
        player = BufferPlayer(starts_at_once=True)
        job = self._job()
        result = []

        def run():
            try:
                result.append(self.service._output(None, job, None, "", None))
            except self.s.NoHeadphones as e:
                result.append(e)
        self.service.player = player
        self.at_stop = []
        real = player.stop_stream

        def stop(**kw):
            self.at_stop.append(player.buffered_samples())
            real(**kw)
        player.stop_stream = stop
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                        return_value=self.np.ones(2400, self.np.float32)):
            worker = threading.Thread(target=run, daemon=True)
            worker.start()
            self.assertTrue(_wait_until(lambda: len(player.audio_buffer) == 3))
            player.playing = False
            player.drain_event.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        return job, player, result[0]

    def test_broken_off_stream_does_not_count_as_spoken(self):
        job, player, _ = self._stream_breaks_off()
        self.assertTrue(job.result["aborted"])
        # The rest would otherwise sound with the next job
        self.assertEqual(player.buffered_samples(), 0)
        # It closes before emptying, otherwise callback and abort hang in Core Audio
        self.assertGreater(self.at_stop[0], 24000)

    def test_broken_off_stream_with_headphones_only_ends_silently(self):
        (self.dir / self.s.HEADPHONES_ONLY).touch()
        self.assertIsInstance(self._stream_breaks_off()[2], self.s.NoHeadphones)
        self.assertGreater(self.at_stop[0], 24000)

    def _holder(self, content: str | None = None) -> subprocess.Popen:
        """A player of another computer holds the lock; content else with its PID."""
        code = ("import fcntl, os, sys, time\n"
                "f = open(sys.argv[1], 'a+')\n"
                "fcntl.flock(f, fcntl.LOCK_EX)\n"
                "f.seek(0); f.truncate()\n"
                "own = '%d %d' % (os.getpid(), time.time())\n"
                "f.write(sys.argv[2] if len(sys.argv) > 2 else own)\n"
                "f.flush(); print('ready', flush=True); time.sleep(30)\n")
        arguments = [sys.executable, "-c", code, str(self.dir / self.s.LOCK)]
        holder = subprocess.Popen(arguments + ([content] if content else []),
                                  stdout=subprocess.PIPE, text=True)
        self.addCleanup(holder.stdout.close)
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        self.assertEqual(holder.stdout.readline().strip(), "ready")
        return holder

    # Watch

    def test_switch_off_never_asks(self):
        self.switch.unlink()
        self._occupy()
        self._watch()
        time.sleep(0.2)
        self.assertEqual((self.query.device_asks, self.query.process_asks), (0, 0))
        self.assertFalse(self.service.pause)

    def test_without_device_no_process_query(self):
        # Without a running device no process counts, say corespeechd with "Hey Siri"
        self.query.entries = [self.memos]
        self._watch()
        self.assertTrue(_wait_until(lambda: self.query.device_asks > 5))
        self.assertEqual(self.query.process_asks, 0)
        self.assertFalse(self.service.pause)

    def test_short_hit_does_not_pause(self):
        self._occupy()
        self.query.once = True
        with self.assertLogs("speech_service", "INFO") as log:
            self._watch()
            self.assertTrue(_wait_until(lambda: self.query.process_asks >= 3))
        self.assertFalse(self.service.pause)
        self.assertIn("busy only briefly", "\n".join(log.output))

    def test_pause_begins_and_ends(self):
        self._occupy()
        self._watch()
        self.assertTrue(_wait_until(lambda: self.service.pause))
        self.assertEqual(self.service.microphone_busy, ["VoiceMemos"])
        # _pause_begin takes the lock only after pause = True; asked at once, the test failed
        # on Linux in about one of three runs (Stimmwerk)
        self.assertTrue(_wait_until(self._busy_for_others))
        status = self.service._handle({"cmd": "status"})["microphone"]
        self.assertEqual((status["on"], status["query"], status["busy"]),
                         (True, "ok", ["VoiceMemos"]))
        self._free()
        self.assertTrue(_wait_until(lambda: not self.service.pause))
        self.assertFalse(self._busy_for_others())
        self.assertEqual(self.service._microphone_status()["since_s"], None)

    def test_same_names_as_the_hook_script(self):
        sys.path.insert(0, str(REPO / "integrations" / "claude-code"))
        import claude_speak
        self.assertEqual(self.s.MICROPHONE, claude_speak.MICROPHONE)
        self.assertEqual(self.s.MICROPHONE_IGNORE, claude_speak.MICROPHONE_IGNORE)
        # The same directory: the service reads the switch next to LAST_PCM (moved here), the
        # hook script next to player.lock
        self.assertEqual(claude_speak.player_lock().parent, Path.home() / ".cache"
                         / "voicemill")

    def test_ignore_from_the_settings_file(self):
        (self.dir / "voicemill").mkdir()
        (self.dir / "voicemill" / "speak.conf").write_text(
            'SPEAK_MICROPHONE_IGNORE="com.apple.VoiceMemos zoom.us"\n', encoding="utf-8")
        self._occupy()
        self._watch()
        self.assertTrue(_wait_until(lambda: self.query.process_asks >= 3))
        self.assertEqual(self.query.ignored, {"com.apple.VoiceMemos", "zoom.us"})
        self.assertFalse(self.service.pause)

    def test_unknown_counts_as_free(self):
        self.query.device = None
        self._watch()
        self.assertTrue(_wait_until(lambda: self.service.microphone_state == "unknown"))
        self.query.device = True
        self.query.entries = None
        time.sleep(0.2)
        self.assertFalse(self.service.pause)
        self.assertEqual(self.service.microphone_state, "unknown")

    def test_switch_off_in_the_pause(self):
        self.service.player = BufferPlayer()
        self._occupy()
        self._watch()
        self.assertTrue(_wait_until(lambda: self.service.pause))
        self.switch.unlink()
        self.assertTrue(_wait_until(lambda: not self.service.pause))
        self.assertFalse(self._busy_for_others())
        self.assertEqual(self.service.player.fade, 1.0)

    def test_error_in_the_query_ends_the_pause(self):
        self._occupy()
        self._watch()
        self.assertTrue(_wait_until(lambda: self.service.pause))
        with self.assertLogs("speech_service", "ERROR"):
            self.query.device_running = unittest.mock.Mock(side_effect=OSError("broken"))
            self.assertTrue(_wait_until(lambda: not self.service.pause))
        self.assertFalse(self._busy_for_others())

    def test_dead_watch(self):
        # If Core Audio hangs, the watch no longer reports; the speaker speaks on
        player = self.service.player = BufferPlayer()
        self.service._pause_begin(["zoom.us"])
        player.fade = 0.0
        self.service.microphone_confirmed = time.monotonic() - self.s.MICROPHONE_STALE - 1
        with self.assertLogs("speech_service", "WARNING"):
            self.assertFalse(self.service._microphone_holds())
        self.assertFalse(self.service.pause)
        self.assertEqual(player.fade, 1.0)
        self.assertFalse(self._busy_for_others())

    # Before the job

    def test_busy_before_the_job_nothing_sounds(self):
        self._occupy()
        self._watch()
        a = self._job()
        self.assertTrue(self.service._put_back(a))
        self.assertEqual(self._order(), [a])
        self.assertTrue(self.service._microphone_holds())
        self.assertTrue(_wait_until(lambda: self.service.pause))

    def test_free_before_the_job(self):
        self._watch()
        a = self._job()
        self.assertFalse(self.service._put_back(a))
        self.assertEqual(self._order(), [])
        self.assertFalse(self.service._microphone_holds())

    def test_hit_before_the_job_ends_no_foreign_player(self):
        # Only one hit, no second: no pause and no signal to the player there
        holder = self._holder()
        self._occupy()
        self.query.once = True
        self._watch()
        with self.assertLogs("speech_service", "INFO"):
            self.assertTrue(self.service._put_back(self._job()))
            self.assertTrue(_wait_until(lambda: not self.service._microphone_hit))
        self.assertFalse(self.service.pause)
        self.assertIsNone(holder.poll())

    def test_without_microphone_py_the_service_plays(self):
        self.service.microphone_query = None
        with unittest.mock.patch.dict(sys.modules, {"microphone": None}), \
                self.assertLogs("speech_service", "WARNING"):
            self.assertIsNone(self.service._microphone_load())
        self.assertEqual(self.service.microphone_state, "missing")
        self.assertFalse(self.service._put_back(self._job()))

    # In the middle of the job

    def _pause_while_computing(self, n_pause: int):
        """Slow device: the player plays as soon as something is there; while sentence n_pause
        is computed the microphone gets busy, and the computing waits until the pause applies."""
        a, player = self._job(), BufferPlayer(starts_at_once=True)
        self._watch()

        def while_computing(n):
            if n == n_pause:
                self._occupy()
                self.assertTrue(_wait_until(lambda: self.service.pause))

        worker = self._output(a, player, while_computing)
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        return a, player

    def test_busy_while_computing(self):
        a, player = self._pause_while_computing(2)
        self.assertEqual(len(player.audio_buffer), 0)
        self.assertEqual(player.fade, 0.0)
        (rest,) = self._order()
        # The started first sentence comes from the beginning, the second with finished audio,
        # no sentence twice
        self.assertEqual([e[:2] for e in rest.plan],
                         [(self.S1, True), (self.S2, False), (self.S3, True)])
        self.assertEqual([len(e) for e in rest.plan], [3, 3, 2])
        self.assertTrue(a.paused)
        self.assertIs(self.service._paused, rest)
        self.assertEqual(rest.level, self.s.CONTINUATION)
        # What did not sound is not in "Replay", and audio_s does not count it
        self.assertFalse((self.dir / "last.pcm").exists())
        self.assertEqual(a.result["audio_s"], 0.0)

    def _pause_while_draining(self, a):
        player = BufferPlayer()
        self._watch()
        worker = self._output(a, player)
        self.assertTrue(_wait_until(lambda: player.stream is not None))
        player.play_some()
        self._occupy()
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(player.audio_buffer), 0)
        return player

    def test_all_computed_pause_while_draining(self):
        a = self._job()
        self._pause_while_draining(a)
        (rest,) = self._order()
        self.assertEqual([e[:2] for e in rest.plan],
                         [(self.S1, True), (self.S2, False), (self.S3, True)])
        self.assertTrue(all(len(e) == 3 for e in rest.plan))
        self.assertTrue(a.paused)
        self.assertFalse(a.result["aborted"])

    def test_question_pauses_and_keeps_priority(self):
        a = self._job(priority=True, text=f"{self.S1} {self.S2}")
        self._pause_while_draining(a)
        (rest,) = self._order()
        self.assertTrue(rest.priority)
        self.assertEqual(rest.level, self.s.PRIORITY)
        # A new answer of another source comes afterwards
        b = self._job("b")
        self.service.jobs.put(b)
        self.assertEqual(self._order(), [rest, b])

    def test_priority_before_the_pause_no_sentence_twice(self):
        # First a question pauses the answer, then the microphone the sentence still sounding
        a, player = self._job(), BufferPlayer()
        self._watch()
        worker = self._output(a, player)
        self.assertTrue(_wait_until(lambda: player.stream is not None))
        player.play_some()
        b = self._job("b", "Claude asks.", priority=True)
        self.service.jobs.put(b)
        self.assertTrue(_wait_until(lambda: a.paused))
        self._occupy()
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        b_, rest = self._order()
        self.assertIs(b_, b)
        self.assertEqual([e[:2] for e in rest.plan],
                         [(self.S1, True), (self.S2, False), (self.S3, True)])
        self.assertIs(self.service._paused, rest)

    # In the pause

    def _in_the_pause(self) -> tuple:
        """Pause with a paused answer of a in the queue."""
        a = self._job()
        self.service.jobs.put(a)
        self.service.jobs.get_nowait()
        self.service.pause = True
        self.service.microphone_confirmed = time.monotonic() + 60
        self.assertTrue(self.service._pause(a, [(self.S2, False), (self.S3, True)], [],
                                            self.s.MICROPHONE))
        return a, a.rest

    def test_continuation_carries_the_project(self):
        # If the project becomes muted during the pause, taking the rest drops it
        a = self._job(project="notes")
        self.service.jobs.put(a)
        self.service.jobs.get_nowait()
        self.service.pause = True
        self.service.microphone_confirmed = time.monotonic() + 60
        self.assertTrue(self.service._pause(a, [(self.S2, False), (self.S3, True)], [],
                                            self.s.MICROPHONE))
        self.assertEqual(a.rest.project, "notes")
        self.assertFalse(self.service._project_silent(a.rest))
        (self.dir / self.s.MUTED_PROJECTS).write_text(f"{int(time.time()) + 600}\tnotes\n",
                                                      encoding="utf-8")
        self.assertTrue(self.service._project_silent(a.rest))
        self.assertTrue(a.done.is_set())
        self.assertTrue(a.result["aborted"])

    def test_stop_word_of_another_session_hits_the_paused_answer(self):
        a, rest = self._in_the_pause()
        self.assertEqual(self.service._stop("b", else_current=True), "current")
        self.assertTrue(rest.over(self.service.round))
        self.assertTrue(self.service._microphone_holds())
        self.assertEqual(self._order(), [])
        # --wait returns, with aborted
        self.assertTrue(a.done.is_set())
        self.assertTrue(a.result["aborted"])

    def test_stop_of_the_own_source_in_the_pause(self):
        a, _ = self._in_the_pause()
        self.assertEqual(self.service._stop("a"), "own")
        self.service._microphone_holds()
        self.assertTrue(a.done.is_set())
        self.assertTrue(a.result["aborted"])

    def test_stop_without_source_reports_aborted(self):
        a, _ = self._in_the_pause()
        self.assertEqual(self.service._stop(), "all")
        self.assertTrue(a.done.is_set())
        self.assertTrue(a.result["aborted"])

    def test_expire_after_waiting_question_stays_longer(self):
        self.service.pause = True
        self.service.microphone_confirmed = time.monotonic() + 60
        old = time.monotonic() - self.s.MICROPHONE_MAX - 1
        reply = self._job("a", waiting_since=old)
        question_old = self._job("b", "First question.", priority=True, waiting_since=old)
        question_new = self._job("b", "Second question.", priority=True, waiting_since=old)
        fresh = self._job("c")
        for x in (reply, question_old, question_new, fresh):
            self.service.jobs.put(x)
        with self.assertLogs("speech_service", "INFO") as log:
            self.service._pause_clean_up()
        self.assertEqual(self._order(), [question_new, fresh])
        self.assertTrue(reply.done.is_set() and question_old.done.is_set())
        self.assertEqual(sum("expired after" in line for line in log.output), 2)
        # Exactly one end line per expired job, not stopped on top
        ends = [json.loads(line.split("Job: ", 1)[1]) for line in log.output
                if "Job: {" in line]
        self.assertEqual(sorted(e["reason"] for e in ends), ["expired", "expired"])
        question_new.waiting_since = time.monotonic() - self.s.MICROPHONE_MAX_PRIORITY - 1
        with self.assertLogs("speech_service", "INFO"):
            self.service._pause_clean_up()
        self.assertEqual(self._order(), [fresh])

    def test_state_file_carries_busy_only_in_the_pause(self):
        def read():
            return json.loads(self.service.state_file().read_text(encoding="utf-8"))

        self.service._state_report()
        self.assertNotIn("microphone_busy", read())
        self.service._pause_begin(["zoom.us"])
        self.assertEqual(read()["microphone_busy"], ["zoom.us"])
        self.service._pause_end("free")
        self.assertNotIn("microphone_busy", read())

    # Lock of the player

    def test_lock_stays_from_the_job_to_the_pause(self):
        lock = self.service.device_lock
        self.assertTrue(lock.take("job")[0])
        self.service._pause_begin(["zoom.us"])
        lock.release("job")
        self.assertTrue(self._busy_for_others())
        self.service._pause_end("free")
        self.assertFalse(self._busy_for_others())

    def test_foreign_player_gets_sigterm(self):
        holder = self._holder()
        with self.assertLogs("speech_service", "INFO") as log:
            self.service._pause_begin(["zoom.us"])
        self.assertEqual(holder.wait(timeout=5), -15)
        self.assertIn("pause", self.service.device_lock.holders)
        self.assertTrue(self._busy_for_others())
        self.assertIn("ended for the pause", "\n".join(log.output))

    def test_no_signal_to_zero_own_pid_and_service(self):
        for content in ("0 1700000000", f"{os.getpid()} 1700000000",
                        f"{self.s.LOCK_HOLDER} 1700000000"):
            with self.subTest(content=content):
                holder = self._holder(content)
                with unittest.mock.patch.object(self.s, "MICROPHONE_LOCK_DEADLINE", 0.1), \
                        unittest.mock.patch.object(self.s.os, "kill") as kill, \
                        self.assertLogs("speech_service", "INFO"):
                    self.service._pause_begin(["zoom.us"])
                kill.assert_not_called()
                self.assertNotIn("pause", self.service.device_lock.holders)
                self.service._pause_end("free")
                holder.kill()
                holder.wait()

    def test_fade_in_the_callback(self):
        class Base:
            def __init__(self, sample_rate=24000):
                pass

            def callback(self, outdata, frames, time_info, status):
                outdata.fill(1.0)

        player = self.s.with_volume(Base)()
        block = self.np.zeros((8, 1), self.np.float32)
        player.factor = 0.25
        player.fade = 0.0
        player.callback(block, 8, None, None)
        self.assertAlmostEqual(float(block[0, 0]), 1.0)
        self.assertAlmostEqual(float(block[-1, 0]), 0.0)
        player.callback(block, 8, None, None)
        self.assertTrue(self.np.all(block == 0.0))
        player.fade = 1.0
        player.callback(block, 8, None, None)
        self.assertAlmostEqual(float(block[-1, 0]), 0.25)


class HandPause(unittest.TestCase):
    """Pause by hand (command pause). Setup and helpers like MicrophonePause; the history lies in
    the test directory."""

    S1, S2, S3 = Priority.S1, Priority.S2, Priority.S3
    _clean_up, _watch = MicrophonePause._clean_up, MicrophonePause._watch
    _occupy, _free = MicrophonePause._occupy, MicrophonePause._free
    _job, _order = MicrophonePause._job, MicrophonePause._order
    _output, _holder = MicrophonePause._output, MicrophonePause._holder
    _busy_for_others = MicrophonePause._busy_for_others

    def setUp(self):
        MicrophonePause.setUp(self)
        environment = unittest.mock.patch.dict(os.environ, {"HOME": str(self.dir)})
        environment.start()
        self.addCleanup(environment.stop)
        self.history = self.dir / ".cache" / "voicemill" / "history"
        self.history.mkdir(parents=True)

    def _switch(self, action: str = "toggle") -> tuple:
        reply = self.service._handle({"cmd": "pause", "action": action})
        self.assertTrue(reply["ok"], reply)
        return reply["pause"], reply["reason"]

    def _waits(self, source: str = "a", text: str = "Hello.", entry_id: str = "", **extra):
        """An accepted job in the queue, with entry_id including an entry in the history."""
        if entry_id:
            (self.history / f"{entry_id}.json").write_text(json.dumps(
                {"time": time.time(), "text": text, "source": source, "silent": ""}),
                encoding="utf-8")
        a = self._job(source, text, request={"text": text, "history_id": entry_id},
                      **extra)
        self.service._accepted[id(a)] = a
        self.service.jobs.put(a)
        return a

    def _silent(self, entry_id: str) -> str:
        return json.loads((self.history / f"{entry_id}.json").read_text(encoding="utf-8"))["silent"]

    def _state(self) -> dict:
        return json.loads(self.service.state_file().read_text(encoding="utf-8"))

    def test_without_anything_to_do_no_pause(self):
        self.assertEqual(self._switch(), (False, "empty"))
        self.assertEqual(self._switch("off"), (False, "already"))
        self.assertFalse(self.service.pause)
        self.assertFalse(self._busy_for_others())
        self.assertFalse(self.service._handle({"cmd": "pause", "action": "x"})["ok"])
        self.assertFalse(self.service._handle({"cmd": "pause"})["ok"])

    def test_pauses_and_begins_the_sentence_from_the_beginning(self):
        # Also without the microphone switch and without a watch
        self.switch.unlink()
        a, player = self._job(), BufferPlayer()
        self.service._accepted[id(a)] = a
        worker = self._output(a, player)
        self.assertTrue(_wait_until(lambda: player.stream is not None))
        player.play_some()
        self.assertEqual(self._switch(), (True, ""))
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(player.audio_buffer), 0)
        (rest,) = self._order()
        self.assertEqual([e[:2] for e in rest.plan],
                         [(self.S1, True), (self.S2, False), (self.S3, True)])
        self.assertTrue(self.service._microphone_holds())
        self.assertTrue(self._busy_for_others())
        self.assertIn("pause", self._state())
        self.assertNotIn("microphone_busy", self._state())
        self.assertEqual(self._switch("on"), (True, "already"))
        self.assertEqual(self._switch(), (False, ""))
        self.assertFalse(self.service._microphone_holds())
        self.assertFalse(self._busy_for_others())
        self.assertEqual(player.fade, 1.0)
        self.assertNotIn("pause", self._state())

    def test_status_counts_waiting_ones_and_questions(self):
        self.assertIsNone(self.service._handle({"cmd": "status"})["pause"])
        self._waits("a")
        self._waits("b")
        self._waits("c", priority=True)
        self._switch()
        status = self.service._handle({"cmd": "status"})
        self.assertEqual((status["pause"]["waiting"], status["pause"]["questions"]), (2, 1))
        self.assertEqual(status["pause"]["until_ms"] - status["pause"]["since_ms"],
                         self.s.HAND_MAX * 1000)
        self.assertEqual((status["microphone"]["busy"], status["microphone"]["since_s"]),
                         ([], None))
        self.assertEqual(self._order()[0].source, "c")  # after Resume the question comes first

    def test_a_job_already_fetched_waits_too(self):
        self.switch.unlink()
        self._waits()
        a = self.service.jobs.get_nowait()
        self._switch()
        self.assertTrue(self.service._put_back(a))
        self.assertEqual(self._order(), [a])

    def test_another_computer_is_playing(self):
        holder = self._holder()
        self._waits()
        self.assertEqual(self._switch(), (False, "foreign"))
        self.assertFalse(self.service.pause)
        self.assertIsNone(holder.poll())  # and gets no signal

    def test_stop_drops_the_answer_the_pause_stays(self):
        a = self._waits("a")
        self.service.jobs.get_nowait()
        b = self._waits("b")
        self._switch()
        self.assertTrue(self.service._pause(a, [(self.S2, False)], [], self.s.MICROPHONE))
        reply = self.service._handle({"cmd": "stop", "source": "key",
                                      "else_current": True})
        self.assertEqual(reply["hit"], "current")
        self.assertTrue(self.service._microphone_holds())
        self.assertTrue(self.service.pause)
        self.assertEqual(self._order(), [b])

    def test_mute_drops_everything_ends_it_and_notes(self):
        self._waits("a", entry_id="1-1")
        self._switch()
        (self.dir / self.s.MUTE).write_text("0\n", encoding="utf-8")
        self.service._handle({"cmd": "stop"})
        self.assertEqual((self._order(), self.service.pause), ([], False))
        self.assertFalse(self._busy_for_others())
        self.assertEqual(self._silent("1-1"), "muted")
        # A stop for all without the mute switch was wanted: no note
        (self.dir / self.s.MUTE).unlink()
        self._waits("a", entry_id="2-1")
        self.service._handle({"cmd": "stop"})
        self.assertEqual(self._silent("2-1"), "")

    def test_deadlines_of_the_microphone_do_not_apply(self):
        self._waits("a")
        old = time.monotonic() - self.s.MICROPHONE_MAX_PRIORITY - 1
        b = self._waits("b", waiting_since=old)
        self._switch()
        self.assertTrue(self.service._microphone_holds())
        self.assertIn(b, self._order())
        # After the pause the deadline at the microphone counts anew, otherwise b would expire at
        # the next call
        self._switch()
        self.service.pause = True
        self.service._pause_clean_up()
        self.assertIn(b, self._order())

    def test_expiry_after_the_longest_duration(self):
        self._waits("a", entry_id="1-1")
        self._switch()
        self._waits("b", "From minute 29.", entry_id="2-1")
        self._waits("c", "First question.", entry_id="3-1", priority=True)
        new = self._waits("c", "Second question.", priority=True)
        subagent = self._waits("c", "Approval of the subagent.", priority=True, subagent=True)
        other = self._waits("d", "Question.", priority=True)
        self._waits("d", "Answer after it.", entry_id="4-1")
        self.service.hand_since -= self.s.HAND_MAX - 5
        self.assertTrue(self.service._microphone_holds())
        self.assertEqual(len(self._order()), 7)
        self.service.hand_since -= 5
        at_release = []
        release = self.service.device_lock.release
        with unittest.mock.patch.object(
                self.service.device_lock, "release",
                lambda holder: at_release.append(len(self._order())) or release(holder)):
            self.assertFalse(self.service._microphone_holds())
        self.assertEqual(at_release, [3])  # emptied before anyone can play
        self.assertEqual(self._order(), [new, subagent, other])
        self.assertFalse(self.service.pause)
        self.assertEqual([self._silent(k) for k in ("1-1", "2-1", "3-1", "4-1")], ["pause"] * 4)

    def test_a_stopped_one_does_not_count_as_missed_at_the_expiry(self):
        self._waits("a", entry_id="1-1")
        self._switch()
        self.service._stop("a")
        self.service.hand_since -= self.s.HAND_MAX
        self.service._microphone_holds()
        self.assertEqual((self._order(), self._silent("1-1")), ([], ""))

    def test_call_during_the_pause(self):
        self._waits()
        self._watch()
        self._switch()
        self._occupy()
        self.assertTrue(_wait_until(lambda: "microphone_busy" in self._state()))
        self.assertIn("pause", self._state())
        # Resume during the call: it stays silent until the microphone is free
        self._switch()
        self.assertTrue(self.service.pause)
        self.assertNotIn("pause", self._state())
        self.assertTrue(self._busy_for_others())
        self._free()
        self.assertTrue(_wait_until(lambda: not self.service.pause))
        # The other way round: the call ends, the pause by hand stays
        self._occupy()
        self.assertTrue(_wait_until(lambda: self.service.pause))
        self._switch("on")
        self._free()
        self.assertTrue(_wait_until(lambda: "microphone_busy" not in self._state()))
        self.assertTrue(self.service.pause)
        self.assertTrue(self._busy_for_others())

    def test_dead_watch_does_not_end_it(self):
        self._waits()
        self._switch()
        self.service._pause_begin(["zoom.us"])
        self.service.microphone_confirmed = time.monotonic() - self.s.MICROPHONE_STALE - 1
        with self.assertLogs("speech_service", "WARNING"):
            self.assertTrue(self.service._microphone_holds())
        self.assertEqual(self.service.pause_reasons, {self.s.HAND})

    def test_without_a_watch_no_warning(self):
        # Say without microphone.py: the watch never ran, and the pause by hand does not need it
        self._waits()
        self._switch()
        with self.assertNoLogs("speech_service", "WARNING"):
            self.assertTrue(self.service._microphone_holds())

    def test_short_hit_during_the_pause_is_forgotten(self):
        # If it stayed, the next single hit would already pause after Resume
        self._waits()
        self._switch()
        self._occupy()
        self.query.once = True
        self._watch()
        self.assertTrue(_wait_until(lambda: self.query.process_asks >= 3))
        self.assertTrue(_wait_until(lambda: not self.service._microphone_hit))
        self.assertEqual(self.service.pause_reasons, {self.s.HAND})

    def test_no_idle_end_and_no_change_of_the_core(self):
        self._waits()
        self._switch()
        self.service.jobs.get_nowait()
        self.service.active = time.monotonic() - 10_000
        self.service.version = "old"
        self.assertFalse(self.service._idle_over())
        self.assertFalse(self.service._core_replaced())
        self._switch()
        self.assertTrue(self.service._idle_over())
        self.assertTrue(self.service._core_replaced())

    def test_delivery_expires_before_the_deadline_of_the_caller(self):
        sys.path.insert(0, str(REPO / "integrations" / "claude-code"))
        import claude_speak as hook
        self.assertEqual((self.s.DELIVERY_BASE, self.s.DELIVERY_PER_CHAR, self.s.PAUSE_RC,
                          self.s.SILENT_PAUSE, self.s.SILENT_MUTE, self.s.SILENT_HEADPHONES,
                          self.s.HEADPHONES_ONLY),
                         (hook.LIMIT_BASE, hook.LIMIT_PER_CHAR, hook.PAUSE_RC,
                          hook.SILENT_PAUSE, hook.SILENT_MUTE, hook.SILENT_HEADPHONES,
                          hook.HEADPHONES_ONLY))
        self.assertLess(self.s._delivery_deadline("x" * 100), hook.LIMIT_BASE + 25)
        self._waits()
        self._switch()
        a = self._waits("b", target=unittest.mock.Mock(),
                        waiting_since=time.monotonic() - self.s._delivery_deadline("Hello.") + 5)
        self.service._pause_clean_up()
        self.assertIn(a, self._order())
        a.waiting_since -= 5
        self.service._pause_clean_up()
        self.assertNotIn(a, self._order())
        self.assertTrue(a.done.is_set())

    def test_caller_reports_the_expired_delivery(self):
        # Without audio after the deadline means pause, without audio before it someone stopped
        argv = ["speech_service.py", "--deliver", "--source", "a", "Hello."]
        for deadline, rc in ((0.0, self.s.PAUSE_RC), (60.0, 0)):
            with self.subTest(deadline=deadline), unittest.mock.patch.object(sys, "argv", argv), \
                    unittest.mock.patch.object(self.s, "service_start", return_value=True), \
                    unittest.mock.patch.object(self.s, "_delivery_deadline",
                                               return_value=deadline), \
                    unittest.mock.patch.object(self.s, "receive", return_value=0):
                self.assertEqual(self.s.main(), rc)

    def test_successor_takes_over_the_pause(self):
        self._waits()
        self._switch()
        self.service.hand_since -= 600
        handover = {}
        with unittest.mock.patch.object(self.s.standstill, "trace", return_value=None), \
                unittest.mock.patch.object(self.service, "_standstill", return_value={}), \
                unittest.mock.patch.object(self.s, "_service_process"), \
                unittest.mock.patch.object(self.service, "exit_now"), \
                unittest.mock.patch.object(self.s, "DEFAULT_LOG", self.dir / "log"), \
                unittest.mock.patch.object(self.s.standstill, "hand_over",
                                           lambda path, content: handover.update(content)):
            self.service._recover({"since_s": 1, "call": "job"})
        self.service.device_lock.release("pause")
        self.assertAlmostEqual(handover["hand_rest_s"], 1200, delta=5)
        new = self.s.Service(self.dir / "new.sock", 60)
        with unittest.mock.patch.object(self.s.standstill, "take_over",
                                        return_value={**handover, "jobs": []}):
            new._take_from_predecessor()
        self.addCleanup(new.device_lock.release, "pause")
        self.assertEqual(new.pause_reasons, {self.s.HAND})
        self.assertAlmostEqual(time.monotonic() - new.hand_since, 600, delta=5)

    def test_an_id_that_is_none(self):
        for value in ("../x", "1-1/..", "", None, 5, "1-1\n"):
            with self.subTest(value=value):
                a = self._job(request={"history_id": value})
                self.assertEqual(a.history_id, "")

    def test_command_says_what_happened(self):
        cases = (({"ok": True, "pause": True, "reason": ""}, 0, "Paused"),
                 ({"ok": True, "pause": False, "reason": ""}, 0, "Speaking on"),
                 ({"ok": True, "pause": False, "reason": "empty"}, 1, "Nothing is sounding"),
                 ({"ok": True, "pause": False, "reason": "foreign"}, 1, "Another computer"),
                 ({"ok": False, "error": "Unknown command: pause"}, 1, "--quit"))
        for reply, rc, part in cases:
            out = io.StringIO()
            with self.subTest(reply=reply), \
                    unittest.mock.patch.object(self.s, "_reachable", return_value=True), \
                    unittest.mock.patch.object(self.s, "send", return_value=reply), \
                    contextlib.redirect_stdout(out), \
                    unittest.mock.patch.object(self.s.log, "error") as error:
                self.assertEqual(self.s.pause_command("toggle"), rc)
                self.assertIn(part, out.getvalue() + str(error.call_args))
        with unittest.mock.patch.object(self.s, "_reachable", return_value=False), \
                contextlib.redirect_stdout(io.StringIO()), \
                unittest.mock.patch.object(self.s.log, "error"):
            self.assertEqual((self.s.pause_command("toggle"), self.s.pause_command("off")), (1, 0))

    def _json_run(self, argument: str, reachable: bool, reply) -> tuple[int, dict]:
        """main() with --json; reply is that of the service or an error while sending."""
        out = io.StringIO()
        sending = {"side_effect": reply} if isinstance(reply, Exception) \
            else {"return_value": reply}
        with unittest.mock.patch.object(sys, "argv", ["speech_service.py", argument, "--json"]), \
                unittest.mock.patch.object(self.s, "_reachable", return_value=reachable), \
                unittest.mock.patch.object(self.s, "send", **sending), \
                unittest.mock.patch.object(self.s.log, "error"), \
                contextlib.redirect_stdout(out):
            rc = self.s.main()
        return rc, json.loads(out.getvalue())

    def test_command_with_json_tells_empty_from_failed(self):
        cases = (
            ("--pause", True, {"ok": True, "pause": True, "reason": ""}, (0, True, "", False)),
            ("--resume", True, {"ok": True, "pause": False, "reason": ""}, (0, False, "", False)),
            ("--pause", True, {"ok": True, "pause": False, "reason": "empty"},
             (1, False, "empty", True)),
            ("--pause-toggle", True, {"ok": True, "pause": False, "reason": "foreign"},
             (1, False, "foreign", True)),
            ("--pause", False, None, (1, False, "empty", True)),
            ("--resume", False, None, (0, False, "already", False)),
            # Whether a pause applies is not known then
            ("--resume", True, OSError("gone"), (1, None, "", True)),
            ("--pause", True, {"ok": False, "error": "Unknown command: pause"},
             (1, None, "", True)))
        for argument, reachable, reply, (rc, pause, reason, error) in cases:
            with self.subTest(argument=argument, reply=reply):
                actual, out = self._json_run(argument, reachable, reply)
                self.assertEqual((actual, out["pause"], out["reason"], bool(out["error"])),
                                 (rc, pause, reason, error))

    def test_empty_does_not_mean_silent_while_another_player_plays(self):
        # A device that only plays: the service is off or has nothing, the sound plays anyway
        empty = {"ok": True, "pause": False, "reason": "empty"}
        for reachable in (False, True):
            self.assertEqual(self._json_run("--pause", reachable, empty)[1]["reason"], "empty")
        holder = self._holder()
        for reachable in (False, True):
            with self.subTest(reachable=reachable):
                rc, out = self._json_run("--pause", reachable, empty)
                self.assertEqual((rc, out["pause"], out["reason"]), (1, False, "foreign"))
        self.assertIsNone(holder.poll())

    def test_empty_also_when_the_service_itself_holds_the_lock(self):
        # In the pause while the microphone is busy it holds it without anything sounding
        self._holder(f"{self.s.LOCK_HOLDER} {int(time.time())} 1")
        empty = {"ok": True, "pause": False, "reason": "empty"}
        self.assertEqual(self._json_run("--pause", True, empty)[1]["reason"], "empty")

    def test_json_applies_only_to_the_pause(self):
        with unittest.mock.patch.object(sys, "argv", ["speech_service.py", "--stop", "--json"]), \
                unittest.mock.patch.object(self.s, "_reachable", return_value=True), \
                unittest.mock.patch.object(self.s, "send") as send, \
                contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as end:
            self.s.main()
        self.assertEqual(end.exception.code, 2)
        send.assert_not_called()


class SoundingPlayer(BufferPlayer):
    """BufferPlayer with the timing points by which the service recognizes whether something has
    sounded already. played names the value of every chunk queued, by it the test recognizes the
    sentence."""

    def __init__(self):
        super().__init__()
        self.start_info = self.first_block = self.start_reason = None
        self.played: list[float] = []

    def queue_audio(self, audio):
        self.played.append(round(float(audio[0]), 2))
        super().queue_audio(audio)

    def sounds(self):
        """The first block is at the device."""
        self.first_block = (None, None, time.monotonic())
        self.play_some()


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class Selected(unittest.TestCase):
    """Selected text from another program (field selected). The speaker thread is the real one,
    replaced are model, player and Core Audio. Every sentence has a value of its own in the audio,
    so it shows what reached the player in which order. gate holds the computing: with it the
    tests stage races instead of hoping for timings."""

    A = "The answer begins with a sentence that stands entirely on its own."
    A2 = "After that a second long sentence follows in the very same answer."
    B = "Another session has something to tell here in the meantime as well."
    F = "Claude is waiting for your approval for a command in this directory."
    T = "This text was selected in an entirely different program just now."
    U = "The second selected text is to replace the first one right away."
    _clean_up, _watch = MicrophonePause._clean_up, MicrophonePause._watch
    _occupy, _free = MicrophonePause._occupy, MicrophonePause._free
    _order, _holder = MicrophonePause._order, MicrophonePause._holder
    _busy_for_others = MicrophonePause._busy_for_others

    def setUp(self):
        MicrophonePause.setUp(self)
        self.switch.unlink()  # pause for the microphone only where a test needs it
        (self.dir / "let-finish-off").unlink()
        environment = unittest.mock.patch.dict(os.environ, {"HOME": str(self.dir)})
        environment.start()
        self.addCleanup(environment.stop)
        self.player = SoundingPlayer()
        self.gate = threading.Event()
        self.gate.set()
        self.addCleanup(self.gate.set)
        self.computed: list[str] = []
        self.addCleanup(self.player.drain_event.set)

    def _compute(self, _model, text, *_, **__):
        self.computed.append(text)
        self.gate.wait(10)
        return self.np.full(2400, self._value(text), self.np.float32)

    def _value(self, text: str) -> float:
        return round(0.1 * (1 + (self.A, self.A2, self.B, self.F, self.T, self.U).index(text)), 2)

    def _speaker(self, load=None) -> None:
        def player_build():
            self.service.player = self.player
            return True
        names = {"mlx_audio": types.ModuleType("mlx_audio"),
                 "mlx_audio.tts": types.ModuleType("mlx_audio.tts")}
        qwen, d = self.s.qwen, self.service
        for patch in (unittest.mock.patch.dict(sys.modules, names),
                      unittest.mock.patch.object(qwen, "load_tts_model", load or object),
                      unittest.mock.patch.object(qwen, "load_reference", return_value=(None, "")),
                      unittest.mock.patch.object(qwen, "load_manners", return_value={}),
                      unittest.mock.patch.object(qwen, "synthesize_chunk", self._compute),
                      unittest.mock.patch.object(self.s, "stream_possible", return_value=False),
                      unittest.mock.patch.object(d, "_sound_import"),
                      unittest.mock.patch.object(d, "_sound_await"),
                      unittest.mock.patch.object(d, "_breath_load", return_value=None),
                      unittest.mock.patch.object(d, "_player_build", player_build)):
            patch.start()
            self.addCleanup(patch.stop)
        worker = threading.Thread(target=d._speaker, daemon=True)
        self.workers.append(worker)
        # Registered last, run first: the speaker ends before the replacements fall
        self.addCleanup(self._speaker_end, worker)
        worker.start()
        if load is None:
            self._until(lambda: d.state == "ready")

    def _speaker_end(self, worker):
        self.service.end.set()
        self.gate.set()
        # A job stopped already wakes it, otherwise it waits up to 1 s at the queue
        self.service.jobs.put(self.s.Job(text="", voice="", tempo=1.0, keep_breath=True,
                                         round=-1))
        self.assertTrue(_wait_until(lambda: self.player.finish() or not worker.is_alive()),
                        "The speaker does not end")

    def _until(self, condition, what: str = ""):
        self.assertTrue(_wait_until(condition), what or f"played: {self.player.played}")

    def _speak(self, text: str, source: str = "a", **fields) -> dict:
        reply = self.service._handle({"cmd": "speak", "text": text, "voice": "narrator",
                                      "tempo": 1.0, "keep_breath": True, "source": source,
                                      **fields})
        return reply

    def _select(self, text: str = "", **fields) -> str | None:
        reply = self._speak(text or self.T, "selected-1", selected=True, **fields)
        self.assertTrue(reply["ok"], reply)
        return reply["selected"]

    def _sounds(self, *texts: str):
        """Waits until the player runs and got these sentences last, and starts playing them."""
        values = [self._value(t) for t in texts]
        self._until(lambda: self.player.stream is not None
                    and self.player.played[-len(values):] == values)
        self.player.sounds()

    def _idle(self):
        self._until(lambda: self.service.in_progress is None and not self._order()
                    and not self.service.pause and not self.service.device_lock.holders,
                    f"not free: {self.service.pause_reasons}, {self.service.device_lock.holders}")

    def _sequence(self, *texts: str):
        self.assertEqual(self.player.played, [self._value(t) for t in texts])

    def test_ends_the_sounding_answer_and_sounds_before_the_waiting_ones(self):
        self._speaker()
        self._speak(f"{self.A}\n\n{self.A2}")
        self._sounds(self.A, self.A2)
        a = self.service.current
        self._speak(self.B, "b")
        self._speak(self.F, "c", priority=True)
        self.assertEqual(self._select(), "accepted")
        self._sounds(self.T)
        self.assertTrue(a.result["aborted"])
        self.assertTrue(self._busy_for_others())
        self.player.finish()
        self._sounds(self.F)
        self.player.finish()
        self._sounds(self.B)
        self.player.finish()
        self._idle()
        self._sequence(self.A, self.A2, self.T, self.F, self.B)

    def test_sounding_approval_follows_afterwards_from_the_beginning(self):
        self._speaker()
        self._speak(self.F, priority=True)
        self._sounds(self.F)
        self._select()
        self._sounds(self.T)
        self.player.finish()
        self._sounds(self.F)
        self.player.finish()
        self._idle()
        self._sequence(self.F, self.T, self.F)

    def test_answer_that_has_not_sounded_yet_stays(self):
        # Once it lies in the buffer already, once the speaker is still computing
        for computing in (False, True):
            with self.subTest(computing=computing):
                self.service.end.clear()
                self.player = SoundingPlayer()
                self.computed.clear()
                if computing:
                    self.gate.clear()
                self._speaker()
                self._speak(self.A)
                self._until(lambda: self.computed == [self.A])
                if not computing:
                    self._until(lambda: self.player.stream is not None)
                self._select()
                self.gate.set()
                self._sounds(self.T)
                self.player.finish()
                self._sounds(self.A)
                self.player.finish()
                self._idle()
                self.assertEqual(self.player.played[-2:], [self._value(self.T),
                                                           self._value(self.A)])
                self._speaker_end(self.workers[-1])

    def test_answer_fetched_already_does_not_play_before_it(self):
        self._speaker()
        free, fetched = threading.Event(), threading.Event()
        self.addCleanup(free.set)
        real = self.service._put_back

        def put_back(job):
            fetched.set()
            free.wait(5)
            return real(job)

        with unittest.mock.patch.object(self.service, "_put_back", put_back):
            self._speak(self.A)
            self.assertTrue(fetched.wait(5))
            self._select()
            free.set()
            self._sounds(self.T)
            self.player.finish()
            self._sounds(self.A)
            self.player.finish()
            self._idle()
        self._sequence(self.T, self.A)

    def test_delivery_fetched_already_waits_for_the_text(self):
        # An answer _output would still put back too, a delivery not
        delivery = self.s.Job(text=self.A, voice="narrator", tempo=1.0, keep_breath=True,
                              round=0, target=unittest.mock.Mock())
        self._select()
        self.assertTrue(self.service._put_back(delivery))
        self.assertEqual([a.text for a in self._order()], [self.T, self.A])

    def test_nothing_sounds(self):
        self._speaker()
        self._select()
        self._sounds(self.T)
        self.assertFalse(self.service.pause)
        self.player.finish()
        self._idle()
        self._sequence(self.T)
        # After the end the same text is a new one
        self.assertEqual(self._select(), "accepted")
        self._sounds(self.T)
        self.player.finish()
        self._idle()

    def test_the_same_text_ends_another_one_replaces(self):
        self._speaker()
        self._speak(self.B, "b")
        self._until(lambda: self.player.stream is not None)
        self._select()
        self._sounds(self.T)
        self.assertEqual(self._select(self.U), "accepted")
        self._sounds(self.U)
        self.assertEqual(self._select(self.U), "ended")
        self._sounds(self.B)
        self.player.finish()
        self._idle()
        self._sequence(self.B, self.T, self.U, self.B)

    def test_two_clicks_while_the_speaker_computes(self):
        self.gate.clear()
        self._speaker()
        self._speak(self.A)
        self._until(lambda: self.computed == [self.A])
        self._select()
        self.assertIn(self.s.SELECTED, self.service.pause_reasons)
        self._select(self.U)
        self.gate.set()
        self._sounds(self.U)
        self.player.finish()
        self._sounds(self.A)
        self.player.finish()
        self._idle()
        self._sequence(self.U, self.A)

    def test_click_while_computing_and_the_same_once_more(self):
        self.gate.clear()
        self._speaker()
        self._speak(self.A)
        self._until(lambda: self.computed == [self.A])
        self._select()
        self.assertEqual(self._select(), "ended")
        self.gate.set()
        self._sounds(self.A)
        self.player.finish()
        self._idle()
        self._sequence(self.A)

    def test_sounds_when_muted_an_answer_next_to_it_does_not(self):
        self._speaker()
        mute = self.dir / self.s.MUTE
        mute.write_text("0\n", encoding="utf-8")
        self._select()
        self._sounds(self.T)
        self._speak(self.A)
        self.player.finish()
        self._idle()
        self._sequence(self.T)

    def test_muting_in_the_middle_ends_it_also_from_another_device(self):
        # Another device only creates the file. The content is the same as before, in the same
        # second: what counts is that the file is new
        self._speaker()
        mute = self.dir / self.s.MUTE
        for muted_before in (False, True):
            with self.subTest(muted_before=muted_before):
                mute.unlink(missing_ok=True)
                if muted_before:
                    mute.write_text("0\n", encoding="utf-8")
                self._select()
                self._sounds(self.T)
                new = mute.with_name("new")
                new.write_text("0\n", encoding="utf-8")
                os.replace(new, mute)
                self._idle()
        self._sequence(self.T, self.T)

    def test_muting_while_still_computing_empties_the_buffer(self):
        # No stop comes from another device. If the rest stayed in the buffer, it would sound
        # before the next answer
        self._speaker()
        self.gate.clear()
        # Three sentences: before the third the speaker looks, not only while draining
        self._select(f"{self.T}\n\n{self.U}\n\n{self.B}")
        self._until(lambda: self.computed == [self.T])
        self.gate.set()
        self.gate.clear()
        self._until(lambda: self.computed == [self.T, self.U])
        self.player.start_stream()
        self.player.sounds()
        (self.dir / self.s.MUTE).write_text("0\n", encoding="utf-8")
        text = self.service.current
        self.gate.set()
        self.assertTrue(text.done.wait(5))
        self.assertEqual((self.player.buffered_samples(), self.player.stream), (0, None))

    def test_without_headphones(self):
        self._speaker()
        (self.dir / self.s.HEADPHONES_ONLY).touch()
        checks = []
        self.player.start_stream = lambda real=self.player.start_stream: (
            self.service._output_check(), checks.append(1), real())
        # Without waiting for an answer of the watch too: the deadline is longer than that of the test
        with unittest.mock.patch.object(self.s, "OUTPUT_WAIT", 30.0):
            self._select()
            self._sounds(self.T)
            self.player.finish()
            self._idle()
        with unittest.mock.patch.object(self.s, "OUTPUT_WAIT", 0.0):
            self._speak(self.A)
            self._idle()
        self._sequence(self.T)
        self.assertEqual(checks, [1])

    def test_pause_by_hand_ends_and_the_paused_answer_follows(self):
        for computing in (False, True):
            with self.subTest(computing=computing):
                self.service.end.clear()
                self.player = SoundingPlayer()
                self.computed.clear()
                if computing:
                    self.gate.clear()
                self._speaker()
                self._speak(self.A)
                if computing:
                    self._until(lambda: self.computed == [self.A])
                else:
                    self._sounds(self.A)
                self.assertTrue(self.service._handle({"cmd": "pause", "action": "on"})["pause"])
                self._select()
                self.gate.set()
                self._sounds(self.T)
                self.assertEqual(self.service.pause_reasons, set())
                self.player.finish()
                self._sounds(self.A)
                self.player.finish()
                self._idle()
                self._speaker_end(self.workers[-1])

    def test_pause_and_stop_after_the_click_during_a_delivery(self):
        self.gate.clear()
        self._speaker()
        a, b = self.s.socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)

        def read_along():
            while b.recv(65536):
                pass
        threading.Thread(target=read_along, daemon=True).start()
        worker = threading.Thread(target=self._speak, args=(self.A, "far"), daemon=True,
                                  kwargs={"deliver": True})
        with unittest.mock.patch.object(self.service, "_handle",
                                        lambda request, real=self.service._handle:
                                        real(request, a)):
            worker.start()
            self._until(lambda: self.computed == [self.A])
        self._select()
        delivery = self.service.current
        self.assertTrue(self.service._handle({"cmd": "pause", "action": "on"})["pause"])
        self.gate.set()
        self._until(lambda: self.s.SELECTED not in self.service.pause_reasons)
        self.assertFalse(delivery.abort.is_set())  # not cut off
        self.assertEqual(self.service.pause_reasons, {self.s.HAND})  # later than the click
        self.assertEqual([x.text for x in self._order()], [self.T])
        reply = self.service._handle({"cmd": "stop", "source": "key",
                                      "else_current": True})
        self.assertEqual(reply["hit"], "current")
        self.service._handle({"cmd": "pause", "action": "off"})
        self._idle()
        self._sequence()

    def test_key_stop_hits_the_waiting_text(self):
        self.gate.clear()
        self._speaker()
        self._speak(self.A)
        self._until(lambda: self.computed == [self.A])
        self._select()
        reply = self.service._handle({"cmd": "stop", "source": "key",
                                      "else_current": True})
        self.assertEqual(reply["hit"], "current")
        self.gate.set()
        self._sounds(self.A)
        self.player.finish()
        self._idle()
        self._sequence(self.A)

    def test_stop_only_for_selected_text(self):
        self._speaker()
        stop = {"cmd": "stop", "source": self.s.SELECTED_SOURCE, "selected": True}
        self._speak(self.A)
        self._sounds(self.A)
        self.assertEqual(self.service._handle(stop)["selected"], "none")
        self.assertFalse(self.service.current.abort.is_set())
        self._select()
        self._sounds(self.T)
        self.assertEqual(self.service._handle(stop)["selected"], "ended")
        self._idle()
        # A service that does not know the field hits nothing with the source
        del stop["selected"]
        self._speak(self.B)
        self._sounds(self.B)
        self.assertEqual(self.service._handle(stop)["hit"], "none")
        self.player.finish()
        self._idle()

    def test_busy_microphone_is_rejected_with_the_name(self):
        self.switch.write_text("", encoding="utf-8")
        self._occupy()
        # The watch rests: the last job is long ago, and it does not run here at all
        self.service.active = time.monotonic() - 1000
        reply = self._speak(self.T, selected=True)
        self.assertFalse(reply["ok"])
        self.assertIn("VoiceMemos", reply["error"].replace(" ", "").replace("Voice-Memos",
                                                                            "VoiceMemos"))
        self.assertEqual((self._order(), self.service.pause), ([], False))
        self.assertFalse(self.service._accepted)
        # If the microphone does not answer in the pause, what the watch knew last applies
        self.service._pause_begin(["zoom.us"])
        self.query.device = None
        self.assertIn("zoom.us", self._speak(self.T, selected=True)["error"])
        # After the dictation the pause still runs on: the text only waits for that end
        self._free()
        self.assertEqual(self._select(), "accepted")
        self.assertEqual([a.text for a in self._order()], [self.T])
        self.assertIn(self.s.MICROPHONE, self.service.pause_reasons)

    def test_microphone_without_the_switch(self):
        self._occupy()
        self.assertEqual(self._select(), "accepted")
        self.assertEqual(self.query.device_asks, 0)

    def test_microphone_does_not_answer(self):
        self.switch.write_text("", encoding="utf-8")
        hold = threading.Event()
        self.addCleanup(hold.set)
        self.query.device_running = lambda: hold.wait(5)
        with unittest.mock.patch.object(self.s, "MICROPHONE_AHEAD", 0.05), \
                self.assertLogs("speech_service", "WARNING"):
            self.assertEqual(self._select(), "accepted")

    def test_microphone_comes_on_top(self):
        self.gate.clear()
        self._speaker()
        self._speak(self.A)
        self._until(lambda: self.computed == [self.A])
        self._select()
        self.service._pause_begin(["zoom.us"])
        self.service.microphone_confirmed = time.monotonic()
        self.gate.set()
        self._until(lambda: self.service.pause_reasons == {self.s.MICROPHONE})
        state = json.loads(self.service.state_file().read_text(encoding="utf-8"))
        self.assertEqual(state["microphone_busy"], ["zoom.us"])
        self.service._pause_end("microphone free")
        self._sounds(self.T)
        self.player.finish()
        self._sounds(self.A)
        self.player.finish()
        self._idle()
        self._sequence(self.T, self.A)

    def test_question_interrupts_only_with_the_switch(self):
        let_finish_off(self.dir)
        self._speaker()
        self._select(f"{self.T}\n\n{self.U}")
        self._sounds(self.T, self.U)
        self.service.jobs.put(self.s.Job(  # an older paused answer
            text=self.A, plan=[(self.A, True)], continuation=True, voice="narrator", tempo=1.0,
            keep_breath=True, round=self.service.round, source="a", number=0))
        self._speak(self.F, "c", priority=True)
        self._until(lambda: len(self.player.audio_buffer) == 1)
        self.player.finish()
        self._sounds(self.F)
        self.player.finish()
        self._sounds(self.U)
        self.player.finish()
        self._sounds(self.A)
        self.player.finish()
        self._idle()
        self._sequence(self.T, self.U, self.F, self.U, self.A)

    def test_foreign_player_does_not_push_in_between(self):
        holder = self._holder()
        self._speaker()
        self._select()
        self.assertIsNotNone(holder.wait(5))  # ended, as in the pause for the microphone
        seen = []
        real = self.service.device_lock.release
        with unittest.mock.patch.object(
                self.service.device_lock, "release",
                lambda name: (real(name), seen.append(self.service.device_lock.holders.copy()))):
            self._sounds(self.T)
            self.assertNotIn(set(), seen)
        self.assertEqual(self.service.device_lock.holders, {"job"})
        self.player.finish()
        self._idle()

    def test_last_output_and_log_stay_without_the_text(self):
        self._speaker()
        self._speak(self.A)
        self._sounds(self.A)
        self.player.finish()
        self._idle()
        before = self.s.LAST_PCM.read_bytes()
        self.assertTrue(before)
        without_audio = unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                                   return_value=None)
        with self.assertLogs("speech_service", "INFO") as log:
            self._select()
            self._sounds(self.T)
            self.player.finish()
            self._idle()
            with without_audio:  # chunk skipped: one of the lines that otherwise name the sentence
                self._select()
                self._idle()
        self.assertEqual(self.s.LAST_PCM.read_bytes(), before)
        self.assertIn("Chunk skipped: (65 characters)", "\n".join(log.output))
        self.assertNotIn(self.T[:15], "\n".join(log.output))

    def test_expired_without_the_wording(self):
        self._select()
        (a,) = self._order()
        a.waiting_since -= self.s.MICROPHONE_MAX + 1
        with self.assertLogs("speech_service", "INFO") as log:
            self.service._pause_clean_up()
        self.assertTrue(a.done.is_set())
        self.assertNotIn(self.T[:15], "\n".join(log.output))

    def test_load_error_after_the_acceptance(self):
        go_on = threading.Event()
        self.addCleanup(go_on.set)

        def load():
            go_on.wait(5)
            raise RuntimeError("no model")

        with self.assertLogs("speech_service", "ERROR"):
            self._speaker(load)
            self._select()
            (a,) = self._order()
            self.assertTrue(self._busy_for_others())
            go_on.set()
            self.assertTrue(a.done.wait(5))
        self._until(lambda: not self.service.device_lock.holders)
        self.assertEqual((self.service.pause, a.result["error"]), (False, self.service.error))
        self.assertFalse(self._busy_for_others())

    def test_rejected_without_audio_output(self):
        self.service.without_sound = True
        reply = self._speak(self.T, selected=True)
        self.assertFalse(reply["ok"])
        self.assertIn("audio output", reply["error"])
        self.assertEqual(self._order(), [])

    def test_hang_while_making_room_is_noticed(self):
        a = self.service.in_progress = self.s.Job(text=self.A, voice="narrator", tempo=1.0,
                                                  keep_breath=True, round=0)
        self.service._progress = time.monotonic() - self.s.standstill.PROGRESS_DEADLINE - 1
        self._select()
        self.assertEqual(self.service._standstill()["call"], "job")
        self.assertIsNone(a.target)
        self.service._pause_begin([], self.s.HAND)
        self.assertIsNone(self.service._standstill())

    def test_handover_to_a_successor(self):
        self._speak(self.A)
        self._select()
        open_ones = self.service._open_jobs()
        self.assertEqual([a["text"] for a in open_ones], [self.A, self.T])
        new = self.s.Service(self.dir / "new.sock", 60)
        with unittest.mock.patch.object(self.s.standstill, "take_over",
                                        return_value={"jobs": open_ones}):
            new._take_from_predecessor()
        self.assertFalse(new.pause)
        with new.jobs.mutex:
            self.assertEqual([a.text for a in new.jobs.queue], [self.T, self.A])

    def test_acceptance_says_whether_the_model_is_still_loading(self):
        for state, loading in (("loading", True), ("ready", False)):
            with self.subTest(state=state):
                self.service.state = state
                reply = self._speak(f"{self.T} {state}", "selected-1", selected=True)
                self.assertEqual((reply["selected"], reply["loading"]), ("accepted", loading))

    def test_incompatible_fields(self):
        for name, value in (("priority", True), ("interim", 1)):
            with self.subTest(field=name):
                self.assertFalse(self._speak(self.T, selected=True, **{name: value})["ok"])
        self.assertFalse(self._speak(self.T, selected="yes")["ok"])

    def _call(self, *arguments, reply=None, text: str = "Hello world.") -> tuple:
        """main() up to sending: (exit, stdout, request sent, messages)."""
        out = io.StringIO()
        with unittest.mock.patch.object(sys, "argv", ["speech_service.py", *arguments]), \
                unittest.mock.patch.object(sys, "stdin", io.StringIO(text)), \
                unittest.mock.patch.object(self.s, "service_start", return_value=True), \
                unittest.mock.patch.object(self.s, "_reachable", return_value=True), \
                unittest.mock.patch.object(self.s, "_missed_end") as missed, \
                unittest.mock.patch.object(self.s, "send", return_value=reply) as send, \
                unittest.mock.patch.object(self.s.log, "error") as error, \
                contextlib.redirect_stdout(out):
            rc = self.s.main()
        self.missed = missed.called
        return (rc, out.getvalue().strip(), send.call_args and send.call_args.args[0],
                " ".join(str(z.args) for z in error.call_args_list))

    def test_caller(self):
        accepted = {"ok": True, "selected": "accepted"}
        # Muted projects and solo do not apply, even if the environment names one
        with unittest.mock.patch.dict(os.environ, {self.s.PROJECT_VARIABLE: "x",
                                                   self.s.ORIGIN_VARIABLE: "x"}), \
                unittest.mock.patch.object(self.s, "_project_muted", return_value=True), \
                unittest.mock.patch.object(self.s, "_solo_silences", return_value=True):
            rc, out, request, _ = self._call("--selected", "-", reply=accepted,
                                             text="A selec-\nted text.")
        self.assertEqual((rc, out, request["selected"], request["text"]),
                         (0, "accepted", True, "A selected text."))
        self.assertEqual(self._call("--selected", "-", reply={**accepted, "loading": True})[1],
                         "accepted, model loading")
        self.assertNotIn("project", request)
        self.assertTrue(self.missed)
        # A service from before the update skips the field
        rc, out, _, message = self._call("--selected", reply={"ok": True, "queue": 1})
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("--quit", message)
        rc, out, _, _ = self._call("--selected", reply={"ok": True, "selected": "ended"})
        self.assertEqual((rc, out), (0, "ended"))
        # Rejected: playing the missed answers goes on
        rc, out, _, message = self._call("--selected", reply={
            "ok": False, "error": "Microphone in use by zoom.us"})
        self.assertEqual((rc, out, self.missed), (1, "", False))
        self.assertIn("zoom.us", message)
        rc, out, request, _ = self._call("--stop", "--selected",
                                         reply={"ok": True, "selected": "ended"})
        self.assertEqual((rc, out, request["source"]), (0, "ended", self.s.SELECTED_SOURCE))
        rc, out, _, _ = self._call("--stop", "--selected",
                                   reply={"ok": True, "hit": "none"})
        self.assertEqual((rc, out), (0, "none"))

    def test_caller_rejects_a_text_that_is_too_long(self):
        for length, rc in ((self.s.SELECTED_MAX, 0), (self.s.SELECTED_MAX + 1, 1)):
            with self.subTest(length=length):
                self.assertEqual(self._call("--selected", text="x" * length, reply={
                    "ok": True, "selected": "accepted"})[0], rc)

    def test_caller_rejects_other_ways(self):
        for arguments in (("--deliver",), ("--file",), ("--wait",), ("--priority",),
                          ("--fixed", "x"), ("--supersede", "5"),
                          ("--interim", "5"), ("--stop", "--source", "a")):
            with self.subTest(arguments=arguments), contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as end:
                self._call("--selected", *arguments)
            self.assertEqual(end.exception.code, 2)


@unittest.skipUnless(MLX_AUDIO, "mlx-audio missing (only in the .venv on the Mac)")
class PriorityWithRealPlayer(unittest.TestCase):
    """_pause against the AudioPlayer of mlx-audio itself: the callback replaces a started
    sentence by a slice (a new object) and removes one played entirely. If an update of
    mlx-audio breaks these assumptions, the test fails."""

    def setUp(self):
        import speech_service
        dir = Path(tempfile.mkdtemp(prefix="realplayer"))
        self.addCleanup(shutil.rmtree, dir, ignore_errors=True)
        let_finish_off(dir)
        patch = unittest.mock.patch.object(speech_service, "LAST_PCM", dir / "last.pcm")
        patch.start()
        self.addCleanup(patch.stop)

    def _case(self, played: int) -> tuple:
        import numpy as np
        import speech_service

        class NoDevice(real_player()):
            def start_stream(self):
                self.playing = True

            def stop_stream(self, *, abort=False):
                self.playing = False

        service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        player = service.player = NoDevice(sample_rate=speech_service.qwen.SAMPLE_RATE)
        sentences = [("one", False), ("two", False), ("three", True)]
        enqueued = []
        for sentence, end in sentences:
            sound = np.ones(1000, np.float32)
            player.queue_audio(sound)
            enqueued.append([sound, sentence, end, False])
        player.callback(np.zeros((played, 1), np.float32), played, None, None)
        a = speech_service.Job(text="x", voice="narrator", tempo=1.0, keep_breath=True,
                               round=service.round, source="a")
        service.jobs.put(speech_service.Job(text="Question.", voice="narrator", tempo=1.0,
                                            keep_breath=True, round=service.round, source="b",
                                            priority=True))
        self.assertTrue(service._pause(a, [], enqueued))
        with service.jobs.mutex:
            rest = list(service.jobs.queue)[1]
        return len(player.audio_buffer), [e[:2] for e in rest.plan]

    def _pause(self, played: int) -> tuple:
        """Like _case, but the pause while the microphone is busy: it takes the started
        sentence back too, recognized by the slice (base) of its audio in the buffer."""
        import numpy as np
        import speech_service

        class NoDevice(real_player()):
            def start_stream(self):
                self.playing = True

            def stop_stream(self, *, abort=False):
                self.playing = False

        service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        player = service.player = NoDevice(sample_rate=speech_service.qwen.SAMPLE_RATE)
        service._enqueued = []
        for sentence in ("one", "two", "three"):
            sound = np.ones(1000, np.float32)
            player.queue_audio(sound)
            service._enqueued.append([sound, sentence, False, False, False])
        player.callback(np.zeros((played, 1), np.float32), played, None, None)
        with service._player_lock:
            service._buffer_take_back()
        return len(player.audio_buffer), [e[1] for e in service._enqueued if e[4]]

    def test_started_sentence_stays_an_untouched_one_goes_back(self):
        # One test, not two: without mlx-audio (CI) it skips itself, and lint.yml counts that
        with self.subTest("started"):
            self.assertEqual(self._case(300), (1, [("two", False), ("three", True)]))
        with self.subTest("played entirely, the next one untouched"):
            self.assertEqual(self._case(1000), (0, [("two", False), ("three", True)]))
        with self.subTest("Pause: the started sentence comes back along"):
            self.assertEqual(self._pause(300), (0, ["one", "two", "three"]))
        with self.subTest("Pause: one played entirely does not"):
            self.assertEqual(self._pause(1000), (0, ["two", "three"]))


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class ForeignHistory(unittest.TestCase):
    """Jobs of other devices (over ssh, with source) are written by the call with --deliver into
    the history of this computer, via history_note from the hook script. HOME in the test dir."""

    def setUp(self):
        import speech_service
        self.s = speech_service
        self.tmp = Path(tempfile.mkdtemp(prefix="foreign"))
        self.dir = self.tmp / ".cache" / "voicemill" / "history"
        environment = {k: v for k, v in os.environ.items() if k != speech_service.HISTORY_NOTED}
        self.env = unittest.mock.patch.dict(os.environ, {**environment, "HOME": str(self.tmp),
                                                         "SSH_CONNECTION": "192.0.2.2 5 192.0.2.1 22"},
                                            clear=True)
        self.env.start()
        # As in the real call: the hook script is not imported yet (on 2026-12-01 it worked
        # upstream only in the test, because test_claude_code had loaded it already)
        self.modules = unittest.mock.patch.dict(sys.modules)
        self.modules.start()
        sys.modules.pop("claude_speak", None)

    def tearDown(self):
        self.modules.stop()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _entries(self) -> list[dict]:
        return [json.loads(p.read_text(encoding="utf-8")) for p in self.dir.glob("*.json")]

    def test_job_of_another_device(self):
        self.s.note_foreign_job(" Hello. ", "lecturer", "session-b", "From My Project.")
        [entry] = self._entries()
        self.assertEqual({k: entry[k] for k in ("project", "voice", "source", "text", "silent")},
                         {"project": "My Project", "voice": "lecturer", "source": "session-b",
                          "text": "Hello.", "silent": ""})
        # Without announcement (SPEAK_ANNOUNCE=0 there) only the project is missing
        self.s.note_foreign_job("Two.", "colleague", "session-b", "")
        self.assertEqual(sorted(e["project"] for e in self._entries()), ["", "My Project"])

    def test_only_over_ssh_with_source_and_not_from_own_hook(self):
        self.s.note_foreign_job("Sample.", "colleague", "", "")
        with unittest.mock.patch.dict(os.environ, {self.s.HISTORY_NOTED: "1"}):
            self.s.note_foreign_job("Hook.", "colleague", "abc", "From X.")
        del os.environ["SSH_CONNECTION"]
        self.s.note_foreign_job("Local.", "colleague", "abc", "From X.")
        self.assertEqual(self._entries(), [])

    def test_replay_from_the_history_no_new_entry(self):
        # replay N on the other device: --deliver over ssh with the source that the hook script
        # sets when rendering anew. The value comes from the hook script itself, so that the test
        # notices constants drifting apart
        spec = importlib.util.spec_from_file_location("claude_speak", self.s.HISTORY_SCRIPT)
        hook = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = hook
        spec.loader.exec_module(hook)
        for source in (hook.HISTORY_SOURCE, hook.MISSED_SOURCE):
            argv = ["speech_service.py", "--deliver", "--source", source, "Hello."]
            with self.subTest(source=source), unittest.mock.patch.object(sys, "argv", argv), \
                    unittest.mock.patch.object(self.s, "service_start", return_value=True), \
                    unittest.mock.patch.object(self.s, "receive", return_value=0) as receive:
                self.assertEqual(self.s.main(), 0)
                receive.assert_called_once()
                self.assertEqual(self._entries(), [])

    def test_missing_hook_script_costs_only_the_entry(self):
        with unittest.mock.patch.object(self.s, "HISTORY_SCRIPT", self.tmp / "missing.py"), \
                self.assertLogs("speech_service", "WARNING"):
            self.s.note_foreign_job("Hello.", "colleague", "abc", "From X.")
        self.assertEqual(self._entries(), [])

    def test_deliver_writes_before_the_audio(self):
        argv = ["speech_service.py", "--deliver", "--source", "abc", "--announce", "From Notes.",
                "Hello."]
        with unittest.mock.patch.object(sys, "argv", argv), \
                unittest.mock.patch.object(self.s, "service_start", return_value=True), \
                unittest.mock.patch.object(self.s, "receive", return_value=0) as receive:
            self.assertEqual(self.s.main(), 0)
        receive.assert_called_once()
        self.assertEqual([(e["project"], e["text"]) for e in self._entries()],
                         [("Notes", "Hello.")])

    def test_interim_sentence_is_marked_in_the_history(self):
        # Both ways another device takes: the variable in front of the call and --interim. Plus the
        # three places at which the call writes the entry
        def call(text, *options, environment=None, **replacement):
            argv = ["speech_service.py", "--deliver", "--source", "abc", *options, text]
            replacement = {"_project_muted": False, "_solo_silences": False, **replacement}
            with unittest.mock.patch.object(sys, "argv", argv), \
                    unittest.mock.patch.dict(os.environ, environment or {}), \
                    unittest.mock.patch.object(self.s, "service_start", return_value=True), \
                    unittest.mock.patch.object(self.s, "receive", return_value=0), \
                    unittest.mock.patch.multiple(self.s, **{
                        name: unittest.mock.Mock(return_value=value)
                        for name, value in replacement.items()}):
                self.s.main()

        variable = {self.s.INTERIM_VARIABLE: "1700000000000"}
        call("Answer.")
        call("Variable.", environment=variable)
        call("Option.", "--interim", "1700000000000")
        call("Muted.", environment={**variable, self.s.PROJECT_VARIABLE: "x"}, _project_muted=True)
        call("Solo.", environment={**variable, self.s.ORIGIN_VARIABLE: "x"}, _solo_silences=True)
        self.assertEqual({e["text"]: (e.get("interim", False), e["silent"])
                          for e in self._entries()},
                         {"Answer.": (False, ""), "Variable.": (True, ""), "Option.": (True, ""),
                          "Muted.": (True, "project"), "Solo.": (True, "solo")})


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class ProjectMuted(ForeignHistory):
    """Projects muted for a while: only a call with the mark SPEAK_PROJECT stays silent, before
    the service starts; the service drops a queued job when taking it. Inherits environment and
    history from ForeignHistory, not its tests."""

    def setUp(self):
        super().setUp()
        self.file = self.tmp / ".cache" / "voicemill" / self.s.MUTED_PROJECTS
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(f"{int(time.time()) + 600}\tDta agent\n", encoding="utf-8")
        patch = unittest.mock.patch.object(self.s, "LAST_PCM", self.file.with_name("last.pcm"))
        patch.start()
        self.addCleanup(patch.stop)

    # The inherited tests would otherwise run twice
    test_job_of_another_device = None
    test_only_over_ssh_with_source_and_not_from_own_hook = None
    test_replay_from_the_history_no_new_entry = None
    test_missing_hook_script_costs_only_the_entry = None
    test_deliver_writes_before_the_audio = None
    test_interim_sentence_is_marked_in_the_history = None

    def _main(self, *argv: str, project: str | None = None):
        environment = {self.s.PROJECT_VARIABLE: project} if project is not None else {}
        with unittest.mock.patch.object(sys, "argv", ["speech_service.py", *argv]), \
                unittest.mock.patch.dict(os.environ, environment), \
                unittest.mock.patch.object(self.s, "service_start", return_value=True) as start, \
                unittest.mock.patch.object(self.s, "receive", return_value=0) as receive:
            return self.s.main(), start, receive

    def test_key_as_in_the_hook_script(self):
        hook = self.s._hook_module()
        for name in ("dta-agent", "Dta agent", "DTA_Agent", "a--b", " x  y "):
            self.assertEqual(self.s._project_key(name), hook.project_key(name))
        self.assertEqual((hook.MUTED_PROJECTS, hook.PROJECT_VARIABLE, hook.MUTED_PROJECT_RC,
                          hook.SILENT_PROJECT),
                         (self.s.MUTED_PROJECTS, self.s.PROJECT_VARIABLE,
                          self.s.MUTED_PROJECT_RC, self.s.SILENT_PROJECT))

    def test_muted_project_over_ssh(self):
        rc, start, receive = self._main("--deliver", "--source", "abc", "--announce", "From X.",
                                        "Hello.", project="dta-agent")
        self.assertEqual(rc, self.s.MUTED_PROJECT_RC)
        start.assert_not_called()
        receive.assert_not_called()
        [entry] = self._entries()
        self.assertEqual((entry["project"], entry["silent"], entry["text"]),
                         ("dta-agent", "project", "Hello."))

    def test_without_mark_or_other_project_normal(self):
        for project in (None, "", "notes"):
            rc, start, receive = self._main("--deliver", "--source", "abc", "Hello.",
                                            project=project)
            self.assertEqual(rc, 0, project)
            start.assert_called_once()
            request = receive.call_args.args[0]
            self.assertEqual(request.get("project"), project or None, project)
        # The history takes the name from the mark before the announcement
        self.assertIn("notes", [e["project"] for e in self._entries()])

    def test_dropped_in_the_queue(self):
        # Unmuted at the call, then muted: the service drops the job without audio, the call
        # reports it with MUTED_PROJECT_RC and notes its entry
        deadline = int(time.time()) + 600

        def dropped(request, output, counted):
            self.file.write_text(f"{deadline}\tnotes\n", encoding="utf-8")
            return 0

        def with_sound(request, output, counted):
            counted.append(4800)
            return 0

        for receiving, expected, silent in ((dropped, self.s.MUTED_PROJECT_RC, "project"),
                                            (with_sound, 0, "")):
            for p in self.dir.glob("*.json"):
                p.unlink()
            self.file.write_text("", encoding="utf-8")
            argv = ["speech_service.py", "--deliver", "--source", "abc", "Hello."]
            with unittest.mock.patch.object(sys, "argv", argv), \
                    unittest.mock.patch.dict(os.environ, {self.s.PROJECT_VARIABLE: "notes"}), \
                    unittest.mock.patch.object(self.s, "service_start", return_value=True), \
                    unittest.mock.patch.object(self.s, "receive", side_effect=receiving):
                self.assertEqual(self.s.main(), expected)
            [entry] = self._entries()
            self.assertEqual(entry["silent"], silent)

    def test_expired_deadline_sounds(self):
        self.file.write_text(f"{int(time.time()) - 1}\tDta agent\n", encoding="utf-8")
        rc, start, _ = self._main("--deliver", "--source", "abc", "Hello.", project="dta-agent")
        self.assertEqual(rc, 0)
        start.assert_called_once()

    def test_status_names_the_speaking_project(self):
        service = self.s.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        self.assertEqual(service._speaking_project(), "")
        hook = self.s._hook_module()
        for project, announce, expected in (("dta-agent", "", "Dta agent"),
                                            ("", "From Notes.", "Notes"), ("", "", "")):
            service.current = self.s.Job(text="Hello.", voice="narrator", tempo=1.0,
                                         keep_breath=True, round=service.round, source="abc",
                                         announce=announce, project=project)
            service.speaking = True
            self.assertEqual(service._speaking_project(), expected, (project, announce))
            if project:
                self.assertEqual(self.s._project_display(project), hook.project_display(project))
        service.speaking = False
        self.assertEqual(service._speaking_project(), "")

    def test_service_drops_queued_job(self):
        service = self.s.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        job = self.s.Job(text="Hello.", voice="narrator", tempo=1.0, keep_breath=True,
                         round=service.round, source="abc", project="Dta agent")
        self.assertTrue(service._project_silent(job))
        self.assertTrue(job.done.is_set())
        self.assertTrue(job.result["aborted"])
        without = self.s.Job(text="Hello.", voice="narrator", tempo=1.0, keep_breath=True,
                             round=service.round, source="abc")
        self.assertFalse(service._project_silent(without))

    def test_service_starts_without_mark(self):
        with unittest.mock.patch.dict(os.environ, {self.s.PROJECT_VARIABLE: "notes"}), \
                unittest.mock.patch.object(self.s.subprocess, "Popen") as popen:
            popen.return_value.wait.return_value = 0
            self.s._service_process(None)
        self.assertNotIn(self.s.PROJECT_VARIABLE, popen.call_args.kwargs["env"])

    def test_options_for_the_hook_script(self):
        with unittest.mock.patch.object(sys, "argv", ["speech_service.py", "--projects"]), \
                unittest.mock.patch("builtins.print") as output:
            self.assertEqual(self.s.main(), 0)
        entries = json.loads(output.call_args.args[0])
        self.assertEqual([p["name"] for p in entries["projects"]], ["Dta agent"])
        deadline = str(int(time.time()) + 900)
        with unittest.mock.patch.object(sys, "argv", ["speech_service.py", "--project-mute",
                                                      "notes", deadline]), \
                unittest.mock.patch("builtins.print") as output:
            self.assertEqual(self.s.main(), 0)
        self.assertIn("notes muted until", output.call_args.args[0])
        self.assertIn(f"{deadline}\tnotes", self.file.read_text(encoding="utf-8"))
        with unittest.mock.patch.object(sys, "argv", ["speech_service.py", "--project-mute",
                                                      "notes", "soon"]):
            self.assertEqual(self.s.main(), 1)
        with unittest.mock.patch.object(sys, "argv", ["speech_service.py", "--project-unmute",
                                                      "notes"]), \
                unittest.mock.patch("builtins.print"):
            self.assertEqual(self.s.main(), 0)
        self.assertNotIn("notes", self.file.read_text(encoding="utf-8"))
        with unittest.mock.patch.object(sys, "argv", ["speech_service.py", "--projects-unmute"]), \
                unittest.mock.patch("builtins.print"):
            self.assertEqual(self.s.main(), 0)
        self.assertFalse(self.file.exists())


class Solo(ForeignHistory):
    """Solo: a call with a project (SPEAK_ORIGIN, from a hook without solo SPEAK_PROJECT) that is
    not in the list stays silent before the service starts; the service drops a queued job when
    taking it, and a silent priority job pauses nothing. Inherits environment and history from
    ForeignHistory, not its tests."""

    def setUp(self):
        super().setUp()
        self.file = self.tmp / ".cache" / "voicemill" / self.s.SOLO_PROJECTS
        self.file.parent.mkdir(parents=True, exist_ok=True)
        let_finish_off(self.file.parent)
        self.file.write_text(f"{int(time.time()) + 600}\tDta agent\n", encoding="utf-8")
        patch = unittest.mock.patch.object(self.s, "LAST_PCM", self.file.with_name("last.pcm"))
        patch.start()
        self.addCleanup(patch.stop)

    # The inherited tests would otherwise run twice
    test_job_of_another_device = None
    test_only_over_ssh_with_source_and_not_from_own_hook = None
    test_replay_from_the_history_no_new_entry = None
    test_missing_hook_script_costs_only_the_entry = None
    test_deliver_writes_before_the_audio = None
    test_interim_sentence_is_marked_in_the_history = None

    def _main(self, *argv: str, **environment: str):
        with unittest.mock.patch.object(sys, "argv", ["speech_service.py", *argv]), \
                unittest.mock.patch.dict(os.environ, environment), \
                unittest.mock.patch.object(self.s, "service_start", return_value=True) as start, \
                unittest.mock.patch.object(self.s, "receive", return_value=0) as receive:
            return self.s.main(), start, receive

    def _job(self, service, **fields):
        return self.s.Job(text="Hello.", voice="narrator", tempo=1.0, keep_breath=True,
                          round=service.round, source="abc", **fields)

    def test_constants_as_in_the_hook_script(self):
        hook = self.s._hook_module()
        self.assertEqual((hook.SOLO_PROJECTS, hook.ORIGIN_VARIABLE, hook.SOLO_RC,
                          hook.SILENT_SOLO),
                         (self.s.SOLO_PROJECTS, self.s.ORIGIN_VARIABLE, self.s.SOLO_RC,
                          self.s.SILENT_SOLO))
        # The same rule: latest deadline, key as with the project
        now = int(time.time())
        self.file.write_text(f"{now - 5}\ta\n{now + 600}\tDta agent\n", encoding="utf-8")
        for name in ("a", "dta-agent", "b", ""):
            self.assertEqual(self.s._solo_silences(name), hook.solo_silences(name), name)

    def test_origin_outside_over_ssh(self):
        rc, start, receive = self._main("--deliver", "--source", "abc", "--announce", "From B.",
                                        "Which color?", SPEAK_ORIGIN="b")
        self.assertEqual(rc, self.s.SOLO_RC)
        start.assert_not_called()
        receive.assert_not_called()
        [entry] = self._entries()
        self.assertEqual((entry["project"], entry["silent"], entry["text"]),
                         ("b", "solo", "Which color?"))

    def test_hook_without_solo_gets_the_known_code(self):
        # Only the mark of a finished answer: silent, but with MUTED_PROJECT_RC
        rc, start, _ = self._main("--deliver", "--source", "abc", "Hello.", SPEAK_PROJECT="b")
        self.assertEqual(rc, self.s.MUTED_PROJECT_RC)
        start.assert_not_called()
        self.assertEqual(self._entries()[0]["silent"], "solo")

    def test_in_the_solo_without_project_or_expired_normal(self):
        for environment in ({"SPEAK_ORIGIN": "dta-agent"}, {}, {"SPEAK_ORIGIN": ""}):
            rc, start, receive = self._main("--deliver", "--source", "abc", "Hello.",
                                            **environment)
            self.assertEqual(rc, 0, environment)
            start.assert_called_once()
            self.assertEqual(receive.call_args.args[0].get("origin"),
                             environment.get("SPEAK_ORIGIN") or None, environment)
        self.file.write_text(f"{int(time.time()) - 1}\tDta agent\n", encoding="utf-8")
        rc, start, _ = self._main("--deliver", "--source", "abc", "Hello.", SPEAK_ORIGIN="b")
        self.assertEqual(rc, 0)

    def test_dropped_in_the_queue(self):
        def dropped(request, output, counted):
            self.file.write_text(f"{int(time.time()) + 600}\tDta agent\n", encoding="utf-8")
            return 0

        self.file.write_text("", encoding="utf-8")
        argv = ["speech_service.py", "--deliver", "--source", "abc", "Hello."]
        with unittest.mock.patch.object(sys, "argv", argv), \
                unittest.mock.patch.dict(os.environ, {self.s.ORIGIN_VARIABLE: "b"}), \
                unittest.mock.patch.object(self.s, "service_start", return_value=True), \
                unittest.mock.patch.object(self.s, "receive", side_effect=dropped):
            self.assertEqual(self.s.main(), self.s.SOLO_RC)
        [entry] = self._entries()
        self.assertEqual(entry["silent"], "solo")

    def test_service_drops_a_continuation_too(self):
        service = self.s.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        job = self._job(service, origin="b")
        self.assertTrue(service._project_silent(job))
        self.assertTrue(job.result["aborted"])
        self.assertFalse(service._project_silent(self._job(service, origin="dta-agent")))
        self.assertFalse(service._project_silent(self._job(service)))
        # An older hook: only the mark of a finished answer
        self.assertTrue(service._project_silent(self._job(service, project="b")))
        # The continuation of a paused answer keeps the origin
        original = self._job(service, origin="b")
        with unittest.mock.patch.object(service, "jobs") as jobs, \
                unittest.mock.patch.object(service, "_priority_waiting", return_value=True):
            jobs.mutex = threading.Lock()
            jobs.queue = []
            self.assertTrue(service._pause(original, [("Two.", False)], []))
        continuation = jobs.put.call_args.args[0]
        self.assertEqual(continuation.origin, "b")

    def test_silent_priority_pauses_nothing(self):
        service = self.s.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        running = self._job(service, origin="dta-agent")
        waiting = self._job(service, origin="b", priority=True)
        waiting.source = "xyz"
        service.jobs.put(waiting)
        self.assertFalse(service._priority_waiting(running))
        self.file.unlink()
        self.assertTrue(service._priority_waiting(running))

    def test_status_names_the_origin(self):
        service = self.s.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        service.current = self._job(service, origin="dta-agent")
        service.speaking = True
        self.assertEqual(service._speaking_project(), "Dta agent")

    def test_service_starts_without_origin(self):
        with unittest.mock.patch.dict(os.environ, {self.s.ORIGIN_VARIABLE: "b"}), \
                unittest.mock.patch.object(self.s.subprocess, "Popen") as popen:
            popen.return_value.wait.return_value = 0
            self.s._service_process(None)
        self.assertNotIn(self.s.ORIGIN_VARIABLE, popen.call_args.kwargs["env"])

    def test_options_for_the_hook_script(self):
        def call(*argv: str):
            with unittest.mock.patch.object(sys, "argv", ["speech_service.py", *argv]), \
                    unittest.mock.patch("builtins.print") as output:
                rc = self.s.main()
            return rc, output.call_args.args[0] if output.call_args else ""

        deadline = int(time.time()) + 900
        rc, sentence = call("--project-solo", "notes", str(deadline))
        self.assertEqual(rc, 0)
        self.assertIn("solo for Dta agent and Notes", sentence)
        rc, _ = call("--project-solo", "b")
        self.assertEqual(rc, 0)
        self.assertEqual({z.split("\t")[0] for z in
                          self.file.read_text(encoding="utf-8").splitlines()}, {str(deadline)})
        self.assertEqual(call("--project-solo", "b", "soon")[0], 1)
        self.assertEqual(call("--project-solo", "b", "1", "2")[0], 1)
        self.assertEqual(call("--project-solo-off", "b")[0], 0)
        self.assertNotIn("\tb\n", self.file.read_text(encoding="utf-8"))
        rc, entries = call("--projects")
        self.assertEqual(json.loads(entries)["solo_until"], deadline)
        rc, sentence = call("--solo-off")
        self.assertEqual((rc, sentence), (0, "Conversation mode: solo ended, all projects speak "
                                             "again."))
        self.assertFalse(self.file.exists())


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class File(unittest.TestCase):
    """--file: the delivered sound lands as MP3 (via soundfile, without MP3 there as WAV) in the
    fixed directory, old files disappear. receive is replaced, no service runs."""

    def setUp(self):
        import speech_service
        self.s = speech_service
        self.dir = Path(tempfile.mkdtemp(prefix="files"))
        self.sound = (b"\x00\x10" * speech_service.qwen.SAMPLE_RATE)  # one second
        self.patches = [
            unittest.mock.patch.object(speech_service, "FILE_DIR", self.dir),
            unittest.mock.patch.object(speech_service, "receive",
                                       lambda request, out, **_: out.write(self.sound) and 0),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    @unittest.skipUnless(MP3, "libsndfile without MP3")
    def test_mp3_in_the_fixed_dir(self):
        # Without ffmpeg: soundfile writes the MP3 itself
        path = self.s.file_write({"cmd": "speak", "text": "Hello."})
        self.assertEqual(path.parent, self.dir)
        self.assertEqual(path.suffix, ".mp3")
        self.assertGreater(path.stat().st_size, 1000)

    def test_without_mp3_wav(self):
        import wave

        import soundfile
        with unittest.mock.patch.object(soundfile, "write", side_effect=RuntimeError("no MP3")), \
                self.assertLogs("speech_service", "WARNING"):
            path = self.s.file_write({"cmd": "speak", "text": "Hello."})
        self.assertEqual(path.suffix, ".wav")
        with wave.open(str(path)) as w:
            self.assertEqual(w.getnframes(), self.s.qwen.SAMPLE_RATE)

    def test_file_excludes_deliver_and_wait(self):
        # The check applies before the start of the service, no model is needed
        for option in ("--deliver", "--wait"):
            run = subprocess.run([sys.executable, str(REPO / "tools" / "speech_service.py"),
                                  "--file", option, "Hello."],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 1, option)
            self.assertIn("exclude each other", run.stderr)

    def test_old_files_disappear(self):
        old = self.dir / "speak-old.mp3"
        old.write_bytes(b"x")
        os.utime(old, (0, 0))
        self.dir.chmod(0o755)
        with unittest.mock.patch.object(self.s.subprocess, "run", side_effect=OSError("missing")):
            self.s.file_write({"cmd": "speak", "text": "Hello."})
        self.assertFalse(old.exists())
        if os.name == "posix":
            self.assertEqual(self.dir.stat().st_mode & 0o777, 0o700)


@unittest.skipUnless(DEPENDENCIES and os.name == "posix", "needs numpy, soundfile and Unix sockets")
class WholeSound(unittest.TestCase):
    """Calls via main against a real service in the same process: if a job breaks off in the middle
    of the text, the call ends with exit 1 instead of with half a file. Model, breath model and
    player are replaced."""

    TEXT = " ".join(f"This is the sentence number {n}, long enough for one chunk."
                    for n in ("one", "two", "three", "four", "five"))

    def setUp(self):
        import numpy as np
        import speech_service
        self.np, self.s = np, speech_service
        self.dir = Path(tempfile.mkdtemp(prefix="whole"))
        self.addCleanup(shutil.rmtree, self.dir, True)

        class Player:
            def __init__(self, **_):
                pass

            def flush(self):
                pass

        def module(name, **content):
            m = types.ModuleType(name)
            m.__dict__.update(content)
            return m

        self.chunks = 0
        self.at_chunk = lambda nr: None
        self.load_attempts = 0
        self.load_errors: list[str] = []
        qwen = speech_service.qwen
        for patch in (
                unittest.mock.patch.dict(sys.modules, {
                    "mlx_audio": module("mlx_audio"), "mlx_audio.tts": module("mlx_audio.tts"),
                    "mlx_audio.tts.audio_player": module("mlx_audio.tts.audio_player",
                                                         AudioPlayer=Player),
                    "breath": module("breath", attenuate=None, load=lambda: None)}),
                unittest.mock.patch.dict(os.environ, {
                    "SPEECH_SERVICE_SOCKET": str(self.dir / "s.sock")}),
                unittest.mock.patch.object(speech_service, "LOG_DIR", self.dir),
                unittest.mock.patch.object(speech_service, "DEFAULT_LOG", self.dir / "s.log"),
                unittest.mock.patch.object(speech_service, "FILE_DIR", self.dir / "files"),
                unittest.mock.patch.object(speech_service, "STOCK_DIR", self.dir / "stock"),
                # Mute switch, solo and volume of this computer lie next to it as well
                unittest.mock.patch.object(speech_service, "LAST_PCM", self.dir / "last.pcm"),
                unittest.mock.patch.object(speech_service, "choose_output", lambda: None),
                unittest.mock.patch.object(speech_service, "note_foreign_job",
                                           lambda *_, **__: ""),
                unittest.mock.patch.object(speech_service.Service, "_microphone_load",
                                           lambda _: None),
                unittest.mock.patch.object(speech_service, "_service_process", self._start),
                unittest.mock.patch.object(qwen, "load_tts_model", self._model),
                unittest.mock.patch.object(qwen, "load_reference", lambda *_: ("G", "g")),
                unittest.mock.patch.object(qwen, "load_manners", lambda *_: {}),
                unittest.mock.patch.object(qwen, "synthesize_chunk", self._chunk)):
            patch.start()
            self.addCleanup(patch.stop)
        self.services: list = []
        self.addCleanup(self._quit)

    def _quit(self):
        for service, thread in self.services:
            service.end.set()
            thread.join(5)

    def _start(self, *_):
        service = self.s.Service(self.s.socket_path(), 60)
        thread = threading.Thread(target=service.run, daemon=True)
        self.services.append((service, thread))
        thread.start()

    def _model(self):
        self.load_attempts += 1
        if self.load_errors:
            # Only once a job is waiting: it should carry the reason in its result
            end = time.monotonic() + 5
            while self.services[-1][0].jobs.empty() and time.monotonic() < end:
                time.sleep(0.01)
            raise RuntimeError(self.load_errors.pop())
        return object()

    def _chunk(self, *_, **__):
        self.chunks += 1
        self.at_chunk(self.chunks)
        return self.np.full(2400, 0.2, self.np.float32)

    def _main(self, *arguments) -> tuple[int, bytes]:
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with unittest.mock.patch.object(sys, "argv", ["speech_service.py", *arguments]), \
                unittest.mock.patch.object(sys, "stdout", out), \
                unittest.mock.patch.object(sys, "stderr", io.StringIO()):
            rc = self.s.main()
        out.flush()
        return rc, out.buffer.getvalue()

    def _error_at_the_first(self, _nr):
        raise RuntimeError("out of memory")

    def _error_at_the_third(self, nr):
        if nr == 3:
            raise RuntimeError("out of memory")

    def _stop_at_the_third(self, nr):
        if nr == 3:
            self.s.send({"cmd": "stop"})

    def test_file_only_with_the_whole_sound(self):
        rc, out = self._main("--file", self.TEXT)
        self.assertEqual(rc, 0)
        self.assertTrue(Path(out.decode().strip()).is_file())
        for abort in (self._error_at_the_third, self._stop_at_the_third):
            with self.subTest(abort=abort.__name__):
                self.chunks, self.at_chunk = 0, abort
                self.assertEqual(self._main("--file", self.TEXT), (1, b""))
                self.assertEqual(len(list((self.dir / "files").iterdir())), 1)

    def test_deliver_for_a_file_on_another_device(self):
        rc, whole = self._main("--deliver", self.TEXT)
        self.assertEqual(rc, 0)
        with unittest.mock.patch.dict(os.environ, {self.s.WHOLE_VARIABLE: "1"}):
            self.chunks = 0
            # The same sound, without the end mark behind it
            self.assertEqual(self._main("--deliver", self.TEXT), (0, whole))
            self.chunks, self.at_chunk = 0, self._error_at_the_third
            self.assertEqual(self._main("--deliver", self.TEXT), (1, b""))
        # A player has played the start already: exit 0 as before
        self.chunks = 0
        rc, part = self._main("--deliver", self.TEXT)
        self.assertEqual(rc, 0)
        self.assertTrue(0 < len(part) < len(whole))

    def test_older_service_without_final(self):
        def receive(_request, output, header_line=None, **__):
            header_line.update({"ok": True})
            output.write(b"\x00\x10")
            return 0

        with unittest.mock.patch.object(self.s, "receive", receive):
            self.assertEqual(self.s.whole_fetch({}), b"\x00\x10")

    def test_wait_ends_with_1_after_an_error(self):
        self.at_chunk = self._error_at_the_first
        rc, out = self._main("--wait", self.TEXT)
        self.assertEqual((rc, json.loads(out)["error"]), (1, "out of memory"))

    def test_job_while_the_loading_fails(self):
        # Between the check and the queueing: nobody emptied the queue any more, --wait never
        # returned
        service = self.s.Service(self.dir / "t.sock", 60)

        def fails(*_):
            service.state, service.error = "error", "Card full"

        replies: list = []
        with unittest.mock.patch.object(service, "_received_report", fails):
            thread = threading.Thread(daemon=True, target=lambda: replies.append(
                service._handle({"cmd": "speak", "text": "Sentence.", "wait": True})))
            thread.start()
            thread.join(3)
        self.assertEqual([a["job"].get("error") for a in replies], ["Card full"])

    def test_after_a_load_error_the_next_job_loads_anew(self):
        self.load_errors = ["Card full"]
        rc, out = self._main("--wait", "The first sentence.")
        self.assertEqual(rc, 1)
        self.assertIn("Card full", json.loads(out)["error"])
        # The reason stays visible until the next job comes
        self.assertEqual(self.s.send({"cmd": "status"})["state"], "error")
        self.assertEqual(self._main("--file", self.TEXT)[0], 0)
        self.assertEqual((self.load_attempts, len(self.services)), (2, 2))
        # A second call that had still seen the error does not hit the new service
        self.assertFalse(self.s.send({"cmd": "quit", "error_only": True})["ok"])
        self.assertFalse(self.services[1][0].end.is_set())


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class Deliver(unittest.TestCase):
    """--deliver: the sound goes as 16-bit PCM to the caller instead of the speaker.
    socketpair instead of a bound socket, which also works in a sandbox; model and
    player are not needed for this path."""

    def setUp(self):
        import socket

        import numpy as np
        import speech_service
        self.np, self.s = np, speech_service
        self.service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        self.service_end, self.caller = socket.socketpair()
        self.rate = speech_service.qwen.SAMPLE_RATE

    def tearDown(self):
        self.service_end.close()
        self.caller.close()

    def _job(self, text="A sentence that is long enough for a chunk of its own."):
        return self.s.Job(text=text, voice="narrator", tempo=1.0, keep_breath=True,
                          round=self.service.round, target=self.service_end)

    def test_sound_reaches_the_caller_as_pcm(self):
        chunk = self.np.full(self.rate // 10, 0.5, self.np.float32)
        job = self._job()
        # Read in a thread of its own: the buffer of a socketpair holds only a few KB,
        # sendall would otherwise wait forever for a reader
        received: list[bytes] = []

        def read():
            while part := self.caller.recv(65536):
                received.append(part)

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=chunk):
            self.service._speak(None, job, None, "", None)
        self.service_end.shutdown(2)  # SHUT_RDWR: the reader then sees the end
        reader.join(timeout=5)
        data = b"".join(received)
        pause = int(self.rate * self.s.PAUSE_PARAGRAPH)
        self.assertEqual(len(data), (len(chunk) + pause) * 2)
        values = self.np.frombuffer(data, "<i2")
        self.assertEqual(int(values[0]), 16383)
        self.assertEqual(int(values[-1]), 0)  # pause at the end
        self.assertTrue(job.result["delivered"])
        self.assertFalse(job.result["aborted"])

    def _references(self, job) -> list[str]:
        """Output the job with additional references; the ref_audio per computed chunk."""
        def read():
            while self.caller.recv(65536):
                pass

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        manners = {"asking": ("A", "a"), "narrating": ("N", "n"),
                   "thoughtful": ("T", "t")}
        sound = self.np.zeros(self.rate // 10, self.np.float32)
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                        return_value=sound) as chunk:
            self.service._speak(None, job, "B", "b", None, manners)
        self.service_end.shutdown(2)  # SHUT_RDWR: the reader then sees the end
        reader.join(timeout=5)
        for call in chunk.call_args_list:
            self.assertEqual(call.args[3], call.args[2].lower())
        return [call.args[2] for call in chunk.call_args_list]

    MANNERS_TEXT = ("This is the first sentence, long enough for a chunk. And here comes a second "
                    "one, a sentence just as long. Does tomorrow suit you, or rather early on the "
                    "day after? Then I will put it into my calendar right away.")

    def test_reference_per_chunk(self):
        job = self._job(self.MANNERS_TEXT)
        self.assertEqual(self._references(job), ["B", "N", "A", "T"])
        self.assertEqual(job.measurement["manners"],
                         {"recording": 1, "narrating": 1, "asking": 1, "thoughtful": 1})

    def test_interim_with_the_base_recording(self):
        job = self._job(self.MANNERS_TEXT)
        job.level_match = True
        self.assertEqual(self._references(job), ["B"] * 4)
        self.assertNotIn("manners", job.measurement)

    def test_fixed_chunk_with_the_base_recording(self):
        # Its audio goes into the stock, whose key hashes the recording of the voice; the other
        # chunks keep their choice
        job = self._job(self.MANNERS_TEXT)
        job.fixed = {"And here comes a second one, a sentence just as long.": "key"}
        with self.assertLogs("speech_service", "INFO"):
            self.assertEqual(self._references(job), ["B", "B", "A", "T"])
        self.assertEqual(job.measurement["manners"],
                         {"recording": 2, "asking": 1, "thoughtful": 1})

    def test_closed_caller_aborts_the_job(self):
        self.caller.close()
        chunk = self.np.zeros(self.rate // 10, self.np.float32)
        job = self._job()
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=chunk), \
                self.assertLogs("speech_service", "INFO"):
            self.service._speak(None, job, None, "", None)
        self.assertTrue(job.result["aborted"])

    def _breaths(self, attenuate):
        # Closed caller: after the first chunk the job ends, and by then it is attenuated
        self.caller.close()
        chunk = self.np.zeros(self.rate // 10, self.np.float32)
        job = self._job()
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=chunk), \
                self.assertLogs("speech_service", "INFO"):
            self.service._speak(None, job, None, "", attenuate)
        return job.result["breaths"]

    def test_result_counts_the_breaths(self):
        self.assertEqual(self._breaths(lambda audio, sr: (audio, 2)), 2)

    def test_without_attenuation_the_breaths_are_null(self):
        # null, not 0: "not searched" is something else than "nothing found"
        self.assertIsNone(self._breaths(None))

    def test_failed_attenuation_sets_the_breaths_to_null(self):
        def broken(audio, sr):
            raise RuntimeError("weights not loadable")

        self.assertIsNone(self._breaths(broken))
        self.assertEqual(self.service.breath, "error")

    def test_stop_releases_a_hung_send(self):
        # If the caller no longer reads (network gone, player hangs), sendall waited until
        # DELIVER_TIMEOUT, and the speaker would stand still that long for everyone else
        import socket
        self.service_end.settimeout(30)
        # Small buffers and 10 s of sound (480 KB): under Linux a socketpair otherwise holds
        # about 200 KB, and 96 KB went through without sendall ever waiting (upstream CI, v0.4.0)
        self.service_end.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
        self.caller.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        chunk = self.np.zeros(self.rate * 10, self.np.float32)
        job = self._job()
        job.source = "session-a"
        self.service.current = job
        done = threading.Event()

        def speak():
            self.service._speak(None, job, None, "", None)
            done.set()

        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=chunk), \
                self.assertLogs("speech_service", "INFO"):
            threading.Thread(target=speak, daemon=True).start()
            self.assertFalse(done.wait(0.5))  # really hangs in sendall
            self.service._stop("session-a")
            self.assertTrue(done.wait(5))
        self.assertTrue(job.result["aborted"])

    def test_pcm_clipped_to_16_bit(self):
        values = self.np.frombuffer(self.s.pcm(self.np.array([2.0, -2.0, 0.0], self.np.float32)),
                                    "<i2")
        self.assertEqual(values.tolist(), [32767, -32767, 0])


def _sockets_allowed() -> bool:
    """Agent sandboxes (Seatbelt on macOS) often forbid binding Unix sockets."""
    import socket
    path = Path(tempfile.mkdtemp(prefix="ss")) / "probe.sock"
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.bind(str(path))
        return True
    except PermissionError:
        return False
    finally:
        path.unlink(missing_ok=True)
        path.parent.rmdir()


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
@unittest.skipUnless(_sockets_allowed(), "Unix sockets are blocked here (sandbox)")
class Protocol(unittest.TestCase):
    def setUp(self):
        import speech_service
        self.s = speech_service
        # Short path: Unix sockets take only about 100 characters on macOS
        self.tmp = tempfile.mkdtemp(prefix="ss")
        self.path = Path(self.tmp) / "s.sock"
        os.environ["SPEECH_SERVICE_SOCKET"] = str(self.path)
        self.service = speech_service.Service(self.path, idle=60)

        def without_model():
            self.service.state = "ready"

        self.service._speaker = without_model
        self.thread = threading.Thread(target=self.service.run, daemon=True)
        self.thread.start()
        deadline = time.monotonic() + 5
        while not self.s._reachable(self.path) and time.monotonic() < deadline:
            time.sleep(0.05)

    def tearDown(self):
        self.service.end.set()
        self.thread.join(timeout=5)
        os.environ.pop("SPEECH_SERVICE_SOCKET", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_deliver_sends_header_and_sound(self):
        import io

        import numpy as np

        def fake_speaker():
            job = self.service.jobs.get(timeout=5)
            self.s._pcm_send(job.target, np.full(1000, 0.25, np.float32))
            job.done.set()

        threading.Thread(target=fake_speaker, daemon=True).start()
        output = io.BytesIO()
        rc = self.s.receive({"cmd": "speak", "text": "Hello.", "source": "a"}, output)
        self.assertEqual(rc, 0)
        self.assertEqual(len(output.getvalue()), 2000)  # header line not in the sound
        self.assertEqual(int(np.frombuffer(output.getvalue(), "<i2")[0]), 8191)

    def test_deliver_ends_quietly_when_the_player_closes(self):
        # The normal case of a stop in remote mode: the player ends in the middle of the
        # sound. Without precautions the client ended with exit 120 and "Exception ignored"
        import numpy as np

        def fake_speaker():
            job = self.service.jobs.get(timeout=10)
            for _ in range(50):
                if not self.s._pcm_send(job.target, np.zeros(12000, np.float32)):
                    break
            job.done.set()

        threading.Thread(target=fake_speaker, daemon=True).start()
        script = REPO / "tools" / "speech_service.py"
        run = subprocess.run(
            ["/bin/bash", "-c", f'echo "A sentence." | "{sys.executable}" "{script}" --deliver - '
                                '| head -c 100 > /dev/null; exit "${PIPESTATUS[1]}"'],
            capture_output=True, text=True, timeout=30, env={**os.environ})
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn("Exception ignored", run.stderr)

    def test_status(self):
        reply = self.s.send({"cmd": "status"})
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["state"], "ready")

    def test_job_is_accepted_and_stop_empties(self):
        self.assertTrue(self.s.send({"cmd": "speak", "text": "Hello."})["ok"])
        self.assertEqual(self.service.jobs.qsize(), 1)
        self.assertTrue(self.s.send({"cmd": "stop"})["ok"])
        self.assertEqual(self.service.jobs.qsize(), 0)

    def test_invalid_jobs(self):
        for request in ({"cmd": "speak", "text": ""},
                        {"cmd": "speak", "text": "Hello.", "voice": "doesnotexist"},
                        {"cmd": "speak", "text": "Hello.", "tempo": 5},
                        {"cmd": "speak", "text": "Hello.", "louder": 30},
                        {"cmd": "speak", "text": "Hello.", "louder": -3},
                        {"cmd": "speak", "text": "Hello.", "louder": "loud"},
                        {"cmd": "speak", "text": "Hello.", "deliver": True, "wait": True},
                        {"cmd": "speak", "text": "Hello.", "deliver": "yes"},
                        {"cmd": "unknown"},
                        ["not", "an object"],
                        # wrong types: formerly passed on as "None", "['a']" or True
                        {"cmd": "speak", "text": None},
                        {"cmd": "speak", "text": ["a"]},
                        {"cmd": "speak", "text": "Hello.", "tempo": True},
                        {"cmd": "speak", "text": "Hello.", "tempo": "1.2"},
                        {"cmd": "speak", "text": "Hello.", "tempo": 10**400},
                        {"cmd": "speak", "text": "Hello.", "keep_breath": "false"},
                        {"cmd": "speak", "text": "Hello.", "wait": 1},
                        {"cmd": "speak", "text": "Hello.", "source": {"x": 1}},
                        {"cmd": "stop", "source": 7}):
            reply = self.s.send(request)
            self.assertFalse(reply["ok"], request)
            self.assertTrue(reply.get("error"), request)
        self.assertEqual(self.service.jobs.qsize(), 0)

    def test_only_jobs_keep_the_service_awake(self):
        # The hook for Claude Code stops on every input; that must not reset the idle time,
        # otherwise the model would stay loaded as long as someone types
        previous = self.service.active
        self.assertTrue(self.s.send({"cmd": "status"})["ok"])
        self.assertTrue(self.s.send({"cmd": "stop", "source": "x"})["ok"])
        self.assertEqual(self.service.active, previous)
        self.assertTrue(self.s.send({"cmd": "speak", "text": "Hello."})["ok"])
        self.assertGreater(self.service.active, previous)

    def test_second_service_ends_at_once(self):
        second = self.s.Service(self.path, idle=60)
        self.assertEqual(second.run(), 0)
        self.assertTrue(self.s._reachable(self.path))

    def test_state_file_for_the_app(self):
        # The Mac app shows the state at the symbol, without asking the service in a loop
        file = self.path.with_suffix(".state")
        # setUp waits only for the socket; run() writes the file after that, read at once the
        # test failed on Linux in one of nine runs (Stimmwerk)
        self.assertTrue(_wait_until(file.exists))
        content = json.loads(file.read_text(encoding="utf-8"))
        self.assertEqual(content["pid"], os.getpid())
        self.assertIn(content["state"], ("loading", "ready"))
        self.service.state, self.service.speaking = "ready", True
        self.service._state_report()
        self.assertEqual(json.loads(file.read_text(encoding="utf-8"))["state"], "speaking")
        self.assertEqual([p.name for p in Path(self.tmp).iterdir() if p.name.startswith(".")], [])
        self.assertTrue(self.s.send({"cmd": "quit"})["ok"])
        self.thread.join(timeout=5)
        self.assertFalse(file.exists())

    def test_quit_removes_the_socket(self):
        # As long as the service runs, it holds the lock
        self.assertFalse(self.s.await_end(self.path, deadline=0.3))
        self.assertTrue(self.s.send({"cmd": "quit"})["ok"])
        # --quit returns only when a new service can start: socket gone and lock free,
        # without waiting for the thread
        self.assertTrue(self.s.await_end(self.path, deadline=5))
        self.assertFalse(self.path.exists())
        self.thread.join(timeout=5)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class Bundle(unittest.TestCase):
    """What the core can do for the bundle of the Mac app: limiter without ffmpeg also with
    broken sound, status fields, breath without breath.py, restart after a replaced core.
    Without a model."""

    def setUp(self):
        import speech_service
        self.s = speech_service
        self.service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)

    def test_amplify_keeps_nan_and_inf_out_of_the_rest(self):
        import numpy as np
        sound = np.full(self.s.qwen.SAMPLE_RATE, 0.1, dtype=np.float32)
        sound[5000], sound[6000] = np.nan, np.inf
        loud = self.s.amplify(sound, 8.0)
        self.assertTrue(np.isfinite(loud).all())
        self.assertLessEqual(np.max(np.abs(loud)), 10 ** (self.s.LIMIT_DB / 20) + 1e-6)
        # Far behind the disturbance the full gain again
        self.assertAlmostEqual(float(loud[-1]), 0.1 * 10 ** (8 / 20), places=4)

    def test_amplify_with_one_sample(self):
        import numpy as np
        loud = self.s.amplify(np.array([0.9], dtype=np.float32), 12.0)
        self.assertEqual(len(loud), 1)
        self.assertLessEqual(abs(float(loud[0])), 10 ** (self.s.LIMIT_DB / 20) + 1e-6)

    def test_status_names_version_core_and_breath(self):
        reply = self.service._handle({"cmd": "status"})
        self.assertEqual(reply["core"], str(self.s.SCRIPT))
        self.assertEqual(reply["breath"], "loading")
        self.assertIn("version", reply)

    def test_without_breath_py_the_service_speaks_with_breath(self):
        # None in sys.modules makes the import fail, like a broken scipy in the bundle
        with unittest.mock.patch.dict(sys.modules, {"breath": None}), \
                self.assertLogs("speech_service", "WARNING"):
            self.assertIsNone(self.service._breath_load())
        self.assertEqual(self.service.breath, "missing")

    def _breath_fake(self, load):
        import types
        fake = types.ModuleType("breath")
        fake.load = load
        fake.attenuate = lambda audio, sr: (audio, 0)
        return fake

    def test_without_weights_the_service_speaks_with_breath(self):
        # Say after an update without network: the weights are missing from the cache
        def load():
            raise OSError("no connection to Hugging Face")

        with unittest.mock.patch.dict(sys.modules, {"breath": self._breath_fake(load)}), \
                self.assertLogs("speech_service", "WARNING"):
            self.assertIsNone(self.service._breath_load())
        self.assertEqual(self.service.breath, "error")

    def test_breath_on_only_after_the_weights(self):
        loaded: list[bool] = []
        fake = self._breath_fake(lambda: loaded.append(True))
        with unittest.mock.patch.dict(sys.modules, {"breath": fake}):
            self.assertIs(self.service._breath_load(), fake.attenuate)
        self.assertEqual((loaded, self.service.breath), ([True], "on"))

    def test_without_model_the_breath_stays_unchecked(self):
        # breath.py loads only after the model; "missing" would claim something nobody checked
        tmp = tempfile.mkdtemp(prefix="withoutmodel")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        self.service.path = Path(tmp) / "s.sock"  # state file there, not into /tmp
        modules = {"mlx_audio": types.ModuleType("mlx_audio"), "mlx_audio.tts": None}
        with unittest.mock.patch.dict(sys.modules, modules), \
                self.assertLogs("speech_service", "ERROR"):
            self.service._speaker()
        self.assertEqual((self.service.state, self.service.breath), ("error", "unchecked"))

    def test_in_the_clone_no_restart_because_of_the_core(self):
        # Without VERSION (clone) version stays empty, and the service never ends because of it
        self.service.version = ""
        self.service.active = time.monotonic() - 3600
        with unittest.mock.patch.object(self.s, "core_version", return_value="v9.9.9"):
            self.assertFalse(self.service._core_replaced())

    def test_in_the_bundle_restart_only_after_rest(self):
        self.service.version = "v1.0.0"
        with unittest.mock.patch.object(self.s, "core_version", return_value="v1.1.0"):
            self.service.active = time.monotonic()
            self.assertFalse(self.service._core_replaced())  # a job just came
            self.service.active = time.monotonic() - self.s.CORE_REST - 1
            self.assertTrue(self.service._core_replaced())
        with unittest.mock.patch.object(self.s, "core_version", return_value="v1.0.0"):
            self.assertFalse(self.service._core_replaced())  # the same state


class _End(Exception):
    """Like CallbackStop of the AudioPlayer: the last block."""


def _time_info(dac: float, now: float):
    """Time information of the callback as a real cffi object, as with sounddevice. cffi comes
    with soundfile, also in the CI without PortAudio."""
    import cffi
    ffi = cffi.FFI()
    ffi.cdef("typedef struct { double inputBufferAdcTime; double currentTime; "
             "double outputBufferDacTime; } PaStreamCallbackTimeInfo;")
    return ffi.new("PaStreamCallbackTimeInfo *",
                   {"inputBufferAdcTime": 0.0, "currentTime": now, "outputBufferDacTime": dac})


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile are missing")
class ChainInTheService(unittest.TestCase):
    """Timing points of the chain in the service: line Received per job, exactly one end line
    Job with reason and points in time up to the first sound at the DAC. The measurement in the
    callback and at start_stream may never disturb the playback (sounddevice aborts with
    paAbort on an exception)."""

    def setUp(self):
        import numpy as np
        import speech_service
        self.s = speech_service
        self.np = np
        self.dir = Path(tempfile.mkdtemp(prefix="chain"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.service = speech_service.Service(self.dir / "unused.sock", 60)
        self.service.state = "ready"
        for patch in (unittest.mock.patch.object(speech_service, "LAST_PCM",
                                                 self.dir / "last.pcm"),):
            patch.start()
            self.addCleanup(patch.stop)

    def _base(self, time_info=None, start_error=None):
        np = self.np
        test = self

        class Base:
            """Like the AudioPlayer of mlx-audio, without a device: start_stream calls the
            callback once, like a device that requests the first block."""

            def __init__(self, sample_rate=24000):
                self.sample_rate = sample_rate
                self.arrival_rate = 2 * sample_rate
                self.min_buffer_seconds = 1.5
                self.playing = False
                self.stream = None
                self.buffer = []
                self.last = False

            def queue_audio(self, audio):
                self.buffer.append(audio)
                if not self.playing and (self.buffered_samples()
                                         >= self.arrival_rate * self.min_buffer_seconds):
                    self.start_stream()

            def buffered_samples(self):
                return sum(map(len, self.buffer))

            def start_stream(self):
                if start_error is not None:
                    raise start_error
                self.playing = True
                self.stream = unittest.mock.Mock(latency=0.012, device=0)
                self.callback(np.zeros((8, 1), np.float32), 8, test.time_info, None)

            def callback(self, outdata, frames, time_info, status):
                outdata.fill(1.0)
                if self.last:
                    raise _End()

            def wait_for_drain(self):
                if not self.playing and self.buffer:
                    self.start_stream()
                self.buffer.clear()

            def stop_stream(self, *, abort=False):
                self.playing = False
                self.stream = None

            def flush(self):
                self.buffer.clear()

        self.time_info = time_info
        return self.s.with_volume(Base)(sample_rate=24000)

    def _job(self, **extra):
        return self.s.Job(text="A sentence that is long enough for a chunk of its own.",
                          voice="narrator", tempo=1.0, keep_breath=True,
                          round=self.service.round, source="session-a", **extra)

    def _lines(self, log, kind: str) -> list[dict]:
        return [json.loads(line.split(f"{kind}: ", 1)[1]) for line in log.output
                if f"{kind}: {{" in line]

    def _speak(self, job, time_info=None) -> dict:
        np = self.np
        self.service.player = self._base(time_info)
        # 10 ms of silence, then voice: silence_ms is 10
        sound = np.concatenate([np.zeros(240, np.float32), np.full(24000, 0.5, np.float32)])
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=sound), \
                self.assertLogs("speech_service", "INFO") as log:
            self.service._speak(None, job, None, "", None)
        lines = self._lines(log, "Job")
        self.assertEqual(len(lines), 1)
        return lines[0]

    def test_callback_notes_the_first_block_and_never_raises(self):
        np = self.np
        player = self._base()
        block = np.zeros((8, 1), np.float32)
        player.callback(block, 8, None, None)
        dac, now, mono = player.first_block
        self.assertEqual((dac, now), (None, None))
        self.assertIsInstance(mono, float)
        # Only the first block counts
        player.callback(block, 8, _time_info(5.0, 4.9), None)
        self.assertEqual(player.first_block[2], mono)
        # A real cffi object, as with sounddevice
        player.first_block = None
        player.callback(block, 8, _time_info(5.0, 4.9), None)
        self.assertEqual(player.first_block[:2], (5.0, 4.9))

        class Broken:
            @property
            def outputBufferDacTime(self):
                raise ValueError("broken")

        player.first_block = None
        player.factor = 0.25
        player.callback(block, 8, Broken(), None)  # no error, the volume keeps acting
        self.assertTrue(np.allclose(block[-1], 0.25))
        # The last block with CallbackStop of the player also comes through as before
        player.last = True
        with self.assertRaises(_End):
            player.callback(block, 8, None, None)

    def test_start_stream_notes_the_first_start_and_the_reason(self):
        player = self._base()
        player.buffer.append(self.np.zeros(12000, self.np.float32))
        player.start_reason = "stock"
        player.start_stream()
        info = player.start_info
        self.assertEqual((info["reason"], info["buffer_ms"], info["needed_ms"],
                          info["latency_ms"]),
                         ("stock", 500, 3000, 12))
        self.assertIsNone(player.start_reason)
        player.start_stream()  # underrun: a second start does not change the values
        self.assertEqual((player.starts, player.start_info), (2, info))

    def test_errors_of_the_measurement_do_not_prevent_the_start(self):
        player = self._base()
        player.buffered_samples = unittest.mock.Mock(side_effect=RuntimeError("broken"))
        player.start_stream()
        self.assertTrue(player.playing)

    def test_error_at_the_start_reaches_the_caller(self):
        self.service.player = self._base(start_error=OSError("no output device"))
        with self.assertRaises(OSError):
            self.service.player.start_stream()

    def test_end_line_with_times_up_to_the_sound(self):
        job = self._job(chain="0a1b2c3d")
        line = self._speak(job)
        self.assertEqual((line["reason"], line["chain"], line["start_reason"],
                          line["silence_ms"], line["sound_source"], line["first_stock"]),
                         ("done", "0a1b2c3d", "short", 10, "callback", False))
        order = [line[f"{n}_ms"] for n in ("lock", "computed", "enqueued", "start",
                                           "callback")]
        self.assertEqual(order, sorted(order))
        self.assertGreaterEqual(line["sound_ms"], line["callback_ms"])
        # The interface (result, status) stays without the timing points
        self.assertNotIn("reason", job.result)
        self.assertNotIn("sound_ms", self.service.last)

    def test_sound_at_the_dac_when_the_clock_fits(self):
        now = time.monotonic()
        line = self._speak(self._job(), _time_info(now + 0.05, now))
        self.assertEqual((line["sound_source"], line["dac_ms"]), ("dac", 50))
        # DAC plus 10 ms of silence, against the call of the callback: about 60 ms later
        self.assertAlmostEqual(line["sound_ms"] - line["callback_ms"], 60, delta=15)
        # Another clock: fallback to the callback
        line = self._speak(self._job(), _time_info(1000.05, 1000.0))
        self.assertEqual(line["sound_source"], "callback")
        self.assertNotIn("dac_ms", line)

    def _trimmed(self, job, before_s: float) -> tuple[list, dict]:
        """Speaks job with before_s of silence before every computed chunk; the enqueued
        sounds and the end line."""
        np = self.np
        self.service.player = self._base()
        enqueued = []
        original = self.service.player.queue_audio
        self.service.player.queue_audio = lambda sound: (enqueued.append(sound), original(sound))
        sound = np.concatenate([np.zeros(int(24000 * before_s), np.float32),
                                np.full(24000, 0.5, np.float32)])
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk", return_value=sound), \
                self.assertLogs("speech_service", "INFO") as log:
            self.service._speak(None, job, None, "", None)
        return enqueued, self._lines(log, "Job")[0]

    def test_silence_trimmed_only_in_the_first_chunk(self):
        job = self._job()
        job.text = ("The first sentence is long enough to form a chunk of its own. "
                    "The second sentence is also long enough for a chunk of its own.")
        enqueued, line = self._trimmed(job, 0.5)
        self.assertEqual(len(enqueued), 2)
        # Down to START_KEEP, exact to one frame of the level measurement
        kept = round(self.s.stock.START_KEEP * 1000)
        self.assertAlmostEqual(self.s._silence_ms(enqueued[0]), kept, delta=20)
        self.assertAlmostEqual(line["silence_ms"], kept, delta=20)
        # The second chunk keeps its silence, it belongs to the rhythm between the sentences
        self.assertEqual(self.s._silence_ms(enqueued[1]), 500)

    def test_short_silence_stays(self):
        # Below START_KEEP nothing is cut: as in test_end_line_with_times_up_to_the_sound
        enqueued, line = self._trimmed(self._job(), 0.05)
        self.assertEqual((self.s._silence_ms(enqueued[0]), line["silence_ms"]), (50, 50))

    def test_stock_stays_untrimmed(self):
        np = self.np
        # A sound from the stock at the front: stored trimmed already, and after it the computed
        # chunk is no longer the first
        precomputed = np.concatenate([np.zeros(7200, np.float32),
                                      np.full(24000, 0.5, np.float32)])
        job = self._job()
        job.plan = [("Claude is waiting for your approval for a command.", False, precomputed),
                    ("After that follows a description that is computed.", True)]
        enqueued, line = self._trimmed(job, 0.5)
        self.assertIs(enqueued[0], precomputed)
        self.assertEqual((line["silence_ms"], self.s._silence_ms(enqueued[1])), (300, 500))

    def test_recording_for_the_stock_untrimmed(self):
        # The stock checks and trims its recordings itself (stock.check, trim)
        sentence = "Claude is waiting for your approval for a command."
        job = self._job()
        job.text = sentence
        job.fixed = {sentence: "key"}
        with unittest.mock.patch.object(self.service, "_stock_store") as store:
            enqueued, _ = self._trimmed(job, 0.5)
        raw = store.call_args.args[2]
        self.assertEqual(self.s._silence_ms(raw), 500)
        self.assertLess(self.s._silence_ms(enqueued[0]), 200)

    def test_silence_empty_when_nothing_is_audible(self):
        self.assertIsNone(self.s._silence_ms(self.np.zeros(100, self.np.float32)))
        self.assertEqual(self.s._silence_ms(self.np.r_[self.np.zeros(48), 0.5]), 2)

    def test_received_with_id_and_without(self):
        now = self.s._ms_epoch()
        request = {"cmd": "speak", "text": "Hello world.", "source": "session-a",
                   "chain": f"0a1b2c3d {now - 300}", "chain_send_ms": now - 20,
                   "chain_service_started": True}
        with self.assertLogs("speech_service", "INFO") as log:
            self.assertTrue(self.service._handle(request)["ok"])
            # An ID that does not fit does not reject the job
            self.assertTrue(self.service._handle({**request, "chain": "x; rm"})["ok"])
            self.assertTrue(self.service._handle({**request, "chain": 5})["ok"])
        with_id, without, number = self._lines(log, "Received")
        self.assertEqual((with_id["nr"], with_id["chain"], with_id["service_started"],
                          with_id["ahead"], with_id["in_progress"], with_id["source_k"]),
                         (1, "0a1b2c3d", True, 0, False,
                          self.s._source_ident("session-a")))
        self.assertGreaterEqual(with_id["client_ms"], 300)
        self.assertGreaterEqual(with_id["send_ms"], 20)
        self.assertEqual((without["nr"], without["ahead"]), (2, 1))
        self.assertNotIn("chain", without)
        self.assertNotIn("chain", number)
        self.assertNotIn("x; rm", "".join(log.output))

    def test_continuation_inherits_nr_and_id(self):
        job = self._job(chain="0a1b2c3d", nr=7)
        job.times["fetched"] = time.monotonic()
        self.assertTrue(self.service._pause(job, [("One more sentence.", True)], [],
                                            self.s.MICROPHONE))
        continuation = self.service.jobs.get_nowait()
        self.assertEqual((continuation.nr, continuation.chain, continuation.times),
                         (7, "0a1b2c3d", {}))

    def test_one_end_line_per_job(self):
        job = self._job()
        with self.assertLogs("speech_service", "INFO") as log:
            self.service._end(job, "expired")
            self.service._end(job, "stopped")
        self.assertEqual([line["reason"] for line in self._lines(log, "Job")], ["expired"])

    def test_client_passes_the_id_on(self):
        sent = []

        def start(wait=True, started=None):
            if started is not None:
                started.append(True)
            return True

        def send(request, timeout=10.0):
            sent.append(request)
            return {"ok": True}

        for environment in ({self.s.CHAIN_VARIABLE: "0a1b2c3d 1796676022944"}, {}):
            with unittest.mock.patch.object(sys, "argv", ["speech_service.py", "Hello."]), \
                    unittest.mock.patch.dict(os.environ, environment), \
                    unittest.mock.patch.object(self.s, "service_start", side_effect=start), \
                    unittest.mock.patch.object(self.s, "send", side_effect=send):
                if not environment:
                    os.environ.pop(self.s.CHAIN_VARIABLE, None)
                self.assertEqual(self.s.main(), 0)
        with_id, without = sent
        self.assertEqual((with_id["chain"], with_id["chain_service_started"]),
                         ("0a1b2c3d 1796676022944", True))
        self.assertIsInstance(with_id["chain_send_ms"], int)
        self.assertFalse({"chain", "chain_send_ms", "chain_service_started"} & set(without))

    def test_service_does_not_inherit_the_id(self):
        with unittest.mock.patch.dict(os.environ, {self.s.CHAIN_VARIABLE: "0a1b2c3d 1"}), \
                unittest.mock.patch.object(self.s.subprocess, "Popen") as popen:
            popen.return_value.wait.return_value = 0
            self.s._service_process(None)
        self.assertNotIn(self.s.CHAIN_VARIABLE, popen.call_args.kwargs["env"])


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class Streaming(unittest.TestCase):
    """Streaming (BlockStream, Service._stream): a chunk comes in blocks, every part goes to the
    player as soon as BlockStream releases it. A generator over blocks replaces the model; the
    player is the one from ChainInTheService (without a device, with timing points)."""

    BLOCK = 7680  # 0.32 s

    def setUp(self):
        import numpy as np
        import speech_service
        self.s, self.np = speech_service, np
        self.dir = Path(tempfile.mkdtemp(prefix="stream"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.service = speech_service.Service(self.dir / "unused.sock", 60)
        self.service.state = "ready"
        self.service.stream_on = True
        self.time_info = None
        patch = unittest.mock.patch.object(speech_service, "LAST_PCM", self.dir / "last.pcm")
        patch.start()
        self.addCleanup(patch.stop)

    def _sound(self, silent: float = 0.5, loud: float = 2.0, value: float = 0.5):
        np = self.np
        return np.concatenate([np.zeros(int(24000 * silent), np.float32),
                               np.full(int(24000 * loud), value, np.float32)])

    def _blocks(self, sound):
        return [sound[i:i + self.BLOCK].copy() for i in range(0, len(sound), self.BLOCK)]

    def _gen(self, sound):
        """Generator like qwen.synthesize_stream (with close)."""
        yield from self._blocks(sound)

    def _job(self, text="A sentence that is long enough for a chunk of its own.", **extra):
        return self.s.Job(text=text, voice="narrator", tempo=extra.pop("tempo", 1.0),
                          keep_breath=True, round=self.service.round, source="session-a",
                          **extra)

    def _speak(self, job, feed, chunk=None):
        """feed(sentence) yields the blocks; chunk replaces synthesize_chunk. Enqueued parts
        and the end line."""
        self.service.player = ChainInTheService._base(self)
        enqueued = []
        original = self.service.player.queue_audio
        self.service.player.queue_audio = lambda sound: (enqueued.append(sound), original(sound))
        stream = unittest.mock.patch.object(
            self.s.qwen, "synthesize_stream",
            side_effect=lambda model, sentence, ref_audio, ref_text: feed(sentence))
        in_one_piece = unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                                  return_value=chunk)
        with stream, in_one_piece as chunk_mock, self.assertLogs("speech_service", "INFO") as log:
            self.service._speak(None, job, None, "", None)
        self.chunk_mock, self.log = chunk_mock, log.output
        lines = [json.loads(z.split("Job: ", 1)[1]) for z in log.output
                 if "Job: {" in z]
        return enqueued, lines[0]

    def test_parts_make_up_the_chunk_and_are_arrays_of_their_own(self):
        np = self.np
        sound = self._sound()
        enqueued, line = self._speak(self._job(), lambda sentence: self._gen(sound))
        self.assertGreater(len(enqueued), 2)
        expected = np.concatenate([self.s.stock.trim(sound),
                                   np.zeros(int(24000 * self.s.PAUSE_PARAGRAPH), np.float32)])
        self.assertTrue(np.array_equal(np.concatenate(enqueued), expected))
        self.assertTrue(all(p.base is None for p in enqueued))
        self.assertEqual((line["first_streamed"], line["start_reason"], line["reason"]),
                         (True, "stream", "done"))
        self.chunk_mock.assert_not_called()
        # Lead-in: the first part carries at least STREAM_LEAD_IN after the first sound
        loud = np.flatnonzero(np.abs(enqueued[0]) > self.s.SOUND_THRESHOLD)[0]
        self.assertGreaterEqual(len(enqueued[0]) - loud, self.s.STREAM_LEAD_IN * 24000)
        self.assertAlmostEqual(line["silence_ms"], 150, delta=20)

    def test_interim_in_one_piece_and_as_loud_as_the_voice(self):
        np, s = self.np, self.s
        sine = np.sin(2 * np.pi * 440 * np.arange(48000) / 24000).astype(np.float32)
        target = -23.0 + s.LEVEL_MATCH_OFFSET
        self.service._voice_lufs["narrator"] = -23.0
        for off, rest in ((0, 0), (-4, 0), (4, 0), (-10, -10 + s.LEVEL_MATCH_MAX),
                          (10, 10 - s.LEVEL_MATCH_MAX)):
            for louder in (0.0, 8.0):
                with self.subTest(off=off, louder=louder):
                    sound = sine * 10 ** ((target + off - s.loudness(sine)) / 20)
                    enqueued, line = self._speak(
                        self._job(level_match=True, interim_ms=1, louder=louder),
                        lambda sentence: self.fail("streamed"), sound)
                    # louder is added as with every answer
                    self.assertAlmostEqual(s.loudness(enqueued[0][:48000]), target + rest + louder,
                                           delta=0.2)
                    self.assertAlmostEqual(line["level_match_db"][0], rest - off, delta=0.1)
        # An answer stays as it is
        enqueued, line = self._speak(self._job(), lambda sentence: self._gen(sine * 0.05))
        self.assertAlmostEqual(float(np.abs(np.concatenate(enqueued)).max()), 0.05, places=3)
        self.assertNotIn("level_match_db", line)

    def test_level_match_without_a_measurable_level(self):
        np, s = self.np, self.s
        with self.assertLogs("speech_service", "WARNING"):
            self.assertEqual(self.service._level_match(self._sound(), "nosuchvoice"), 0.0)
        self.service._voice_lufs["narrator"] = -23.0
        self.assertEqual(self.service._level_match(np.zeros(24000, np.float32), "narrator"), 0.0)
        # The recording of every voice in the repo can be measured
        for voice in sorted(p.stem for p in s.qwen.VOICES_DIR.glob("*.wav")):
            self.service._level_match(self._sound(), voice)
            self.assertTrue(-30 < self.service._voice_lufs[voice] < -14, voice)

    def test_last_output_and_audio_as_enqueued(self):
        sound = self._sound()
        enqueued, line = self._speak(self._job(), lambda sentence: self._gen(sound))
        played = sum(map(len, enqueued)) / 24000
        self.assertAlmostEqual(line["audio_s"], round(played, 1), places=1)
        self.assertEqual(len(self.s.LAST_PCM.read_bytes()), 2 * sum(map(len, enqueued)))

    def test_without_streaming(self):
        sound = self._sound()
        cases = {
            "Tempo 1.1": (self._job(tempo=1.1), {}),
            "off": (self._job(), {"stream_on": False}),
            "first after loading": (self._job(), {"after_load": True}),
        }
        for name, (job, settings) in cases.items():
            with self.subTest(name):
                self.service.stream_on, self.service.after_load = True, False
                for k, v in settings.items():
                    setattr(self.service, k, v)
                _, line = self._speak(job, lambda sentence: self.fail("streamed"), sound)
                self.chunk_mock.assert_called()
                self.assertNotEqual(line.get("first_streamed"), True)
        with self.subTest("too slow"):
            self.service.after_load = False
            self.service._stream_factors.extend([0.9] * 10)
            _, line = self._speak(self._job(), lambda sentence: self.fail("streamed"), sound)
            self.assertEqual(line["stream_factor"], 0.9)
        with self.subTest("fixed sentence"):
            self.service._stream_factors.clear()
            sentence = "Claude is waiting for your approval for a command."
            job = self._job(text=sentence)
            job.fixed = {sentence: "key"}
            with unittest.mock.patch.object(self.service, "_stock_store"):
                self._speak(job, lambda sentence: self.fail("streamed"), sound)

    def test_factor_after_a_finished_job_and_first_after_loading(self):
        # The first after loading does not stream and does not count for the factor (model cold)
        self.service.after_load = True
        self._speak(self._job(), lambda sentence: self.fail("streamed"), self._sound())
        self.assertFalse(self.service.after_load)
        self.assertEqual(len(self.service._stream_factors), 0)
        _, line = self._speak(self._job(), lambda sentence: self._gen(self._sound()))
        self.assertTrue(line["first_streamed"])
        self.assertEqual(len(self.service._stream_factors), 1)

    def test_no_block_falls_back_to_the_whole_chunk(self):
        sound = self._sound()
        enqueued, line = self._speak(self._job(), lambda sentence: (b for b in ()), sound)
        self.chunk_mock.assert_called_once()
        self.assertEqual((len(enqueued), line["first_streamed"]), (1, False))

    def test_error_after_the_first_block_without_a_second_attempt(self):
        sound = self._sound()

        def feed(sentence):
            yield from self._blocks(sound)[:4]
            raise RuntimeError("model broken")

        self.service.player = ChainInTheService._base(self)
        with unittest.mock.patch.object(self.s.qwen, "synthesize_stream",
                                        side_effect=lambda *a: feed(a[1])), \
                unittest.mock.patch.object(self.s.qwen, "synthesize_chunk") as chunk, \
                self.assertRaises(RuntimeError):
            self.service._speak(None, self._job(), None, "", None)
        chunk.assert_not_called()

    def test_derailed_chunk_aborts_and_closes_the_generator(self):
        closed = []

        def endless(sentence):
            try:
                while True:
                    yield self.np.full(self.BLOCK, 0.5, self.np.float32)
            finally:
                closed.append(True)

        job = self._job(text="Short, but long enough for a chunk alone.")
        enqueued, line = self._speak(job, endless)
        self.assertTrue(any("WARNING" in z and "derailed" in z for z in self.log))
        self.assertEqual((line["skipped"], closed), (1, [True]))
        limit = (self.s.stock.S_PER_CHAR_MAX * len(job.text)
                 + self.s.stock.START_SILENCE_MAX)
        self.assertLessEqual(sum(map(len, enqueued)) / 24000, limit)

    def test_abort_between_blocks_closes_the_generator(self):
        closed = []
        job = self._job()

        def feed(sentence):
            try:
                for i, block in enumerate(self._blocks(self._sound(loud=4.0))):
                    if i == 5:
                        job.abort.set()
                    yield block
            finally:
                closed.append(True)

        _, line = self._speak(job, feed)
        self.assertEqual((line["reason"], closed), ("aborted", [True]))

    def test_delivery_sends_each_part_with_lead_in(self):
        sent = []
        job = self._job()
        job.target = unittest.mock.Mock()
        sound = self._sound()
        with unittest.mock.patch.object(self.s, "_pcm_send",
                                        side_effect=lambda target, sound: sent.append(sound) or True):
            _, line = self._speak(job, lambda sentence: self._gen(sound))
        self.assertGreater(len(sent), 2)
        loud = self.np.flatnonzero(self.np.abs(sent[0]) > self.s.SOUND_THRESHOLD)[0]
        self.assertGreaterEqual(len(sent[0]) - loud, self.s.STREAM_LEAD_IN * 24000)
        self.assertTrue(line["delivered"])

    def test_ducking_gets_lead_in(self):
        (self.dir / self.s.DUCK).touch()
        sound = self._sound()
        enqueued, _ = self._speak(self._job(), lambda sentence: self._gen(sound))
        silent = self.s.DUCK_LEAD_IN + self.s.stock.START_KEEP
        self.assertAlmostEqual(self.s._silence_ms(enqueued[0]), silent * 1000, delta=20)

    def test_microphone_pause_in_the_middle_of_a_chunk(self):
        np = self.np
        sound = self._sound(loud=3.0)

        def feed(sentence):
            for i, block in enumerate(self._blocks(sound)):
                if i == 7:
                    self.service.pause = True
                yield block

        with unittest.mock.patch.object(self.service, "_pause", return_value=True) as pause:
            enqueued, line = self._speak(self._job(), feed)
        # The first call; after it the end of _output calls once more during the pause
        call = pause.call_args_list[0]
        rest = call.args[1]
        sentence, paragraph_end, whole = rest[0]
        self.assertEqual((sentence, paragraph_end), (self._job().text, True))
        expected = np.concatenate([self.s.stock.trim(sound),
                                   np.zeros(int(24000 * self.s.PAUSE_PARAGRAPH), np.float32)])
        self.assertTrue(np.array_equal(whole, expected))
        self.assertEqual(call.args[3], self.s.MICROPHONE)
        # The entry is taken back, else the chunk would come twice
        self.assertEqual(line["audio_s"], 0.0)
        self.assertGreater(len(enqueued), 0)

    def test_start_after_lead_in_and_measure_the_gap(self):
        np = self.np
        player = self.service.player = ChainInTheService._base(self)
        player.buffer.append(np.zeros(int(0.4 * 24000), np.float32))
        with self.service._player_lock:
            self.service._stream_start()
        self.assertFalse(player.playing)
        player.buffer.append(np.zeros(int(0.2 * 24000), np.float32))
        with self.service._player_lock:
            self.service._stream_start()
        self.assertEqual((player.playing, player.start_info["reason"]), (True, "stream"))
        # Underrun: the callback reports the empty buffer, the next start measures the gap
        player.playing = False
        player.callback(np.zeros((8, 1), np.float32), 8, None, None)
        player.empty_since -= 0.25
        with self.service._player_lock:
            self.service._stream_start()
        self.assertEqual(player.starts, 2)
        self.assertAlmostEqual(player.gaps, 0.25, delta=0.05)

    def _with_comparison(self, vector=None):
        """Comparison with the voice on: level 0.5 is the own one, everything else foreign."""
        np = self.np
        self.service.check_voice = True

        def by_level(model, audio):
            loud = float(np.abs(audio).max()) if audio.ndim else 0.5
            return np.array([1.0, 0.0] if abs(loud - 0.5) < 0.01 else [0.9, 0.436])

        for name, fake in (("voice_vector", vector or by_level),
                           ("voices_mean", lambda model: np.zeros(2))):
            patch = unittest.mock.patch.object(self.s.qwen, name, side_effect=fake)
            patch.start()
            self.addCleanup(patch.stop)

    def _versions(self, *levels):
        """Feed that yields the next version per call; closed counts the ends."""
        self.computed, self.closed = 0, 0

        def feed(sentence):
            value = levels[self.computed]
            self.computed += 1
            try:
                yield from self._blocks(self._sound(value=value))
            finally:
                self.closed += 1

        return feed

    def test_foreign_beginning_never_sounds(self):
        self._with_comparison()
        enqueued, line = self._speak(self._job(), self._versions(0.2, 0.5))
        sound = self.np.concatenate(enqueued)
        self.assertFalse((abs(sound - 0.2) < 0.01).any())
        self.assertEqual(int((abs(sound - 0.5) < 0.01).sum()), 48000)  # whole and only once
        self.assertEqual((self.computed, self.closed), (2, 2))
        self.assertEqual((len(line["voice_foreign"]), len(line["voice"])), (1, 1))
        self.assertEqual(line["reason"], "done")

    def test_own_voice_without_a_second_version(self):
        self._with_comparison()
        _, line = self._speak(self._job(), self._versions(0.5))
        self.assertEqual(self.computed, 1)
        self.assertNotIn("voice_foreign", line)

    def test_nothing_but_foreign_versions_the_last_sounds_and_the_voice_is_exempt(self):
        self._with_comparison()
        enqueued, line = self._speak(self._job(), self._versions(0.2, 0.3, 0.4))
        self.assertAlmostEqual(float(self.np.concatenate(enqueued).max()), 0.4, places=5)
        self.assertEqual((len(line["voice_foreign"]), line["reason"]), (3, "done"))
        self._speak(self._job(), self._versions(0.2))
        self.assertEqual(self.computed, 1)

    def test_failed_comparison_lets_the_sentence_sound(self):
        def broken(model, audio):
            raise RuntimeError("encoder missing")

        self._with_comparison(broken)
        enqueued, line = self._speak(self._job(), self._versions(0.2))
        self.assertGreater(len(enqueued), 2)
        self.assertEqual(line["reason"], "done")
        self.assertFalse(self.service.check_voice)

    def test_abort_during_the_comparison(self):
        self._with_comparison()
        job = self._job()

        def feed(sentence):
            self.computed = getattr(self, "computed", 0) + 1
            for number, block in enumerate(self._blocks(self._sound(value=0.2))):
                self.block = number
                if number == 2:
                    job.abort.set()
                yield block

        enqueued, line = self._speak(job, feed)
        self.assertEqual((enqueued, line["reason"], self.computed), ([], "aborted", 1))
        self.assertEqual(self.block, 2)  # the stop does not wait for enough audio

    def test_foreign_voice_in_one_piece(self):
        self._with_comparison()
        versions = [self._sound(value=0.2), None, self._sound(value=0.5)]
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                        side_effect=versions) as chunk:
            sound = self.service._in_one_piece(None, self._job(), "One sentence.", None, "")
        self.assertEqual((float(sound.max()), chunk.call_count), (0.5, 3))
        # If a later attempt brings no audio, the foreign version stays instead of silence
        with unittest.mock.patch.object(self.s.qwen, "synthesize_chunk",
                                        side_effect=[self._sound(value=0.2), None, None]):
            sound = self.service._in_one_piece(None, self._job(), "One sentence.", None, "")
        self.assertAlmostEqual(float(sound.max()), 0.2, places=5)

    def test_limits_of_the_comparison(self):
        """Raw and without the common share: under 0.945 foreign, under 0.965 only with own under
        0.4."""
        np = self.np

        def foreign(raw, own, seconds=1.5):
            # Mean m on the first axis. ref and actual at length 1, so that their dot product is
            # raw and the cosine of their distances to m is own
            self.service.check_voice = True
            self.service._voice_vectors.clear()
            c = (raw - own) / (1 - own)  # m = (sqrt(c), 0, 0), both distances equally long
            m, r = np.sqrt(c), np.sqrt(1 - c)
            ref = np.array([m, r, 0.0])
            actual = np.array([m, r * own, r * np.sqrt(1 - own ** 2)])
            self.service._voices_mean = np.array([m, 0.0, 0.0])
            sound = np.ones(int(seconds * 24000), np.float32)
            with unittest.mock.patch.object(self.s.qwen, "voice_vector",
                                            side_effect=lambda model, a: ref if len(a) == 7
                                            else actual):
                return self.service._voice_foreign(None, self._job(), sound, np.zeros(7))

        for raw, own, expected in ((0.944, 0.8, True), (0.946, 0.8, False), (0.964, 0.39, True),
                                   (0.964, 0.41, False), (0.966, 0.1, False)):
            with self.subTest(raw=raw, own=own):
                self.assertIs(foreign(raw, own), expected)
        self.assertFalse(foreign(0.8, 0.1, seconds=1.4))

    def test_stream_possible_by_version(self):
        meta = self.s.importlib.metadata
        for version, expected in (("0.6.1", False), ("0.6.4", True), ("0.6.12", True),
                                  ("0.7.0rc1", True)):
            with self.subTest(version), unittest.mock.patch.object(meta, "version",
                                                                   return_value=version):
                self.assertIs(self.s.stream_possible(), expected)
        with unittest.mock.patch.object(meta, "version",
                                        side_effect=meta.PackageNotFoundError("mlx-audio")):
            self.assertFalse(self.s.stream_possible())
        with unittest.mock.patch.object(self.s, "WINDOWS", True):
            self.assertFalse(self.s.stream_possible())


@unittest.skipUnless(MLX_AUDIO, "mlx-audio missing (only in the .venv on the Mac)")
class StreamWithRealPlayer(unittest.TestCase):
    """Streamed chunks in the AudioPlayer of mlx-audio: a started part lies in the buffer as a
    view (base), one played entirely is missing. Priority takes back only chunks whose parts
    all lie unchanged in the buffer; the pause while the microphone is busy recognizes a chunk
    by each of its parts, also by the view."""

    setUp = PriorityWithRealPlayer.setUp

    def _case(self, played: int):
        import numpy as np
        import speech_service

        class NoDevice(real_player()):
            def start_stream(self):
                self.playing = True

            def stop_stream(self, *, abort=False):
                self.playing = False

        service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        player = service.player = NoDevice(sample_rate=speech_service.qwen.SAMPLE_RATE)
        enqueued = []
        for sentence in ("one", "two"):
            parts = [np.ones(500, np.float32) for _ in range(3)]
            for p in parts:
                player.queue_audio(p)
            enqueued.append([np.concatenate(parts), sentence, False, False, False, parts])
        player.callback(np.zeros((played, 1), np.float32), played, None, None)
        return speech_service, service, player, enqueued

    def test_priority_takes_back_only_whole_chunks(self):
        s, service, player, enqueued = self._case(700)  # chunk one sounds in its second part
        a = s.Job(text="x", voice="narrator", tempo=1.0, keep_breath=True,
                  round=service.round, source="a")
        service.jobs.put(s.Job(text="Question.", voice="narrator", tempo=1.0,
                               keep_breath=True, round=service.round, source="b",
                               priority=True))
        self.assertTrue(service._pause(a, [], enqueued))
        self.assertEqual([e[3] for e in enqueued], [False, True])
        # The rest of chunk one stays in the buffer: a view and a whole part
        self.assertEqual(sum(map(len, player.audio_buffer)), 800)
        with service.jobs.mutex:
            rest = list(service.jobs.queue)[1]
        self.assertEqual([e[0] for e in rest.plan], ["two"])
        self.assertEqual(len(rest.plan[0][2]), 1500)

    def test_pause_recognizes_a_chunk_by_its_view(self):
        _, service, player, enqueued = self._case(700)
        service._enqueued = enqueued
        with service._player_lock:
            service._buffer_take_back()
        self.assertEqual([e[4] for e in enqueued], [True, True])
        self.assertEqual(len(player.audio_buffer), 0)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class StreamWindow(unittest.TestCase):
    """BlockStream alone: breath and limiter over a window give the same as on the whole chunk."""

    def setUp(self):
        import numpy as np
        import speech_service
        self.s, self.np = speech_service, np

    def _gains(self, y, sr):
        """Like breath.gains, with a recognizable breath: every run of at least 0.2 s with a
        level around 0.2, attenuated to an eighth, without a ramp."""
        np = self.np
        breath = (np.abs(y) > 0.15) & (np.abs(y) < 0.25)
        gain = np.ones(len(y), np.float32)
        segs = []
        edges = np.flatnonzero(np.diff(np.r_[0, breath.astype(np.int8), 0]))
        for a, b in zip(edges[::2], edges[1::2], strict=True):
            if b - a >= 0.2 * sr:
                gain[a:b] = 0.125
                segs.append((a / sr, b / sr))
        return gain, segs

    def _block_by_block(self, stream, sound, block=7680):
        parts = [stream.add(sound[i:i + block]) for i in range(0, len(sound), block)]
        parts.append(stream.end())
        return self.np.concatenate([p for p in parts if p is not None])

    def test_breath_across_a_block_boundary_as_in_one_piece(self):
        np = self.np
        # Voice, breath from 1.0 to 1.4 s (across the boundary at 1.28 s), voice again
        sound = np.concatenate([np.full(24000, 0.5, np.float32), np.full(9600, 0.2, np.float32),
                                np.full(36000, 0.5, np.float32)])
        stream = self.s.BlockStream(self._gains, 0.0, False)
        gain, _ = self._gains(sound, 24000)
        self.assertTrue(np.allclose(self._block_by_block(stream, sound), sound * gain))
        self.assertEqual(stream.breaths, 1)

    def test_limiter_as_in_one_piece(self):
        np = self.np
        sound = np.concatenate([np.full(24000, 0.3, np.float32), np.full(4800, 0.95, np.float32),
                                np.full(30000, 0.3, np.float32)])
        stream = self.s.BlockStream(None, 8.0, False)
        whole = self.s.amplify(sound, 8.0)
        self.assertLess(float(np.abs(self._block_by_block(stream, sound) - whole).max()), 1e-3)

    def test_error_of_the_detection_keeps_the_breath(self):
        def broken(y, sr):
            raise ValueError("broken")

        stream = self.s.BlockStream(broken, 0.0, False)
        sound = self.np.full(24000, 0.5, self.np.float32)
        self.assertTrue(self.np.array_equal(self._block_by_block(stream, sound), sound))
        self.assertIsInstance(stream.error, ValueError)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class QwenStream(unittest.TestCase):
    """qwen.synthesize_stream with a stand-in for the model of mlx-audio."""

    def setUp(self):
        import numpy as np
        import qwen
        self.q, self.np = qwen, np
        # The path of the Mac; on Linux the generator cleans up with mlx.core afterwards (own test)
        patch = unittest.mock.patch.object(qwen, "IN_PARTS", False)
        patch.start()
        self.addCleanup(patch.stop)

    def test_on_linux_it_clears_the_memory_afterwards(self):
        mx = unittest.mock.Mock()
        module = unittest.mock.Mock(core=mx)
        with unittest.mock.patch.object(self.q, "IN_PARTS", True), \
                unittest.mock.patch.dict(sys.modules, {"mlx": module, "mlx.core": mx}):
            list(self.q.synthesize_stream(self._model([self.np.ones(4, self.np.float32)]),
                                          "One sentence.", None, ""))
        mx.clear_cache.assert_called_once()

    def _model(self, blocks, tokens=1, closing=None):
        model = unittest.mock.Mock()

        def generate(**kwargs):
            self.kwargs = kwargs
            try:
                for b in blocks:
                    yield unittest.mock.Mock(audio=b, token_count=tokens)
            finally:
                if closing is not None:
                    closing.append(True)

        model.generate = generate
        return model

    def test_blocks_clipped_own_empty_ones_dropped(self):
        np = self.np
        feed = [np.array([0.5, 2.0], np.float32), np.zeros(0, np.float32),
                np.array([-3.0], np.float32)]
        blocks = list(self.q.synthesize_stream(self._model(feed), "One sentence.", None, ""))
        self.assertEqual([b.tolist() for b in blocks], [[0.5, 1.0], [-1.0]])
        self.assertIsNot(blocks[0], feed[0])
        self.assertEqual((self.kwargs["stream"], self.kwargs["streaming_interval"]),
                         (True, self.q.STREAM_INTERVAL))

    def test_early_end_closes_the_generator_of_the_model(self):
        closing = []
        model = self._model([self.np.ones(4, self.np.float32)] * 5, closing=closing)
        stream = self.q.synthesize_stream(model, "One sentence.", None, "")
        next(stream)
        stream.close()
        self.assertEqual(closing, [True])

    def test_token_limit_only_a_warning(self):
        model = self._model([self.np.ones(4, self.np.float32)], tokens=10_000)
        with self.assertLogs("qwen", "WARNING"):
            self.assertEqual(len(list(self.q.synthesize_stream(model, "Sentence.", None, ""))), 1)


if __name__ == "__main__":
    unittest.main()
