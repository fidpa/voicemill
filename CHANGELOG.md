# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.22.0] - 2027-01-02: Read selected text aloud from any program, a serious tone for warnings

Ported from Stimmwerk v0.65.0 to v0.67.0.

### Added

- **Read selected text aloud from any program.** With the Mac app, "Read aloud with voicemill" stands in the
  Services menu and after a right-click on selected text. What is playing ends, a question follows after the
  text. The same text chosen once more ends the reading. It also sounds when voicemill is muted or set to
  speak only with headphones. Line breaks and hyphenation from PDFs and mails are joined, web addresses are
  left out. If the model has to load first, a quiet sound confirms the click. Open the app once after the
  update, otherwise the entry is missing.
- **`speak.sh --selected`** speaks a text in the same way, `--stop --selected` ends only that text.
- **Claude can have a sentence spoken seriously.** With `[serious]` before a sentence in the speech marker, the
  service makes exactly this sentence from a seriously spoken recording of the same voice. The rules of
  conversation mode provide for it only before a real failure or a warning. The recording for
  `coworker-young` is included; with the other voices the bracket is dropped. A voice of your own gets the
  tone with `<name>/serious.wav` and `serious.txt`. The difference is a nuance: with `coworker-young` the
  pitch range fell from 9.5 to 7.4 semitones.
- **Another name for a project.** `SPEAK_NAMES='.claude=Control-Center'` replaces the folder name in the
  announcement, menu, history, mute list and solo. `check` reports a part that is not a pair.

### Changed

- The log of the speech service names only the length of selected text, never its wording.
- **Less memory while streaming.** The audio of a long text lay in memory twice; with 100,000 characters it
  is now 635 instead of 1,231 MB (measured on Stimmwerk).
- **The volume in "Set voicemill volume" is a number field** instead of a slider. Existing shortcuts stay
  valid.
- **A release now needs a commit whose checks are green,** and an older version no longer replaces a newer
  one in Homebrew.

### Fixed

- **"Mute voicemill" suggests 2 hours instead of 2 minutes.** The Shortcuts app took only the number from the
  default and showed it in minutes. Check the duration in a shortcut you have already created.
- **"Cancel" ends the download of the models.** The bar stopped, but about 3 GB went on loading in the
  background, even after quitting the app. The same applied to Ctrl-C with `models.py load`.
- **"Register" waits until the change is settled.** A quick click could write into the settings of Claude
  Code before the window could show what changes. If the preview for switching to the app fails, the window
  now names the reason.
- **The setup window no longer cuts anything off.** The content scrolls, the buttons stay at the bottom.
- **A broken `settings.json` no longer silently changes the voice.** The app keeps what applied, and the
  status line says "Conversation mode cannot be checked". `check --json` reports `hooks_core: null`.
- **The app stays open after a shortcut if you have used it.** macOS closed an app started by an action about
  30 seconds later, even if you had opened its menu in the meantime.
- **A volume above 100 no longer holds up a shortcut.** macOS asked for another value and waited. Now the
  action ends at once with an error.
- **Lowering other sounds reports when it does not work.** If Core Audio refused it, the music stayed loud and
  the menu showed nothing. A new output device now tries again. Music also no longer stays quiet if the
  device changes exactly while fading out, and the notice in the menu stays until you switch off and on.
- **No announcement for a command that is already rejected.** Claude Code rejects some commands itself, for
  example with its check of delete commands, and voicemill still said that Claude was waiting for approval.
- **Approvals from a workflow fall silent as soon as the command is done.**
- The menu and notifications keep running while the questions about removing and about an update are open.
- The app no longer ends with the service if that one quits exactly during a query.

## [0.21.0] - 2026-12-31: Actions for the Shortcuts app, keyboard shortcuts, right-click to stop

Ported from Stimmwerk v0.63.0 to v0.65.0.

### Added

- **Five actions for the Shortcuts app.** The Mac app offers "Speak with voicemill", "Stop voicemill",
  "Pause voicemill", "Mute voicemill" and "Set voicemill volume". Before, a shortcut needed a shell
  command for that. Mute applies for a duration of 1 minute to 24 hours (2 hours by default) and, like
  unmute, to all devices you have set up. From macOS 26 on the actions can also be put into automations.
  In Stimmwerk they have so far been tried only in shortcuts started by hand or from the terminal.
- "Speak with voicemill" can wait until the text has been spoken. If you abort the shortcut, exactly this
  text stops.
- **Keyboard shortcuts in the Mac app.** "Keyboard shortcuts …" in the menu turns on system-wide shortcuts
  for Stop, Pause, Replay and Mute. Suggested are ⌃⌥⌘S, ⌃⌥⌘P, ⌃⌥⌘R and ⌃⌥⌘M; you can change or remove each of
  them in the same window. They are off by default. They need no permission in the System Settings and also
  work while T3 Code is in front, which swallows the keyboard shortcuts of the Shortcuts app (measured on
  Stimmwerk).
- The window refuses shortcuts that macOS or another command of the app uses. If another program uses the
  same shortcut, usually only voicemill still reacts (measured on Stimmwerk); the app cannot detect that.
- **A right-click on the symbol stops.** A right-click or ⌃-click on the symbol in the menu bar ends what is
  playing without opening the menu.
- **`key-unmute`** lifts the mute switch on all devices without toggling.
- `speak.sh --pause`, `--resume` and `--pause-toggle` print the result for a script with `--json`.

### Changed

- **`key-mute` ends with exit 1 if this device could not be switched.** Before, it reported success then
  too. Another device that is not reachable is still only named in the message.
- Building the Mac app now needs Xcode. The Command Line Tools lack the tool that describes the actions.
- **"Source code" under "About voicemill" opens the source code.** The link in the Mac app now leads to
  the README and the files of the installed version, instead of to its release page.
- **The menu of the Mac app separates speaking from setup.** A line now stands between the switches for
  speaking ("Let answers finish" to "Lower other sounds") and "Conversation mode", "Notify when Core
  Audio hangs" and "Start at login".
- **A short answer gets a short spoken version.** `speak.md` now says that after a written answer of a few
  sentences one spoken sentence with the result is usually enough. Before, Claude often also read out
  what it had checked along the way.

### Fixed

- **The spoken version is in English in every session.** `speak.md` did not say so. With another
  language set for Claude Code, or in a conversation in another language, Claude could write the speech
  marker in that language, and the English voice read it out. The written answer keeps its language.
- **`key-mute` also reaches the computer that computes if it stands only in `settings.json`.** Before, it
  worked there only if `SPEAK_REMOTE` was in the settings file.
- **The pause no longer says "nothing is sounding" while another computer or "Replay" plays here.** That
  happened on devices that only play. It still cannot stop this sound, but now it says so.

## [0.20.0] - 2026-12-30: Play everything from a point in the history, faster hooks

Ported from Stimmwerk v0.62.0 to v0.63.0.

### Added

- **Play everything from a point in the history.** "Play everything from …" in the menu "History" of
  the Mac app or `claude_speak.py missed --since N` (the number from `history`) plays every answer from
  the chosen entry to the newest, the oldest first, also those already heard. This helps if you were
  away only briefly: up to 30 minutes without input answers count as heard, and "Play missed answers"
  does not find them.
- Interim sentences, the announcements of questions, approvals and aborts, and silent projects stay
  out; the command names how many answers from silent projects are missing. Stop and "Shh" end
  everything. If there is nothing to play from the point, the command ends with exit 1.

### Changed

- **The hooks of Claude Code start faster,** because Python compiles the hook script anew at every call
  and the file is about a seventh smaller. In Stimmwerk the hook for the display took a median of 84
  instead of 108 ms on a Mac mini M4 Pro (41 calls each with Python 3.12); not measured for voicemill.
- **`register`, `unregister`, `set` and `check` are in `hook_setup.py`** next to `claude_speak.py`. You
  still call them through `claude_speak.py`, and existing hook entries stay valid. If you copied the
  hook script by hand, you need both files for these four commands. If the second one is missing, they
  say so, and the hooks go on speaking.
- **The log tells both ways apart.** `playback.log` says "Missed answers" or "Playing from a point".

### Fixed

- **Interim sentences of other devices are marked in the history.** This was missing when the Mac
  computes for another device. If the interim sentence was the newest entry, `replay --full` said there
  was only a short version instead of reading the answer before it. Older entries stay without the mark.
- **The build of the Mac app notices missing files.** If a file of the copy list is missing or a module
  of the core does not load in the bundle, `app/build.sh` aborts. Before, it checked only nine names;
  any other missing file would only have surfaced on the user's Mac.

## [0.19.0] - 2026-12-29: Play missed answers, pause by hand, speak only with headphones, a check for foreign voices

Ported from Stimmwerk v0.60.0 to v0.62.0.

### Added

- **Play missed answers.** `/speak missed`, `claude_speak.py missed` or "Play missed answers" in the
  Mac app plays the last answer of every session if it stayed silent because no device was in use or
  the device was muted. The oldest comes first, each with its project. Sessions you have answered and
  everything older than twelve hours stay out, muted projects too. Stop ends it entirely.
- **Pause by hand.** `claude_speak.py key-pause`, "Pause" in the Mac app or `speak.sh --pause` pauses
  what the speech service plays and what is waiting. "Resume" begins with the sentence that had
  started. After 30 minutes the pause ends. Waiting answers then count as missed, only the latest
  question of each session still sounds.
- **Speak only with headphones** (macOS only, off by default). `claude_speak.py headphones on` or the
  switch in the Mac app: if the sound does not land on headphones, everything stays silent on this
  Mac, questions too, and counts as missed. If you disconnect the headphones in the middle of an
  answer, it does not move to the speaker. `headphones device-on` confirms a device that does not
  report itself as headphones. So far the switch was checked only in Stimmwerk, on a desktop Mac, not
  yet in voicemill itself and not on a laptop.
