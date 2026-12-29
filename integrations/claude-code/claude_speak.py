"""
claude_speak.py - Claude Code hooks for spoken answers via the speech service

Connects Claude Code with the speech service of this repo (speak.sh). Speaks only what
Claude marks for speaking explicitly, not the whole answer: tables, code and paths cannot
be read aloud. Claude writes the marker in conversation mode (/speak, see speak.md next to
this file) as an HTML comment at the end of the answer:

    <!-- speak: Spoken version of the answer in full sentences. -->

Only a marker outside a code block that begins a line or ends the answer counts
(marker_find); a marker in backticks or in the middle of the text is an example.

Usage (as a hook, input is the hook JSON on stdin; setup: README.md next to this file):
    .venv/bin/python integrations/claude-code/claude_speak.py stop     speak the marker
    .venv/bin/python integrations/claude-code/claude_speak.py prompt   detect the stop word
    .venv/bin/python integrations/claude-code/claude_speak.py start    mode from the start
    .venv/bin/python integrations/claude-code/claude_speak.py notification  notice while waiting
    .venv/bin/python integrations/claude-code/claude_speak.py question  announce a question
    .venv/bin/python integrations/claude-code/claude_speak.py approval  announce an approval
    .venv/bin/python integrations/claude-code/claude_speak.py abort     abort by an error
    .venv/bin/python integrations/claude-code/claude_speak.py display   show the marker in apps
    .venv/bin/python integrations/claude-code/claude_speak.py check [--json]  check
    .venv/bin/python integrations/claude-code/claude_speak.py register [--always-on]
        [--announce-waiting] [--display] [--switch] [--apply [CHECK_VALUE]] [--json]
        register the hooks
    .venv/bin/python integrations/claude-code/claude_speak.py unregister
        [--apply [CHECK_VALUE]] [--json]                                   unregister the hooks
    .venv/bin/python integrations/claude-code/claude_speak.py set NAME=VALUE [--json]
    python3 integrations/claude-code/claude_speak.py key-stop  end what is playing here
    python3 integrations/claude-code/claude_speak.py key-pause  pause or speak on, only where the
        service itself plays; exit 1 if nothing sounds or waits
    python3 integrations/claude-code/claude_speak.py replay    the last answer here once more
    python3 integrations/claude-code/claude_speak.py replay N | --id ID   from the history
    python3 integrations/claude-code/claude_speak.py replay --full [N | --id ID]
        the whole answer from the history, prepared for listening (audible)
    python3 integrations/claude-code/claude_speak.py history [--json [--count N]] | --delete
    python3 integrations/claude-code/claude_speak.py missed [--json]   plays per session the last
        answer if it stayed silent because nobody was there or the device was muted; with --json
        only the list; exit 1 if it does not work right now
    python3 integrations/claude-code/claude_speak.py key-mute  mute or unmute all devices
        (muted with SPEAK_MUTE_DURATION if the settings file sets it)
    python3 integrations/claude-code/claude_speak.py key-mute DURATION   mute all devices
        with this deadline (30m, 2h, until 17:30), even if they are muted already; exit 2 if
        DURATION is not a duration
    python3 integrations/claude-code/claude_speak.py projects [--json]   projects of the last
        24 hours and muted projects, in remote mode from the computer that computes
    python3 integrations/claude-code/claude_speak.py project-mute NAME DURATION   project muted
        with a deadline (30m, 2h, until 17:30); exit 2 if DURATION is not a duration
    python3 integrations/claude-code/claude_speak.py project-unmute NAME | --all
    python3 integrations/claude-code/claude_speak.py project-solo NAME [DURATION]   project into
        the solo list; without DURATION the running deadline applies, if solo is off the default
        deadline; exit 2 if DURATION is not a duration
    python3 integrations/claude-code/claude_speak.py project-solo-off NAME | --all
    python3 integrations/claude-code/claude_speak.py volume [PERCENT] [--json]
        read or set the volume of this device, 0 to 100
    python3 integrations/claude-code/claude_speak.py microphone [on|off] [--json]
        pause while another program uses the microphone, macOS only; exit 1 if that does not
        work here
    python3 integrations/claude-code/claude_speak.py let-finish [on|off] [--json]
        let answers finish before a question or approval of another session sounds; off: it
        interrupts after the running sentence
    python3 integrations/claude-code/claude_speak.py stock [on|off|clear|redo-last]
        [--json]   stock of fixed announcements in the service here: switch it, delete all or
        the last recording; the service computes deleted ones anew the next time
    python3 integrations/claude-code/claude_speak.py duck [on|off|watch|shortcuts]
        [--json]   other sounds quieter while voicemill sounds here, macOS only and only with
        the Mac app; shortcuts sets up the shortcuts for SoundSource if that path does not rest
    python3 integrations/claude-code/claude_speak.py duck-level [PERCENT] [--json]
        how loud other sounds stay meanwhile, 0 to 100 (default 50)
    python3 integrations/claude-code/claude_speak.py marker [on|off] [--json]
        show the speech marker as a quote line in apps that embed Claude Code (T3 Code); needs
        register --display
    python3 integrations/claude-code/claude_speak.py file TEXT file without .venv, sound over ssh

What the hooks do, when they stay silent and how remote mode and device choice work
together is in README.md next to this file; here only what is needed to read the code:

- A file under XDG_RUNTIME_DIR (else ~/.cache) records the mode per session (on, off,
  file). The prompt hook writes it on /speak, the SessionStart hook at the first start of
  the session, after a fork from the transcript. Without the file the transcript counts.
- Stop in mode on without a speech marker speaks FALLBACK and writes a line to
  playback.log, unless the session only pauses (paused).
- Notification speaks, before its sentence, the marker that Claude wrote before a question
  (open_marker); what a hook has spoken is recorded per session under spoken/ until the
  prompt hook sees a new input.
- question (PreToolUse for AskUserQuestion and ExitPlanMode) and approval (PermissionRequest)
  announce a question and an approval at once, with the question and options or the purpose and
  description, never with the command or path. approval leaves out question and plan, which it
  gets too; after that Notification stays silent at permission_prompt (announced/,
  ANNOUNCE_WINDOW). With a fixed sentence the job goes with --priority to the own service
  (render), never over --deliver.
- Stop, question, approval and abort pass --supersede with the start of the hook
  (SUPERSEDE_EVENTS): the service then ends older questions and approvals of the same session
  that are still sounding or waiting, because the session has moved on. Notification does
  not, and never over --deliver. The approval of a subagent carries --subagent and stays when
  the main thread moves on.
- question and approval also name the transcript and the ID of their call to the service
  (--until-result): it ends the announcement as soon as the result stands there, for a question
  right after the answer, for an approval with the end of the command. An approval carries no ID,
  the hook searches for its call (result_of_approval). If it is not in the transcript yet after
  APPROVAL_WAIT, the announcement already sounds, and the hook supplies the ID later through a
  file (--id-from, id_supply).
- abort (StopFailure, comes instead of Stop at an error of the API) speaks a fixed sentence
  per field error, at the subscription limit with the time from which it continues; the error
  text itself never. A limit or an account error sounds once for all sessions, another error
  once per session (aborted/, ABORT_WINDOW); a new input releases the session again.
- Text that looks like credentials (secret_suspected) no hook speaks: a marker is dropped, an
  announcement becomes the fixed sentence.
- Stop and prompt hook pass the session_id as --source, a stop hits the own session. A
  stop word without own output hits what is playing right now (output_stop).
- With SPEAK_REMOTE or SPEAK_DEVICES the playback runs in a background process (play), so
  that the stop hook returns at once. Locks: playback.lock here for the sessions of this
  device, player.lock on the device that plays (REMOTE_PLAYER).
- check is not a hook but a command for the terminal: it reads the hook entries from
  ~/.claude/settings.json and reports per device what is missing (exit 1).
- register and unregister change settings.json (under CLAUDE_CONFIG_DIR, else ~/.claude) and the
  link commands/speak.md next to it. Without --apply they only show what would change, with a
  check value over file, options and link; --apply with this check value writes only if
  everything is still as it was. Registered are the Python and the script this command runs
  with, behind a guard that lets the hook end quietly if Python or script are missing (say after
  deleting the app); own entries without it get it afterwards (action "guarded"), and a wrong
  subcommand is replaced ("corrected"). Entries of other installations only --switch changes;
  other hooks, prefixes and fields stay. If a command that calls more than this script has to go
  or read differently, it stays untouched and is a conflict. Before writing a backup is made; a
  symlink settings.json stays a symlink. Two calls run one after the other (SETUP_LOCK), and if Claude
  Code writes in between, the call aborts.
- set writes a line into the settings file and reports when settings.json overrides the
  value, with --json also the value that applies to the Stop hook (effective). It rejects a
  voice that does not exist, a tempo outside TEMPO_RANGE and a mute duration that
  duration_seconds does not understand.
- The SessionStart and the prompt hook prestart the service in mode on or file
  (speak.sh --prestart) if it runs here and is not started yet: the model loads while
  Claude writes.
- key-stop and replay are for keyboard shortcuts on the device that plays: they act on
  player.lock and LAST_PCM next to it, where the service runs also on its own playback.
- The Stop and Notification hooks write the text of every speech marker into the history
  (HISTORY_DIR) before a device is chosen; fixed sentences not, except the fallback sentence of
  the Stop hook and a sentence that stays silent because of solo. The Stop hook adds the whole
  answer (field reply), except in the turn of /speak full. If the answer stays silent, the
  entry notes that. replay N and replay --id render an entry anew, through the device choice
  like an answer, with --full the whole answer (audible); history lists and deletes. The Mac
  app shows it in the menu.
- key-pause (menu of the app) pauses the service of this device and lets it speak on
  (speech_service.py, pause by hand). For that answers carry their ID in the history along
  (--history-id): if they expire in the pause, the service notes them as missed.
- missed (menu of the app, /speak missed) starts a background process that plays the missed
  answers one after another (missed_list) and waits for each. Stop, "Shh" and mute write a mark
  (MISSED_STOP) that ends it entirely. What played to the end loses the note silent. What other
  computers have missed stands only in their history.
- /speak full goes to Claude (speak.md, "With full") and does not change the mode; the
  prompt hook catches it where nobody heard the answer (full_block).
- /speak mute and /speak unmute (or key-mute) create or delete the file MUTE next to
  player.lock on this device, on the devices of the device choice and on the Mac that
  computes. Where it lies, nothing plays (LOCK_PY, REMOTE_PLAYER, play, speak_out, plus
  the service itself, speech_service.py); the mode of the sessions stays as it was.
  /speak mute DURATION (30m, 2h, until 17:30; mute_duration) writes a deadline into the second
  line, without a duration SPEAK_MUTE_DURATION applies. key-mute DURATION writes the deadline
  the same way, without toggling; the menu "Mute for" of the app calls it. Once it is over, the
  file no longer counts, and whoever reads it and wants to play clears it away (muted_since,
  LOCK_PY). A process that deletes it at the deadline does not exist: an older version on a
  device stays muted until a new reader plays there or /speak unmute reaches it.
- A project muted for a while (/speak mute project DURATION, project-mute, menu "Projects" of
  the app) is a line in MUTED_PROJECTS on the device that computes. Only finished answers stay
  silent: the stop branch sets the mark PROJECT_VARIABLE with the project, over ssh as env in
  front of speak.sh. It is checked in the stop branch (without SPEAK_REMOTE), in
  speech_service.py before the start of the service (MUTED_PROJECT_RC, play notes it in the
  history) and in the service when it takes a waiting job. What already plays when the switch
  is set plays to the end.
- Solo (/speak solo [DURATION], project-solo, menu "Projects" of the app) is the file
  SOLO_PROJECTS on the device that computes: until the deadline only the projects in it speak.
  From every other project everything stays silent, including questions, approvals and aborts.
  For this speak_out gives every announcement the mark ORIGIN_VARIABLE, over ssh as env in
  front. It is checked at the same three places as with the muted project, after it (muted
  wins); speech_service.py then ends with SOLO_RC. An announcement that stayed silent goes into
  the history with its whole text, a fixed sentence too (SILENT_SOLO). Without a project a job
  always plays.
- volume (slider of the Mac app) creates the file VOLUME next to player.lock on this device
  only. The service that plays itself (speech_service.py) and the holder of the lock (LOCK_PY)
  make it quieter, both while playing; what is recorded or delivered stays unchanged.
- microphone on (menu of the app) creates the file MICROPHONE next to player.lock on this
  device only. While it lies there, the service here pauses when another program uses the
  microphone (speech_service.py, _microphone_watch, through microphone.py), and it holds
  player.lock meanwhile, so that no other computer plays here. A device without its own
  service does not pause.
- let-finish off (menu of the app) creates the file LET_FINISH_OFF next to player.lock on this
  device only. Without it a running answer finishes before a job with --priority sounds; while it
  lies there, the service here pauses the answer of another session after the running sentence
  (speech_service.py, _priority_waiting). A device without its own service never interrupts.
- headphones on (menu of the app) creates the file HEADPHONES_ONLY next to player.lock on this
  device only, on macOS only. While it lies there, something sounds here only if the sound lands
  on headphones (tools/headphones.py), no question either. The service checks it before it plays
  itself; for sound that another computer delivers, and for "Replay", the holder of the lock
  (LOCK_PY) checks it and binds the player to the device. What stayed silent counts as missed
  (SILENT_HEADPHONES). If the device cannot be determined, it stays silent. headphones device-on
  confirms the present output device as headphones. An older version on a computer that delivers
  here does not know the switch and plays anyway.
- duck on (menu of the app) creates the file DUCK next to player.lock on this device only,
  duck-level (slider of the app) the level next to it. The app starts duck watch
  (tools/duck.py), which watches player.lock without taking the lock. While something sounds
  here, the app takes the sound of all other programs with a process tap of Core Audio. While
  SoundSource runs, the watch ducks through two shortcuts for SoundSource, but only with live
  activities for Shortcuts switched off (soundsource_ducks() in duck.py), otherwise the ducking
  rests; what is ducked there and backed up in duck.soundsource, the watch or duck off restores.
  Without the app, on Linux and on Windows nothing ducks.
- marker on (menu of the app) creates the file MARKER_SHOW next to player.lock, on the device
  where Claude Code runs. The hook MessageDisplay (display, register --display) then turns the
  last marker into the line "> 🔊 …", but only when a message comes at once (index 0 and
  final). That is how Claude Code delivers it through the Agent SDK to apps like T3 Code, which
  otherwise make HTML comments invisible. In the terminal every line comes on its own, there
  the marker stays raw.
- An interim sentence before longer work stands in a marker of its own, "<!-- interim: … -->"
  (INTERIM_MARKER). The hook display sees it before the first tool runs and starts a process of
  its own for it (subcommand interim, internal); marker on and off change nothing about that.
  For the Stop hook it is not a speech marker. While it does not sound yet, the sentence is
  dropped as soon as the session has moved on or it is older than INTERIM_MAX: in the service
  through --interim, on the way to other devices in play (interim_outdated).
- On Windows (WINDOWS) without LOCK_PY: playback is always in the background process with
  ffplay, whether the sound comes from remote mode or from the service here (after setup.sh,
  Vulkan card; it only delivers, core_command). The background process locks with msvcrt,
  names itself in _playing_path, and a stop ends it with taskkill. ssh runs there over named
  pipes (_popen), the command is a copy instead of a link (link_state). "Replay" without an
  argument does not exist there, the history does.

Settings via environment variables or per device in ~/.config/voicemill/speak.conf
(XDG_CONFIG_HOME, one line NAME=VALUE per variable, except SPEAK_OFF); the environment
comes before the file (config_apply):
    SPEAK_VOICE      voice from voices/ or the private folder (own_voices_dir; default:
                     colleague, a matter-of-fact conversational tone)
    SPEAK_VOICES     a voice per project, pairs project=voice separated by spaces
                     ("voicemill=lecturer notes=narrator"); project is the directory name as
                     in the announcement, without a pair SPEAK_VOICE applies (project_voice);
                     several voices with commas ("notes=narrator,lecturer"): the first one
                     speaks, a marker such as <!-- speak lecturer: … --> chooses one of the
                     others
    SPEAK_ANNOUNCE   0: no "From <Project>." when the session changes (default: announcement on)
    SPEAK_TEMPO      speaking tempo 0.5 to 2.0 (default: 1.0, only then the service streams);
                     the menu of the app offers a choice from it (Identity.tempoValues)
    SPEAK_LOUDER     gain in dB, 0 to 15 (default: 8). The voices are at about
                     -21 LUFS; 8 dB with limiter bring them to about -14 LUFS, as loud as
                     music on streaming services, so that they stay audible next to it.
    SPEAK_INTERRUPT  1: every new input aborts the running output (up to Stimmwerk v0.6.1
                     the behavior without a setting)
    SPEAK_INTERIM    0: no interim sentences before longer work (interim)
    SPEAK_OFF        1: all hooks do nothing, for services that start Claude without a user
                     (bots, scheduled runs) and load the user's settings while doing so.
                     No mode from the start, no sound, no stop word; the input goes
                     to Claude unchanged
    SPEAK_REMOTE       ssh target of the computer that computes (speak.sh --deliver): a Mac
                       with Apple Silicon or Linux with an NVIDIA card; the sound plays here
    SPEAK_REMOTE_REPO  location of this repo there (default: the same path under ~ as here)
    SPEAK_PLAYER       player command that plays 16-bit PCM (24 kHz, mono) from stdin
                       (default: the first one from PLAYER)
    SPEAK_DEVICES      ssh targets or "here", separated by spaces; the sound plays on the
                       one used last, one with input at most 10 s ago applies immediately.
                       The stop word reads the variable from the stop hook in settings.json if
                       the prompt hook does not have it
    SPEAK_IDLE         seconds; if every device is unused for longer, the answer stays
                       silent (default: 1800)
    SPEECH_SERVICE_IDLE  seconds without a job after which the speech service on this device
                       ends (default: 1200, at least 60); the service reads it itself
    SPEAK_OUTPUT       output device of the speech service on this device, name or number as
                       in sounddevice (default: the default device); the service reads it itself
    SPEAK_MUTE_DURATION  deadline for a mute without a duration, also over key-mute without
                       DURATION and the menu entry "Mute" (30m, 2h, 1h30; default: none). Applies
                       only from the settings file: the app calls key-mute without the
                       environment of Claude Code
    SPEAK_MICROPHONE_IGNORE  bundle IDs or program names that do not count with microphone
                       on, separated by spaces (com.rogueamoeba.arkaudiod never counts). The
                       service reads it itself and only from the settings file

Hooks run outside a Bash sandbox; only there are Metal and audio available.
Errors go to stderr and never abort the session (exit 0). Standard library only.
"""

# A hook entry with the system Python (3.9 on macOS) would otherwise fail already while
# loading at "str | None"; the script itself needs only the standard library
from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import itertools
import json
import logging
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import IO

# On Windows this device plays what another computer delivers over ssh (SPEAK_REMOTE) or the
# service here after setup.sh. The hook entries are commands for Git Bash, Python from
# python.org
WINDOWS = sys.platform == "win32"
if WINDOWS:
    import msvcrt
else:
    import fcntl

# Start of this process for the measuring points of the chain (Stopwatch), as early as possible:
# wall clock and time.monotonic in ms
_STARTED = (time.time_ns() // 1_000_000, time.monotonic_ns() // 1_000_000)

REPO = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).resolve()
# Socket of the speech service, as DEFAULT_SOCKET in speech_service.py (for the prestart); on
# Linux not under XDG_RUNTIME_DIR, reason there
SERVICE_SOCKET = (Path.home() / "Library" / "Caches" if sys.platform == "darwin"
                  else Path.home() / ".cache") / "voicemill" / "speech_service.sock"
# SessionStart: the section of speak.md that /speak without an argument loads, without the
# confirmation; this way speak.md stays the only source of the rules
COMMAND = Path(__file__).resolve().parent / "speak.md"
TURN_ON = "## Otherwise: turn the mode on"
CONFIRM = "Confirm turning it on"
START_MARKER = "Conversation mode is on in this session from the start"
PREAMBLE = (START_MARKER + " (SessionStart hook of voicemill), without confirmation. "
            "/speak off turns it off, /speak file switches to audio files. "
            "Until then:\n\n")
# After compaction in file mode: the section "With file" instead of the rules for sound.
# Without START_MARKER, otherwise mode() would read the context in the transcript as "on"
FILE_SECTION = "## With `file`"
FILE_CONFIRM = "Confirm with exactly this answer"
# The section refers to the rules "Brief", "Natural" and "When it is up to you"
# further down; they come along
BRIEF = "### Brief"
ALSO_APPLIES = "### What else applies"
PREAMBLE_FILE = ("The conversation mode of this session is set to file (/speak file, recorded "
                 "by the hook of voicemill), without confirmation. /speak switches to sound, "
                 "/speak off turns it off. Until then:\n\n")
# The prompt hook gets the input as it was typed (hook docs, UserPromptSubmit).
# $speak is the form for Codex: its interface takes every input with / as a command of its own
# and rejects /speak, $speak it passes on unchanged (Codex 0.172.0, 2026-12-02)
SPEAK_INPUT = re.compile(r"\s*[/$]speak(?:\s+(.*))?\Z", re.DOTALL)
# /speak mute and unmute: mute switch for all sessions, the prompt hook handles them
SWITCHES = ("mute", "unmute")
# /speak mute DURATION (mute_duration): the words the parser knows. The port to voicemill
# swaps this table, the rules stay
MUTE_FOR = "for"
MUTE_UNTIL = "until"
MUTE_TOMORROW = "tomorrow"
MUTE_OCLOCK = ("o'clock", "h")
MUTE_ONE = "an"
MUTE_HALF_HOUR = ("half an hour", "a half hour", "half hour")
MUTE_MINUTES = ("m", "min", "mins", "minute", "minutes")
MUTE_HOURS = ("h", "hr", "hrs", "hour", "hours")
MUTE_DURATION_LIMITS = (60, 24 * 3600)  # seconds; longer is forgotten, there is mute for that
MUTE_NOTICE_MAX = 40  # characters of a duration not understood that the message repeats
# Default deadline for a mute without a duration, also for key-mute without DURATION from menu
# and keyboard shortcut. Applies only from the settings file: the app calls key-mute without
# the environment of Claude Code
MUTE_DURATION = "SPEAK_MUTE_DURATION"
# Exceptions of the pause while the microphone is busy; the service reads them itself and only
# from the file, as MICROPHONE_IGNORE in speech_service.py
MICROPHONE_IGNORE = "SPEAK_MICROPHONE_IGNORE"
# Seconds; the next write there clears away older files under mode/ and spoken/
MODE_KEEP = 30 * 24 * 3600
# Notification: one fixed sentence per type. idle_prompt is missing on purpose: it comes about
# 60 s after every answer that the stop hook has just spoken
NOTICES = {
    "permission_prompt": "Claude is waiting for your approval.",
    "elicitation_dialog": "Claude is waiting for your input.",
    "elicitation_url_dialog": "Claude is waiting for your input.",
}
# A question from Claude arrives in interfaces based on the Agent SDK as permission_prompt with
# "Claude needs your permission to use AskUserQuestion" (measured on 2026-11-27 in T3 Code)
QUESTION = "Claude has a question for you."
# Question and approval at once: PreToolUse for AskUserQuestion and ExitPlanMode (question),
# PermissionRequest for every approval (approval). Measured on 2026-12-02 in T3 Code and in the
# terminal: PreToolUse comes at once, PermissionRequest for a question 60 to 130 ms after it,
# Notification after about 6 s. approval therefore leaves out QUESTION_TOOLS, and Notification
# stays silent if one of the two announcements sounded within ANNOUNCE_WINDOW before
QUESTION_MATCHER = "AskUserQuestion|ExitPlanMode"
QUESTION_TOOLS = ("AskUserQuestion", "ExitPlanMode")
PLAN = "Claude would like to have the plan approved."
ORDINALS = ("First", "Second", "Third", "Fourth")
MORE_QUESTIONS = {1: "There is one more question in the window.",
                  2: "There are two more questions in the window.",
                  3: "There are three more questions in the window."}
RECOMMENDED = re.compile(r"\s*\((?:Recommended|Empfohlen)\)", re.IGNORECASE)
# Marks for single and multiple choice at the end of the question; "You can choose several" says it
CHOICE_MARK = re.compile(r"\s*\((?:SC|MC)\)\s*$")
# Characters of the question up to which it sounds whole. Questions sounded from 2026-12-08 to
# 2026-12-18 with a median of 29 s and held 40 % of the waiting time in the queue (measured on
# Stimmwerk); a longer question only names its topic from the field header (QUESTION_TOPIC)
QUESTION_WHOLE_MAX = 120
QUESTION_TOPIC = "Claude asks about"
QUESTION_MAX = 400  # characters; nobody hears a longer announcement to the end, it is in the window
APPROVAL_REASON_MAX = 150  # characters of the description an approval announcement speaks along
APPROVAL = "Claude is waiting for your approval"
# What the approval is for, per tool; the command or path itself the hook never speaks
APPROVAL_PURPOSE = {
    "Bash": "for a command", "PowerShell": "for a command",
    "Edit": "for a change to a file", "MultiEdit": "for a change to a file",
    "Write": "to write a file", "NotebookEdit": "for a change to a notebook",
    "WebFetch": "to fetch a web page", "WebSearch": "for a web search",
}
APPROVAL_MCP = "for a tool of an MCP server"
ANNOUNCE_WINDOW = 120  # seconds in which an announcement of question or approval counts
# Abort by an error (abort, StopFailure instead of Stop): one fixed sentence per field error,
# with what to do. Measured on 2026-12-02 with Claude Code 2.1.334 against a rebuilt server:
# StopFailure comes in the mode of the Agent SDK and with -p, Stop and Notification do not;
# 429 gives rate_limit, 529 server_error, 400 unknown, error_details was missing every time
ABORT_SENTENCES = {
    "rate_limit": "Claude stopped at the usage limit. When it continues is in the window.",
    "server_error": "Claude stopped because of an error of the API. Write on, and Claude "
                    "tries again.",
    "max_output_tokens": "Claude's answer got too long and broke off. Write on, and Claude "
                         "continues.",
}
ABORT_ACCOUNT = ("authentication_failed", "oauth_org_not_allowed", "account_on_hold",
                 "billing_error", "cloud_credential_error")
ABORT_ACCOUNT_SENTENCE = ("Claude stopped, there is a problem with the login or the account. "
                          "The details are in the window.")
ABORT_OTHER = "Claude stopped with an error. The details are in the window."
# Subscription limit as it stands in last_assistant_message and in the transcript (125 real
# limits at the StopFailure hook, 2026-12-02 to 2026-12-15, measured on Stimmwerk): "You've hit
# your 5-hour limit · resets 11:40pm (Europe/Berlin)", the weekly limit with a date: "You've hit
# your weekly limit · resets Dec 18 at 2pm (Europe/Berlin)". If it does not match, the sentence
# from ABORT_SENTENCES applies
LIMIT_TEXT = re.compile(r"hit your (5-hour|weekly) limit\s*\W\s*resets "
                        r"(?:([a-z]{3})[a-z]*\.? (\d{1,2}),? at )?"
                        r"(\d{1,2})(?::(\d{2}))?\s*([ap]m)\b", re.IGNORECASE)
LIMIT_NAME = {"5-hour": "The five-hour limit", "weekly": "The weekly limit"}
MONTHS = {"jan": "January", "feb": "February", "mar": "March", "apr": "April", "may": "May",
          "jun": "June", "jul": "July", "aug": "August", "sep": "September", "oct": "October",
          "nov": "November", "dec": "December"}
NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
                "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
                "seventeen", "eighteen", "nineteen")
TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty"}
# StopFailure comes several times: for internal helper requests with the session_id of the
# session (issue anthropics/claude-code#91419), and a limit hits all sessions within minutes.
# One announcement per key in this window; limit and account errors count for the whole account
ABORT_WINDOW = 600  # seconds
# Seconds question and approval wait until the tool call is in the transcript: on 2026-12-02 the
# marker before it was not yet on disk when PreToolUse was called
TRANSCRIPT_WAIT = 3.0
# An approval waits for less time and supplies the ID of its call later (id_supply): Claude Code
# writes an answer into the transcript only when it is complete, its first calls already ask by
# then. From 2026-12-22 to 2026-12-24 the full deadline ran out 128 times, the call came in the
# median a good 5 s after the start of the hook. Not 0: in 90 of 316 approvals the command was
# already finished after one second (all measured on Stimmwerk)
APPROVAL_WAIT = 1.0
# An approval from a subagent is never in transcript_path but in its own transcript under
# <session>/subagents/agent-*.jsonl: on 2026-12-07 156 of 163 spoken approvals were like that
# (measured on Stimmwerk), and each waited the full TRANSCRIPT_WAIT seconds. approval therefore
# also searches the latest transcripts of subagents and stops waiting as soon as the call is
# there (at most CALL_WAIT_ON if it is an earlier identical one); a marker of the main thread
# then no longer gets added by waiting
SUBAGENTS_CHECK = 5  # latest transcripts of subagents, set, not measured
SUBAGENT_WINDOW = 256 * 1024  # bytes from the end; the call is the latest entry there
# Credentials in a speech marker or in tool_input: a marker with a hit the hook drops entirely
# and speaks the fallback sentence; blacking out would sound like an error. Keywords count only
# with a value that contains a digit, so that "Token: expired" passes
SECRET = re.compile("|".join((
    r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}",  # OpenAI, Anthropic (sk-ant-…)
    r"\b[spr]k_(?:live|test)_[A-Za-z0-9]{16,}", r"\bAIza[0-9A-Za-z_-]{35}",  # Stripe, Google
    r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}", r"\bgithub_pat_[A-Za-z0-9_]{20,}",
    r"\bglpat-[A-Za-z0-9_-]{16,}", r"\bxox[abprs]-[A-Za-z0-9-]{10,}", r"\bAKIA[0-9A-Z]{16}\b",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"\bBearer\s+[A-Za-z0-9._~+/=-]{16,}",
    r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}",  # JWT
    # Without \b in front: DB_PASSWORD=, clientSecret=, userpassword:. The quotation mark stands
    # between name and colon in JSON
    r"(?i:(?:api[_-]?key|access[_-]?key|token|secret(?:[_-]?key)?|passw(?:or)?d|passwort|kennwort)"
    r"[\"']?\s*[:=]\s*[\"']?(?=[^\s\"']*\d)[^\s\"']{8,})",
    r"\b[0-9a-fA-F]{32,}\b",
)))
# Long string like Base64: counts only with upper and lower case letters and digits at once
LONG_STRING = re.compile(r"[A-Za-z0-9+/_-]{40,}=*")
SUSPECT_MARKER = "Speech marker with suspected credentials dropped"
# Before a question or an approval the answer with its marker is often already in the text, but
# the turn only ends afterwards. The notification hook therefore speaks it before its sentence
# (open_marker) and records what it spoke, so that the stop hook does not repeat it. The end of
# the transcript is read; an answer with its tool calls since the last input fits into it
TURN_WINDOW = 2 * 1024 * 1024  # bytes
SPOKEN_NOTICE = "notice"
SPOKEN_STOP = "stop"
# Stop in conversation mode without a speech marker; otherwise it would stay open whether
# Claude is still working
FALLBACK = "Done, the answer is in the text."
# How a /speak call stands in the transcript (format read on 2026-11-27, Claude Code 2.1.332)
SPEAK_COMMAND = "<command-name>/speak</command-name>"
COMMAND_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.DOTALL)
# Time in every line: playback.log collects messages of several background processes
LOG_FORMAT = "%(asctime)s claude_speak: %(message)s"
LOG_TIME = "%Y-%m-%d %H:%M:%S"
# playback.log grew without a limit by about 1.3 MB per week (measured on Stimmwerk). From
# LOG_LIMIT bytes on it becomes .1 before writing, the older ones move up, more than LOG_KEEP
# are dropped (log_rotate); the same values as for speech_service.log in the service
LOG_LIMIT = 2 * 1024 * 1024
LOG_KEEP = 3
# "sprechen" is the marker of Stimmwerk, the German original. Whoever works on its code with
# these hooks reads it there everywhere, and Claude then often adopts it (measured in the
# opposite direction on 2026-11-29: 20 of 52).
# No "<!--" in the content: a mentioned marker without an end would otherwise swallow the text
# up to the end of the real one. Which marker counts, marker_find decides. In front of the colon
# a voice may stand ("<!-- speak lecturer: … -->"), it applies only if SPEAK_VOICES allows it to
# the project (project_voice)
MARKER = re.compile(r"<!--\s*(?:speak|sprechen)(?:[ \t]+(?P<voice>[\w.-]+))?\s*:"
                    r"(?P<content>(?:(?!<!--).)*?)-->", re.DOTALL | re.IGNORECASE)
# Interim sentence before longer work, "<!-- interim: … -->", built like MARKER. A word of its
# own: that way no hook takes it for the marker at the end of the answer, and MARKER never hits
# it. It is spoken from the hook display (interim_launch), not from the Stop hook
INTERIM_MARKER = re.compile(MARKER.pattern.replace("speak|sprechen", "interim"), MARKER.flags)
# Older than this an interim sentence no longer starts to sound, say behind the long answer of
# another session: it says what Claude is about to do. Set, not measured; as in the service
# (speech_service.py), a test keeps both equal
INTERIM_MAX = 20  # seconds from the start of the hook
INTERIM_OFF = "SPEAK_INTERIM"  # 0: no interim sentences
INTERIM_SECTION = "### Interim"  # heading in speak.md, last part of the rules
# Fence of a code block as in CommonMark (``` or ~~~), only indented at will, so that a block in
# a list counts too; with backticks without a backtick in the info line
FENCE = re.compile(r"[ \t]*(`{3,}|~{3,})(.*)", re.DOTALL)
# This many spaces may stand before a marker at the start of a line; more is code in Markdown
MARKER_INDENT = 3
VOICE = "colleague"
TEMPO = "1.0"  # only at 1.0 the service streams (speech_service.py, BlockStream)
# As in speech_service.py; a test keeps both equal. Outside it the service rejects every job
TEMPO_RANGE = (0.5, 2.0)
LOUDER = "8"
LOUDER_RANGE = (0, 15)  # dB, as MAX_LOUDER in the service
TIMEOUT = 30  # seconds; speak.sh returns after accepting the job
# Remote mode: the prompt hook has 10 s; ssh must not use them up when the Mac sleeps
# ServerAlive: if a device falls asleep in the middle of playback, ssh gives up after about
# 15 s. Otherwise it would wait without end and hold the lock, and every later answer of this
# device would stay silent
SSH_OPTIONS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=4",
               "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3"]
STOP_TIMEOUT = 8
KEY_SOURCE = "keyboard-shortcut"  # never speaks, see key_stop
# Upper limit of a playback, in case something hangs after all: base time for queue and
# model start, plus plenty of time per character (the voice speaks about 15 characters per
# second)
LIMIT_BASE = 120
LIMIT_PER_CHAR = 0.25
RUN_ON = 10  # seconds the compute part still gets after the end of the player
WAIT_TICK = 1.0  # seconds between two looks at a pause (_here_await)
# An input that consists only of one of these words ends the output of the session.
# "Stop" is missing on purpose: with it one often stops Claude itself, say in T3 Code during
# a running answer, and the word should reach Claude then
STOP_WORDS = {"shh", "shush", "hush", "quiet"}
# Format of speak.sh --deliver
PLAYER = [
    ["paplay", "--raw", "--rate=24000", "--channels=1", "--format=s16le"],
    ["pw-play", "--raw", "--rate", "24000", "--channels", "1", "--format", "s16", "-"],
    ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-r", "24000", "-c", "1"],
    # macOS only: ffmpeg directly via AudioToolbox. ffplay drops the start of a stream there
    # that arrives only bit by bit (measured on 2026-11-27: the first words were missing)
    ["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "-",
     "-f", "audiotoolbox", "-"],
    ["ffplay", "-nodisp", "-nostats", "-autoexit", "-loglevel", "error",
     "-f", "s16le", "-ar", "24000", "-ch_layout", "mono", "-"],
]
MACOS_ONLY = "audiotoolbox"
# Player via sounddevice with the Python of the core, after the others: on a Mac without
# Homebrew, say with the app only, there is neither ffmpeg nor ffplay. Blocking write, no
# callback. Without a semicolon and without a single quote, because PLAYER_CHOICE passes it in
# single quotes to sh and REMOTE_PLAYER_NAME reads up to the next semicolon
SD_PLAYER_PY = (
    "import os, sys\n"
    "import sounddevice as sd\n"
    # Only with headphones (LOCK_PY): if the output changed since the check, it stays silent
    "target = os.environ.get(\"VOICEMILL_DEVICE\")\n"
    "if target and sd.query_devices(kind=\"output\")[\"name\"] != target:\n"
    "    sys.exit(78)\n"
    "rest = b\"\"\n"
    "with sd.RawOutputStream(samplerate=24000, channels=1, dtype=\"int16\") as stream:\n"
    "    while part := sys.stdin.buffer.read(4800):\n"
    "        part = rest + part\n"
    "        whole = len(part) // 2 * 2\n"
    "        rest = part[whole:]\n"
    "        stream.write(part[:whole])\n")
# Python of the app at its default location, for a device that plays over ssh
APP_PYTHON = "/Applications/voicemill.app/Contents/Resources/python/bin/python3"
NO_COMPUTER_WINDOWS = ("On Windows voicemill computes itself only after ./setup.sh (Vulkan "
                       "graphics card needed); without it set SPEAK_REMOTE to a Mac with Apple "
                       "Silicon or Linux with an NVIDIA card "
                       "(integrations/claude-code/README.md, \"On Windows\")")
# On Windows: from this factor of the probe of setup.sh the conversation mode speaks without
# pauses (like FACTOR_FLUENT in tools/qwen_gguf.py)
WINDOWS_FLUENT = 1.3
# Device choice: "here" is this device, everything else an ssh target
HERE = "here"
IDLE_MAX = 1800
DETECT_TIMEOUT = 6
# A device that was used at most this many seconds ago applies immediately, without waiting
# for the others (choose_device). Set, not measured: from 2026-12-08 to 2026-12-18 (measured on
# Stimmwerk) two devices were never used within 60 s in 1954 choices, the data do not separate
# 10 from 120. -1 turns it off, then the choice waits for all as before
IDLE_IMMEDIATE = 10
DETECT_TICK = 0.01  # seconds between two looks at the running queries
# Seconds since the last input, as a shell command for the device itself. Over ssh the
# session bus address is missing; with systemd sessions it lies under /run/user/<uid>/bus
IDLE = (
    "if command -v ioreg >/dev/null 2>&1; then "
    "ioreg -c IOHIDSystem | awk '/HIDIdleTime/ {print int($NF/1000000000); exit}'; "
    'else DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/$(id -u)/bus}" '
    "gdbus call --session --dest org.gnome.Mutter.IdleMonitor "
    "--object-path /org/gnome/Mutter/IdleMonitor/Core "
    "--method org.gnome.Mutter.IdleMonitor.GetIdletime | awk '{print int($2/1000)}'; fi")
