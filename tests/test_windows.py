"""
test_windows.py - check Windows with a Vulkan graphics card without Windows and without a card:
setup.sh with fakes (uname, cygpath, ffmpeg, ffplay, uv, Python of the .venv), the lock, the
contract of qwen_gguf.py with a fake of the adopted package, the service over TCP with a
token, the commands of the hook script and models.py with a revision. Runs everywhere; on Windows
FileLock checks msvcrt instead of fcntl there, and Setup is left out there, because the CI job
runs the real setup.sh. Does not import the package qwen3_tts_gguf: outside Windows the CI lacks
onnxruntime, gguf and tokenizers for it.

Usage:
    .venv/bin/python -m unittest tests.test_windows -v
"""

import importlib.util
import io
import json
import os
import shutil
import socket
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
sys.path.insert(0, str(REPO / "integrations" / "claude-code"))

DEPENDENCIES = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))
BASH = shutil.which("bash") or "/bin/bash"


def fake(dir: Path, name: str, content: str) -> None:
    path = dir / name
    path.write_text("#!/bin/sh\n" + content + "\n", encoding="utf-8")
    path.chmod(0o755)


@unittest.skipIf(sys.platform == "win32", "fakes as shell scripts; on Windows the real "
                                          "setup.sh runs in the CI job")