- **The speech service compares every sentence with the recording of the voice before it sounds.**
  Rarely the model speaks a sentence with another speaker. The service checks the first 1.5 seconds
  and computes a foreign sentence anew up to twice, which then costs one to two seconds (measured in
  Stimmwerk). If all three
  versions sound foreign, it plays the last one and no longer checks this voice until the restart.
  Its log names the similarity per job (`voice`, `voice_foreign`). A very similar voice, a change in
  the middle of a sentence and sentences under 1.5 seconds go unnoticed. Not available on Windows.

### Changed

- **The speech service follows the output device of macOS.** If you connect AirPods or choose another
  output, it speaks the next answer there. Before, it stayed with the device that applied when it
  started until that one no longer opened.
- **If the audio output breaks off in the middle of an answer,** the service reports it as aborted
  instead of done, and the rest no longer sounds with the next answer.
- **Stop also ends a player that hangs.** Before, it could block the output on the device afterwards.
- **What expires in a pause counts as missed** and can be played later, also with a busy microphone.
  The same goes for answers that were still waiting when you muted.
- **"Replay" declines during a pause** instead of silently waiting for its end.
- **A stop word does not begin a new turn.** Before, "Shh" counted internally as a reply to the
  session.
- **The README begins with the installation of the Mac app.** "Quick start" follows the video and
  leads from Homebrew or the DMG to the first spoken answer. The clone for audiobooks comes after it,
  and the description of the app menu is under "Usage".

### Fixed

- **`register` silenced hooks with `python3` without a path.** The guard in front of them looked for
  Python in the folder of the project instead of the search path, the hook ended silently, and no
  answer sounded any more. The guide for remote mode writes the call this way. If you are affected,
  run `register --apply` once more with the same options, that repairs the entries.
- **`register` did not recognize two forms of entries.** If a hook called the script without Python in
  front of it, every further run put a new hook next to it. A wrong subcommand, such as `Stop` instead
  of `stop`, counted as "Nothing to do" although the hook never spoke. Now it is corrected. If the
  entry calls something else as well or is written with `args`, `register` reports a conflict.
- **Half an emoji silenced the answer.** If the answer contained only one half of the character
  (`\ud83d`), the hook broke off. It now leaves the half out, also in questions, approvals and interim
  sentences.

## [0.18.0] - 2026-12-27: Answers finish before a question sounds, the speech service outlives its session, checks for narrated chunks

Ported from Stimmwerk v0.57.0 to v0.60.0.

### Added

- **Switch "Let answers finish"**, in the menu of the Mac app and as
  `claude_speak.py let-finish [on|off] [--json]`. It applies to all projects on the device and works
  without a restart of the service, also while an answer is sounding. Without a value the command
  names the state. `speak.sh --status` names the switch in the field `let_finish`, and `check`
  reports in the line `Let finish` when it is off, when it has no effect on this device and when an
  older service is still running that goes on interrupting.
- **`narrate.sh --check-voice SCORE`** compares every chunk from 1.5 seconds on with the reference of
  the voice and makes it anew up to three times if it is less similar. Now and then a chunk sounds
  like another speaker. Not available on Windows.
- **`narrate.sh --check-command PROGRAM`** calls a program of your own per chunk with the WAV and the
  text, such as a speech recognizer. Exit 0 means all right, 1 make anew, everything else not
  checked. If a chunk stays flagged after all versions, the run takes the best one and names it in
  the log; the summary counts replaced and flagged chunks.
- **The speech service logs every end with its reason**, in `speech_service.log` as the line
  "Service … ends: …": `--quit`, SIGTERM, idle time, replaced core of the Mac app, hanging audio
  output or an error. With `--quit` it names the calling process and its ancestors with name and PID,
  without their arguments; on Windows it says "unknown". Without such a line only a crash or a
  SIGKILL from outside remains.
- **`speak.sh --id-from FILE`** instead of `--until-result ID`: the service reads the ID of the tool
  call from the file as soon as it is there, even while the announcement is already sounding.
- The timing points of a question or approval name the mode of the session (`permission_mode`), and
  `tools/chain.py` lists the gaps after an underrun separately for streamed jobs and for those in one
  piece.

### Changed

- **A running answer finishes before a question or approval of another session sounds.** Before, it
  paused after the running sentence, and the rest followed afterwards. The question still comes before
  all waiting answers. In Stimmwerk the announcement would have waited 12 seconds longer at the
  median and 97 in the longest of 91 cases. `let-finish off` brings the old behavior back. After the
  update the new default applies as soon as the service restarts (`./speak.sh --quit`).
- **Approvals sound up to two seconds earlier.** The hook waits at most one second instead of three
  for the call in the transcript, because Claude Code writes an answer only when it is complete and
  asks for its first commands before that. The hook goes on searching afterwards, so that the
  announcement still falls silent with the end of the command.
- **Narrating uses temperature 0.5 instead of 0.9 on the Mac and on Linux.** Sentence ends
  succeed more often with it: in Stimmwerk 30 instead of 88 of 633 chunks of a cloned German voice
  stayed without run-on, and the compute time fell by 22 %. With the English voice `narrator` it
  makes little difference, 1 of 90 chunks stayed without run-on at either temperature. The
  conversation mode and Windows keep the default of the model. Narrations that were started before
  the update compute their chunks anew once.

### Fixed

- **The speech service no longer ends with the session that started it** (macOS and Linux). At the end
  of a Claude session T3 Code ends all processes that came from it with SIGKILL. That also hit the
  service all sessions share: a running announcement broke off, and the next one waited until the
  model was loaded again. The service now detaches itself from the session at the start.

### Measured

- **The clean sentence end depends on the voice** (45 chunks of the README, Mac mini M4 Pro,
  2026-12-27). When narrating with `colleague`, 89 of 90 chunks stayed without run-on, because the
  level in the pause before the filler word drops too little. Such a chunk is computed four times,
  and its sentence end stays harder. `narrator`, the default for audiobooks, had 1 of 90. The
  conversation mode works without the run-on and is not affected.

## [0.17.0] - 2026-12-24: A hanging speech service restarts itself, answered questions fall silent, vocal sounds

Ported from Stimmwerk v0.52.0 to v0.57.0.

### Added

- **The speech service detects a hang and restarts itself.** If a call to the audio output does not
  return for 10 seconds, or a job the service plays itself makes no progress for 60 seconds, a new
  service takes over and speaks what was still waiting. Deliveries to other devices that are running
  break off. After two restarts in ten minutes only the next job starts a service again. In Stimmwerk
  a real hang on a Mac mini M4 Pro was over after 13 seconds, and all three waiting jobs arrived; a
  hang while restarting PortAudio is checked only with the tests.
- **A trace for every hang**, `hang-<time>-<PID>.txt` next to the log, names where every thread
  stood. The last three stay. `--status` names `standstill` and `recovered`, `check` reports both in
  words, the Mac app shows a hang like a failing audio output.
- **If Core Audio hangs, the speech service goes on delivering to other devices and says so.** It
  loads the model separately from the audio output and reports the hang after a good 45 seconds, in
  the log, in `--status` (field `core_audio`), in `check` and at the symbol of the app. Answers on
  the Mac itself wait up to 5 minutes, questions up to 30; `--wait` ends with an error. Checked only
  with an artificially blocked loading of the audio output, not with a real hang of coreaudiod.
- **Mac app: "Restart Core Audio …"**, visible only during a hang, with a warning and the password
  dialog of macOS. voicemill never restarts Core Audio on its own. Whether the dialog appears during
  a real hang is open; `check` names the command for the terminal.
- **Mac app: "Notify when Core Audio hangs"**, off by default, one notification per hang.
- **`/voicemill-debug`** looks for the cause in Claude Code when the voice stays silent, and restarts
  a hanging service. The link to `integrations/claude-code/voicemill-debug.md` is created once by
  hand, `register` does not do it.
- **Vocal sounds in conversation mode.** If a speech marker contains `[laugh]`, the service plays a
  recording from `<voice>/vocals/` at this spot, with several never the same one twice in a row. If
  the voice does not have the sound, the bracket is dropped. The voices that come along have none.
  `narrate.sh` and the web page still read the word in brackets as text.
- **`speak.sh --until-result ID --transcript FILE`** ends a job as soon as the result of this tool
  call stands in the transcript of Claude Code, with `--success-only` only on success, with
  `--result-from MS` only from that moment on. **`speak.sh --subagent`** marks a job from a subagent;
  `--supersede` ends it only if the new job is marked the same way.
- **`check` reports three more values with which the voice stays silent or speaks differently than
  set**: a `SPEAK_VOICE` that does not exist, a `SPEAK_LOUDER` outside 0 to 15 and a `SPEAK_IDLE`
  that is not a number of seconds. `set` now rejects the last two. `SPEAK_IDLE=2h` silently counted
  as 1800 seconds before.
- `tools/microphone.py --probe` checks whether Core Audio responds.

### Changed

- **A question falls silent as soon as it is answered**, about 0.1 seconds after the answer, even in
  the middle of a word. Before, the announcement went on until the same session sent its next answer.
  No new hook is needed. In the terminal that also applies to an accepted plan; in T3 Code the
  announcement of a plan ends with the next answer as before.
- **The announcement of an approval ends with the approved command.** Claude Code does not report the
  granting itself, so with a long command it plays to the end.
- **The read-aloud text reports what it leaves out** before the first chapter and from the glossary
  or a bibliography on, with page and word count, and the size of the footnotes (`readaloud.py`
  1.1.0). It begins at the first chapter only if "1.1 …" or "2 …" follows, otherwise it reads the
  whole text.
- **After a failed loading of the model the next job restarts the service.** Before, the service
  rejected every job until it ended after its idle time, even if the cause was gone.
- **If the audio output cannot be loaded, say because PortAudio is missing, the service stays ready
  for deliveries**, and the next local job tries again.
- **`--quit` also ends a service that does not respond.** It asks first and otherwise ends it hard;
  that takes up to 20 seconds. On Windows it only asks.
- **`speak.sh --wait` ends with exit 1 if the job failed because of an error.** The error stood only
  in the JSON output before.
- **A word in square brackets** the voice reads without the brackets in a question and with `replay
  --full`. In a speech marker it counts as a vocal sound and is dropped if there is none; numbers,
  several words and links stay.
