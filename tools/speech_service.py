"""
speech_service.py - Qwen3-TTS as a speech service: text in, speech right out of the speaker

Called by speak.sh and runs in the venv .venv of this directory, in the Mac app in the
Python of its bundle. Meant for short texts that should be audible at once, such as the
answers of an AI assistant. For long texts narrate.sh remains the way (MP3, resume after
an abort).

Usage:
    .venv/bin/python tools/speech_service.py [-v VOICE] [-t TEMPO] [--louder DB] [--keep-breath]
        [--wait | --deliver | --file] [--source ID [--announce TEXT]] [--priority]
        [--supersede MS] [--subagent] [--interim MS] [--fixed PART]
        [(--until-result ID | --id-from FILE) --transcript FILE [--success-only]
        [--result-from MS]] [TEXT | -]
    .venv/bin/python tools/speech_service.py --selected [-v VOICE] [-t TEMPO] [--source ID]
        [TEXT | -]
    .venv/bin/python tools/speech_service.py --stop [--source ID [--else-current]
        | --selected] | --status
    .venv/bin/python tools/speech_service.py --quit | --prestart
    .venv/bin/python tools/speech_service.py --projects | --project-mute NAME DEADLINE
        | --project-unmute NAME | --projects-unmute | --project-solo NAME [DEADLINE]
        | --project-solo-off NAME | --solo-off

Design:
    - A service keeps the model loaded and listens on a Unix socket
      (SPEECH_SERVICE_SOCKET, default DEFAULT_SOCKET: on the Mac under
      ~/Library/Caches/voicemill, on Linux under ~/.cache/voicemill). The first call starts it
      in the background; after IDLE seconds without a job it ends itself and frees the memory
      again (on the graphics card on Linux up to about 7 GB, measured on Stimmwerk on
      2026-11-30). Only speak counts as a job, not stop or status. SPEECH_SERVICE_IDLE in the
      environment or in the settings file of the hook script sets another time (idle_default).
    - The call returns as soon as the job is accepted (except with --wait). Jobs are
      spoken in order; --stop aborts the current output and drops the queue. With
      --source, jobs carry an ID of the caller, and --stop --source hits only that
      caller's jobs. --announce names the caller when another one spoke last.
    - --priority (questions and approvals of the hook script) puts a job ahead of the queued
      jobs of other sources and takes the queued jobs of its own source along (JobQueue).
      An answer that is sounding right now finishes, the priority job follows directly after it
      (_let_finish). If LET_FINISH_OFF lies next to LAST_PCM (let-finish off in the hook script),
      an answer of another source that the service plays itself pauses after the sentence that is
      sounding instead (_pause): what has not started in the buffer of the player yet it takes
      out there and lines it up with the uncomputed rest as a continuation behind the priority
      job, with the finished audio. The service computes faster than it speaks (M4 Pro 0.43 of
      the playing time, measured on Stimmwerk), therefore the whole answer often lies in the
      buffer already; it checks before every sentence and while draining (_drain). Accesses
      audio_buffer, buffer_lock and drain_event of the AudioPlayer of mlx-audio (checked with
      0.6.1 and 0.6.12); if they are missing, it pauses only before the next sentence.
    - --supersede MS (stop, question, approval and abort of the hook script, MS is the start of
      the hook in epoch ms) ends the priority jobs of the same source that are older: they are
      done, because the session has moved on. Hit are queued ones, the fetched one and the one
      the service is playing itself right now (_supersede); an older priority job that arrives
      later ends when it is taken (_take). Ordinary answers and delivered jobs stay. Measured
      2026-12-08 to 2026-12-17 on Stimmwerk: questions sound for 29 s in the median, and in 49
      cases the next job of the same session came while its announcement was still sounding.
      With --subagent (approval of a subagent) a job stays when the main thread moves on; only a
      job that carries --subagent itself supersedes it.
    - --interim MS marks an interim sentence of the hook script ("I am taking a quick look", MS as
      with --supersede). It waits like an answer and has no priority. As long as it is not
      sounding, a job with --supersede and a younger interim sentence of the same source end it,
      and after INTERIM_MAX it expires; once it is sounding, it plays to the end.
    - --selected speaks text the user has selected in another program (service of the Mac app,
      ReadSelection.swift), before everything else (_selected_accept). The way is the pause with
      the reason SELECTED: it fades out and puts back what has not sounded yet, including a
      question that is sounding; an answer that is sounding ends (_sounding_end). Once the speaker
      is free, the pause ends, and with it one by hand that began before. The mute switch and
      HEADPHONES_ONLY do not apply, unless someone mutes afterwards (_kept_silent). The same text
      once more ends it, another one replaces it. The caller joins line breaks and leaves out web
      addresses (pdf_to_text.prepare_selected_text). LAST_PCM and the history stay untouched, the
      log names only lengths (qwen.quote).
    - --until-result ID --transcript FILE (questions, plans and approvals of the hook script)
      ends the job as soon as the result of the tool call ID stands in the transcript: the
      question is answered, the approved command is done. A thread of its own looks every
      RESULT_TICK seconds as long as the job waits or sounds (_result_await), and hits only this
      job (_settle). Without a result found it plays to the end as usual. --success-only skips a
      result with an error: T3 Code ends a plan that way at once, long before the decision.
      --result-from MS skips a result from before MS: for an approval it belongs to an earlier
      equal command and only reached the transcript late. An error counts from REJECTION_LEAD
      before it on already: Claude Code has then rejected the command itself.
      --id-from FILE instead of --until-result: the caller does not know ID yet and writes it to
      FILE as soon as it has it. Claude Code puts a call into the transcript only with the end of
      the whole answer (measured on Stimmwerk on 2026-12-24 with 2.1.356), when the approval is
      sounding already.
    - --fixed names a fixed part of the text, such as "Claude is waiting for your approval for
      a command:". The service computes it once, checks the recording and stores it in the
      stock under STOCK_DIR; after that it plays it without computing (stock.py,
      _plan_with_stock).
    - The text is split into sentences and produced sentence by sentence while the
      previous one is already playing. Short sentences are merged with the next one,
      otherwise the output sounds choppy. Synthesis, check per chunk and voice clone
      come from qwen.py, so that there is only one Qwen path.
    - A word in square brackets stands for a recorded sound of the voice, such as [laugh]
      (vocals.py). It becomes a chunk of its own with finished audio (_with_vocals), as loud as
      the speech; pausing, the microphone pause, delivering and LAST_PCM treat it like a
      sentence. If the voice does not have it, the bracket drops away. A short part of a sentence
      next to it is computed with a filler sentence that is cut off again (vocals.speak_short).
    - [serious] before a sentence gives this sentence a more serious tone: it is made from the
      additional reference <voice>/serious.wav (vocals.split_tone). If the voice has none, the
      bracket drops away.
    - Streaming (BlockStream, from mlx-audio 0.6.4 on, not on Windows, only at tempo 1): Every
      sentence comes in blocks of 0.32 s, the first sound after 0.7 to 0.9 s instead of after
      the whole first sentence. Breath and limiter compute over a window, the service starts
      the player itself, also after an underrun. Without streaming it stays for the first job
      after loading, for fixed sentences and when the service computed too slowly last
      (STREAM_MAX).
    - If a sentence sounds like a foreign speaker, the service computes it anew before it can be
      heard (_voice_foreign, not on Windows). The line Job names the values of the spoken
      sentences in voice, those of the rejected ones in voice_foreign. When streaming only the
      beginning is compared; sentences under 1.5 s, vocal sounds and parts of sentences next to
      one stay unchecked.
    - Tempo as in narrate.sh via ffmpeg atempo (pitch stays the same); without ffmpeg
      wsola computes it in numpy. Breath attenuated as there via breath.py; --keep-breath leaves
      it unchanged. The service loads the weights of the detection at start after the model
      (load_time_s includes them). If they are missing (say without network and without
      cache), the service speaks with breath, and the status reports "breath": "missing" or
      "error".
    - --louder DB raises the voice, say against music in the background; a limiter in
      numpy keeps the peaks below LIMIT_DB (amplify, without ffmpeg). Without the option
      the level stays as produced.
    - In the bundle of the app, VERSION lies next to the core. If it changes because an
      update replaced the bundle, the service ends as soon as it had nothing to do for
      CORE_REST seconds; the next job starts the new state.
    - Every end stands in the log with its reason ("Service … ends: …", _service_end_report),
      with --quit including the calling process and its ancestors (standstill.sender). If no such
      line follows a start, the service crashed or got SIGKILL.
    - Playback via the AudioPlayer of mlx-audio (sounddevice, buffered), on the device from
      SPEAK_OUTPUT (choose_output), else the default device. If the stream does not open, the
      service restarts PortAudio once per job and tries again; a run of such jobs it reports
      as failing (OUTPUT_RESTART).
    - On macOS it follows the default device: PortAudio reads the devices only at its start. A
      watch (_output_watch) asks via headphones.py where the sound would go now, and between two
      jobs the service restarts PortAudio if that is no longer right (_output_follow). What is
      sounding already stays on its device.
    - If the file HEADPHONES_ONLY lies next to MUTE (headphones on in the hook script, menu of the
      app), it speaks only as long as the sound lands on headphones, questions too. It checks
      before computing (_headphones_silent) and before every opening of a stream (_output_check);
      without a fresh answer it stays silent. Such a job ends with reason silent and counts as
      missed in the history. Deliveries are checked by the device that plays.
    - If a call to the audio output does not return, if the restart of PortAudio hangs or if an
      own job makes no progress (standstill.py: CALL_DEADLINE, PROGRESS_DEADLINE), the service
      starts itself anew (_supervise, _recover): it puts a trace next to the log, writes the
      waiting jobs to speech_service.handover next to the socket, starts a successor and ends
      without cleaning up. The successor reads the file, deletes it and speaks on. Deliveries to
      other devices break off then. --quit reaches its goal in that case too (quit_service).
    - The audio output loads separately from the model (_sound_import), because its import waits
      for coreaudiod. If it is still missing after standstill.SOUND_WAIT, the service is ready
      all the same and serves deliveries; local jobs wait for it, at most MICROPHONE_MAX,
      questions MICROPHONE_MAX_PRIORITY. Whether coreaudiod hangs is checked on macOS by a probe
      in a process of its own (standstill.CoreAudio); the service reports it and never restarts
      coreaudiod itself. As long as it hangs, the service does not end when idle, and --wait ends
      with an error.
    - With --deliver the service plays nothing but writes the audio sentence by sentence as
      16-bit PCM (24 kHz, mono) to stdout. Called over ssh, a Mac or a Linux computer with an
      NVIDIA card computes this way for another device that plays the audio itself; queue and stop
      per source still apply. If such a call comes over ssh and with --source, it writes the text
      into the history of this computer (note_foreign_job), so that the answers of the other
      devices also stand here in the menu of the app; a repeat from the history (source
      HISTORY_SOURCE or MISSED_SOURCE) does not.
      With --file the call stores the audio as MP3 (via soundfile, else as WAV) in FILE_DIR
      and prints the path, for interfaces that play an audio file inside the answer
      (such as T3 Code on a phone). What the service plays itself it stores as PCM in
      LAST_PCM, also when aborted; the "Replay" shortcut of the hook script plays it again.
      If the file MUTE lies next to it (/speak mute of the hook script), it plays nothing
      itself and ends such jobs before the next sentence; --deliver stays. If its second
      line names a deadline that is over, it no longer counts (_muted).
      Projects muted for a while (file MUTED_PROJECTS next to it, one line DEADLINE<TAB>NAME
      per project, written by the hook script): A call with the mark of a finished answer
      (environment PROJECT_VARIABLE, only from the stop branch of the hook script, over ssh as
      env in front) does not even accept it in a muted project and ends with MUTED_PROJECT_RC,
      before the service starts; over ssh it notes it in the history. In the service the job
      carries the project (field project), and a queued job whose project has become muted
      meanwhile ends when it is taken (_project_silent); what is sounding already plays to the
      end.
      Solo (file SOLO_PROJECTS next to it, the same lines, one deadline for all): A call with the
      mark ORIGIN_VARIABLE (every announcement of a session, also questions and approvals) or,
      from a hook without solo, PROJECT_VARIABLE, whose project is not in the list, is after the
      mute list likewise not accepted and ends with SOLO_RC, without ORIGIN_VARIABLE with
      MUTED_PROJECT_RC, which an older hook knows. In the service the job carries the field
      origin, _project_silent drops it likewise when it is taken, and a queued silent job pauses
      no answer (_priority_waiting).
      --projects, --project-mute, --project-unmute, --projects-unmute, --project-solo,
      --project-solo-off and --solo-off read and switch the files for another device whose hook
      script lets this one compute.
      Timing points of the chain from the hook to the first sound: the hook script gives each
      job an ID (environment CHAIN_VARIABLE, "<8 hex> <epoch ms>"), the call passes it on as
      the field chain. The service writes one line "Received: {...}" per job and exactly one
      end line "Job: {...}" with reason (done, aborted, paused, silent, stopped, superseded,
      expired, error, handed_over) and points in time in ms from receipt, up to the first audible
      sound at the DAC (field sound_ms); also without an ID. Evaluated by chain.py. If the voice
      has additional references (qwen.load_manners), the field manners counts the chunks per
      recording.
      The volume of this device (file VOLUME next to it, 0 to 100 percent) it applies when
      playing (with_volume) and reads again while it plays; audio for --deliver, --file and
      LAST_PCM stays unchanged.
      While it plays itself, it also holds the lock LOCK there, which the player of the
      hook script takes. Answers of other computers that play on this device thus run
      before or after its own, not over it.
    - Pause while the microphone is busy, only on macOS and only as long as the file
      MICROPHONE lies next to MUTE (microphone on in the hook script, menu of the app): A watch
      (_microphone_watch) asks via microphone.py whether another program is recording (a call,
      a meeting, dictation). Then the service fades out, takes the sentences of the current job
      out of the buffer, including the one that is sounding, and lines them up as a
      continuation; afterwards it speaks on with the started sentence from the beginning. In
      the pause it holds LOCK, ends a player that holds it (the answer of another computer)
      and starts no job, not even a delivered one. Whoever waits longer than MICROPHONE_MAX
      expires (_pause_clean_up).
    - Pause by hand (--pause, --resume, --pause-toggle; key-pause in the hook script): the same
      pause with a reason of its own (pause_reasons). Both can apply at the same time, it speaks
      only when none applies any more. It ends after HAND_MAX at the latest; then the waiting
      answers expire, and only the youngest question per session still sounds (_hand_expire). A
      stop drops the paused answer in it, the pause stays; a stop for all ends it.
      A delivered job expires in every pause after _delivery_deadline. What expires the history
      notes as silent (--history-id).
    - Metal is not available in a macOS sandbox. Whoever starts the service from a
      sandbox (say from an agent tool) gets an error message instead of speech; hooks
      or a terminal start it outside. On Linux MLX computes via CUDA; without a card the
      loading aborts with a message instead of computing on the CPU.
    - On Windows (WINDOWS) qwen_gguf.py computes via Vulkan, and there are no Unix sockets:
      the service listens on 127.0.0.1 at a free port and writes port, token and PID into
      the file address_path() next to the socket path. Every request carries the token;
      without a matching one it rejects it. It plays nothing itself there, jobs come only
      with deliver (or --file), the hook script plays the audio with ffplay as in remote
      mode. A stop ends the generation there already in the middle of a sentence.

Protocol: one JSON line per connection, one JSON line as the reply.
    {"cmd": "speak", "text": "...", "voice": "narrator", "tempo": 1.2, "louder": 0,
     "source": "", "announce": "", "keep_breath": false, "wait": false, "priority": false,
     "project": "", "origin": "", "fixed": "", "supersede": 0, "interim": 0,
     "result_file": "", "result_id": "", "id_file": "", "success_only": false,
     "result_from": 0, "subagent": false, "history_id": "", "chain": "",
     "chain_send_ms": 0, "chain_service_started": false, "selected": false}
    {"cmd": "stop", "source": "", "else_current": false, "selected": false} | {"cmd": "status"}
    | {"cmd": "quit"}
    With "selected" (--selected) the reply names in "selected" what happened: accepted or
    ended; with stop ended or none, source does not count then. It does not work together with
    deliver, priority and interim. Such a job is rejected while the microphone is busy and
    without audio output. A service from before the field replies without it.
    {"cmd": "pause", "action": "on" | "off" | "toggle"}: pause by hand. The reply names pause
    (whether it applies now) and reason, why nothing changed: "empty" (nothing sounds or waits),
    "foreign" (another computer plays here), "already", else "".
    chain and the two fields after it only serve the log; a chain that does not follow the
    pattern "<8 hex> <13 digits>" the service skips without rejecting the job.
    The reply to status names state, error, load_time_s, speaking, queue, last_job, plus
    version (VERSION in the bundle, empty in a clone), core (path of this file) and breath
    ("loading", "on", "missing", "error"; "unchecked" if the model did not load at all),
    plus microphone with on (switch), query ("ok", "unknown", "missing"; "unchecked" before
    the first query), busy (programs, only in the pause) and since_s (duration of the pause or
    null), plus project: the project of the job that is speaking, as the announcement names it
    (else ""), and let_finish: true if a running answer finishes before a priority job
    (_let_finish), plus pause (by hand): null or since_ms, until_ms (epoch ms), waiting and
    questions (jobs in the queue without and with priority), and headphones with on (switch
    HEADPHONES_ONLY), present (whether the sound lands on headphones; null: unknown) and device
    (name, else "").
    output names the own audio output: failing (from OUTPUT_FAILING_AFTER local jobs in a row
    without a stream on), failures_in_row, since_ms (epoch ms of the first of them or null),
    message (the last one), restarts (successful restarts of PortAudio since the start) and
    hung (PortAudio hung at the restart, the service opens no stream any more, or the service
    stands still).
    standstill is null or names what it hangs on: call ("start", "stop", "abort" for the audio
    output, "restart" for that of PortAudio, "job" for a job without progress) and since_s.
    core_audio names hung (true: coreaudiod does not respond, nothing plays here; false: it
    responds; null: not checked or unknown) and since_ms (epoch ms, at least since then, else
    null). recovered is null or names the restart this service came from: time_ms, call and
    trace.
    last_job (like the result with wait) names under breaths the attenuated breaths; null
    means nothing was attenuated (keep_breath, attenuation off or failed).
    If a job was paused for a priority job, its first part carries "paused": true, the
    continuation "continuation": true and "parts"; the result with wait comes only after the
    continuation and names its values. The service ignores "priority" with "deliver".
    "supersede" is a whole number (epoch ms, 0 off) and only acts with "source": priority jobs
    of the same source that are older end with reason superseded. Older means: earlier by
    supersede or interim, else by the clock time from chain, else by the receipt; a value after
    the receipt counts as the receipt. A job with "subagent" stays, unless the superseding one
    carries it too. "interim" (epoch ms, 0 off) likewise only acts with
    "source": the job is an interim sentence (--interim) and ends with reason superseded or
    expired if it does not sound in time; with "deliver" the caller decides about that. It is
    computed in one piece and brought to the level of the answers (_level_match), the correction
    per chunk stands as level_match_db in the end line.
    "result_file" and "result_id" only act together and not with "deliver": once the result of
    this tool call stands in the file (--until-result), the job ends with reason superseded and
    "settled": true; "success_only" does not count a result with is_error, "result_from" (epoch
    ms, 0 off) none from before, an error from REJECTION_LEAD before it on.
    Instead of "result_id", "id_file" works too: the service reads the ID there as soon as it
    stands there (--id-from).
    "history_id" names the entry in the history in which the service notes that the job expired
    unheard; an ID that is none it skips.
    On Windows every request also carries "token" from the address file.
    Next to the socket, as long as the service runs, lies speech_service.state with one JSON
    line {"state": "loading" | "ready" | "speaking" | "error", "pid": ..., "version": ...,
    "core": ...}, plus "core_audio" as in the status, in the pause while the microphone is busy
    also "microphone_busy": [programs], in the pause by hand "pause": {"since_ms": ...,
    "until_ms": ...}, with a failing or hanging audio output
    "output_failing": {"since_ms": ..., "failures_in_row": ...},
    as long as HEADPHONES_ONLY applies and none are there, "headphones_missing": true,
    replaced with every change and deleted at the end. The Mac app watches it;
    after a crash it stays behind, and the pid then points to no process.
    A stop with source aborts only the jobs with the same source, without source all.
    With else_current it hits, if the source has nothing, the job of another source that
    the service is playing itself right now. The reply names in "hit" what it hit: own,
    current, none, all.
    The announce text is put in front when another source spoke audibly last.
    fixed names a fixed part at the end or in the middle of the text (approval, question,
    abort). It becomes chunks of its own whose audio the service stores in the stock after the
    first computing and plays without computing after that (stock.py). If fixed is empty or
    not in the text, the stock is off (file stock-off next to last.pcm) or only one chunk under
    SHORT_ALONE characters follows, the job runs as without fixed.
    With "deliver": true (not together with wait) the service replies with the header
    line {"ok": true, "format": "s16le", "rate": 24000, "channels": 1}, then raw audio
    follows until the end of the connection.
    If a field is missing or null, the default applies; a field with a type other than
    above (say "false" as a string for keep_breath) the service rejects with ok false.
"""

import argparse
import collections
import contextlib
import datetime
import hashlib
import hmac
import importlib.metadata
import importlib.util
import io
import itertools
import json
import logging
import math
import os
import queue
import re
import secrets
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

import file_lock
import numpy as np
import qwen
import standstill
import stock
import vocals

SCRIPT = Path(__file__).resolve()
# Windows: TCP on 127.0.0.1 with a token instead of a Unix socket, playback only via deliver
WINDOWS = sys.platform == "win32"
ADDRESS_ATTEMPTS = 20  # Windows: attempts to replace the address file while it is open
# Location per system. On Linux not under XDG_RUNTIME_DIR: the lock against a second service
# lies next to the socket, and over ssh, cron or after logging out the variable or its
# directory is missing; then two services would run with several GB each on the graphics card
if sys.platform == "darwin":
    CACHE_DIR = Path.home() / "Library" / "Caches" / "voicemill"
    LOG_DIR = Path.home() / "Library" / "Logs" / "voicemill"
else:
    CACHE_DIR = Path.home() / ".cache" / "voicemill"
    LOG_DIR = Path(os.environ.get("XDG_STATE_HOME")
                   or Path.home() / ".local" / "state") / "voicemill"
DEFAULT_SOCKET = CACHE_DIR / "speech_service.sock"
DEFAULT_LOG = LOG_DIR / "speech_service.log"
# Logs without a limit grew by about 3.5 MB per week (on Stimmwerk). From LOG_LIMIT bytes on the
# file becomes .1 before the start of the service, the older ones move up, more than LOG_KEEP
# drop away (log_rotate; playback.log likewise in the hook script)
LOG_LIMIT = 2 * 1024 * 1024
LOG_KEEP = 3
# Output device for the own playback (name or number as in sounddevice). On Linux PortAudio
# knows only ALSA and likes to take an HDMI device; from the environment or the settings file
OUTPUT_NAME = "SPEAK_OUTPUT"
# Audio output (error on Stimmwerk on 2026-12-10): PortAudio reads the device list only when
# sounddevice is imported. If a device gets a new ID after that (USB device off and on again),
# every open reports "!obj" and PaErrorCode -9986 until the process ends; on 2026-12-10 every
# local answer stayed silent for twelve hours that way. If opening fails, the service therefore
# restarts PortAudio once per job and tries again (Service._portaudio_restart, OUTPUT_RESTART
# False turns that off). If OUTPUT_FAILING_AFTER local jobs in a row fail even so, the output
# counts as failing: status, state file and check report it until a stream opens again. If
# the restart hangs longer than PORTAUDIO_DEADLINE (Core Audio hung on 2026-12-03), the service
# does not touch PortAudio again until its end, and the supervision restarts it as a whole
# (Service._recover)
OUTPUT_RESTART = True
OUTPUT_FAILING_AFTER = 2
PORTAUDIO_DEADLINE = 5.0
# Watch over the output device (_output_watch): seconds between two queries (about 4 ms), how long
# a change must last before the service follows it, and how old an answer may be. While AirPods
# came or went, a query of all devices took up to 3.1 s (measured on Stimmwerk, 2026-12-29);
# therefore a job waits this long for a fresh one while HEADPHONES_ONLY is on
OUTPUT_ROUND = 0.5
OUTPUT_REST = 0.5
OUTPUT_FRESH = 2.0
OUTPUT_WAIT = 5.0
DEFAULT_TEMPO = 1.20  # as in narrate.sh: about 150 words per minute
IDLE = 20 * 60  # seconds without a job, after which the service ends itself
# Different idle time (idle_default): from the environment or from the settings file of the
# hook script. The service reads the file itself, because another device also starts it over
# ssh, and that call does not know the file
IDLE_NAME = "SPEECH_SERVICE_IDLE"
IDLE_MIN = 60.0
START_WAIT = 15.0  # seconds a call waits for the freshly started service
# Starts the service (_service_process) and ends at once. The service then belongs to launchd or
# init and no longer to the session whose hook needed it: at the end of a session T3 Code ends all
# its descendants with SIGKILL, also those with a process group of their own, and every process with
# SESSION_VARIABLE (read in 0.1.17 on 2026-12-25; the day before it hit the service 18 times on
# Stimmwerk)
DETACHER_PY = ("import os, subprocess, sys\n"
               "subprocess.Popen(sys.argv[1:], start_new_session=True)\n"
               "os._exit(0)\n")
DETACHER_WAIT = 10.0  # seconds, measured about 0.05 on Stimmwerk
SESSION_VARIABLE = "T3CODE_CLAUDE_CLI"  # mark of the session from T3 Code
QUIT_WAIT = 10.0  # seconds --quit waits for the end of the service
# A hanging call to the audio output holds the lock of the player (standstill.py). So that the end
# comes all the same: this long quit waits in the service for the stop, the cleaning up for the
# player, --quit for the reply, and this long the process may still live after the cleaning up
QUIT_STOP = 2.0
QUIT_PLAYER = 3.0
QUIT_REPLY = 5.0
QUIT_REST = 5.0
# As long as the audio output is not loaded (Service.without_sound), the speaker looks this often
# for it and for waiting local jobs; a delivery wakes it at once
WITHOUT_SOUND_ROUND = 0.25
# This long flush waits for the stream with an empty buffer to end by itself before it aborts it
# (Player._run_out). Measured on Stimmwerk on 2026-12-24 over BlackHole: median 0.19 s, at most
# 0.34 s
FLUSH_DEADLINE = 0.5
CORE_REST = 5.0  # seconds without a job before the service ends because of a replaced core
MIN_SENTENCE = 40  # shorter sentences are merged with the next one
PAUSE_SENTENCE = 0.25
PAUSE_PARAGRAPH = 0.6
MAX_REQUEST = 1_000_000  # bytes per request
# Gain in dB. The voices are at about -21 LUFS, music on streaming services at about
# -14 LUFS; +8 dB with limiter brought the German marketing.wav to -14 LUFS (2026-11-26)
MAX_LOUDER = 15.0
LIMIT_DB = -1.5  # ceiling of the limiter, headroom to 0 dBFS for peaks between the samples
LIMIT_LOOKAHEAD = 0.005  # seconds the limiter lowers before a peak (attack of alimiter)
LIMIT_RELEASE = 120.0  # dB per second by which the attenuation goes back afterwards
WSOLA_FRAME = 0.04  # seconds per frame of wsola, about two periods of a low voice
WSOLA_SEARCH = 0.01  # seconds by which wsola may shift a frame
DELIVER_TIMEOUT = 120.0  # seconds sendall waits for a reading caller with --deliver
# --file: fixed directory, so that a call as a sandbox exception writes nowhere else
FILE_DIR = CACHE_DIR / "files"
FILE_AGE = 7 * 24 * 3600  # seconds; the next call deletes older files
# Audio of the last own output, for "Replay" (claude_speak.py replay). The same place where a
# player under the lock of the hook script records, therefore ~/.cache
LAST_PCM = Path.home() / ".cache" / "voicemill" / "last.pcm"
# Stock of fixed announcements (stock.py). The switch lies next to LAST_PCM like the other
# switches of the hook script, the recordings in the cache of the service; claude_speak.py stock
# names both
STOCK_DIR = CACHE_DIR / "stock"
STOCK_SWITCH = LAST_PCM.with_name(stock.STOCK_OFF)
# Switch "Let answers finish" (let-finish in the hook script), next to it: if the file is there, a
# priority job pauses a running answer of another source; without it the answer finishes
# (_let_finish)
LET_FINISH_OFF = "let-finish-off"  # as in the hook script
# If a description under this many characters follows the fixed part, the job stays a text as
# before: alone, such a short chunk gave no sound several times under MLX (in the log up to
# 2026-12-07 only with 1 to 19 characters, measured on Stimmwerk), with the fixed part before
# it it merges (chunks)
SHORT_ALONE = 20
# Switch of the ducking (duck in the hook script). The watch ducks at the third hit in the beat
# of 0.2 s (duck.py HITS, ROUND); a sound from the stock otherwise plays before that, likewise
# a streamed part (BlockStream). A sound computed in one piece has this lead-in by itself
DUCK = "duck"
DUCK_LEAD_IN = 0.6  # seconds of silence before a sound from the stock at the start of a job
# Streaming (BlockStream, qwen.synthesize_stream): a chunk in blocks, the first sound comes after
# 0.7 to 0.9 s instead of after the whole chunk. Only from this version of mlx-audio on, before
# it the first block sounds different (mlx-audio #1067)
STREAM_FROM = (0, 6, 4)
# Seconds at the end that go out only with the next block, and seconds of audio already put
# out that breath and limiter look at as well. Against processing in one piece, with real
# weights on twelve sounds (2026-12-17, on Stimmwerk): with 0.3 and 1 s up to 17 dB off in 6
# sounds, with 0.6 and 3 s 10 to 40 ms at an edge of a breath in 5 sounds, judged inaudible by
# the operator. Block by block it never gets exact: even with the whole chunk before it,
# Respiro-en sets the edges differently as long as the end is missing
STREAM_HOLD = 0.6
STREAM_WINDOW = 3.0
# Seconds of audio that are together before the first part of a job and lie in the buffer
# before every start of the player. The player itself starts only from 1.5 s times the arrival
# rate, about 3.6 s when streaming; after an underrun that would be a gap of over a second
STREAM_LEAD_IN = 0.5
# At most this many seconds of compute time per second of audio (median of the last
# STREAM_JOBS finished jobs), else without streaming: if the service computes hardly faster than
# the voice speaks, the audio breaks off between the blocks. On an M4 Pro (measured on
# Stimmwerk) median 0.42, p90 0.73
STREAM_MAX = 0.8
STREAM_JOBS = 10
# Foreign voice (_voice_foreign): now and then the model speaks a sentence with another speaker.
# Compared is with the reference, when streaming on the first qwen.VOICE_FROM_SECONDS, before
# anything sounds. Foreign is a sentence under VOICE_FOREIGN, or under VOICE_DOUBTFUL if the
# similarity without what all voices have in common (qwen.voices_mean) also lies under VOICE_OWN.
# The first threshold alone let a man through for a female voice (up to 0.959), the third alone
# hit voices near the mean (devotional, lecturer from 0.24 on). Measured on Stimmwerk on 2026-12-28
# with German voices: of 788 chunks of a cloned voice it hits the seven that lie under 0.95 as a
# whole; correct sentences of the counterpart of coworker-young lay from 0.958 and 0.44 on. A
# similar foreign voice stays unnoticed: that of coworker against it reaches 0.96 to 0.98.
# Checked on 2026-12-29 with 48 streamed sentence beginnings of each of the seven English voices:
# none of the 336 is foreign to its own voice (from 0.966 and 0.28 on). Of the 2016 comparisons with
# another voice 1693 are, for colleague 279 of 288, between the two coworker voices 7 of 96
VOICE_FOREIGN = 0.945
VOICE_DOUBTFUL = 0.965
VOICE_OWN = 0.4
# This many further versions a foreign sentence gets
VOICE_ATTEMPTS = 2

