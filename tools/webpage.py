"""
webpage.py - local web page: paste text, choose voice and tempo, listen, save as MP3

Called by webpage.sh and runs in the venv .venv of this folder. The server needs no web
framework, only the standard library and qwen.py (which loads numpy and soundfile, but no
model). The page itself is in webpage.html.

Usage:
    .venv/bin/python tools/webpage.py [--port N] [--no-browser]
    .venv/bin/python tools/webpage.py --setup [--port N]
    .venv/bin/python tools/webpage.py --remove

What happens:
    - Narrating: per job qwen.py runs as a process of its own, the same way as in narrate.sh. The
      server loads no model. Only one job computes at a time.
    - Tempo: ffmpeg turns the finished WAV into an MP3 at the wanted tempo, with the same
      settings as narrate.sh. Nothing is computed anew for that.
    - Changed text: with the same voice it reuses the chunks that stayed the
      same (reuse_chunks). An unchanged text is made entirely anew.
    - Storage: ~/.cache/voicemill/narrations/<id>/ with text.txt, audio.wav, chunks/,
      output.txt (output of qwen.py) and job.json. Deleted after KEEP_DAYS days, on
      macOS excluded from the backup. Only the own account reads the files. A lock makes
      sure that two servers never serve the same storage (claim).
    - Log on stderr: ID, begin, end and exit code, never text or voice.

Protection: every web page open in the browser can send requests to 127.0.0.1. That is why the
server binds only there, accepts only its own address as Host (against DNS rebinding) and requires
Sec-Fetch-Site: same-origin for everything except the page itself, for changes also its own Origin
and application/json (Requests.check). That does not keep out another program on the same
computer, not even under another account: it sets the headers itself, and there is no
login (SECURITY.md).

Exit codes: 0 fine, 1 error (port taken, launchctl failed), 2 wrong call.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import hashlib
import http.client
import http.server
import json
import logging
import math
import os
import plistlib
import re
import secrets
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import wave
import webbrowser
from pathlib import Path

import file_lock
import qwen

SCRIPT_DIR = Path(__file__).resolve().parent
PAGE = SCRIPT_DIR / "webpage.html"
ADDRESS = "127.0.0.1"
PORT = 8096
SERVICE = "io.github.fidpa.voicemill.webpage"  # name of the LaunchAgent
SERVER_NAME = "voicemill-webpage"  # by this a second call recognizes the running server
MAX_CHARS = 20_000
STATES = ("computing", "done", "error", "aborted")
LOG_LIMIT = 1024 * 1024  # bytes; a larger log begins anew at the next start
# Bytes of a request: MAX_CHARS in the longest JSON notation (\uXXXX\uXXXX), plus some room
MAX_REQUEST = MAX_CHARS * 12 + 4096
KEEP_DAYS = 30
DEADLINE = 30  # seconds without data, after that the server closes the connection
WAIT = 25  # seconds a question about the end of a narration stays open at most
TEMPO_MIN, TEMPO_MAX, TEMPO_STEP = 0.5, 2.0, 0.05
# For the estimate on the page, measured with English text on a Mac mini M4 Pro on 2026-12-23
CHARS_PER_AUDIO_SECOND = 16.0
CHARS_PER_COMPUTE_SECOND = 34.0
LOAD_TIME = 4.0  # seconds until qwen.py has loaded the model

ID_RE = re.compile(r"[0-9a-f]{32}")
ROUTE_RE = re.compile(r"/narrations/([0-9a-f]{32})/(text|audio\.mp3|end|tempo|retry|"
                      r"abort|delete)")
TEMPO_RE = re.compile(r"[0-2](\.[0-9]{1,2})?")
# Messages of qwen.main(); tests/test_webpage.py checks them against a real run
CHUNK_RE = re.compile(r"^Chunk (\d+)/(\d+) \(", re.MULTILINE)
FAILED_RE = re.compile(r"^Chunk (\d+)/(\d+) failed after \d+ attempts", re.MULTILINE)

log = logging.getLogger("webpage")


class PageError(Exception):
    """A request that does not work: HTTP status and a sentence for the page."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def compute_build() -> str:
    """Checksum over everything the server loads at start and does not change afterwards. After
    an update a new call recognizes by it that the old server is still running: that one already
    starts the new qwen.py, but reads its output with the old code."""
    digest = hashlib.sha256()
    for file in (Path(__file__).resolve(), PAGE, Path(qwen.__file__).resolve()):
        with contextlib.suppress(OSError):  # a missing page is reported by serve()
            digest.update(file.read_bytes())
    return digest.hexdigest()[:12]


BUILD = compute_build()


def plan(text: str) -> list[tuple[str, bool]]:
    """The chunks qwen.main() splits the text into, each with whether a paragraph ends."""
    chunks = []
    for paragraph in qwen.read_paragraphs(text):
        parts = qwen.split_paragraph(paragraph)
        chunks += [(part, i == len(parts) - 1) for i, part in enumerate(parts)]
    return chunks


def voice_ready(voice: str) -> bool:
    return qwen.voice_path(voice).with_suffix(".txt").is_file()


def voice_list() -> list[dict]:
    """All voices for the selection. Read only at run time: the names of private voices are
    written nowhere else."""
    return [{"name": v, "own": qwen.voice_path(v).parent != qwen.VOICES_DIR,
             "ready": voice_ready(v)} for v in qwen.voices()]


