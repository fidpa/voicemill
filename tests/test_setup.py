"""
test_setup.py - setup.sh replaces the .venv only once the new one is checked

Runs against a copy of the script in a directory of its own; uname, uv and ffmpeg are fakes,
nothing is installed.

Call: .venv/bin/python -m unittest tests.test_setup
"""

import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "setup.sh"

# uv venv creates a Python that passes the probe; uv pip does what UV_PIP says
UV = """#!/bin/bash
for a; do target="$a"; done
if [[ "$1" == venv ]]; then
    [[ -e "$target" ]] && { echo "error: .venv exists" >&2; exit 2; }
    mkdir -p "$target/bin" && printf '#!/bin/sh\\nexit "${PROBE:-0}"\\n' > "$target/bin/python"
    chmod 755 "$target/bin/python"; exit
fi
case "$UV_PIP" in
    no-network) echo "error: Failed to fetch" >&2; exit 1;;
    hangs) touch "$READY"; exec sleep 30;;
esac
"""


@unittest.skipUnless(os.name == "posix", "Windows runs the real call in lint.yml")
class Setup(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="setup"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo, self.bin = self.tmp / "repo", self.tmp / "bin"
        self.repo.mkdir()
        self.bin.mkdir()
        shutil.copy(SCRIPT, self.repo / "setup.sh")
        for name, content in (("uv", UV), ("ffmpeg", "#!/bin/sh\n"), ("pandoc", "#!/bin/sh\n"),
                              ("uname", '#!/bin/sh\n[ "$1" = -s ] && echo Darwin || echo arm64\n')):
            (self.bin / name).write_text(content, encoding="utf-8")
            (self.bin / name).chmod(0o755)
        self.ready = self.tmp / "ready"
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "READY": str(self.ready)}
        self.venv = self.repo / ".venv"

    def _environment(self, dir: Path, content: str = "old") -> None:
        (dir / "bin").mkdir(parents=True)
        (dir / "marker").write_text(content, encoding="utf-8")

    def _run(self, **env) -> subprocess.CompletedProcess:
        return subprocess.run(["/bin/bash", str(self.repo / "setup.sh")], text=True,
                              capture_output=True, timeout=30, env={**self.env, **env})

    def _left(self) -> list[str]:
        return sorted(p.name for p in self.repo.iterdir() if p.name.startswith(".venv"))

    def _is_old(self) -> bool:
        return (self.venv / "marker").is_file()

    def test_first_setup_and_update(self):
        for _ in range(2):
            run = self._run()
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertTrue((self.venv / "bin" / "python").is_file())
            self.assertEqual(self._left(), [".venv"])
            (self.venv / "marker").write_text("old", encoding="utf-8")
        self._run()
        self.assertFalse(self._is_old())

    def test_failed_update_keeps_the_old_one(self):
        for env in ({"UV_PIP": "no-network"}, {"PROBE": "1"}):
            with self.subTest(env=env):
                shutil.rmtree(self.venv, ignore_errors=True)
                self._environment(self.venv)
                run = self._run(**env)
                self.assertEqual(run.returncode, 1)
                self.assertIn("previous environment stays", run.stderr)
                self.assertTrue(self._is_old())
                self.assertEqual(self._left(), [".venv"])

    def test_failed_first_setup_leaves_nothing_half_done(self):
        self.assertEqual(self._run(UV_PIP="no-network").returncode, 1)
        self.assertEqual(self._left(), [])

    def test_ctrl_c_keeps_the_old_one(self):
        self._environment(self.venv)
        run = subprocess.Popen(["/bin/bash", str(self.repo / "setup.sh")],
                               env={**self.env, "UV_PIP": "hangs"}, start_new_session=True,
                               # As a background process of a shell bash would inherit SIGINT ignored
                               preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 10
        while not self.ready.exists() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(self.ready.exists())
        os.killpg(run.pid, signal.SIGINT)
        self.assertEqual(run.wait(10), 130)
        self.assertTrue(self._is_old())
        self.assertEqual(self._left(), [".venv"])

    def test_after_a_hard_end_the_one_put_aside_applies(self):
        self._environment(self.repo / ".venv.old")
        self._environment(self.venv, "half")
        self.assertEqual(self._run(UV_PIP="no-network").returncode, 1)
        self.assertEqual((self.venv / "marker").read_text(encoding="utf-8"), "old")
        self.assertEqual(self._left(), [".venv"])

    def test_wrong_call_touches_nothing(self):
        self._environment(self.venv)
        run = subprocess.run(["/bin/bash", str(self.repo / "setup.sh"), "x"],
                             capture_output=True, timeout=30, env=self.env)
        self.assertEqual(run.returncode, 2)
        self.assertTrue(self._is_old())


if __name__ == "__main__":
    unittest.main()