- The Mac app contains kernels 0.19.1 instead of 0.19.3, the same version as Stimmwerk.

### Fixed

- **Answers stayed silent until someone ended the service.** If the service aborted an output at the
  very moment it ended on its own, two threads in Core Audio waited for each other. The service now
  waits for up to 0.5 seconds for the output to end by itself before it aborts. In 1218 aborts over a
  virtual output device none hung any more, before it was 3 of 1045 (measured in Stimmwerk).
- **The approval of a subagent goes on sounding when the main thread finishes.** Before, the answer of
  the main thread broke off the announcement although the subagent was still waiting.
- **The read-aloud text no longer loses text without a message** (`readaloud.py` 1.1.0,
  `pdf_to_text.py` 1.3.1): a footnote "1 See …" or a sentence such as "1 May 1950 was …" counted as
  the first chapter; a "Glossary" in the table of contents ended the text; text next to a table, boxes
  that arrive as a table with one row, and a heading before "Figure 3 shows …" were missing; if
  Tesseract failed, the scanned pages were missing; and in PDFs with many footnotes the last lines of
  a page were missing.
- **Footnotes are also left out if the footnote rule is drawn as a line** (`pdf_to_text.py` 1.3.1).
- **Settings no longer get lost when two programs write at the same time.** Two calls of `register`,
  `unregister` or `set`, say from the app and a session, now run one after the other. If Claude Code
  changes `settings.json` meanwhile, `register` stops and leaves its version in place.
- **Narrating no longer loses a finished MP3** (`narrate.sh`). If ffmpeg or the run breaks off, the old
  MP3 stays intact. If two inputs such as `chapter.txt` and `chapter.md` would give the same MP3, the
  call ends before computing with a message.
- **A read-aloud text comes into being whole or not at all**, as do the audio files of `speak.sh --file`
  and `/speak file`: if someone stopped the output or computing failed, the call reported the half
  file as a success. If another computer does the computing, it needs this version too.
- **A repeated `setup.sh` keeps the old environment until the new one is checked.** Without a network
  it was deleted before, after Ctrl+C half of one was left. On Windows that is checked only with
  fakes.
- **If the service does not accept an answer, the reason is in `playback.log`.**
- **The Mac app shows errors it kept to itself before**, in "Check", "Remove" and in the setup when
  the listening test, the registration or saving the voice failed.
- **`replay --full` goes on reading after a mentioned `<!--`.** Before, the rest of the answer was
  dropped without a notice.
- **The filter for credentials recognizes names such as `DB_PASSWORD=` and `OPENAI_API_KEY=`**,
  `"password": "…"` in JSON and keys of Stripe and Google. Before, the hook spoke such a value along in
  a speech marker or an approval. `replay --full` also leaves out credentials in backticks, headings
  and after names in bold.
- **The CI turns red if a test fails on Linux.** Before, only the exit code of `tee` counted there.

### Security

- **PyMuPDF 1.26.7 instead of 1.26.6** because of CVE-2026-3029: the command `embed-extract` of
  PyMuPDF could write files outside the target folder. voicemill does not call it. An existing clone
  gets the new version with `./setup.sh`; the Mac app does not contain PyMuPDF.

## [0.16.0] - 2026-12-23: Web page for narrating, a younger voice, no credentials in the history during solo

Ported from Stimmwerk v0.51.0 to v0.52.0.

### Added

- **Web page for narrating.** `./webpage.sh` opens a page that can be reached only on this
  computer: paste a text of up to 20,000 characters, choose a voice (a private one too), listen,
  change the tempo afterwards, save as MP3. Before, that worked only in the terminal. If you then
  change a word, only the chunk concerned is computed anew; if a passage fails, the page names it
  and continues with the finished chunks. A signal reports the end, a checkbox switches it off.
  Every narration stays in `~/.cache/voicemill/narrations/` for 30 days, on macOS excluded from
  Time Machine. With `--setup` the page starts at login on macOS (LaunchAgent, port 8096),
  `--remove` takes that back. The server binds only to 127.0.0.1 and refuses requests of foreign
  web pages. While it computes, answers of the speech service begin later. On Windows the page does
  not exist, on Linux it is checked only with the tests.
- **SECURITY.md** with the way to report a vulnerability in private and the security model: what
  accepts connections, what lies on the disk with which permissions, what goes to the network and
  what voicemill does not protect against.
- **Voice `coworker-young`.** A younger female voice with a warmer tone than `coworker`. Selectable
  in conversation mode with `SPEAK_VOICE=coworker-young`, per project through `SPEAK_VOICES` or in
  the menu of the Mac app; the default stays `colleague`. Description and measurements are in the
  README under "Your own voice".

### Fixed

- **Credentials in the history during solo.** If a speech marker looked like a key or a password
  and the project was silent because of solo, the whole answer still stood in the history. Now only
  the replacement sentence stands there. `claude_speak.py history --delete` removes older entries,
  otherwise they disappear after 7 days.
- **Spoken audio was readable for other accounts.** The audio spoken last
  (`~/.cache/voicemill/last.pcm`) now has the permissions 600, the folder of the audio files from
  `--file` and `/speak file` 700. Both apply from the next answer or file on, in the speech service
  after its restart (`./speak.sh --quit`).

### Security

- **transformers 5.25.1 and huggingface-hub 2.4.0** instead of 5.20.2 and 2.3.0, because of
  CVE-2026-145808 in the command `transformers serve`. voicemill never starts that command, so the
  gap could not be reached through voicemill. An existing clone gets the new versions with
  `./setup.sh`. Narration was checked with them on macOS; Linux and Windows were not.

## [0.15.0] - 2026-12-22: Solo for chosen projects, a short sentence before longer work, several voices per project

Ported from Stimmwerk v0.50.0 to v0.51.0.

### Added

- **Solo: hear only chosen projects.** `/speak solo 2h` takes the project of the session into
  solo, `/speak solo` in another session adds its project with the running deadline, `/speak solo
  off` ends it. Until the deadline everything from all other projects stays silent, including
  questions, approvals, aborts and a project that answers for the first time. Before, every other
  project had to be muted on its own. Announcements that stayed silent, even fixed sentences such
  as "Claude is waiting for your approval.", stand in the history with the note "solo". The mute
  list still applies and wins; taking a project into solo takes it off the mute list. In the
  terminal `project-solo NAME [DURATION]` and `project-solo-off NAME | --all`, `projects --json`
  with the fields `solo_until`, `solo` and `silent`; `check` reports a running solo. In the Mac
  app ⌥ turns an entry in the menu "Projects" into "Solo: Name", "End solo" then stands at the
  top, and in the symbol of the menu bar only the tallest pipe stays strong. Every announcement
  passes its project along as `SPEAK_ORIGIN`, over ssh as `env` in front of `speak.sh`; the device
  that computes answers one that stayed silent with exit 77. A hook of an older version passes
  `/speak solo` on to Claude without switching solo; its finished answers stay silent all the same
  (from v0.9.0), its questions sound.
- **Interim sentence before longer work.** The hook MessageDisplay speaks a marker of its own,
  `<!-- interim: … -->`, right before the first tool call. The sentence is dropped if the answer, a
  question or a newer interim sentence of the same session comes before it or if it waits longer
  than 20 s. The service brings it to the level of the answers with the same voice (EBU R 128, at
  most 6 dB), because the model produces a single short sentence sometimes louder, sometimes
  quieter. For that it computes the sentence in one piece; in Stimmwerk the first sound came after
  a median of 2.1 s instead of 1.3 s (seven German sentences on an M4 Pro, 2026-12-22).
  `SPEAK_INTERIM=0` turns it off, `speak.sh --interim MS` is the way for it. Without MessageDisplay
  (`register --display`) the SessionStart hook leaves out the rule.
- **Several voices per project, chosen per answer.** `SPEAK_VOICES='notes=narrator,lecturer'`
  gives a project several voices; the first one speaks, a marker `<!-- speak lecturer: … -->`
  chooses one of the others for this answer, also for the announcement before a question and for
  `replay`. A voice that is not in the list of the project does not count.
- **Private voices in conversation mode.** `SPEAK_VOICE` and `SPEAK_VOICES` now also know voices
  from the private folder (`~/.config/voicemill/voices/` or `$VOICEMILL_VOICES`), and so does
  `check`. The Mac app passes `VOICEMILL_VOICES` on to the service.
- **Additional recordings of a voice.** The folder `<name>/` next to `<name>.wav` may hold up to
  three more recordings of the same voice, `asking`, `thoughtful` and `narrating`. The speech
  service takes the asking one for a chunk with a question and for the others in turn the
  recording itself, the narrating and the thoughtful one; with only one recording every sentence
  begins with the same melody. In two listening tests in Stimmwerk with German voices the pitch
  range rose by about 1.5 semitones with a voice of little range, with one of 7 to 8 semitones it
  brought nothing. The end line `Job:` of the log counts under `manners` how often each recording
  spoke. `narrate.sh` keeps using only `<name>.wav`.

## [0.14.0] - 2026-12-20: Private voices, softer sentence ends, device choice without waiting

Ported from Stimmwerk v0.47.0 to v0.50.0.

### Added

- **Private folder for voices outside the repo.** Voices that do not belong in a public repo,
  such as the clone of a real person with their permission, go into
  `~/.config/voicemill/voices/` (under `$XDG_CONFIG_HOME` if set) or into a folder from
  `$VOICEMILL_VOICES`. `narrate.sh`, `qwen.py`, the stock and the speech service find them via
  `qwen.voice_path` and `qwen.voices`. If a name is in both folders, `voices/` applies, and the
  log warns once. The menu of the app and conversation mode keep reading only `voices/`.
  `narrate.sh -l` shows no "*" for an empty or missing folder.

### Changed

- **Sentence end with a run-on when narrating.** At the end of a chunk the model cut off the
  last sound, which sounded choppy. Now it speaks the filler word "Yes." behind every chunk, and
  `qwen.py` cuts in the pause before it; the last 20 ms of every chunk are faded out. If the
  pattern does not fit, two new attempts follow, then the way without the filler word. The
  summary names these chunks. In Stimmwerk this costs about 15 % more compute time; with English
  text it has not been measured yet. A folder `*.chunks/` from before is not taken over but
  computed anew. The speech service stays without the run-on, there the time until the first
  sound counts.