# The same on Windows, only for this device: milliseconds since the last input from
# GetLastInputInfo. Both counters wrap after 49 days, the mask keeps the difference right
IDLE_WIN_PY = (
    "import ctypes\n"
    "class Info(ctypes.Structure):\n"
    "    _fields_ = [('size', ctypes.c_uint), ('moment', ctypes.c_uint)]\n"
    "info = Info(ctypes.sizeof(Info), 0)\n"
    "ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))\n"
    "now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF\n"
    "print(((now - info.moment) & 0xFFFFFFFF) // 1000)\n")
# Player on another device; over ssh Homebrew is missing from PATH
REMOTE_BIN = ":/opt/homebrew/bin:/usr/local/bin"
REMOTE_PATH = f'PATH="$PATH{REMOTE_BIN}"; '
# File mode without MLX (file): age limit of the files as FILE_AGE in the service
FILE_AGE = 7 * 24 * 3600  # seconds
# History: every speech marker as text, written before the device choice, so that it also
# lists what stayed silent (muted, no device in use, played on another device). replay --id
# renders anew; the sound is therefore not word for word the same. Under HOME like
# player.lock, not under XDG_RUNTIME_DIR, which disappears on Linux with the logout. Per entry
# <id>.json with mode 600, the ID is the time in nanoseconds and the PID
HISTORY_DIR = Path(".cache") / "voicemill" / "history"
HISTORY_AGE = 7 * 24 * 3600  # seconds; measured on Stimmwerk 877 entries in 7 days (2026-12-05)
HISTORY_MAX = 5000  # a safeguard in case unusually much is spoken on one day
HISTORY_ID = re.compile(r"\d+-\d+\Z")
HISTORY_PREVIEW = 60  # characters of the beginning of the text in menu and list
# Whole answer (last_assistant_message) in the field reply, for replay --full. Measured on
# Stimmwerk on 1,438 answers (2026-12-05): median 1,579 bytes, at most 8,199; the limit is only
# a safeguard
REPLY_MAX = 32000  # characters
# /speak full: Claude puts the last answer as a detailed version for listening into the marker
# (speak.md, "With full"). Like mute and unmute it does not change the mode, but it does not
# belong to SWITCHES: there it would unmute all devices
FULL = "full"
# A turn of /speak full: the prompt hook notes it per session, the stop branch then writes no
# whole answer, otherwise replay --full would only read "I am reading … out"
FULL_DIR = "full"
# audible(): the whole answer for replay --full prepared for listening
AUDIBLE_TABLE_MAX = 8  # rows without the header; larger tables it only names (a setting)
AUDIBLE_WORDS_MAX = 600  # about four minutes, below LOCK_AGE (a setting)
AUDIBLE_DURATION_FROM = 300  # words; from here a sentence in front announces the duration
# Measured on Stimmwerk on 2026-12-18 with 342 streamed German answers at TEMPO 1.0 (history
# against audio_s in the service log): median 138 words per minute including breath, from the
# 10th to the 90th percentile 116 to 155
AUDIBLE_WORDS_PER_MINUTE = 140
AUDIBLE_CODE_BLOCK = "There is a code block in the text."
AUDIBLE_TABLE_LARGE = "There is a table with {} rows in the text."
AUDIBLE_SKIPPED = "A paragraph is left out."
AUDIBLE_REST = "The rest is in the text."
AUDIBLE_DURATION = "The whole answer, about {} minutes."
# Source when rendering anew, for stop word and key-stop. speech_service.py keeps the same value
# and does not write jobs with it into the history, over ssh either
HISTORY_SOURCE = "history"
# Playing missed answers (missed_command): a background process plays one after another the last
# answer of every session that stayed silent. A source of its own, so that a stop hits only this
# run; speech_service.py keeps the same value
MISSED_SOURCE = "missed"
MISSED_AGE = 12 * 3600  # seconds (a setting); older ones still stand in the history
MISSED_LOCK = "missed.lock"  # held by the running process, there is at most one
# Time of the last stop in nanoseconds: stop, "Shh" and mute end the whole run, even when nothing
# or the answer of another session sounds right now
MISSED_STOP = "missed.stop"
MISSED_TICK = 0.2  # seconds between two looks at MISSED_STOP
MISSED_RESERVE = 600  # seconds beyond the upper limit of a playback, for waiting times
MISSED_RUN = "--run"  # internal: the background process, after it its begin in nanoseconds
MISSED_WORDS = ("missed",)  # /speak missed
MISSED_ONE = "One missed answer."
MISSED_SEVERAL = "{} missed answers."
MISSED_PROJECT = "From project {}."
# Jobs that come over ssh from another device are written by speech_service.py on the Mac that
# computes into its history. If the caller is a hook of this script itself, the entry is here
# already; the variable tells the child so, even when Claude Code runs in an ssh session.
# It does not come along over ssh, ssh passes on no environment
HISTORY_NOTED = "SPEAK_HISTORY_NOTED"
SILENT_MUTE = "muted"
SILENT_NO_DEVICE = "no-device"
SILENT_PAUSE = "pause"  # expired in a pause of the service; mostly speech_service.py notes it
PAUSE_RC = 79  # speak.sh --deliver: the delivery expired in a pause
# Fields of the state file of the service while it pauses: by hand and for a busy microphone
PAUSE_FIELDS = ("pause", "microphone_busy")
IN_THE_PAUSE = "The output is paused, let it speak on first (key-pause)"
SILENT_HEADPHONES = "headphones"  # speak only with headphones, and there were none
HEADPHONES_RC = 78  # the holder of the lock therefore did not play, or not to the end
SILENT_PROJECT = "project"
# Reasons for which an answer counts as missed. A muted project and solo are not among them: that
# silence the user chose for the project
SILENT_MISSED = (SILENT_NO_DEVICE, SILENT_MUTE, SILENT_PAUSE, SILENT_HEADPHONES)
# Projects muted for a while (project_mute_set): one line DEADLINE<TAB>NAME per project in
# MUTED_PROJECTS next to MUTE, only on the device that computes. Written under
# MUTED_PROJECTS_LOCK, read without a lock; only writing clears away expired lines.
# speech_service.py reads the same file by the same rules (_project_muted)
MUTED_PROJECTS = "muted-projects"
MUTED_PROJECTS_LOCK = "muted-projects.lock"
# Mark of a finished answer: only the stop branch sets it, with the project of the session, and
# only an answer with this mark may stay silent in a muted project. Questions, approvals and
# aborts never carry it, older hooks neither: then it plays. Over ssh it comes along as env in
# front of the command (remote_command), older versions there pass over it
PROJECT_VARIABLE = "SPEAK_PROJECT"
# Mark of an interim sentence whose sound comes over --deliver, with its point in time: the
# service then brings it to the level of the answers. Only play sets it; as environment instead of
# as an option, because an older speak.sh on another device would abort at --interim
INTERIM_VARIABLE = "SPEAK_INTERIM_SENTENCE"
# file collects the whole sound: if the job breaks off before, --deliver then ends with 1
WHOLE_VARIABLE = "SPEAK_WHOLE_SOUND"
MUTED_PROJECT_RC = 76  # speak.sh did not take the job, the project is muted
PROJECT_MUTE_DEFAULT = 3600  # seconds, without a duration and without SPEAK_MUTE_DURATION
PROJECTS_PERIOD = 24 * 3600  # seconds of the history from which projects builds the list
PROJECTS_MAX = 20  # projects in the list; measured on 2026-12-04 up to 17 a day
PROJECT_WORD = "project"  # /speak mute project [DURATION], /speak unmute project
# Solo (solo_add): one line DEADLINE<TAB>NAME per project in SOLO_PROJECTS next to MUTED_PROJECTS,
# all with the same deadline; the reader takes the latest one. Without the file, unreadable or
# expired, solo is off. A file of its own, because an older core (say in the bundle of the app)
# drops every line it does not understand when it rewrites MUTED_PROJECTS
SOLO_PROJECTS = "solo-projects"
SOLO_LOCK = "solo-projects.lock"
# Mark of every announcement from a session with its project, also question, approval and abort
# (speak_out). Only solo checks it; over ssh as env in front like PROJECT_VARIABLE
ORIGIN_VARIABLE = "SPEAK_ORIGIN"
SOLO_RC = 77  # speak.sh did not take the job, its project is not in solo
SILENT_SOLO = "solo"
SOLO_WORD = "solo"  # /speak solo [DURATION], /speak solo off
SOLO_OFF = "off"
PLAYER_CHOICE = (
    "if command -v paplay >/dev/null 2>&1; then "
    "exec paplay --raw --rate=24000 --channels=1 --format=s16le; "
    'elif [ "$(uname)" = Darwin ] && command -v ffmpeg >/dev/null 2>&1; then '
    "exec ffmpeg -v error -f s16le -ar 24000 -ac 1 -i - -f audiotoolbox -; "
    "elif command -v ffplay >/dev/null 2>&1; then "
    "exec ffplay -nodisp -nostats -autoexit -loglevel error -f s16le -ar 24000 -ch_layout mono -; "
    f"elif [ -x {shlex.quote(APP_PYTHON)} ]; then "
    f"exec {shlex.quote(APP_PYTHON)} -I -B -c '{SD_PLAYER_PY}'; "
    "else echo 'no player (paplay, ffmpeg, ffplay, voicemill.app)' >&2; exit 127; fi")
# Lock on the device that plays: answers of several computers that land there would otherwise
# sound over each other. Several computers compute on the same Mac, one after another; the
# buffers of ssh, however, hold up to two MB, about 40 seconds of sound. macOS has no
# flock(1), hence Python. The lock is taken only when sound arrives: a player waiting for a
# job not yet computed would otherwise hold the lock while the Mac cannot get rid of the job
# before it. The holder frees the lock with the end of the player; the file names its PID
# and the start for the stop word. Waiting happens in rounds instead of blocking: if ssh is
# gone (stop while waiting), the parent process changes, and the waiting one ends at once and
# quietly. If the connection breaks without teardown (device fell asleep), the player waits
# without end for sound, and sshd notices only after hours; a holder older than LOCK_AGE
# therefore counts as hung and is ended. Without a lock file the player plays without a lock.
# The speech service takes the same lock while it plays itself (speech_service.py, LOCK),
# and during the pause while the microphone is busy also without playing itself; a player that
# holds it at the start of the pause it then ends.
# Instead of a PID a word stands in the file then: int() fails on it, and neither the waiting
# here nor STOP_PY end the service. What it plays the hook stops via its socket.
# After word and time follows the PID of the service, for the watch of the ducking (duck.py): it
# exempts the service from the ducking. It reads the lock with F_GETLK, without taking it.
# With the lock the player is a child, and the holder records the sound next to the lock
# file (LAST_PCM, also when aborted): "Replay" plays it on the device that played it.
# If the holder reads a file, that is "Replay", and it does not record: a stop in the
# middle would otherwise shorten the last answer. A SIGTERM to the holder (stop word,
# shortcut, hung holder) also ends the player, as does the end of the parent process
# (stop word of the own session, ssh gone): otherwise the player would still play out the
# buffers of holder and pipe, longer than back with exec
# If MUTE lies next to the lock file, the holder ends with MUTE_RC as soon as it has the lock,
# and the player does not start (mute switch, mute_set). If its second line names a deadline
# that is over, it plays and clears the file away, as muted_since does: first under its own
# name, so that a /speak mute coming in between is not lost. An unreadable file or a line that
# is not a number counts as muted
# If VOLUME lies next to the lock file (volume_command), the holder makes the sound it passes
# to the player quieter, with the same curve as the service (volume_factor there). It reads it
# anew per block and fades a new value over the block; the sound is recorded as it arrives.
# The sound is s16le as from --deliver, a rest of odd length waits for the next block
# If HEADPHONES_ONLY lies next to the lock file, it asks headphones.py before the waiting and once
# more right before the start, in a process of its own with a deadline, because Core Audio can
# hang. It carries the text of the script with it, on a device without a clone it would not be
# there. The player is then bound to the checked device: ffmpeg by its place in the device list,
# without ffmpeg the Python of the app; ffplay cannot do it, then it stays silent. If the device
# disappears, the sound does not move to the speaker, but ffmpeg hangs and ignores SIGTERM
# (measured on Stimmwerk on 2026-12-29 when disconnecting AirPods and when pulling the cable).
# Therefore a second process watches the device, and the holder ends the player with SIGKILL. Exit
# HEADPHONES_RC, in the middle of the answer too
LOCK_FILE = "$HOME/.cache/voicemill/player.lock"
LAST_PCM = "last.pcm"
MUTE = "mute"
VOLUME = "volume"
MICROPHONE = "microphone"  # switch of the pause while the microphone is busy (microphone_command)
# Show the speech marker in apps as a quote line (marker_command, display): on the device where
# Claude Code runs, not where it plays
MARKER_SHOW = "marker"
# Duck other sounds while something sounds here (duck_command, tools/duck.py): the switch and
# the level in percent (slider of the app), as SWITCH and LEVEL there
DUCK = "duck"
DUCK_LEVEL = "duck-level"
DUCK_LEVEL_DEFAULT = 50  # percent, as LEVEL_DEFAULT in duck.py
# Stock of fixed announcements in the service of this device (stock_command, tools/stock.py):
# switch as STOCK_OFF there, on without a file; the recordings lie in the cache of the service
# (stock_dir)
STOCK_OFF = "stock-off"
STOCK_LAST = "last"  # as LAST in stock.py
# Let answers finish (let_finish_command): switch as LET_FINISH_OFF in speech_service.py, on
# without a file
LET_FINISH_OFF = "let-finish-off"
# Speak only with headphones (headphones_command): switch as HEADPHONES_ONLY in speech_service.py
HEADPHONES_ONLY = "headphones-only"
HEADPHONES_DEVICES = "headphones-devices"  # confirmed devices, as DEVICES in headphones.py
HEADPHONES_DEADLINE = 5  # seconds for a query; while a device comes or goes, up to 3.1


def _headphones_text() -> str:
    """headphones.py as text, empty if it is missing: the holder then stays silent."""
    try:
        return (REPO / "tools" / "headphones.py").read_text(encoding="utf-8")
    except (OSError, ValueError):
        return ""


HEADPHONES_PY = _headphones_text()
MUTE_RC = 75  # no error of the player, play reports it as muted
LOCK_AGE = 600  # seconds; a spoken answer rarely lasts a minute
LOCK_PY = (
    "import fcntl, os, select, sys, time\n"
    "parent = os.getppid()\n"
    f"checker = {HEADPHONES_PY!a}\n"
    "def headphones():\n"
    "    import json, subprocess\n"
    "    try:\n"
    "        r = subprocess.run([sys.executable, '-c', checker, os.path.dirname(sys.argv[1])],\n"
    "                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,\n"
    f"                           stderr=subprocess.DEVNULL, timeout={HEADPHONES_DEADLINE})\n"
    "        g = json.loads(r.stdout)\n"
    "        if r.returncode == 0 and g['headphones'] is True:\n"
    "            return g['uid'], str(g['index']), g['name']\n"
    "    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):\n"
    "        pass\n"
    f"    sys.exit({HEADPHONES_RC})\n"
    "only = sys.platform == 'darwin' and os.path.exists(\n"
    f"    os.path.join(os.path.dirname(sys.argv[1]), {HEADPHONES_ONLY!r}))\n"
    "select.select([0], [], [])\n"
    "if only:\n"
    "    headphones()\n"
    "try:\n"
    "    os.makedirs(os.path.dirname(sys.argv[1]), exist_ok=True)\n"
    "    f = open(sys.argv[1], 'a+')\n"
    "except OSError:\n"
    "    f = None\n"
    "while f is not None:\n"
    "    try:\n"
    "        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
    "        break\n"
    "    except OSError:\n"
    "        pass\n"
    "    if os.getppid() != parent or parent == 1:\n"
    "        sys.exit(0)\n"
    "    try:\n"
    "        f.seek(0)\n"
    "        pid, since = f.read().split()[:2]\n"
    f"        if time.time() - float(since) > {LOCK_AGE}:\n"
    "            os.kill(int(pid), 15)\n"
    "    except (OSError, ValueError):\n"
    "        pass\n"
    "    time.sleep(0.2)\n"
    "if os.getppid() != parent or parent == 1:\n"
    "    sys.exit(0)\n"
    f"p = os.path.join(os.path.dirname(sys.argv[1]), {MUTE!r})\n"
    "try:\n"
    "    b = (open(p).read().splitlines()[1:2] or [''])[0].strip()\n"
    "    if not (b and not b.strip('0123456789') and int(b) <= time.time()):\n"
    f"        sys.exit({MUTE_RC})\n"
    "    a = '%s.old.%d' % (p, os.getpid())\n"
    "    os.rename(p, a)\n"
    "    if (open(a).read().splitlines()[1:2] or [''])[0].strip() == b:\n"
    "        os.unlink(a)\n"
    "    else:\n"
    "        os.replace(a, p)\n"
    f"        sys.exit({MUTE_RC})\n"
    "except (FileNotFoundError, NotADirectoryError):\n"
    "    pass\n"
    "except (OSError, ValueError, IndexError):\n"
    f"    sys.exit({MUTE_RC})\n"
    "if f is None:\n"
    "    if only:\n"
    f"        sys.exit({HEADPHONES_RC})\n"
    "    os.execvp(sys.argv[2], sys.argv[2:])\n"
    "f.seek(0); f.truncate(); f.write('%d %d' % (os.getpid(), time.time())); f.flush()\n"
    "import signal, stat, subprocess, threading\n"
    "def end(*_):\n"
    "    raise SystemExit(143)\n"
    "signal.signal(signal.SIGTERM, end)\n"
    "def watch():\n"
    "    while os.getppid() == parent:\n"
    "        time.sleep(0.2)\n"
    "    signal.pthread_kill(threading.main_thread().ident, signal.SIGTERM)\n"
    "threading.Thread(target=watch, daemon=True).start()\n"
    f"sound = os.path.join(os.path.dirname(sys.argv[1]), {LAST_PCM!r})\n"
    "new = '%s.%d' % (sound, os.getpid())\n"
    f"vol = os.path.join(os.path.dirname(sys.argv[1]), {VOLUME!r})\n"
    "def factor():\n"
    "    try:\n"
    "        z = (open(vol, errors='replace').read().splitlines()[:1] or [''])[0].strip()\n"
    "    except OSError:\n"
    "        return 1.0\n"
    "    if not z or z.strip('0123456789'):\n"
    "        return 1.0\n"
    "    return (min(int(z), 100) / 100.0) ** 2\n"
    "import array\n"
    "old = factor()\n"
    "def quieter(b):\n"
    "    global old\n"
    "    n = len(b) // 2 * 2\n"
    "    b, r = b[:n], b[n:]\n"
    "    f1 = factor()\n"
    "    if f1 == 1.0 and old == 1.0:\n"
    "        return b, r\n"
    "    a = array.array('h', b)\n"
    "    if sys.byteorder == 'big':\n"
    "        a.byteswap()\n"
    "    if f1 == old:\n"
    "        a = array.array('h', [int(x * f1) for x in a])\n"
    "    else:\n"
    "        m = len(a) or 1\n"
    "        a = array.array('h', [int(x * (old + (f1 - old) * i / m))\n"
    "                              for i, x in enumerate(a)])\n"
    "    old = f1\n"
    "    if sys.byteorder == 'big':\n"
    "        a.byteswap()\n"
    "    return a.tobytes(), r\n"
    "out = child = look = None\n"
    "gone = False\n"
    "command = sys.argv[2:]\n"
    "def bound():\n"
    "    global look, command\n"
    "    import shutil\n"
    "    uid, place, name = headphones()\n"
    "    if shutil.which('ffmpeg'):\n"
    "        command = ['ffmpeg', '-v', 'error', '-f', 's16le', '-ar', '24000', '-ac', '1',\n"
    "                   '-i', '-', '-f', 'audiotoolbox', '-audio_device_index', place, '-']\n"
    f"    elif os.access({APP_PYTHON!r}, os.X_OK):\n"
    f"        command = [{APP_PYTHON!r}, '-I', '-B', '-c', {SD_PLAYER_PY!r}]\n"
    f"    elif command[-1] != {SD_PLAYER_PY!r}:\n"
    f"        sys.exit({HEADPHONES_RC})\n"
    "    os.environ['VOICEMILL_DEVICE'] = name\n"
    "    look = subprocess.Popen([sys.executable, '-c', checker, '--watch', uid, place],\n"
    "                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)\n"
    "    if not still_there():\n"
    f"        sys.exit({HEADPHONES_RC})\n"
    "def still_there():\n"
    f"    there = select.select([look.stdout], [], [], {HEADPHONES_DEADLINE})[0]\n"
    "    return bool(there) and bool(os.read(look.stdout.fileno(), 4096))\n"
    "def observe():\n"
    "    global gone\n"
    "    while still_there():\n"
    "        pass\n"
    "    gone = True\n"
    "    child.kill()\n"
    "rest = b''\n"
    "rc = 0\n"
    "try:\n"
    "    if not stat.S_ISREG(os.fstat(0).st_mode):\n"
    "        try:\n"
    "            out = open(new, 'wb', opener=lambda p, f: os.open(p, f, 0o600))\n"
    "        except OSError:\n"
    "            pass\n"
    "    if only:\n"
    "        bound()\n"
    "    child = subprocess.Popen(command, stdin=subprocess.PIPE)\n"
    "    if only:\n"
    "        threading.Thread(target=observe, daemon=True).start()\n"
    "    try:\n"
    "        while True:\n"
    "            block = os.read(0, 65536)\n"
    "            if not block:\n"
    "                break\n"
    "            if out is not None:\n"
    "                out.write(block)\n"
    "            block, rest = quieter(rest + block)\n"
    "            child.stdin.write(block)\n"
    "            child.stdin.flush()\n"
    "        child.stdin.write(rest)\n"
    "        child.stdin.close()\n"
    "    except BrokenPipeError:\n"
    "        pass\n"
    "    rc = child.wait()\n"
    "    if gone:\n"
    f"        rc = {HEADPHONES_RC}\n"
    "except SystemExit as e:\n"
    "    if child is not None:\n"
    "        child.terminate()\n"
    "        try:\n"
    "            child.wait(2)\n"
    "        except subprocess.TimeoutExpired:\n"
    "            child.kill()\n"
    "            child.wait()\n"
    "        try:\n"
    "            child.stdin.close()\n"
    "        except OSError:\n"
    "            pass\n"
    "    rc = e.code\n"
    "finally:\n"
    "    signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
    "    if look is not None:\n"
    "        look.kill()\n"
    "    if out is not None:\n"
    "        out.close()\n"
    "        try:\n"
    "            if os.path.getsize(new):\n"
    "                os.replace(new, sound)\n"
    "            else:\n"
    "                os.unlink(new)\n"
    "        except OSError:\n"
    "            pass\n"
    "sys.exit(rc)\n")
# Under macOS without Command Line Tools /usr/bin/python3 is only a placeholder: it fails and
# opens the installation dialog on every call. xcode-select -p asks without it
LOCK_AVAILABLE = ('{ [ "$(uname)" != Darwin ] || [ "$(command -v python3)" != /usr/bin/python3 ] '
                  "|| xcode-select -p >/dev/null 2>&1; } && python3 -c 'import fcntl' >/dev/null 2>&1")
# Without python3 the player plays without a lock; the shell checks the mute switch then, with
# the same rules as LOCK_PY, only without clearing away: silent as long as the file lies and
# names no deadline or its deadline is not over yet
REMOTE_MUTE = f'"$HOME/.cache/voicemill/{MUTE}"'
REMOTE_HEADPHONES_ONLY = f'"$HOME/.cache/voicemill/{HEADPHONES_ONLY}"'
REMOTE_PLAYER = (
    f'{REMOTE_PATH}S="{LOCK_FILE}"; '
    f"if {LOCK_AVAILABLE}; then exec python3 -c {shlex.quote(LOCK_PY)} \"$S\" "
    f"sh -c {shlex.quote(PLAYER_CHOICE)}; fi; "
    f"if [ -e {REMOTE_MUTE} ]; then b=$(sed -n 2p {REMOTE_MUTE}); "
    f"case $b in ''|*[!0-9]*) exit {MUTE_RC};; esac; "
    f'[ "$(date +%s)" -lt "$b" ] && exit {MUTE_RC}; fi; '
    # Without python3 the device cannot be checked
    f'if [ -e {REMOTE_HEADPHONES_ONLY} ] && [ "$(uname)" = Darwin ]; '
    f"then exit {HEADPHONES_RC}; fi; "
    f"{PLAYER_CHOICE}")
# Stop word without own output: end the player that holds the lock there right now. If it is
# free, nothing plays there, and the PID in the file belongs to an ended player
STOP_PY = (
    "import fcntl, os, signal, sys\n"
    "f = open(sys.argv[1])\n"
    "try:\n"
    "    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
    "except OSError:\n"
    "    try:\n"
    "        os.kill(int(f.read().split()[0]), signal.SIGTERM)\n"
    "    except (OSError, ValueError, IndexError):\n"
    "        pass\n")
REMOTE_STOP = (f'{REMOTE_PATH}S="{LOCK_FILE}"; if [ -f "$S" ] && {LOCK_AVAILABLE}; then '
               f'python3 -c {shlex.quote(STOP_PY)} "$S"; fi; true')
# Lift the mute switch on another device (create it: remote_mute_on): exit 0 if the file is
# gone
REMOTE_MUTE_OFF = f"rm -f {REMOTE_MUTE}"
# For check: start and deadline on one line; the substitution without quotes separates them
REMOTE_MUTE_READ = f"if [ -e {REMOTE_MUTE} ]; then echo {MUTE} $(sed -n 1,2p {REMOTE_MUTE}); fi"
# For check: the same search, only printing the name instead of playing, plus the lock
REMOTE_PLAYER_NAME = (REMOTE_PATH + re.sub(r"exec (\S+)[^;]*;", r"printf %s \1;", PLAYER_CHOICE)
                      + f"; if {LOCK_AVAILABLE}; then echo ' with lock'; "
                      "else echo ' without lock (no python3)'; fi")
# Half emoji in JSON from Claude Code (json_read). The second search runs over the raw text and
# saves the walk through the values for almost every line of a transcript
SURROGATE = re.compile(r"[\U0000d800-\U0000dfff]")
SURROGATE_POSSIBLE = re.compile(r"\\u[dD][89a-fA-F]|[\U0000d800-\U0000dfff]")
# Entries in settings.json and the subcommand each event calls
HOOKS = {"Stop": "stop", "UserPromptSubmit": "prompt", "SessionStart": "start",
         "Notification": "notification", "PreToolUse": "question", "PermissionRequest": "approval",
         "StopFailure": "abort", "MessageDisplay": "display"}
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
# What may stand in the settings file per device (config_path); SPEAK_OFF not, it applies
# to a service, not to the device
CONFIG_NAMES = ("SPEAK_VOICE", "SPEAK_VOICES", "SPEAK_ANNOUNCE", "SPEAK_TEMPO",
                "SPEAK_LOUDER", "SPEAK_INTERRUPT", INTERIM_OFF,
                "SPEAK_REMOTE", "SPEAK_REMOTE_REPO", "SPEAK_PLAYER",
                "SPEAK_DEVICES", "SPEAK_IDLE", "SPEECH_SERVICE_IDLE",
                "SPEAK_OUTPUT", MUTE_DURATION, MICROPHONE_IGNORE)
# Apply only from the settings file: the app or the service read them, which run without the
# environment of Claude Code; env and prefix do not override them
FILE_ONLY = (MUTE_DURATION, MICROPHONE_IGNORE)
# Applies to the speech service, not to the hooks: it reads the file itself (speech_service.py,
# idle_default); the name stands here only so that config_read accepts the line
IDLE_SERVICE = "SPEECH_SERVICE_IDLE"
# Variables that must be equal between the hooks that use them; True: otherwise an error.
# The prompt hook needs the remote mode for the stop on the Mac, the device choice not
COMPARISON = (
    (("SPEAK_REMOTE", "SPEAK_REMOTE_REPO"),
     ("Stop", "StopFailure", "UserPromptSubmit", *HOOKS_WAITING), True),
    (("SPEAK_DEVICES", "SPEAK_IDLE"), ("Stop", "StopFailure", *HOOKS_WAITING), True),
    (("SPEAK_VOICE", "SPEAK_VOICES", "SPEAK_ANNOUNCE", "SPEAK_TEMPO",
      "SPEAK_LOUDER"), ("Stop", "StopFailure", *HOOKS_WAITING), False),
)

log = logging.getLogger("claude_speak")


def _line_blank(line: str) -> str:
    """A line of spaces, as long as the old one; its line end stays, a rare one like U+2028
    becomes as many \\n, so that positions fit the original text."""
    content = line.splitlines()[0] if line.splitlines() else ""
    end = line[len(content):]
    return " " * len(content) + (end if not end or end.endswith("\n") else "\n" * len(end))


def _without_code_blocks(text: str) -> str:
    """The text with spaces instead of the lines in code blocks, fences included, as long as
    the original. A block ends with a fence of the same character, at least as long, without an
    info line; an open block reaches to the end."""
    parts = []
    fence_open = ""
    for line in text.splitlines(keepends=True):
        fence = FENCE.match(line)
        if fence_open:
            if (fence and fence.group(1)[0] == fence_open[0]
                    and len(fence.group(1)) >= len(fence_open) and not fence.group(2).strip()):
                fence_open = ""
            parts.append(_line_blank(line))
        elif fence and not (fence.group(1)[0] == "`" and "`" in fence.group(2)):
            fence_open = fence.group(1)
            parts.append(_line_blank(line))
        else:
            parts.append(line)
    return "".join(parts)


def _without_surrogates(value: object) -> object:
    if isinstance(value, str):
        return SURROGATE.sub("", value)
    if isinstance(value, list):
        return [_without_surrogates(w) for w in value]
    if isinstance(value, dict):
        return {k: _without_surrogates(w) for k, w in value.items()}
    return value


def json_read(text: str) -> object:
    """JSON from Claude Code (input of a hook, line of a transcript) without single surrogates in
    the values. Half an emoji (one of the two escapes without the other) cannot be written as
    UTF-8, and the hook ended with a traceback instead of the answer. Input and transcript must
    both lose it: approvals compare their calls."""
    value = json.loads(text)
    return _without_surrogates(value) if SURROGATE_POSSIBLE.search(text) else value


def _marker_match(reply: str, pattern: re.Pattern = MARKER) -> re.Match | None:
    """The last speech marker that counts, in the text of the answer; None without a marker. A
    marker counts outside a code block that begins a line or is followed only by whitespace. A
    marker in backticks, in a quote or in the middle of the text is an example, say when Claude
    works on this script. Measured on 2026-12-02 on about 1 000 answers with a marker (in
    Stimmwerk): no real one stood otherwise. With pattern INTERIM_MARKER the same applies to the
    interim sentence."""
    text = _without_code_blocks(reply or "")
    last = None
    for hit in pattern.finditer(text):
        before = text[text.rfind("\n", 0, hit.start()) + 1:hit.start()]
        line_start = not before.strip() and len(before.expandtabs(4)) <= MARKER_INDENT
        if line_start or not text[hit.end():].strip():
            last = hit
    return last


def marker_locate(reply: str, pattern: re.Pattern = MARKER) -> tuple[int, int, str] | None:
    """Start, end and content of the last speech marker that counts (_marker_match); content with
    collapsed whitespace, None without a marker."""
    last = _marker_match(reply, pattern)
    if not last:
        return None
    return last.start(), last.end(), " ".join(last.group("content").split())


def marker_voice(reply: str, pattern: re.Pattern = MARKER) -> str:
    """The voice that the last speech marker that counts names in front of the colon; empty
    without one. Whether it applies, project_voice decides."""
    last = _marker_match(reply, pattern)
    return (last.group("voice") or "") if last else ""


def marker_find(reply: str, pattern: re.Pattern = MARKER) -> str | None:
    """Content of the last speech marker that counts (marker_locate); None without a marker,
    empty for an empty one."""
    position = marker_locate(reply, pattern)
    return position[2] if position else None


def marker_as_quote(reply: str, pattern: re.Pattern = MARKER) -> str | None:
    """The answer with the last speech marker as a visible quote line ("> 🔊 content"), for
    the MessageDisplay hook (display); None if there is nothing to reshape. Unchanged stay an
    empty marker, one in a quote and one after an open comment at the start of a line: the HTML
    block that ended at the close of the marker would otherwise swallow the quote line. If text
    stands before or after it, a blank line separates it, so that it does not slip into the
    quote."""
    position = marker_locate(reply, pattern)
    if not position or not position[2]:
        return None
    start, end, content = position
    text = _without_code_blocks(reply)
    if text[start:end] != reply[start:end]:
        return None  # the hit reaches over a code block
    line_start = reply.rfind("\n", 0, start) + 1
    before = reply[line_start:start]
    if before.lstrip().startswith(">"):
        return None
    openings = list(re.finditer(r"(?m)^ {0,3}<!--", text[:start]))
    if openings and "-->" not in text[openings[-1].end():start]:
        return None
    newline = "\r\n" if "\r\n" in reply else "\n"
    previous = reply[:start]
    if before.strip():
        previous = previous.rstrip(" \t") + newline * 2
    elif len(before.expandtabs(4)) > MARKER_INDENT:
        previous = reply[:line_start]  # otherwise the quote line would be indented code
    after = reply[end:]
    if after.strip():
        line_rest = re.match(r"[ \t]*(\r?\n)?", after)
        if not line_rest.group(1):
            after = newline * 2 + after.lstrip(" \t")
        elif after[line_rest.end():].split("\n", 1)[0].strip():
            after = newline + after
    return f"{previous}> 🔊 {content}{after}"


def spoken_text(reply: str) -> str:
    """Content of the last speech marker that counts (marker_find); empty without a marker."""
    return marker_find(reply) or ""


def rules(start: str = TURN_ON, until: str = CONFIRM) -> str:
    """Section of speak.md from the heading up to before the confirmation, without both;
    empty if one is missing. Without arguments the rules for sound."""
    text = COMMAND.read_text(encoding="utf-8")
    begin = text.find(start)
    end = text.find(until, begin)
    if begin < 0 or end < 0:
        return ""
    return text[begin + len(start):end].strip()


def _first_word(arguments: str) -> str:
    """First word of the arguments of /speak, lower case and without punctuation: "/speak off."
    also turns it off."""
    words = arguments.split()
    return re.sub(r"\W+", "", words[0].casefold()) if words else ""


def _mode_word(arguments: str) -> str | None:
    """Mode from the arguments of /speak: "off", "file", otherwise "on"; None for mute, unmute,
    full and missed, which do not change the mode of the session."""
    first = _first_word(arguments)
    if first in SWITCHES or first == FULL or first in MISSED_WORDS:
        return None
    return first if first in ("off", "file") else "on"


def mode_from_input(prompt: str) -> str | None:
    """Mode that an input /speak [off | file] sets; None for any other input, also for
    /speak mute, unmute and full."""
    hits = SPEAK_INPUT.match(prompt or "")
    return _mode_word(hits.group(1) or "") if hits else None


def full_from_input(prompt: str) -> bool:
    """Whether the input is /speak full (or $speak full)."""
    hits = SPEAK_INPUT.match(prompt or "")
    return bool(hits) and _first_word(hits.group(1) or "") == FULL


def missed_from_input(prompt: str) -> bool:
    """Whether the input is /speak missed (or $speak missed)."""
    hits = SPEAK_INPUT.match(prompt or "")
    return bool(hits) and _first_word(hits.group(1) or "") in MISSED_WORDS


def switch_from_input(prompt: str) -> str | None:
    """"mute" or "unmute" for /speak mute and /speak unmute, otherwise None."""
    hits = SPEAK_INPUT.match(prompt or "")
    word = _first_word(hits.group(1) or "") if hits else ""
    return word if word in SWITCHES else None


def _word_alternation(words: tuple[str, ...]) -> str:
    """Words as an alternation for a regular expression, the longest first."""
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))


def _duration_text(text: str) -> str:
    """Text of a duration for comparing: lower case, whitespace collapsed, without punctuation
    at the end and without a leading "for"."""
    text = " ".join(text.casefold().split()).rstrip(".!?;")
    return text[len(MUTE_FOR) + 1:] if text.startswith(MUTE_FOR + " ") else text


def duration_seconds(text: str) -> int | None:
    """Seconds of a duration such as "30m", "2 hours", "1h30", "1.5h" or "half an hour"; a
    number without a unit is minutes. None if the text is not a duration or lies outside
    MUTE_DURATION_LIMITS."""
    text = _duration_text(text)
    hours, minutes = _word_alternation(MUTE_HOURS), _word_alternation(MUTE_MINUTES)
    if text in MUTE_HALF_HOUR:
        seconds = 1800.0
    else:
        text = re.sub(rf"^{re.escape(MUTE_ONE)}(?= )", "1", text)
        mixed = re.fullmatch(rf"([0-9]+) ?(?:{hours}) ?([0-9]+) ?(?:{minutes})?", text)
        simple = re.fullmatch(rf"([0-9]+(?:[.,][0-9]+)?) ?({hours}|{minutes})?", text)
        if mixed:
            seconds = int(mixed.group(1)) * 3600.0 + int(mixed.group(2)) * 60
        elif simple:
            number = float(simple.group(1).replace(",", "."))
            seconds = number * (3600 if simple.group(2) in MUTE_HOURS else 60)
        else:
            return None
    if not MUTE_DURATION_LIMITS[0] <= seconds <= MUTE_DURATION_LIMITS[1]:
        return None
    return round(seconds)


def mute_duration(text: str, now: float) -> tuple[int | None, str]:
    """Deadline for /speak mute DURATION (seconds since 1970) from a duration (duration_seconds)
    or a time of day: "until 17", "until 17:30", "until 17.30 o'clock", "until tomorrow 7". A
    time that is already reached today applies tomorrow; "tomorrow" computes over the date, not
    over 24 hours, so that the time is right on the day the clocks change too. Returns the
    deadline and an empty notice; without text (None, ""), not understood (None, text for the
    message)."""
    raw = " ".join(text.split())
    if not raw:
        return None, ""
    clock = re.fullmatch(rf"{re.escape(MUTE_UNTIL)} (?:({re.escape(MUTE_TOMORROW)}) )?"
                         rf"([0-9]{{1,2}})(?:[:.]([0-9]{{2}}))? ?(?:{_word_alternation(MUTE_OCLOCK)})?",
                         _duration_text(raw))
    if clock:
        hour, minute = int(clock.group(2)), int(clock.group(3) or 0)
        if hour <= 23 and minute <= 59:
            t = time.localtime(now)

            def at(days: int) -> int:
                return int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday + days, hour, minute,
                                        0, 0, 0, -1)))
            deadline = at(1 if clock.group(1) else 0)
            return (at(1) if deadline <= now else deadline), ""
    else:
        seconds = duration_seconds(raw)
        if seconds is not None:
            return int(now) + seconds, ""
    return None, raw[:MUTE_NOTICE_MAX]


