# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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

[0.1.1]: https://github.com/fidpa/voicemill/releases/tag/v0.1.1
[0.1.0]: https://github.com/fidpa/voicemill/releases/tag/v0.1.0
