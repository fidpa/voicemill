# Conversation mode for Claude Code

With `/speak` Claude Code reads out every answer in a short version written for the ear,
locally with the voices of this repo and without a cloud. The written answer with tables,
code and paths stays in the window. A new input lets the running answer finish speaking;
"Shh" as the only input aborts it.

Ported from Stimmwerk. Measurements on this page were taken with Stimmwerk and its German
voices unless they say otherwise.

## How the parts work together

| Part | File | Task |
|---|---|---|
| Speech service | `speak.sh`, `tools/speech_service.py` | keeps the model loaded, speaks sentence by sentence, stop per session |
| Hook script | `claude_speak.py` | Stop: speech marker from the answer to `speak.sh`, on request over ssh and to the device used last; UserPromptSubmit: `--stop` on a stop word; StopFailure: announcement when an error of the API aborts the turn; SessionStart (optional): mode from the start; PreToolUse, PermissionRequest and Notification (optional): announcement when Claude asks or waits for an approval; MessageDisplay (optional): show the speech marker as a quote line in apps like T3 Code and speak an interim sentence before longer work; Stop and the announcements write every speech marker into the history, Stop also the whole answer; `replay --full`: the whole answer prepared for listening |
| Setup | `hook_setup.py` | `register`, `unregister`, `set` and `check`; all four are called through `claude_speak.py`, which needs the file next to it |
| Command | `speak.md` | `/speak` turns the mode on, `/speak file` switches to audio files in the answer, `/speak off` turns it off again; `/speak full` lets Claude speak the last answer once in detail |

In conversation mode Claude writes an HTML comment `<!-- speak: … -->` at the end of every
answer. Only this text is spoken. Without `/speak` there is no marker, and the hooks do
nothing. The rules for the spoken version (length, sentence structure, writing out numbers)
are in `speak.md`.

**Not together with Stimmwerk on one device.** The two projects use different files, sockets
and variables and therefore share no lock. With the hooks of both on one device, answers would
play over each other, and two services would each hold a model in memory. Register the hooks
of only one of them per device.

## Requirements

- Mac with Apple Silicon, Linux with an NVIDIA card or Windows 11 with a Vulkan card
  (experimental), as for the rest of the repo (without a suitable card: remote mode, below;
  Windows: "On Windows")
- `./setup.sh` run once
- Claude Code with hooks (stop hooks get the answer text in the field `last_assistant_message`);
  for `--display` version 2.1.152 or later (hook MessageDisplay)

## Setup

**1. Check the service**, in the repo folder:

```bash
./speak.sh --wait -v colleague -t 1.0 --louder 8 "The speech service is working."
```

The first call loads the model and therefore takes longer. Beforehand, with progress:
`.venv/bin/python tools/models.py load` (about 3 GB; `check` instead of `load` shows whether
everything is there, without asking the network). If you abort, the next call loads the started
file again; Hugging Face does not resume a file.

**2. Register the hooks and link the command, with one command**, in the repo directory:

```bash
.venv/bin/python integrations/claude-code/claude_speak.py register
```

