"""
test_vocals.py - Recorded vocal sounds in the text (tools/vocals.py) and their use in the service

Without a model: a stand-in replaces the computing, the vocal sounds are generated tones. Without
numpy and soundfile the test skips itself.

Usage:
    .venv/bin/python -m unittest tests.test_vocals -v
"""

import importlib.util
import itertools
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))

DEPENDENT = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))
SR = 24000
VOICE = "tester"


def _sine(duration: float, height: float = 0.3, silent: float = 0.0):
    """Tone of duration seconds at 440 Hz with silent seconds of silence before and after it."""
    import numpy as np
    sound = height * np.sin(2 * np.pi * 440 * np.arange(int(duration * SR)) / SR)
    margin = np.zeros(int(silent * SR))
    return np.concatenate([margin, sound, margin]).astype(np.float32)


class WithVoice(unittest.TestCase):
    """Voice with a folder of its own: laugh_1, laugh_2, hm and yawn_1, each of its own length."""

    LENGTHS = (("laugh_1", 1.5), ("laugh_2", 2.0), ("hm", 0.4), ("yawn_1", 1.2))

    def setUp(self):
        import numpy as np
        import qwen
        import soundfile
        import vocals
        self.vocals, self.np, self.qwen, self.sf = vocals, np, qwen, soundfile
        self.dir = Path(tempfile.mkdtemp(prefix="vocals"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        for patch in (unittest.mock.patch.object(qwen, "OWN_VOICES", self.dir),):
            patch.start()
            self.addCleanup(patch.stop)
        soundfile.write(str(self.dir / f"{VOICE}.wav"), _sine(2.0, 0.1), SR)
        (self.dir / f"{VOICE}.txt").write_text("Text.", encoding="utf-8")
        self.vocal_dir = self.dir / VOICE / "vocals"
        self.vocal_dir.mkdir(parents=True)
        for name, duration in self.LENGTHS:
            self._write(name, _sine(duration, silent=0.3))

    def _write(self, name: str, sound, rate: int = SR) -> Path:
        path = self.vocal_dir / f"{name}.wav"
        self.sf.write(str(path), sound, rate, subtype="FLOAT")
        return path


@unittest.skipUnless(DEPENDENT, "numpy and soundfile missing")
class Split(unittest.TestCase):
    def setUp(self):
        import vocals
        self.vocals = vocals

    def _parts(self, text: str, *available: str) -> list:
        return [t if isinstance(t, str) else t[0]
                for t in self.vocals.split(text, lambda n: n if n in available else None)]

    def test_start_middle_end(self):
        self.assertEqual(self._parts("[laugh] That is good.", "laugh"),
                         ["laugh", " That is good."])
        self.assertEqual(self._parts("That is just [laugh] crazy.", "laugh"),
                         ["That is just ", "laugh", " crazy."])
        self.assertEqual(self._parts("That is good. [laugh]", "laugh"),
                         ["That is good. ", "laugh"])
        self.assertEqual(self._parts("[laugh] [hm]", "laugh", "hm"), ["laugh", "hm"])

    def test_punctuation_behind_the_sound_goes_to_the_text_before_it(self):
        for text, before in (("That is good [laugh].", "That is good."),
                             ("That is good, [laugh].", "That is good."),
                             ("That is good! [laugh].", "That is good! "),
                             ("Well [laugh], I guess.", "Well,")):
            with self.subTest(text=text):
                self.assertEqual(self._parts(text, "laugh")[:2], [before, "laugh"])

    def test_unknown_sound_is_dropped_and_the_sentence_stays_whole(self):
        for text, expected in (("That is just [whistle] crazy.", "That is just crazy."),
                               ("[whistle] Hello.", "Hello."),
                               ("[whistle]. Hello.", "Hello."),
                               ("Yes, [whistle], good.", "Yes, good."),
                               ("Good [whistle].", "Good."),
                               ("One. [whistle]\n\nTwo.", "One. \n\nTwo.")):
            with self.subTest(text=text):
                self.assertEqual(self._parts(text), [expected])
                self.assertEqual(self.vocals.remove(text), expected)
        self.assertEqual(self._parts("[whistle]"), [])
        self.assertEqual(self._parts("Yes [whistle] so [laugh] good.", "laugh"),
                         ["Yes so ", "laugh", " good."])

    def test_what_is_not_a_vocal_sound(self):
        for text in ("See [1] and [a].", "A [link](https://example.org) here.",
                     "An [x] and [two words] and [a_b].", "List [ ] open."):
            with self.subTest(text=text):
                self.assertEqual(self._parts(text), [text])

    def test_tone_counts_for_exactly_one_sentence(self):
        for text, expected in (
                ("[serious] One. Two.", [("One.", True), (" Two.", False)]),
                ("One. [Serious] Two! Three.",
                 [("One. ", False), ("Two!", True), (" Three.", False)]),
                ("[serious] One. [serious] Two.", [("One.", True), ("Two.", True)]),
                ("[serious]: Careful: That deletes all of chapter No. 3 today. Good.",
                 [("Careful: That deletes all of chapter No. 3 today.", True), (" Good.", False)]),
                ("“One.” [serious] Two.", [("“One.” ", False), ("Two.", True)]),
                ("[serious] One\n\nTwo.", [("One", True), ("\n\nTwo.", False)]),
                ("One\n\n[serious] Two.", [("One\n\n", False), ("Two.", True)]),
                ("[sigh] [serious] One.", [("[sigh] ", False), ("One.", True)]),
                ("[serious] [sigh] One.", [("[sigh] One.", True)]),
                ("[serious] The test by Dr. Meyer is gone, e.g. today. Good.",
                 [("The test by Dr. Meyer is gone, e.g. today.", True), (" Good.", False)]),
                ("[serious] It reports: “All gone.” Good.",
                 [("It reports: “All gone.”", True), (" Good.", False)]),
                ("[serious] One.\n\n[serious] Two.", [("One.\n\n", True), ("Two.", True)]),
                ("One.", [("One.", False)]), ("One. [serious]", [("One. ", False)]),
                ("[serious]", []), ("", []),
                ("A [serious](https://example.org).",
                 [("A [serious](https://example.org).", False)]),
                # English only: an answer with No, a unit and a date end the sentence
                ("[serious] No. That is gone.", [("No.", True), (" That is gone.", False)]),
                ("[serious] It took 300 ms. Good.",
                 [("It took 300 ms.", True), (" Good.", False)]),
                ("[serious] Gone since May 3. Good.",
                 [("Gone since May 3.", True), (" Good.", False)]),
                ("[serious] The logs are gone, the caches etc. Good.",
                 [("The logs are gone, the caches etc.", True), (" Good.", False)]),
                ("[serious] Read the book by Miller et al. Good.",
                 [("Read the book by Miller et al.", True), (" Good.", False)]),
                ("[serious] It failed in Jan. Good.",
                 [("It failed in Jan.", True), (" Good.", False)])):
            with self.subTest(text=text):
                self.assertEqual(self.vocals.split_tone(text), expected)
        # English only: behind these abbreviations the sentence goes on
        for sentence in (
                "Prof. Miller resigned.", "Mr. Miller resigned.", "Mrs. Miller resigned.",
                "Ms. Miller resigned.", "The office in St. Louis is closed.",
                "It was the old build vs. the new one.", "It costs approx. 300 dollars.",
                "All files incl. the backup are gone.", "That is wrong, cf. the log.",
                "See Fig. 3 and p. 12.", "See Sec. 4, Ch. 5 and Vol. 6.", "On Jan. 5 it failed.",
                "On Sept. 5 it failed.", "Logs, caches, etc. are gone.",
                "The data of Miller et al. are gone."):
            with self.subTest(sentence=sentence):
                self.assertEqual(self.vocals.split_tone(f"[serious] {sentence} Good."),
                                 [(sentence, True), (" Good.", False)])

    def test_tone_in_the_middle_of_a_sentence_is_dropped(self):
        with self.assertLogs("speech_service", "INFO"):
            self.assertEqual(self.vocals.split_tone("That is [serious] meant. Good."),
                             [("That is meant. Good.", False)])
            self.assertEqual(self.vocals.split_tone("Good [serious]. Yes."),
                             [("Good. Yes.", False)])

    def test_spelling_does_not_matter(self):
        import unicodedata
        for word in ("touché", "Touché", "TOUCHÉ", unicodedata.normalize("NFD", "touché")):
            self.assertEqual(self.vocals.vocal_name(word), "touché")


@unittest.skipUnless(DEPENDENT, "numpy and soundfile missing")
class Recordings(WithVoice):
    def test_only_the_folder_vocals(self):
        # Additional references lie one level higher and are not vocal sounds, and vice versa
        self.sf.write(str(self.dir / VOICE / "asking.wav"), _sine(1.0), SR)
        self.assertEqual({n: len(p) for n, p in self.vocals.recordings(VOICE).items()},
                         {"laugh": 2, "hm": 1, "yawn": 1})
        self.assertEqual(self.vocals.recordings("nosuchvoice"), {})
        self.assertIn(VOICE, self.qwen.voices())
        self.assertNotIn("hm", self.qwen.voices())
        self.assertEqual(self.qwen.load_manners(None, "nosuchvoice"), {})

    def test_never_the_same_one_twice(self):
        choice = self.vocals.Vocals()
        lengths = [len(choice.sound(VOICE, "laugh")) for _ in range(20)]
        self.assertTrue(all(a != b for a, b in itertools.pairwise(lengths)))
        self._write("laugh_3", _sine(2.5))
        lengths = [len(choice.sound(VOICE, "laugh")) for _ in range(60)]
        self.assertEqual(len(set(lengths)), 3)
        self.assertTrue(all(a != b for a, b in itertools.pairwise(lengths)))
        # With only one recording that very one comes
        self.assertEqual(len(choice.sound(VOICE, "hm")), len(choice.sound(VOICE, "hm")))

    def test_cropped_and_faded(self):
        sound = self.vocals.Vocals().sound(VOICE, "hm")
        self.assertAlmostEqual(len(sound) / SR, 0.4 + 2 * self.vocals.MARGIN, delta=0.021)
        self.assertEqual((float(sound[0]), float(sound[-1])), (0.0, 0.0))
        self.assertAlmostEqual(float(self.np.abs(sound).max()), 0.3, places=2)

    def test_unreadable_ones_are_passed_over(self):
        (self.vocal_dir / "laugh_1.wav").write_bytes(b"broken")
        self._write("hm", self.np.zeros(SR, self.np.float32))
        self._write("yawn_1", _sine(1.0), 48000)
        choice = self.vocals.Vocals()
        with self.assertLogs("speech_service", "INFO") as log:
            for _ in range(4):
                self.assertAlmostEqual(len(choice.sound(VOICE, "laugh")) / SR, 2.0, delta=0.1)
            self.assertIsNone(choice.sound(VOICE, "hm"))
            self.assertIsNone(choice.sound(VOICE, "yawn"))
        self.assertIn("not readable", "\n".join(log.output))
        self.assertIn("silent", "\n".join(log.output))

    def test_filler_is_cut_off_in_the_pause(self):
        np = self.np
        silence = np.zeros(int(0.4 * SR), np.float32)
        whole = np.concatenate([_sine(0.5), silence, _sine(1.2), silence[:2400]])
        sound = self.vocals.filler_cut(whole)
        self.assertAlmostEqual(len(sound) / SR, 0.6, delta=0.02)
        # The pauses of colleague are only about 25 dB quieter than its speech
        noisy = np.concatenate([_sine(0.5), _sine(0.4, 0.3 * 10 ** (-25 / 20)), _sine(1.2)])
        sound = self.vocals.filler_cut(noisy)
        self.assertIsNotNone(sound)
        self.assertAlmostEqual(len(sound) / SR, 0.6, delta=0.02)
        # Without a pause, without sound and with a pause at the wrong place there is no cut
        for wrong in (_sine(1.7), np.zeros(SR, np.float32),
                      np.concatenate([_sine(1.2), silence, _sine(0.2)])):
            self.assertIsNone(self.vocals.filler_cut(wrong))

    def test_speak_short_tries_again(self):
        np = self.np
        good = np.concatenate([_sine(0.5), np.zeros(int(0.4 * SR), np.float32), _sine(1.2)])
        texts, answers = [], [None, _sine(0.08), good]

        def generate(text):
            texts.append(text)
            return answers[len(texts) - 1]

        self.assertIsNotNone(self.vocals.speak_short(generate, "That is just,"))
        self.assertEqual(texts, [f"That is just. {self.vocals.FILLER}"] * 3)
        self.assertIsNone(self.vocals.speak_short(lambda _: None, "Oh!"))


@unittest.skipUnless(DEPENDENT, "numpy and soundfile missing")
class InTheService(WithVoice):
    """The way of a job from _handle through _speaker, with stand-ins instead of MLX."""

    A = "This here is a perfectly ordinary sentence before it"
    B = "and after it the same sentence simply goes on."

    def setUp(self):
        super().setUp()
        import speech_service

        from tests.test_speech_service import BufferPlayer, let_finish_off
        self.s, self.BufferPlayer = speech_service, BufferPlayer
        let_finish_off(self.dir)
        for name, value in (("LAST_PCM", self.dir / "last.pcm"),
                            ("STOCK_DIR", self.dir / "stock"),
                            ("STOCK_SWITCH", self.dir / "stock-off")):
            patch = unittest.mock.patch.object(speech_service, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.service = speech_service.Service(self.dir / "unused.sock", 60)
        self.service.state = "ready"
        self.computed: list[str] = []

    def _job(self, text: str, **extra):
        return self.s.Job(text=text, voice=VOICE, tempo=1.0, keep_breath=True,
                          round=self.service.round, source="session-a", **extra)

    def _chunk(self, model, text, *_, **__):
        """Computing: 1 s of tone; with the filler behind it short, pause, filler."""
        np = self.np
        self.computed.append(text)
        if text.endswith(self.vocals.FILLER):
            return np.concatenate([_sine(0.5, 0.1), np.zeros(int(0.4 * SR), np.float32),
                                   _sine(1.2, 0.1)])
        return np.concatenate([np.zeros(int(0.5 * SR), np.float32), _sine(1.0, 0.1)])

    def _speaker(self, *jobs) -> None:
        """Send jobs through the real speaker one after the other."""
        import types

        def module(name, **content):
            m = types.ModuleType(name)
            m.__dict__.update(content)
            return m

        service, enqueued = self.service, self.enqueued = self.service, []

        class Player(self.BufferPlayer):
            def __init__(self, **_):
                super().__init__()

            def queue_audio(self, sound):
                super().queue_audio(sound)
                enqueued.append(sound)

            def start_stream(self):
                super().start_stream()
                self.finish()

        fakes = {
            "mlx_audio": module("mlx_audio"), "mlx_audio.tts": module("mlx_audio.tts"),
            "mlx_audio.tts.audio_player": module("mlx_audio.tts.audio_player", AudioPlayer=Player),
            "breath": module("breath", attenuate=None, load=lambda: None)}
        for a in jobs:
            service.jobs.put(a)
        with unittest.mock.patch.dict(sys.modules, fakes), \
                unittest.mock.patch.object(self.qwen, "load_tts_model", return_value=None), \
                unittest.mock.patch.object(self.qwen, "_reference", return_value="R"), \
                unittest.mock.patch.object(self.s, "choose_output"), \
                unittest.mock.patch.object(self.s, "stream_possible", return_value=False), \
                unittest.mock.patch.object(service, "platform", "test"), \
                unittest.mock.patch.object(self.qwen, "synthesize_chunk", self._chunk), \
                self.assertLogs("speech_service", "INFO") as log:
            worker = threading.Thread(target=service._speaker, daemon=True)
            worker.start()
            for a in jobs:
                self.assertTrue(a.done.wait(10))
            service.end.set()
            worker.join(timeout=5)
        self.log_lines = log.output
        self.lines = [json.loads(z.split("Job: ", 1)[1]) for z in log.output
                      if "Job: {" in z]
        self.assertFalse([a.result for a in jobs if "error" in a.result])

    def _plan(self, text: str, **extra) -> list:
        return [e[:2] for e in self.service._with_vocals(self._job(text, **extra), text)]

    def test_plan_at_the_start_in_the_middle_and_at_the_end(self):
        self.assertEqual(self._plan(f"[laugh] {self.B}"), [("[laugh]", False), (self.B, True)])
        self.assertEqual(self._plan(f"{self.A} [laugh] {self.B}"),
                         [(self.A, False), ("[laugh]", False), (self.B, True)])
        self.assertEqual(self._plan(f"{self.A}. [laugh]"),
                         [(f"{self.A}.", False), ("[laugh]", True)])
        self.assertEqual(self._plan(f"{self.A}.\n\n[Yawn]\n\n{self.B}"),
                         [(f"{self.A}.", True), ("[yawn]", True), (self.B, True)])

    def test_whole_way_order_level_and_pauses(self):
        np, s = self.np, self.s
        a = self._job(f"{self.A} [hm] {self.B}", louder=4.0)
        self._speaker(a)
        self.assertEqual(self.computed, [self.A, self.B])
        before, hm, after = self.enqueued
        # In the middle of the sentence only VOCAL_PAUSE, after it the text begins without the
        # silence of the model
        self.assertAlmostEqual(
            len(before) / SR, 1.0 + s.stock.START_KEEP + s.VOCAL_PAUSE, delta=0.03)
        self.assertAlmostEqual(
            len(after) / SR, 1.0 + s.stock.START_KEEP + s.PAUSE_PARAGRAPH, delta=0.03)
        self.assertAlmostEqual(len(hm) / SR, 0.44 + s.VOCAL_PAUSE, delta=0.03)
        # As loud as the voice including the amplification
        target = s.loudness(_sine(2.0, 0.1)) + s.LEVEL_MATCH_OFFSET + 4.0
        self.assertAlmostEqual(s.loudness(hm[:int(0.44 * SR)]), target, delta=0.6)
        self.assertEqual(self.lines[0]["vocals"], {"hm": 1})
        # Replay plays exactly that
        self.assertEqual((self.dir / "last.pcm").read_bytes(),
                         s.pcm(np.concatenate(self.enqueued)))

    def test_without_recording_as_without_the_bracket(self):
        self._speaker(self._job(f"{self.A} [whistle] {self.B}"),
                      self._job(f"{self.A} {self.B}"),
                      self._job("[whistle]", announce="From Test."))
        self.assertEqual(self.computed, [f"{self.A} {self.B}"] * 2)
        self.assertEqual(len(self.enqueued), 2)
        self.assertTrue(self.np.array_equal(*self.enqueued))
        self.assertEqual([z["reason"] for z in self.lines], ["done"] * 3)

    def test_text_without_a_vocal_sound_takes_the_way_as_before(self):
        with unittest.mock.patch.object(self.service, "_with_vocals") as new:
            a = self._job("See [1], that is a long sentence with a number in brackets.")
            self._speaker(a)
        new.assert_not_called()
        self.assertIsNone(a.plan)
        self.assertFalse(a.with_vocals)

    def test_short_part_with_filler(self):
        self._speaker(self._job(f"Oh, [laugh] {self.B}"))
        self.assertEqual(self.computed, [f"Oh. {self.vocals.FILLER}", self.B])
        self.assertLess(len(self.enqueued[0]) / SR, 0.8)
        # Without a vocal sound a short text stays as before
        self.computed.clear()
        self.service.end.clear()
        self._speaker(self._job("Oh well."))
        self.assertEqual(self.computed, ["Oh well."])

    def test_short_part_without_separable_filler(self):
        def chunk(model, text, *_, **__):
            self.computed.append(text)
            return _sine(1.0, 0.1)

        self._chunk = chunk
        self._speaker(self._job(f"Oh, [laugh] {self.B}"))
        self.assertEqual(self.computed, [f"Oh. {self.vocals.FILLER}"] * 3 + ["Oh,", self.B])
        self.assertEqual(len(self.enqueued), 3)

    def test_announcement_before_a_vocal_sound_at_the_start(self):
        self.service.last_source = "session-b"
        self._speaker(self._job(f"[laugh] {self.B}", announce="From Test."))
        self.assertEqual(self.computed, [f"From Test. {self.vocals.FILLER}", self.B])

    def test_marker_before_a_question(self):
        # The fixed part (fixed) follows the marker; the vocal sound keeps its audio
        fixed = "Claude has a question for you."
        question = "Shall the [hm] still be finished today or is tomorrow enough?"
        a = self._job(f"{self.A}. [hm] {fixed} {question}", priority=True, fixed_text=fixed)
        self._speaker(a)
        self.assertEqual(self.computed, [f"{self.A}.", fixed, question.replace("[hm] ", "")])
        self.assertEqual(len(self.enqueued), 4)

    def test_manners_do_not_count_vocal_sounds(self):
        manners = {"narrating": ("E", "e")}
        a = self._job(f"{self.A}. [hm] {self.B}")
        a.plan = self.service._with_vocals(a, a.text)
        self.service.player = self.BufferPlayer(starts_at_once=True)
        refs = []
        with unittest.mock.patch.object(
                self.qwen, "synthesize_chunk",
                side_effect=lambda m, t, r, w, **_: refs.append(r) or _sine(0.5)), \
                unittest.mock.patch.object(self.service, "_drain"):
            self.service._output(None, a, "G", "g", None, manners)
        self.assertEqual(refs, ["G", "E"])
        self.assertEqual(a.measurement["manners"], {"recording": 1, "narrating": 1})

    def _with_serious(self, text: str, **extra) -> list[tuple[str, str]]:
        """Job through the real speaker, the voice has serious.wav; per chunk text and recording
        ("serious" or "base")."""
        folder = self.dir / VOICE
        self.sf.write(str(folder / "serious.wav"), _sine(2.0, 0.1), SR)
        (folder / "serious.txt").write_text("Serious text.", encoding="utf-8")
        original, pairs = self._chunk, []

        def chunk(model, piece, ref_audio, ref_text, **kw):
            pairs.append((piece, "serious" if ref_text == "Serious text." else "base"))
            return original(model, piece)

        self._chunk = chunk
        self.job = self._job(text, **extra)
        self._speaker(self.job)
        return pairs

    def test_serious_counts_only_for_the_sentence_after_it(self):
        # The serious sentence is shorter than MIN_SENTENCE and stays alone anyway
        serious = "The release has just failed."
        self.assertEqual(self._with_serious(f"{self.A}. [serious] {serious} {self.B}"),
                         [(f"{self.A}.", "base"), (serious, "serious"), (self.B, "base")])
        self.assertEqual(self.lines[0]["manners"], {"recording": 2, "serious": 1})
        self.assertNotIn("vocals", self.lines[0])
        # Around the serious sentence lies the pause between sentences, not that of a paragraph
        self.assertEqual(self.job.plan,
                         [(f"{self.A}.", False), (serious, False), (self.B, True)])

    def test_serious_without_recording_as_without_the_bracket(self):
        text = f"{self.A}. {{}}The release has just failed. {self.B}"
        self._speaker(self._job(text.format("[serious] ")), self._job(text.format("")))
        self.assertEqual(self.computed[:len(self.computed) // 2],
                         self.computed[len(self.computed) // 2:])
        self.assertNotIn("[", " ".join(self.computed))

    def test_serious_in_the_interim_sentence_stays_with_the_base_recording(self):
        # The chunks stay the same as without the bracket too
        self.assertEqual(self._with_serious(f"[serious] That went wrong. {self.B}",
                                            level_match=True),
                         [(f"That went wrong. {self.B}", "base")])

    def test_serious_with_announcement_and_short_sentence(self):
        self.service.last_source = "session-b"
        self.assertEqual(
            self._with_serious(f"[serious] The release has just failed. {self.B}",
                               announce="From Test."),
            [("From Test. The release has just failed.", "serious"), (self.B, "base")])

    def test_serious_short_sentence_with_filler(self):
        self.assertEqual(self._with_serious(f"[serious] That went wrong. {self.B}"),
                         [(f"That went wrong. {self.vocals.FILLER}", "serious"),
                          (self.B, "base")])

    def test_serious_before_a_question(self):
        fixed = "Claude has a question for you."
        question = "Shall that still be finished today or is tomorrow enough?"
        self.assertEqual(
            self._with_serious(f"[serious] {self.A}. {fixed} {question}", priority=True,
                               fixed_text=fixed),
            [(f"{self.A}.", "serious"), (fixed, "base"), (question, "base")])

    def test_serious_survives_the_pause(self):
        a = self._job(f"{self.A}. [serious] The release has just failed.", serious=set())
        a.plan = self.service._with_vocals(a, a.text)
        self.service.player = self.BufferPlayer()
        self.service.jobs.put(self._job("Question?", priority=True))
        self.service.jobs.queue[0].source = "session-b"
        self.assertTrue(self.service._pause(a, a.plan[1:], [], "priority"))
        self.assertIn(a.rest.plan[0][0], a.rest.serious)

    def _pause(self, reason: str):
        """Plan with a vocal sound: the first chunk sounds, everything lies in the buffer, then it
        pauses."""
        a = self._job(f"{self.A} [laugh] so. {self.B}")
        a.plan = self.service._with_vocals(a, a.text)
        player = self.service.player = self.BufferPlayer()
        enqueued = [[e[2] if len(e) > 2 else _sine(1.0), e[0], e[1], False, False]
                    for e in a.plan]
        for e in enqueued:
            player.queue_audio(e[0])
        player.start_stream()
        player.play_some()
        self.service._enqueued = enqueued
        if reason == self.s.MICROPHONE:
            with self.service._player_lock, \
                    unittest.mock.patch.object(self.s, "MICROPHONE_FADE_MAX", 0.0):
                self.service._buffer_take_back()
        else:
            self.service.jobs.put(self._job("Question?", priority=True))
            self.service.jobs.queue[0].source = "session-b"
        self.assertTrue(self.service._pause(a, [], enqueued, reason))
        return a, a.rest

    def test_priority_takes_the_vocal_sound_along_with_its_audio(self):
        a, rest = self._pause("priority")
        self.assertEqual([e[0] for e in rest.plan], [e[0] for e in a.plan[1:]])
        self.assertIs(rest.plan[0][2], a.plan[1][2])
        self.assertTrue(self.vocals.is_vocal(rest.plan[0]))
        self.assertTrue(rest.with_vocals)

    def test_microphone_pause_begins_the_started_chunk_from_the_beginning(self):
        a, rest = self._pause(self.s.MICROPHONE)
        self.assertEqual([e[0] for e in rest.plan], [e[0] for e in a.plan])
        self.assertIs(rest.plan[1][2], a.plan[1][2])

    def test_stop_before_the_vocal_sound(self):
        a = self._job(f"{self.A} [laugh] {self.B}")
        original = self._chunk

        def chunk(*args, **kw):
            self.service._stop("session-a")
            return original(*args, **kw)

        self._chunk = chunk
        self._speaker(a)
        self.assertEqual((len(self.computed), self.enqueued), (1, []))

    def test_streaming_with_a_vocal_sound(self):
        np = self.np
        a = self._job(f"[hm] {self.A} [laugh] {self.B}")
        a.plan = self.service._with_vocals(a, a.text)
        self.service.stream_on, self.service.after_load = True, False
        self.service.player = player = self.BufferPlayer()
        starts = []
        original = player.start_stream
        player.start_stream = lambda: (starts.append(player.buffered_samples()), original())
        sound = np.concatenate([np.zeros(int(0.5 * SR), np.float32), _sine(1.5, 0.1)])
        with unittest.mock.patch.object(
                self.qwen, "synthesize_stream",
                side_effect=lambda m, sentence, *_: (sound[i:i + 7680].copy()
                                                     for i in range(0, len(sound), 7680))), \
                unittest.mock.patch.object(self.service, "_drain"):
            self.service._output(None, a, "R", "r", None)
        # The short vocal sound at the start waits for the first part of the sentence
        self.assertGreater(starts[0], len(a.plan[0][2]))
        self.assertEqual(len(starts), 1)
        data = np.frombuffer((self.dir / "last.pcm").read_bytes(), "<i2") / 32767
        self.assertLess(len(data) / SR, 0.56 + 2 * 1.7 + 0.12 + 2.2 + 0.7)
        silent = np.abs(data[:-int(0.7 * SR)]) < 0.001
        longest = max(len(z) for z in "".join("1" if x else "0" for x in silent[::24]).split("0"))
        self.assertLess(longest, 350)  # ms; nowhere the 0.5 s of silence of the model

    def test_job_with_a_vocal_sound_does_not_slow_the_streaming_down(self):
        # Short parts compute more slowly per second of sound; that does not count for STREAM_MAX
        self._speaker(self._job("The first job after loading never counts in any case."),
                      self._job(f"{self.A} [hm] {self.B}"))
        self.assertEqual(len(self.service._stream_factors), 0)
        self.service.end.clear()
        self._speaker(self._job("Warming up after the second load, that does not count either."),
                      self._job(f"{self.A} {self.B}"))
        self.assertEqual(len(self.service._stream_factors), 1)

    def test_deliver(self):
        import socket
        here, there = socket.socketpair()
        self.addCleanup(here.close)
        self.addCleanup(there.close)
        received = []

        def read():
            while part := there.recv(65536):
                received.append(part)

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        self._speaker(self._job(f"{self.A} [hm] {self.B}", target=here),
                      self._job("[whistle]", target=here, announce="From Test."))
        here.shutdown(2)
        reader.join(timeout=5)
        self.assertEqual(self.enqueued, [])
        seconds = len(b"".join(received)) / 2 / SR
        # Two parts of a sentence, the vocal sound, the pauses and 0.1 s of silence for the empty
        # job, so that the player there does not fail on empty input
        self.assertAlmostEqual(seconds, 1.27 + 0.56 + 1.75 + 0.1, delta=0.08)


class InTheHook(unittest.TestCase):
    """Square brackets outside of the marker: the word stays text."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "claude_speak_vocals", REPO / "integrations" / "claude-code" / "claude_speak.py")
        self.h = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = self.h
        self.addCleanup(sys.modules.pop, spec.name, None)
        with unittest.mock.patch.dict(os.environ):
            spec.loader.exec_module(self.h)

    def test_marker_keeps_the_vocal_sound(self):
        reply = "Done.\n\n<!-- speak: That went well. [laugh] And now? -->"
        self.assertEqual(self.h.spoken_text(reply), "That went well. [laugh] And now?")

    def test_whole_reply_and_question_without_brackets(self):
        self.assertEqual(self.h.audible("See [appendix] and item [1]."),
                         "See appendix and item [1].")
        self.assertEqual(self.h._speakable("Answer with [yes]?"), "Answer with yes?")


if __name__ == "__main__":
    unittest.main()