# Vocal sounds (vocals.py): pause in seconds before a sound in the middle of a sentence and after
# every sound; the chunk after it begins with at most stock.START_KEEP of silence
VOCAL_PAUSE = 0.12
# The level of a vocal sound may be corrected by this many dB. More than LEVEL_MATCH_MAX, because
# recordings from another run lie further off (measured on Stimmwerk up to 6.3 dB above the voice)
VOCAL_MAX = 15.0
# If a job begins with a vocal sound and is streamed, the player starts only with this much audio
# in the buffer: until the first block of the sentence after it 0.7 to 0.9 s pass
VOCAL_LEAD_IN = 1.0
# History (note_foreign_job): written with history_note from the hook script, so that format
# and place stand only there. In the bundle it lies at the same place (app/build.sh)
HISTORY_SCRIPT = SCRIPT.parents[1] / "integrations" / "claude-code" / "claude_speak.py"
HISTORY_NOTED = "SPEAK_HISTORY_NOTED"  # as in the hook script
# Source with which the hook script renders an entry of the history anew (HISTORY_SOURCE
# there). A constant of its own, because the hook script is loaded only when an entry is due
HISTORY_SOURCE = "history"
MISSED_SOURCE = "missed"  # likewise for missed answers (missed_command there)
HISTORY_ID = re.compile(r"\d+-\d+")  # as there; it becomes a file name
# Announcement of the hooks (announcement in the hook script): "From <Project>."
ANNOUNCE_PROJECT = re.compile(r"From (.+?)\.?")
# Mute switch of the hook script (/speak mute), in the same directory as LAST_PCM: while the
# file lies there and its deadline is not over (_muted), the service plays nothing itself.
# Delivery goes on, the device that plays then decides about the sound
MUTE = "mute"
# Projects muted for a while (project_mute_set in the hook script): one line DEADLINE<TAB>NAME
# per project, next to it. Only a job with the mark of a finished answer (PROJECT_VARIABLE at
# the call, field project in the service) stays silent; questions, approvals and aborts never
# carry it
MUTED_PROJECTS = "muted-projects"
PROJECT_VARIABLE = "SPEAK_PROJECT"  # as in the hook script
MUTED_PROJECT_RC = 76  # as in the hook script: job not accepted, the project is muted
SILENT_PROJECT = "project"  # note in the history, as in the hook script
# Solo (solo_add in the hook script): lines as in MUTED_PROJECTS, one deadline for all. A job
# with a project (ORIGIN_VARIABLE, else PROJECT_VARIABLE) stays silent if it is not in the
# list; without a project it sounds
SOLO_PROJECTS = "solo-projects"
ORIGIN_VARIABLE = "SPEAK_ORIGIN"  # as in the hook script
SOLO_RC = 77  # as in the hook script: job not accepted, the project is not in the solo
SILENT_SOLO = "solo"  # note in the history, as in the hook script
SILENT_MUTE = "muted"  # likewise: the mute switch threw the waiting job out of the queue
SILENT_PAUSE = "pause"  # likewise: expired in a pause
SILENT_HEADPHONES = "headphones"  # likewise: switch HEADPHONES_ONLY, and none were there
# Speak only with headphones: file next to MUTE, as in the hook script (headphones_command)
HEADPHONES_ONLY = "headphones-only"
PAUSE_RC = 79  # as in the hook script: the delivery expired in a pause
# File name to (identity of the file, key to deadline), _deadlines
_deadlines_state: dict[str, tuple] = {}
# Timing points of the chain from the hook to the first sound: ID per job from the hook script,
# "<8 hex> <epoch ms of the call>", as in the hook script. The service writes one line Received
# and one end line Job per job into the log; a value that does not fit stays empty
CHAIN_VARIABLE = "SPEAK_CHAIN"
# Mark of a call with --deliver that first collects the whole audio (claude_speak.py file on a
# device without .venv): if the end is missing, it should fail. A player on the other hand plays
# already, there it stays with exit 0
WHOLE_VARIABLE = "SPEAK_WHOLE_SOUND"  # as in the hook script
# Stands behind the audio of a complete job if the request carries final. From the end of the
# connection alone an abort (stop, error while computing) cannot be told
FINAL = b"\x00voicemill-end\x00"
CHAIN_PATTERN = re.compile(r"[0-9a-f]{8} \d{13}")
# The first sample above this amount counts as audible (-40 dBFS). Measured on Stimmwerk on
# 2026-12-07: the silence before the voice lies at most at 0.0002, the onset rises above 0.01
# within 15 ms
SOUND_THRESHOLD = 0.01
# PortAudio reports times on macOS on the clock of time.monotonic (mach_absolute_time). If
# currentTime differs from it by more, the time at the DAC counts as not comparable
DAC_CLOCK_TOLERANCE = 0.2


def _project_key(name: str) -> str:
    """As project_key in the hook script: the directory name and the name from the
    announcement hit the same."""
    return " ".join(re.sub(r"[-_.]+", " ", name).split()).casefold()


def _project_display(name: str) -> str:
    """As project_display in the hook script: "dta-agent" becomes "Dta agent", as in the
    announcement."""
    name = " ".join(re.sub(r"[-_.]+", " ", name).split())
    return f"{name[:1].upper()}{name[1:]}"


def _deadlines(file: str) -> dict:
    """Key to deadline from MUTED_PROJECTS or SOLO_PROJECTS, by the rules of _projects_lines in
    the hook script: without a file or unreadable empty. Read again only when the file changed;
    the service asks with every job."""
    path = LAST_PCM.with_name(file)
    try:
        info = path.stat()
        ident = (info.st_ino, info.st_mtime_ns, info.st_size)
        state = _deadlines_state.get(file)
        if state is not None and ident == state[0]:
            return state[1]
        content = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    projects = {}
    for line in content.splitlines():
        deadline, tab, name = line.partition("\t")
        if tab and name.strip() and deadline and not deadline.strip("0123456789"):
            projects[_project_key(name)] = int(deadline)
    _deadlines_state[file] = (ident, projects)
    return projects


def _project_muted(name: str) -> bool:
    """Whether the project is muted right now; an empty name never."""
    deadline = _deadlines(MUTED_PROJECTS).get(_project_key(name)) if name.strip() else None
    return deadline is not None and deadline > time.time()


def _solo_silences(name: str) -> bool:
    """Whether a job from this project stays silent because of solo, as solo_silences in the hook
    script: solo applies until the latest deadline of the list; an empty name never."""
    if not name.strip():
        return False
    solo = _deadlines(SOLO_PROJECTS)
    return (max(solo.values(), default=0) > time.time()
            and _project_key(name) not in solo)


def _muted() -> bool:
    """Whether the mute switch applies, by the same rules as mute_read in the hook script:
    without a file unmuted; the second line is the deadline in seconds since 1970, digits only,
    and if it is over, the file no longer counts. Without a deadline, with a line that is not a
    number, or unreadable it counts as muted. The service does not clear it away, the hooks do."""
    try:
        content = LAST_PCM.with_name(MUTE).read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return True
    deadline = (content.splitlines()[1:2] or [""])[0].strip()
    return not (deadline and not deadline.strip("0123456789") and int(deadline) <= time.time())


def _mute_state() -> tuple[int, int] | None:
    """Modification time and inode of the file MUTE, None without it. Comparing the clock times
    would be too coarse: click and muting can fall into the same second."""
    try:
        state = os.stat(LAST_PCM.with_name(MUTE))
    except OSError:
        return None
    return state.st_mtime_ns, state.st_ino


def _kept_silent(job: "Job") -> bool:
    """Whether job ends because of the mute switch. Selected text sounds although muted, because
    the click came just now; only who mutes after that, here or from another device, ends it."""
    return _muted() and not (job.selected and _mute_state() == job.mute_state)


def _let_finish() -> bool:
    """Whether a running answer finishes before a priority job of another source sounds: yes,
    unless LET_FINISH_OFF lies next to LAST_PCM. Read anew with every question, so that the switch
    works without a restart. os.path.exists instead of Path.exists: that raises PermissionError
    for a locked directory, and the answer would break off."""
    return not os.path.exists(LAST_PCM.with_name(LET_FINISH_OFF))


# Volume of this device (claude_speak.py volume, slider of the Mac app), in the same directory
# as MUTE: the first line an integer from 0 to 100 in percent, without a file 100. The service
# applies it when playing, not when computing: LAST_PCM and delivered audio stay as they are,
# and a change also hits the audio that already lies in the buffer
VOLUME = "volume"
VOLUME_ROUND = 0.2  # seconds in which the service reads the file again while playing


def volume_read() -> int:
    """Volume in percent from the file VOLUME, by the same rules as volume_read in the hook
    script and LOCK_PY there: without a file, unreadable or without a number in the first line
    100 applies, so that a broken file does not swallow the voice; above 100 applies 100."""
    try:
        content = LAST_PCM.with_name(VOLUME).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 100
    line = (content.splitlines()[:1] or [""])[0].strip()
    if not line or line.strip("0123456789"):
        return 100
    return min(int(line), 100)


def volume_factor(percent: int) -> float:
    """Factor for the amplitude, quadratic as with many volume sliders: the middle is about
    12 dB quieter and sounds about half as loud, more even than a linear slider, which only gets
    clearly quieter in the last quarter."""
    return (max(0, min(percent, 100)) / 100.0) ** 2


class NoHeadphones(Exception):
    """The sound did not land on headphones, and HEADPHONES_ONLY applies. No error of the audio
    output: the job ends silently."""


class OutputState(NamedTuple):
    """Last answer of the watch over the output device; times monotonic."""

    device: object  # headphones.Device or None
    since: float  # this long already the same device with the same ID
    read: float


def _device_key(device) -> tuple[int, str] | None:
    """What the service recognizes a change by. The ID belongs to it: if the same device comes
    back, it has a new one, and PortAudio knows only the old one."""
    return None if device is None else (device.id, device.uid)


def with_volume(base):
    """Subclass of the AudioPlayer of mlx-audio that multiplies in the callback by factor
    (volume) times fade (pause while the microphone is busy). A new value applies from the next
    block (buffer_size, at 24 kHz about 85 ms) and is crossfaded over this block, otherwise the
    jump clicks. The class is made only here, because mlx-audio is loaded only in the speaker
    thread."""

    class Player(base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.factor = 1.0  # wanted, set by _volume_set
            # Fade-out for the pause while the microphone is busy, 0 or 1. Separate from factor,
            # because _volume_watch writes factor anew every VOLUME_ROUND
            self.fade = 1.0
            self._applied = 1.0
            # Timing points of the chain, reset per job by Service._output: reason of the next
            # start (set by the service, else the threshold of queue_audio), values of the first
            # start, times of the first block, number of starts (more than one: underrun)
            self.start_reason = None
            self.start_info = None
            self.first_block = None
            self.starts = 0
            # Gaps: point in time at which the buffer ran empty (callback), and the sum of the
            # time until the next start, in seconds
            self.empty_since = None
            self.gaps = 0.0
            # Audio output, set by the service: restart(error) restarts PortAudio and returns
            # True if a second attempt is worth it; opened() reports an open stream.
            # restart_tried applies per job (reset with the timing points), open_error is the
            # exception with which opening failed last; by it the service recognizes a job
            # without a stream. blocked: PortAudio hung at the restart, every further call
            # could hang the same way.
            # check() runs before every opening and raises NoHeadphones if it is not to happen
            self.restart = None
            self.opened = None
            self.check = None
            self.restart_tried = False
            self.open_error = None
            self.blocked = False
            # Running calls to the audio output, per thread (name, begin), for the supervision of
            # the service: if one does not return, its thread holds the player lock, and whoever
            # asked the player would hang likewise. last_block: last callback
            self.calls = {}
            self.last_block = 0.0
            self._ran_out = None  # the stream whose end _run_out already waited for
            # For a stream whose device disappeared (Service._broken_off_clean_up): the times of
            # the last callbacks, the reported end and how many blocks still came after it
            self.blocks = collections.deque(maxlen=60)
            self.ended = 0.0
            self.after_end = 0

        @contextlib.contextmanager
        def _call(self, name):
            """Notes a call to the audio output in calls. start_stream itself calls stop_stream
            on an underrun; then the outer one counts."""
            me = threading.get_ident()
            if me in self.calls:
                yield
                return
            self.calls[me] = (name, time.monotonic())
            try:
                yield
            finally:
                self.calls.pop(me, None)

        def _run_out(self):
            """With an empty buffer the stream ends by itself (CallbackStop). Wait for that at
            most FLUSH_DEADLINE, once per stream: a stop from outside at the same moment can hang
            in Core Audio (standstill.py). Nothing can be heard during that time."""
            stream = self.stream
            done = getattr(self, "drain_event", None)
            if stream is None or done is None or stream is self._ran_out:
                return
            self._ran_out = stream
            if not done.wait(FLUSH_DEADLINE):
                log.info("Stream does not end by itself after %g s, abort", FLUSH_DEADLINE)

        def stop_stream(self, *, abort=False):
            with self._call("abort" if abort else "stop"):
                if not self.playing:
                    # The callback has triggered the end already, say on an underrun
                    self._run_out()
                super().stop_stream(abort=abort)

        def flush(self):
            with self._call("abort"):
                buffer = getattr(self, "audio_buffer", None)
                if buffer is not None:
                    with self.buffer_lock:
                        buffer.clear()
                    self._run_out()
                super().flush()

        def _open(self):
            """Open the stream of the AudioPlayer; if that fails, restart PortAudio once per job
            and try again. The exception reaches the caller unchanged and stands in
            open_error."""
            if self.blocked:
                self.open_error = OSError("PortAudio hung at the restart, the service opens "
                                          "no stream any more; speak.sh --quit")
                raise self.open_error
            if self.check is not None:
                self.check()
            try:
                super().start_stream()
            # Every error when opening: PortAudioError, ValueError for an unknown device
            except Exception as e:
                self.open_error = e
                if self.restart_tried or self.restart is None:
                    raise
                self.restart_tried = True
                if not self.restart(e):
                    raise
                # The restart has its own deadline (PORTAUDIO_DEADLINE) and does not count here
                self.calls[threading.get_ident()] = ("start", time.monotonic())
                if self.check is not None:
                    # The new PortAudio may take another device
                    self.open_error = None
                    self.check()
                try:
                    super().start_stream()
                except Exception as e2:  # as above, after the restart
                    self.open_error = e2
                    raise
            self.open_error = None
            if self.opened is not None:
                self.opened()

        def start_stream(self):
            self.after_end = 0
            self.blocks.clear()
            # The measurement in try blocks of its own before and after the start: it may never
            # prevent it. The start itself stands outside, an error there (no output device)
            # shall let the job fail, after a restart of PortAudio (_open)
            reason, self.start_reason = self.start_reason, None
            first = False
            try:
                self.starts += 1
                if self.starts > 1 and self.empty_since is not None:
                    self.gaps += time.monotonic() - self.empty_since
                self.empty_since = None
                if self.start_info is None:
                    first = True
                    rate = self.sample_rate
                    self.start_info = {
                        "time": time.monotonic(), "reason": reason or "threshold",
                        "buffer_ms": round(self.buffered_samples() * 1000 / rate),
                        "needed_ms": round(self.arrival_rate * self.min_buffer_seconds
                                           * 1000 / rate),
                        "factor": round(self.factor * self.fade, 3)}
            except Exception:  # every error of the measurement, the start comes first
                pass
            with self._call("start"):
                self._open()
            if first:
                try:
                    stream = self.stream
                    self.start_info["latency_ms"] = round(stream.latency * 1000)
                    sd = sys.modules.get("sounddevice")
                    if sd is not None:
                        self.start_info["output"] = str(sd.query_devices(stream.device)["name"])
                except Exception:  # device name and latency are only extras
                    pass

        def _on_stream_finished(self):
            self.ended = time.monotonic()
            super()._on_stream_finished()

        def callback(self, outdata, frames, time_info, status):
            self.last_block = time.monotonic()
            self.blocks.append(self.last_block)
            if self.ended and not getattr(self, "playing", True):
                # The end is reported, and the callback runs on: the device disappeared, and macOS
                # meanwhile sends the sound to the next one, mostly the speaker (heard on Stimmwerk
                # on 2026-12-29 when putting AirPods away). The buffer stays as it is
                self.after_end += 1
                outdata.fill(0)
                return
            if self.first_block is None:
                # Only note times, nothing else, and never an exception: sounddevice creates the
                # callback with error=paAbort, the stream would break off for all sessions
                try:
                    self.first_block = (getattr(time_info, "outputBufferDacTime", None),
                                        getattr(time_info, "currentTime", None),
                                        time.monotonic())
                except Exception:
                    pass
            # finally: with the last block the callback of the AudioPlayer ends with
            # CallbackStop, this block too should sound quieter
            try:
                super().callback(outdata, frames, time_info, status)
            finally:
                # The AudioPlayer has just raised CallbackStop: buffer empty. As above never an
                # exception, therefore getattr
                if not getattr(self, "playing", True) and self.empty_since is None:
                    self.empty_since = time.monotonic()
                target = self.factor * self.fade
                if target != self._applied:
                    outdata *= np.linspace(self._applied, target, len(outdata),
                                           dtype=np.float32)[:, None]
                    self._applied = target
                elif target != 1.0:
                    outdata *= target

    return Player
# Lock of the device that plays, as in the hook script (LOCK_PY). Another computer plays its
# answers over ssh with this lock on this Mac. The service takes it while it plays itself,
# otherwise both would sound over each other: a delivered job it ticks off as soon as the
# audio is sent, and that is faster than the player there speaks. It also holds it during the
# pause while the microphone is busy, even without playing itself (DeviceLock), so that no
# other computer plays here then either. Instead of a PID the file holds LOCK_HOLDER: the stop
# word sends SIGTERM to the PID there and would otherwise end the whole service. What the
# service plays, the hook stops via the socket (--else-current). Its own PID follows as the third
# field, for the watch of the ducking (duck.py), which exempts the service from the ducking; all
# readers take only the first two fields. Once the first audio of a job is with the player,
# LOCK_PLAYING follows as the fourth field: the watch then ducks at once instead of a while after
# the locking, because the lock is taken before the first sentence is computed
LOCK = "player.lock"
LOCK_HOLDER = "service"
LOCK_PLAYING = "playing"
LOCK_AGE = 600  # seconds; an older holder with a PID counts as hung, as in LOCK_PY
LOCK_ROUND = 0.2  # seconds between two attempts
# Order of the queue (JobQueue): first selected text (--selected), then jobs with priority
# together with the queued ones of their source, then the rest of a selected text that a
# priority job interrupted, then continuations of paused answers, then the rest, per level by
# arrival
SELECTED_FIRST, PRIORITY, SELECTED_REST, CONTINUATION, NORMAL = range(5)
# Selected text from another program (--selected): reason in pause_reasons as long as the service
# makes room for it, and at the same time holder of the device lock until it is taken over
SELECTED = "selected"
SELECTED_MAX = 100_000  # characters, about 1 3/4 hours; that long the audio stays in memory
# Source for --stop --selected: it never has jobs. A service that does not know the field
# selected thus hits nothing instead of stopping everything
SELECTED_SOURCE = "selected-stop"
DRAIN_ROUND = 0.2  # seconds in which the draining of an answer checks for priority
# Pause while another program uses the microphone (a call, a meeting, dictation), only on
# macOS (microphone.py). On as long as the file MICROPHONE lies next to MUTE (microphone on in
# the hook script, menu of the app). The times are set, not measured; checked on 2026-12-03
# with dictation, /voice, voice memos, meetings in the browser and AirPods (on Stimmwerk)
MICROPHONE = "microphone"
# Bundle IDs or program names that do not count, separated by spaces; only from the settings
# file, because the app starts the service without the environment of Claude Code
MICROPHONE_IGNORE = "SPEAK_MICROPHONE_IGNORE"
MICROPHONE_ROUND = 0.25  # seconds between two queries of the devices (about 2 ms)
MICROPHONE_PROCESSES = 2.0  # at most this often the processes (60 to 600 ms), while a device runs
MICROPHONE_DEBOUNCE = 0.5  # second hit at the earliest after this; only two in a row pause
MICROPHONE_RUN_ON = 3.0  # this long without a hit before the service speaks on
MICROPHONE_MAX = 300.0  # this long a job waits in the pause, then it expires
MICROPHONE_MAX_PRIORITY = 1800.0  # the same for questions, the youngest per source
# Pause by hand: the reason in pause_reasons next to MICROPHONE, and after how many seconds a
# forgotten one ends (set, not measured)
HAND = "hand"
HAND_MAX = 1800.0
# This long the hook script waits for a delivery (LIMIT_BASE and LIMIT_PER_CHAR there, a test
# keeps them equal). In a pause the service gives it up DELIVERY_HEAD_START seconds earlier: so
# the caller learns the reason instead of aborting itself
DELIVERY_BASE = 120
DELIVERY_PER_CHAR = 0.25
DELIVERY_HEAD_START = 20
# This old an interim sentence may be (field interim) when its turn comes; after that it
# expires. As in the hook script, a test keeps both the same
INTERIM_MAX = 20
# Waiting for the result of a tool call (--until-result): distance between two looks into the
# transcript and how much of the end the first look reads. The result stands there 0.03 to 0.12 s
# after the answer (measured on Stimmwerk on 2026-12-23)
RESULT_TICK = 0.1
RESULT_WINDOW = 2 * 1024 * 1024
# This many seconds before --result-from a result with an error counts already: Claude Code
# rejects some commands itself and calls the hook approval only 0.05 to 0.07 s after that
# (measured on Stimmwerk on 2026-12-31). As in the hook script, a test keeps both the same
REJECTION_LEAD = 0.3
ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,199}")  # --id-from, as in the hook script
# Level of an interim sentence (_level_match): target in dB against the loudness of the recording
# of the voice, and the largest correction up and down. Measured on Stimmwerk on 2026-12-22 on
# nine voices with 16 short sentences and five answers each, after 8 dB of gain: distance to the
# answers before the correction -2.6 to +5.4 dB
LEVEL_MATCH_OFFSET = -0.5
LEVEL_MATCH_MAX = 6.0
# If the audio comes via --deliver, the call carries the moment in this variable instead of as an
# option (as in the hook script): an older speak.sh on another device would abort at --interim
INTERIM_VARIABLE = "SPEAK_INTERIM_SENTENCE"
# This long after the last job the watch still asks: delivered audio runs on for up to about
# 40 s from the buffers of ssh
MICROPHONE_AWAKE = 60.0
MICROPHONE_STALE = 5.0  # if the watch does not report for this long, it counts as dead (Core Audio)
# This long the speaker waits before a job for the answer of the watch; the processes took up
# to 1.9 s under load
MICROPHONE_AHEAD = 2.5
MICROPHONE_LOCK_DEADLINE = 2.0  # this long the pause tries in one go to take LOCK
MICROPHONE_LOCK_ROUND = 0.02  # seconds between two attempts, so that no waiting one gets in between
MICROPHONE_FADE_MAX = 0.5  # seconds the fade-out waits at most

log = logging.getLogger("speech_service")


def socket_path() -> Path:
    return Path(os.environ.get("SPEECH_SERVICE_SOCKET") or DEFAULT_SOCKET)


def address_path() -> Path:
    """Windows: file with port, token and PID of the service, next to the socket path."""
    return socket_path().with_suffix(".address")


