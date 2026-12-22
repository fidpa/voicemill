"""
test_voices.py - voices from voices/ and the private folder (OWN_VOICES)

Without a model and without ffmpeg: qwen.voice_path, qwen.voices and narrate.sh -l against
throwaway folders. Without numpy and soundfile (import of qwen) the Python part is skipped.

Usage:
    .venv/bin/python -m unittest tests.test_voices -v
"""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

DEPENDENCIES = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))


def _dir(test: unittest.TestCase, *names: str) -> Path:
    """Throwaway folder with empty NAME.wav and NAME.txt."""
    dir = Path(tempfile.mkdtemp(prefix="voices"))
    test.addCleanup(shutil.rmtree, dir, True)
    for name in names:
        (dir / f"{name}.wav").write_bytes(b"")
        (dir / f"{name}.txt").write_text(name, encoding="utf-8")
    return dir


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile are missing")
class VoicePath(unittest.TestCase):
    def setUp(self):
        import qwen
        self.q = qwen
        self.repo = _dir(self, "narrator", "twice")
        self.own = _dir(self, "private", "twice")
        for name, value in (("VOICES_DIR", self.repo), ("OWN_VOICES", self.own)):
            p = unittest.mock.patch.object(qwen, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = unittest.mock.patch.object(qwen, "_DUPLICATES_REPORTED", set())
        p.start()
        self.addCleanup(p.stop)

    def test_private_found(self):
        self.assertEqual(self.q.voice_path("private"), self.own / "private.wav")

    def test_repo_wins_and_warns_once(self):
        with self.assertLogs("qwen", "WARNING") as log:
            self.assertEqual(self.q.voice_path("twice"), self.repo / "twice.wav")
            self.q.voice_path("twice")
        self.assertEqual(len(log.records), 1)

    def test_unknown_points_to_voices(self):
        path = self.q.voice_path("nosuchvoice")
        self.assertEqual(path, self.repo / "nosuchvoice.wav")
        self.assertFalse(path.is_file())

    def test_list_merges_without_duplicates(self):
        self.assertEqual(self.q.voices(), ["narrator", "private", "twice"])

    def test_missing_private_dir(self):
        with unittest.mock.patch.object(self.q, "OWN_VOICES", self.own / "missing"):
            self.assertEqual(self.q.voices(), ["narrator", "twice"])
            self.assertEqual(self.q.voice_path("private"), self.repo / "private.wav")

    def test_default_from_environment(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import qwen; "
                "print(qwen.OWN_VOICES)")
        for environment, expected in (
                ({"VOICEMILL_VOICES": "/x/voices"}, "/x/voices"),
                ({"VOICEMILL_VOICES": "", "XDG_CONFIG_HOME": "/cfg"}, "/cfg/voicemill/voices")):
            env = {k: v for k, v in os.environ.items()
                   if k not in ("VOICEMILL_VOICES", "XDG_CONFIG_HOME")}
            env.update(environment)
            out = subprocess.run([sys.executable, "-I", "-c", code, str(REPO / "tools")],
                                 env=env, capture_output=True, text=True, check=True)
            self.assertEqual(out.stdout.strip(), expected)


def _manners(dir: Path, voice: str, *manners: str) -> None:
    """Additional references dir/voice/MANNER.wav and .txt, empty as in _dir."""
    (dir / voice).mkdir()
    for manner in manners:
        (dir / voice / f"{manner}.wav").write_bytes(b"")
        (dir / voice / f"{manner}.txt").write_text(f"{voice} {manner}", encoding="utf-8")


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile are missing")
class Manners(unittest.TestCase):
    """Additional references in the folder next to the voice (qwen.load_manners, choose_manners)."""

    def setUp(self):
        import qwen
        self.q = qwen
        self.repo = _dir(self, "narrator")
        self.own = _dir(self, "private")
        for name, value in (("VOICES_DIR", self.repo), ("OWN_VOICES", self.own),
                            ("_reference", lambda model, wav, text: wav)):
            p = unittest.mock.patch.object(qwen, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_without_folder_empty(self):
        self.assertEqual(self.q.load_manners(None, "private"), {})
        self.assertEqual(self.q.load_manners(None, "nosuchvoice"), {})

    def test_present_ones_from_the_folder_of_the_voice(self):
        _manners(self.own, "private", "asking", "narrating")
        (self.own / "private" / "unknown.wav").write_bytes(b"")
        found = self.q.load_manners(None, "private")
        self.assertEqual(sorted(found), ["asking", "narrating"])
        self.assertEqual(found["asking"],
                         (self.own / "private" / "asking.wav", "private asking"))

    def test_without_text_left_out_with_a_warning(self):
        _manners(self.repo, "narrator", "asking", "thoughtful")
        (self.repo / "narrator" / "asking.txt").unlink()
        with self.assertLogs("qwen", "WARNING"):
            self.assertEqual(list(self.q.load_manners(None, "narrator")), ["thoughtful"])

    def test_subfolder_is_no_voice(self):
        _manners(self.own, "private", *self.q.MANNERS)
        self.assertEqual(self.q.voices(), ["narrator", "private"])

    def test_choice_question_and_in_turn(self):
        chunks = ["One.", "Two.", "Does that work? Good.", "Three.", "Four."]
        self.assertEqual(self.q.choose_manners(chunks, self.q.MANNERS),
                         ["recording", "narrating", "asking", "thoughtful", "recording"])

    def test_choice_skips_missing_ones(self):
        chunks = ["One.", "Two?", "Three.", "Four."]
        self.assertEqual(self.q.choose_manners(chunks, {"thoughtful": 1}),
                         ["recording", "thoughtful", "recording", "thoughtful"])
        self.assertEqual(self.q.choose_manners(chunks, {}), ["recording"] * 4)


class NarrateList(unittest.TestCase):
    """narrate.sh -l reads both folders before it asks for .venv or ffmpeg."""

    def _list(self, private: str) -> list[str]:
        env = {**os.environ, "VOICEMILL_VOICES": private}
        out = subprocess.run(["bash", str(REPO / "narrate.sh"), "-l"], env=env,
                             capture_output=True, text=True, check=True)
        return out.stdout.split()

    def test_with_private_dir(self):
        own = _dir(self, "zzprivate")
        _manners(own, "zzprivate", "asking")
        names = self._list(str(own))
        self.assertIn("zzprivate", names)
        self.assertIn("narrator", names)
        self.assertNotIn("asking", names)
        self.assertEqual(names, sorted(set(names)))

    def test_empty_and_missing_dir_without_star(self):
        empty = _dir(self)
        for private in (str(empty), str(empty / "missing")):
            names = self._list(private)
            self.assertNotIn("*", names)
            self.assertIn("narrator", names)


if __name__ == "__main__":
    unittest.main()
