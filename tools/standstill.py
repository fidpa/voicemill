"""
standstill.py - Hanging speech service: deadlines, trace, handover to the successor, hard end

Belongs to speech_service.py. Here stands what works without player and model; when the service is
at a standstill and what happens then is decided by Service._supervise there.

Occasion (2026-12-24, on Stimmwerk): A call to the audio output did not return and held the lock of
the player meanwhile. flush emptied the buffer and aborted the stream at once, and the empty buffer
ended it on its own at the same time. If both meet, two threads in Core Audio wait for each other:
the abort with the lock of the audio unit for the one of the device, the sound thread the other way
round. Reproduced on Stimmwerk with a silent stream through BlackHole, three hangs in 1045 aborts.
flush therefore waits for the stream's own end first (Player._run_out in speech_service.py);
whatever hangs all the same is caught by this part.

Within the process a hang cannot be released (measured on one of them on Stimmwerk): a signal does
not end the call, a second stream hangs as well, so does Pa_Terminate, and with it every end through
sys.exit, because sounddevice calls it there. What remains is os._exit and a new process.

If not the call hangs but coreaudiod itself (2026-12-24 on Stimmwerk, from 01:47 to 09:25), a new
process does not help either. Whether that is so is asked by CoreAudio in a process of its own
(microphone.py --probe). The service reports it and goes on delivering to other devices; only
somebody with administrator rights can restart coreaudiod, and voicemill never does so on its own:
whether somebody is on a call or recording right now is known only to coreaudiod.
"""

import faulthandler
import json
import logging
import os
import signal
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import file_lock

log = logging.getLogger("speech_service")

# A call to the audio output (open, start, stop, abort a stream) counts as hanging in the status
# from CALL_REPORT seconds on, from CALL_DEADLINE on the service restarts. From the start to the
# first block at most 2.3 s passed up to 2026-12-24 (2638 jobs, measured on Stimmwerk), an abort
# takes about 0.2 s
CALL_REPORT = 5.0
CALL_DEADLINE = 10.0
# This long a job that the service plays itself may stay without progress: no sentence and no block
# computed, none given to the device
PROGRESS_DEADLINE = 60.0
# This long the service waits after loading for the import of the audio output, which may wait for
# coreaudiod; after that it serves deliveries without it. From then on coreaudiod also counts as
# suspicious. Of 431 loads 95 % took at most 9.5 s, model included (measured on Stimmwerk)
SOUND_WAIT = 10.0
# Probe whether coreaudiod responds: an answer up to PROBE_SLOW means healthy (measured on Stimmwerk
# 0.3 to 0.4 s, 3 to 8 s occur without a hang too), none up to PROBE_DEADLINE means that it hangs.
# Single calls in Core Audio time out after 30 s, the deadline lies behind that
PROBE_SLOW = 10.0
PROBE_DEADLINE = 35.0
PROBE_REST = 30.0  # seconds from the end of a probe to the next one while the suspicion remains
ROUND = 1.0  # seconds between two looks of the supervision
# At most this many restarts in RESTART_WINDOW seconds; after that only the next job starts a
# service again
RESTART_MAX = 2
RESTART_WINDOW = 600.0
SUCCESSOR = "SPEECH_SERVICE_SUCCESSOR"  # environment: the new service waits for the lock
SUCCESSOR_WAIT = 10.0
HANDOVER_AGE = 120.0  # seconds; an older handover expires unspoken
EXIT_RC = 70  # exit code of the hanging service, EX_SOFTWARE
TRACES = 3  # this many traces are kept
TRACE_DEADLINE = 15.0
# This long a job whose restart of PortAudio hung keeps still until the supervision restarts the
# service; otherwise it would end as an error and not come along to the successor
SUPERVISION_WAIT = TRACE_DEADLINE + 5.0
TERM_WAIT = 5.0  # seconds after SIGTERM until SIGKILL
KILL_WAIT = 3.0
# Who ends the service (sender): upper limit for the duration and for the number of processes.
# Together with QUIT_STOP in speech_service.py it must stay below QUIT_REPLY
SENDER_DEADLINE = 1.0
SENDER_DEPTH = 8