def read_tempo(value) -> float:
    """Tempo from a request, rounded to the step of the slider."""
    if isinstance(value, str) and TEMPO_RE.fullmatch(value):
        value = float(value)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PageError(400, "The tempo is not a number.")
    if not TEMPO_MIN <= value <= TEMPO_MAX:
        raise PageError(400, "The tempo must be between 0.5 and 2.0.")
    return round(round(value / TEMPO_STEP) * TEMPO_STEP, 2)


def ffmpeg_arguments(ffmpeg: str, wav: Path, tempo: float, mp3: Path) -> list[str]:
    """As in narrate.sh. The target is a file, not a pipe: into a pipe ffmpeg cannot add the
    header with the length afterwards, and the player does not know the duration."""
    filter_ = [] if tempo == 1.0 else ["-af", f"atempo={tempo:.2f}"]
    return [ffmpeg, "-v", "error", "-nostdin", "-y", "-i", str(wav), *filter_,
            "-codec:a", "libmp3lame", "-q:a", "2", str(mp3)]


def write_json(path: Path, content: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def end_process(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def title(text: str) -> str:
    """The beginning of the text for the list, shortened at a word boundary."""
    line = " ".join(text.split())
    if len(line) <= 120:
        return line
    return (line[:121].rpartition(" ")[0] or line[:120]).rstrip(" ,;:") + " …"


def error_reason(output: str, rc: int, chunks: list[str],
                 available: frozenset[int] = frozenset()) -> tuple[str, str]:
    """Reason and passage from the output of qwen.py; the passage is empty if the error
    concerns no chunk. available are the numbers of the chunks that already exist as files."""
    hit = FAILED_RE.search(output)
    if hit:
        number = int(hit.group(1))
        passage = chunks[number - 1] if 0 < number <= len(chunks) else ""
        return "The model produced no usable audio for this passage.", passage
    lines = [z.strip() for z in output.splitlines() if z.strip()]
    # If the run breaks off in the middle of the text (say too little memory), that concerns the
    # chunk after it
    done = CHUNK_RE.findall(output)
    after = int(done[-1][0]) if done else 0
    while after and after + 1 in available:
        after += 1  # qwen.py does not report reused chunks
    passage = chunks[after] if 0 < after < len(chunks) else ""
    if rc < 0:
        return f"The compute process was ended from outside (signal {-rc}).", passage
    if not lines or CHUNK_RE.match(lines[-1]):
        return f"The compute process ended with code {rc} and without a message.", passage
    return lines[-1], passage


class Run:
    """The one running job."""

    def __init__(self, job_id: str):
        self.id = job_id
        self.begin = time.monotonic()
        self.process: subprocess.Popen | None = None
        self.worker: threading.Thread | None = None
        self.aborted = False


class Conversion:
    """The MP3 of a job: always only one ffmpeg at a time."""

    def __init__(self):
        self.lock = threading.Lock()
        self.process: subprocess.Popen | None = None


class Narrations:
    """Storage and compute path. qwen_command, model_command and ffmpeg can be replaced for the
    tests."""

    def __init__(self, dir: Path, qwen_command: list[str] | None = None,
                 model_command: list[str] | None = None, ffmpeg: str = "ffmpeg"):
        self.dir = dir
        self.qwen_command = qwen_command or [sys.executable, str(SCRIPT_DIR / "qwen.py")]
        self.model_command = model_command or [
            sys.executable, str(SCRIPT_DIR / "models.py"), "check", "--json"]
        self.ffmpeg = ffmpeg
        self.lock = threading.RLock()  # protects run, conversions and job.json
        self.run: Run | None = None
        self.conversions: dict[str, Conversion] = {}
        self.lock_file = None  # open as long as this server serves the storage

    # Storage

    def claim(self) -> bool:
        """Claim the storage for this server; False if another one has it. Otherwise a second
        server (another port) would delete half the audio file of the first at start. qwen.py
        inherits the lock: if the server alone dies, it holds until the computing ends as well."""
        self.dir.mkdir(parents=True, exist_ok=True)
        file = open(self.dir / ".lock", "a", encoding="utf-8")
        if not file_lock.try_lock(file):
            file.close()
            return False
        self.lock_file = file
        return True

    def prepare(self) -> None:
        """Create the folder and clean up what a crash left behind. Once at start."""
        self.dir.mkdir(parents=True, exist_ok=True)
        self.dir.chmod(0o700)
        for job_id in self.ids():
            path = self.dir / job_id
            for rest in [*path.glob("mp3-*.mp3"), path / "audio.part.wav"]:
                rest.unlink(missing_ok=True)
        self.delete_old()

    def ids(self) -> list[str]:
        try:
            return [p.name for p in self.dir.iterdir()
                    if ID_RE.fullmatch(p.name) and p.is_dir() and not p.is_symlink()]
        except FileNotFoundError:
            return []

    def read(self, job_id: str) -> dict | None:
        """job.json or None if it is missing or broken. If it says "computing" without the
        job running, the end of the server interrupted it."""
        try:
            job = json.loads((self.dir / job_id / "job.json").read_text("utf-8"))
        except (OSError, ValueError, RecursionError):
            return None
        if not self._complete(job):
            return None
        if job["state"] == "computing" and not self.running(job_id):
            job["state"] = "aborted"
        return job

    @staticmethod
    def _complete(job) -> bool:
        """Whether all fields are there and have the right type. Otherwise a single broken entry
        would bring down the whole list and at start the server."""
        if not isinstance(job, dict) or job.get("state") not in STATES:
            return False
        texts = ["voice", "preview"]
        numbers = ["created", "tempo", "chars", "total", "reused", "take"]
        if job["state"] == "done":
            numbers.append("duration")
        if job["state"] == "error":
            texts += ["reason", "passage"]
        return (all(isinstance(job.get(f), str) for f in texts)
                and all(type(job.get(f)) in (int, float) and math.isfinite(job[f])
                        for f in numbers))

    def running(self, job_id: str) -> bool:
        with self.lock:
            return self.run is not None and self.run.id == job_id

    def write(self, job_id: str, job: dict) -> None:
        with self.lock:
            write_json(self.dir / job_id / "job.json", job)

    def get(self, job_id: str) -> dict:
        job = self.read(job_id)
        if job is None:
            raise PageError(404, "This narration no longer exists.")
        return job

    def text(self, job_id: str) -> str:
        self.get(job_id)
        return (self.dir / job_id / "text.txt").read_text(encoding="utf-8")

    def listing(self) -> list[dict]:
        """All narrations, the newest first."""
        found = [j | {"id": k} for k in self.ids() if (j := self.read(k))]
        return sorted(found, key=lambda j: j["created"], reverse=True)

    def delete_old(self, now: float | None = None) -> None:
        """What is older than KEEP_DAYS days, including folders without a readable job.json."""
        limit = (time.time() if now is None else now) - KEEP_DAYS * 86400
        for job_id in self.ids():
            job = self.read(job_id)
            try:
                age = job["created"] if job else (self.dir / job_id).stat().st_mtime
            except FileNotFoundError:
                continue
            if age < limit and not self.running(job_id):
                try:
                    self._remove(job_id)
                except PageError as e:
                    log.error("%s: %s", job_id, e.message)
                else:
                    log.info("%s deleted after %d days", job_id, KEEP_DAYS)

    def _remove(self, job_id: str) -> None:
        """First end a running conversion, then delete the folder."""
        conversion = self._conversion(job_id)
        with self.lock:
            if conversion.process:
                conversion.process.kill()
        with conversion.lock, self.lock:
            if self.running(job_id):  # a second tab has just started it again
                raise PageError(409, "This narration is just being started. "
                                     "Please try again in a moment.")
            shutil.rmtree(self.dir / job_id, ignore_errors=True)
            self.conversions.pop(job_id, None)
            if (self.dir / job_id).exists():
                raise PageError(500, "This narration could not be deleted completely. It is in "
                                     f"{self.dir / job_id}.")

    def delete(self, job_id: str) -> None:
        self.get(job_id)
        if self.running(job_id):
            self.abort(job_id)
        else:
            self._remove(job_id)

    def delete_all(self) -> None:
        """Everything except the running job. If one fails, the others are deleted all the
        same, and the error comes afterwards."""
        failed = None
        for job_id in self.ids():
            if not self.running(job_id):
                try:
                    self._remove(job_id)
                except PageError as e:
                    failed = e
        if failed:
            raise failed

    # Computing

    def _occupy(self, job_id: str) -> Run:
        with self.lock:
            if self.run is not None:
                raise PageError(409, "A narration is already running. "
                                     "Please wait or abort it.")
            self.run = Run(job_id)
            return self.run

    def _free(self) -> None:
        with self.lock:
            self.run = None

    def _check_model(self) -> None:
        """Beforehand, because qwen.py otherwise silently downloads a missing model (about 3 GB)."""
        try:
            result = subprocess.run(self.model_command, capture_output=True, timeout=60,
                                    stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise PageError(500, "The speech model could not be checked "
                                 f"({type(e).__name__}).") from e
        if result.returncode == 3:
            raise PageError(409, "The speech model is missing or incomplete. Please run "
                                 "./setup.sh once in the folder of voicemill, it loads the model.")
        if result.returncode != 0:
            lines = result.stderr.decode("utf-8", "replace").strip().splitlines()
            raise PageError(500, "The speech model could not be checked: "
                                 + (lines[-1] if lines else f"code {result.returncode}"))

    @staticmethod
    def _check_voice(voice) -> None:
        if not isinstance(voice, str) or voice not in qwen.voices():
            raise PageError(400, "This voice does not exist (any more). Please choose another one.")
        if not voice_ready(voice):
            raise PageError(400, "This voice lacks the text file next to the recording.")

    def create(self, text, voice, tempo, template=None, reuse: bool = True) -> str:
        """Create a job and start it; its ID. template is the narration from which unchanged
        chunks may come."""
        if not isinstance(text, str) or not text.strip():
            raise PageError(400, "The text is empty.")
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if len(text) > MAX_CHARS:
            raise PageError(400, "The text is longer than 20,000 characters. For long texts there "
                                 "is ./narrate.sh.")
        try:
            raw = text.encode("utf-8")
        except UnicodeEncodeError as e:
            raise PageError(400, "The text contains a broken character.") from e
        self._check_voice(voice)
        tempo = read_tempo(tempo)
        job_id = secrets.token_hex(16)
        run = self._occupy(job_id)
        try:
            self._check_model()
            chunks = plan(text)
            digest = hashlib.sha256(raw).hexdigest()
            take = 1 + max((j.get("take", 1) for j in self.listing()
                            if j.get("digest") == digest), default=0)
            dir = self.dir / job_id
            dir.mkdir(mode=0o700, parents=True)
            (dir / "chunks").mkdir(mode=0o700)
            (dir / "text.txt").write_bytes(raw)
            if reuse and isinstance(template, str) and ID_RE.fullmatch(template):
                self.reuse_chunks(template, dir / "chunks", chunks, voice)
            self.write(job_id, {
                "state": "computing", "created": time.time(), "voice": voice, "tempo": tempo,
                "preview": title(text), "chars": len(text), "digest": digest,
                "take": take, "total": len(chunks), "reused": 0})
            self._start(run)
        except BaseException as e:  # the place must become free, whatever failed
            shutil.rmtree(self.dir / job_id, ignore_errors=True)
            self._free()
            self._storage_error(e)
            raise
        return job_id

    def retry(self, job_id: str) -> None:
        """Resume a failed or aborted job; finished chunks count."""
        job = self.get(job_id)
        if job["state"] not in ("error", "aborted"):
            raise PageError(409, "This narration is already finished or still running.")
        self._check_voice(job["voice"])
        run = self._occupy(job_id)
        try:
            self._check_model()
            self._start(run)
        except BaseException as e:  # as in create
            self._free()
            self._storage_error(e)
            raise

    def _storage_error(self, e: BaseException) -> None:
        """Turn a write error into a sentence one can act on."""
        if isinstance(e, OSError):
            record_error(e)
            reason = ("The disk is full." if e.errno in (errno.ENOSPC, errno.EDQUOT)
                      else f"Please check the permissions of {self.dir}.")
            raise PageError(500, f"The narration could not be stored. {reason}") from e

    def reuse_chunks(self, template: str, target: Path, chunks: list[tuple[str, bool]],
                     voice: str) -> int:
        """Copy finished chunks of the template that also occur in the new text; their count.

        The file name of a chunk is number and checksum of sound and text (qwen.chunk_file).
        Only the checksum is compared, the number comes from the new text: that way the rest
        fits even if a paragraph is added at the front. Another voice gives other checksums.
        If the text stayed the same, nothing is reused: whoever narrates it once more wants
        a new take."""
        job = self.read(template)
        if job is None or job.get("voice") != voice:
            return 0
        try:
            if plan(self.text(template)) == chunks:
                return 0
            available: dict[str, list[Path]] = {}
            for file in sorted((self.dir / template / "chunks").glob("*.wav")):
                if qwen.CHUNK_FILE_RE.match(file.name):
                    available.setdefault(file.name[6:], []).append(file)
            wav = qwen.voice_path(voice)
            key = qwen.sound_key(wav, wav.with_suffix(".txt").read_text("utf-8").strip(), False)
            count = 0
            for number, (chunk, _) in enumerate(chunks, 1):
                name = qwen.chunk_file(number, chunk, key)
                sources = available.get(name[6:])
                if sources:
                    # If a chunk occurs several times, in order, the last one repeatedly if need be
                    source = sources.pop(0) if len(sources) > 1 else sources[0]
                    shutil.copyfile(source, target / name)
                    count += 1
            return count
        except (OSError, PageError):
            return 0  # the template was just deleted; then everything is made anew

    def _start(self, run: Run) -> None:
        """Start qwen.py. The process stays in the group of the server, so that launchd ends it
        along with the server if that dies."""
        dir = self.dir / run.id
        job = self.get(run.id)
        done = sum(1 for f in (dir / "chunks").glob("*.wav"))
        for field in ("reason", "passage", "compute_time"):
            job.pop(field, None)
        self.write(run.id, job | {"state": "computing", "reused": done})
        command = [*self.qwen_command, f"--voice={job['voice']}",
                   "--chunks", str(dir / "chunks"),
                   str(dir / "text.txt"), str(dir / "audio.part.wav")]
        # Models are public; without this Hugging Face asks for a token on every run.
        # HF_HUB_OFFLINE stays away: breath.py fetches the checked weights of the breath detection
        # if need be
        environment = os.environ | {"HF_HUB_VERBOSITY": "error", "PYTHONUTF8": "1"}
        inherit = (self.lock_file.fileno(),) if self.lock_file else ()
        with open(dir / "output.txt", "wb") as output:
            run.process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output,
                                           stderr=subprocess.STDOUT, env=environment,
                                           pass_fds=inherit)
        run.begin = time.monotonic()
        log.info("%s begins", run.id)
        run.worker = threading.Thread(target=self._await, args=(run,), daemon=True)
        run.worker.start()

    def _await(self, run: Run) -> None:
        rc = run.process.wait()
        duration = time.monotonic() - run.begin
        log.info("%s ends after %.0f s with code %d", run.id, duration, rc)
        dir = self.dir / run.id
        part = dir / "audio.part.wav"
        try:
            with self.lock:
                if run.aborted:
                    return  # abort() deletes the folder
            job = self.get(run.id)
            if rc == 0:
                try:
                    with wave.open(str(part)) as wav:
                        seconds = wav.getnframes() / wav.getframerate()
                    os.replace(part, dir / "audio.wav")
                    new = {"state": "done", "duration": seconds, "compute_time": duration}
                except (OSError, EOFError, wave.Error) as e:
                    new = {"state": "error", "passage": "",
                           "reason": f"The audio file is not readable ({type(e).__name__})."}
            elif rc == 130:  # Ctrl+C in the terminal also reaches qwen.py
                new = {"state": "aborted"}
            else:
                part.unlink(missing_ok=True)
                output = (dir / "output.txt").read_text("utf-8", errors="replace")
                chunks = [c for c, _ in plan(self.text(run.id))]
                available = frozenset(int(f.name[:5]) for f in (dir / "chunks").glob("*.wav")
                                      if qwen.CHUNK_FILE_RE.match(f.name))
                reason, passage = error_reason(output, rc, chunks, available)
                new = {"state": "error", "reason": reason, "passage": passage}
            self.write(run.id, job | new)
        except (OSError, PageError) as e:
            log.error("%s not completed: %s", run.id, type(e).__name__)
        finally:
            self._free()

    def abort(self, job_id: str) -> None:
        """End the running job and delete it."""
        with self.lock:
            run = self.run
            if run is None or run.id != job_id:
                raise PageError(409, "This narration is no longer running.")
            if run.worker is None:
                raise PageError(409, "This narration is just being started. "
                                     "Please try again in a moment.")
            run.aborted = True
        end_process(run.process)
        run.worker.join()
        self._remove(job_id)

    def shut_down(self) -> None:
        """At the end of the server: the job stays as aborted and can be
        resumed (read)."""
        with self.lock:
            run = self.run
            if run is None or run.process is None:
                return
            run.aborted = True
        end_process(run.process)

    def wait_for_end(self, job_id: str) -> None:
        """Returns when the job no longer runs, after WAIT seconds at the latest. For tabs
        in the background: after a few minutes the browser wakes their clock only once a
        minute, a reply of the server on the other hand arrives at once."""
        with self.lock:
            run = self.run
        if run and run.id == job_id and run.worker:
            run.worker.join(WAIT)

    def progress(self) -> dict | None:
        """What the page shows while computing. qwen.py reports a chunk when it is
        finished; until then only the time helps."""
        with self.lock:
            run = self.run
        job = self.read(run.id) if run else None
        if job is None:
            return None
        dir = self.dir / run.id
        try:
            output = (dir / "output.txt").read_text("utf-8", errors="replace")
        except OSError:
            output = ""
        total, reused = job["total"], job["reused"]
        # Reused chunks cost no compute time; the estimate assumes chunks of equal length
        share = (total - reused) / total if total else 0
        return {"id": run.id, "since": time.monotonic() - run.begin,
                "estimated": LOAD_TIME + job["chars"] * share / CHARS_PER_COMPUTE_SECOND,
                "done": reused + len(CHUNK_RE.findall(output)), "total": total,
                "reused": reused}

    # Tempo

    def _conversion(self, job_id: str) -> Conversion:
        with self.lock:
            return self.conversions.setdefault(job_id, Conversion())

    def mp3(self, job_id: str, tempo: float, still_there=lambda: True) -> bytes | None:
        """The narration as MP3 at the wanted tempo; None if the browser no longer waits
        meanwhile (still_there) because the slider has moved on."""
        self.get(job_id)
        conversion = self._conversion(job_id)
        with conversion.lock:
            if not still_there():
                return None
            if self.get(job_id)["state"] != "done":
                raise PageError(409, "This narration is not finished yet.")
            dir = self.dir / job_id
            handle, name = tempfile.mkstemp(prefix="mp3-", suffix=".mp3", dir=dir)
            os.close(handle)
            target = Path(name)
            try:
                with self.lock:
                    try:
                        conversion.process = subprocess.Popen(
                            ffmpeg_arguments(self.ffmpeg, dir / "audio.wav", tempo, target),
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE)
                    except FileNotFoundError as e:
                        raise PageError(500, "ffmpeg missing (on macOS brew install ffmpeg, on "
                                             "Linux apt install ffmpeg).") from e
                _, message = conversion.process.communicate()
                if conversion.process.returncode != 0:
                    lines = message.decode("utf-8", "replace").strip().splitlines()
                    raise PageError(500, "The MP3 could not be created: "
                                         + (lines[-1] if lines else "ffmpeg was ended"))
                return target.read_bytes()
            finally:
                with self.lock:
                    conversion.process = None
                target.unlink(missing_ok=True)

    def remember_tempo(self, job_id: str, tempo) -> None:
        tempo = read_tempo(tempo)
        with self.lock:
            self.write(job_id, self.get(job_id) | {"tempo": tempo})


class Requests(http.server.BaseHTTPRequestHandler):
    """HTTP. protocol_version stays HTTP/1.0: one request per connection."""

    timeout = DEADLINE
    server: Server

    def version_string(self) -> str:
        return f"{SERVER_NAME}/{BUILD}"

    def log_message(self, format, *args):
        """No access log: otherwise a faulty request would be in it with its content."""

    # Protection

    def parse_request(self) -> bool:
        """After reading the headers, before every method: here everything falls through that does
        not come from the own page."""
        if not super().parse_request():
            return False
        try:
            return self.check()
        except PageError as e:
            self.send_page_error(e)
            return False

    def check(self) -> bool:
        own = f"{ADDRESS}:{self.server.server_port}"
        hosts = self.headers.get_all("Host") or []
        if hosts == [f"localhost:{self.server.server_port}"] and self.command == "GET":
            self.send(302, b"", "text/plain", {"Location": f"http://{own}/"})
            return False
        if hosts != [own]:
            raise PageError(403, "This page answers only at its own address.")
        if self.command == "GET" and self.path == "/":
            return True
        origin = self.headers.get_all("Sec-Fetch-Site")
        if origin is None:
            raise PageError(403, "This browser is too old for the page. It works with Safari "
                                 "from 16.4, Chrome from 76 and Firefox from 90.")
        if origin != ["same-origin"]:
            raise PageError(403, "This request does not come from the own page.")
        if self.command not in ("GET", "POST"):
            raise PageError(405, "This method does not exist here.")
        if self.command == "POST":
            if self.headers.get_all("Origin") != [f"http://{own}"]:
                raise PageError(403, "This request does not come from the own page.")
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                raise PageError(415, "Expected application/json.")
        return True

    def content(self) -> dict:
        lengths = self.headers.get_all("Content-Length") or []
        if self.headers.get("Transfer-Encoding") or len(lengths) != 1 \
                or not re.fullmatch(r"[0-9]{1,9}", lengths[0]):
            raise PageError(400, "The request names no length.")
        if int(lengths[0]) > MAX_REQUEST:
            raise PageError(413, "The request is too large.")
        raw = self.rfile.read(int(lengths[0]))
        try:
            content = json.loads(raw)
        except (ValueError, RecursionError) as e:
            raise PageError(400, "The request is not valid JSON.") from e
        if not isinstance(content, dict):
            raise PageError(400, "The request is not a JSON object.")
        return content

    # Replies

    def send(self, status: int, content: bytes, kind: str, header: dict | None = None) -> None:
        self.send_response(status)
        for name, value in {
                "Content-Type": kind, "Content-Length": str(len(content)),
                "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin",
                "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
                **(header or {})}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, content: dict, status: int = 200) -> None:
        self.send(status, json.dumps(content, ensure_ascii=False).encode(),
                  "application/json; charset=utf-8")

    def send_page_error(self, e: PageError) -> None:
        self.send_json({"error": e.message}, e.status)

    def send_error(self, code, message=None, explain=None):
        """Errors from http.server itself (broken request line), in the own format and without
        repeating the text of the request."""
        self.send_json({"error": "This request is not readable."}, int(code))

    def still_there(self) -> bool:
        """Whether the browser still holds the connection."""
        try:
            readable, _, _ = select.select([self.connection], [], [], 0)
            return not readable or bool(self.connection.recv(1, socket.MSG_PEEK))
        except OSError:
            return False

    def do_GET(self):
        self.execute(self.read)

    def do_POST(self):
        self.execute(self.change)

    def execute(self, route) -> None:
        try:
            route()
        except PageError as e:
            self.send_page_error(e)
        except (ConnectionError, TimeoutError):
            pass  # the browser has hung up
        except Exception as e:  # every error should arrive on the page as a sentence
            record_error(e)
            self.send_page_error(PageError(500, f"Unexpected error ({type(e).__name__})."))

    def read(self) -> None:
        n = self.server.narrations
        address = urllib.parse.urlsplit(self.path)
        if self.path == "/":
            self.page()
            return
        if address.path == "/state":
            self.send_json({
                "voices": voice_list(), "default": qwen.DEFAULT_VOICE,
                "narrations": n.listing(), "running": n.progress(),
                "max_chars": MAX_CHARS, "days": KEEP_DAYS, "load_time": LOAD_TIME,
                "chars_per_audio_second": CHARS_PER_AUDIO_SECOND,
                "chars_per_compute_second": CHARS_PER_COMPUTE_SECOND})
            return
        hit = ROUTE_RE.fullmatch(address.path)
        if hit and hit.group(2) == "text":
            self.send_json({"text": n.text(hit.group(1))})
        elif hit and hit.group(2) == "end":
            n.wait_for_end(hit.group(1))
            self.send_json({})
        elif hit and hit.group(2) == "audio.mp3":
            tempo = read_tempo(urllib.parse.parse_qs(address.query).get("tempo", ["1.0"])[0])
            mp3 = n.mp3(hit.group(1), tempo, self.still_there)
            if mp3 is not None:
                self.send(200, mp3, "audio/mpeg")
        else:
            raise PageError(404, "This address does not exist.")

    def change(self) -> None:
        n = self.server.narrations
        content = self.content()
        hit = ROUTE_RE.fullmatch(self.path)
        if self.path == "/narrations":
            job_id = n.create(content.get("text"), content.get("voice"), content.get("tempo"),
                              content.get("template"), content.get("reuse") is not False)
            self.send_json({"id": job_id}, 201)
            return
        if self.path == "/narrations/delete":
            n.delete_all()
        elif hit and hit.group(2) == "tempo":
            n.remember_tempo(hit.group(1), content.get("tempo"))
        elif hit and hit.group(2) == "retry":
            n.retry(hit.group(1))
        elif hit and hit.group(2) == "abort":
            n.abort(hit.group(1))
        elif hit and hit.group(2) == "delete":
            n.delete(hit.group(1))
        else:
            raise PageError(404, "This address does not exist.")
        self.send_json({})

    def page(self) -> None:
        """The page, with a fresh nonce: only script and style from the file itself run."""
        nonce = secrets.token_urlsafe(16)
        self.send(200, self.server.page.replace(b"{{NONCE}}", nonce.encode()),
                  "text/html; charset=utf-8", {
                      "Content-Security-Policy": (
                          f"default-src 'none'; script-src 'nonce-{nonce}'; "
                          f"style-src 'nonce-{nonce}'; connect-src 'self'; media-src blob:; "
                          "img-src data:; frame-ancestors 'none'; base-uri 'none'; "
                          "form-action 'none'")})


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int, narrations: Narrations, page: bytes):
        """page is webpage.html, read at start: that way page and server fit together after an
        update."""
        super().__init__((ADDRESS, port), Requests)
        self.narrations = narrations
        self.page = page

    def handle_error(self, request, client_address):
        error = sys.exc_info()[1]
        if error and not isinstance(error, (ConnectionError, TimeoutError)):
            record_error(error)


