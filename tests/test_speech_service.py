"""
test_speech_service.py - sentence splitting and protocol of the speech service, without a model

Speech itself stays out: it needs MLX, a GPU and about 3 GB of models. What is checked is
how the text falls into chunks and how the service replies over the socket. For that the
test replaces the speaker thread by one that loads nothing. Without numpy and soundfile
(CI run with PyMuPDF only) the test is skipped.

Usage:
    .venv/bin/python -m unittest discover -s tests -v
"""

import importlib.util
import json
import os
import shutil
import subprocess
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


@unittest.skipUnless(MLX_AUDIO, "mlx-audio missing (only in the .venv on the Mac)")
class PlayerOnlyUnderLock(unittest.TestCase):
    """The real AudioPlayer of mlx-audio, only without a device: whoever starts or closes the
    stream must hold the player lock, otherwise a stop from a connection thread closes the
    stream in the middle of starting."""

    def test_short_job_starts_the_stream_under_the_lock(self):
        import numpy as np
        import speech_service
        from mlx_audio.tts.audio_player import AudioPlayer

        service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        without_lock: list[str] = []

        class NoDevice(AudioPlayer):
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
        self.stream = object()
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


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class Priority(unittest.TestCase):
    """Questions and approvals (priority) before queued answers of other sessions; an answer
    the service is playing itself right now pauses after the running sentence, and its rest
    follows as a continuation. The service computes faster than it speaks (M4 Pro 0.43 of the
    playing time, measured on Stimmwerk): what lies in the buffer already and has not started
    goes into the continuation."""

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
        self.assertTrue(_wait_until(lambda: len(player.audio_buffer) == 3))
        time.sleep(0.3)  # one round of _drain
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

        silence = self.np.zeros(10, self.np.float32)
        fakes = {
            "mlx_audio": module("mlx_audio"), "mlx_audio.tts": module("mlx_audio.tts"),
            "mlx_audio.tts.audio_player": module("mlx_audio.tts.audio_player",
                                                 AudioPlayer=lambda **_: BufferPlayer()),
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


@unittest.skipUnless(MLX_AUDIO, "mlx-audio missing (only in the .venv on the Mac)")
class PriorityWithRealPlayer(unittest.TestCase):
    """_pause against the AudioPlayer of mlx-audio itself: the callback replaces a started
    sentence by a slice (a new object) and removes one played entirely. If an update of
    mlx-audio breaks these assumptions, the test fails."""

    def _case(self, played: int) -> tuple:
        import numpy as np
        import speech_service
        from mlx_audio.tts.audio_player import AudioPlayer

        class NoDevice(AudioPlayer):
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

    def test_started_sentence_stays_an_untouched_one_goes_back(self):
        # One test, not two: without mlx-audio (CI) it skips itself, and lint.yml counts that
        with self.subTest("started"):
            self.assertEqual(self._case(300), (1, [("two", False), ("three", True)]))
        with self.subTest("played entirely, the next one untouched"):
            self.assertEqual(self._case(1000), (0, [("two", False), ("three", True)]))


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
        argv = ["speech_service.py", "--deliver", "--source", hook.HISTORY_SOURCE, "Hello."]
        with unittest.mock.patch.object(sys, "argv", argv), \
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
                                       lambda request, out: out.write(self.sound) and 0),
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
        with unittest.mock.patch.object(self.s.subprocess, "run", side_effect=OSError("missing")):
            self.s.file_write({"cmd": "speak", "text": "Hello."})
        self.assertFalse(old.exists())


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
        with unittest.mock.patch.dict(sys.modules, {"mlx_audio.tts.audio_player": None}), \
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


if __name__ == "__main__":
    unittest.main()
