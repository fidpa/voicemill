# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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

[0.2.0]: https://github.com/fidpa/voicemill/releases/tag/v0.2.0
[0.1.1]: https://github.com/fidpa/voicemill/releases/tag/v0.1.1
[0.1.0]: https://github.com/fidpa/voicemill/releases/tag/v0.1.0