def _address_read() -> dict | None:
    try:
        address = json.loads(address_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(address, dict) or not isinstance(address.get("port"), int):
        return None
    return address


def _address_write(address: dict) -> None:
    """Atomically via an intermediate file. Windows replaces no file that a caller is reading
    right now (PermissionError), hence in rounds."""
    target = address_path()
    new = target.with_name(f".{target.name}.{os.getpid()}")
    new.write_text(json.dumps(address) + "\n", encoding="utf-8")
    for _ in range(ADDRESS_ATTEMPTS):
        try:
            os.replace(new, target)
            return
        except PermissionError:
            time.sleep(0.05)
    new.unlink(missing_ok=True)
    raise PermissionError(f"Address file cannot be replaced: {target}")


def connect(timeout: float | None) -> socket.socket:
    """Connection to the service; raises OSError if it does not listen. On Windows over TCP
    to the port from the address file, otherwise over the Unix socket."""
    if WINDOWS:
        address = _address_read()
        if address is None:
            raise ConnectionRefusedError(f"No address in {address_path()}")
        return socket.create_connection(("127.0.0.1", address["port"]), timeout=timeout)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.settimeout(timeout)
        s.connect(str(socket_path()))
    except OSError:
        s.close()
        raise
    return s


def _request_line(request: dict) -> bytes:
    """Request as a JSON line; on Windows with the token from the address file."""
    if WINDOWS:
        request = {**request, "token": (_address_read() or {}).get("token", "")}
    return (json.dumps(request, ensure_ascii=False) + "\n").encode()


def core_version() -> str:
    """Content of VERSION next to the core, which app/build.sh writes into the bundle (vX.Y.Z);
    empty in a clone. No git: without Command Line Tools /usr/bin/git opened an install dialog."""
    try:
        return (SCRIPT.parent.parent / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def config_path() -> Path:
    """Settings file of the hook script (integrations/claude-code), the same place as there."""
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "voicemill" / "speak.conf"


def _from_config(name: str) -> str | None:
    """Value of a line NAME=VALUE from the settings file, read like config_read in the hook
    script, so that the same line gives the same value here and there: the last line with the
    name counts, values quoted as in the shell, # a comment only at the start of a word,
    several words stay together. None without a file, without a line or for a line that
    cannot be read."""
    path = config_path()
    try:
        if not path.is_file():
            return None  # also a pipe: it would hold the start of the service while reading
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    found = None
    for line in text.splitlines():
        left, equals, value = line.strip().partition("=")
        if not equals or left.strip() != name or "\0" in value:
            continue
        try:
            parts = shlex.split(_strip_comment(value))
        except ValueError:
            continue  # config_read reports the line and keeps an earlier value
        found = parts[0] if len(parts) == 1 else shlex.join(parts)
    return found


def _strip_comment(value: str) -> str:
    """Value up to the comment, like _strip_comment in the hook script: # starts it as in the
    shell only at the start of a word and outside of quotes."""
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


def idle_default() -> float:
    """Seconds without a job after which the service ends: IDLE_NAME from the environment,
    else from the settings file, else IDLE. Empty counts as unset. A value below IDLE_MIN,
    not a number or infinite does not count; that goes to the log then."""
    value, origin = os.environ.get(IDLE_NAME) or None, "environment"
    if value is None:
        value, origin = _from_config(IDLE_NAME) or None, str(config_path())
    if value is None:
        return IDLE
    try:
        seconds = float(value)
    except ValueError:
        seconds = float("nan")
    # Infinite would hold the roughly 2 GB until someone calls --quit; whoever wants that
    # gives a large number
    if not (seconds >= IDLE_MIN and math.isfinite(seconds)):  # also nan
        log.warning("%s=%s from %s does not count (seconds, at least %g, finite), staying "
                    "at %d", IDLE_NAME, value, origin, IDLE_MIN, IDLE)
        return IDLE
    return seconds


def output_wish() -> str:
    """OUTPUT_NAME from the environment, else from the settings file; empty: the default device."""
    return os.environ.get(OUTPUT_NAME) or _from_config(OUTPUT_NAME) or ""


def choose_output() -> None:
    """Sets the output device of sounddevice to OUTPUT_NAME (environment, else settings
    file), a number as a number, else as a name. Without a value the default device stays.
    An unknown device is reported only by the playback; that goes to the log then. After a
    restart of PortAudio it reads the setting again; if it no longer names a device, the default
    device applies again."""
    value = output_wish()
    if not value:
        sd = sys.modules.get("sounddevice")
        if sd is not None:
            sd.default.device = (None, None)
        return
    import sounddevice as sd
    sd.default.device = (None, int(value) if value.isdigit() else value)
    log.info("Output device: %s", value)


# --- Text ------------------------------------------------------------------------------

def chunks(text: str) -> list[tuple[str, bool]]:
    """Split text into speech chunks; per chunk: text and whether it ends a paragraph."""
    plan: list[tuple[str, bool]] = []
    for paragraph in qwen.read_paragraphs(text):
        sentences: list[str] = []
        # Do not split after common abbreviations: "Dr. Smith" would otherwise get a sentence
        # end with a pause in the middle of the name. A sentence that really ends with one of
        # them stays with the next one in a chunk, which only shortens the pause between them
        for sentence in re.split(r"(?<=[.!?:])(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)"
                                 r"(?<!\bSt\.)(?<!\bNo\.)(?<!\bvs\.)(?<!\be\.g\.)(?<!\bi\.e\.)\s+",
                                 paragraph.strip()):
            if sentence:
                sentences.extend(qwen.split_long(sentence) if len(sentence) > qwen.MAX_CHARS
                                 else [sentence])
        merged: list[str] = []
        for sentence in sentences:
            if (merged and len(merged[-1]) < MIN_SENTENCE
                    and len(merged[-1]) + len(sentence) + 1 <= qwen.MAX_CHARS):
                merged[-1] = f"{merged[-1]} {sentence}"
            else:
                merged.append(sentence)
        # A short final sentence has no successor and would stay alone; as a chunk of its own
        # without context it sounds choppy, and a final question then hardly rises
        if (len(merged) > 1 and len(merged[-1]) < MIN_SENTENCE
                and len(merged[-2]) + len(merged[-1]) + 1 <= qwen.MAX_CHARS):
            merged[-2:] = [f"{merged[-2]} {merged[-1]}"]
        plan.extend((s, i == len(merged) - 1) for i, s in enumerate(merged))
    return plan


def _announcement_due(job: "Job", last_source: str) -> bool:
    return bool(job.announce and job.source and last_source
                and job.source != last_source)


def text_with_announcement(job: "Job", last_source: str) -> str:
    """Put the announcement in front when another source spoke last. Not for the first job
    after the start: with only one caller it would be pure noise then."""
    if _announcement_due(job, last_source):
        return f"{job.announce} {job.text}"
    return job.text


def plan_with_announcement(job: "Job", last_source: str, fixed_chunk=None) -> list[tuple]:
    """Like text_with_announcement for a continuation: the announcement before the first
    sentence as long as the chunk stays below qwen.MAX_CHARS and has no audio yet, otherwise as
    a chunk of its own. An entry is (sentence, paragraph_end) or (sentence, paragraph_end,
    audio) for one computed already.
    If the first sentence is fixed (job.fixed), "Announcement Sentence" becomes a fixed chunk
    that fixed_chunk(sentence, paragraph_end) delivers with audio from the stock: so the
    melody of the sentence stays as without the stock, and a short "From X." never plays
    alone."""
    plan = list(job.plan or [])
    if not plan or not _announcement_due(job, last_source):
        return plan
    sentence, paragraph_end = plan[0][0], plan[0][1]
    if fixed_chunk is not None and sentence in job.fixed:
        plan[0] = fixed_chunk(f"{job.announce} {sentence}", paragraph_end)
    elif len(plan[0]) == 2 and len(job.announce) + 1 + len(sentence) <= qwen.MAX_CHARS:
        plan[0] = (f"{job.announce} {sentence}", paragraph_end)
        if job.serious and sentence in job.serious:
            job.serious.add(plan[0][0])
    else:
        plan.insert(0, (job.announce, False))
    return plan


def voices() -> list[str]:
    return qwen.voices()


def filter_chain(tempo: float) -> str:
    """ffmpeg filter for the tempo; empty at tempo 1. The gain is computed by amplify()."""
    return f"atempo={tempo}" if abs(tempo - 1.0) >= 0.01 else ""


def amplify(audio: np.ndarray, db: float) -> np.ndarray:
    """Raise by DB, a limiter with lookahead keeps the peaks at LIMIT_DB.

    Without ffmpeg, so that the app speaks as loud as the clone even without Homebrew. For
    each sample the needed attenuation in dB is determined; the maximum over a window of
    twice LIMIT_LOOKAHEAD, averaged over LIMIT_LOOKAHEAD, starts the attenuation before the
    peak and is never below the needed value. Afterwards it goes back by LIMIT_RELEASE dB
    per second, like the release of alimiter. With 0 dB the audio stays unchanged; negative makes
    it quieter (Service._level_match)."""
    if db == 0 or not len(audio):
        return audio
    # A NaN or Inf would otherwise run through cummax and cumsum into the whole rest of the chunk
    x = np.nan_to_num(audio.astype(np.float32), nan=0.0, posinf=1.0, neginf=-1.0)
    x *= np.float32(10 ** (db / 20))
    needed = np.maximum(0.0, 20 * np.log10(np.maximum(np.abs(x), 1e-9)) - LIMIT_DB)
    if not needed.any():
        return x
    lookahead = max(1, int(LIMIT_LOOKAHEAD * qwen.SAMPLE_RATE))
    # window[j] is the maximum of needed[j-lookahead+1 .. j+lookahead-1]; padded on the right
    # so far that the mean below finds lookahead values even for the last sample
    padded = np.pad(needed, (lookahead - 1, 2 * lookahead - 2))
    window = np.lib.stride_tricks.sliding_window_view(padded, 2 * lookahead - 1).max(axis=1)
    # Release: e[n] = max over k <= n of (f[k] - r * (n - k)), that is cummax(f + r*k) - r*n
    r = LIMIT_RELEASE / qwen.SAMPLE_RATE
    k = np.arange(len(window), dtype=np.float64)
    envelope = np.maximum.accumulate(window + r * k) - r * k
    # Moving mean over the next lookahead values of envelope, per sample of the audio
    total = np.concatenate([[0.0], np.cumsum(envelope)])
    n = np.arange(len(x))
    mean = (total[n + lookahead] - total[n]) / lookahead
    return (x * (10 ** (-mean / 20))).astype(np.float32)


def _k_weighting(freq: np.ndarray, rate: int) -> np.ndarray:
    """Magnitude of the K-weighting from ITU-R BS.1770 per frequency: high shelf and high-pass,
    from the analog corner values for any sample rate (the standard names coefficients only for
    48 kHz)."""
    z = np.exp(-2j * np.pi * freq / rate)

    def filter_(b, f0: float, q: float) -> np.ndarray:
        k = math.tan(math.pi * f0 / rate)
        denominator = (1 + k / q + k * k) + 2 * (k * k - 1) * z + (1 - k / q + k * k) * z ** 2
        numerator = b(k, q)
        return (numerator[0] + numerator[1] * z + numerator[2] * z ** 2) / denominator

    high = 10 ** (3.999843853973347 / 20)
    band = high ** 0.4996667741545416
    shelf = filter_(lambda k, q: (high + band * k / q + k * k, 2 * (k * k - high),
                                  high - band * k / q + k * k),
                    1681.974450955533, 0.7071752369554196)
    # The high-pass is not normalized to 1, as in the standard, hence the factor of the denominator
    high_pass = filter_(lambda k, q: [(1 + k / q + k * k) * c for c in (1.0, -2.0, 1.0)],
                        38.13547087602444, 0.5003270373238773)
    return np.abs(shelf * high_pass)


def loudness(audio: np.ndarray, rate: int = qwen.SAMPLE_RATE) -> float | None:
    """Integrated loudness in LUFS after EBU R 128 (mono), like ffmpeg ebur128: K-weighting,
    blocks of 0.4 s every 0.1 s, gates at -70 LUFS and 10 dB below the mean. None without
    speech. A sound under 0.4 s counts as one block, padded with silence."""
    if not len(audio):
        return None
    x = np.nan_to_num(np.asarray(audio, np.float64), nan=0.0, posinf=1.0, neginf=-1.0)
    n = len(x) + rate // 2  # room for the ringing out, the convolution via the FFT is cyclic
    spectrum = np.fft.rfft(x, n) * _k_weighting(np.fft.rfftfreq(n, 1 / rate), rate)
    block, step = int(0.4 * rate), int(0.1 * rate)
    y = np.fft.irfft(spectrum, n)[:max(len(x), block)]
    total = np.concatenate([[0.0], np.cumsum(y * y)])
    begin = np.arange(0, len(y) - block + 1, step)
    power = np.maximum((total[begin + block] - total[begin]) / block, 1e-20)

    def lufs(value):
        return -0.691 + 10 * np.log10(value)

    power = power[lufs(power) > -70]
    if not len(power):
        return None
    power = power[lufs(power) > lufs(power.mean()) - 10]
    return float(lufs(power.mean()))


def wsola(audio: np.ndarray, tempo: float) -> np.ndarray:
    """Change the tempo without changing the pitch: WSOLA (Waveform Similarity Overlap-Add) in
    numpy, for the Mac app without ffmpeg.

    Frames of WSOLA_FRAME seconds with a Hann window are laid down half a frame apart and taken
    from the original tempo times as far apart. Every frame may be shifted by WSOLA_SEARCH
    seconds around its position, to where it is most similar to the natural continuation of
    the previous one (cross-correlation); that keeps the periods of the voice in phase and
    avoids the rasp of plain overlapping."""
    if abs(tempo - 1.0) < 0.01 or len(audio) == 0:
        return audio
    frame = int(WSOLA_FRAME * qwen.SAMPLE_RATE)
    frame += frame % 2
    half = frame // 2
    search = int(WSOLA_SEARCH * qwen.SAMPLE_RATE)
    x = np.nan_to_num(audio.astype(np.float32))
    # Pad the edges, so that the search and the last frame never reach beyond the end
    x = np.pad(x, (search, frame + 2 * search + int(tempo * half) + half + 1))
    window = np.hanning(frame + 1)[:-1].astype(np.float32)  # periodic: sum at half = 1
    length = round(len(audio) / tempo)
    count = length // half + 2
    y = np.zeros(count * half + frame, dtype=np.float32)
    offset = previous = 0
    for k in range(count):
        position = search + round(k * half * tempo)
        if k:
            # Natural continuation of the previous frame, as it was laid down
            template = x[previous + half:previous + half + frame]
            area = x[position - search:position + search + frame]
            offset = int(np.argmax(np.correlate(area, template, "valid"))) - search
        previous = position + offset
        y[k * half:k * half + frame] += x[previous:previous + frame] * window
    return y[:length]


def tempo_path(tempo: float) -> str:
    """How postprocess will probably compute the tempo: none, ffmpeg or wsola. For the key in
    the stock; stored only if postprocess took this path too."""
    if not filter_chain(tempo):
        return "none"
    return "ffmpeg" if shutil.which("ffmpeg") else "wsola"


def postprocess(audio: np.ndarray, tempo: float, db: float,
                path: list | None = None) -> np.ndarray:
    """Tempo via ffmpeg atempo (as narrate.sh), then gain by DB with a limiter (amplify).
    Without ffmpeg wsola computes the tempo; that goes into the log once per service, not
    with every sentence. path receives the path taken, as with tempo_path."""
    global _tempo_reported
    chain = filter_chain(tempo)
    taken = "none"
    if chain:
        try:
            out = subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(qwen.SAMPLE_RATE), "-ac", "1",
                 "-i", "pipe:0", "-af", chain, "-f", "f32le", "pipe:1"],
                input=audio.astype(np.float32).tobytes(), capture_output=True, check=True)
            audio = np.frombuffer(out.stdout, dtype=np.float32)
            taken = "ffmpeg"
        except (OSError, subprocess.CalledProcessError) as e:
            if not _tempo_reported:
                log.warning("Tempo without ffmpeg (%s), via WSOLA", e)
                _tempo_reported = True
            audio = wsola(audio, tempo)
            taken = "wsola"
    if path is not None:
        path.append(taken)
    return amplify(audio, db)


_tempo_reported = False  # postprocess: if ffmpeg is missing, that goes into the log only once


def stream_possible() -> bool:
    """Whether this service can stream: MLX path (not Windows) and mlx-audio from STREAM_FROM on.
    The installed version, read once after loading the model; after a change of the .venv
    the service starts anew."""
    if WINDOWS:
        return False
    try:
        version = importlib.metadata.version("mlx-audio")
        parts = tuple(int(p) for p in re.findall(r"\d+", version)[:3])
    except importlib.metadata.PackageNotFoundError:
        return False
    return parts >= STREAM_FROM


class BlockStream:
    """Audio of a chunk that comes into being in blocks (qwen.synthesize_stream), with the same
    postprocessing as postprocess at tempo 1: attenuate breath, amplify, shorten the silence at
    the front in the first chunk of a job.

    Breath and limiter need context. Detection therefore runs over a window of raw audio: up
    to STREAM_WINDOW of audio already put out, the new part and the STREAM_HOLD at the end that
    go out only with the next block. Never over audio already attenuated, else a breath would be
    attenuated twice. If the gain of the breath at the border to what is already out differs (a
    breath that only the new block shows), a ramp of breath.FADE evens it out, else the jump
    clicks. Counted are the breaths that begin in the part put out.

    gains is breath.gains or None (with breath); if it fails, the error stands in error, and
    the rest of the chunk stays with breath. With trim the first part goes out only when
    STREAM_LEAD_IN is together after the first sound; it is shortened like a recording in the
    stock (stock.trim). Every part is an array of its own, not a view: the service recognizes
    parts in the buffer of the player by their identity."""

    def __init__(self, gains, db: float, trim: bool):
        self.gains = gains
        self.db = db
        self.trim = trim
        self.raw = np.zeros(0, np.float32)
        self.out = 0  # samples of raw audio that are already put out
        self.g_last = 1.0  # gain of the breath at the last sample put out
        self.breaths = 0
        self._breaths: list[tuple[int, int]] = []  # counted breaths in samples of the chunk
        self.breath_s = 0.0
        self.error: Exception | None = None

    def add(self, block: np.ndarray) -> np.ndarray | None:
        """Append a block; the part that can go out now, or None."""
        self.raw = np.concatenate([self.raw, np.asarray(block, np.float32)])
        return self._part(len(self.raw) - int(STREAM_HOLD * qwen.SAMPLE_RATE), False)

    def end(self) -> np.ndarray | None:
        """The rest after the last block, or None."""
        return self._part(len(self.raw), True)

    def _part(self, upto: int, end: bool) -> np.ndarray | None:
        if upto <= self.out:
            return None
        sr = qwen.SAMPLE_RATE
        start = max(0, self.out - int(STREAM_WINDOW * sr))
        window = self.raw[start:].copy()
        a, b = self.out - start, upto - start
        g_last, breaths = self.g_last, None
        if self.gains is not None:
            t = time.monotonic()
            try:
                gain, segs = self.gains(window, sr)
            # Broad as in the service at attenuate: every error of the detection shall only cost
            # the attenuation, not the chunk
            except Exception as e:
                self.error, self.gains = e, None
            else:
                gain = np.asarray(gain, np.float32).copy()
                n = min(int(_breath_fade() * sr), b - a)
                # Compare the same sample: the last one put out, as it sounded and as this pass
                # would see it. A jump between two samples, in contrast, is wanted
                offset = self.g_last - gain[a - 1] if a > 0 else 0.0
                if n > 0 and offset:
                    gain[a:a + n] += offset * np.linspace(1.0, 0.0, n, dtype=np.float32)
                window *= gain
                g_last = float(gain[b - 1])
                # Breaths that begin before upto, in samples of the whole chunk; what overlaps
                # with one already counted is the same one from an earlier window
                breaths = [(start + int(s * sr), start + int(e * sr)) for s, e in segs
                           if int(s * sr) < b]
            self.breath_s += time.monotonic() - t
        part = amplify(window, self.db)[a:b]
        if self.trim:
            loud = np.flatnonzero(np.abs(part) > SOUND_THRESHOLD)
            if not end and (not len(loud) or len(part) - loud[0] < STREAM_LEAD_IN * sr):
                # Wait for more; out stays, the next pass computes this piece anew
                return None
            part = stock.trim(part)
            self.trim = False
        self.out, self.g_last = upto, g_last
        for s, e in breaths or ():
            same = next((i for i, (s2, e2) in enumerate(self._breaths) if s < e2 and s2 < e), None)
            if same is None:
                self._breaths.append((s, e))
            else:
                s2, e2 = self._breaths[same]
                self._breaths[same] = (min(s, s2), max(e, e2))
        self.breaths = len(self._breaths)
        return np.array(part, np.float32)


def _breath_fade() -> float:
    """breath.FADE, without loading breath.py if it is not loaded already (tests, Windows)."""
    return getattr(sys.modules.get("breath"), "FADE", 0.03)


# --- Service ---------------------------------------------------------------------------

_TYPE_NAME = {str: "a string", float: "a number", bool: "true or false",
              int: "an integer"}


def _field(request: dict, name: str, expected_type: type, default):
    """Field of a request with a type check; if it is missing or null, the default applies.
    TypeError for a wrong type, ValueError for a number beyond float."""
    value = request.get(name)
    if value is None:
        return default
    if expected_type is float:
        # bool is an int in Python; true as a tempo would be 1.0
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            try:
                return float(value)
            except OverflowError:
                raise ValueError(f"{name} is too large") from None
    elif expected_type is int:
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    elif isinstance(value, expected_type):
        return value
    raise TypeError(f"{name} must be {_TYPE_NAME[expected_type]}")


def _ms_epoch() -> int:
    """Wall-clock time in ms, to match the lines of the hook script in another process."""
    return time.time_ns() // 1_000_000


def _source_ident(source: str) -> str:
    """ID of a source (session) for the log, like _ident in the hook script."""
    return hashlib.sha256(source.encode()).hexdigest()[:16] if source else "none"


def _silence_ms(audio) -> int | None:
    """Distance of the first sample above SOUND_THRESHOLD from the start in ms, before the
    volume; None if none lies above it."""
    hits = np.flatnonzero(np.abs(np.asarray(audio, dtype=np.float32)) > SOUND_THRESHOLD)
    if not len(hits):
        return None
    return round(int(hits[0]) * 1000 / qwen.SAMPLE_RATE)


def _chain_read(request: dict) -> tuple[str, int]:
    """ID and epoch ms of the call from the field chain; empty if it is missing or does not
    fit. Never a reason to reject the job."""
    value = request.get("chain")
    if not isinstance(value, str) or not CHAIN_PATTERN.fullmatch(value):
        return "", 0
    ident, ms = value.split()
    return ident, int(ms)


def _id_read(path: str) -> str:
    """The ID supplied later from path (--id-from); empty as long as it is missing or does not
    fit. Then the announcement plays to the end."""
    try:
        with open(path, encoding="utf-8", errors="replace") as file:
            ident = file.read(300).strip()
    except (OSError, ValueError):  # ValueError: null byte in the path
        return ""
    return ident if ID_PATTERN.fullmatch(ident) else ""


class ResultReader:
    """Searches the transcript of a session (one JSON line per entry) for the result of the tool
    call ident (--until-result). The first call of read sees the last RESULT_WINDOW bytes, every
    further one only what was added. The ID in the call itself or in a text does not count, with
    from_ms (--result-from) neither does a result from before, except an error from
    REJECTION_LEAD before it on."""

    def __init__(self, path: str, ident: str, from_ms: int = 0):
        self.path = path
        self.ident = ident
        self.from_ms = from_ms
        self._position: int | None = None
        self._rest = b""  # last line, as long as its line end is missing

    def read(self) -> str:
        """"success" or "error" (is_error) as soon as the result stands there, else empty.
        OSError if the file is missing."""
        size = os.stat(self.path).st_size
        if self._position is None or size < self._position:
            self._position, self._rest = max(0, size - RESULT_WINDOW), b""
        if size == self._position:
            return ""
        with open(self.path, "rb") as file:
            file.seek(self._position)
            new = file.read(size - self._position)
        self._position += len(new)
        *lines, self._rest = (self._rest + new).split(b"\n")
        wanted = self.ident.encode()
        for line in lines:
            if wanted in line:
                found = self._check(line)
                if found:
                    return found
        return ""

    def _check(self, line: bytes) -> str:
        try:
            entry = json.loads(line.decode("utf-8", errors="replace"))
        except ValueError:
            return ""  # also the cut-off first line of the window
        msg = entry.get("message") if isinstance(entry, dict) else None
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, list) or entry.get("type") != "user":
            return ""
        for block in content:
            if (isinstance(block, dict) and block.get("type") == "tool_result"
                    and block.get("tool_use_id") == self.ident
                    and self._new_enough(entry, bool(block.get("is_error")))):
                return "error" if block.get("is_error") else "success"
        return ""

    def _new_enough(self, entry: dict, error: bool) -> bool:
        """With from_ms an entry without a readable timestamp does not count: in doubt the
        announcement sounds to the end."""
        if not self.from_ms:
            return True
        try:
            moment = datetime.datetime.fromisoformat(
                str(entry.get("timestamp")).replace("Z", "+00:00"))
        except ValueError:
            return False
        lead = REJECTION_LEAD * 1000 if error else 0
        return moment.timestamp() * 1000 >= self.from_ms - lead


@dataclass
class Job:
    text: str
    voice: str
    tempo: float
    keep_breath: bool
    round: int
    louder: float = 0.0
    source: str = ""  # ID of the caller, such as a session; empty = without assignment
    announce: str = ""  # put in front when another source spoke last
    received: float = field(default_factory=time.monotonic)
    done: threading.Event = field(default_factory=threading.Event)
    abort: threading.Event = field(default_factory=threading.Event)
    # Timings of this job for --wait; stays like this if it ends before speaking
    result: dict = field(default_factory=lambda: {"aborted": True})
    # With --deliver the connection of the caller: the audio goes there instead of into
    # the speaker, so that another device can play it
    target: socket.socket | None = None
    # Waits for the lock of the player because another computer is speaking there: then this
    # job is not the one playing, and a stop with else_current does not hit it
    waiting: bool = False
    # Announcement someone is to answer (question, approval): it goes ahead of the queued jobs of
    # other sources; with LET_FINISH_OFF it also pauses an answer of another source that the
    # service plays itself after the running sentence (Service._pause)
    priority: bool = False
    # Mark of a finished answer with its project (PROJECT_VARIABLE): if the project is muted
    # when the job is taken, the job stays silent (Service._project_silent); empty, it always
    # sounds
    project: str = ""
    # Project of every announcement of a session (ORIGIN_VARIABLE, else the mark above): if it is
    # not in the solo list when the job is taken, the job stays silent (Service._project_silent)
    origin: str = ""
    # Rest of a paused answer: sentences as (sentence, paragraph_end) instead of text, so that
    # the paragraph pauses stay; shares done, abort and result with the original
    continuation: bool = False
    plan: list | None = None
    paused: bool = False  # has handed its rest to a continuation
    rest: "Job | None" = None  # this continuation, while it waits
    begin: float = 0.0  # taken over by the speaker, for first_audio_s of a continuation
    # Since when the job waits, for expiring in the pause while the microphone is busy; for a
    # continuation its creation, not the arrival of the original
    waiting_since: float = field(default_factory=time.monotonic)
    level: int = NORMAL  # set by the queue
    number: int = 0  # arrival number, set by the queue; a continuation inherits it
    # Fixed part of the text (field fixed), such as the start of an approval. The speaker makes
    # chunks of its own from it with audio from the stock (Service._plan_with_stock); fixed
    # then holds the key of its recording per fixed chunk, the continuation inherits it
    fixed_text: str = ""
    fixed: dict = field(default_factory=dict)
    # Timing points of the chain (lines Received and Job in the log, never in result): nr is
    # counted by the service per arrival, a continuation inherits nr and chain; times are
    # points in time from time.monotonic, measurement further values; end_reported prevents a
    # second end line
    nr: int = 0
    chain: str = ""
    chain_call_ms: int = 0
    received_ms: int = field(default_factory=_ms_epoch)
    times: dict = field(default_factory=dict)
    measurement: dict = field(default_factory=dict)
    end_reported: bool = False
    # Field supersede of the request (start of the hook in epoch ms, 0 without): such a job
    # ends the older priority jobs of its source (Service._supersede); superseded has one that
    # this hit, and its end line then carries the reason superseded
    supersede_ms: int = 0
    superseded: bool = False
    # Field subagent of the request: approval of a subagent. It can still be open when the main
    # thread moves on; only a job that is marked the same way itself supersedes it
    subagent: bool = False
    # Field interim of the request (start of the hook in epoch ms, 0 without): an interim sentence
    # before longer work. As long as it is not sounding, every job with supersede and every
    # younger interim sentence of its source ends it, and after INTERIM_MAX it expires
    interim_ms: int = 0
    # Interim sentence, also a delivered one (there interim_ms stays 0): compute in one piece and
    # bring to the level of the answers (Service._level_match)
    level_match: bool = False
    # Fields result_file and result_id of the request: the service waits for the result of the
    # tool call (Service._result_await). settled carries the point in time of the find
    # (time.monotonic), else it is empty; a continuation shares the list like abort
    watched: bool = False
    settled: list = field(default_factory=list)
    # The plan contained a vocal sound (Service._with_vocals): short parts of sentences next to it
    # need the filler sentence, also in a continuation in which no such sound is left
    with_vocals: bool = False
    # Chunks behind [serious], they take the additional reference qwen.SERIOUS
    # (Service._with_vocals). None: the voice does not have it, or it is an interim sentence; the
    # bracket drops away then. Recognized by the text like fixed: the same sentence a second time
    # without the bracket sounds serious too
    serious: set[str] | None = None
    # The request as it arrived, for the handover to a successor (Service._open_jobs); empty for
    # a job that did not come over the protocol
    request: dict = field(default_factory=dict)
    # Field selected of the request: text the user has selected in another program. It sounds at
    # once (Service._selected_accept), also when muted and without headphones. mute_state is the
    # state of the mute switch at the acceptance (_kept_silent); after_priority: rest that waits
    # behind a priority job instead of before everything
    selected: bool = False
    mute_state: tuple[int, int] | None = None
    after_priority: bool = False

    def over(self, round: int) -> bool:
        return self.round != round or self.abort.is_set()

    @property
    def history_id(self) -> str:
        """Entry in the history from the request; a continuation has the same request."""
        entry_id = self.request.get("history_id")
        return entry_id if isinstance(entry_id, str) and HISTORY_ID.fullmatch(entry_id) else ""

    @property
    def created_ms(self) -> int:
        """When the job came into being, for "older" when superseding: the start of the hook,
        else the clock time of the call from chain, else the receipt; never after the receipt.
        A continuation inherits the values of its original."""
        return min(self.supersede_ms or self.interim_ms or self.chain_call_ms
                   or self.received_ms, self.received_ms)


class JobQueue(queue.Queue):
    """Jobs by (level, number). A job with priority takes the queued jobs of its source along
    to the front: otherwise a question would stand behind the answer it follows, and a paused
    answer would pause again sentence by sentence. A continuation keeps the number of the
    original and so comes before newer jobs of the same source."""

    def _init(self, maxsize):
        super()._init(maxsize)
        self._counter = itertools.count(1)

    def _put(self, job):
        if not job.number:
            job.number = next(self._counter)
        if job.selected:
            job.level = SELECTED_REST if job.after_priority else SELECTED_FIRST
        elif job.priority:
            job.level = PRIORITY
            for queued in self.queue:
                if job.source and queued.source == job.source:
                    queued.level = PRIORITY
        elif job.continuation:
            job.level = CONTINUATION
        self.queue.append(job)
        ordered = sorted(self.queue, key=lambda a: (a.level, a.number))
        self.queue.clear()
        self.queue.extend(ordered)

    def has_delivery(self) -> bool:
        with self.mutex:
            return any(a.target is not None for a in self.queue)

    def delivery(self, timeout: float) -> Job:
        """Like get, but only a delivered job. The others stay in their place, so that stop,
        superseding and handover find them. queue.Empty after timeout seconds."""
        end = time.monotonic() + timeout
        with self.not_empty:
            while True:
                for i, job in enumerate(self.queue):
                    if job.target is not None:
                        del self.queue[i]
                        return job
                rest = end - time.monotonic()
                if rest <= 0:
                    raise queue.Empty
                self.not_empty.wait(rest)


@dataclass
class Streamed:
    """Result of Service._stream for one chunk. end: empty (no block, the caller computes the
    chunk in one piece), over (aborted), pause (microphone busy, continuation lined up), else
    done or skipped. first_audio: seconds until the first part of this chunk that the player or
    caller got."""
    end: str = ""
    compute: float = 0.0
    breath: float = 0.0
    breaths: int = 0
    breath_error: bool = False
    audio_s: float = 0.0
    computed_s: float = 0.0
    skipped: int = 0
    first_audio: float | None = None


def _parts(entry: list) -> list:
    """The audio objects of an entry in enqueued as they lie in the buffer of the player: for a
    streamed chunk its parts (sixth field), else the audio itself."""
    return entry[5] if len(entry) > 5 else [entry[0]]


def _audio(entry: list) -> np.ndarray:
    """The whole audio of an entry in enqueued. Put together only here and not already while
    streaming: a long text would otherwise lie in memory twice until it is over."""
    parts = _parts(entry)
    return parts[0] if len(parts) == 1 else np.concatenate(parts)


