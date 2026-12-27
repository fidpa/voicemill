"""
test_chain.py - Evaluation of the measuring points of the chain (tools/chain.py)

Sample lines of hook script and service in a test directory; checked are the links, the
attribution by ID and what is counted instead of computed. Standard library only; the
comparison with the path of the service needs numpy and soundfile.

Usage:
    .venv/bin/python -m unittest tests.test_chain -v
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "integrations" / "claude-code"))

import chain  # noqa: E402

DEPENDENCIES = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))

HOOK = {"chain": "aaaa0001", "part": "hook", "t0_ms": 1_000_000, "mono_ms": 500_000,
        "stdin_ms": 40, "transcript_ms": 60, "before_popen_ms": 70, "handover_ms": 75,
        "event": "approval", "transcript": "main", "tool": "Bash"}
PLAY = {"chain": "aaaa0001", "part": "play", "t0_ms": 1_000_080, "mono_ms": 500_080,
        "begin_ms": 50, "devices_ms": 900, "call_ms": 901, "accepted_ms": 1100,
        "path": "here", "device": "here"}
RECEIVED = {"nr": 1, "chain": "aaaa0001", "received_ms": 1_001_000, "client_ms": 120,
            "source_k": "q1", "delivered": False, "in_progress": True, "ahead": 0,
            "cold": False}
END = {"nr": 1, "reason": "done", "received_ms": 1_001_000, "chain": "aaaa0001",
       "fetched_ms": 5, "microphone_ms": 30, "takeover_ms": 31, "plan_ms": 40,
       "lock_ms": 41, "computed_ms": 1500, "enqueued_ms": 1501, "start_ms": 1600,
       "sound_ms": 1700, "silence_ms": 50, "factor": 0.41, "sound_source": "dac",
       "first_chars": 80, "first_stock": False, "start_reason": "short"}
# A delivered job of another device held the speaker when the approval came in
FOREIGN_RECEIVED = {"nr": 2, "received_ms": 1_000_500, "source_k": "q9", "delivered": True}
FOREIGN_END = {"nr": 2, "reason": "done", "received_ms": 1_000_500, "fetched_ms": 0,
               "end_ms": 1000}


def _line(moment: str, source: str, kind: str, values: dict) -> str:
    return f"{moment} {source}{kind}: {json.dumps(values, ensure_ascii=False)}\n"


class Evaluation(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="chain"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.hook = self.tmp / "playback.log"
        self.service = self.tmp / "speech_service.log"

    def _write(self, hooks: list[dict], service: list[tuple[str, dict]]) -> None:
        with open(self.hook, "w", encoding="utf-8") as file:
            file.write("2026-12-08 10:00:00 claude_speak: Job: 50 characters\n")
            for values in hooks:
                file.write(_line("2026-12-08 10:00:00", "claude_speak: ", "Chain", values))
        with open(self.service, "w", encoding="utf-8") as file:
            # Progress bar without a line end and a line from the time before the measuring points
            file.write("Fetching 12 files: 100%|██████████| 12/12 [00:00<00:00]")
            file.write(_line("10:00:00", "", "Job", {"chunks": 1, "first_audio_s": 2.1}))
            file.write("broken: Job: {not json\n")
            for kind, values in service:
                file.write(_line("10:00:01", "", kind, values))

    def _evaluate(self, *argv: str) -> dict:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            rc = chain.main(["--json", "--hook-log", str(self.hook), "--service-log",
                             str(self.service), *argv])
        self.assertEqual(rc, 0)
        return json.loads(output.getvalue())

    def test_links_of_an_approval(self):
        self._write([HOOK, PLAY], [("Received", RECEIVED), ("Job", END)])
        result = self._evaluate()
        values = {k.split("|")[0]: v["median"] for k, v in result["links"].items()
                  if k.endswith("|approval")}
        self.assertEqual(values, {
            "hook_stdin": 40, "transcript": 20, "hook_handover": 15, "play_start": 60,
            "device_choice": 850, "client": 120, "queue": 5, "microphone": 25, "takeover": 1,
            "voice_plan": 9, "player_lock": 1, "first_chunk": 1459, "start_threshold": 99,
            "stream_dac": 50, "silence": 50, "total": 2700, "total_enqueued": 2501,
            "own": 2669})
        self.assertIn("tail_percent", result)
        self.assertEqual(result["links"]["transcript|outcome main"]["median"], 20)
        self.assertEqual(result["links"]["start_threshold|reason short"]["median"], 99)

    def test_streaming_and_underruns(self):
        streamed = {**END, "first_streamed": True, "starts": 2, "gaps_ms": 420}
        second = {**RECEIVED, "nr": 5, "chain": "eeee0005", "received_ms": 1_004_000}
        whole = {**END, "nr": 5, "chain": "eeee0005", "received_ms": 1_004_000,
                 "first_streamed": False, "starts": 1}
        # Without the field first_streamed: the service computed too slowly last to stream
        third = {**RECEIVED, "nr": 6, "chain": "eeee0007", "received_ms": 1_008_000}
        slow = {**END, "nr": 6, "chain": "eeee0007", "received_ms": 1_008_000, "starts": 2,
                "gaps_ms": 3000}
        self._write([HOOK, PLAY, {**HOOK, "chain": "eeee0005"}],
                    [("Received", RECEIVED), ("Job", streamed),
                     ("Received", second), ("Job", whole),
                     ("Received", third), ("Job", slow)])
        result = self._evaluate()
        links, counters = result["links"], result["counters"]
        self.assertEqual((links["first_chunk|streamed"]["n"],
                          links["first_chunk|whole"]["n"]), (1, 1))
        self.assertEqual((counters["underrun:streamed/yes"], counters["underrun:whole/no"]),
                         (1, 1))
        self.assertEqual([links[f"gaps|{g}"]["values"]
                          for g in ("per job with a gap", "streamed", "whole")],
                         [[420, 3000], [420], [3000]])

    def test_device_choice_by_kind(self):
        immediate = {**PLAY, "chain": "eeee0006", "choice": "immediate", "devices_ms": 90}
        self._write([HOOK, PLAY, {**HOOK, "chain": "eeee0006"}, immediate], [])
        links = self._evaluate()["links"]
        self.assertEqual(links["device_choice|choice immediate"]["median"], 40)
        self.assertEqual(links["device_choice|choice unknown"]["median"], 850)

    def test_queue_by_cause(self):
        self._write([HOOK, PLAY], [("Received", FOREIGN_RECEIVED), ("Received", RECEIVED),
                                   ("Job", FOREIGN_END), ("Job", END)])
        links = self._evaluate()["links"]
        self.assertEqual(links["queue|behind_delivered"]["n"], 1)
        self.assertNotIn("queue|free", links)

    def test_waiting_time_by_cause_and_rest_of_the_own_announcement(self):
        # A question (30 s of sound) of the session q1; while it sounds, a delivered job of
        # another session and the stop of q1 come in. The stop waits 25 s, of which 20 s until
        # the end of the question; its rest at the receipt of the stop is 20 s. Waiting over ten
        # minutes (pause at the microphone) does not count
        question = {"nr": 10, "received_ms": 2_000_000, "source_k": "q1", "priority": True}
        stop = {"nr": 11, "received_ms": 2_010_000, "source_k": "q1"}
        foreign = {"nr": 12, "received_ms": 2_005_000, "source_k": "q2", "delivered": True}
        pause = {"nr": 13, "received_ms": 2_001_000, "source_k": "q3"}
        service = [("Received", e) for e in (question, foreign, stop, pause)] + [
            ("Job", {"nr": 10, "reason": "done", "received_ms": 2_000_000,
                     "fetched_ms": 0, "end_ms": 30_000}),
            ("Job", {"nr": 12, "reason": "done", "received_ms": 2_005_000,
                     "fetched_ms": 25_000, "end_ms": 26_000}),
            ("Job", {"nr": 11, "reason": "done", "received_ms": 2_010_000,
                     "fetched_ms": 25_000, "end_ms": 40_000}),
            ("Job", {"nr": 13, "reason": "done", "received_ms": 2_001_000,
                     "fetched_ms": 700_000, "end_ms": 710_000})]
        self._write([], service)
        result = self._evaluate()
        self.assertEqual(result["causes"], {
            "delivered behind priority, other session":
                {"n": 1, "total_s": 25, "until_end_s": 25, "share_percent": 50.0},
            "normal behind priority, own session":
                {"n": 1, "total_s": 25, "until_end_s": 20, "share_percent": 50.0}})
        self.assertEqual(result["rest_of_own_announcement"],
                         {"n": 1, "total_s": 20, "median_ms": 20_000})
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            chain.main(["--hook-log", str(self.hook), "--service-log", str(self.service)])
        self.assertIn("Rest of the own announcement at the receipt: 1 cases, total 20 s, "
                      "median 20000 ms", output.getvalue())
        self.assertIn("normal behind priority, own session", output.getvalue())

    def test_counted_instead_of_computed(self):
        stop = {**HOOK, "chain": "bbbb0002", "event": "stop", "transcript_ms": None}
        silent = {**HOOK, "chain": "cccc0003", "event": "stop"}
        silent_play = {**PLAY, "chain": "cccc0003", "path": "no_device", "device": "none"}
        open_job = {**RECEIVED, "nr": 3, "chain": "bbbb0002", "received_ms": 1_002_000}
        without_hook = {**RECEIVED, "nr": 4, "chain": "dddd0004", "received_ms": 1_003_000}
        backwards = {**PLAY, "mono_ms": 400_000}  # start of play before the hook
        self._write([HOOK, backwards, stop, silent, silent_play],
                    [("Received", RECEIVED), ("Job", END), ("Received", open_job),
                     ("Received", without_hook)])
        counters = self._evaluate()["counters"]
        self.assertEqual(counters["service_without_end"], 2)
        self.assertEqual(counters["service_without_hook"], 1)
        self.assertEqual(counters["path:stop/no_device"], 1)
        self.assertEqual(counters["path:stop/direct"], 1)
        self.assertEqual(counters["negative:play_start"], 1)
        self.assertEqual(counters["end:done"], 1)
        self.assertNotIn("hook_without_service", counters)  # silent and open have their reason

    def test_small_groups_with_values_large_with_p90(self):
        hooks, service = [], []
        for i in range(25):
            ident = f"{i:08x}"
            hooks.append({**HOOK, "chain": ident, "stdin_ms": i})
            service += [("Received", {**RECEIVED, "nr": i, "chain": ident,
                                      "received_ms": 1_001_000 + i})]
        hooks.append({**HOOK, "chain": "eeee0005", "event": "abort"})
        self._write(hooks, service)
        links = self._evaluate()["links"]
        self.assertEqual((links["hook_stdin|approval"]["median"],
                          links["hook_stdin|approval"]["p90"]), (12, 22))
        self.assertEqual(links["hook_stdin|abort"]["values"], [40])
        self.assertNotIn("p90", links["hook_stdin|abort"])

    def test_aborted_and_quiet_without_sound(self):
        for end in ({**END, "reason": "aborted"}, {**END, "factor": 0}):
            self._write([HOOK, PLAY], [("Received", RECEIVED), ("Job", end)])
            links = self._evaluate()["links"]
            self.assertNotIn("total|all", links)
            self.assertIn("total_enqueued|all", links)

    def test_continuation_does_not_count_for_the_first_sound(self):
        continuation = {**END, "continuation": True, "sound_ms": 99_000}
        self._write([HOOK, PLAY], [("Received", RECEIVED),
                                   ("Job", {**END, "reason": "paused"}),
                                   ("Job", continuation)])
        result = self._evaluate()
        self.assertEqual(result["links"]["total|all"]["median"], 2700)
        self.assertEqual((result["counters"]["end:paused"],
                          result["counters"]["end:done"]), (1, 1))

    def test_since_filters_by_day(self):
        self._write([HOOK], [("Received", RECEIVED)])
        self.assertEqual(self._evaluate("--since", "2026-12-08")["links"], {})
        self.assertNotEqual(self._evaluate("--since", "01/01/1970")["links"], {})

    def test_reads_older_generations(self):
        # Hook and receipt in the generation .1, the end in the newest file: as it looks after
        # the rotation in the middle of a job
        self._write([HOOK, PLAY], [("Received", RECEIVED)])
        self.hook.rename(self.tmp / "playback.log.1")
        self.service.rename(self.tmp / "speech_service.log.1")
        self.hook.write_text("", encoding="utf-8")
        self.service.write_text(_line("10:00:02", "", "Job", END), encoding="utf-8")
        self.assertEqual(chain.log_generations(self.service),
                         [self.tmp / "speech_service.log.1", self.service])
        self.assertEqual(self._evaluate()["links"]["total|approval"]["median"], 2700)

    def test_names_the_start_when_since_lies_before(self):
        t0 = int(time.mktime((2026, 12, 10, 12, 0, 0, 0, 0, -1)) * 1000)
        self._write([{**HOOK, "t0_ms": t0}], [("Received", {**RECEIVED, "received_ms": t0})])
        error = io.StringIO()
        with contextlib.redirect_stderr(error):
            self.assertEqual(self._evaluate("--since", "2026-12-08")["logs_from"],
                             "12/10/2026")
        self.assertIn("only reach back to 12/10/2026", error.getvalue())
        with contextlib.redirect_stderr(io.StringIO()) as error:
            self.assertNotIn("logs_from", self._evaluate("--since", "2026-12-10"))
        self.assertEqual(error.getvalue(), "")

    def test_wrong_call_and_missing_log(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as end:
                chain.main(["--since", "yesterday"])
            self.assertEqual(end.exception.code, 2)
            self.assertEqual(chain.main(["--hook-log", str(self.tmp / "missing.log")]), 1)

    def test_table_without_error(self):
        self._write([HOOK, PLAY], [("Received", RECEIVED), ("Job", END)])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(chain.main(["--hook-log", str(self.hook), "--service-log",
                                         str(self.service)]), 0)
        self.assertIn("Total: hook to first sound", output.getvalue())


class Paths(unittest.TestCase):
    def test_playback_log_as_in_the_hook_script(self):
        import claude_speak
        with tempfile.TemporaryDirectory() as dir, \
                mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": dir}):
            self.assertEqual(chain.hook_log(),
                             claude_speak.state_dir() / "playback.log")
        self.assertEqual(set(chain.EVENTS), set(claude_speak.CHAIN_EVENTS))

    @unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
    def test_speech_service_log_as_in_the_service(self):
        import speech_service
        self.assertEqual(chain.service_log(), speech_service.DEFAULT_LOG)


if __name__ == "__main__":
    unittest.main()