The command shows what it would enter in `~/.claude/settings.json` and where it would link
`speak.md` (on Windows copy, see "On Windows"), and names a check value. It changes nothing. It
writes only with
`--apply <check value>` and the same options, and only if file and link are still as they were
when shown; Claude Code writes the file itself in between. The command checks that once more right
before writing, also without a check value, and stops on a mismatch. Before writing it puts a backup
`settings.json.voicemill-<date>-<time>` next to it (permissions 600, the last five stay). If
`settings.json` is a symlink, say from a repo with dotfiles, it writes its target, and the link
stays. Running sessions usually take over changed hooks at once
([hook docs](https://code.claude.com/docs/en/hooks.md)), otherwise start a new one.

| Option | Effect |
|---|---|
| `--always-on` | also the SessionStart hook (see "Optional: always on" below) |
| `--announce-waiting` | also the hooks PreToolUse, PermissionRequest and Notification (see "Optional: notice when Claude waits") |
| `--display` | also the hook MessageDisplay (see "Show the speech marker in apps" and "Interim sentence") |
| `--switch` | switch entries of another installation (a second clone, the Mac app) to this one; without the option the command reports them as a conflict and changes nothing |
| `--apply [CHECK_VALUE]` | write; without a check value with the state at the call |
| `--json` | result as JSON, for the Mac app |

Registered are the Python and the script of this installation, with a guard in front: if one of
the two is missing, say after deleting or moving the directory, the hook ends quietly instead of
reporting an error with every input. Own entries without this guard, say registered by hand,
get it afterwards; the command behind it stays as it is. If `python3` stands there without a path,
the guard looks for it in the search path. A wrong subcommand, such as `Stop` instead of `stop`, is
corrected; if the entry calls something else as well, `register` reports it as a conflict. Other
hooks and fields such as `async` stay as they are. `--switch` replaces Python and script in a foreign
entry and corrects the subcommand too; a prefix such as `SPEAK_DEVICES='here macbook'`, an `env` or
`cd x &&` in front stay. If two entries stand there for the same event, one stays, otherwise every
answer would speak twice.
`unregister` (also only with `--apply`) takes the entries and the link of this installation out
again. An entry that calls something besides this script (`afplay x && … stop`) neither command
removes; they report it as a conflict.

By hand it goes like this, in `~/.claude/settings.json` under `hooks`; existing entries stay.
Replace `<REPO>` by the absolute path of this repo:

```json
"hooks": {
  "Stop": [{"hooks": [{"type": "command", "async": true,
    "command": "<REPO>/.venv/bin/python <REPO>/integrations/claude-code/claude_speak.py stop"}]}],
  "UserPromptSubmit": [{"hooks": [{"type": "command", "timeout": 10,
    "command": "<REPO>/.venv/bin/python <REPO>/integrations/claude-code/claude_speak.py prompt"}]}],
  "StopFailure": [{"hooks": [{"type": "command", "async": true,
    "command": "<REPO>/.venv/bin/python <REPO>/integrations/claude-code/claude_speak.py abort"}]}]
}
```

With `--display` comes `"MessageDisplay": [{"hooks": [{"type": "command", "timeout": 2,
"command": "… claude_speak.py display"}]}]`, without `async`: Claude Code shows what the hook
prints.

`async` on the stop hook does not hold Claude Code up while the job is handed over.
StopFailure is not required, but `register` always registers it (see "Abort by an error"); if a
prefix such as `SPEAK_REMOTE=…` stands before the stop hook, StopFailure gets the same.

**Abort by an error.** If a turn ends with an error of the API, say at the usage limit, the hook
StopFailure runs instead of Stop, and without it everything would stay silent. `abort` then
speaks a fixed sentence by the field `error` and names what to do:

| `error` | Spoken |
|---|---|
| `rate_limit` with a time (subscription limit) | "The five-hour limit is reached. It continues at eleven forty PM.", the same for the weekly limit |
| `rate_limit` otherwise | "Claude stopped at the usage limit. When it continues is in the window." |
| `server_error` (also overload and a dropped connection) | "Claude stopped because of an error of the API. Write on, and Claude tries again." |
| `max_output_tokens` | "Claude's answer got too long and broke off. Write on, and Claude continues." |
| login, account, billing | "Claude stopped, there is a problem with the login or the account. The details are in the window." |
| all others | "Claude stopped with an error. The details are in the window." |

The hook never speaks the error text itself; from it, it reads only the time of the limit from
the English wording ("You've hit your 5-hour limit · resets 11:40pm"); if it does not match, the
general sentence comes. If a marker stood in the turn before the error that has not sounded yet,
it comes first. StopFailure often comes several times: for internal helper requests of Claude
Code with the same session ([issue 91419](https://github.com/anthropics/claude-code/issues/91419)),
and a limit hits all sessions within minutes. A limit and an error of the account therefore
sound once in ten minutes for all sessions, the others once per session; a new input releases
the session again. Every abort writes a line `Abort by error …` to `playback.log`, with
"announced" or the reason why it stayed silent. It speaks the sentence only in conversation mode
`on`.

Measured in Stimmwerk on 2026-12-02 with Claude Code 2.1.334 against a rebuilt server of the
API: in the mode of the Agent SDK (T3 Code and other interfaces) StopFailure comes instead of
Stop, Notification does not come; 429 gives `rate_limit`, 529 `server_error`, 400 `unknown`.
With `claude -p` Claude Code ends the hook before Python starts
([issue 101420](https://github.com/anthropics/claude-code/issues/101420)), there an abort stays
silent. StopFailure exists since Claude Code 2.1.78.

**Optional: always on.** A third hook makes every session start in conversation mode, without
`/speak`; `/speak off` turns it off for the session:

```json
"SessionStart": [{"hooks": [{"type": "command",
  "command": "<REPO>/.venv/bin/python <REPO>/integrations/claude-code/claude_speak.py start"}]}]
```

It prints the section "Otherwise: turn the mode on" from `speak.md` as context, about 1,000
tokens per session (measured in Stimmwerk). SessionStart also fires when a session is resumed
(`--resume`, `--continue`), after `/clear` and after compaction. Without a call of `/speak`
every session therefore speaks, also sessions that work in the background; the hook does not
recognize them.

The UserPromptSubmit hook records the mode that `/speak` sets per session in a file
(`voicemill/mode/` under `XDG_RUNTIME_DIR`, otherwise `~/.cache`; the next write clears away
files older than 30 days). On compaction and on resume the session ID stays the same, and the
SessionStart hook prints the recorded mode: after `/speak off` no context, after `/speak file`
the section "With file" together with the rules "Brief", "Natural" and "When it is up to you".
At the first start of
a session the SessionStart hook creates the file with "on". A fork (`--fork-session`,
`/branch`, `/fork`, a session that moves to the background) gets a new session ID, but its
transcript contains the history of the original session; the hook then reads the mode from
there. The same happens on resume and compaction when the file is missing. After `/clear` a
new session begins, and the sound is on again.

If you abort `/speak off` with Esc while Claude is already answering, the call stays in the
history and the file matches it. If you abort while the hooks are still checking the input, it
does not reach Claude ([hook docs](https://code.claude.com/docs/en/hooks.md#userpromptsubmit));
if the hook has already written the file in these milliseconds, it counts anyway. Then enter
`/speak` or `/speak off` once more.

If a service starts Claude without a user and loads the user's settings while doing so (a bot
via the Agent SDK with `settingSources: ["user", …]`, a scheduled `claude -p` without
`--setting-sources`), it sets `SPEAK_OFF=1`. Then all hooks of this script do nothing, for
example in a systemd unit with `Environment=SPEAK_OFF=1`. Claude Code passes its environment on
to the hooks ([hook docs](https://code.claude.com/docs/en/hooks.md#common-input-fields)). If a
bot in the Agent SDK sets the option `env` itself, it replaces the environment completely; then
`SPEAK_OFF` must be there. If the service does not load the user's settings at all
(`--setting-sources project`), no hook of the user reaches it, but it then also loses their
permissions and MCP servers.

**Optional: notice when Claude waits.** If Claude asks a question or waits for an approval,
there is no answer and therefore nothing to speak. Three hooks then announce what Claude is
waiting for; `register --announce-waiting` registers all three:

| Hook | Subcommand | When | Spoken |
|---|---|---|---|
| PreToolUse, matcher `AskUserQuestion\|ExitPlanMode` | `question` | at once on the call | "Claude asks: Which color? First: Red, recommended. Second: Blue."; for the plan "Claude would like to have the plan approved." |
| PermissionRequest | `approval` | at once when a dialog appears | "Claude is waiting for your approval for a command: Run the tests." |
| Notification, matcher `permission_prompt\|elicitation_dialog\|elicitation_url_dialog` | `notification` | after about six seconds | "Claude is waiting for your approval.", for a form of an MCP server "Claude is waiting for your input." |

```json
"PreToolUse": [{"matcher": "AskUserQuestion|ExitPlanMode",
  "hooks": [{"type": "command", "async": true,
    "command": "<REPO>/.venv/bin/python <REPO>/integrations/claude-code/claude_speak.py question"}]}],
"PermissionRequest": [{"hooks": [{"type": "command", "async": true,
    "command": "<REPO>/.venv/bin/python <REPO>/integrations/claude-code/claude_speak.py approval"}]}],
"Notification": [{"matcher": "permission_prompt|elicitation_dialog|elicitation_url_dialog",
  "hooks": [{"type": "command", "async": true,
    "command": "<REPO>/.venv/bin/python <REPO>/integrations/claude-code/claude_speak.py notification"}]}]
```

In remote mode and with device choice (below) they need the same variables in front of the
command as the stop hook. All three run asynchronously and decide nothing: they print nothing,
an approval stays with the user.

**What comes when, measured in Stimmwerk on 2026-12-02** in T3 Code (Agent SDK) and in the
terminal: for a question PreToolUse comes at once, PermissionRequest for the same question 60 to
130 ms after it and Notification after about six seconds. Without coordination it would sound
three times. Therefore `approval` leaves out question and plan, and `notification` stays silent
at `permission_prompt` if `question` or `approval` announced within the two minutes before
(directory `announced` next to `mode`, a new input deletes the record). The text with the marker
before the call Claude Code writes into the transcript with a delay; when PreToolUse was called,
it was not there yet. `question` therefore waits up to three seconds until the call is in the
transcript, `approval` at most one; if it is still not there then, they speak without the marker,
and `notification` speaks the marker alone afterwards. The shorter deadline has a reason: Claude
Code writes an answer only when it is complete, and already asks for its first commands before that
(measured in Stimmwerk on 2026-12-24 with Claude Code 2.1.356). An approval thus often came only
after the full three seconds. A question stands at the end of the answer and waits 0.1 seconds at
the median.
An approval from a subagent is never there but in the subagent's own transcript
(`<session>/subagents/agent-*.jsonl`); `approval` also searches the five latest of them and
stops waiting as soon as the call is there. If only an earlier identical one stands there, it still
waits for its own for at most half a second. On 2026-12-07 156 of 163 spoken approvals came from
subagents (measured on Stimmwerk), and until then each waited the full three seconds.
If Claude Code names the subagent (`agent_id`), only its own transcript counts, also that of a
workflow (`<session>/subagents/workflows/<run>/agent-*.jsonl`).
PermissionRequest does not come for commands that run without a dialog: in the mode `auto` six of
them stayed without a call. But it also comes for commands that Claude Code rejects itself. An
unanswered question did not go on by itself after more than two minutes.
Claude Code fires Notification when an approval has been waiting for about six seconds; in the terminal every key
press postpones the deadline, in interfaces based on the Agent SDK not
([hook docs](https://code.claude.com/docs/en/hooks.md#notification)). If only Notification is
registered, it says "Claude has a question for you." for a question, without the question.

**What the announcement contains.** `question` speaks the first question with numbered options,
so that you can answer with the number key. A question over 120 characters it does not speak,
only its topic from the field `header`: "Claude asks about Color.", without a topic "Claude has a
question for you." The marks "(SC)" and "(MC)" at the end of a question it does not speak. While
a question sounds, the answers of other sessions wait; in Stimmwerk from 2026-12-08 to
2026-12-18 questions sounded with a median of 29 s, and 40 % of the waiting time in the service
lay behind them. With more than four options it says "The options are in the window." instead
of them, for further questions their number. If the announcement is longer than 400 characters,
it speaks "Claude has a question for you."
`approval` names what the approval is for (command, file, web page, tool of an MCP server) and
the description Claude passes along with the call, up to 150 characters. The command, a path or
an address it never speaks.

**Credentials.** If the text of an announcement or a speech marker looks like credentials (keys
such as `sk-…` or `ghp_…`, `Bearer` with a value, a private key, a name such as `password:` or
`DB_PASSWORD=` with a value of eight or more characters that contains a digit, long hex or Base64
strings), the hook speaks the fixed sentence instead:
"Claude has a question for you.", for an approval the sentence without the description, for an
answer "Done, the answer is in the text." Such a marker does not go into the history, a line in
`playback.log` notes it; after `/speak full` the sentence thus replaces the whole long version.
`replay --full` checks per paragraph, heading, list and table, including what stands in backticks,
and leaves out only what looks suspicious ("A paragraph is left out."). The patterns are a list of known forms; what resembles none of them the
hook speaks.

All three speak only when the session is in conversation mode. They read that from the file of
the UserPromptSubmit hook (above), and only without it from the transcript: there the last call
of `/speak` (without `mute`, `unmute` and `full`, which do not change the mode) or the context
of the SessionStart hook counts. After `/speak off` and `/speak file`
they stay silent. Limit of the fallback: the format of the transcript is not documented, and if
it changes, the announcement stays silent without the file. The notice after 60 seconds without
input (`idle_prompt`) `notification` does not speak, it would otherwise follow every spoken
answer.

Before a question the answer with its marker is often already in the text, but the turn ends
only after the user's answer. Up to voicemill 0.1.1 only the fixed sentence sounded, and the
marker before it was lost. Now the hook looks in the end of the transcript for the last marker
since the last input and speaks it before its sentence; `question`, `approval`, `notification`
and `abort` do that. They record per session what they have spoken (directory `spoken` next to
`mode`): a second notice in the same turn does not repeat the marker, and the stop hook stays
silent if no new text with a marker came after the question. A new input deletes the record
(prompt hook), so an identical marker in the next turn sounds again. Without a `session_id` they
record nothing and are more likely to speak the marker twice. The rule for it is in `speak.md`
("Before a question"). The entry with the text is in the transcript before the notice arrives:
in Stimmwerk on 2026-11-28 it was there six seconds earlier.

**3. Link the command** (`register` already does this for all projects), by hand for all
projects or for one only:

```bash
ln -s <REPO>/integrations/claude-code/speak.md ~/.claude/commands/speak.md
ln -s <REPO>/integrations/claude-code/speak.md <PROJECT>/.claude/commands/speak.md
```

Optionally `/voicemill-debug` as well, the troubleshooting for when the voice stays silent;
`register` does not create this link:

```bash
ln -s <REPO>/integrations/claude-code/voicemill-debug.md ~/.claude/commands/voicemill-debug.md
```

A link instead of a copy: a `git pull` in this repo then brings hook script and command to the
same state. A running service keeps the old state until `./speak.sh --quit` ends it; the hook
takes over the next start.

## Use

| What | How |
|---|---|
| Conversation mode on | `/speak` |
| Conversation mode off | `/speak off` |
| Audio file in the answer instead of sound, say on a phone | `/speak file`; back with `/speak` |
| Abort the output | enter only a stop word: "Shh", "Shush", "Hush" or "Quiet", punctuation does not matter; Claude does not get it. Or `./speak.sh --stop` |
| All sessions on all devices silent, say for a meeting | `/speak mute`, with a deadline `/speak mute 1h` or `/speak mute until 17:30`; back with `/speak unmute`. Claude gets neither, see below |
| Stop hearing one project for a while, keep hearing the others | `/speak mute project 30m` for the project of this session, back with `/speak unmute project`; in the Mac app the menu "Projects". Questions, approvals and aborts come through, see below |
| Hear only one project for a while, new ones stay silent too | `/speak solo 2h` in a session of this project, `/speak solo` in another one adds its project; back with `/speak solo off`. In the Mac app ⌥ in the menu "Projects". From all other projects everything stays silent, including questions, see below |
| Hear the last answer in full, say when you are not at the screen | `/speak full`: Claude speaks it once in detail, up to about 600 words, tables as sentences; the mode stays. In mode off, in file mode, on a muted device or project only the hook answers. Without a turn of Claude: `replay --full` (see history) or in the Mac app ⌥ in the menu "History" |
| Hear what you missed while you were away or the device was muted | `/speak missed` or "Play missed answers" in the Mac app; "Shh" or Stop ends it entirely, see History. Everything since a point in time, also what already played: in the Mac app "History" > "Play everything from …" |
| Pause briefly and listen on later | `claude_speak.py key-pause` as a keyboard shortcut or "Pause" in the Mac app, see Pause by hand |
| Hear something only when you wear headphones, say in the office | `claude_speak.py headphones on` or "Speak only with headphones" in the Mac app; back with `headphones off`, see Only with headphones |
| Ask further | just type: the running answer finishes speaking, the next one follows |
| Questions of other sessions should interrupt a running answer | `claude_speak.py let-finish off` or switch off "Let answers finish" in the Mac app; back with `let-finish on`. The default is on, see below |
| The voice stays silent and the reason is unclear | `/voicemill-debug` (linked as above under 3.): checks mute switch, microphone pause, output and service, restarts a hanging service and names the cause |
| End the service | `./speak.sh --quit`; otherwise it ends 20 minutes after the last job (inputs without a spoken answer do not count; adjustable with `SPEECH_SERVICE_IDLE`) |

The mode applies per session.

**Marker of Stimmwerk:** The stop hook also reads `<!-- sprechen: … -->`, the marker of
[Stimmwerk](https://github.com/fidpa/stimmwerk), the German original. Whoever works on the code
of Stimmwerk with these hooks reads it there in docs, command and tests, and Claude then often
adopts it. It is still spoken with the voices of voicemill.

**What counts as a marker:** the last marker outside a code block that begins a line or ends the
answer. A marker in backticks, in a quote, in the middle of the text or in a code block is an
example and does not sound, say when Claude works on this repo and explains the marker. Measured
in Stimmwerk on 2026-12-02 on about 1,000 answers with a marker from one month: no real marker
stood otherwise, and four examples that would have sounded before stay silent. An open code
block reaches to the end of the answer, a marker behind it does not count then.

**Answer without a speech marker:** If Claude forgets the marker in conversation mode, say after
a long chain of tool calls, the stop hook says "Done, the answer is in the text." and writes a
line `Answer without speech marker` to `playback.log` (in the state directory like the mode
file). The lines show how often this happens. If the marker only stands there as an example, the
line reads `Speech marker only as an example (code block or mention)`, for an empty marker
`Empty speech marker`. In the modes `off` and `file` and in sessions for
which neither file nor transcript show conversation mode, it stays silent. It also stays silent
when Claude only pauses: if the stop hook reports running background tasks or a scheduled
wake-up (`background_tasks`, `session_crons`), the answer is an interim message, and that
carries no marker.

**Several sessions:** The service speaks answers from different sessions one after another. A
stop word aborts the output of its own session. If nothing runs for it, it hits the answer that
is playing right now, also from another session: you type "Shh" into the window with the focus,
but maybe another one spoke. Waiting answers of other sessions stay. When the speaking session
changes, the answer starts with the name of the project folder, such as "From Notes." for a
folder `notes`. `SPEAK_NAMES` (below) gives it another name.

**Questions and approvals first:** `question`, `approval` and `notification` with a fixed
sentence pass the job with `--priority` to the service (`speak.sh`, above). It comes before the
queued answers of other sessions and takes the queued answers of its own session along to the
front. What is sounding right now finishes first (next paragraph). The
open marker of the session, which sounds before the fixed sentence, belongs to the job with
priority too; a marker alone, say when `notification` speaks only it after an announcement, has
no priority, nor do `abort` and the stop hook. Limit: the priority applies only where the service
plays itself (without device choice, or the device choice picks `here`). In remote mode, on
another device of the device choice and on Windows the locks at the player order the sequence,
there it stays one after another.

**Let answers finish:** an answer that is sounding right now finishes, and the question or
approval of another session follows directly after it. The switch applies to all projects on this
device and works without a restart of the service:

```bash
python3 <REPO>/integrations/claude-code/claude_speak.py let-finish off   # let them interrupt
python3 <REPO>/integrations/claude-code/claude_speak.py let-finish on    # default
```

In the Mac app it is called "Let answers finish"; it lies as the file
`~/.cache/voicemill/let-finish-off`, which exists only in the state "off". With `let-finish off`
an answer of another session pauses after the sentence that is sounding. The rest follows after the
announcement, again with "From <Project>."; what is computed already but not yet audible the
service does not compute anew.

Measured in Stimmwerk from 2026-12-07 to 2026-12-26 on a Mac mini (M4 Pro): in 91 cases a question
or approval came in the middle of an answer of another session. Had that one finished, the
announcement would have come 12 seconds later at the median, 97 in the longest case. With
interruption it sounded there on 2026-12-02 4.4 to 4.6 seconds after it arrived, on an M1 Mac after
11 seconds instead of about 60.

Limits:

- The switch applies within one answer. Between two answers of the same session other sessions go
  on speaking; for an undisturbed conversation there is `/speak solo 2h`.
- A whole answer (`/speak full`, `replay --full`) lasts up to about four minutes, and a question
  waits that long behind it.
- "Stop" in the menu of the app always ends what is sounding right now, after that the question
  follows. "Shh" hits the own session first: if something waits for it, that is dropped, and the
  answer of the other session goes on.
- If you grant an approval while the answer is still sounding, it is announced afterwards all the
  same, as long as the approved command is still running.
- If an answer still waits for another computer to finish playing on this device, it comes before
  the question and finishes.
- After the pause while the microphone is busy, a waiting question sounds before the rest of the
  answer.
- With `let-finish off`, "Replay" after a paused answer plays only its last part; the whole one is
  in the history (`replay --id`). A stop word in the session of the paused answer hits its rest,
  not the announcement that is sounding.

**Answered questions fall silent:** Stop, `question`, `approval` and `abort` pass the start of
the hook to the service with `--supersede`. It then ends the questions and approvals of the same
session that came before and are still sounding or waiting, because the session has moved on: a
stop, a new question or an abort comes only once the question is answered. An exception is the
approval of a subagent in the background. It can still be open when the main thread finishes; the
hook therefore marks it with `--subagent`, and only the approval of a subagent ends it. The announcement
breaks off as with a stop word, then the new job follows. Ordinary answers of the same session
play to the end, as does everything from other sessions; `notification` supersedes nothing,
because it can carry the marker of a question that is still open. Measured in Stimmwerk from
2026-12-08 to 2026-12-17: questions sounded for 29 seconds at the median, and 49 times the next
job of a session came while its announcement was still sounding, with 6.9 seconds left at the
median. Limits: like `--priority` only where the service plays itself, never over `--deliver`.
If two subagents ask at the same time, the younger approval ends the announcement of the older
one; the new announcement then also says that Claude is waiting for an approval. The marker before
a question goes too if it had not finished sounding; it is in the history.

**Answered questions fall silent at once:** `question` also passes the transcript of the session
and the ID of the call to the service (`--until-result`). As long as the announcement waits or
sounds, the service looks every 0.1 seconds whether the result of this call stands there, and then
ends exactly this announcement, even in the middle of a word and with the marker before it. A
waiting one is dropped. No further hook is needed for this. The result stands in the transcript
0.03 to 0.12 seconds after the answer (measured in Stimmwerk on 2026-12-23 with Claude Code 2.1.356
in the terminal and in T3 Code). If the service does not find it, the announcement plays to the end.

- **Plans** count only with success: in the terminal the announcement falls silent when you accept
  the plan, not when you reject it. T3 Code ends the call at once with an error, long before your
  decision; there the announcement ends with the next answer.
- **Approvals** fall silent with the end of the approved command, because Claude Code does not
  report the granting itself. The approval names no ID; the hook looks for the call with the same
  tool and the same input from the last 10 seconds, for a subagent in its transcript. If the call is
  not there yet after one second, the announcement already sounds, and the hook goes on searching
  for up to 30 seconds and supplies the ID to the service through a file (`--id-from`). If it finds
  none or several, the announcement plays to the end, likewise if it puts a marker in front. Every
  call belongs to at most one approval (directory `approvals` next to `mode`), so that an open one
  does not fall silent with the end of an identical, earlier command.
- **Commands already rejected** are not announced by `approval`, nobody is waiting for you there.
  Claude Code rejects some itself, for example with its check of delete commands, and calls the hook
  afterwards anyway (from 2026-12-25 to 2026-12-31 for 59 of 235 approvals, 0.05 to 0.07 seconds
  later, measured on Stimmwerk). An error that was made at most 0.3 seconds before the start of the
  hook therefore counts as the result of this command. If it reaches the transcript only after the
  hook has looked, the service ends the announcement. A marker before it sounds anyway.
  `playback.log` then says "Approval not announced".
- **Limits** as with `--supersede`: only where the service plays itself, never over `--deliver`.

**Mute switch for all sessions:** `/speak mute` in any session creates the file
`~/.cache/voicemill/mute`, on this device, on every device from `SPEAK_DEVICES` and on the Mac
from `SPEAK_REMOTE`. What is playing there right now aborts, and the service empties its queue.
As long as the file applies, the device plays nothing: the player under the lock does not
start, and the service plays nothing itself, whatever session and computer the job comes from,
not even via `./speak.sh` in the terminal. Audio for other devices it still delivers.
`/speak unmute` deletes the file on the same devices. Neither touches the mode of the sessions.
Sessions that were on before speak again afterwards, and a session that starts during the silence is
covered as well. The prompt hook catches both inputs and names the devices it reached. A device
that ssh does not reach, such as a sleeping one, keeps its old state; that is in the message,
and `check` shows a muted device as a notice. On a device where the player plays without
`python3` and therefore without a lock, `/speak mute` does not abort what is playing there right
now; but the next answer it no longer plays. As a keyboard shortcut: `key-mute` (see below).

One exception is [selected text](../../app/README.md#reading-selected-text-aloud) that you choose
yourself in another program to be read aloud: it sounds on a muted device too, and without
headphones. Muting while it sounds ends it, also from another device. If the device was already
muted, `key-mute` ends only the text, and the device stays muted.

**Mute with a deadline:** after `mute` a duration or a time may follow, such as
`/speak mute 30m`, `mute 2 hours`, `mute 1h30`, `mute half an hour`, `mute an hour`,
`mute until 17`, `mute until 17:30` or `mute until tomorrow 7`. A number without a unit is
minutes. A time is written on the 24-hour clock; one that is already reached today applies
tomorrow, and the message names the end ("muted here and on notebook until 17:30"). A duration
lies between one minute and 24 hours. What the hook does not understand mutes anyway, without a
deadline, and the message says so. A `mute` without a duration gets the deadline from
`SPEAK_MUTE_DURATION` if the settings file sets it; that also applies to the menu entry "Mute"
of the app and to `key-mute` without a duration. The variable works only from the file, because
the app calls `key-mute` without the environment of Claude Code; if it is in `settings.json`,
`check` reports that. A second `mute` replaces the deadline, with or without one of its own.
`key-mute 30m` (or `key-mute until 17:30`) mutes with this deadline, even if it is muted already;
the menu "Mute for" of the app calls it that way.

The deadline is in the second line of the file. At the deadline nobody deletes the file;
whoever reads it evaluates the deadline itself: player, service, hooks and the app from v0.8.0
on. An expired file is cleared away by whoever is to play on the device. A device with an older
version only reads whether the file is there: its app shows the slash, and its own sessions
stay silent until a newer computer plays there and clears it away, or `/speak unmute` reaches
it. Hooks before v0.8.0 read `/speak mute 30m` as `mute` without a deadline. `check` shows an
expired file that still lies there as a notice.

**A project muted for a while:** `/speak mute project 30m` mutes the project of this session,
all sessions in it, on every device. The duration understands the same forms as above. Without
a duration and with a duration the hook does not understand, `SPEAK_MUTE_DURATION` applies,
otherwise one hour: a project is never muted without a deadline. `/speak unmute project` lifts
it earlier. In the Mac app the menu "Projects" shows the projects that spoke in the last 24
hours, newest first and with the name from the announcement. A click mutes a project for the
duration chosen at the top of the menu (default one hour), a second one unmutes it; a check
mark means muted. On the right it shows until when it is muted, "speaking" or when it last
spoke. The title counts the muted ones, and the status line names the project that is speaking
right now. In the terminal: `projects`, `project-mute NAME DURATION` and `project-unmute NAME`
(or `--all`) of the hook script.

- **What stays silent:** only finished answers. Questions, approvals and aborts by an error come
  through, so that a project that waits for you does not stand still unnoticed. `replay` and the
  history also play a muted answer; the history names it "project muted".
- **From when:** from the next answer on, even if it was still waiting for the service when the
  switch was set. What is playing right now plays to the end; "Stop" or a stop word ends it. The
  same holds for an answer that is computed already and waits on the device that plays behind
  the answer of another computer. If the service discards an answer that waited with it and
  that it was to play itself, it stands in the history without the note "project muted".
- **Where it applies:** The list lies as `~/.cache/voicemill/muted-projects` on the device that
  computes. A device with `SPEAK_REMOTE` reads and switches it there, through `speak.sh`; a
  device that only plays (device choice) needs `SPEAK_REMOTE` and `SPEAK_REMOTE_REPO` in its
  settings file for that. With them `mute` from there also works on the computer that computes.
- **Which project:** the directory name of the project, as in the announcement "From Notes.".
  `dta-agent` and `Dta agent` are the same project. Directories of the same name fall together;
  a worktree with its own directory name or a session that starts in a subdirectory is a
  project of its own.
- **Older versions:** A device with a hook before v0.9.0 does not send the mark of a finished
  answer; its answers play despite a muted project. There the hook reads
  `/speak mute project 30m` as `mute` for all devices, without a deadline.

**Only chosen projects: solo.** `/speak solo 2h` takes the project of this session into solo.
Until the deadline only projects in solo speak, all others stay silent, including a project that
answers for the first time in that period. `/speak solo` in a session of another project adds it.
Without a duration the running deadline then applies, with a duration a new one for all. If no
solo is running yet, `SPEAK_MUTE_DURATION` applies without a duration, otherwise one hour. The
duration understands the same forms as above, and solo never applies without a deadline.
`/speak solo off` ends solo, from any session, even a silent one. In the Mac app, holding the
Option key ⌥ turns every entry in the menu "Projects" into "Solo: Name". If solo applies already,
a click adds the project with the running deadline, otherwise for the duration at the top of the
menu. "End solo" then stands at the very top, the title names the deadline ("Projects (solo until
17:30)"), and on the right stands "solo" or, for a project that is silent because of it, "silent"
with the time of its last answer. In the symbol of the menu bar only the tallest pipe stays
strong. In the terminal: `project-solo NAME [DURATION]` and `project-solo-off NAME` (or `--all`).

- **What stays silent:** from every other project everything: finished answers, interim sentences,
  questions, approvals and aborts. So you do not hear a project that waits for you. Every
  announcement that stayed silent therefore stands in the history with the note "solo", even a
  fixed sentence such as "Claude is waiting for your approval.". `replay` and the history play it,
  `replay --full` without a number skips it. What has no project (`replay`, the history,
  `narrate.sh`, `speak.sh` by hand) always sounds.
- **Together with mute:** The mute list still applies, and mute wins: a project in solo that is
  muted stays silent with finished answers. Taking a project into solo takes it off the mute
  list. `/speak unmute` and `/speak unmute project` do not lift solo; in a silent session they and
  `/speak full` add that solo applies.
- **From when and where it applies:** as above with the muted project. The list lies as
  `~/.cache/voicemill/solo-projects` on the device that computes; every announcement passes its
  project along for that as the mark `SPEAK_ORIGIN`, over ssh as `env` in front of `speak.sh`. If
  the service discards an announcement that waited with it and that it was to play itself, it
  stands in the history without the note "solo"; it stays silent all the same.
- **Which project:** the directory name, as above. A worktree with its own directory name is a
  project of its own and stays silent until you add it. The menu shows at most 20 projects; add
  another one with `/speak solo` in its session.
- **Older versions:** A hook without solo does not send the mark. Its finished answers stay silent
  all the same if it sends the mark of the muted projects (from v0.9.0), its questions, approvals
  and aborts sound. There `/speak solo` goes to Claude without switching solo.

**Why "stop" is not a stop word:** With "stop" one often halts Claude itself, say in an
interface that passes inputs on during a running answer. The word should then reach Claude and
not be caught by the hook. Up to Stimmwerk v0.6.1 every new input aborted the output;
`SPEAK_INTERRUPT=1` restores that.

## In Codex

The hooks also run in the Codex CLI of OpenAI. Its hooks know the same events and fields as
Claude Code. Checked in Stimmwerk on 2026-11-30 and 2026-12-02 with Codex 0.172.0 and 0.173.0 on
the Mac: Codex took over the rules from the SessionStart hook and wrote the speech marker, the
stop hook spoke it, "Shh" aborted the output, and `$speak off` turned it off. In Codex the
following is different:

- **`$speak` instead of `/speak`.** Codex takes every input with `/` at the start as a command of
  its own and rejects `/speak` before a hook sees it. `$speak` with the same arguments (`off`,
  `file`, `mute`, `unmute`, also `mute project` and `solo`) Codex passes on unchanged. The hook script recognizes both forms when
  they are the whole input. `$speak full` does not exist in Codex, the hook answers it with a
  sentence.
- **The SessionStart hook is required.** Codex does not know the command `speak.md`, the rules
  for the marker come only through the SessionStart hook. `$speak` therefore turns it on again
  only in a session that knows them already.
- **Setup by hand.** `register` and `check` know only `settings.json` of Claude Code. Codex reads
  hooks from `~/.codex/hooks.json` or under `[hooks]` from `config.toml` and runs them only after
  you have checked and approved them in `/hooks`.
- **No announcement while waiting.** Notification does not exist in Codex. `question` and
  `approval` are not checked there.
- **No speech marker as a quote line and no interim sentence.** MessageDisplay does not exist in
  Codex: `marker on` has no effect there, and a marker `interim` stays silent.
- **Hooks in `~/.codex` also apply to `codex exec`.** A script that calls Codex without an
  interface would then get the rules and speak its answers. Such calls set `SPEAK_OFF=1`; Codex
  passes its environment on to the hooks.

Without an entry in `~/.codex` the hooks can be passed to a single session. That is how the test
ran, with the path of your clone instead of `<clone>`:

```bash
K=<clone>; PY="$K/.venv/bin/python"; SK="$K/integrations/claude-code/claude_speak.py"
h() { printf '{type="command", command="%s %s %s", timeout=30}' "$PY" "$SK" "$1"; }
codex --dangerously-bypass-hook-trust \
  -c "hooks.SessionStart=[{matcher=\"startup|resume\", hooks=[$(h start)]}]" \
  -c "hooks.UserPromptSubmit=[{hooks=[$(h prompt)]}]" \
  -c "hooks.Stop=[{hooks=[$(h stop)]}]"
```

`--dangerously-bypass-hook-trust` skips the approval in `/hooks` for this one call. Unchecked is
whether Codex presents hooks from `-c` for approval without the option.

## Settings

Via a file per device or via environment variables, such as before the command in the hook
(`SPEAK_LOUDER=12 <REPO>/.venv/bin/python …`) or under `env` in the settings of Claude Code.

**Settings file:** `~/.config/voicemill/speak.conf` (under `XDG_CONFIG_HOME`, if set), one line
`NAME=VALUE` per variable, values quoted as in the shell, `#` starts a comment:

```sh
# Server without MLX: the Mac computes, the sound plays on the device used last
SPEAK_REMOTE=<MAC>
SPEAK_REMOTE_REPO='~/<path of the repo on the Mac>'
SPEAK_DEVICES='laptop <MAC>'
```

Then the hook commands are the same on all devices, without a prefix, and all hooks read the
same values. A variable in the environment or as a prefix comes
before the file. `SPEAK_OFF` does not belong in the file, it would mute the whole device; it
stays in the environment of the service without a user. Lines that do not count (unknown name,
open quotation mark, `export` in front) the hook reports on stderr and `check` as an error; the
rest still counts. A tempo that is not a number from 0.5 to 2.0 (say `1,0` with a comma) the
speech service rejects, and every answer would stay silent; `check` reports it in the area
`Tempo`. It likewise reports a `SPEAK_VOICE` that does not exist, a `SPEAK_LOUDER` outside 0 to 15
and a `SPEAK_IDLE` that is not a number; until then the default applies there. `set` does not accept
a `SPEAK_VOICE`, `SPEAK_TEMPO`, `SPEAK_LOUDER` or `SPEAK_IDLE` like that.

No shell reads the file: `~` and `$HOME` stay as they are written. For `SPEAK_REMOTE_REPO`
that is right, `~/` there means the home on the Mac. Give your own player in `SPEAK_PLAYER` with
the full path, the hook would not find `~/bin/player`.

| Variable | Default | Meaning |
|---|---|---|
| `SPEAK_VOICE` | `colleague` | voice from `voices/` or the private folder, matter-of-fact conversational tone; `coworker` sounds the same with a female voice, `coworker-young` younger and warmer |
| `SPEAK_VOICES` | empty | voice per project, pairs `project=voice` or `project=voice,voice` to choose per answer, see below |
| `SPEAK_NAMES` | empty | another name for a project, pairs `folder=name`, see below |
| `SPEAK_ANNOUNCE` | empty | `0`: no "From <Project>." when the speaking session changes |
| `SPEAK_TEMPO` | `1.0` | speaking tempo, 0.5 to 2.0; only with 1.0 the service streams; in the Mac app selectable in the menu "Tempo" |
| `SPEAK_LOUDER` | `8` | gain in dB, 0 to 15, with limiter |
| `SPEAK_INTERRUPT` | empty | `1`: every new input aborts the running output, as up to Stimmwerk v0.6.1 |
| `SPEAK_INTERIM` | empty | `0`: no interim sentence before longer work, also without the rule for it at the start of a session, see "Interim sentence" below |
| `SPEAK_OFF` | empty | `1`: all hooks do nothing, for services without a user: no mode from the start, no sound, no stop word |
| `SPEAK_REMOTE`, `SPEAK_REMOTE_REPO`, `SPEAK_PLAYER` | empty | remote mode, see below |
| `SPEAK_DEVICES`, `SPEAK_IDLE` | empty, `1800` | device choice, the idle time in seconds, see below |
| `SPEECH_SERVICE_IDLE` | `1200` | seconds without a job after which the speech service ends, at least 60 |
| `SPEAK_MUTE_DURATION` | empty | deadline for a `mute` without a duration, such as `2h`, also for the menu entry "Mute" and `key-mute` without a duration; applies only in this file, see "Mute with a deadline" above |
| `SPEAK_MICROPHONE_IGNORE` | empty | bundle IDs or program names that do not count for the pause while the microphone is busy, separated by spaces; applies only in this file, see "Pause while the microphone is busy" below |

**Another name for a project:** `SPEAK_NAMES='.claude=Control-Center web-shop=Order-Desk'` replaces
the folder name. The announcement is then "From Control Center." instead of "From Claude.", and menu,
history, mute and solo list the project under the new name as well. On the left stands the folder
name exactly as on the disk, with a dot at the start, in upper or lower case. A hyphen in the name on
the right becomes a space. In `SPEAK_VOICES` the folder name stays. If the project was muted or in
solo when you renamed it, that applies to the old name; switch it again afterwards. `check` reports a
part without `=` as an error, the hook skips it. The line belongs on every device on which sessions of
this project run.

**Voice per project:** `SPEAK_VOICES='voicemill=lecturer notes=narrator'` lets every named
project speak with its voice, all others with `SPEAK_VOICE`. Project is the directory name that
the announcement also names (last part of `CLAUDE_PROJECT_DIR`), in upper or lower case. Seven
voices come with the repo, `colleague`, `coworker`, `coworker-young`, `devotional`, `lecturer`, `narrator` and `marketing`; your own go
into `voices/`. A voice that does not belong in the repo lies in the private folder
(`~/.config/voicemill/voices/` or `$VOICEMILL_VOICES`, README, "Your own voice"); its name then
stands only there and in this line. A folder from `$VOICEMILL_VOICES` must also be in the
environment of the speech service (the app passes the variable on, a service that another device
starts over ssh does not read `.zshrc`); otherwise the service does not know the voice, and the
answer stays silent. The folder under `~/.config` needs no variable. The announcement
"From <Project>." stays unless `SPEAK_ANNOUNCE=0` turns it off. `check` reports a part without `=`
or a voice that exists neither in `voices/` nor in the private folder as an error; the hook then
speaks with `SPEAK_VOICE` instead of staying silent. In remote mode neither of the two checks the
voice, because it lies on the Mac from `SPEAK_REMOTE`. The line belongs on every device the
sessions run on, because the stop hook there chooses the voice. File mode keeps using the voice
and the tempo that `speak.md` names.

**Voice per answer:** A project may have several voices, separated by commas:
`SPEAK_VOICES='notes=narrator,lecturer'`. The first one speaks. If the speech marker names one of
the others before the colon, this answer speaks with it:

```
<!-- speak lecturer: The outline is done, the first chapter is still missing. -->
```

A voice that is not in the list of the project does not count; then the first one speaks. That way
a marker in another project cannot pull in a private voice. Which voice fits when is up to the
`CLAUDE.md` of the project; `speak.md` does not mention the choice, because it applies only in
projects with several voices. The announcement before a question and `replay` use the chosen voice
as well.

**Keep the service warm longer:** After the end of the service the next job loads the model
again. In the log of a Mac running Stimmwerk the first sound then came after about 6 seconds
instead of about 2 (measured over 315 answers, 2026-11-28). `SPEECH_SERVICE_IDLE=3600` keeps the
service for an hour, as long as it occupies about 2 GB of memory. The line belongs in the file
of the Mac on which the service runs: the service reads it itself, also when another device
starts it over ssh. It counts from the next start, `./speak.sh --quit` ends the running one. A
number below 60, not a number or `inf` does not count; that is then in the log of the service.

Without a longer idle time the **prestart** helps: if a session is in mode on or file, the
SessionStart and the prompt hook start the service when it is off on this Mac
(`./speak.sh --prestart`, returns at once). The model then loads while Claude writes, instead of
only with the answer. Without a job the service ends after the idle time as usual, and not already
with the session that started it: it speaks for all sessions. In remote mode and on a muted device
the hook prestarts nothing; `SPEAK_PRESTART=0` in the environment turns the prestart off entirely.

**Streaming:** At the default tempo 1.0 the service computes every sentence in blocks of about
0.32 s and plays the first one as soon as it is ready, instead of waiting for the whole first
sentence. On a Mac mini M4 Pro the first sound came after 0.7 to 0.9 s this way instead of after
about 2.4 s (measured in Stimmwerk on 2026-12-17, also over `--deliver` and on Linux with an
NVIDIA card). At any other tempo the sentence stays in one piece: the tempo change via ffmpeg
would leave a seam at every block boundary. Whoever sets `SPEAK_TEMPO` to another value, such as
1.1, gives up streaming. The first job after loading the model, fixed announcements from the
stock, everything when the service last computed hardly faster than the voice speaks (more than
0.8 s of compute time per second of audio) and everything on Windows also play without
streaming. The
service attenuates the breath while streaming too; for that it holds back 0.6 s, so that a
breath that reaches over a block boundary is detected as a whole.

**Foreign voice:** Now and then the model speaks a sentence with another speaker. The service
therefore compares the first 1.5 s of every sentence with the recording of the voice and computes the
sentence anew before anything is audible, at most twice. A rejected start costs one to two seconds,
otherwise the first sound comes as early as without the comparison (measured in Stimmwerk on a Mac
mini M4 Pro, 2026-12-28). If all three versions sound foreign, it plays the last one and leaves the
voice unchecked until it restarts; the log says so. Not detected are a very similar voice (such as
`coworker` instead of `coworker-young`), a change in the middle of a sentence and sentences shorter
than 1.5 s. On Windows there is no comparison. The limits come from German voices. With the seven
English voices none of 336 correct sentences was rejected; against `colleague` a sentence of another
voice was detected in 97 % of the cases, against `narrator` in 72 % (2026-12-29).

**Volume:** The German voices of Stimmwerk were at about −21 LUFS, music on streaming services
is at about −14 LUFS. With 8 dB the German `marketing.wav` was at −14.0 LUFS (measured on
2026-11-26). The English voices are not measured yet. If the voice still gets lost next to loud
music, set `SPEAK_LOUDER` to 12; above that it sounds increasingly pressed, because the limiter
has to catch more.

## On a device without MLX (remote mode)

On a device that does not compute itself (Linux without an NVIDIA card, an Intel Mac), another
computer in the network computes: a Mac with Apple Silicon or a Linux computer with an NVIDIA
card. The device you work on plays the sound itself. The way runs over ssh, no open port is
needed.

```
this device: stop hook ──ssh──► computer: speak.sh --deliver ──► speech service
             player    ◄── sound sentence by sentence or in blocks, 16-bit PCM, 24 kHz mono (48 KB/s)
```

**Requirements on the computer:** this repo with `./setup.sh`, login with an ssh key without a
prompt (the hooks use `BatchMode=yes`). Whether MLX gets the GPU in an ssh session:

```bash
ssh <COMPUTER> '<REPO>/.venv/bin/python -c "import mlx.core as mx; print(mx.default_device())"'
```

`Device(gpu, 0)` is expected. On Linux the service keeps the model on the card (measured on
Stimmwerk: 3.8 GB at rest, up to about 7 GB while computing), 20 minutes beyond the last job. If
the card computes other things too, `SPEECH_SERVICE_IDLE` sets a shorter time. The first sentence
after the setup takes over a minute there, because MLX compiles its kernels once
(`~/.cache/voicemill/mlx-ptx`); after that as on the Mac.

**On this device:**

1. Clone this repo, only for the hook script; `./setup.sh` is not needed here. The script
   needs Python from 3.9 and only the standard library.
2. Keep a player ready. The script takes the first available of `paplay`, `pw-play`, `aplay`,
   `ffmpeg` (only under macOS, output via AudioToolbox) and `ffplay`, or the command from
   `SPEAK_PLAYER`, which plays 16-bit PCM with 24 kHz mono from stdin. `ffplay` needs FFmpeg 5.1
   or newer (option `-ch_layout`) and under macOS drops the first seconds of a stream that
   arrives only bit by bit; therefore `ffmpeg` first there. Checked in Stimmwerk are `paplay`
   under Linux, `ffmpeg` 9.1 under macOS and `ffplay` 9.0.2 under Windows; `pw-play` and `aplay`
   are unchecked (as of 2026-11-30). If `ffmpeg` and `ffplay` are missing on a Mac, the Python of the core plays via
   sounddevice, in the clone from `.venv`; checked in Stimmwerk on 2026-11-29 directly on the
   Mac. On a device from `SPEAK_DEVICES` the player takes the Python of the Mac app if it lies
   there under `/Applications`; this way over ssh is unchecked.
3. Register the hooks as above, with `python3` instead of `.venv/bin/python` and the variables
   in front:

   ```json
   "command": "SPEAK_REMOTE=<COMPUTER> python3 <REPO>/integrations/claude-code/claude_speak.py stop"
   ```

   Likewise for `prompt`. If the repo lies on the computer in another place than under the same
   path in `~`, `SPEAK_REMOTE_REPO` names it. If this device has a `.venv` of its own and is to
   compute remotely anyway, `/speak file` computes here itself; whoever moves entirely to the
   other computer had better remove the `.venv` or the prefix then.
4. Optionally in `~/.ssh/config` for the computer `ControlMaster auto`, `ControlPath` and
   `ControlPersist 10m`: every call then uses the open connection and saves the setup.

| Variable | Meaning |
|---|---|
| `SPEAK_REMOTE` | ssh target of the computer, such as a host from `~/.ssh/config`; without it this device computes itself |
| `SPEAK_REMOTE_REPO` | location of the repo on the computer (default: the same path under `~` as here) |
| `SPEAK_PLAYER` | own player command, such as `aplay -q -t raw -f S16_LE -r 24000 -c 1` |

**How it behaves:** The stop hook hands the playback to a background process and returns at
once. Several sessions of this device speak one after another, a lock under
`$XDG_RUNTIME_DIR/voicemill/` (otherwise `~/.cache/voicemill/`) keeps them in line. Questions
and approvals get no priority here (see "Questions and approvals first"). A stop word
ends the playback of its own session here at once and stops the job on the Mac. If nothing runs
for the session, it stops the playback that is playing here right now, what the service on the
Mac plays itself, and, with device choice, the player on every device (below); for that it opens
connections, in parallel and at most eight seconds each. Any other input never opens one.
Errors of the playback are in `playback.log` in the same folder, every line with date and time,
plus job, start and end of every playback. From 2 MB on the file becomes `playback.log.1`, the
older ones move up, more than three are dropped; likewise `speech_service.log` when the service
starts. The Mac must be awake and reachable; if it is not,
it stays silent, and the session goes on.

### On Windows

On Windows there are two ways. In both `ffplay` plays the sound here, and the hook entries are
the same shell commands as on Mac and Linux, run by Git Bash.

**Compute itself (experimental)**, with a graphics card that supports Vulkan: talker and
predictor compute via llama.cpp on the card, the decoder on the CPU. Stimmwerk checked only an
Intel Arc A310 with 4 GB; it makes 0.83 seconds of sound per second of compute time, so in
conversation there are pauses between the sentences. Stronger cards are unchecked, and voicemill
has not run on Windows yet. In Git Bash in the repo folder:

```bash
winget install Python.Python.3.12 Gyan.FFmpeg Git.Git Microsoft.VCRedist.2015+.x64
./setup.sh                           # packages, llama.cpp, 3 GB of models, measures the card at the end
.venv/Scripts/python.exe integrations/claude-code/claude_speak.py register
.venv/Scripts/python.exe integrations/claude-code/claude_speak.py register --apply <CHECK_VALUE>
.venv/Scripts/python.exe integrations/claude-code/claude_speak.py check
```

Without a suitable card `setup.sh` ends with exit 1 and names the remote mode. At the end it
names the measured factor and rates it; `check` shows it in the line `Tempo`. The service
listens on 127.0.0.1 (port and token in `%USERPROFILE%\.cache\voicemill\speech_service.address`)
and only delivers, the hook script plays. If `SPEAK_REMOTE` is set as well, the computer there
computes, and the service here stays off. Update: `git pull`, `./setup.sh` again (it ends a
running service first), then `register` again for the copy of `/speak`.
Uninstall: `unregister`,
then delete `.venv`, `%USERPROFILE%\.cache\voicemill` and in the Hugging Face cache
(`%USERPROFILE%\.cache\huggingface\hub`) the folders `models--fidpa--stimmwerk-qwen3-tts-1.7b-base-gguf`
and `models--DongYANG--Respiro-en`, unless Stimmwerk uses them too.

**Remote mode**, without a suitable card: a Mac with Apple Silicon or a Linux computer with an
NVIDIA card computes over ssh:

1. Install Python, FFmpeg and Git (Git brings Git Bash along, which Claude Code needs on Windows
   anyway):

   ```
   winget install Python.Python.3.12 Gyan.FFmpeg Git.Git
   ```

   Then open a new terminal. Start the script with `py -3`, not with `python`: without further
   settings `python` on Windows is only a placeholder that opens the Microsoft Store.
2. Clone this repo. For the computer create an ssh key and an entry in
   `%USERPROFILE%\.ssh\config`; `ssh <COMPUTER> true` must run through without a prompt.
3. In Git Bash in the repo folder set, register and check. Put the path there in single quotes,
   otherwise Git Bash turns `~` into the folder here:

   ```bash
   py -3 integrations/claude-code/claude_speak.py set SPEAK_REMOTE=<COMPUTER>
   py -3 integrations/claude-code/claude_speak.py set SPEAK_REMOTE_REPO='~/<REPO THERE>'
   py -3 integrations/claude-code/claude_speak.py register    # shows the plan and the check value
   py -3 integrations/claude-code/claude_speak.py register --apply <CHECK_VALUE>
   py -3 integrations/claude-code/claude_speak.py check
   ```

What is different on Windows:

- **`/speak` is a copy**, not a link: only an administrator or developer mode may create a
  symlink on Windows. After an update of the repo run `register` once more; `check` reports an
  older copy.
- **No "Replay" for the last output.** `key-stop` and `key-mute` work, stop word and mute
  switch as well, and the history (below) renders earlier answers anew.
- **Windows is no device for others.** `here` may stand in `SPEAK_DEVICES` (the idle time comes
  from Windows itself), but a Mac or Linux computer cannot play here over ssh.
- **`/speak file`** fetches the sound over ssh (or from the service here, when it computes
  itself) and stores the file under `%USERPROFILE%\.cache\voicemill\files\`.
- Settings and state lie as on Linux under `%USERPROFILE%\.config\voicemill\` and
  `%USERPROFILE%\.cache\voicemill\`.

Tested on Stimmwerk on 2026-11-30 on Windows 11 (build 26300) with Python 3.12.10, FFmpeg 9.0.2
from winget and the ssh of Windows (OpenSSH 9.5p2), computed on a Mac mini M4 Pro: setup,
`check`, `/speak file`, the stop word for the own and a foreign session, `key-stop`, `/speak mute`
and `unmute`, the device choice with `here` and with a Mac as a device, each called via Git
Bash. Claude Code 2.1.322 starts the hooks there with `C:\Program Files\Git\bin\bash.exe`. In a
real session with `/speak` the answer sounded, via Remote Desktop with the sound on the Mac; a
local speaker is unchecked. voicemill itself has not been tested on Windows.

Computing itself was checked by Stimmwerk on 2026-12-01 on the same Windows 11 machine with an
Intel Arc A310: `setup.sh`, `check`, `/speak file` with the service here, `speak.sh --deliver`
with non-ASCII characters and slashes in the text, a stop in the middle of a sentence, a hard end
of the service and a hidden card.

## Sound on the device you are working on right now

If Claude Code runs on a server or another Mac and you work from a laptop (terminal via ssh,
an interface such as T3 Code), the sound belongs on the laptop. `SPEAK_DEVICES` names the
devices that may play it, as ssh targets; `here` stands for the device Claude Code runs on:

```json
"command": "SPEAK_DEVICES='here laptop' <REPO>/.venv/bin/python <REPO>/integrations/claude-code/claude_speak.py stop"
```

Before every answer the hook asks the devices in parallel how long the last input at keyboard
or mouse is ago (macOS: `ioreg`, Linux with GNOME: Mutter IdleMonitor via D-Bus, Windows only
for `here`: GetLastInputInfo), and plays on the one used last. If a device reports at most ten
seconds since the last input, it applies immediately, without waiting for the others: whoever is
typing right now sits there. In Stimmwerk from 2026-12-08 to 2026-12-18 this hit 63 % of the
answers on the main device; the choice then took about 40 ms instead of a median of 220 ms, and
never was a second device used within 60 s at the same time. If all are unused for longer than
`SPEAK_IDLE` seconds (default 1800), the answer stays silent: then someone works elsewhere, say
on the phone, and no computer should speak into an empty room. A sleeping device does not answer
and delays the answer by at most six seconds, unless another device is in use right now.

| Case | Setting |
|---|---|
| Claude Code on the Mac with MLX, sound also on a laptop | `SPEAK_DEVICES='here laptop'` |
| Claude Code on a server without sound, a Mac computes | `SPEAK_REMOTE=<MAC>` and `SPEAK_DEVICES='laptop <MAC>'` |
| Claude Code on a Linux server with an NVIDIA card and without sound, it computes itself | `SPEAK_DEVICES='laptop <MAC>'` without `here` and without `SPEAK_REMOTE`; the Mac does not have to compute then |

On the chosen device `paplay` plays, under macOS `ffmpeg` from Homebrew via AudioToolbox
(otherwise `ffplay`), called over ssh; a clone of the repo is needed there only for the
keyboard shortcuts (below). If the choice is `here` and this device computes itself, the
service plays as without device choice. The choice is logged with the measured times in
`playback.log` (folder as above). A stop word of the session itself also aborts the playback on
the other device. Without a lock (below) what the player has already buffered still plays out
there, about three seconds with `ffmpeg` under macOS, about five with `ffplay` (measured in
Stimmwerk on 2026-11-27). With a lock the holder ends the player as soon as the connection is
gone.

**Several computers, one device:** If answers of two computers land on the same device, such as
from the server and from the Mac on the laptop, the device plays them one after another. The
player there takes a lock (`~/.cache/voicemill/player.lock`) as soon as the first sound arrives,
and frees it with its end. More precisely a small Python process holds the lock, starts the
player as a child, passes the sound on to it and records it for the "Replay" shortcut (below).
Without the lock the answers played over each other: the Mac computes them one after another,
but the buffers of ssh hold up to 40 seconds of sound. The player of the remote mode on the
device itself takes the same lock. The lock needs `python3` on the device; `check` shows "with
lock" or "without lock", without `python3` the device plays as before. Under macOS without
Command Line Tools `/usr/bin/python3` does not count as `python3`: it is only a placeholder
there that opens the installation dialog on every call. If a player holds the lock for longer
than ten minutes, it counts as hung, and the next one ends it; this way, for example, a player
ends whose connection broke when the device fell asleep. The speech service on the Mac that
computes takes the same lock while it plays an answer of the sessions there itself; otherwise an
answer that another computer plays on this Mac and the next own one would play over each
other, because the service ticks off a delivered job as soon as the sound is sent, and that is
faster than the player speaks. If one of its own answers waits for the lock, that is in the log of the
service with the waiting time, and a stop word then hits the player that is speaking, not the
waiting answer.

For the stop word the prompt hook asks the same devices. If `SPEAK_DEVICES` is set only in front of
the stop hook, as in the example above, it reads the value there from `settings.json`. With the
settings file (above, "Settings") this detour is not needed; if the variable is set in both
places, the prefix of the stop hook also counts for the stop word.

## Keyboard shortcuts: stop, replay and mute

**With the Mac app** "Keyboard shortcuts …" in the menu is enough: a window turns on system-wide
shortcuts for Stop, Pause, Replay and Mute and changes them (off by default, suggested are ⌃⌥⌘S, P, R
and M). A right-click on the symbol in the menu bar stops without a shortcut. Details are in the
[README of the app](../../app/README.md#the-shell-in-swift).

Without the app there are commands for keyboard shortcuts on the device that plays. They read no
stdin and need only `python3` (from 3.9) and a clone of this repo on the device:

| Command | Effect |
|---|---|
| `python3 <REPO>/integrations/claude-code/claude_speak.py key-stop` | ends what is playing on this device: the player that holds the lock and, where the service runs, its own playback. Waiting answers stay |
| `python3 <REPO>/integrations/claude-code/claude_speak.py replay` | plays the last answer this device played once more, under the same lock; returns at once. Not on a muted device. Older answers: history (below) |
| `python3 <REPO>/integrations/claude-code/claude_speak.py replay --full` | reads out the whole newest answer in the history, prepared for listening (history, below); on the computer that runs Claude Code |
| `python3 <REPO>/integrations/claude-code/claude_speak.py key-pause` | pauses what the service of this device is playing and what waits there, and speaks on the next time (Pause by hand, below) |
| `python3 <REPO>/integrations/claude-code/claude_speak.py missed` | plays one after another what stayed silent (history, below); on the computer that runs Claude Code. Returns at once |
| `python3 <REPO>/integrations/claude-code/claude_speak.py key-mute` | flips the mute switch like `/speak mute` and `/speak unmute`, depending on whether this device is muted right now (an expired deadline counts as unmuted), and prints the message. It mutes with `SPEAK_MUTE_DURATION` from the settings file, otherwise without a deadline. With a duration (`key-mute 30m`, `key-mute until 17:30`, as with `/speak mute`) it always mutes, with this deadline from now on; what is not a duration switches nothing and ends with exit 2. It reads the devices from the settings file and from `settings.json`; ssh must go through without a prompt. If this device could not be switched, it ends with exit 1; another one that ssh does not reach is only named in the message |
| `python3 <REPO>/integrations/claude-code/claude_speak.py key-unmute` | lifts the mute switch on all devices like `/speak unmute`, even if this device is unmuted already; exit 1 as with `key-mute` |

The volume of this device is set by
`python3 <REPO>/integrations/claude-code/claude_speak.py volume 60` (0 to 100, without a number
only read, with `--json` as JSON; 100 is the default and deletes the file
`~/.cache/voicemill/volume`). It applies only to the voice, not to the Mac, and only on the
device on which the command runs. It is applied while playing: by the service that plays
itself, within about 0.3 s also in the middle of an answer, and by the player under the lock per
block. The recording for "Replay", delivered sound and audio files stay unchanged. Without
`python3` on the device and on Windows it has no effect. The Mac app has a slider for it in the
menu.

For "Replay" the player under the lock records the sound (`~/.cache/voicemill/last.pcm`, mode 600, about
50 KB per second), as does the service what it plays itself. An aborted answer lies there only
up to the point of the abort; an aborted "Replay" does not shorten it. Without `python3` on the
device there is neither lock nor recording. Unlike a stop word, the shortcut does not first have
to be sent as an input in a window. The limit from above applies here too: on the Mac that
computes, "Replay" can overlap with an answer that the service plays there itself.

**macOS, Shortcuts app:** create one shortcut per command with the action "Run Shell Script",
enter the command above and assign a keyboard shortcut in the details of the shortcut. As
`python3` enter the one from Homebrew (`/opt/homebrew/bin/python3`) or `/usr/bin/python3`; the
latter only with installed Command Line Tools, otherwise every key press opens the installation
dialog. In the settings of the app under "Advanced" running scripts must be allowed. `replay`
adds Homebrew to PATH itself, because the app starts without it. The labels in the interface may
differ depending on the macOS version. Some programs swallow these shortcuts while they are in front,
such as T3 Code; those of the Mac app arrive there (measured on Stimmwerk).

**Linux with GNOME:** Settings, Keyboard, "Custom Shortcuts", with the same command.

## Show the speech marker in apps

In the terminal the speech marker stands as an HTML comment under the answer. Apps that embed
Claude Code and render Markdown, such as T3 Code, hide it. Whoever wants to see there what
voicemill reads out turns on the quote line:

```bash
.venv/bin/python integrations/claude-code/claude_speak.py register --display   # show
.venv/bin/python integrations/claude-code/claude_speak.py register --display --apply <check value>
.venv/bin/python integrations/claude-code/claude_speak.py marker on
```

`register --display` registers the hook MessageDisplay (together with the other options that
apply already, such as `--always-on`), `marker on` and `marker off` switch it, in the Mac app
the entry "Show the speech marker in apps" under "Conversation mode". The app then shows under
the answer, instead of the invisible marker, a line `> 🔊 …` with the spoken text. Only the
marker that is also spoken is reshaped; text before or after it is separated by a blank line.
An empty marker, one in a quote and one after an unclosed comment stay as they are.

- **Only in apps.** The hook acts only when Claude Code sends a message at once, as through the
  Agent SDK. The terminal sends line by line, there the marker stays raw. With
  `"verbose": true` the terminal draws the finished answer from the original anyway (measured
  in Stimmwerk on 2026-12-06 with Claude Code 2.1.337).
- **Cost.** Claude Code waits for the hook at every batch of lines in the terminal, even when
  `marker off` applies: about 0.06 s per line (measured in Stimmwerk), more on Windows. That is
  why `--display` is not part of the base setup.
- **Applies where Claude Code runs.** The hook reads the file `~/.cache/voicemill/marker` on the
  device of the session. If T3 Code works in an environment on a server, the switch applies
  there, not on the Mac.
- **Programs using the Agent SDK** get the reshaped text with `marker on`. A service with
  `SPEAK_OFF=1` stays untouched.
- **Limits.** With `--resume` the restored history does not pass through the hook. If another
  program registers a second MessageDisplay hook, the one that answers last wins.
- **To remove only this hook:** delete the entry `MessageDisplay` in `~/.claude/settings.json` by
  hand; `unregister` takes out all hooks.

## Interim sentence: a short sentence before longer work

When Claude begins longer work with tools, a short sentence can sound right before it, such as
"Let me take a quick look at what you already tried there." Claude writes it as a marker of its own
before the first tool call:

```
<!-- interim: Let me take a quick look at what you already tried there. -->
<!-- interim lecturer: Let me take a quick look at what you already tried there. -->
```

The second form names a voice; it applies only if `SPEAK_VOICES` assigns it to the project. The
hook MessageDisplay speaks the sentence, the one that `register --display` registers (section
above), regardless of `marker on`. With `marker on` it also stands in apps as a line with 🔊. If the
hook is missing, the SessionStart hook leaves out the rule for it. `SPEAK_INTERIM=0` turns the
sentences off.

- **It is dropped if it would come too late.** As long as it does not sound yet, the finished
  answer, a question, an approval and a newer interim sentence of the same session discard it, as
  does a wait of more than 20 s. If it sounds already, it plays to the end. If another device plays
  (remote mode, device choice), the hook checks this for the last time before the transfer begins.
- **It sounds as loud as an answer.** The model produces a single short sentence sometimes louder,
  sometimes quieter. The service therefore measures its loudness (EBU R 128) and brings it to the
  level that answers with this voice have, by at most 6 dB up or down. `SPEAK_LOUDER` and the
  volume slider apply as usual. For that the service computes the sentence in one piece instead of
  streaming: the first sound came after a median of 2.1 s instead of 1.3 s (measured in Stimmwerk
  on 2026-12-22 with seven German sentences on an M4 Pro).
- **It does not replace an answer.** The speech marker at the end stays mandatory; if it is
  missing, the stop hook speaks the fallback sentence. If a message carries both markers, only the
  speech marker sounds.
- **Mute and `/speak off` apply here too**, as does `/speak file`. The sentence is in the history;
  `replay --full` without a number skips it.
- **The message must be short**, text and marker together under 200 characters. Longer text before
  a tool call arrives from Claude Code only as a summary, and the marker is missing in it
  (measured in Stimmwerk on 2026-12-22 on transcripts of eight days and in T3 Code with Claude Code
  2.1.353).
- **Subagents speak no interim sentences:** their text does not trigger MessageDisplay.
- **In the terminal** the marker must stand on one line, because the hook runs line by line there.

## Vocal sounds: laughing, sighing, hm

If a voice has recorded vocal sounds ([README](../../README.md), "Your own voice"), the service
plays them at any spot of a speech marker or an interim sentence. The sound stands as one word in
square brackets:

```
<!-- speak: The test is green. [laugh] It really was just a comma. -->
```

- **The name is the file name without the number.** Upper and lower case do not matter, `[Laugh]`
  also finds `laugh_1.wav`. The voices that come along have no vocal sounds.
- **If the sound is missing, the bracket is dropped** together with the extra space, and the
  sentence sounds in one piece. That applies to every single word in square brackets. Numbers
  (`[1]`), several words and links stay in the text.
- **It is best placed between two sentences or at a comma.** In the middle of a sentence the model
  computes both halves separately, and each gets a melody of its own.
- **Short parts of a sentence cost time.** A part under 20 characters next to a vocal sound ("Oh,
  [sigh] …") would often stay silent on its own. The service therefore computes it with a filler
  sentence behind it and cuts that off in the pause; this takes about a second (Mac mini M4 Pro,
  measured in Stimmwerk with German sentences).
- **No single exclamation right after it.** If a sentence begins with a name and an exclamation mark
  ("Anna! Just imagine, …"), the voice sometimes slips up and sounds strange, even without a vocal
  sound before it: in 4 of 17 runs with one German voice, with a comma instead of the exclamation
  mark in none of 12 (Stimmwerk, 2026-12-23). Not checked with the English voices.
- **The service tells several recordings apart by file.** If the same recording lies under two
  numbers, it comes up more often, but can then sound twice in a row.
- **The tempo does not apply to the vocal sound**, `SPEAK_LOUDER` and the volume slider do.
- **In a question and with `replay --full`** a word in brackets is ordinary text and is read without
  the brackets.
- **In remote mode** the recordings lie on the computer that computes.

## Serious tone

Before a failure or a warning Claude writes `[serious]` into the speech marker. The service then
clones this one sentence from a seriously spoken recording of the same voice, the next one sounds
normal again:

```
<!-- speak: [serious] The release failed. The cause is in the text. -->
```

- **The recording for `coworker-young` is included.** With the other voices the bracket is dropped,
  and the sentence sounds as it does without it. A voice of your own gets the tone with
  `<name>/serious.wav` and `serious.txt` ([README](../../README.md), "Additional recordings").
- **The difference is a nuance.** With `coworker-young` the pitch range fell on average from 9.5 to
  7.4 semitones, the fundamental frequency stayed about the same, 208 instead of 209 Hz (four
  sentences, four runs each, 2027-01-02). A cheerful recording made the same way did not sound more
  cheerful by these values and is therefore missing (measured on Stimmwerk).
- **Only at the start of a sentence.** In the middle of a sentence the bracket is dropped. In an
  interim sentence it has no effect.
- **Apps do not show it:** in the quote line from "Show the speech marker in apps" `[serious]` is
  missing. The history shows it.
- **Whether it arrived** is in the end line `Job:` of the log under `manners`.

## Lower other sounds

Only with the Mac app, off by default. Turned on in the menu of the app ("Lower other sounds")
or with `claude_speak.py duck on`; the slider "Other sounds" or `duck-level 0` to
`duck-level 100` says how loud other programs stay while voicemill speaks (default 50, about
12 dB quieter). Both apply only to the device on which the files lie, and there to everything
that sounds under the lock of the player: own answers, answers of other computers and replay.
How the app ducks is in [app/README.md](../../app/README.md). While SoundSource runs, the watch
ducks through its sliders, but only with live activities for Shortcuts switched off (from macOS
27.3, the reason is there); otherwise the ducking rests. `duck shortcuts` sets up the two
shortcuts for it; while the ducking rests, it sets up nothing and says why. If the watch ducked
programs there, `duck off` restores them if no watch runs, otherwise the watch does. Without the
running app, on Linux and on Windows nothing ducks.

## Stock of fixed announcements

On by default. Questions, approvals, aborts and the fallback sentence without a marker consist
of a few fixed sentences, such as "Claude is waiting for your approval for a command:". The hook
passes the fixed part along (`speak.sh --fixed`), the service computes it once, checks the
recording and stores it; after that it sounds without computing. For an approval with a
description the start comes from the stock, and the service computes the description while the
start sounds.

- **Check before storing:** Qwen3-TTS speaks every sentence a little differently, and about every
  fourth recording ended in the middle of the last sound on 2026-12-07 (11 of 50, measured on
  Stimmwerk with German sentences). Such recordings, and ones whose duration does not fit the
  text, do not go into the stock; the sentence is computed anew the next time. A wrong stress the
  check does not catch.
- **Recorded anew** by itself after 30 days, and after a change of voice, tempo, loudness
  (`SPEAK_LOUDER`) or the version of mlx-audio. By hand: `claude_speak.py stock redo-last`
  deletes the recording played last, `stock clear` all of them; in the Mac app "Conversation
  mode" > "Fixed announcements".
- **Turning it off:** `claude_speak.py stock off` or the switch "Keep in stock" in the app; that
  is the file `~/.cache/voicemill/stock-off`. Off, everything sounds as without the stock.
- **Place:** `~/Library/Caches/voicemill/stock/` on the Mac, `~/.cache/voicemill/stock/` on
  Linux, on the device that computes. One WAV file of about 300 KB per recording.
- **When it brings nothing:** in remote mode (`SPEAK_REMOTE`), because an older `speak.sh` on the
  computer that computes would not know `--fixed`; on Windows; with a description under 20
  characters, which stays one chunk with the start as before. If a marker stands before the
  fixed part, it is computed first; the fixed part then only saves its own compute time.

## Pause while the microphone is busy

Only on macOS from 14.2, off by default. Turned on with
`python3 <REPO>/integrations/claude-code/claude_speak.py microphone on` or in the menu of the
Mac app ("Pause for microphone"); `microphone off` turns it off, without an argument it reads the
state, with `--json` as `{"microphone": true}`. The switch is the file
`~/.cache/voicemill/microphone` and applies only to the device on which it lies. Where the query
does not work, `microphone on` refuses with exit 1.

While it lies there, the speech service pauses when another program uses the microphone: a
call, a meeting, dictation. The voice fades out within about a second, even if the answer is
still being computed, and no sentence gets into a conversation that is already running. Three
seconds after the end the service speaks on, starting the begun sentence from the start.
During the pause it holds the lock of the player: answers of other computers that are to play
here wait as well, and one that is playing right now aborts; its text is in the history.

**How the service notices it:** Every 0.25 s it asks Core Audio whether a device with input is
running (about 2 ms). If one is running, it asks at most every 2 s which programs are recording
(60 to 600 ms, depending on the number of programs with sound); two hits half a second apart
pause it. A headset with a microphone that only plays does not pause it. It asks only as long
as the service has something to do or had less than a minute ago. Seen on 2026-12-03 (on
Stimmwerk) with the dictation of macOS (`corespeechd`), `/voice` in Claude Code, the dictation
in T3 Code, Voice Memos, meetings in the browser (Edge, DuckDuckGo as `com.apple.WebKit.GPU`)
and AirPods.

**Exceptions:** Programs that hold the microphone permanently without anyone speaking go on
the list with `set SPEAK_MICROPHONE_IGNORE='<bundle ID> <bundle ID>'`; `check` or
`python3 <REPO>/tools/microphone.py` names the bundle ID. The value applies only from the
settings file, and the service reads it anew with every query. `com.rogueamoeba.arkaudiod`
(Audio Hijack, Loopback, SoundSource) never counts.

**Limits:**
- A device that only plays (device choice or remote mode without its own service) does not
  pause; nobody asks there. The same holds for a player that plays here but whose sound
  another computer computed, as long as the pause is not running already.
- During the pause the whole queue waits, also answers that never play here (`/speak file`,
  answers for another device), and "Replay" refuses. Answers that wait longer than 5 minutes
  expire, questions after 30 minutes, answers for another device after two to three. They count as
  missed, `missed` plays them.
- Another computer whose player waits for the lock gives up after its own deadline, about two
  to three minutes. If the pause ends just before, the answer aborts in the middle of a
  sentence.
- If a job for another device is being computed when the pause begins, it computes on; if the
  buffers of ssh do not suffice, it aborts after 120 s.
- A call over the iPhone on the Mac has not been measured yet. If a device does not report that
  it runs, the service notices nothing; without a running device it does not ask the programs,
  because `corespeechd` holds the input permanently for "Hey Siri".
- If Core Audio hangs (seen after disconnecting AirPods), the pause ends after 5 s without an
  answer, and the service speaks on without a query.

## Pause by hand

`python3 <REPO>/integrations/claude-code/claude_speak.py key-pause` or "Pause" in the menu of the
Mac app pauses what the speech service of this device is playing and what waits there. The same
command or "Resume" speaks on, starting the begun sentence from the start. If a question is waiting,
it comes first. From a terminal, `./speak.sh --pause` and `--resume` work too; with
`--json` they print `pause`, `reason` and `error` for a script.

- If nothing is playing or waiting, the command says so and switches nothing. The same holds while
  another computer or "Replay" plays here: that sound is already in the player.
- Stop and "Shh" discard the paused answer during the pause. The pause stays, otherwise the next
  session would start speaking at once. Mute discards everything that waits and ends the pause. What
  it discards counts as missed.
- After 30 minutes a forgotten pause ends. The waiting answers then expire and count as missed. Per
  session only the youngest open question or approval sounds, that of a subagent separately from that
  of the main thread.
- Answers that this device computes for another one wait too. After two to three minutes they expire
  and stand in the history of the sending session as missed.
- "Replay" and `missed` refuse during the pause. If it begins while missed answers are playing, they
  go on afterwards.
- `./speak.sh --quit` discards the pause along with everything that waits.
- The pause exists only where the service itself plays, so not on a device that only plays and not on
  Windows. The media key of the keyboard keeps controlling the music.

## Only with headphones

`python3 <REPO>/integrations/claude-code/claude_speak.py headphones on` or "Speak only with
headphones" in the Mac app (macOS only, off by default). While the switch is on, something sounds on
this Mac only if the audio ends up on headphones. Otherwise everything stays silent, including
questions and approvals. What stayed silent counts as missed and can be played later. `headphones`
without an argument names the state and the output device, with `--json` for the Mac app.

- The switch is the file `~/.cache/voicemill/headphones-only` and applies only to the device on which
  it lies. It works from the next answer on; what is already playing plays to the end.
- What counts is the device that macOS uses as output, not whether headphones are plugged in
  somewhere. Headphones are whatever reports itself as such to Core Audio. Stimmwerk checked AirPods
  Pro and a cable in the headphone jack of a desktop Mac (macOS 27.3, 2026-12-29). Bluetooth alone is
  not enough, speakers and cars use it too.
- If your headphones do not report themselves as such, choose them as output and confirm them with
  `headphones device-on` or in the Mac app with "… is a pair of headphones"; `device-off` takes it
  back. The list lies with mode 600 in `~/.cache/voicemill/headphones-devices`; with Bluetooth it
  contains the address of the device.
- If you disconnect the headphones in the middle of an answer, the sound does not move to the
  speaker. The answer ends and counts as missed.
- If the output device cannot be determined, it stays silent.

**Limits:**

- AirPods that lie next to your ear stay connected, and the answer plays in them. Even in the closed
  case they speak on until macOS disconnects them. If the answer plays to the end there, it counts as
  played.
- SoundSource can redirect voicemill to another device. The switch does not see that, `check` points
  it out.
- Answers that another computer plays here over ssh are checked by this device only if that computer
  has a version with the switch. An older one plays all the same. This device needs `python3` and
  `ffmpeg` or the Mac app; with `ffplay` alone it stays silent.
- So far the switch was checked only in Stimmwerk, on a desktop Mac, not yet in voicemill itself and
  not on a laptop.

**The service follows the output device**, also without the switch: if you connect AirPods or choose
another output in macOS, it speaks the next answer there. A running one stays where it is. With
`SPEAK_OUTPUT` it stays with the device named there.

## History: earlier answers once more

The stop hook and the announcements while waiting write the text of every speech marker into a
history before they choose a device. The history therefore also lists what did not sound: on a muted device,
when no device was in use or when the answer ran on another device of the device choice. Such
entries carry the note "not played", an answer from a muted project the note "project muted".
If the Mac computes in remote mode for another device
(`SPEAK_REMOTE` there), it also writes its answers into its own history, with the project from
the announcement "From …". The other device needs no update for that; without an announcement
(`SPEAK_ANNOUNCE=0` there) only the project is missing. If the other device renders an entry of
its history anew (`replay N`), the Mac creates no new one for it. Answers that stayed silent there the Mac
does not compute and therefore does not know. Fixed sentences such as "Claude is waiting for
your approval." do not go in. The fallback sentence of an answer without a marker goes in, so
that just this answer can be read out in full. So does a fixed sentence that stays silent because
of solo: it is then the only hint that a project is waiting for you.

**Whole answer.** The stop hook writes the whole answer into the entry along with the marker,
also for a muted project and after a question whose marker sounded already. Not for the turn of
`/speak full`, whose answer is only one sentence, and not for jobs of other devices: their
whole answer lies in the history of the device on which the session ran. `replay --full`
prepares it for listening: without speech marker and code blocks ("There is a code block in the
text."), tables up to eight rows as sentences (larger ones only named), lists and headings as
sentences. Of inline code the words stay, of paths the last part; commands, hashes and
expressions with special characters are dropped, the sentence keeps a gap there. Read out are
at most about 600 words, about four minutes, then "The rest is in the text."; from 300 words a
sentence names the duration first. In the Mac app ⌥ turns every entry in the menu "History"
into "read in full", or into "short version only" where the whole answer is missing.

| Command | Effect |
|---|---|
| `claude_speak.py history` | lists the entries, newest first, with number, time, project and beginning of the text; "+" after the number means: whole answer there |
| `claude_speak.py history --json [--count N]` | the same as one JSON line, for the Mac app, with the field `full` |
| `claude_speak.py replay N` | renders entry N anew (1 is the newest) |
| `claude_speak.py replay --id ID` | renders the entry with this ID anew |
| `claude_speak.py replay --full [N \| --id ID]` | reads out the whole answer of the entry, without N that of the newest; if it is missing there, the command says so instead of taking an older one |
| `claude_speak.py missed [--json]` | plays the missed answers, see below; with `--json` only the list |
| `claude_speak.py missed --since N \| --since-id ID` | plays all answers from this entry to the newest, also those already heard, see below |
| `claude_speak.py history --delete` | deletes the whole history |

What plays is not the sound of back then but the text rendered anew: with the voice of the
entry, tempo and volume as set now. `replay` does not announce the project, `missed` does. Qwen3-TTS never
speaks the same way twice, so the repetition is the same in content but not stressed word for
word the same. An aborted answer thus comes complete. It plays through the device choice like
an answer, so on the device used last, and with a click in the menu that is this one. Mute
applies here too, stop word and `key-stop` abort. On Windows the history works as well, only
`replay` without an argument does not.

**Playing missed answers.** `missed` plays the last answer of every session if it stayed silent
because no device was in use, the device was muted or no headphones were there, or if it expired in a
pause. The oldest comes first; "From project X." stands before each one, and the number of answers
before the first.

- A session drops out as soon as you have entered something there or heard a newer answer, and also
  after twelve hours. The answer stays in the history.
- Projects you muted or hid by solo are left out. The command and the tooltip in the Mac app say how
  many those are.
- Stop, "Shh" and mute end the playback of missed answers entirely. Only what played to the end counts
  as heard afterwards.
- What was missed on another computer is not included, because it stands only in the history there.
  Answers without a speech marker and the announcements of questions and approvals are not included
  either.

**Everything from a point.** If you were away only briefly, "Play missed answers" finds nothing: up to
`SPEAK_IDLE` (30 minutes) the device counts as in use, and the answers sounded in an empty room.
`missed --since N` therefore plays everything from entry N (the number from `history`) to the one that
was the newest at the start, the oldest first, also what you have already heard. In the Mac app this is
in the menu "History" under "Play everything from …". What comes in meanwhile speaks by itself as usual.

- The number of answers stands before the first one. "From project X." is added only when the project
  changes.
- Interim sentences and the announcements of questions, approvals and aborts are left out. Interim
  sentences that the Mac computed for another device up to v0.19.0 are not marked in the history and
  sound too.
- Projects you muted or hid by solo are left out, the command names their number. If there is nothing
  else to play from the point, it ends with exit 1.
- Stop, "Shh" and mute end everything, and at most one playback of missed or chosen answers runs at a
  time.

The history lies in `~/.cache/voicemill/history/` on the computer that runs Claude Code, one
file per answer with mode 600, the directory with 700. What is older than seven days is deleted
by the next write. Measured in Stimmwerk on 2026-12-05 there were 877 entries in seven days,
3.5 MB on disk, because every file takes at least one block; with the whole answer (median
about 1.6 KB) it becomes a bit more. The texts are answers of Claude from your projects, the
whole answer as it also stands in the transcript. They do not leave the computer, but a backup such as Time Machine
takes them along as long as `~/.cache` is included in it. What else lies on the disk and who can
read it is in [SECURITY.md](../../SECURITY.md).

## On the phone: file instead of sound (`/speak file`)

The hook does not reach a phone, it has no ssh. Some interfaces, however, play an audio file
embedded in the answer; T3 Code shows a Markdown embed on its own line as a player, on the iPhone
since version 2.2.0 (2026-10-28), started by tapping. `/speak file` switches to that: before every
answer Claude calls `speak.sh --file`, which stores the spoken version as MP3 under
`~/Library/Caches/voicemill/files/` (on Linux `~/.cache/voicemill/files/`; on a device without
MLX see below) and prints the path,
and embeds the file at the end of the answer. There is no speech marker in this mode, the stop
hook stays silent, even if a marker is there after all. The mode survives compaction (file per
session, above under "Setup"). The next call deletes MP3 files older than seven days; older
answers then show no player anymore.

On a Mac with Apple Silicon or on Linux with an NVIDIA card the speech service computes where
Claude Code runs. In a sandbox
`speak.sh` needs an exception, because Metal is missing there; the fixed storage folder makes
sure that the call with the exception writes nowhere else. Measured in Stimmwerk on 2026-11-27:
about three seconds for two sentences with the model loaded.

**Without MLX**, say on a Linux server without an NVIDIA card: if the environment (`.venv`) is
missing, `speak.sh --file` hands over to `claude_speak.py file`. This way the call in `speak.md`
stays the same on every device. `file` fetches the sound as remote mode does, with
`speak.sh --deliver` over ssh from the computer in `SPEAK_REMOTE`, and stores it here: as MP3 if `ffmpeg` is there, otherwise as WAV
(24 kHz, mono, 16 bit). T3 Code on the phone plays the WAV as well (checked in Stimmwerk on
2026-11-28). Stored under `${XDG_CACHE_HOME:-~/.cache}/voicemill/files/`, on macOS as with the
service, with the same limit of seven days. Voice, tempo and gain come from the options,
otherwise as with the stop hook from `SPEAK_VOICE`, `SPEAK_TEMPO` and `SPEAK_LOUDER`. These
variables, `SPEAK_REMOTE` and `SPEAK_REMOTE_REPO` count as in the stop hook: a real environment
variable first, then the prefix before the stop hook in `settings.json`, then env there, last
the settings file. `file` reads the prefix itself, because Claude calls the command via Bash and
the prefix is missing there. ssh must be allowed out of the shell of Claude Code; in a sandbox
the call needs an exception like `speak.sh` on the Mac.

`file` reports errors as one sentence on stderr with exit 1; the hooks still always end with 0:

| Message | Meaning |
|---|---|
| `No computer to compute: SPEAK_REMOTE is missing …` | No computing computer is set on this device; on a device that can compute itself the environment is missing instead (`./setup.sh`) |
| `No sound from <target>: <last line of ssh>` | ssh failed, or the service there reported an error, say "Service not reachable" |
| `<target> delivered no complete sound after <n> s` | deadline exceeded, the same as for playback |

## Checking the setup

```bash
python3 <REPO>/integrations/claude-code/claude_speak.py check
```

On every device in the terminal, not from a sandbox (ssh and the socket of the service fail
there). The command reads the hook entries from `~/.claude/settings.json` and computes with the
variables the stop hook sees: the environment of the terminal, over it the `SPEAK_*` variables
under `env`, over that those before the command of the stop hook. Per line it reports:

| Area | Content |
|---|---|
| `Hooks` | which events call this script, Stop and UserPromptSubmit are required; plus variables that differ between the hooks (see below), hooks whose Python or script does not exist, several registered installations, duplicate entries and hooks of Stimmwerk next to it (then every answer would speak twice) |
| `Command` | only on Windows and only as an error: `/speak` is an older copy, `register` renews it |
| `Variable` | the settings the stop hook runs with |
| `Tempo` | only as an error: `SPEAK_TEMPO` is not a number from 0.5 to 2.0, every answer fails |
| `Version` | state of this clone (`git describe`), in the Mac app from the file `VERSION` |
| `Compute` | with `SPEAK_REMOTE`: whether ssh answers, state of the clone there and state of the service; otherwise the service here. `off` is not an error, the first job starts it |
| `Player` | in remote mode the player here |
| `Device` | per device from `SPEAK_DEVICES`: idle time and player, or that ssh does not answer. A sleeping device is only a notice as long as another one answers |
| `Mute` | as a notice every muted device, since when and until when, and an expired deadline whose file still lies there; as a notice every muted project with its deadline (only on the device that computes), as an error an unreadable `muted-projects`; as a notice a running solo with its deadline and projects, as an error an unreadable `solo-projects`; as an error a `SPEAK_MUTE_DURATION` in the file that is not a duration, as a notice one in `settings.json`, where it does not apply |
| `Volume` | as a notice a volume of this device below 100 %, at 0 % with "so silent" |
| `Microphone` | only with `microphone on`: whether the service here has paused right now and because of which program, otherwise what `microphone.py` reports; as a notice where the pause does not work (no own service, no macOS 14.2 or later) or a running service does not know it yet; as an error a core without `microphone.py` |
| `Headphones` | only with `headphones on`: the output device; as a notice when it is not a pair of headphones or cannot be determined and everything therefore stays silent, when SoundSource is running or when the running service does not know the switch yet; as an error a core without `headphones.py` |
| `Let finish` | only as a notice: with `let-finish off`, that questions and approvals interrupt running answers, or that the switch has no effect here because no service of its own plays; with `let-finish on`, that the running service is older and still interrupts |
| `Ducking` | only with `duck on`, as a notice: how loud other sounds stay while speaking and whether the Mac app ducks right now; without a running watch, that it works only with the app; with SoundSource running, that it rests and why; outside macOS, that it does not work there |
| `Marker` | only with `marker on`: that the speech marker appears as a quote line in apps, as a notice if the hook MessageDisplay is missing |
| `SoundSource` | also without `duck on`, as a notice: programs that are backed up as ducked in SoundSource, with the value before, and who restores them; after 30 minutes without success, that the sliders are to be checked by hand |

The comparison runs per variable between the hooks that use it: `SPEAK_REMOTE` and
`SPEAK_REMOTE_REPO` between Stop, StopFailure, UserPromptSubmit and the announcements while
waiting (Notification, PreToolUse, PermissionRequest; the prompt hook needs them for the stop on
the Mac), `SPEAK_DEVICES` and `SPEAK_IDLE` between Stop, StopFailure and the announcements. If
they differ, that is an error. If voice, tempo or volume differ between Stop, StopFailure and the
announcements, that is only a notice. If the announcement while waiting is only partly
registered, say only Notification, `check` reports that as a notice; `register
--announce-waiting` adds the missing hooks. If the hook StopFailure is missing next to Stop, say
in an older setup, that is a notice as well; `register` adds it.

If something is missing, the line contains `ERROR:`, and the command ends with exit 1;
`Notice:` does not change the exit code. `check --json` prints the same as one JSON line, with
`lines` (area, level, text), `core` (this script) and `hooks_core` (the scripts that
`settings.json` calls; empty without entries or without the file, `null` if the file is not
readable). Limit: `check` does not read hooks in the settings of a project
(`.claude/settings.json`) or in `settings.local.json`; if they are registered only there, it
reports them as missing.

**Setting values:** `claude_speak.py set NAME=VALUE` writes a line into the settings file (see
"Settings"), leaves comments and other lines alone and reports when `env` or a prefix in
`settings.json` overrides the value; `NAME=` without a value removes the line. If the file is a
symlink, the command writes its target. It rejects a voice that does not exist, a tempo outside
0.5 to 2.0 and a `SPEAK_MUTE_DURATION` that is not a duration from one minute to 24 hours with
exit 1. With `--json`, `effective` names the value the stop hook runs with afterwards (file,
above it `env`, above that the prefix before the stop hook; `null` if none sets it); the Mac app
sets its check mark from it. For `SPEAK_MUTE_DURATION` only the file applies.

## Measuring the wait

How long it takes from the event in Claude Code to the first sound, every job cuts into links
itself. The hook gives it an ID (environment `SPEAK_CHAIN`, to the service as the field `chain`)
and writes moments in milliseconds:

- **`playback.log`:** a line `Chain:` of the hook (stdin read, waiting for the transcript with
  its outcome, handover, for an approval with `call`, whether the hook found its call: `found`,
  `later`, `none`, `several` or `marker`; `rejected` stands there only if a marker before it
  sounded, otherwise the line `Chain:` is missing; after `later` a line `supplied` follows; plus
  `permission_mode`, the mode of the session), with device choice one of the background process (device choice
  with its kind `choice`: `immediate`, `all` or `deadline`, waiting for `playback.lock`, call of
  `speak.sh`, path), on the way over another device one more at the end. Text and values from
  `tool_input` do not go into it, only name and ID of the tool call.
- **`speech_service.log`:** per job a line `Received:` and exactly one end line `Job:` with
  `reason` (done, aborted, paused, silent, stopped, superseded, expired, error) and the moments
  from the receipt: queue, microphone query, lock of the player, first chunk computed, start of the player
  with its reason and buffer level, first audible sound at the DAC (`sound_ms`) and the silence
  at the start of the sound. Plus `first_streamed`, the compute time per second of audio by which
  the service decides on streaming (`stream_factor`), the starts of the player (`starts`, more
  than one means an underrun) and the time without sound after it (`gaps_ms`). `voice` names per
  sentence the similarity with the recording of the voice, raw and without what all voices have in
  common, `voice_foreign` the same values of the rejected versions. If the service waits
  for the result of a call, the receipt carries `watched`; if the result ended the announcement, the
  end line `superseded` also carries `settled`, and `result_ms` says when the service found it. The
  approval of a subagent carries `subagent` in the receipt. Jobs without an ID, such as from other
  devices, get both lines too; so the evaluation shows behind whom a job waited.

`tools/chain.py` joins both and prints median and p90 per link and event, plus the share of the
links in the slowest 10 %, the first chunk and the underruns split by streaming, and what does
not go into the numbers. Over all receipts in the service, also the delivered ones of other
devices, it shows the wait in the queue by cause (ordinary, priority, delivered; own or other
session; the time until the end of the cause separately) and the rest of the own announcement
that was still sounding when a job of the same session came in:

```bash
.venv/bin/python tools/chain.py --since 2026-12-08     # table
.venv/bin/python tools/chain.py --json                 # machine-readable
```

It reads both logs together with the older generations (`.1` to `.3`). If `--since` reaches back
further than the earliest line, it says so, because the numbers would otherwise be incomplete
without showing it.

Where the sound plays on another device, the measurement ends when the first chunk is sent; a
service on another device writes its own log without the ID of this hook.

## Symptoms

| Symptom | Cause | Remedy |
|---|---|---|
| Local answers stay silent, `check` reports "Audio output failing", the symbol of the app carries an exclamation mark | The service could not open a stream for several jobs in a row, not even after a restart of PortAudio: the output device is missing, or Core Audio hangs. Delivered jobs of other devices go on. On 2026-12-10 (on Stimmwerk) every local answer stayed silent for twelve hours this way (`PaErrorCode -9986`, before it `'!obj'`); back then the restart did not exist yet, which fixes a dead device ID | Check the output device; `./speak.sh --quit` or in the app with ⌥ "Quit service", the next job starts it again. If even the restart of PortAudio hangs, the service restarts itself as a whole; if Core Audio itself hangs, `check` names that in a message of its own (below) |
| No answer sounds any more, `--status` permanently reports `"speaking": true` | A call to the audio output did not return. In the night to 2026-12-24 (on Stimmwerk) all answers stayed silent for nine minutes this way: the service aborted a stream at the very moment it ended on its own, and two threads in Core Audio waited for each other | The service detects that and restarts itself after about 10 s, what was waiting sounds afterwards. `check` names the restart and the trace for it. If it stays silent: `/voicemill-debug` or `./speak.sh --quit` |
| Nothing to hear, although `speech_service.log` reports every job with `audio_s` above 0 and `"aborted": false` | The sound output of the Mac hangs below voicemill. On 2026-12-07 (on Stimmwerk) it was SoundSource: Music and the browser sounded, Python, `afplay` and Telegram stayed silent, also over the built-in speaker | Quit SoundSource and start it again; after that the running service sounded again without a restart of its own. Cross-check: `afplay /System/Library/Sounds/Ping.aiff` |
| The start of an announcement is missing, above all shortly after the start of the service, although `speech_service.log` reports the job with `"reason": "done"` | SoundSource mutes the sound of every program and plays it on itself. With a new process the start got lost, up to whole sounds of 3 s (measured in Stimmwerk on 2026-12-23 over BlackHole, SoundSource 6.3.1, macOS 27.3) | In SoundSource under Settings > Audio exclude the program the service starts from, say the terminal or T3 Code; after that every sound from T3 Code arrived in full. Volume and effects from SoundSource then no longer apply to this program. With a service from the terminal or the Mac app, which is called "python3.12" in SoundSource, the exclusion has not been tried |
| No notice when Claude asks or waits for an approval | Hooks PreToolUse and PermissionRequest missing and the approval came before about six seconds were over, or the session is not in conversation mode | `check`; the reason is in the lines `Announcement … without sound` and `Notice … without sound` on stderr of the hooks. In remote mode they need the same variables as the stop hook |
| A question or approval sounds only after a long answer of another session | Answers finish, that is the default | "Stop" in the app ends the answer; `let-finish off` lets questions interrupt from then on |
| Questions interrupt running answers although "Let answers finish" is on | The running service started before the update | `check` (line `Let finish`); `./speak.sh --quit`, the next job starts it again |
| Question only as "Claude has a question for you." | PreToolUse hook missing, the announcement would be longer than 400 characters, or the text looked like credentials (then a line in `playback.log`) | `check`, `register --announce-waiting` |
| No sound when Claude stops at the usage limit or at an error of the API | StopFailure hook missing (older setup), the same abort sounded within the ten minutes before, or Claude runs with `claude -p` | `check` (notice), `register`; the lines `Abort by error …` in `playback.log` name the reason |
| "Done, the answer is in the text." although a marker is there | The marker stands in backticks, in a code block, in a quote or in the middle of the text and counts as an example; or a code block before it is not closed | line `Speech marker only as an example` in `playback.log`; the marker belongs alone on the last line |
| A bot or a scheduled run speaks, or its answers end with `<!-- speak: … -->` | The service loads the user's settings, and the SessionStart hook turns the mode on | `SPEAK_OFF=1` in the environment of the service, such as `Environment=` in its systemd unit; then restart the service |
| No sound, `./speak.sh --status` reports `"state": "off"` | Hooks missing or not taking effect | check the hook entries; log `~/Library/Logs/voicemill/speech_service.log` |
| `Model cannot be loaded: … No Metal device available` | The service was started from a sandbox | Nothing more: the next job replaces the service. If that comes from the sandbox again, start the service once in the terminal |
| `Model cannot be loaded: … no CUDA-capable device is detected` (Linux) | Card not visible, say in a sandbox, in a container without a graphics card or with an empty `CUDA_VISIBLE_DEVICES` | check `nvidia-smi` in the same context; the next job starts the service again |
| `… out of memory` (Linux) | The graphics card is full, say because `narrate.sh` and the service compute at the same time | Make room, then again. If the loading failed, the next job starts the service again; if a running service fails, `./speak.sh --quit` first |
| Everything stays silent on this Mac, `check` reports "Core Audio has not responded since …", `--status` names `"hung": true` under `core_audio` | The sound service of macOS (coreaudiod) hangs. On 2026-12-24 (on Stimmwerk) that lasted from 01:47 to 09:25. The service asks it in a process of its own as soon as the audio output takes longer than 10 s to load or counts as failing, and reports the hang after a good 45 s, after errors only once a second probe fails | Answers for other devices go on. Here answers wait for 5 minutes and questions for 30, `--wait` ends with an error. A restart of the service does not help. First look whether macOS is waiting for a permission; otherwise "Restart Core Audio …" in the app or `sudo killall coreaudiod`, both cut off running calls and recordings. Only if the message stays: `sudo killall -9 coreaudiod`. voicemill never restarts Core Audio on its own |
| No sound, `playback.log` has `Reply without sound, speak.sh: …` | The service did not accept the answer | The reason stands behind it, say an unknown voice; `check` names wrong settings |
| No sound although the service runs | The answer carries no speech marker | call `/speak` again |
| Output breaks off in the middle of a sentence | stop word, or `SPEAK_INTERRUPT=1` and a new input or the report of a background agent in the same session | intended with the stop word; otherwise remove `SPEAK_INTERRUPT` |
| The voice lags behind the text | several inputs in a short time, the answers are queued | "Shh" empties the queue of the session |
| The speech marker is visible in the window | the terminal does not hide HTML comments | display only; in apps like T3 Code it is invisible, except with `marker on` |
| `marker on`, but no line with 🔊 in T3 Code | hook MessageDisplay missing, Claude Code older than 2.1.152, or the marker stands in a quote or after an open comment | `check` (line `Marker`), `register --display` |
| A marker `interim` stays silent | text and marker together over 200 characters, hook MessageDisplay missing, the session had already moved on, or the marker does not stand on one line | section "Interim sentence"; the log of the service has `"interim": true` and as `reason` `superseded` or `expired` |
| Remote mode: no sound | Mac not reachable, ssh asks for a password, or no player found | read `playback.log`; `echo "This is a sentence from the Mac." \| ssh <MAC> '<REPO>/speak.sh --deliver -' \| <player>` by hand |
| Device choice: sound on the wrong device or none | idle times other than expected, device does not answer, all over `SPEAK_IDLE`, or two devices in use at the same time (then the one that answers first applies) | read the lines `Device choice:` in `playback.log`, with idle time and answer time per device; `Device choice immediate missed` names a device that was unused for less time than the one chosen immediately |
| `playback.log`: `Playback on … aborted after … (upper limit)`, `Player ssh ended with 255` or `speak.sh on … did not end … after the player, ended` | The device fell asleep during playback, or the connection broke. ssh gives up after about 15 s, otherwise the playback ends at the latest at the upper limit (two minutes plus a quarter second per character) | nothing to do, the next answer plays again; if it happens often, check the sleep settings of the device |
| Device choice: device chosen, but nothing to hear | The player takes the default output of the device, such as a monitor instead of the built-in speakers | switch the output on the device (macOS: System Settings > Sound > Output) |
| The first sound does not come earlier, although mlx-audio 0.6.4 or later is installed | Tempo not 1.0, first job after loading, or the service last computed too slowly | `SPEAK_TEMPO=1.0`; the line `Job:` in the log of the service shows `first_streamed` and `stream_factor` |
| A sentence sounds like a foreign voice | The comparison with the voice did not notice it, because the other one is too similar, it changed only in the middle of the sentence or the sentence is shorter than 1.5 s; or the voice is exempt after three foreign versions | Read the line `Job:` in the log of the service (`voice`, `voice_foreign`); if it says that the voice still sounds foreign after 3 versions, `./speak.sh --quit` makes the service check again from the next job on |
| Streaming: short gaps in the middle of a sentence | The service computes hardly faster than the voice speaks | `chain.py`, lines `underrun` and gaps; if it stays that way, a tempo other than 1.0 turns streaming off |
| Windows, computed itself: pauses between the sentences | The card computes slower than the sound plays (`check`, line `Tempo`, factor below 1.3) | accept it, lower `SPEAK_TEMPO` or remote mode |
| Windows, computed itself: `Compute here: … off` and no sound | The service did not start or ended because of an error in the compute path | log `%USERPROFILE%\.local\state\voicemill\speech_service.log`; `./speak.sh --file 'Test.'` in Git Bash shows the error directly |
| `/speak file`: no player in the answer | The embed is not alone on its line, or the interface plays no embeds | check the line; older T3 Code versions on the iPhone show "Image unavailable" |

## Tests

```bash
.venv/bin/python -m unittest tests.test_claude_code -v
```

The tests do not start the service. They replace `speak.sh` by a script that records its
arguments, and they also run without MLX.
