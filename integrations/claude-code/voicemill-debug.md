---
description: "Troubleshooting when the voice of voicemill stays silent: checks mute switch, microphone pause, output and speech service, restarts a hanging service and names the cause in one sentence."
argument-hint: "[what you noticed, such as \"nothing since 23:54\"]"
disable-model-invocation: true
---

# voicemill does not speak

The call is the order for this troubleshooting, including the restart of a hanging service. Begin
at once, do not ask back. `$ARGUMENTS` describes what was noticed; without it, it is about the last
few minutes.

Steps 1 and 2 only read. Something changes only in step 3, and only if the service really hangs.

## 1. Read

`<REPO>` is the folder of voicemill. This file lies there under
`integrations/claude-code/voicemill-debug.md`; `readlink -f ~/.claude/commands/voicemill-debug.md`
returns the target, `<REPO>` is the part before it. If the file is a copy, `<REPO>` stands in
`~/.claude/settings.json` in the stop hook, before `/integrations/claude-code/claude_speak.py`.

Call both at the same time. `check` also asks the other devices and takes a few seconds:

```bash
python3 <REPO>/integrations/claude-code/claude_speak.py check
```

```bash
<REPO>/speak.sh --status; tail -n 400 ~/Library/Logs/voicemill/speech_service.log | grep -E '^[0-9:]{8} ' | tail -n 25 | cut -c1-700
```

On Linux the log is in `~/.local/state/voicemill/speech_service.log`. Only if the table below points
to the output device or its volume, on macOS also:

```bash
osascript -e 'get volume settings'; system_profiler SPAudioDataType | grep -B 8 'Default Output Device: Yes'
```

`missing value` means that the device controls its volume itself.

## 2. Determine the cause

From top to bottom, the first line that fits applies. Name further findings in the report.

| Sign | Cause | What to do |
|---|---|---|
| `Compute` with `ERROR: Service with error` | The service cannot speak, the text behind it says why | Name the message. The next job starts it again. With `No Metal device` it was started in a sandbox: step 3b |
| `Output` with `Core Audio has not responded since …`, `"core_audio"` names `"hung": true` | Core Audio hangs; other devices still get their answers | Do not restart the service, that does not help. Go on with "Core Audio hangs" under step 4 |
| `Compute` with `no answer`, or `"standstill"` is not `null`, or `"output"` names `"hung": true` | The service hangs | Step 3 |
| `Received` in the log, but no line `Job` for it for more than a minute, `"speaking": true` and the microphone free | The service hangs without reporting it (older state) | `--status` once more after 10 s; if it is unchanged, step 3 |
| `Output` with `Audio output failing` | The output device is missing or does not open | Name the device; if it is back, step 3b |
| `Mute` names this device | Muted globally | Do not lift it, name `/speak unmute` |
| `Mute` names the project or a solo without this project | This project is silent | Do not lift it, name `/speak unmute project` or `/speak solo off` |
| `Microphone` with `paused` | A program is recording, the service waits | Name the program; the answer comes afterwards |
| `Compute` with `paused by hand`, `"pause"` is not `null` | Someone switched on the pause | Do not lift it, name "Resume" in the menu of the app or `key-pause`; it ends after 30 minutes at the latest |
| `Headphones` with `everything here stays silent`, last line `Job` with `"reason": "silent"` | "Speak only with headphones" is on, and the output is not a pair of headphones | Do not lift it. Name the device, along with `headphones off`; if it is a pair of headphones after all, `headphones device-on` |
| `Volume` with 0 % | The slider of voicemill is at zero | Name `volume 100` |
| `Hooks` with `ERROR` | The answer does not reach the service | Name the missing entries, suggest `register` |
| `Device` names an idle time for this device with which it would not speak, or another device is more active | The answer went to another device | Name the device |
| Last line `Job` with `"reason": "done"` and `audio_s` above 0 | The service played, the sound got lost afterwards | Compare the output device (`output` in the line) with the default device, the volume of the system, then a program such as SoundSource that redirects the sound |
| `Compute` with `Service off` and no line `Received` from the time in question | No job arrived | Is the session in conversation mode? Name `/speak` |

`Output` with `restarted itself` is not an error: the service hung and has recovered. If that was at
the time in question, it is the cause; the trace is named in the line.

## 3. Hanging service

A service that reports the hang restarts itself after about 10 s and speaks what is waiting. If
`"standstill"` names less than 20 s, wait 15 s once and read the status again. If it is free
afterwards, go on with step 4.

**a) Save a trace** before the process is gone (macOS). After the restart the cause can no longer be
found:

```bash
D=~/Library/Logs/voicemill; PID=$(python3 -c 'import json,os; print(json.load(open(os.path.expanduser("~/Library/Caches/voicemill/speech_service.state")))["pid"])') && ps -p "$PID" -o command= | grep -q 'speech_service.py --serve' && sample "$PID" 2 -file "$D/hang_$(date +%Y-%m-%d_%H%M%S).txt" >/dev/null 2>&1; ls -t "$D" | grep '^hang' | head -n 1
```

If nothing comes, go on without a trace and say so in the report.

**b) Restart.** The command asks the service first and otherwise ends it hard, first with SIGTERM,
then with SIGKILL; that takes up to 20 s. Jobs that were waiting are lost.

```bash
<REPO>/speak.sh --quit; echo "Exit $?"
```

Exit 1 means: the service is still running. Then do not look for processes and end them yourself,
but quote the message.

## 4. Test sentence

Only after step 3, and not as long as this device is muted. The call starts the service; loading
takes a few seconds:

```bash
<REPO>/speak.sh --wait -t 1.0 "The voice is back."
```

If that fails in a sandbox (`No Metal device`), name the command for the terminal. The output must
have `"aborted": false` and `audio_s` above 0. That proves that the sound reached the device, not
that someone heard it. If the service hangs again, do not restart it once more: then Core Audio
itself probably hangs.

**Core Audio hangs.** Only the user can restart it, Claude runs none of these commands. The report
names them in this order:

1. Look whether macOS is waiting for a permission, for the microphone for instance. Core Audio can
   be waiting for that too.
2. In the menu of the Mac app "Restart Core Audio …", or in the terminal `sudo killall coreaudiod`.
   Both cut off running calls and recordings.
3. Only if the message stays after that: `sudo killall -9 coreaudiod`.

After that the service speaks on by itself. If it no longer reports a hang and it stays silent all
the same, restart SoundSource or a similar program.

## 5. Report

The first sentence names the cause: "The voice was silent because …". If it is only likely, say
"probably". After that briefly what was changed (restart, otherwise nothing), where the trace lies
and what the user can do. If no line of the table fits, say so and quote the most conspicuous line
from `check` or the log.

Trace and log name paths and programs of this computer. They stay there and go into no repository.