def mute_from_input(prompt: str, now: float | None = None) -> tuple[str | None, int | None,
                                                                     str]:
    """Switch, deadline and notice for /speak mute [DURATION] and /speak unmute, otherwise
    (None, None, ""). A duration not understood mutes anyway; the notice names it. After
    "unmute" no further word counts."""
    switch = switch_from_input(prompt)
    if switch != "mute":
        return switch, None, ""
    hits = SPEAK_INPUT.match(prompt)
    parts = (hits.group(1) or "").split(None, 1) if hits else []
    deadline, not_understood = mute_duration(parts[1] if len(parts) > 1 else "",
                                             time.time() if now is None else now)
    return switch, deadline, not_understood


def mute_default(now: float | None = None) -> int | None:
    """Deadline from MUTE_DURATION in the settings file for a mute without a duration; None if
    the file sets none or the value is not a duration (that is then in playback.log)."""
    value = config_read(config_path())[0].get(MUTE_DURATION, "").strip()
    if not value:
        return None
    seconds = duration_seconds(value)
    if seconds is None:
        log_line(f"{MUTE_DURATION}={value!r} is not a duration, muted without a deadline")
        return None
    return int(time.time() if now is None else now) + seconds


def _mode_path(session: str) -> Path:
    return state_dir() / "mode" / _ident(session)


def _clear_old(dir: Path) -> None:
    """Files per session that are older than MODE_KEEP; otherwise one file per session would
    pile up under ~/.cache."""
    limit = time.time() - MODE_KEEP
    for old in dir.iterdir():
        try:
            if old.stat().st_mtime < limit:
                old.unlink()
        except OSError:
            pass  # a second session is clearing away the same file right now


def mode_write(session: str, value: str) -> None:
    """Records the mode of the session in a file; compaction keeps the session_id, and the
    SessionStart hook finds it again afterwards."""
    target = _mode_path(session)
    target.parent.mkdir(parents=True, exist_ok=True)
    _clear_old(target.parent)
    new = target.with_name(f"{target.name}.{os.getpid()}")
    new.write_text(value + "\n", encoding="utf-8")
    os.replace(new, target)


def mode_read(session: str) -> str | None:
    """Recorded mode of the session: "on", "off", "file" or None without a file."""
    if not session:
        return None
    try:
        value = _mode_path(session).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return value if value in ("on", "off", "file") else None


def mode(transcript: str) -> str | None:
    """Conversation mode of the session from its transcript: "on", "off", "file" or None
    without a hint. The last entry counts, the context of the SessionStart hook (on) or a
    call of /speak. The transcript format is not documented; if it changes, there is no
    hint anymore, and notice and fallback stay silent."""
    state = None
    with open(transcript, encoding="utf-8", errors="replace") as file:
        for line in file:
            if START_MARKER not in line and SPEAK_COMMAND not in line:
                continue  # saves parsing the other lines, transcripts get large
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if not isinstance(entry, dict):
                continue
            msg = entry.get("message")
            content = msg.get("content") if isinstance(msg, dict) else None
            attachment = entry.get("attachment")
            # Only the input itself; tool results that quote the text are lists
            if (entry.get("type") == "user" and isinstance(content, str)
                    and SPEAK_COMMAND in content):
                hits = COMMAND_ARGS.search(content)
                state = _mode_word(hits.group(1) if hits else "") or state
            elif (isinstance(attachment, dict) and attachment.get("type") == "hook_additional_context"
                  and START_MARKER in str(attachment.get("content"))):
                state = "on"
    return state


def conversation_mode(payload: dict) -> str | None:
    """Mode of the session: first the file of the prompt hook, otherwise the transcript (say a
    session that began before the update, or an interface that passes /speak differently to
    the hook); None if both say nothing."""
    state = mode_read(str(payload.get("session_id") or ""))
    transcript = str(payload.get("transcript_path") or "")
    if state is None and transcript:
        try:
            state = mode(transcript)
        except (OSError, ValueError) as e:  # ValueError: null byte in the path
            log.error("Transcript not readable: %s", e)
    return state


def paused(payload: dict) -> bool:
    """Whether the stop hook reports a pause instead of an end: background tasks are running or
    a wake-up is scheduled (background_tasks, session_crons). An interim message carries no
    speech marker, the fallback "Done" would be wrong then."""
    return any(isinstance(payload.get(field), list) and bool(payload.get(field))
               for field in ("background_tasks", "session_crons"))


def log_rotate(path: Path, limit: int = LOG_LIMIT, keep: int = LOG_KEEP) -> None:
    """If path is larger than limit, it becomes path.1, path.1 becomes path.2 and so on; what
    goes beyond keep is dropped. Under a lock on path.lock with a second check: two hooks at
    once would otherwise shift twice, and a generation would be lost; whoever does not get the
    lock leaves it to the other. A background process that still has the old file open goes on
    writing to path.1; chain.py reads all of them. As log_rotate in speech_service.py."""
    try:
        if path.stat().st_size <= limit:
            return
        with open(path.with_name(path.name + ".lock"), "a") as lock_file:
            try:
                if WINDOWS:
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:  # another one is rotating right now
                return
            if path.stat().st_size <= limit:
                return
            for n in range(keep, 1, -1):
                older = path.with_name(f"{path.name}.{n - 1}")
                if older.exists():
                    os.replace(older, path.with_name(f"{path.name}.{n}"))
            os.replace(path, path.with_name(f"{path.name}.1"))
    # Rotating is upkeep: if it fails (on Windows the file is open), the call goes on writing to
    # the old one, and the next one tries again
    except OSError:
        pass


def playback_log() -> Path:
    """playback.log in the state directory, rotated first; creates the directory (OSError if
    that is not possible)."""
    dir = state_dir()
    dir.mkdir(parents=True, exist_ok=True)
    path = dir / "playback.log"
    log_rotate(path)
    return path


def log_line(message: str) -> None:
    """One line in playback.log, also without a background process that writes there."""
    try:
        with open(playback_log(), "a", encoding="utf-8") as file:
            file.write(f"{time.strftime(LOG_TIME)} claude_speak: {message}\n")
    except OSError as e:
        log.error("playback.log not writable: %s", e)


# Measuring points of the chain from the event in Claude Code to the first sound: ID per hook
# call, which play and speak.sh carry on; named the same in the service
CHAIN_VARIABLE = "SPEAK_CHAIN"
CHAIN_ID = re.compile(r"[0-9a-f]{8}")
CHAIN_EVENTS = ("stop", "notification", "question", "approval", "abort")
# Events whose job supersedes older questions and approvals of the same session (render)
SUPERSEDE_EVENTS = ("stop", "question", "approval", "abort")
# A question falls silent as soon as it is answered: the hook names the transcript and the ID of
# the call to the service, the service waits there for the result (result_options). False turns
# that off without the service having to restart
WATCH_RESULT = True
CALL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,199}")  # tool_use_id, never like an option
# The call an approval belongs to may have been made at most this long before the hook approval,
# in seconds. Measured on Stimmwerk on 2026-12-23 on 351 approvals: median 0.2 s, 334 of them
# within 10 s
CALL_AT_MOST = 10
# A later identical call is not its own: on 204 assigned approvals the call was made at least 0.1 s
# before the hook (measured on Stimmwerk on 2026-12-24). The second is a reserve
CALL_AFTER_START = 1
# Seconds an approval still waits for its call when an identical one is already there
CALL_WAIT_ON = 0.5
# This long the hook goes on searching after the handover (id_supply), in seconds. The last part of
# the answer came at most 24.5 s after the start of the hook (60 approvals, measured on Stimmwerk on
# 2026-12-24)
CALL_LATER = 30.0


class Stopwatch:
    """Moments in ms from the start of this process (_STARTED) and a line "Chain:" in
    playback.log, never on stderr. Neither text nor values from tool_input go into it."""

    def __init__(self, chain: str = ""):
        self.chain = chain if CHAIN_ID.fullmatch(chain) else os.urandom(4).hex()
        self.t0_ms, self.mono_ms = _STARTED
        self.marks: dict = {}
        self.written = False

    def mark(self, name: str) -> None:
        self.marks[name] = time.monotonic_ns() // 1_000_000 - self.mono_ms

    def environment(self) -> dict:
        """Environment for speak.sh: its own plus the ID and the wall clock time of the call."""
        return {**os.environ, CHAIN_VARIABLE: f"{self.chain} {time.time_ns() // 1_000_000}"}

    def line(self, part: str, **fields) -> None:
        values = {"chain": self.chain, "part": part, "t0_ms": self.t0_ms, "mono_ms": self.mono_ms}
        values.update((f"{name}_ms", value) for name, value in self.marks.items())
        values.update((name, value) for name, value in fields.items() if value not in (None, ""))
        log_line("Chain: " + json.dumps(values, ensure_ascii=False))


# The stopwatch of this process: set in main for the hooks of the chain and in play with the ID
# of the hook; otherwise None, then nobody measures (replay, history, commands)
_CLOCK: Stopwatch | None = None


def project(payload: dict) -> str:
    """Directory name of the project: the last part of CLAUDE_PROJECT_DIR, which Claude Code
    sets for the hooks; the cwd of the input can be a subdirectory after a cd."""
    dir = os.environ.get("CLAUDE_PROJECT_DIR") or str(payload.get("cwd") or "")
    return Path(dir).name if dir else ""


def project_display(name: str) -> str:
    """Project name as announcement and menu show it: separators as spaces, the first letter
    upper case ("dta-agent" becomes "Dta agent"). speech_service.py computes the same
    (_project_display)."""
    name = " ".join(re.sub(r"[-_.]+", " ", name).split())
    return f"{name[:1].upper()}{name[1:]}"


def announcement(payload: dict) -> str:
    """"From <Project>." for the speech service, which speaks it only when the session changes."""
    name = project_display(project(payload))
    return f"From {name}." if name else ""


def voice_pairs(value: str) -> tuple[dict[str, tuple[str, ...]], list[str]]:
    """SPEAK_VOICES as project (lower case) to its voices, plus the parts that are not a pair
    project=voice. Several voices are separated by commas (project=voice,voice); the first one
    speaks, a speech marker may choose the others."""
    pairs: dict[str, tuple[str, ...]] = {}
    invalid = []
    for part in value.split():
        name, equals, rest = part.partition("=")
        voices = tuple(v for v in rest.split(",") if v)
        if name and equals and voices:
            pairs[name.casefold()] = voices
        else:
            invalid.append(part)
    return pairs, invalid


def own_voices_dir() -> Path:
    """Folder of the private voices like OWN_VOICES in tools/qwen.py: $VOICEMILL_VOICES,
    otherwise voicemill/voices under $XDG_CONFIG_HOME (default ~/.config). The hook script does
    not import qwen.py and reads the environment only when called."""
    return Path(os.environ.get("VOICEMILL_VOICES")
                or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
                / "voicemill" / "voices")


def available_voices() -> set[str]:
    """Names of the voices in voices/ of this clone and in the private folder (own_voices_dir),
    which the speech service knows just as well (qwen.voices). Empty if voices/ is missing or
    empty: then nobody checks the voice. Empty in remote mode as well: then the Mac from
    SPEAK_REMOTE computes with its own folders, and a voice that lies only there would otherwise
    fall back to SPEAK_VOICE here."""
    if os.environ.get("SPEAK_REMOTE"):
        return set()
    names: list[set[str]] = []
    for dir in (speak_sh().parent / "voices", own_voices_dir()):
        try:
            names.append({p.stem for p in dir.glob("*.wav")})
        except OSError:
            names.append(set())
    return names[0] | names[1] if names[0] else set()


def project_voice(payload: dict, requested: str = "") -> str:
    """Voice for the project of the session from SPEAK_VOICES, otherwise SPEAK_VOICE. requested
    is the voice from the speech marker (marker_voice); it applies only if SPEAK_VOICES assigns it
    to the project, otherwise the project's first one speaks. That way no marker in another
    project draws a private voice. The service would reject a voice that exists neither in
    voices/ nor in the private folder, and the answer would stay silent; then SPEAK_VOICE
    applies as well."""
    default = os.environ.get("SPEAK_VOICE", VOICE)
    pairs, _ = voice_pairs(os.environ.get("SPEAK_VOICES", ""))
    allowed = pairs.get(project(payload).casefold(), ())
    if requested and requested in allowed:
        voice = requested
    else:
        if requested:
            log.info("Voice %s from the marker does not belong to the project", requested)
        voice = allowed[0] if allowed else default
    available = available_voices()
    if voice != default and available and voice not in available:
        log.error("SPEAK_VOICES: there is no voice %s, %s speaks", voice, default)
        return default
    return voice


def speak_sh() -> Path:
    # VOICEMILL_DIR only for tests and different setups; otherwise this repo
    return Path(os.environ.get("VOICEMILL_DIR", REPO)) / "speak.sh"


def in_bundle(dir: Path) -> bool:
    """Does the core lie in the bundle of the app (app/build.sh)? Recognized as in speak.sh by
    VERSION and by the path, so that a directory python/ next to a clone never counts."""
    return (dir / "VERSION").is_file() and ".app/Contents/Resources/" in f"{dir}/"


def core_python() -> Path | None:
    """Python with which speak.sh starts the service: .venv in the clone, in the bundle the
    Python next to the core. None if no service can run on this device (no .venv, say
    Linux without an NVIDIA card in remote mode)."""
    dir = speak_sh().parent
    venv = dir / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
    if venv.exists():
        return venv
    bundled = dir.parent / "python" / "bin" / "python3"
    if in_bundle(dir) and bundled.exists():
        return bundled
    return None


def bundle_shield() -> None:
    """In the bundle: the user's environment stays out, and no Python of this script, not
    even one of its children with sys.executable, writes bytecode into the signed bundle."""
    if not in_bundle(REPO):
        return
    for name in ("PYTHONPATH", "PYTHONHOME"):
        os.environ.pop(name, None)
    os.environ["PYTHONNOUSERSITE"] = "1"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    sys.dont_write_bytecode = True


def core_command(args: list[str]) -> list[str]:
    """speak.sh with args on this device. On Windows speech_service.py directly with the
    Python of the .venv: /bin/bash does not exist there for CreateProcess, and a detour via
    bash.exe cost one more console window. There the call also sets what speak.sh sets
    otherwise: UTF-8 (the hook runs under cp1252, non-ASCII characters would arrive wrong
    otherwise) and quiet messages of Hugging Face. All children of this process inherit the
    environment."""
    if not WINDOWS:
        return ["/bin/bash", str(speak_sh()), *args]
    os.environ["PYTHONUTF8"] = "1"
    os.environ["HF_HUB_VERBOSITY"] = "error"
    python = core_python()
    return [str(python) if python else "python",
            str(speak_sh().parent / "tools" / "speech_service.py"), *args]


def _error_report(message: str) -> None:
    log.error("%s", message)


def invoke(args: list[str], text: str | None = None,
           report: Callable[[str], None] = _error_report) -> int:
    script = speak_sh()
    if WINDOWS and core_python() is None:
        report(NO_COMPUTER_WINDOWS)
        return 1
    if not script.is_file():
        report(f"speak.sh missing: {script}")
        return 1
    # With a stopwatch its own environment plus the ID of the chain, else inherited as before
    environment = _CLOCK.environment() if _CLOCK is not None else None
    try:
        run = subprocess.run(core_command(args), input=text or "", text=True, encoding="utf-8",
                             capture_output=True, timeout=TIMEOUT, env=environment,
                             **_no_window())
    except subprocess.TimeoutExpired:
        # Without the exception itself: it holds the whole command line with the announcement
        report(f"speak.sh not finished after {TIMEOUT} s")
        return 1
    except OSError as e:
        report(f"speak.sh failed: {e}")
        return 1
    if run.returncode not in (0, MUTED_PROJECT_RC, SOLO_RC):
        report(f"speak.sh: {run.stderr.strip() or f'exit {run.returncode}'}")
    return run.returncode


# --- Remote mode -------------------------------------------------------------------------

def remote_command(target: str, args: list[str]) -> list[str]:
    """ssh call of speak.sh on the Mac. ssh joins the arguments into one line for the shell
    there, therefore each is quoted on its own; ~ becomes "$HOME", so that it is resolved
    there and not here. If this process carries the mark PROJECT_VARIABLE (stop branch),
    ORIGIN_VARIABLE (speak_out), INTERIM_VARIABLE (play) or WHOLE_VARIABLE (file), it stands in
    front as env: ssh passes on no environment."""
    front = [shlex.quote(f"{name}={os.environ[name]}")
             for name in (PROJECT_VARIABLE, ORIGIN_VARIABLE, INTERIM_VARIABLE, WHOLE_VARIABLE)
             if os.environ.get(name)]
    if front:
        front.insert(0, "env")
    return ["ssh", *SSH_OPTIONS, target,
            " ".join([*front, _remote_path("speak.sh"), *map(shlex.quote, args)])]


def _remote_path(name: str) -> str:
    """Path of a file in the repo on the Mac, quoted for the shell there."""
    repo = os.environ.get("SPEAK_REMOTE_REPO") or _repo_under_home()
    if repo.startswith("~/"):
        return '"$HOME"/' + shlex.quote(repo[2:].rstrip("/") + "/" + name)
    return shlex.quote(repo.rstrip("/") + "/" + name)


def _repo_under_home() -> str:
    # as_posix: on Windows the path separates with \, the computer there is a Mac or Linux
    try:
        return "~/" + REPO.relative_to(Path.home()).as_posix()
    except ValueError:
        return REPO.as_posix()


def player_command() -> list[str] | None:
    own = os.environ.get("SPEAK_PLAYER")
    if own:
        return shlex.split(own)
    found = next((p for p in PLAYER if shutil.which(p[0])
                  and (MACOS_ONLY not in p or sys.platform == "darwin")), None)
    if found is None and sys.platform == "darwin" and (py := core_python()) is not None:
        # Mac without ffmpeg, say with the app only: sounddevice from the Python of the core
        # -I: with -c the working directory would otherwise stand first in sys.path, and a file
        # sounddevice.py in the project of Claude Code would be imported instead of the real one
        return [str(py), "-I", "-B", "-c", SD_PLAYER_PY]
    return found


def compute_command(args: list[str]) -> list[str]:
    """speak.sh with --deliver: on the Mac from SPEAK_REMOTE, otherwise on this device."""
    target = os.environ.get("SPEAK_REMOTE", "")
    return remote_command(target, args) if target else core_command(args)


# --- Device choice -----------------------------------------------------------------------

def devices() -> list[str]:
    return os.environ.get("SPEAK_DEVICES", "").split()


def _idle_command(device: str) -> list[str]:
    if device != HERE:
        return ["ssh", *SSH_OPTIONS, device, IDLE]
    return [sys.executable, "-c", IDLE_WIN_PY] if WINDOWS else ["/bin/sh", "-c", IDLE]


# The last choice of this process (choose_device): kind ("immediate", "all", "deadline"),
# chosen device, its idle time, begin and deadline on the monotonic clock. _STRAGGLERS holds
# after an immediate choice the queries that were not waited for; stragglers_collect clears them
_CHOICE: dict = {}
_STRAGGLERS: dict[str, subprocess.Popen] = {}


def _idle_read(run: subprocess.Popen) -> int | None:
    """Seconds from a finished query, None without a number (no ioreg, no GNOME, ssh
    failed). Read with a deadline: a ControlMaster that ssh starts on the first call, or an
    orphaned grandchild, can keep the pipe open even though the query itself ended."""
    try:
        out, _ = run.communicate(timeout=0.2)
    except subprocess.TimeoutExpired:
        _query_end(run)
        return None
    try:
        return int(out.split()[0])
    except (ValueError, IndexError):
        return None


def _query_end(run: subprocess.Popen) -> None:
    """End a query without reading: after kill a grandchild could keep holding the pipe."""
    try:
        run.kill()
    except OSError:
        pass  # already ended
    run.wait()
    if run.stdout is not None:
        run.stdout.close()


def idle_valid(value: str) -> bool:
    """Whether SPEAK_IDLE is a number of seconds from 0 on. Not nan: every comparison with it is
    false, and no answer would sound any more."""
    try:
        return 0 <= float(value) < float("inf")
    except ValueError:
        return False


def idle_limit() -> float:
    """SPEAK_IDLE in seconds, without the variable IDLE_MAX; an invalid value is reported, and
    the default applies."""
    value = os.environ.get("SPEAK_IDLE")
    if value is None:
        return IDLE_MAX
    if not idle_valid(value):
        log.error("SPEAK_IDLE=%r is not a number of seconds, %d applies", value,
                  IDLE_MAX)
        return IDLE_MAX
    return float(value)


def choose_device(candidates: list[str]) -> str | None:
    """The device with the shortest time since the last input; None if none answers or all
    have been unused for longer than SPEAK_IDLE. The devices answer in parallel. If one
    reports at most IDLE_IMMEDIATE (and at most SPEAK_IDLE), it applies immediately, and the
    other queries go on as stragglers. Otherwise the choice waits for all, a sleeping device
    costs at most DETECT_TIMEOUT. The kind of the choice is in _CHOICE."""
    _CHOICE.clear()
    _STRAGGLERS.clear()
    limit = idle_limit()
    immediate_upto = min(IDLE_IMMEDIATE, limit)
    begin = time.monotonic()
    deadline = begin + DETECT_TIMEOUT
    pending: dict[str, subprocess.Popen] = {}
    for device in candidates:
        try:
            pending[device] = _popen(_idle_command(device), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as e:
            log.error("Idle time of %s cannot be queried: %s", device, e)
    values: dict[str, int] = {}
    duration: dict[str, int] = {}  # ms until the answer, also without a number
    kind = "all"
    while pending:
        for device, run in list(pending.items()):
            if run.poll() is None:
                continue
            del pending[device]
            duration[device] = round((time.monotonic() - begin) * 1000)
            seconds = _idle_read(run)
            if seconds is not None:
                values[device] = seconds
        if pending and any(s <= immediate_upto for s in values.values()):
            kind = "immediate"
            break
        if pending and time.monotonic() >= deadline:
            kind = "deadline"
            for run in pending.values():
                _query_end(run)
            break
        if pending:
            time.sleep(DETECT_TICK)
    parts = [f"{g} {values[g]} s ({duration[g]} ms)" if g in values else f"{g} no answer "
             f"({duration[g]} ms)" for g in duration]
    if kind == "deadline":
        parts += [f"{g} no answer until the deadline" for g in pending]
    elif kind == "immediate":
        parts += ["immediate", *(f"{g} not waited for" for g in pending)]
        _STRAGGLERS.update(pending)
    _CHOICE.update(kind=kind, begin=begin, deadline=deadline, device=None, value=None)
    if not values:
        log.info("Device choice: no device answers%s", f" ({', '.join(parts)})" if parts else "")
        return None
    device, seconds = min(values.items(), key=lambda w: w[1])
    log.info("Device choice: %s", ", ".join(parts))
    chosen = device if seconds <= limit else None
    _CHOICE.update(device=chosen, value=seconds)
    return chosen


def stragglers_collect() -> None:
    """After an immediate choice collect and log the queries not waited for, until the
    deadline of the choice; if a straggler reports a shorter time than the chosen device, the
    old rule (wait for all) would have chosen it: line "missed"."""
    deadline = _CHOICE.get("deadline", 0.0)
    begin = _CHOICE.get("begin", 0.0)
    chosen, value = _CHOICE.get("device"), _CHOICE.get("value")
    while _STRAGGLERS:
        for device, run in list(_STRAGGLERS.items()):
            if run.poll() is None:
                continue
            del _STRAGGLERS[device]
            ms = round((time.monotonic() - begin) * 1000)
            seconds = _idle_read(run)
            if seconds is None:
                log.info("Device choice late: %s no answer (%d ms)", device, ms)
                continue
            log.info("Device choice late: %s %d s (%d ms)", device, seconds, ms)
            if value is not None and seconds < value:
                log.warning("Device choice immediate missed: %s %d s, chosen %s %d s", device,
                            seconds, chosen, value)
        if _STRAGGLERS and time.monotonic() >= deadline:
            for device, run in _STRAGGLERS.items():
                _query_end(run)
                log.info("Device choice late: %s no answer until the deadline", device)
            _STRAGGLERS.clear()
        elif _STRAGGLERS:
            time.sleep(DETECT_TICK)


def state_dir() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR") or str(Path.home() / ".cache")
    return Path(base) / "voicemill"


def player_lock() -> Path:
    """LOCK_FILE on this device. Not under XDG_RUNTIME_DIR: REMOTE_PLAYER comes over ssh,
    and the variable is often missing there."""
    return Path.home() / ".cache" / "voicemill" / "player.lock"


_PIPES = itertools.count()


def _pipe(to_child: bool):
    """Windows only: named pipe whose end at the child is open with FILE_FLAG_OVERLAPPED. Returns
    the own end as a file and the child's end as a file descriptor. FIRST_PIPE_INSTANCE and
    a single instance: no other process can connect in between."""
    import _winapi
    name = rf"\\.\pipe\voicemill-{os.getpid()}-{next(_PIPES)}"
    # PIPE_ACCESS_OUTBOUND and FILE_FLAG_FIRST_PIPE_INSTANCE are missing in _winapi
    direction = 0x2 if to_child else _winapi.PIPE_ACCESS_INBOUND
    own = _winapi.CreateNamedPipe(name, direction | 0x00080000, 0, 1, 65536, 65536, 0,
                                  _winapi.NULL)
    try:
        child = _winapi.CreateFile(name, _winapi.GENERIC_READ if to_child else _winapi.GENERIC_WRITE,
                                   0, _winapi.NULL, _winapi.OPEN_EXISTING,
                                   _winapi.FILE_FLAG_OVERLAPPED, _winapi.NULL)
    except OSError:
        _winapi.CloseHandle(own)
        raise
    file = os.fdopen(msvcrt.open_osfhandle(own, os.O_WRONLY if to_child else os.O_RDONLY),
                     "wb" if to_child else "rb")
    return file, msvcrt.open_osfhandle(child, os.O_RDONLY if to_child else os.O_WRONLY)


def _popen(command: list[str], **options) -> subprocess.Popen:
    """subprocess.Popen, bytes only. On Windows ssh gets named pipes instead of anonymous pipes:
    the ssh of Windows (OpenSSH 9.5) reads nothing from an anonymous pipe and does not end at
    it, not in Git Bash either. At a pipe with FILE_FLAG_OVERLAPPED, as sshd creates it, it
    ends after a tenth of a second (measured on Stimmwerk on 2026-11-30); NUL works as is."""
    if not (WINDOWS and command and Path(command[0]).stem.lower() == "ssh"):
        return subprocess.Popen(command, **options)
    own: dict = {}
    foreign: list[int] = []
    try:
        for name in ("stdin", "stdout", "stderr"):
            if options.get(name) == subprocess.PIPE:
                own[name], options[name] = _pipe(name == "stdin")
                foreign.append(options[name])
        process = subprocess.Popen(command, **options)
    except BaseException:
        for file in own.values():
            file.close()
        raise
    finally:
        for fd in foreign:
            os.close(fd)
    for name, file in own.items():
        setattr(process, name, file)
    return process


def _execute(command: list[str], payload: bytes | None,
             deadline: float) -> subprocess.CompletedProcess:
    """Like subprocess.run with capture_output, via _popen; TimeoutExpired after the deadline."""
    process = _popen(command, stdin=subprocess.DEVNULL if payload is None else subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    with process:
        try:
            out, error = process.communicate(payload, timeout=deadline)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
    return subprocess.CompletedProcess(command, process.returncode, out, error)


def _playing_path() -> Path:
    """Windows only: PID of the background process that is playing here right now. A holder
    with player.lock does not exist there (LOCK_PY needs fcntl and signals); the stop word
    without own output, the keyboard shortcut and the mute switch find the player via this
    file."""
    return state_dir() / "playing"


def _lock(file, at_most: float | None = None) -> None:
    """Exclusive lock on an open file; waits until it is free, with at_most only that many
    seconds (then TimeoutError). msvcrt locks the first byte, and its LK_LOCK would give up after
    ten seconds, hence in rounds."""
    if not WINDOWS and at_most is None:
        fcntl.flock(file, fcntl.LOCK_EX)
        return
    end = None if at_most is None else time.monotonic() + at_most
    while True:
        try:
            if WINDOWS:
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except OSError as e:
            if end is not None and time.monotonic() >= end:
                raise TimeoutError(f"{file.name} has been locked for {at_most:g} seconds, "
                                   "presumably by a second call") from e
            time.sleep(0.2 if at_most is None else 0.05)


def _alone(name: str) -> IO[str]:
    """Lock over reading, changing and writing a file that the menu of the app and other sessions
    change too: otherwise the earlier writer would lose its change, and both would report success.
    Applies until the caller closes the file (with). It lies next to player.lock and not next to
    the file changed, whose folder is often a repo with dotfiles."""
    path = player_lock().with_name(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    file = open(path, "w", encoding="utf-8")
    try:
        _lock(file, LOCK_WAIT)
    except BaseException:
        file.close()
        raise
    return file


def _no_window() -> dict:
    """Popen options for a short call from the hook: on Windows without a console window,
    which would otherwise flash at every stop or status."""
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}


def _background() -> dict:
    """Popen options for a process that outlives the hook and can be ended with its children.
    On Windows without a console window: otherwise one would flash at every answer, also for
    ssh and ffplay, which inherit the hidden console."""
    if WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP
                | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def _group_end(pid: int) -> None:
    """End a process with its children (ssh, player). On Windows there is no process group
    for signals; taskkill /T ends the tree."""
    if not WINDOWS:
        os.killpg(pid, signal.SIGTERM)
        return
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=STOP_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("taskkill for %d failed: %s", pid, e)


def _playing_end() -> None:
    """Windows only: end what is playing here right now (_playing_path). Waiting ones stay."""
    try:
        pid, start_time = _playing_path().read_text(encoding="utf-8").split()[:2]
        if _is_ours(int(pid), start_time):
            _group_end(int(pid))
            # taskkill leaves the process no finally; its marker would stay otherwise
            for marker in state_dir().glob(f"running-*-{pid}"):
                marker.unlink(missing_ok=True)
    except (OSError, ValueError):
        return
    _playing_path().unlink(missing_ok=True)


def _ident(source: str) -> str:
    return hashlib.sha256(source.encode()).hexdigest()[:16] if source else "none"


def playback_start(args: list[str], text: str, source: str, entry_id: str = "",
                   priority: bool = False, fixed: str = "", supersede: int = 0,
                   interim: int = 0, result: dict | None = None,
                   subagent: bool = False) -> None:
    """Hand the playback to a process of its own in a session of its own and return: a hook
    that ran until the end of the output would run into the time limit of Claude Code.
    entry_id names the entry in the history in which the process notes a silent answer.
    play appends priority, fixed, supersede, interim, result and subagent only where it calls the
    speak.sh of this device."""
    log_path = playback_log()
    if _CLOCK is not None:
        _CLOCK.mark("before_popen")
    with open(log_path, "a", encoding="utf-8") as log_file:
        child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "play"],
                                 stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                 stderr=log_file, **_background())
    child.stdin.write(json.dumps({"args": args, "text": text, "source": source,
                                  "entry_id": entry_id, "priority": priority, "fixed": fixed,
                                  "supersede": supersede, "interim": interim,
                                  "result": result, "subagent": subagent,
                                  "chain": _CLOCK.chain if _CLOCK is not None else ""}).encode())
    child.stdin.close()
    if _CLOCK is not None:
        _CLOCK.mark("handover")


def interim_outdated(job: dict) -> bool:
    """Whether job is an interim sentence that should no longer sound: older than INTERIM_MAX, or
    another hook has spoken a marker of this session since (spoken_record), so Claude has moved
    on. Where the service here plays, it checks that in its own queue (--interim); this applies to
    the way there and to other devices."""
    ms = job.get("interim")
    if not isinstance(ms, int) or isinstance(ms, bool) or ms <= 0:
        return False
    if time.time() * 1000 - ms > INTERIM_MAX * 1000:
        return True
    try:
        return _spoken_path(str(job.get("source") or "")).stat().st_mtime * 1000 > ms
    except OSError:
        return False


