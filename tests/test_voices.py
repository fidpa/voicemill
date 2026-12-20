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


class NarrateList(unittest.TestCase):
    """narrate.sh -l reads both folders before it asks for .venv or ffmpeg."""

    def _list(self, private: str) -> list[str]:
        env = {**os.environ, "VOICEMILL_VOICES": private}
        out = subprocess.run(["bash", str(REPO / "narrate.sh"), "-l"], env=env,
                             capture_output=True, text=True, check=True)
        return out.stdout.split()

    def test_with_private_dir(self):
        own = _dir(self, "zzprivate")
        names = self._list(str(own))
        self.assertIn("zzprivate", names)
        self.assertIn("narrator", names)
        self.assertEqual(names, sorted(set(names)))

    def test_empty_and_missing_dir_without_star(self):
        empty = _dir(self)
        for private in (str(empty), str(empty / "missing")):
            names = self._list(private)
            self.assertNotIn("*", names)
            self.assertIn("narrator", names)


if __name__ == "__main__":
    unittest.main()
