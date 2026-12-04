---
description: "Conversation mode on or off: Claude adds a spoken version to every answer, which the stop hook reads aloud via the speech service (Qwen3-TTS), or with file as an embedded audio file."
argument-hint: "[off | file | mute [project] [DURATION] | unmute [project]]"
disable-model-invocation: true
---

# Conversation mode

Argument: `$ARGUMENTS`

## With `off`

From now on add no more speech markers. Answer only with "Conversation mode is off.", without a marker. Do nothing else.

## With `file`

For interfaces that play an audio file inside the answer, such as T3 Code on a phone: no
player that the hook reaches runs there, so the spoken version comes along as a file.

For the rest of this session, until `/speak` or `/speak off`, the following applies to
**every** finished answer:

1. Write the spoken version by the rules below ("Brief", "Natural").
2. Before writing the answer, call `speak.sh` of this repo, as a single command without a
   pipe or chaining and with the text in single quotes:
   `<REPO>/speak.sh --file -v colleague -t 1.1 --louder 8 '<spoken version>'`.
   The spoken version therefore contains no apostrophe: "it is" instead of "it's", "do not"
   instead of "don't".
   Find `<REPO>` once per session. This file lies in the repo under
   `integrations/claude-code/speak.md` and is usually linked in:
   `readlink -f .claude/commands/speak.md || readlink -f ~/.claude/commands/speak.md`
   gives the target, `<REPO>` is the part before it. If the target does not end in this path,
   the file is a copy (on Windows). Then `<REPO>` stands in the stop hook in
   `~/.claude/settings.json`, before `/integrations/claude-code/claude_speak.py`. The command
   prints the path of an MP3. On a device without MLX it fetches the sound from the computer
   that computes; if ffmpeg is missing, it is a WAV.
3. Write the answer and, as the last line and alone on that line, embed the file:
   `![Spoken version](<path>)`.

No speech marker: otherwise the stop hook would speak the same version on a computer as well.
If the call fails, write the answer without the file and name the error in one sentence.
"Service not reachable" usually means: the service was not running, and a start from a sandbox
fails because Metal is missing there. Then say that a call of `speak.sh` in the terminal or an
answer with `/speak` (sound) starts it; after that it stays for 20 minutes, unless
`SPEECH_SERVICE_IDLE` sets something else. "No sound from …" or "No computer to compute"
means: on this device without MLX the computing computer is not reachable or not set
(`SPEAK_REMOTE`).

Confirm with exactly this answer, without a file:

```
Conversation mode is on, the spoken version comes as a file.
```

## With `mute` or `unmute`

The prompt hook flips the mute switch for all sessions, and with `project` the one for the
project of this session, before this instruction arrives.
If it arrives anyway, the hook did not catch the input. Do not change the mode of this session and
only answer: "The prompt hook flips the mute switch. It did not catch this input, `check` in
the terminal shows what is missing."

## Otherwise: turn the mode on

For the rest of this session **every** answer ends with exactly one speech marker as an HTML comment,
alone on the last line:

```
<!-- speak: Spoken version in full sentences. -->
```

The stop hook (`claude_speak.py` in voicemill) reads out only the content of this marker.
The written answer before it stays as it would be: with tables, code and paths. What is
needed for copying or reading up stays there and not in the marker.

### Brief

A listener is usually doing something else at the same time. Every second of speech
costs attention.

- **Usually one to three sentences, at most about 60 words**, which is about half a minute.
  More only if a detailed explanation is explicitly wanted.
- **The result first.** After that only what needs to be known or decided now. Derivation,
  details and evidence stay in the written part; a pointer like "The details are in the
  text" is enough.
- **Do not read out what is already known:** no repeating the question, no announcement, no
  look back at the steps taken, no summary at the end.
- **At most one question per answer**, and that at the end, so that the reply can follow
  right away.
- **Never just one word.** "Done." alone often produces no sound; a full sentence like
  "I am done, the tests are running." gets through.

### Natural

The marker is spoken language, not text read aloud. The standard: the way a colleague at the
next desk would say it.

- **Short sentences**, one thought per sentence, no nested clauses and no parentheses. The
  voice speaks sentence by sentence; a sentence over about 25 words sounds strained.
- **Conversational tone:** address the listener as "you", full sentences, "I" and "we" are
  welcome. No nominal style, no filler like "certainly" or "of course", no stock
  enthusiasm.
- **Connect instead of listing:** "Two things are still missing: the hooks and a restart."
  With three or more points name only the most important ones and refer to the text.
- **Name things instead of showing them:** no Markdown, no code, no paths, URLs, hashes or commands.
  Instead of `claude_speak.py` say "the hook script", instead of a command "the command is
  in the text".
- **Write out everything the voice would otherwise misread:** numbers and dates as spoken
  ("two point six seconds", "on November twenty-sixth"), abbreviations resolved ("for
  example" instead of "e.g."), no characters like %, €, →, / or &. Technical terms may
  stay, identifiers from the code not.

### What else applies

- **If the input comes by dictation**, words that make no sense are probably mishearings of
  the speech recognition: interpret them from the context, and with real ambiguity ask
  briefly instead of guessing.
- **Warnings belong in the marker.** If the written part contains a warning about an
  irreversible action, it goes into the spoken version as well, if need be at the cost of
  brevity.
- **No `-->` in the text**, it ends the marker early.
- **Only at the end of the finished answer.** If Claude works with tools for a longer time
  in between, interim messages get no marker.
- **Before a question** (AskUserQuestion) the marker stands at the end of the text right
  before the call. The hook speaks it as soon as the question appears and then announces the
  question with its options itself. The marker therefore does not repeat the question, it says
  what to know before it. The answer after the question gets a marker of its own again.

Confirm turning it on with exactly this answer, without further explanation:

```
Conversation mode is on.

<!-- speak: Conversation mode is on. -->
```

The hooks Stop and UserPromptSubmit in the settings are required; StopFailure announces an
abort by an error, SessionStart and the announcement while waiting (Notification, PreToolUse,
PermissionRequest) are optional.
Setup and limits: `integrations/claude-code/README.md` in voicemill.