def record_error(error: BaseException) -> None:
    """Kind and place, not the message: that could contain text or the name of a voice."""
    frame = traceback.extract_tb(error.__traceback__)[-1:]
    place = f"{Path(frame[0].filename).name}:{frame[0].lineno}" if frame else "unknown"
    log.error("Unexpected error %s in %s", type(error).__name__, place)


def clean_up_regularly(narrations: Narrations) -> None:
    """Hourly, not daily: while the computer sleeps, sleep does not count on."""
    while True:
        time.sleep(3600)
        try:
            narrations.delete_old()
        except Exception as e:  # the thread must not end, else everything would stay from then on
            record_error(e)


def exclude_from_backup(dir: Path) -> None:
    """Deleted texts should not live on in the backup; Time Machine also backs up ~/.cache.
    The exclusion hangs on the folder itself, therefore anew at every start."""
    if sys.platform != "darwin":
        return
    try:
        rc = subprocess.run(["/usr/bin/tmutil", "addexclusion", str(dir)],
                            capture_output=True, timeout=30).returncode
    except (OSError, subprocess.TimeoutExpired):
        rc = -1
    if rc != 0:
        log.warning("The folder of the narrations could not be excluded from the backup.")


def running_build(port: int) -> str | None:
    """BUILD of the web page running at this port; None if none answers there."""
    connection = http.client.HTTPConnection(ADDRESS, port, timeout=2)
    try:
        connection.request("GET", "/")
        name, _, build = (connection.getresponse().getheader("Server") or "").partition("/")
        return build if name == SERVER_NAME else None
    except (OSError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def port_free(port: int) -> bool:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((ADDRESS, port))
            return True
        except OSError:
            return False


def report(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def storage() -> Path:
    return Path.home() / ".cache" / "voicemill" / "narrations"


def log_path() -> Path:
    """Where launchd writes the output of the server."""
    return Path.home() / "Library" / "Logs" / "voicemill" / "webpage.log"


def trim_log() -> None:
    """Empty the log of the LaunchAgent if it is too large. Only if stderr is this file;
    launchd appends, therefore truncating is enough."""
    with contextlib.suppress(OSError):
        state = os.fstat(2)
        if (state.st_size > LOG_LIMIT
                and os.path.samestat(state, os.stat(log_path()))):
            os.ftruncate(2, 0)


def port_taken(port: int, browser: bool) -> int:
    """Who has the port, and what to do then; exit code of serve."""
    address = f"http://{ADDRESS}:{port}/"
    build = running_build(port)
    if build is None:
        report(f"ERROR: Port {port} is taken. Choose another one, say --port {port + 1}.")
        return 1
    if build != BUILD:
        report("ERROR: The web page is still running from before the last update. If it starts "
               "at login, call ./webpage.sh --setup; if it runs in a "
               "terminal, end it there with Ctrl+C and start it again.")
        return 1
    report(f"The web page is already running: {address}")
    if browser:
        webbrowser.open(address)
    return 0


def serve(port: int, browser: bool) -> int:
    """The server in the foreground, also under launchd."""
    trim_log()
    address = f"http://{ADDRESS}:{port}/"
    try:
        page = PAGE.read_bytes()
    except OSError as e:
        report(f"ERROR: {PAGE} is not readable ({type(e).__name__}).")
        return 1
    narrations = Narrations(storage())
    try:
        server = Server(port, narrations, page)
    except OSError as e:
        if e.errno == errno.EADDRINUSE:
            return port_taken(port, browser)
        report(f"ERROR: Port {port} cannot be opened ({e.strerror}).")
        return 1
    try:
        if not narrations.claim():
            report("ERROR: The narrations already belong to a running web page, presumably at "
                   "another port. End that one first.")
            server.server_close()
            return 1
    except OSError as e:
        report(f"ERROR: {narrations.dir} is not writable ({type(e).__name__}).")
        server.server_close()
        return 1
    narrations.prepare()
    exclude_from_backup(narrations.dir)
    threading.Thread(target=clean_up_regularly, args=(narrations,), daemon=True).start()

    def end(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, end)
    log.info("Web page ready: %s", address)
    if browser:
        report("End it with Ctrl+C.")
        webbrowser.open(address)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    server.server_close()
    narrations.shut_down()
    log.info("Web page ended")
    return 0


# LaunchAgent (macOS only)


def plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{SERVICE}.plist"


def plist_content(port: int, ffmpeg: str) -> dict:
    """The LaunchAgent. Without ProcessType launchd throttles CPU and input/output, and qwen.py
    inherits that. launchd passes on no environment of the terminal, therefore the folder of ffmpeg
    and set paths for voices and models are here. It is restarted only after an error and
    at most once a minute."""
    log_file = str(log_path())
    paths = dict.fromkeys([str(Path(ffmpeg).parent), "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
    environment = {"PATH": ":".join(paths)}
    for name in ("VOICEMILL_VOICES", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "HF_HOME",
                 "HF_HUB_CACHE"):
        if os.environ.get(name):
            environment[name] = os.environ[name]
    return {"Label": SERVICE,
            "ProgramArguments": [sys.executable, str(Path(__file__).resolve()),
                                 "--no-browser", "--port", str(port)],
            "RunAtLoad": True, "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 60,
            "ProcessType": "Interactive", "Umask": 0o077, "EnvironmentVariables": environment,
            "StandardOutPath": log_file, "StandardErrorPath": log_file}


def launchctl(*arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(["/bin/launchctl", *arguments], capture_output=True, text=True)


def service_target() -> str:
    return f"gui/{os.getuid()}/{SERVICE}"


def service_loaded() -> bool:
    return launchctl("print", service_target()).returncode == 0


def service_load() -> subprocess.CompletedProcess:
    """Load plist_path(). enable before it: otherwise bootstrap permanently rejects a label that
    was once switched off with "5: Input/output error"."""
    launchctl("enable", service_target())
    return launchctl("bootstrap", f"gui/{os.getuid()}", str(plist_path()))


def service_unload() -> bool:
    """End the LaunchAgent and wait until launchd has forgotten it; bootout returns earlier,
    and a bootstrap before that fails. False if it is still there after 15 s."""
    launchctl("bootout", service_target())
    end = time.monotonic() + 15
    while service_loaded():
        if time.monotonic() > end:
            report("ERROR: launchd does not end the running web page. "
                   "Please log out and in again and try once more.")
            return False
        time.sleep(0.2)
    return True


def macos_only() -> bool:
    if sys.platform == "darwin":
        return True
    report("ERROR: --setup and --remove exist only on macOS. "
           "Without an option ./webpage.sh starts the page in the foreground.")
    return False


def setup(port: int) -> int:
    """Start at login. After an update the same call, it restarts the server."""
    if not macos_only():
        return 1
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        report("ERROR: ffmpeg missing (brew install ffmpeg).")
        return 1
    ran = service_loaded()
    if not service_unload():
        return 1
    if not port_free(port):
        report(f"ERROR: Port {port} is taken"
               + (", the web page runs there in a terminal. End it there with Ctrl+C."
                  if running_build(port) is not None
                  else f". Choose another one, say --port {port + 1}."))
        if ran and plist_path().is_file():
            service_load()  # as before, the old plist is still untouched
        return 1
    content = plist_content(port, ffmpeg)
    Path(content["StandardErrorPath"]).parent.mkdir(parents=True, exist_ok=True)
    path = plist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as file:
        plistlib.dump(content, file)
    path.chmod(0o644)
    result = service_load()
    if result.returncode != 0:
        report(f"ERROR: launchctl bootstrap failed: {result.stderr.strip()}")
        return 1
    end = time.monotonic() + 20
    while running_build(port) != BUILD:
        if time.monotonic() > end:
            report("ERROR: The web page does not answer. "
                   f"Log: {content['StandardErrorPath']}")
            return 1
        time.sleep(0.2)
    report(f"Set up: http://{ADDRESS}:{port}/ starts with the login from now on. "
           "Best add a bookmark.")
    return 0


def remove() -> int:
    if not macos_only():
        return 1
    if not service_loaded() and not plist_path().exists():
        report("The start at login was not set up.")
        return 0
    if not service_unload():
        return 1
    plist_path().unlink(missing_ok=True)
    report(f"Removed. The narrations are still in {storage()}.")
    return 0


def port_number(value: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]{3,4}", value) or not 1024 <= int(value) <= 65535:
        raise argparse.ArgumentTypeError("The port must be between 1024 and 65535.")
    return int(value)


def main() -> int:
    parser = argparse.ArgumentParser(description="Local web page: narrate text and listen to it")
    parser.add_argument("--port", type=port_number, default=PORT)
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    parser.add_argument("--setup", action="store_true", help="start at login (macOS)")
    parser.add_argument("--remove", action="store_true", help="switch the start at login off again")
    args = parser.parse_args()
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(message)s",
                        datefmt="%Y-%m-%d %H:%M:%S")
    # qwen warns with the name of the voice if it exists twice
    logging.getLogger("qwen").setLevel(logging.CRITICAL)
    if args.setup:
        return setup(args.port)
    if args.remove:
        return remove()
    os.umask(0o077)  # what server, qwen.py and ffmpeg write, only for the user
    return serve(args.port, not args.no_browser)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
