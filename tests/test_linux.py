"""
test_linux.py - check Linux with an NVIDIA card without a card: setup.sh with fakes for
uname, nvidia-smi, ldconfig, ffmpeg and uv in a copy of the script, the paths of service and
hook script on Linux and on the Mac, the choice of the output device

Usage:
    .venv/bin/python -m unittest tests.test_linux -v
"""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

DEPENDENCIES = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))
# On the Mac the Bash 3.2 of the system, as with users
BASH = "/bin/bash"


def fake(dir: Path, name: str, content: str) -> None:
    path = dir / name
    path.write_text("#!/bin/sh\n" + content + "\n", encoding="utf-8")
    path.chmod(0o755)


class SetupScript(unittest.TestCase):
    """setup.sh in a temp directory: it creates .venv there, not in the repo."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="setup"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        for name in ("setup.sh", "requirements.txt", "requirements-linux.txt"):
            shutil.copy2(REPO / name, self.repo / name)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "calls.log"
        # uv creates .venv with a Python that passes every probe; pip calls end up in the log
        fake(self.bin, "uv", f'''echo "uv $*" >> "{self.log}"
if [ "$1" = venv ]; then
  for a; do target="$a"; done
  mkdir -p "$target/bin"
  printf '#!/bin/sh\\nexit 0\\n' > "$target/bin/python"; chmod 755 "$target/bin/python"
fi
[ "$1" = pip ] && [ -f "{self.tmp}/pip_fails" ] && exit 1
exit 0''')
        fake(self.bin, "ffmpeg", "exit 0")
        fake(self.bin, "pandoc", "exit 0")
        self.system("Linux", "x86_64")
        self.card("595.99.02, 8.9, 15000")
        fake(self.bin, "ldconfig", 'echo "libportaudio.so.2 (libc6,x86-64) => /usr/lib/x"')
        self.glibc("glibc 2.39")

    def glibc(self, output: str | None) -> None:
        fake(self.bin, "getconf", "exit 1" if output is None else f'echo "{output}"')

    def system(self, name: str, machine: str) -> None:
        fake(self.bin, "uname", f'[ "$1" = -m ] && echo {machine} || echo {name}')

    def card(self, line: str | None) -> None:
        if line is None:
            (self.bin / "nvidia-smi").unlink(missing_ok=True)
        else:
            fake(self.bin, "nvidia-smi", f'echo "{line}"')

    def run_setup(self) -> subprocess.CompletedProcess:
        environment = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp)}
        return subprocess.run([BASH, str(self.repo / "setup.sh")], env=environment,
                              capture_output=True, text=True, timeout=60)

    def test_linux_with_card_takes_linux_pins_without_index(self):
        # All packages come from PyPI; a second index (say the one of PyTorch) is not needed
        r = self.run_setup()
        self.assertEqual(r.returncode, 0, r.stderr)
        calls = self.log.read_text(encoding="utf-8")
        self.assertIn("requirements-linux.txt", calls)
        self.assertNotIn("extra-index-url", calls)
        self.assertNotIn("index-strategy", calls)

    def test_mac_without_index(self):
        self.system("Darwin", "arm64")
        r = self.run_setup()
        self.assertEqual(r.returncode, 0, r.stderr)
        calls = self.log.read_text(encoding="utf-8")
        self.assertIn("/requirements.txt", calls)
        self.assertNotIn("extra-index-url", calls)
        self.assertNotIn("index-strategy", calls)

    def test_without_card_points_to_remote_mode(self):
        self.card(None)
        r = self.run_setup()
        self.assertEqual(r.returncode, 1)
        self.assertIn("NVIDIA graphics card", r.stderr)
        self.assertIn("remote mode", r.stderr)
        self.assertFalse((self.repo / ".venv").exists())

    def test_old_driver(self):
        self.card("550.54.14, 8.9, 15000")
        r = self.run_setup()
        self.assertEqual(r.returncode, 1)
        self.assertIn("550.54.14 is too old", r.stderr)

    def test_old_card(self):
        self.card("595.99.02, 6.1, 15000")
        r = self.run_setup()
        self.assertEqual(r.returncode, 1)
        self.assertIn("compute capability 6.1", r.stderr)

    def test_little_free_memory_only_a_notice(self):
        self.card("595.99.02, 8.9, 3000")
        r = self.run_setup()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("only 3000 MiB free", r.stderr)

    def test_old_glibc(self):
        self.glibc("glibc 2.34")
        r = self.run_setup()
        self.assertEqual(r.returncode, 1)
        self.assertIn("glibc 2.34 is too old", r.stderr)

    def test_glibc_exactly_at_the_limit(self):
        self.glibc("glibc 2.35")
        self.assertEqual(self.run_setup().returncode, 0)

    def test_without_glibc(self):
        self.glibc(None)
        r = self.run_setup()
        self.assertEqual(r.returncode, 1)
        self.assertIn("musl", r.stderr)

    def test_without_portaudio(self):
        fake(self.bin, "ldconfig", 'echo "libc.so.6 (libc6,x86-64) => /lib/x"')
        r = self.run_setup()
        self.assertEqual(r.returncode, 1)
        self.assertIn("libportaudio2", r.stderr)

    def test_other_system(self):
        self.system("Linux", "aarch64")
        r = self.run_setup()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Not supported (Linux/aarch64)", r.stderr)

    def test_failed_installation_removes_venv(self):
        (self.tmp / "pip_fails").touch()
        r = self.run_setup()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Installation failed", r.stderr)
        self.assertFalse((self.repo / ".venv").exists())

    def test_wrong_call(self):
        r = subprocess.run([BASH, str(self.repo / "setup.sh"), "x"], capture_output=True,
                           text=True, timeout=30)
        self.assertEqual(r.returncode, 2)


class Paths(unittest.TestCase):
    """Service and hook script must take the same socket, on Linux also with
    XDG_RUNTIME_DIR in the environment (which is often missing over ssh) under ~/.cache."""

    def paths(self, platform: str, module: str, names: tuple[str, ...]) -> dict[str, str]:
        tmp = tempfile.mkdtemp(prefix="paths")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        dir = REPO / ("integrations/claude-code" if module == "claude_speak" else "tools")
        # soundfile chooses its library by sys.platform; hence load it before pretending
        preload = "import numpy, soundfile; " if module != "claude_speak" else ""
        code = (f"{preload}import sys; sys.platform = {platform!r}; "
                f"sys.path.insert(0, {str(dir)!r}); import {module} as m; "
                f"print('\\n'.join(str(getattr(m, n)) for n in {names!r}))")
        environment = dict(os.environ, HOME=tmp, XDG_RUNTIME_DIR=f"{tmp}/run",
                           XDG_STATE_HOME=f"{tmp}/state")
        r = subprocess.run([sys.executable, "-c", code], env=environment, capture_output=True,
                           text=True, timeout=60, check=True)
        values = r.stdout.strip().splitlines()
        return {n: w.replace(tmp, "~") for n, w in zip(names, values, strict=True)}

    def test_hook_script(self):
        linux = self.paths("linux", "claude_speak", ("SERVICE_SOCKET",))
        mac = self.paths("darwin", "claude_speak", ("SERVICE_SOCKET",))
        self.assertEqual(linux["SERVICE_SOCKET"], "~/.cache/voicemill/speech_service.sock")
        self.assertEqual(mac["SERVICE_SOCKET"], "~/Library/Caches/voicemill/speech_service.sock")

    @unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing (qwen.py needs them)")
    def test_service_same_as_hook_script(self):
        names = ("DEFAULT_SOCKET", "DEFAULT_LOG", "FILE_DIR")
        linux = self.paths("linux", "speech_service", names)
        mac = self.paths("darwin", "speech_service", names)
        self.assertEqual(linux["DEFAULT_SOCKET"], "~/.cache/voicemill/speech_service.sock")
        self.assertEqual(linux["DEFAULT_LOG"], "~/state/voicemill/speech_service.log")
        self.assertEqual(linux["FILE_DIR"], "~/.cache/voicemill/files")
        self.assertEqual(mac["DEFAULT_SOCKET"], "~/Library/Caches/voicemill/speech_service.sock")
        self.assertEqual(mac["DEFAULT_LOG"], "~/Library/Logs/voicemill/speech_service.log")
        hook = self.paths("linux", "claude_speak", ("SERVICE_SOCKET",))
        self.assertEqual(hook["SERVICE_SOCKET"], linux["DEFAULT_SOCKET"])

    @unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing (qwen.py needs them)")
    def test_jit_cache_only_on_linux(self):
        linux = self.paths("linux", "qwen", ("PTX_DIR",))
        self.assertEqual(linux["PTX_DIR"], "~/.cache/voicemill/mlx-ptx")
        code = ("import numpy, soundfile, os, sys; sys.platform = {!r}; "
                "sys.path.insert(0, {!r}); import qwen; "
                "print(os.environ.get('MLX_PTX_CACHE_DIR', '-'))")
        for platform, expected in (("linux", "mlx-ptx"), ("darwin", "-")):
            environment = {k: v for k, v in os.environ.items() if k != "MLX_PTX_CACHE_DIR"}
            r = subprocess.run([sys.executable, "-c",
                                code.format(platform, str(REPO / "tools"))],
                               env=environment, capture_output=True, text=True, timeout=60,
                               check=True)
            self.assertTrue(r.stdout.strip().endswith(expected), r.stdout)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing (qwen.py needs them)")
class Output(unittest.TestCase):
    def setUp(self):
        import speech_service
        self.d = speech_service
        self.sd = types.SimpleNamespace(default=types.SimpleNamespace(device=(None, None)))
        tmp = tempfile.mkdtemp(prefix="output")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        patcher = unittest.mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("SPEAK_OUTPUT", None)

    def choose(self, **environment):
        with unittest.mock.patch.dict(sys.modules, {"sounddevice": self.sd}), \
                unittest.mock.patch.dict(os.environ, environment):
            self.d.choose_output()
        return self.sd.default.device

    def test_without_value_the_default_stays(self):
        self.assertEqual(self.choose(), (None, None))

    def test_number(self):
        self.assertEqual(self.choose(SPEAK_OUTPUT="3"), (None, 3))

    def test_name(self):
        self.assertEqual(self.choose(SPEAK_OUTPUT="pipewire"), (None, "pipewire"))

    def test_from_the_settings_file(self):
        conf = Path(os.environ["XDG_CONFIG_HOME"]) / "voicemill" / "speak.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("SPEAK_OUTPUT=pulse\n", encoding="utf-8")
        self.assertEqual(self.choose(), (None, "pulse"))


if __name__ == "__main__":
    unittest.main()
