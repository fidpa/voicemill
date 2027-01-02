"""
test_standstill.py - the speech service stands still: detect, restart, hand jobs over, quit

The hang comes from a player whose stop_stream does not return, as on 2026-12-24 in Core Audio (on
Stimmwerk). Without model and without sound device, so it also runs in the CI. The real hang is
checked by hand with a smoke test through BlackHole.

Call: .venv/bin/python -m unittest tests.test_standstill
"""

import collections
import importlib.util
import json
import os
import shutil
import signal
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

DEPENDENT = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))

# A process that holds the lock like a hanging service and answers to nothing. It is called
# speech_service.py and runs with --serve, by that service_pid recognizes it
STANDS_STILL = """
import fcntl, os, signal, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN if sys.argv[3] == "deaf" else signal.SIG_DFL)
f = open(sys.argv[2], "a+")
fcntl.flock(f, fcntl.LOCK_EX)
f.truncate(0)
f.write(str(os.getpid()))
f.flush()
print("ready", flush=True)
time.sleep(60)
"""


def _wait_until(condition, deadline: float = 5.0) -> bool:
    end = time.monotonic() + deadline
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.02)
    return False


class Base:
    """Like the AudioPlayer of mlx-audio, as far as Player from with_volume needs it. free cleared:
    stop_stream returns only when the test releases it. sequence notes what happened."""

    def __init__(self, sample_rate=24000):
        self.sample_rate = sample_rate
        self.arrival_rate = sample_rate
        self.min_buffer_seconds = 1.5
        self.audio_buffer = collections.deque()
        self.buffer_lock = threading.Lock()
        self.drain_event = threading.Event()
        self.drain_event.set()
        self.playing = False
        self.stream = None
        self.free = threading.Event()
        self.free.set()
        self.sequence = []

    def buffered_samples(self):
        return sum(map(len, self.audio_buffer))

    def start_stream(self):
        self.stream = object()
        self.drain_event.clear()
        self.playing = True

    def stop_stream(self, *, abort=False):
        self.sequence.append(("stop_stream", self.drain_event.is_set()))
        self.free.wait()
        self.stream = None
        self.playing = False
        self.drain_event.set()

    def flush(self):
        with self.buffer_lock:
            self.audio_buffer.clear()
        self.stop_stream(abort=True)