- **A device that is being typed on applies at once in the device choice.** With
  `SPEAK_DEVICES` the hook asks all devices for the time since the last input before every
  answer and used to wait until all had answered. In Stimmwerk that cost about 220 ms even when
  the choice fell on the own device anyway, and 4 s while another device slept. Now a device that reports at most 10 s plays at once, without waiting for the others (at most
  `SPEAK_IDLE`, if smaller). The queries not waited for are collected by the background process
  after the handover and written to `playback.log`; if one of these devices was unused for less
  time than the chosen one, the line says "Device choice immediate missed". Whoever uses two
  devices at the same time hears the answer on the one that answers first, usually the own one.
- **The line "Device choice:" names the answer time per device in milliseconds**, the chain the
  field `choice` (`immediate`, `all` or `deadline`), and `tools/chain.py` splits the device
  choice by it.
- **A long question names only its topic.** The hook `question` used to speak every question in
  full before announcing the options. Now a question sounds in full only up to 120 characters.
  For a longer one it says "Claude asks about" and the topic from the field `header` of the
  question, without a topic "Claude has a question for you." The options follow as before. The
  marks "(SC)" and "(MC)" at the end of a question are no longer spoken.
- **Before a question the speech marker has at most one short sentence** (`speak.md`), and the
  topic of a question should name the matter in one or two words. While a question sounds, the
  answers of other sessions wait.
- **The figures for the first sound when streaming are unified** to the measured range of 0.7 to
  0.9 s.

## [0.13.0] - 2026-12-18: First sound sooner by streaming, answered questions fall silent, failing audio output reported

Ported from Stimmwerk v0.44.0 to v0.47.0.

### Added

- **The speech service streams.** At tempo 1.0 it computes every sentence in blocks of about
  0.32 s and plays the first one as soon as it is ready, instead of waiting for the whole first
  sentence. Breath and limiter work over 3 s of context and hold back 0.6 s, so that a breath at a
  block boundary is recognized whole. The service starts the player itself as soon as 0.5 s are
  in the buffer, also after an underrun. A sentence whose sound grows longer than 0.13 s per
  character plus 1.5 s counts as derailed and is aborted. Without streaming the service speaks
  at any other tempo (the tempo change via ffmpeg would leave a seam at every block boundary),
  for the first job after loading the model, for fixed announcements from
  the stock, on Windows, with mlx-audio below 0.6.4 and when the median of the last ten jobs was
  above 0.8 s of compute time per second of sound.
- **An answered question no longer holds up the next answer.** The stop hook, `question`,
  `approval` and `abort` pass the start of the hook to the service with `--supersede`. The
  service then ends the questions and approvals of the same session that came earlier and are
  still sounding or waiting. Ordinary answers of the same session play to the end, as does
  everything from other sessions; `notification` supersedes nothing. Like `--priority`, it only
  applies where the service plays itself, never over `--deliver`.
- **`speak.sh --supersede MS`** (epoch milliseconds, only with `--source`), request field
  `supersede` and end reason `superseded` in the log of the service.
- **The service reads the device list anew when the audio output cannot be opened.** PortAudio
  only knows the devices from the start of the service; when a device gets a new ID, say a USB
  device switched off and on again, every answer the service plays itself failed until it
  restarted. Now it restarts PortAudio once per job, sets the output device anew and tries
  again. If Core Audio hangs for more than 5 s, the service leaves PortAudio alone until it
  ends.
- **A failing audio output is reported.** If no stream opens for two local jobs in a row,
  `speak.sh --status` names the failure in the new field `output`, the state file carries
  `output_failing`, and `check` reports an error under "Output" with the time. The Mac app shows
  an exclamation mark at the symbol and "Audio output failing since …" in the status line. Jobs
  the service delivers to other devices do not count and keep running. The first stream that
  opens again clears the report.
- **Logs with a limit.** `speech_service.log` and `playback.log` become `.1` from 2 MB on, the
  older ones move up, three stay. `tools/chain.py` reads all generations and says so when
  `--since` reaches back further than the logs.
- **`tools/chain.py` shows the waiting time in the queue by cause**, over all receipts in the
  service, also the delivered ones of other devices, and the rest of the own announcement at
  the receipt of a job of the same session. It also shows the first chunk and the underruns
  separately for streaming, and the gaps per job (new fields `first_streamed`, `stream_factor`,
  `gaps_ms` in the line `Job:`).

### Changed

- **The default tempo of conversation mode is 1.0 instead of 1.1**, because only then does the
  service stream: hook script, `/speak file`, the "Tempo" menu of the Mac app ("1.00 (default)")
  and its listening test of the setup. Whoever set the tempo themselves, also via the menu,
  keeps their value and then speaks without streaming. `speak.sh` without `--tempo` stays at
  1.2.
- **The silence before the first sound** is trimmed to 0.15 s in the first computed sentence of
  a job, as for the fixed announcements. Later sentences keep their pause.