class SetupScript(unittest.TestCase):
    """Branch MINGW64 of setup.sh in a temp directory, with a Python of the .venv that writes
    every call into the log."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="setup"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "repo"
        (self.repo / "tools").mkdir(parents=True)
        for name in ("setup.sh", "requirements-windows.txt"):
            shutil.copy2(REPO / name, self.repo / name)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "calls.log"
        self.windir = self.tmp / "Windows"
        (self.windir / "System32").mkdir(parents=True)
        for dll in ("msvcp140.dll", "vcruntime140_1.dll"):
            (self.windir / "System32" / dll).touch()
        fake(self.bin, "uname", '[ "$1" = -m ] && echo x86_64 || echo MINGW64_NT-10.0-26100')
        fake(self.bin, "cygpath", 'eval "echo \\"\\${$#}\\""')  # last parameter
        for name in ("ffmpeg", "ffplay", "pandoc"):
            fake(self.bin, name, "exit 0")
        # uv creates .venv/Scripts/python.exe; every call of it lands in the log. Failing can
        # be set per subcommand with a file in the temp directory
        python = (f'echo "python $*" >> "{self.log}"\n'
                  f'for a; do n="$a"; done\n'
                  f'[ -f "{self.tmp}/fails-$(basename "$1")-$n" ] && exit 1\n'
                  'exit 0')
        fake(self.bin, "uv", f'''echo "uv $*" >> "{self.log}"
if [ "$1" = venv ]; then
  for a; do target="$a"; done
  [ -e "$target" ] && exit 2  # as uv without --clear
  mkdir -p "$target/Scripts"
  cat > "$target/Scripts/python.exe" <<'PY'
#!/bin/sh
{python}
PY
  chmod 755 "$target/Scripts/python.exe"
fi
exit 0''')

    def fail(self, script: str, command: str) -> None:
        (self.tmp / f"fails-{script}-{command}").touch()

    def run_setup(self) -> subprocess.CompletedProcess:
        environment = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp),
                       "SYSTEMROOT": str(self.windir)}
        return subprocess.run([BASH, str(self.repo / "setup.sh")], env=environment,
                              capture_output=True, text=True, timeout=60)

    def calls(self) -> list[str]:
        return [line for line in self.log.read_text(encoding="utf-8").splitlines()
                if line.startswith("python ") and "-c" not in line.split()[:2]]

    def test_everything_there_in_the_right_order(self):
        r = self.run_setup()
        self.assertEqual(r.returncode, 0, r.stderr)
        log = self.log.read_text(encoding="utf-8")
        self.assertIn("requirements-windows.txt", log)
        commands = [line.split()[-1] for line in self.calls()]
        self.assertEqual(commands, ["llama", "devices", "load", "probe"])
        # Update: first ends the service, then replaces the .venv
        self.log.unlink()
        r = self.run_setup()
        self.assertEqual(r.returncode, 0, r.stderr)
        commands = [line.split()[-1] for line in self.calls()]
        self.assertEqual(commands, ["--quit", "llama", "devices", "load", "probe"])
        self.assertEqual([p.name for p in self.repo.glob(".venv*")], [".venv"])

    def test_without_vulkan_card_remote_mode_and_no_venv(self):
        self.fail("qwen_gguf.py", "devices")
        r = self.run_setup()
        self.assertEqual(r.returncode, 1)
        self.assertIn("remote mode", r.stderr)
        self.assertFalse((self.repo / ".venv").exists())

    def test_models_fail_venv_stays_and_message_names_catching_up(self):
        self.fail("models.py", "load")
        r = self.run_setup()
        self.assertEqual(r.returncode, 1)
        self.assertIn("models.py load", r.stderr)
        self.assertTrue((self.repo / ".venv" / "Scripts" / "python.exe").exists())

    def test_without_ffplay(self):
        (self.bin / "ffplay").unlink()
        r = self.run_setup()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Gyan.FFmpeg", r.stderr)

    def test_without_vc_runtime(self):
        (self.windir / "System32" / "msvcp140.dll").unlink()
        r = self.run_setup()
        self.assertEqual(r.returncode, 1)
        self.assertIn("VCRedist", r.stderr)


class FileLock(unittest.TestCase):
    """file_lock.py: a second holder does not get the lock, after release it does; also with a
    descriptor from os.open (this is how models.py uses it)."""

    def setUp(self):
        import file_lock
        self.s = file_lock
        self.tmp = Path(tempfile.mkdtemp(prefix="lock"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_second_holder_waits_until_release(self):
        path = self.tmp / "x.lock"
        with open(path, "w") as a, open(path, "a") as b:
            self.assertTrue(self.s.try_lock(a))
            self.assertFalse(self.s.try_lock(b))
            self.s.release(a)
            self.assertTrue(self.s.try_lock(b))

    def test_descriptor(self):
        path = self.tmp / "y.lock"
        path.touch()
        fd = os.open(path, os.O_RDWR)
        try:
            with open(path, "a") as other:
                self.assertTrue(self.s.try_lock(other))
                self.assertFalse(self.s.try_lock(fd))
        finally:
            os.close(fd)


def package_fake(config_log: list) -> dict:
    """Modules qwen3_tts_gguf.* as fakes: TTSConfig only records the fields."""

    class TTSConfig:
        def __init__(self, **fields):
            self.__dict__.update(fields)
            config_log.append(fields)

    inference = types.ModuleType("qwen3_tts_gguf.inference")
    inference.TTSConfig = TTSConfig
    package = types.ModuleType("qwen3_tts_gguf")
    package.inference = inference
    return {"qwen3_tts_gguf": package, "qwen3_tts_gguf.inference": inference}


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing (qwen.py needs them)")
class ComputePathContract(unittest.TestCase):
    """qwen_gguf.generate and qwen.synthesize_chunk on Windows against a stream fake."""

    def setUp(self):
        import numpy as np
        import qwen
        import qwen_gguf
        self.np, self.qwen, self.g = np, qwen, qwen_gguf
        self.configs: list[dict] = []
        self.reply = {"codes": np.zeros((50, 16)), "audio": np.full(96000, 0.5, np.float32)}
        test = self

        class Stream:
            voice = None
            abort = None

            def clone(self, text, language, config):
                test.language, test.anchor = language, self.voice
                return types.SimpleNamespace(**test.reply)

        decoder = types.SimpleNamespace(check_alive=lambda: None)
        self.model = qwen_gguf.Model(engine=types.SimpleNamespace(decoder=decoder),
                                     stream=Stream(), device="Test card")
        self.patches = [unittest.mock.patch.dict(sys.modules, package_fake(self.configs)),
                        unittest.mock.patch.object(qwen, "WINDOWS", True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_anchor_per_call_language_and_two_random_seeds(self):
        audio = self.qwen.synthesize_chunk(self.model, "Hello world.", "anchor-a", "")
        self.assertEqual(len(audio), 96000)
        self.qwen.synthesize_chunk(self.model, "Hello world.", "anchor-b", "")
        self.assertEqual(self.anchor, "anchor-b")
        self.assertEqual(self.language, "english")
        first, second = self.configs
        self.assertNotEqual(first["seed"], second["seed"])
        self.assertNotEqual(first["seed"], first["sub_seed"])
        self.assertEqual(first["max_steps"], self.qwen.MIN_TOKENS)
        self.assertTrue(first["streaming"])

    def test_limit_gives_none(self):
        self.reply["codes"] = self.np.zeros((self.qwen.MIN_TOKENS, 16))
        with self.assertLogs("qwen", "WARNING"):
            self.assertIsNone(self.qwen.synthesize_chunk(self.model, "Hello.", "a", ""))

    def test_without_sound_none(self):
        self.reply["audio"] = None
        with self.assertLogs("qwen", "WARNING"):
            self.assertIsNone(self.qwen.synthesize_chunk(self.model, "Hello.", "a", ""))

    def test_error_is_raised_not_none(self):
        def dead():
            raise RuntimeError("Decoder process no longer alive")
        self.model.engine.decoder.check_alive = dead
        with self.assertRaises(RuntimeError):
            self.qwen.synthesize_chunk(self.model, "Hello.", "a", "")

    def test_too_long_chunk_raises(self):
        with self.assertRaises(ValueError):
            self.qwen.synthesize_chunk(self.model, "x" * 700, "a", "")

    def test_longest_chunk_fits_into_the_context(self):
        max_tokens = self.qwen.MAX_CHARS * self.qwen.TOKENS_PER_CHAR
        self.assertLessEqual(max_tokens + self.g.GENERATE_RESERVE, self.g.CONTEXT)

    def test_model_id_keeps_the_chunks_of_the_compute_paths_apart(self):
        self.assertIn(self.g.MODEL_REVISION, self.qwen.model_id())


class DeviceProof(unittest.TestCase):
    def test_layers(self):
        import qwen_gguf
        self.assertTrue(qwen_gguf._all_layers("load_tensors: offloaded 29/29 layers to GPU"))
        self.assertFalse(qwen_gguf._all_layers("load_tensors: offloaded 20/29 layers to GPU"))

    def test_rate(self):
        import qwen_gguf
        self.assertIn("fluently", qwen_gguf.rate(1.5))
        self.assertIn("pauses", qwen_gguf.rate(0.83))
        self.assertIn("Not recommended", qwen_gguf.rate(0.4))

    def test_file_list_complete(self):
        import qwen_gguf
        npy = [d for d in qwen_gguf.MODEL_FILES if d.endswith(".npy")]
        self.assertEqual(len(qwen_gguf.MODEL_FILES), 25)
        self.assertEqual(len(npy), 19)

    def test_model_dir_asks_with_the_patterns_of_models(self):
        # Without patterns huggingface_hub 2.3.0 reports the snapshot as incomplete offline: the
        # file list also names LICENSE and NOTICE, which models.py does not load (win11, 2026-12-02)
        import qwen_gguf
        called = {}

        def snapshot_download(repo, **options):
            called.update(options, repo=repo)
            return "C:/cache/snapshot"
        hub = types.SimpleNamespace(snapshot_download=snapshot_download)
        with unittest.mock.patch.dict(sys.modules, {"huggingface_hub": hub}):
            qwen_gguf.model_dir()
        self.assertEqual(called["allow_patterns"], list(qwen_gguf.MODEL_FILES))
        self.assertTrue(called["local_files_only"])
        self.assertEqual(called["revision"], qwen_gguf.MODEL_REVISION)


class AnchorCache(unittest.TestCase):
    """load_reference: compute and store first, then from the cache; a broken cache is
    discarded and computed anew."""

    def setUp(self):
        import qwen_gguf
        self.g = qwen_gguf
        self.tmp = Path(tempfile.mkdtemp(prefix="anchor"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.wav = self.tmp / "s.wav"
        self.wav.write_bytes(b"RIFF....")
        self.computed = 0
        test = self

        class Anchor:
            def save_json(self, path, light=False):
                Path(path).write_text('{"ok": true}', encoding="utf-8")

        class Stream:
            def set_voice(self, source, text=None):
                if str(source).endswith(".json"):
                    if json.loads(Path(source).read_text(encoding="utf-8")).get("ok"):
                        return "from-cache"
                    raise ValueError("Invalid voice anchor")
                test.computed += 1
                return Anchor()

        self.model = qwen_gguf.Model(engine=None, stream=Stream(), device="")
        self.patch = unittest.mock.patch.object(qwen_gguf, "ANCHOR_DIR", self.tmp / "anchor")
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_compute_then_cache_then_broken(self):
        self.g.load_reference(self.model, self.wav, "Text")
        self.assertEqual(self.computed, 1)
        self.assertEqual(self.g.load_reference(self.model, self.wav, "Text"), "from-cache")
        self.assertEqual(self.computed, 1)
        cache = next((self.tmp / "anchor").glob("*.json"))
        cache.write_text('{"ok": false}', encoding="utf-8")
        with self.assertLogs("qwen", "WARNING"):
            self.g.load_reference(self.model, self.wav, "Text")
        self.assertEqual(self.computed, 2)
        self.assertEqual(list((self.tmp / "anchor").glob("*.tmp")), [])


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class ServiceOverTcp(unittest.TestCase):
    """The path of Windows (TCP on 127.0.0.1, address file, token, only deliver) with WINDOWS
    faked, without a model."""

    def setUp(self):
        import speech_service
        self.s = speech_service
        self.tmp = tempfile.mkdtemp(prefix="ssw")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.path = Path(self.tmp) / "s.sock"
        self.patches = [unittest.mock.patch.object(speech_service, "WINDOWS", True),
                        unittest.mock.patch.dict(os.environ,
                                                 {"SPEECH_SERVICE_SOCKET": str(self.path)})]
        for p in self.patches:
            p.start()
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
        for p in self.patches:
            p.stop()

    def raw(self, line: str) -> dict:
        address = json.loads(self.s.address_path().read_text(encoding="utf-8"))
        with socket.create_connection(("127.0.0.1", address["port"]), timeout=5) as c:
            c.sendall(line.encode() + b"\n")
            return json.loads(self.s._read_line(c))

    def test_address_file_and_no_unix_socket(self):
        address = json.loads(self.s.address_path().read_text(encoding="utf-8"))
        self.assertEqual(set(address), {"port", "token", "pid"})
        self.assertFalse(self.path.exists())
        self.assertEqual(self.s.send({"cmd": "status"})["state"], "ready")

    def test_without_or_with_wrong_token_rejected(self):
        for line in ('{"cmd": "status"}', '{"cmd": "status", "token": "wrong"}',
                     '{"cmd": "quit", "token": 5}'):
            reply = self.raw(line)
            self.assertFalse(reply["ok"])
            self.assertIn("Token", reply["error"])
        self.assertTrue(self.thread.is_alive())

    def test_without_deliver_rejected(self):
        reply = self.s.send({"cmd": "speak", "text": "Hello."})
        self.assertFalse(reply["ok"])
        self.assertIn("deliver", reply["error"])

    def test_deliver(self):
        import numpy as np

        def speaker_fake():
            job = self.service.jobs.get(timeout=5)
            self.s._pcm_send(job.target, np.full(1000, 0.25, np.float32))
            job.done.set()

        threading.Thread(target=speaker_fake, daemon=True).start()
        output = io.BytesIO()
        self.assertEqual(self.s.receive({"cmd": "speak", "text": "Café."}, output), 0)
        self.assertEqual(len(output.getvalue()), 2000)

    def test_end_removes_address_file(self):
        self.assertEqual(self.s.send({"cmd": "quit"})["ok"], True)
        self.thread.join(timeout=5)
        self.assertFalse(self.s.address_path().exists())


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class StopSetsAbort(unittest.TestCase):
    def test_stop_without_source_aborts_running_generation(self):
        import speech_service
        service = speech_service.Service(Path(tempfile.gettempdir()) / "unused.sock", 60)
        job = speech_service.Job(text="x", voice="narrator", tempo=1.0, keep_breath=True,
                                 round=0)
        service.current = job
        service._stop()
        self.assertTrue(job.abort.is_set())


class HookScript(unittest.TestCase):
    """core_command and invoke with Windows faked."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.patches = [unittest.mock.patch.object(claude_speak, "WINDOWS", True),
                        unittest.mock.patch.dict(os.environ, {})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_core_command_without_bash_with_utf8(self):
        python = Path("C:/repo/.venv/Scripts/python.exe")
        with unittest.mock.patch.object(self.c, "core_python", return_value=python):
            command = self.c.core_command(["--stop"])
        self.assertEqual(command[0], str(python))
        self.assertTrue(command[1].endswith("speech_service.py"))
        self.assertEqual(command[2:], ["--stop"])
        self.assertEqual(os.environ.get("PYTHONUTF8"), "1")

    def test_invoke_sends_utf8_without_window(self):
        seen = {}

        def run(command, **options):
            seen.update(options, command=command)
            return subprocess.CompletedProcess(command, 0, "", "")

        python = Path(sys.executable)
        with unittest.mock.patch.object(self.c, "core_python", return_value=python), \
                unittest.mock.patch.object(self.c.subprocess, "run", run), \
                unittest.mock.patch.object(self.c.subprocess, "CREATE_NO_WINDOW", 0x08000000,
                                           create=True):
            self.assertEqual(self.c.invoke(["--stop"], "Café"), 0)
        self.assertEqual(seen["encoding"], "utf-8")
        self.assertEqual(seen["creationflags"], 0x08000000)
        self.assertNotIn("/bin/bash", seen["command"])

    def test_without_venv_remote_mode_needed(self):
        with unittest.mock.patch.object(self.c, "core_python", return_value=None), \
                self.assertLogs(self.c.log, "ERROR") as log:
            self.assertEqual(self.c.invoke(["--stop"]), 1)
        self.assertIn("setup.sh", log.output[0])

    def test_register_as_a_process(self):
        # The only test that loads hook_setup.py on Windows: as a program as by hand, with folders
        # of its own instead of the real settings.json
        tmp = Path(tempfile.mkdtemp(prefix="register"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        script = REPO / "integrations" / "claude-code" / "claude_speak.py"
        environment = {k: v for k, v in os.environ.items() if not k.startswith("SPEAK_")}
        environment.update(CLAUDE_CONFIG_DIR=str(tmp / "claude"), XDG_CONFIG_HOME=str(tmp / "xdg"),
                           XDG_RUNTIME_DIR=str(tmp / "run"), HOME=str(tmp), USERPROFILE=str(tmp))
        for suffix, written in ((), False), (("--apply",), True):
            r = subprocess.run([sys.executable, "-B", str(script), "register", "--json", *suffix],
                               capture_output=True, encoding="utf-8", timeout=60, env=environment)
            self.assertEqual(r.returncode, 0, r.stderr)
            result = json.loads(r.stdout)
            self.assertEqual([s["event"] for s in result["steps"]],
                             ["Stop", "UserPromptSubmit", "StopFailure"])
            self.assertEqual((tmp / "claude" / "settings.json").exists(), written)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing (qwen.py needs them)")
class ModelsWithRevision(unittest.TestCase):
    def test_windows_takes_fixed_list_and_revision(self):
        import models
        import qwen
        import qwen_gguf
        with unittest.mock.patch.object(qwen, "WINDOWS", True):
            entries = models.models()
        repo, patterns, revision = entries[0]
        self.assertEqual(repo, qwen_gguf.MODEL)
        self.assertEqual(revision, qwen_gguf.MODEL_REVISION)
        self.assertEqual(patterns, list(qwen_gguf.MODEL_FILES))
        self.assertEqual(entries[1], models.BREATH_MODEL)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing")
class ImportWithoutSideEffect(unittest.TestCase):
    """On Windows the decoder process loads the main module anew (spawn). The import of service,
    qwen.py and qwen_gguf.py must therefore start nothing."""

    def test_import_starts_nothing(self):
        code = ("import sys, threading; sys.path.insert(0, {!r}); "
                "import speech_service, qwen, qwen_gguf; "
                "print(threading.active_count())").format(str(REPO / "tools"))
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           timeout=60, check=True)
        self.assertEqual(r.stdout.strip(), "1")


if __name__ == "__main__":
    unittest.main()