def play(job: dict) -> int:
    """In the background process: choose the device, wait in line, then lead the delivered
    sound into the player. The marker with the own PID lets the prompt hook end this process
    together with ssh and player; they fall into the same process group. With wait in the job it
    returns only after the end even when the service here plays itself, and writes one line of JSON
    to stdout: outcome is played, silent, project (project muted or not in the solo) or aborted.
    Without this line a stop has ended it."""
    global _CLOCK
    target = os.environ.get("SPEAK_REMOTE", "")
    dir = state_dir()
    dir.mkdir(parents=True, exist_ok=True)
    marker = dir / f"running-{_ident(job.get('source', ''))}-{os.getpid()}"
    if WINDOWS:
        marker.write_text(_me(), encoding="utf-8")
    else:
        marker.touch()
    begin = time.monotonic()
    log.info("Job: %d characters", len(job.get("text", "")))
    # Measuring points only with the ID of a hook; replay and history do not measure
    chain = job.get("chain")
    clock = _CLOCK = (Stopwatch(chain) if isinstance(chain, str) and CHAIN_ID.fullmatch(chain)
                      else None)
    if clock is not None:
        clock.mark("begin")  # after the start of Python, import and stdin of this process
    status: dict = {}

    def report(path: str) -> None:
        """The line of this process, once: right after the handover or at the exit."""
        if clock is not None and not clock.written:
            clock.written = True
            clock.line("play", path=path, device=status.get("device"), choice=status.get("choice"))

    if clock is not None and not WINDOWS:
        def ended(signum, frame):
            # playback_stop ends this process also while waiting for the device choice or for
            # playback.lock; then there would be no line otherwise. Ends right after that as
            # without the handler, without further finally blocks
            report("ended")
            os._exit(128 + signal.SIGTERM)
        signal.signal(signal.SIGTERM, ended)
    # Fixed part for the stock, only to the speak.sh of this device (render)
    fixed = str(job.get("fixed") or "")
    fixed = ["--fixed", fixed] if fixed and not WINDOWS else []
    wait = job.get("wait") is True
    ending = "aborted"
    try:
        device = None
        if devices():
            device = choose_device(devices())
            status["device"] = device or "none"
            status["choice"] = _CHOICE.get("kind")
            if clock is not None:
                clock.mark("devices")
            if device is None:
                log.info("no device in use, the answer stays silent")
                history_silent(str(job.get("entry_id") or ""), SILENT_NO_DEVICE)
                report("no_device")
                ending = "silent"
                return 0
        if device in (None, HERE) and muted_since() is not None:
            # If another device plays, its holder (LOCK_PY) checks its own file
            log.info("muted, the answer stays silent")
            history_silent(str(job.get("entry_id") or ""), SILENT_MUTE)
            report("silent")
            ending = "silent"
            return 0
        if interim_outdated(job):
            log.info("Interim sentence outdated, it is dropped")
            report("outdated")
            return 0
        if wait and device in (None, HERE) and not target and not WINDOWS:
            ending = _here_await(job)
            return 0
        if device == HERE and not target and not WINDOWS:
            # If this device computes and plays, the service plays itself as without device choice.
            # On Windows the service never plays itself; there it delivers to the player below
            priority = ["--priority"] if job.get("priority") is True else []
            # Only here: over --deliver an older speak.sh would abort at the option, and audio
            # that already lies in the buffer on another device the service would not stop
            ms = job.get("supersede")
            supersede = (["--supersede", str(ms)] if isinstance(ms, int)
                         and not isinstance(ms, bool) and ms > 0 else [])
            interim = (["--interim", str(job["interim"])] if job.get("interim")
                       else [])
            if clock is not None:
                clock.mark("call")
            subagent = ["--subagent"] if job.get("subagent") is True else []
            rc = invoke([*job["args"], *priority, *supersede, *subagent, *interim,
                         *_id_option(str(job.get("entry_id") or "")),
                         *result_options(job.get("result")), *fixed, "-"],
                        job["text"])
            if clock is not None:
                clock.mark("accepted")
            if rc == 0:
                log.info("handed to the service here")
                report("here")
            elif rc in (MUTED_PROJECT_RC, SOLO_RC):
                report("silent")
                _project_silent_note(str(job.get("entry_id") or ""), rc)
                return 0
            else:
                report("error")
            return rc
        player = player_command() if device in (None, HERE) else ["ssh", *SSH_OPTIONS, device,
                                                                   REMOTE_PLAYER]
        if not player:
            log.error("no player (paplay, pw-play, aplay, ffmpeg, ffplay, sounddevice, "
                      "SPEAK_PLAYER)")
            report("error")
            return 1
        name = player[0]
        if device in (None, HERE) and not WINDOWS:
            # The same lock as REMOTE_PLAYER: if another computer plays over ssh on this
            # device, both stay in line, and a stop word hits the holder here.
            # Not on Windows: no computer plays there over ssh, REMOTE_PLAYER is sh
            player = [sys.executable, "-c", LOCK_PY, str(player_lock()), *player]
        with open(dir / "playback.lock", "w") as lock:
            # Two sessions on this device: the Mac delivers faster than the player plays,
            # and both answers would otherwise sound over each other
            _lock(lock)
            if clock is not None:
                clock.mark("lock")
            if interim_outdated(job):  # waiting for the lock often takes longest
                log.info("Interim sentence outdated, it is dropped")
                report("outdated")
                return 0
            if WINDOWS:
                _playing_path().write_text(_me(), encoding="utf-8")
            log.info("Playback on %s, computed on %s", device or HERE, target or HERE)
            # Without SPEAK_REMOTE compute_command calls the speak.sh of this device; only there
            # the ID of the chain goes, a service on another device logs there
            os.environ.pop(INTERIM_VARIABLE, None)
            if job.get("interim"):
                os.environ[INTERIM_VARIABLE] = str(job["interim"])
            if clock is not None:
                clock.mark("call")
            ssh = _popen(compute_command([*job["args"], *([] if target else fixed),
                                          "--deliver", "-"]),
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         env=clock.environment() if clock is not None and not target else None)
            if clock is not None:
                clock.mark("accepted")
            report("deliver")
            outcome = "error"
            workers = []
            if WINDOWS and player[0] == "ssh":
                # The ssh to the device needs a named pipe itself on Windows (_popen); the
                # end of ssh.stdout here is none. A worker passes the sound on
                player_proc = _popen(player, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
                workers.append(_pass_through(ssh.stdout, player_proc.stdin))
            else:
                player_proc = subprocess.Popen(player, stdin=ssh.stdout, stderr=subprocess.PIPE)
                ssh.stdout.close()  # only the player reads; if it ends, ssh gets SIGPIPE
            workers += [_forward(ssh.stderr, f"Compute on {target or HERE}"),
                        _forward(player_proc.stderr, f"Player on {device or HERE}")]
            try:
                try:
                    ssh.stdin.write(job["text"].encode())
                    ssh.stdin.close()
                except BrokenPipeError:
                    pass
                deadline = LIMIT_BASE + LIMIT_PER_CHAR * len(job["text"])
                # SIGTERM first: the holder of the lock then ends its player and frees the
                # recording, a SIGKILL would leave a hung player without a lock behind
                if not _wait(player_proc, deadline, grace=2):
                    log.error("Playback on %s aborted after %d s (upper limit)",
                              device or HERE, deadline)
                    outcome = "upper_limit"
                    _wait(ssh, 0)
                    return 0
                if not _wait(ssh, RUN_ON):
                    log.error("speak.sh on %s did not end %d s after the player, ended",
                              target or HERE, RUN_ON)
                    return 0
                # If the player ends early, ssh dies of SIGPIPE; no error of the Mac. A muted
                # project and solo first: then no sound came, and a player that fails on empty
                # input is no error
                if ssh.returncode == PAUSE_RC:
                    outcome = ending = "silent"
                    log.info("The service paused too long, the answer stays silent")
                    history_silent(str(job.get("entry_id") or ""), SILENT_PAUSE)
                elif ssh.returncode in (MUTED_PROJECT_RC, SOLO_RC):
                    outcome = "silent"
                    ending = "project"
                    _project_silent_note(str(job.get("entry_id") or ""), ssh.returncode)
                elif player_proc.returncode == MUTE_RC:
                    outcome = "muted"
                    ending = "silent"
                    log.info("%s is muted, the answer stays silent", device or HERE)
                    history_silent(str(job.get("entry_id") or ""), SILENT_MUTE)
                elif player_proc.returncode == HEADPHONES_RC:
                    outcome = "headphones"
                    ending = "silent"
                    log.info("%s speaks only with headphones, and there were none; the answer "
                             "stays silent", device or HERE)
                    history_silent(str(job.get("entry_id") or ""), SILENT_HEADPHONES)
                elif player_proc.returncode == 0 and ssh.returncode != 0:
                    log.error("speak.sh on %s ended with %s", target or HERE, ssh.returncode)
                elif player_proc.returncode != 0:
                    log.error("Player %s ended with %s", name, player_proc.returncode)
                else:
                    outcome = "done"
                    ending = "played"
                    log.info("Playback on %s done after %.1f s", device or HERE,
                             time.monotonic() - begin)
            finally:
                for worker in workers:
                    worker.join(timeout=2)
                if clock is not None:
                    clock.mark("done")
                    clock.line("done", outcome=outcome, device=status.get("device"),
                               choice=status.get("choice"))
    finally:
        # An exit without its own line, such as an exception before the handover
        report("error")
        marker.unlink(missing_ok=True)
        if wait:
            print(json.dumps({"outcome": ending}), flush=True)
        if WINDOWS:
            try:
                if _playing_path().read_text(encoding="utf-8") == _me():
                    _playing_path().unlink()
            except OSError:
                pass
        # Last and without a mark: the sound is handed over or played, a stop word no longer
        # needs this process. Waits at most until the deadline of the choice
        stragglers_collect()
    return 0


def _here_await(job: dict) -> str:
    """Job with --wait to the service of this device; returns the outcome for play. The service
    then reports how much sound was heard and whether it broke off. invoke is no use for that: it
    gives up after TIMEOUT while the service goes on speaking. A pause does not count towards the
    upper limit, it has its own in the service."""
    deadline = LIMIT_BASE + LIMIT_PER_CHAR * len(job["text"])
    try:
        run = subprocess.Popen(core_command([*job["args"], "--wait", "-"]),
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, encoding="utf-8",
                               **_no_window())
    except OSError as e:
        log.error("speak.sh failed: %s", e)
        return "aborted"
    text: str | None = job["text"]
    with run:
        while True:
            try:
                out, error = run.communicate(text, timeout=WAIT_TICK)
                break
            except subprocess.TimeoutExpired:
                text = None  # is on its way already
                if not service_paused():
                    deadline -= WAIT_TICK
                if deadline <= 0:
                    log.error("Playback not done in time, stopped (upper limit)")
                    run.kill()
                    # Otherwise it would sound later after all
                    invoke(["--stop", "--source", job["source"]])
                    return "aborted"
    if run.returncode in (MUTED_PROJECT_RC, SOLO_RC):
        return "project"
    if run.returncode != 0:
        log.error("speak.sh: %s", error.strip() or f"Exit {run.returncode}")
        return "aborted"
    try:
        result = json.loads(out.strip().splitlines()[-1])
        if result.get("silent") == SILENT_HEADPHONES:
            return "silent"
        heard = result.get("aborted") is False and float(result.get("audio_s") or 0) > 0
    except (ValueError, IndexError, AttributeError, TypeError):
        heard = False
    return "played" if heard else "aborted"


def _id_option(entry_id: str) -> list[str]:
    """The service of this device notes in the history when the answer expires in a pause. Only for
    it: an older speak.sh on another device would abort at the option."""
    return ["--history-id", entry_id] if entry_id else []


def service_paused() -> bool:
    """Whether the service of this device pauses right now, by its state file: reading it costs no
    process. If it is missing or its process no longer lives, no."""
    file = Path(os.environ.get("SPEECH_SERVICE_SOCKET") or SERVICE_SOCKET).with_suffix(".state")
    try:
        state = json.loads(file.read_text(encoding="utf-8"))
        if not any(field in state for field in PAUSE_FIELDS):
            return False
        os.kill(int(state["pid"]), 0)
    except PermissionError:
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return True


def _forward(stream, name: str) -> threading.Thread:
    """Messages of ssh or the player with the time into the log, instead of raw on stderr."""
    def read() -> None:
        with stream:
            for line in stream:
                text = line.decode(errors="replace").rstrip()
                if text:
                    log.warning("%s: %s", name, text)
    worker = threading.Thread(target=read, daemon=True)
    worker.start()
    return worker


def _pass_through(source, target) -> threading.Thread:
    """Bytes from source to target until one side ends; closes both."""
    def pass_on() -> None:
        try:
            while block := source.read1(65536):
                target.write(block)
                target.flush()
        except OSError:
            pass  # the player ended early
        finally:
            for file in (source, target):
                try:
                    file.close()
                except OSError:
                    pass
    worker = threading.Thread(target=pass_on, daemon=True)
    worker.start()
    return worker


def _wait(process: subprocess.Popen, deadline: float, grace: float = 0) -> bool:
    """Wait for the end; after the deadline end the process and return False. With grace
    first SIGTERM and that many seconds of time, then SIGKILL."""
    try:
        process.wait(timeout=deadline)
        return True
    except subprocess.TimeoutExpired:
        if grace:
            process.terminate()
            try:
                process.wait(timeout=grace)
                return False
            except subprocess.TimeoutExpired:
                pass
        process.kill()
        process.wait()
        return False


def playback_stop(source: str) -> int:
    """End running and waiting playbacks of this source on this device; returns how many
    markers there were."""
    markers = list(state_dir().glob(f"running-{_ident(source)}-*"))
    for marker in markers:
        try:
            pid = int(marker.name.rsplit("-", 1)[1])
            # On Windows the marker also names the start time (_me)
            start_time = marker.read_text(encoding="utf-8").split()[1:2] if WINDOWS else []
            if _is_ours(pid, *start_time):
                _group_end(pid)
        except (ValueError, OSError):
            pass
        marker.unlink(missing_ok=True)
    return len(markers)


def _start_time(pid: int) -> int | None:
    """Windows only: start time of a process (FILETIME), None if it does not exist."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(wintypes.HANDLE(handle),
                                      *(ctypes.byref(t) for t in times)):
            return None
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    finally:
        kernel.CloseHandle(wintypes.HANDLE(handle))


def _me() -> str:
    """Windows only: content of marker and _playing_path, PID and start time of this process."""
    return f"{os.getpid()} {_start_time(os.getpid())}\n"


def _is_ours(pid: int, start_time: str = "") -> bool:
    """Protection against a reused PID after a crash: the process must still be this
    script. Under Linux that is in /proc, under macOS ps answers. On Windows the marker
    names the start time of the process (_me), and it must still have it."""
    if WINDOWS:
        return bool(start_time) and start_time == str(_start_time(pid))
    cmdline = Path(f"/proc/{pid}/cmdline")
    if cmdline.exists():
        try:
            return b"claude_speak" in cmdline.read_bytes()
        except OSError:
            return False
    try:
        out = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True,
                             timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return True  # without ps only the marker remains
    return b"claude_speak" in out.stdout


def is_stop_word(prompt: str) -> bool:
    """Input that consists only of a stop word; case and punctuation do not count, so that it
    also works by dictation ("Shh."). A letter that stands three or more times counts as two:
    speech recognition also writes "Shhh!"."""
    word = re.sub(r"\W+", "", prompt.casefold())
    return re.sub(r"(.)\1{2,}", r"\1\1", word) in STOP_WORDS


def _stop_here(args: list[str], deadline: float) -> str:
    """speak.sh --stop with --else-current; returns what the service hit."""
    try:
        run = subprocess.run(core_command(["--stop", *args]), text=True, encoding="utf-8",
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=deadline,
                             **_no_window())
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("speak.sh failed: %s", e)
        return ""
    if run.returncode != 0:
        log.error("speak.sh: %s", run.stderr.strip())
    return run.stdout.strip()


def stop_devices() -> list[str]:
    """Devices for the stop word. Only the stop hook needs the device choice, therefore
    SPEAK_DEVICES often stands only before it; if the variable is missing in the prompt hook,
    its value from settings.json counts."""
    if "SPEAK_DEVICES" in os.environ and "SPEAK_DEVICES" not in FROM_FILE:
        return devices()
    # As in the stop hook, the settings file counts only after settings.json
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return devices()
        environment, _, prefixes = hooks_read(data)
    except (OSError, ValueError, AttributeError, TypeError):
        return devices()
    return {**environment, **prefixes.get("Stop", {})}.get(
        "SPEAK_DEVICES", os.environ.get("SPEAK_DEVICES", "")).split()


def stop_others(extra: list[tuple[str, list[str]]] | None = None,
                end: float | None = None, here: bool = True) -> None:
    """Stop word while nothing runs for the own session: end what is playing right now, that
    is here and on every device of the device choice the player that holds the lock. Waiting
    ones stay. extra are commands (target, command) that run at the same time as those for the
    devices; end is the moment (time.monotonic) by which all must be done. Without here the
    lock on this device stays untouched."""
    commands = [(g, ["ssh", *SSH_OPTIONS, g, REMOTE_STOP]) for g in stop_devices() if g != HERE]
    if here and WINDOWS:
        _playing_end()
    elif here and player_lock().is_file():
        # Also without "here" in the device choice: another session or another computer
        # can play here
        commands.insert(0, (HERE, [sys.executable, "-c", STOP_PY, str(player_lock())]))
    runs = []
    for device, command in [*commands, *(extra or [])]:
        try:
            runs.append((device, subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                                  stdout=subprocess.DEVNULL,
                                                  stderr=subprocess.DEVNULL)))
        except OSError as e:
            log.error("Stop on %s cannot be started: %s", device, e)
    # In parallel, so that a sleeping device does not hold up the others
    end = time.monotonic() + STOP_TIMEOUT if end is None else end
    for device, run in runs:
        if not _wait(run, max(0.0, end - time.monotonic())):
            log.error("Stop on %s not done in time, aborted", device)


def output_stop(session: str, source: list[str], remote: str,
                foreign: bool = False) -> None:
    """End the output of the own session. With foreign (stop word) and without own output
    what is playing right now, even if it comes from another session or another computer; playing
    missed answers then ends entirely."""
    if foreign:
        missed_end()
    # With device choice the playback may run as a background process; without a marker
    # this costs only a look into the directory
    own = playback_stop(session)
    else_current = foreign and bool(source) and not own
    if not remote:
        if not else_current:
            invoke(["--stop", *source])
            return
        # One deadline for both: the prompt hook has ten seconds. The service here otherwise
        # replies in a third of a second, the devices get the rest
        end = time.monotonic() + STOP_TIMEOUT
        hit = _stop_here([*source, "--else-current"], STOP_TIMEOUT / 2)
        if hit != "own":
            # If the service played ("current"), it held the lock here, and whoever takes it
            # after the abort only waited. Without a usable lock file the service plays without
            # it, and a simultaneous player here would stay; that is in its log
            stop_others(end=end, here=hit != "current")
        return
    if else_current:
        # The Mac at the same time as the devices: one after another, a sleeping device plus
        # ssh to the Mac did not fit into the ten seconds of the prompt hook
        stop_others([(remote, remote_command(remote, ["--stop", *source,
                                                      "--else-current"]))])
        return
    # Fall silent here first, that is immediate; then abort the job on the Mac. Without a
    # marker nothing runs for this session, not there either: the background process lives
    # until ssh ends. ssh on every stop would otherwise cost the setup, with a sleeping Mac up
    # to the ConnectTimeout
    if not own:
        return
    try:
        _execute(remote_command(remote, ["--stop", *source]), None, STOP_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("Stop on %s failed: %s", remote, e)


def key_stop() -> int:
    """Keyboard shortcut: end what is playing on this device. That is the holder of the lock
    (REMOTE_PLAYER, remote mode, "Replay") and, where the service plays itself, its job.
    Waiting answers stay, as with the stop word without own output; playing missed answers ends
    entirely."""
    missed_end()
    # The service first, as with the stop word: if its answer waits for the lock, an ended
    # holder frees it, and a stop after that would hit the waiting answer. A source without
    # jobs: this way --else-current hits only what the service plays itself. Without a
    # Python for the service (.venv in the clone, Python in the bundle of the app) none runs
    # here, say on a device that only plays
    if WINDOWS:
        _playing_end()
        return 0
    hit = ""
    if core_python() is not None:
        hit = _stop_here(["--source", KEY_SOURCE, "--else-current"], STOP_TIMEOUT)
    lock = player_lock()
    # If the service played, it held the lock; the next holder in it only waited. Without
    # a usable lock file the service plays without it (warning in its log)
    if lock.exists() and hit != "current":
        try:
            subprocess.run([sys.executable, "-c", STOP_PY, str(lock)], timeout=STOP_TIMEOUT,
                           stdin=subprocess.DEVNULL, capture_output=True)
        except (OSError, subprocess.TimeoutExpired) as e:
            log.error("Lock cannot be checked: %s", e)
    return 0


def key_pause() -> int:
    """Keyboard shortcut: pause what the service of this device plays and what waits there, or
    speak on with the sentence it had begun. A device without its own service cannot do that: there
    the sound already lies in the player. The sentence goes to stdout, a refusal to stderr, with
    exit 1."""
    if WINDOWS or core_python() is None:
        log.error("The pause exists only on a device whose speech service plays itself")
        return 1
    try:
        run = subprocess.run(core_command(["--pause-toggle"]), text=True, encoding="utf-8",
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("speak.sh failed: %s", type(e).__name__)
        return 1
    if run.returncode != 0:
        # The last line without the time with which speech_service.py writes it
        line = (run.stderr.strip().splitlines() or [f"Exit {run.returncode}"])[-1]
        log.error("%s", re.sub(r"^\d\d:\d\d:\d\d ", "", line))
        return 1
    print(run.stdout.strip())
    return 0


def replay() -> int:
    """Keyboard shortcut: the last answer this device played, once more, under the same
    lock. Returns at once; the player runs in a session of its own."""
    if WINDOWS:
        # The sound is recorded by the holder of player.lock (LOCK_PY), which does not exist there
        log.error("Replay does not exist on Windows")
        return 1
    sound = player_lock().with_name(LAST_PCM)
    # A Shortcuts app starts without Homebrew in PATH, like ssh (REMOTE_PATH)
    os.environ["PATH"] = os.environ.get("PATH", "") + REMOTE_BIN
    player = player_command()
    if not sound.exists():
        log.error("No answer played on this device yet (%s missing)", sound)
        return 1
    if not player:
        log.error("no player (paplay, pw-play, aplay, ffmpeg, ffplay, sounddevice, "
                  "SPEAK_PLAYER)")
        return 1
    if muted_since() is not None:
        # The holder would not play anyway; this way the shortcut says so
        log.error("This device is muted, /speak unmute lifts it")
        return 1
    if service_paused():
        # The player would otherwise wait for the lock that the service holds in the pause
        log.error("%s", IN_THE_PAUSE)
        return 1
    if (reason := headphones_missing()) is not None:
        # The holder checks it once more; this way the shortcut says so
        log.error("%s", reason)
        return 1
    try:
        with open(sound, "rb") as payload, open(playback_log(), "a") as log_file:
            # An intermediate process waits for LOCK_PY: if its parent process ended, it would
            # take that for an ended ssh and give up
            subprocess.Popen([sys.executable, "-c",
                              "import subprocess, sys; sys.exit(subprocess.call(sys.argv[1:]))",
                              sys.executable, "-c", LOCK_PY, str(player_lock()), *player],
                             stdin=payload, stdout=subprocess.DEVNULL, stderr=log_file,
                             start_new_session=True)
    except OSError as e:
        log.error("Replay cannot be started: %s", e)
        return 1
    return 0


# --- File mode on a device without MLX ----------------------------------------------------

def file_dir() -> Path:
    """Location as FILE_DIR in the service (speech_service.py); on Linux in the cache following XDG."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "voicemill" / "files"
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "voicemill" / "files"


def _from_settings() -> None:
    """Variables from settings.json into the environment: env, then the prefix before the stop
    hook. Claude calls file via Bash, and the prefix is missing there. As in the hook it comes
    before the settings file, but not before a real environment variable. Claude Code also
    sets env from settings.json in the shell; a value equal to env therefore does not count
    as real, and the prefix comes before it as in the hook."""
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return
        environment, _, prefixes = hooks_read(data)
    except (OSError, ValueError, AttributeError, TypeError):
        return
    for name, value in {**environment, **prefixes.get("Stop", {})}.items():
        if (name not in os.environ or name in FROM_FILE
                or os.environ[name] == environment.get(name)):
            try:
                os.environ[name] = value
            except ValueError:
                log.error("settings.json: %s contains a null character", name)


def _file_store(pcm: bytes) -> Path:
    """PCM as MP3 in file_dir(), without ffmpeg as WAV; files older than FILE_AGE disappear
    in the process, as in the service."""
    dir = file_dir()
    dir.mkdir(parents=True, exist_ok=True)
    try:
        dir.chmod(0o700)  # the files contain Claude's answers
    except OSError as e:
        log.warning("Permissions of %s not set: %s", dir, e)
    limit = time.time() - FILE_AGE
    for old in dir.glob("speak-*"):
        try:
            if old.stat().st_mtime < limit:
                old.unlink(missing_ok=True)
        except OSError:
            pass  # a second call was faster; an old file does not hold up the new one
    target = dir / f"speak-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.mp3"
    # REMOTE_BIN separates with : and is meant for Homebrew; on Windows it would spoil the last entry
    search_path = os.environ.get("PATH", "") + ("" if WINDOWS else REMOTE_BIN)
    ffmpeg = shutil.which("ffmpeg", path=search_path)
    if ffmpeg:
        try:
            subprocess.run([ffmpeg, "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1",
                            "-i", "pipe:0", "-b:a", "64k", "-y", str(target)],
                           input=pcm, capture_output=True, check=True, timeout=60)
            return target
        except (OSError, subprocess.SubprocessError) as e:
            log.warning("No MP3 (%s), storing WAV", e)
            target.unlink(missing_ok=True)  # an aborted ffmpeg leaves half an MP3 behind
    target = target.with_suffix(".wav")
    import wave
    with wave.open(str(target), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm)
    return target


def file_command(arguments: list[str]) -> int:
    """For /speak file on a device without .venv: fetch the sound from the computer in SPEAK_REMOTE
    (speak.sh --deliver, as in remote mode), store it here as a file and print the path. Not a
    hook but a command that Claude reads: errors as one sentence on stderr, exit 1. speak.sh
    calls it with --file when there is no environment there, and on Windows always: without
    SPEAK_REMOTE the service here computes there, if setup.sh ran."""
    _from_settings()
    parser = argparse.ArgumentParser(prog="claude_speak.py file",
                                     description="Store the spoken version as a file")
    parser.add_argument("-v", "--voice", default=os.environ.get("SPEAK_VOICE", VOICE))
    parser.add_argument("-t", "--tempo", default=os.environ.get("SPEAK_TEMPO", TEMPO))
    parser.add_argument("--louder", default=os.environ.get("SPEAK_LOUDER", LOUDER))
    parser.add_argument("--file", action="store_true", help=argparse.SUPPRESS)  # speak.sh
    parser.add_argument("text", nargs="?", help="text, - or empty for stdin")
    try:
        args = parser.parse_args(arguments)
    except SystemExit as e:
        return 0 if e.code == 0 else 1
    text = sys.stdin.read() if args.text in (None, "-") else args.text
    if not text.strip():
        log.error("No text")
        return 1
    target = os.environ.get("SPEAK_REMOTE", "")
    if not target and not (WINDOWS and core_python() is not None):
        log.error("No computer to compute: SPEAK_REMOTE is missing in the environment, in %s "
                  "and in %s; on a Mac with Apple Silicon or on Linux with an NVIDIA card run "
                  "./setup.sh first",
                  config_path(), settings_path())
        return 1
    deadline = LIMIT_BASE + LIMIT_PER_CHAR * len(text)
    os.environ[WHOLE_VARIABLE] = "1"
    try:
        run = _execute(compute_command(["-v", args.voice, "-t", args.tempo,
                                        "--louder", args.louder, "--deliver", "-"]),
                       text.encode(), deadline)
    except subprocess.TimeoutExpired:
        log.error("%s delivered no complete sound after %d s", target or HERE, deadline)
        return 1
    except OSError as e:
        log.error("Computing on %s cannot be started: %s", target or HERE, e)
        return 1
    error = run.stderr.decode("utf-8", "replace").strip().splitlines()
    if run.returncode != 0 or not run.stdout:
        reason = error[-1] if error else f"exit {run.returncode}, no sound"
        log.error("No sound from %s: %s", target or HERE, reason)
        return 1
    try:
        path = _file_store(run.stdout)
    except OSError as e:
        log.error("File not written: %s", e)
        return 1
    print(path)
    return 0


# --- Mute switch for all sessions ----------------------------------------------------------

def _mute_deadline(content: str) -> int | None:
    """Deadline from the second line of the file MUTE (seconds since 1970); None if it names
    none or the line does not consist of digits only. Both mean: muted without a deadline. The
    same rule as in LOCK_PY, REMOTE_PLAYER, speech_service.py and the app; int() alone would
    also take "-5" or "1_000"."""
    line = (content.splitlines()[1:2] or [""])[0].strip()
    return int(line) if line and not line.strip("0123456789") else None


def mute_read() -> tuple[float, int | None] | None:
    """Start and deadline of the mute switch, without changing anything; None without a file.
    The start is 0.0 if the file names none. A file that is there but not readable counts as
    muted without a deadline: that is the direction the user wanted."""
    try:
        content = player_lock().with_name(MUTE).read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:
        return 0.0, None
    try:
        since = float((content.splitlines()[:1] or [""])[0])
    except ValueError:
        since = 0.0
    return since, _mute_deadline(content)


def _clear_expired(file: Path) -> None:
    """Delete the file MUTE with an expired deadline, for readers that do not know the deadline
    (older hooks, the app before v0.8.0). First under its own name: if a /speak mute puts a new
    file there in between, it comes back instead of getting lost."""
    old = file.with_name(f"{MUTE}.old.{os.getpid()}")
    try:
        os.rename(file, old)
    except OSError:
        return  # gone already or not to be grasped; the next reader tries again
    try:
        deadline = _mute_deadline(old.read_text(encoding="utf-8", errors="replace"))
        if deadline is not None and deadline <= time.time():
            old.unlink()
        else:
            os.replace(old, file)
    except OSError as e:
        log.error("Mute switch not cleared away: %s", e)


def muted_since() -> float | None:
    """Since when this device is muted (seconds since 1970); 0.0 if the file names no time,
    None if it is not muted. If the deadline is over, it is no longer muted, and the file
    disappears (_clear_expired). check reads with mute_read and changes nothing."""
    read = mute_read()
    if read is None:
        return None
    since, deadline = read
    if deadline is not None and deadline <= time.time():
        _clear_expired(player_lock().with_name(MUTE))
        return None
    return since


def _since(seconds: float) -> str:
    return f" since {time.strftime('%Y-%m-%d %H:%M', time.localtime(seconds))}" if seconds else ""


def _until_text(deadline: int, now: float | None = None) -> str:
    """"until 17:30", "until tomorrow 07:00", otherwise with a date; in the local time of this
    device."""
    now = time.time() if now is None else now
    target, today = time.localtime(deadline), time.localtime(now)
    hhmm = time.strftime("%H:%M", target)
    if target[:3] == today[:3]:
        return f"{MUTE_UNTIL} {hhmm}"
    tomorrow = time.localtime(time.mktime((today.tm_year, today.tm_mon, today.tm_mday + 1,
                                           12, 0, 0, 0, 0, -1)))
    if target[:3] == tomorrow[:3]:
        return f"{MUTE_UNTIL} {MUTE_TOMORROW} {hhmm}"
    return f"{MUTE_UNTIL} {time.strftime('%m/%d', target)} {hhmm}"


def mute_targets() -> list[str]:
    """Other devices the mute switch acts on: the device choice, as with the stop word,
    and the Mac that computes. It plays the answers of its own sessions."""
    remote = os.environ.get("SPEAK_REMOTE", "")
    return [g for g in dict.fromkeys([*stop_devices(), remote]) if g and g != HERE]


def remote_mute_on(deadline: int | None) -> str:
    """Command that creates the mute switch on another device, with the deadline in the second
    line, and then stops what is playing there. It is written under an intermediate name in the
    same directory and then renamed: a reader never sees half a file, and the app there notices
    a second deadline too. Exit 0 only if the file lies there."""
    dir = '"$HOME/.cache/voicemill"'
    new = f'"$HOME/.cache/voicemill/.{MUTE}.$$"'
    lines = ("'%s\\n' \"$(date +%s)\"" if deadline is None
             else f"'%s\\n%s\\n' \"$(date +%s)\" {int(deadline)}")
    return (f"mkdir -p {dir} && printf {lines} > {new} && mv -f {new} {REMOTE_MUTE} "
            f"|| {{ rm -f {new}; exit 1; }}; {REMOTE_STOP}")


def mute_set(mute: bool, deadline: int | None = None, not_understood: str = "") -> str:
    """All sessions muted or unmuted again: create or delete the file MUTE here and on every
    device from mute_targets, with a deadline (seconds since 1970) in the second line. Mute
    also ends what is playing right now and empties the queue of the service. Returns the
    sentence for the user, with the devices that ssh did not reach: the old state still holds
    there. not_understood is a duration that mute_duration did not understand."""
    file = player_lock().with_name(MUTE)
    here_ok = True
    if mute:
        missed_end()
    try:
        if mute:
            content = f"{int(time.time())}\n" + (f"{int(deadline)}\n" if deadline is not None
                                                 else "")
            try:
                # Replace instead of overwrite: the app watches the directory
                _replace(file, content.encode("utf-8"))
            except PermissionError:
                # On Windows the replacing fails as long as a reader has the file open
                file.write_text(content, encoding="utf-8")
        else:
            file.unlink(missing_ok=True)
    except OSError as e:
        log.error("Mute switch cannot be written here: %s", e)
        here_ok = False
    remote = os.environ.get("SPEAK_REMOTE", "")
    commands = []
    for target in mute_targets():
        command = remote_mute_on(deadline) if mute else REMOTE_MUTE_OFF
        if mute and target == remote:
            command += f"; {_remote_path('speak.sh')} --stop >/dev/null 2>&1; true"
        commands.append((target, ["ssh", *SSH_OPTIONS, target, command]))
    if mute and WINDOWS:
        _playing_end()
    elif mute and player_lock().exists():
        commands.append(("", [sys.executable, "-c", STOP_PY, str(player_lock())]))
    if mute and core_python() is not None:
        # Without a source --stop hits all jobs, also the waiting ones
        commands.append(("", core_command(["--stop"])))
    reached, missing = [], []
    runs = []
    for target, command in commands:
        try:
            runs.append((target, subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                                  stdout=subprocess.DEVNULL,
                                                  stderr=subprocess.DEVNULL, **_no_window())))
        except OSError as e:
            log.error("Mute switch on %s cannot be started: %s", target or HERE, e)
            if target:
                missing.append(target)
    # In parallel and with one deadline for all: the prompt hook has ten seconds
    end = time.monotonic() + STOP_TIMEOUT
    for target, run in runs:
        done = _wait(run, max(0.0, end - time.monotonic()))
        if target:
            (reached if done and run.returncode == 0 else missing).append(target)
    parts = ([HERE] if here_ok else []) + ([f"on {', '.join(reached)}"] if reached else [])
    places = " and ".join(parts) or "nowhere"
    if mute and deadline is not None:
        sentence = (f"Conversation mode: muted {places} {_until_text(deadline)}. /speak unmute "
                    "lifts it earlier.")
        rest = "it keeps playing there"
    elif mute:
        sentence = f"Conversation mode: muted {places}. /speak unmute lifts it."
        rest = "it keeps playing there"
    else:
        sentence = f"Conversation mode: unmuted again {places}."
        rest = "it stays muted there until /speak unmute reaches it"
    if missing or not here_ok:
        sentence += f" Not reached: {', '.join([*([] if here_ok else [HERE]), *missing])}; {rest}."
    if mute and not_understood:
        sentence += (f" I did not understand the duration \"{not_understood}\", "
                     f"{'the default deadline applies' if deadline is not None else 'muted without a deadline'}.")
    log_line(f"Mute switch {'on' if mute else 'off'}: {sentence}")
    return sentence


def key_mute(duration: str | None = None) -> int:
    """Keyboard shortcut: flip the mute switch, depending on whether this device is muted right
    now; muted with the default deadline from the settings file (mute_default). An expired
    deadline counts as unmuted. The sentence goes to stdout, so that a Shortcuts app can show
    it. With duration (key-mute 30m, menu "Mute for" of the app) it always mutes, with this
    deadline from now on, also over a running one. If duration is not a duration (empty too),
    it switches nothing and ends with 2: a fixed shortcut with a typo should stand out instead
    of muting quietly without a deadline as /speak mute please does. The app reads the last
    line of stderr as the message, an empty stdout as a core without a duration (before this
    version the call ended quietly with 0)."""
    if duration is not None:
        deadline, not_understood = mute_duration(duration, time.time())
        if deadline is None:
            print(f"key-mute: \"{not_understood}\" is not a duration (30m, 2h, until 17:30)"
                  if not_understood else "key-mute: duration missing (30m, 2h, until 17:30)",
                  file=sys.stderr)
            return 2
        print(mute_set(True, deadline))
        return 0
    if muted_since() is None:
        print(mute_set(True, mute_default()))
    else:
        print(mute_set(False))
    return 0


# --- Projects muted for a while ---------------------------------------------------------------
# A project is muted as long as its line in MUTED_PROJECTS names a deadline in the future. The
# file lies on the device that computes; a device with SPEAK_REMOTE reads and switches through
# speak.sh there (_projects_remote). Only finished answers stay silent (PROJECT_VARIABLE),
# checked in the stop branch, in the caller part of speech_service.py and in the service when it
# takes a job. The answer that already plays when the switch is set plays to the end.

def project_key(name: str) -> str:
    """Name of a project for comparing: the directory name (dta-agent) and the name from the
    announcement of another device (Dta agent) hit the same. Separators as announcement(),
    whitespace collapsed, lower case. speech_service.py computes the same (_project_key)."""
    return " ".join(re.sub(r"[-_.]+", " ", name).split()).casefold()


def _projects_path() -> Path:
    return player_lock().with_name(MUTED_PROJECTS)


def _projects_lines(content: str) -> dict[str, tuple[int, str]]:
    """Lines DEADLINE<TAB>NAME as key to (deadline, name); a line that does not fit drops out."""
    projects: dict[str, tuple[int, str]] = {}
    for line in content.splitlines():
        deadline, tab, name = line.partition("\t")
        name = " ".join(name.split())
        if tab and name and deadline and not deadline.strip("0123456789"):
            projects[project_key(name)] = (int(deadline), name)
    return projects


def muted_projects_read(now: float | None = None,
                        strict: bool = False) -> dict[str, tuple[int, str]]:
    """Muted projects whose deadline is not over yet, as key to (deadline, name). Without the
    file none is muted. If it is not readable, none either: a broken extra switch should not make
    everything silent. With strict this error goes to the caller as OSError (check,
    project_mute_set)."""
    try:
        content = _projects_path().read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, NotADirectoryError):
        return {}
    except OSError:
        if strict:
            raise
        return {}
    now = time.time() if now is None else now
    return {k: v for k, v in _projects_lines(content).items() if v[0] > now}


def project_muted_until(name: str, now: float | None = None) -> int | None:
    """Deadline until which the project is muted; None if it plays."""
    key = project_key(name)
    entry = muted_projects_read(now).get(key) if key else None
    return entry[0] if entry else None


def project_mute_set(name: str | None, deadline: int | None) -> None:
    """Project muted until deadline (seconds since 1970), with deadline None unmuted again; name
    None with deadline None unmutes all. Under MUTED_PROJECTS_LOCK: menu and session can write at
    the same time, and neither should lose the line of the other. Expired lines drop out on the
    way. OSError goes to the caller."""
    path = _projects_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_name(MUTED_PROJECTS_LOCK), "w") as lock:
        _lock(lock)
        # All unmuted needs no content: this way project-unmute --all also clears away a file
        # that is not readable and that check reports as an error
        projects = {} if name is None else muted_projects_read(strict=True)
        if name is not None and deadline is None:
            projects.pop(project_key(name), None)
        elif name is not None:
            projects[project_key(name)] = (int(deadline), " ".join(name.split()))
        if not projects:
            path.unlink(missing_ok=True)
            return
        content = "".join(f"{d}\t{n}\n" for d, n in sorted(projects.values(),
                                                           key=lambda e: e[1].casefold()))
        try:
            _replace(path, content.encode("utf-8"))
        except PermissionError:
            if not WINDOWS:
                raise
            # On Windows replacing fails as long as a reader has the file open
            path.write_text(content, encoding="utf-8")


def project_sentence(name: str, deadline: int | None) -> str:
    """Sentence for the user after switching a project."""
    if deadline is None:
        return f"Conversation mode: {name} unmuted again."
    return (f"Conversation mode: {name} muted {_until_text(deadline)}; questions, approvals and "
            "aborts still come through. /speak unmute project lifts it earlier.")


def projects_list(now: float | None = None) -> dict:
    """For projects --json and the menu of the app: the projects from the history of the last
    PROJECTS_PERIOD seconds, newest first, once per key, at most PROJECTS_MAX; plus every muted
    project, even if it is missing there. The name is the one from the announcement
    (project_display), so directory names and jobs of other devices look the same; last is the
    time of its latest answer in the history (null without). more counts what dropped out beyond
    PROJECTS_MAX. With solo: solo_until is its deadline (null without), every project of the solo
    list is in the list, solo says whether it belongs to it, and silent why finished answers stay
    silent ("muted" before "solo", null if they play); so the app need not derive anything
    itself. A history that is not readable is OSError."""
    now = time.time() if now is None else now
    muted = muted_projects_read(now)
    solo_until, solo = solo_read(now)
    seen: dict[str, tuple[str, float]] = {}
    for entry in history_read():
        if entry["time"] < now - PROJECTS_PERIOD:
            break  # newest first
        name = project_display(str(entry.get("project") or ""))
        key = project_key(name)
        if key and key not in seen:
            seen[key] = (name, entry["time"])
    shown = list(seen)[:PROJECTS_MAX]
    shown += [k for k in [*solo, *muted] if k not in shown]

    def name_of(k: str) -> str:
        if k in seen:
            return seen[k][0]
        return project_display(muted[k][1] if k in muted else solo[k])

    def silent_of(k: str) -> str | None:
        if k in muted:
            return SILENT_MUTE
        return SILENT_SOLO if solo_until is not None and k not in solo else None

    return {"ok": True,
            "projects": [{"name": name_of(k),
                          "muted_until": muted[k][0] if k in muted else None,
                          "last": int(seen[k][1]) if k in seen else None,
                          "solo": k in solo,
                          "silent": silent_of(k)}
                         for k in shown],
            "more": sum(1 for k in seen if k not in shown),
            "solo_until": solo_until}


def _projects_remote(args: list[str], what: str = "muted projects") -> tuple[int, str, str]:
    """speak.sh with args on the computer from SPEAK_REMOTE, where the file lies: exit code,
    stdout, message. A version there that does not know the options ends with 2 (the message names
    what); empty output and a computer not reached are errors as well, never success."""
    target = os.environ.get("SPEAK_REMOTE", "")
    rc, out, error = _run(remote_command(target, args), STOP_TIMEOUT)
    if rc == 0 and out.strip():
        return 0, out, ""
    if rc == 255 or rc == 124:
        return 1, "", f"{target} not reached: {error or 'no answer'}"
    if rc == 2 and "unrecognized arguments" in error:
        return 1, "", f"The version on {target} does not know {what} yet; update it there"
    # --projects reports its error as JSON on stdout; otherwise the last line of stderr, without
    # the time with which speech_service.py begins its messages
    try:
        reported = json.loads(out).get("error") if out.strip() else None
    except (ValueError, AttributeError):
        reported = None
    error = reported or re.sub(r"^\d\d:\d\d:\d\d ", "", error)
    return rc or 1, "", error or f"speak.sh on {target} without output"


def project_switch(name: str, deadline: int | None) -> tuple[int, str]:
    """Switch the project where the file lies: here or on the computer from SPEAK_REMOTE. Returns
    exit code and sentence for the user."""
    if os.environ.get("SPEAK_REMOTE"):
        args = (["--project-mute", name, str(int(deadline))] if deadline is not None
                else ["--project-unmute", name])
        rc, out, error = _projects_remote(args)
        return (0, out.strip()) if rc == 0 else (rc, f"Conversation mode: {error}.")
    try:
        project_mute_set(name, deadline)
    except OSError as e:
        return 1, f"Conversation mode: projects not writable ({e})."
    sentence = project_sentence(name, deadline)
    log_line(sentence)
    return 0, sentence