class Service:
    def __init__(self, path: Path, idle: float):
        self.path = path
        self.idle = idle
        self.jobs: queue.Queue[Job] = JobQueue()
        self.round = 0  # --stop counts up; older jobs are dropped
        self.state = "loading"
        self.error = ""
        self.load_time = 0.0
        self.last: dict = {}
        self.speaking = False
        self.active = time.monotonic()
        self.end = threading.Event()
        self.player = None
        self.current: Job | None = None
        # For the line Received: counter per job, and the job the speaker has in hand right
        # now, from fetching on (current is still empty during the microphone query)
        self._nr = itertools.count(1)
        self.in_progress: Job | None = None
        self.last_source = ""  # source of the job spoken audibly last
        self._stopped: dict[str, float] = {}  # source -> time of its last stop
        # Source -> created_ms of the youngest job with supersede: a priority job of this
        # source that is older ends when it is taken (_take). That also catches one that
        # _supersede did not see (between get and in_progress) or that arrived only after it,
        # because two jobs of the same source overtook each other. Not via _stopped, that would
        # hit the superseding job too
        self._superseded: dict[str, int] = {}
        # The same boundary for jobs with subagent; only one of the same kind sets it
        self._superseded_subagent: dict[str, int] = {}
        # Stop comes from a connection thread, playback runs in the speaker thread;
        # without a lock both close the same stream (AttributeError in stop_stream).
        # Every access that starts or closes the stream therefore runs under it.
        self._player_lock = threading.Lock()
        # State of the core at the start; if it changes (the app was replaced), the service ends
        self.version = core_version()
        self.breath = "loading"  # "on", "missing", after an error "error", without model "unchecked"
        self.attenuate = None  # from breath.py, set after the model is loaded
        self.stock = stock.Stock(STOCK_DIR, STOCK_SWITCH)
        self.vocals = vocals.Vocals()
        # State of the breath detection for the key in the stock, set with attenuate
        self.breath_ident = ""
        self._voice_lufs: dict[str, float | None] = {}  # loudness of the recording, _level_match
        self.model = None  # set by the speaker thread after loading
        # Streaming (BlockStream): determined after loading (stream_possible), else off, also in
        # tests that create the service without a model. breath_gains is breath.gains, set with
        # attenuate. after_load: the first job after loading does not stream, there the compute
        # time per second of audio lay above STREAM_MAX in 14 % of the cases
        self.stream_on = False
        # Comparison with the voice (_voice_foreign), like stream_on only on after loading
        self.check_voice = False
        self._voices_exempt: set[str] = set()  # voices it leaves out until the restart
        # Per reference (audio, vector); the audio stands there so that its id is not given anew
        self._voice_vectors: dict[int, tuple] = {}
        self._voices_mean = None  # qwen.voices_mean, at the first comparison
        self.breath_gains = None
        self.after_load = False
        self._stream_factors: collections.deque = collections.deque(maxlen=STREAM_JOBS)
        # Windows: every request must carry it (address file); otherwise unused
        self.token = secrets.token_hex(16)
        self.device_lock = DeviceLock()
        # State file: the speaker and the watch of the microphone write it
        self._state_lock = threading.Lock()
        # Pause while the microphone is busy (_microphone_watch). Platform and query can be
        # swapped for the tests; microphone_query is microphone.py or a stand-in with
        # device_running and processes, None as long as it is not loaded
        self.platform = sys.platform
        self.microphone_query = None
        self.microphone_state = "unchecked"  # "ok", "unknown", "missing"
        self.microphone_confirmed = 0.0  # last round of the watch (monotonic)
        self.pause = False  # applies as long as pause_reasons names something (MICROPHONE, HAND)
        self.pause_reasons: set[str] = set()
        self.pause_since = 0.0
        self.hand_since = 0.0  # begin of the pause by hand (monotonic)
        self._hand_change = threading.Lock()  # one switching after the other
        # Selected text: the one accepted last (its continuation shares done and abort with it),
        # when it got room (monotonic), and one click after the other
        self._selected: Job | None = None
        self._selected_since = 0.0
        self._selected_change = threading.Lock()
        self.microphone_busy: list[str] = []  # display names of the programs that hold it
        self._microphone_hit = 0.0  # first hit that is not confirmed yet; 0: none
        self._paused: Job | None = None  # the continuation that waits for the end of the pause
        self._enqueued: list | None = None  # enqueued of the running _output
        self._pause_change = threading.Lock()  # begin and end of the pause
        self._woken = threading.Event()  # wakes the speaker at the end of the pause
        self._query_request = threading.Event()  # the speaker asks the watch for a round
        self._query_done = threading.Event()
        # Audio output (OUTPUT_FAILING_AFTER): local jobs in a row that could not open a
        # stream, since when (epoch ms) and with which message; successful restarts of
        # PortAudio; if one hung, PortAudio stays untouched until the end of the service
        self.output_failures = 0
        self.output_since_ms: int | None = None
        self.output_message = ""
        self.portaudio_restarts = 0
        self.portaudio_hung = False
        self._portaudio_since = 0.0  # begin of the restart that hung (monotonic)
        # Output device (_output_watch): headphones.py or a stand-in of the tests with output and
        # confirmed_devices, the last answer, and what PortAudio started with last
        self.headphones_query = None
        self._output_state: OutputState | None = None
        self._output_open: tuple[int, str] | None = None
        self._supervised = False  # _supervise is running
        # Import of the audio output in a thread of its own (_sound_import): begin (monotonic, 0:
        # not running), result, message and time of the last error. without_sound: the service is
        # ready but has no player and serves only deliveries
        self._sound_load = 0.0
        self._sound_done = threading.Event()
        self._sound_class: type | None = None
        self._sound_error = ""
        self._sound_error_time = 0.0
        self.without_sound = False
        # Whether coreaudiod responds; only the supervision calls round()
        self.core_audio = standstill.CoreAudio(
            [sys.executable, "-I", "-B", str(SCRIPT.with_name("microphone.py")), "--probe"])
        # Supervision (_supervise, standstill.py): last progress of the speaker, accepted jobs
        # without an end line (also those that wait for the player lock before the queue), time of
        # the last stop for all, times of the restarts (epoch s) and what the predecessor left
        # behind. exit_now can be swapped for the tests
        self._progress = time.monotonic()
        self._accepted: dict[int, Job] = {}
        self._stop_all = -1.0
        self._restarts: list[float] = []
        self.recovered: dict | None = None
        self.exit_now = os._exit
        self.end_reason = ""  # why the service ends, set by _service_end

    def _service_end(self, reason: str) -> None:
        """Let the service end and remember why; the first reason counts. It gets into the log only
        in run: the handler for SIGTERM runs here too, and it must not write while the same thread
        is just writing a line."""
        self.end_reason = self.end_reason or reason
        self.end.set()

    def _service_end_report(self, reason: str) -> None:
        """The one line per end, with the socket as in "Service listening on", because services on
        another socket write into this log too. If none follows a start, it was a crash or a
        signal the service does not catch (SIGKILL)."""
        log.info("Service %s ends: %s", self.path, reason)

    # Network
    def run(self, successor: bool = False) -> int:
        """successor: a hanging service has started this one and frees the lock only with its
        end; then it waits for that (SUCCESSOR_WAIT)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # The lock belongs to the running service as long as it lives; the kernel frees it at
        # process end. A second start (two callers at once) ends here, and a leftover socket
        # without the lock is safely orphaned. The file hangs on self, because CPython would
        # otherwise close the descriptor by refcount and lose the lock.
        # Opened for appending, so that a second start does not delete the PID of the first one
        self._lock = open(self.path.with_suffix(".lock"), "a+", encoding="utf-8")
        deadline = time.monotonic() + (standstill.SUCCESSOR_WAIT if successor else 0.0)
        while not file_lock.try_lock(self._lock):
            if time.monotonic() >= deadline:
                self._lock.close()
                log.info("Service already running: %s", self.path)
                return 0
            time.sleep(0.05)
        if not WINDOWS:
            # For --quit when the service does not reply (standstill.service_pid)
            self._lock.truncate(0)
            self._lock.write(str(os.getpid()))
            self._lock.flush()
        server = None
        try:
            # Inside try, so that an error while setting up (path too long, sandbox) also
            # frees socket and lock
            server = self._server_open()
            server.settimeout(1.0)
            # signal.signal works only in the main thread; embedded in a thread (say in the
            # tests) the caller ends the service via end.set() or {"cmd": "quit"}
            if threading.current_thread() is threading.main_thread():
                signal.signal(signal.SIGTERM, lambda *_: self._service_end("SIGTERM"))
            place = (f"127.0.0.1:{server.getsockname()[1]} ({address_path()})" if WINDOWS
                     else str(self.path))
            log.info("Service listening on %s, ends after %g s without a job", place, self.idle)
            self._state_report()

            threading.Thread(target=self._speaker, daemon=True).start()
            self._take_from_predecessor()
            threading.Thread(target=self._supervise, name="supervision", daemon=True).start()
            while not self.end.is_set():
                try:
                    conn, _ = server.accept()
                except TimeoutError:
                    if self._idle_over():
                        self._service_end(f"idle, {self.idle:g} s without a job")
                    elif self._core_replaced():
                        self._service_end(f"core replaced from {self.version} to "
                                          f"{core_version() or '?'}, the next job starts the new one")
                    continue
                threading.Thread(target=self._connection, args=(conn,), daemon=True).start()
        except BaseException as e:  # only for the reason, also with KeyboardInterrupt
            self._service_end(f"error, {type(e).__name__}: {e}")
            raise
        finally:
            # Before the cleaning up, which can hang on the audio output
            self._service_end_report(self.end_reason or "not stated")
            if server is not None:
                server.close()
            if WINDOWS:
                address_path().unlink(missing_ok=True)
            else:
                self.path.unlink(missing_ok=True)
            self.state_file().unlink(missing_ok=True)
            player_free = self.player is None or _limited(self.player.flush, QUIT_PLAYER)
            if self.model is not None and hasattr(self.model, "release"):
                # Windows: ends the decoder process and frees the graphics card
                self.model.release()
            if self._sound_load and not self._sound_done.wait(QUIT_PLAYER):
                player_free = False
            if not player_free:
                # sys.exit would call Pa_Terminate via sounddevice and hang there likewise. The
                # lock falls only with the process
                log.error("Audio output does not respond after %g s, the service ends without it",
                          QUIT_PLAYER)
                self.exit_now(0)
            # Only after removing the socket: as long as the lock holds, no second service
            # starts that would still find the socket
            self._lock.close()
        return 0

    def _server_open(self) -> socket.socket:
        """Listening Unix socket under self.path, only for the owner. On Windows TCP on
        127.0.0.1 at a free port, bound exclusively; the address file with port and token only
        once it listens."""
        if WINDOWS:
            server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                # Otherwise another process could bind the same port as well. The option
                # exists only on Windows; the tests run this path on Mac and Linux too
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    server.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                server.bind(("127.0.0.1", 0))
                server.listen(8)
                _address_write({"port": server.getsockname()[1], "token": self.token,
                                "pid": os.getpid()})
            except OSError:
                server.close()
                raise
            return server
        self.path.unlink(missing_ok=True)
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        old = os.umask(0o077)
        try:
            server.bind(str(self.path))
            server.listen(8)
        except OSError:
            server.close()
            raise
        finally:
            os.umask(old)
        return server

    def state_file(self) -> Path:
        """File next to the socket with the state as a JSON line, for the Mac app: it watches
        the directory and shows the state at the symbol, without asking the service in a loop."""
        return self.path.with_suffix(".state")

    def _state_report(self) -> None:
        """Write the state into the file, atomically via an intermediate file; without
        consequences if that fails (the status via the socket stays the source)."""
        # Under a lock: the speaker and the watch of the microphone write the same intermediate
        # file
        with self._state_lock:
            state = "speaking" if self.speaking and self.state == "ready" else self.state
            content = {"state": state, "pid": os.getpid(), "version": self.version,
                       "core": str(SCRIPT)}
            if MICROPHONE in self.pause_reasons:
                content["microphone_busy"] = list(self.microphone_busy)
            if (hand := self._hand_times()) is not None:
                content["pause"] = hand
            hanging = self._standstill()
            if self._headphones_status()["present"] is False and self._headphones_only():
                content["headphones_missing"] = True
            content["core_audio"] = core_audio = self._core_audio_status()
            if hanging is not None or core_audio["hung"] or self._output_failing():
                since = (_ms_epoch() - hanging["since_s"] * 1000 if hanging is not None
                         else core_audio["since_ms"] or self.output_since_ms)
                content["output_failing"] = {"since_ms": since,
                                             "failures_in_row": self.output_failures}
            target = self.state_file()
            new = target.with_name(f".{target.name}.{os.getpid()}")
            try:
                new.write_text(json.dumps(content, ensure_ascii=False) + "\n", encoding="utf-8")
                os.replace(new, target)
            except OSError as e:
                log.warning("State file not written: %s", e)
                new.unlink(missing_ok=True)

    def _idle_over(self) -> bool:
        # If coreaudiod hangs, the service stays: a new one would not get to the sound, and with
        # the end the message would disappear. In the pause by hand too, else its end would lift it
        return (not self.speaking and self.jobs.empty() and not self.core_audio.hung
                and HAND not in self.pause_reasons
                and time.monotonic() - self.active > self.idle)

    def _core_replaced(self) -> bool:
        """Only with VERSION (bundle of the app): if an update replaced the bundle, a delayed
        import would otherwise load modules of the new state into the old process. A clone has
        no VERSION; there it stays with --quit after git pull. Only CORE_REST seconds after the
        last job: between taking a job out of the queue and speaking = True the queue is
        empty without the service being free."""
        return (bool(self.version) and not self.speaking and self.jobs.empty()
                and HAND not in self.pause_reasons
                and time.monotonic() - self.active > CORE_REST
                and core_version() != self.version)

    def _connection(self, conn: socket.socket) -> None:
        with conn:
            conn.settimeout(10)
            try:
                request = json.loads(_read_line(conn))
                if WINDOWS and not self._token_matches(request):
                    reply = {"ok": False, "error": "Token missing or does not match"}
                else:
                    reply = self._handle(request, conn)
                if reply is None:  # --deliver: header line and audio are already sent
                    return
            except (ValueError, OSError) as e:
                reply = {"ok": False, "error": f"Invalid request: {e}"}
            except Exception as e:  # the caller should get a reply, not an empty {}
                log.exception("Request failed")
                reply = {"ok": False, "error": f"Internal error: {e}"}
            try:
                conn.sendall((json.dumps(reply, ensure_ascii=False) + "\n").encode())
            except OSError:
                pass

    def _token_matches(self, request) -> bool:
        """Windows: on 127.0.0.1 every process of every user can connect; the token from the
        address file (readable only in the profile of the user) shows it as authorized."""
        token = request.get("token") if isinstance(request, dict) else None
        return isinstance(token, str) and hmac.compare_digest(token.encode(), self.token.encode())

    def _handle(self, request: dict, conn: socket.socket | None = None,
                from_predecessor: bool = False) -> dict | None:
        """from_predecessor: the job comes from the handover of a hanging service. A selected text
        then only queues instead of making room once more."""
        if not isinstance(request, dict):
            return {"ok": False, "error": "Request must be a JSON object"}
        cmd = request.get("cmd")
        if cmd == "status":
            return {"ok": True, "state": self.state, "error": self.error,
                    "load_time_s": round(self.load_time, 1), "speaking": self.speaking,
                    "queue": self.jobs.qsize(), "last_job": self.last,
                    "version": self.version, "core": str(SCRIPT), "breath": self.breath,
                    "microphone": self._microphone_status(), "project": self._speaking_project(),
                    "headphones": self._headphones_status(),
                    "let_finish": _let_finish(), "pause": self._hand_status(),
                    "output": self._output_status(), "standstill": self._standstill(),
                    "core_audio": self._core_audio_status(), "recovered": self.recovered}
        if cmd == "stop":
            try:
                source = _field(request, "source", str, "")
                else_current = _field(request, "else_current", bool, False)
                only_selected = _field(request, "selected", bool, False)
            except TypeError as e:
                return {"ok": False, "error": str(e)}
            if only_selected:
                return {"ok": True, "selected": "ended" if self._selected_stop() else "none"}
            hit = self._stop(source, else_current)
            if not source:
                # Only afterwards: both take the player lock. Everything is dropped already, the
                # pause would otherwise hold the next answer once the sound is on again
                self._pause_end("everything stopped", HAND)
            return {"ok": True, "hit": hit}
        if cmd == "pause":
            return self._hand_switch(request.get("action"))
        if cmd == "quit":
            if request.get("error_only") is True and self.state != "error":
                return {"ok": False, "error": "The service has no load error"}
            # Limited: if the audio output hangs, the player lock cannot be had
            _limited(self._stop, QUIT_STOP)
            who = standstill.sender(standstill.peer_pid(conn) if conn else None)
            self._service_end(("quit after load error, from " if request.get("error_only")
                               else "quit, from ") + who)
            return {"ok": True}
        if cmd != "speak":
            return {"ok": False, "error": f"Unknown command: {cmd}"}
        if self.state == "error":
            return {"ok": False, "error": self.error}
        # Types first: str() made the spoken text "None" out of null, bool() a True out of
        # "false", and float() on a huge number raised OverflowError
        try:
            text = _field(request, "text", str, "").strip()
            voice = _field(request, "voice", str, "") or qwen.DEFAULT_VOICE
            tempo = _field(request, "tempo", float, DEFAULT_TEMPO)
            louder = _field(request, "louder", float, 0.0)
            source = _field(request, "source", str, "")
            announce = _field(request, "announce", str, "").strip()
            keep_breath = _field(request, "keep_breath", bool, False)
            wait = _field(request, "wait", bool, False)
            deliver = _field(request, "deliver", bool, False)
            priority = _field(request, "priority", bool, False)
            project = _field(request, "project", str, "").strip()
            origin = _field(request, "origin", str, "").strip()
            # Empty or not in the text: the job runs as without, it is not rejected
            fixed = _field(request, "fixed", str, "").strip()
            supersede = _field(request, "supersede", int, 0)
            interim = _field(request, "interim", int, 0)
            result_file = _field(request, "result_file", str, "")
            result_id = _field(request, "result_id", str, "")
            id_file = _field(request, "id_file", str, "")
            success_only = _field(request, "success_only", bool, False)
            result_from = _field(request, "result_from", int, 0)
            subagent = _field(request, "subagent", bool, False)
            selected = _field(request, "selected", bool, False)
        except (TypeError, ValueError) as e:
            return {"ok": False, "error": str(e)}
        if supersede < 0 or interim < 0 or result_from < 0:
            return {"ok": False, "error": "supersede, interim and result_from must not be "
                                          "negative"}
        if deliver and (wait or conn is None):
            return {"ok": False, "error": "deliver does not work together with wait"}
        if selected and (deliver or priority or interim):
            return {"ok": False, "error": "selected does not work together with deliver, priority "
                                          "and interim"}
        if WINDOWS and not deliver:
            return {"ok": False, "error": "On Windows the service does not play itself; "
                                          "jobs only with deliver or --file"}
        if not text:
            return {"ok": False, "error": "No text"}
        if voice not in voices():
            return {"ok": False, "error": f"Unknown voice: {voice}"}
        if not 0.5 <= tempo <= 2.0:
            return {"ok": False, "error": "Tempo must be between 0.5 and 2.0"}
        if not 0.0 <= louder <= MAX_LOUDER:
            return {"ok": False, "error": f"Louder must be between 0 and {MAX_LOUDER:g} dB"}
        # Only a job counts as activity. Status and stop do not: the hook for Claude Code
        # also stops in sessions without conversation mode, with SPEAK_INTERRUPT=1 on every
        # input, and would otherwise keep the service and its model alive without limit
        self.active = time.monotonic()
        # Priority only for what the service plays itself: a delivered job sounds on another
        # device, there the locks of the hook script order the sequence
        job = Job(text=text, voice=voice, tempo=tempo, keep_breath=keep_breath,
                  round=self.round, louder=louder, source=source, announce=announce,
                  target=conn if deliver else None, priority=priority and not deliver,
                  project=project, origin=origin, fixed_text=fixed,
                  supersede_ms=supersede if source else 0,
                  interim_ms=interim if source and not deliver else 0,
                  level_match=bool(interim and source), subagent=subagent,
                  watched=bool(result_file and (result_id or id_file)
                               and not deliver),
                  request=request, selected=selected,
                  mute_state=_mute_state() if selected else None)
        if selected:
            return self._selected_accept(job, wait, from_predecessor)
        self._accepted[id(job)] = job
        self._received_report(job, request)
        if job.supersede_ms or job.interim_ms:
            # Before queueing: the new job thus does not stand among the hit ones
            self._supersede(job)
        if deliver:
            return self._deliver(job, conn)
        self._enqueue(job)
        if job.watched:
            threading.Thread(target=self._result_await, name="result", daemon=True,
                             args=(job, ResultReader(result_file, result_id, result_from),
                                   success_only, id_file)).start()
        return self._acceptance(job, wait)

    def _acceptance(self, job: Job, wait: bool, **fields) -> dict:
        """Reply to a queued job, with wait only after its end."""
        if wait:
            while not job.done.wait(1.0):
                if self.end.is_set():
                    break
            return {"ok": True, "job": job.result, **fields}
        return {"ok": True, "queue": self.jobs.qsize(), **fields}

    def _enqueue(self, job: Job) -> None:
        self.jobs.put(job)
        self._empty_after_load_error()

    def _empty_after_load_error(self) -> None:
        if self.state == "error":
            # The loading failed since the check in _handle: the speaker has ended and may have
            # emptied the queue already, the job would stay in it forever
            self._stop()
            self._selected_room_end()
            self._selected_lock_release()

    # Selected text from another program (--selected)
    def _selected_open(self) -> Job | None:
        """The selected text that still waits or sounds."""
        job = self._selected
        if job is None or job.done.is_set() or job.over(self.round):
            return None
        return job

    def _selected_accept(self, job: Job, wait: bool, from_predecessor: bool) -> dict:
        """Selected text sounds at once: what is sounding ends, likewise an older selected text;
        questions and everything that has not sounded yet follow afterwards. The same text once
        more ends the reading. It is rejected where it would only wait silently: while the
        microphone is busy and without audio output. The way is a pause with a reason of its own
        (_pause_begin)."""
        with self._selected_change:
            old = self._selected_open()
            if not from_predecessor:
                if old is not None and old.request.get("text", "").strip() == job.text:
                    self._job_end(old)
                    log.info("Selected text chosen once more, reading ended")
                    return {"ok": True, "selected": "ended"}
                if self.without_sound:
                    return {"ok": False, "error": "The audio output does not respond, nothing "
                                                  "sounds here right now"}
                if names := self._microphone_busy_now():
                    return {"ok": False, "error": f"Microphone in use by {', '.join(names)}"}
            self._accepted[id(job)] = job
            self._received_report(job, job.request)
            self._selected = job
            if from_predecessor:
                self.jobs.put(job)
            else:
                self._pause_begin([], SELECTED, job, old)
        self._empty_after_load_error()
        return self._acceptance(job, wait, selected="accepted",
                                loading=self.state == "loading")

    def _selected_stop(self) -> bool:
        """End only the selected text (--stop --selected); False if there is none."""
        with self._selected_change:
            job = self._selected_open()
            if job is None:
                return False
            self._job_end(job)
            return True

    def _selected_room_end(self) -> None:
        """In the speaker as soon as it is free: the selected text is next. A pause by hand that
        began before the click ends with it; a later one applies to it too."""
        if SELECTED not in self.pause_reasons:
            return
        if HAND in self.pause_reasons and self.hand_since <= self._selected_since:
            self._pause_end("selected text", HAND)
        self._pause_end("the text is next", SELECTED)

    def _selected_lock_release(self) -> None:
        """In the speaker as soon as the selected text holds the device lock itself or no longer
        waits. Not if the next one is getting room meanwhile."""
        if SELECTED in self.device_lock.holders:
            with self._pause_change:
                if SELECTED not in self.pause_reasons:
                    self.device_lock.release(SELECTED)

    def _microphone_busy_now(self) -> list[str]:
        """Programs that are recording right now, for accepting selected text; empty without the
        switch. Asks itself, in a thread of its own with a deadline: the watch rests after
        MICROPHONE_AWAKE and is missing while the model loads, and its pause runs on for
        MICROPHONE_RUN_ON. If the microphone is free already, the text only waits for that end.
        Without an answer applies what the watch knew last."""
        known = list(self.microphone_busy) if MICROPHONE in self.pause_reasons else []
        if self.platform != "darwin" or not self._microphone_on():
            return []
        if self.core_audio.open():
            return known
        answer: list[list[str]] = []

        def ask() -> None:
            try:
                query = self._microphone_load()
                if query is None or (running := query.device_running()) is None:
                    return
                found = (query.processes(self._microphone_ignore(), os.getpid())
                         if running else [])
                if found is not None:
                    answer.append([query.display_name(p) for p in found])
            # Broad as in _microphone_watch: without an answer the service speaks, as there
            except Exception:
                log.exception("Query of the microphone failed")

        if not _limited(ask, MICROPHONE_AHEAD):
            log.warning("Microphone does not answer, selected text without a query")
            return known
        return answer[0] if answer else known

    def _deliver(self, job: Job, conn: socket.socket) -> None:
        """Send the header line, queue the job and keep the connection open until the
        speaker has sent the audio. Then _connection closes it, and the caller sees from the
        end of file that nothing more comes."""
        header = {"ok": True, "format": "s16le", "rate": qwen.SAMPLE_RATE, "channels": 1}
        final = job.request.get("final") is True
        if final:
            header["final"] = True  # an older service does not know the field
        try:
            conn.sendall((json.dumps(header) + "\n").encode())
        except OSError:
            self._end(job, "error")
            return None
        # A chunk of audio can take longer than the 10 s for requests, and sendall
        # waits as long as the caller does not read
        conn.settimeout(DELIVER_TIMEOUT)
        self._enqueue(job)
        while not job.done.wait(1.0):
            if self.end.is_set():
                break
        if final and job.done.is_set() and not job.result.get("aborted"):
            try:
                conn.sendall(FINAL)
            except OSError:
                pass  # the caller is gone
        return None

    # Timing points of the chain: per job one line at receipt and exactly one at the end, also
    # without an ID, so that the evaluation sees who waited behind whom; without an end line it
    # counts as open
    def _received_report(self, job: Job, request: dict) -> None:
        job.nr = next(self._nr)
        job.chain, job.chain_call_ms = _chain_read(request)
        values = {"nr": job.nr, "source_k": _source_ident(job.source),
                  "delivered": job.target is not None, "priority": job.priority,
                  "ahead": self.jobs.qsize(), "in_progress": self.in_progress is not None,
                  "cold": self.state == "loading", "received_ms": job.received_ms,
                  "mono_ms": round(job.received * 1000)}
        if job.supersede_ms:
            values["supersede"] = True
        if job.interim_ms:
            values["interim"] = True
        if job.subagent:
            values["subagent"] = True
        if job.watched:
            values["watched"] = True
        if job.selected:
            values["selected"] = True
        if job.chain:
            values["chain"] = job.chain
            values["client_ms"] = job.received_ms - job.chain_call_ms
            send_ms = request.get("chain_send_ms")
            if isinstance(send_ms, int) and not isinstance(send_ms, bool):
                values["send_ms"] = job.received_ms - send_ms
            values["service_started"] = request.get("chain_service_started") is True
        log.info("Received: %s", json.dumps(values))

    def _end(self, job: Job, reason: str, values: dict | None = None) -> None:
        """End line Job with reason (done, aborted, paused, silent, stopped, superseded, expired,
        error, handed_over), at most once per job; values come first (a finished job has its
        times as before). A superseded job reports superseded instead of aborted or stopped; if
        it still played to the end, it stays done. If the result of its call ended it, settled
        stands there too, and result_ms says when it was found."""
        if job.end_reported:
            return
        job.end_reported = True
        self._accepted.pop(id(job), None)
        if (job.superseded or job.settled) and reason in ("aborted", "stopped"):
            reason = "superseded"
        if job.settled:
            job.times.setdefault("result", job.settled[0])
        job.times.setdefault("end", time.monotonic())
        line = dict(values or {})
        line.update({"nr": job.nr, "reason": reason, "received_ms": job.received_ms})
        if job.settled and reason == "superseded":
            line["settled"] = True
        if job.chain:
            line["chain"] = job.chain
        if job.continuation:
            line["continuation"] = True
        for name, moment in job.times.items():
            line[f"{name}_ms"] = round((moment - job.received) * 1000)
        line.update(job.measurement)
        log.info("Job: %s", json.dumps(line, ensure_ascii=False))

    def _player_measurement_reset(self) -> None:
        player = self.player
        if player is not None and hasattr(player, "start_info"):
            player.start_reason = None
            player.start_info = None
            player.first_block = None
            player.starts = 0
            player.empty_since = None
            player.gaps = 0.0
            # One restart of PortAudio per job (Player._open)
            player.restart_tried = False
            player.open_error = None

    def _start_reason(self, reason: str) -> None:
        """Reason for the next start_stream that the service triggers itself."""
        if hasattr(self.player, "start_info"):
            self.player.start_reason = reason

    def _player_measurement(self, job: Job) -> None:
        """After stop_stream: start and first block of the player into the measurement of the
        job. The first sound is the time at the DAC of the first block plus the silence at the
        start of the first chunk; if the clock of PortAudio is not shown to be that of
        time.monotonic, the time of the callback (sound_source)."""
        player = self.player
        info = getattr(player, "start_info", None)
        if not isinstance(info, dict) or "enqueued" not in job.times:
            return
        m = job.measurement
        if "time" in info:
            job.times["start"] = info["time"]
        for name in ("reason", "buffer_ms", "needed_ms", "factor", "latency_ms", "output"):
            if name in info:
                m["start_reason" if name == "reason" else name] = info[name]
        m["starts"] = getattr(player, "starts", 0)
        gaps = getattr(player, "gaps", 0.0)
        if isinstance(gaps, float) and gaps > 0:
            m["gaps_ms"] = round(gaps * 1000)
        block = getattr(player, "first_block", None)
        if not block:
            return
        dac, now, mono = block
        job.times["callback"] = mono
        if (isinstance(dac, float) and isinstance(now, float) and dac > 0
                and abs(now - mono) < DAC_CLOCK_TOLERANCE):
            base, m["sound_source"] = dac, "dac"
            m["dac_ms"] = round((dac - now) * 1000)
        else:
            base, m["sound_source"] = mono, "callback"
        silence = m.get("silence_ms")
        if silence is not None:
            job.times["sound"] = base + silence / 1000

    def _stop(self, source: str = "", else_current: bool = False) -> str:
        """Abort the output. With source only the jobs of this caller, otherwise all:
        if several sessions run side by side, a stop in one should not cut off the answer of
        the other. If a stop with source finds nothing and else_current is set, it hits the
        job of another source that the service is playing itself right now (not a delivered
        one), without the queue: a stop word arrives in the window with the focus, but maybe
        another session spoke. Returns what was hit: "own", "current", "none" or, without
        source, "all"."""
        # Everything under the player lock: the speaker queues audio only under it and checks
        # then whether its job is over. Without it the speaker could start the next job
        # between marking and flush, and the flush hit that job's audio
        # The time already before it: if the audio output hangs, this stop does not get the lock,
        # and the successor would otherwise speak what the user has stopped (_open_jobs)
        if source:
            self._stopped[source] = time.monotonic()
        else:
            self._stop_all = time.monotonic()
        dropped: list[Job] = []
        try:
            return self._stop_locked(source, else_current, dropped)
        finally:
            # The mute switch empties the queue with a stop for all. Whoever flips it wants quiet,
            # not to delete: what was waiting counts as missed. Without the lock, it writes files
            if dropped and _muted():
                for job in dropped:
                    _silent_note(job, SILENT_MUTE)

    def _stop_locked(self, source: str, else_current: bool, dropped: list[Job]) -> str:
        """The part of _stop under the player lock; dropped gets what a stop for all takes from
        the queue."""
        with self._player_lock:
            if source:
                # The time first: a job the speaker has already taken from the queue but not
                # yet set as current would otherwise be found by neither of the two checks
                # below; _take compares with this time
                self._stopped[source] = time.monotonic()
                queued_found = False
                with self.jobs.mutex:
                    for queued in self.jobs.queue:
                        if queued.source == source:
                            queued.abort.set()
                            queued_found = True
                current = self.current
                paused = self._paused
                selected = self._selected_open()
                if current is not None and current.source == source:
                    hit = "own"
                elif (selected is not None and else_current and not queued_found
                      and (SELECTED in self.pause_reasons or current is None
                           or current.target is not None)):
                    # It is next, nothing can be heard yet: it is the one that is meant. If the
                    # stop hit what still computes before it, it would speak afterwards anyway
                    current = selected
                    hit = "current"
                elif (current is not None and current.target is None and not current.waiting
                      and else_current and not queued_found):
                    # Only what the service plays itself: a delivered job is often the next
                    # answer, still waiting for the lock of the player on the device; what
                    # plays there the caller stops at the lock. The same holds for an own job
                    # that waits for the lock here
                    hit = "current"
                elif (self.pause and else_current and not queued_found and paused is not None
                      and not paused.over(self.round)):
                    # In the pause while the microphone is busy nothing sounds; meant is the
                    # answer the pause stopped. The speaker clears it away in the pause
                    current = paused
                    hit = "current"
                else:
                    return "own" if queued_found else "none"
                current.abort.set()
            else:
                self.round += 1
                while True:
                    try:
                        queued = self.jobs.get_nowait()
                    except queue.Empty:
                        break
                    if queued.continuation:
                        # It shares the result with the original, which did not say aborted
                        # yet; --wait would otherwise report a finished answer
                        queued.result["aborted"] = True
                    # After a load error this stop empties the queue; with the reason, otherwise
                    # --wait would take the job for stopped
                    if self.state == "error":
                        queued.result["error"] = self.error
                    self._end(queued, "error" if self.state == "error" else "stopped")
                    queued.done.set()
                    dropped.append(queued)
                current = self.current
                if current is not None:
                    # On Windows this aborts the generation already in the middle of a sentence
                    current.abort.set()
                hit = "all"
            if current is not None and current.target is not None:
                # With --deliver the speaker may hang in sendall if the caller no longer
                # reads (network gone). It would see the flag only after DELIVER_TIMEOUT;
                # shutdown makes sendall fail at once
                try:
                    current.target.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            if self.player is not None:
                self.player.flush()
            return hit

    def _supersede(self, new: Job) -> None:
        """End the priority jobs of the source of new that are older (created_ms): a question or
        approval is done when the same session moves on. First the boundary that _take checks;
        then under the player lock, like the stop per source, the queued ones, the fetched one
        and the one that is playing right now. Only then flush empties the buffer, else another
        answer would sound there. A delivered job never has priority and stays; a continuation
        shares abort with its original.
        Older interim sentences of the source end likewise, but only as long as they are not
        sounding: the short sentence would otherwise end in the middle of a word. If new is an
        interim sentence itself, it hits only older interim sentences; an open question stays.
        The approval of a subagent (subagent) stays if new comes from the main thread: the
        subagent may still be waiting."""
        source, moment = new.source, new.created_ms
        only_interim = not new.supersede_ms
        if not only_interim:
            for limit in (self._superseded, *([self._superseded_subagent] if new.subagent else [])):
                limit[source] = max(moment, limit.get(source, 0))
        hit = 0
        with self._player_lock:
            with self.jobs.mutex:
                candidates = list(self.jobs.queue)
            current = self.current
            for job in {id(j): j for j in (*candidates, self.in_progress, current)
                        if j is not None}.values():
                if (job is new or job.source != source
                        or job.created_ms >= moment or job.over(self.round)):
                    continue
                if job.interim_ms:
                    if "enqueued" in job.times:
                        continue  # sounding already; set under the player lock
                elif (only_interim or not job.priority
                        or (job.subagent and not new.subagent)):
                    continue
                job.superseded = True
                job.abort.set()
                hit += 1
                if job is current and job.target is None and self.player is not None:
                    self.player.flush()
        if hit:
            log.info("%d job(s) of the same source superseded", hit)

    def _result_await(self, job: Job, reader: ResultReader,
                      success_only: bool, id_file: str = "") -> None:
        """A thread of its own per job with --until-result: ends it as soon as the result of its
        call stands in the transcript. Without an ID it first waits for the one from id_file
        (--id-from). Ends with the job; also with the service and after a load
        error, because then nobody sets done any more. Only the result found makes the job
        silent: if the file is not readable, it plays to the end, likewise with success_only
        after an error."""
        while not self.end.is_set() and self.state != "error":
            if not reader.ident:
                reader.ident = _id_read(id_file)
            try:
                found = reader.read() if reader.ident else ""
            except (OSError, ValueError) as e:
                log.error("Transcript not readable (%s), job %d plays to the end",
                          type(e).__name__, job.nr)
                return
            if found:
                if found == "success" or not success_only:
                    self._settle(job)
                return
            if job.done.wait(RESULT_TICK):
                return

    def _settle(self, job: Job) -> None:
        """End exactly this job, whether it waits, is fetched or sounds. Under the player lock
        like _supersede. flush only if it plays itself or its continuation; that is another
        object, therefore the comparison via the shared abort."""
        with self._player_lock:
            if job.done.is_set() or job.over(self.round):
                return
            job.settled.append(time.monotonic())
            self._abort_locked(job)

    def _abort_locked(self, job: Job) -> None:
        """Under _player_lock: end job or its continuation, including the audio in the buffer."""
        job.abort.set()
        current = self.current
        if (current is not None and current.abort is job.abort
                and self.player is not None):
            self.player.flush()

    def _job_end(self, job: Job) -> None:
        with self._player_lock:
            self._abort_locked(job)

    def _interim_expired(self, job: Job) -> bool:
        """Whether an interim sentence is too old to sound any more (INTERIM_MAX)."""
        return (job.interim_ms > 0
                and _ms_epoch() - job.created_ms > INTERIM_MAX * 1000)

    def _speaking_project(self) -> str:
        """Project of the job the service is speaking or delivering right now, as the
        announcement names it; for the status line of the app. From the mark of a finished
        answer or the field origin, else from the announcement; empty if nothing speaks or the
        job names none."""
        job = self.current
        if job is None or not self.speaking:
            return ""
        if job.project or job.origin:
            return _project_display(job.project or job.origin)
        hit = ANNOUNCE_PROJECT.fullmatch(job.announce.strip())
        return hit.group(1) if hit else ""

    @staticmethod
    def _will_be_silent(job: Job) -> str:
        """Why the job would stay silent now: "muted" (finished answer of a muted project),
        "solo" (project not in the solo), else empty."""
        if job.project and _project_muted(job.project):
            return "muted"
        if _solo_silences(job.origin or job.project):
            return "solo"
        return ""

    def _project_silent(self, job: Job) -> bool:
        """Job with the mark of a finished answer whose project has become muted meanwhile, or
        with a project that is not in the solo: it ends silently before it begins; a
        continuation too. True if it is dropped. What is sounding already plays to the end."""
        reason = self._will_be_silent(job)
        if not reason:
            return False
        if reason == "solo":
            log.info("Project %s is not in the solo, job dropped",
                     job.origin or job.project)
        else:
            log.info("Project %s is muted, job dropped", job.project)
        self._end(job, "silent")
        # In place: a continuation shares the result with the original
        job.result["aborted"] = True
        job.done.set()
        return True

    def _take(self, job: Job) -> bool:
        """Set a job from the queue as current; False if it is already stopped."""
        # Set first, then check: a stop for this source then sees the job as current, or
        # its time is already in _stopped
        self.current = job
        if job.source and job.received <= self._stopped.get(job.source, -1.0):
            job.abort.set()
        limit = self._superseded_subagent if job.subagent else self._superseded
        if ((job.priority or job.interim_ms) and job.source
                and job.created_ms < limit.get(job.source, 0)):
            # A younger job of the same source has superseded it already
            job.superseded = True
            job.abort.set()
        expired = not job.over(self.round) and self._interim_expired(job)
        if expired:
            job.abort.set()
        if job.over(self.round):
            self.current = None
            if job.continuation:
                # It shares the result with the original, which did not say aborted yet
                job.result["aborted"] = True
                log.info("Continuation dropped (stopped)")
            self._end(job, "expired" if expired else "stopped")
            job.done.set()
            return False
        return True

    # Speaking
    def _speaker(self) -> None:
        start = time.monotonic()
        try:
            # Heavy imports only here: the socket is already up, and the caller does not
            # have to wait for loading. On Windows the service does not play itself
            if not WINDOWS:
                # The package here, so that not two threads import it at the same time
                import mlx_audio.tts  # noqa: F401
                self._sound_import()

            model = self.model = qwen.load_tts_model()
        except Exception as e:  # every loading error should reach the caller
            self.state, self.error = "error", f"Model cannot be loaded: {e}"
            # breath.py loads only after the model; whether it is there the service does not
            # know here
            self.breath = "unchecked"
            log.error("%s", self.error)
            self._state_report()
            self._empty_after_load_error()
            return
        self.attenuate = self._breath_load()
        self.breath_ident = getattr(sys.modules.get("breath"), "MODEL_REVISION", "")
        self.breath_gains = (getattr(sys.modules.get("breath"), "gains", None)
                             if self.attenuate is not None else None)
        self.stream_on = stream_possible()
        self.check_voice = not WINDOWS and hasattr(model, "extract_speaker_embedding")
        self.after_load = True
        if not WINDOWS:
            self._sound_await()
            self.without_sound = not self._player_build()
        self.load_time = time.monotonic() - start
        self.state = "ready"
        self._state_report()
        log.info("Model loaded in %.1f s, streaming %s%s", self.load_time,
                 "on" if self.stream_on else "off",
                 ", still without audio output, only deliveries" if self.without_sound else "")

        # Per voice (ref_audio, ref_text, additional references from qwen.load_manners)
        refs: dict[str, tuple] = {}
        while not self.end.is_set():
            if self._microphone_holds():
                continue
            if self.without_sound and self._player_build():
                self.without_sound = False
                self._state_report()
                log.info("Audio output loaded, local jobs run")
            try:
                if self.without_sound:
                    self._without_sound_clean_up()
                    job = self.jobs.delivery(timeout=WITHOUT_SOUND_ROUND)
                else:
                    job = self.jobs.get(timeout=1.0)
            except queue.Empty:
                self._selected_lock_release()  # stopped before its turn came
                # Now, so that the next job does not wait for it
                self._output_follow()
                continue
            if not job.selected:
                self._selected_lock_release()
            # Timing points: fetched at the first fetching, microphone after the putting back
            # that lets it through (back counts the rounds before), takeover after that
            job.times.setdefault("fetched", time.monotonic())
            self._progress = time.monotonic()
            self.in_progress = job
            # A muted project before putting back: otherwise it would wait out the pause while
            # the microphone is busy and then expire
            if self._project_silent(job):
                self.in_progress = None
                continue
            if self._put_back(job):
                job.measurement["back"] = job.measurement.get("back", 0) + 1
                self.in_progress = None
                continue
            job.times["microphone"] = time.monotonic()
            if job.target is None and self._headphones_silent(job):
                self.in_progress = None
                continue
            if not self._take(job):
                self.in_progress = None
                continue
            job.times["takeover"] = time.monotonic()
            self.speaking = True
            self._state_report()
            try:
                if job.voice not in refs:
                    refs[job.voice] = (*qwen.load_reference(model, job.voice),
                                       qwen.load_manners(model, job.voice))
                    if refs[job.voice][2]:
                        log.info("Voice %s with manners: %s", job.voice,
                                 ", ".join(refs[job.voice][2]))
                ref_audio, ref_text, manners = refs[job.voice]
                if job.serious is None and qwen.SERIOUS in manners and not job.level_match:
                    job.serious = set()
                job.begin = time.monotonic()
                job.times["begin"] = job.begin
                if job.fixed_text and job.plan is None:
                    job.plan = self._plan_with_stock(job)
                # A bracket in selected text does not mean a vocal sound of the voice
                if (job.plan is None and not job.selected
                        and vocals.VOCAL.search(job.text)):
                    job.plan = self._with_vocals(job, job.text)
                    if not job.plan and job.target is not None:
                        # Only a vocal sound the voice does not have: a breath of silence, because
                        # a player without input ends with an error
                        job.plan = [("", True, np.zeros(qwen.SAMPLE_RATE // 10, np.float32))]
                        job.announce = ""
                if job.plan is not None:
                    job.plan = plan_with_announcement(job, self.last_source,
                                                      self._stock_for(job))
                else:
                    job.text = text_with_announcement(job, self.last_source)
                job.times["plan"] = time.monotonic()
                with qwen.without_wording(job.selected):
                    self._speak(model, job, ref_audio, ref_text,
                                None if job.keep_breath else self.attenuate, manners)
                if job.result.get("audio_s"):
                    self.last_source = job.source
            except NoHeadphones as e:
                # They disappeared between the check and the opening or in the middle of the answer
                self._without_headphones_end(job, str(e))
                if self.player.stream is not None:
                    self._broken_off_clean_up()
                with self._player_lock:
                    self.player.flush()
            except Exception as e:
                # Without this the speaker thread ended, say when there is no output device,
                # and the service would keep accepting jobs without ever speaking
                log.exception("Job failed")
                if e is getattr(self.player, "open_error", None):
                    self._output_failed(e)
                self._end(job, "error")
                # In place: a continuation shares the result with the original
                job.result.clear()
                job.result.update({"aborted": True, "error": str(e)})
                if self._compute_path_dead():
                    break
                with self._player_lock:
                    try:
                        if self.player is not None:
                            self.player.flush()
                    except Exception:
                        log.exception("Player not reset")
            finally:
                self.current = None
                self.in_progress = None
                self._enqueued = None
                self.speaking = False
                self.active = time.monotonic()
                if not job.paused:
                    # Paused: the continuation shares the event and sets it at the end
                    job.done.set()
                self._state_report()

    # Loading the audio output, separately from the model
    def _sound_import(self) -> None:
        """Import AudioPlayer in a thread of its own. It pulls in sounddevice, and that import
        calls Pa_Initialize: if coreaudiod hangs, it does not return. Model and breath do not need
        it. Result and end stand in fields of their own, not in sys.modules, because a half-loaded
        module stands there too."""
        self._sound_error = ""
        self._sound_done.clear()
        self._sound_load = time.monotonic()

        def load() -> None:
            try:
                # Before the import, which starts PortAudio: if the device changes in between, the
                # service follows once too often instead of once too seldom
                self._output_open = self._output_read()
                from mlx_audio.tts.audio_player import AudioPlayer
                choose_output()
                self._sound_class = AudioPlayer
            # Broad: without PortAudio (OSError), without the package or with an error from
            # PortAudio the reason should reach the local jobs, the thread otherwise ends silently
            except Exception as e:
                self._sound_error = f"Audio output not loadable: {e}"
                self._sound_error_time = time.monotonic()
                if self.output_since_ms is None:
                    self.output_since_ms = _ms_epoch()
                log.error("%s; deliveries to other devices go on", self._sound_error)
            finally:
                self._sound_load = 0.0
                self._sound_done.set()

        threading.Thread(target=load, name="sound", daemon=True).start()

    def _sound_await(self) -> None:
        """After the model wait for the import at most until SOUND_WAIT after its begin, so that
        the order stays at a normal start; a delivery does not need it."""
        deadline = self._sound_load + standstill.SOUND_WAIT
        while (not self._sound_done.wait(0.05) and time.monotonic() < deadline
               and not self.end.is_set() and not self.jobs.has_delivery()):
            pass

    def _player_build(self) -> bool:
        """Create the player together with its watches as soon as the import is done. Not yet as
        long as coreaudiod hangs or a probe is open: on 2026-12-24 (on Stimmwerk) the import came
        back without it responding again, and the first job would then hang in the player."""
        if not self._sound_done.is_set() or self._sound_class is None or self.core_audio.open():
            return False
        self.player = with_volume(self._sound_class)(sample_rate=qwen.SAMPLE_RATE)
        self.player.restart = self._portaudio_restart
        self.player.opened = self._output_opened
        self.player.check = self._output_check
        if not self.output_failures:
            self.output_since_ms = None
        if self.platform == "darwin" and self.core_audio.hung is None:
            self.core_audio.healthy()
        threading.Thread(target=self._volume_watch, daemon=True).start()
        if self.platform == "darwin":
            # Loads microphone.py in its own thread; the speaker never asks Core Audio itself
            if self._microphone_load() is not None:
                threading.Thread(target=self._microphone_watch, daemon=True).start()
            if self._headphones_load() is not None:
                threading.Thread(target=self._output_watch, name="output", daemon=True).start()
        else:
            self.microphone_state = "unknown"
        return True

    def _without_sound_clean_up(self) -> None:
        """Local jobs as long as the player is missing: end stopped ones, let those that are too
        old expire (_waiting_clean_up). If coreaudiod hangs, one with --wait ends at once with an
        error, otherwise the caller would wait for minutes. If the import failed, all that came
        before it end with the reason; a later job triggers a new attempt, as a new service does
        otherwise after a load error."""
        self._waiting_clean_up(local_only=True)
        with self.jobs.mutex:
            local = [a for a in self.jobs.queue if a.target is None]
        if self._sound_error and self._sound_done.is_set():
            gone = [a for a in local if a.received <= self._sound_error_time]
            reason = self._sound_error
            if len(gone) < len(local):
                self._sound_import()
        elif self.core_audio.hung:
            gone = [a for a in local if a.request.get("wait") is True]
            reason = "Core Audio does not respond, nothing plays here"
        else:
            return
        with self.jobs.mutex:
            # A stop for all may have fetched and ended them meanwhile
            gone = [a for a in gone if any(a is b for b in self.jobs.queue)]
            stays = [a for a in self.jobs.queue if not any(a is b for b in gone)]
            self.jobs.queue.clear()
            self.jobs.queue.extend(stays)
        for a in gone:
            a.result.update({"aborted": True, "error": reason})
            self._end(a, "error")
            a.done.set()

    def _core_audio_status(self) -> dict:
        """hung: true, false (has responded) or null (not checked or unknown)."""
        state = self.core_audio
        hung, since = state.hung, state.since
        return {"hung": hung,
                "since_ms": (_ms_epoch() - round((time.monotonic() - since) * 1000)
                             if hung else None)}

    def _core_audio_suspicion(self) -> float:
        """Since when something points to a hanging coreaudiod (monotonic), else 0: the import of
        the audio output takes longer than SOUND_WAIT, or it counts as failing."""
        now = time.monotonic()
        if (begin := self._sound_load) and now - begin >= standstill.SOUND_WAIT:
            return begin
        return now if self._output_failing() else 0.0

    # Audio output (OUTPUT_RESTART, OUTPUT_FAILING_AFTER)
    def _output_failing(self) -> bool:
        return bool(self._sound_error) or self.output_failures >= OUTPUT_FAILING_AFTER

    def _output_status(self) -> dict:
        return {"failing": self._output_failing(), "failures_in_row": self.output_failures,
                "since_ms": self.output_since_ms,
                "message": self._sound_error or self.output_message,
                "restarts": self.portaudio_restarts,
                "hung": self.portaudio_hung or self._standstill() is not None}

    # Supervision of a service that stands still (standstill.py)
    def _standstill(self, deadline: float = standstill.CALL_REPORT) -> dict | None:
        """Whether the service stands still: {"call", "since_s"}, else None. call names the call
        to the audio output that has not returned for deadline seconds (start, stop, abort),
        "restart" if that of PortAudio hung (it has already waited with PORTAUDIO_DEADLINE), or
        "job" if the running job has made no progress for PROGRESS_DEADLINE. An import of the
        audio output that hangs does not belong to it: the service works on, and a new one would
        hang likewise (_core_audio_suspicion). Takes no lock, because the hanging thread holds
        that of the player right now. A job that waits for the lock of the device or the end of
        the pause does not stand still; for a delivered one the caller decides how fast it goes
        (DELIVER_TIMEOUT)."""
        now = time.monotonic()
        if self.portaudio_hung:
            return {"call": "restart", "since_s": round(now - self._portaudio_since)}
        calls = getattr(self.player, "calls", None)
        if isinstance(calls, dict):
            for name, begin in list(calls.values()):
                if now - begin >= deadline:
                    return {"call": name, "since_s": round(now - begin)}
        job = self.in_progress
        # SELECTED alone does not count as a pause: it ends only once the speaker is free, and would
        # otherwise hide that it stands still
        if (job is None or job.target is not None or job.waiting
                or (self.pause and self.pause_reasons != {SELECTED})):
            return None
        block = getattr(self.player, "last_block", 0.0)
        last = max(self._progress, block if isinstance(block, float) else 0.0)
        if now - last >= standstill.PROGRESS_DEADLINE:
            return {"call": "job", "since_s": round(now - last)}
        return None

    def _supervise(self) -> None:
        """A thread of its own as long as the service runs: reports a standstill in the state file
        (symbol of the app) and restarts the service from CALL_DEADLINE on (_recover). On macOS it
        also asks whether coreaudiod responds as soon as something speaks against it, and only
        reports."""
        reported = False
        core_audio = self.core_audio.hung
        self._supervised = True
        while not self.end.wait(standstill.ROUND):
            state = self._standstill()
            hanging = state is not None
            if self.platform == "darwin":
                self.core_audio.round(self._core_audio_suspicion())
            if hanging != reported or self.core_audio.hung is not core_audio:
                reported, core_audio = hanging, self.core_audio.hung
                self._state_report()
            finding = self._standstill(standstill.CALL_DEADLINE) if hanging else None
            if finding is not None:
                self._recover(finding)

    def _open_jobs(self) -> list[dict]:
        """Requests of the jobs the successor should speak, in the order of their receipt: what
        waits, also before the queue for the player lock. Not among them are stopped and
        superseded ones and delivered ones, whose connection ends with this process. The running
        one only if no block of it was at the device yet, and only once: it could trigger the
        standstill itself. Muted projects, solo and old interim sentences the successor sorts out
        as usual; priority and superseding act there via the same fields."""
        with self.jobs.mutex:
            everything = {id(a): a for a in self.jobs.queue}
        everything.update({id(a): a for a in list(self._accepted.values())})
        running = self.in_progress
        if running is not None:
            everything[id(running)] = running
        open_ones = []
        for a in sorted(everything.values(), key=lambda a: a.received):
            if (not a.request or a.target is not None or a.end_reported or a.over(self.round)
                    or a.received <= self._stop_all
                    or (a.source and a.received <= self._stopped.get(a.source, -1.0))):
                continue
            request = {**a.request, "wait": False, "deliver": False}
            if a is running:
                if (getattr(self.player, "first_block", None) is not None
                        or request.get("repeated")):
                    continue
                request["repeated"] = True
            if a.continuation:
                request["text"] = a.text  # only the rest that has not sounded yet
            open_ones.append(request)
            self._end(a, "handed_over")
        if running is not None:
            self._end(running, "aborted")  # without effect if it is handed over
        return open_ones

    def _recover(self, finding: dict) -> None:
        """The service stands still: trace, waiting jobs to a successor, then the end without
        cleaning up. No other way is left (standstill.py). After RESTART_MAX restarts within
        RESTART_WINDOW no successor starts any more; the handover is then taken by the service
        that the next job starts."""
        log.error("Service stands still for %d s (%s), %d job(s) open; trace, then "
                  "restart", finding["since_s"], finding["call"], len(self._accepted))
        file = standstill.trace(LOG_DIR)
        # sample takes seconds: if the call came loose meanwhile, it goes on without a restart
        if self.end.is_set() or self._standstill(standstill.CALL_DEADLINE) is None:
            log.warning("The call returned after all, no restart")
            return
        now = time.time()
        earlier = [t for t in self._restarts if 0 <= now - t < standstill.RESTART_WINDOW]
        open_ones = self._open_jobs()
        # A pause by hand that the waiting selected text lifts does not go along
        hand = HAND in self.pause_reasons and not (SELECTED in self.pause_reasons
                                                   and self.hand_since <= self._selected_since)
        standstill.hand_over(self.path, {
            "jobs": open_ones, "last_source": self.last_source,
            "hand_rest_s": (max(0.0, HAND_MAX - (time.monotonic() - self.hand_since))
                            if hand else None),
            "restarts": [*earlier, now],
            "recovered": {"time_ms": _ms_epoch(), "call": finding["call"],
                          "trace": str(file) if file is not None else ""}})
        self.path.unlink(missing_ok=True)
        self.state_file().unlink(missing_ok=True)
        if len(earlier) >= standstill.RESTART_MAX:
            log.error("Already %d restarts in %g min, the next job starts the service",
                      len(earlier), standstill.RESTART_WINDOW / 60)
        else:
            try:
                with open(DEFAULT_LOG, "a", encoding="utf-8") as log_file:
                    _service_process(log_file, self.idle)
                log.warning("Successor started, %d job(s) handed over", len(open_ones))
            except OSError as e:
                log.error("Successor cannot be started: %s", e)
        self._service_end_report(f"standstill ({finding['call']})")
        self.exit_now(standstill.EXIT_RC)

    def _take_from_predecessor(self) -> None:
        """Accept again what a hanging predecessor left behind."""
        content = standstill.take_over(self.path)
        if not content:
            return
        self._restarts = [t for t in content.get("restarts") or [] if isinstance(t, float)]
        self.last_source = str(content.get("last_source") or "")
        recovered = content.get("recovered")
        self.recovered = recovered if isinstance(recovered, dict) else None
        jobs = content.get("jobs") or []
        log.info("Predecessor hung, %d job(s) taken over", len(jobs))
        rest = content.get("hand_rest_s")
        if isinstance(rest, (int, float)) and not isinstance(rest, bool):
            # Before the jobs, otherwise the first one would speak already
            self._pause_begin([], HAND)
            self.hand_since = time.monotonic() - (HAND_MAX - rest)
            self._state_report()
        for request in jobs:
            reply = self._handle(request, from_predecessor=True)
            if not (reply or {}).get("ok"):
                log.error("Job taken over was rejected: %s", (reply or {}).get("error"))

    def _output_failed(self, error: Exception) -> None:
        """In the speaker thread: a local job ended because no stream could be opened, not even
        after the restart of PortAudio. Delivered jobs open none and do not come here. The
        speaker writes the state file afterwards anyway."""
        self.output_failures += 1
        if self.output_since_ms is None:
            self.output_since_ms = time.time_ns() // 1_000_000
        self.output_message = str(error)[:300]
        if self.output_failures == OUTPUT_FAILING_AFTER:
            since = time.strftime("%H:%M", time.localtime(self.output_since_ms / 1000))
            log.error("Audio output failing: %d local jobs in a row without a stream, since %s; "
                      "delivered jobs keep running, speak.sh --quit restarts the "
                      "service", self.output_failures, since)

    def _output_opened(self) -> None:
        """From the player after every opened stream: clears a run of failures."""
        if not self.output_failures:
            return
        was_failing = self._output_failing()
        log.info("Audio output back after %d local jobs without a stream",
                 self.output_failures)
        self.output_failures, self.output_since_ms, self.output_message = 0, None, ""
        if was_failing:
            self._state_report()

    # Output device: follow and only with headphones (HEADPHONES_ONLY)
    def _headphones_load(self):
        """headphones.py, or None if it is missing; a stand-in from the tests stays."""
        if self.headphones_query is None:
            try:
                import headphones
            # Broad as with microphone.py: the service then speaks on, only without following, and
            # with HEADPHONES_ONLY it stays silent
            except Exception as e:
                log.warning("Output device cannot be queried: %s", e)
                return None
            self.headphones_query = headphones
        return self.headphones_query

    def _headphones_only(self) -> bool:
        return self.platform == "darwin" and LAST_PCM.with_name(HEADPHONES_ONLY).exists()

    def _output_read(self) -> tuple[int, str] | None:
        """The device PortAudio would take if it started now. Asks Core Audio, so only from a
        thread that may hang."""
        if self.platform != "darwin" or (query := self._headphones_load()) is None:
            return None
        try:
            return _device_key(query.output(output_wish()))
        # Broad as in _output_watch; the audio output should not fail because of it
        except Exception as e:
            log.warning("Output device not read: %s", e)
            return None

    def _output_watch(self) -> None:
        """Asks every OUTPUT_ROUND where the sound would go now. A thread of its own next to
        _microphone_watch: its query of the processes takes seconds under load, and this answer
        must be fresh. If coreaudiod hangs, only this one hangs, and the answer goes stale."""
        query = self.headphones_query
        was_missing = failed = False
        while not self.end.is_set():
            device = None
            try:
                device = query.output(output_wish(),
                                      query.confirmed_devices(str(LAST_PCM.parent)))
                failed = False
            # Broad, because ctypes and Core Audio can fail in many ways; without an answer the
            # service does not follow, and with HEADPHONES_ONLY it stays silent
            except Exception:
                if not failed:
                    log.exception("Query of the output device failed")
                failed = True
            now = time.monotonic()
            old = self._output_state
            same = (old is not None
                    and _device_key(old.device) == _device_key(device))
            self._output_state = OutputState(device, old.since if same else now, now)
            missing = self._headphones_only() and not (device is not None and device.headphones)
            if missing != was_missing:
                was_missing = missing
                self._state_report()
            self.end.wait(OUTPUT_ROUND)

    def _output_fresh(self) -> OutputState | None:
        """The last answer of the watch if it is at most OUTPUT_FRESH old."""
        state = self._output_state
        if state is None or time.monotonic() - state.read > OUTPUT_FRESH:
            return None
        return state

    def _headphones_status(self) -> dict:
        state = self._output_fresh()
        device = state.device if state is not None else None
        return {"on": self._headphones_only(),
                "present": None if state is None else device is not None and device.headphones,
                "device": device.name if device is not None else ""}

    def _output_follow(self) -> None:
        """In the speaker, between two jobs: if the output device has been another one than at the
        start of PortAudio for OUTPUT_REST, it restarts. Does not ask Core Audio itself. Not as
        long as coreaudiod could hang: the restart would then hang likewise."""
        state = self._output_fresh()
        if (state is None or state.device is None or self.player is None
                or not OUTPUT_RESTART or self.portaudio_hung or self.core_audio.open()
                or state.read - state.since < OUTPUT_REST
                or _device_key(state.device) == self._output_open):
            return
        with self._player_lock:
            if getattr(self.player, "stream", None) is None:
                log.info("Output device changed to %s, PortAudio restarts",
                         state.device.name)
                self._portaudio_start()

    def _headphones_silent(self, job: Job) -> bool:
        """Before computing: follow the output device; if HEADPHONES_ONLY applies and none are
        there, the job ends silently. True if it is ended. Then waits up to OUTPUT_WAIT for a
        fresh answer, because while a device comes or goes, Core Audio answers slowly."""
        self._output_follow()
        if job.selected or not self._headphones_only():
            return False
        deadline = time.monotonic() + OUTPUT_WAIT
        while not self._is_stopped(job) and not self.end.is_set():
            state = self._output_fresh()
            if state is not None and state.read - state.since >= OUTPUT_REST:
                self._output_follow()
                break
            if time.monotonic() >= deadline:
                break
            time.sleep(0.05)
        else:
            return False  # _take ends it
        try:
            self._output_check()
        except NoHeadphones as e:
            self._without_headphones_end(job, str(e))
            job.done.set()
            return True
        return False

    def _output_check(self) -> None:
        """From the player before every opening of a stream, under _player_lock, therefore only
        with the last answer of the watch. PortAudio opens the device from its start: only if that
        is still the same does the sound land on the checked one. Selected text sounds without
        them too."""
        job = self.in_progress
        if (job is not None and job.selected) or not self._headphones_only():
            return
        state = self._output_fresh()
        if state is None:
            raise NoHeadphones("Core Audio does not name the output device right now")
        if state.device is None or not state.device.headphones:
            raise NoHeadphones("Output on "
                               f"{state.device.name if state.device else 'unknown device'}")
        if _device_key(state.device) != self._output_open:
            raise NoHeadphones("The output device has just changed")

    def _without_headphones_end(self, job: Job, reason: str) -> None:
        log.info("Only with headphones, job stays silent: %s", reason)
        self._end(job, "silent")
        _silent_note(job, SILENT_HEADPHONES)
        # In place: a continuation shares the result with the original
        job.result.clear()
        job.result.update({"aborted": True, "silent": SILENT_HEADPHONES})

    def _portaudio_restart(self, error: Exception) -> bool:
        """From the player when a stream did not open (under _player_lock, so without an open
        stream): terminate PortAudio and start it anew, so that it reads the device list again,
        and set the output device again. True if a second attempt is worth it."""
        if not OUTPUT_RESTART or self.portaudio_hung:
            return False
        log.warning("Stream not opened (%s), PortAudio restarts", error)
        return self._portaudio_start()

    def _portaudio_start(self) -> bool:
        """Restart PortAudio, under _player_lock and without an open stream; True if it worked.
        Reproduced on 2026-12-17 on Stimmwerk with an aggregate device that was deleted and created anew: the
        same messages as on 2026-12-10 ("!obj", -10851, -9986), after the restart the stream
        opened. About 0.2 s; in a thread of its own with PORTAUDIO_DEADLINE, because Core Audio
        can hang (2026-12-03)."""
        sd = sys.modules.get("sounddevice")
        if sd is None:
            return False
        start = time.monotonic()
        result: list = []

        def restart() -> None:
            try:
                # First, as with the import
                self._output_open = self._output_read()
                sd._terminate()
                sd._initialize()
                choose_output()
                result.append(None)
            # Broad: every error shall reach the speaker, the thread otherwise ends silently
            except Exception as e:
                result.append(e)

        thread = threading.Thread(target=restart, daemon=True)
        thread.start()
        thread.join(PORTAUDIO_DEADLINE)
        if thread.is_alive():
            self._portaudio_since = start
            self.portaudio_hung = True
            if self.player is not None:
                self.player.blocked = True
            log.error("PortAudio does not answer after %g s; the service opens no stream any "
                      "more", PORTAUDIO_DEADLINE)
            if self._supervised:
                # The supervision restarts the service (_recover). Until then the job stays in
                # progress, so that the successor speaks it; if it does not come, it ends as error
                self.end.wait(standstill.SUPERVISION_WAIT)
            return False
        if result[0] is not None:
            log.error("PortAudio not restarted: %s", result[0])
            return False
        self.portaudio_restarts += 1
        try:
            name = sd.query_devices(sd.default.device[1])["name"]
        # Only for the log; an unknown device is reported by the second attempt
        except Exception:
            name = "?"
        log.info("PortAudio restarted in %d ms, output %s",
                 round((time.monotonic() - start) * 1000), name)
        return True

    def _compute_path_dead(self) -> bool:
        """Windows: if the decoder process is no longer alive, every further sentence fails.
        Then the service reports error and ends; the next job starts a new one. Otherwise
        False."""
        if not WINDOWS or self.model is None:
            return False
        try:
            self.model.engine.decoder.check_alive()
            return False
        except RuntimeError as e:  # DecoderError from the adopted package
            self.state, self.error = "error", f"Compute path failed: {e}"
            log.error("%s", self.error)
            self._state_report()
            self._stop()
            self._service_end(self.error)
            return True

    # Stock of fixed announcements (stock.py)
    def _plan_with_stock(self, job: Job) -> list | None:
        """Plan with the fixed part as chunks of their own, with audio from the stock where
        available. None if the job stays a text as without the stock: stock off, fixed part not
        in the text, or only one chunk under SHORT_ALONE characters follows it. It is split at
        the last occurrence, because the fixed part stands behind a marker. Around the fixed
        part lies the pause between sentences, not that of a paragraph, as without splitting."""
        if not self.stock.on():
            return None
        fixed = job.fixed_text
        position = job.text.rfind(fixed)
        if position < 0:
            log.info("Stock: fixed part not in the text")
            return None
        before = job.text[:position].strip()
        # Vocal sounds only before it, in the text of the marker; after it follows the wording of
        # a question
        after = chunks(vocals.remove(job.text[position + len(fixed):]).strip())
        if after and len(after[0][0]) < SHORT_ALONE:
            return None
        front = self._with_vocals(job, before, True) if before else []
        parts = chunks(fixed)
        if after:
            parts[-1] = (parts[-1][0], False)
        lead_in = not front
        return [*front, *(self._fixed_chunk(job, sentence, paragraph_end, lead_in and not i)
                          for i, (sentence, paragraph_end) in enumerate(parts)), *after]

    def _with_vocals(self, job: Job, text: str, more: bool = False) -> list[tuple]:
        """Plan for text with vocal sounds (_vocals_plan) and tone: a sentence behind [serious]
        becomes a chunk of its own and stands in job.serious if the voice has the recording for
        it. more: something follows text, the last pause is then that between sentences."""
        if job.serious is None:
            return self._vocals_plan(job, text, more)
        parts = vocals.split_tone(text)
        plan: list[tuple] = []
        for i, (part, serious) in enumerate(parts):
            follows = (more if i + 1 == len(parts)
                       else not (vocals.ends_with_paragraph(part)
                                 or vocals.begins_with_paragraph(parts[i + 1][0])))
            chunk = self._vocals_plan(job, part, follows)
            texts = [e[0] for e in chunk if not vocals.is_vocal(e)]
            if serious:
                job.serious.update(texts)
            # Without the neighboring sentence that chunks would otherwise join it with, a short
            # chunk needs the filler sentence as next to a vocal sound
            if len(parts) > 1 and any(len(t) < SHORT_ALONE for t in texts):
                job.with_vocals = True
            plan += chunk
        return plan

    def _vocals_plan(self, job: Job, text: str, more: bool) -> list[tuple]:
        """Plan for text like chunks, every vocal sound in it as a chunk of its own with finished
        audio including the pause (vocals.py). A sound in the middle of a sentence splits it
        without a paragraph pause coming into being."""
        parts = vocals.split(text, lambda name: self.vocals.sound(job.voice, name))
        plan: list[tuple] = []
        for i, part in enumerate(parts):
            after = parts[i + 1] if i + 1 < len(parts) else None
            if isinstance(part, str):
                sentences = chunks(part)
                if sentences and (more if after is None else not vocals.ends_with_paragraph(part)):
                    sentences[-1] = (sentences[-1][0], False)
                plan += sentences
                continue
            name, sound = part
            job.with_vocals = True
            count = job.measurement.setdefault("vocals", {})
            count[name] = count.get(name, 0) + 1
            sound = amplify(sound, job.louder + self._level_match(sound, job.voice, VOCAL_MAX))
            paragraph_end = (not more if after is None
                             else isinstance(after, str) and vocals.begins_with_paragraph(after))
            pause = np.zeros(int(qwen.SAMPLE_RATE * (PAUSE_PARAGRAPH if paragraph_end
                                                     else VOCAL_PAUSE)), np.float32)
            # An array of its own per sound: _pause recognizes chunks in the buffer by identity
            plan.append((f"[{name}]", paragraph_end,
                         np.ascontiguousarray(np.concatenate([sound, pause]), np.float32)))
        return plan

    def _stock_for(self, job: Job):
        """For plan_with_announcement: the joined chunk "Announcement Sentence" always stands in
        front."""
        if not job.fixed:
            return None
        return lambda sentence, paragraph_end: self._fixed_chunk(job, sentence, paragraph_end,
                                                                 True)

    def _fixed_chunk(self, job: Job, sentence: str, paragraph_end: bool,
                     front: bool) -> tuple:
        """Plan entry of a fixed chunk: with audio from the stock including the pause, else
        without audio; records the key in job.fixed. In front, a sound from the stock gets
        DUCK_LEAD_IN of silence before it while ducking is on."""
        try:
            key = stock.key(sentence, job.voice, job.tempo, job.louder, job.keep_breath,
                            tempo_path(job.tempo), self.breath_ident)
        except OSError as e:
            log.warning("Stock: voice %s not readable: %s", job.voice, e)
            return (sentence, paragraph_end)
        job.fixed[sentence] = key
        sound = self.stock.sound(key)
        if sound is None:
            return (sentence, paragraph_end)
        parts = [sound, np.zeros(int(qwen.SAMPLE_RATE * (PAUSE_PARAGRAPH if paragraph_end
                                                         else PAUSE_SENTENCE)), np.float32)]
        if front and LAST_PCM.with_name(DUCK).exists():
            parts.insert(0, np.zeros(int(qwen.SAMPLE_RATE * DUCK_LEAD_IN), np.float32))
        # An array of its own per job: _pause recognizes chunks in the buffer by their identity
        return (sentence, paragraph_end, np.ascontiguousarray(np.concatenate(parts), np.float32))

    def _stock_store(self, job: Job, sentence: str, audio: np.ndarray, path: list,
                     lowered: bool) -> None:
        """Check and store a computed fixed chunk (postprocessed, without pause). Only if the
        tempo took the path the key assumes and the breath was lowered as asked: otherwise a
        different sound would land under this key."""
        key = job.fixed.get(sentence)
        if key is None or job.over(self.round):
            return
        if path != [tempo_path(job.tempo)] or not (job.keep_breath or lowered):
            log.info("Stock: %s not stored, computed differently", qwen.quote(sentence, 40))
            return
        reason = stock.check(audio, sentence, job.tempo)
        if reason:
            log.info("Stock: %s not stored: %s", qwen.quote(sentence, 40), reason)
            return
        if self.stock.store(key, audio):
            log.info("Stock: %s stored", qwen.quote(sentence, 40))

    def _breath_load(self):
        """attenuate from breath.py with its weights loaded, or None if the detection is missing.
        It loads here and not with the first sentence: after an update the start thus fetches the
        download, and the status says "on" only once the weights are there."""
        try:
            import breath
        # Broad, because the import of numpy and scipy can fail in many ways; each of these
        # errors should cost only the attenuation, not the service. The status and check in
        # the hook script name it
        except Exception as e:
            log.warning("Breath attenuation not available, speaking with breath: %s", e)
            self.breath = "missing"
            return None
        try:
            breath.load()
        # Just as broad: no network, nothing in the cache, a foreign file; the service speaks on
        except Exception as e:
            log.warning("Weights of the breath detection not loadable, speaking with breath: %s", e)
            self.breath = "error"
            return None
        self.breath = "on"
        return breath.attenuate

    def _speak(self, model, job: Job, ref_audio, ref_text: str, attenuate,
               manners: dict | None = None) -> None:
        # The lock is taken before the first chunk: if the job waits, the computing after it
        # costs only the time until the first sound, and the mute switch still acts before it
        locked = self._lock_take(job) if job.target is None else False
        self._selected_lock_release()
        if job.target is None:
            job.times["lock"] = time.monotonic()
        try:
            self._output(model, job, ref_audio, ref_text, attenuate, manners)
        finally:
            if locked:
                self.device_lock.release("job")

    def _lock_take(self, job: Job) -> bool:
        """LOCK next to LAST_PCM for a job the service plays itself. Waits in rounds until it
        is free or the job is over; then False. Without a usable lock file also False, and the
        service plays without the lock, like the player in LOCK_PY."""
        begin = time.monotonic()
        try:
            while True:
                held, content = self.device_lock.take("job")
                if held:
                    break
                if held is None:
                    log.warning("Player lock not usable, playing without it: %s", content)
                    return False
                if self.end.is_set() or self._interim_expired(job):
                    job.abort.set()
                if job.over(self.round):
                    return False
                job.waiting = True
                _end_hung(content)
                time.sleep(LOCK_ROUND)
        finally:
            self._progress = time.monotonic()
            job.waiting = False
        if (waited := time.monotonic() - begin) >= LOCK_ROUND:
            log.info("Waited %.1f s for the player lock", waited)
        return True

    def _priority_waiting(self, job: Job) -> bool:
        """Whether a job with priority of another source is queued that still counts (not
        stopped, not dropped); reason to pause job. Never as long as answers finish
        (_let_finish). A priority job that would stay silent when taken (muted project, not in the
        solo) pauses nothing."""
        if _let_finish():
            return False
        with self.jobs.mutex:
            for queued in self.jobs.queue:
                if (queued.priority and queued.source != job.source
                        and not queued.over(self.round)
                        and not (queued.source and queued.received
                                 <= self._stopped.get(queued.source, -1.0))
                        and not self._will_be_silent(queued)):
                    return True
        return False

    def _pause(self, job: Job, rest: list, enqueued: list,
               reason: str = "priority") -> bool:
        """Line up the rest of job as a continuation: the sentences not computed yet (rest),
        and those that lie in the buffer of the player but have not started yet. enqueued: per
        sentence [audio, sentence, paragraph_end, taken_back, marked for the pause]. True if a
        continuation is queued or extended.
        reason "priority": behind a queued priority job, only with LET_FINISH_OFF. A started
        sentence is a new piece in the buffer (the player cuts off what it has played) and stays;
        what lies there unchanged goes back (identity).
        reason MICROPHONE: for every pause, also the one by hand. Whoever began it has emptied
        the buffer already and marked what goes back, including the sentence that was
        sounding; it comes from the beginning afterwards. Applies to jobs with priority too,
        the continuation keeps it. If job is already paused for a priority job, the marked
        sentences go to the front of its continuation."""
        if reason == MICROPHONE:
            with self._player_lock:
                if job.over(self.round):
                    return False
                back = [e for e in enqueued if len(e) > 4 and e[4] and not e[3]]
                plan = [(e[1], e[2], _audio(e)) for e in back] + list(rest)
                if not plan:
                    return False
                for e in back:
                    e[3] = True
                if job.paused and job.rest is not None:
                    with self.jobs.mutex:
                        available = job.rest
                        available.plan[0:0] = plan
                        available.text = " ".join(e[0] for e in available.plan)
                    self._paused = available
                    log.info("Pause, %d chunk(s) in front of the queued continuation", len(plan))
                    return True
        else:
            player = self.player
            take_back = all(hasattr(player, n) for n in ("audio_buffer", "buffer_lock"))
            with self._player_lock:
                # Once more under the lock: a stop marks under it
                if job.over(self.round) or not self._priority_waiting(job):
                    return False
                if take_back and enqueued:
                    with player.buffer_lock:
                        # A chunk goes back only if all its parts lie unchanged in the buffer;
                        # of a streamed chunk that is already sounding, everything stays
                        in_buffer = {id(s) for s in player.audio_buffer}
                        gone = set()
                        for e in enqueued:
                            parts = _parts(e)
                            if all(id(p) in in_buffer for p in parts):
                                e[3] = True
                                gone.update(id(p) for p in parts)
                        keep = [s for s in player.audio_buffer if id(s) not in gone]
                        player.audio_buffer.clear()
                        player.audio_buffer.extend(keep)
            # Sentences taken back keep their audio: on a slow device (M1: 8 s for one sentence,
            # measured on Stimmwerk) computing anew would cost as much as the announcement itself
            plan = [(e[1], e[2], _audio(e)) for e in enqueued if e[3]] + list(rest)
            if not plan:
                return False
        continuation = Job(
            text=" ".join(e[0] for e in plan), voice=job.voice, tempo=job.tempo,
            keep_breath=job.keep_breath, round=job.round, louder=job.louder,
            source=job.source, announce=job.announce, received=job.received,
            done=job.done, abort=job.abort, result=job.result,
            continuation=True, plan=plan, number=job.number, priority=job.priority,
            project=job.project, origin=job.origin, fixed=job.fixed, nr=job.nr,
            chain=job.chain, chain_call_ms=job.chain_call_ms,
            received_ms=job.received_ms, supersede_ms=job.supersede_ms,
            interim_ms=job.interim_ms, subagent=job.subagent,
            level_match=job.level_match, settled=job.settled,
            with_vocals=job.with_vocals, serious=job.serious, request=job.request,
            selected=job.selected, mute_state=job.mute_state,
            after_priority=job.selected and reason != MICROPHONE)
        # Queue first, then mark as paused: otherwise nobody would set done if something went
        # wrong in between
        self.jobs.put(continuation)
        job.rest = continuation
        job.paused = True
        if reason == MICROPHONE:
            self._paused = continuation
            log.info("Pause, answer paused, %d chunk(s) follow afterwards", len(plan))
        else:
            log.info("Paused for an announcement, %d chunk(s) follow afterwards", len(plan))
        return True

    def _drain(self, job: Job, enqueued: list, may_pause: bool) -> None:
        """Like wait_for_drain, but in rounds: if a job with priority comes while the rest
        drains (the service computes faster than it speaks), job pauses here too. The pause
        while the microphone is busy empties the buffer and ends both; the rest is fetched by
        _output afterwards (_pause with MICROPHONE)."""
        event = getattr(self.player, "drain_event", None)
        if event is None or not may_pause:
            self.player.wait_for_drain()
            return
        while getattr(self.player, "stream", None) is not None and not event.wait(DRAIN_ROUND):
            if job.over(self.round) or self.pause:
                return
            if job.selected and _kept_silent(job):
                # Another device only creates the file, it sends no stop, and of a long text
                # minutes lie in the buffer
                log.info("Muted, selected text ended")
                self._job_end(job)
                return
            if not job.paused and self._priority_waiting(job):
                self._pause(job, [], enqueued)

    def _volume_set(self) -> None:
        self.player.factor = volume_factor(volume_read())

    def _volume_watch(self) -> None:
        """Reads the volume again in rounds while the player plays, otherwise not. So the
        slider also acts on an answer that lies entirely in the buffer already (the service
        computes faster than it speaks); before every job _output reads it anyway."""
        while not self.end.wait(VOLUME_ROUND):
            if getattr(self.player, "playing", False):
                self._volume_set()

    # Pause while the microphone is busy
    def _microphone_on(self) -> bool:
        return LAST_PCM.with_name(MICROPHONE).exists()

    def _microphone_status(self) -> dict:
        busy = MICROPHONE in self.pause_reasons
        return {"on": self._microphone_on(), "query": self.microphone_state,
                "busy": list(self.microphone_busy) if busy else [],
                "since_s": round(time.monotonic() - self.pause_since) if busy else None}

    # Pause by hand
    def _hand_times(self) -> dict | None:
        """Begin and latest end of the pause by hand in epoch ms; None without."""
        if HAND not in self.pause_reasons:
            return None
        since = _ms_epoch() - round((time.monotonic() - self.hand_since) * 1000)
        return {"since_ms": since, "until_ms": since + round(HAND_MAX * 1000)}

    def _hand_status(self) -> dict | None:
        times = self._hand_times()
        if times is None:
            return None
        with self.jobs.mutex:
            open_ones = [a for a in self.jobs.queue if not a.over(self.round)]
        questions = sum(a.priority for a in open_ones)
        return {**times, "waiting": len(open_ones) - questions, "questions": questions}

    def _hand_switch(self, action) -> dict:
        """Command pause: "on", "off" or "toggle"."""
        if action not in ("on", "off", "toggle"):
            return {"ok": False, "error": "action must be on, off or toggle"}
        if WINDOWS:
            return {"ok": False, "error": "On Windows the service does not play itself, "
                                          "there is no pause there"}
        with self._hand_change:
            on = HAND in self.pause_reasons
            wanted = not on if action == "toggle" else action == "on"
            if wanted == on:
                return {"ok": True, "pause": on, "reason": "already"}
            if not wanted:
                self._pause_end("resumed", HAND)
                return {"ok": True, "pause": False, "reason": ""}
            if not any(not a.over(self.round) for a in list(self._accepted.values())):
                return {"ok": True, "pause": False, "reason": "empty"}
            # The lock before the pause: if another computer plays here, the pause would not hold
            # it, and the pause while the microphone is busy would end it. Without a usable lock
            # file (None) the pause applies only to the service itself
            if self.device_lock.take("pause")[0] is False:
                return {"ok": True, "pause": False, "reason": "foreign"}
            self._pause_begin([], HAND)
            return {"ok": True, "pause": True, "reason": ""}

    def _hand_expire(self) -> None:
        """In the speaker: the pause by hand has applied for HAND_MAX. Otherwise everything that
        has piled up would suddenly speak. The waiting answers expire; per session the youngest
        question or approval stays, that of a subagent separate from that of the main thread,
        because someone waits there. Deliveries have their own deadline."""
        gone, expired = [], []
        with self.jobs.mutex:
            youngest: dict[tuple, Job] = {}
            open_ones = [a for a in self.jobs.queue if a.target is None]
            for a in open_ones:
                if a.priority and not self._is_stopped(a):
                    key = (a.source or id(a), a.subagent)
                    if a.number > getattr(youngest.get(key), "number", 0):
                        youngest[key] = a
            stay = {id(a) for a in youngest.values()}
            for a in open_ones:
                if id(a) in stay:
                    continue
                if not self._is_stopped(a):
                    a.abort.set()
                    expired.append(a)
                gone.append(a)
                self.jobs.queue.remove(a)
        # Before the end of the pause: afterwards the speaker or another computer would grab it
        self._let_expire(gone, expired, "of pause by hand")
        self._pause_end(f"{HAND_MAX / 60:g} minutes over", HAND)

    def _is_stopped(self, job: Job) -> bool:
        return job.over(self.round) or bool(
            job.source and job.received <= self._stopped.get(job.source, -1.0))

    def _microphone_load(self):
        """microphone.py, or None if it is missing; a stand-in from the tests stays."""
        if self.microphone_query is not None:
            return self.microphone_query
        try:
            import microphone
        # Broad as with breath.py: every error on import should cost only the pause, not the
        # service; status and check in the hook script name it
        except Exception as e:
            log.warning("Microphone pause not available: %s", e)
            self.microphone_state = "missing"
            return None
        self.microphone_query = microphone
        return microphone

    def _microphone_ignore(self) -> set[str]:
        """Exceptions from the settings file, read anew with every query; the default of
        microphone.py (IGNORE_DEFAULT) always applies there."""
        return set((_from_config(MICROPHONE_IGNORE) or "").split())

    def _watch_active(self, now: float) -> bool:
        """The watch asks only while the service has something to do or had less than
        MICROPHONE_AWAKE ago: the process query loads coreaudiod."""
        return (self.speaking or not self.jobs.empty()
                or now - self.active < MICROPHONE_AWAKE)

    def _microphone_watch(self) -> None:
        """Asks every MICROPHONE_ROUND whether a device with input runs, and then at most every
        MICROPHONE_PROCESSES which processes record (microphone.py). Two hits MICROPHONE_DEBOUNCE
        apart begin the pause, MICROPHONE_RUN_ON without a hit ends it. Only this watch calls
        Core Audio: if coreaudiod hangs (seen on 2026-12-03 after disconnecting AirPods, on
        Stimmwerk), only the watch hangs, and the speaker notices it by
        microphone_confirmed."""
        query = self._microphone_load()
        if query is None:
            return
        device_ran = False
        last_processes = 0.0
        last_hit = 0.0
        free = True  # result of the last process query, while the device runs
        processes_known = True  # whether the last process query had a result
        while not self.end.is_set():
            request = self._query_request.wait(MICROPHONE_ROUND)
            self._query_request.clear()
            self.microphone_confirmed = time.monotonic()
            try:
                if not self._microphone_on() or not self._watch_active(time.monotonic()):
                    self._microphone_hit = 0.0
                    device_ran = False
                    free = True
                    if MICROPHONE in self.pause_reasons:
                        self._pause_end("switch off" if not self._microphone_on()
                                        else "nothing left to do")
                    continue
                device = query.device_running()
                now = self.microphone_confirmed = time.monotonic()
                if not device:
                    free = True
                    processes_known = True
                elif (request or not device_ran or now - last_processes >= MICROPHONE_PROCESSES
                      or (self._microphone_hit
                          and now - self._microphone_hit >= MICROPHONE_DEBOUNCE)):
                    found = query.processes(self._microphone_ignore(), os.getpid())
                    now = last_processes = self.microphone_confirmed = time.monotonic()
                    processes_known = found is not None
                    free = not found
                    if found:
                        last_hit = now
                        self._microphone_hit_seen([query.display_name(p) for p in found],
                                                  now)
                device_ran = bool(device)
                self.microphone_state = ("ok" if device is not None and processes_known
                                         else "unknown")
                if free:
                    if MICROPHONE in self.pause_reasons:
                        if now - last_hit >= MICROPHONE_RUN_ON:
                            self._pause_end("microphone free")
                    elif self._microphone_hit:
                        log.info("Microphone busy only briefly, no pause")
                        self._microphone_hit = 0.0
                if (MICROPHONE in self.pause_reasons
                        and "pause" not in self.device_lock.holders):
                    with self._pause_change:
                        if MICROPHONE in self.pause_reasons:
                            self._pause_lock_take()
            # Broad, because ctypes and Core Audio can fail in many ways; every error should end
            # the pause and free the voice, not the watch or the service
            except Exception:
                log.exception("Query of the microphone failed")
                self.microphone_state = "unknown"
                self._microphone_hit = 0.0
                device_ran = False
                free = True
                if MICROPHONE in self.pause_reasons:
                    self._pause_end("error in the query")
                self.end.wait(1.0)
            finally:
                if request:
                    self._query_done.set()

    def _microphone_hit_seen(self, names: list[str], now: float) -> None:
        """A hit of the process query: the first notes the time, the second after
        MICROPHONE_DEBOUNCE begins the pause; in the pause only renew the names."""
        if MICROPHONE in self.pause_reasons:
            if names != self.microphone_busy:
                self.microphone_busy = names
                self._state_report()
        elif not self._microphone_hit:
            self._microphone_hit = now
        elif now - self._microphone_hit >= MICROPHONE_DEBOUNCE:
            self._pause_begin(names)

    def _pause_begin(self, names: list[str], reason: str = MICROPHONE,
                     new: Job | None = None, old: Job | None = None) -> None:
        """Sound off, what lies in the buffer back to the speaker (_buffer_take_back), then
        hold LOCK for the pause, so that no other computer plays here either. If a pause for
        another reason applies already, this one is only added. names: the programs at the
        microphone. SELECTED makes room for the selected text anew and ends once the speaker is
        free (_selected_room_end). new goes into the queue in the same block in which the pause
        begins: in between, the speaker could end it and fetch the next answer. old is the
        selected text before it, it ends."""
        with self._pause_change:
            if reason in self.pause_reasons and reason != SELECTED:
                return
            now = time.monotonic()
            if reason == HAND:
                self.hand_since = now
            elif reason == SELECTED:
                self._selected_since = now
            else:
                self.pause_since = now
                self.microphone_busy = names
                self._microphone_hit = 0.0
            with self._player_lock:
                if old is not None:
                    old.abort.set()
                self.pause_reasons.add(reason)
                if not self.pause:
                    sounded = getattr(self.player, "first_block", None) is not None
                    self.pause = True
                    self._buffer_take_back()
                    if reason == SELECTED and sounded:
                        self._sounding_end()
                if new is not None:
                    self.jobs.put(new)
            if reason == HAND:
                log.info("Pause by hand")
                self.device_lock.take("pause")
            elif reason == SELECTED:
                log.info("Room for selected text")
                if self._pause_lock_take():
                    # Holds it beyond the end of the pause until the text takes it itself:
                    # otherwise a waiting player would push in between
                    self.device_lock.take(SELECTED)
            else:
                log.info("Microphone in use by %s, pause", ", ".join(names))
                self._pause_lock_take()
        self._state_report()

    def _sounding_end(self) -> None:
        """Under _player_lock, for selected text: an answer that has sounded already ends. Just
        not queueing it again would not be enough: _output would wait for the marked sentences. A
        question or approval stays, because someone is waiting there; its rest follows
        afterwards."""
        job = self.current
        if (job is not None and job.target is None and not job.priority
                and "enqueued" in job.times):
            job.abort.set()

    def _buffer_take_back(self) -> None:
        """Under _player_lock: fade out, mark the sentences of the running job that still lie
        in the buffer, including the one that is sounding (e[4]; the speaker makes the
        continuation of them, _pause), then empty the buffer. A started sentence is a slice of
        its audio in the buffer (base), it comes from the beginning after the pause."""
        player = self.player
        if player is None:
            return
        buffer = getattr(player, "audio_buffer", None)
        buffer_lock = getattr(player, "buffer_lock", None)
        if buffer is not None and buffer_lock is not None:
            with buffer_lock:
                sounding = buffer[0] if buffer else None
            if getattr(player, "playing", False) and hasattr(player, "fade"):
                player.fade = 0.0
                # One block is crossfaded; until it sounds, the latency of the device passes too
                latency = getattr(getattr(player, "stream", None), "latency", 0.0)
                wait = (getattr(player, "buffer_size", 2048) / qwen.SAMPLE_RATE
                        + (latency if isinstance(latency, float) else 0.0) + 0.02)
                time.sleep(min(wait, MICROPHONE_FADE_MAX))
            with buffer_lock:
                in_buffer = list(buffer)
            if sounding is not None:
                in_buffer.append(sounding)
            for e in self._enqueued or []:
                if not e[3] and any(s is p or getattr(s, "base", None) is p
                                    for p in _parts(e) for s in in_buffer):
                    e[4] = True
        player.flush()

    def _pause_lock_take(self) -> bool:
        """LOCK for the pause, tried for at most MICROPHONE_LOCK_DEADLINE. If a player with a
        PID holds it (an answer of another computer), it gets SIGTERM: that answer is then
        dropped, its text stands in the history. If it does not work, the watch tries again in
        the next round."""
        end = time.monotonic() + MICROPHONE_LOCK_DEADLINE
        ended = set()
        while True:
            held, content = self.device_lock.take("pause")
            if held:
                return True
            if held is None:
                log.warning("Player lock not usable for the pause: %s", content)
                return False
            head = content.split()[:1]
            if head and head[0] not in ended:
                ended.add(head[0])
                if (pid := _foreign_player_end(content)) is not None:
                    log.info("Player %d holds the lock, ended for the pause", pid)
            if time.monotonic() >= end:
                return False
            time.sleep(MICROPHONE_LOCK_ROUND)

    def _pause_end(self, occasion: str, reason: str = MICROPHONE) -> None:
        """The only way out of the pause: from the watch (free, switch off, nothing left to do,
        error), from the speaker (the watch does not report, HAND_MAX over, selected text is
        next) or by hand. If another reason still applies, only this one drops away, and it stays
        silent."""
        with self._pause_change:
            if reason not in self.pause_reasons:
                return
            now = time.monotonic()
            duration = now - {HAND: self.hand_since, SELECTED: self._selected_since}.get(
                reason, self.pause_since)
            stays = len(self.pause_reasons) > 1
            if reason == HAND:
                # The deadlines at the microphone count from now on: otherwise what waited in the
                # pause by hand would expire at once at the next call
                with self.jobs.mutex:
                    for a in self.jobs.queue:
                        if a.target is None:
                            a.waiting_since = now
            elif reason == MICROPHONE:
                self.microphone_busy = []
            if stays:
                self.pause_reasons.discard(reason)
            else:
                # The lock first: whoever sees pause False finds it free already
                self.device_lock.release("pause")
                with self._player_lock:
                    self._progress = now
                    self.pause_reasons.discard(reason)
                    self.pause = False
                    if self.player is not None and hasattr(self.player, "fade"):
                        self.player.fade = 1.0
                self._paused = None
        log.info("Pause%s ended after %.0f s: %s",
                 {HAND: " by hand", SELECTED: " for selected text"}.get(reason, ""),
                 duration, occasion)
        self._woken.set()
        self._state_report()

    def _microphone_holds(self) -> bool:
        """In the speaker before the next job: True while a pause applies or a first hit
        waits for its confirmation. Then clears up the queue and waits one round. If the watch
        no longer reports, its pause ends here, likewise a forgotten one by hand and the one for
        selected text: the speaker is free, and the text stands in front."""
        self._selected_room_end()
        if not self.pause and not self._microphone_hit:
            return False
        if ((MICROPHONE in self.pause_reasons or self._microphone_hit)
                and time.monotonic() - self.microphone_confirmed > MICROPHONE_STALE):
            log.warning("Watch of the microphone does not report, speaking on")
            self._microphone_hit = 0.0
            self._pause_end("watch does not report")
            if not self.pause:
                return False
        if HAND in self.pause_reasons:
            if time.monotonic() - self.hand_since >= HAND_MAX:
                self._hand_expire()
                return self.pause
            if "pause" not in self.device_lock.holders:
                # After a takeover the predecessor still held it
                with self._pause_change:
                    if HAND in self.pause_reasons:
                        self.device_lock.take("pause")
        if self.pause:
            self._pause_clean_up()
        self._woken.wait(MICROPHONE_ROUND)
        self._woken.clear()
        return True

    def _pause_clean_up(self) -> None:
        """In the pause: end stopped jobs, so that --wait returns, and let those expire that
        wait longer than MICROPHONE_MAX. Questions (level PRIORITY) only after
        MICROPHONE_MAX_PRIORITY, and only the youngest per source: so the queue empties even if
        the microphone stays busy. In the pause by hand only a delivery expires before its end
        (_delivery_deadline)."""
        self._waiting_clean_up()

    def _waiting_clean_up(self, local_only: bool = False) -> None:
        """Rules of _pause_clean_up. local_only: without a player (_without_sound_clean_up), there
        deliveries run and do not expire."""
        now = time.monotonic()
        gone, expired = [], []
        with self.jobs.mutex:
            youngest: dict[str, Job] = {}
            for a in self.jobs.queue:
                if a.level == PRIORITY and a.number > getattr(youngest.get(a.source), "number", 0):
                    youngest[a.source] = a
            for a in self.jobs.queue:
                if local_only and a.target is not None:
                    continue
                if self._is_stopped(a):
                    gone.append(a)
                    continue
                if a.target is not None:
                    limit = _delivery_deadline(a.text)
                elif HAND in self.pause_reasons:
                    continue
                else:
                    limit = (MICROPHONE_MAX_PRIORITY if youngest.get(a.source) is a
                             else MICROPHONE_MAX)
                if now - a.waiting_since > limit:
                    a.abort.set()
                    gone.append(a)
                    expired.append(a)
            for a in gone:
                self.jobs.queue.remove(a)
        self._let_expire(gone, expired, "without audio output" if local_only else "of pause",
                         note=not local_only)

    def _let_expire(self, gone: list[Job], expired: list[Job], circumstance: str,
                    note: bool = True) -> None:
        """End jobs that no longer stand in the queue; expired are those of them nobody stopped.
        With note they count in the history as missed in the pause."""
        for a in expired:
            with qwen.without_wording(a.selected):
                log.info("Job expired after %.0f s %s: %s",
                         time.monotonic() - a.waiting_since, circumstance, qwen.quote(a.text, 60))
            # Before _take, which would report stopped otherwise; one end line per job
            self._end(a, "expired")
            if note:
                _silent_note(a, SILENT_PAUSE)
        for a in gone:
            self._take(a)

    def _put_back(self, job: Job) -> bool:
        """Before every job: if the microphone is busy, back into the queue. The speaker asks
        the watch for an immediate round and waits at most MICROPHONE_AHEAD; otherwise the
        first sentence would sound into a call that is already running. A hit only puts back,
        the pause begins only after the debounce of the watch."""
        if self._is_stopped(job):
            return False
        if HAND in self.pause_reasons or SELECTED in self.pause_reasons:
            # The pause began when the speaker had fetched it already
            self.jobs.put(job)
            return True
        if self.microphone_query is None or not self._microphone_on():
            return False
        if not self.pause and not self._microphone_hit:
            self._query_done.clear()
            self._query_request.set()
            if not self._query_done.wait(MICROPHONE_AHEAD):
                log.warning("Watch of the microphone does not answer, speaking without a query")
                return False
        if not self.pause and not self._microphone_hit:
            return False
        self.jobs.put(job)
        return True

    def _output(self, model, job: Job, ref_audio, ref_text: str, attenuate,
                manners: dict | None = None) -> None:
        if job.target is None:
            self._volume_set()
            # The previous job stopped the stream, the buffer is empty: the first block after
            # it belongs to this job
            self._player_measurement_reset()
        plan = job.plan if job.plan is not None else chunks(job.text)
        # Reference per chunk (qwen.choose_manners). An interim sentence and fixed chunks stay with
        # the recording of the voice: their level and their stock refer to it
        recording = (ref_audio, ref_text)
        choice = ["recording"] * len(plan)
        if manners and not job.level_match:
            # A vocal sound does not count, it is not computed
            spoken = [i for i, e in enumerate(plan) if not vocals.is_vocal(e)]
            for i, m in zip(spoken, qwen.choose_manners([plan[i][0] for i in spoken],
                                                        manners), strict=True):
                choice[i] = ("recording" if plan[i][0] in job.fixed
                             else qwen.SERIOUS if plan[i][0] in (job.serious or ()) else m)
            choice = [choice[i] if i in spoken else "" for i in range(len(plan))]
            job.measurement["manners"] = {m: choice.count(m) for m in dict.fromkeys(choice) if m}
        # Per sentence in the buffer: [audio, sentence, paragraph_end, taken_back, marked for
        # the pause], for _pause and LAST_PCM (what the speaker gets). On the service, so that
        # the watch of the microphone can mark at the begin of the pause (_buffer_take_back)
        enqueued: list[list] = []
        if job.target is None:
            with self._player_lock:
                self._enqueued = enqueued
        # Pause for an announcement only what the service plays itself and has no priority
        # itself; at most once per part
        may_pause = job.target is None and not job.priority
        first_audio = None
        compute = breath = audio_s = 0.0
        computed_s = 0.0  # seconds of raw audio from the model, for stream_factor
        skipped = 0
        breaths = None if attenuate is None else 0  # None: not attenuated
        # Stream (BlockStream): not on Windows, before mlx-audio 0.6.4, for the first job after
        # loading, at a tempo other than 1 (atempo would run per block and give seams), when the
        # service computed too slowly last and for an interim sentence (_level_match needs the
        # whole sentence)
        factor = self._stream_factor()
        stream = (self.stream_on and not self.after_load and not filter_chain(job.tempo)
                  and not job.level_match
                  and (factor is None or factor < STREAM_MAX))
        if self.stream_on and factor is not None:
            job.measurement["stream_factor"] = round(factor, 2)
        for i, entry in enumerate(plan):
            sentence, paragraph_end = entry[0], entry[1]
            self._progress = time.monotonic()
            ref_audio, ref_text = (recording if choice[i] in ("recording", "")
                                   else manners[choice[i]])
            # Audio of a vocal sound or of a sentence that _pause took back from the buffer
            # computed already
            precomputed = entry[2] if len(entry) > 2 else None
            is_vocal = vocals.is_vocal(entry)
            after_vocal = i > 0 and vocals.is_vocal(plan[i - 1])
            short = (job.with_vocals and precomputed is None and len(sentence) < SHORT_ALONE
                     and sentence not in job.fixed)
            if paragraph_end:
                pause = PAUSE_PARAGRAPH
            elif (i + 1 < len(plan) and vocals.is_vocal(plan[i + 1])
                    and not sentence.endswith((".", "!", "?", "…"))):
                pause = VOCAL_PAUSE  # in the middle of a sentence
            else:
                pause = PAUSE_SENTENCE
            if job.target is None and _kept_silent(job):
                # Also for a job that arrived after the stop of the mute switch. Including the
                # buffer: stop_stream does not empty it, and the rest would sound before the next job
                log.info("Muted, job ended without sound")
                self._job_end(job)
            if job.over(self.round):
                break
            if job.target is None and self.pause:
                self._pause(job, plan[i:], enqueued, MICROPHONE)
                break
            if (i and may_pause and self._priority_waiting(job)
                    and self._pause(job, plan[i:], enqueued)):
                break
            if stream and precomputed is None and sentence not in job.fixed and not short:
                g = self._stream(model, job, sentence, paragraph_end, ref_audio, ref_text,
                                 enqueued, plan[i + 1:], attenuate is not None, pause,
                                 after_vocal)
                compute += g.compute
                breath += g.breath
                computed_s += g.computed_s
                audio_s += g.audio_s
                skipped += g.skipped
                if breaths is not None:
                    breaths += g.breaths
                if g.breath_error:
                    attenuate = breaths = None
                if first_audio is None:
                    first_audio = g.first_audio
                if g.end in ("over", "pause"):
                    break
                if g.end != "empty":
                    continue
                # No block: in one piece as before
            raw = None  # computed fixed chunk without pause, for the stock
            if precomputed is not None:
                audio = precomputed
                if (is_vocal and "computed" not in job.times
                        and LAST_PCM.with_name(DUCK).exists()):
                    audio = np.concatenate([np.zeros(int(qwen.SAMPLE_RATE * DUCK_LEAD_IN),
                                                     np.float32), audio])
            else:
                t = time.monotonic()
                audio = None
                try:
                    if short:
                        audio = vocals.speak_short(
                            lambda text, r=ref_audio, w=ref_text: (
                                None if job.over(self.round) else qwen.synthesize_chunk(
                                    model, text, r, w, abort=job.abort)), sentence)
                        if audio is None:
                            log.info("Filler sentence cannot be cut off, without it: %s",
                                     qwen.quote(sentence, 40))
                    if audio is None:
                        audio = self._in_one_piece(model, job, sentence, ref_audio, ref_text)
                except Exception:  # on Windows a stop in the middle of a sentence ends so
                    if not job.over(self.round):
                        raise
                    break
                compute += time.monotonic() - t
                if audio is None:
                    skipped += 1
                    log.error("Chunk skipped: %s", qwen.quote(sentence))
                    continue
                computed_s += len(audio) / qwen.SAMPLE_RATE
                if attenuate is not None:
                    t = time.monotonic()
                    try:
                        audio, n = attenuate(audio, qwen.SAMPLE_RATE)
                        breaths += n
                    except Exception:
                        # Say the model of the detection cannot be loaded because the network
                        # is missing: the sentence then sounds with breath instead of the whole
                        # job failing. Afterwards the attenuation stays off until the service
                        # restarts, otherwise every sentence would retry the download and write
                        # the same error into the log
                        log.exception("Breath not attenuated, off until the service restarts")
                        self.breath = "error"
                        self.attenuate = attenuate = None
                        breaths = None
                    breath += time.monotonic() - t
                path: list = []
                db = job.louder
                if job.level_match:
                    correction = self._level_match(audio, job.voice)
                    job.measurement.setdefault("level_match_db", []).append(round(correction, 1))
                    db += correction
                audio = postprocess(audio, job.tempo, db, path)
                if sentence in job.fixed:
                    raw = audio
                if "computed" not in job.times or after_vocal:
                    # Before the first sound lie about 0.4 s of silence in the median, which count
                    # until the first sound. Shortened like a recording in the stock, only in the
                    # first chunk and after a vocal sound: in the others the silence belongs to the
                    # rhythm between the sentences
                    audio = stock.trim(audio)
                # float32 and contiguous: then queue_audio queues exactly this object, and
                # _pause recognizes it in the buffer
                audio = np.ascontiguousarray(np.concatenate(
                    [audio, np.zeros(int(qwen.SAMPLE_RATE * pause), np.float32)]), np.float32)
            if "computed" not in job.times:
                job.times["computed"] = time.monotonic()
                job.measurement["first_chars"] = len(sentence)
                job.measurement["first_stock"] = precomputed is not None and not is_vocal
                if stream:
                    job.measurement["first_streamed"] = False
                silence = _silence_ms(audio)
                if silence is not None:
                    job.measurement["silence_ms"] = silence
            if job.target is not None:
                # Audio to the caller instead of the speaker. If its connection breaks
                # (player ended, network gone), the job ends here
                if job.over(self.round) or not _pcm_send(job.target, audio):
                    job.abort.set()
                    break
                job.times.setdefault("enqueued", time.monotonic())
            else:
                # Check and queue under the lock, otherwise a chunk still lands in the
                # buffer after a stop, or after the begin of the pause
                with self._player_lock:
                    if job.over(self.round):
                        break
                    paused = self.pause
                    if not paused:
                        if not enqueued:
                            # First audio: the watch of the ducking waits no longer
                            self.device_lock.playing()
                            # Before queue_audio, which can start the stream itself
                            job.times["enqueued"] = time.monotonic()
                        self.player.queue_audio(audio)
                        enqueued.append([audio, sentence, paragraph_end, False, False])
                        # If the job begins with a short vocal sound, only the sentence after it
                        # starts the player, otherwise a gap would sound in between
                        if stream and (not is_vocal or i + 1 == len(plan)
                                       or self.player.buffered_samples()
                                       >= VOCAL_LEAD_IN * qwen.SAMPLE_RATE):
                            self._stream_start()
                        if (precomputed is not None and sentence in job.fixed
                                and not self.player.playing):
                            # The player otherwise starts only from 1.5 s in the buffer
                            # (mlx-audio AudioPlayer.min_buffer_seconds), after computing the
                            # next chunk; a finished sound should play at once
                            self._start_reason("stock")
                            self.player.start_stream()
                if paused:
                    # The continuation takes the finished audio of this sentence along
                    self._pause(job, [(sentence, paragraph_end, audio), *plan[i + 1:]],
                                enqueued, MICROPHONE)
                    break
            # Only after queueing: checking and writing should not hold up the sound
            if raw is not None:
                self._stock_store(job, sentence, raw, path, attenuate is not None)
            elif precomputed is not None and sentence in job.fixed:
                self.stock.last_record(job.fixed[sentence])
            audio_s += len(audio) / qwen.SAMPLE_RATE
            if first_audio is None:
                # A continuation from its takeover: from the arrival of the original it would
                # count the answer before and the announcement along
                start = job.begin if job.continuation else job.received
                first_audio = time.monotonic() - start
        self._progress = time.monotonic()
        if job.target is None:
            # A short job never reaches the buffer limit of the player, then only
            # wait_for_drain starts the stream. That happens here under the lock: without it
            # a simultaneous stop closed the stream in the middle of starting (AttributeError)
            with self._player_lock:
                if (not job.over(self.round) and not self.pause
                        and not self.player.playing and self.player.buffered_samples() > 0):
                    self._start_reason("short")
                    self.player.start_stream()
            if not job.over(self.round):
                self._drain(job, enqueued, may_pause)
            if (not job.over(self.round) and not self.pause
                    and self.player.buffered_samples() > 0):
                # The stream ended before the audio, say because its device disappeared. The rest
                # does not count as spoken and would otherwise sound with the next job
                self._broken_off_clean_up()
                if self._headphones_only() and not job.selected:
                    raise NoHeadphones("The output device disappeared in the middle of the answer")
                log.warning("Audio output ended before the answer, the rest is dropped")
                job.abort.set()
            while True:
                if self.pause:
                    # The pause began while the rest drained: what the watch marked follows
                    # afterwards. If the loop ran into the pause already, nothing is left
                    self._pause(job, [], enqueued, MICROPHONE)
                with self._player_lock:
                    # Close only when nothing the watch marked is still waiting to be taken
                    # over; otherwise a sentence that just finished sounding would be lost
                    if (self.pause and not job.over(self.round)
                            and any(e[4] and not e[3] for e in enqueued)):
                        continue
                    self.player.stop_stream()
                    self._enqueued = None
                    break
            # After stop_stream: no callback runs after that
            self._player_measurement(job)
            if not job.selected:
                # "Replay" means the last answer, and foreign text does not stay around
                last_write(b"".join(pcm(_audio(e)) for e in enqueued if not e[3]))
            audio_s -= sum(sum(map(len, _parts(e))) for e in enqueued if e[3]) / qwen.SAMPLE_RATE
        values = {
            "chunks": len(plan), "skipped": skipped,
            "first_audio_s": round(first_audio or 0.0, 2),
            "compute_s": round(compute, 2), "breath_s": round(breath, 2), "breaths": breaths,
            "audio_s": round(audio_s, 1), "aborted": job.over(self.round),
            "delivered": job.target is not None}
        if job.paused:
            values["paused"] = True
        if job.continuation:
            values["continuation"] = True
            values["parts"] = job.result.get("parts", 1) + 1
        # In place: original and continuation share the result that --wait returns; at the
        # end it carries the values of the last part
        job.result.clear()
        job.result.update(values)
        self.last = job.result
        # The line in the log carries the timing points too; result and status stay without
        reason = ("paused" if job.paused
                  else "aborted" if values["aborted"] else "done")
        # The first job after loading does not count: the model only warms up, measured in the
        # bundle 1.79 s per second of audio against about 0.4 otherwise, and this one value
        # blocked streaming afterwards. Nor does one with vocal sounds: its short parts of sentences
        # and filler sentences cost more per second of audio (measured on Stimmwerk 0.66 to 0.82)
        # without the service being slower
        if (reason == "done" and computed_s >= 1.0 and not self.after_load
                and not job.with_vocals):
            self._stream_factors.append(compute / computed_s)
        self.after_load = False
        self._end(job, reason, values)

    def _broken_off_clean_up(self) -> None:
        """Close a stream whose device disappeared, and only then empty the buffer. PortAudio
        reports the end but still calls the callback. An empty buffer would let it stop the stream
        itself while it is closed here, and both hung in Core Audio (measured on Stimmwerk on
        2026-12-29 with AirPods: flush empties first, the service stood for 11 s and restarted).
        The silence keeps the buffer filled that long."""
        player = self.player
        if ended := getattr(player, "ended", 0.0):
            times = list(player.blocks)
            log.info("Stream broke off: %d blocks after it silent, distances of the last ones "
                     "before it in ms: %s", player.after_end,
                     [round((b - a) * 1000) for a, b in itertools.pairwise(times)
                      if b <= ended + 0.02][-12:])
        with self._player_lock:
            with player.buffer_lock:
                player.audio_buffer.append(np.zeros(2 * qwen.SAMPLE_RATE, np.float32))
            player.stop_stream(abort=True)
            with player.buffer_lock:
                player.audio_buffer.clear()

    def _level_match(self, audio: np.ndarray, voice: str,
                     at_most: float = LEVEL_MATCH_MAX) -> float:
        """Correction in dB for a sentence that sounds alone, or a vocal sound: to the level the
        answers with this voice have (LEVEL_MATCH_OFFSET to the recording of the voice), by at
        most at_most up or down. It is added to louder, therefore SPEAK_LOUDER and the volume slider act as
        usual. 0 if something cannot be measured."""
        if voice not in self._voice_lufs:
            try:
                import soundfile
                sound, rate = soundfile.read(str(qwen.voice_path(voice)), dtype="float32",
                                             always_2d=True)
                self._voice_lufs[voice] = loudness(sound.mean(axis=1), rate)
            # Broad: the level is an extra, the sentence should sound without it too
            except Exception as e:
                log.warning("Level of the voice %s cannot be measured: %s", voice, e)
                self._voice_lufs[voice] = None
        target, actual = self._voice_lufs[voice], loudness(audio)
        if target is None or actual is None:
            return 0.0
        return max(-at_most, min(at_most, target + LEVEL_MATCH_OFFSET - actual))

    # Streaming (BlockStream)
    def _stream_factor(self) -> float | None:
        """Median of the compute time per second of raw audio over the last finished jobs, or
        None as long as none is finished."""
        values = sorted(self._stream_factors)
        return values[len(values) // 2] if values else None

    def _stream_start(self) -> None:
        """Under _player_lock, after every queueing in a streamed job: if the player does not
        play but STREAM_LEAD_IN lies in the buffer, the service starts it. So the first part
        begins at once, and an underrun ends after STREAM_LEAD_IN instead of after the
        threshold of the player (about 3.6 s when streaming)."""
        player = self.player
        if player.playing or player.buffered_samples() < STREAM_LEAD_IN * qwen.SAMPLE_RATE:
            return
        self._start_reason("stream")
        player.start_stream()

    # Foreign voice
    def _voice_foreign(self, model, job: Job, audio: np.ndarray, ref_audio) -> bool:
        """Whether audio sounds like another speaker than the reference. False also if the audio
        is too short or the comparison does not work: in doubt the sentence sounds."""
        if (not self.check_voice or job.voice in self._voices_exempt
                or len(audio) < qwen.VOICE_FROM_SECONDS * qwen.SAMPLE_RATE):
            return False
        try:
            if self._voices_mean is None:
                self._voices_mean = qwen.voices_mean(model)
            if id(ref_audio) not in self._voice_vectors:
                self._voice_vectors[id(ref_audio)] = (
                    ref_audio, qwen.voice_vector(model, np.array(ref_audio)))
            ref, actual = self._voice_vectors[id(ref_audio)][1], qwen.voice_vector(model, audio)
            similar = float(actual @ ref)
            a, b = actual - self._voices_mean, ref - self._voices_mean
            own = float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))
        # Broad: the comparison is an extra, without it the sentence sounds as before
        except Exception:
            log.exception("Voice cannot be compared, off until the service restarts")
            self.check_voice = False
            return False
        foreign = similar < VOICE_FOREIGN or (similar < VOICE_DOUBTFUL and own < VOICE_OWN)
        job.measurement.setdefault("voice_foreign" if foreign else "voice", []).append(
            [round(similar, 3), round(own, 2)])
        return foreign

    def _voice_exempt(self, job: Job, sentence: str) -> None:
        """After nothing but foreign versions: that lies in the voice, not in chance. Without the
        exemption every one of its sentences would begin late."""
        self._voices_exempt.add(job.voice)
        log.warning("Voice %s still sounds foreign after %d versions, comparison off for it until "
                    "the service restarts: %s", job.voice, VOICE_ATTEMPTS + 1,
                    qwen.quote(sentence, 40))

    def _blocks(self, model, job: Job, sentence: str, ref_audio, ref_text: str):
        """qwen.synthesize_stream with a checked beginning: the blocks go on only when there is
        enough audio for _voice_foreign. A foreign beginning never sounds, the sentence begins
        anew; the last version always counts."""
        enough = qwen.VOICE_FROM_SECONDS * qwen.SAMPLE_RATE
        for rest in range(VOICE_ATTEMPTS, -1, -1):
            generator = qwen.synthesize_stream(model, sentence, ref_audio, ref_text)
            try:
                if self.check_voice and job.voice not in self._voices_exempt:
                    front: list = []
                    for block in generator:
                        self._progress = time.monotonic()
                        front.append(block)
                        if sum(map(len, front)) >= enough or job.over(self.round):
                            break
                    if (front and not job.over(self.round)
                            and self._voice_foreign(model, job, np.concatenate(front),
                                                    ref_audio)):
                        if rest:
                            continue
                        self._voice_exempt(job, sentence)
                    yield from front
                yield from generator
                return
            finally:
                generator.close()

    def _in_one_piece(self, model, job: Job, sentence: str, ref_audio,
                      ref_text: str) -> np.ndarray | None:
        """A chunk via qwen.synthesize_chunk, up to qwen.MAX_ATTEMPTS attempts without audio and
        VOICE_ATTEMPTS further versions with a foreign voice. None if none brought audio."""
        audio, empty, foreign = None, 0, 0
        while empty < qwen.MAX_ATTEMPTS:
            self._progress = time.monotonic()
            new = qwen.synthesize_chunk(model, sentence, ref_audio, ref_text, abort=job.abort)
            if new is None:
                empty += 1
                continue
            audio = new
            if job.over(self.round) or not self._voice_foreign(model, job, audio,
                                                               ref_audio):
                break
            foreign += 1
            if foreign > VOICE_ATTEMPTS:
                self._voice_exempt(job, sentence)
                break
        return audio

    def _stream(self, model, job: Job, sentence: str, paragraph_end: bool, ref_audio,
                ref_text: str, enqueued: list, rest: list, attenuated: bool,
                pause: float, trim: bool = False) -> Streamed:
        """One chunk via qwen.synthesize_stream: every part that BlockStream releases goes to
        the player or the caller as soon as it is there. The entry in enqueued comes into being
        with the first part and carries the parts in the sixth field, at the end including the
        pause; only _audio puts their audio together in one piece. A chunk whose audio gets longer than
        stock.S_PER_CHAR_MAX per character has derailed and aborts (in one piece
        synthesize_chunk dropped it before it sounded). An error of the model goes to the caller
        as with synthesize_chunk, without a second attempt, so that no part sounds twice. If the
        pause while the microphone is busy begins, the chunk is computed to the end and goes
        with its whole audio into the continuation. pause is the seconds of silence behind it;
        trim shortens the silence in front as in the first chunk."""
        g = Streamed()
        sr = qwen.SAMPLE_RATE
        block_stream = BlockStream(self.breath_gains if attenuated else None, job.louder,
                                   trim or "computed" not in job.times)
        # Plus the silence that stock.check tolerates before the first sound: else even "Yes."
        # with 0.4 s of silence at the front would count as derailed
        limit = (stock.S_PER_CHAR_MAX * len(sentence) + stock.START_SILENCE_MAX) * sr
        entry: list | None = None
        everything: list = []  # every released part, for the continuation after a pause
        paused = derailed = False
        generator = self._blocks(model, job, sentence, ref_audio, ref_text)
        try:
            while not g.end and not derailed:
                t = time.monotonic()
                block = next(generator, None)
                self._progress = time.monotonic()
                g.compute += self._progress - t
                if block is None:
                    if not len(block_stream.raw):
                        g.end = "empty"
                        return g
                    parts = [block_stream.end(), np.zeros(int(sr * pause), np.float32)]
                else:
                    if job.target is None and _kept_silent(job):
                        log.info("Muted, job ended without sound")
                        self._job_end(job)
                    if job.over(self.round):
                        g.end = "over"
                        break
                    g.computed_s += len(block) / sr
                    if len(block_stream.raw) + len(block) > limit:
                        log.warning("Chunk derailed, stream aborted: %s", qwen.quote(sentence))
                        g.skipped += 1
                        derailed = True
                        break
                    parts = [block_stream.add(block)]
                for part in parts:
                    if part is None or not len(part):
                        continue
                    if "computed" not in job.times:
                        if LAST_PCM.with_name(DUCK).exists():
                            part = np.concatenate([np.zeros(int(sr * DUCK_LEAD_IN),
                                                            np.float32), part])
                        job.times["computed"] = time.monotonic()
                        job.measurement["first_chars"] = len(sentence)
                        job.measurement["first_stock"] = False
                        job.measurement["first_streamed"] = True
                        silence = _silence_ms(part)
                        if silence is not None:
                            job.measurement["silence_ms"] = silence
                    everything.append(part)
                    if paused:
                        continue
                    if job.target is not None:
                        if job.over(self.round) or not _pcm_send(job.target, part):
                            job.abort.set()
                            g.end = "over"
                            break
                        job.times.setdefault("enqueued", time.monotonic())
                    else:
                        with self._player_lock:
                            if job.over(self.round):
                                g.end = "over"
                                break
                            if self.pause:
                                paused = True
                                continue
                            if not enqueued:
                                self.device_lock.playing()
                                job.times["enqueued"] = time.monotonic()
                            self.player.queue_audio(part)
                            if entry is None:
                                entry = [part, sentence, paragraph_end, False, False, [part]]
                                enqueued.append(entry)
                            else:
                                entry[5].append(part)
                            self._stream_start()
                    g.audio_s += len(part) / sr
                    if g.first_audio is None:
                        start = job.begin if job.continuation else job.received
                        g.first_audio = time.monotonic() - start
                if block is None:
                    break
        finally:
            generator.close()
            g.breath, g.breaths = block_stream.breath_s, block_stream.breaths
            if block_stream.error is not None:
                log.error("Breath not attenuated, off until the service restarts: %s",
                          block_stream.error)
                self.breath = "error"
                self.attenuate = self.breath_gains = None
                g.breath_error = True
        if paused and not g.end:
            # What already lay in the buffer the watch has emptied; the whole chunk follows after
            if entry is not None:
                entry[3] = True
            front = [] if derailed else [(sentence, paragraph_end, np.concatenate(everything))]
            self._pause(job, [*front, *rest], enqueued, MICROPHONE)
            g.end = "pause"
        return g


def pcm(audio: np.ndarray) -> bytes:
    """float32 in the range -1 to 1 as 16-bit PCM, little endian, as players expect it."""
    return (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2").tobytes()


def _hook_module():
    """The hook script (HISTORY_SCRIPT) as a module, for the history and the muted projects:
    format and place are only there. Errors go to the caller."""
    spec = importlib.util.spec_from_file_location("claude_speak", HISTORY_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    # Register before executing: @dataclass looks for the module of its classes in sys.modules
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _missed_end() -> None:
    """Playing missed answers ends before a selected text, otherwise it would go on queueing
    afterwards. An error costs only that."""
    try:
        _hook_module().missed_end()
    # Broad as in note_foreign_job: the hook script is missing or from another state
    except Exception as e:
        log.warning("Playing missed answers not ended: %s", e)


def _delivery_deadline(text: str) -> float:
    """This long a delivery waits in a pause, in seconds (DELIVERY_BASE)."""
    return DELIVERY_BASE + DELIVERY_PER_CHAR * len(text) - DELIVERY_HEAD_START


def _silent_note(job: Job, reason: str) -> None:
    """In the service: the job expired unheard; its entry in the history then counts as missed."""
    _foreign_silent_note(job.history_id, reason)


def note_foreign_job(text: str, voice: str, source: str, announce: str,
                     project: str = "", silent: str = "", interim: bool = False) -> str:
    """Job of another device into the history of this computer (HISTORY_SCRIPT,
    history_note): the session runs there, its hook writes the history there, and it would
    otherwise be missing in the menu of the app here. Only over ssh (SSH_CONNECTION), only with
    a source (an answer, not a sample) and not when a hook of this computer calls
    (HISTORY_NOTED): that one has the entry already. Not with HISTORY_SOURCE and MISSED_SOURCE
    either: the other device renders an entry anew that is in the history there already. The
    project is the mark of a finished answer (PROJECT_VARIABLE), else it comes from the
    announcement ("From Notes."), which hooks before this state send along as well. silent notes
    that the answer stays silent (SILENT_PROJECT). interim marks an interim sentence, so that
    missed --since leaves it out. Returns the ID of the entry, empty without one. An error costs
    only the entry."""
    if (not source or source in (HISTORY_SOURCE, MISSED_SOURCE)
            or not os.environ.get("SSH_CONNECTION") or os.environ.get(HISTORY_NOTED)):
        return ""
    if not project:
        hit = ANNOUNCE_PROJECT.fullmatch(announce.strip())
        project = hit.group(1) if hit else ""
    try:
        return _hook_module().history_note({"session_id": source}, text.strip(), voice, project,
                                           silent, interim=interim)
    # Broad, because the hook script can be missing or of another state; the answer should
    # sound anyway
    except Exception as e:
        log.warning("Job not in the history: %s", e)
        return ""


def _foreign_silent_note(entry_id: str, reason: str = SILENT_PROJECT) -> None:
    """Note an entry from note_foreign_job as silent (SILENT_PROJECT, SILENT_SOLO); an error
    costs only the note."""
    if not entry_id:
        return
    try:
        _hook_module().history_silent(entry_id, reason)
    # Broad as in note_foreign_job: the hook script is missing or of another state
    except Exception as e:
        log.warning("History note not written: %s", e)


def projects_command(args) -> int:
    """--projects, --project-mute NAME DEADLINE, --project-unmute NAME, --projects-unmute,
    --project-solo NAME [DEADLINE], --project-solo-off NAME, --solo-off: for the hook script of a
    device with SPEAK_REMOTE that switches here, where the files lie. The work is done by the
    hook script (projects_list, project_mute_set, solo_add, solo_remove, solo_end); here only
    the way via speak.sh, which picks the right Python on every computer. Output JSON or the
    sentence; exit 0, else 1 with a message on stderr."""
    try:
        module = _hook_module()
    # Broad, because the hook script can be missing or of another state
    except Exception as e:
        log.error("Hook script cannot be loaded: %s", e)
        return 1
    if args.project_solo or args.project_solo_off is not None or args.solo_off:
        return _solo_command(module, args)
    try:
        if args.projects:
            try:
                entries = module.projects_list()
            except OSError as e:
                entries = {"ok": False, "error": f"History not readable: {e}"}
            print(json.dumps(entries, ensure_ascii=False))
            return 0 if entries.get("ok") else 1
        if args.projects_unmute:
            module.project_mute_set(None, None)
            print("Conversation mode: all projects unmuted again.")
            return 0
        if args.project_mute:
            name, deadline_text = args.project_mute
            if not deadline_text or deadline_text.strip("0123456789"):
                log.error("Deadline %s is not a number", deadline_text)
                return 1
            deadline = int(deadline_text)
        else:
            name, deadline = args.project_unmute, None
        if not name.strip():
            log.error("No project given")
            return 1
        module.project_mute_set(name, deadline)
    except OSError as e:
        log.error("Projects not writable: %s", e)
        return 1
    sentence = module.project_sentence(" ".join(name.split()), deadline)
    module.log_line(sentence)
    print(sentence)
    return 0


def _solo_command(module, args) -> int:
    """--project-solo NAME [DEADLINE], --project-solo-off NAME and --solo-off for
    projects_command. Without DEADLINE the running deadline applies (solo_add in the hook
    script)."""
    try:
        if args.solo_off:
            module.solo_end()
            until, names = None, []
        elif args.project_solo:
            name, *rest = args.project_solo
            if len(rest) > 1 or (rest and (not rest[0] or rest[0].strip("0123456789"))):
                log.error("Deadline %s is not a number", " ".join(rest))
                return 1
            if not name.strip():
                log.error("No project given")
                return 1
            until, names = module.solo_add(name, int(rest[0]) if rest else None)
        else:
            if not args.project_solo_off.strip():
                log.error("No project given")
                return 1
            until, names = module.solo_remove(args.project_solo_off)
    except OSError as e:
        log.error("Solo not writable: %s", e)
        return 1
    sentence = module.solo_sentence(until, names)
    module.log_line(sentence)
    print(sentence)
    return 0


def last_write(data: bytes) -> None:
    """Audio of the last own output to LAST_PCM, also when aborted; nothing without audio. Readable
    only for the own user, on macOS ~/.cache is otherwise open to everyone."""
    if not data:
        return
    new = LAST_PCM.with_name(f"{LAST_PCM.name}.{os.getpid()}")
    try:
        LAST_PCM.parent.mkdir(parents=True, exist_ok=True)
        with open(new, "wb", opener=lambda p, f: os.open(p, f, 0o600)) as file:
            file.write(data)
        os.replace(new, LAST_PCM)
    except OSError as e:
        log.warning("Last output not saved: %s", e)


def _end_hung(content: str) -> None:
    """Like LOCK_PY in the hook script: if a player with a PID holds the lock longer than
    LOCK_AGE, it hangs (say a broken connection), and it is ended. content is the content of
    the lock file. LOCK_HOLDER is not a PID, this never ends the service."""
    try:
        pid, since = content.split()[:2]
        if int(pid) > 0 and time.time() - float(since) > LOCK_AGE:
            os.kill(int(pid), signal.SIGTERM)
    except (OSError, ValueError):
        pass


def _foreign_player_end(content: str) -> int | None:
    """For the pause while the microphone is busy: end the player that holds the lock, no
    matter for how long (like STOP_PY in the hook script, but only a PID above 0 and not our
    own; os.kill with 0 would hit our own process group). Returns the PID if a signal went."""
    try:
        pid = int(content.split()[0])
    except (IndexError, ValueError):
        return None  # LOCK_HOLDER or empty
    if pid <= 0 or pid == os.getpid():
        return None
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return None
    return pid


class DeviceLock:
    """LOCK next to LAST_PCM, as the service holds it: one open file for all holders in the
    service (the job that is playing, and the pause while the microphone is busy). flock
    applies per open file, a second opening in the same process would not get the lock as long
    as the first holds it. With two files there would be a gap at the handover from the job to
    the pause, in which a waiting player takes it. It is closed only when no holder is left."""

    def __init__(self):
        self._lock = threading.Lock()
        self._file = None
        self._playing = False  # LOCK_PLAYING is in the file already
        self.holders: set[str] = set()

    def take(self, holder: str) -> tuple[bool | None, str]:
        """One attempt without waiting. (True, ""): held, also if the service held it already.
        (False, content): another process holds it; content is the content of the file (PID
        and time). (None, error): the lock file is not usable."""
        with self._lock:
            if self._file is not None:
                self.holders.add(holder)
                return True, ""
            path = LAST_PCM.with_name(LOCK)
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                file = open(path, "a+", encoding="utf-8")
            except OSError as e:
                return None, str(e)
            try:
                if not file_lock.try_lock(file):
                    file.seek(0)
                    content = file.read()
                    file.close()
                    return False, content
                file.seek(0)
                file.truncate()
                file.write(f"{LOCK_HOLDER} {int(time.time())} {os.getpid()}")
                file.flush()
            except OSError as e:
                file.close()
                return None, str(e)
            self._file = file
            self._playing = False
            self.holders.add(holder)
            return True, ""

    def playing(self) -> None:
        """LOCK_PLAYING once after the content of the lock file, as long as the service holds it
        (the file is open for appending). An error while writing only changes when the watch
        ducks."""
        with self._lock:
            if self._file is None or self._playing:
                return
            try:
                self._file.write(f" {LOCK_PLAYING}")
                self._file.flush()
            except OSError as e:
                log.info("Lock file not extended: %s", e)
            self._playing = True

    def release(self, holder: str) -> None:
        with self._lock:
            self.holders.discard(holder)
            if not self.holders and self._file is not None:
                self._file.close()
                self._file = None


def _pcm_send(conn: socket.socket, audio: np.ndarray) -> bool:
    try:
        conn.sendall(pcm(audio))
        return True
    except OSError as e:
        log.info("Caller takes no more audio (%s), job ends", e)
        return False


# --- Caller ----------------------------------------------------------------------------

def _read_line(conn: socket.socket) -> str:
    data = b""
    while not data.endswith(b"\n"):
        part = conn.recv(65536)
        if not part:
            break
        data += part
        if len(data) > MAX_REQUEST:
            raise ValueError("Request too large")
    return data.decode("utf-8")


def _reachable(path: Path) -> bool:
    """Is the service listening? On Windows only once it also accepts the token: a leftover
    address file can point to a port that another process has taken in the meantime."""
    if WINDOWS:
        try:
            return bool(send({"cmd": "status"}, timeout=1.0).get("ok"))
        except (OSError, ValueError):
            return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            s.connect(str(path))
        return True
    except OSError:
        return False


def await_end(path: Path, deadline: float = QUIT_WAIT) -> bool:
    """After "quit": wait until the service frees its lock; True as soon as it is free."""
    return standstill.lock_free(path, deadline)


def quit_service(path: Path) -> int:
    """--quit: ask the service, and if it does not reply or does not end, end it the hard way.
    Also without a socket: a service from before this version removed it at the end and could then
    keep hanging with the lock. On Windows it stays with the asking."""
    reply: dict = {}
    if _reachable(path):
        try:
            reply = send({"cmd": "quit"}, QUIT_REPLY)
        except (OSError, ValueError) as e:
            log.warning("Service does not reply to quit: %s", e or type(e).__name__)
    elif WINDOWS or await_end(path, 0.0):
        return 0
    if reply.get("ok") and await_end(path):
        return 0
    if WINDOWS:
        log.error("Service not ended after %g s", QUIT_WAIT)
        return 1
    # Into the log of the service, because after SIGKILL it writes nothing itself any more
    try:
        with open(DEFAULT_LOG, "a", encoding="utf-8") as file:
            file.write(f"{time.strftime('%H:%M:%S')} Service {path} does not end on quit, "
                       "SIGTERM and if need be SIGKILL, from "
                       f"{standstill.sender(os.getpid())}\n")
    except OSError as e:
        log.warning("Hard end not logged: %s", e)
    return 0 if standstill.hard_quit(path) else 1


def send(request: dict, timeout: float | None = 10.0) -> dict:
    with connect(timeout) as s:
        s.sendall(_request_line(request))
        return json.loads(_read_line(s) or "{}")


def receive(request: dict, output, counted: list | None = None,
            header_line: dict | None = None) -> int:
    """Send a job with deliver and write the audio to output until the service closes the
    connection. Meant for a call over ssh whose stdout a player on another device reads.
    counted gets the bytes of audio that arrived appended: zero means the service ended the
    job without audio (stopped, project muted). header_line gets the fields of the header
    line."""
    with connect(None) as s:
        s.sendall(_request_line({**request, "deliver": True}))
        # Read the header line by hand: _read_line reads in large pieces and would otherwise
        # swallow the start of the audio that follows right after the line end
        buffer = b""
        while b"\n" not in buffer:
            part = s.recv(65536)
            if not part:
                break
            buffer += part
        header, _, sound = buffer.partition(b"\n")
        reply = json.loads(header or b"{}")
        if not reply.get("ok"):
            log.error("%s", reply.get("error", "unknown error"))
            return 1
        if header_line is not None:
            header_line.update(reply)
        try:
            # What came along after the header line first; then read until the end. Mostly
            # the header line comes alone, the first audio only seconds later
            if sound:
                output.write(sound)
                output.flush()
                if counted is not None:
                    counted.append(len(sound))
            while part := s.recv(65536):
                output.write(part)
                output.flush()
                if counted is not None:
                    counted.append(len(part))
        except BrokenPipeError:
            # The player was ended, say by a stop; the service notices it from the closed
            # socket and aborts the job. stdout to /dev/null: otherwise Python flushes it again
            # on exit, reports "Exception ignored" and ends with exit 120 (recipe from the
            # Python docs on SIGPIPE)
            try:
                os.dup2(os.open(os.devnull, os.O_WRONLY), output.fileno())
            except (OSError, ValueError):  # output without a descriptor, say in tests
                pass
            return 0
    return 0


def whole_fetch(request: dict) -> bytes | None:
    """The whole audio of a job as with --deliver; None with a message if none came or if it broke
    off in the middle of the text. A service that started before the update does not send FINAL
    and shows that in the header line; then the end of the connection counts as before."""
    buffer, header = io.BytesIO(), {}
    if receive({**request, "final": True}, buffer, header_line=header) != 0:
        return None
    sound = buffer.getvalue()
    if header.get("final"):
        if not sound.endswith(FINAL):
            log.error("Audio incomplete: the job was stopped or failed, see %s",
                      DEFAULT_LOG)
            return None
        sound = sound[:-len(FINAL)]
    if not sound:
        log.error("No audio delivered")
        return None
    return sound


def file_write(request: dict) -> Path | None:
    """Fetch the audio as with --deliver and store it as MP3 (via soundfile) in FILE_DIR, if
    libsndfile cannot write MP3, as WAV.
    Meant for interfaces that play an audio file inside the answer, say on a phone.
    This call deletes files older than FILE_AGE; None if no audio or not the whole audio came."""
    pcm = whole_fetch(request)
    if pcm is None:
        return None
    FILE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        FILE_DIR.chmod(0o700)  # the files contain Claude's answers
    except OSError as e:
        log.warning("Permissions of %s not set: %s", FILE_DIR, e)
    limit = time.time() - FILE_AGE
    for old in FILE_DIR.glob("speak-*"):
        try:
            if old.stat().st_mtime < limit:
                old.unlink(missing_ok=True)
        except FileNotFoundError:
            pass  # a second call was faster
    name = f"speak-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
    target = FILE_DIR / f"{name}.mp3"
    try:
        # libsndfile in the wheel of soundfile writes MP3 (LAME), ffmpeg is not needed for it.
        # Level 0.6 gives 64 kbit/s at 24 kHz mono (measured 2026-11-29)
        import soundfile as sf
        sf.write(str(target), np.frombuffer(pcm, dtype="<i2"), qwen.SAMPLE_RATE, format="MP3",
                 subtype="MPEG_LAYER_III", bitrate_mode="CONSTANT", compression_level=0.6)
        return target
    # LibsndfileError is a RuntimeError (libsndfile without MP3), TypeError reports an older
    # soundfile without bitrate_mode, ValueError an unknown format, OSError the disk
    except (OSError, RuntimeError, TypeError, ValueError) as e:
        log.warning("No MP3 (%s), storing WAV", e)
        target.unlink(missing_ok=True)  # otherwise half an MP3 would stay behind
    target = target.with_suffix(".wav")
    with wave.open(str(target), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(qwen.SAMPLE_RATE)
        w.writeframes(pcm)
    return target


def log_rotate(path: Path, limit: int = LOG_LIMIT, keep: int = LOG_KEEP) -> None:
    """If path is larger than limit, it becomes path.1, path.1 becomes path.2 and so on; what
    goes beyond keep drops away. Under a lock on path.lock with a second check: two callers at
    once would otherwise shift twice, and a generation would be lost; whoever does not get the
    lock leaves it to the other. A process that still has the old file open keeps writing into
    path.1. On Windows renaming an open file fails; then it stays, and the next call tries
    again. Like log_rotate in the hook script."""
    try:
        if path.stat().st_size <= limit:
            return
        with open(path.with_name(path.name + ".lock"), "a") as lock_file:
            if not file_lock.try_lock(lock_file):
                return
            if path.stat().st_size <= limit:
                return
            for n in range(keep, 1, -1):
                older = path.with_name(f"{path.name}.{n - 1}")
                if older.exists():
                    os.replace(older, path.with_name(f"{path.name}.{n}"))
            os.replace(path, path.with_name(f"{path.name}.1"))
    except FileNotFoundError:  # no log yet
        pass
    except OSError as e:
        log.warning("%s not rotated: %s", path, e)


def _log_detach() -> None:
    """Only for the service: the log goes via a copy of stderr. sounddevice redirects stderr to
    /dev/null on import and at every restart of PortAudio (_portaudio_restart) for the duration
    of Pa_Initialize; lines of other threads were lost in that time, such as the line Received
    of the first job at a cold start (in a probe on Stimmwerk on 2026-12-17 9 lines in about
    180 ms). What libraries write to stderr themselves stays on the old way."""
    try:
        copy = os.fdopen(os.dup(sys.stderr.fileno()), "w", buffering=1, encoding="utf-8",
                         errors="backslashreplace")
    except (OSError, ValueError, AttributeError):  # stderr without a descriptor
        return
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.StreamHandler) and handler.stream is sys.stderr:
            handler.setStream(copy)


def _limited(call, deadline: float) -> bool:
    """call in a thread of its own, at most deadline seconds; False if it still runs then. For
    calls that would never return on a hanging audio output."""
    thread = threading.Thread(target=call, daemon=True)
    thread.start()
    thread.join(deadline)
    return not thread.is_alive()


def _service_process(log_file, successor_idle: float | None = None) -> None:
    """Start the service as a process of its own, with successor_idle as the successor of a hanging
    one with its idle time; without inherited input and output of the caller (otherwise Claude Code,
    say, waits for the end of the pipe) and detached from its session (DETACHER_PY). OSError if that
    does not succeed. On Windows without a console window, in a process group of
    its own, with UTF-8 and if possible outside the job object of the caller, which would otherwise
    end the service together with the hook; if the job does not allow that, without this
    breakaway."""
    command = [sys.executable, str(SCRIPT), "--serve"]
    # Without the mark and the ID of the job that starts the service: both apply per job
    # (fields project, origin and chain). Without the mark of the session, because the service
    # speaks for all of them
    env = {k: v for k, v in os.environ.items()
           if k not in (PROJECT_VARIABLE, ORIGIN_VARIABLE, CHAIN_VARIABLE, INTERIM_VARIABLE,
                        WHOLE_VARIABLE, SESSION_VARIABLE)}
    env["HF_HUB_VERBOSITY"] = "error"
    if successor_idle is not None:
        env[standstill.SUCCESSOR] = "1"
        command += ["--idle", str(successor_idle)]
    if not WINDOWS:
        detacher = subprocess.Popen([sys.executable, "-ISB", "-c", DETACHER_PY, *command],
                                    stdin=subprocess.DEVNULL, stdout=log_file, stderr=log_file,
                                    start_new_session=True, env=env)
        try:
            rc = detacher.wait(DETACHER_WAIT)
        except subprocess.TimeoutExpired:
            detacher.kill()
            _limited(detacher.wait, 1.0)
            raise OSError(f"Start not done after {DETACHER_WAIT:g} s") from None
        if rc != 0:
            raise OSError(f"Start failed with exit {rc}, see {DEFAULT_LOG}")
        return
    env["PYTHONUTF8"] = "1"
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log_file, stderr=log_file,
                         creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, env=env)
    except PermissionError:  # the job of the caller allows no breakaway
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log_file, stderr=log_file,
                         creationflags=flags, env=env)


def _quit_after_load_error(path: Path) -> bool:
    """A service that could not load its model rejects every job. It stays up, so that status,
    check and app show the reason; the next job replaces it, because the cause (full graphics
    card, start in a sandbox) may be gone. True if it ended. error_only: two calls at once must
    not end each other's successor."""
    try:
        if send({"cmd": "status"}, timeout=2.0).get("state") != "error":
            return False
        if not send({"cmd": "quit", "error_only": True}, QUIT_REPLY).get("ok"):
            return False
    except (OSError, ValueError):
        return False  # hangs or is just ending; the job itself reports it
    log.warning("Service with a load error ended, new attempt")
    return await_end(path)


