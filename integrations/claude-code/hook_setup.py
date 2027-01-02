"""
hook_setup.py - setup of the conversation mode: register, unregister, set, check

Belongs to claude_speak.py and runs only from there: _hook_setup() loads this module only when one
of the four commands is called. No hook needs it. Calls and options are in the header of
claude_speak.py, there is no entry point of its own here.

What hooks and setup share (HOOKS, the entries in settings.json, the settings file, the switches
per device) is in claude_speak.py. The access always reads claude_speak.NAME, without a name of its
own for it and without an assignment: this way the value of now applies, and no local name hides
it.

Standard library only, from Python 3.9 like claude_speak.py.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import sys
import time
from pathlib import Path
from typing import IO

import claude_speak

QUESTION_MATCHER = "AskUserQuestion|ExitPlanMode"
# As in speech_service.py; a test keeps both equal. Outside it the service rejects every job
TEMPO_RANGE = (0.5, 2.0)
LOUDER_RANGE = (0, 15)  # dB, as MAX_LOUDER in the service
# On Windows: from this factor of the probe of setup.sh the conversation mode speaks without
# pauses (like FACTOR_FLUENT in tools/qwen_gguf.py)
WINDOWS_FLUENT = 1.3
# For check: start and deadline on one line; the substitution without quotes separates them
REMOTE_MUTE_READ = (f"if [ -e {claude_speak.REMOTE_MUTE} ]; then "
                    f"echo {claude_speak.MUTE} $(sed -n 1,2p {claude_speak.REMOTE_MUTE}); fi")
# For check: the same search, only printing the name instead of playing, plus the lock
REMOTE_PLAYER_NAME = (claude_speak.REMOTE_PATH
                      + re.sub(r"exec (\S+)[^;]*;", r"printf %s \1;", claude_speak.PLAYER_CHOICE)
                      + f"; if {claude_speak.LOCK_AVAILABLE}; then echo ' with lock'; "
                      "else echo ' without lock (no python3)'; fi")
HOOKS_REQUIRED = ("Stop", "UserPromptSubmit")
# register always registers these. StopFailure is not required, but closes the same gap as the
# fallback sentence at the end of a turn: without it an abort by an error stays silent
HOOKS_BASE = (*HOOKS_REQUIRED, "StopFailure")
# The announcement while waiting (register --announce-waiting): three hooks that deduplicate
# each other
HOOKS_WAITING = ("Notification", "PreToolUse", "PermissionRequest")
# Speak interim sentences and show the speech marker in apps (register --display, switches
# SPEAK_INTERIM and marker). Not in the base set:
# Claude Code waits for the hook at every batch of lines in the terminal, about 0.06 s per line
HOOKS_DISPLAY = ("MessageDisplay",)
# Apply only from the settings file: the app or the service read them, which run without the
# environment of Claude Code; env and prefix do not override them
FILE_ONLY = (claude_speak.MUTE_DURATION, claude_speak.MICROPHONE_IGNORE)
# Variables that must be equal between the hooks that use them; True: otherwise an error.
# The prompt hook needs the remote mode for the stop on the Mac, the device choice not
COMPARISON = (
    (("SPEAK_REMOTE", "SPEAK_REMOTE_REPO"),
     ("Stop", "StopFailure", "UserPromptSubmit", *HOOKS_WAITING), True),
    (("SPEAK_DEVICES", "SPEAK_IDLE"), ("Stop", "StopFailure", *HOOKS_WAITING), True),
    (("SPEAK_VOICE", "SPEAK_VOICES", "SPEAK_ANNOUNCE", "SPEAK_TEMPO",
      "SPEAK_LOUDER"), ("Stop", "StopFailure", *HOOKS_WAITING), False),
    # The prompt hook mutes projects and puts them in solo, for that it needs the same name
    (("SPEAK_NAMES",), ("Stop", "StopFailure", "UserPromptSubmit", *HOOKS_WAITING), False),
)
MICROPHONE_EXEMPT = (f"a program that holds it permanently is exempted by set "
                     f"{claude_speak.MICROPHONE_IGNORE}=… with its bundle ID")
# Fields per event, as in README.md next to this file: Stop, StopFailure and the hooks while
# waiting asynchronous, so that Claude Code does not wait, they decide nothing; UserPromptSubmit
# with a short deadline, because it holds up the input
HOOK_FIELDS: dict[str, dict] = {
    "Stop": {"async": True},
    "UserPromptSubmit": {"timeout": 10},
    "SessionStart": {},
    "Notification": {"async": True},
    "PreToolUse": {"async": True},
    "PermissionRequest": {"async": True},
    "StopFailure": {"async": True},
    # Not asynchronous: Claude Code shows what the hook prints. A short deadline, because the
    # display waits; after it the original applies
    "MessageDisplay": {"timeout": 2},
}
NOTIFICATION_MATCHER = "permission_prompt|elicitation_dialog|elicitation_url_dialog"
MATCHER = {"Notification": NOTIFICATION_MATCHER, "PreToolUse": QUESTION_MATCHER}
# Hook script of Stimmwerk, the German original. It also reads the marker of this script (and
# this one reads its marker); if both are registered, every answer would speak twice. In the
# original this holds the path of this script instead
ORIGINAL_SCRIPT = "integrationen/claude-code/claude_sprechen.py"
SETUP_LOCK = "setup.lock"  # _alone for settings.json with the link
SET_LOCK = "set.lock"  # _alone for the settings file
LOCK_WAIT = 10.0  # seconds; both are locked only for one write
PLAN_OUTDATED = ("settings.json, the link or the options differ from the plan; "
                 "get the plan again and then apply it")
BACKUPS = 5  # this many backups of settings.json the setup keeps


def _alone(name: str) -> IO[str]:
    """Lock over reading, changing and writing a file that the menu of the app and other sessions
    change too: otherwise the earlier writer would lose its change, and both would report success.
    Applies until the caller closes the file (with). It lies next to player.lock and not next to
    the file changed, whose folder is often a repo with dotfiles."""
    path = claude_speak.player_lock().with_name(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    file = open(path, "w", encoding="utf-8")
    try:
        claude_speak._lock(file, LOCK_WAIT)
    except BaseException:
        file.close()
        raise
    return file


# --- check -------------------------------------------------------------------------------

def _since(seconds: float) -> str:
    return f" since {time.strftime('%Y-%m-%d %H:%M', time.localtime(seconds))}" if seconds else ""


def effective_value(name: str, file: dict[str, str], environment: dict[str, str],
                    prefixes: dict[str, dict[str, str]]) -> str | None:
    """Value the Stop hook runs with: the settings file, above it env from settings.json, above
    that the prefix before the Stop hook; None if none sets it. The same order as in check, a
    test keeps both equal. Only Claude Code knows the environment of the terminal."""
    return {**file, **environment, **prefixes.get("Stop", {})}.get(name)


def louder_valid(value: str) -> bool:
    """Like tempo_valid for SPEAK_LOUDER, a number in LOUDER_RANGE."""
    try:
        number = float(value)
    except ValueError:
        return False
    return LOUDER_RANGE[0] <= number <= LOUDER_RANGE[1]


def tempo_valid(value: str) -> bool:
    """Whether the speech service accepts the tempo: a number in TEMPO_RANGE. nan and inf fail
    the comparison."""
    try:
        number = float(value)
    except ValueError:
        return False
    return TEMPO_RANGE[0] <= number <= TEMPO_RANGE[1]


def _mismatches(environment: dict[str, str], prefixes: dict[str, dict[str, str]],
                file: dict[str, str] | None = None) -> list[tuple[str, bool]]:
    """Variables that differ between the hooks that use them, as text and whether that is a
    problem. Per hook the settings file applies, over it env from settings.json, over that
    the prefix."""
    messages = []
    for names, events, problem in COMPARISON:
        involved = [e for e in events if e in prefixes]
        for name in names:
            values = {e: {**(file or {}), **environment, **prefixes[e]}.get(name) for e in involved}
            if len(set(values.values())) > 1:
                messages.append((f"{name} differs: " + ", ".join(
                    f"{e} {w if w is not None else '(not set)'}"
                    for e, w in values.items()), problem))
    return messages


def _version_here() -> str:
    # VERSION first (bundle of the app): without Command Line Tools git opened a dialog
    try:
        version = (claude_speak.REPO / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        version = ""
    if version:
        return version
    rc, out, _ = claude_speak._run(["git", "-C", str(claude_speak.REPO), "describe",
                                    "--tags", "--always", "--dirty"],
                                   claude_speak.STOP_TIMEOUT)
    return out.strip() if rc == 0 and out.strip() else "unknown"


def _service(rc: int, out: str, error: str) -> tuple[str, bool]:
    """Output of speak.sh --status as text and whether it shows a problem."""
    try:
        status = json.loads(out)
    except ValueError:
        return f"speak.sh failed ({rc}): {error or 'no output'}", True
    if not isinstance(status, dict):
        return f"speak.sh --status delivered no JSON object: {out.strip()[:80]}", True
    state = status.get("state")
    if state == "off":
        return "Service off, starts with the first job", False
    if state == "error" or not status.get("ok"):
        return f"Service with error: {status.get('error') or state}", True
    text = f"Service {state}"
    if status.get("pause"):
        text += ", paused by hand (key-pause speaks on)"
    if status.get("version"):
        text += f", {status['version']}"
    if status.get("core"):
        # Clone and app share the service; which one started it decides what sounds
        text += f", from {status['core']}"
    # Without attenuation every breath sounds; a service before v0.3.0 (Stimmwerk v0.20.0)
    # does not know the field
    if status.get("breath") in ("missing", "error"):
        return f"{text}; breath is not attenuated ({status['breath']}, see the log)", True
    return text, False


def _core_audio_line(status) -> str | None:
    """Text if the service here or on another device reports a hanging Core Audio (field
    core_audio), otherwise None. Only the user can restart it; first with SIGTERM, because that
    was enough on 2026-12-24, on 2026-10-09 only -9 helped (both seen on Stimmwerk)."""
    state = status.get("core_audio") if isinstance(status, dict) else None
    if not isinstance(state, dict) or state.get("hung") is not True:
        return None
    since = state.get("since_ms")
    at = ""
    if isinstance(since, int):
        moment = time.localtime(since / 1000)
        today = time.strftime("%Y%m%d", moment) == time.strftime("%Y%m%d")
        at = f" since {time.strftime('%H:%M' if today else '%m/%d %H:%M', moment)} at the latest"
    return (f"Core Audio has not responded{at}, nothing plays on this device; replies for other "
            "devices go on. First check whether macOS is waiting for a permission. Otherwise "
            "sudo killall coreaudiod (cuts off running calls and recordings), and only if this "
            "message stays, sudo killall -9 coreaudiod")


def _output_check(status) -> tuple[str, bool, bool] | None:
    """Line Output in check from the status of the service here: (text, problem, notice), or
    None if there is nothing to report or the service does not know the field (before this
    version). A run without sound is a problem, a single job a notice."""
    if (core_audio := _core_audio_line(status)) is not None:
        return core_audio, True, False
    output = status.get("output") if isinstance(status, dict) else None
    if not isinstance(output, dict):
        return None
    restart = "speak.sh --quit restarts the service"
    stuck = status.get("standstill")
    if isinstance(stuck, dict):
        what = ("the running job makes no progress" if stuck.get("call") == "job"
                else "the audio output does not respond")
        return (f"Service at a standstill for {stuck.get('since_s')} s, {what}; it restarts "
                f"itself, otherwise: {restart}"), True, False
    if output.get("hung"):
        return (f"PortAudio hung at its restart, the service plays nothing here any more; "
                f"{restart}"), True, False
    n = output.get("failures_in_row")
    since = output.get("since_ms")
    at = (f" since {time.strftime('%H:%M', time.localtime(since / 1000))}"
          if isinstance(since, int) else "")
    message = f" ({output['message']})" if output.get("message") else ""
    if output.get("failing") and not n:
        # The audio output could not be loaded; the next local job tries it again
        return (f"Audio output failing{at}{message}; delivered jobs go on, the next job here "
                "tries it again"), True, False
    if output.get("failing"):
        return (f"Audio output failing{at}: {n} local jobs in a row without sound{message}; "
                f"delivered jobs go on, {restart}"), True, False
    if isinstance(n, int) and n > 0:
        return f"last job without sound{at}{message}", False, True
    recovered = status.get("recovered")
    if isinstance(recovered, dict) and isinstance(recovered.get("time_ms"), int):
        at = time.strftime("%m/%d %H:%M", time.localtime(recovered["time_ms"] / 1000))
        file = f", trace {recovered['trace']}" if recovered.get("trace") else ""
        return (f"Service hung on {at} and restarted itself{file}", False, True)
    restarts = output.get("restarts")
    if isinstance(restarts, int) and restarts > 0:
        return (f"Audio output ok, PortAudio restarts: {restarts} (see the log)",
                False, False)
    return None


def _duck_check() -> str:
    """Line Ducking in check, if the switch lies. Whether a watch runs, F_GETLK asks on its lock,
    without taking it: a watch that is just starting would otherwise end with exit 3."""
    if sys.platform != "darwin":
        return "ducking other sounds works only on macOS; duck off clears it away"
    level = f"other sounds while speaking at {claude_speak.duck_level_read()} %"
    try:
        module = claude_speak.duck_module()
        running, _ = module.lock_check(
            claude_speak.player_lock().with_name(module.WATCH_LOCK))
        soundsource = module.soundsource_running()
        rests = claude_speak._soundsource_rests(module) if soundsource else ""
        shortcuts = soundsource and not rests and module.Shortcuts().present()
    # Broad: a missing or broken duck.py should only change the line
    except Exception as e:
        return f"{level}, but duck.py is not loadable ({e})"
    if rests:
        return (f"{level}, but SoundSource runs: it plays out the voice itself too, so "
                f"voicemill does not duck while SoundSource runs. {rests}")
    if soundsource and not shortcuts:
        return (f"{level}, but SoundSource runs, and the shortcuts for it are missing: without "
                "them voicemill does not duck while SoundSource runs. duck shortcuts sets them "
                'up, in the app the entry "Set up shortcuts for SoundSource"')
    if running:
        return f"{level}; the Mac app ducks" + (" through SoundSource" if soundsource else "")
    return (f"{level}, but no watch runs: the ducking works only while the Mac app runs"
            + ("" if soundsource else " and has access to system audio"))


def _soundsource_check() -> str | None:
    """Line SoundSource in check, if sources are backed up there as ducked, also with the
    ducking switched off; otherwise None."""
    if sys.platform != "darwin":
        return None
    try:
        module = claude_speak.duck_module()
        dir = claude_speak.player_lock().parent
        running, _ = module.lock_check(dir / module.WATCH_LOCK)
        return module.backup_describe(dir, running)
    # Broad: a missing or broken duck.py shows the line Ducking already
    except Exception:
        return None


def _microphone_check(target: str, status: dict | None) -> tuple[str, bool, bool]:
    """Line Microphone in check, if the switch lies there: (text, problem, notice). If the
    service runs here, its status applies; otherwise microphone.py asks with the Python of the
    core."""
    if sys.platform != "darwin":
        return "The pause while the microphone is busy works only on macOS; `microphone off` " \
            "removes the switch", False, True
    python = claude_speak.core_python()
    if target or python is None:
        return ("Pause on, but it does not work here: this device has no service of its own",
                False, True)
    if isinstance(status, dict) and status.get("state") not in (None, "off"):
        microphone = status.get("microphone")
        if not isinstance(microphone, dict):
            return ("Pause on, the running service does not know it yet; speak.sh --quit "
                    "restarts it", False, True)
        if microphone.get("query") == "missing":
            return "Pause on, but microphone.py is missing in the core (see the log)", True, False
        if microphone.get("query") == "unknown":
            return ("Pause on, the query does not work here (macOS from 14.2), the service "
                    "speaks without a pause", False, True)
        busy = microphone.get("busy") or []
        if busy:
            since = microphone.get("since_s")
            duration = f" for {since} s" if isinstance(since, int) else ""
            return (f"Pause on, paused{duration}: in use by {', '.join(map(str, busy))}; "
                    f"{MICROPHONE_EXEMPT}", False, True)
        return "Pause on, microphone free", False, False
    ignore = claude_speak.config_read(claude_speak.config_path())[0].get(
        claude_speak.MICROPHONE_IGNORE, "")
    rc, out, error = claude_speak._run(
        [str(python), "-I", "-B", str(claude_speak.microphone_script()), "--json",
         f"--ignore={ignore}"], claude_speak.STOP_TIMEOUT)
    try:
        result = json.loads(out)
    except ValueError:
        return f"Pause on, microphone.py failed ({rc}): {error or 'no output'}", True, False
    if not isinstance(result, dict) or not result.get("available"):
        return ("Pause on, the query does not work here (macOS from 14.2), the service would "
                "speak without a pause", False, True)
    busy = result.get("busy") or []
    if busy:
        names = ", ".join(f"{p.get('display')} ({p.get('bundle') or p.get('name')})"
                          for p in busy if isinstance(p, dict))
        return f"Pause on, in use by {names}; {MICROPHONE_EXEMPT}", False, True
    return "Pause on, microphone free (service off)", False, False


def _headphones_check(status: dict | None) -> tuple[str, bool, bool]:
    """Line Headphones in check, if the switch lies there: (text, problem, notice)."""
    device = claude_speak.headphones_read()
    if not claude_speak.HEADPHONES_PY:
        return "on, but headphones.py is missing in the core; everything here stays silent", \
            True, False
    if (isinstance(status, dict) and status.get("state") not in (None, "off")
            and "headphones" not in status):
        return ("on, but the running service is older and speaks anyway; speak.sh --quit "
                "restarts it", False, True)
    if device is None:
        return ("on, the output device cannot be determined; everything here stays silent",
                False, True)
    if device.get("headphones") is not True:
        return (f"on, {device.get('name')} is not a pair of headphones; everything here stays "
                "silent. If it is one, headphones device-on helps", False, True)
    try:
        rerouted = claude_speak.duck_module().soundsource_running()
    # Broad: a missing or broken duck.py is already shown by the line Ducking
    except Exception:
        rerouted = False
    if rerouted:
        return (f"on, {device.get('name')}. SoundSource is running: if it routes voicemill to "
                "another device, the switch does not see that", False, True)
    return f"on, {device.get('name')}", False, False


def _let_finish_check(target: str, status: dict | None) -> str | None:
    """Notice Let finish in check or None. With the switch "on" only if the running service is
    older: it goes on interrupting, and nobody would see that otherwise. With the switch "off",
    what it does. Only a service that plays itself can pause: not on Windows, where it only
    delivers, and not with a device choice that never picks this device."""
    plays_here = not target and not claude_speak.WINDOWS and (
        not claude_speak.devices() or claude_speak.HERE in claude_speak.devices())
    if claude_speak.let_finish_on():
        running = isinstance(status, dict) and status.get("state") not in (None, "off")
        if plays_here and running and "let_finish" not in status:
            return ("on, but the running service is older and goes on interrupting answers; "
                    "speak.sh --quit restarts it")
        return None
    if not plays_here or claude_speak.core_python() is None:
        return "off, but it does not work here: no service of its own plays on this device"
    return ("off: questions and approvals of other sessions interrupt running answers; "
            "let-finish on stops that")


def check(as_json: bool = False) -> int:
    """Check the setup of this device and report line by line; exit 1 if something is missing.
    Reads no stdin and belongs to no hook event. With as_json one JSON line at the end
    instead of the lines (for the Mac app)."""
    problems = 0
    notices = 0
    lines: list[dict] = []

    def report(area: str, text: str, problem: bool = False, notice: bool = False) -> None:
        nonlocal problems, notices
        problems += problem
        notices += notice and not problem
        level = "error" if problem else "notice" if notice else "ok"
        lines.append({"area": area, "level": level, "text": text})
        if not as_json:
            lead = {"error": "ERROR: ", "notice": "Notice: ", "ok": ""}[level]
            print(f"{area:<9} {lead}{text}")

    path = claude_speak.settings_path()
    unreadable = False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as e:
        report("Hooks", f"{path} not readable: {e}", True)
        data = {}
        # Without a file nothing is registered, that is the ordinary first start
        unreadable = not isinstance(e, FileNotFoundError)
    environment, registered, prefixes = claude_speak.hooks_read(data)
    file, messages = claude_speak.config_read(claude_speak.config_path())
    if file or messages:
        report("File", f"{claude_speak.config_path()}: {len(file)} setting(s)")
    for message in messages:
        report("File", message, True)
    if data:
        for event, subcommand in claude_speak.HOOKS.items():
            found = registered.get(event, [])
            if subcommand in found:
                report("Hooks", f"{event}: {subcommand}")
            elif found:
                report("Hooks", f"{event} calls {', '.join(found)} instead of {subcommand}",
                       True)
            else:
                report("Hooks", f"{event} missing" +
                       ("" if event in HOOKS_REQUIRED else " (optional)"),
                       event in HOOKS_REQUIRED)
        lacking = [e for e in HOOKS_WAITING
                   if claude_speak.HOOKS[e] not in registered.get(e, [])]
        if 0 < len(lacking) < len(HOOKS_WAITING):
            # Say an older setup with Notification only: questions and approvals then sound only
            # after about 6 s and without the question
            report("Hooks", f"Announcement while waiting only partly registered, missing "
                   f"{', '.join(lacking)} (register --announce-waiting adds them)", notice=True)
        if (claude_speak.HOOKS["Stop"] in registered.get("Stop", [])
                and claude_speak.HOOKS["StopFailure"] not in registered.get("StopFailure", [])):
            # A setup from before the hook: without a notice nobody would see it
            report("Hooks", "Without StopFailure an abort by an error stays silent, say at the "
                   "usage limit (register adds it)", notice=True)
        for text, problem in _mismatches(environment, prefixes, file):
            report("Hooks", text, problem, notice=True)
        all_entries = claude_speak.entries(data)
        for e in all_entries:
            # A hook on a deleted Python or script fails with every input; with the guard of
            # register it ends quietly, but then it does not speak either
            missing = [p for p in (e.python, e.script)
                       if p and ("/" in p or "\\" in p)
                       and not claude_speak.path_in_hook(p).exists()]
            if missing:
                report("Hooks", f"{e.event} calls {', '.join(missing)}, which does not exist",
                       True)
        installations = sorted({str(claude_speak.path_in_hook(e.script)) for e in all_entries})
        if len(installations) > 1:
            report("Hooks", "several installations registered, every answer would speak twice: "
                   + ", ".join(installations) + " (register --switch cleans up)", True)
        else:
            for event in sorted({e.event for e in all_entries}):
                count = sum(1 for e in all_entries if e.event == event)
                if count > 1:
                    report("Hooks", f"{event} is registered {count} times and would run twice "
                           "(register cleans up)", True)
        original = sorted({h[0] for h in claude_speak._all_commands(data)
                           if ORIGINAL_SCRIPT in h[1]})
        if original and all_entries:
            report("Hooks", f"Stimmwerk is registered too ({', '.join(original)}); both read "
                   "both markers, every answer would speak twice. Unregister one", True)
    else:
        installations = []
    # As with the stop hook: Claude Code gives it its environment including env from
    # settings.json, the prefix before the command comes before both. The environment here
    # stands for that of Claude Code; main has already entered the settings file as defaults
    os.environ.update({**environment, **prefixes.get("Stop", {})})
    off = os.environ.get("SPEAK_OFF") == "1"
    for name in sorted(k for k in os.environ if claude_speak._ours(k)):
        if not (off and name == "SPEAK_OFF"):  # the notice follows for that
            report("Variable", f"{name}={os.environ[name]}")
    if off:
        report("Variable", "SPEAK_OFF=1: all hooks do nothing, meant for services without a user",
               notice=True)
    # An area of its own: the Mac app reads the tempo from the lines under Variable
    tempo = os.environ.get("SPEAK_TEMPO")
    if tempo is not None and not tempo_valid(tempo):
        report("Tempo", f"SPEAK_TEMPO={tempo!r} is not a number from {TEMPO_RANGE[0]} to "
               f"{TEMPO_RANGE[1]}, every answer fails", True)
    louder = os.environ.get("SPEAK_LOUDER")
    if louder is not None and not louder_valid(louder):
        report("Louder", f"SPEAK_LOUDER={louder!r} is not a number from {LOUDER_RANGE[0]} to "
               f"{LOUDER_RANGE[1]}, every answer fails", True)
    idle = os.environ.get("SPEAK_IDLE")
    if idle is not None and not claude_speak.idle_valid(idle):
        report("Idle", f"SPEAK_IDLE={idle!r} is not a number of seconds, "
               f"{claude_speak.IDLE_MAX} applies", True)
    duration = file.get(claude_speak.MUTE_DURATION, "").strip()
    if duration and claude_speak.duration_seconds(duration) is None:
        report("Mute", f"{claude_speak.MUTE_DURATION}={duration!r} is not a duration from one "
               "minute to 24 hours, mute applies without a deadline", True)
    for name, area, applies_to in (
            (claude_speak.MUTE_DURATION, "Mute", "not for the menu and key-mute either"),
            (claude_speak.MICROPHONE_IGNORE, "Microphone", "the service reads only the file")):
        elsewhere = (["env in settings.json"] if name in environment else []) + \
            [f"the prefix before the {e} hook" for e, p in prefixes.items() if name in p]
        if elsewhere:
            report(area, f"{name} in {', '.join(elsewhere)} does not apply, {applies_to}; it "
                   "belongs in the settings file", notice=True)
    for part in claude_speak.name_pairs(os.environ.get("SPEAK_NAMES", ""))[1]:
        report("Name", f"SPEAK_NAMES: {part} is not a folder=name pair", True)
    pairs, invalid = claude_speak.voice_pairs(os.environ.get("SPEAK_VOICES", ""))
    available = claude_speak.available_voices()
    default = os.environ.get("SPEAK_VOICE")
    # In remote mode only the computer that computes knows the voices, available is empty then
    if default and available and default not in available:
        report("Voice", f"SPEAK_VOICE: there is no {default} "
               f"({', '.join(sorted(available))}), every answer with it fails", True)
    for part in invalid:
        report("Voice", f"SPEAK_VOICES: {part} is not a pair project=voice", True)
    for name, voices in pairs.items():
        for voice in voices:
            if available and voice not in available:
                report("Voice", f"SPEAK_VOICES: there is no {voice} for {name} "
                       f"({', '.join(sorted(available))}), SPEAK_VOICE speaks instead of it",
                       True)

    if claude_speak.WINDOWS and link_state()[0] == "outdated":
        report("Command", f"{command_link()} is an older copy; register renews it", True)
    here = _version_here()
    report("Version", f"{here} ("
           f"{'this app' if claude_speak.in_bundle(claude_speak.REPO) else 'this clone'})")
    target = os.environ.get("SPEAK_REMOTE", "")
    status_here = None  # status of the service on this device, for Microphone and Let finish
    if target:
        rc, out, error = claude_speak._run(
            claude_speak.remote_command(target, ["--status"]), claude_speak.STOP_TIMEOUT)
        if rc == 255 or rc == 124:
            report("Compute", f"{target}: ssh does not answer ({error})", True)
        else:
            text, problem = _service(rc, out, error)
            # On the Mac VERSION first, as _version_here: if SPEAK_REMOTE_REPO points into
            # the bundle of the app, there is no git repo there
            rc_v, version, _ = claude_speak._run(
                ["ssh", *claude_speak.SSH_OPTIONS, target,
                 f"cat {claude_speak._remote_path('VERSION')} 2>/dev/null || "
                 f"git -C {claude_speak._remote_path('')} describe --tags --always --dirty"],
                claude_speak.STOP_TIMEOUT)
            version = version.strip() if rc_v == 0 and version.strip() else "unknown"
            mismatch = "" if version == here else f", unlike here ({here})"
            report("Compute", f"{target}: ssh ok, {version}{mismatch}, {text}", problem)
            try:
                core_audio = _core_audio_line(json.loads(out))
            except ValueError:
                core_audio = None  # already in the line above
            if core_audio is not None:
                # A notice: for this device it goes on computing
                report("Output", f"{target}: {core_audio}", notice=True)
    elif claude_speak.WINDOWS and claude_speak.core_python() is None:
        report("Compute", claude_speak.NO_COMPUTER_WINDOWS, True)
    else:
        rc, out, error = claude_speak._run(claude_speak.core_command(["--status"]),
                                           claude_speak.STOP_TIMEOUT)
        text, problem = _service(rc, out, error)
        report("Compute", f"{claude_speak.HERE}: {text}", problem)
        try:
            status_here = json.loads(out)
        except ValueError:
            pass
        output = _output_check(status_here)
        if output is not None:
            report("Output", *output)
        if claude_speak.WINDOWS:
            text, tempo_notice = _probe_windows()
            report("Tempo", text, notice=tempo_notice)

    # Only remote mode needs a player here; otherwise the service plays itself
    if target and (not claude_speak.devices()
                   or claude_speak.HERE in claude_speak.devices()):
        player = claude_speak.player_command()
        report("Player", f"{claude_speak.HERE}: "
               f"{player[0] if player else 'none found'}", not player)

    limit = (float(idle) if idle and claude_speak.idle_valid(idle)
             else claude_speak.IDLE_MAX)
    # A sleeping device is the normal case of the device choice, another one plays then.
    # It is an error only if none answers
    findings: list[tuple[str, bool, bool]] = []  # text, problem, ssh does not answer
    # A notice, not an error: whoever mutes for a meeting and forgets it should see it here
    # Only read: an expired file the readers clear away when playing, not check
    silent: list[tuple[str, float, int | None]] = []
    read = claude_speak.mute_read()
    if read is not None:
        silent.append((claude_speak.HERE, *read))
    for device in claude_speak.devices():
        if device == claude_speak.HERE:
            command = claude_speak._idle_command(claude_speak.HERE)
        else:
            command = ["ssh", *claude_speak.SSH_OPTIONS, device,
                       f'echo "idle $({claude_speak.IDLE})"; '
                       f'echo "player $({REMOTE_PLAYER_NAME})"; '
                       f"{REMOTE_MUTE_READ}"]
        rc, out, error = claude_speak._run(command, claude_speak.DETECT_TIMEOUT)
        if device != claude_speak.HERE and rc in (124, 255):
            findings.append((f"{device}: ssh does not answer ({error})", True, True))
            continue
        values = dict(line.split(" ", 1) for line in out.splitlines() if " " in line)
        line = next((z for z in out.splitlines() if z.startswith(claude_speak.MUTE)), None)
        if device != claude_speak.HERE and line is not None:
            # "mute START DEADLINE" (REMOTE_MUTE_READ); every part may be missing
            times = line[len(claude_speak.MUTE):].split()[:2]
            since = float(times[0]) if times and times[0].isdigit() else 0.0
            silent.append((device, since, claude_speak._mute_deadline("\n".join(times))))
        seconds = (values.get("idle", "") if device != claude_speak.HERE else out).strip()
        parts = []
        problem = False
        if seconds.isdigit():
            parts.append(f"Idle {seconds} s" +
                         (f", over {limit:g} s: it would not speak there" if int(seconds) > limit
                          else ""))
        else:
            parts.append("no idle time (neither ioreg nor GNOME)")
            problem = True
        if device != claude_speak.HERE:
            name = values.get("player", "").strip()
            parts.append(f"Player {name}" if name
                         else "no player (paplay, ffmpeg, ffplay, voicemill.app)")
            problem = problem or not name
        findings.append((f"{device}: {', '.join(parts)}", problem, False))
    none_reached = all(silent_one for _, _, silent_one in findings)
    for text, problem, silent_one in findings:
        report("Device", text, problem and (none_reached or not silent_one), notice=silent_one)
    for device, since, deadline in silent:
        if deadline is None:
            text = f"{device}{_since(since)}, /speak unmute lifts it"
        elif deadline > time.time():
            text = (f"{device}{_since(since)} {claude_speak._until_text(deadline)}, "
                    "/speak unmute lifts it earlier")
        else:
            # A device with an older version does not know the deadline; a new reader clears the
            # file away only when it is to play there
            text = (f"{device}: deadline at {time.strftime('%H:%M', time.localtime(deadline))} "
                    "over, the file still lies there; an older version there stays muted, /speak "
                    "unmute clears it away")
        report("Mute", text, notice=True)
    # Muted projects lie on the device that computes; in remote mode projects shows them
    if not os.environ.get("SPEAK_REMOTE"):
        try:
            for deadline, name in sorted(claude_speak.muted_projects_read(strict=True).values()):
                report("Mute", f"Project {name} {claude_speak._until_text(deadline)}, "
                       "questions come through; project-unmute lifts it earlier", notice=True)
        except OSError as e:
            report("Mute", f"{claude_speak.MUTED_PROJECTS} not readable ({e}); "
                   "no project is muted",
                   problem=True)
        try:
            solo_until, solo = claude_speak.solo_read(strict=True)
            if solo_until is not None:
                report("Mute", f"Solo {claude_speak._until_text(solo_until)}: "
                       f"{', '.join(sorted(solo.values(), key=str.casefold))}; other projects "
                       "stay silent entirely, project-solo-off --all ends it", notice=True)
        except OSError as e:
            report("Mute", f"{claude_speak.SOLO_PROJECTS} not readable ({e}); solo does not apply",
                   problem=True)
    # At 0 % nothing plays, and unlike mute that shows no symbol in the menu bar
    volume = claude_speak.volume_read()
    if volume < 100:
        report("Volume", f"the voice plays here at {volume} %"
               + (", so silent" if volume == 0 else "")
               + "; volume 100 or the slider of the app lifts that", notice=True)
    if claude_speak.microphone_on():
        text, problem, notice = _microphone_check(target, status_here)
        report("Microphone", text, problem, notice)
    if claude_speak.headphones_only_on():
        text, problem, notice = _headphones_check(status_here)
        report("Headphones", text, problem, notice)
    let_finish = _let_finish_check(target, status_here)
    if let_finish is not None:
        report("Let finish", let_finish, notice=True)
    if claude_speak.duck_on():
        report("Ducking", _duck_check(), notice=True)
    if claude_speak.marker_show_on():
        if claude_speak.HOOKS["MessageDisplay"] in registered.get("MessageDisplay", []):
            report("Marker", "speech marker in apps as a quote line (marker off switches it off)")
        else:
            report("Marker", "show the speech marker in apps is on, but the hook MessageDisplay "
                   "is missing (register --display)", notice=True)
    soundsource = _soundsource_check()
    if soundsource:
        report("SoundSource", soundsource, notice=True)

    if as_json:
        # hooks_core: the hook scripts that settings.json calls. For sample, mute, replay and
        # history the app calls this installation, not necessarily its own. null with an
        # unreadable file: which ones are registered is then unknown, not "none"
        print(json.dumps({"ok": not problems, "problems": problems, "notices": notices,
                          "core": str(claude_speak.SCRIPT), "version": here,
                          "hooks_core": None if unreadable else installations,
                          "lines": lines}, ensure_ascii=False))
        return 1 if problems else 0
    suffix = f" ({notices} notice{'s' if notices > 1 else ''})" if notices else ""
    print(f"Result: {'all present' if not problems else f'{problems} problem(s)'}{suffix}")
    return 1 if problems else 0


# --- register, unregister, set -----------------------------------------------------------

def hook_python() -> Path:
    """Python for the hooks: that of the core (.venv in the clone, in the bundle the one next to
    the core), else the one this command runs with (say python3 on a device without MLX)."""
    return claude_speak.core_python() or Path(sys.executable)


def _in_hook(path: Path) -> str:
    """Path for the hook command, quoted for the shell. On Windows with / instead of \\: Git Bash
    understands both, and only this way entry_parse recognizes the script by SCRIPT_SUFFIX."""
    return shlex.quote(path.as_posix() if claude_speak.WINDOWS else str(path))


def _call() -> str:
    """Python, options and script of this installation, quoted for the shell."""
    options = " -s -B" if claude_speak.in_bundle(claude_speak.REPO) else ""
    return f"{_in_hook(hook_python())}{options} {_in_hook(claude_speak.SCRIPT)}"


def _guard_text() -> str:
    """The guard before every hook command: if Python or script are missing, say after deleting
    the app or moving the clone, the hook ends quietly. Otherwise Python would end with exit 2,
    and Claude Code would discard every input at UserPromptSubmit."""
    return (f"[ -x {_in_hook(hook_python())} ] && "
            f"[ -f {_in_hook(claude_speak.SCRIPT)} ] || exit 0; ")


def hook_command(subcommand: str, prefix: str = "") -> str:
    """Hook command of this installation, with the guard in front."""
    lead = f"{prefix} " if prefix else ""
    return f"{_guard_text()}{lead}{_call()} {subcommand}"


def with_guard(e: claude_speak.Entry) -> str | None:
    """Command of an own entry with the guard in front, for the Python and script it already
    calls; the rest stays text as it was. None if it has it already or none is possible (exec
    form without a shell). Two forms from earlier versions are replaced: with only [ -x PYTHON ]
    the hook ended with exit 2 if the script is missing, and [ -x python3 ] without a path checks a
    file in the directory of the project, so the hook always ended quietly."""
    words = claude_speak._words(e.command)
    n = claude_speak._guard(words)
    guard = [text for text, _, _ in words[:n]]
    without_path = (guard[1:2] == ["-x"]
                    and claude_speak.PYTHON_NAME.fullmatch(claude_speak._word(guard[2])))
    if e.exec_form or ("-f" in guard and not without_path):
        return None
    # Python and script as raw text, as the call writes them: quoted anew, a ~ or $HOME would
    # stay unexpanded, the guard would always fire, and the hook would end quietly every time
    raw: dict[str, str] = {}
    for text, _, _ in words[n:]:
        for name, value in (("python", e.python), ("script", e.script)):
            if value and name not in raw and claude_speak._word(text) == value:
                raw[name] = text
    checks = []
    if claude_speak.PYTHON_NAME.fullmatch(e.python):
        # Without a path the search path applies. If more than assignments or one to PATH stands
        # before the call, it can be another one there than in the guard; that one then checks only
        # the script
        before = e.command[e.begin:e.call[0]].strip()
        if before == e.prefix and not re.search(r"(?<!\w)PATH=", before):
            checks.append(f'[ -x "$(command -v {e.python})" ]')
    elif "python" in raw:
        checks.append(f"[ -x {raw['python']} ]")
    checks.append(f"[ -f {raw.get('script', shlex.quote(e.script))} ]")
    return " && ".join(checks) + " || exit 0; " + e.command[e.begin:]


def with_subcommand(e: claude_speak.Entry) -> claude_speak.Entry | None:
    """The entry with the subcommand its event needs (HOOKS); None if it has another one and holds
    more than the call or stands in the exec form. main() passes over "Stop" instead of "stop"
    quietly: the hook would run every time without doing anything."""
    right = claude_speak.HOOKS[e.event]
    if e.subcommand == right:
        return e
    if not e.simple or e.exec_form:
        return None
    return claude_speak.entry_parse(e.event, e.group, e.hook,
                                    f"{e.command[:e.call[1]]} {right}")


def switched(e: claude_speak.Entry) -> str:
    """Command of an entry switched to this installation: guard, Python and script are
    replaced, everything else stays text as it was (env, cd x &&, the prefix, the subcommand)."""
    return _guard_text() + e.command[e.begin:e.call[0]] + _call() + e.command[e.call[1]:]


def command_link() -> Path:
    """Location of the command /speak, next to settings.json."""
    return claude_speak.settings_path().parent / "commands" / "speak.md"


def check_value(raw: bytes | None, *plan: str) -> str:
    """Short check value over the content read and everything that decides the plan (command,
    options, state of the link). Between plan and apply it must not change: otherwise someone
    (say Claude Code itself) has written the file in the meantime, or something other than
    shown would be applied."""
    value = hashlib.sha256(b"empty" if raw is None else b"file\0" + raw)
    for part in plan:
        value.update(b"\0" + part.encode("utf-8"))
    return value.hexdigest()[:16]


class SettingsChanged(Exception):
    """settings.json is no longer the version read."""


def settings_write(data: dict, raw_old: bytes | None) -> Path | None:
    """Replace settings.json atomically, before that a backup of the old version; its path. Of
    the backups the last BACKUPS stay. SettingsChanged if raw_old no longer stands in the file:
    Claude Code writes it too and does not know SETUP_LOCK."""
    path = claude_speak.settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if raw_old is not None:
        # Never overwrite an earlier backup: register and unregister in the same second would
        # otherwise take the same name, and the backup of the original file would be gone.
        # Permissions 600, because env often holds tokens
        stamp = f"{path.name}.voicemill-{time.strftime('%Y%m%d-%H%M%S')}"
        backup, number = path.with_name(stamp), 1
        while backup.exists():
            number += 1
            backup = path.with_name(f"{stamp}-{number}")
        with os.fdopen(os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                       "wb") as f:
            f.write(raw_old)

    def unchanged() -> None:
        try:
            now = path.read_bytes()
        except FileNotFoundError:
            now = None
        if now != raw_old:
            raise SettingsChanged

    try:
        claude_speak._replace(
            path, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
            unchanged)
    except BaseException:
        if backup is not None:
            backup.unlink(missing_ok=True)  # nothing replaced, so nothing to back up either
        raise
    old = sorted(path.parent.glob(f"{path.name}.voicemill-*"),
                 key=lambda p: (p.stat().st_mtime_ns, p.name))
    for gone in old[:-BACKUPS]:
        gone.unlink(missing_ok=True)
    return backup


def link_state() -> tuple[str, str]:
    """State of the link commands/speak.md: (present | missing | foreign | file | outdated,
    target). On Windows the command is a copy, not a link: only an administrator or developer
    mode may create a symlink there. A copy equal to COMMAND is present, another one with the
    section TURN_ON an older copy (outdated)."""
    link = command_link()
    if link.is_symlink():
        target = Path(os.readlink(link))
        target = target if target.is_absolute() else link.parent / target
        try:
            own = target.resolve() == claude_speak.COMMAND.resolve()
        except OSError:
            own = False
        return ("present" if own else "foreign"), str(target)
    if link.exists():
        if claude_speak.WINDOWS:
            try:
                content = link.read_bytes()
                if content == claude_speak.COMMAND.read_bytes():
                    return "present", str(claude_speak.COMMAND)
                if claude_speak.TURN_ON.encode("utf-8") in content:
                    return "outdated", str(link)
            except OSError:
                pass
        return "file", str(link)
    return "missing", ""


def plan_register(data: dict, events: list[str],
                  switch: bool) -> tuple[dict, list[dict], list[str]]:
    """New settings.json, the steps per event and conflicts, without writing anything."""
    new = json.loads(json.dumps(data))
    had_hooks = "hooks" in new
    hooks = new.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        return new, [], ["hooks in settings.json is not an object"]
    steps: list[dict] = []
    conflicts: list[str] = []
    touched: set[tuple[str, int]] = set()
    # The right subcommand first: of several entries the first one stays
    available = sorted(claude_speak.entries(new),
                       key=lambda e: e.subcommand != claude_speak.HOOKS.get(e.event))
    # A new StopFailure entry speaks like Stop and needs its variables in front (remote mode,
    # device choice); otherwise it would play locally, and check would report the mismatch
    stop_prefix = next((e.prefix for e in available if e.event == "Stop"), "")
    for event in events:
        here = [e for e in available if e.event == event]
        own = [e for e in here if e.own]
        foreign = [e for e in here if not e.own]
        if foreign and not switch:
            conflicts.append(f"{event} already calls {foreign[0].script} (other "
                             "installation); --switch switches it to this one")
            continue
        # Two entries would mean: every answer twice. One stays or is switched, the others
        # are dropped
        first = (own + foreign)[0] if here else None
        corrected = with_subcommand(first) if first else None
        if first and not corrected:
            conflicts.append(f"{event}: {first.command} calls \"{first.subcommand}\" instead of "
                             f"\"{claude_speak.HOOKS[event]}\"; change it by hand")
            continue
        if own:
            # An own entry without the guard (registered by hand or before v0.3.0) gets it
            command = with_guard(corrected) or corrected.command
            if command == first.command:
                action = "present"
            else:
                action = "guarded" if corrected is first else "corrected"
                hooks[event][first.group]["hooks"][first.hook]["command"] = command
            steps.append({"event": event, "action": action, "command": command})
            surplus = own[1:] + foreign
        elif foreign:
            if first.exec_form:
                conflicts.append(f"{event}: {first.command} stands there as command with args; "
                                 "switch it by hand")
            else:
                hook = hooks[event][first.group]["hooks"][first.hook]
                hook["command"] = switched(corrected)
                steps.append({"event": event, "action": "switched",
                              "command": hook["command"]})
            surplus = foreign[1:]
        else:
            surplus = []
        for e in surplus:
            _remove(new, e, steps, conflicts, touched)
        if not here:
            prefix = stop_prefix if event == "StopFailure" else ""
            hook = {"type": "command", **HOOK_FIELDS[event],
                    "command": hook_command(claude_speak.HOOKS[event], prefix)}
            group = {"hooks": [hook]}
            if event in MATCHER:
                group = {"matcher": MATCHER[event], **group}
            items = hooks.setdefault(event, [])
            if not isinstance(items, list):
                conflicts.append(f"hooks.{event} in settings.json is not a list")
                continue
            items.append(group)
            steps.append({"event": event, "action": "new", "command": hook["command"]})
    _empty_remove(new, touched)
    if not had_hooks and new.get("hooks") == {}:
        del new["hooks"]
    return new, steps, conflicts


def _remove(data: dict, e: claude_speak.Entry, steps: list[dict], conflicts: list[str],
            touched: set[tuple[str, int]]) -> None:
    """Mark an entry for removal (None); not a compound one, it contains foreign
    commands."""
    if not e.simple:
        conflicts.append(f"{e.event}: {e.command} contains more than the call of this "
                         "script; change it by hand")
        return
    data["hooks"][e.event][e.group]["hooks"][e.hook] = None
    touched.add((e.event, e.group))
    steps.append({"event": e.event, "action": "removed", "command": e.command})


def plan_unregister(data: dict) -> tuple[dict, list[dict], list[str]]:
    """settings.json without the entries of this installation, the steps and conflicts; other
    entries stay."""
    new = json.loads(json.dumps(data))
    steps: list[dict] = []
    conflicts: list[str] = []
    touched: set[tuple[str, int]] = set()
    for e in claude_speak.entries(new):
        if e.own:
            _remove(new, e, steps, conflicts, touched)
    _empty_remove(new, touched)
    return new, steps, conflicts


def _empty_remove(data: dict, touched: set[tuple[str, int]]) -> None:
    """Take out removed hooks (None); groups, events and hooks only if they became empty
    through it. What the user already had empty stays."""
    if not touched:
        return
    hooks = data["hooks"]
    for event in sorted({e for e, _ in touched}):
        groups = hooks[event]
        empty = set()
        for g in {g for e, g in touched if e == event}:
            groups[g]["hooks"] = [h for h in groups[g]["hooks"] if h is not None]
            if not groups[g]["hooks"]:
                empty.add(g)
        hooks[event] = [group for g, group in enumerate(groups) if g not in empty]
        if not hooks[event]:
            del hooks[event]
    if not hooks:
        del data["hooks"]


def _output(result: dict, as_json: bool, command: str) -> None:
    if as_json:
        print(json.dumps(result, ensure_ascii=False))
        return
    for step in result.get("steps", []):
        print(f"{step['event']:<17} {step['action']}: {step['command']}")
    link = result.get("link")
    if link:
        print(f"{'Command':<17} {link['action']}: {command_link()}"
              + (f" -> {link['target']}" if link.get("target") else ""))
    for conflict in result.get("conflicts", []):
        print(f"CONFLICT: {conflict}")
    written = result.get("written", [])
    if written:
        backup = result.get("backup")
        print(f"Written: {', '.join(written)}"
              + (f" (backup: {backup})" if backup else ""))
    if result.get("error"):
        print(f"ERROR: {result['error']}")
    elif result.get("conflicts"):
        print("Nothing written: resolve the conflicts first.")
    elif result.get("applied"):
        if result["settings"] in written:
            print("Running sessions of Claude Code usually take over changed hooks at once; "
                  "otherwise start a new session.")
    elif result.get("change"):
        print(f"Only shown. To apply: claude_speak.py {command} --apply "
              f"{result['check_value']}")
    elif not result.get("change"):
        print("Nothing to do.")


def setup(command: str, arguments: list[str]) -> int:
    """register and unregister: show, with --apply write. Exit 0 shown or written, 1 conflict
    or error, 2 wrong call."""
    parser = argparse.ArgumentParser(prog=f"claude_speak.py {command}")
    if command == "register":
        parser.add_argument("--always-on", action="store_true",
                            help="SessionStart hook: every session starts in conversation mode")
        parser.add_argument("--announce-waiting", action="store_true",
                            help="hooks Notification, PreToolUse and PermissionRequest: notice "
                            "when Claude asks or waits for an approval")
        parser.add_argument("--display", action="store_true",
                            help="hook MessageDisplay: speak interim sentences before longer work "
                            "and be able to show the speech marker in apps like T3 Code (switch: "
                            "marker on)")
        parser.add_argument("--switch", action="store_true",
                            help="switch entries of another installation to this one")
    parser.add_argument("--apply", nargs="?", const="", default=None, metavar="CHECK_VALUE",
                        help="write; with a check value only if settings.json is still the same")
    parser.add_argument("--json", action="store_true", help="result as JSON")
    args = parser.parse_args(arguments)
    if args.apply is None:
        return _setup(command, args)
    try:
        lock = _alone(SETUP_LOCK)
    except OSError as e:
        _output({"settings": str(claude_speak.settings_path()), "applied": False,
                 "error": f"Nothing changed: {e}"}, args.json, command)
        return 1
    with lock:
        return _setup(command, args)


def _setup(command: str, args: argparse.Namespace) -> int:
    """Plan from the state of now, show it or write it; exit codes as setup."""
    result: dict = {"settings": str(claude_speak.settings_path()), "applied": False}
    try:
        data, raw = claude_speak.settings_read()
    except (OSError, UnicodeDecodeError, ValueError) as e:
        result["error"] = f"{claude_speak.settings_path()} not readable, nothing changed: {e}"
        _output(result, args.json, command)
        return 1
    state, target = link_state()
    options = sorted(k for k, v in vars(args).items() if v is True and k != "json")
    result["check_value"] = check_value(raw, command, *options, state, target)
    conflicts: list[str] = []
    if command == "register":
        events = list(HOOKS_BASE)
        if args.always_on:
            events.append("SessionStart")
        if args.announce_waiting:
            events += HOOKS_WAITING
        if args.display:
            events += HOOKS_DISPLAY
        new, steps, conflicts = plan_register(data, events, args.switch)
        if claude_speak.in_bundle(claude_speak.REPO) and (
                "/AppTranslocation/" in str(claude_speak.SCRIPT)
                or str(claude_speak.SCRIPT).startswith("/Volumes/")):
            # From the DMG or the transit folder of Gatekeeper: the path disappears after
            # ejecting or a restart, the hooks would then end quietly
            conflicts.append(f"voicemill runs from {claude_speak.REPO.parents[2]}, which does "
                             "not stay; first drag the app into the Applications folder")
        if state == "missing":
            link = {"action": "new", "target": str(claude_speak.COMMAND)}
        elif state == "outdated":
            link = {"action": "renewed", "target": str(claude_speak.COMMAND)}
        elif state == "present":
            link = {"action": "present", "target": target}
        elif state == "foreign" and args.switch and Path(target).name == "speak.md":
            link = {"action": "switched", "target": str(claude_speak.COMMAND)}
        else:
            link = {"action": "kept", "target": target}
            conflicts.append(f"{command_link()} points to {target}" if state == "foreign" else
                             f"{command_link()} is a file of its own, not a link to this "
                             "installation")
    else:
        new, steps, conflicts = plan_unregister(data)
        link = ({"action": "removed", "target": target} if state in ("present", "outdated")
                else {"action": "kept", "target": target} if state != "missing" else None)
    result.update(steps=steps, conflicts=conflicts)
    if link:
        result["link"] = link
    settings_new = new != data
    link_new = bool(link) and link["action"] in ("new", "switched", "renewed", "removed")
    result["change"] = settings_new or link_new

    if args.apply is None or conflicts or not result["change"]:
        _output(result, args.json, command)
        return 1 if conflicts else 0
    if args.apply and args.apply != result["check_value"]:
        result["error"] = PLAN_OUTDATED
        _output(result, args.json, command)
        return 1
    result["written"] = []
    try:
        # The link first: if it fails, settings.json is still untouched
        if link_new:
            target_link = command_link()
            if link["action"] in ("switched", "removed"):
                target_link.unlink()
            if link["action"] in ("new", "switched", "renewed") and claude_speak.WINDOWS:
                claude_speak._replace(target_link, claude_speak.COMMAND.read_bytes())
            elif link["action"] in ("new", "switched"):
                target_link.parent.mkdir(parents=True, exist_ok=True)
                target_link.symlink_to(claude_speak.COMMAND)
            result["written"].append(str(target_link))
        if settings_new:
            backup = settings_write(new, raw)
            result["backup"] = str(backup) if backup else None
            result["written"].append(result["settings"])
    except (OSError, SettingsChanged) as e:
        result["error"] = (PLAN_OUTDATED if isinstance(e, SettingsChanged)
                           else f"Writing failed: {e}")
        _output(result, args.json, command)
        return 1
    result["applied"] = True
    _output(result, args.json, command)
    return 0


def config_set(arguments: list[str]) -> int:
    """Set a line NAME=VALUE in the settings file, without VALUE remove it; other lines and
    comments stay. Reports when settings.json overrides the value, and under effective the value
    the Stop hook runs with afterwards (None: not set); the Mac app sets its check mark from it.
    Rejects a voice that does not exist, an invalid tempo, SPEAK_LOUDER or SPEAK_IDLE and a mute
    duration that duration_seconds does not understand. What stands in FILE_ONLY applies only from
    the file, for it effective reports the value there. Exit 0 written, 1 error, 2 wrong call."""
    parser = argparse.ArgumentParser(prog="claude_speak.py set")
    parser.add_argument("assignment", metavar="NAME=VALUE")
    parser.add_argument("--json", action="store_true", help="result as JSON")
    args = parser.parse_args(arguments)
    name, equals, value = args.assignment.partition("=")
    path = claude_speak.config_path()
    result: dict = {"file": str(path), "name": name, "value": value}

    def end(rc: int, error: str = "") -> int:
        if error:
            result["error"] = error
        if args.json:
            print(json.dumps(result, ensure_ascii=False))
        elif error:
            print(f"ERROR: {error}", file=sys.stderr)
        else:
            print(f"{path}: {name}={value}" if value else f"{path}: {name} removed")
            for source in result.get("overridden", []):
                print(f"Notice: {source} overrides the file")
        return rc

    if not equals or name not in claude_speak.CONFIG_NAMES:
        return end(2, f"{name or args.assignment} is not a setting "
                      f"({', '.join(claude_speak.CONFIG_NAMES)})")
    # splitlines also splits at \r, \x85 and U+2028; on reading the line would otherwise fall
    # into two
    if "\0" in value or (value and value.splitlines() != [value]):
        return end(1, f"{name}: value with a line break or null character")
    if name == "SPEAK_VOICE" and value and claude_speak.available_voices() \
            and value not in claude_speak.available_voices():
        return end(1, f"There is no voice {value} "
                      f"({', '.join(sorted(claude_speak.available_voices()))})")
    if name == "SPEAK_TEMPO" and value and not tempo_valid(value):
        return end(1, f"Tempo {value} is not a number from {TEMPO_RANGE[0]} to "
                      f"{TEMPO_RANGE[1]}")
    if name == "SPEAK_LOUDER" and value and not louder_valid(value):
        return end(1, f"Louder {value} is not a number from {LOUDER_RANGE[0]} to "
                      f"{LOUDER_RANGE[1]}")
    if name == "SPEAK_IDLE" and value and not claude_speak.idle_valid(value):
        return end(1, f"Idle {value} is not a number of seconds, say 7200 for two hours")
    if (name == claude_speak.MUTE_DURATION and value
            and claude_speak.duration_seconds(value) is None):
        return end(1, f"I do not understand the duration {value} (say 30m, 2h, 1h30), or it is "
                      "not between one minute and 24 hours")
    try:
        lock = _alone(SET_LOCK)
    except OSError as e:
        return end(1, f"{path} not changed: {e}")
    with lock:
        try:
            old = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
        except (OSError, UnicodeDecodeError) as e:
            return end(1, f"{path} not readable: {e}")
        lines, position = [], None
        for line in old.splitlines():
            if line.strip().partition("=")[0].strip() == name:
                position = len(lines) if position is None else position
                continue
            lines.append(line)
        if value:
            new_line = f"{name}={shlex.quote(value)}"
            lines.insert(len(lines) if position is None else position, new_line)
        try:
            claude_speak._replace(
                path, ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8"))
        except OSError as e:
            return end(1, f"{path} not writable: {e}")
    try:
        data, _ = claude_speak.settings_read()
    except (OSError, UnicodeDecodeError, ValueError):
        data = {}
    environment, _, prefixes = claude_speak.hooks_read(data)
    if name in FILE_ONLY:
        # Applies only from the file (mute_default, the service); env and prefix override nothing
        result["overridden"] = []
        result["effective"] = claude_speak.config_read(path)[0].get(name)
        return end(0)
    overridden = (["env in settings.json"] if name in environment else []) + \
        [f"the prefix before the {e} hook" for e, p in prefixes.items() if name in p]
    result["overridden"] = overridden
    # The file read fresh, as the next hook reads it
    result["effective"] = effective_value(name, claude_speak.config_read(path)[0], environment,
                                          prefixes)
    return end(0)


def _probe_windows() -> tuple[str, bool]:
    """On Windows: factor that setup.sh measured on this card (qwen_gguf.py probe), and whether
    it is too small for the conversation mode. Thresholds as there."""
    file = Path.home() / ".cache" / "voicemill" / "qwen-gguf-probe.json"
    try:
        probe = json.loads(file.read_text(encoding="utf-8"))
        factor = float(probe["factor"])
    except (OSError, ValueError, KeyError, TypeError):
        return "no measurement of the card; setup.sh measures it", True
    text = (f"{factor:.2f} seconds of sound per second of computing on "
            f"{probe.get('device', '?')} (measured {probe.get('time', '?')})")
    if factor < WINDOWS_FLUENT:
        return f"{text}; pauses between the sentences in conversation", True
    return text, False