def project_switch_from_input(prompt: str, now: float | None = None,
                              ) -> tuple[str | None, int | None, str]:
    """For /speak mute project [DURATION] and /speak unmute project: ("mute", deadline, notice)
    or ("unmute", None, ""), otherwise (None, None, ""). Without a duration or with one not
    understood SPEAK_MUTE_DURATION applies, otherwise PROJECT_MUTE_DEFAULT; a project is never
    muted without a deadline. The notice names a duration that was not understood."""
    switch = switch_from_input(prompt)
    hits = SPEAK_INPUT.match(prompt or "")
    parts = (hits.group(1) or "").split(None, 2) if hits and switch else []
    if len(parts) < 2 or _first_word(parts[1]) != PROJECT_WORD:
        return None, None, ""
    if switch == "unmute":
        return switch, None, ""
    now = time.time() if now is None else now
    deadline, not_understood = mute_duration(parts[2] if len(parts) > 2 else "", now)
    if deadline is None:
        deadline = mute_default(now) or int(now) + PROJECT_MUTE_DEFAULT
    return switch, deadline, not_understood


def _project_silent_note(entry_id: str, rc: int = MUTED_PROJECT_RC) -> None:
    """speak.sh did not take the answer because its project is muted (MUTED_PROJECT_RC) or not in
    solo (SOLO_RC)."""
    if rc == SOLO_RC:
        log.info("Project %s is not in solo, the announcement stays silent",
                 os.environ.get(ORIGIN_VARIABLE, ""))
        history_silent(entry_id, SILENT_SOLO)
        return
    log.info("Project %s is muted, the answer stays silent",
             os.environ.get(PROJECT_VARIABLE, ""))
    history_silent(entry_id, SILENT_PROJECT)


# --- Solo --------------------------------------------------------------------------------
# Until the deadline only the projects in SOLO_PROJECTS speak; from every other one each
# announcement with a project stays silent (ORIGIN_VARIABLE, with hooks without solo
# PROJECT_VARIABLE). Like MUTED_PROJECTS the file lies on the device that computes; it is checked
# at the same places, after the list of muted projects. speech_service.py reads the file by the
# same rules (_solo_silences)

def _solo_path() -> Path:
    return player_lock().with_name(SOLO_PROJECTS)


def solo_read(now: float | None = None,
              strict: bool = False) -> tuple[int | None, dict[str, str]]:
    """(deadline, key to name) of the solo list. The deadline is the latest of the lines and
    applies to all; if it is over, the file is missing or not readable, solo is off: (None, {}).
    A broken additional switch must not silence everything. With strict a read error goes to the
    caller as OSError (check, writing)."""
    try:
        content = _solo_path().read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, NotADirectoryError):
        return None, {}
    except OSError:
        if strict:
            raise
        return None, {}
    lines = _projects_lines(content)
    deadline = max((d for d, _ in lines.values()), default=0)
    if deadline <= (time.time() if now is None else now):
        return None, {}
    return deadline, {k: n for k, (_, n) in lines.items()}


def solo_silences(name: str, now: float | None = None) -> bool:
    """Whether an announcement from this project stays silent because of solo; never without a
    project."""
    if not name.strip():
        return False
    deadline, projects = solo_read(now)
    return deadline is not None and project_key(name) not in projects


def _solo_write(name: str | None, add: bool, deadline: int | None,
                now: float) -> tuple[int | None, list[str]]:
    """Change the solo list under SOLO_LOCK: add name (with deadline for all, without it with the
    running one, if solo is off with the default deadline) or remove it; name None ends solo.
    Returns deadline and names afterwards, (None, []) if solo is off. OSError goes to the
    caller."""
    path = _solo_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_name(SOLO_LOCK), "w") as lock:
        _lock(lock)
        # Ending does not need the content: so it also clears away a file that is not readable
        until, projects = (None, {}) if name is None else solo_read(now, strict=True)
        if name is not None and add:
            projects[project_key(name)] = " ".join(name.split())
            if deadline is not None:
                until = deadline
            elif until is None:
                until = mute_default(now) or int(now) + PROJECT_MUTE_DEFAULT
        elif name is not None:
            projects.pop(project_key(name), None)
        if not projects or until is None:
            path.unlink(missing_ok=True)
            return None, []
        names = sorted(projects.values(), key=str.casefold)
        content = "".join(f"{until}\t{n}\n" for n in names)
        try:
            _replace(path, content.encode("utf-8"))
        except PermissionError:
            if not WINDOWS:
                raise
            # On Windows replacing fails while a reader has the file open
            path.write_text(content, encoding="utf-8")
        return until, names


def solo_add(name: str, deadline: int | None = None,
             now: float | None = None) -> tuple[int | None, list[str]]:
    """Project into the solo list and out of the list of muted projects (nobody switches both at
    once). deadline then applies to all; without it the running one applies, if solo is off
    SPEAK_MUTE_DURATION or PROJECT_MUTE_DEFAULT. Solo is never without a deadline."""
    result = _solo_write(name, True, deadline, time.time() if now is None else now)
    project_mute_set(name, None)
    return result


def solo_remove(name: str, now: float | None = None) -> tuple[int | None, list[str]]:
    """Project out of the solo list; with the last one solo ends."""
    return _solo_write(name, False, None, time.time() if now is None else now)


def solo_end() -> None:
    _solo_write(None, False, None, time.time())


def _names_text(names: list[str]) -> str:
    """"A", "A and B", "A, B and C", names as in the announcement."""
    names = [project_display(n) for n in names]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def solo_sentence(deadline: int | None, names: list[str]) -> str:
    """Sentence for the user after switching solo."""
    if deadline is None or not names:
        return "Conversation mode: solo ended, all projects speak again."
    return (f"Conversation mode: solo for {_names_text(names)} {_until_text(deadline)}. Other "
            "projects stay silent entirely, including questions. /speak solo off ends it.")


def solo_notice(name: str) -> str:
    """Addition to sentences in a session whose project stays silent because of solo; otherwise
    empty. Empty in remote mode, the file lies on the computer there."""
    if os.environ.get("SPEAK_REMOTE") or not solo_silences(name):
        return ""
    deadline, projects = solo_read()
    if deadline is None:
        return ""
    return (f" Solo applies {_until_text(deadline)} for {_names_text(list(projects.values()))}, "
            "this project stays silent; /speak solo adds it.")


def solo_set(name: str | None, add: bool, deadline: int | None = None) -> tuple[int, str]:
    """Switch solo where the file lies: here or on the computer from SPEAK_REMOTE. Add name
    (deadline as with solo_add) or remove it; name None ends solo. Returns exit code and sentence
    for the user."""
    if os.environ.get("SPEAK_REMOTE"):
        if name is None:
            args = ["--solo-off"]
        elif add:
            args = ["--project-solo", name, *([str(int(deadline))] if deadline is not None else [])]
        else:
            args = ["--project-solo-off", name]
        rc, out, error = _projects_remote(args, "solo")
        return (0, out.strip()) if rc == 0 else (rc, f"Conversation mode: {error}.")
    try:
        if name is None:
            solo_end()
            until, names = None, []
        elif add:
            until, names = solo_add(name, deadline)
        else:
            until, names = solo_remove(name)
    except OSError as e:
        return 1, f"Conversation mode: solo not writable ({e})."
    sentence = solo_sentence(until, names)
    log_line(sentence)
    return 0, sentence


def solo_from_input(prompt: str, now: float | None = None,
                    ) -> tuple[str | None, int | None, str]:
    """For /speak solo [DURATION] and /speak solo off: ("add", deadline or None, notice) or
    ("off", None, ""), otherwise (None, None, ""). Without a duration None: then the running
    deadline applies (solo_add). A duration the hook does not understand counts as none; the
    notice names it."""
    hits = SPEAK_INPUT.match(prompt or "")
    parts = (hits.group(1) or "").split(None, 1) if hits else []
    if not parts or _first_word(parts[0]) != SOLO_WORD:
        return None, None, ""
    rest = parts[1].strip() if len(parts) > 1 else ""
    if rest and _first_word(rest) == SOLO_OFF and len(rest.split()) == 1:
        return "off", None, ""
    if not rest:
        return "add", None, ""
    deadline, not_understood = mute_duration(rest, time.time() if now is None else now)
    return "add", deadline, not_understood


def projects_command(arguments: list[str]) -> int:
    """projects [--json]: list as projects_list, here or from the computer from SPEAK_REMOTE.
    Exit 0, 1 if not readable, 2 on a wrong call."""
    as_json = arguments == ["--json"]
    if arguments and not as_json:
        print("Usage: projects [--json]", file=sys.stderr)
        return 2
    if os.environ.get("SPEAK_REMOTE"):
        rc, out, error = _projects_remote(["--projects"])
        try:
            listing = json.loads(out) if rc == 0 else None
        except ValueError:
            listing, error = None, "no readable answer"
        if not isinstance(listing, dict):
            listing = {"ok": False, "error": error or "no readable answer"}
    else:
        try:
            listing = projects_list()
        except OSError as e:
            listing = {"ok": False, "error": f"History not readable: {e}"}
    if as_json:
        print(json.dumps(listing, ensure_ascii=False))
    elif not listing.get("ok"):
        log.error("%s", listing.get("error"))
    else:
        solo_until = listing.get("solo_until")
        if solo_until:
            print(f"Solo {_until_text(int(solo_until))}")
        for entry in listing.get("projects") or []:
            until = entry.get("muted_until")
            suffix = (f"  muted {_until_text(int(until))}" if until
                      else "  solo" if entry.get("solo")
                      else "  silent" if entry.get("silent") else "")
            print(f"{entry.get('name')}{suffix}")
        if listing.get("more"):
            print(f"and {listing['more']} more")
    return 0 if listing.get("ok") else 1


def solo_command(arguments: list[str], add: bool) -> int:
    """project-solo NAME [DURATION] and project-solo-off NAME | --all for menu and terminal.
    Without DURATION the running deadline applies (solo_add). The sentence goes to stdout; exit 0,
    1 if not switched, 2 on a wrong call or a DURATION that is not a duration."""
    if not arguments or not arguments[0].strip():
        print("Usage: project-solo NAME [DURATION] (30m, 2h, until 17:30) | "
              "project-solo-off NAME | --all", file=sys.stderr)
        return 2
    if add:
        deadline = None
        if len(arguments) > 1:
            deadline, not_understood = mute_duration(" ".join(arguments[1:]), time.time())
            if deadline is None:
                print(f"project-solo: \"{not_understood}\" is not a duration (30m, 2h, until "
                      "17:30)", file=sys.stderr)
                return 2
        rc, sentence = solo_set(arguments[0], True, deadline)
    elif arguments == ["--all"]:
        rc, sentence = solo_set(None, False)
    elif len(arguments) == 1:
        rc, sentence = solo_set(arguments[0], False)
    else:
        print("Usage: project-solo-off NAME | --all", file=sys.stderr)
        return 2
    print(sentence, file=sys.stdout if rc == 0 else sys.stderr)
    return rc


def project_switch_command(arguments: list[str], mute: bool) -> int:
    """project-mute NAME DURATION and project-unmute NAME | --all for menu and terminal. The
    sentence goes to stdout; exit 0, 1 if not switched, 2 on a wrong call or a DURATION that is
    not a duration."""
    if mute:
        if len(arguments) < 2 or not arguments[0].strip():
            print("Usage: project-mute NAME DURATION (30m, 2h, until 17:30)", file=sys.stderr)
            return 2
        deadline, not_understood = mute_duration(" ".join(arguments[1:]), time.time())
        if deadline is None:
            print(f"project-mute: \"{not_understood}\" is not a duration (30m, 2h, until 17:30)",
                  file=sys.stderr)
            return 2
        rc, sentence = project_switch(arguments[0], deadline)
    elif arguments == ["--all"]:
        if os.environ.get("SPEAK_REMOTE"):
            rc, out, error = _projects_remote(["--projects-unmute"])
            sentence = out.strip() if rc == 0 else f"Conversation mode: {error}."
        else:
            try:
                project_mute_set(None, None)
                rc, sentence = 0, "Conversation mode: all projects unmuted again."
            except OSError as e:
                rc, sentence = 1, f"Conversation mode: projects not writable ({e})."
    elif len(arguments) == 1 and arguments[0].strip():
        rc, sentence = project_switch(arguments[0], None)
    else:
        print("Usage: project-unmute NAME | --all", file=sys.stderr)
        return 2
    print(sentence, file=sys.stdout if rc == 0 else sys.stderr)
    return rc


def volume_read() -> int:
    """Volume of this device in percent from VOLUME next to player.lock, by the same rules as
    LOCK_PY and volume_read in speech_service.py: without the file, unreadable or without a
    number in the first line 100, above 100 counts as 100."""
    try:
        content = player_lock().with_name(VOLUME).read_text(encoding="utf-8",
                                                            errors="replace")
    except OSError:
        return 100
    line = (content.splitlines()[:1] or [""])[0].strip()
    if not line or line.strip("0123456789"):
        return 100
    return min(int(line), 100)


def volume_command(arguments: list[str]) -> int:
    """volume [PERCENT] [--json]: read or set the volume of this device, 0 to 100. It applies to
    everything that plays here: the service that plays itself and the player under player.lock
    (LOCK_PY), also for answers of other computers whose hook script knows it. Not for files
    (--file) and not on Windows, where ffplay plays without LOCK_PY. Unlike mute only this
    device: every device has its own speakers. 100 deletes the file. Prints the value
    afterwards, with --json as {"volume": N}; exit 2 on a wrong call, 1 if the file is not
    writable."""
    parser = argparse.ArgumentParser(prog="claude_speak.py volume",
                                     description="Read or set the volume of this device")
    parser.add_argument("percent", nargs="?", help="0 to 100; without a value only read")
    parser.add_argument("--json", action="store_true", help="result as JSON")
    args = parser.parse_args(arguments)
    if args.percent is not None:
        value = args.percent.strip()
        value = value[:-1].strip() if value.endswith("%") else value
        if not value or value.strip("0123456789") or int(value) > 100:
            parser.error(f"\"{args.percent}\" is not a number from 0 to 100")
        file = player_lock().with_name(VOLUME)
        try:
            if int(value) == 100:
                file.unlink(missing_ok=True)
            else:
                try:
                    _replace(file, f"{int(value)}\n".encode())
                except PermissionError:
                    # On Windows replacing fails as long as a reader has the file open
                    file.write_text(f"{int(value)}\n", encoding="utf-8")
        except OSError as e:
            log.error("Volume not writable: %s", e)
            return 1
    value = volume_read()
    print(json.dumps({"volume": value}) if args.json else f"Volume {value} %")
    return 0


def microphone_on() -> bool:
    return player_lock().with_name(MICROPHONE).exists()


def marker_show_on() -> bool:
    return player_lock().with_name(MARKER_SHOW).exists()


def display(payload: dict) -> str | None:
    """MessageDisplay: the text an app should show instead of the answer, or None for the
    original. Only for a whole message at once (index 0 and final), as Claude Code delivers it
    through the Agent SDK (T3 Code and other apps that embed it). The terminal sends line by
    line and keeps the marker as it is; with "verbose": true it draws the finished answer from
    the original anyway (measured on Stimmwerk, 2026-12-06)."""
    if payload.get("index") != 0 or payload.get("final") is not True:
        return None
    delta = payload.get("delta")
    if not isinstance(delta, str) or not marker_show_on():
        return None
    return marker_as_quote(delta) or marker_as_quote(delta, INTERIM_MARKER)


def display_command() -> int:
    """Hook MessageDisplay (register --display). Prints nothing if there is nothing to reshape;
    always ends with 0, so that Claude Code shows the original on any error. An interim sentence
    it hands afterwards to a process of its own (interim_launch)."""
    try:
        payload = json_read(sys.stdin.read())
    except ValueError:
        return 0
    try:
        if not isinstance(payload, dict) or os.environ.get("SPEAK_OFF") == "1":
            return 0
        text = display(payload)
    # Broad: an error here must not disfigure an answer; Claude Code then shows the original
    except Exception as e:
        log.error("display: %s", e)
        return 0
    if text is not None:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "MessageDisplay",
                                                 "displayContent": text}}), flush=True)
    try:
        interim_launch(payload)
    # Broad as above: the display comes first, an interim sentence may be missing
    except Exception as e:
        log.error("Interim sentence not launched: %s", e)
    return 0


def marker_command(arguments: list[str]) -> int:
    """marker [on|off] [--json]: show the speech marker as a quote line in apps that embed
    Claude Code (T3 Code). Applies on the device where Claude Code runs and needs the hook
    MessageDisplay (register --display). Prints the state, with --json as
    {"marker": true|false, "registered": true|false}; exit 2 on a wrong call."""
    parser = argparse.ArgumentParser(prog="claude_speak.py marker",
                                     description="Show the speech marker in apps")
    parser.add_argument("switch", nargs="?", choices=("on", "off"),
                        help="without a value only read")
    parser.add_argument("--json", action="store_true", help="result as JSON")
    args = parser.parse_args(arguments)
    file = player_lock().with_name(MARKER_SHOW)
    try:
        if args.switch == "on":
            _replace(file, b"")
        elif args.switch == "off":
            file.unlink(missing_ok=True)
    except OSError as e:
        log.error("Switch of the speech marker not writable: %s", e)
        return 1
    try:
        registered = HOOKS["MessageDisplay"] in hooks_read(settings_read()[0])[1].get(
            "MessageDisplay", [])
    except (OSError, UnicodeDecodeError, ValueError):
        registered = False
    on = marker_show_on()
    if args.json:
        print(json.dumps({"marker": on, "registered": registered}))
        return 0
    print(f"Speech marker in apps {'shown' if on else 'not shown'}")
    if on and not registered:
        print("Notice: the hook MessageDisplay is missing, first register --display",
              file=sys.stderr)
    return 0


def microphone_script() -> Path:
    """tools/microphone.py next to speak.sh, in the clone as in the bundle of the app."""
    return speak_sh().parent / "tools" / "microphone.py"


def microphone_possible() -> bool:
    """Can the service here ask who uses the microphone? Only macOS from 14.2 knows the process
    list of Core Audio; microphone.py itself is asked, regardless of whether a device is running
    right now. Loaded only here, so that no hook touches Core Audio."""
    if sys.platform != "darwin" or not microphone_script().is_file():
        return False
    try:
        spec = importlib.util.spec_from_file_location("microphone", microphone_script())
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return bool(module.available())
    # Broad: a broken or foreign microphone.py should only refuse, not abort
    except Exception as e:
        log.error("microphone.py not loadable: %s", e)
        return False


def microphone_command(arguments: list[str]) -> int:
    """microphone [on|off] [--json]: turn the pause while another program uses the microphone
    (call, meeting, dictation) on or off on this device, or read its state. It works in the
    service here (speech_service.py reads the file MICROPHONE next to player.lock), not on a
    device that only plays. on refuses with exit 1 where the query does not work (Linux,
    Windows, macOS before 14.2). Prints the state, with --json as {"microphone": true|false};
    exit 2 on a wrong call."""
    parser = argparse.ArgumentParser(prog="claude_speak.py microphone",
                                     description="Pause while the microphone is busy")
    parser.add_argument("switch", nargs="?", choices=("on", "off"),
                        help="without a value only read")
    parser.add_argument("--json", action="store_true", help="result as JSON")
    args = parser.parse_args(arguments)
    file = player_lock().with_name(MICROPHONE)
    try:
        if args.switch == "on":
            if not microphone_possible():
                log.error("The pause while the microphone is busy works only on macOS from 14.2")
                return 1
            _replace(file, b"")
        elif args.switch == "off":
            file.unlink(missing_ok=True)
    except OSError as e:
        log.error("Switch of the microphone not writable: %s", e)
        return 1
    on = microphone_on()
    print(json.dumps({"microphone": on}) if args.json
          else f"Pause while the microphone is busy {'on' if on else 'off'}")
    return 0


def headphones_only_on() -> bool:
    return sys.platform == "darwin" and player_lock().with_name(HEADPHONES_ONLY).exists()


def headphones_read() -> dict | None:
    """The present output device by headphones.py: name, uid, headphones; None if there is none or
    Core Audio does not respond. A process of its own with a deadline, because the query can
    hang."""
    if sys.platform != "darwin" or not HEADPHONES_PY:
        return None
    try:
        run = subprocess.run([sys.executable, "-I", "-c", HEADPHONES_PY,
                              str(player_lock().parent)], stdin=subprocess.DEVNULL,
                             capture_output=True, timeout=HEADPHONES_DEADLINE, check=False)
        device = json.loads(run.stdout) if run.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return device if isinstance(device, dict) and device.get("uid") else None


def headphones_missing() -> str | None:
    """The sentence for the user if this device is silent for that reason right now; else None."""
    if not headphones_only_on():
        return None
    device = headphones_read()
    if device is not None and device.get("headphones") is True:
        return None
    where = (f"the sound would go to {device.get('name')}" if device
             else "the output device is unknown")
    return f"This device speaks only with headphones, {where}"


def _headphones_device_record(uid: str, on: bool) -> None:
    """Add a UID to the list of confirmed headphones or strike it out. Mode 600 and never into the
    log: with Bluetooth it holds the address of the device."""
    file = player_lock().with_name(HEADPHONES_DEVICES)
    try:
        lines = file.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    new = [z for z in lines if z.strip() and z.strip() != uid] + ([uid] if on else [])
    if new:
        _replace(file, ("\n".join(new) + "\n").encode())
    else:
        file.unlink(missing_ok=True)


def headphones_command(arguments: list[str]) -> int:
    """headphones [on|off|device-on|device-off] [--json]: speak only with headphones, on this device
    and on macOS only; without a value only read. device-on remembers the present output device as
    headphones if it does not report itself as such, device-off forgets it. Prints the state, with
    --json as {"headphones": true|false, "device": name or "", "present": true|false|null (device
    unknown), "confirmed": true|false}. Exit 1 if it does not work here or the switch is not
    writable, 2 on a wrong call."""
    parser = argparse.ArgumentParser(prog="claude_speak.py headphones",
                                     description="Speak only with headphones")
    parser.add_argument("switch", nargs="?", choices=("on", "off", "device-on", "device-off"),
                        help="without a value only read")
    parser.add_argument("--json", action="store_true", help="result as JSON")
    args = parser.parse_args(arguments)
    file = player_lock().with_name(HEADPHONES_ONLY)
    if args.switch not in (None, "off") and (sys.platform != "darwin" or not HEADPHONES_PY):
        log.error("Speaking only with headphones works only on macOS")
        return 1
    try:
        if args.switch == "on":
            _replace(file, b"")
        elif args.switch == "off":
            file.unlink(missing_ok=True)
        elif args.switch is not None:
            device = headphones_read()
            if device is None:
                log.error("The output device cannot be determined right now")
                return 1
            _headphones_device_record(device["uid"], args.switch == "device-on")
    except (OSError, ValueError) as e:
        log.error("Switch \"Speak only with headphones\" not writable: %s", e)
        return 1
    on = headphones_only_on()
    device = headphones_read()
    present = device.get("headphones") is True if device else None
    name = str(device.get("name") or "") if device else ""
    if args.json:
        print(json.dumps({"headphones": on, "device": name, "present": present,
                          "confirmed": bool(device) and _headphones_confirmed(device["uid"])},
                         ensure_ascii=False))
    else:
        state = {True: f"{name} is a pair of headphones", None: "output device unknown",
                 False: f"{name} is not a pair of headphones"}[present]
        print(f"Speak only with headphones: {'on' if on else 'off'} ({state})")
    return 0


def _headphones_confirmed(uid: str) -> bool:
    try:
        text = player_lock().with_name(HEADPHONES_DEVICES).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return False
    return uid in (line.strip() for line in text.splitlines())


def let_finish_on() -> bool:
    # os.path.exists as in the service (_let_finish): so both read the same for a locked directory
    return not os.path.exists(player_lock().with_name(LET_FINISH_OFF))


def let_finish_command(arguments: list[str]) -> int:
    """let-finish [on|off] [--json]: whether a running answer finishes before a question or
    approval of another session sounds, for all projects on this device; without a value only read.
    Works at once in the service here (speech_service.py reads the file LET_FINISH_OFF next to
    player.lock). Prints the state, with --json as {"let_finish": true|false}; exit 1 if the
    switch is not writable, 2 on a wrong call."""
    parser = argparse.ArgumentParser(prog="claude_speak.py let-finish",
                                     description="Let answers finish")
    parser.add_argument("switch", nargs="?", choices=("on", "off"),
                        help="without a value only read")
    parser.add_argument("--json", action="store_true", help="result as JSON")
    args = parser.parse_args(arguments)
    file = player_lock().with_name(LET_FINISH_OFF)
    try:
        if args.switch == "on":
            file.unlink(missing_ok=True)
        elif args.switch == "off":
            _replace(file, b"")
    except OSError as e:
        log.error("Switch \"Let answers finish\" not writable: %s", e)
        return 1
    on = let_finish_on()
    print(json.dumps({"let_finish": on}) if args.json
          else f"Let answers finish: {'on' if on else 'off'}")
    return 0


def stock_dir() -> Path:
    """STOCK_DIR of the service: in its cache, on Linux without XDG_CACHE_HOME as there."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "voicemill" / "stock"
    return Path.home() / ".cache" / "voicemill" / "stock"


def stock_on() -> bool:
    return not player_lock().with_name(STOCK_OFF).exists()


def stock_command(arguments: list[str]) -> int:
    """stock [on|off|clear|redo-last] [--json]: turn the stock of fixed announcements in the
    service of this device on or off, delete all recordings or only the one played last. The
    service computes deleted recordings anew the next time. Prints the state, with --json as
    {"stock": true|false, "recordings": N, "deleted": N}; exit 2 on a wrong call."""
    parser = argparse.ArgumentParser(prog="claude_speak.py stock",
                                     description="Stock of fixed announcements")
    parser.add_argument("action", nargs="?", choices=("on", "off", "clear", "redo-last"),
                        help="without an argument only read")
    parser.add_argument("--json", action="store_true", help="result as JSON")
    args = parser.parse_args(arguments)
    switch = player_lock().with_name(STOCK_OFF)
    dir = stock_dir()
    deleted = 0
    try:
        if args.action == "on":
            switch.unlink(missing_ok=True)
        elif args.action == "off":
            _replace(switch, b"")
        elif args.action == "clear":
            for path in [*dir.glob("*.wav"), *dir.glob("*.wav.tmp")]:
                path.unlink(missing_ok=True)
                deleted += path.suffix == ".wav"
        elif args.action == "redo-last":
            last = dir / STOCK_LAST
            name = last.read_text(encoding="utf-8").strip() if last.is_file() else ""
            # Only a name as written by the service, no path
            if re.fullmatch(r"[0-9a-f]{32}\.wav", name) and (dir / name).is_file():
                (dir / name).unlink()
                deleted = 1
    except OSError as e:
        log.error("Stock not changeable: %s", e)
        return 1
    on = stock_on()
    recordings = len(list(dir.glob("*.wav")))
    if args.json:
        print(json.dumps({"stock": on, "recordings": recordings, "deleted": deleted}))
    else:
        print(f"Stock of fixed announcements {'on' if on else 'off'}, {recordings} recordings"
              + (f", {deleted} deleted" if args.action in ("clear", "redo-last") else ""))
    return 0


def duck_on() -> bool:
    return player_lock().with_name(DUCK).exists()


def duck_script() -> Path:
    """tools/duck.py next to speak.sh, in the clone as in the bundle of the app."""
    return speak_sh().parent / "tools" / "duck.py"


def duck_module():
    """duck.py, loaded only in the command, so that no hook loads it."""
    spec = importlib.util.spec_from_file_location("duck", duck_script())
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def duck_level_read() -> int:
    """Level in percent from DUCK_LEVEL next to player.lock, by the same rules as level_read in
    duck.py: without a file or without a number 50, above 100 counts as 100."""
    try:
        content = player_lock().with_name(DUCK_LEVEL).read_text(encoding="utf-8",
                                                                 errors="replace")
    except OSError:
        return DUCK_LEVEL_DEFAULT
    line = (content.splitlines()[:1] or [""])[0].strip()
    if not line or line.strip("0123456789"):
        return DUCK_LEVEL_DEFAULT
    return min(int(line), 100)



def duck_command(arguments: list[str]) -> int:
    """duck [on|off|watch|shortcuts] [--json]: other sounds quieter while voicemill sounds here.
    on and off switch on this device (file DUCK next to player.lock), without a value only read;
    with --json as {"duck": true|false}. The ducking is done by the Mac app: it starts duck
    watch while the switch is on, and creates the tap (Ducker.swift); if SoundSource runs, the
    watch ducks through its shortcuts. Without the app the switch has no effect. watch runs
    until the switch is gone or SIGTERM comes, exit 3 if another one still runs after 40 s. off
    restores sources ducked in SoundSource if no watch runs (otherwise that one does it when it
    ends). shortcuts creates the two shortcuts, opens them for import and calls them once, with
    --json as {"shortcuts": true|false, "message": …}; exit 1 if that did not work. macOS only:
    on, watch and shortcuts end with exit 1 elsewhere."""
    parser = argparse.ArgumentParser(prog="claude_speak.py duck",
                                     description="Duck other sounds while voicemill speaks")
    parser.add_argument("switch", nargs="?", choices=("on", "off", "watch", "shortcuts"),
                        help="without a value only read")
    parser.add_argument("--json", action="store_true", help="result as JSON")
    args = parser.parse_args(arguments)
    if args.switch in ("on", "watch", "shortcuts") and sys.platform != "darwin":
        log.error("Ducking other sounds works only on macOS")
        return 1
    if args.switch in ("watch", "shortcuts"):
        try:
            module = duck_module()
        # Broad: a missing or broken duck.py should report, not end with a traceback
        except Exception as e:
            log.error("duck.py not loadable: %s", e)
            return 1
        if args.switch == "shortcuts":
            return _shortcuts_setup(module, args.json)
        lock = player_lock()
        state = Path(os.environ.get("SPEECH_SERVICE_SOCKET") or SERVICE_SOCKET)
        return module.watch_run(lock.parent, lock, state.with_suffix(".state"))
    file = player_lock().with_name(DUCK)
    try:
        if args.switch == "on":
            _replace(file, b"")
        elif args.switch == "off":
            file.unlink(missing_ok=True)
    except OSError as e:
        log.error("Switch of the ducking not writable: %s", e)
        return 1
    if args.switch == "off" and sys.platform == "darwin":
        _soundsource_restore()
    on = duck_on()
    print(json.dumps({"duck": on}) if args.json
          else f"Duck other sounds {'on' if on else 'off'}")
    return 0


def _soundsource_rests(module) -> str:
    """Why the ducking through SoundSource rests, as a sentence; empty if it may duck. A duck.py
    without live_activities() only knows SOUNDSOURCE_DUCKS."""
    memory = ("every call of a shortcut takes memory in a system process that macOS does not "
              "free")
    path = "The path through the shortcuts of SoundSource rests"
    if not getattr(module, "SOUNDSOURCE_DUCKS", True):
        return f"{path} in this version, because {memory}"
    live = getattr(module, "live_activities", None)
    state = live() if live is not None else False
    if state is None:
        return (f"{path}, because there is no switch for live activities of Shortcuts on this "
                "Mac. On macOS 27 every call of a shortcut can take memory in a system process "
                "that macOS does not free; it can only be switched off from macOS 27.3")
    if state:
        return (f"{path} as long as live activities for Shortcuts are on, because then {memory}. "
                f"Remedy: {module.LIVE_HINT}")
    return ""


def _shortcuts_setup(module, as_json: bool) -> int:
    """duck shortcuts: setup() from duck.py, only with SoundSource running. The signed files
    stay under the cache of the service only until the import."""
    rests = _soundsource_rests(module)
    if rests:
        ok, message = False, f"{rests}. Until then voicemill does not set up the shortcuts"
    elif not module.soundsource_running():
        ok, message = False, ("SoundSource is not running. The shortcuts operate SoundSource; "
                              "without SoundSource the app ducks without them")
    else:
        dir = Path(os.environ.get("SPEECH_SERVICE_SOCKET") or SERVICE_SOCKET).parent
        ok, message = module.setup(module.Shortcuts(), dir / "shortcuts",
                                   report=log.info)
    if as_json:
        print(json.dumps({"shortcuts": ok, "message": message}, ensure_ascii=False))
    else:
        print(message)
    return 0 if ok else 1


def _soundsource_restore() -> None:
    """After duck off: restore sources that are ducked in SoundSource, but only if no watch runs
    (otherwise that one does it when it ends) and SoundSource runs. Only reports."""
    try:
        module = duck_module()
        dir = player_lock().parent
        if not module.backup_read(dir).get("ducked"):
            return
        running, _ = module.lock_check(dir / module.WATCH_LOCK)
        if running or not module.soundsource_running():
            return
        _, rest = module.restore(module.Shortcuts(), dir)
    # Broad: the switching off itself has happened already and should not end with a traceback
    except Exception as e:
        log.error("Restoring in SoundSource did not work: %s", e)
        return
    if rest:
        log.info("%s source(s) in SoundSource still ducked, because they are not playing right "
                 "now; duck off restores them as soon as they play again", rest)


def duck_level_command(arguments: list[str]) -> int:
    """duck-level [PERCENT] [--json]: how loud other sounds stay while voicemill speaks,
    0 (silent) to 100 (unchanged), default 50; slider of the app. Applies only when duck is on,
    and only on this device. Prints the value, with --json as {"duck_level": N}; exit 2 on a
    wrong call, 1 if the file is not writable."""
    parser = argparse.ArgumentParser(prog="claude_speak.py duck-level",
                                     description="Read or set the level of the ducking")
    parser.add_argument("percent", nargs="?", help="0 to 100; without a value only read")
    parser.add_argument("--json", action="store_true", help="result as JSON")
    args = parser.parse_args(arguments)
    if args.percent is not None:
        value = args.percent.strip()
        value = value[:-1].strip() if value.endswith("%") else value
        if not value or value.strip("0123456789") or int(value) > 100:
            parser.error(f'"{args.percent}" is not a number from 0 to 100')
        try:
            _replace(player_lock().with_name(DUCK_LEVEL), f"{int(value)}\n".encode())
        except OSError as e:
            log.error("Level of the ducking not writable: %s", e)
            return 1
    value = duck_level_read()
    print(json.dumps({"duck_level": value}) if args.json
          else f"Other sounds while speaking at {value} %")
    return 0


def fixed_sentences() -> set[str]:
    """The fixed sentences with which the hook announces questions, approvals, aborts and an
    answer without a marker. Not among them: sentences with a time, a question or a description."""
    purposes = {*APPROVAL_PURPOSE.values(), APPROVAL_MCP}
    return {*NOTICES.values(), QUESTION, PLAN, FALLBACK, *ABORT_SENTENCES.values(),
            ABORT_ACCOUNT_SENTENCE, ABORT_OTHER, f"{APPROVAL}.",
            *(f"{APPROVAL} {purpose}." for purpose in purposes)}


def approval_starts() -> set[str]:
    """The fixed start of an approval that stands before a description (approval_sentence)."""
    purposes = {*APPROVAL_PURPOSE.values(), APPROVAL_MCP}
    return {f"{APPROVAL}:", *(f"{APPROVAL} {purpose}:" for purpose in purposes)}


def fixed_part(text: str) -> str:
    """The fixed part of a job for the stock of the service (speech_service.py --fixed): a fixed
    sentence at the end or the fixed start of an approval before its description; empty without.
    The service splits at the last occurrence, so a quoted announcement in the marker before it
    does no harm."""
    hits = [s for s in fixed_sentences() if text == s or text.endswith(f" {s}")]
    hits += [a for a in approval_starts()
             if text.startswith(f"{a} ") or f" {a} " in text]
    return max(hits, key=len, default="")


def result_options(result) -> list[str]:
    """Options for the speak.sh of this device, so that the service ends the announcement as soon
    as the result of the call stands in the transcript (speech_service.py --until-result, without
    an ID --id-from); empty if a value is missing or does not fit. result comes from
    result_of_question, result_of_approval or result_later, in play as JSON."""
    if not isinstance(result, dict):
        return []
    ident, file = result.get("id"), result.get("file")
    later = result.get("later")
    if not (isinstance(file, str) and os.path.isabs(file)):
        return []
    if isinstance(ident, str) and CALL_ID.fullmatch(ident):
        origin = ["--until-result", ident]
    elif ident is None and isinstance(later, str) and os.path.isabs(later):
        origin = ["--id-from", later]
    else:
        return []
    start = result.get("from")
    return [*origin, "--transcript", file,
            *(["--success-only"] if result.get("success_only") is True else []),
            *(["--result-from", str(start)] if type(start) is int and start > 0 else [])]


def result_of_question(payload: dict) -> dict:
    """For question: how the service recognizes that the question is answered. A plan counts only
    with success: T3 Code ends ExitPlanMode at once with an error ("The client captured your
    proposed plan", measured on Stimmwerk on 2026-12-23), long before the decision."""
    if not WATCH_RESULT:
        return {}
    return {"id": payload.get("tool_use_id"), "file": payload.get("transcript_path"),
            "success_only": payload.get("tool_name") == "ExitPlanMode"}


def speak_out(payload: dict, text: str, marker: str = "", priority: bool = False,
              reply: str = "", supersede: int = 0, requested: str = "",
              interim: int = 0, result: dict | None = None,
              subagent: bool = False) -> None:
    """Text with voice, session and announcement to the service. marker is the part of the text
    that comes from a speech marker; only it goes into the history, fixed sentences not, except
    the fallback sentence of the stop branch. reply is the whole answer there for replay
    --full. supersede, interim (start of the hook in epoch ms), result and subagent see render.
    requested is the voice from the marker (project_voice).
    Every announcement carries its project as ORIGIN_VARIABLE. If it stays silent because of solo
    and this device computes itself, it does not reach the service at all; the history then holds
    the marker or, without a marker, the fixed sentence, with SILENT_SOLO: it is the only hint
    that a silent project is waiting. The marker first, so that history_complete finds it there."""
    session = str(payload.get("session_id") or "")
    name = announcement(payload) if session and os.environ.get("SPEAK_ANNOUNCE") != "0" else ""
    voice = project_voice(payload, requested)
    origin = project(payload)
    if origin:
        os.environ[ORIGIN_VARIABLE] = origin
    if origin and not os.environ.get("SPEAK_REMOTE") and solo_silences(origin):
        history_note(payload, marker or text, voice, silent=SILENT_SOLO, reply=reply,
                     interim=interim > 0)
        log.info("Project %s is not in solo, the announcement stays silent", origin)
        return
    entry_id = (history_note(payload, marker, voice, reply=reply, interim=interim > 0)
                if marker else "")
    render(text, voice, session, name, entry_id, priority, fixed_part(text), supersede, interim,
           result, subagent)


def _speak_options(voice: str, source: str, name: str = "") -> list[str]:
    """Options for speak.sh that every announcement carries: voice, tempo and volume as set, plus
    the source and with it the announcement name."""
    return ["-v", voice,
            "-t", os.environ.get("SPEAK_TEMPO", TEMPO),
            "--louder", os.environ.get("SPEAK_LOUDER", LOUDER),
            *(["--source", source] if source else []),
            *(["--announce", name] if name and source else [])]


def render(text: str, voice: str, source: str, name: str = "", entry_id: str = "",
           priority: bool = False, fixed: str = "", supersede: int = 0,
           interim: int = 0, result: dict | None = None, subagent: bool = False) -> int:
    """Text to the service, via device choice or remote mode in a background process, otherwise
    directly. entry_id names the entry in the history that a silent answer notes. priority
    applies only where this device lets its own service play: on the way over --deliver the
    locks at the player order the sequence, and an older speak.sh on the computer that computes
    would break off at the option. fixed (the fixed part for the stock) goes only to the
    speak.sh of this device, for the same reason never over ssh. supersede (start of the hook in
    epoch ms, 0 without) lets the service end older questions and approvals of the same session
    (speech_service.py --supersede); likewise only to the speak.sh of this device, as are interim
    (start of the hook in epoch ms, 0 without), which marks the job as an interim sentence, and
    result, with which the service ends the announcement as soon as the answer is there
    (result_options). subagent marks the approval of a subagent: when the main thread moves on, it
    stays (--subagent). Exit code: 0 handed over or silent, otherwise 1. The reason then also
    stands in playback.log, because Claude Code does not show the stderr of a hook that runs in
    the background."""
    def failed(reason: str) -> None:
        log.error("%s", reason)
        log_line(f"Reply without sound, {reason}")

    if WINDOWS:
        fixed = ""  # the service there only delivers, it has no stock
    speak = _speak_options(voice, source, name)
    if WINDOWS and not os.environ.get("SPEAK_REMOTE") and core_python() is None:
        failed(NO_COMPUTER_WINDOWS)
        return 1
    if os.environ.get("SPEAK_REMOTE") or devices() or WINDOWS:
        # On Windows also without remote mode: the service there only delivers, playback is in
        # the background process with ffplay as in remote mode
        try:
            playback_start(speak, text, source, entry_id, priority, fixed, supersede, interim,
                           result, subagent)
        except OSError as e:
            failed(f"Playback cannot be started: {e}")
            return 1
        return 0
    if muted_since() is not None:
        log.info("muted, the answer stays silent")
        history_silent(entry_id, SILENT_MUTE)
        return 0
    if _CLOCK is not None:
        _CLOCK.mark("before_popen")
    rc = invoke([*speak, *(["--priority"] if priority else []),
                 *(["--supersede", str(supersede)] if supersede > 0 and source else []),
                 *(["--subagent"] if subagent else []),
                 *(["--interim", str(interim)] if interim > 0 and source else []),
                 *_id_option(entry_id),
                 *result_options(result),
                 *(["--fixed", fixed] if fixed else []), "-"], text, failed)
    if _CLOCK is not None and rc in (0, MUTED_PROJECT_RC, SOLO_RC):
        _CLOCK.mark("handover")  # without it main writes no line Chain
    if rc in (MUTED_PROJECT_RC, SOLO_RC):
        _project_silent_note(entry_id, rc)
        return 0
    return 0 if rc == 0 else 1


# --- History -----------------------------------------------------------------------------

def history_dir() -> Path:
    """HISTORY_DIR under HOME, anew on every call: tests with their own HOME thus never hit
    the real history."""
    return Path.home() / HISTORY_DIR


def _history_write(path: Path, entry: dict) -> None:
    """Write the entry with mode 600 under an intermediate name, then replace: whoever reads
    never sees half a file."""
    new = path.with_name(f"{path.name}.{os.getpid()}")
    with open(new, "w", encoding="utf-8") as file:
        os.chmod(new, 0o600)
        json.dump(entry, file, ensure_ascii=False)
    os.replace(new, path)


def _history_clean(dir: Path) -> None:
    """Delete files older than HISTORY_AGE, plus the oldest beyond HISTORY_MAX. The ID begins
    with the time in nanoseconds; sorted by name that is the order in time."""
    limit = time.time() - HISTORY_AGE
    keep = []
    for file in dir.iterdir():
        try:
            if file.stat().st_mtime < limit:
                file.unlink()
            elif file.name.endswith(".json"):
                keep.append(file)
        except OSError:
            pass  # a second session is removing the same file right now
    for file in sorted(keep)[:max(0, len(keep) - HISTORY_MAX + 1)]:
        file.unlink(missing_ok=True)


def history_note(payload: dict, text: str, voice: str, project_name: str | None = None,
                 silent: str = "", *, reply: str = "", interim: bool = False) -> str:
    """Text of a speech marker into the history before a device is chosen: so it also lists
    what stayed silent. Returns the ID, empty if nothing was written. An error does not hold
    up the answer. project_name replaces the project from the payload; this is how
    speech_service.py calls it for jobs of other devices (note_foreign_job), with positions,
    which is why reply stands behind them only as a keyword. silent notes at once that the
    answer stays silent (SILENT_PROJECT). reply is the whole answer (only from the stop
    branch), unfiltered as in the transcript; audible filters per paragraph when reading out.
    interim marks an interim sentence, so that replay --full without N passes over it."""
    entry_id = f"{time.time_ns()}-{os.getpid()}"
    name = project(payload) if project_name is None else project_name
    entry = {"time": time.time(), "project": name, "voice": voice,
             "source": str(payload.get("session_id") or ""), "text": text, "silent": silent}
    if reply:
        entry["reply"] = reply[:REPLY_MAX]
    if interim:
        entry["interim"] = True
    dir = history_dir()
    try:
        dir.mkdir(parents=True, exist_ok=True)
        os.chmod(dir, 0o700)
        _history_clean(dir)
        _history_write(dir / f"{entry_id}.json", entry)
    except OSError as e:
        log.error("History not written: %s", e)
        return ""
    return entry_id


def history_silent(entry_id: str, reason: str) -> None:
    """Notes in the entry that the answer stayed silent (SILENT_MUTE, SILENT_NO_DEVICE)."""
    if not entry_id:
        return
    path = history_dir() / f"{entry_id}.json"
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(entry, dict):
            entry["silent"] = reason
            _history_write(path, entry)
    except FileNotFoundError:
        pass  # deleted in the meantime
    except (OSError, ValueError) as e:
        log.error("History not amended: %s", e)


def history_complete(session: str, marker: str, reply: str) -> None:
    """Adds the whole answer to the entry that Notification, question or approval wrote for the
    same marker: if the marker sounded before the question already, the stop branch writes no
    entry of its own. The newest entry of the session with this text, at most one day old;
    otherwise nothing."""
    if not (session and marker and reply):
        return
    limit = time.time() - 24 * 3600
    try:
        entries = history_read()
    except OSError as e:
        log.error("History not readable: %s", e)
        return
    for entry in entries:
        if entry["time"] < limit:
            return
        if entry.get("source") == session and entry.get("text") == marker:
            entry_id = entry.pop("id")
            entry["reply"] = reply[:REPLY_MAX]
            try:
                _history_write(history_dir() / f"{entry_id}.json", entry)
            except OSError as e:
                log.error("History not amended: %s", e)
            return


def _full_path(session: str) -> Path:
    return state_dir() / FULL_DIR / _ident(session)


def full_record(session: str) -> None:
    """For the prompt hook: this turn answers /speak full (full_redeem)."""
    if not session:
        return
    target = _full_path(session)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        _clear_old(target.parent)
        target.write_text(f"{time.time():.3f}\n", encoding="utf-8")
    except OSError as e:
        log.error("/speak full not recorded: %s", e)


def full_forget(session: str) -> None:
    """For the prompt hook: a new input begins a new turn."""
    if not session:
        return
    try:
        _full_path(session).unlink(missing_ok=True)
    except OSError as e:
        log.error("/speak full not forgotten: %s", e)


def full_block(prompt: str, session: str, payload: dict) -> str:
    """Sentence with which the prompt hook catches /speak full instead of letting Claude write a
    turn that nobody hears; empty if the input goes to Claude. The mode comes from mode_read as
    in the stop branch: without a file the Stop hook speaks every marker."""
    if prompt.lstrip().startswith("$"):
        # Codex does not load speak.md as a command and does not know the section "With full"
        return ("Conversation mode: Codex does not have /speak full yet, in the terminal "
                "replay --full reads the answer out.")
    mode = mode_read(session)
    if mode == "off":
        return "Conversation mode: it is off in this session, /speak turns it on."
    if mode == "file":
        return ("Conversation mode: file mode has no /speak full, in the terminal "
                "replay --full reads the answer out.")
    if muted_since() is not None:
        return "Conversation mode: this device is muted, /speak unmute lifts it."
    name = project(payload)
    if name and not os.environ.get("SPEAK_REMOTE"):
        until = project_muted_until(name)
        if until is not None:
            return (f"Conversation mode: this project is muted until "
                    f"{time.strftime('%H:%M', time.localtime(until))}, /speak unmute project "
                    "lifts it.")
    notice_solo = solo_notice(name) if name else ""
    if notice_solo:
        return "Conversation mode: the answer stays silent." + notice_solo
    return ""


def full_redeem(session: str) -> bool:
    """For the stop branch: whether this turn answered /speak full; the note is gone
    afterwards."""
    if not session:
        return False
    try:
        _full_path(session).unlink()
    except FileNotFoundError:
        return False
    except OSError as e:
        log.error("/speak full not readable: %s", e)
        return False
    return True


def history_read() -> list[dict]:
    """All entries, newest first, each with id. If the directory is missing, the list is
    empty; if it is not readable, OSError. A file that disappears while reading or is broken
    is left out."""
    dir = history_dir()
    try:
        names = os.listdir(dir)
    except FileNotFoundError:
        return []
    entries = []
    for name in names:
        entry_id = name[:-5]
        if not name.endswith(".json") or not HISTORY_ID.match(entry_id):
            continue
        try:
            entry = json.loads((dir / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(entry, dict) or not isinstance(entry.get("text"), str):
            continue
        moment = entry.get("time")
        entry["time"] = float(moment) if isinstance(moment, (int, float)) else 0.0
        entry["id"] = entry_id
        entries.append(entry)
    entries.sort(key=lambda e: (e["time"], e["id"]), reverse=True)
    return entries


def _when(moment: float, now: float) -> str:
    """Time of day if the entry is from today, otherwise with month and day."""
    t = time.localtime(moment)
    if t[:3] == time.localtime(now)[:3]:
        return time.strftime("%H:%M", t)
    return time.strftime("%m/%d %H:%M", t)


def _preview(text: str) -> str:
    """Beginning of the text for menu and list, cut at a word boundary."""
    text = " ".join(text.split())
    if len(text) <= HISTORY_PREVIEW:
        return text
    cut = text.rfind(" ", 0, HISTORY_PREVIEW)
    if cut < HISTORY_PREVIEW // 2:
        cut = HISTORY_PREVIEW
    return text[:cut].rstrip(" ,;:-") + " …"


# --- Whole answer for listening (audible) -----------------------------------------------
# Markdown without a parser, standard library only, from Python 3.9. First put code blocks and
# inline code aside, then the other rules, so that asterisks and underscores in code do not
# count as emphasis (order as in strip_markdown of Pipecat). Not readaloud.py: in Stimmwerk the
# speakable() of hoerfassung.py turned "Code" into "Kohd", "Art. Danach" into "Artikel Danach"
# and paths into chains of the German "or" (measured on Stimmwerk, 2026-12-05); the rules of
# readaloud.py for printed text (abbreviations, slashes) would misread code and paths the same way
_CODE_BLOCK = re.compile(r"^[ \t]*(`{3,}|~{3,}).*?(?:^[ \t]*\1[ \t]*$|\Z)", re.M | re.S)
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_SLOT = "\x01"  # encloses the number of an inline code put aside
# In a speech marker the service plays a word in square brackets as a vocal sound of the voice,
# say [laugh] (tools/vocals.py). In a whole answer and in a question it is text, there only the
# brackets are dropped, otherwise the word would be missing
_BRACKET_WORD = re.compile(r"\[([^\W\d_]{2,30})\]")
_CODE_LINE = "\x00"  # a line that stands for a code block
# Escaped characters (\* \_ \|) as characters from the private use area until the end, so that
# they become neither emphasis nor a table cell
_ESCAPED = {"*": "\U0000E000", "_": "\U0000E001", "|": "\U0000E002"}
_TABLE_DIVIDER = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[([ xX])\]\s+)?(.*)$")
_HEADING = re.compile(r"^\s*#{1,6}\s+(.*?)\s*#*\s*$")
_RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
# Emoji and pictographs that say nothing; ✅, ❌ and ⚠ in tables say yes, no, warning
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿\U0000FE0F\U0000200D]")
_CELL_SIGNS = (("✅", "yes"), ("✔\U0000FE0F", "yes"), ("✔", "yes"), ("❌", "no"), ("✖", "no"),
               ("⚠\U0000FE0F", "warning"), ("⚠", "warning"))
# Abbreviations whose periods would otherwise count as the end of a sentence; etc. and et al.
# often stand at the end of a sentence
_ABBREVIATIONS = (
    (r"\be\.\s?g\.", "for example"), (r"\bi\.\s?e\.", "that is"),
    (r"\bvs\.", "versus"), (r"\bapprox\.", "approximately"),
    (r"\bincl\.", "including"), (r"\bcf\.", "compare"), (r"\besp\.", "especially"),
    (r"\bresp\.", "respectively"),
)
_ABBREVIATIONS_SENTENCE_END = ((r"\betc\.", "et cetera"), (r"\bet al\.", "and others"))
_COUNT_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}