class WithService(unittest.TestCase):
    def setUp(self):
        import speech_service
        import standstill
        self.s, self.st = speech_service, standstill
        self.dir = Path(tempfile.mkdtemp(prefix="still"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = self.dir / "s.sock"
        for target, name, value in ((speech_service, "LOG_DIR", self.dir),
                                    (speech_service, "DEFAULT_LOG", self.dir / "s.log"),
                                    (speech_service, "LAST_PCM", self.dir / "last.pcm"),
                                    (speech_service, "FLUSH_DEADLINE", 0.2),
                                    (speech_service, "QUIT_STOP", 0.3),
                                    (speech_service, "QUIT_PLAYER", 0.3),
                                    (standstill, "ROUND", 0.05),
                                    (standstill, "trace", lambda _: None)):
            patch = unittest.mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.service = speech_service.Service(self.path, 60)
        self.player = self.service.player = speech_service.with_volume(Base)()
        self.addCleanup(self.player.free.set)
        self.exits = []
        # Like os._exit, as far as it concerns the supervision: it does not run on afterwards
        self.service.exit_now = lambda rc: (self.exits.append(rc), self.service.end.set())
        self.addCleanup(self.service.end.set)

    def _request(self, text="One sentence.", source="a", **extra):
        return {"cmd": "speak", "text": text, "voice": "narrator", "tempo": 1.0,
                "source": source, **extra}

    def _hang(self):
        """The stream runs, then a stop hangs in a thread of its own and holds the player lock."""
        self.player.start_stream()
        self.player.free.clear()

        def stop():
            with self.service._player_lock:
                self.player.flush()

        threading.Thread(target=stop, daemon=True).start()
        self.assertTrue(_wait_until(lambda: self.player.sequence))


@unittest.skipUnless(DEPENDENT, "numpy and soundfile missing")
class GentleEnd(WithService):
    """flush first lets the stream end on its own: two stops at once hang in Core Audio."""

    def test_flush_waits_for_the_own_end(self):
        self.player.start_stream()
        self.player.audio_buffer.append([0.0] * 10)

        def callback():
            _wait_until(lambda: not self.player.audio_buffer)
            self.player.playing = False
            self.player.drain_event.set()

        threading.Thread(target=callback, daemon=True).start()
        self.player.flush()
        self.assertEqual(self.player.sequence, [("stop_stream", True)])
        self.assertIsNone(self.player.stream)

    def test_without_own_end_flush_aborts_after_the_deadline(self):
        self.player.start_stream()
        begin = time.monotonic()
        with self.assertLogs("speech_service", "INFO"):
            self.player.flush()
        self.assertEqual(self.player.sequence, [("stop_stream", False)])
        # Once per stream, not in flush and stop_stream
        self.assertLess(time.monotonic() - begin, 0.38)

    def test_stop_after_underrun_waits_as_well(self):
        self.player.start_stream()
        self.player.playing = False  # CallbackStop is raised, the end is still to come
        threading.Timer(0.05, self.player.drain_event.set).start()
        self.player.stop_stream()
        self.assertEqual(self.player.sequence, [("stop_stream", True)])

    def test_calls_only_while_they_run(self):
        self.player.start_stream()
        self.player.drain_event.set()
        self.player.flush()
        self.assertEqual(self.player.calls, {})


@unittest.skipUnless(DEPENDENT, "numpy and soundfile missing")
class Detect(WithService):
    def test_hanging_call_in_the_status(self):
        self.assertIsNone(self.service._standstill())
        self._hang()
        with unittest.mock.patch.object(self.st, "CALL_REPORT", 0.0):
            self.assertEqual(self.service._standstill(0.0)["call"], "abort")
        me, (name, _) = next(iter(self.player.calls.items()))
        self.player.calls[me] = (name, time.monotonic() - 7)
        status = self.service._handle({"cmd": "status"})
        self.assertEqual(status["standstill"], {"call": "abort", "since_s": 7})
        self.assertTrue(status["output"]["hung"])
        self.service._state_report()
        content = json.loads(self.service.state_file().read_text(encoding="utf-8"))
        self.assertIn("output_failing", content)
        self.player.free.set()
        self.assertTrue(_wait_until(lambda: self.service._standstill() is None))
        self.assertFalse(self.service._handle({"cmd": "status"})["output"]["hung"])

    def _running(self, **extra):
        job = self.s.Job(text="x", voice="narrator", tempo=1.0, keep_breath=True,
                         round=self.service.round, **extra)
        self.service.in_progress = job
        self.service._progress = time.monotonic() - 61
        return job

    def test_job_without_progress(self):
        job = self._running()
        self.assertEqual(self.service._standstill()["call"], "job")
        # The sound still runs: the service has finished computing and speaks a long answer
        self.player.last_block = time.monotonic()
        self.assertIsNone(self.service._standstill())
        self.player.last_block = 0.0
        job.waiting = True  # another device speaks
        self.assertIsNone(self.service._standstill())
        job.waiting = False
        self.service.pause = True
        self.assertIsNone(self.service._standstill())
        self.service.pause = False
        self.service.in_progress = None
        self.assertIsNone(self.service._standstill())

    def test_delivered_job_never_stands_still(self):
        self._running(target=object())
        self.assertIsNone(self.service._standstill())


@unittest.skipUnless(DEPENDENT, "numpy and soundfile missing")
class WithoutSound(WithService):
    """As on 2026-12-24 (on Stimmwerk): the import of the audio output does not return, because
    Pa_Initialize waits for coreaudiod. Deliveries to other devices run all the same."""

    def setUp(self):
        super().setUp()
        self.service.player = None
        self.service.platform = "darwin"
        self._probe("")  # answers at once; never the real one, which asks Core Audio
        self.service.microphone_query = types.SimpleNamespace(device_running=lambda: False)
        self.service.headphones_query = types.SimpleNamespace(output=lambda *_: None,
                                                              confirmed_devices=lambda _: ())
        self.free = threading.Event()
        self.addCleanup(self.free.set)
        self.imports, self.import_errors, self.spoken = [], [], []
        test = self

        class Module(types.ModuleType):
            def __getattr__(self, name):
                if name != "AudioPlayer":
                    raise AttributeError(name)
                test.imports.append(1)
                test.free.wait(20)
                if test.import_errors:
                    raise OSError(test.import_errors.pop())
                return Base

        name = "mlx_audio.tts.audio_player"
        package = types.ModuleType("mlx_audio")
        package.tts = types.ModuleType("mlx_audio.tts")
        model = types.SimpleNamespace()

        def speak(model, job, *_):
            self.spoken.append(job.text)
            job.result.update({"aborted": False, "audio_s": 1.0})
            self.service._end(job, "done")

        for patch in (
                unittest.mock.patch.dict(sys.modules, {"mlx_audio": package,
                                                       "mlx_audio.tts": package.tts,
                                                       name: Module(name)}),
                unittest.mock.patch.object(self.s, "WINDOWS", False),
                unittest.mock.patch.object(self.s, "WITHOUT_SOUND_ROUND", 0.05),
                unittest.mock.patch.object(self.s, "choose_output", lambda: None),
                unittest.mock.patch.object(self.s.qwen, "load_tts_model", lambda: model),
                unittest.mock.patch.object(self.s.qwen, "load_reference", lambda *_: (None, "")),
                unittest.mock.patch.object(self.s.qwen, "load_manners", lambda *_: {}),
                unittest.mock.patch.object(self.service, "_breath_load", lambda: None),
                unittest.mock.patch.object(self.service, "_speak", speak),
                unittest.mock.patch.object(self.st, "SOUND_WAIT", 0.2)):
            patch.start()
            self.addCleanup(patch.stop)

    def _start(self, supervision=False):
        worker = threading.Thread(target=self.service._speaker, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(self.service.end.set)
        self.addCleanup(self.free.set)
        if supervision:
            threading.Thread(target=self.service._supervise, daemon=True).start()
        self.assertTrue(_wait_until(lambda: self.service.state == "ready"))

    def _job(self, text, delivered=False, **extra):
        job = self.s.Job(text=text, voice="narrator", tempo=1.0, keep_breath=True,
                         round=self.service.round, target=object() if delivered else None,
                         **extra)
        self.service._accepted[id(job)] = job
        self.service.jobs.put(job)
        return job

    def _probe(self, code: str):
        self.service.core_audio.command = [sys.executable, "-I", "-c", code]

    def test_delivery_arrives_the_local_job_waits(self):
        self._start()
        self.assertTrue(self.service.without_sound)
        local = self._job("Here.")
        delivered = self._job("There.", delivered=True)
        self.assertTrue(delivered.done.wait(3))
        self.assertFalse(local.done.wait(0.2))
        self.assertEqual(self.spoken, ["There."])
        self.free.set()
        self.assertTrue(local.done.wait(3))
        self.assertEqual(self.spoken, ["There.", "Here."])
        self.assertFalse(self.service.without_sound)
        self.assertIsNotNone(self.service.player)
        self.assertIs(self.service._core_audio_status()["hung"], False)

    def test_with_the_normal_start_the_order_stays(self):
        here = self._job("Here.")
        with unittest.mock.patch.object(self.st, "SOUND_WAIT", 5.0):
            threading.Timer(0.3, self.free.set).start()
            self._start()
        # After the model the service waited for the import instead of beginning without sound
        self.assertFalse(self.service.without_sound)
        self.assertTrue(here.done.wait(3))
        there = self._job("There.", delivered=True)
        self.assertTrue(there.done.wait(3))
        self.assertEqual(self.spoken, ["Here.", "There."])

    def test_waiting_local_ones_stop_and_expire(self):
        self._start()
        old = self._job("Old.")
        old.waiting_since -= self.s.MICROPHONE_MAX + 1
        question = self._job("Question.", priority=True, source="q")
        question.waiting_since -= self.s.MICROPHONE_MAX + 1
        new = self._job("New.", source="n", request={"cmd": "speak", "text": "New."})
        self.assertTrue(old.done.wait(3))
        self.assertFalse(question.done.is_set() or new.done.is_set())
        with self.service.jobs.mutex:
            self.assertEqual({a.text for a in self.service.jobs.queue}, {"Question.", "New."})
        self.service._stop("q")
        self.assertTrue(question.done.wait(3))
        self.assertEqual([a["text"] for a in self.service._open_jobs()], ["New."])
        self.assertEqual(self.spoken, [])

    def test_delivery_does_not_expire_when_cleaning_up(self):
        old = self._job("There.", delivered=True)
        old.waiting_since -= self.s.MICROPHONE_MAX + 1
        self.service._waiting_clean_up(local_only=True)
        self.assertFalse(old.done.is_set())
        self.service._waiting_clean_up()
        self.assertTrue(old.done.is_set())

    def test_import_fails(self):
        self.import_errors.append("PortAudio library not found")
        earlier = self._job("Earlier.")
        with self.assertLogs("speech_service", "ERROR"):
            self.free.set()
            self._start()
            self.assertTrue(earlier.done.wait(3))
        self.assertIn("PortAudio library not found", earlier.result["error"])
        output = self.service._handle({"cmd": "status"})["output"]
        self.assertTrue(output["failing"])
        self.assertIn("PortAudio library not found", output["message"])
        there = self._job("There.", delivered=True)
        self.assertTrue(there.done.wait(3))
        # The next local job tries again, and now it works
        self.assertEqual(len(self.imports), 1)
        later = self._job("Later.")
        self.assertTrue(later.done.wait(3))
        self.assertEqual(self.spoken, ["There.", "Later."])
        self.assertFalse(self.service._handle({"cmd": "status"})["output"]["failing"])

    def test_hang_stays_reported_until_the_probe_answers(self):
        answer = self.dir / "answers"
        # Hangs until the file is there; a probe after that answers at once
        self._probe("import os, sys, time\n"
                    f"while not os.path.exists({str(answer)!r}): time.sleep(0.02)\n")
        recovered = []
        with unittest.mock.patch.object(self.st, "PROBE_DEADLINE", 0.4), \
                unittest.mock.patch.object(self.st, "PROBE_SLOW", 0.3), \
                unittest.mock.patch.object(self.service, "_recover", recovered.append), \
                self.assertLogs("speech_service", "WARNING") as log_lines:
            wait = self._job("Waits.", request={"wait": True})
            local = self._job("Here.")
            self._start(supervision=True)
            self.assertTrue(_wait_until(lambda: self.service.core_audio.hung))
            self.assertTrue(wait.done.wait(3))
            self.assertIn("Core Audio", wait.result["error"])
            status = self.service._handle({"cmd": "status"})
            self.assertIs(status["core_audio"]["hung"], True)
            self.assertLess(abs(status["core_audio"]["since_ms"] - time.time() * 1000), 5000)
            self.assertIsNone(status["standstill"])
            self.assertFalse(status["output"]["hung"])

            def file():
                return json.loads(self.service.state_file().read_text(encoding="utf-8"))

            self.assertTrue(_wait_until(lambda: "output_failing" in file()))
            self.assertIs(file()["core_audio"]["hung"], True)
            self.service.active = time.monotonic() - 3600
            self.service.jobs.queue.clear()
            self.assertFalse(self.service._idle_over())
            self.service.jobs.put(local)
            # The import returns, coreaudiod still does not respond
            self.free.set()
            self.assertTrue(_wait_until(self.service._sound_done.is_set))
            self.assertFalse(local.done.wait(0.5))
            self.assertIs(self.service.core_audio.hung, True)
            self.assertIsNone(self.service.player)
            answer.touch()
            self.assertTrue(local.done.wait(5))
            self.assertIs(self.service.core_audio.hung, False)
            self.assertTrue(_wait_until(lambda: "output_failing" not in file()))
        self.assertEqual(recovered, [])
        self.assertEqual(sum("has not responded for" in z for z in log_lines.output), 1)
        self.assertEqual(self.spoken, ["Here."])

    def test_slow_import_without_a_hang(self):
        self._probe("")
        with self.assertNoLogs("speech_service", "ERROR"):
            self._start(supervision=True)
            self.assertTrue(_wait_until(lambda: self.service.core_audio.hung is False))
            self.assertNotIn("output_failing", json.loads(
                self.service.state_file().read_text(encoding="utf-8")))

    def test_end_while_the_import_hangs(self):
        # Without cleaning up: sys.exit would hang in Pa_Terminate
        worker = threading.Thread(target=self.service.run, daemon=True)
        worker.start()
        self.assertTrue(_wait_until(lambda: self.service.state == "ready"))
        self.service.end.set()
        worker.join(5)
        self.assertEqual(self.exits, [0])


@unittest.skipUnless(DEPENDENT, "numpy and soundfile missing")
class Probe(unittest.TestCase):
    """standstill.CoreAudio with probes that only pretend."""

    def setUp(self):
        import standstill
        self.st = standstill
        for name, value in (("PROBE_SLOW", 0.4), ("PROBE_DEADLINE", 0.8), ("PROBE_REST", 0.1)):
            patch = unittest.mock.patch.object(standstill, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.dir = Path(tempfile.mkdtemp(prefix="probe"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def _watch(self, code: str):
        watch = self.st.CoreAudio([sys.executable, "-I", "-S", "-c", code])

        def clean_up():
            if watch._probe is not None:
                watch._probe.kill()
                watch._probe.wait(5)

        self.addCleanup(clean_up)
        return watch

    def _until(self, watch, condition, suspicion=True) -> bool:
        since = time.monotonic() if suspicion else 0.0

        def round():
            watch.round(since)
            return condition()

        return _wait_until(round)

    def test_without_suspicion_no_probe(self):
        watch = self._watch("")
        self.assertFalse(watch.open())
        watch.round(0.0)
        self.assertFalse(watch.open())
        self.assertIsNone(watch.hung)

    def test_answer_means_healthy(self):
        watch = self._watch("")
        self.assertTrue(self._until(watch, lambda: watch.hung is False))

    def test_immediate_error_means_unknown(self):
        watch = self._watch(f"open({str(self.dir / 'n')!r}, 'a').write('x'); raise SystemExit(1)")
        with self.assertLogs("speech_service", "WARNING") as log_lines:
            self.assertTrue(self._until(watch, lambda: (self.dir / "n").exists()
                                        and len((self.dir / "n").read_text()) >= 3))
        self.assertIsNone(watch.hung)
        self.assertEqual(len(log_lines.output), 1)
        # A reported hang stays through it
        watch.hung = True
        self._until(watch, lambda: len((self.dir / "n").read_text()) >= 5)
        self.assertIs(watch.hung, True)

    def test_late_error_only_at_the_second_time(self):
        watch = self._watch("import time; time.sleep(0.5); raise SystemExit(1)")
        self.assertTrue(self._until(watch, lambda: watch._late == 1))
        self.assertIsNone(watch.hung)
        with self.assertLogs("speech_service", "ERROR"):
            self.assertTrue(self._until(watch, lambda: watch.hung))

    def test_never_two_probes(self):
        watch = self._watch("import time; time.sleep(60)")
        with self.assertLogs("speech_service", "ERROR") as log_lines, \
                unittest.mock.patch.object(self.st.subprocess, "Popen",
                                           wraps=subprocess.Popen) as popen:
            self.assertTrue(self._until(watch, lambda: watch.hung))
            for _ in range(20):
                watch.round(time.monotonic())
                time.sleep(0.02)
        self.assertEqual((popen.call_count, len(log_lines.output)), (1, 1))
        self.assertTrue(watch.open())

    @unittest.skipUnless(os.name == "posix", "only with SIGKILL")
    def test_probe_ends_with_the_service_even_after_sigkill(self):
        # The parent process starts a probe that "hangs" in Core Audio, and is killed
        child = ("import sys, time; sys.path.insert(0, sys.argv.pop(1)); import microphone; "
                 "microphone.answers = lambda: time.sleep(60); "
                 "microphone.PARENT_ROUND = 0.05; microphone.main(['--probe', sys.argv[1]])")
        parent = ("import sys, time; sys.path.insert(0, sys.argv[1]); import standstill; "
                  "s = standstill.CoreAudio([sys.executable, '-I', '-c', sys.argv[2], sys.argv[1]]); "
                  "s.round(1.0); print(s._probe.pid, flush=True); time.sleep(60)")
        process = subprocess.Popen([sys.executable, "-c", parent, str(REPO / "tools"), child],
                                   stdout=subprocess.PIPE, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait, 5)
        self.addCleanup(process.kill)
        probe = int(process.stdout.readline())

        def alive():
            try:
                os.kill(probe, 0)
                return True
            except ProcessLookupError:
                return False

        time.sleep(0.5)
        self.assertTrue(alive())
        process.kill()
        self.assertTrue(_wait_until(lambda: not alive()))


@unittest.skipUnless(DEPENDENT, "numpy and soundfile missing")
class Recover(WithService):
    def setUp(self):
        super().setUp()
        self.successors = []
        for target, name, value in (
                (self.s, "_service_process", lambda _, idle: self.successors.append(idle)),
                (self.st, "CALL_REPORT", 0.1), (self.st, "CALL_DEADLINE", 0.3)):
            patch = unittest.mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        # _standstill carries CALL_REPORT as its default, which a patch no longer changes
        real = self.service._standstill
        self.service._standstill = lambda deadline=0.1: real(deadline)

    def _supervision(self):
        thread = threading.Thread(target=self.service._supervise, daemon=True)
        thread.start()
        return thread

    def _accept(self, *requests):
        """As through the socket, one thread per request: whoever needs the player lock hangs."""
        for request in requests:
            nr = len(self.service._accepted)
            threading.Thread(target=self.service._handle, args=(request,), daemon=True).start()
            self.assertTrue(_wait_until(
                lambda n=nr: len(self.service._accepted) > n
                and all(a.nr for a in list(self.service._accepted.values()))))

    def _handover(self) -> dict:
        return json.loads(self.st.handover_file(self.path).read_text(encoding="utf-8"))

    def test_restart_with_all_waiting_ones(self):
        with self.assertLogs("speech_service", "INFO") as log_lines:
            self._hang()
            self.service.last_source = "z"
            now = int(time.time() * 1000)
            # The second one stays in _supersede at the player lock, before the queue
            self._accept(self._request("One.", "a"),
                         self._request("Two.", "b", supersede=now),
                         self._request("Three.", "c", priority=True))
            self.assertTrue(_wait_until(lambda: self.service.jobs.qsize() == 2))
            self._supervision().join(5)
        self.assertEqual(self.exits, [self.st.EXIT_RC])
        self.assertEqual(self.successors, [60])
        content = self._handover()
        self.assertEqual([a["text"] for a in content["jobs"]], ["One.", "Two.", "Three."])
        self.assertEqual(content["last_source"], "z")
        self.assertEqual(content["recovered"]["call"], "abort")
        self.assertEqual(self.st.handover_file(self.path).stat().st_mode & 0o777, 0o600)
        self.assertEqual(sum('"reason": "handed_over"' in z for z in log_lines.output), 3)

    def _restart_hangs(self):
        """The stream does not open, and the restart of PortAudio does not return; the job in the
        speaker opens it under the player lock."""
        free = threading.Event()
        self.addCleanup(free.set)
        sd = types.ModuleType("sounddevice")
        sd._terminate, sd._initialize = free.wait, lambda: None

        def broken(_):
            raise OSError("PaErrorCode -9986")

        for patch in (unittest.mock.patch.dict(sys.modules, {"sounddevice": sd}),
                      unittest.mock.patch.object(Base, "start_stream", broken),
                      unittest.mock.patch.object(self.s, "PORTAUDIO_DEADLINE", 0.2),
                      unittest.mock.patch.object(self.st, "SUPERVISION_WAIT", 3.0)):
            patch.start()
            self.addCleanup(patch.stop)
        self.player.restart = self.service._portaudio_restart
        self._running()
        errors = []

        def speaker():
            try:
                with self.service._player_lock:
                    self.player.start_stream()
            except OSError as e:
                errors.append(e)

        thread = threading.Thread(target=speaker, daemon=True)
        thread.start()
        return thread, errors

    def test_hanging_restart_of_portaudio(self):
        with self.assertLogs("speech_service", "INFO"):
            supervision = self._supervision()
            self.assertTrue(_wait_until(lambda: self.service._supervised))
            self._restart_hangs()
            self._accept(self._request("Waits.", "b"))
            supervision.join(5)
        self.assertEqual((self.exits, self.successors), ([self.st.EXIT_RC], [60]))
        content = self._handover()
        # Also the job that wanted to open the stream: it had not sounded yet
        self.assertEqual([a["text"] for a in content["jobs"]], ["Runs.", "Waits."])
        self.assertEqual(content["recovered"]["call"], "restart")

    def test_counter_check_restart_hangs_without_supervision(self):
        with self.assertLogs("speech_service", "INFO"):
            thread, errors = self._restart_hangs()
            thread.join(2)
        self.assertEqual(len(errors), 1)  # ends as an error instead of waiting
        self.assertEqual((self.exits, self.successors), ([], []))
        self.assertEqual(self.service._standstill()["call"], "restart")

    def test_counter_check_without_supervision_the_service_stands_still(self):
        self._hang()
        with self.assertLogs("speech_service", "INFO"):
            self._accept(self._request())
        time.sleep(0.6)
        self.assertEqual((self.exits, self.successors), ([], []))
        self.assertIsNotNone(self.service._standstill())

    def test_stopped_and_delivered_ones_do_not_come_along(self):
        with self.assertLogs("speech_service", "INFO"):
            self._accept(self._request("One.", "a"), self._request("Two.", "b"))
            delivered = self.s.Job(text="x", voice="narrator", tempo=1.0, keep_breath=True,
                                   round=0, target=object(), request=self._request())
            self.service.jobs.put(delivered)
            self._hang()
            # The stop does not get the lock, but counts all the same
            threading.Thread(target=self.service._stop, args=("a",), daemon=True).start()
            self.assertTrue(_wait_until(lambda: "a" in self.service._stopped))
            self.assertEqual([a["text"] for a in self.service._open_jobs()], ["Two."])

    def test_stop_for_all_counts_at_the_lock_too(self):
        with self.assertLogs("speech_service", "INFO"):
            self._accept(self._request("One.", "a"))
            self._hang()
            threading.Thread(target=self.service._stop, daemon=True).start()
            self.assertTrue(_wait_until(lambda: self.service._stop_all > 0))
            self.assertEqual(self.service._open_jobs(), [])

    def _running(self, **extra):
        self._accept(self._request("Runs.", "a", **extra))
        self.service.in_progress = self.service.jobs.get(timeout=5)

    def test_running_job_repeated_once(self):
        with self.assertLogs("speech_service", "INFO"):
            self._running()
            self.assertEqual([(a["text"], a["repeated"])
                              for a in self.service._open_jobs()], [("Runs.", True)])
            self._running(repeated=True)
            self.assertEqual(self.service._open_jobs(), [])

    def test_running_job_that_already_sounded_stays_out(self):
        with self.assertLogs("speech_service", "INFO") as log_lines:
            self._running()
            self.player.first_block = (0.0, 0.0, 0.0)
            self.assertEqual(self.service._open_jobs(), [])
        self.assertIn('"reason": "aborted"', log_lines.output[-1])

    def test_continuation_only_with_its_rest(self):
        self.service.jobs.put(self.s.Job(
            text="The rest.", voice="narrator", tempo=1.0, keep_breath=True, round=0,
            continuation=True, plan=[("The rest.", True)],
            request=self._request("The start. The rest.")))
        with self.assertLogs("speech_service", "INFO"):
            self.assertEqual([a["text"] for a in self.service._open_jobs()], ["The rest."])

    def test_if_the_call_returns_no_restart(self):
        with unittest.mock.patch.object(self.st, "trace",
                                        lambda _: self.player.free.set() or time.sleep(0.2)), \
                self.assertLogs("speech_service", "INFO") as log_lines:
            self._hang()
            thread = self._supervision()
            self.assertTrue(_wait_until(lambda: any("returned after all" in z
                                                    for z in log_lines.output)))
            self.service.end.set()
            thread.join(5)
        self.assertEqual((self.exits, self.successors), ([], []))

    def test_after_two_restarts_no_successor(self):
        now = time.time()
        for earlier, expected in (([now - 700, now - 100], [60]),
                                  ([now - 200, now - 100], [])):
            with self.subTest(expected=expected):
                self.successors.clear()
                self.service._restarts = earlier
                self.service._standstill = lambda *_: {"call": "abort", "since_s": 10}
                with self.assertLogs("speech_service", "WARNING"):
                    self.service._recover(self.service._standstill())
                self.service.end.clear()
                self.assertEqual(self.successors, expected)
                # The count goes along, even if only the next job starts the service
                self.assertGreaterEqual(len(self._handover()["restarts"]), 2)


@unittest.skipUnless(DEPENDENT, "numpy and soundfile missing")
class TakeOver(WithService):
    def _write(self, **extra):
        self.assertTrue(self.st.hand_over(self.path, {
            "jobs": [self._request("One.", "a"), self._request("Two.", "b", priority=True)],
            "last_source": "z", "restarts": [1.5],
            "recovered": {"time_ms": 5, "call": "abort", "trace": ""}, **extra}))

    def test_successor_speaks_on(self):
        self._write()
        with self.assertLogs("speech_service", "INFO"):
            self.service._take_from_predecessor()
        # Priority orders as usual
        self.assertEqual([a.text for a in self.service.jobs.queue], ["Two.", "One."])
        self.assertEqual((self.service.last_source, self.service._restarts), ("z", [1.5]))
        self.assertEqual(self.service._handle({"cmd": "status"})["recovered"]["time_ms"], 5)
        self.assertFalse(self.st.handover_file(self.path).exists())

    def test_old_and_broken_handover_never_sounds(self):
        self._write()
        file = self.st.handover_file(self.path)
        content = json.loads(file.read_text(encoding="utf-8"))
        for text in (json.dumps({**content, "time": time.time() - 121}), "{broken", "[]"):
            with self.subTest(text=text[:10]), self.assertLogs("speech_service", "INFO"):
                file.write_text(text, encoding="utf-8")
                self.service._take_from_predecessor()
                self.assertEqual(self.service.jobs.qsize(), 0)
                self.assertFalse(file.exists())

    def test_successor_waits_for_the_lock(self):
        import file_lock
        with open(self.path.with_suffix(".lock"), "a+") as holder:
            self.assertTrue(file_lock.try_lock(holder))
            threading.Timer(0.3, lambda: file_lock.release(holder)).start()
            with unittest.mock.patch.object(self.service, "_speaker", lambda: None):
                thread = threading.Thread(target=self.service.run, args=(True,), daemon=True)
                thread.start()
                self.assertTrue(_wait_until(lambda: self.s._reachable(self.path)))
                if sys.platform != "win32":
                    self.assertEqual(self.path.with_suffix(".lock").read_text(), str(os.getpid()))
                self.service.end.set()
                thread.join(5)


@unittest.skipUnless(DEPENDENT and sys.platform != "win32", "numpy and soundfile missing")
class Quit(WithService):
    def test_service_ends_despite_hanging_output(self):
        with unittest.mock.patch.object(self.service, "_speaker", lambda: None), \
                unittest.mock.patch.dict(os.environ, {"SPEECH_SERVICE_SOCKET": str(self.path)}), \
                self.assertLogs("speech_service", "INFO") as log_lines:
            thread = threading.Thread(target=self.service.run, daemon=True)
            thread.start()
            self.assertTrue(_wait_until(lambda: self.s._reachable(self.path)))
            self._hang()
            self.assertEqual(self.s.quit_service(self.path), 0)
            thread.join(5)
        self.assertEqual(self.exits, [0])
        self.assertTrue(any("ends without it" in z for z in log_lines.output))
        self.assertFalse(self.path.exists())

    def _hung_process(self, kind: str) -> subprocess.Popen:
        script = self.dir / "speech_service.py"
        script.write_text(STANDS_STILL, encoding="utf-8")
        process = subprocess.Popen([sys.executable, str(script), "--serve",
                                    str(self.path.with_suffix(".lock")), kind],
                                   stdout=subprocess.PIPE, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        self.assertEqual(process.stdout.readline().strip(), "ready")
        return process

    def test_without_reply_sigterm_then_sigkill(self):
        # Without a socket, like a service that removed it at the end and then got stuck
        for kind, expected in (("hears", signal.SIGTERM), ("deaf", signal.SIGKILL)):
            with self.subTest(kind=kind), self.assertLogs("speech_service", "WARNING"), \
                    unittest.mock.patch.object(self.st, "TERM_WAIT", 0.5):
                process = self._hung_process(kind)
                self.s.DEFAULT_LOG.unlink(missing_ok=True)
                self.assertEqual(self.s.quit_service(self.path), 0)
                self.assertEqual(process.wait(5), -expected)
                # The service itself writes nothing any more after SIGKILL
                line = self.s.DEFAULT_LOG.read_text(encoding="utf-8")
                self.assertIn(f"Service {self.path} does not end on quit", line)
                self.assertIn(f"({os.getpid()})", line)

    def test_foreign_process_stays_alive(self):
        import file_lock
        foreign = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(foreign.wait)
        self.addCleanup(foreign.kill)
        with open(self.path.with_suffix(".lock"), "a+") as holder:
            self.assertTrue(file_lock.try_lock(holder))
            holder.write(str(foreign.pid))
            holder.flush()
            with self.assertLogs("speech_service", "ERROR"):
                self.assertEqual(self.s.quit_service(self.path), 1)
        self.assertIsNone(foreign.poll())

    def test_without_service_nothing_to_do(self):
        self.assertEqual(self.s.quit_service(self.path), 0)


# Stands for speech_service.py --serve: as soon as the file "go" is there, it writes down whom it
# belongs to
DETAILS = """
import json, os, sys, time
from pathlib import Path
dir = Path(sys.argv[0]).parent
end = time.monotonic() + 20
while not (dir / "go").exists() and time.monotonic() < end:
    time.sleep(0.02)
(dir / "new").write_text(json.dumps({
    "arguments": sys.argv[1:], "parent": os.getppid(),
    "own_session": os.getsid(0) == os.getpid(),
    "environment": sorted(os.environ), "successor": os.environ.get("SPEECH_SERVICE_SUCCESSOR")}))
(dir / "new").rename(dir / "details")
"""


@unittest.skipUnless(DEPENDENT and sys.platform != "win32", "numpy and soundfile missing")
class Detached(unittest.TestCase):
    """The service does not belong to the session that started it: on Stimmwerk, T3 Code ended it 18
    times with SIGKILL on 2026-12-24 when the session ended."""

    def setUp(self):
        import speech_service
        self.s = speech_service
        self.dir = Path(tempfile.mkdtemp(prefix="detached"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        (self.dir / "service.py").write_text(DETAILS, encoding="utf-8")
        patch = unittest.mock.patch.object(self.s, "SCRIPT", self.dir / "service.py")
        patch.start()
        self.addCleanup(patch.stop)

    def _start(self, *arguments) -> dict:
        with open(self.dir / "log", "a", encoding="utf-8") as log_file:
            self.s._service_process(log_file, *arguments)
        (self.dir / "go").touch()
        self.assertTrue(_wait_until((self.dir / "details").exists, 20),
                        (self.dir / "log").read_text(encoding="utf-8"))
        return json.loads((self.dir / "details").read_text(encoding="utf-8"))

    def test_does_not_belong_to_the_caller(self):
        with unittest.mock.patch.dict(os.environ, {"T3CODE_CLAUDE_CLI": "session-1"}):
            details = self._start()
        # Both count: T3 Code finds descendants through the parents and through the variable
        self.assertNotEqual(details["parent"], os.getpid())
        self.assertNotIn("T3CODE_CLAUDE_CLI", details["environment"])
        self.assertTrue(details["own_session"])
        self.assertEqual(details["arguments"], ["--serve"])

    def test_successor_gets_idle_time_and_mark(self):
        details = self._start(90.0)
        self.assertEqual(details["arguments"], ["--serve", "--idle", "90.0"])
        self.assertEqual(details["successor"], "1")

    def test_failed_start_is_reported(self):
        for code, text in (("raise SystemExit(3)", "exit 3"),
                           ("import time; time.sleep(30)", "not done after 0.3 s")):
            with self.subTest(text), unittest.mock.patch.object(self.s, "DETACHER_PY", code), \
                    unittest.mock.patch.object(self.s, "DETACHER_WAIT",
                                               0.3 if "sleep" in code else 10.0), \
                    self.assertRaisesRegex(OSError, text):
                self.s._service_process(subprocess.DEVNULL)


# A service without a model in the main thread, because only there it catches SIGTERM
SERVICE_WITHOUT_MODEL = """
import logging, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import speech_service
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
service = speech_service.Service(Path(sys.argv[2]), 60)
service._speaker = lambda: None
sys.exit(service.run())
"""


@unittest.skipUnless(DEPENDENT and sys.platform != "win32", "numpy and soundfile missing")
class ServiceEnd(WithService):
    """Every end stands once in the log with its reason. In the night to 2026-12-24 the service
    started anew 16 times on Stimmwerk, and no line said why the one before had ended."""

    def _run(self, trigger=lambda: None) -> list[str]:
        """Let the service run, call trigger as soon as it listens, and return the reasons behind
        "Service … ends: "."""
        with unittest.mock.patch.object(self.service, "_speaker", lambda: None), \
                self.assertLogs("speech_service", "INFO") as log_lines:
            thread = threading.Thread(target=self.service.run, daemon=True)
            thread.start()
            self.assertTrue(_wait_until(lambda: self.s._reachable(self.path)))
            trigger()
            thread.join(10)
            self.assertFalse(thread.is_alive())
        mark = f"Service {self.path} ends: "
        return [z.split(mark, 1)[1] for z in log_lines.output if mark in z]

    def test_quit_names_the_caller_and_its_ancestors(self):
        # A process of its own like speak.sh --quit; hidden stands only in its arguments
        script = ("import socket, sys\n"
                  "s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1])\n"
                  "s.sendall(b'{\"cmd\": \"quit\"}\\n'); print(s.recv(100).decode())")
        child = []

        def call():
            child.append(subprocess.Popen([sys.executable, "-c", script, str(self.path), "hidden"],
                                          stdout=subprocess.PIPE, text=True))
            self.assertIn('"ok": true', child[0].communicate(timeout=10)[0])

        reasons = self._run(call)
        self.assertEqual(len(reasons), 1, reasons)
        self.assertRegex(reasons[0], rf"^quit, from [^<]+ \({child[0].pid}\) < "
                                     rf"[^<]+ \({os.getpid()}\)")
        self.assertNotIn("hidden", reasons[0])

    def test_quit_after_load_error(self):
        self.service.state = "error"
        reasons = self._run(
            lambda: self.service._handle({"cmd": "quit", "error_only": True}))
        self.assertEqual(reasons, ["quit after load error, from unknown"])

    def test_idle(self):
        self.service.idle = 0.1
        self.assertEqual(self._run(), ["idle, 0.1 s without a job"])

    def test_replaced_core(self):
        self.service.version = "v1.0.0"
        self.service.active = time.monotonic() - self.s.CORE_REST - 1
        with unittest.mock.patch.object(self.s, "core_version", return_value="v1.1.0"):
            reasons = self._run()
        self.assertEqual(len(reasons), 1, reasons)
        self.assertTrue(reasons[0].startswith("core replaced from v1.0.0 to v1.1.0"), reasons)

    def test_sigterm(self):
        process = subprocess.Popen(
            [sys.executable, "-B", "-c", SERVICE_WITHOUT_MODEL, str(REPO / "tools"),
             str(self.path)], stderr=subprocess.PIPE, text=True)
        self.addCleanup(process.kill)
        self.assertTrue(_wait_until(lambda: self.s._reachable(self.path), 20))
        process.terminate()
        log_lines = process.communicate(timeout=10)[1]
        self.assertEqual(process.returncode, 0, log_lines)
        self.assertEqual(log_lines.count(f"Service {self.path} ends: SIGTERM\n"), 1, log_lines)

    def test_error_while_setting_up(self):
        with unittest.mock.patch.object(self.service, "_server_open",
                                        side_effect=OSError("Path too long")), \
                self.assertLogs("speech_service", "INFO") as log_lines, \
                self.assertRaises(OSError):
            self.service.run()
        self.assertIn(f"Service {self.path} ends: error, OSError: Path too long",
                      log_lines.output[-1])

    def test_standstill(self):
        self.service._standstill = lambda *_: {"call": "abort", "since_s": 10}
        with unittest.mock.patch.object(self.s, "_service_process"), \
                self.assertLogs("speech_service", "INFO") as log_lines:
            self.service._recover(self.service._standstill())
        self.assertEqual(self.exits, [self.st.EXIT_RC])
        self.assertIn(f"Service {self.path} ends: standstill (abort)", log_lines.output[-1])

    def test_the_first_reason_counts(self):
        self.service._service_end("SIGTERM")
        self.service._service_end("idle")
        self.assertEqual(self.service.end_reason, "SIGTERM")

    def test_sender_ends_after_its_deadline(self):
        # If ps does not answer, --quit must not wait for it; Linux reads /proc without ps
        def hangs(_, deadline):
            time.sleep(deadline)

        with unittest.mock.patch.object(self.st, "SENDER_DEADLINE", 0.2), \
                unittest.mock.patch.object(self.st, "_process", hangs):
            begin = time.monotonic()
            self.assertEqual(self.st.sender(os.getpid()), "unknown")
        self.assertLess(time.monotonic() - begin, 1.0)


@unittest.skipUnless(DEPENDENT, "numpy and soundfile missing")
class Deadlines(unittest.TestCase):
    """Without WithService, which shortens QUIT_STOP."""

    def test_the_service_answers_before_the_deadline_of_the_caller(self):
        import speech_service
        import standstill
        self.assertLess(speech_service.QUIT_STOP + standstill.SENDER_DEADLINE,
                        speech_service.QUIT_REPLY)


class Trace(unittest.TestCase):
    def test_own_old_ones_gone_foreign_ones_stay(self):
        import standstill
        dir = Path(tempfile.mkdtemp(prefix="still"))
        self.addCleanup(shutil.rmtree, dir, True)
        for name in ("hang-20260101-000000-1.txt", "hang-20260102-000000-1.txt",
                     "hang-20260103-000000-1.txt", "hang_2026-12-24_sample.txt"):
            (dir / name).write_text("x", encoding="utf-8")
        with unittest.mock.patch.object(standstill.sys, "platform", "linux"):
            file = standstill.trace(dir)
        self.assertIn("test_own_old_ones_gone_foreign_ones_stay", file.read_text(encoding="utf-8"))
        self.assertEqual(sorted(p.name for p in dir.iterdir()),
                         ["hang-20260102-000000-1.txt", "hang-20260103-000000-1.txt",
                          file.name, "hang_2026-12-24_sample.txt"])


if __name__ == "__main__":
    unittest.main()