- **mlx-audio 0.6.12 instead of 0.6.1**, in `requirements.txt`, `requirements-linux.txt` and in
  the Mac app. Only from 0.6.4 on does streaming with a cloned voice sound like one piece in the
  first half second (mlx-audio #1067). New in the app are requests, Jinja2 and certifi among
  others, listed in `THIRD_PARTY_LICENSES.md`.

### Fixed

- **On a cold start the line `Received:` of the first job was often missing from the service
  log.** sounddevice briefly redirects stderr to `/dev/null` on import, and the service wrote
  the line exactly then. It now writes its log over a copy of stderr.

## [0.12.0] - 2026-12-17: Other sounds lowered with SoundSource too, weekly limit with its date

Ported from Stimmwerk v0.43.0 to v0.44.0.

### Added

- **With SoundSource the Mac app lowers other sounds**, from macOS 27.3 and only if the switch
  for Shortcuts in System Settings under Menu Bar > Live Activities is off. Until now this path
  rested in every voicemill release, because under macOS 27 every call of a shortcut takes memory
  in the system process `WidgetRenderer_Activities` that macOS does not free. The switch is on by
  default; then the ducking keeps resting, as it does before macOS 27.3, where the switch does not
  exist. The watch reads the switch continuously from the preferences file of macOS, no restart
  is needed. `duck shortcuts` and the menu entry "Set up shortcuts for SoundSource" now set up
  the two shortcuts `voicemill read` and `voicemill set`.

### Changed

- **`check` and `duck shortcuts` name the reason** when the ducking rests: the switch together
  with the way to it in System Settings, or that this Mac does not have it. The watch reports
  `shortcuts: null` to the app while the path rests (protocol `version` 4), and the menu then
  shows "resting, SoundSource runs" with a help text that names the switch.

### Fixed

- **The weekly limit says when it continues.** Claude Code writes it with a date ("resets
  Dec 18 at 2pm"), the pattern only knew the time, and the hook spoke the general sentence. Now
  it says, for example, "The weekly limit is reached. It continues on December eighteenth at two
  PM."

## [0.11.0] - 2026-12-08: Fixed announcements sound at once, wait until the first sound measurable

Ported from Stimmwerk v0.41.0 to v0.43.0.

### Added

- **Stock of fixed announcements.** Questions, approvals, aborts and the fallback sentence
  without a marker consist of a few fixed sentences. The hook script passes the fixed part along
  (`speak.sh --fixed`), the service computes it once and plays it without computing after that.
  For an approval with a description the start ("Claude is waiting for your approval for a
  command:") comes from the stock, and the service computes the description while it sounds.
  The stock trims the silence before the first sound to 0.15 seconds. Recordings are computed
  anew after 30 days and after a change of voice, tempo, loudness or the version of mlx-audio.
- **Check before storing.** A recording that ends in the middle of a sound, or whose duration
  does not fit its text, does not go into the stock; the sentence is computed anew next time.
- **Subcommand `stock [on|off|clear|redo-last] [--json]`** and in the Mac app the submenu
  "Conversation mode" > "Fixed announcements": "Keep in stock" (file
  `~/.cache/voicemill/stock-off`, on by default), "Re-record last", "Re-record all".
- **Timing points of the whole chain.** From the event in Claude Code to the first audible sound,
  every job splits its wait into links, in milliseconds. The hook script passes an ID along
  (environment `SPEAK_CHAIN`, to the service as the field `chain`) and writes `Chain:` lines to
  `playback.log`: stdin read, waiting for the transcript and its outcome, handover, device
  choice, waiting for `playback.lock`, the call of `speak.sh`. No text and no values from
  `tool_input` go in.
- **`Received:` lines and exactly one end line per job in the service log.** The end line names
  the reason (done, aborted, paused, silent, stopped, expired, error) and the moments from
  receipt: queue, microphone query, player lock, first chunk computed, player start with reason
  and buffer level, the silence at the start of the sound and the first sound at the DAC. Jobs
  without an ID, such as from other devices, get both lines too, so you can see whom a job
  waited behind.
- **`tools/chain.py`** joins both logs and prints median and p90 per link and event, the share
  of the links in the slowest 10 %, and what does not go into the figures (no partner, no end,
  negative gaps). Standard library only; `--since`, `--json`.

### Changed

- **The menu of the Mac app is reordered.** Stop, Replay and History form their own group below
  volume and mute. "Pause for microphone" and "Lower other sounds" now sit at the bottom next to
  "Conversation mode" and "Start at login", with the switches you set once.
- **New speech rule: name the words you talk about.** Quotation marks are not audible; the
  marker says "after the word however a comma is missing" instead of "after however a comma is
  missing".
- **The `Job:` line in the service log carries the timing points.** The reply to `--wait` and
  `last_job` in the status stay as before, and so does `first_audio_s`. The measurement in the
  player catches every error of its own, so playback never breaks off because of it.

### Fixed

- **Approvals from subagents waited three seconds.** `approval` waits until the call is in the
  transcript, so that a marker before it is spoken too. The call of a subagent is never in
  `transcript_path` but in the subagent's own transcript, so every such approval ran into the
  full deadline. `approval` now also looks in the five latest transcripts of subagents. In the
  main thread the waiting stays.

## [0.10.0] - 2026-12-06: Whole answer on request, other sounds lowered, speech marker in apps

Ported from Stimmwerk v0.38.0 to v0.41.0.

### Added

- **`/speak full` reads the last reply once in detail**, for when you are not looking at the
  screen. Claude puts it into the speech marker: the whole content in the order of the reply,
  tables as sentences, identifiers and paths named instead of read out, at most about 600 words,
  roughly four minutes. Only one sentence is written, and the mode of the session stays. It costs
  one turn. With the mode off, in file mode, on a muted device or in a muted project, and in
  Codex, the prompt hook answers with one sentence instead, without a turn.
- **`claude_speak.py replay --full [N | --id ID]`** reads the whole reply of a history entry,
  without a turn and also for older replies. The hook script prepares it itself: without the
  speech marker and code blocks ("There is a code block in the text."), tables up to eight rows
  as sentences, larger ones only named, lists and headings as sentences. Of inline code, words
  and the last part of a path stay; commands, hashes and expressions with special characters are
  left out. A paragraph that looks like credentials becomes "A paragraph is left out." At most
  about 600 words, then "The rest is in the text.", from 300 words on the estimated duration
  first. If the entry has no whole reply, the command says so instead of taking an older one.
- **Mac app: with ⌥ every entry of the menu "History" becomes "read in full"**, or grayed out
  "short version only" where the whole reply is missing. The tooltip names the key.
- **Speech rules for decisions, approvals and failures** in `speak.md`. For a decision in the
  text the speech marker names the options with the difference that separates them and the
  recommendation with a reason; for an approval, what happens and what can go wrong; for a
  failure, what does not work, what was tried and what is needed now. If Claude is waiting for
  you, the last sentence says so. Also: names instead of a bare count (all of them up to five),
  never credentials or log lines, one name for one thing.
- **Mac app: "Lower other sounds".** While voicemill speaks on this Mac, music, videos and any
  other sound play quieter, also for answers of other computers that sound here. A slider "Other
  sounds" below it sets how loud they stay: 0 silent, 100 unchanged, default 50 (quadratic like
  the volume slider, about 12 dB quieter); a new value also applies while speaking. Off by
  default. In the hook script `duck on|off` and `duck-level PERCENT`, in `check` the line
  "Ducking". macOS only and only with the app running.
- **How the app lowers other sounds:** a watch in Python (`tools/duck.py`) recognizes from
  `player.lock` whether voicemill sounds here, without taking the lock. The app then puts a Core
  Audio process tap over all other programs and plays their sound back quieter. The first time,
  macOS asks for the permission "Screen & System Audio Recording" (system audio only). When the
  app ends, the tap ends with it. Log in `~/Library/Logs/voicemill/duck.log`.
- **Limit: while SoundSource runs, the app does not lower other sounds**, and the menu entry
  reads "Lower other sounds: resting, SoundSource runs". SoundSource plays the sound of all
  programs itself, the voice included, so a tap does not work there. Stimmwerk lowered them
  through the sliders of SoundSource for one release; that path needs shortcuts for every
  answer, and under macOS 27.2 every shortcut call leaks memory in a system process. The code
  is there but rests, and `duck shortcuts` sets nothing up and says why.
- **Show the speech marker in apps.** Apps that embed Claude Code and render Markdown, such as
  T3 Code, hide the HTML comment `<!-- speak: … -->`. With `marker on` a line `> 🔊 …` with the
  text that voicemill reads shows below the reply there. In the Mac app the entry "Conversation
  mode" > "Show the speech marker in apps" switches it, off by default; `check` reports the state
  in the line "Marker".
- **Hook MessageDisplay (`display`), registered with `register --display`**, in the setup of
  the app "Allow showing the speech marker in apps". It only reshapes the marker that is also
  spoken, and only when Claude Code sends a message at once, as through the Agent SDK. Text
  before or after it is separated by a blank line. An empty marker, one in a quote and one after
  an unclosed comment stay as they are. On any error Claude Code shows the original. Needs Claude
  Code 2.1.152 or later.

### Changed

- **The history keeps the whole reply with the speech marker** (field `reply`), as it is in the
  transcript, also for a muted project and after a question whose marker already sounded. Not
  for the turn of `/speak full` and not for jobs of other devices: their reply is in the history
  of the device the session ran on. `history` marks such entries with "+", `history --json` with
  the field `full`. "Delete history" deletes them too.
- **An answer without a speech marker goes into the history with the fallback sentence**, so
  that exactly this one can be read in full.
- **A device with an older hook** reads `/speak full` as turning the conversation mode on. On
  every device with its own clone (say a Linux computer in remote mode), update first.
- **In the terminal the marker stays raw.** There Claude Code sends the answer line by line, and
  the hook leaves it unchanged. It is therefore not part of the basic setup: in the terminal
  Claude Code waits for it on every line, also with `marker off`.
- **The service marks the first audio in `player.lock`** (fourth field `playing`). It locks
  already before computing the first sentence; the watch therefore lowers other sounds one
  second after the locking or at this mark, whichever comes first. All other readers of the lock
  file still take only the first fields.
- **The pause while the microphone is busy exempts the Mac app**, so that its tap does not
  count as a recording.

### Fixed

- **Two tests of the speech service failed now and then on Linux** (3 of 9 runs in Stimmwerk):
  they checked the lock of the microphone pause and the state file before the service had
  written them. They now wait for it; the service itself is unchanged.

## [0.9.0] - 2026-12-04: Volume slider, microphone pause, projects muted for a while

Ported from Stimmwerk v0.35.0 to v0.38.0.

### Added

- **Mute one project for a while, keep hearing the others.** `/speak mute project 30m` mutes
  the project of the session, with all its sessions; `/speak unmute project` lifts it earlier.
  A project is never muted without a deadline: without a duration `SPEAK_MUTE_DURATION` applies,
  otherwise one hour. Only finished answers stay silent. Questions, approvals and aborts by an
  error come through, so that a project waiting for you does not stand still unnoticed. The mute
  applies from the next answer on, also to one that was waiting for the service when you
  switched; what is playing plays to the end.
- **`claude_speak.py projects [--json]`, `project-mute NAME DURATION` and `project-unmute NAME |
  --all`** for the menu and the terminal. The list lies as `~/.cache/voicemill/muted-projects`
  on the device that computes; a device with `SPEAK_REMOTE` reads and switches it there through
  `speak.sh --projects`, `--project-mute`, `--project-unmute` and `--projects-unmute`. `check`
  names muted projects and reports a list it cannot read.
- **Mac app: menu "Projects"** with the projects of the last 24 hours, newest first. A click
  mutes a project for the duration chosen at the top of the menu, a second click unmutes it; a
  check mark means muted. On the right it shows until when it is muted, that it is speaking, or
  when it last spoke. The title counts the muted projects, "Unmute all" lifts them all.
- **Mac app: the status line names the project** that is speaking, and the history marks an
  answer of a muted project as "project muted".
- **Pause while the microphone is busy** (macOS 14.2 and later only, off by default). If another
  program uses the microphone, say for a call, a meeting or dictation, the speech service fades
  out within about a second, also while the answer is still being computed. Three seconds after
  the end it continues with the sentence it had started, from its beginning. If an answer comes
  while the microphone is already busy, no sentence sounds. During the pause the service holds
  the lock of the player: answers of other computers that are to play here wait, and one that is
  playing is stopped; its text is in the history. Answers that wait longer than 5 minutes
  expire, questions after 30 minutes.
- **`claude_speak.py microphone [on|off] [--json]`** switches the pause on this device through
  the file `~/.cache/voicemill/microphone`; where the query does not work, `on` refuses with
  exit 1. `SPEAK_MICROPHONE_IGNORE` in the settings file excludes programs that hold the
  microphone permanently; `com.rogueamoeba.arkaudiod` never counts. With the switch on, `check`
  reports a line "Microphone".
- **`tools/microphone.py`** asks Core Audio in two stages: whether a device with input is
  running, and only then which programs are recording. With `--json` for troubleshooting,
  standard library only, Python 3.9 and later.
- **Mac app: entry "Pause for microphone"** with a check mark below "Mute for". During the pause
  the status line reads, say, "Paused, microphone in use by zoom.us".
- **Mac app: volume slider** at the top of the menu, between a quiet and a loud speaker. It sets
  only the voice of voicemill, not the Mac, from 0 to 100 % and only for this device. A running
  answer gets quieter at once while you drag, even when it is already fully computed in the
  buffer. The curve is quadratic; in the middle the voice is about 12 dB quieter. If the hooks
  point to a clone that does not know the command yet, the app says so and resets the slider.
- **`claude_speak.py volume [PERCENT] [--json]`** reads or sets the volume of this device in
  `~/.cache/voicemill/volume`; 100 deletes the file. It is applied when playing: in the speech
  service that plays itself, and in the player under the lock, also for answers of other
  computers whose hook script knows the command. The recording for "Replay", delivered sound and
  audio files stay unchanged. Without `python3` on the device and on Windows it has no effect.
  `check` reports a volume below 100 % as a notice, at 0 % with "so silent".

### Changed

- **The stop hook marks finished answers** with `SPEAK_PROJECT`, over ssh as `env` in front of
  `speak.sh`. Only an answer marked this way may stay silent in a muted project; an older version
  on the computer that computes ignores the variable. The speech service does not accept such an
  answer in a muted project and ends with exit 76 before it starts, and drops it if the project
  is muted while it waits. The status of the service names the project of the running job
  (field `project`).
- **Project names in announcement and menu** treat separators alike: `dta-agent` and `Dta agent`
  are the same project.
- **A device with an older hook** does not send the mark; its answers sound despite a muted
  project. There the hook reads `/speak mute project 30m` as `mute` for all devices, without a
  deadline.
- **A Mac that only plays** (device choice) shows something in the menu "Projects" only once its
  settings file sets `SPEAK_REMOTE` and `SPEAK_REMOTE_REPO` to the computer that computes. Then
  "Mute" works on that computer from there as well.
- **Folders with the same name** count as one project; a worktree with a folder name of its own,
  or a session that starts in a subfolder, is a project of its own.

### Fixed

- **A stop without a source reported a paused answer as done.** Whoever waited with `--wait` for
  an answer that was paused for a question got `"aborted": false` after a stop of all jobs.

## [0.8.0] - 2026-12-02: Mute with a deadline, questions first

Ported from Stimmwerk v0.30.0 to v0.35.0.

### Added

- **Mute with a deadline.** `/speak mute` takes a duration or a time: `30m`, `2 hours`, `1h30`,
  `half an hour`, `until 17`, `until 17:30`, `until tomorrow 7`. A number without a unit is
  minutes, a duration lies between one minute and 24 hours, a time already reached today applies
  tomorrow. The message names the end ("muted here and on notebook until 17:30"). What the hook
  does not understand mutes anyway, without a deadline, and the message says so. The deadline is
  the second line of the file `mute`; player, service, hooks and app evaluate it themselves, and
  whoever is to play on a device clears an expired file away.
- **`SPEAK_MUTE_DURATION`:** deadline for a `mute` without a duration, also for the menu of the
  app and `key-mute`. Applies only from the settings file; `set` rejects a value that is not a
  duration, `check` reports it.
- **`key-mute DURATION`**, such as `key-mute 30m` or `key-mute until 17:30`: always mutes, with
  this deadline from now on. What is not a duration switches nothing and ends with exit 2.
- **Mac app: menu "Mute for"** with 5, 15 and 30 minutes, 1, 2 and 6 hours. With a deadline the
  entry "Mute" reads, say, "Mute until 17:30"; the app reads the mute switch anew at the deadline
  and after waking up.
- **Questions and approvals announced at once.** The subcommand `question` at the PreToolUse
  hook (matcher `AskUserQuestion|ExitPlanMode`) announces a question as soon as it appears, with
  numbered options: "Claude asks: Which color? First: Red, recommended. Second: Blue." The
  subcommand `approval` at the PermissionRequest hook says, say, "Claude is waiting for your
  approval for a command: Run the tests.", with the description Claude gives the call; the
  command, a path or an address it never speaks.
- **Questions and approvals first.** `speak.sh --priority` puts a job ahead of the queued ones of
  other sources. If the service is speaking an answer of another session itself, it pauses after
  the running sentence and follows after the question, without computing anew.
- **Abort by an error announced.** If a turn ends with an error of the API, the subcommand
  `abort` at the StopFailure hook speaks a fixed sentence with what to do; at the subscription
  limit with the time: "The five-hour limit is reached. It continues at eleven forty PM." It
  never speaks the error text itself.
- **Credential filter.** If a speech marker or the text of an announcement looks like
  credentials, the hook speaks the fixed sentence instead; such a marker does not go into the
  history.
- **`$speak` for the Codex CLI**, with the same arguments as `/speak`. Setup in Codex by hand,
  see "In Codex" in `integrations/claude-code/README.md`.
- **App icon** with four organ pipes of tin on night blue, in the shape of the menu bar symbol.

### Changed

- **`register` always registers StopFailure**, with the prefix of the stop hook, and
  `register --announce-waiting` registers Notification, PreToolUse and PermissionRequest. An
  existing setup needs `register` once; until then `check` shows a notice.
- **Which speech marker counts.** Only a marker outside a code block that begins a line or ends
  the answer; a marker in backticks, in a quote or in the middle of the text is an example and
  does not sound. `speak.md` asks for the marker "alone on the last line", and the marker before
  a question no longer repeats the question.
- **The file `mute` is replaced instead of overwritten**, here and on the other devices.

### Fixed

- **`replay N` in remote mode** no longer creates a new history entry on the Mac that computes.
- **Windows: model files found offline.** `qwen_gguf.model_dir` asks the Hugging Face cache with
  the same patterns `models.py` loads with.

## [0.7.0] - 2026-12-02: History of spoken answers, Windows with Vulkan (experimental)

Ported from Stimmwerk v0.28.0 to v0.30.0.

### Added

- **History of the spoken answers.** The Stop and Notification hooks write the text of every
  speech marker to `~/.cache/voicemill/history/` before a device is chosen. It also lists what
  did not sound because the device was muted, none was in use or the answer ran on another
  device; such entries carry the note "not played". Fixed sentences such as "Claude is waiting
  for your approval." and the fallback without a marker do not go in. One file per answer with
  mode 600, the directory with 700; the next write deletes what is older than seven days.
- **`claude_speak.py history`** lists the entries, newest first; with `--json` and `--count N`
  as one JSON line with `ok`, `entries` and `more`, with `--delete` it deletes the history. An
  unreadable history ends with exit 1 and `ok: false`, a missing one is empty.
- **`replay N` and `replay --id ID`** render an entry anew: with the voice of the entry, tempo
  and volume as set, without announcement, through the device choice like an answer. The
  repetition is the same in content but not stressed word for word the same; an aborted answer
  comes complete this way. `replay` without an argument still plays the sound of the last
  output of this device.
- **Answers of other devices in the history of the computer.** If a Mac computes in remote mode
  for another device, the call of `speak.sh --deliver` over ssh with `--source` writes the text
  into the history of this Mac, the project from the announcement "From …". The other device
  needs no update for that.
- **Menu "History" in the Mac app** with the last 25 entries: time, project in bold and the
  beginning of the text, "(not played)" in italics, the whole text in the tooltip. A click
  renders anew, "Delete history …" asks first. The list is there at once when the menu opens
  and is rebuilt only when something changed; if the history is not readable, the menu says so
  instead of showing an empty list.
- **Windows 11 computes itself (experimental)**, with any graphics card that supports Vulkan.
  Talker and predictor of Qwen3-TTS run via llama.cpp on the card, the decoder via ONNX Runtime
  on the CPU in a process of its own (`tools/qwen_gguf.py`). The code for it is taken over from
  Qwen3-TTS-GGUF and adapted (`tools/qwen3_tts_gguf/`, MIT). Untested with voicemill so far;
  Stimmwerk measured 0.83 seconds of sound per second of computing on an Intel Arc A310 (4 GB),
  enough for audiobooks, with pauses between the sentences in conversation mode.
- **`setup.sh` on Windows** (Git Bash): installs `requirements-windows.txt`, fetches llama.cpp
  b10621 and checks its SHA-256, checks the card without a model, downloads the model files
  (about 3 GB from `fidpa/stimmwerk-qwen3-tts-1.7b-base-gguf`, the repo of Stimmwerk, because
  the files do not depend on the language; revision pinned) and at the end measures how fast
  the card speaks. Without a Vulkan card it ends with exit 1 and names the remote mode.
- **Speech service on Windows:** listens on 127.0.0.1 with a token from an address file instead
  of on a Unix socket and only delivers (`--deliver`, `--file`); the hook script plays with
  ffplay as in remote mode. `/speak file` computes locally there as well. `check` shows the
  measured factor in the line `Tempo`.
- **`tools/file_lock.py`:** one file lock for macOS, Linux and Windows (fcntl or msvcrt), used
  by the service and `models.py`.
- **Windows job in the CI:** 47 tests (`tests/test_windows.py` new, plus breath and timings)
  and a real run of `setup.sh` without a graphics card, which must end with the notice of the
  remote mode.

### Changed

- **The menu of the Mac app is regrouped.** Voice and tempo show their value in the title
  ("Voice: coworker", "Tempo: 1.00"), a separator stands between playback and sound, and every
  entry carries an SF Symbol. "Quit service" and "Open log" appear only when the menu opens
  with the Option key held. The status line shows only the state; version and core are in the
  tooltip and under "About voicemill".
- **`models.py` loads with a revision.** Every model carries a revision or `None`; on Windows
  the file list is fixed, because a missing table would silently shift the others.
- **A stop without a source also marks the running job as aborted.** On Mac and Linux nothing
  audible changes; on Windows this ends the generation in the middle of a sentence.

### Fixed

- **A second run of `setup.sh` failed with newer uv versions.** They replace an existing
  `.venv` only with `--clear` and aborted otherwise, so no update worked either. `setup.sh` now
  sets `UV_VENV_CLEAR=1`; older uv versions pass over the variable.

## [0.6.0] - 2026-11-30: Voice coworker, tempo menu, breath detection without PyTorch

Ported from Stimmwerk v0.25.0 to v0.28.0.

### Added

- **Voice `coworker`.** The counterpart of `colleague` with a female voice: the same
  matter-of-fact conversational tone, the same reference text. Selectable in conversation mode
  with `SPEAK_VOICE=coworker`, per project via `SPEAK_VOICES` or in the menu of the Mac app;
  `colleague` stays the default. The description is in the README under "Your own voice".
- **Test for every voice.** Each recording in `voices/` needs its text, mono 24 kHz and 10 to
  20 seconds, and stands in the README under "Your own voice", in `THIRD_PARTY_LICENSES.md` and
  in the list of voices in the README of the conversation mode.
- **Menu "Tempo" in the Mac app.** Nine values from 0.85 to 1.25 in steps of 0.05, the one that
  applies with a check mark. The choice writes `SPEAK_TEMPO` into the settings file, like `set`
  in the terminal; "1.10 (default)" removes the line, so that the device follows a later change
  of the default. A value set by hand outside the list stands as an entry of its own below, an
  invalid one without a check mark and with a pointer to "Check".
- **Field `effective` in `set --json`:** the value the Stop hook runs with after writing
  (settings file, above it `env` from `settings.json`, above that the prefix before the Stop
  hook), `null` if none sets it.
- **Field `breaths` in the result of a job** (`--wait`, `last_job` in the status, log): the
  number of attenuated breaths, `null` if nothing was attenuated.
- **Tests of the breath detection** (`tests/test_breath.py`): unpickler with shared storage and
  foreign content, features and network against values from the rebuild with PyTorch and
  librosa (`tests/expected/breath_reference.json`, made with `tests/breath_reference.py`),
  low-pass, short inputs, attenuation.

### Changed

- **The breath detection computes with numpy and scipy instead of PyTorch.** Network and
  features of Respiro-en are rebuilt, a restricted unpickler reads the weights from the same
  file, only after a verified checksum; if the file changes on Hugging Face, `breath.py` loads
  the checked state. The Mac app now lowers the breath too; so far it spoke with breath,
  because its bundle brings no PyTorch.
- **Smaller setup.** torch, torchaudio and librosa drop out of `requirements.txt` and
  `requirements-linux.txt`, scipy comes in. On Stimmwerk the `.venv` takes about 0.5 instead of
  1.3 GB on the Mac, 3.4 instead of 4.5 GB on Linux; `setup.sh` no longer needs the CPU index
  of PyTorch. An existing `.venv` keeps running; to get the space back, delete it and run
  `./setup.sh` again.
- **The speech service loads the weights of the breath detection at start** and reports
  `"breath": "on"` only afterwards. If they are missing, say on the first start without
  network, it speaks with breath and reports `"error"`. In the Mac app the first start after the
  update loads 34 MB once for it.
- **`models.py` always includes Respiro-en**, also in the app.
- **The sample in the menu speaks at the tempo that applies** and plays once after a tempo is
  chosen. So far it always spoke at 1.1. The listening test of the setup stays at 1.1.
- **The check mark at voice and tempo follows the value that applies.** If `env` or the prefix
  before the Stop hook overrides the choice, it stays on the value that applies, and the message
  names the source. So far the check mark at the voice jumped to the chosen one, even when it
  did not apply. If the value stands only before another hook, the app no longer reports an
  override.

### Fixed

- **An invalid tempo made every answer fail silently.** `SPEAK_TEMPO=1,0` with a comma was
  accepted by `set`, and an empty line `SPEAK_TEMPO=` in the file had the same effect: the speech
  service then rejected every job. `set` now rejects every value outside 0.5 to 2.0, and `check`
  reports an invalid tempo as an error in the area `Tempo`.
- **Inputs under 30 ms** (480 samples at 16 kHz) aborted the detection with an error and turned
  the attenuation off in the service until a restart. They now give no hits.

## [0.5.0] - 2026-11-30: Linux with an NVIDIA card, Windows in remote mode

Ported from Stimmwerk v0.22.1 to v0.25.0.

### Added

- **Voice `colleague` for conversation mode.** A matter-of-fact, even conversational tone, like
  a colleague briefly reporting where things stand. Its reference text sounds like an answer in
  Claude Code, with technical words such as hook, release and commit and a question at the end,
  because the cloned voice takes over the intonation of the recording. The description is in
  the README under "Your own voice".
- **Linux x86_64 with an NVIDIA card computes itself.** The same way as on the Mac (mlx-audio),
  only MLX computes via CUDA instead of Metal: conversation mode, speech service, `--deliver`,
  `--file` and audiobooks. Requirements: driver 580 or newer, an RTX 20xx card or newer, glibc
  2.35 or newer (Ubuntu 22.04, Debian 12, Fedora 36 or newer), about 7 GB of free graphics
  memory. Tested on Stimmwerk on Ubuntu 24.04; voicemill itself has not run on Linux yet.
- **`requirements-linux.txt`** with the same versions as `requirements.txt`, only `mlx[cuda13]`
  and torch without CUDA. `setup.sh` takes torch from the CPU index of PyTorch for it.
- **`setup.sh` on Linux** checks glibc, card, driver, compute capability and PortAudio
  beforehand and names each with one sentence and the number; without a card it points to
  remote mode. The probe at the end computes once for real on the card.
- **Remote mode the other way round.** `SPEAK_REMOTE` may point to a Linux computer with a
  card, say so that a server without speakers computes and a Mac or laptop plays.
- **`SPEAK_OUTPUT`** chooses the output device of the speech service (name or number from
  sounddevice); on Linux PortAudio otherwise likes to take an HDMI device.
- **Conversation mode on Windows in remote mode.** The hook script runs with Python from
  python.org in Git Bash; a Mac or a Linux computer with an NVIDIA card computes over ssh, and
  `ffplay` plays. Setup, stop word, mute switch, `key-stop`, `/speak file` and `here` in
  `SPEAK_DEVICES` work; "Replay" does not. Setup in the section "On Windows" in
  `integrations/claude-code/README.md`. Tested on Stimmwerk on Windows 11; voicemill itself has
  not run on Windows yet.
- **Tests for Linux** (`tests/test_linux.py`) and a test that hook and app name the same
  default voice and that it lies in the repo. The job `readaloud` fails if more than the two
  known tests skip themselves.

### Changed

- **Default voice of conversation mode and of the Mac app is `colleague`** instead of
  `marketing`, also in the file mode of `/speak`. Whoever wants to keep the previous sound sets
  `SPEAK_VOICE=marketing`; `marketing` stays in the repo for explainer and product videos.
- **Paths on Linux:** socket, lock, state file and audio files under `~/.cache/voicemill/`, the
  log under `~/.local/state/voicemill/`; on the Mac everything stays as it was.
- **On Linux mlx-audio decodes every chunk in parts** and clears the memory afterwards, and MLX
  keeps its compiled kernels in `~/.cache/voicemill/mlx-ptx`.
- **Messages name the computing computer instead of "the Mac":** "No computer to compute",
  "No sound from <target>", "<target> delivered no complete sound after <n> s".
- **`setup.sh`** removes a half-created `.venv` if the setup fails and ends with 2 on a wrong
  call. Install hints name `apt` and `dnf`, also in `narrate.sh` and `pdf_to_text.py`.
- **On Windows `/speak` is a copy** instead of a link; `register` renews an older copy,
  `unregister` removes it, `check` reports it. Hook entries with `python.exe` and Windows paths
  with `/` count as own.
- **`speak.sh --file` without `.venv`** starts the hook script in Git Bash with `py -3`,
  because `python3` there is usually only the placeholder of the Microsoft Store.
- **`check` reads the replies over ssh as UTF-8.**
- **`lint.yml`** checks the pins of both package lists and that they name the same versions.
- **"Publish" in `release.yml`** takes HTTP 403 and 429 without a token as the rate limit of the
  runners and then checks with a token that the release is no longer a draft.

### Fixed

- **The hook script no longer aborts on Windows at the start** (`import fcntl`).
- **`/speak file` finds the repo also via a copy of the command:** `speak.md` names the path in
  the stop hook as a second way.

## [0.4.0] - 2026-11-30: Mac app for the menu bar

Ported from Stimmwerk v0.21.0 to v0.22.1.

### Added

- **Mac app for conversation mode.** voicemill.app brings its own Python, needs neither
  Homebrew nor ffmpeg and is built as a signed, notarized DMG for the release and as a cask in
  the tap `fidpa/voicemill` (`brew trust --tap fidpa/voicemill`, then
  `brew install --cask voicemill`). A window guides through the setup: check the Mac, load the
  models (about 3 GB, with progress), listening test with a choice of voice, register
  conversation mode after asking. The menu has Mute, Stop, Replay, Voice, Sample, Check, Remove,
  Quit service, Start at login and a check for updates on click. The symbol, four organ pipes,
  shows the state of the service. If the hooks point to a clone, the app uses its core. From the
  DMG or a translocation folder of macOS it sets up nothing. Apple Silicon only, macOS 15 or
  later.
- **Tempo without ffmpeg.** If ffmpeg is missing, the speech service computes the tempo itself
  (WSOLA in numpy, the pitch stays).
- **State file of the service.** Next to the socket lies `speech_service.state` with the state
  (loading, ready, speaking, error) and the process, replaced with every change; the app
  watches it.
- **Timings for audiobooks.** `./narrate.sh -z text.json text.txt` writes next to the MP3, per
  chunk, the text, start and end in seconds, plus voice, tempo, duration and a checksum of the
  text (`tools/timings.py`).
- **`check` reports Stimmwerk next to it.** If the hooks of voicemill and Stimmwerk are both
  registered, every answer would be spoken twice; that is now an error.
- **`SPEAK_PRESTART=0`** turns off the prestart of the service from the prompt and SessionStart
  hooks.

### Changed

- **Release as a chain.** The tag creates the release as a draft, `app.yml` builds, signs and
  notarizes the DMG and attaches it, only then is it published; afterwards the CI sets version
  and checksum in the tap and installs the app from there. On pull requests `app.yml` builds
  without a signature.
- **`register` guards older own entries.** Hooks of this script registered without the guard
  `[ -x PYTHON ] && [ -f SCRIPT ] || exit 0;` (by hand or before v0.3.0) get it in front; an
  older guard that checks only the Python is replaced. The rest of the command stays as it is.
- **Breath after a loading error "unchecked"** instead of "missing": if the model does not load,
  the service never tried `breath.py`.
- **`models.py`:** the message after a lost connection says that finished files are kept; `/dev/null`
  for the progress bars is closed after the download.

### Fixed

- **Tests started real services.** The tests of the hook script could trigger the prestart on
  a Mac with `.venv` and start the service with the model under the temporary HOME of the test.
  The tests now turn the prestart off.

## [0.3.0] - 2026-11-29: Conversation mode set up with one command

Ported from Stimmwerk v0.19.0 to v0.21.0.

### Added

- **Register and unregister the hooks with one command.** `claude_speak.py register` shows what
  would be added to `~/.claude/settings.json` and where `speak.md` would be linked, and names a
  check value; it writes only with `--apply <check value>`, and only if file, link and options
  are still as they were when shown. `--always-on` and `--announce-waiting` add the SessionStart
  and the Notification hook. Other hooks and fields stay, a backup with permissions 600 is made
  before writing (the last five stay), and a `settings.json` that is a symlink stays a symlink.
  Entries of another installation the command reports as a conflict; `--switch` replaces only
  Python and script in them, a prefix, `env` or `cd x &&` in front stay. Duplicate entries
  become one. `unregister` takes the entries and the link of this installation out again; a
  command that calls something besides the hook script neither command touches. With `--json`
  both answer as JSON for the Mac app.
- **Guard against dead hooks.** Every registered command starts with
  `[ -x PYTHON ] && [ -f SCRIPT ] || exit 0;`. If one of the two is missing, say after deleting
  the app or moving the clone, the hook ends quietly instead of blocking every input in Claude
  Code.
- **Settings with one command.** `claude_speak.py set NAME=VALUE` sets a line in
  `~/.config/voicemill/speak.conf`, leaves comments and other lines alone and reports when
  `settings.json` overrides the value; `NAME=` removes the line.
- **`check --json`** prints the check as one JSON line, with the script the hooks point to
  (`hooks_core`). `check` now reports hooks on a Python or script that does not exist, several
  installations and duplicate entries.
- **Load the models beforehand.** `tools/models.py check` tells without network whether the
  models are complete in the cache; `load` fetches what is missing, with progress (as JSON lines
  with `--json`), checks the free space first and gives one sentence instead of a traceback
  without a connection. Started files of an aborted run it clears away, those of a running
  download not.
- **Prestart of the service.** `speak.sh --prestart` starts the service and returns at once.
  SessionStart and prompt hook call it in mode on or file when the service is off; the model
  then loads while Claude writes. In remote mode and on a muted device nothing is prestarted.
- **Player via sounddevice.** If ffmpeg and ffplay are missing on a Mac, the hook script plays
  via sounddevice with the Python of the core, say for "Replay" and the device choice `here`.
- **Build of the Mac app under `app/`.** `app/build.sh` builds a bundle with its own Python and
  the core, `app/sign.sh` signs it, packs it as a DMG and notarizes it; minimum macOS 15, Apple
  Silicon only. The app is not published yet, and the voicemill build has not been run yet. In
  the bundle `speak.sh` and the hook script recognize the Python next to the core, keep
  `PYTHONPATH` and bytecode out of the signed bundle and read the version from the file
  `VERSION` instead of from git.
- **The marker of Stimmwerk counts too.** The stop hook also reads `<!-- sprechen: … -->`, the
  marker of Stimmwerk. Whoever works on the code of Stimmwerk with these hooks reads that marker
  there everywhere, and Claude then often adopts it; before, the hook spoke only the fallback
  sentence "Done, the answer is in the text."

### Changed

- **Volume without ffmpeg.** `--louder` now raises the voice in the speech service itself, with
  a limiter in numpy that keeps the peaks at −1.5 dBFS. Before, ffmpeg computed it, and without
  ffmpeg the service spoke unchanged and quiet. For the tempo the service still needs ffmpeg;
  without it it speaks at tempo 1.0 and notes that once in the log.
- **MP3 without ffmpeg.** `speak.sh --file` writes the MP3 via soundfile (64 kbit/s), WAV stays
  the fallback.
- **Breath attenuation optional.** If the breath detection is missing, say without PyTorch, the
  service speaks with breath instead of not starting. If it fails during a job, say because its
  model cannot be loaded without network, the sentence sounds with breath, and the attenuation
  stays off until the service restarts.
- **Status with origin.** `speak.sh --status` also names `version`, `core` (location of the
  service) and `breath`. `claude_speak.py check` shows both and reports a problem when breath
  is not attenuated.
- **Models about 3 GB instead of 2 GB.** README, `setup.sh` and `qwen.py` name the measured size
  (2.9 GiB for Qwen3-TTS, measured in Stimmwerk).
- **Guide for Claude** sets up conversation mode with `register`; the JSON version by hand stays
  as a second way in `integrations/claude-code/README.md`.
- **Recognizing the own hooks** via the path `integrations/claude-code/claude_speak.py` with a
  Python in front instead of the file name only. Another project with a file of the same name no
  longer counts as an installation.

## [0.2.0] - 2026-11-29: Voice per project and file mode without MLX

Ported from Stimmwerk v0.16.2 to v0.19.0.

### Added

- **`SPEAK_VOICES`:** pairs `project=voice`, separated by spaces, say
  `voicemill=lecturer notes=narrator`. The stop and the notification hook speak a named project
  with its voice, all others with `SPEAK_VOICE`. Project is the directory name that the
  announcement also names, in upper or lower case. If the voice does not exist in `voices/`,
  the hook speaks with `SPEAK_VOICE` instead of staying silent; `check` reports it and parts
  without `=` as errors. In remote mode `voices/` on the Mac that computes decides.
- **`SPEAK_ANNOUNCE=0`** turns off the announcement "From <Project>.". Without the setting it
  stays, also with a voice of its own per project. Both variables count in the settings file and are
  among those that `check` compares between the stop and the notification hook.
- **`/speak file` on devices without MLX**, say a Linux server: if the environment is missing,
  `speak.sh --file` hands over to the new command `claude_speak.py file`. It fetches the sound
  over ssh from the Mac in `SPEAK_REMOTE` (`speak.sh --deliver`), as remote mode does, and
  stores it on the device: as MP3 if `ffmpeg` is there, otherwise as WAV with 24 kHz, mono and
  16 bit. Stored under `${XDG_CACHE_HOME:-~/.cache}/voicemill/files/`, on macOS as with the
  service; the next call deletes files older than seven days. The call in `speak.md` stays the
  same on every device. The command also reads the Mac from `settings.json`, from env or the
  prefix before the stop hook, because Claude calls it via Bash and the prefix is missing
  there. It reports errors as one sentence on stderr with exit 1, say "No sound from the Mac"
  with the last line of ssh.

### Changed

- **README clip.** A clip below the first paragraph shows conversation mode with sound: Claude
  fixes a failing test, the window keeps the full answer, and the voice speaks a short version.

### Fixed

- **Before a question only "Claude has a question for you." sounded.** If Claude writes the
  answer with its speech marker and asks a question afterwards (AskUserQuestion), the turn only
  ends after the user's answer. The stop hook therefore never saw the marker, and it was lost.
  Now the notification hook looks for the last marker since the last input in the end of the
  transcript and speaks it before its sentence, for a question as for an approval. It records
  per session what it has spoken: a second notice in the same turn does not repeat the marker,
  and the stop hook stays silent if no new text with a marker came after the question. A new
  input deletes the record, so that an identical marker in the next turn sounds again.
  `speak.md` says that the marker before a question stands at the end of the text right before
  the call.

## [0.1.1] - 2026-11-28: README leads with voice mode for Claude Code

### Changed

- **README opening.** The first paragraph, "Why voicemill exists" and the first feature now
  start with conversation mode for Claude Code, the main purpose of the port; audiobooks follow
  as the second use. "Alternatives" lists two voice projects for Claude Code, cc-vox (the
  closest approach) and mcp-voice-hooks. No code changed.

## [0.1.0] - 2026-11-28: Initial English port of Stimmwerk v0.16.2

### Added

- **English port of [Stimmwerk](https://github.com/fidpa/stimmwerk) v0.16.2.** Narration of
  text and PDFs to MP3 with Qwen3-TTS via MLX (`narrate.sh`), the speech service for speaking
  right away (`speak.sh`), breath attenuation, resume after an abort, the check before
  narrating, and conversation mode for Claude Code (`/speak`, hooks for Stop,
  UserPromptSubmit, SessionStart and Notification, keyboard shortcuts, mute switch, remote
  mode, device choice). The code follows Stimmwerk file by file; [PORTING.md](PORTING.md)
  records the file map, the glossary and every deliberate difference.
- **Read-aloud text for English** (`tools/readaloud.py`, ported from Stimmwerk's
  `hoerfassung.py` 1.3.0): English abbreviations, ISO dates, ordinals, Roman numerals after
  "Part", "Chapter" and the like, English page and margin-note markers. Tried on the sample
  PDF in `tests/` only so far.
- **Four English voices** (`narrator`, `lecturer`, `devotional`, `marketing`), made with
  Qwen3-TTS VoiceDesign from descriptions and chosen by ear out of two candidates each.
- **169 tests**, as many as in Stimmwerk, with an English test PDF.

### Not ported

- The Piper branch of the read-aloud text, the gender rules and other German grammar, and the
  rule for German-sounding English words in spoken answers. The reasons are in
  [PORTING.md](PORTING.md).

[0.22.0]: https://github.com/fidpa/voicemill/releases/tag/v0.22.0
[0.21.0]: https://github.com/fidpa/voicemill/releases/tag/v0.21.0
[0.20.0]: https://github.com/fidpa/voicemill/releases/tag/v0.20.0
[0.19.0]: https://github.com/fidpa/voicemill/releases/tag/v0.19.0
[0.18.0]: https://github.com/fidpa/voicemill/releases/tag/v0.18.0
[0.17.0]: https://github.com/fidpa/voicemill/releases/tag/v0.17.0
[0.16.0]: https://github.com/fidpa/voicemill/releases/tag/v0.16.0
[0.15.0]: https://github.com/fidpa/voicemill/releases/tag/v0.15.0
[0.14.0]: https://github.com/fidpa/voicemill/releases/tag/v0.14.0
[0.13.0]: https://github.com/fidpa/voicemill/releases/tag/v0.13.0
[0.12.0]: https://github.com/fidpa/voicemill/releases/tag/v0.12.0
[0.11.0]: https://github.com/fidpa/voicemill/releases/tag/v0.11.0
[0.10.0]: https://github.com/fidpa/voicemill/releases/tag/v0.10.0
[0.9.0]: https://github.com/fidpa/voicemill/releases/tag/v0.9.0
[0.8.0]: https://github.com/fidpa/voicemill/releases/tag/v0.8.0
[0.7.0]: https://github.com/fidpa/voicemill/releases/tag/v0.7.0
[0.6.0]: https://github.com/fidpa/voicemill/releases/tag/v0.6.0
[0.5.0]: https://github.com/fidpa/voicemill/releases/tag/v0.5.0
[0.4.0]: https://github.com/fidpa/voicemill/releases/tag/v0.4.0
[0.3.0]: https://github.com/fidpa/voicemill/releases/tag/v0.3.0
[0.2.0]: https://github.com/fidpa/voicemill/releases/tag/v0.2.0
[0.1.1]: https://github.com/fidpa/voicemill/releases/tag/v0.1.1
[0.1.0]: https://github.com/fidpa/voicemill/releases/tag/v0.1.0