def _inline_code(code: str) -> str:
    """Inline code for listening: words stay, of a path and file:line the last part without
    line and extension, underscore and hyphen as spaces; commands, hashes and everything with
    special characters is dropped."""
    code = code.strip()
    if re.fullmatch(r"[0-9a-f]{7,}", code):
        return ""
    if re.search(r"\s", code) and re.search(r"(^|\s)--?\w|[|=$<>&;]", code):
        return ""
    # file:line only after an extension, otherwise it would hit times like 17:30
    code = re.sub(r"(\.[A-Za-z]{1,6}):\d+(?:-\d+)?$", r"\1", code)
    if "/" in code:
        parts = [t for t in code.split("/") if t]
        code = parts[-1] if parts else ""
    code = code.strip("~.-_")
    code = re.sub(r"\(\)$", "", code)
    code = re.sub(r"(?<=[A-Za-z0-9])\.[A-Za-z]{1,6}$", "", code)
    code = re.sub(r"(?<=\w)[_-]+(?=\w)", " ", code)
    if re.search(r"[^\w\s.,:]", code):
        return ""
    return code.strip(" _")


def _without_markup(line: str, codes: list[str]) -> str:
    """Emphasis, links, images, footnotes and HTML out of a line; inline code back."""
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", line)
    t = re.sub(r"<https?://[^>]*>", "", t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\[\^[^\]]+\]", "", t)
    t = re.sub(r"<br\s*/?>", ", ", t, flags=re.I)
    t = re.sub(r"</?[A-Za-z][^>]*>", "", t)
    t = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", t)
    t = re.sub(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", r"\1", t)
    t = re.sub(r"~~(.+?)~~", r"\1", t)
    t = t.replace("→", ",").replace("⇒", ",")
    t = re.sub(rf"{_SLOT}(\d+){_SLOT}", lambda m: _inline_code(codes[int(m.group(1))]), t)
    t = re.sub(r"\(\s*\)", "", t)
    # If the code before "-dir" was dropped, "dir" stays
    t = re.sub(r"(?<![\w-])-(?=[^\W\d_])", "", t)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    for char, substitute in _ESCAPED.items():
        t = t.replace(substitute, char)
    return " ".join(_BRACKET_WORD.sub(r"\1", t).split())


def _code_to_check(code: str) -> str:
    """The part of an inline code that _inline_code speaks, but literally: it turns `ghp_…` into
    "ghp …", and SECRET no longer recognizes that. What it leaves out (commands, hashes, folders
    of a path) does not count, otherwise every paragraph with a long path or commit would drop
    out."""
    if not _inline_code(code):
        return ""
    return code if SECRET.search(code) else code.rstrip("/").rsplit("/", 1)[-1]


def _to_check(text: str, codes: list[str]) -> str:
    """Text for secret_suspected: inline code and escaped characters put back in."""
    text = re.sub(rf"{_SLOT}(\d+){_SLOT}",
                  lambda m: _code_to_check(codes[int(m.group(1))]), text)
    for char, substitute in _ESCAPED.items():
        text = text.replace(substitute, char)
    return text


def _sentence(text: str) -> str:
    """Text with a punctuation mark at the end; empty stays empty. A punctuation mark before a
    closing quotation mark or parenthesis counts."""
    text = text.strip(" ,;")
    core = text.rstrip("“”\"'’»«)")
    if core and core[-1] not in ".!?:…":
        text += "."
    return text


def _table(lines: list[str], codes: list[str]) -> str:
    """Table as sentences: per row the first cell as the label, the others as header: value;
    with two columns "label: value." More than AUDIBLE_TABLE_MAX rows only named."""
    def cells(line: str) -> list[str]:
        line = line.strip()
        if line.startswith("|"):
            line = line[1:]
        if line.endswith("|"):
            line = line[:-1]
        values = []
        for cell in line.split("|"):
            for char, word in _CELL_SIGNS:
                cell = cell.replace(char, f" {word} ")
            values.append(_EMOJI.sub("", _without_markup(cell, codes)).strip(" ,"))
        return values

    header = cells(lines[0])
    data = [cells(z) for z in lines[2:]]
    if len(data) > AUDIBLE_TABLE_MAX:
        return AUDIBLE_TABLE_LARGE.format(len(data))
    sentences = []
    for values in data:
        parts = [(header[i] if i < len(header) else "", w) for i, w in enumerate(values) if w]
        if not parts:
            continue
        if len(values) == 2 and values[0] and values[1]:
            sentences.append(_sentence(f"{values[0]}: {values[1]}"))
            continue
        first = values[0] if values and values[0] else ""
        rest = [f"{k}: {w}" if k else w for k, w in (parts[1:] if first else parts)]
        sentences.append(" ".join(_sentence(t) for t in ([first] if first else []) + rest))
    return " ".join(sentences)


def _abbreviations(text: str) -> str:
    for pattern, word in _ABBREVIATIONS:
        text = re.sub(pattern, word, text)
    for pattern, word in _ABBREVIATIONS_SENTENCE_END:
        # If a new sentence or the end follows, the period was also the end of the sentence
        text = re.sub(pattern + r"(?=\s+[A-Z]|\s*$)", word + ".", text)
        text = re.sub(pattern, word, text)
    return text


def _shorten(blocks: list[str]) -> list[str]:
    """At most AUDIBLE_WORDS_MAX words, at a sentence boundary; from AUDIBLE_DURATION_FROM the
    estimated duration in front."""
    words = sum(len(b.split()) for b in blocks)
    if words > AUDIBLE_WORDS_MAX:
        shortened, number = [], 0
        for block in blocks:
            sentences = re.split(r"(?<=[.!?:])\s+", block)
            keep = []
            for sentence in sentences:
                if number + len(sentence.split()) > AUDIBLE_WORDS_MAX:
                    break
                keep.append(sentence)
                number += len(sentence.split())
            if keep:
                shortened.append(" ".join(keep))
            if len(keep) < len(sentences):
                break
        blocks = [*shortened, AUDIBLE_REST]
        words = number
    if words >= AUDIBLE_DURATION_FROM:
        minutes = max(2, round(words / AUDIBLE_WORDS_PER_MINUTE))
        blocks = [AUDIBLE_DURATION.format(_COUNT_WORDS.get(minutes, str(minutes))), *blocks]
    return blocks


def audible(reply: str) -> str:
    """Whole answer (Markdown) for listening: without speech marker and code blocks, tables and
    lists as sentences, inline code after _inline_code, paragraphs suspected of credentials left
    out, at most AUDIBLE_WORDS_MAX words. Paragraphs separated by blank lines, as the service
    reads them (qwen.read_paragraphs)."""
    text = _CODE_BLOCK.sub(f"\n\n{_CODE_LINE}\n\n", reply.replace("\r\n", "\n"))
    codes: list[str] = []

    def aside(hit: re.Match) -> str:
        codes.append(hit.group(1))
        return f"{_SLOT}{len(codes) - 1}{_SLOT}"

    text = _INLINE_CODE.sub(aside, text)
    # Only after the code: a mentioned `<!--` would otherwise swallow the rest of the answer. A
    # comment never reaches past the start of the next one, the first <!-- is then only text
    text = re.sub(r"<!--(?:(?!<!--).)*?(?:-->|\Z)", "", text, flags=re.S)
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|>~])",
                  lambda m: _ESCAPED.get(m.group(1), m.group(1)), text)
    lines = text.split("\n")
    blocks: list[str] = []
    paragraph: list[str] = []
    items: list[str] = []

    def take_in(raw: str, spoken: str) -> None:
        """Appends a block, with suspected credentials only the notice. Both are checked: the
        sentence has already made words out of a key, and in Markdown asterisks and table bars
        separate the name from the value (**Password:** …)."""
        if secret_suspected(_to_check(raw, codes)) or secret_suspected(spoken):
            blocks.append(AUDIBLE_SKIPPED)
        elif spoken:
            blocks.append(spoken)

    def paragraph_close() -> None:
        if paragraph:
            raw = " ".join(paragraph)
            take_in(raw, _sentence(_EMOJI.sub("", _without_markup(raw, codes))))
            paragraph.clear()
        if items:
            sentences = []
            for item in items:
                hit = _LIST_ITEM.match(item)
                check, content = (hit.group(1), hit.group(2)) if hit else (None, item)
                sentence = _sentence(_EMOJI.sub("", _without_markup(content, codes)))
                if sentence and check is not None:
                    sentence = ("done: " if check.strip() else "open: ") + sentence
                if sentence:
                    sentences.append(sentence)
            take_in(" ".join(items), " ".join(sentences))
            items.clear()

    i = 0
    while i < len(lines):
        line = re.sub(r"^\s*(>\s?)+", "", lines[i])
        if line.strip() == _CODE_LINE:
            paragraph_close()
            if not blocks or blocks[-1] != AUDIBLE_CODE_BLOCK:
                blocks.append(AUDIBLE_CODE_BLOCK)
        elif (line.strip().startswith("|") and i + 1 < len(lines)
              and _TABLE_DIVIDER.match(lines[i + 1])):
            paragraph_close()
            table = [line, lines[i + 1]]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                table.append(lines[i])
                i += 1
            take_in("\n".join(table), _table(table, codes))
            continue
        elif _HEADING.match(line):
            paragraph_close()
            title = _HEADING.match(line).group(1)
            take_in(title, _sentence(_EMOJI.sub("", _without_markup(title, codes))))
        elif _RULE.match(line) or not line.strip():
            paragraph_close()
        elif _LIST_ITEM.match(line):
            if paragraph:
                paragraph_close()
            items.append(line)
        elif items:
            items[-1] += " " + line.strip()  # continuation of the list item
        else:
            paragraph.append(line.strip())
        i += 1
    paragraph_close()
    blocks = [_abbreviations(b) for b in blocks]
    return "\n\n".join(_shorten(blocks))


def history_command(arguments: list[str]) -> int:
    """history: list of the spoken answers, newest first; --delete deletes them.
    Exit 0, 1 for an unreadable history, 2 for a wrong call. With --json always one line
    with ok and entries (or deleted), so that the app tells empty from broken."""
    parser = argparse.ArgumentParser(prog="claude_speak.py history",
                                     description="History of the spoken answers")
    parser.add_argument("--json", action="store_true", help="result as JSON")
    parser.add_argument("--count", type=int, default=0, metavar="N",
                        help="only the newest N entries (default: all)")
    parser.add_argument("--delete", action="store_true", help="delete the whole history")
    args = parser.parse_args(arguments)
    if args.count < 0:
        parser.error("--count must be 0 or greater")

    def error(text: str) -> int:
        if args.json:
            print(json.dumps({"ok": False, "error": text}, ensure_ascii=False))
        log.error("%s", text)
        return 1

    dir = history_dir()
    if args.delete:
        try:
            count = sum(1 for n in os.listdir(dir) if n.endswith(".json"))
            shutil.rmtree(dir)
        except FileNotFoundError:
            count = 0
        except OSError as e:
            return error(f"History not deleted: {e}")
        if args.json:
            print(json.dumps({"ok": True, "deleted": count}))
        else:
            print(f"{count} entries deleted.")
        return 0
    try:
        entries = history_read()
    except OSError as e:
        return error(f"History not readable: {e}")
    shown = entries[:args.count] if args.count else entries
    now = time.time()
    if args.json:
        print(json.dumps({"ok": True, "more": len(entries) - len(shown), "entries": [
            {"id": e["id"], "when": _when(e["time"], now),
             "project": str(e.get("project") or ""), "preview": _preview(e["text"]),
             "text": e["text"], "silent": str(e.get("silent") or ""),
             "full": bool(e.get("reply"))} for e in shown]},
            ensure_ascii=False))
        return 0
    if not shown:
        print("The history is empty.")
        return 0
    width = max(len(str(e.get("project") or "")) for e in shown)
    for number, e in enumerate(shown, 1):
        project_name = str(e.get("project") or "")
        silent = "(not played) " if e.get("silent") else ""
        full = "+" if e.get("reply") else " "
        print(f"{number:>3}{full} {_when(e['time'], now):>12}  "
              f"{project_name:<{width}}  {silent}{_preview(e['text'])}")
    if any(e.get("reply") for e in shown):
        print("\n+ whole answer in the history, replay --full N reads it out")
    return 0


def _entry_voice(entry: dict) -> str:
    """Voice of an entry; if it no longer exists, the one that is set."""
    default = os.environ.get("SPEAK_VOICE", VOICE)
    voice = str(entry.get("voice") or default)
    available = available_voices()
    return default if available and voice not in available else voice


def history_play(entry: dict, text: str | None = None) -> int:
    """Render an entry anew, through the device choice like an answer: whoever clicks in the
    menu has just used the device. Voice from the entry, tempo and volume as set, source
    HISTORY_SOURCE (stop word and key-stop hit it), no announcement, no new entry.
    text replaces the text of the entry (the whole answer from audible)."""
    if muted_since() is not None:
        log.error("This device is muted, /speak unmute lifts it")
        return 1
    if service_paused():
        log.error("%s", IN_THE_PAUSE)
        return 1
    if (reason := headphones_missing()) is not None:
        log.error("%s", reason)
        return 1
    return render(entry["text"] if text is None else text, _entry_voice(entry),
                  HISTORY_SOURCE)


def replay_command(arguments: list[str]) -> int:
    """replay: without an argument the last output of this device (last.pcm), with N or
    --id an entry of the history, rendered anew; with --full the whole answer of the entry
    (without N the newest that is not an interim sentence), prepared with audible. Exit 0, 1
    error, 2 wrong call."""
    parser = argparse.ArgumentParser(prog="claude_speak.py replay",
                                     description="an earlier answer once more")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("number", nargs="?", type=int,
                       help="entry of the history, 1 is the newest")
    group.add_argument("--id", help="entry of the history with this ID")
    parser.add_argument("--full", action="store_true",
                        help="the whole answer instead of the speech marker, without code, at "
                             f"most about {AUDIBLE_WORDS_MAX} words")
    args = parser.parse_args(arguments)
    newest = args.number is None and args.id is None
    if newest:
        if not args.full:
            return replay()
        args.number = 1
    if args.id is not None and not HISTORY_ID.match(args.id):
        log.error("Not a valid ID: %s", args.id)
        return 1
    if args.number is not None and args.number < 1:
        parser.error("the number begins at 1")
    try:
        entries = history_read()
    except OSError as e:
        log.error("History not readable: %s", e)
        return 1
    if newest:
        # Without a number the newest answer that could be heard: no interim sentence and nothing
        # that stayed silent because of solo (that would mostly hit another project)
        entries = [e for e in entries
                   if not e.get("interim") and e.get("silent") != SILENT_SOLO]
    if args.id is not None:
        entry = next((e for e in entries if e["id"] == args.id), None)
    else:
        entry = entries[args.number - 1] if args.number <= len(entries) else None
    if entry is None:
        log.error("The history is empty" if not entries
                  else "This entry does not exist in the history (any more)")
        return 1
    if not args.full:
        return history_play(entry)
    reply = entry.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        # Older entries, jobs of other devices and the turn of /speak full
        log.error("For this entry only the short version is in the history")
        return 1
    text = audible(reply)
    if not text.strip():
        log.error("There is nothing to read out in this answer")
        return 1
    return history_play(entry, text)


# --- Missed answers ------------------------------------------------------------------------
# Plays afterwards what stayed silent because nobody was there or the device was muted: per session
# only the last answer, the oldest first. A process of its own waits for each answer and then
# determines the list anew, because answers come in meanwhile, and answered sessions drop out.

def _missed_path(name: str) -> Path:
    return player_lock().with_name(name)


def missed_list(now: float | None = None) -> tuple[list[dict], int]:
    """Missed answers, oldest first, and how many sessions are skipped because of a muted project
    or solo. A session counts if its newest entry (without interim sentences) stayed silent, is at
    most MISSED_AGE old and no input came there since: the prompt hook then deletes the note that
    spoken_by reads. If the history is not readable, OSError."""
    now = time.time() if now is None else now
    muted = muted_projects_read(now)
    missed, skipped, seen = [], 0, set()
    for entry in history_read():
        if entry["time"] < now - MISSED_AGE:
            break
        session = str(entry.get("source") or "")
        if entry.get("interim") or not session or session in seen:
            continue
        seen.add(session)
        silent = entry.get("silent")
        if (silent not in (*SILENT_MISSED, SILENT_PROJECT, SILENT_SOLO)
                or not spoken_by(session, entry["text"])):
            continue
        name = str(entry.get("project") or "")
        if (silent not in SILENT_MISSED or project_key(name) in muted
                or solo_silences(name, now)):
            skipped += 1
        else:
            missed.append(entry)
    return missed[::-1], skipped


def missed_end() -> None:
    """For every stop, before the actual stop: the running process sees the mark and ends itself
    together with its output. If missed answers were never played, there is nothing to do."""
    if not _missed_path(MISSED_LOCK).exists():
        return
    try:
        _replace(_missed_path(MISSED_STOP), f"{time.time_ns()}\n".encode())
    except OSError as e:
        log.error("Playing missed answers not stopped: %s", e)


def _missed_stopped(begin: int) -> bool:
    """Whether someone has stopped since begin (nanoseconds)."""
    try:
        return int(_missed_path(MISSED_STOP).read_text(encoding="utf-8")) >= begin
    except FileNotFoundError:
        return False
    except (OSError, ValueError) as e:
        # Not readable means stopped: a run that nobody can halt any more would be worse
        log.error("Stop mark not readable, playing missed answers ends: %s", e)
        return True


def _missed_running() -> bool:
    try:
        with open(_missed_path(MISSED_LOCK), "r+", encoding="utf-8") as lock:
            _lock(lock, 0)
    except TimeoutError:
        return True
    except OSError:
        return False  # never played any yet
    return False


def _missed_preamble(entry: dict, count: int | None) -> str:
    """What sounds before the answer: before the first one the count, before each its project. In
    the text instead of as --announce, because the service speaks that only when the source
    changes."""
    parts = []
    if count == 1:
        parts.append(MISSED_ONE)
    elif count is not None:
        word = _number_word(count) if count < 60 else str(count)
        parts.append(MISSED_SEVERAL.format(word[:1].upper() + word[1:]))
    name = project_display(str(entry.get("project") or ""))
    if name:
        parts.append(MISSED_PROJECT.format(name))
    return " ".join(parts)


def _missed_play(entry: dict, preamble: str, begin: int) -> str:
    """Play one entry and wait for the end; returns the outcome of play. If a stop comes meanwhile,
    it ends the playback and the job in the service. The project goes along as a mark, so that in
    remote mode the computer that computes also leaves out a muted one."""
    environment = dict(os.environ)
    name = str(entry.get("project") or "")
    if name:
        environment[PROJECT_VARIABLE] = environment[ORIGIN_VARIABLE] = name
    text = f"{preamble} {entry['text']}".strip()
    # Without an ID: play would otherwise note a new reason, and the entry is to stay missed until
    # it was really heard
    job = {"args": _speak_options(_entry_voice(entry), MISSED_SOURCE),
           "text": text, "source": MISSED_SOURCE, "wait": True}
    child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "play"],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=environment,
                             **_background())
    deadline = (time.monotonic() + LIMIT_BASE + LIMIT_PER_CHAR * len(text)
                + MISSED_RESERVE)
    with child:
        try:
            child.stdin.write(json.dumps(job).encode())
            child.stdin.close()
        except BrokenPipeError:
            pass  # the process ended already; then its line is missing below
        while child.poll() is None:
            stopped = _missed_stopped(begin)
            if stopped or time.monotonic() > deadline:
                if not stopped:
                    log.error("Missed answers: playback did not end, aborted")
                try:
                    _group_end(child.pid)
                except OSError:
                    pass  # just ended by itself
                _wait(child, 2)
                # The service only after that: otherwise the job might arrive after the stop
                output_stop(MISSED_SOURCE, ["--source", MISSED_SOURCE],
                            os.environ.get("SPEAK_REMOTE", ""))
                return "aborted"
            time.sleep(MISSED_TICK)
            if service_paused():
                deadline += MISSED_TICK
        try:
            return str(json.loads(child.stdout.read())["outcome"])
        except (ValueError, KeyError, TypeError):
            return "aborted"


def _missed_run(begin: int) -> int:
    """The background process: plays until nothing missed is left, someone stops or an answer did
    not play to the end. Only what played to the end counts as heard afterwards."""
    with open(_missed_path(MISSED_LOCK), "a", encoding="utf-8") as lock:
        try:
            _lock(lock, 1)  # whoever only looks holds it briefly too (_missed_running)
        except TimeoutError:
            log.info("Missed answers are playing already")
            return 0
        # Heard or passed over: if the note in the history fails, the entry would play endlessly
        settled: set[str] = set()
        played = 0
        while not _missed_stopped(begin):
            pending = [e for e in missed_list()[0] if e["id"] not in settled]
            if not pending:
                log.info("Missed answers done, %d answer(s) played", played)
                return 0
            entry = pending[0]
            preamble = _missed_preamble(entry, None if played else len(pending))
            outcome = _missed_play(entry, preamble, begin)
            if outcome == "played":
                played += 1
                history_silent(entry["id"], "")
            elif outcome != "project":
                log.info("Missed answers end after %d answer(s): %s", played, outcome)
                return 0
            settled.add(entry["id"])
        log.info("Missed answers stopped after %d answer(s)", played)
        return 0


def missed_start() -> tuple[int, str]:
    """Begin playing missed answers in the background. Returns exit code and sentence for the user:
    0 started or nothing missed, 1 does not work right now."""
    if muted_since() is not None:
        return 1, "This device is muted, /speak unmute lifts it"
    if service_paused():
        return 1, IN_THE_PAUSE
    if (reason := headphones_missing()) is not None:
        return 1, reason
    if _missed_running():
        return 1, "Missed answers are playing already, stop ends that"
    try:
        missed, skipped = missed_list()
    except OSError as e:
        return 1, f"History not readable: {e}"
    rest = ""
    if skipped:
        rest = (f" {skipped} more from silent projects "
                f"{'stays' if skipped == 1 else 'stay'} out.")
    if not missed:
        return 0, "Nothing missed." + rest
    try:
        # Create it before the start: without the file a stop would write no mark
        _missed_path(MISSED_LOCK).parent.mkdir(parents=True, exist_ok=True)
        _missed_path(MISSED_LOCK).touch()
        with open(playback_log(), "a", encoding="utf-8") as log_file:
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "missed",
                              MISSED_RUN, str(time.time_ns())], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=log_file, **_background())
    except OSError as e:
        return 1, f"Missed answers cannot be started: {e}"
    count = "1 missed answer" if len(missed) == 1 else f"{len(missed)} missed answers"
    return 0, f"{count}, the oldest first. Stop ends the playback." + rest


def missed_command(arguments: list[str]) -> int:
    """missed: play missed answers, returns at once; with --json only the list. Exit 0, 1 if it does
    not work or the history is not readable, 2 on a wrong call. With --json always one line with ok,
    so that the app tells empty from broken."""
    if arguments[:1] == [MISSED_RUN] and arguments[1:] and arguments[1].isdigit():
        try:
            return _missed_run(int(arguments[1]))
        except OSError as e:
            log.error("Playing missed answers failed: %s", e)
            return 1
    parser = argparse.ArgumentParser(prog="claude_speak.py missed",
                                     description="play missed answers, per session the last one, "
                                                 "the oldest first")
    parser.add_argument("--json", action="store_true",
                        help="play nothing, only the list as JSON")
    args = parser.parse_args(arguments)
    if not args.json:
        rc, sentence = missed_start()
        print(sentence, file=sys.stderr if rc else sys.stdout)
        return rc
    try:
        missed, skipped = missed_list()
    except OSError as e:
        print(json.dumps({"ok": False, "error": f"History not readable: {e}"},
                         ensure_ascii=False))
        return 1
    now = time.time()
    print(json.dumps({"ok": True, "skipped": skipped, "running": _missed_running(),
                      "entries": [
                          {"id": e["id"], "when": _when(e["time"], now),
                           "project": str(e.get("project") or ""), "preview": _preview(e["text"]),
                           "silent": e["silent"]} for e in missed]}, ensure_ascii=False))
    return 0


def notice(payload: dict) -> str:
    """Sentence for a notification hook; empty if the type has none or the conversation mode
    of the session is not recognizably on."""
    sentence = NOTICES.get(str(payload.get("notification_type") or ""), "")
    if not sentence:
        return ""
    state = conversation_mode(payload)
    if state != "on":
        log.info("Notice %s without sound: conversation mode %s", payload.get("notification_type"),
                 state or "not detectable")
        return ""
    if "AskUserQuestion" in str(payload.get("message") or ""):
        return QUESTION
    return sentence


def secret_suspected(text: str) -> bool:
    """Whether the text looks like credentials (SECRET, LONG_STRING)."""
    if SECRET.search(text):
        return True
    return any(re.search(r"[A-Z]", k) and re.search(r"[a-z]", k) and re.search(r"\d", k)
               for k in LONG_STRING.findall(text))


def _speakable(value: object) -> str:
    """Text from tool_input for the voice: without backticks and asterisks from Markdown,
    whitespace collapsed and without the brackets around [one] word; empty if it is not text."""
    if not isinstance(value, str):
        return ""
    return " ".join(_BRACKET_WORD.sub(r"\1", value.replace("`", "").replace("*", "")).split())


def _with_period(text: str) -> str:
    return text if text.endswith((".", "?", "!", ":")) else text + "."


