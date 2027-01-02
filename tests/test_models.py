"""
test_models.py - models.py without network and without Hugging Face: sizes in the cache,
leftovers of an aborted download, output as JSON, errors without connection and with too
little space

Usage:
    .venv/bin/python -m unittest tests.test_models -v
"""

import importlib.util
import io
import json
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

DEPENDENCIES = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile missing (qwen.py needs them)")
class Models(unittest.TestCase):
    def setUp(self):
        import models
        self.m = models
        self.tmp = Path(tempfile.mkdtemp(prefix="models"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.dir = self.tmp / "models--a--b"
        (self.dir / "blobs").mkdir(parents=True)

    def test_size_including_started_files(self):
        (self.dir / "blobs" / "done").write_bytes(b"x" * 100)
        (self.dir / "blobs" / "half.incomplete").write_bytes(b"x" * 30)
        self.assertEqual(self.m.loaded(self.dir), 130)
        self.assertEqual(self.m.loaded(self.tmp / "does-not-exist"), 0)

    def test_leftovers_of_an_abort_removed(self):
        (self.dir / "blobs" / "done").write_bytes(b"x")
        (self.dir / "blobs" / "half.incomplete").write_bytes(b"x")
        self.assertEqual(self.m.clear_leftovers(self.dir), 1)
        self.assertEqual([p.name for p in (self.dir / "blobs").iterdir()], ["done"])

    def test_running_download_stays(self):
        # As huggingface_hub: blobs/ETAG.RANDOM.incomplete, locked via .locks/DIR/ETAG.lock
        import fcntl
        running = self.dir / "blobs" / "abc123.1f2e3d4c.incomplete"
        running.write_bytes(b"x")
        orphaned = self.dir / "blobs" / "def456.0a0b0c0d.incomplete"
        orphaned.write_bytes(b"x")
        locks = self.tmp / ".locks" / self.dir.name
        locks.mkdir(parents=True)
        (locks / "def456.lock").touch()
        with open(locks / "abc123.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(self.m.clear_leftovers(self.dir), 1)
        self.assertTrue(running.exists())
        self.assertFalse(orphaned.exists())

    def test_counter_separates_written_and_transferred(self):
        # A rebuilt tqdm is enough: the counting happens in the subclass
        class Bar:
            def __init__(self, *args, **kwargs):
                self.kwargs = kwargs

            def update(self, n=1):
                return None

        counts: dict = {}
        with unittest.mock.patch.dict(sys.modules, {"tqdm": type(sys)("tqdm")}):
            sys.modules["tqdm"].tqdm = Bar
            counter = self.m.counter_class(counts, io.StringIO())
        counter(total=100, unit="B", desc="Reconstructing (1 file)").update(30)
        counter(total=100, unit="B", desc="Downloading bytes").update(20)
        counter(total=3, desc="Fetching 3 files").update(1)  # files, not bytes
        self.assertEqual(counts, {"written": 30, "transferred": 20})

    def test_free_space_also_for_a_dir_that_does_not_exist_yet(self):
        self.assertGreater(self.m.free(self.tmp / "not" / "there" / "yet"), 0)

    def test_json_per_event(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.m.Output(True).report("progress", model="a/b", loaded=1, total=2)
        self.assertEqual(json.loads(out.getvalue()),
                         {"event": "progress", "model": "a/b", "loaded": 1, "total": 2})

    def _load(self, **replacement) -> tuple[int, list[dict]]:
        out = io.StringIO()
        default = {"models": lambda: [("a/b", ["*.json"], "abc123")],
                   "cache_dir": lambda repo: self.dir,
                   "complete": lambda repo, patterns, revision=None: False}
        with unittest.mock.patch.multiple(self.m, **{**default, **replacement}), \
                redirect_stdout(out):
            rc = self.m.load(True)
        return rc, [json.loads(line) for line in out.getvalue().splitlines()]

    def test_without_network_one_sentence_and_exit_1(self):
        def no_network(repo, patterns, revision=None):
            raise OSError("getaddrinfo failed")
        rc, events = self._load(total=no_network, hub_reachable=lambda deadline=5: False)
        self.assertEqual(rc, 1)
        self.assertEqual(events[-1]["event"], "error")
        self.assertIn("No connection", events[-1]["message"])

    def test_too_little_space(self):
        rc, events = self._load(total=lambda repo, patterns, revision=None: (10 ** 15, 0))
        self.assertEqual(rc, 1)
        self.assertIn("Too little space", events[-1]["message"])

    def _with_hub(self, snapshot_download, **replacement) -> tuple[int, list[dict]]:
        hub = type(sys)("huggingface_hub")
        hub.snapshot_download = snapshot_download
        with unittest.mock.patch.dict(sys.modules, {"huggingface_hub": hub}):
            return self._load(counter_class=lambda counts, mute: None, **replacement)

    def test_progress_starts_at_what_is_already_there(self):
        # Wait briefly, so that the first message comes while the download is still running
        revisions = []

        def fetch(repo, revision, allow_patterns, tqdm_class):
            revisions.append(revision)
            time.sleep(0.2)
        rc, events = self._with_hub(fetch, total=lambda repo, patterns, revision=None: (100, 60))
        self.assertEqual(rc, 0)
        self.assertEqual(revisions, ["abc123"])  # the pinned revision arrives at the hub
        progress = [e["loaded"] for e in events if e["event"] == "progress"]
        self.assertEqual(progress[0], 60)
        self.assertEqual(progress[-1], 100)
        self.assertEqual(events[-1], {"event": "done"})

    def test_failed_download_one_sentence(self):
        def fails(repo, revision, allow_patterns, tqdm_class):
            raise RuntimeError("checksum wrong")
        rc, events = self._with_hub(fails, total=lambda repo, patterns, revision=None: (100, 0),
                                    hub_reachable=lambda deadline=5: True)
        self.assertEqual(rc, 1)
        self.assertIn("failed: checksum wrong", events[-1]["message"])

    def test_complete_loads_nothing(self):
        rc, events = self._load(complete=lambda repo, patterns, revision=None: True)
        self.assertEqual(rc, 0)
        self.assertEqual(events, [{"event": "done"}])

    def test_second_run_at_the_same_time_is_rejected(self):
        import fcntl
        with open(self.dir / ".voicemill-load.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            rc, events = self._load()
        self.assertEqual(rc, 1)
        self.assertIn("already being loaded", events[-1]["message"])

    def _abort(self, cancel) -> tuple[int, float]:
        """models.py as a program, the download is rebuilt: a thread from a pool as in
        huggingface_hub goes on working for 30 s. Exit code and duration after cancel."""
        (self.tmp / "rebuilt.py").write_text(REBUILT, encoding="utf-8")
        # A background job of the shell passes on "ignore SIGINT", then the abort would never arrive
        previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, previous)
        process = subprocess.Popen(
            [sys.executable, "-B", str(self.tmp / "rebuilt.py"), str(REPO / "tools"),
             str(self.dir)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(process.stderr.close)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait, 5)
        self.addCleanup(process.kill)
        for line in process.stdout:
            if json.loads(line)["event"] == "progress":
                break
        else:
            self.fail(process.stderr.read())
        begin = time.monotonic()
        cancel(process)
        try:
            rc = process.wait(10)
        except subprocess.TimeoutExpired:
            self.fail("the download goes on after the abort")
        return rc, time.monotonic() - begin

    @unittest.skipIf(sys.platform == "win32", "SIGINT does not reach a single process there")
    def test_cancel_ends_the_download(self):
        rc, duration = self._abort(lambda p: p.send_signal(signal.SIGINT))
        self.assertEqual(rc, 130)
        self.assertLess(duration, 5)

    @unittest.skipIf(sys.platform == "win32", "pipes break with another error there")
    def test_end_of_the_app_ends_the_download(self):
        rc, duration = self._abort(lambda p: p.stdout.close())
        self.assertEqual(rc, 1)
        self.assertLess(duration, 5)


# Runs through the real entry point of models.py; only the network and the list of models are
# replaced
REBUILT = """
import sys, time, types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
tools, folder = sys.argv[1:]
sys.path.insert(0, tools)
pool = ThreadPoolExecutor(1)

def snapshot_download(*args, **kwargs):
    return pool.submit(time.sleep, 30).result()

hub = types.ModuleType("huggingface_hub")
hub.snapshot_download = snapshot_download
hub.constants = types.SimpleNamespace(HF_HUB_CACHE=folder)
sys.modules["huggingface_hub"] = hub
sys.modules["tqdm"] = types.ModuleType("tqdm")
sys.modules["tqdm"].tqdm = type("tqdm", (), {})
sys.argv = ["models.py", "load", "--json"]
source = open(tools + "/models.py", encoding="utf-8").read()
head, entry = source.split('if __name__ == "__main__":')
module = types.ModuleType("__main__")
module.__file__ = tools + "/models.py"
exec(compile(head, "models.py", "exec"), module.__dict__)
module.models = lambda: [("a/b", ["*"], "abc")]
module.cache_dir = lambda repo: Path(folder)
module.total = lambda repo, patterns, revision=None: (100, 0)
module.complete = lambda repo, patterns, revision=None: False
exec(compile("if True:" + entry, "models.py", "exec"), module.__dict__)
"""


if __name__ == "__main__":
    unittest.main()