class CoreAudio:
    """Whether coreaudiod responds, asked through a probe in a process of its own. round() runs in
    the rhythm of the supervision and never waits. hung is None (unknown), False (responds) or True,
    and True ends only with a probe that answers in time: on 2026-12-24 the import of the audio
    output returned twice on Stimmwerk while coreaudiod went on hanging.

    At most one probe runs. If it hangs, it stays until it returns; then a fresh one checks again.
    Probes ended regularly could make the hang worse (JUCE, issue 1686: a killed client jammed
    coreaudiod). If the service ends, the probe ends itself."""

    def __init__(self, command: list[str]):
        self.command = command
        self.hung: bool | None = None
        self.since = 0.0  # begin of the hang (monotonic)
        self._probe: subprocess.Popen | None = None
        self._begin = 0.0  # start of the running probe
        self._next = 0.0  # earliest start of the next one
        self._late = 0  # probes in a row that ended late with an error
        self._failed = False  # immediate error already in the log

    def open(self) -> bool:
        """Does coreaudiod hang, or is a probe still without an answer?"""
        return bool(self.hung) or self._probe is not None

    def healthy(self) -> None:
        """coreaudiod has responded."""
        if self.hung:
            log.warning("Core Audio responds again after %d s", time.monotonic() - self.since)
        self.hung, self.since, self._late, self._failed = False, 0.0, 0, False

    def _verdict(self, since: float) -> None:
        if self.hung:
            return
        self.hung, self.since = True, since
        log.error("Core Audio has not responded for %d s, nothing plays here; deliveries to other "
                  "devices go on. Restart it with: sudo killall coreaudiod",
                  time.monotonic() - since)

    def round(self, suspicion_since: float) -> None:
        """suspicion_since: since when something points to a hang (monotonic), 0 without one."""
        now = time.monotonic()
        if self._probe is not None:
            rc, duration = self._probe.poll(), now - self._begin
            if rc is None:
                if duration >= PROBE_DEADLINE:
                    self._verdict(min(self._begin, suspicion_since or self._begin))
                return
            self._probe = None
            self._evaluate(rc, duration, suspicion_since)
        if (suspicion_since or self.hung or self._late) and now >= self._next:
            self._start()

    def _evaluate(self, rc: int, duration: float, suspicion_since: float) -> None:
        if duration >= PROBE_SLOW:
            # Late: once more at once. A restart of coreaudiod ends a waiting probe with an error
            # too, only the second one in a row counts
            self._next = 0.0
            self._late = self._late + 1 if rc else 0
            if self._late >= 2:
                self._verdict(min(self._begin, suspicion_since or self._begin))
            return
        self._next = time.monotonic() + PROBE_REST
        if rc == 0:
            self.healthy()
            return
        self._unknown(f"exit {rc}")

    def _unknown(self, reason: str) -> None:
        self._late = 0
        if not self.hung:
            self.hung = None
        if not self._failed:
            self._failed = True
            log.warning("Whether Core Audio responds is unknown: probe failed (%s)", reason)

    def _start(self) -> None:
        self._begin = time.monotonic()
        try:
            self._probe = subprocess.Popen([*self.command, str(os.getpid())],
                                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL)
        except OSError as e:
            self._next = self._begin + PROBE_REST
            self._unknown(str(e))


def trace(dir: Path) -> Path | None:
    """Stacks of all threads to dir/hang-<time>-<PID>.txt: on macOS with sample also those from Core
    Audio, behind them everywhere those from Python. It deletes the oldest beyond TRACES, only by
    this pattern. None if nothing came about; an error does not hold up the restart."""
    target = dir / f"hang-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.txt"
    try:
        dir.mkdir(parents=True, exist_ok=True)
        if sys.platform == "darwin":
            try:
                subprocess.run(["/usr/bin/sample", str(os.getpid()), "1", "-file", str(target)],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=TRACE_DEADLINE, check=False)
            except subprocess.TimeoutExpired:
                log.warning("sample not done after %g s", TRACE_DEADLINE)
        with open(target, "a", encoding="utf-8") as file:
            file.write("\nStacks from Python:\n")
            file.flush()
            faulthandler.dump_traceback(file, all_threads=True)
        for old in sorted(dir.glob("hang-*.txt"))[:-TRACES]:
            old.unlink(missing_ok=True)
    except (OSError, ValueError) as e:
        log.warning("No trace: %s", e)
        return None
    return target


# --- Handover to the successor -----------------------------------------------------------

def handover_file(socket_path: Path) -> Path:
    return socket_path.with_suffix(".handover")


def hand_over(socket_path: Path, content: dict) -> bool:
    """Put down content for the successor, readable only for the own user, because the texts of the
    waiting jobs stand in it."""
    target = handover_file(socket_path)
    new = target.with_name(f".{target.name}.{os.getpid()}")
    try:
        with open(new, "w", encoding="utf-8",
                  opener=lambda p, f: os.open(p, f, 0o600)) as file:
            json.dump({**content, "time": time.time()}, file, ensure_ascii=False)
        os.replace(new, target)
        return True
    except (OSError, TypeError, ValueError) as e:
        log.error("Waiting jobs not handed over: %s", e)
        new.unlink(missing_ok=True)
        return False


def take_over(socket_path: Path) -> dict:
    """Handover of a hanging predecessor, otherwise {}. The file is gone afterwards, one that is too
    old or unreadable too: its content shall never sound twice."""
    file = handover_file(socket_path)
    try:
        raw = file.read_text(encoding="utf-8")
        file.unlink()
        content = json.loads(raw)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        log.warning("Handover not readable: %s", e)
        return {}
    moment = content.get("time") if isinstance(content, dict) else None
    if not isinstance(moment, (int, float)) or not 0 <= time.time() - moment <= HANDOVER_AGE:
        log.info("Handover too old, dropped")
        return {}
    return content