def service_start(wait: bool = True, started: list | None = None) -> bool:
    """Start the service in the background if it is not running; True as soon as it is
    reachable. Without wait the call returns right after the start (--prestart). started gets
    True appended if this call had to start it (timing point of the chain)."""
    path = socket_path()
    if _reachable(path) and not _quit_after_load_error(path):
        return True
    if started is not None:
        started.append(True)
    DEFAULT_LOG.parent.mkdir(parents=True, exist_ok=True)
    # Only here: the service alone writes there, and it holds its file until the end
    log_rotate(DEFAULT_LOG)
    with open(DEFAULT_LOG, "a", encoding="utf-8") as log_file:
        _service_process(log_file)
    if not wait:
        return True
    deadline = time.monotonic() + START_WAIT
    while time.monotonic() < deadline:
        if _reachable(path):
            return True
        time.sleep(0.2)
    return False


def _foreign_player() -> bool:
    """Whether a player holds the lock of this device right now and not the service: the answer of
    another computer or "Replay". The service itself stands in it as LOCK_HOLDER, also in the pause
    while the microphone is busy, in which nothing sounds; a player with its PID."""
    try:
        with open(LAST_PCM.with_name(LOCK), encoding="utf-8") as file:
            if file_lock.try_lock(file):
                return False  # free; closing gives it back
            return file.read().split()[:1] not in ([], [LOCK_HOLDER])
    except OSError:
        return False  # without a lock file no player has ever played here


