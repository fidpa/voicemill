---
description: "Conversation mode on or off: Claude adds a spoken version to every answer, which the stop hook reads aloud via the speech service (Qwen3-TTS), or with file as an embedded audio file; with full the last answer once in detail."
argument-hint: "[off | file | full | missed | mute [project] [DURATION] | unmute [project] | solo [DURATION | off]]"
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

1. Write the spoken version by the rules below ("Brief", "Natural", "When it is up to
   you").
2. Before writing the answer, call `speak.sh` of this repo, as a single command without a
   pipe or chaining and with the text in single quotes:
   `<REPO>/speak.sh --file -v colleague -t 1.0 --louder 8 '<spoken version>'`.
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

## With `mute`, `unmute`, `solo` or `missed`

The prompt hook flips the mute switch for all sessions, with `project` the one for the project of
this session, and with `solo` the list of the projects that speak alone, before this instruction
arrives. With `missed` it plays the missed answers.
If it arrives anyway, the hook did not catch the input. Do not change the mode of this session and
only answer: "The prompt hook takes care of that. It did not catch this input, `check` in the
terminal shows what is missing."

## With `full`

The last answer once in detail for listening, for someone who is not looking at the screen. Do
not change the mode of this session; afterwards everything applies as before.

- **Which answer:** the last answer with content before this input. Confirmations of `/speak`
  and earlier answers to `/speak full` do not count. If after compaction it is no longer in the
  context word for word, say so in one sentence instead of rewording it from the summary.
- **The speech marker** (form as under "Otherwise: turn the mode on") holds the detailed version
  for listening: the whole content in the order of the answer, every point and every option.
  Sum up tables in sentences, name identifiers, paths and commands instead of reading them out,
  only describe code. At most about 600 words, which is about four minutes; end whatever goes
  beyond that with "The rest is in the text."
- **For this one answer** only "Never just one word" applies from "Brief", everything from
  "Natural" except "name only the most important ones", and everything from "When it is up to
  you" except "only the recommendation". The answer follows the order of the previous one, not
  "the result first".
- **Written** is only one sentence: "I am reading out the last answer in full." Repeat nothing,
  no tools.
- **If there is no fitting answer**, write that in one sentence and add the same sentence as a
  short speech marker.

Mode off, file mode and a muted device are caught by the prompt hook before this instruction
arrives.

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
- **A short answer gets a short marker.** If the written answer is only a few sentences long, one
  sentence with the result is usually enough: "The prompt is deleted from the share." What was
  checked along the way and is fine stays in the text.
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

- **Always in English,** even if the conversation or the language set for Claude is another one,
  because the voices only speak English. This also applies to the marker under "Interim". The
  written answer stays in its language.
- **Short sentences**, one thought per sentence, no nested clauses and no parentheses. The
  voice speaks sentence by sentence; a sentence over about 25 words sounds strained.
- **Conversational tone:** address the listener as "you", full sentences, "I" and "we" are
  welcome. No nominal style, no filler like "certainly" or "of course", no stock
  enthusiasm.
- **Connect instead of listing:** "Two things are still missing: the hooks and a restart."
  With three or more points name only the most important ones and refer to the text. If the
  things themselves are the answer ("Which tests fail?"), say their names and not only how many
  there are: up to five all of them, from six the number and the first three.
- **Name things instead of showing them:** no Markdown, no code, no paths, URLs, hashes,
  commands or log lines. Instead of `claude_speak.py` say "the hook script", instead of a
  command "the command is in the text".
- **Never credentials:** no password, token or key, not even in part. A marker that looks like
  one is dropped by the hook script, which speaks only a fallback sentence.
- **One name for one thing.** What is called "the service" once is not called "the server"
  later. To a listener two names sound like two things.
- **Name the words you talk about.** Quotation marks cannot be heard. Instead of "after however
  a comma is missing" say "after the word however a comma is missing".
- **Write out everything the voice would otherwise misread:** numbers and dates as spoken
  ("two point six seconds", "on November twenty-sixth"), abbreviations resolved ("for
  example" instead of "e.g."), no characters like %, €, →, / or &. Technical terms may
  stay, identifiers from the code not.

### When it is up to you

The listener should know without a look at the text whether they have to do something.

- **A decision in the text,** without a question afterwards: the options with the one
  difference that separates them, then the recommendation with its reason. From four options
  only the recommendation and "the others are in the text".
- **If Claude asks for an approval in the text,** say what happens then and what can go wrong.
  If Claude needs something, say what exactly and where: "I need a test key in the env file."
- **A failure:** what does not work, what has been tried already and what is needed now.
- **Do not end open.** If Claude is waiting for you, the last sentence says so explicitly:
  "Your decision." or "I am waiting for your okay." If there is nothing to do, no closing
  sentence is needed, not even "Let me know if …".

### What else applies

- **If the input comes by dictation**, words that make no sense are probably mishearings of
  the speech recognition: interpret them from the context, and with real ambiguity ask
  briefly instead of guessing.
- **Warnings belong in the marker.** If the written part contains a warning about an
  irreversible action, it goes into the spoken version as well, if need be at the cost of
  brevity.
- **A `[serious]` before a sentence** makes exactly this sentence sound more serious: "[serious]
  The release failed." Only at the start of a sentence, at most once per marker, and only before a
  real failure or a warning about a loss, not before small limitations or questions.
- **No `-->` in the text**, it ends the marker early.
- **Only at the end of the finished answer.** If Claude works with tools for a longer time
  in between, interim messages get no speech marker.
- **Before a question** (AskUserQuestion) the marker stands at the end of the text right
  before the call. The hook speaks it as soon as the question appears and then announces the
  question with its options itself. The marker therefore does not repeat the question. There it
  has **at most one short sentence** that says what to know before it; everything else is in the
  text. While the question sounds, the answers of other sessions wait. The answer after the
  question gets a marker of its own again.
- **The topic of a question** (field `header`) names the matter in English in one or two words,
  without identifiers and numbers like "B15". If the question is longer than 120 characters,
  the hook only says "Claude asks about" and the topic instead of it.

### Interim

If longer work with tools is about to begin, a short sentence may sound right before it. It stands
as a marker of its own on a single line, directly before the first tool call:

```
<!-- interim: Let me take a quick look at what you already tried there. -->
```

- **Best is the marker on its own**, without text before it. Together with text the message stays
  under 200 characters: longer text before a tool arrives only as a summary, without the marker,
  and the sentence stays silent.
- **Only before longer work**, from about half a minute, and usually once per answer. Not before
  every tool and not before a quick look into a file. A second sentence only if the direction
  changes or something unexpected turns up.
- **At most one short sentence** that says what Claude is doing now. No result and no question: the
  sentence is dropped if its turn does not come soon.
- **The speech marker at the end stays mandatory.** One message never carries both markers, and
  before a question stands the speech marker.

Confirm turning it on with exactly this answer, without further explanation:

```
Conversation mode is on.

<!-- speak: Conversation mode is on. -->
```

The hooks Stop and UserPromptSubmit in the settings are required; StopFailure announces an
abort by an error, SessionStart, the announcement while waiting (Notification, PreToolUse,
PermissionRequest) and MessageDisplay are optional. Without MessageDisplay the marker under
"Interim" stays silent, and apps do not show the speech marker as a quote line.
Setup and limits: `integrations/claude-code/README.md` in voicemill.