# --- Who ends the service ----------------------------------------------------------------

def peer_pid(conn: socket.socket) -> int | None:
    """PID of the process at the other end of a Unix socket, from the kernel and not from the
    caller; None on Windows (TCP) and if the system does not name it."""
    try:
        if sys.platform == "darwin":
            return conn.getsockopt(0, 2)  # SOL_LOCAL, LOCAL_PEERPID (sys/un.h), not in the module
        if sys.platform.startswith("linux"):
            return struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                       12))[0]
    except OSError:
        pass
    return None


def _process(pid: int, deadline: float) -> tuple[str, int] | None:
    """Name and parent process, on Linux from /proc like _command, otherwise through ps; None if it
    does not exist. Without arguments: texts and credentials can stand in them, and the result goes
    into the log."""
    try:
        lines = Path(f"/proc/{pid}/status").read_text(encoding="utf-8", errors="replace")
        fields = dict(z.split(":", 1) for z in lines.splitlines() if ":" in z)
        return fields["Name"].strip(), int(fields["PPid"])
    except (OSError, KeyError, ValueError):
        pass
    try:
        run = subprocess.run(["ps", "-p", str(pid), "-o", "ppid=,comm="], capture_output=True,
                             text=True, timeout=deadline, check=False)
        parent, name = run.stdout.split(None, 1)
        return os.path.basename(name.strip()), int(parent)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def sender(pid: int | None) -> str:
    """The process and its ancestors for the log, such as "Python (812) < zsh (640) < claude
    (77)": the call of speak.sh alone does not say who is behind it. "unknown" without a PID.
    Needs at most SENDER_DEADLINE seconds and then names what is known by then."""
    names: list[str] = []
    end = time.monotonic() + SENDER_DEADLINE
    while pid is not None and pid > 1 and len(names) < SENDER_DEPTH:
        rest = end - time.monotonic()
        process = _process(pid, rest) if rest > 0 else None
        if process is None:
            break
        names.append(f"{process[0]} ({pid})")
        pid = process[1]
    return " < ".join(names) or "unknown"


# --- Hard end from outside ---------------------------------------------------------------

def _command(pid: str) -> list[str]:
    """Command line of a process, on Linux from /proc (slim systems have no ps), otherwise through
    ps; empty if it does not exist."""
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", "replace").split("\0")
    except OSError:
        pass
    try:
        return subprocess.run(["ps", "-ww", "-p", pid, "-o", "command="], capture_output=True,
                              text=True, check=False).stdout.split()
    except OSError:
        return []


def service_pid(socket_path: Path) -> int | None:
    """PID of the service of this socket: from the lock file, which it writes at the start,
    otherwise from the state file (a service before this version). Only if a speech service really
    runs under the PID: a file left behind can point to a foreign process."""
    candidates = []
    try:
        candidates.append(socket_path.with_suffix(".lock").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pass
    try:
        state = json.loads(socket_path.with_suffix(".state").read_text(encoding="utf-8"))
        candidates.append(str(state["pid"]))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    for value in candidates:
        if value.isdigit() and int(value) > 1 and int(value) != os.getpid():
            command = _command(value)
            if "--serve" in command and any("speech_service.py" in part for part in command):
                return int(value)
    return None


def lock_free(socket_path: Path, deadline: float) -> bool:
    """Wait until the service releases its lock, at most deadline seconds. After end.set() it
    accepts connections for up to a second and closes them without a reply, a call right after that
    would otherwise report "unknown error". It removes the socket before the lock, so waiting for
    the socket alone was not enough: a new service in this gap found the lock still taken and
    ended."""
    end = time.monotonic() + deadline
    while True:
        try:
            with open(socket_path.with_suffix(".lock"), "a") as file:
                if file_lock.try_lock(file):
                    return True
        except OSError:
            return not socket_path.exists()
        if time.monotonic() > end:
            return False
        time.sleep(0.1)


def hard_quit(socket_path: Path) -> bool:
    """Service that does not reply to quit or does not end after it: SIGTERM, after TERM_WAIT
    SIGKILL. The kernel releases its lock. Socket and state file stay behind after SIGKILL; nobody
    clears them away here, because they could already belong to the next service, and that one
    replaces them itself. True if the lock is free afterwards."""
    pid = service_pid(socket_path)
    if pid is None:
        log.error("The service does not respond, and its PID cannot be determined")
        return False
    for name, wait in (("SIGTERM", TERM_WAIT), ("SIGKILL", KILL_WAIT)):
        log.warning("Service %d does not end, %s", pid, name)
        try:
            os.kill(pid, getattr(signal, name))
        except ProcessLookupError:
            pass
        except OSError as e:
            log.error("%s to %d failed: %s", name, pid, e)
            return False
        if lock_free(socket_path, wait):
            return True
    return False