def pause_command(action: str, as_json: bool = False) -> int:
    """--pause, --resume, --pause-toggle: switch and print the result as a sentence. Exit 1 if
    the pause did not begin although it should, or the service does not reply. as_json prints
    pause, reason (as in the protocol) and error instead of the sentence, with the same exit: that
    is how the Mac app tells "nothing to pause" from an error. pause is null if the service did not
    say it."""
    def end(rc: int, sentence: str, pause: bool | None = None, reason: str = "") -> int:
        if rc:
            log.error("%s", sentence)
        if as_json:
            print(json.dumps({"pause": pause, "reason": reason, "error": sentence if rc else ""},
                             ensure_ascii=False))
        elif not rc:
            print(sentence)
        return rc

    reply = {"ok": True, "pause": False, "reason": "already" if action == "off" else "empty"}
    if _reachable(socket_path()):
        try:
            reply = send({"cmd": "pause", "action": action})
        except (OSError, ValueError) as e:
            return end(1, f"Service does not reply: {str(e) or type(e).__name__}")
    if not reply.get("ok"):
        error = str(reply.get("error") or "unknown error")
        if error.startswith("Unknown command"):
            error = ("The running service does not know the pause yet, speak.sh --quit "
                     "restarts it")
        return end(1, error)
    pause, reason = bool(reply.get("pause")), str(reply.get("reason") or "")
    # The service knows only its own jobs
    if reason == "empty" and not WINDOWS and _foreign_player():
        reason = "foreign"
    if reason == "empty":
        return end(1, "Nothing is sounding or waiting right now that could be paused", pause, reason)
    if reason == "foreign":
        return end(1, "Another computer or \"Replay\" is playing here right now, the pause does "
                      "not stop that", pause, reason)
    if pause:
        return end(0, f"Paused. After {HAND_MAX / 60:g} minutes the pause ends by itself, "
                      "waiting answers then count as missed.", pause, reason)
    return end(0, "Nothing is paused." if reason == "already" else "Speaking on.",
               pause, reason)