def question_sentence(payload: dict) -> str:
    """Announcement for the PreToolUse hook: for AskUserQuestion the first question if it has
    at most QUESTION_WHOLE_MAX characters, otherwise its topic (header) or without a topic
    QUESTION; then the numbered options, so that one can answer with the number key. For
    ExitPlanMode PLAN. Too long, without a question or with suspected credentials: QUESTION
    alone. Empty for another tool."""
    tool = str(payload.get("tool_name") or "")
    if tool == "ExitPlanMode":
        return PLAN
    if tool != "AskUserQuestion":
        return ""
    values = payload.get("tool_input")
    questions = values.get("questions") if isinstance(values, dict) else None
    first = questions[0] if isinstance(questions, list) and questions else None
    question = _speakable(first.get("question")) if isinstance(first, dict) else ""
    question = CHOICE_MARK.sub("", question)
    if not question:
        return QUESTION
    options = first.get("options")
    options = options if isinstance(options, list) else []
    names = [RECOMMENDED.sub(", recommended", _speakable(o.get("label")))
             for o in options if isinstance(o, dict)]
    readable = bool(names) and len(names) <= len(ORDINALS) and all(names)
    if len(question) <= QUESTION_WHOLE_MAX:
        parts = [f"Claude asks: {_with_period(question)}"]
    else:
        topic = _speakable(first.get("header")).rstrip(".:")
        if not topic and not readable:
            return QUESTION
        parts = [f"{QUESTION_TOPIC} {topic}." if topic else QUESTION]
    if readable:
        parts += [f"{ORDINALS[i]}: {_with_period(n)}" for i, n in enumerate(names)]
    else:
        parts.append("The options are in the window.")
    if first.get("multiSelect") is True:
        parts.append("You can choose several.")
    extra = MORE_QUESTIONS.get(len(questions) - 1, "")
    if extra:
        parts.append(extra)
    sentence = " ".join(parts)
    if len(sentence) > QUESTION_MAX:
        log.info("Question too long for the announcement (%d characters)", len(sentence))
        return QUESTION
    if secret_suspected(sentence):
        log_line("Question with suspected credentials, fixed sentence spoken")
        return QUESTION
    return sentence


def approval_sentence(payload: dict) -> str:
    """Announcement for the PermissionRequest hook: what the approval is for and, where Claude
    passes it along, the description (Bash: description), never the command itself. Empty for
    question and plan, which the PreToolUse hook announces."""
    tool = str(payload.get("tool_name") or "")
    if tool in QUESTION_TOOLS:
        return ""
    purpose = APPROVAL_PURPOSE.get(tool) or (APPROVAL_MCP if tool.startswith("mcp__") else "")
    sentence = f"{APPROVAL} {purpose}" if purpose else APPROVAL
    values = payload.get("tool_input")
    reason = _speakable(values.get("description")) if isinstance(values, dict) else ""
    if reason and secret_suspected(reason):
        log_line(f"Approval for {tool}: description with suspected credentials "
                 "not spoken")
        reason = ""
    if reason and len(reason) <= APPROVAL_REASON_MAX:
        return f"{sentence}: {_with_period(reason)}"
    return sentence + "."


def _announced_path(session: str) -> Path:
    return state_dir() / "announced" / _ident(session)


def announced_record(session: str) -> None:
    """For question and approval: the question or approval sounded already, the notification
    hook about 6 s later stays silent (recently_announced)."""
    if not session:
        return
    target = _announced_path(session)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        _clear_old(target.parent)
        target.write_text(f"{time.time():.3f}\n", encoding="utf-8")
    except OSError as e:
        log.error("Announcement not recorded: %s", e)


def recently_announced(session: str) -> bool:
    if not session:
        return False
    try:
        moment = float(_announced_path(session).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return False
    return 0 <= time.time() - moment <= ANNOUNCE_WINDOW


def announced_forget(session: str) -> None:
    """For the prompt hook: after a new input no announcement from the turn before counts."""
    if not session:
        return
    try:
        _announced_path(session).unlink(missing_ok=True)
    except OSError as e:
        log.error("Announcement not forgotten: %s", e)


def announcement_while_waiting(payload: dict, event: str) -> str:
    """Sentence for question (PreToolUse) or approval (PermissionRequest); empty if the tool has
    none or the conversation mode of the session is not recognizably on."""
    sentence = question_sentence(payload) if event == "question" else approval_sentence(payload)
    if not sentence:
        return ""
    state = conversation_mode(payload)
    if state != "on":
        log.info("Announcement %s without sound: conversation mode %s", event,
                 state or "not recognizable")
        return ""
    return sentence


def _number_word(number: int) -> str:
    """0 to 59 as a word, for times of day; the voice does not read digits reliably."""
    if number < 20:
        return NUMBER_WORDS[number]
    tens, ones = divmod(number, 10)
    if not ones:
        return TENS[tens]
    return TENS[tens] + "-" + NUMBER_WORDS[ones]


def _ordinal(number: int) -> str:
    """1 to 31 as an ordinal after the month, for the day of the month ("December eighteenth")."""
    if number >= 20:
        tens, ones = divmod(number, 10)
        return TENS[tens][:-1] + "ieth" if not ones else f"{TENS[tens]}-{_ordinal(ones)}"
    return {1: "first", 2: "second", 3: "third", 5: "fifth", 8: "eighth", 9: "ninth",
            12: "twelfth"}.get(number, NUMBER_WORDS[number] + "th")


def _limit_sentence(text: str) -> str:
    """At a subscription limit with a time: which limit and when it continues, for the weekly
    limit with the day; else empty."""
    hit = LIMIT_TEXT.search(text)
    if not hit:
        return ""
    kind, month, day, hour, minute, meridiem = hit.groups()
    hour, minute = int(hour), int(minute or 0)
    if not (1 <= hour <= 12 and minute < 60):
        return ""
    date = ""
    if month:
        name = MONTHS.get(month.lower())
        if not name or not 1 <= int(day) <= 31:
            return ""
        date = f"on {name} {_ordinal(int(day))} "
    # 12-hour clock as in the message; minutes below ten as "oh five"
    clock = _number_word(hour)
    moment = (f"{clock} {'oh ' if minute < 10 else ''}{_number_word(minute)} {meridiem.upper()}"
              if minute else f"{clock} {meridiem.upper()}")
    return f"{LIMIT_NAME[kind.lower()]} is reached. It continues {date}at {moment}."


def abort_error(payload: dict) -> str:
    """The field error, restricted to lower case letters and underscore; it ends up in the
    log."""
    return re.sub(r"[^a-z_]", "", str(payload.get("error") or "").lower())[:40] or "none"


def abort_sentence(payload: dict) -> str:
    """Sentence for the StopFailure hook by the field error. last_assistant_message and
    error_details it never speaks, from the error text it reads only the time of a limit."""
    error = abort_error(payload)
    if error == "rate_limit":
        sentence = _limit_sentence(str(payload.get("last_assistant_message") or ""))
        if sentence:
            return sentence
    if error in ABORT_ACCOUNT:
        return ABORT_ACCOUNT_SENTENCE
    return ABORT_SENTENCES.get(error, ABORT_OTHER)


def _abort_path(payload: dict) -> Path:
    """File per key under aborted/: limit and account errors for the whole account (for the
    limit with its time), everything else per session and error."""
    error = abort_error(payload)
    dir = state_dir() / "aborted"
    if error == "rate_limit" or error in ABORT_ACCOUNT:
        hit = LIMIT_TEXT.search(str(payload.get("last_assistant_message") or ""))
        suffix = " ".join(g or "" for g in hit.groups()).lower() if hit else ""
        return dir / ("account-" + _ident(f"{error} {suffix}"))
    return dir / f"{_ident(str(payload.get('session_id') or ''))}-{error}"


def abort_new(payload: dict) -> bool:
    """Whether this abort was not yet announced within ABORT_WINDOW; records it then."""
    path = _abort_path(payload)
    try:
        if 0 <= time.time() - path.stat().st_mtime <= ABORT_WINDOW:
            return False
    except OSError:
        pass  # never announced yet
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        _clear_old(path.parent)
        path.write_text(f"{time.time():.3f}\n", encoding="utf-8")
    except OSError as e:
        log.error("Abort not recorded: %s", e)
    return True


def aborted_forget(session: str) -> None:
    """For the prompt hook: after "go on" another error of this session sounds again. Limit and
    account errors count for the account and stay."""
    if not session:
        return
    dir = state_dir() / "aborted"
    try:
        for path in dir.glob(_ident(session) + "-*"):
            path.unlink(missing_ok=True)
    except OSError as e:
        log.error("Abort not forgotten: %s", e)


def abort_announcement(payload: dict) -> str:
    """Sentence for the StopFailure hook; empty if the session is not in conversation mode or
    the same abort was just announced. Every abort gets a line in playback.log."""
    line = (f"Abort by error {abort_error(payload)} "
            f"({_ident(str(payload.get('session_id') or ''))})")
    state = conversation_mode(payload)
    if state != "on":
        log_line(f"{line}, silent: conversation mode {state or 'not recognizable'}")
        return ""
    if not abort_new(payload):
        log_line(f"{line}, silent: announced already")
        return ""
    log_line(f"{line}, announced")
    return abort_sentence(payload)


def _turn_backwards(transcript: str, window: int = TURN_WINDOW):
    """The blocks of Claude's entries since the last input, from the end, per entry as a list.
    Only the end of the transcript is read (window bytes). An input is an entry of the user that
    is not a tool result; the answer to AskUserQuestion comes as a tool result."""
    with open(transcript, "rb") as file:
        file.seek(0, os.SEEK_END)
        file.seek(max(0, file.tell() - window))
        # Split only at \n: JSON leaves U+2028 and U+0085 unescaped, and splitlines would split
        # an entry there into two unreadable halves
        lines = file.read().split(b"\n")
    for line in reversed(lines):
        try:
            entry = json_read(line.decode("utf-8", errors="replace"))
        except ValueError:
            continue  # also the cut first line of the window
        if not isinstance(entry, dict):
            continue
        msg = entry.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if entry.get("type") == "user" and not entry.get("isMeta"):
            if isinstance(content, str) or (isinstance(content, list) and not any(
                    isinstance(b, dict) and b.get("type") == "tool_result" for b in content)):
                return
        elif entry.get("type") == "assistant" and isinstance(content, list):
            yield [b for b in content if isinstance(b, dict)]


def marker_in_turn(transcript: str) -> tuple[str, str]:
    """Content of the last speech marker in Claude's texts since the last input and the voice it
    names (marker_voice); both empty without a marker. Before a question the marker stands in the
    text right before it."""
    for blocks in _turn_backwards(transcript):
        # Each block on its own: an open code block in one would otherwise hide the marker in the
        # next
        for b in reversed(blocks):
            if b.get("type") == "text":
                block = str(b.get("text", ""))
                text = spoken_text(block)
                if text:
                    return text, marker_voice(block)
    return "", ""


def tool_in_turn(transcript: str, payload: dict, window: int = TURN_WINDOW) -> bool:
    """Whether the call that question or approval runs for is in the transcript already: by
    tool_use_id, without it by tool and input. If it is there, the text before it is too."""
    tool_id = payload.get("tool_use_id")
    for blocks in _turn_backwards(transcript, window):
        for b in blocks:
            if b.get("type") != "tool_use":
                continue
            if tool_id:
                if b.get("id") == tool_id:
                    return True
            elif (b.get("name") == payload.get("tool_name")
                  and b.get("input") == payload.get("tool_input")):
                return True
    return False


def subagent_transcripts(transcript: str) -> list[Path]:
    """The latest transcripts of the subagents of this session, the latest first, at most
    SUBAGENTS_CHECK. Claude Code puts them under <session>/subagents/agent-*.jsonl, next to
    transcript_path (<session>.jsonl)."""
    dir = Path(transcript).with_suffix("") / "subagents"
    files = []
    try:
        for path in dir.glob("agent-*.jsonl"):
            try:
                files.append((path.stat().st_mtime, path))
            except OSError:
                continue  # cleared away between glob and stat
    except OSError:
        return []
    return [path for _, path in sorted(files, reverse=True)[:SUBAGENTS_CHECK]]


def call_of_a_subagent(transcript: str, payload: dict) -> bool:
    """Whether the call that approval runs for is in the transcript of a subagent."""
    for path in subagent_transcripts(transcript):
        try:
            if tool_in_turn(str(path), payload, SUBAGENT_WINDOW):
                return True
        except (OSError, ValueError):
            continue
    return False


def transcript_await(payload: dict, wait: float = TRANSCRIPT_WAIT) -> str:
    """For question and approval: Claude Code writes the transcript with a delay, the text with
    the marker before the call may still be missing there (measured on 2026-12-02). Waits at
    most wait seconds; the hooks run asynchronously, the window does not wait along. An
    approval from a subagent waits only until its call is in that subagent's transcript.
    Returns the outcome for the measuring points of the chain: main, subagent, timeout,
    no_transcript or error."""
    transcript = str(payload.get("transcript_path") or "")
    if not transcript:
        return "no_transcript"
    # Question and plan exist only in the main thread
    subagents = payload.get("tool_name") not in QUESTION_TOOLS
    begin = time.monotonic()
    deadline = begin + wait
    while True:
        try:
            if tool_in_turn(transcript, payload):
                return "main"
        except (OSError, ValueError):
            return "error"  # open_marker reports the error
        if subagents and call_of_a_subagent(transcript, payload):
            # Field agent_id only written along: whether it reliably marks the subagent is not
            # measured
            log.info("Call in the transcript of a subagent after %.1f s, announcement without "
                     "waiting (agent_id %s)", time.monotonic() - begin,
                     "present" if payload.get("agent_id") else "missing")
            return "subagent"
        if time.monotonic() >= deadline:
            log.info("Call not in the transcript after %.0f s, announcement without waiting "
                     "(agent_id %s)", wait,
                     "present" if payload.get("agent_id") else "missing")
            return "timeout"
        time.sleep(0.1)


def approval_transcript(payload: dict) -> str:
    """In which transcript the call of an approval stands: with agent_id in that of this subagent,
    otherwise in that of the main thread; empty if the values are missing or do not fit."""
    transcript, agent = payload.get("transcript_path"), payload.get("agent_id")
    if not isinstance(transcript, str) or not transcript:
        return ""
    if not agent:
        return transcript
    if not (isinstance(agent, str) and CALL_ID.fullmatch(agent)):
        return ""
    return str(Path(transcript).with_suffix("") / "subagents" / f"agent-{agent}.jsonl")


def _entry_ms(entry: dict) -> float:
    """timestamp of an entry in the transcript in epoch ms; 0 if it is missing or unreadable."""
    try:
        return datetime.datetime.fromisoformat(
            str(entry.get("timestamp")).replace("Z", "+00:00")).timestamp() * 1000
    except ValueError:
        return 0


def calls_of_approval(file: str, payload: dict, start_ms: int) -> list[str]:
    """IDs of the calls this approval can be about: same tool, same input, made at most
    CALL_AT_MOST before start_ms (start of the hook) and at the latest CALL_AFTER_START after it,
    without a result from before start_ms. An earlier identical call thus does not count: its
    result is already there and would silence the open approval."""
    with open(file, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - TURN_WINDOW))
        lines = f.read().split(b"\n")
    hits: dict[str, None] = {}
    for line in lines:
        if b'"tool_use"' not in line and b'"tool_result"' not in line:
            continue
        try:
            entry = json_read(line.decode("utf-8", errors="replace"))
        except ValueError:
            continue  # also the cut-off first line of the window
        msg = entry.get("message") if isinstance(entry, dict) else None
        content = msg.get("content") if isinstance(msg, dict) else None
        # Only these two kinds: Claude Code stores copies of the requests next to them
        # (api-request-blob), with the same blocks but without a timestamp
        kind = entry.get("type") if isinstance(content, list) else None
        if kind not in ("assistant", "user"):
            continue
        moment = _entry_ms(entry)
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use" and kind == "assistant":
                if (isinstance(b.get("id"), str) and b.get("name") == payload.get("tool_name")
                        and b.get("input") == payload.get("tool_input")
                        and start_ms - CALL_AT_MOST * 1000 <= moment
                        <= start_ms + CALL_AFTER_START * 1000):
                    hits[b["id"]] = None
            elif b.get("type") == "tool_result" and kind == "user" and moment < start_ms:
                hits.pop(b.get("tool_use_id"), None)
    return list(hits)


def result_of_approval(payload: dict, start_ms: int, deadline: float) -> tuple[str, dict]:
    """For approval: how the service recognizes that the command is finished. PermissionRequest
    names no tool_use_id, therefore the hook searches for the call in the transcript until
    deadline (monotonic); only a single hit counts. Without one the announcement sounds to its
    end: better that than an open approval that falls silent. Every call belongs to at most one
    approval (folder approvals): if an identical, already approved command is still running, the
    next approval would otherwise get its ID as long as its own call is missing in the transcript.
    First the outcome for the line of the chain: found, several, none. The transcript is read again
    only if it grew."""
    file = approval_transcript(payload) if WATCH_RESULT else ""
    assigned = state_dir() / "approvals"
    seen = -1  # size of the file at the last look
    while file:
        idents = []
        try:
            size = os.stat(file).st_size
            if size != seen:
                idents = [k for k in calls_of_approval(file, payload, start_ms)
                          if not (assigned / _ident(k)).exists()]
                seen = size
        except (OSError, ValueError):  # ValueError: null byte in the path
            pass  # The transcript of a subagent may only be about to appear
        if len(idents) > 1:
            return "several", {}
        if idents:
            try:
                assigned.mkdir(parents=True, exist_ok=True)
                _clear_old(assigned)
                (assigned / _ident(idents[0])).touch(exist_ok=False)
            except OSError as e:
                log.error("Call of the approval not recorded: %s", e)
                return "none", {}
            # from: a result from before that can only be written late and belong to an earlier
            # identical command
            return "found", {"id": idents[0], "file": file, "from": start_ms}
        if time.monotonic() >= deadline:
            break
        time.sleep(0.1)
    return "none", {}


def result_later(payload: dict, start_ms: int) -> dict:
    """For approval, if its call is not in the transcript yet: like result_of_approval, only with
    the file into which id_supply writes the ID; empty without a transcript."""
    file = approval_transcript(payload) if WATCH_RESULT else ""
    if not file:
        return {}
    target = state_dir() / "approvals" / f"later-{os.getpid()}-{start_ms}"
    return {"later": str(target), "file": file, "from": start_ms}


def id_supply(payload: dict, start_ms: int, target: Path) -> str:
    """After the handover to the service: go on searching for the call of the approval, at most
    CALL_LATER seconds, and write its ID to target, where the service expects it
    (speech_service.py --id-from). The hook searches and not the service, so that the assignment
    stands in one place. Claude Code does not wait along, the hook runs asynchronously. Returns the
    ID, empty without one; then the announcement sounds to its end."""
    ident = result_of_approval(payload, start_ms,
                               time.monotonic() + CALL_LATER)[1].get("id", "")
    if not ident:
        return ""
    new = target.with_name(f"{target.name}.new")
    try:
        new.write_text(ident + "\n", encoding="utf-8")
        os.replace(new, target)  # the service never reads half an ID
    except OSError as e:
        log.error("ID of the call not supplied: %s", e)
        return ""
    return ident


def _spoken_path(session: str) -> Path:
    return state_dir() / "spoken" / _ident(session)


def spoken_record(session: str, text: str, source: str) -> None:
    """Records which marker was spoken last and by which hook (SPOKEN_*); this way neither of
    the two hooks speaks the same marker a second time."""
    if not session:
        return
    target = _spoken_path(session)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        _clear_old(target.parent)
        target.write_text(f"{source} {hashlib.sha256(text.encode()).hexdigest()}\n",
                          encoding="utf-8")
    except OSError as e:
        log.error("Spoken marker not recorded: %s", e)


def spoken_forget(session: str) -> None:
    """For the prompt hook: a new input begins a new turn. An identical marker in it is a new
    answer and sounds again, also in the notification hook."""
    if not session:
        return
    try:
        _spoken_path(session).unlink(missing_ok=True)
    except OSError as e:
        log.error("Spoken marker not forgotten: %s", e)


def spoken_by(session: str, text: str) -> str:
    """Which hook spoke this marker last (SPOKEN_*), otherwise empty."""
    if not session:
        return ""
    try:
        source, value = _spoken_path(session).read_text(encoding="utf-8").split()[:2]
    except (OSError, ValueError):
        return ""
    return source if value == hashlib.sha256(text.encode()).hexdigest() else ""


def open_marker(payload: dict) -> tuple[str, str]:
    """For notification, question, approval and abort: the marker in the running turn that no
    hook has spoken yet, and the voice it names; both empty without one. If Claude writes the
    answer with its marker before a question, the turn ends only after the user's answer, and the
    stop hook would come too late or never see the marker; after an abort by an error it does not
    come at all."""
    transcript = str(payload.get("transcript_path") or "")
    session = str(payload.get("session_id") or "")
    if not transcript:
        return "", ""
    try:
        text, requested = marker_in_turn(transcript)
    except (OSError, ValueError) as e:  # ValueError: null byte in the path
        log.error("Transcript not readable: %s", e)
        return "", ""
    if not text or spoken_by(session, text):
        return "", ""
    spoken_record(session, text, SPOKEN_NOTICE)
    if secret_suspected(text):
        # Recorded as spoken: the stop hook does not speak it afterwards either
        log_line(f"{SUSPECT_MARKER} ({_ident(session)})")
        return "", ""
    return text, requested


# --- Interim sentence --------------------------------------------------------------------

def interim_possible() -> bool:
    """Whether interim sentences can sound here: not switched off with INTERIM_OFF=0, and the hook
    MessageDisplay is registered. Otherwise the SessionStart hook leaves out the section from
    speak.md, and Claude writes no marker that nobody speaks."""
    if os.environ.get(INTERIM_OFF) == "0":
        return False
    try:
        registered = hooks_read(settings_read()[0])[1]
    except (OSError, UnicodeDecodeError, ValueError):
        return False
    return HOOKS["MessageDisplay"] in registered.get("MessageDisplay", [])


def interim_launch(payload: dict) -> None:
    """From the hook display: if an interim marker stands in the shown text, a process of its own
    takes over (interim), so that the display does not wait. Whether the marker counts and may
    sound, only that process checks. Text of a subagent does not trigger MessageDisplay (measured
    on Stimmwerk on 2026-12-22 with Claude Code 2.1.353); agent_id catches a version that changes
    that."""
    delta = payload.get("delta")
    if not isinstance(delta, str) or payload.get("agent_id") or not INTERIM_MARKER.search(delta):
        return
    with open(playback_log(), "a", encoding="utf-8") as log_file:
        child = subprocess.Popen([sys.executable, str(SCRIPT), "interim"],
                                 stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                 stderr=log_file, **_background())
    child.stdin.write(json.dumps({**payload, "interim": _STARTED[0]}).encode())
    child.stdin.close()


def _text_block_with(transcript: str, content: str) -> str:
    """The latest text block of this turn whose interim marker carries content; empty without."""
    for blocks in _turn_backwards(transcript):
        for b in reversed(blocks):
            if b.get("type") == "text":
                block = str(b.get("text", ""))
                if marker_find(block, INTERIM_MARKER) == content:
                    return block
    return ""


def interim_sentence(payload: dict) -> tuple[str, str]:
    """The interim sentence of a message and the voice it names; both empty if none counts. Through
    the Agent SDK (T3 Code) the message comes at once. The terminal sends it line by line, and a
    line does not reveal whether it stands in a code block; but the whole text is already in the
    transcript then (measured on Stimmwerk on 2026-12-22). If the message also carries a speech
    marker, it is the finished answer or stands before a question, and only the speech marker
    sounds."""
    text = str(payload.get("delta") or "")
    content = marker_find(text, INTERIM_MARKER)
    if not content:
        return "", ""
    if payload.get("index") != 0 or payload.get("final") is not True:
        transcript = str(payload.get("transcript_path") or "")
        text = ""
        deadline = time.monotonic() + TRANSCRIPT_WAIT
        while transcript and not text:
            try:
                text = _text_block_with(transcript, content)
            except (OSError, ValueError) as e:  # ValueError: null byte in the path
                log.error("Transcript not readable: %s", e)
                break
            if not text and time.monotonic() >= deadline:
                log.info("Interim sentence not in the transcript, it stays silent")
                break
            if not text:
                time.sleep(0.1)
    if not text or marker_find(text) is not None:
        return "", ""
    return content, marker_voice(text, INTERIM_MARKER)


def interim(payload: dict) -> None:
    """In the process that interim_launch starts: speak the interim sentence, with voice, device
    choice, history and mute switches like an answer. It does not count as a spoken marker
    (spoken_record): the stop hook speaks afterwards as always."""
    session = str(payload.get("session_id") or "")
    if (os.environ.get("SPEAK_OFF") == "1" or os.environ.get(INTERIM_OFF) == "0"
            or mode_read(session) in ("off", "file")):
        return
    text, requested = interim_sentence(payload)
    if not text:
        return
    if secret_suspected(text):
        log_line(f"{SUSPECT_MARKER} ({_ident(session)})")
        return
    # Like a finished answer: a muted project lets only questions and approvals through
    name = project(payload)
    if name and not os.environ.get("SPEAK_REMOTE") and project_muted_until(name) is not None:
        history_note(payload, text, project_voice(payload, requested), silent=SILENT_PROJECT,
                     interim=True)
        return
    if name:
        os.environ[PROJECT_VARIABLE] = name
    ms = payload.get("interim")
    speak_out(payload, text, text, requested=requested,
              interim=ms if isinstance(ms, int) else _STARTED[0])
    if _CLOCK is not None and "handover" in _CLOCK.marks:
        chain_report(_CLOCK, "interim", session, payload, "")


# --- Settings per device ------------------------------------------------------------------

def config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "voicemill" / "speak.conf"


def config_read(path: Path) -> tuple[dict[str, str], list[str]]:
    """Values from the settings file and messages about lines that do not count. One line
    per variable, NAME=VALUE, values quoted as in the shell; # starts a comment. Without a
    file empty."""
    try:
        if path.exists() and not path.is_file():
            # A pipe at this place would hold the hook while reading
            return {}, [f"{path} is not a file"]
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}, []
    except (OSError, UnicodeDecodeError) as e:
        return {}, [f"{path} not readable: {e}"]
    values: dict[str, str] = {}
    messages = []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, equals, value = line.partition("=")
        name = name.strip()
        if name == "SPEAK_OFF":
            messages.append(f"Line {number}: SPEAK_OFF belongs in the environment of the "
                            "service without a user, the file would mute the whole device")
            continue
        if not equals or name not in CONFIG_NAMES:
            messages.append(f"Line {number}: {name or line} is not a setting "
                            f"({', '.join(CONFIG_NAMES)})")
            continue
        if "\0" in value:
            # os.environ would not take the value, the hook would end with a traceback
            messages.append(f"Line {number}: {name} contains a null character")
            continue
        try:
            parts = shlex.split(_strip_comment(value))
            # One word, also quoted with spaces ('a b'), counts as written; several stay
            # one command, which SPEAK_PLAYER splits again
            values[name] = parts[0] if len(parts) == 1 else shlex.join(parts)
        except ValueError as e:
            messages.append(f"Line {number}: {name} not readable ({e})")
    return values, messages


def _strip_comment(value: str) -> str:
    """Value up to the comment. # starts it as in the shell only at the start of a word and
    outside of quotes; shlex would also see it in the middle of a word (a#b). A copy is in
    speech_service.py (SPEECH_SERVICE_IDLE), a test keeps both equal."""
    open_quote = ""  # open quotation mark
    escaped = False
    word_start = True
    for i, char in enumerate(value):
        before, word_start = word_start, False
        if escaped:
            escaped = False
        elif open_quote:
            if char == open_quote:
                open_quote = ""
            elif char == "\\" and open_quote == '"':
                escaped = True
        elif char == "\\":
            escaped = True
        elif char in "'\"":
            open_quote = char
        elif char == "#" and before:
            return value[:i]
        elif char.isspace():
            word_start = True
    return value


# Names that config_apply set from the file: for the stop word the prefix of the stop hook
# comes before them (stop_devices)
FROM_FILE: set[str] = set()


def config_apply(report: bool = True) -> None:
    """Settings file as defaults into the environment: what is already set (prefix in the
    hook command, env in settings.json) comes before the file. Without report it keeps quiet
    about lines that do not count; check names them itself."""
    values, messages = config_read(config_path())
    for message in messages if report else ():
        log.error("Settings: %s", message)
    for name, value in values.items():
        if name not in os.environ:
            os.environ[name] = value
            FROM_FILE.add(name)


# --- check -------------------------------------------------------------------------------

def settings_path() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"


def _ours(name: str) -> bool:
    """Variable of this integration: SPEAK_* and the idle time of the service, which the
    stop hook starts and which inherits its environment."""
    return name.startswith("SPEAK_") or name == IDLE_SERVICE


def hooks_read(data: dict) -> tuple[dict[str, str], dict[str, list[str]],
                                    dict[str, dict[str, str]]]:
    """From settings.json: the SPEAK_* variables and SPEECH_SERVICE_IDLE under env, per
    event the subcommands of this script that are registered there, and per event the same
    variables before the command with the matching subcommand (at the first such
    entry)."""
    env = data.get("env")
    environment = {k: str(v) for k, v in (env.items() if isinstance(env, dict) else ())
                   if _ours(k)}
    registered: dict[str, list[str]] = {}
    prefixes: dict[str, dict[str, str]] = {}
    for e in entries(data):
        registered.setdefault(e.event, []).append(e.subcommand)
        if e.subcommand != HOOKS.get(e.event) or e.event in prefixes:
            continue
        prefix = prefixes[e.event] = {}
        try:
            parts = shlex.split(e.prefix)
        except ValueError:
            parts = e.prefix.split()
        for part in parts:
            name, _, value = part.partition("=")
            if _ours(name):
                prefix[name] = value
    return environment, registered, prefixes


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


def _run(command: list[str], deadline: float) -> tuple[int, str, str]:
    """Command with a deadline; returns exit code (124 on timeout), stdout, last stderr line."""
    try:
        run = _execute(command, None, deadline)
    except subprocess.TimeoutExpired:
        return 124, "", f"no answer after {deadline:g} s"
    except OSError as e:
        return 127, "", str(e)
    # UTF-8 explicitly: on Windows the default would be cp1252, and non-ASCII characters in
    # messages from the Mac would arrive garbled. Line endings as with text=True
    out, error = (t.decode("utf-8", "replace").replace("\r\n", "\n")
                  for t in (run.stdout, run.stderr))
    lines = error.strip().splitlines()
    return run.returncode, out, lines[-1] if lines else ""


def _version_here() -> str:
    # VERSION first (bundle of the app): without Command Line Tools git opened a dialog
    try:
        version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        version = ""
    if version:
        return version
    rc, out, _ = _run(["git", "-C", str(REPO), "describe", "--tags", "--always", "--dirty"],
                      STOP_TIMEOUT)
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


MICROPHONE_EXEMPT = (f"a program that holds it permanently is exempted by set "
                     f"{MICROPHONE_IGNORE}=… with its bundle ID")


def _duck_check() -> str:
    """Line Ducking in check, if the switch lies. Whether a watch runs, F_GETLK asks on its lock,
    without taking it: a watch that is just starting would otherwise end with exit 3."""
    if sys.platform != "darwin":
        return "ducking other sounds works only on macOS; duck off clears it away"
    level = f"other sounds while speaking at {duck_level_read()} %"
    try:
        module = duck_module()
        running, _ = module.lock_check(player_lock().with_name(module.WATCH_LOCK))
        soundsource = module.soundsource_running()
        rests = _soundsource_rests(module) if soundsource else ""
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
        module = duck_module()
        dir = player_lock().parent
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
    python = core_python()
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
    ignore = config_read(config_path())[0].get(MICROPHONE_IGNORE, "")
    rc, out, error = _run([str(python), "-I", "-B", str(microphone_script()), "--json",
                           f"--ignore={ignore}"], STOP_TIMEOUT)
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
    device = headphones_read()
    if not HEADPHONES_PY:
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
        rerouted = duck_module().soundsource_running()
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
    plays_here = not target and not WINDOWS and (not devices() or HERE in devices())
    if let_finish_on():
        running = isinstance(status, dict) and status.get("state") not in (None, "off")
        if plays_here and running and "let_finish" not in status:
            return ("on, but the running service is older and goes on interrupting answers; "
                    "speak.sh --quit restarts it")
        return None
    if not plays_here or core_python() is None:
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

    path = settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as e:
        report("Hooks", f"{path} not readable: {e}", True)
        data = {}
    environment, registered, prefixes = hooks_read(data)
    file, messages = config_read(config_path())
    if file or messages:
        report("File", f"{config_path()}: {len(file)} setting(s)")
    for message in messages:
        report("File", message, True)
    if data:
        for event, subcommand in HOOKS.items():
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
        lacking = [e for e in HOOKS_WAITING if HOOKS[e] not in registered.get(e, [])]
        if 0 < len(lacking) < len(HOOKS_WAITING):
            # Say an older setup with Notification only: questions and approvals then sound only
            # after about 6 s and without the question
            report("Hooks", f"Announcement while waiting only partly registered, missing "
                   f"{', '.join(lacking)} (register --announce-waiting adds them)", notice=True)
        if (HOOKS["Stop"] in registered.get("Stop", [])
                and HOOKS["StopFailure"] not in registered.get("StopFailure", [])):
            # A setup from before the hook: without a notice nobody would see it
            report("Hooks", "Without StopFailure an abort by an error stays silent, say at the "
                   "usage limit (register adds it)", notice=True)
        for text, problem in _mismatches(environment, prefixes, file):
            report("Hooks", text, problem, notice=True)
        all_entries = entries(data)
        for e in all_entries:
            # A hook on a deleted Python or script fails with every input; with the guard of
            # register it ends quietly, but then it does not speak either
            missing = [p for p in (e.python, e.script)
                       if p and ("/" in p or "\\" in p) and not path_in_hook(p).exists()]
            if missing:
                report("Hooks", f"{e.event} calls {', '.join(missing)}, which does not exist",
                       True)
        installations = sorted({str(path_in_hook(e.script)) for e in all_entries})
        if len(installations) > 1:
            report("Hooks", "several installations registered, every answer would speak twice: "
                   + ", ".join(installations) + " (register --switch cleans up)", True)
        else:
            for event in sorted({e.event for e in all_entries}):
                count = sum(1 for e in all_entries if e.event == event)
                if count > 1:
                    report("Hooks", f"{event} is registered {count} times and would run twice "
                           "(register cleans up)", True)
        original = sorted({h[0] for h in _all_commands(data) if ORIGINAL_SCRIPT in h[1]})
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
    for name in sorted(k for k in os.environ if _ours(k)):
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
    if idle is not None and not idle_valid(idle):
        report("Idle", f"SPEAK_IDLE={idle!r} is not a number of seconds, {IDLE_MAX} "
               "applies", True)
    duration = file.get(MUTE_DURATION, "").strip()
    if duration and duration_seconds(duration) is None:
        report("Mute", f"{MUTE_DURATION}={duration!r} is not a duration from one minute to 24 "
               "hours, mute applies without a deadline", True)
    for name, area, applies_to in (
            (MUTE_DURATION, "Mute", "not for the menu and key-mute either"),
            (MICROPHONE_IGNORE, "Microphone", "the service reads only the file")):
        elsewhere = (["env in settings.json"] if name in environment else []) + \
            [f"the prefix before the {e} hook" for e, p in prefixes.items() if name in p]
        if elsewhere:
            report(area, f"{name} in {', '.join(elsewhere)} does not apply, {applies_to}; it "
                   "belongs in the settings file", notice=True)
    pairs, invalid = voice_pairs(os.environ.get("SPEAK_VOICES", ""))
    available = available_voices()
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

    if WINDOWS and link_state()[0] == "outdated":
        report("Command", f"{command_link()} is an older copy; register renews it", True)
    here = _version_here()
    report("Version", f"{here} ({'this app' if in_bundle(REPO) else 'this clone'})")
    target = os.environ.get("SPEAK_REMOTE", "")
    status_here = None  # status of the service on this device, for Microphone and Let finish
    if target:
        rc, out, error = _run(remote_command(target, ["--status"]), STOP_TIMEOUT)
        if rc == 255 or rc == 124:
            report("Compute", f"{target}: ssh does not answer ({error})", True)
        else:
            text, problem = _service(rc, out, error)
            # On the Mac VERSION first, as _version_here: if SPEAK_REMOTE_REPO points into
            # the bundle of the app, there is no git repo there
            rc_v, version, _ = _run(["ssh", *SSH_OPTIONS, target,
                                     f"cat {_remote_path('VERSION')} 2>/dev/null || "
                                     f"git -C {_remote_path('')} describe --tags --always --dirty"],
                                    STOP_TIMEOUT)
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
    elif WINDOWS and core_python() is None:
        report("Compute", NO_COMPUTER_WINDOWS, True)
    else:
        rc, out, error = _run(core_command(["--status"]), STOP_TIMEOUT)
        text, problem = _service(rc, out, error)
        report("Compute", f"{HERE}: {text}", problem)
        try:
            status_here = json.loads(out)
        except ValueError:
            pass
        output = _output_check(status_here)
        if output is not None:
            report("Output", *output)
        if WINDOWS:
            text, tempo_notice = _probe_windows()
            report("Tempo", text, notice=tempo_notice)

    # Only remote mode needs a player here; otherwise the service plays itself
    if target and (not devices() or HERE in devices()):
        player = player_command()
        report("Player", f"{HERE}: {player[0] if player else 'none found'}", not player)

    limit = float(idle) if idle and idle_valid(idle) else IDLE_MAX
    # A sleeping device is the normal case of the device choice, another one plays then.
    # It is an error only if none answers
    findings: list[tuple[str, bool, bool]] = []  # text, problem, ssh does not answer
    # A notice, not an error: whoever mutes for a meeting and forgets it should see it here
    # Only read: an expired file the readers clear away when playing, not check
    silent: list[tuple[str, float, int | None]] = []
    read = mute_read()
    if read is not None:
        silent.append((HERE, *read))
    for device in devices():
        if device == HERE:
            command = _idle_command(HERE)
        else:
            command = ["ssh", *SSH_OPTIONS, device,
                       f'echo "idle $({IDLE})"; echo "player $({REMOTE_PLAYER_NAME})"; '
                       f"{REMOTE_MUTE_READ}"]
        rc, out, error = _run(command, DETECT_TIMEOUT)
        if device != HERE and rc in (124, 255):
            findings.append((f"{device}: ssh does not answer ({error})", True, True))
            continue
        values = dict(line.split(" ", 1) for line in out.splitlines() if " " in line)
        line = next((z for z in out.splitlines() if z.startswith(MUTE)), None)
        if device != HERE and line is not None:
            # "mute START DEADLINE" (REMOTE_MUTE_READ); every part may be missing
            times = line[len(MUTE):].split()[:2]
            since = float(times[0]) if times and times[0].isdigit() else 0.0
            silent.append((device, since, _mute_deadline("\n".join(times))))
        seconds = (values.get("idle", "") if device != HERE else out).strip()
        parts = []
        problem = False
        if seconds.isdigit():
            parts.append(f"Idle {seconds} s" +
                         (f", over {limit:g} s: it would not speak there" if int(seconds) > limit
                          else ""))
        else:
            parts.append("no idle time (neither ioreg nor GNOME)")
            problem = True
        if device != HERE:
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
            text = f"{device}{_since(since)} {_until_text(deadline)}, /speak unmute lifts it earlier"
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
            for deadline, name in sorted(muted_projects_read(strict=True).values()):
                report("Mute", f"Project {name} {_until_text(deadline)}, questions come "
                       "through; project-unmute lifts it earlier", notice=True)
        except OSError as e:
            report("Mute", f"{MUTED_PROJECTS} not readable ({e}); no project is muted",
                   problem=True)
        try:
            solo_until, solo = solo_read(strict=True)
            if solo_until is not None:
                report("Mute", f"Solo {_until_text(solo_until)}: "
                       f"{', '.join(sorted(solo.values(), key=str.casefold))}; other projects "
                       "stay silent entirely, project-solo-off --all ends it", notice=True)
        except OSError as e:
            report("Mute", f"{SOLO_PROJECTS} not readable ({e}); solo does not apply",
                   problem=True)
    # At 0 % nothing plays, and unlike mute that shows no symbol in the menu bar
    volume = volume_read()
    if volume < 100:
        report("Volume", f"the voice plays here at {volume} %"
               + (", so silent" if volume == 0 else "")
               + "; volume 100 or the slider of the app lifts that", notice=True)
    if microphone_on():
        text, problem, notice = _microphone_check(target, status_here)
        report("Microphone", text, problem, notice)
    if headphones_only_on():
        text, problem, notice = _headphones_check(status_here)
        report("Headphones", text, problem, notice)
    let_finish = _let_finish_check(target, status_here)
    if let_finish is not None:
        report("Let finish", let_finish, notice=True)
    if duck_on():
        report("Ducking", _duck_check(), notice=True)
    if marker_show_on():
        if HOOKS["MessageDisplay"] in registered.get("MessageDisplay", []):
            report("Marker", "speech marker in apps as a quote line (marker off switches it off)")
        else:
            report("Marker", "show the speech marker in apps is on, but the hook MessageDisplay "
                   "is missing (register --display)", notice=True)
    soundsource = _soundsource_check()
    if soundsource:
        report("SoundSource", soundsource, notice=True)

    if as_json:
        # hooks_core: the hook scripts that settings.json calls. For sample, mute, replay and
        # history the app calls this installation, not necessarily its own
        print(json.dumps({"ok": not problems, "problems": problems, "notices": notices,
                          "core": str(SCRIPT), "version": here, "hooks_core": installations,
                          "lines": lines}, ensure_ascii=False))
        return 1 if problems else 0
    suffix = f" ({notices} notice{'s' if notices > 1 else ''})" if notices else ""
    print(f"Result: {'all present' if not problems else f'{problems} problem(s)'}{suffix}")
    return 1 if problems else 0