def main() -> int:
    parser = argparse.ArgumentParser(description="Qwen3-TTS speech service: speak text right away")
    parser.add_argument("text", nargs="?", help="text to speak; if it is missing or -, it "
                                                "comes from stdin")
    parser.add_argument("-v", "--voice", default=qwen.DEFAULT_VOICE,
                        help=f"voice from voices/ or {qwen.OWN_VOICES} "
                             f"(default: {qwen.DEFAULT_VOICE})")
    parser.add_argument("-t", "--tempo", type=float, default=DEFAULT_TEMPO,
                        help=f"speaking tempo 0.5 to 2.0 (default: {DEFAULT_TEMPO})")
    # No short form: -l means --list in narrate.sh
    parser.add_argument("--louder", type=float, default=0.0, metavar="DB",
                        help=f"voice 0 to {MAX_LOUDER:g} dB louder, with limiter "
                             "(default: 0; against music in the background about 8)")
    parser.add_argument("--keep-breath", action="store_true", help="do not attenuate breathing")
    parser.add_argument("--wait", action="store_true",
                        help="return only when the text has been spoken, and show timings")
    parser.add_argument("--deliver", action="store_true",
                        help="do not play the audio but write it as 16-bit PCM (24 kHz, mono) "
                             "to stdout, say for a player on another device")
    parser.add_argument("--file", action="store_true",
                        help="do not play the audio but store it as MP3 (else as WAV) under "
                             f"{FILE_DIR} and print the path")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--stop", action="store_true", help="abort the output, empty the queue")
    group.add_argument("--status", action="store_true", help="show the state of the service")
    group.add_argument("--pause", action="store_true",
                       help="pause what is sounding and waiting here; it ends after "
                            f"{HAND_MAX / 60:g} minutes")
    group.add_argument("--resume", action="store_true",
                       help="after --pause speak on with the started sentence")
    group.add_argument("--pause-toggle", action="store_true",
                       help="--pause or --resume, depending on what applies right now")
    group.add_argument("--quit", action="store_true", help="end the service")
    group.add_argument("--prestart", action="store_true",
                       help="start the service if it is not running and return at once; "
                            "the model loads while the caller keeps working")
    group.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    # Projects muted for a while, for the hook script of a device with SPEAK_REMOTE
    group.add_argument("--projects", action="store_true",
                       help="projects of the last 24 hours and muted projects as JSON")
    group.add_argument("--project-mute", nargs=2, metavar=("NAME", "DEADLINE"),
                       help="project muted until DEADLINE (seconds since 1970)")
    group.add_argument("--project-unmute", metavar="NAME", help="project unmuted again")
    group.add_argument("--projects-unmute", action="store_true",
                       help="all projects unmuted again")
    group.add_argument("--project-solo", nargs="+", metavar="NAME [DEADLINE]",
                       help="project into the solo, with DEADLINE (seconds since 1970) for all, "
                            "else with the running deadline")
    group.add_argument("--project-solo-off", metavar="NAME", help="project out of the solo")
    group.add_argument("--solo-off", action="store_true", help="end solo")
    parser.add_argument("--source", default="",
                        help="ID of the caller, such as a session; --stop with --source "
                             "aborts only its jobs")
    parser.add_argument("--else-current", action="store_true",
                        help="with --stop --source: if the source has nothing running, abort "
                             "the running job of another source; prints what was hit "
                             "(own, current, none)")
    parser.add_argument("--announce", default="",
                        help="with --source: sentence put in front when another source spoke "
                             "last, such as \"From project X.\"")
    parser.add_argument("--priority", action="store_true",
                        help="queue ahead of the waiting jobs of other sources (for questions and "
                             "approvals); a running answer finishes before it. After "
                             "claude_speak.py let-finish off it pauses after the running sentence "
                             "if the service plays it itself, and the rest follows afterwards")
    parser.add_argument("--selected", action="store_true",
                        help="text you have selected in another program: sounds at once, also "
                             "when muted and without headphones; what is sounding ends, "
                             "questions follow afterwards. The call joins line breaks and leaves "
                             "out web addresses. The same text once more ends the reading. "
                             "Prints what happened (accepted, ended). With --stop: end only this "
                             "text (ended, none)")
    parser.add_argument("--supersede", type=int, default=0, metavar="MS",
                        help="with --source: end priority jobs of this source that came into "
                             "being before MS (epoch milliseconds, such as the start of the "
                             "hook); a question is done when the session moves on")
    parser.add_argument("--subagent", action="store_true",
                        help="approval of a subagent: --supersede without --subagent does not end "
                             "it, because the subagent may still be waiting")
    parser.add_argument("--interim", type=int, default=0, metavar="MS",
                        help="with --source: interim sentence that came into being at MS (epoch "
                             "milliseconds); as long as it is not sounding, it is dropped once "
                             f"the source has moved on, and after {INTERIM_MAX} s")
    parser.add_argument("--until-result", default="", metavar="ID",
                        help="with --transcript: end the job as soon as the result of the tool "
                             "call ID stands there, such as the answer to a question; not with "
                             "--deliver and --file")
    parser.add_argument("--id-from", default="", metavar="FILE",
                        help="instead of --until-result: ID stands in FILE, maybe only later, "
                             "while the job is already sounding")
    parser.add_argument("--transcript", default="", metavar="FILE",
                        help="transcript of the session for --until-result and --id-from")
    parser.add_argument("--success-only", action="store_true",
                        help="with --until-result: a result with an error does not end the "
                             "job")
    parser.add_argument("--result-from", type=int, default=0, metavar="MS",
                        help="with --until-result: only a result from MS (epoch milliseconds) on "
                             "ends the job, such as from the start of the hook on; one with an "
                             f"error from {REJECTION_LEAD} s before on")
    parser.add_argument("--history-id", default="", metavar="ID",
                        help="entry in the history of the hook script that the service notes as "
                             "missed if the job expires in a pause")
    parser.add_argument("--fixed", default="", metavar="PART",
                        help="fixed part of the text, such as the start of an approval: the "
                             "service plays it from the stock once it is computed")
    parser.add_argument("--json", action="store_true",
                        help="with --pause, --resume and --pause-toggle: the result as JSON "
                             "(pause, reason, error), for the Mac app")
    parser.add_argument("--idle", type=float, default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.json and not (args.pause or args.resume or args.pause_toggle):
        parser.error("--json works only with --pause, --resume and --pause-toggle")
    if args.selected and (args.deliver or args.file or args.wait or args.priority
                          or args.interim or args.supersede or args.fixed):
        parser.error("--selected does not work together with --deliver, --file, --wait, "
                     "--priority, --interim, --supersede and --fixed")
    if args.selected and args.stop and (args.source or args.else_current):
        parser.error("--stop --selected does not work together with --source and --else-current")

    logging.basicConfig(stream=sys.stderr, level=logging.WARNING,
                        format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    log.setLevel(logging.INFO)

    if args.serve:
        _log_detach()
        idle = args.idle if args.idle is not None else idle_default()
        successor = os.environ.pop(standstill.SUCCESSOR, "") == "1"
        rc = Service(socket_path(), idle).run(successor)
        # sounddevice ends PortAudio only when the interpreter exits; if it hangs there, the
        # process would stay up without socket and lock
        rest = threading.Timer(QUIT_REST, os._exit, (rc,))
        rest.daemon = True
        rest.start()
        return rc

    if (args.projects or args.project_mute or args.project_unmute is not None
            or args.projects_unmute or args.project_solo or args.project_solo_off is not None
            or args.solo_off):
        return projects_command(args)

    if args.prestart:
        # For the hook that starts the service while Claude is still writing: a job only comes
        # with the answer, and without a job the service ends after the idle time
        try:
            service_start(wait=False)
        except OSError as e:
            log.error("Service cannot be started: %s", e)
            return 1
        return 0

    if args.quit:
        return quit_service(socket_path())

    if args.pause or args.resume or args.pause_toggle:
        return pause_command("on" if args.pause else "off" if args.resume else "toggle", args.json)

    if args.stop or args.status:
        else_current = args.stop and args.else_current
        if not _reachable(socket_path()):
            if args.status:
                print(json.dumps({"ok": True, "state": "off"}))
            elif else_current or args.selected:
                print("none")
            return 0
        request = {"cmd": "stop" if args.stop else "status", "source": args.source}
        if else_current:
            request["else_current"] = True
        if args.stop and args.selected:
            request.update({"source": SELECTED_SOURCE, "selected": True})
        try:
            reply = send(request)
        except (OSError, ValueError) as e:
            log.error("Service does not reply: %s", e or type(e).__name__)
            return 1
        if args.status:
            print(json.dumps(reply, ensure_ascii=False, indent=2))
        elif else_current:
            # A service that started before the update does not know the field
            print(reply.get("hit", "unknown"))
        elif args.selected:
            print(reply.get("selected", "none"))
        return 0 if reply.get("ok") else 1

    if args.deliver + args.wait + args.file > 1:
        log.error("--wait, --deliver and --file exclude each other")
        return 1
    if (args.until_result or args.id_from or args.transcript or args.success_only
            or args.result_from):
        # Otherwise the watching would be missing silently, and the caller would not notice
        if args.until_result and args.id_from:
            log.error("--until-result and --id-from exclude each other")
            return 1
        if not ((args.until_result or args.id_from) and args.transcript):
            log.error("--until-result (or --id-from) and --transcript only work together; "
                      "--success-only and --result-from need both")
            return 1
        if args.deliver or args.file:
            log.error("--until-result does not work with --deliver or --file")
            return 1
    if not 0.5 <= args.tempo <= 2.0:
        log.error("Tempo %s is not between 0.5 and 2.0", args.tempo)
        return 1
    if not 0.0 <= args.louder <= MAX_LOUDER:
        log.error("Louder %s is not between 0 and %g dB", args.louder, MAX_LOUDER)
        return 1
    if args.voice not in voices():
        log.error("Unknown voice: %s (available: %s)", args.voice, ", ".join(voices()))
        return 1
    text = sys.stdin.read() if args.text in (None, "-") else args.text
    if args.selected:
        if len(text) > SELECTED_MAX:
            log.error("The text is too long (%d characters, at most %d)", len(text),
                      SELECTED_MAX)
            return 1
        # An error here ends with 1 and its reason instead of speaking the text unprepared
        import pdf_to_text
        text = pdf_to_text.prepare_selected_text(text)
    if not text.strip():
        log.error("No text")
        return 1
    interim = args.interim
    if args.deliver and not interim and re.fullmatch(r"[0-9]{1,15}",
                                                     os.environ.get(INTERIM_VARIABLE, "")):
        interim = int(os.environ[INTERIM_VARIABLE])
    # Mark of a finished answer (only the stop branch of the hook script sets it, over ssh as
    # env in front). If its project is muted, the call does not even accept it, before the
    # service starts; the caller notes it with MUTED_PROJECT_RC in the history
    project = " ".join(os.environ.get(PROJECT_VARIABLE, "").split())
    if args.selected:
        project = ""  # no answer of a session: muted projects and solo do not apply
    if project and not args.file and _project_muted(project):
        log.info("Project %s is muted, job not accepted", project)
        if args.deliver:
            note_foreign_job(text, args.voice, args.source, args.announce, project,
                             SILENT_PROJECT, interim > 0)
        return MUTED_PROJECT_RC
    # Project of every announcement of a session, for solo (speak_out in the hook script, over ssh
    # as env in front). A hook without solo sends only the mark above; then that applies, and the
    # answer ends with MUTED_PROJECT_RC, which it knows
    with_origin = "" if args.selected else " ".join(
        os.environ.get(ORIGIN_VARIABLE, "").split())
    origin = with_origin or project
    solo_rc = SOLO_RC if with_origin else MUTED_PROJECT_RC
    if origin and not args.file and _solo_silences(origin):
        log.info("Project %s is not in the solo, job not accepted", origin)
        if args.deliver:
            note_foreign_job(text, args.voice, args.source, args.announce, origin,
                             SILENT_SOLO, interim > 0)
        return solo_rc
    newly_started: list = []
    try:
        started = service_start(started=newly_started)
    except OSError as e:
        log.error("Service cannot be started: %s", e)
        return 1
    if not started:
        log.error("Service not reachable, see %s", DEFAULT_LOG)
        return 1
    request = {"cmd": "speak", "text": text, "voice": args.voice, "tempo": args.tempo,
               "louder": args.louder, "source": args.source, "announce": args.announce,
               "keep_breath": args.keep_breath}
    # ID of the hook script for the timing points of the chain; the service checks it itself
    chain = os.environ.get(CHAIN_VARIABLE, "").strip()
    if chain:
        request["chain"] = chain
        request["chain_service_started"] = bool(newly_started)
        request["chain_send_ms"] = _ms_epoch()
    if args.priority:
        request["priority"] = True
    if args.selected:
        request["selected"] = True
    if args.supersede > 0 and args.source:
        request["supersede"] = args.supersede
    if args.subagent:
        request["subagent"] = True
    if args.history_id:
        request["history_id"] = args.history_id
    if interim > 0 and args.source:
        request["interim"] = interim
    if args.transcript:
        if args.id_from:
            request["id_file"] = os.path.abspath(args.id_from)
        else:
            request["result_id"] = args.until_result
        request["result_file"] = os.path.abspath(args.transcript)
        request["success_only"] = args.success_only
        request["result_from"] = max(0, args.result_from)
    if args.fixed.strip():
        request["fixed"] = args.fixed
    if project and not args.file:
        request["project"] = project
    if origin and not args.file:
        request["origin"] = origin
    if args.deliver:
        entry_id = note_foreign_job(text, args.voice, args.source, args.announce, origin,
                                    interim=interim > 0)
        counted: list = []
        begin = time.monotonic()
        try:
            if os.environ.get(WHOLE_VARIABLE) == "1":
                sound = whole_fetch(request)
                if sound is None:
                    return 1
                sys.stdout.buffer.write(sound)
                sys.stdout.buffer.flush()
                return 0
            rc = receive(request, sys.stdout.buffer, counted)
        except (OSError, ValueError) as e:
            log.error("Service does not reply: %s", e)
            return 1
        # Without audio, and the project is muted now or not in the solo: the service dropped the
        # queued job when taking it (_project_silent). The caller notes it as above
        if rc == 0 and project and not sum(counted) and _project_muted(project):
            log.info("Project %s is muted, job dropped in the queue", project)
            _foreign_silent_note(entry_id)
            return MUTED_PROJECT_RC
        if rc == 0 and origin and not sum(counted) and _solo_silences(origin):
            log.info("Project %s is not in the solo, job dropped in the queue",
                     origin)
            _foreign_silent_note(entry_id, SILENT_SOLO)
            return solo_rc
        if (rc == 0 and not sum(counted)
                and time.monotonic() - begin >= _delivery_deadline(text.strip())):
            # This long a delivery waits without any audio only in a pause (_delivery_deadline)
            log.info("Job expired in a pause of the service")
            _foreign_silent_note(entry_id, SILENT_PAUSE)
            return PAUSE_RC
        return rc
    if args.file:
        try:
            path = file_write(request)
        except (OSError, ValueError) as e:
            log.error("File not produced: %s", e)
            return 1
        if path is None:
            return 1
        print(path)
        return 0
    try:
        reply = send({**request, "wait": args.wait},
                     timeout=None if args.wait else 10.0)
    except OSError as e:
        log.error("Service does not reply: %s", e)
        return 1
    if not reply.get("ok"):
        log.error("%s", reply.get("error", "unknown error"))
        return 1
    if args.selected:
        if reply.get("selected") not in ("accepted", "ended"):
            log.error("The running service is older than this state and only queues the text at the "
                      "end; speak.sh --quit restarts it")
            return 1
        # Only now: if the service rejects, playing the missed answers goes on. What it queued
        # meanwhile, its process takes along when it sees the mark
        _missed_end()
        # The Mac app then confirms the click with a sound (Identity.selectedLoading)
        print(reply["selected"] + (", model loading" if reply.get("loading") else ""))
    if args.wait:
        result = reply.get("job") or {}
        print(json.dumps(result, ensure_ascii=False))
        if result.get("error"):
            log.error("%s", result["error"])
            return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