# --- Setup: register, unregister, set ----------------------------------------------------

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
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*", re.DOTALL)
# How a call of this script is recognized: the path in the repo, not only the file name,
# which another project can carry too, and a Python before it
SCRIPT_SUFFIX = "integrations/claude-code/claude_speak.py"
PYTHON_NAME = re.compile(r"python[0-9.]*(?:\.exe)?")  # .exe: Windows
OPERATORS = {"&&", "||", ";", "|", "&", "(", ")"}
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


@dataclass
class Entry:
    """A hook entry of this script in settings.json, split into its parts."""
    event: str
    group: int
    hook: int
    command: str
    prefix: str  # assignments directly before the call, as raw text as written
    python: str  # empty if the script itself is the command
    script: str
    subcommand: str
    begin: int = 0  # position in the command at which it begins after the guard
    call: tuple[int, int] = (0, 0)  # Python with options and script: begin and end
    # Only [guard;] [PREFIX] PYTHON SCRIPT SUBCOMMAND, nothing else. Another entry the setup
    # does not remove, it contains foreign commands (afplay x && ...)
    simple: bool = True
    exec_form: bool = False  # command and args instead of one line for the shell

    @property
    def own(self) -> bool:
        """Does the entry belong to this installation (this script)? A relative path never:
        hooks run in the directory of the respective project."""
        path = path_in_hook(self.script)
        if not path.is_absolute():
            return False
        try:
            return path.resolve() == SCRIPT
        except OSError:
            return False


def path_in_hook(value: str) -> Path:
    """Path from a hook command, as the shell resolves it: ~ and $HOME."""
    return Path(os.path.expandvars(os.path.expanduser(value)))


def _words(text: str) -> list[tuple[str, int, int]]:
    """Words of a command as in the shell, each with begin and end in the text; ;, &&, ||, |, &
    and parentheses are words of their own. shlex names no positions, and a prefix should stay
    as raw text: put together anew, SPEAK_DEVICES='here macbook' would become a command
    name."""
    words = []
    i, n = 0, len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            break
        if text[i:i + 2] in ("&&", "||"):
            words.append((text[i:i + 2], i, i + 2))
            i += 2
            continue
        if text[i] in ";|&()":
            words.append((text[i], i, i + 1))
            i += 1
            continue
        begin, open_quote = i, ""
        while i < n:
            char = text[i]
            if open_quote:
                if char == open_quote:
                    open_quote = ""
                elif char == "\\" and open_quote == '"':
                    i += 1
            elif char == "\\":
                i += 1
            elif char in "'\"":
                open_quote = char
            elif char.isspace() or char in ";|&()":
                break
            i += 1
        words.append((text[begin:i], begin, i))
    return words


def _word(raw: str) -> str:
    try:
        parts = shlex.split(raw)
    except ValueError:
        return raw
    return parts[0] if parts else ""


def _guard(words: list[tuple[str, int, int]]) -> int:
    """Number of words of the guard that hook_command or with_guard puts in front, else 0:
    [ -x PYTHON ] || exit 0 ;  or  [ -x PYTHON ] && [ -f SCRIPT ] || exit 0 ;  or
    [ -f SCRIPT ] || exit 0 ;"""
    w = [x[0] for x in words]
    k = 0
    if w[:2] == ["[", "-x"] and w[3:4] == ["]"]:
        k = 4
        if w[k:k + 3] == ["&&", "[", "-f"] and w[k + 4:k + 5] == ["]"]:
            k += 5
    elif w[:2] == ["[", "-f"] and w[3:4] == ["]"] and _word(w[2]).endswith(SCRIPT_SUFFIX):
        k = 4  # only with this script: another file the user checks themselves
    return k + 4 if k and w[k:k + 4] == ["||", "exit", "0", ";"] else 0


def entry_parse(event: str, group: int, hook: int, command: str,
                exec_form: bool = False) -> Entry | None:
    """Split the command of a hook: [guard;] [PREFIX] PYTHON [-OPTIONS] SCRIPT SUBCOMMAND.
    Before or after it more may stand (env, nice, cd x &&, ; echo), then the entry is not
    simple. None if it does not call this script."""
    words = _words(command)
    rest = words[_guard(words):]

    def operator(k: int) -> bool:
        return rest[k][0] in OPERATORS

    scripts = [k for k in range(len(rest))
               if not operator(k) and _word(rest[k][0]).endswith(SCRIPT_SUFFIX)]
    if not scripts:
        return None
    s = scripts[0]
    p = s - 1
    while p >= 0 and not operator(p) and _word(rest[p][0]).startswith("-"):
        p -= 1
    if p >= 0 and not operator(p) and PYTHON_NAME.fullmatch(Path(_word(rest[p][0])).name):
        python, start = _word(rest[p][0]), p
    else:
        python, start = "", s
    a = start
    while a > 0 and not operator(a - 1) and ASSIGNMENT.fullmatch(_word(rest[a - 1][0])):
        a -= 1
    if not python and a > 0 and not operator(a - 1):
        return None  # say echo SCRIPT: not a call
    prefix = command[rest[a][1]:rest[start][1]].strip() if a < start else ""
    follows = s + 1 < len(rest) and not operator(s + 1)
    sub = _word(rest[s + 1][0]) if follows else ""
    simple = a == 0 and len(scripts) == 1 and (s + 2 if follows else s + 1) == len(rest)
    return Entry(event, group, hook, command, prefix, python, _word(rest[s][0]), sub,
                 begin=rest[0][1], call=(rest[start][1], rest[s][2]), simple=simple,
                 exec_form=exec_form)


def _all_commands(data: dict):
    """Per hook of type command in settings.json: event, command as one line, group, position
    in the group and whether it is in the exec form."""
    hooks = data.get("hooks")
    for event, groups in hooks.items() if isinstance(hooks, dict) else ():
        for g, group in enumerate(groups) if isinstance(groups, list) else ():
            items = group.get("hooks") if isinstance(group, dict) else None
            for h, hook in enumerate(items) if isinstance(items, list) else ():
                command = hook.get("command") if isinstance(hook, dict) else None
                if not isinstance(command, str):
                    continue
                arguments = hook.get("args")
                exec_form = isinstance(arguments, list)
                if exec_form:  # without a shell: command is the program, args its arguments
                    command = shlex.join([command, *(str(a) for a in arguments)])
                yield event, command, g, h, exec_form


def entries(data: dict) -> list[Entry]:
    """All hook entries of this script in settings.json, whatever the installation."""
    found = []
    for event, command, g, h, exec_form in _all_commands(data):
        if "claude_speak.py" in command:
            entry = entry_parse(event, g, h, command, exec_form)
            if entry is not None:
                found.append(entry)
    return found


def hook_python() -> Path:
    """Python for the hooks: that of the core (.venv in the clone, in the bundle the one next to
    the core), else the one this command runs with (say python3 on a device without MLX)."""
    return core_python() or Path(sys.executable)


def _in_hook(path: Path) -> str:
    """Path for the hook command, quoted for the shell. On Windows with / instead of \\: Git Bash
    understands both, and only this way entry_parse recognizes the script by SCRIPT_SUFFIX."""
    return shlex.quote(path.as_posix() if WINDOWS else str(path))


def _call() -> str:
    """Python, options and script of this installation, quoted for the shell."""
    options = " -s -B" if in_bundle(REPO) else ""
    return f"{_in_hook(hook_python())}{options} {_in_hook(SCRIPT)}"


def _guard_text() -> str:
    """The guard before every hook command: if Python or script are missing, say after deleting
    the app or moving the clone, the hook ends quietly. Otherwise Python would end with exit 2,
    and Claude Code would discard every input at UserPromptSubmit."""
    return f"[ -x {_in_hook(hook_python())} ] && [ -f {_in_hook(SCRIPT)} ] || exit 0; "


def hook_command(subcommand: str, prefix: str = "") -> str:
    """Hook command of this installation, with the guard in front."""
    lead = f"{prefix} " if prefix else ""
    return f"{_guard_text()}{lead}{_call()} {subcommand}"


def with_guard(e: Entry) -> str | None:
    """Command of an own entry with the guard in front, for the Python and script it already
    calls; the rest stays text as it was. None if it has it already or none is possible (exec
    form without a shell). Two forms from earlier versions are replaced: with only [ -x PYTHON ]
    the hook ended with exit 2 if the script is missing, and [ -x python3 ] without a path checks a
    file in the directory of the project, so the hook always ended quietly."""
    words = _words(e.command)
    n = _guard(words)
    guard = [text for text, _, _ in words[:n]]
    without_path = guard[1:2] == ["-x"] and PYTHON_NAME.fullmatch(_word(guard[2]))
    if e.exec_form or ("-f" in guard and not without_path):
        return None
    # Python and script as raw text, as the call writes them: quoted anew, a ~ or $HOME would
    # stay unexpanded, the guard would always fire, and the hook would end quietly every time
    raw: dict[str, str] = {}
    for text, _, _ in words[n:]:
        for name, value in (("python", e.python), ("script", e.script)):
            if value and name not in raw and _word(text) == value:
                raw[name] = text
    checks = []
    if PYTHON_NAME.fullmatch(e.python):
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


def with_subcommand(e: Entry) -> Entry | None:
    """The entry with the subcommand its event needs (HOOKS); None if it has another one and holds
    more than the call or stands in the exec form. main() passes over "Stop" instead of "stop"
    quietly: the hook would run every time without doing anything."""
    right = HOOKS[e.event]
    if e.subcommand == right:
        return e
    if not e.simple or e.exec_form:
        return None
    return entry_parse(e.event, e.group, e.hook, f"{e.command[:e.call[1]]} {right}")


def switched(e: Entry) -> str:
    """Command of an entry switched to this installation: guard, Python and script are
    replaced, everything else stays text as it was (env, cd x &&, the prefix, the subcommand)."""
    return _guard_text() + e.command[e.begin:e.call[0]] + _call() + e.command[e.call[1]:]


def command_link() -> Path:
    """Location of the command /speak, next to settings.json."""
    return settings_path().parent / "commands" / "speak.md"


def settings_read() -> tuple[dict, bytes | None]:
    """settings.json and its content as bytes (None without a file). ValueError with invalid
    content: the setup does not touch it."""
    try:
        raw = settings_path().read_bytes()
    except FileNotFoundError:
        return {}, None
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    return data, raw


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


def _replace(path: Path, content: bytes, before: Callable[[], None] | None = None) -> None:
    """Replace path atomically by content. before runs right before it and aborts with an
    exception, then path stays as it is. A symlink stays a symlink: its target is written, say the
    file in a repo with dotfiles. The permissions stay, a new file gets 600; the intermediate file
    is never readable for others either."""
    target = path.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        mode = target.stat().st_mode & 0o7777
    except FileNotFoundError:
        mode = 0o600
    new = target.with_name(f".{target.name}.voicemill-{os.getpid()}")
    try:
        new.unlink(missing_ok=True)
        with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(content)
        os.chmod(new, mode)
        if before is not None:
            before()
        os.replace(new, target)
    finally:
        new.unlink(missing_ok=True)


def settings_write(data: dict, raw_old: bytes | None) -> Path | None:
    """Replace settings.json atomically, before that a backup of the old version; its path. Of
    the backups the last BACKUPS stay. SettingsChanged if raw_old no longer stands in the file:
    Claude Code writes it too and does not know SETUP_LOCK."""
    path = settings_path()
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
        _replace(path, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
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
            own = target.resolve() == COMMAND.resolve()
        except OSError:
            own = False
        return ("present" if own else "foreign"), str(target)
    if link.exists():
        if WINDOWS:
            try:
                content = link.read_bytes()
                if content == COMMAND.read_bytes():
                    return "present", str(COMMAND)
                if TURN_ON.encode("utf-8") in content:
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
    available = sorted(entries(new), key=lambda e: e.subcommand != HOOKS.get(e.event))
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
                             f"\"{HOOKS[event]}\"; change it by hand")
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
                    "command": hook_command(HOOKS[event], prefix)}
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


def _remove(data: dict, e: Entry, steps: list[dict], conflicts: list[str],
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
    for e in entries(new):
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
        _output({"settings": str(settings_path()), "applied": False,
                 "error": f"Nothing changed: {e}"}, args.json, command)
        return 1
    with lock:
        return _setup(command, args)


def _setup(command: str, args: argparse.Namespace) -> int:
    """Plan from the state of now, show it or write it; exit codes as setup."""
    result: dict = {"settings": str(settings_path()), "applied": False}
    try:
        data, raw = settings_read()
    except (OSError, UnicodeDecodeError, ValueError) as e:
        result["error"] = f"{settings_path()} not readable, nothing changed: {e}"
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
        if in_bundle(REPO) and ("/AppTranslocation/" in str(SCRIPT)
                                or str(SCRIPT).startswith("/Volumes/")):
            # From the DMG or the transit folder of Gatekeeper: the path disappears after
            # ejecting or a restart, the hooks would then end quietly
            conflicts.append(f"voicemill runs from {REPO.parents[2]}, which does not stay; "
                             "first drag the app into the Applications folder")
        if state == "missing":
            link = {"action": "new", "target": str(COMMAND)}
        elif state == "outdated":
            link = {"action": "renewed", "target": str(COMMAND)}
        elif state == "present":
            link = {"action": "present", "target": target}
        elif state == "foreign" and args.switch and Path(target).name == "speak.md":
            link = {"action": "switched", "target": str(COMMAND)}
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
            if link["action"] in ("new", "switched", "renewed") and WINDOWS:
                _replace(target_link, COMMAND.read_bytes())
            elif link["action"] in ("new", "switched"):
                target_link.parent.mkdir(parents=True, exist_ok=True)
                target_link.symlink_to(COMMAND)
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
    path = config_path()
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

    if not equals or name not in CONFIG_NAMES:
        return end(2, f"{name or args.assignment} is not a setting "
                      f"({', '.join(CONFIG_NAMES)})")
    # splitlines also splits at \r, \x85 and U+2028; on reading the line would otherwise fall
    # into two
    if "\0" in value or (value and value.splitlines() != [value]):
        return end(1, f"{name}: value with a line break or null character")
    if name == "SPEAK_VOICE" and value and available_voices() \
            and value not in available_voices():
        return end(1, f"There is no voice {value} ({', '.join(sorted(available_voices()))})")
    if name == "SPEAK_TEMPO" and value and not tempo_valid(value):
        return end(1, f"Tempo {value} is not a number from {TEMPO_RANGE[0]} to "
                      f"{TEMPO_RANGE[1]}")
    if name == "SPEAK_LOUDER" and value and not louder_valid(value):
        return end(1, f"Louder {value} is not a number from {LOUDER_RANGE[0]} to "
                      f"{LOUDER_RANGE[1]}")
    if name == "SPEAK_IDLE" and value and not idle_valid(value):
        return end(1, f"Idle {value} is not a number of seconds, say 7200 for two hours")
    if name == MUTE_DURATION and value and duration_seconds(value) is None:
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
            _replace(path, ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8"))
        except OSError as e:
            return end(1, f"{path} not writable: {e}")
    try:
        data, _ = settings_read()
    except (OSError, UnicodeDecodeError, ValueError):
        data = {}
    environment, _, prefixes = hooks_read(data)
    if name in FILE_ONLY:
        # Applies only from the file (mute_default, the service); env and prefix override nothing
        result["overridden"] = []
        result["effective"] = config_read(path)[0].get(name)
        return end(0)
    overridden = (["env in settings.json"] if name in environment else []) + \
        [f"the prefix before the {e} hook" for e, p in prefixes.items() if name in p]
    result["overridden"] = overridden
    # The file read fresh, as the next hook reads it
    result["effective"] = effective_value(name, config_read(path)[0], environment, prefixes)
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


def prestart() -> None:
    """Start the service in the background if it runs here and is still off: the model loads
    while Claude writes, and the first answer comes sooner. Returns at once, the prompt hook
    has only a few seconds. Not in remote mode, there another computer computes, and not when the
    device is muted: then the model would occupy memory without speaking."""
    if (os.environ.get("SPEAK_REMOTE") or os.environ.get("SPEAK_PRESTART") == "0"
            or core_python() is None or muted_since() is not None):
        return
    if not WINDOWS:
        # On Windows there is no Unix socket; there speech_service.py --prestart checks itself
        path = Path(os.environ.get("SPEECH_SERVICE_SOCKET") or SERVICE_SOCKET)
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                s.connect(str(path))
            return  # already running
        except OSError:
            pass
    try:
        subprocess.Popen(core_command(["--prestart"]), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_background())
    except OSError as e:
        log.error("Prestart of the service failed: %s", e)


def utf8_on_windows() -> None:
    """On Windows stdin and stdout in a pipe otherwise read and write cp1252: Claude's answer
    would arrive with garbled characters, and a character outside cp1252 in the output would
    abort the hook. PYTHONUTF8 applies to the children (play)."""
    if not WINDOWS:
        return
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if stream is not None:
            stream.reconfigure(encoding="utf-8")
    os.environ.setdefault("PYTHONUTF8", "1")


def main() -> int:
    bundle_shield()
    utf8_on_windows()
    # What this script passes to speak.sh it notes itself or does not want in the history
    # (replay); speech_service.py then writes no second entry
    os.environ[HISTORY_NOTED] = "1"
    # Only the stop branch sets the mark of a finished answer. A value from settings.json or
    # from the environment of Claude Code would otherwise make questions silent; play inherits it
    # from the Stop hook and needs it. The same goes for the mark for solo, which only speak_out
    # sets
    if sys.argv[1:2] != ["play"]:
        os.environ.pop(PROJECT_VARIABLE, None)
        os.environ.pop(ORIGIN_VARIABLE, None)
    if sys.argv[1:2] == ["file"]:
        # A command with its own options and text, not a hook
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        config_apply()
        return file_command(sys.argv[2:])
    # Commands for the terminal and the Mac app, not hooks: a wrong call ends here with 2
    if sys.argv[1:2] in (["register"], ["unregister"]):
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return setup(sys.argv[1], sys.argv[2:])
    if sys.argv[1:2] == ["set"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return config_set(sys.argv[2:])
    if sys.argv[1:2] == ["volume"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return volume_command(sys.argv[2:])
    if sys.argv[1:2] == ["microphone"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return microphone_command(sys.argv[2:])
    if sys.argv[1:2] == ["headphones"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return headphones_command(sys.argv[2:])
    if sys.argv[1:2] == ["let-finish"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return let_finish_command(sys.argv[2:])
    if sys.argv[1:2] == ["stock"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return stock_command(sys.argv[2:])
    if sys.argv[1:2] == ["marker"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return marker_command(sys.argv[2:])
    # The hook on the way of the display: early and without the settings file, because Claude
    # Code waits for it; after utf8_on_windows, otherwise Windows would disfigure the non-ASCII
    # characters of the whole answer
    if sys.argv[1:2] == ["display"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format=LOG_FORMAT,
                            datefmt=LOG_TIME)
        return display_command()
    # Internal like play: the process that display starts for an interim sentence. Variables in
    # front of the stop hook in settings.json (remote mode, device choice) are missing in display
    if sys.argv[1:2] == ["interim"]:
        global _CLOCK
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format=LOG_FORMAT,
                            datefmt=LOG_TIME)
        config_apply()
        _from_settings()
        _CLOCK = Stopwatch()
        try:
            interim(json_read(sys.stdin.read()))
        except (OSError, ValueError, AttributeError) as e:
            log.error("Interim sentence failed: %s", e)
        return 0
    if sys.argv[1:2] in (["duck"], ["duck-level"]):
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        if sys.argv[1] == "duck":
            return duck_command(sys.argv[2:])
        return duck_level_command(sys.argv[2:])
    # History and replay: the settings file applies, because device choice and player come from it
    if sys.argv[1:2] in (["history"], ["replay"]):
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        config_apply(report=sys.argv[1] == "replay")
        if sys.argv[1] == "history":
            return history_command(sys.argv[2:])
        return replay_command(sys.argv[2:])
    # Before argparse like the projects below: an older version would otherwise report success
    # quietly. The device choice often stands only in front of the stop hook in settings.json
    if sys.argv[1:2] == ["missed"]:
        run = sys.argv[2:3] == [MISSED_RUN]
        logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                            format=LOG_FORMAT if run else "%(message)s", datefmt=LOG_TIME)
        config_apply(report=False)
        _from_settings()
        return missed_command(sys.argv[2:])
    # Projects muted for a while: before argparse, because an older version passes over unknown
    # events quietly with exit 0 and the app could not tell that from success
    if sys.argv[1:2] in (["projects"], ["project-mute"], ["project-unmute"], ["project-solo"],
                         ["project-solo-off"]):
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        config_apply(report=False)
        if sys.argv[1] == "projects":
            return projects_command(sys.argv[2:])
        if sys.argv[1] in ("project-solo", "project-solo-off"):
            return solo_command(sys.argv[2:], sys.argv[1] == "project-solo")
        return project_switch_command(sys.argv[2:], sys.argv[1] == "project-mute")
    if sys.argv[1:3] == ["check", "--json"]:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        config_apply(report=False)
        return check(as_json=True)
    # With a duration not over argparse: there the second word would drop out as an error with
    # exit 0, and the hooks are to stay that tolerant
    if sys.argv[1:2] == ["key-mute"] and len(sys.argv) > 2:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        config_apply()
        return key_mute(" ".join(sys.argv[2:]))
    parser = argparse.ArgumentParser(description="Claude Code hooks for the speech service")
    # play is internal: the background process of remote mode
    parser.add_argument("event", choices=["stop", "prompt", "start", "notification",
                                          "question", "approval", "abort", "check",
                                          "play", "key-stop", "key-mute"])
    if sys.argv[1:2] == ["key-pause"]:
        # Before argparse like missed: an older version would otherwise report success quietly
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
        return key_pause()
    try:
        args = parser.parse_args()
    except SystemExit:
        # argparse ends with exit 2 on a wrong argument, and exit 2 at UserPromptSubmit
        # drops every input. A typo in the hook entry (say "Stop") must not do that
        return 0
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format=LOG_FORMAT,
                        datefmt=LOG_TIME)
    config_apply(report=args.event != "check")

    if args.event == "check":
        return check()
    # Keyboard shortcuts read no stdin: a Shortcuts app may pass nothing in
    if args.event == "key-stop":
        return key_stop()
    if args.event == "key-mute":
        return key_mute()
    if args.event in CHAIN_EVENTS:
        _CLOCK = Stopwatch()

    try:
        payload = json_read(sys.stdin.read())
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    if _CLOCK is not None:
        _CLOCK.mark("stdin")

    # A service without a user that loads the user's settings: no mode, no sound, and a "Shh"
    # in its input goes to Claude. stdin is read, so that Claude Code does not hit a closed
    # pipe while writing
    if os.environ.get("SPEAK_OFF") == "1" and args.event != "play":
        return 0

    # Hooks mostly apply globally. Without a session ID an input in a second session would
    # abort the answer of the first
    session = str(payload.get("session_id") or "")

    if args.event == "start":
        # After compaction the mode that /speak set in this session counts;
        # after /clear a new session begins and with it the sound
        recorded = mode_read(session)
        if recorded is None:
            if payload.get("source") in ("resume", "fork", "compact"):
                # A fork has a new ID and therefore no file, but its transcript has the
                # history of the original session; likewise a session from before upstream
                # v0.10.0 or one whose file was cleared away (MODE_KEEP, restart with
                # XDG_RUNTIME_DIR)
                recorded = conversation_mode(payload)
            if session:
                # Also "on": without the file, stop and notification hook would read the
                # transcript every time to learn the mode
                try:
                    mode_write(session, recorded or "on")
                except OSError as e:
                    log.error("Mode not recorded: %s", e)
        if recorded == "off":
            return 0
        prestart()
        try:
            if recorded == "file":
                file, style = rules(FILE_SECTION, FILE_CONFIRM), rules(BRIEF, ALSO_APPLIES)
                part = f"{file}\n\n{BRIEF}\n\n{style}" if file and style else ""
            else:
                part = rules()
                if not interim_possible():
                    part = part.partition(INTERIM_SECTION)[0].rstrip()
        except OSError as e:
            log.error("speak.md not readable: %s", e)
            return 0
        if not part:
            log.error("Rules not found in %s", COMMAND)
            return 0
        preamble = PREAMBLE_FILE if recorded == "file" else PREAMBLE
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": preamble + part}},
                         ensure_ascii=False))
        return 0

    if args.event == "play":
        try:
            return play(payload)
        except (OSError, KeyError, TypeError) as e:
            log.error("Playback failed: %s", e)
            return 1

    source = ["--source", session] if session else []
    remote = os.environ.get("SPEAK_REMOTE", "")

    if args.event == "prompt":
        prompt = str(payload.get("prompt", ""))
        solo, deadline, not_understood = solo_from_input(prompt)
        if solo:
            # As with /speak mute the input does not reach Claude. solo off ends solo entirely, so
            # that it also works from a silent session
            project_name = project(payload)
            if solo == "off":
                sentence = solo_set(None, False)[1]
            elif not project_name:
                sentence = "Conversation mode: the project of this session cannot be determined."
            else:
                sentence = solo_set(project_name, True, deadline)[1]
                if not_understood:
                    sentence += (f" I did not understand the duration \"{not_understood}\", the "
                                 "running deadline or the default deadline applies.")
            print(json.dumps({"decision": "block", "reason": sentence}, ensure_ascii=False))
            return 0
        switch, deadline, not_understood = project_switch_from_input(prompt)
        if switch:
            # As with /speak mute the input does not reach Claude
            project_name = project(payload)
            if not project_name:
                sentence = "Conversation mode: the project of this session cannot be determined."
            else:
                sentence = project_switch(project_name, deadline)[1]
                if not_understood:
                    sentence += (f" I did not understand the duration \"{not_understood}\", the "
                                 "default deadline applies.")
                if switch == "unmute":
                    sentence += solo_notice(project_name)
            print(json.dumps({"decision": "block", "reason": sentence}, ensure_ascii=False))
            return 0
        switch, deadline, not_understood = mute_from_input(prompt)
        if switch:
            # As with the stop word, the input does not reach Claude: the mode of the session
            # stays, and an answer with a marker would stay silent anyway. Without an understood
            # duration the default deadline applies, otherwise muted without a deadline
            if switch == "mute" and deadline is None:
                deadline = mute_default()
            sentence = mute_set(switch == "mute", deadline, not_understood)
            if switch == "unmute":
                sentence += solo_notice(project(payload))
            print(json.dumps({"decision": "block", "reason": sentence}, ensure_ascii=False))
            return 0
        if missed_from_input(prompt):
            # Before spoken_forget: the input is no answer, and otherwise just what this session
            # missed would drop out of the list
            _from_settings()
            sentence = f"Conversation mode: {missed_start()[1]}"
            print(json.dumps({"decision": "block", "reason": sentence}, ensure_ascii=False))
            return 0
        # /speak full goes to Claude (speak.md, "With full"), unless nobody heard the answer
        full =full_from_input(prompt)
        sentence = full_block(prompt, session, payload) if full else ""
        if sentence:
            print(json.dumps({"decision": "block", "reason": sentence}, ensure_ascii=False))
            return 0
        stop_word = is_stop_word(prompt)
        if not stop_word:
            # A stop word begins no turn; what was missed here can still be heard afterwards
            spoken_forget(session)
        announced_forget(session)
        aborted_forget(session)
        full_forget(session)
        if full:
            full_record(session)
        new = mode_from_input(prompt)
        if new and session:
            try:
                mode_write(session, new)
            except OSError as e:
                log.error("Mode not recorded: %s", e)
        # A new input lets the running answer finish speaking; the next one lines up behind
        # it. Only a stop word or SPEAK_INTERRUPT=1 aborts
        if not stop_word and (new or mode_read(session)) in ("on", "file"):
            # If the service ended after the idle time, it loads the model while Claude writes,
            # instead of only with the answer
            prestart()
        if stop_word or os.environ.get("SPEAK_INTERRUPT") == "1":
            output_stop(session, source, remote, foreign=stop_word)
        if stop_word:
            # Claude does not get the stop word; the reason is shown only to the user
            print(json.dumps({"decision": "block", "reason": "Conversation mode: output stopped."},
                             ensure_ascii=False))
        return 0

    # Only text from a speech marker goes into the history, no fixed sentences
    marker = ""
    # Voice the marker names (marker_voice); whether it applies, project_voice decides
    requested = ""
    # Priority in the service (speech_service.py --priority): whoever waits for you to answer
    # comes before queued answers of other sessions. Only with a fixed sentence, a marker alone is
    # an ordinary answer
    priority = False
    # Whole answer for the history (replay --full), only from the stop branch
    for_history = ""
    # Outcome of transcript_await, for the line of the chain
    transcript = ""
    # How the service recognizes that a question or approval is settled, and for an approval the
    # outcome of the search for its call, for the line of the chain
    result: dict = {}
    call = ""
    if args.event == "notification":
        text = notice(payload)
        # First the answer, then the sentence why Claude is waiting; notice checks the mode
        marker, requested = open_marker(payload) if text else ("", "")
        if (text and payload.get("notification_type") == "permission_prompt"
                and recently_announced(session)):
            # question or approval has announced already. A marker that was not yet in the
            # transcript there (transcript_await ran out) sounds here alone
            log.info("Notice without fixed sentence: question or approval announced already")
            text = ""
        priority = bool(text)
        text = " ".join(t for t in (marker, text) if t)
    elif args.event in ("question", "approval"):
        # Like Notification, only at once and with question or reason; Notification stays silent
        # afterwards
        text = announcement_while_waiting(payload, args.event)
        priority = bool(text)
        if text:
            announced_record(session)
            wait = APPROVAL_WAIT if args.event == "approval" else TRANSCRIPT_WAIT
            deadline = time.monotonic() + wait
            transcript = transcript_await(payload, wait)
            if _CLOCK is not None:
                _CLOCK.mark("transcript")
            marker, requested = open_marker(payload)
            if marker:
                text = f"{marker} {text}"
            if args.event == "question":
                result = result_of_question(payload)
            elif marker:
                # Before an approval the marker is often a finished answer of the main thread, and
                # Stop does not speak it again: it should not break off with the command. The
                # search here only records that the call is assigned
                result_of_approval(payload, _STARTED[0], time.monotonic())
                call = "marker"
            elif transcript == "subagent" and not payload.get("agent_id"):
                # Which subagent asks is open; in the main thread the call would never stand, and
                # waiting there would only hold up the announcement
                call = "none"
            else:
                if transcript in ("main", "subagent"):
                    # An identical call is already there. If it does not count (too old, already
                    # finished), usually no new one comes, and waiting would only hold up the
                    # announcement
                    deadline = min(deadline, time.monotonic() + CALL_WAIT_ON)
                elif transcript == "error":
                    deadline = time.monotonic()  # not readable, waiting does not help
                call, result = result_of_approval(payload, _STARTED[0], deadline)
                if call == "none" and transcript == "timeout":
                    result = result_later(payload, _STARTED[0])
                    call = "later" if result else call
    elif args.event == "abort":
        # StopFailure instead of Stop: a marker that stood in the turn before the error and has
        # not sounded yet comes first. No waiting for the transcript, it comes from an earlier,
        # finished answer. last_assistant_message is the error text here
        text = abort_announcement(payload)
        if text:
            marker, requested = open_marker(payload)
            if marker:
                text = f"{marker} {text}"
    elif mode_read(session) in ("off", "file"):
        # A marker despite /speak off, say quoted; in file mode it would come twice
        text = ""
    else:
        reply = str(payload.get("last_assistant_message", ""))
        # The answer to /speak full is only the sentence "I am reading … out"; replay --full
        # should still find the answer before it afterwards
        if not full_redeem(session):
            for_history = reply
        found = marker_find(reply)
        text = found or ""
        requested = marker_voice(reply)
        if text and spoken_by(session, text) == SPOKEN_NOTICE:
            # The marker stood before a question and has already sounded; no new text came
            # afterwards. No fallback: it would say "Done" although the answer is already spoken.
            # The entry was written by the hook of the question, the whole answer comes only now
            log.info("Marker already spoken before the question")
            spoken_record(session, text, SPOKEN_STOP)
            history_complete(session, text, for_history)
            return 0
        if text:
            spoken_record(session, text, SPOKEN_STOP)
            marker = text
        if text and secret_suspected(text):
            # Neither spoken nor into the history, not as the whole answer either (solo writes the
            # fallback sentence into it); that one says that it is done
            log_line(f"{SUSPECT_MARKER} ({_ident(session)})")
            text, marker, for_history = FALLBACK, "", ""
        project_name = project(payload)
        if (project_name and not os.environ.get("SPEAK_REMOTE")
                and project_muted_until(project_name) is not None):
            # If this device computes, the file lies here; the marker goes into the history, so
            # that it can be heard later, a fallback sentence does not play either. In remote
            # mode the computer there checks (PROJECT_VARIABLE)
            if marker:
                history_note(payload, marker, project_voice(payload, requested),
                             silent=SILENT_PROJECT, reply=for_history)
            log.info("Project %s is muted, the answer stays silent", project_name)
            return 0
        if project_name:
            os.environ[PROJECT_VARIABLE] = project_name
        if not text and not paused(payload) and conversation_mode(payload) == "on":
            # The line counts how often Claude forgets the marker; a marker that only stands
            # there as an example (marker_find) counts separately
            if found == "":
                reason = "Empty speech marker"
            elif MARKER.search(reply):
                reason = "Speech marker only as an example (code block or mention)"
            else:
                reason = "Answer without speech marker"
            log_line(f"{reason}, fallback ({_ident(session)})")
            text = FALLBACK
            # With an entry, so that just this answer can be read out in full
            marker = FALLBACK if for_history else ""
    if text:
        # Stop, question, approval and abort come only once the session has moved on: its older
        # question or approval is answered then, the service ends it (--supersede). The approval of
        # a subagent can still be open then, therefore the service spares it (--subagent).
        # Notification does not supersede, it carries the marker of an open question
        supersede = _STARTED[0] if args.event in SUPERSEDE_EVENTS else 0
        subagent = args.event == "approval" and (bool(payload.get("agent_id"))
                                                 or transcript == "subagent")
        speak_out(payload, text, marker, priority, reply=for_history, supersede=supersede,
                  requested=requested, result=result, subagent=subagent)
        if _CLOCK is not None and "handover" in _CLOCK.marks:
            chain_report(_CLOCK, args.event, session, payload, transcript, call,
                         (result or {}).get("id"))
        if result.get("later"):
            ident = id_supply(payload, _STARTED[0], Path(result["later"]))
            if _CLOCK is not None:
                _CLOCK.mark("id")
                _CLOCK.line("supplied", tool_id=ident,
                            call="found" if ident else "none")
    return 0


def chain_report(clock: Stopwatch, event: str, session: str, payload: dict,
                 transcript: str, call: str = "", found: str | None = None) -> None:
    """Line of the chain for this hook. Tool and tool_use_id only with question and approval:
    name and ID of the call, nothing from tool_input. For an approval call says whether the hook
    found its call (result_of_approval), supplies it (later, then a line supplied follows) or did
    not search because of a marker; found is its ID, because PermissionRequest names none.
    permission_mode is the mode of the session: it is to show who grants the approvals whose
    command is already finished after one second."""
    tool = tool_id = permission = None
    if event in ("question", "approval"):
        name, ident = payload.get("tool_name"), found or payload.get("tool_use_id")
        tool = name[:100] if isinstance(name, str) else None
        tool_id = ident[:100] if isinstance(ident, str) else None
        permission = payload.get("permission_mode")
        permission = permission[:40] if isinstance(permission, str) else None
    clock.line("hook", event=event, session_k=_ident(session), tool=tool,
               tool_id=tool_id, transcript=transcript, call=call,
               permission_mode=permission)


if __name__ == "__main__":
    sys.exit(main())
