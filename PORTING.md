# Porting voicemill from Stimmwerk

voicemill is the English port of [Stimmwerk](https://github.com/fidpa/stimmwerk), which speaks
German text. This file is the tool for every sync run: it records which upstream state the port
is based on, how each file and each name maps, what was rewritten instead of translated, and
where voicemill deliberately differs. `/sync-upstream` (local command, not in the repo) reads and
updates it.

Rule for every run: port, do not invent. Every function in voicemill has its counterpart in
Stimmwerk, in the same order, with the same checks and the same exit codes, except where the
language requires otherwise. Such places are listed below with a reason.

## Upstream

| Field | Value |
|---|---|
| Repository | `fidpa/stimmwerk` |
| Tag | `v0.67.0` |
| Commit | `de167e148c15924d5feb724e32571896e8fded33` |
| Read from | the tag (`git show v0.67.0:<path>`), never the working tree |
| Already taken over beyond the tag | only `README.md` of commit `5cd30f5` (2027-01-02): demo video, menu of the app and the section on the speech service as lists |

## Port status

Update this table at the end of each session; a new session continues from here.

| Phase | State | Notes |
|---|---|---|
| 1. Read upstream, list language-bound places | done (2026-11-28) | all 35 files of `v0.16.2` read; list in "Rewritten, not translated" |
| 2. Glossary and runtime names | done (2026-11-28) | confirmed by the operator: `SPEAK_*`, `readaloud`, stop words `shh`, `shush`, `hush`, `quiet`, rest of the glossary as written |
| 3. Port code, tests, workflows | done (2026-11-28) | all code, tests and workflows of the file map ported; 169 tests as upstream, all passing on 2026-11-28 (including the ones that need `voices/narrator.*` and Metal); `LICENSE` identical to upstream, file modes as upstream |
| 4. English voices | done (2026-11-28) | four voices in `voices/`, see "Voices" below |
| 5. Documentation, local commands, workbench | done (2026-11-28) | README, CHANGELOG, THIRD_PARTY_LICENSES, integration README, `.claude/commands/release.md` and `sync-upstream.md` (since 2026-12-30 the skill `.claude/skills/sync-upstream/`); workbench: `VOICEMILL.md`, `STIMMWERK.md`, `CLAUDE.md`, `docs/README.md`, `bin/sync.sh` |
| 6. Review and release v0.1.0 | done (2026-11-28) | release review in its own session, verdict: ready to release; v0.1.0 published by `release.yml`, `lint.yml` green on `main` |

## File map

Every tracked file of Stimmwerk `v0.67.0` (147 files) and its counterpart.

| Stimmwerk | voicemill | How |
|---|---|---|
| `.github/workflows/app.yml` | `.github/workflows/app.yml` | ported; environment `signing`, paths, jobs and messages English |
| `.github/workflows/lint.yml` | `.github/workflows/lint.yml` | ported; job `hoerfassung` becomes `readaloud`, paths and messages English |
| `.github/workflows/release.yml` | `.github/workflows/release.yml` | ported; release chain with tap `fidpa/homebrew-voicemill`, jobs and messages English |
| `.gitignore` | `.gitignore` | ported; `*_hoerfassung.txt` becomes `*_readaloud.txt`, `*.stuecke/` becomes `*.chunks/` |
| `app/Info.plist` | `app/Info.plist` | ported; `@KENNUNG@` becomes `@IDENTIFIER@`, development region `en` |
| `app/Quellen/Stimmwerk/Aktionen.swift` | `app/Sources/voicemill/Actions.swift` | ported (since v0.65.0); titles, descriptions and summaries rewritten, identifiers after the glossary |
| `app/Quellen/Stimmwerk/AktionenAblauf.swift` | `app/Sources/voicemill/ActionsRun.swift` | ported (since v0.65.0) |
| `app/Quellen/Stimmwerk/Beenden.swift` | `app/Sources/voicemill/Quitting.swift` | ported (since v0.66.1) |
| `app/Quellen/Stimmwerk/CoreAudio.swift` | `app/Sources/voicemill/CoreAudio.swift` | ported (since v0.57.0) |
| `app/Quellen/Stimmwerk/Daempfer.swift` | `app/Sources/voicemill/Ducker.swift` | ported (since v0.40.0); lines of the watch after the glossary |
| `app/Quellen/Stimmwerk/Dialog.swift` | `app/Sources/voicemill/Dialog.swift` | ported (since v0.66.1) |
| `app/Quellen/Stimmwerk/Einrichtung.swift` | `app/Sources/voicemill/Setup.swift` | ported; options and JSON keys after the glossary |
| `app/Quellen/Stimmwerk/Kennung.swift` | `app/Sources/voicemill/Identity.swift` | ported; names and paths of voicemill |
| `app/Quellen/Stimmwerk/Kern.swift` | `app/Sources/voicemill/Core.swift` | ported; `LANG` default `en_US.UTF-8` |
| `app/Quellen/Stimmwerk/Menue.swift` | `app/Sources/voicemill/MenuBar.swift` | ported; subcommands and JSON keys after the glossary |
| `app/Quellen/Stimmwerk/Symbol.swift` | `app/Sources/voicemill/Symbol.swift` | ported; same drawing |
| `app/Quellen/Stimmwerk/Tastenkuerzel.swift` | `app/Sources/voicemill/Hotkeys.swift` | ported (since v0.64.0); suggestion for Replay R instead of N |
| `app/Quellen/Stimmwerk/TastenkuerzelFenster.swift` | `app/Sources/voicemill/HotkeysWindow.swift` | ported (since v0.64.0) |
| `app/Quellen/Stimmwerk/Texte.swift` | `app/Sources/voicemill/Texts.swift` | rewritten (visible texts English) |
| `app/Quellen/Stimmwerk/Vorlesen.swift` | `app/Sources/voicemill/ReadSelection.swift` | ported (since v0.66.0) |
| `app/Quellen/Stimmwerk/Zustand.swift` | `app/Sources/voicemill/ServiceState.swift` | ported; state values after the glossary |
| `app/Quellen/Stimmwerk/main.swift` | `app/Sources/voicemill/main.swift` | ported |
| `app/README.md` | `app/README.md` | ported |
| `app/aktionen_protokolle.json` | `app/actions_protocols.json` | copied unchanged (since v0.65.0; names of Apple's protocols) |
| `app/bauen.sh` | `app/build.sh` | ported; core paths of voicemill |
| `app/bundle_pruefen.py` | `app/check_bundle.py` | ported |
| `app/icon.icns` | `app/icon.icns` | copied unchanged (binary, generated from `icon.svg`) |
| `app/icon.sh` | `app/icon.sh` | ported |
| `app/icon.svg` | `app/icon.svg` | ported; same drawing, comment and gradient IDs English |
| `app/kennung.sh` | `app/identity.sh` | ported; name, bundle ID, core, build directory of voicemill |
| `app/pakete.lock` | `app/packages.lock` | copied; only the command in the header changes |
| `app/pakete.txt` | `app/packages.txt` | ported |
| `app/signieren.sh` | `app/sign.sh` | ported; notary profile `voicemill-notary` |
| `CHANGELOG.md` | `CHANGELOG.md` | new: voicemill has its own history, starting with `[0.1.0]` |
| `LICENSE` | `LICENSE` | copied unchanged (AGPL-3.0 text) |
| `README.md` | `README.md` | rewritten in English, same sections; "Why voicemill exists" names Stimmwerk as the original |
| `SECURITY.md` | `SECURITY.md` | ported (since v0.52.0); links, paths and port of voicemill, one sentence on the shared code added |
| `THIRD_PARTY_LICENSES.md` | `THIRD_PARTY_LICENSES.md` | ported; voice section describes the English voices |
| `bilder/webseite-dunkel.png` | `images/webpage-dark.png` | new screenshot of the English page (2026-12-23) |
| `bilder/webseite-hell.png` | `images/webpage-light.png` | new screenshot of the English page (2026-12-23) |
| `einrichten.sh` | `setup.sh` | ported |
| `integrationen/claude-code/README.md` | `integrations/claude-code/README.md` | ported |
| `integrationen/claude-code/claude_sprechen.py` | `integrations/claude-code/claude_speak.py` | ported; spoken sentences and stop words rewritten |
| `integrationen/claude-code/hook_einrichtung.py` | `integrations/claude-code/hook_setup.py` | ported (since v0.62.1, before that part of `claude_speak.py`) |
| `integrationen/claude-code/sprechen.md` | `integrations/claude-code/speak.md` | rewritten (rules for spoken English) |
| `integrationen/claude-code/stimmwerk-debug.md` | `integrations/claude-code/voicemill-debug.md` | ported (since v0.55.0); signs after the messages of `check` and `--status` |
| `requirements.txt` | `requirements.txt` | ported; same pins, comments English |
| `requirements-linux.txt` | `requirements-linux.txt` | ported; same pins as in `requirements.txt`, comments English |
| `requirements-windows.txt` | `requirements-windows.txt` | ported; same pins as in `requirements.txt`, comments English |
| `ruff.toml` | `ruff.toml` | ported; comments English |
| `sprechen.sh` | `speak.sh` | ported |
| `stimmen/andacht.txt`, `.wav` | `voices/devotional.txt`, `.wav` | new English recording (Phase 4) |
| `stimmen/dozent.txt`, `.wav` | `voices/lecturer.txt`, `.wav` | new English recording (Phase 4) |
| `stimmen/erzaehler.txt`, `.wav` | `voices/narrator.txt`, `.wav` | new English recording (Phase 4) |
| `stimmen/kollege.txt`, `.wav` | `voices/colleague.txt`, `.wav` | new English recording (2026-11-30, see "Voices") |
| `stimmen/kollegin.txt`, `.wav` | `voices/coworker.txt`, `.wav` | new English recording (2026-11-30, see "Voices"); text the same as `colleague.txt`, as upstream |
| `stimmen/kollegin-jung.txt`, `.wav` | `voices/coworker-young.txt`, `.wav` | new English recording (2026-12-23, see "Voices"); text of its own, as upstream |
| `stimmen/kollegin-jung/ernst.txt`, `.wav` | `voices/coworker-young/serious.txt`, `.wav` | new English recording (2027-01-02, see "Voices"), since v0.67.0 |
| `stimmen/marketing.txt`, `.wav` | `voices/marketing.txt`, `.wav` | new English recording (Phase 4) |
| `tests/aktionen_pruefung.swift` | `tests/actions_check.swift` | ported (since v0.65.0) |
| `tests/app_fehler_pruefung.swift` | `tests/app_errors_check.swift` | ported (since v0.66.1) |
| `tests/atem_referenz.py` | `tests/breath_reference.py` | ported |
| `tests/beispiel_pdf.py` | `tests/sample_pdf.py` | rewritten: English sample text with the English cases |
| `tests/erwartet/atem_referenz.json` | `tests/expected/breath_reference.json` | copied (one line); only the keys `erzeugt_mit` and `varianz` change |
| `tests/erwartet/hoerfassung.txt` | `tests/expected/readaloud.txt` | regenerated from the English sample PDF |
| `tests/erwartet/pruefen.txt` | `tests/expected/check.txt` | regenerated from the English sample PDF |
| `tests/daempfer_pruefung.swift` | `tests/ducker_check.swift` | ported (since v0.66.1) |
| `tests/tastenkuerzel_pruefung.swift` | `tests/hotkeys_check.swift` | ported (since v0.64.0) |
| `tests/test_aktionen_app.py` | `tests/test_actions_app.py` | ported (since v0.65.0) |
| `tests/test_app_fehler.py` | `tests/test_app_errors.py` | ported (since v0.66.1) |
| `tests/test_atem.py` | `tests/test_breath.py` | ported |
| `tests/test_ausklang.py` | `tests/test_fade_out.py` | ported (since v0.50.0) |
| `tests/test_bundle_pruefen.py` | `tests/test_check_bundle.py` | ported (since v0.65.0); metadata recorded from a build of voicemill |
| `tests/test_claude_code.py` | `tests/test_claude_code.py` | ported |
| `tests/test_core_audio_app.py` | `tests/test_core_audio_app.py` | ported (since v0.57.0) |
| `tests/test_daempfen.py` | `tests/test_duck.py` | ported (since v0.40.0) |
| `tests/test_einrichten.py` | `tests/test_setup.py` | ported (since v0.56.0) |
| `tests/test_hoerfassung.py` | `tests/test_readaloud.py` | ported (since v0.56.0 with the classes for lost text and whole files); class `QwenSchreibweisen` (since v0.44.0, 4 tests) dropped, see "Deliberate differences" |
| `tests/test_kette.py` | `tests/test_chain.py` | ported (since v0.43.0) |
| `tests/test_kopfhoerer.py` | `tests/test_headphones.py` | ported (since v0.62.0); two device names replaced |
| `tests/test_laute.py` | `tests/test_vocals.py` | ported (since v0.55.0); samples replaced, see "Rewritten" |
| `tests/test_linux.py` | `tests/test_linux.py` | ported; messages of `setup.sh` English |
| `tests/test_mikrofon.py` | `tests/test_microphone.py` | ported (since v0.37.0) |
| `tests/test_modelle.py` | `tests/test_models.py` | ported |
| `tests/test_sprechdienst.py` | `tests/test_speech_service.py` | ported |
| `tests/test_stillstand.py` | `tests/test_standstill.py` | ported (since v0.55.0) |
| `tests/test_stimmen.py` | `tests/test_voices.py` | ported (since v0.50.0); private folder `VOICEMILL_VOICES` |
| `tests/test_stueckpruefung.py` | `tests/test_chunk_check.py` | ported (since v0.60.0) |
| `tests/test_tastenkuerzel_app.py` | `tests/test_hotkeys_app.py` | ported (since v0.64.0) |
| `tests/test_vorlesen.py` | `tests/test_narrate.py` | ported (since v0.56.0) |
| `tests/test_vorrat.py` | `tests/test_stock.py` | ported (since v0.42.0) |
| `tests/test_webseite.py` | `tests/test_webpage.py` | ported (since v0.52.0); default port 8096, private folder `VOICEMILL_VOICES` |
| `tests/test_windows.py` | `tests/test_windows.py` | ported; messages of `setup.sh` and `qwen_gguf.py` English |
| `tests/test_zeiten.py` | `tests/test_timings.py` | ported; English sample sentences |
| `vorlesen.sh` | `narrate.sh` | ported |
| `webseite.sh` | `webpage.sh` | ported (since v0.52.0) |
| `werkzeuge/atem.py` | `tools/breath.py` | ported (since v0.27.0 numpy and scipy instead of PyTorch) |
| `werkzeuge/daempfen.py` | `tools/duck.py` | ported (since v0.40.0); shortcut names and messages English |
| `werkzeuge/hoerfassung.py` | `tools/readaloud.py` | rewritten for English text (see below); structure kept |
| `werkzeuge/kette.py` | `tools/chain.py` | ported (since v0.43.0); table titles, group names and messages English |
| `werkzeuge/kopfhoerer.py` | `tools/headphones.py` | ported (since v0.62.0); messages English |
| `werkzeuge/laute.py` | `tools/vocals.py` | ported (since v0.55.0); filler sentence and its threshold rewritten, see "Rewritten" |
| `werkzeuge/mikrofon.py` | `tools/microphone.py` | ported (since v0.37.0); messages English |
| `werkzeuge/modelle.py` | `tools/models.py` | ported |
| `werkzeuge/pdf_zu_text.py` | `tools/pdf_to_text.py` | ported; page and margin-note markers English |
| `werkzeuge/pruefen.py` | `tools/check.py` | ported |
| `werkzeuge/qwen.py` | `tools/qwen.py` | ported; `lang_code="english"` |
| `werkzeuge/qwen3_tts_gguf/LICENSE` | `tools/qwen3_tts_gguf/LICENSE` | copied unchanged (MIT, Qwen3-TTS-GGUF) |
| `werkzeuge/qwen3_tts_gguf/__init__.py` | `tools/qwen3_tts_gguf/__init__.py` | copied; German docstring translated, one sentence on the origin added (adapted by Stimmwerk, ported from there) |
| `werkzeuge/qwen3_tts_gguf/inference/__init__.py` | `tools/qwen3_tts_gguf/inference/__init__.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/assets.py` | `tools/qwen3_tts_gguf/inference/assets.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/config.py` | `tools/qwen3_tts_gguf/inference/config.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/decoder.py` | `tools/qwen3_tts_gguf/inference/decoder.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/encoder.py` | `tools/qwen3_tts_gguf/inference/encoder.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/engine.py` | `tools/qwen3_tts_gguf/inference/engine.py` | copied; German comments, messages and names translated |
| `werkzeuge/qwen3_tts_gguf/inference/llama.py` | `tools/qwen3_tts_gguf/inference/llama.py` | copied; German comments and messages translated |
| `werkzeuge/qwen3_tts_gguf/inference/predictor.py` | `tools/qwen3_tts_gguf/inference/predictor.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/prompt_builder.py` | `tools/qwen3_tts_gguf/inference/prompt_builder.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/proxy.py` | `tools/qwen3_tts_gguf/inference/proxy.py` | copied; German comments, messages and names translated |
| `werkzeuge/qwen3_tts_gguf/inference/schema/__init__.py` | `tools/qwen3_tts_gguf/inference/schema/__init__.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/schema/constants.py` | `tools/qwen3_tts_gguf/inference/schema/constants.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/schema/protocol.py` | `tools/qwen3_tts_gguf/inference/schema/protocol.py` | copied; one German comment translated |
| `werkzeuge/qwen3_tts_gguf/inference/schema/result.py` | `tools/qwen3_tts_gguf/inference/schema/result.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/stream.py` | `tools/qwen3_tts_gguf/inference/stream.py` | copied; German comments, messages and names translated |
| `werkzeuge/qwen3_tts_gguf/inference/talker.py` | `tools/qwen3_tts_gguf/inference/talker.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/utils/__init__.py` | `tools/qwen3_tts_gguf/inference/utils/__init__.py` | copied unchanged (empty) |
| `werkzeuge/qwen3_tts_gguf/inference/utils/audio.py` | `tools/qwen3_tts_gguf/inference/utils/audio.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/utils/mel.py` | `tools/qwen3_tts_gguf/inference/utils/mel.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/voice.py` | `tools/qwen3_tts_gguf/inference/voice.py` | copied; German comments and messages translated |
| `werkzeuge/qwen3_tts_gguf/inference/workers/__init__.py` | `tools/qwen3_tts_gguf/inference/workers/__init__.py` | copied unchanged |
| `werkzeuge/qwen3_tts_gguf/inference/workers/decoder.py` | `tools/qwen3_tts_gguf/inference/workers/decoder.py` | copied; German comments, messages and names translated |
| `werkzeuge/qwen_gguf.py` | `tools/qwen_gguf.py` | ported; `LANGUAGE = "english"`, probe sentences and ratings rewritten, runtime paths of voicemill |
| `werkzeuge/sperre.py` | `tools/file_lock.py` | ported (see "Deliberate differences") |
| `werkzeuge/sprechdienst.py` | `tools/speech_service.py` | ported; sentence split rewritten |
| `werkzeuge/stillstand.py` | `tools/standstill.py` | ported (since v0.55.0); messages English |
| `werkzeuge/vorrat.py` | `tools/stock.py` | ported (since v0.42.0); reasons of the check English |
| `werkzeuge/webseite.html` | `tools/webpage.html` | ported (since v0.52.0); visible texts, numbers and dates rewritten |
| `werkzeuge/webseite.py` | `tools/webpage.py` | ported (since v0.52.0); default port 8096, speed figures measured with English text |
| `werkzeuge/zeiten.py` | `tools/timings.py` | ported |

Untracked upstream files with a local counterpart (gitignored on both sides):

| Stimmwerk | voicemill | How |
|---|---|---|
| `.claude/commands/release.md` | `.claude/commands/release.md` | derived, English release texts |
| (none) | `.claude/skills/sync-upstream/` | voicemill only: the sync procedure |

## Runtime names

voicemill and Stimmwerk share no file, directory, socket, lock or variable on one device.

| What | Stimmwerk | voicemill |
|---|---|---|
| Settings file | `~/.config/stimmwerk/sprechen.conf` | `~/.config/voicemill/speak.conf` |
| Cache directory (player lock, mute switch, last audio) | `~/.cache/stimmwerk/` | `~/.cache/voicemill/` |
| Player lock | `~/.cache/stimmwerk/player.lock` | `~/.cache/voicemill/player.lock` |
| Mute switch | `~/.cache/stimmwerk/stumm` | `~/.cache/voicemill/mute` |
| Last played audio | `~/.cache/stimmwerk/letzte.pcm` | `~/.cache/voicemill/last.pcm` |
| State directory of the hooks | `$XDG_RUNTIME_DIR/stimmwerk/` (else `~/.cache/…`) | `$XDG_RUNTIME_DIR/voicemill/` (else `~/.cache/voicemill/`) |
| Mode file per session | `…/modus/<id>` | `…/mode/<id>` |
| Playback log and lock | `…/wiedergabe.log`, `…/wiedergabe.lock` | `…/playback.log`, `…/playback.lock` |
| Playback marker | `…/laeuft-<id>-<pid>` | `…/running-<id>-<pid>` |
| Spoken marker per session | `…/gesprochen/<id>` | `…/spoken/<id>` |
| Announcement of a question or approval per session (since Stimmwerk v0.32.0) | `…/angesagt/<id>` | `…/announced/<id>` |
| Abort by an error announced, per account or per session and error (since Stimmwerk v0.33.0) | `…/abgebrochen/konto-<id>`, `…/abgebrochen/<id>-<error>` | `…/aborted/account-<id>`, `…/aborted/<id>-<error>` |
| Deadline of the mute switch (second line, seconds since 1970; since Stimmwerk v0.34.0) and its intermediate files | `stumm`, `stumm.alt.<pid>`, `.stumm.<pid>` | `mute`, `mute.old.<pid>`, `.mute.<pid>` |
| Audio files of `file` without MLX (Linux) | `${XDG_CACHE_HOME:-~/.cache}/stimmwerk/dateien/sprechen-*` | `${XDG_CACHE_HOME:-~/.cache}/voicemill/files/speak-*` |
| Socket | `~/Library/Caches/stimmwerk/sprechdienst.sock` | `~/Library/Caches/voicemill/speech_service.sock` |
| Socket, lock, state file and audio files on Linux and Windows (since Stimmwerk v0.24.0) | `~/.cache/stimmwerk/sprechdienst.sock`, `…/dateien/` | `~/.cache/voicemill/speech_service.sock`, `…/files/` |
| Service log on Linux | `${XDG_STATE_HOME:-~/.local/state}/stimmwerk/sprechdienst.log` | `${XDG_STATE_HOME:-~/.local/state}/voicemill/speech_service.log` |
| Compiled MLX kernels on Linux (`MLX_PTX_CACHE_DIR`) | `~/.cache/stimmwerk/mlx-ptx` | `~/.cache/voicemill/mlx-ptx` |
| PID file of the playing process on Windows | `…/spielt` (state directory of the hooks) | `…/playing` |
| Named pipes for ssh on Windows | `\\.\pipe\stimmwerk-<pid>-<n>` | `\\.\pipe\voicemill-<pid>-<n>` |
| Service lock | `…/sprechdienst.lock` | `…/speech_service.lock` |
| State file of the service (watched by the app) | `…/sprechdienst.zustand` | `…/speech_service.state` |
| Address file of the service on Windows (port, token, PID; since Stimmwerk v0.29.0) | `~/.cache/stimmwerk/sprechdienst.adresse` | `~/.cache/voicemill/speech_service.address` |
| Voice anchors and probe result of the compute path on Windows | `~/.cache/stimmwerk/qwen-gguf-anker/`, `~/.cache/stimmwerk/qwen-gguf-probe.json` | `~/.cache/voicemill/qwen-gguf-anchor/`, `~/.cache/voicemill/qwen-gguf-probe.json` |
| llama.cpp DLLs on Windows | `.venv/llama/` in the clone | `.venv/llama/` in the clone |
| Temp directory of the llama.cpp download | `stimmwerk-llama-*` | `voicemill-llama-*` |
| History of the spoken answers (since Stimmwerk v0.30.0) | `~/.cache/stimmwerk/verlauf/<id>.json` | `~/.cache/voicemill/history/<id>.json` |
| Variable that tells the service the hook noted the job itself | `SPRECHEN_VERLAUF_GEMERKT` | `SPEAK_HISTORY_NOTED` |
| Service log | `~/Library/Logs/stimmwerk/sprechdienst.log` | `~/Library/Logs/voicemill/speech_service.log` |
| Audio files (`--file`) | `~/Library/Caches/stimmwerk/dateien/sprechen-*.mp3` | `~/Library/Caches/voicemill/files/speak-*.mp3` |
| Lock holder word of the service | `dienst` | `service` |
| Projects muted for a while, one line `DEADLINE<TAB>NAME` each, and the lock of their writers (since Stimmwerk v0.38.0) | `~/.cache/stimmwerk/stumm-projekte`, `…/stumm-projekte.lock` | `~/.cache/voicemill/muted-projects`, `…/muted-projects.lock` |
| Volume of this device in percent (since Stimmwerk v0.36.0) | `~/.cache/stimmwerk/lautstaerke` | `~/.cache/voicemill/volume` |
| Switch of the pause while the microphone is busy (since Stimmwerk v0.37.0) | `~/.cache/stimmwerk/mikrofon` | `~/.cache/voicemill/microphone` |
| Switch "speak only with headphones" and the devices the user confirmed as headphones (since Stimmwerk v0.62.0) | `~/.cache/stimmwerk/nur-kopfhoerer`, `…/kopfhoerer-geraete` | `~/.cache/voicemill/headphones-only`, `…/headphones-devices` |
| Lock of the process that plays missed answers and time of the last stop (since Stimmwerk v0.62.0) | `~/.cache/stimmwerk/nachhoeren.lock`, `…/nachhoeren.stopp` | `~/.cache/voicemill/missed.lock`, `…/missed.stop` |
| Variable that binds the Python player to the checked device (since Stimmwerk v0.62.0) | `STIMMWERK_GERAET` | `VOICEMILL_DEVICE` |
| UserDefaults key of the app (duration of a click in the menu "Projects", since Stimmwerk v0.38.0) | `projektDauer` | `projectDuration` |
| Switch and level of the ducking, lock of the watch, backup of SoundSource levels and its lock (since Stimmwerk v0.40.0) | `~/.cache/stimmwerk/daempfen`, `…/daempfung`, `…/daempfen.wache`, `…/daempfen.soundsource`, `…/daempfen.soundsource.lock` | `~/.cache/voicemill/duck`, `…/duck-level`, `…/duck.watch`, `…/duck.soundsource`, `…/duck.soundsource.lock` |
| Log of the watch and the ducker of the app (since Stimmwerk v0.40.0) | `~/Library/Logs/stimmwerk/daempfen.log` | `~/Library/Logs/voicemill/duck.log` |
| Signed shortcuts until their import, and their names (since Stimmwerk v0.40.0) | `~/Library/Caches/stimmwerk/kurzbefehle/`; `Stimmwerk lesen`, `Stimmwerk setzen` | `~/Library/Caches/voicemill/shortcuts/`; `voicemill read`, `voicemill set` |
| Switch "show the speech marker in apps" (since Stimmwerk v0.41.0) | `~/.cache/stimmwerk/marke` | `~/.cache/voicemill/marker` |
| A turn that answers `/speak full`, per session (since Stimmwerk v0.39.0) | `…/ganz/<id>` | `…/full/<id>` |
| Stock of fixed announcements: recordings and the name of the last one (since Stimmwerk v0.42.0) | `~/Library/Caches/stimmwerk/vorrat/<32 hex>.wav`, `…/vorrat/letzte` (Linux `~/.cache/stimmwerk/vorrat/`) | `~/Library/Caches/voicemill/stock/<32 hex>.wav`, `…/stock/last` (Linux `~/.cache/voicemill/stock/`) |
| Switch "stock off" (since Stimmwerk v0.42.0) | `~/.cache/stimmwerk/vorrat-aus` | `~/.cache/voicemill/stock-off` |
| Variable with the ID of the timing chain, `"<8 hex> <epoch ms>"` (since Stimmwerk v0.43.0) | `SPRECHEN_KETTE` | `SPEAK_CHAIN` |
| Command | `/sprechen [aus \| datei \| stumm \| laut]` | `/speak [off \| file \| mute \| unmute]` |
| Speech marker | `<!-- sprechen: … -->` | `<!-- speak: … -->` |
| Marker also read (since Stimmwerk v0.19.1) | `<!-- speak: … -->` | `<!-- sprechen: … -->` |
| Stop words | `psst`, `pst`, `still`, `ruhe` | `shh`, `shush`, `hush`, `quiet` |
| Not a stop word (reaches Claude) | `Stopp` | `stop` |
| Backups of `settings.json` (`eintragen`, `register`) | `settings.json.stimmwerk-<date>-<time>` | `settings.json.voicemill-<date>-<time>` |
| Intermediate file when writing settings | `.<name>.stimmwerk-<pid>` | `.<name>.voicemill-<pid>` |
| Lock of `models.py load` in the Hugging Face cache | `.stimmwerk-laden.lock` | `.voicemill-load.lock` |
| Mac app | `/Applications/Stimmwerk.app`, `io.github.fidpa.stimmwerk` | `/Applications/voicemill.app`, `io.github.fidpa.voicemill` |
| UserDefaults key of the app (setup offered once) | `einrichtungGezeigt` | `setupShown` |
| DMG of a release | `Stimmwerk-<version>.dmg`, `.dmg.sha256` | `voicemill-<version>.dmg`, `.dmg.sha256` |
| Homebrew tap and cask | `fidpa/homebrew-stimmwerk`, `Casks/stimmwerk.rb` | `fidpa/homebrew-voicemill`, `Casks/voicemill.rb` |
| Environment of the signing secrets on GitHub | `signieren` | `signing` |
| Build directory of the app | `~/Library/Caches/stimmwerk-bau` | `~/Library/Caches/voicemill-build` |
| Notary profile in the keychain | `stimmwerk-notar` | `voicemill-notary` |
| Projects in solo, one line `DEADLINE<TAB>NAME` each, and the lock of their writers (since Stimmwerk v0.51.0) | `~/.cache/stimmwerk/solo-projekte`, `…/solo-projekte.lock` | `~/.cache/voicemill/solo-projects`, `…/solo-projects.lock` |
| Narrations of the web page, 30 days (since Stimmwerk v0.52.0) | `~/.cache/stimmwerk/vertonungen/<32 hex>/`, `…/vertonungen/.sperre` | `~/.cache/voicemill/narrations/<32 hex>/`, `…/narrations/.lock` |
| Default port of the web page on 127.0.0.1 (since Stimmwerk v0.52.0) | `8095` | `8096`, so that both pages can run on one device; examples of another port say `8097` instead of `8096` |
| LaunchAgent and log of the web page (since Stimmwerk v0.52.0) | `io.github.fidpa.stimmwerk.webseite`, `~/Library/Logs/stimmwerk/webseite.log` | `io.github.fidpa.voicemill.webpage`, `~/Library/Logs/voicemill/webpage.log` |
| `localStorage` keys of the web page (since Stimmwerk v0.52.0) | `stimmwerk-stimme`, `stimmwerk-signal` (`an`, `aus`), `stimmwerk-tempo` | `voicemill-voice`, `voicemill-signal` (`on`, `off`), `voicemill-tempo` |
| Trace of a hanging service, next to its log (since Stimmwerk v0.55.0) | `haenger-<Zeit>-<PID>.txt`; from `/stimmwerk-debug` `haenger_<date>_<time>.txt` | `hang-<time>-<PID>.txt`; `hang_<date>_<time>.txt` |
| Handover to the successor of a hanging service, next to the socket (since Stimmwerk v0.55.0) | `sprechdienst.uebergabe` | `speech_service.handover` |
| Variables of the successor and of a call that needs the whole sound (since Stimmwerk v0.55.0, v0.56.0) | `SPRECHDIENST_NACHFOLGER`, `SPRECHEN_GANZER_TON` | `SPEECH_SERVICE_SUCCESSOR`, `SPEAK_WHOLE_SOUND` |
| End mark behind a whole sound (since Stimmwerk v0.56.0) | `\x00stimmwerk-ende\x00` | `\x00voicemill-end\x00` |
| Calls already assigned to an approval (since Stimmwerk v0.54.0) | `…/freigaben/<id>` | `…/approvals/<id>` |
| Locks of the writers of `settings.json` and of the settings file (since Stimmwerk v0.56.0) | `~/.cache/stimmwerk/einrichten.lock`, `…/einstellen.lock` | `~/.cache/voicemill/setup.lock`, `…/set.lock` |
| Vocal sounds of a voice (since Stimmwerk v0.55.0) | `<stimme>/laute/<laut>_<nr>.wav` | `<voice>/vocals/<sound>_<nr>.wav` |
| Previous environment during a repeated setup (since Stimmwerk v0.56.0) | `.venv.alt`, `.venv.weg` | `.venv.old`, `.venv.gone` |
| UserDefaults keys of the app and identifier of the notification (since Stimmwerk v0.57.0) | `coreAudioMelden`, `coreAudioGemeldet`; `core-audio` | `coreAudioNotify`, `coreAudioNotified`; `core-audio` |
| Variables of solo and of the interim sentence (since Stimmwerk v0.51.0) | `SPRECHEN_HERKUNFT`, `SPRECHEN_ZWISCHENDURCH`, `SPRECHEN_ZWISCHENSATZ` | `SPEAK_ORIGIN`, `SPEAK_INTERIM`, `SPEAK_INTERIM_SENTENCE` |
| ID of an approval supplied later, and its intermediate file (since Stimmwerk v0.58.0) | `…/freigaben/spaeter-<pid>-<ms>`, `….neu` | `…/approvals/later-<pid>-<ms>`, `….new` |
| Switch "let answers finish" off (since Stimmwerk v0.59.0) | `~/.cache/stimmwerk/ausreden-aus` | `~/.cache/voicemill/let-finish-off` |
| Temp directory for the check command of a chunk (since Stimmwerk v0.60.0) | `stimmwerk-pruefen-*` with `stueck.wav`, `text.txt` | `voicemill-check-*` with `chunk.wav`, `text.txt` |

The Hugging Face cache (`~/.cache/huggingface`) is shared on purpose: both load the same model
files, and `models.py` only reads and adds to it.

## Glossary

One German term has exactly one English rendering. Add new names here before porting code that
uses them.

### Environment variables

| Stimmwerk | voicemill |
|---|---|
| `SPRECHEN_STIMME` | `SPEAK_VOICE` |
| `SPRECHEN_STIMMEN` (voice per project) | `SPEAK_VOICES` |
| `SPRECHEN_NAMEN` (another name per project, since v0.66.0) | `SPEAK_NAMES` |
| `SPRECHEN_ANSAGE` | `SPEAK_ANNOUNCE` |
| `SPRECHEN_TEMPO` | `SPEAK_TEMPO` |
| `SPRECHEN_LAUTER` | `SPEAK_LOUDER` |
| `SPRECHEN_UNTERBRECHEN` | `SPEAK_INTERRUPT` |
| `SPRECHEN_AUS` | `SPEAK_OFF` |
| `SPRECHEN_ENTFERNT` | `SPEAK_REMOTE` |
| `SPRECHEN_ENTFERNT_REPO` | `SPEAK_REMOTE_REPO` |
| `SPRECHEN_PLAYER` | `SPEAK_PLAYER` |
| `SPRECHEN_GERAETE` | `SPEAK_DEVICES` |
| `SPRECHEN_LEERLAUF` | `SPEAK_IDLE` |
| `SPRECHDIENST_LEERLAUF` | `SPEECH_SERVICE_IDLE` |
| `SPRECHDIENST_SOCKET` | `SPEECH_SERVICE_SOCKET` |
| `SPRECHEN_VORSTART` (`0` turns the prestart off) | `SPEAK_PRESTART` |
| `SPRECHEN_AUSGABE` (output device of the speech service, since v0.24.0) | `SPEAK_OUTPUT` |
| `STIMMWERK_DIR` (repo override for tests; `HOERBUCH_GENERATOR` up to v0.18.1) | `VOICEMILL_DIR` |
| `ERWARTUNG_NEU` (rewrite expected test output) | `UPDATE_EXPECTED` |
| `STIMMWERK_BAU` (build directory of the app) | `VOICEMILL_BUILD` |
| `SIGNATUR_ID`, `NOTAR_PROFIL`, `NOTAR_SCHLUESSEL`, `NOTAR_SCHLUESSEL_ID`, `NOTAR_AUSSTELLER`, `NOTAR_FRIST` (`app/signieren.sh`) | `SIGNING_ID`, `NOTARY_PROFILE`, `NOTARY_KEY`, `NOTARY_KEY_ID`, `NOTARY_ISSUER`, `NOTARY_DEADLINE` |
| `SPRECHEN_VERLAUF_GEMERKT` (set by the hook script for its children, since v0.30.0) | `SPEAK_HISTORY_NOTED` |
| `SPRECHEN_STUMM_DAUER` (deadline of a mute without a duration, settings file only; since v0.34.0) | `SPEAK_MUTE_DURATION` |
| `SPRECHEN_PROJEKT` (mark of a finished answer, set by the stop branch only, over ssh as `env` in front of `sprechen.sh`; since v0.38.0) | `SPEAK_PROJECT` |
| `SPRECHEN_MIKROFON_IGNORIEREN` (bundle IDs or program names the microphone pause ignores, settings file only; since v0.37.0) | `SPEAK_MICROPHONE_IGNORE` |
| `SPRECHEN_KETTE` (ID of the timing chain, set by the hook script for `sprechen.sh`, read by `sprechdienst.py`; since v0.43.0) | `SPEAK_CHAIN` |
| `HF_HUB_VERBOSITY`, `XDG_*`, `CLAUDE_*`, `TMPDIR`, `MLX_PTX_CACHE_DIR`, `PYTHONUTF8`, `CUDA_VISIBLE_DEVICES`; since v0.29.0 `UV_VENV_CLEAR`, `MSYS2_ARG_CONV_EXCL`, `SYSTEMROOT`; since v0.30.0 `SSH_CONNECTION` | unchanged |

### Scripts, options and subcommands

| Stimmwerk | voicemill |
|---|---|
| `einrichten.sh` (no arguments; exit 2 on a wrong call, since v0.24.0) | `setup.sh` |
| `vorlesen.sh -v, --stimme NAME` | `narrate.sh -v, --voice NAME` |
| `vorlesen.sh -t, --tempo FAKTOR` | `-t, --tempo FACTOR` |
| `vorlesen.sh -o, --ausgabe DATEI` | `-o, --output FILE` |
| `vorlesen.sh -z, --zeiten DATEI` | `-z, --timings FILE` |
| `vorlesen.sh --mit-atem` | `--keep-breath` |
| `vorlesen.sh --stimme-pruefen MASS`, `--pruefbefehl PROGRAMM` (also `qwen.py`, since v0.60.0) | `--check-voice SCORE`, `--check-command PROGRAM` |
| `vorlesen.sh -l, --liste` | `-l, --list` |
| `vorlesen.sh -h, --hilfe` | `-h, --help` |
| `sprechen.sh -v, --stimme` | `speak.sh -v, --voice` |
| `sprechen.sh -t, --tempo` | `-t, --tempo` |
| `sprechen.sh --lauter DB` | `--louder DB` |
| `sprechen.sh --mit-atem` | `--keep-breath` |
| `sprechen.sh --warten` | `--wait` |
| `sprechen.sh --liefern` | `--deliver` |
| `sprechen.sh --datei` | `--file` |
| `sprechen.sh --quelle ID` | `--source ID` |
| `sprechen.sh --ansage TEXT` | `--announce TEXT` |
| `sprechen.sh --stopp` | `--stop` |
| `sprechen.sh --sonst-aktuell` | `--else-current` |
| `sprechen.sh --status` | `--status` |
| `sprechen.sh --beenden` | `--quit` |
| `sprechen.sh --vorstart` (also `sprechdienst.py`) | `--prestart` |
| `sprechen.sh --vorrang` (also `sprechdienst.py`, since v0.33.0) | `--priority` |
| `sprechen.sh --fest TEIL` (also `sprechdienst.py`, since v0.42.0) | `--fixed PART` |
| `claude_sprechen.py vorrat [an\|aus\|leeren\|letzte-neu] [--json]` (since v0.42.0) | `stock [on\|off\|clear\|redo-last] [--json]` |
| `kette.py [--seit DATUM] [--json] [--hook-log PFAD] [--dienst-log PFAD]` (since v0.43.0); dates `JJJJ-MM-TT` or `TT.MM.JJJJ` | `chain.py [--since DATE] [--json] [--hook-log PATH] [--service-log PATH]`; dates `YYYY-MM-DD` or `MM/DD/YYYY` (see "Rewritten") |
| `sprechdienst.py --dienst` (hidden) | `speech_service.py --serve` |
| `sprechdienst.py --leerlauf` (hidden) | `--idle` |
| `qwen.py --voice`, `--keep-breath` | unchanged |
| `qwen.py --stuecke ORDNER` | `--chunks DIR` |
| `qwen.py --zeiten DATEI` | `--timings FILE` |
| `zeiten.py --stimme`, `--tempo` | `timings.py --voice`, `--tempo` |
| JSON keys of the timings file: `abtastrate`, `gesamt`, `stuecke`, `text`, `absatzende`, `beginn`, `ende`, `stimme`, `tempo`, `dauer`, `pruefsumme` | `sample_rate`, `total`, `chunks`, `text`, `paragraph_end`, `start`, `end`, `voice`, `tempo`, `duration`, `checksum` |
| `atem.py --db` | `breath.py --db` |
| `hoerfassung.py -o, --output` | `readaloud.py -o, --output` |
| `hoerfassung.py --engine piper\|qwen` | dropped (see "Deliberate differences") |
| `hoerfassung.py --version` | `--version` |
| `pdf_zu_text.py` options (`-o`, `--pages`, `--lang`, `--no-ocr`, `--clean`, `--page-markers`, `-q`, `--version`) | unchanged |
| `claude_sprechen.py stop`, `prompt`, `start`, `notification` | `claude_speak.py stop`, `prompt`, `start`, `notification` |
| `claude_sprechen.py pruefen [--json]` | `check [--json]` |
| `claude_sprechen.py eintragen`, `austragen`, `einstellen NAME=WERT` | `register`, `unregister`, `set NAME=VALUE` |
| `eintragen --immer-an`, `--ansage-warten`, `--umstellen`, `--anwenden [PRUEFWERT]`, `--json` | `register --always-on`, `--announce-waiting`, `--switch`, `--apply [CHECK_VALUE]`, `--json` |
| `modelle.py pruefen`, `laden`, `--json` | `models.py check`, `load`, `--json` |
| `bauen.sh --lock`, `--version`; `signieren.sh --ohne-notar` | `build.sh --lock`, `--version`; `sign.sh --no-notary` |
| `bundle_pruefen.py macho`, `pruefen` | `check_bundle.py macho`, `check` |
| `claude_sprechen.py abspielen` (internal) | `play` |
| `claude_sprechen.py taste-stopp` | `key-stop` |
| `claude_sprechen.py nochmal` | `replay` |
| `claude_sprechen.py nochmal N`, `nochmal --kennung ID` (since v0.30.0) | `replay N`, `replay --id ID` |
| `claude_sprechen.py verlauf [--json] [--anzahl N] [--loeschen]` (since v0.30.0) | `history [--json] [--count N] [--delete]` |
| `qwen_gguf.py llama`, `geraete`, `probe` (since v0.29.0, for `einrichten.sh` on Windows) | `qwen_gguf.py llama`, `devices`, `probe` |
| `claude_sprechen.py taste-stumm` | `key-mute` |
| `claude_sprechen.py taste-stumm DAUER` (since v0.35.0) | `key-mute DURATION` |
| `claude_sprechen.py frage`, `freigabe` (since v0.32.0), `abbruch` (since v0.33.0) | `question`, `approval`, `abort` |
| `$sprechen` (the command in Codex, since v0.33.0) | `$speak` |
| `/sprechen stumm DAUER` (since v0.34.0): words `für`, `bis`, `morgen`, `uhr`/`h`, `eine`, `halbe stunde`/`eine halbe stunde`, units `m`, `min`, `minute`, `minuten`, `h`, `std`, `stunde`, `stunden` | `/speak mute DURATION`: `for`, `until`, `tomorrow`, `o'clock`/`h`, `an`, `half an hour`/`a half hour`/`half hour`, units `m`, `min`, `mins`, `minute`, `minutes`, `h`, `hr`, `hrs`, `hour`, `hours` (see "Rewritten") |
| `claude_sprechen.py lautstaerke [PROZENT] [--json]` (since v0.36.0) | `volume [PERCENT] [--json]` |
| `claude_sprechen.py mikrofon [an\|aus] [--json]` (since v0.37.0) | `microphone [on\|off] [--json]` |
| `claude_sprechen.py projekte [--json]`, `projekt-stumm NAME DAUER`, `projekt-laut NAME \| --alle` (since v0.38.0) | `projects [--json]`, `project-mute NAME DURATION`, `project-unmute NAME \| --all` |
| `/sprechen stumm projekt [DAUER]`, `/sprechen laut projekt` (word `projekt`, since v0.38.0) | `/speak mute project [DURATION]`, `/speak unmute project` (word `project`) |
| `sprechen.sh --projekte`, `--projekt-stumm NAME FRIST`, `--projekt-laut NAME`, `--projekte-laut` (also `sprechdienst.py`, since v0.38.0) | `--projects`, `--project-mute NAME DEADLINE`, `--project-unmute NAME`, `--projects-unmute` |
| `mikrofon.py [--json] [--ignorieren "…"]` (since v0.37.0) | `microphone.py [--json] [--ignore "…"]` |
| Exit code of `sprechen.sh` for an answer of a muted project (`STUMM_PROJEKT_RC`, since v0.38.0) | `76`, unchanged |
| `claude_sprechen.py datei TEXT` (file without MLX) | `file TEXT` |
| `claude_sprechen.py datei -v, --stimme`, `-t, --tempo`, `--lauter`, `--datei` (hidden) | `-v, --voice`, `-t, --tempo`, `--louder`, `--file` |
| `/sprechen` arguments `aus`, `datei`, `stumm`, `laut` | `/speak` arguments `off`, `file`, `mute`, `unmute` |
| Mode values `an`, `aus`, `datei` | `on`, `off`, `file` |

### Socket protocol of the speech service

| Stimmwerk | voicemill |
|---|---|
| `cmd`: `sprich`, `stopp`, `status`, `beenden` | `cmd`: `speak`, `stop`, `status`, `quit` |
| request fields `text`, `stimme`, `tempo`, `lauter`, `quelle`, `ansage`, `mit_atem`, `warten`, `liefern`, `sonst_aktuell` | `text`, `voice`, `tempo`, `louder`, `source`, `announce`, `keep_breath`, `wait`, `deliver`, `else_current` |
| reply `ok`, `fehler` | `ok`, `error` |
| status `zustand`, `ladezeit_s`, `spricht`, `warteschlange`, `letzter_auftrag` | `state`, `load_time_s`, `speaking`, `queue`, `last_job` |
| state values `lädt`, `bereit`, `fehler`, `aus` | `loading`, `ready`, `error`, `off` |
| speak reply `auftrag` (with `--warten`), `warteschlange` | `job`, `queue` |
| stop reply `getroffen`: `eigene`, `aktuell`, `nichts`, `alle` | `hit`: `own`, `current`, `none`, `all` |
| deliver header `format`, `rate`, `kanaele` | `format`, `rate`, `channels` |
| job result `stuecke`, `ausgelassen`, `erster_ton_s`, `rechenzeit_s`, `atem_s`, `audio_s`, `abgebrochen`, `geliefert`; since v0.27.0 `atemzuege` | `chunks`, `skipped`, `first_audio_s`, `compute_s`, `breath_s`, `audio_s`, `aborted`, `delivered`; `breaths` |
| since v0.33.0: request field `vorrang`; job result `angehalten`, `fortsetzung`, `teile` | `priority`; `paused`, `continuation`, `parts` |
| status `version`, `kern`, `atem` (values `lädt`, `an`, `fehlt`, `fehler`, `ungeprüft`) | `version`, `core`, `breath` (values `loading`, `on`, `missing`, `error`, `unchecked`) |
| state file: `zustand` (values `lädt`, `bereit`, `spricht`, `fehler`), `pid`, `version`, `kern` | `state` (values `loading`, `ready`, `speaking`, `error`), `pid`, `version`, `core` |
| Windows (since v0.29.0): request field `token`; address file `port`, `token`, `pid` | unchanged |
| since v0.37.0: status `mikrofon` with `an`, `abfrage` (values `ok`, `unbekannt`, `fehlt`, `ungeprüft`), `belegt`, `seit_s`; state file `mikrofon_belegt` | `microphone` with `on`, `query` (`ok`, `unknown`, `missing`, `unchecked`), `busy`, `since_s`; `microphone_busy` |
| since v0.38.0: request field `projekt`; status `projekt` | `project`; `project` |
| since v0.42.0: request field `fest`; since v0.43.0: request fields `kette` (`"<8 hex> <13 digits>"`), `kette_senden_ms`, `kette_dienst_gestartet` | `fixed`; `chain`, `chain_send_ms`, `chain_service_started` |

### JSON output of the setup commands and of `models.py`

| Stimmwerk | voicemill |
|---|---|
| `pruefen --json`: `ok`, `probleme`, `hinweise`, `kern`, `version`, `hooks_kern`, `zeilen`; per line `bereich`, `stufe`, `text`; levels `fehler`, `hinweis`, `ok` | `check --json`: `ok`, `problems`, `notices`, `core`, `version`, `hooks_core`, `lines`; per line `area`, `level`, `text`; levels `error`, `notice`, `ok` |
| `eintragen`/`austragen --json`: `settings`, `angewendet`, `pruefwert`, `schritte`, `konflikte`, `link`, `aenderung`, `geschrieben`, `sicherung`, `fehler` | `settings`, `applied`, `check_value`, `steps`, `conflicts`, `link`, `change`, `written`, `backup`, `error` |
| step `ereignis`, `aktion`, `befehl`; link `aktion`, `ziel` | `event`, `action`, `command`; `action`, `target` |
| actions `vorhanden`, `umgestellt`, `neu`, `entfernt`, `bleibt`, `geschützt`, `erneuert` (copy on Windows, since v0.25.0) | `present`, `switched`, `new`, `removed`, `kept`, `guarded`, `renewed` |
| link states `vorhanden`, `fehlt`, `fremd`, `datei`, `veraltet` (older copy on Windows) | `present`, `missing`, `foreign`, `file`, `outdated` |
| `einstellen --json`: `datei`, `name`, `wert`, `ueberstimmt`, `fehler`; since v0.28.0 `gilt` | `set --json`: `file`, `name`, `value`, `overridden`, `error`; `effective` |
| `modelle.py laden --json`: `ereignis` (`start`, `fortschritt`, `fertig`, `fehler`), `modell`, `gesamt`, `geladen`, `meldung` | `models.py load --json`: `event` (`start`, `progress`, `done`, `error`), `model`, `total`, `loaded`, `message` |
| `modelle.py pruefen --json`: `vollstaendig`, `cache`, `modelle`; per model `modell`, `vollstaendig`, `geladen` | `models.py check --json`: `complete`, `cache`, `models`; per model `model`, `complete`, `loaded` |
| `verlauf --json` (since v0.30.0): `ok`, `eintraege`, `weitere`, `geloescht`, `fehler`; per entry `kennung`, `wann`, `projekt`, `anfang`, `text`, `still` | `history --json`: `ok`, `entries`, `more`, `deleted`, `error`; per entry `id`, `when`, `project`, `preview`, `text`, `silent` |
| history file `<kennung>.json`: `zeit`, `projekt`, `stimme`, `quelle`, `text`, `still` (values `stumm`, `kein-geraet`) | `<id>.json`: `time`, `project`, `voice`, `source`, `text`, `silent` (values `muted`, `no-device`) |
| history value `still` `projekt` (answer of a muted project, since v0.38.0) | `silent` `project` |
| `projekte --json` (since v0.38.0): `ok`, `projekte`, `weitere`, `fehler`; per project `name`, `stumm_bis`, `zuletzt` | `projects --json`: `ok`, `projects`, `more`, `error`; `name`, `muted_until`, `last` |
| `lautstaerke --json` (since v0.36.0): `lautstaerke`; `mikrofon --json` (since v0.37.0): `mikrofon` | `volume --json`: `volume`; `microphone --json`: `microphone` |
| `mikrofon.py --json` (since v0.37.0): `verfuegbar`, `geraete`, `prozesse` (per process `pid`, `bundle`, `name`, `anzeige`, `ignoriert`), `belegt`, `dauer_ms` | `microphone.py --json`: `available`, `devices`, `processes` (`pid`, `bundle`, `name`, `display`, `ignored`), `busy`, `duration_ms` |
| `check` areas `Lautstärke` (since v0.36.0), `Mikrofon` (since v0.37.0) | `Volume`, `Microphone` |
| probe file of `qwen_gguf.py probe` (since v0.29.0): `faktor`, `geraet`, `zeit`; device list of `geraete()`: `name`, `beschreibung`, `typ`, `frei`, `gesamt` | `factor`, `device`, `time`; `devices()`: `name`, `description`, `type`, `free`, `total` |
| action `berichtigt` of `eintragen` (since v0.60.1) | `corrected` |

### Files and directories inside the repo

| Stimmwerk | voicemill |
|---|---|
| `werkzeuge/` | `tools/` |
| `integrationen/` | `integrations/` |
| `stimmen/` | `voices/` |
| `tests/erwartet/` | `tests/expected/` |
| `bilder/` (since v0.52.0) | `images/` |
| `<name>_hoerfassung.txt` | `<name>_readaloud.txt` |
| `<name>.stuecke/` | `<name>.chunks/` |
| voices `erzaehler`, `dozent`, `andacht`, `marketing`, `kollege` (since v0.23.0), `kollegin` (since v0.26.0), `kollegin-jung` (since v0.52.0) | `narrator`, `lecturer`, `devotional`, `marketing`, `colleague`, `coworker`, `coworker-young` (English has no female form of `colleague`) |
| `tests/atem_referenz.py`, `tests/erwartet/atem_referenz.json`, `tests/test_atem.py` (since v0.27.0) | `tests/breath_reference.py`, `tests/expected/breath_reference.json`, `tests/test_breath.py` |
| `requirements-linux.txt`, `requirements-windows.txt` (since v0.29.0) | unchanged |
| `app/Quellen/Stimmwerk/` | `app/Sources/voicemill/` |
| `bauen.sh`, `signieren.sh`, `bundle_pruefen.py`, `kennung.sh`, `pakete.txt`, `pakete.lock` | `build.sh`, `sign.sh`, `check_bundle.py`, `identity.sh`, `packages.txt`, `packages.lock` |
| `Kennung.swift`, `Texte.swift` | `Identity.swift`, `Texts.swift` |
| in the bundle: core `Contents/Resources/stimmwerk/`, `Lizenzen/` | `Contents/Resources/voicemill/`, `Licenses/` |

### Shell names

| Stimmwerk | voicemill |
|---|---|
| `ORDNER` | `DIR` |
| `PY`, `VENV`, `TMP_DIR` | unchanged |
| `STANDARD_STIMME` | `DEFAULT_VOICE` |
| `STANDARD_TEMPO` | `DEFAULT_TEMPO` |
| `info()` | `info()` |
| `fehler()` | `error()` |
| `aufraeumen()` | `cleanup()` |
| `hilfe()` | `usage()` |
| `stimmen_liste()` | `voice_list()` |
| `text_aus()` | `text_from()` |
| `vertonen()` | `narrate()` |
| `main()` | `main()` |
| locals `src`, `ext`, `hoer`, `ziel`, `stimme`, `tempo`, `atem`, `text`, `stuecke`, `opts`, `filter`, `ausgabe`, `eingaben`, `rc`, `py`, `kandidat` | `src`, `ext`, `readaloud`, `target`, `voice`, `tempo`, `breath`, `text`, `chunks`, `opts`, `filter`, `output`, `inputs`, `rc`, `py`, `candidate` |
| `einrichten.sh` (since v0.24.0): `TREIBER_MIN`, `RECHEN_MIN`, `FREI_MIN`, `GLIBC_MIN`, `ANGELEGT`, `SYSTEM`, `PAKETE`, `PROBE`, `PY_HINWEIS` (`TORCH_CPU` and `INDEX` up to v0.26.0) | `setup.sh`: `DRIVER_MIN`, `COMPUTE_MIN`, `FREE_MIN`, `GLIBC_MIN`, `CREATED`, `SYSTEM`, `PACKAGES`, `PROBE`, `PY_NOTICE` (`TORCH_CPU`, `INDEX`) |
| `linux_pruefen()`; locals `ausgabe`, `zeile`, `treiber`, `faehig`, `frei`, `glibc`, `neben`, `libs` | `linux_check()`; `output`, `line`, `driver`, `capability`, `free`, `glibc`, `minor`, `libs` |
| `einrichten.sh` (since v0.29.0): `windows_pruefen()`, `VENV_PY`; locals `system32`, `pfad` | `setup.sh`: `windows_check()`, `VENV_PY`; `system32`, `path` |
| `vorlesen.sh` `PY_REL`, `sprechen.sh` `WINDOWS` (since v0.29.0) | unchanged |
| `vorlesen.sh` (since v0.56.0): locals `ordner`, `pfad`, `klein`, `kennung`, `gesehen`, `quellen` | `dir`, `path`, `small`, `ident`, `seen`, `sources` |

### `tools/qwen.py`

Already English except: `VOICES_DIR` points to `voices`, `DEFAULT_VOICE = "narrator"`,
`lang_code="english"`, `--stuecke` becomes `--chunks`, log messages English. Since v0.24.0
`PTX_ORDNER` becomes `PTX_DIR` and `IN_TEILEN` becomes `IN_PARTS`. Since v0.29.0 `WINDOWS`
stays, `modell_laden()` becomes `load_tts_model()` (`load_model` is the name in mlx-audio),
`referenz_laden(model, stimme)` becomes `load_reference(model, voice)`, `modell_kennung()`
becomes `model_id()`, the parameter `abbruch` of `synthesize_chunk()` becomes `abort`, and its
locals `ton`, `schritte` become `sound`, `steps`. Since v0.51.0 the locals `ordner`, `gefunden`,
`haltung`, `reihum`, `wahl`, `stueck` of `load_manners()` and `choose_manners()` become `dir`,
`found`, `manner`, `rotation`, `choice`, `chunk`; the warning about a manner without text is
`Manner %s of the voice %s without text, left out: %s`.

Since v0.60.0 the check of finished chunks and the temperature. A "version" (`Fassung`) is one
attempt at a chunk that is finished except for the check; "flaws" (`Mängel`) are what a check
rejects, and a chunk is "flagged" (`auffällig`) if flaws remain after all versions:

| Stimmwerk | voicemill |
|---|---|
| `TEMPERATUR`, `PRUEF_VERSUCHE`, `STIMME_AB_SEKUNDEN`, `PRUEFBEFEHL_ZEITLIMIT` | `TEMPERATURE`, `CHECK_ATTEMPTS`, `VOICE_FROM_SECONDS`, `CHECK_COMMAND_TIMEOUT` |
| parameter `temperatur` of `synthesize_chunk()`, `pruefung` of `sound_key()` | `temperature`, `check` |
| `stimmvektor(model, audio)`, `befehl_fragen(befehl, audio, chunk)`, `beste_fassung(erzeuge, pruefe, versuche)`; in `main()` `fassung_erzeugen(chunk)`, `fassung_pruefen(chunk, fassung)` | `voice_vector(model, audio)`, `ask_command(command, audio, chunk)`, `best_version(generate, check, attempts)`; `version_generate(chunk)`, `version_check(chunk, version)` |
| locals `weitere`, `lauf`, `beste`, `maengel`, `bester_rang`, `neue_maengel`, `rang`, `ref_vektor`, `ungeprueft`, `atemzuege`, `ohne`, `aehnlich`, `stimme_gut`, `befehl_gut`, `antwort`, `ersetzt`, `auffaellig`, `anzahl` | `extra`, `run`, `best`, `flaws`, `best_rank`, `new_flaws`, `rank`, `ref_vector`, `unchecked`, `breaths`, `without`, `similar`, `voice_good`, `command_good`, `reply`, `replaced`, `flagged`, `count` |
| messages `Prüfbefehl scheiterte: %s`, `Prüfbefehl endete mit %d: %s`, `Prüfbefehl fehlt oder ist nicht ausführbar: %s`, `Auffällig nach %d Fassungen, die beste bleibt: Stück %d/%d (%s)`, `Fassung %d übernommen: Stück %d/%d`, `nach Prüfung N Stücke ersetzt, N weiter auffällig`, `Prüfbefehl N Mal gescheitert` | `Check command failed: %s`, `Check command ended with %d: %s`, `Check command missing or not executable: %s`, `Flagged after %d versions, the best one stays: chunk %d/%d (%s)`, `Version %d taken: chunk %d/%d`, `after the check N chunks replaced, N still flagged`, `check command failed N times` |
| `vorlesen.sh`: `stimmmass`, `pruefbefehl` | `narrate.sh`: `voice_score`, `check_command` |
| since v0.66.0: `_OHNE_WORTLAUT`, local `marke` | `_WITHOUT_WORDING`, `mark` |

### `tools/file_lock.py` (`werkzeuge/sperre.py`, since v0.29.0)

| Stimmwerk | voicemill |
|---|---|
| `versuchen(datei)`, `freigeben(datei)`, `_anfang(datei)` | `try_lock(file)`, `release(file)`, `_start(file)` |

### `tools/qwen_gguf.py` (since v0.29.0)

| Stimmwerk | voicemill |
|---|---|
| `MODEL`, `MODEL_REVISION`, `LLAMA_RELEASE`, `LLAMA_ZIP`, `LLAMA_URL`, `LLAMA_ZIP_SHA256`, `LLAMA_DLL_SHA256`, `SCRIPT_DIR`, logger `"qwen"` | unchanged |
| `PAKET_COMMIT`, `LLAMA_DATEIEN`, `DLL_ORDNER`, `MODELL_DATEIEN`, `SPRACHE`, `KONTEXT`, `ERZEUGEN_RESERVE`, `MIN_GRAFIKSPEICHER`, `GERAET_GPU`, `GERAET_IGPU` | `PACKAGE_COMMIT`, `LLAMA_FILES`, `DLL_DIR`, `MODEL_FILES`, `LANGUAGE`, `CONTEXT`, `GENERATE_RESERVE`, `MIN_GPU_MEMORY`, `DEVICE_GPU`, `DEVICE_IGPU` |
| `ANKER_ORDNER`, `PROBE_DATEI`, `PROBE_SAETZE`, `FAKTOR_FLUESSIG`, `FAKTOR_BRAUCHBAR`, `FERNBETRIEB` | `ANCHOR_DIR`, `PROBE_FILE`, `PROBE_SENTENCES`, `FACTOR_FLUENT`, `FACTOR_USABLE`, `REMOTE_MODE` |
| class `Mitschnitt` (`zeilen`), dataclass `Modell` (`engine`, `stream`, `geraet`, `sperre`, `freigeben()`) | `Capture` (`lines`), `Model` (`engine`, `stream`, `device`, `lock`, `release()`) |
| `sha256_datei()`, `pruefen_dlls()`, `geraete()`, `grafikkarte()`, `modell_ordner()`, `modell_laden()`, `_alle_schichten()`, `anker_schluessel()`, `referenz_laden()`, `erzeugen()`, `llama_einrichten()`, `probe(stimme=)`, `einordnen()` | `sha256_file()`, `check_dlls()`, `devices()`, `graphics_card()`, `model_dir()`, `load_tts_model()`, `_all_layers()`, `anchor_key()`, `load_reference()`, `generate()`, `llama_setup()`, `probe(voice=)`, `rate()` |
| locals `ordner`, `pfad`, `liste`, `frei`, `gesamt`, `karten`, `karte`, `paket_log`, `mitschnitt`, `ausgelagert`, `vollstaendig`, `zeile`, `teil`, `zahl`, `von`, `anker`, `abbruch`, `schritte`, `zip_pfad`, `antwort`, `summe`, `eintrag`, `quelle`, `ziel`, `modell`, `ton`, `rechnen`, `satz`, `beginn`, `dauer`, `faktor`, `befehl` | `dir`, `path`, `entries`, `free`, `total`, `cards`, `card`, `package_log`, `capture`, `offloaded`, `complete`, `line`, `part`, `count`, `of`, `anchor`, `abort`, `steps`, `zip_path`, `response`, `digest`, `entry`, `source`, `target`, `model`, `sound`, `compute`, `sentence`, `start`, `duration`, `factor`, `command` |

### `tools/qwen3_tts_gguf/` (since v0.29.0)

| Stimmwerk | voicemill |
|---|---|
| `engine.py`: `DATEIEN`, parameter `dateien`, local `namen`, `datei` | `FILES`, `files`, `names`, `file` |
| `proxy.py`: `STILLSTAND_FRIST` | `STALL_LIMIT` |
| `stream.py`: class `Abgebrochen`, attribute `abbruch`, `_abbrechbar()`, local `schritte` | `Aborted`, `abort`, `_abortable()`, `steps` |
| `workers/decoder.py`: `ELTERN_TAKT`, local `eltern` | `PARENT_TICK`, `parent` |
| `llama.init(dll_ordner)` in the docstring | `init(dll_dir)` |

### `tests/test_windows.py` (since v0.29.0)

| Stimmwerk | voicemill |
|---|---|
| `REPO`, `ABHAENGIG`, `BASH`, `attrappe(ordner, name, inhalt)`, `paket_attrappe()` | `REPO`, `DEPENDENCIES`, `BASH`, `fake(dir, name, content)` (as in `test_linux.py`), `package_fake()` |
| class `Einrichten`: `scheitern()`, `lauf()`, `aufrufe()`; temp prefix `einrichten`, files `aufrufe.log`, `scheitert-*` | `SetupScript`: `fail()`, `run_setup()`, `calls()`; `setup`, `calls.log`, `fails-*` |
| `test_alles_da_in_der_richtigen_reihenfolge`, `test_ohne_vulkan_karte_fernbetrieb_und_keine_venv`, `test_modelle_scheitern_venv_bleibt_und_meldung_nennt_nachholen`, `test_ohne_ffplay`, `test_ohne_vc_laufzeit` | `test_everything_there_in_the_right_order`, `test_without_vulkan_card_remote_mode_and_no_venv`, `test_models_fail_venv_stays_and_message_names_catching_up`, `test_without_ffplay`, `test_without_vc_runtime` |
| class `Sperre`: `test_zweiter_halter_wartet_bis_freigabe`, `test_deskriptor` | `FileLock`: `test_second_holder_waits_until_release`, `test_descriptor` |
| class `RechenwegVertrag`: `test_anker_je_aufruf_sprache_und_zwei_zufaellige_seeds`, `test_grenze_ergibt_none`, `test_ohne_ton_none`, `test_fehler_wird_geworfen_nicht_none`, `test_zu_langes_stueck_wirft`, `test_laengstes_stueck_passt_in_den_kontext`, `test_kennung_trennt_die_stuecke_der_rechenwege` | `ComputePathContract`: `test_anchor_per_call_language_and_two_random_seeds`, `test_limit_gives_none`, `test_without_sound_none`, `test_error_is_raised_not_none`, `test_too_long_chunk_raises`, `test_longest_chunk_fits_into_the_context`, `test_model_id_keeps_the_chunks_of_the_compute_paths_apart` |
| class `Geraetenachweis`: `test_schichten`, `test_einordnen`, `test_dateiliste_vollstaendig`; class `AnkerCache`: `test_rechnen_dann_cache_dann_kaputt` | `DeviceProof`: `test_layers`, `test_rate`, `test_file_list_complete`; `AnchorCache`: `test_compute_then_cache_then_broken` |
| class `DienstUeberTcp`: `roh()`, `test_adressdatei_und_kein_unix_socket`, `test_ohne_oder_mit_falschem_token_abgewiesen`, `test_ohne_liefern_abgewiesen`, `test_liefern`, `test_ende_entfernt_adressdatei` | `ServiceOverTcp`: `raw()`, `test_address_file_and_no_unix_socket`, `test_without_or_with_wrong_token_rejected`, `test_without_deliver_rejected`, `test_deliver`, `test_end_removes_address_file` |
| class `StoppSetztAbbruch`, `HookSkript`, `ModelleMitRevision`, `ImportOhneNebenwirkung` and their tests | `StopSetsAbort`, `HookScript`, `ModelsWithRevision`, `ImportWithoutSideEffect`, tests translated word by word |
| since v0.62.1, `HookSkript`: `test_eintragen_als_prozess`; locals `skript`, `zusatz`, `geschrieben` | `HookScript`: `test_register_as_a_process`; `script`, `suffix`, `written` |
| locals `umgebung`, `befehle`, `antwort`, `anker`, `sprache`, `erster`, `zweiter`, `tot`, `gerechnet`, `adresse`, `zeile`, `sprecher_attrappe`, `ausgabe`, `gesehen`, `optionen`, `protokoll`, `liste`, `muster` | `environment`, `commands`, `reply`, `anchor`, `language`, `first`, `second`, `dead`, `computed`, `address`, `line`, `speaker_fake`, `output`, `seen`, `options`, `log`, `entries`, `patterns` |

### `tools/breath.py`

Already English except: logger `"atem"` becomes `"breath"`, imports `from atem import attenuate`
(since v0.27.0 `import atem`) become `from breath import attenuate` (`import breath`), messages
English. Since v0.27.0 it computes with numpy and scipy; its new names are English already
except these locals:

| Stimmwerk | voicemill |
|---|---|
| in `_rebuild_tensor_v2()`: `erwartet`, `schritt` | `expected`, `step` |
| in `persistent_load()`: `typ`, `_ort` | `storage_type`, `_location` |
| in `load_checkpoint()`: `inhalt`, `namen`, `reihenfolge`, `erwartet`, `anders`, `form` | `content`, `names`, `byte_order`, `expected`, `differing`, `shape` |
| in `_zcr()`: `wechsel`, `summe`; in `features()`: `rahmen`; in `_down()`: `kern` | `changes`, `total`; `frames`; `kernel` |

### `tests/breath_reference.py` and `tests/test_breath.py`

| Stimmwerk | voicemill |
|---|---|
| `ZIEL`, `PROBE_SAMPLES`, `NETZ_RAHMEN`, `MIN_STREUUNG` | `TARGET`, `SAMPLE_COUNT`, `NET_FRAMES`, `MIN_SPREAD` |
| `probe()`, `netz_eingabe()`, `gewichte(formen)`; class `Netz` in `main()` | `sample()`, `net_input()`, `weights(shapes)`; `Net` |
| locals `form`, `fehlt`, `netz`, `eingabe` | `shape`, `missing`, `net`, `inputs` |
| JSON keys `erzeugt_mit`, `mel`, `varianz`, `logits` | `generated_with`, `mel`, `variance`, `logits` |
| `ABHAENGIG`, `REFERENZ`; `_zahl()`, `_tensor(typ)`, `_checkpoint(pfad, eintraege, speicher, ganz)` | `DEPENDENCIES`, `REFERENCE`; `_int()`, `_tensor(storage_type)`, `_checkpoint(path, entries, storage, whole)` |
| classes `Gewichte`, `WieTorch`, `Erkennung`; helpers `_klein()`, `_laden()` | `Weights`, `AsTorch`, `Detection`; `_small()`, `_load()` |
| `test_laedt_den_checkpoint_mit_geteiltem_speicher`, `test_weist_ein_fremdes_global_ab`, `test_weist_einen_fremden_speichertyp_ab`, `test_weist_zu_kurzen_speicher_ab` | `test_loads_the_checkpoint_with_shared_storage`, `test_rejects_a_foreign_global`, `test_rejects_a_foreign_storage_type`, `test_rejects_too_short_storage` |
| `test_weist_nicht_zusammenhaengende_tensoren_ab`, `test_weist_tensoren_ueber_den_speicher_hinaus_ab`, `test_weist_fehlende_schluessel_ab`, `test_weist_eine_fremde_pruefsumme_ab` | `test_rejects_non_contiguous_tensors`, `test_rejects_tensors_beyond_the_storage`, `test_rejects_missing_keys`, `test_rejects_a_foreign_checksum` |
| `test_faellt_bei_fremder_datei_auf_die_gepruefte_revision_zurueck` | `test_falls_back_to_the_checked_revision_for_a_foreign_file` |
| `test_merkmale_wie_librosa`, `test_netz_wie_torch` | `test_features_as_librosa`, `test_net_as_torch` |
| `test_tiefpass_wie_soxr_hq`, `test_resampling_haelt_die_laenge`, `test_kurze_eingabe_ohne_treffer_und_ohne_gewichte`, `test_absenkung_mit_rampen` | `test_lowpass_as_soxr_hq`, `test_resampling_keeps_the_length`, `test_short_input_without_hits_and_without_weights`, `test_attenuation_with_ramps` |
| locals `roh`, `modul`, `gewichte`, `eintraege`, `speicher`, `gesamt`, `versatz`, `schritt`, `zaehler`, `geladen`, `boese`, `aufrufe`, `herunterladen()`, `laden()`, `schleife`, `antwort`, `nicht_laden()`, `treffer`, `aus`, `rampe` | `raw`, `module`, `weights`, `entries`, `storage`, `total`, `offset`, `stride`, `counter`, `loaded`, `evil`, `calls`, `download()`, `load()`, `loop`, `reply`, `must_not_load()`, `hits`, `out`, `ramp` |
| file names in the tests `archiv/`, `klein.pt`, `voll.pt`, `boese.pt`, `alt.pt`, `neu.pt`, temp prefix `atem` | `archive/`, `small.pt`, `full.pt`, `evil.pt`, `old.pt`, `new.pt`, `breath` |

### `tools/check.py`

| Stimmwerk | voicemill |
|---|---|
| `WPM_ROH` | `WPM_RAW` |
| `TEMPO` | `TEMPO` |
| `ECHTZEIT_FAKTOR` | `REALTIME_FACTOR` |
| `KONTEXT` | `CONTEXT` |
| `stellen()` | `spots()` |
| `pruefe()` | `check_file()` |
| locals `woerter`, `audio_min`, `rechen_min`, `kuerzel`, `titel`, `muster`, `treffer`, `lang` | `words`, `audio_min`, `compute_min`, `acronyms`, `title`, `pattern`, `hits`, `long` |

### `tools/microphone.py` (`werkzeuge/mikrofon.py`, since v0.37.0)

| Stimmwerk | voicemill |
|---|---|
| `IGNORIEREN_VORGABE`, `_COREAUDIO`, `_COREFOUNDATION`, `_SYSTEM`, `_UTF8` | `IGNORE_DEFAULT`, `_COREAUDIO`, `_COREFOUNDATION`, `_SYSTEM`, `_UTF8` |
| `_vier()`, `_GLOBAL`, `_EINGANG`, `_GERAETE`, `_PROZESSE`, `_STROEME`, `_LAEUFT_IRGENDWO`, `_GERAETENAME`, `_PID`, `_BUNDLE`, `_NIMMT_AUF` | `_fourcc()`, `_GLOBAL`, `_INPUT`, `_DEVICES`, `_PROCESSES`, `_STREAMS`, `_RUNNING_SOMEWHERE`, `_DEVICE_NAME`, `_PID`, `_BUNDLE`, `_IS_RECORDING` |
| class `Prozess` (`pid`, `bundle`, `name`), class `_Adresse`, `_bibliotheken` | `Process` (`pid`, `bundle`, `name`), `_Address`, `_libraries` |
| `_laden()`, `_roh()`, `_zahlen()`, `_text()`, `_programmname()` | `_load()`, `_raw()`, `_numbers()`, `_text()`, `_program_name()` |
| `verfuegbar()`, `geraete()`, `geraet_laeuft()`, `roh_prozesse()`, `anzeigename()`, `auswerten(roh, ignorieren, ohne_pid)`, `prozesse(ignorieren, ohne_pid)`, `belegt(ignorieren, ohne_pid)` | `available()`, `devices()`, `device_running()`, `raw_processes()`, `display_name()`, `evaluate(raw, ignore, except_pid)`, `processes(ignore, except_pid)`, `busy(ignore, except_pid)` |
| locals `code`, `ca`, `cf`, `zeiger`, `u32p`, `objekt`, `adresse`, `groesse`, `puffer`, `daten`, `anzahl`, `bib`, `liste`, `laufend`, `geraet`, `wert`, `gefunden`, `pid`, `prozess`, `name`, `weg`, `laeuft`, `beginn`, `dauer_ms`, `ergebnis`, `gefiltert`, `vermerk`, `namen` | `code`, `ca`, `cf`, `pointer`, `u32p`, `obj`, `address`, `size`, `buffer`, `data`, `count`, `libs`, `entries`, `running`, `device`, `value`, `found`, `pid`, `process`, `name`, `gone`, `is_running`, `begin`, `duration_ms`, `result`, `filtered`, `note`, `names` |
| argparse dest `ignorieren` | `ignore` |
| since v0.57.0: argparse dest `probe`; helper texts of `--probe [PID]` | `probe` |

### `tools/standstill.py` (`werkzeuge/stillstand.py`, since v0.55.0)

| Stimmwerk | voicemill |
|---|---|
| locals `jetzt`, `dauer`, `grund`, `ziel`, `datei`, `alt`, `neu`, `roh`, `inhalt`, `zeit`, `kandidaten`, `zustand`, `wert`, `befehl`, `teil`, `ende`, `name`, `warten` | `now`, `duration`, `reason`, `target`, `file`, `old`, `new`, `raw`, `content`, `moment`, `candidates`, `state`, `value`, `command`, `part`, `end`, `name`, `wait` |
| messages `Ob Core Audio antwortet, ist unbekannt: Probe gescheitert (%s)`, `sample nach %g s nicht fertig`, `Kein Mitschnitt: %s`, `Wartende Aufträge nicht übergeben: %s`, `Übergabe nicht lesbar: %s`, `Übergabe zu alt, verworfen`, `Der Dienst antwortet nicht, und seine PID ist nicht zu ermitteln`, `Dienst %d endet nicht, %s`, `%s an %d scheiterte: %s` | `Whether Core Audio responds is unknown: probe failed (%s)`, `sample not done after %g s`, `No trace: %s`, `Waiting jobs not handed over: %s`, `Handover not readable: %s`, `Handover too old, dropped`, `The service does not respond, and its PID cannot be determined`, `Service %d does not end, %s`, `%s to %d failed: %s` |

### `tools/headphones.py` (`werkzeuge/kopfhoerer.py`, since v0.62.0)

Constants, class and functions stand under "Shared names of the pause by hand …"; the helpers for
Core Audio carry the names of `tools/microphone.py`.

| Stimmwerk | voicemill |
|---|---|
| locals `alle`, `namen`, `treffer`, `gesucht`, `stroeme`, `anschluesse`, `geraet`, `platz`, `eltern`, `beginn`, `gefunden`, `ordner`, `zeile`, `datei` | `every`, `names`, `hits`, `wanted`, `streams`, `terminals`, `device`, `place`, `parent`, `start`, `found`, `folder`, `line`, `file` |
| messages `Aufruf [ORDNER] \| --wache UID INDEX`, `kein Ausgabegerät, oder die Abfrage geht hier nicht` | `usage [FOLDER] \| --watch UID INDEX`, `no output device, or the query does not work here` |

### `tests/test_headphones.py` (`tests/test_kopfhoerer.py`, since v0.62.0)

| Stimmwerk | voicemill |
|---|---|
| module alias `k`; `GERAETE`, `zahl(wert)`, `CoreAudio(standard, geraete)` (`roh()`, `text()`, inner `packen()`) | `h`; `DEVICES`, `number(value)`, `CoreAudio(default, devices)` (`raw()`, `text()`, `pack()`) |
| classes `MitGeraeten` (`_geraete()`), `Erkennen`, `Wahl`, `Bestaetigt`, `Aufruf` (`_main()`, `_wache(ablauf, platz)`), `Portabel` | `WithDevices` (`_devices()`), `Recognizing`, `Choice`, `Confirmed`, `Call` (`_main()`, `_watch(sequence, place)`), `Portable` |
| `test_gemessene_geraete`, `test_platz_zaehlt_alle_geraete`, `test_sammelgeraet_mit_lautsprecher_ist_keiner`, `test_ein_geraet_fuer_buchse_und_lautsprecher`, `test_bestaetigtes_geraet_gilt`, `test_nach_namen`, `test_unbestimmbar`, `test_standardgeraet_eben_verschwunden`, `test_datei` | `test_measured_devices`, `test_place_counts_all_devices`, `test_aggregate_device_with_speaker_is_none`, `test_one_device_for_jack_and_speaker`, `test_confirmed_device_counts`, `test_by_name`, `test_undeterminable`, `test_default_device_just_disappeared`, `test_file` |
| `test_json`, `test_ohne_geraet_und_falscher_aufruf`, `test_wache_endet_mit_dem_geraet`, `test_wache_sieht_die_verschobene_liste_nur_am_anfang`, `test_wache_endet_ohne_leser`, `test_laeuft_als_text_ohne_dieses_repo`, `test_ausserhalb_von_macos_unbekannt` | `test_json`, `test_without_device_and_wrong_call`, `test_watch_ends_with_the_device`, `test_watch_sees_the_shifted_list_only_at_the_start`, `test_watch_ends_without_a_reader`, `test_runs_as_text_without_this_repo`, `test_unknown_outside_of_macos` |
| locals `kennung`, `erwartet`, `hoerer`, `lautsprecher`, `wunsch`, `argumente`, `aus`, `punkte`, `lauf` | `ident`, `expected`, `headphones`, `speaker`, `wish`, `arguments`, `out`, `dots`, `run` |

### `tools/vocals.py` (`werkzeuge/laute.py`, since v0.55.0)

| Stimmwerk | voicemill |
|---|---|
| locals `treffer`, `zeichen`, `teile`, `offen`, `stelle`, `rest`, `rahmen`, `laut` (loud frames), `von`, `bis`, `ein`, `aus`, `gefunden`, `ordner`, `wahl`, `beste`, `pause`, `ende` | `hit`, `marks`, `parts`, `pending`, `position`, `rest`, `frames`, `loud`, `start`, `until`, `fade_in`, `fade_out`, `found`, `dir`, `choice`, `best`, `pause`, `end` |
| messages `Laut %s nicht lesbar: %s`, `Laut %s passt nicht (…)`, `Laut %s ist still`, `Laut [%s] fehlt bei der Stimme %s, er entfällt` | `Vocal sound %s not readable: %s`, `Vocal sound %s does not fit (…)`, `Vocal sound %s is silent`, `Vocal sound [%s] is missing for the voice %s, it is dropped` |
| tone (since v0.67.0): `_TONFALL`, `_SATZENDE`, `_ABKUERZUNG`, `_satz_bis(text, ab)`; locals of `tonfall_teilen`: `offen`, `stelle`, `davor`, `rest`, `anfang`, `satzanfang`, `bis`, `satz`, `gefuellt` | `_TONE`, `_SENTENCE_END`, `_ABBREVIATION`, `_sentence_to(text, start)`; `pending`, `position`, `before`, `rest`, `beginning`, `sentence_start`, `to`, `sentence`, `filled` |

### Shared names of the volume, the microphone pause and the muted projects (since v0.36.0)

Names that `claude_speak.py`, `speech_service.py`, the tests and the app share. The names that
stay inside one file are in the section of that file.

| Stimmwerk | voicemill |
|---|---|
| file constants `LAUTSTAERKE`, `MIKROFON`, `STUMM_PROJEKTE`, `STUMM_PROJEKTE_SPERRE` (hook script only), `PROJEKT_VARIABLE`, `STUMM_PROJEKT_RC`, `STILL_PROJEKT`, `MIKROFON_IGNORIEREN` | `VOLUME`, `MICROPHONE`, `MUTED_PROJECTS`, `MUTED_PROJECTS_LOCK`, `PROJECT_VARIABLE`, `MUTED_PROJECT_RC`, `SILENT_PROJECT`, `MICROPHONE_IGNORE` |
| hook script: `projekt_schluessel()`, `projekt_anzeige()`, `projekte_stumm_lesen(jetzt, streng)`, `projekt_stumm_bis()`, `projekt_stumm_schalten(name, frist)`, `projekt_satz(name, frist)`, `projekte_liste(jetzt)`, `lautstaerke_lesen()`, `mikrofon_an()`, `mikrofon_skript()`, `mikrofon_moeglich()` | `project_key()`, `project_display()`, `muted_projects_read(now, strict)`, `project_muted_until()`, `project_mute_set(name, deadline)`, `project_sentence(name, deadline)`, `projects_list(now)`, `volume_read()`, `microphone_on()`, `microphone_script()`, `microphone_possible()` |
| service: `_projekt_schluessel()`, `_projekt_anzeige()`, `_projekte_stumm()`, `_projekt_stumm()`, `lautstaerke_lesen()`, `lautstaerke_faktor(prozent)`, `mit_lautstaerke(basis)` (attributes `faktor`, `blende`) | `_project_key()`, `_project_display()`, `_muted_projects()`, `_project_muted()`, `volume_read()`, `volume_factor(percent)`, `with_volume(base)` (`factor`, `fade`) |
| sentences: `Gesprächsmodus: <Name> wieder laut.`, `Gesprächsmodus: <Name> stumm bis …; Rückfragen, Freigaben und Abbrüche kommen durch. /sprechen laut projekt hebt es früher auf.`, `Gesprächsmodus: alle Projekte wieder laut.` | `Conversation mode: <Name> unmuted again.`, `Conversation mode: <Name> muted until …; questions, approvals and aborts still come through. /speak unmute project lifts it earlier.`, `Conversation mode: all projects unmuted again.` |

### Shared names of the full reply, the marker in apps and the ducking (since v0.41.0)

Names that `claude_speak.py`, `tools/duck.py`, `tools/speech_service.py`, the tests and the app
share. "Ducking" is the audio term for lowering other sounds while a voice speaks; the visible
texts of the app say "Lower other sounds".

| Stimmwerk | voicemill |
|---|---|
| `/sprechen ganz` (word `ganz`, since v0.39.0), section `## Bei \`ganz\`` in `sprechen.md` | `/speak full` (word `full`), section `## With \`full\`` in `speak.md` |
| `claude_sprechen.py nochmal --ganz [N \| --kennung ID]` | `replay --full [N \| --id ID]` |
| history file field `antwort` (the whole reply); `verlauf --json` per entry `ganz`; list marker `+` | `reply`; `full`; `+` |
| hook script: `ANTWORT_MAX`, `GANZ`, `GANZ_ORDNER` (state subdirectory `ganz/`), `HOERBAR_TABELLE_MAX`, `HOERBAR_WOERTER_MAX`, `HOERBAR_DAUER_AB`, `HOERBAR_WOERTER_JE_MINUTE`, `HOERBAR_CODEBLOCK`, `HOERBAR_TABELLE_GROSS`, `HOERBAR_AUSGELASSEN`, `HOERBAR_REST`, `HOERBAR_DAUER` | `REPLY_MAX`, `FULL`, `FULL_DIR` (`full/`), `AUDIBLE_TABLE_MAX`, `AUDIBLE_WORDS_MAX`, `AUDIBLE_DURATION_FROM`, `AUDIBLE_WORDS_PER_MINUTE`, `AUDIBLE_CODE_BLOCK`, `AUDIBLE_TABLE_LARGE`, `AUDIBLE_SKIPPED`, `AUDIBLE_REST`, `AUDIBLE_DURATION` |
| hook script: `hoerbar()`, `ganz_aus_eingabe()`, `verlauf_ergaenzen()`, `_ganz_pfad()`, `ganz_merken()`, `ganz_vergessen()`, `ganz_sperre()`, `ganz_einloesen()`; parameter `antwort` of `sprechen_lassen()`, `verlauf_merken()`; `text` of `verlauf_spielen()` | `audible()`, `full_from_input()`, `history_complete()`, `_full_path()`, `full_record()`, `full_forget()`, `full_block()`, `full_redeem()`; `reply`; `text` |
| Hook `MessageDisplay`, subcommand `anzeige`, `eintragen --anzeige`, `HOOKS_ANZEIGE` | `MessageDisplay`, `display`, `register --display`, `HOOKS_DISPLAY` |
| `claude_sprechen.py marke [an\|aus] [--json]`, JSON `marke`, `eingetragen`; switch file `MARKE_ZEIGEN` (`marke`) | `marker [on\|off] [--json]`, `marker`, `registered`; `MARKER_SHOW` (`marker`) |
| hook script: `marke_stelle()`, `marke_als_zitat()`, `_zeile_leeren()`, `marke_zeigen_an()`, `anzeige()`, `anzeige_befehl()`, `marke_befehl()` | `marker_locate()`, `marker_as_quote()`, `_line_blank()`, `marker_show_on()`, `display()`, `display_command()`, `marker_command()` |
| quote line `> 🔊 …` | unchanged |
| `claude_sprechen.py daempfen [an\|aus\|wache\|kurzbefehle] [--json]`, JSON `daempfen`, `kurzbefehle`, `meldung` | `duck [on\|off\|watch\|shortcuts] [--json]`, `duck`, `shortcuts`, `message` |
| `claude_sprechen.py daempfung [PROZENT] [--json]`, JSON `daempfung` | `duck-level [PERCENT] [--json]`, `duck_level` |
| hook script: `DAEMPFEN` (`daempfen`), `DAEMPFUNG` (`daempfung`), `DAEMPFUNG_VORGABE` | `DUCK` (`duck`), `DUCK_LEVEL` (`duck-level`), `DUCK_LEVEL_DEFAULT` |
| hook script: `daempfen_an()`, `daempfen_skript()`, `daempfen_modul()`, `daempfung_lesen()`, `daempfen_befehl()`, `_kurzbefehle_einrichten()`, `_soundsource_zurueckstellen()`, `daempfung_befehl()`, `_daempfen_pruefen()`, `_soundsource_pruefen()` | `duck_on()`, `duck_script()`, `duck_module()`, `duck_level_read()`, `duck_command()`, `_shortcuts_setup()`, `_soundsource_restore()`, `duck_level_command()`, `_duck_check()`, `_soundsource_check()` |
| `check` areas `Dämpfen`, `Marke`, `SoundSource` | `Ducking`, `Marker`, `SoundSource` |
| fourth field of `player.lock` `spielt`; service `SPERRE_SPIELT`, `Geraetesperre.spielt()`, `_spielt`; PID of the service as third field | `playing`; `LOCK_PLAYING`, `DeviceLock.playing()`, `_playing`; unchanged |
| `mikrofon.py` `IGNORIEREN_VORGABE` gains `io.github.fidpa.stimmwerk` | `IGNORE_DEFAULT` gains `io.github.fidpa.voicemill` |

### Shared names of the stock of fixed announcements and the timing chain (since v0.42.0, v0.43.0)

Names that `claude_speak.py`, `tools/speech_service.py`, `tools/stock.py`, `tools/chain.py`, the
tests and the app share. "Stock" is the store of recorded fixed announcements (`Vorrat`); the app
says "Fixed announcements" and "Keep in stock". The "chain" is the path of one reply from the hook
to the first audible sound, cut into links (`Kette`, `Glieder`); `chain` already renders `kette` in
the word list. Names that stay inside one file are in the section of that file.

| Stimmwerk | voicemill |
|---|---|
| module `werkzeuge/vorrat.py`: `FORMAT`, `VORRAT_ALTER`, `TMP_ALTER`, `VORRAT_AUS` (`vorrat-aus`), `LETZTE` (`letzte`), `S_JE_ZEICHEN_MIN`, `S_JE_ZEICHEN_MAX`, `ANFANG_STILL_MAX`, `ENDE_ABSTAND_MIN`, `ANFANG_BEHALTEN`, `RAHMEN`; logger `"sprechdienst"` | `tools/stock.py`: `FORMAT`, `STOCK_AGE`, `TMP_AGE`, `STOCK_OFF` (`stock-off`), `LAST` (`last`), `S_PER_CHAR_MIN`, `S_PER_CHAR_MAX`, `START_SILENCE_MAX`, `END_GAP_MIN`, `START_KEEP`, `FRAME`; logger `"speech_service"` |
| `vorrat.rechenweg()`, `schluessel(text, stimme, tempo, lauter, mit_atem, tempo_weg, atem_kennung)`, `_pegel(audio)`, `pruefen(audio, text, tempo)`, `zuschneiden(audio)` | `stock.compute_path()`, `key(text, voice, tempo, louder, keep_breath, tempo_path, breath_ident)`, `_level(audio)`, `check(audio, text, tempo)`, `trim(audio)` |
| class `Vorrat(ordner, schalter)`: `ordner`, `schalter`, `an()`, `_pfad(kennung)`, `ton(kennung)`, `ablegen(kennung, audio)`, `letzte_merken(kennung)`, `_aufraeumen()` | `Stock(dir, switch)`: `dir`, `switch`, `on()`, `_path(key)`, `sound(key)`, `store(key, audio)`, `last_record(key)`, `_clean_up()` |
| reasons of `pruefen()`: `leer`, `Dauer X s für N Zeichen`, `zu kurz`, `lange Stille am Anfang`, `Ende nur N dB unter dem Sprachpegel` | `empty`, `duration X s for N characters`, `too short`, `long silence at the start`, `end only N dB below the speech level` |
| service: `VORRAT_ORDNER` (`CACHE_ORDNER / "vorrat"`), `VORRAT_SCHALTER`, `KURZ_ALLEIN`, `DAEMPFEN` (`daempfen`), `DAEMPFEN_VORLAUF` | `STOCK_DIR` (`CACHE_DIR / "stock"`), `STOCK_SWITCH`, `SHORT_ALONE`, `DUCK` (`duck`), `DUCK_LEAD_IN` |
| service: `tempo_weg(tempo)` (values `ohne`, `ffmpeg`, `wsola`), `nachbearbeiten(…, weg=)`, `plan_mit_ansage(…, festes_stueck=)`; `Auftrag.fest_text`, `fest` (dict sentence to key); `Dienst.vorrat`, `atem_kennung`, `_plan_mit_vorrat()`, `_vorrat_fuer()`, `_festes_stueck(auftrag, satz, absatzende, vorn)`, `_vorrat_ablegen(auftrag, satz, audio, weg, abgesenkt)` | `tempo_path(tempo)` (`none`, `ffmpeg`, `wsola`), `postprocess(…, path=)`, `plan_with_announcement(…, fixed_chunk=)`; `Job.fixed_text`, `fixed`; `Service.stock`, `breath_ident`, `_plan_with_stock()`, `_stock_for()`, `_fixed_chunk(job, sentence, paragraph_end, front)`, `_stock_store(job, sentence, audio, path, lowered)` |
| service, chain: `KETTE_VARIABLE`, `KETTE_MUSTER`, `TON_SCHWELLE`, `DAC_UHR_TOLERANZ`, `_ms_epoch()`, `_quelle_kennung(quelle)`, `_stille_ms(audio)`, `_kette_lesen(anfrage)`, `dienst_starten(…, gestartet=)` | `CHAIN_VARIABLE`, `CHAIN_PATTERN`, `SOUND_THRESHOLD`, `DAC_CLOCK_TOLERANCE`, `_ms_epoch()`, `_source_ident(source)`, `_silence_ms(audio)`, `_chain_read(request)`, `service_start(…, started=)` |
| service, chain: `Auftrag.nr`, `kette`, `kette_aufruf_ms`, `eingang_ms`, `zeiten`, `messung`, `ende_gemeldet`; `Dienst._nr`, `in_arbeit`, `_eingang_melden(auftrag, anfrage)`, `_ende(auftrag, grund, werte)`, `_player_messung_zuruecksetzen()`, `_start_grund(grund)`, `_player_messung(auftrag)` | `Job.nr`, `chain`, `chain_call_ms`, `received_ms`, `times`, `measurement`, `end_reported`; `Service._nr`, `in_progress`, `_received_report(job, request)`, `_end(job, reason, values)`, `_player_measurement_reset()`, `_start_reason(reason)`, `_player_measurement(job)` |
| player of `mit_lautstaerke`: `start_grund`, `start_info`, `erster_block`, `starts`; `start_info` keys `zeit`, `grund`, `puffer_ms`, `noetig_ms`, `faktor`, `latenz_ms`, `ausgabe`; start reasons `schwelle`, `vorrat`, `kurz` | `start_reason`, `start_info`, `first_block`, `starts`; `time`, `reason`, `buffer_ms`, `needed_ms`, `factor`, `latency_ms`, `output`; `threshold`, `stock`, `short` |
| service log line `Eingang: {…}` with `nr`, `quelle_k`, `geliefert`, `vorrang`, `vor_ihm`, `in_arbeit`, `kalt`, `eingang_ms`, `mono_ms`, `kette`, `client_ms`, `senden_ms`, `dienst_gestartet` | `Received: {…}` with `nr`, `source_k`, `delivered`, `priority`, `ahead`, `in_progress`, `cold`, `received_ms`, `mono_ms`, `chain`, `client_ms`, `send_ms`, `service_started` |
| service log line `Auftrag: {…}` (end line), extra keys `nr`, `grund` (`fertig`, `abgebrochen`, `angehalten`, `still`, `gestoppt`, `verfallen`, `fehler`), `eingang_ms`, `kette`, `fortsetzung` | `Job: {…}`, `nr`, `reason` (`done`, `aborted`, `paused`, `silent`, `stopped`, `expired`, `error`), `received_ms`, `chain`, `continuation` |
| times of the end line, each as `<name>_ms`: `abgeholt`, `mikrofon`, `uebernahme`, `beginn`, `plan`, `sperre`, `gerechnet`, `eingereiht`, `start`, `callback`, `ton`, `ende` | `fetched`, `microphone`, `takeover`, `begin`, `plan`, `lock`, `computed`, `enqueued`, `start`, `callback`, `sound`, `end` |
| measurement of the end line: `zurueck`, `start_grund`, `puffer_ms`, `noetig_ms`, `faktor`, `latenz_ms`, `ausgabe`, `starts`, `ton_quelle` (`dac`, `callback`), `dac_ms`, `stille_ms`, `erstes_zeichen`, `erstes_vorrat` | `back`, `start_reason`, `buffer_ms`, `needed_ms`, `factor`, `latency_ms`, `output`, `starts`, `sound_source` (`dac`, `callback`), `dac_ms`, `silence_ms`, `first_chars`, `first_stock` |
| hook script: `_GESTARTET`, `SUBAGENTEN_PRUEFEN`, `SUBAGENT_FENSTER`, `VORRAT_AUS` (`vorrat-aus`), `VORRAT_LETZTE` (`letzte`), `KETTE_VARIABLE`, `KETTE_KENNUNG`, `KETTE_EREIGNISSE`, `_UHR` | `_STARTED`, `SUBAGENTS_CHECK`, `SUBAGENT_WINDOW`, `STOCK_OFF` (`stock-off`), `STOCK_LAST` (`last`), `CHAIN_VARIABLE`, `CHAIN_ID`, `CHAIN_EVENTS`, `_CLOCK` |
| hook script: class `Stoppuhr(kette)`: `kette`, `t0_ms`, `mono_ms`, `marken`, `geschrieben`, `marke(name)`, `umgebung()`, `zeile(teil, **felder)` | `Stopwatch(chain)`: `chain`, `t0_ms`, `mono_ms`, `marks`, `written`, `mark(name)`, `environment()`, `line(part, **fields)` |
| hook script: `vorrat_ordner()`, `vorrat_an()`, `vorrat_befehl()`, `feste_saetze()`, `freigabe_anfaenge()`, `fester_teil(text)`, `subagent_transkripte(transcript)`, `aufruf_eines_subagenten(transcript, eingabe)`, `kette_melden(uhr, ereignis, sitzung, eingabe, transkript)`; parameters `fest` of `wiedergabe_starten()` and `vertonen()`, `fenster` of `_zug_rueckwaerts()` and `werkzeug_im_zug()`; job field `fest`, `kette` of `abspielen` | `stock_dir()`, `stock_on()`, `stock_command()`, `fixed_sentences()`, `approval_starts()`, `fixed_part(text)`, `subagent_transcripts(transcript)`, `call_of_a_subagent(transcript, payload)`, `chain_report(clock, event, session, payload, transcript)`; `fixed`, `window`; `fixed`, `chain` |
| `stock --json`: `vorrat`, `aufnahmen`, `geloescht`; text `Vorrat fester Ansagen an\|aus, N Aufnahmen[, N gelöscht]`; error `Vorrat nicht änderbar: …` | `stock`, `recordings`, `deleted`; `Stock of fixed announcements on\|off, N recordings[, N deleted]`; `Stock not changeable: …` |
| hook log line `Kette: {…}` in `wiedergabe.log`: `kette`, `teil` (`hook`, `abspielen`, `fertig`), `t0_ms`, `mono_ms`; marks as `<name>_ms`: `stdin`, `transkript`, `vor_popen`, `uebergabe`, `beginn`, `geraete`, `aufruf`, `angenommen`, `sperre`, `fertig` | `Chain: {…}` in `playback.log`: `chain`, `part` (`hook`, `play`, `done`), `t0_ms`, `mono_ms`; `stdin`, `transcript`, `before_popen`, `handover`, `begin`, `devices`, `call`, `accepted`, `lock`, `done` |
| fields of the hook log line: `weg` (`kein_geraet`, `still`, `hier`, `fehler`, `liefern`, `beendet`; in `kette.py` also `direkt`), `geraet` (device name or `keins`), `ausgang` (`fehler`, `obergrenze`, `still`, `stumm`, `fertig`), `ereignis` (`stop`, `notification`, `frage`, `freigabe`, `abbruch`), `sitzung_k`, `werkzeug`, `werkzeug_id`, `transkript` (`haupt`, `subagent`, `zeitablauf`, `kein_transkript`, `fehler`) | `path` (`no_device`, `silent`, `here`, `error`, `deliver`, `ended`; `direct`), `device` (name or `none`), `outcome` (`error`, `upper_limit`, `silent`, `muted`, `done`), `event` (`stop`, `notification`, `question`, `approval`, `abort`), `session_k`, `tool`, `tool_id`, `transcript` (`main`, `subagent`, `timeout`, `no_transcript`, `error`) |
| module `werkzeuge/kette.py`: `EREIGNISSE`, `KLEIN`, `SCHWANZ`, `GLIEDER`, `WARTEN`; `hook_log()`, `dienst_log()`, `zeilen(pfad, art)`, `_zahl()`, `_abstand(spaet, frueh)`, `rechnen(hook, ab, eingang, ende)`, `kennzahlen(werte)`, `auswerten(hooks, eingaenge, enden, seit_ms)`, `_zelle()`, `ausgeben(ergebnis)`, `_seit(text)`, `main(argv)` | `tools/chain.py`: `EVENTS`, `SMALL`, `TAIL`, `LINKS`, `WAITING`; `hook_log()`, `service_log()`, `lines(path, kind)`, `_number()`, `_gap(late, early)`, `compute(hook, play, received, end)`, `figures(values)`, `evaluate(hooks, received, ends, since_ms)`, `_cell()`, `show(result)`, `_since(text)`, `main(argv)` |
| link names of `GLIEDER`: `hook_stdin`, `transkript`, `hook_uebergabe`, `abspielen_start`, `geraetewahl`, `wiedergabe_lock`, `client`, `schlange`, `mikrofon`, `uebernahme`, `stimme_plan`, `sperre_player`, `erstes_stueck`, `startschwelle`, `stream_dac`, `stille`, `summe`, `summe_eingereiht`, `eigen` | `hook_stdin`, `transcript`, `hook_handover`, `play_start`, `device_choice`, `playback_lock`, `client`, `queue`, `microphone`, `takeover`, `voice_plan`, `player_lock`, `first_chunk`, `start_threshold`, `stream_dac`, `silence`, `total`, `total_enqueued`, `own` |
| JSON of `kette.py`: `glieder` (keys `<link>\|<group>`), `schwanz_prozent`, `schwanz_n`, `zaehler`; figures `n`, `median`, `max`, `p90`, `werte` | `links`, `tail_percent`, `tail_n`, `counters`; `n`, `median`, `max`, `p90`, `values` |
| groups and counters of `kette.py`: `alle`; `hinter_geliefert`, `hinter_eigener_sitzung`, `hinter_anderer_sitzung`, `frei`, `kalt`; `gerät X`, `zeichen vorrat`, `zeichen unter 100`, `zeichen 100 bis 250`, `zeichen über 250`, `grund X`, `ausgang X`; `kennung_doppelt`, `ende`, `dienst_ohne_ende`, `weg`, `hook_ohne_dienst`, `ton_aus_callback`, `lautstaerke_null`, `negativ`, `dienst_ohne_hook` | `all`; `behind_delivered`, `behind_own_session`, `behind_other_session`, `free`, `cold`; `device X`, `chars stock`, `chars under 100`, `chars 100 to 250`, `chars over 250`, `reason X`, `outcome X`; `id_duplicate`, `end`, `service_without_end`, `path`, `hook_without_service`, `sound_from_callback`, `volume_zero`, `negative`, `service_without_hook` |
| app: `Kennung.symbolVorrat`, `symbolVorratLetzte`, `symbolVorratAlle`, `vorratAusDatei` (`vorrat-aus`); `Zustand.vorratAn()`; `Texte.vorrat`, `vorratAn`, `vorratHilfe`, `vorratLetzte`, `vorratAlle`, `vorratNeuTitel`, `vorratGeloescht(_:)`, `vorratKernZuAlt` | `Identity.symbolStock`, `symbolStockLast`, `symbolStockAll`, `stockOffFile` (`stock-off`); `ServiceState.stockOn()`; `Texts.stock`, `stockOn`, `stockHelp`, `stockLast`, `stockAll`, `stockRedoTitle`, `stockDeleted(_:)`, `stockCoreTooOld` |
| visible texts: `Feste Ansagen`, `Vorrätig halten`, `Letzte neu vertonen`, `Alle neu vertonen`, `Feste Ansagen neu vertonen` | `Fixed announcements`, `Keep in stock`, `Re-record last`, `Re-record all`, `Re-record fixed announcements` |
| README anchors `#vorrat-fester-ansagen`, `#wartezeiten-messen` (sections `## Vorrat fester Ansagen`, `## Wartezeiten messen` in the integration README) | `#stock-of-fixed-announcements`, `#measuring-the-wait` (`## Stock of fixed announcements`, `## Measuring the wait`) |

### Shared names of streaming, superseding, the failing audio output and the log rotation (since v0.45.0, v0.46.0, v0.47.0)

Names that `claude_speak.py`, `tools/speech_service.py`, `tools/chain.py`, `tools/breath.py`,
`tools/qwen.py`, the tests and the app share. "Streaming" (`Strom`) is the service playing a
chunk in blocks while the model still computes it. "Supersede" (`ablösen`) is a newer job of the
same session ending its older questions and approvals. A "failing" audio output (`gestörte
Tonausgabe`) is one in which no stream opens. Log rotation (`Protokoll kürzen`) moves a log to
`.1` and the older ones up. Names that stay inside one file are in the section of that file.

| Stimmwerk | voicemill |
|---|---|
| `atem.verstaerkung(y, sr, db)` (returns gain per sample and the breaths) | `breath.gains(y, sr, db)` |
| `qwen.STREAM_INTERVAL`, `synthesize_stream(model, chunk, ref_audio, ref_text)`; local `erzeuger` | unchanged; `generator` |
| `sprechen.sh --abloesen MS` (also `sprechdienst.py`, only with `--quelle`) | `speak.sh --supersede MS` (also `speech_service.py`, only with `--source`) |
| request field `abloesen` (whole number, epoch ms); end reason `abgeloest`; key `abloesen` of the line `Eingang:` | `supersede`; `superseded`; `supersede` |
| status `ausgabe` with `gestoert`, `fehler_in_folge`, `seit_ms`, `meldung`, `neustarts`, `haengt`; state file `ausgabe_gestoert` with `seit_ms`, `fehler_in_folge` | `output` with `failing`, `failures_in_row`, `since_ms`, `message`, `restarts`, `hung`; `output_failing` with `since_ms`, `failures_in_row` |
| measurement of the end line `erstes_gestreamt`, `strom_faktor`, `luecken_ms`; start reason `strom` | `first_streamed`, `stream_factor`, `gaps_ms`; `stream` |
| service: `PROTOKOLL_GRENZE`, `PROTOKOLL_ALTE`, `protokoll_kuerzen(pfad, grenze, alte)`, `_protokoll_abkoppeln()`; hook script: the same two constants and function, `wiedergabe_log()` | `LOG_LIMIT`, `LOG_KEEP`, `log_rotate(path, limit, keep)`, `_log_detach()`; `playback_log()` |
| service: `AUSGABE_NEUSTART`, `AUSGABE_GESTOERT_AB`, `PORTAUDIO_FRIST` | `OUTPUT_RESTART`, `OUTPUT_FAILING_AFTER`, `PORTAUDIO_DEADLINE` |
| service: `STROM_AB`, `STROM_HALTEN`, `STROM_FENSTER`, `STROM_VORLAUF`, `STROM_HOECHSTENS`, `STROM_AUFTRAEGE`, `strom_moeglich()`, `_atem_fade()` | `STREAM_FROM`, `STREAM_HOLD`, `STREAM_WINDOW`, `STREAM_LEAD_IN`, `STREAM_MAX`, `STREAM_JOBS`, `stream_possible()`, `_breath_fade()` |
| service: class `Strom(verstaerkung, db, kuerzen)`: `verstaerkung`, `db`, `kuerzen`, `roh`, `aus`, `g_zuletzt`, `atemzuege`, `_atem`, `atem_s`, `fehler`, `dazu(block)`, `ende()`, `_teil(bis, ende)` | `BlockStream(gains, db, trim)`: `gains`, `db`, `trim`, `raw`, `out`, `g_last`, `breaths`, `_breaths`, `breath_s`, `error`, `add(block)`, `end()`, `_part(upto, end)` |
| service: class `Gestreamt`: `ende` (values `leer`, `vorbei`, `pause`), `rechnen`, `atem`, `atemzuege`, `atem_fehler`, `audio_s`, `gerechnet_s`, `ausgelassen`, `erster_ton`; `_teile(eintrag)` | `Streamed`: `end` (`empty`, `over`, `pause`), `compute`, `breath`, `breaths`, `breath_error`, `audio_s`, `computed_s`, `skipped`, `first_audio`; `_parts(entry)` |
| service: player of `mit_lautstaerke`: `leer_seit`, `luecken`, `neu_starten`, `geoeffnet`, `neustart_versucht`, `oeffnen_fehler`, `gesperrt`, `_oeffnen()` | `empty_since`, `gaps`, `restart`, `opened`, `restart_tried`, `open_error`, `blocked`, `_open()` |
| service: `Auftrag.abloesen_ms`, `abgeloest`, `zeit_ms` | `Job.supersede_ms`, `superseded`, `created_ms` |
| service: `Dienst._abgeloest`, `strom_an`, `atem_verstaerkung`, `nach_laden`, `_strom_faktoren`, `ausgabe_fehler`, `ausgabe_seit_ms`, `ausgabe_meldung`, `portaudio_neustarts`, `portaudio_haengt` | `Service._superseded`, `stream_on`, `breath_gains`, `after_load`, `_stream_factors`, `output_failures`, `output_since_ms`, `output_message`, `portaudio_restarts`, `portaudio_hung` |
| service: `Dienst._abloesen(neu)`, `_ausgabe_gestoert()`, `_ausgabe_status()`, `_ausgabe_gescheitert(fehler)`, `_ausgabe_geoeffnet()`, `_portaudio_neu(fehler)`, `_strom_faktor()`, `_strom_starten()`, `_streamen(model, auftrag, satz, absatzende, ref_audio, ref_text, eingereiht, rest, abgesenkt)` | `_supersede(new)`, `_output_failing()`, `_output_status()`, `_output_failed(error)`, `_output_opened()`, `_portaudio_restart(error)`, `_stream_factor()`, `_stream_start()`, `_stream(model, job, sentence, paragraph_end, ref_audio, ref_text, enqueued, rest, attenuated)` |
| service: `_TYPNAME[int]` `eine ganze Zahl` | `_TYPE_NAME[int]` `an integer` |
| hook script: `ABLOESEN_EREIGNISSE`; parameter `abloesen` of `wiedergabe_starten()`, `sprechen_lassen()`, `vertonen()`; key `abloesen` of the job that `abspielen` reads; `_ausgabe_pruefen(status)`; `check` area `Ausgabe` | `SUPERSEDE_EVENTS`; `supersede`; `supersede`; `_output_check(status)`; `Output` |
| `kette.py`: `WARTEN_HOECHSTENS`, `protokolle(pfad)`, `fruehester_ms(hooks, eingaenge)`, `_art(eingang)`, `verursacher(auftraege, teile)` | `WAIT_MAX`, `log_generations(path)`, `earliest_ms(hooks, received)`, `_kind(received)`, `causes(jobs, parts)` |
| JSON of `kette.py`: `verursacher` (per group `n`, `summe_s`, `bis_ende_s`, `anteil_prozent`), `rest_eigener_ansage` (`n`, `summe_s`, `median_ms`), `protokolle_ab` | `causes` (`n`, `total_s`, `until_end_s`, `share_percent`), `rest_of_own_announcement` (`n`, `total_s`, `median_ms`), `logs_from` |
| groups and counters of `kette.py`: kinds `vorrang`, `geliefert`, `normal`; group `<art> hinter <art>, eigene Sitzung` or `fremde Sitzung`; counter `unterlauf` with `gestreamt/ja`, `gestreamt/nein`, `am stück/ja`, `am stück/nein`; `erstes_stueck` groups `gestreamt`, `am stück`; link `luecken` with group `je auftrag mit lücke` | `priority`, `delivered`, `normal`; `<kind> behind <kind>, own session` or `other session`; `underrun` with `streamed/yes`, `streamed/no`, `whole/yes`, `whole/no`; `streamed`, `whole`; `gaps` with `per job with a gap` |
| app: `Symbol.orgelpfeifen(_:stumm:gestoert:)`; `Zustand.gestoert`, local `neuGestoert`; `Texte.ausgabeGestoert(_:)`, `ausgabeGestoertHilfe`, `symbolGestoert`; in `Menue.statuszeileSetzen` local `hilfe` | `Symbol.organPipes(_:mute:failing:)`; `ServiceState.failing`, `newFailing`; `Texts.outputFailing(_:)`, `outputFailingHelp`, `symbolFailing`; `help` |
| visible texts: `Tonausgabe gestört seit HH:mm, Antworten hier bleiben still`, `Mit ⌥ „Dienst beenden“, die nächste Antwort startet ihn neu`, `Stimmwerk, Tonausgabe gestört` | `Audio output failing since HH:mm, replies here stay silent` (date format as `Texts.muteUntil`), `With ⌥ "Quit service", the next reply starts it again`, `voicemill, audio output failing` |

### Shared names of the immediate device choice, the short questions, the private voices and the run-on (since v0.48.0, v0.49.0, v0.50.0)

Names that `claude_speak.py`, `tools/qwen.py`, `tools/stock.py`, `tools/speech_service.py`,
`tools/chain.py`, `narrate.sh` and the tests share. The "immediate" device choice (`sofort`) takes
a device that was used within `IDLE_IMMEDIATE` seconds without waiting for the others; the queries
not waited for are "stragglers" (`Nachzügler`). The "private folder" (`eigene Stimmen`) holds voices
that do not belong in a public repo. The "run-on" (`Nachlauf`) is a filler word the model speaks
behind every chunk of `narrate.sh`; `qwen.py` cuts it off in the pause before it. `run on` already
renders `nachlauf` in `duck.py` and the word list; the meaning here is the same: something that
runs on after the end. The "fade-out" (`Ausklang`) sets the last 20 ms of every chunk to zero.

| Stimmwerk | voicemill |
|---|---|
| variable `STIMMWERK_STIMMEN` (private folder), default `${XDG_CONFIG_HOME:-~/.config}/stimmwerk/stimmen` | `VOICEMILL_VOICES`, `${XDG_CONFIG_HOME:-~/.config}/voicemill/voices` |
| `qwen.EIGENE_STIMMEN`, `_DOPPELT_GEMELDET`, `stimme_pfad(stimme)`, `stimmen()`; locals `im_repo`, `eigen`, `ordner` | `OWN_VOICES`, `_DUPLICATES_REPORTED`, `voice_path(voice)`, `voices()`; `in_repo`, `own`, `dir` |
| `narrate.sh` `EIGENE_STIMMEN` | `OWN_VOICES` |
| `qwen.NACHLAUF` (`"Ja."`), `NACHLAUF_VERSUCHE`, `NACHLAUF_STILLE_DB`, `NACHLAUF_WORT`, `NACHLAUF_LUECKE`, `NACHLAUF_SCHNITT`, `AUSKLANG` | `RUN_ON` (`"Yes."`, see "Rewritten"), `RUN_ON_ATTEMPTS`, `RUN_ON_SILENCE_DB`, `RUN_ON_WORD`, `RUN_ON_GAP`, `RUN_ON_CUT`, `FADE_OUT` |
| `qwen.pegel(audio)`, `nachlauf_schneiden(audio)`, `stueck_erzeugen(erzeuge, chunk, versuche, nachlauf_versuche)`, `ausklingen(audio)`; parameter `nachlauf` of `sound_key()` | `level(audio)`, `run_on_trim(audio)`, `chunk_generate(generate, chunk, attempts, run_on_attempts)`, `fade_out(audio)`; `run_on` |
| locals of `pegel()`: `fenster`, `teile`, `gesamt`; of `nachlauf_schneiden()`: `p`, `still`, `wort_ende`, `wort_anfang`, `luecke_anfang`, `wort`, `luecke`, `schnitt`; of `stueck_erzeugen()`: `geschnitten`; of `sound_key()`: `teile`; in `main()`: `ohne_nachlauf`, `ohne` | `window`, `parts`, `total`; `p`, `silent`, `word_end`, `word_start`, `gap_start`, `word`, `gap`, `cut`; `trimmed`; `parts`; `without_run_on`, `without` |
| log messages: `Stimme %s liegt in %s und %s; es gilt stimmen/`, summary `N Stücke ohne Nachlauf`; help `Stimme aus stimmen/ oder <Ordner>` | `Voice %s is in %s and %s; voices/ applies`, `N chunks without run-on`; `voice from voices/ or <dir>` |
| hook script: `LEERLAUF_SOFORT`, `ERKENNUNG_TAKT`, `_WAHL` (keys `art`, `beginn`, `frist`, `geraet`, `wert`), `_NACHZUEGLER`, `_leerlauf_lesen(lauf)`, `_abfrage_beenden(lauf)`, `nachzuegler_einsammeln()` | `IDLE_IMMEDIATE`, `DETECT_TICK`, `_CHOICE` (`kind`, `begin`, `deadline`, `device`, `value`), `_STRAGGLERS`, `_idle_read(run)`, `_query_end(run)`, `stragglers_collect()` |
| locals of `geraet_waehlen()`: `grenze`, `sofort_bis`, `beginn`, `frist`, `offen`, `werte`, `dauer`, `art`, `sekunden`, `teile`, `gewaehlt`; of `nachzuegler_einsammeln()`: `frist`, `beginn`, `gewaehlt`, `wert`, `ms`, `sekunden`; of `_leerlauf_lesen()`: `aus` | `limit`, `immediate_upto`, `begin`, `deadline`, `pending`, `values`, `duration`, `kind`, `seconds`, `parts`, `chosen`; `deadline`, `begin`, `chosen`, `value`, `ms`, `seconds`; `out` |
| field `wahl` of the hook log lines `abspielen` and `fertig` (values `sofort`, `alle`, `frist`); key `wahl` of `stand` in `abspielen` | `choice` (`immediate`, `all`, `deadline`); `choice` |
| log lines: `Gerätewahl: <g> N s (N ms)`, `<g> keine Antwort (N ms)`, `<g> bis zur Frist ohne Antwort`, `sofort`, `<g> nicht abgewartet`; `Gerätewahl nachgereicht: …`; `Gerätewahl sofort verfehlt: <g> N s, gewählt <g> N s` | `Device choice: <d> N s (N ms)`, `<d> no answer (N ms)`, `<d> no answer until the deadline`, `immediate`, `<d> not waited for`; `Device choice late: …`; `Device choice immediate missed: <d> N s, chosen <d> N s` |
| `kette.py` group `wahl <art>`, value `unbekannt` | `choice <kind>`, `unknown` |
| hook script: `AUSWAHL_KENNZEICHEN`, `FRAGE_GANZ_MAX`, `FRAGE_THEMA` (`Claude fragt zu`); locals of `frage_satz()`: `lesbar`, `thema` | `CHOICE_MARK`, `QUESTION_WHOLE_MAX`, `QUESTION_TOPIC` (`Claude asks about`); `readable`, `topic` |

### Shared names of solo, the interim sentence, the voice per answer and the manners (since v0.51.0)

Names that `claude_speak.py`, `tools/speech_service.py`, `tools/qwen.py`, the tests and the app
share. "Solo" lets only chosen projects speak until a deadline. The "interim sentence"
(`Zwischensatz`) is one short sentence before longer work with tools; its marker, option, field
and subcommand are all `interim`. The "origin" (`Herkunft`) is the project every announcement of a
session carries. A "manner" (`Haltung`) is an additional reference recording of the same voice,
spoken in another manner. "Level match" (`Angleichen`) brings the interim sentence to the level of
the answers. Names that stay inside one file are in the section of that file.

| Stimmwerk | voicemill |
|---|---|
| `/sprechen solo [DAUER]`, `/sprechen solo aus` (`SOLO_WORT`, `SOLO_AUS`) | `/speak solo [DURATION]`, `/speak solo off` (`SOLO_WORD`, `SOLO_OFF`) |
| `claude_sprechen.py projekt-solo NAME [DAUER]`, `projekt-solo-aus NAME \| --alle` | `project-solo NAME [DURATION]`, `project-solo-off NAME \| --all` |
| `sprechen.sh --projekt-solo NAME [FRIST]`, `--projekt-solo-aus NAME`, `--solo-aus` (also `sprechdienst.py`; dest `projekt_solo`, `projekt_solo_aus`, `solo_aus`) | `--project-solo NAME [DEADLINE]`, `--project-solo-off NAME`, `--solo-off` (`project_solo`, `project_solo_off`, `solo_off`) |
| `SOLO_PROJEKTE` (`solo-projekte`), `SOLO_SPERRE` (`solo-projekte.lock`, hook script only), `SOLO_RC` (77), `STILL_SOLO` (`solo`) | `SOLO_PROJECTS` (`solo-projects`), `SOLO_LOCK` (`solo-projects.lock`), `SOLO_RC` (77), `SILENT_SOLO` (`solo`) |
| `HERKUNFT_VARIABLE` (`SPRECHEN_HERKUNFT`); request field `herkunft`; `Auftrag.herkunft` | `ORIGIN_VARIABLE` (`SPEAK_ORIGIN`); `origin`; `Job.origin` |
| hook script: `_solo_pfad()`, `solo_lesen(jetzt, streng)`, `solo_schweigt(name, jetzt)`, `_solo_schreiben(name, dazu, frist, jetzt)`, `solo_dazu(name, frist, jetzt)`, `solo_heraus(name, jetzt)`, `solo_beenden()`, `_namen_text(namen)`, `solo_satz(frist, namen)`, `solo_hinweis(name)`, `solo_schalten(name, dazu, frist)`, `solo_aus_eingabe(prompt, jetzt)` (values `dazu`, `aus`), `solo_befehl(argumente, dazu)` | `_solo_path()`, `solo_read(now, strict)`, `solo_silences(name, now)`, `_solo_write(name, add, deadline, now)`, `solo_add(name, deadline, now)`, `solo_remove(name, now)`, `solo_end()`, `_names_text(names)`, `solo_sentence(deadline, names)`, `solo_notice(name)`, `solo_set(name, add, deadline)`, `solo_from_input(prompt, now)` (`add`, `off`), `solo_command(arguments, add)` |
| `projekte --json`: `solo_bis`; per project `solo`, `still` (values `stumm`, `solo`, null) | `solo_until`; `solo`, `silent` (`muted`, `solo`, null) |
| sentences: `Gesprächsmodus: Solo beendet, alle Projekte sprechen wieder.`, `Gesprächsmodus: Solo für A und B bis …. Andere Projekte schweigen ganz, auch Rückfragen. /sprechen solo aus beendet es.`, ` Solo gilt bis … für …, dieses Projekt bleibt still; /sprechen solo nimmt es dazu.` | `Conversation mode: solo ended, all projects speak again.`, `Conversation mode: solo for A and B until …. Other projects stay silent entirely, including questions. /speak solo off ends it.`, ` Solo applies until … for …, this project stays silent; /speak solo adds it.` |
| marker `<!-- zwischendurch: … -->`, with a voice `<!-- zwischendurch dozent: … -->`; `ZWISCHENMARKE`; section `### Zwischendurch` of `sprechen.md` (`ZWISCHEN_ABSCHNITT`) | `<!-- interim: … -->`, `<!-- interim lecturer: … -->`; `INTERIM_MARKER`; `### Interim` of `speak.md` (`INTERIM_SECTION`) |
| `SPRECHEN_ZWISCHENDURCH` (`ZWISCHEN_AUS`), `SPRECHEN_ZWISCHENSATZ` (`ZWISCHEN_VARIABLE`), `ZWISCHEN_HOECHSTENS` (20 s) | `SPEAK_INTERIM` (`INTERIM_OFF`), `SPEAK_INTERIM_SENTENCE` (`INTERIM_VARIABLE`), `INTERIM_MAX` |
| `sprechen.sh --zwischen MS` (also `sprechdienst.py`); request field, history field, job field of `abspielen` and key of the line `Eingang:` `zwischen`; `Auftrag.zwischen_ms`; parameter `zwischen` | `speak.sh --interim MS`; `interim`; `Job.interim_ms`; `interim` |
| hook script: subcommand and function `zwischendurch` (internal), `zwischensatz_veraltet(auftrag)`, `zwischensatz_moeglich()`, `zwischensatz_anstossen(eingabe)`, `_textblock_mit(transcript, inhalt)`, `zwischensatz(eingabe)`; event `zwischendurch` of the log line `Kette:` ; `melden("veraltet")` | `interim`, `interim_outdated(job)`, `interim_possible()`, `interim_launch(payload)`, `_text_block_with(transcript, content)`, `interim_sentence(payload)`; `interim`; `outdated` |
| marker with a voice `<!-- sprechen dozent: … -->` (groups `stimme`, `inhalt`); `_marke_treffer(antwort, muster)`, `marke_stimme(antwort, muster)`, parameter `muster` of `marke_stelle()`, `marke_finden()`, `marke_als_zitat()`; `wunsch` (parameter of `projekt_stimme()`, `sprechen_lassen()`, local in `main()`); `eigene_stimmen_ordner()` | `<!-- speak lecturer: … -->` (`voice`, `content`); `_marker_match(reply, pattern)`, `marker_voice(reply, pattern)`, `pattern`; `requested`; `own_voices_dir()` |
| `SPRECHEN_STIMMEN='notizen=erzaehler,dozent'` | `SPEAK_VOICES='notes=narrator,lecturer'` |
| `qwen.HALTUNGEN` (`fragend`, `nachdenklich`, `erzaehlend`), `HALTUNGEN_REIHUM` (`aufnahme`, `erzaehlend`, `nachdenklich`), `_referenz(model, wav, ref_text)`, `haltungen_laden(model, stimme)`, `haltungen_waehlen(stuecke, vorhanden)`; files `<name>/fragend.wav`, `nachdenklich.wav`, `erzaehlend.wav` with `.txt`; key `haltungen` of the line `Auftrag:` | `MANNERS` (`asking`, `thoughtful`, `narrating`), `MANNERS_ROTATION` (`recording`, `narrating`, `thoughtful`), `_reference(model, wav, ref_text)`, `load_manners(model, voice)`, `choose_manners(chunks, available)`; `<name>/asking.wav`, `thoughtful.wav`, `narrating.wav`; `manners` |
| service: `_fristen(datei)`, `_fristen_stand`, `_solo_schweigt(name)`, `_solo_befehl(modul, args)`, `Dienst._wird_still(auftrag)` (values `stumm`, `solo`), `_zwischen_verfallen(auftrag)`, `_angleichen(audio, stimme)`, `_stimme_lufs`, `Auftrag.angleichen`, `ANGLEICHEN_ABSTAND`, `ANGLEICHEN_HOECHSTENS`, `_k_bewertung(freq, rate)`, `lautheit(audio, rate)`; key `angleichen_db` of the line `Auftrag:` | `_deadlines(file)`, `_deadlines_state`, `_solo_silences(name)`, `_solo_command(module, args)`, `Service._will_be_silent(job)` (`muted`, `solo`), `_interim_expired(job)`, `_level_match(audio, voice)`, `_voice_lufs`, `Job.level_match`, `LEVEL_MATCH_OFFSET`, `LEVEL_MATCH_MAX`, `_k_weighting(freq, rate)`, `loudness(audio, rate)`; `level_match_db` |
| app: `Kennung.stillSolo`, `soloDatei`; `Zustand.soloBis`, `soloLesen(jetzt:)`, local `neuSolo`; `Symbol.orgelpfeifen(…solo:)`, `soloPfeife`, `soloBlass`; `Menue.projekteSoloBis`, `imSolo(_:)`, `projektSoloUmschalten(_:)`, `soloBeenden()` | `Identity.silentSolo`, `soloFile`; `ServiceState.soloUntil`, `soloRead(now:)`, `newSolo`; `Symbol.organPipes(…solo:)`, `soloPipe`, `soloPale`; `MenuBar.projectsSoloUntil`, `inSolo(_:)`, `projectSoloToggle(_:)`, `soloEnd()` |
| app: `Texte.symbolSolo`, `projekteTitel(stumm:soloBis:)`, `projekteHinweisTipp`, `soloEintrag(_:aus:)`, `projektSolo`, `projektStill(_:)`, `soloBeenden`, `soloTippDazu(_:laeuft:)`, `soloTippAus`, `projektNichtImSolo` | `Texts.symbolSolo`, `projectsTitle(muted:soloUntil:)`, `projectsNoticeTip`, `soloEntry(_:off:)`, `projectSolo`, `projectSilent(_:)`, `soloEnd`, `soloTipAdd(_:running:)`, `soloTipOff`, `projectNotInSolo` |
| visible texts: `Stimmwerk, Solo`, `Projekte (Solo bis 17:30)`, `Solo: Name`, `Solo aus: Name`, `solo`, `still · vor 4 Min.`, `Solo beenden`, `(Solo)` | `voicemill, solo`, `Projects (solo until 17:30)`, `Solo: Name`, `Solo off: Name`, `solo`, `silent · 4 min. ago`, `End solo`, `(solo)` |

### Shared names of the web page (since v0.52.0)

Names that `webpage.sh`, `tools/webpage.py`, `tools/webpage.html` and `tests/test_webpage.py` share.
A "narration" (`Vertonung`) is one job of the page with its text and audio. `Fassung` has two
meanings: the fingerprint of the running server is its "build", the number of a repeated narration
its "take". Names that stay inside one file are in the sections after this one.

| Stimmwerk | voicemill |
|---|---|
| `webseite.sh --einrichten`, `--entfernen`, `--port PORT`, `--ohne-browser`, `-h, --hilfe` | `webpage.sh --setup`, `--remove`, `--port PORT`, `--no-browser`, `-h, --help` |
| routes `/`, `/stand`, `/vertonungen`, `/vertonungen/loeschen`, `/vertonungen/<id>/` with `text`, `ton.mp3?tempo=`, `ende`, `tempo`, `erneut`, `abbrechen`, `loeschen` | `/`, `/state`, `/narrations`, `/narrations/delete`, `/narrations/<id>/` with `text`, `audio.mp3?tempo=`, `end`, `tempo`, `retry`, `abort`, `delete` |
| request fields of `/vertonungen`: `text`, `stimme`, `tempo`, `vorlage`, `uebernehmen` | `text`, `voice`, `tempo`, `template`, `reuse` |
| replies: `kennung`, `text`, `fehler` | `id`, `text`, `error` |
| `/stand`: `stimmen` (`name`, `eigen`, `bereit`), `standard`, `vertonungen`, `laeuft`, `max_zeichen`, `tage`, `ladezeit`, `zeichen_je_tonsekunde`, `zeichen_je_rechensekunde` | `/state`: `voices` (`name`, `own`, `ready`), `default`, `narrations`, `running`, `max_chars`, `days`, `load_time`, `chars_per_audio_second`, `chars_per_compute_second` |
| `laeuft`: `kennung`, `seit`, `geschaetzt`, `fertig`, `gesamt`, `uebernommen` | `running`: `id`, `since`, `estimated`, `done`, `total`, `reused` |
| `auftrag.json` and list entries: `kennung` (list only), `zustand` (`rechnet`, `fertig`, `fehler`, `abgebrochen`), `erstellt`, `stimme`, `tempo`, `anfang`, `zeichen`, `summe`, `fassung`, `gesamt`, `uebernommen`, `dauer`, `rechenzeit`, `grund`, `stelle` | `job.json`: `id`, `state` (`computing`, `done`, `error`, `aborted`), `created`, `voice`, `tempo`, `preview`, `chars`, `digest`, `take`, `total`, `reused`, `duration`, `compute_time`, `reason`, `passage` |
| files of a narration: `text.txt`, `ton.wav`, `ton.teil.wav`, `stuecke/`, `ausgabe.txt`, `auftrag.json`, `mp3-*.mp3`; lock `.sperre` | `text.txt`, `audio.wav`, `audio.part.wav`, `chunks/`, `output.txt`, `job.json`, `mp3-*.mp3`; `.lock` (`ton` is `audio` here, because the files and routes carry a file name a user sees) |
| constants: `SEITE`, `ADRESSE`, `PORT`, `DIENST`, `SERVERNAME` (`Stimmwerk-Webseite`), `MAX_ZEICHEN`, `ZUSTAENDE`, `PROTOKOLL_GRENZE`, `MAX_ANFRAGE`, `AUFBEWAHREN`, `FRIST`, `WARTEN`, `TEMPO_MIN`, `TEMPO_MAX`, `TEMPO_SCHRITT`, `ZEICHEN_JE_TONSEKUNDE`, `ZEICHEN_JE_RECHENSEKUNDE`, `LADEZEIT`, `KENNUNG_RE`, `WEG_RE`, `TEMPO_RE`, `STUECK_RE`, `GESCHEITERT_RE`, `FASSUNG` | `PAGE`, `ADDRESS`, `PORT`, `SERVICE`, `SERVER_NAME` (`voicemill-webpage`), `MAX_CHARS`, `STATES`, `LOG_LIMIT`, `MAX_REQUEST`, `KEEP_DAYS`, `DEADLINE`, `WAIT`, `TEMPO_MIN`, `TEMPO_MAX`, `TEMPO_STEP`, `CHARS_PER_AUDIO_SECOND`, `CHARS_PER_COMPUTE_SECOND`, `LOAD_TIME`, `ID_RE`, `ROUTE_RE`, `TEMPO_RE`, `CHUNK_RE`, `FAILED_RE`, `BUILD` |
| functions: `fassung_berechnen()`, `plan(text)`, `stimme_bereit(stimme)`, `stimmen_liste()`, `tempo_lesen(wert)`, `ffmpeg_argumente(ffmpeg, wav, tempo, mp3)`, `json_schreiben(pfad, inhalt)`, `prozess_beenden(prozess)`, `titel(text)`, `fehlergrund(ausgabe, rc, stuecke, vorhanden)` | `compute_build()`, `plan(text)`, `voice_ready(voice)`, `voice_list()`, `read_tempo(value)`, `ffmpeg_arguments(ffmpeg, wav, tempo, mp3)`, `write_json(path, content)`, `end_process(process)`, `title(text)`, `error_reason(output, rc, chunks, available)` |
| functions: `fehler_protokollieren(fehler)`, `laufend_aufraeumen(vertonungen)`, `vom_backup_ausnehmen(ordner)`, `laufende_fassung(port)`, `port_frei(port)`, `melden(text)`, `ablage()`, `protokoll_pfad()`, `protokoll_kuerzen()`, `port_belegt(port, browser)`, `bedienen(port, browser)` | `record_error(error)`, `clean_up_regularly(narrations)`, `exclude_from_backup(dir)`, `running_build(port)`, `port_free(port)`, `report(text)`, `storage()`, `log_path()`, `trim_log()`, `port_taken(port, browser)`, `serve(port, browser)` |
| functions: `plist_pfad()`, `plist_inhalt(port, ffmpeg)`, `launchctl(*argumente)`, `dienst_ziel()`, `dienst_geladen()`, `dienst_laden()`, `dienst_entladen()`, `nur_macos()`, `einrichten(port)`, `entfernen()`, `port_zahl(wert)` | `plist_path()`, `plist_content(port, ffmpeg)`, `launchctl(*arguments)`, `service_target()`, `service_loaded()`, `service_load()`, `service_unload()`, `macos_only()`, `setup(port)`, `remove()`, `port_number(value)` |
| classes `Fehler` (`status`, `meldung`), `Lauf` (`kennung`, `beginn`, `prozess`, `faden`, `abgebrochen`), `Umrechnung` (`schloss`, `prozess`), `Anfragen`, `Server(port, vertonungen, seite)` | `PageError` (`status`, `message`), `Run` (`id`, `begin`, `process`, `worker`, `aborted`), `Conversion` (`lock`, `process`), `Requests`, `Server(port, narrations, page)` |
| class `Anfragen`: `ausfuehren()`, `pruefen()`, `inhalt()`, `senden()`, `json_senden()`, `fehler_senden()`, `noch_da()`, `lesen()`, `aendern()`, `seite()` | class `Requests`: `execute()`, `check()`, `content()`, `send()`, `send_json()`, `send_page_error()`, `still_there()`, `read()`, `change()`, `page()` |
| class `Vertonungen(ordner, qwen_befehl, modell_befehl, ffmpeg)`: `schloss`, `lauf`, `umrechnungen`, `sperrdatei`; `sperren()`, `vorbereiten()`, `kennungen()`, `lesen()`, `_vollstaendig()`, `laeuft()`, `schreiben()`, `holen()`, `text()`, `liste()`, `alte_loeschen(jetzt)`, `_entfernen()`, `loeschen()`, `alle_loeschen()`, `_belegen()`, `_freigeben()`, `_modell_pruefen()`, `_stimme_pruefen()`, `anlegen(text, stimme, tempo, vorlage, uebernehmen)`, `erneut()`, `_ablagefehler()`, `stuecke_uebernehmen(vorlage, ziel, stuecke, stimme)`, `_starten()`, `_abwarten()`, `abbrechen()`, `beenden()`, `ende_abwarten()`, `fortschritt()`, `_umrechnung()`, `mp3(kennung, tempo, noch_da)`, `tempo_merken()` | class `Narrations(dir, qwen_command, model_command, ffmpeg)`: `lock`, `run`, `conversions`, `lock_file`; `claim()`, `prepare()`, `ids()`, `read()`, `_complete()`, `running()`, `write()`, `get()`, `text()`, `listing()`, `delete_old(now)`, `_remove()`, `delete()`, `delete_all()`, `_occupy()`, `_free()`, `_check_model()`, `_check_voice()`, `create(text, voice, tempo, template, reuse)`, `retry()`, `_storage_error()`, `reuse_chunks(template, target, chunks, voice)`, `_start()`, `_await()`, `abort()`, `shut_down()`, `wait_for_end()`, `progress()`, `_conversion()`, `mp3(job_id, tempo, still_there)`, `remember_tempo()` |
| parameter and local `kennung` of a narration | `job_id` (`id` is a builtin in Python; the JSON key and `Run.id` are `id`) |
| messages the tests check: `zu alt`, `läuft schon`, `keinen brauchbaren Ton`, `Signal 9`, `Code 1`, `Speicherplatz ist voll`, `ffmpeg fehlt`, `nicht ganz löschen`, `beginnt`, `nicht eingerichtet`, `Port N ist belegt`, `nicht lesbar`, `gehören schon einer laufenden Webseite`, prefix `FEHLER` | `too old`, `already running`, `no usable audio`, `signal 9`, `code 1`, `disk is full`, `ffmpeg missing`, `not be deleted completely`, `begins`, `not set up`, `Port N is taken`, `not readable`, `already belong to a running web page`, `ERROR` |

### Shared names of settled questions, vocal sounds and a hanging service or Core Audio (since v0.54.0, v0.55.0, v0.56.0, v0.57.0)

Names that `claude_speak.py`, `tools/speech_service.py`, `tools/standstill.py`, `tools/vocals.py`,
`tools/microphone.py`, `speak.sh`, the tests and the app share. A question is "settled"
(`erledigt`) once the result of its tool call stands in the transcript. A "standstill"
(`Stillstand`) is a service whose call to the audio output does not return; it "recovers" (`sich
erholen`) by handing its waiting jobs over to a "successor" (`Nachfolger`). A "trace"
(`Mitschnitt`) is the file with the stacks of all threads. "Vocal sounds" (`Laute`) are recorded
laughs, sighs and the like of a voice; `sound` already renders `ton`, so the short form is `vocal`.
"Whole" (`ganz`) is the complete sound of a job, `full` stays the word for `/speak full`.

| Stimmwerk | voicemill |
|---|---|
| `sprechen.sh --bis-ergebnis ID --transkript DATEI [--nur-erfolg] [--ergebnis-ab MS]`, `--subagent` (also `sprechdienst.py`, since v0.54.0) | `speak.sh --until-result ID --transcript FILE [--success-only] [--result-from MS]`, `--subagent` |
| request fields `ergebnis_datei`, `ergebnis_id`, `nur_erfolg`, `ergebnis_ab`, `subagent` (since v0.54.0) | `result_file`, `result_id`, `success_only`, `result_from`, `subagent` |
| request field and header key `schluss`; request field `nur_fehler` of `beenden` (since v0.56.0); key `wiederholt` of a job handed over (since v0.55.0) | `final`; `error_only` of `quit`; `repeated` |
| line `Eingang:`: `subagent`, `beobachtet`; line `Auftrag:`: `erledigt`, time `ergebnis_ms`, `laute` (count per sound); end reason `uebergeben` | `Received:`: `subagent`, `watched`; `Job:`: `settled`, `result_ms`, `vocals`; `handed_over` |
| status `stillstand` with `aufruf` (`starten`, `beenden`, `abbrechen`, `neustart`, `auftrag`, only in v0.56.0 `laden`), `seit_s` | `standstill` with `call` (`start`, `stop`, `abort`, `restart`, `job`, `load`), `since_s` |
| status `erholt` with `zeit_ms`, `aufruf`, `mitschnitt` | `recovered` with `time_ms`, `call`, `trace` |
| status and state file `core_audio` with `haengt`, `seit_ms` (since v0.57.0) | `core_audio` with `hung`, `since_ms` |
| `SPRECHDIENST_NACHFOLGER` (set for the successor); `SPRECHEN_GANZER_TON`, `GANZ_VARIABLE` (in the service and the hook script) | `SPEECH_SERVICE_SUCCESSOR`; `SPEAK_WHOLE_SOUND`, `WHOLE_VARIABLE` |
| handover file `sprechdienst.uebergabe` with `auftraege`, `letzte_quelle`, `neustarts`, `erholt`, `zeit` | `speech_service.handover` with `jobs`, `last_source`, `restarts`, `recovered`, `time` |
| module `werkzeuge/stillstand.py`: `AUFRUF_MELDEN`, `AUFRUF_FRIST`, `FORTSCHRITT_FRIST`, `TON_WARTEN`, `PROBE_LANGSAM`, `PROBE_FRIST`, `PROBE_RUHE`, `RUNDE`, `NEUSTART_HOECHSTENS`, `NEUSTART_FENSTER`, `NACHFOLGER`, `NACHFOLGER_WARTEN`, `UEBERGABE_ALTER`, `AUSSTIEG_RC`, `MITSCHNITTE`, `MITSCHNITT_FRIST`, `AUFSICHT_WARTEN`, `TERM_WARTEN`, `KILL_WARTEN`; logger `"sprechdienst"` | `tools/standstill.py`: `CALL_REPORT`, `CALL_DEADLINE`, `PROGRESS_DEADLINE`, `SOUND_WAIT`, `PROBE_SLOW`, `PROBE_DEADLINE`, `PROBE_REST`, `ROUND`, `RESTART_MAX`, `RESTART_WINDOW`, `SUCCESSOR`, `SUCCESSOR_WAIT`, `HANDOVER_AGE`, `EXIT_RC`, `TRACES`, `TRACE_DEADLINE`, `SUPERVISION_WAIT`, `TERM_WAIT`, `KILL_WAIT`; logger `"speech_service"` |
| class `stillstand.CoreAudio(befehl)`: `befehl`, `haengt`, `seit`, `_probe`, `_beginn`, `_naechste`, `_spaete`, `_gescheitert`; `offen()`, `gesund()`, `_urteil(seit)`, `runde(verdacht_seit)`, `_auswerten(rc, dauer, verdacht_seit)`, `_unbekannt(grund)`, `_starten()` | `standstill.CoreAudio(command)`: `command`, `hung`, `since`, `_probe`, `_begin`, `_next`, `_late`, `_failed`; `open()`, `healthy()`, `_verdict(since)`, `round(suspicion_since)`, `_evaluate(rc, duration, suspicion_since)`, `_unknown(reason)`, `_start()` |
| `stillstand.mitschnitt(ordner)` (file `haenger-<Zeit>-<PID>.txt`, line `Stapel aus Python:`), `uebergabe_datei(socket_pfad)`, `uebergeben(socket_pfad, inhalt)`, `uebernehmen(socket_pfad)`, `_befehl(pid)`, `dienst_pid(socket_pfad)`, `sperre_frei(socket_pfad, frist)`, `hart_beenden(socket_pfad)` | `standstill.trace(dir)` (`hang-<time>-<PID>.txt`, `Stacks from Python:`), `handover_file(socket_path)`, `hand_over(socket_path, content)`, `take_over(socket_path)`, `_command(pid)`, `service_pid(socket_path)`, `lock_free(socket_path, deadline)`, `hard_quit(socket_path)` |
| `mikrofon.py --probe [PID]`, `ELTERN_RUNDE`, `antwortet()`, `_mit_eltern_enden(pid)` (since v0.57.0) | `microphone.py --probe [PID]`, `PARENT_ROUND`, `answers()`, `_end_with_parent(pid)` |
| module `werkzeuge/laute.py`: `LAUT`, `ORDNER` (`laute`), `DATEI`, `HOECHSTENS`, `SCHWELLE_DB`, `RAND`, `EINBLENDEN`, `AUSBLENDEN`, `RAHMEN`, `FUELLSATZ`, `FUELLSATZ_DAUER`, `FUELLSATZ_PAUSE`, `FUELLSATZ_SCHWELLE_DB`, `FUELLSATZ_VERSUCHE`, `_ZEICHEN`, `_ABSATZ_ENDE`, `_ABSATZ_ANFANG` | `tools/vocals.py`: `VOCAL`, `DIR` (`vocals`), `FILE`, `MAX_SECONDS`, `THRESHOLD_DB`, `MARGIN`, `FADE_IN`, `FADE_OUT`, `FRAME`, `FILLER`, `FILLER_DURATION`, `FILLER_PAUSE`, `FILLER_THRESHOLD_DB`, `FILLER_ATTEMPTS`, `_MARKS`, `_PARAGRAPH_END`, `_PARAGRAPH_START` |
| `laute.laut_name(wort)`, `ist_laut(eintrag)`, `_fuegen(davor, danach)`, `zerlegen(text, aufnahme)`, `entfernen(text)`, `endet_mit_absatz(text)`, `beginnt_mit_absatz(text)`, `_pegel(audio)`, `beschneiden(audio)`, `_lesen(pfad)`, `aufnahmen(stimme)`, class `Laute` (`_letzte`, `ton(stimme, name)`), `fuellsatz_schneiden(audio)`, `kurz_sprechen(erzeuge, satz)` | `vocals.vocal_name(word)`, `is_vocal(entry)`, `_join(before, after)`, `split(text, recording)`, `remove(text)`, `ends_with_paragraph(text)`, `begins_with_paragraph(text)`, `_level(audio)`, `crop(audio)`, `_read(path)`, `recordings(voice)`, `Vocals` (`_last`, `sound(voice, name)`), `filler_cut(audio)`, `speak_short(generate, sentence)` |
| folder `<stimme>/laute/<laut>_<nr>.wav`, sample sounds `lachen`, `seufzen`, `hm`, `gähnen` | `<voice>/vocals/<sound>_<nr>.wav`, `laugh`, `sigh`, `hm`, `yawn` |
| service: `BEENDEN_STOPP`, `BEENDEN_PLAYER`, `BEENDEN_ANTWORT`, `BEENDEN_REST`, `OHNE_TON_RUNDE`, `FLUSH_FRIST`, `LAUT_PAUSE`, `LAUT_HOECHSTENS`, `LAUT_VORLAUF`, `SCHLUSS`, `ERGEBNIS_TAKT`, `ERGEBNIS_FENSTER` | `QUIT_STOP`, `QUIT_PLAYER`, `QUIT_REPLY`, `QUIT_REST`, `WITHOUT_SOUND_ROUND`, `FLUSH_DEADLINE`, `VOCAL_PAUSE`, `VOCAL_MAX`, `VOCAL_LEAD_IN`, `FINAL` (`b"\x00voicemill-end\x00"`), `RESULT_TICK`, `RESULT_WINDOW` |
| player of `mit_lautstaerke`: `aufrufe`, `letzter_block`, `_ausgeklungen`, `_aufruf(name)`, `_ausklingen()` | `calls`, `last_block`, `_ran_out`, `_call(name)`, `_run_out()` |
| class `ErgebnisLeser(pfad, kennung, ab_ms)`: `lesen()` (values `erfolg`, `fehler`, empty), `_pruefen(zeile)`, `_neu_genug(eintrag)`, `_stelle`, `_rest` | `ResultReader(path, ident, from_ms)`: `read()` (`success`, `error`, empty), `_check(line)`, `_new_enough(entry)`, `_position`, `_rest` |
| `Auftrag.subagent`, `beobachtet`, `erledigt`, `mit_lauten`, `anfrage`; `Warteschlange.hat_lieferung()`, `lieferung(timeout)` | `Job.subagent`, `watched`, `settled`, `with_vocals`, `request`; `JobQueue.has_delivery()`, `delivery(timeout)` |
| `Dienst._abgeloest_subagent`, `laute`, `_portaudio_seit`, `_beaufsichtigt`, `_ton_laden`, `_ton_fertig`, `_ton_klasse`, `_ton_fehler`, `_ton_fehler_zeit`, `ohne_ton`, `core_audio`, `_fortschritt`, `_angenommen`, `_stopp_alle`, `_neustarts`, `erholt`, `aussteigen` | `Service._superseded_subagent`, `vocals`, `_portaudio_since`, `_supervised`, `_sound_load`, `_sound_done`, `_sound_class`, `_sound_error`, `_sound_error_time`, `without_sound`, `core_audio`, `_progress`, `_accepted`, `_stop_all`, `_restarts`, `recovered`, `exit_now` |
| `Dienst.laufen(nachfolger)`, `_einreihen(auftrag)`, `_ergebnis_abwarten(auftrag, leser, nur_erfolg)`, `_erledigen(auftrag)`, `_ton_importieren()`, `_ton_abwarten()`, `_player_bauen()`, `_ohne_ton_aufraeumen()`, `_core_audio_status()`, `_core_audio_verdacht()`, `_stillstand(frist)`, `_aufsicht()` (thread `aufsicht`), `_offene_auftraege()`, `_erholen(befund)`, `_uebernehmen_vom_vorgaenger()`, `_mit_lauten(auftrag, text, weiter)`, `_wartende_aufraeumen(nur_lokale)`; parameter `hoechstens` of `_angleichen()`, `pause`, `kuerzen` of `_streamen()` | `Service.run(successor)`, `_enqueue(job)`, `_result_await(job, reader, success_only)`, `_settle(job)`, `_sound_import()`, `_sound_await()`, `_player_build()`, `_without_sound_clean_up()`, `_core_audio_status()`, `_core_audio_suspicion()`, `_standstill(deadline)`, `_supervise()` (`supervision`), `_open_jobs()`, `_recover(finding)`, `_take_from_predecessor()`, `_with_vocals(job, text, more)`, `_waiting_clean_up(local_only)`; `at_most`; `pause`, `trim` |
| service functions `beenden(pfad)`, `ganz_holen(anfrage)`, `_begrenzt(aufruf, frist)`, `_nach_ladefehler_beenden(pfad)`; `kopfzeile` of `empfangen()`, `nachfolger_leerlauf` of `_dienst_prozess()` | `quit_service(path)`, `whole_fetch(request)`, `_limited(call, deadline)`, `_quit_after_load_error(path)`; `header_line` of `receive()`, `successor_idle` of `_service_process()` |
| messages: `Core Audio antwortet nicht, hier klingt nichts`; `Core Audio antwortet seit %d s nicht, hier klingt nichts; Lieferungen an andere Geräte laufen weiter. Neu starten: sudo killall coreaudiod`; `Core Audio antwortet wieder nach %d s`; `Tonausgabe nicht ladbar: …`; `Der Dienst hat keinen Ladefehler` | `Core Audio does not respond, nothing plays here`; `Core Audio has not responded for %d s, nothing plays here; deliveries to other devices go on. Restart it with: sudo killall coreaudiod`; `Core Audio responds again after %d s`; `Audio output not loadable: …`; `The service has no load error` |
| hook script: `ERGEBNIS_BEOBACHTEN`, `AUFRUF_KENNUNG`, `AUFRUF_HOECHSTENS`, `AUFRUF_NACHWARTEN`, `LAUTER_BEREICH`, `EINRICHTEN_SPERRE` (`einrichten.lock`), `EINSTELLEN_SPERRE` (`einstellen.lock`), `SPERRE_WARTEN`, `PLAN_VERALTET`, `_KLAMMERWORT`; state subdirectory `freigaben/` | `WATCH_RESULT`, `CALL_ID`, `CALL_AT_MOST`, `CALL_WAIT_ON`, `LOUDER_RANGE`, `SETUP_LOCK` (`setup.lock`), `SET_LOCK` (`set.lock`), `LOCK_WAIT`, `PLAN_OUTDATED`, `_BRACKET_WORD`; `approvals/` |
| hook script: `_fehler_melden(meldung)`, parameter `melden` of `aufrufen()`, `leerlauf_gueltig(wert)`, `leerlauf_grenze()`, `_sperren(datei, hoechstens)`, `_allein(name)`, `ergebnis_optionen(ergebnis)`, `ergebnis_der_frage(eingabe)`, `ergebnis_der_freigabe(eingabe, start_ms, frist)`, `freigabe_transkript(eingabe)`, `_eintrag_ms(eintrag)`, `aufrufe_der_freigabe(datei, eingabe, start_ms)`, `_code_zur_pruefung(code)`, `_zur_pruefung(text, codes)`, inner `aufnehmen()`, `gescheitert()`, `unveraendert()`, `lauter_gueltig(wert)`, `_core_audio_zeile(status)`, `SettingsGeaendert`, parameter `vorher` of `_ersetzen()`, `_einrichten(befehl, args)` | `_error_report(message)`, `report` of `invoke()`, `idle_valid(value)`, `idle_limit()`, `_lock(file, at_most)`, `_alone(name)`, `result_options(result)`, `result_of_question(payload)`, `result_of_approval(payload, start_ms, deadline)`, `approval_transcript(payload)`, `_entry_ms(entry)`, `calls_of_approval(file, payload, start_ms)`, `_code_to_check(code)`, `_to_check(text, codes)`, `take_in()`, `failed()`, `unchanged()`, `louder_valid(value)`, `_core_audio_line(status)`, `SettingsChanged`, `before` of `_replace()`, `_setup(command, args)` |
| parameters `ergebnis`, `subagent` of `sprechen_lassen()`, `vertonen()`, `wiedergabe_starten()`; keys of `ergebnis`: `id`, `datei`, `nur_erfolg`, `ab`; job keys `ergebnis`, `subagent` of `abspielen` | `result`, `subagent` of `speak_out()`, `render()`, `playback_start()`; `id`, `file`, `success_only`, `from`; `result`, `subagent` of `play` |
| field `aufruf` of the hook log line (`gefunden`, `keiner`, `mehrere`, `marke`); parameters `aufruf`, `gefunden` of `kette_melden()` | `call` (`found`, `none`, `several`, `marker`); `call`, `found` of `chain_report()` |
| `playback.log` line `Antwort ohne Ton, <Grund>`; `check` areas `Lauter`, `Leerlauf` (since v0.56.0) | `Reply without sound, <reason>`; `Louder`, `Idle` |
| `/stimmwerk-debug`, `integrationen/claude-code/stimmwerk-debug.md`; README sections `## Laute: Lachen, Seufzen, Hm` (`#laute-lachen-seufzen-hm`) | `/voicemill-debug`, `integrations/claude-code/voicemill-debug.md`; `## Vocal sounds: laughing, sighing, hm` (`#vocal-sounds-laughing-sighing-hm`) |
| `einrichten.sh`: `VENV_ALT` (`.venv.alt`), `.venv.weg`, `aufraeumen()`, `platz_machen()`, `uebernehmen()`; message `Die bisherige Umgebung bleibt in Kraft.` | `setup.sh`: `VENV_OLD` (`.venv.old`), `.venv.gone`, `clean_up()`, `make_room()`, `take_over()`; `The previous environment stays in force.` |
| `vorlesen.sh`: `TEIL` (`<name>.teil-<pid>.mp3`), `ziel_kennung()`, `ziele_pruefen()`; message `… und … ergäben beide ….mp3; einzeln mit -o aufrufen` | `narrate.sh`: `PART` (`<name>.part-<pid>.mp3`), `target_ident()`, `targets_check()`; `… and … would both give ….mp3; call them one by one with -o` |

### Shared names of the end of the service, the ID supplied later and finishing answers (since v0.58.0, v0.59.0)

Names that `claude_speak.py`, `tools/speech_service.py`, `tools/standstill.py`, `speak.sh`, the app
and the tests share. An answer "finishes" (`ausreden`) if a question of another session waits until
it is over. The hook "supplies" (`nachreichen`) the ID of a call that was not in the transcript yet.
A service is "detached" (`abgelöst`) from the session that started it; `supersede` stays the word
for the jobs (`--abloesen`).

| Stimmwerk | voicemill |
|---|---|
| `sprechen.sh --kennung-aus DATEI` (also `sprechdienst.py`, since v0.58.0); request field `kennung_datei` | `speak.sh --id-from FILE`; `id_file` |
| `claude_sprechen.py ausreden [an\|aus] [--json]` (since v0.59.0), JSON key and status field `ausreden`; `check` area `Ausreden` | `let-finish [on\|off] [--json]`, `let_finish`; `Let finish` |
| `AUSREDEN_AUS` (service and hook script); service `_ausreden()`; hook script `ausreden_an()`, `ausreden_befehl(argumente)`, `_ausreden_pruefen(ziel, status)`, locals `spielt_hier`, `laeuft` | `LET_FINISH_OFF`; `_let_finish()`; `let_finish_on()`, `let_finish_command(arguments)`, `_let_finish_check(target, status)`, `plays_here`, `running` |
| app: `Kennung.symbolAusreden`, `ausredenAusDatei`; `Zustand.ausredenAn()`; `Menue.ausredenEintrag`, `ausredenSchalten()`; `Texte.ausreden`, `ausredenHilfe`, `ausredenKernZuAlt` | `Identity.symbolLetFinish`, `letFinishOffFile`; `ServiceState.letFinishOn()`; `MenuBar.letFinishEntry`, `letFinishToggle()`; `Texts.letFinish`, `letFinishHelp`, `letFinishCoreTooOld` |
| service: `KENNUNG_MUSTER`, `_kennung_lesen(pfad)`, parameter `kennung_datei` of `_ergebnis_abwarten()` | `ID_PATTERN`, `_id_read(path)`, `id_file` |
| service: `ABLOESER_PY`, `ABLOESER_WARTEN`, `SITZUNG_VARIABLE`; local `abloeser` | `DETACHER_PY`, `DETACHER_WAIT`, `SESSION_VARIABLE`; `detacher` |
| service: `Dienst.ende_grund`, `_dienst_beenden(grund)`, `_dienstende_melden(grund)`; local `wer` | `Service.end_reason`, `_service_end(reason)`, `_service_end_report(reason)`; `who` |
| log line `Dienst … endet: …` with `SIGTERM`, `Leerlauf, N s ohne Auftrag`, `Kern von … auf … ersetzt, der nächste Auftrag startet den neuen`, `Fehler, …`, `ohne Angabe`, `beenden, von …`, `beenden nach Ladefehler, von …`, `Stillstand (…)`; `Dienst … endet nicht auf beenden, SIGTERM und notfalls SIGKILL, von …` | `Service … ends: …` with `SIGTERM`, `idle, N s without a job`, `core replaced from … to …, the next job starts the new one`, `error, …`, `not stated`, `quit, from …`, `quit after load error, from …`, `standstill (…)`; `Service … does not end on quit, SIGTERM and if need be SIGKILL, from …` |
| service messages `Start nach %g s nicht fertig`, `Start scheiterte mit Exit %d, siehe …`, `Hartes Ende nicht protokolliert: %s` | `Start not done after %g s`, `Start failed with exit %d, see …`, `Hard end not logged: %s` |
| `stillstand.py`: `ABSENDER_FRIST`, `ABSENDER_TIEFE`, `gegenstelle_pid(conn)`, `_prozess(pid, frist)`, `absender(pid)` (value `unbekannt`); locals `felder`, `eltern`, `namen`, `prozess` | `standstill.py`: `SENDER_DEADLINE`, `SENDER_DEPTH`, `peer_pid(conn)`, `_process(pid, deadline)`, `sender(pid)` (`unknown`); `fields`, `parent`, `names`, `process` |
| hook script: `FREIGABE_WARTEN`, `AUFRUF_NACH_START`, `AUFRUF_SPAETER`; `ergebnis_spaeter(eingabe, start_ms)`, `kennung_nachreichen(eingabe, start_ms, ziel)`; parameter `warten` of `transkript_abwarten()`; key `spaeter` of `ergebnis`; locals `gelesen`, `groesse`, `woher`, `modus` (`kette_melden`) | `APPROVAL_WAIT`, `CALL_AFTER_START`, `CALL_LATER`; `result_later(payload, start_ms)`, `id_supply(payload, start_ms, target)`; `wait` of `transcript_await()`; `later`; `seen`, `size`, `origin`, `permission` |
| line `Kette:` of the hook: `aufruf` `spaeter`, part `nachgereicht`, moment `kennung_ms`; field `permission_mode` | `Chain:`: `call` `later`, part `supplied`, `id_ms`; `permission_mode` |
| `kette.py`: groups `gestreamt`, `am stück` of `luecken`; local `gruppe` | `chain.py`: `streamed`, `whole` of `gaps`; `group` |

### Shared names of the pause by hand, the missed answers, headphones only and the foreign voice (since v0.61.0, v0.62.0)

Names that `claude_speak.py`, `tools/speech_service.py`, `tools/headphones.py`, `tools/duck.py`,
`speak.sh`, the app and the tests share. An answer is "missed" (`verpasst`) if it stayed silent
although the user wanted to hear it; `missed` is also the command that plays them (`nachhören`),
because `catch up` already stands for `nachholen` in `tools/duck.py`. The pause "by hand" (`von
Hand`) stands next to the one for a busy microphone. A sentence sounds "foreign" (`fremd`) if
another speaker than the voice seems to speak it.

| Stimmwerk | voicemill |
|---|---|
| `claude_sprechen.py taste-pause` | `key-pause` |
| `claude_sprechen.py nachhoeren [--json]`, internal `nachhoeren --lauf NS`; `/sprechen nachhören` (`NACHHOEREN_WORTE` `nachhören`, `nachhoeren`) | `missed [--json]`, `missed --run NS`; `/speak missed` (`MISSED_WORDS` `missed`) |
| `claude_sprechen.py kopfhoerer [an\|aus\|geraet-an\|geraet-aus] [--json]` | `headphones [on\|off\|device-on\|device-off] [--json]` |
| `sprechen.sh --pause`, `--weiter`, `--pause-umschalten`, `--verlauf-kennung ID` (also `sprechdienst.py`) | `speak.sh --pause`, `--resume`, `--pause-toggle`, `--history-id ID` |
| `kopfhoerer.py [ORDNER]`, `--wache UID INDEX` | `headphones.py [FOLDER]`, `--watch UID INDEX` |
| `kopfhoerer.py` output: `name`, `uid`, `hoerer`, `index` | `name`, `uid`, `headphones`, `index` |
| `kopfhoerer --json`: `kopfhoerer`, `geraet`, `da`, `bestaetigt` | `headphones --json`: `headphones`, `device`, `present`, `confirmed` |
| `nachhoeren --json`: `ok`, `ausgelassen`, `laeuft`, `eintraege` (`kennung`, `wann`, `projekt`, `anfang`, `still`), `fehler` | `missed --json`: `ok`, `skipped`, `running`, `entries` (`id`, `when`, `project`, `preview`, `silent`; same keys as `history --json`), `error` |
| protocol: `{"cmd": "pause", "aktion": "an" \| "aus" \| "um"}`; reply `pause`, `grund` (`leer`, `fremd`, `schon`) | `{"cmd": "pause", "action": "on" \| "off" \| "toggle"}`; `pause`, `reason` (`empty`, `foreign`, `already`) |
| request field `verlauf_kennung`; job result `still` | `history_id`; `silent` |
| status `pause`: `seit_ms`, `bis_ms`, `warten`, `rueckfragen`; status `kopfhoerer`: `an`, `da`, `geraet` | `pause`: `since_ms`, `until_ms`, `waiting`, `questions`; `headphones`: `on`, `present`, `device` |
| state file `pause` (`seit_ms`, `bis_ms`), `kopfhoerer_fehlt` | `pause` (`since_ms`, `until_ms`), `headphones_missing` |
| handover file key `hand_rest_s` | `hand_rest_s` |
| end line `Auftrag:` keys `stimme`, `stimme_fremd` | `Job:` `voice`, `voice_foreign` |
| line on stdout of `abspielen` with `warten`: `ausgang` (`gespielt`, `still`, `projekt`, `abgebrochen`); job key `warten`; local `ende` | `outcome` (`played`, `silent`, `project`, `aborted`); `wait`; `ending` |
| files `nur-kopfhoerer`, `kopfhoerer-geraete`, `nachhoeren.lock`, `nachhoeren.stopp` next to `player.lock` | `headphones-only`, `headphones-devices`, `missed.lock`, `missed.stop` |
| `NUR_KOPFHOERER`, `KOPFHOERER_GERAETE`, `KOPFHOERER_FRIST`, `KOPFHOERER_PY`, `KOPFHOERER_RC` (`78`), `FERN_NUR_KOPFHOERER`; variable `STIMMWERK_GERAET` | `HEADPHONES_ONLY`, `HEADPHONES_DEVICES`, `HEADPHONES_DEADLINE`, `HEADPHONES_PY`, `HEADPHONES_RC` (`78`), `REMOTE_HEADPHONES_ONLY`; `VOICEMILL_DEVICE` |
| history value `still` / constants `STILL_PAUSE` (`pause`), `STILL_KOPFHOERER` (`kopfhoerer`), `STILL_VERPASST`; service also `STILL_STUMM` (`stumm`) | `SILENT_PAUSE` (`pause`), `SILENT_HEADPHONES` (`headphones`), `SILENT_MISSED`; `SILENT_MUTE` (`muted`) |
| `PAUSE_RC` (`79`), `PAUSE_FELDER`, `IN_DER_PAUSE` | `PAUSE_RC` (`79`), `PAUSE_FIELDS`, `IN_THE_PAUSE` |
| source `NACHHOEREN_QUELLE` (`nachhoeren`) | `MISSED_SOURCE` (`missed`) |
| service: `HAND` (`hand`), `HAND_HOECHSTENS`, `LIEFER_GRUND`, `LIEFER_JE_ZEICHEN`, `LIEFER_VORSPRUNG`, `_lieferfrist(text)` | `HAND` (`hand`), `HAND_MAX`, `DELIVERY_BASE`, `DELIVERY_PER_CHAR`, `DELIVERY_HEAD_START`, `_delivery_deadline(text)` |
| service: `STIMME_FREMD`, `STIMME_FRAGLICH`, `STIMME_EIGEN`, `STIMME_VERSUCHE`; `qwen.stimmen_mitte(model)` | `VOICE_FOREIGN`, `VOICE_DOUBTFUL`, `VOICE_OWN`, `VOICE_ATTEMPTS`; `qwen.voices_mean(model)` |
| `kopfhoerer.py`: `GERAETE`, `WACHE_RUNDE`, `WACHE_INDEX`, `HOERER`, `_AUSGANG`, `_QUELLE_HOERER`, `_QUELLE_LAUTSPRECHER` | `headphones.py`: `DEVICES`, `WATCH_ROUND`, `WATCH_INDEX`, `HEADPHONES`, `_OUTPUT`, `_SOURCE_HEADPHONES`, `_SOURCE_SPEAKER` |
| class `Geraet` (`id`, `uid`, `name`, `platz`, `hoerer`) | `Device` (`id`, `uid`, `name`, `place`, `headphones`) |
| `ist_hoerer(anschluesse, quellen, uid, bestaetigt)`, `bestaetigte(ordner)`, `ausgabe(wunsch, bestaetigt)`, `platz_von(uid)`, `_wache(uid, platz)` | `is_headphones(terminals, sources, uid, confirmed)`, `confirmed_devices(folder)`, `output(wish, confirmed)`, `place_of(uid)`, `_watch(uid, place)` |
| `check` area `Kopfhörer`; service line `, von Hand angehalten (taste-pause spricht weiter)` | `Headphones`; `, paused by hand (key-pause speaks on)` |
| app: titles `Pause`, `Weiter`, `Verpasstes nachhören (N)`, `Nichts verpasst`, `Nachhören läuft`, `Nur mit Kopfhörer sprechen`, `… ist ein Kopfhörer`; status lines `Angehalten, 4 warten, 1 Rückfrage`, `Kein Kopfhörer, Antworten hier bleiben still` | `Pause`, `Resume`, `Play missed answers (N)`, `Nothing missed`, `Playing several answers` (also for a run from a point in the history), `Speak only with headphones`, `… is a pair of headphones`; `Paused, 4 waiting, 1 question`, `No headphones, answers here stay silent` |
| README sections `## Pause von Hand` (`#pause-von-hand`), `## Nur mit Kopfhörer` (`#nur-mit-kopfhörer`), paragraph `**Verpasstes nachhören.**` | `## Pause by hand` (`#pause-by-hand`), `## Only with headphones` (`#only-with-headphones`), `**Playing missed answers.**` |

### Shared names of the setup in its own file and playing from a point in the history (since v0.62.1, v0.63.0)

Names that `claude_speak.py`, `hook_setup.py`, `tools/speech_service.py`, `app/build.sh`, the app
and the tests share. `--ab` ("from") becomes `--since`, because `from` is a keyword in Python and
`args.from` would not parse. What moved from `claude_sprechen.py` to `hook_einrichtung.py` keeps
its names; they stand below under `claude_speak.py`.

| Stimmwerk | voicemill |
|---|---|
| `hook_einrichtung.py` (module `hook_einrichtung`) | `hook_setup.py` (module `hook_setup`) |
| `claude_sprechen.py nachhoeren --ab N \| --ab-kennung ID`; internal `nachhoeren --lauf NS ZEIT KENNUNG ZEIT KENNUNG` | `missed --since N \| --since-id ID`; `missed --run NS TIME ID TIME ID` |
| message `hook_einrichtung.py neben claude_sprechen.py fehlt oder passt nicht dazu: …` | `hook_setup.py next to claude_speak.py is missing or does not match it: …` |
| lines in `wiedergabe.log`: `Nachhören`, `Abspielen ab einer Stelle` with `fertig, N Antwort(en) gespielt`, `endet nach N Antwort(en): …`, `gestoppt nach N Antwort(en)` | `Missed answers`, `Playing from a point`: `done, N answer(s) played`, `ended after N answer(s): …`, `stopped after N answer(s)` |
| spoken: `Eine Antwort aus dem Verlauf.`, `{} Antworten aus dem Verlauf.` (`VERLAUF_AB_EINE`, `VERLAUF_AB_MEHRERE`) | `One answer from the history.`, `{} answers from the history.` (`HISTORY_SINCE_ONE`, `HISTORY_SINCE_SEVERAL`) |
| `fremden_auftrag_merken(…, zwischen)` | `note_foreign_job(…, interim)` |
| app: `Alles abspielen ab …` | `Play everything from …` |
| README paragraph `**Alles ab einer Stelle.**`; part `Einrichtung` | `**Everything from a point.**`; `Setup` |

### Shared names of the keyboard shortcuts and the actions for Shortcuts (since v0.64.0, v0.65.0)

Names that `claude_speak.py`, `tools/speech_service.py`, `app/build.sh`, `app/check_bundle.py`, the
app and the tests share. German has two words where English has one: a `Tastenkürzel` is a `hotkey`
in the code and a "keyboard shortcut" in visible texts and in the documentation, a `Kurzbefehl` (of
the Shortcuts app) stays `shortcut`.

**Fixed for good:** created shortcuts of a user depend on the identifiers of the actions, the names
of their parameters and the raw values of the choices. After the first release of voicemill with
them (the one that ports v0.65.0) nothing in the first four rows is renamed or removed any more, only
added. The titles, descriptions and texts may change.

| Stimmwerk | voicemill |
|---|---|
| actions `TextSprechen` (`text`, `warten`), `SprechenStoppen`, `LautstaerkeSetzen` (`prozent`) | `SpeakText` (`text`, `wait`), `StopSpeaking`, `SetVolume` (`percent`) |
| action `PauseSchalten` (`wahl`), choice `PauseWahl` (`pause`, `weiter`, `umschalten`) | `SetPause` (`choice`), `PauseChoice` (`pause`, `resume`, `toggle`) |
| action `StummSchalten` (`wahl`, `dauer`), choice `StummWahl` (`stumm`, `laut`) | `SetMute` (`choice`, `duration`), `MuteChoice` (`mute`, `unmute`) |
| `persistentIdentifier` of each action: the name of its type | the name of its type, as upstream |
| titles `Mit Stimmwerk sprechen`, `Stimmwerk stoppen`, `Stimmwerk pausieren`, `Stimmwerk stumm schalten`, `Stimmwerk-Lautstärke festlegen`; parameters `Warten bis zum Ende`, `Schalten auf`, `Dauer`, `Prozent` | `Speak with voicemill`, `Stop voicemill`, `Pause voicemill`, `Mute voicemill`, `Set voicemill volume`; `Wait until finished`, `Action`, `Duration`, `Percent` |
| `claude_sprechen.py taste-laut` (`taste_laut()`) | `key-unmute` (`key_unmute()`) |
| `sprechen.sh --pause`, `--weiter`, `--pause-umschalten` with `--json`: `pause`, `grund` (`leer`, `fremd`, `schon`), `fehler` | `--pause`, `--resume`, `--pause-toggle` with `--json`: `pause`, `reason` (`empty`, `foreign`, `already`), `error` |
| source `kurzbefehl-UUID` | `shortcut-UUID` |
| `Aktionen.swift`, `AktionenAblauf.swift`, `Tastenkuerzel.swift`, `TastenkuerzelFenster.swift` | `Actions.swift`, `ActionsRun.swift`, `Hotkeys.swift`, `HotkeysWindow.swift` |
| `app/aktionen_protokolle.json` | `app/actions_protocols.json` |
| `tests/test_aktionen_app.py`, `tests/aktionen_pruefung.swift`, `tests/test_tastenkuerzel_app.py`, `tests/tastenkuerzel_pruefung.swift`, `tests/test_bundle_pruefen.py` | `tests/test_actions_app.py`, `tests/actions_check.swift`, `tests/test_hotkeys_app.py`, `tests/hotkeys_check.swift`, `tests/test_check_bundle.py` |
| `Kennung.stummMinutenGrenzen` (read by `test_claude_code.py`) | `Identity.muteMinuteLimits` |
| UserDefaults `tastenkuerzelAn`, `tastenkuerzelBelegung` with the commands `stopp`, `pause`, `nochmal`, `stumm`; signature `STWK` | `hotkeysOn`, `hotkeysAssignment` with `stop`, `pause`, `replay`, `mute`; `VCML` |
| visible: `Tastenkürzel …`, `Tastenkürzel … (1 ohne Wirkung)`, `Pause und Weiter` | `Keyboard shortcuts …`, `Keyboard shortcuts … (1 without effect)`, `Pause and resume` |
| README sections `## Aktionen für Kurzbefehle` (`#aktionen-für-kurzbefehle`); paragraphs `**Tastenkürzel:**`, `**Kurzbefehle:**` | `## Actions for Shortcuts` (`#actions-for-shortcuts`); `**Keyboard shortcuts:**`, `**Shortcuts:**` |

### Shared names of the selected text, the serious tone and the rejected commands (since v0.66.0, v0.66.1, v0.67.0)

Names that `claude_speak.py`, `hook_setup.py`, the tools, `app/build.sh`, `app/check_bundle.py`, the
app and the tests share. `markierter Text` is "selected text"; `vorlesen` in the sense of this service
is "read aloud" in visible texts and `readSelection` in the code, because `readaloud` already names the
read-aloud text (`Hörfassung`).

| Stimmwerk | voicemill |
|---|---|
| `sprechen.sh --markiert`, `--stopp --markiert` | `speak.sh --selected`, `--stop --selected` |
| socket field `markiert` of a job and of `stopp`; values of the answer `angenommen`, `beendet`, `nichts`; field `laedt` | `selected`; `accepted`, `ended`, `none`; `loading` |
| stdout `angenommen`, `angenommen, Modell lädt`, `beendet`, `nichts` | `accepted`, `accepted, model loading`, `ended`, `none` |
| sources `markiert-UUID`, `markiert-stopp` (`MARKIERT_QUELLE`) | `selected-UUID`, `selected-stop` (`SELECTED_SOURCE`) |
| `MARKIERT` (`markiert`), `MARKIERT_HOECHSTENS`, `MARKIERT_VORN`, `MARKIERT_REST` | `SELECTED` (`selected`), `SELECTED_MAX`, `SELECTED_FIRST`, `SELECTED_REST` |
| `pdf_zu_text.markierten_text_aufbereiten(text)` | `pdf_to_text.prepare_selected_text(text)` |
| `qwen.ohne_wortlaut(an)`, `qwen.zitat(text, zeichen)`; `(N Zeichen)` | `qwen.without_wording(on)`, `qwen.quote(text, chars)`; `(N characters)` |
| `[ernst]`, `qwen.ERNST` (`ernst`), files `<name>/ernst.wav`, `ernst.txt`, `Auftrag.ernst`, `laute.tonfall_teilen(text)`; `Tonfall` | `[serious]`, `qwen.SERIOUS` (`serious`), `<name>/serious.wav`, `serious.txt`, `Job.serious`, `vocals.split_tone(text)`; `tone` |
| `ABLEHNUNG_VORLAUF` (service and hook script, a test keeps both equal); outcome `abgelehnt`; line `Freigabe nicht angesagt: Befehl schon abgelehnt (…)` | `REJECTION_LEAD`; `rejected`; `Approval not announced: command already rejected (…)` |
| `SPRECHEN_NAMEN`, `namen_paare(wert)`, `projekt_ordner(eingabe)`; check area `Name`, `… ist kein Paar Ordner=Name` | `SPEAK_NAMES`, `name_pairs(value)`, `project_folder(payload)`; `Name`, `… is not a folder=name pair` |
| `hooks_kern: null` with an unreadable `settings.json` | `hooks_core: null` |
| `taste-stumm` with selected text: `Vorlesen beendet, der Gesprächsmodus bleibt stumm.` | `key-mute`: `Reading ended, conversation mode stays muted.` |
| Info.plist `NSMessage` `vorlesen`, `Mit @NAME@ vorlesen` | `readSelection`, `Read aloud with @NAME@` |
| `Beenden.swift` (`Beenden`), `Dialog.swift` (`Dialog.oeffnen`), `Vorlesen.swift` (`Vorleser`, `FokusRueckgabe`, `VorlesenHinweis`) | `Quitting.swift` (`Quitting`), `Dialog.swift` (`Dialog.open`), `ReadSelection.swift` (`SelectionReader`, `FocusReturn`, `SelectionNotice`) |
| `HookStand` (`bekannt`, `unbekannt`) | `HookState` (`known`, `unknown`) |
| `tests/test_app_fehler.py`, `app_fehler_pruefung.swift`, `daempfer_pruefung.swift` | `tests/test_app_errors.py`, `app_errors_check.swift`, `ducker_check.swift` |
| README: `**Markierten Text vorlesen:**`, `**Markierter Text:**`; `app/README.md` `## Markierten Text vorlesen` (`#markierten-text-vorlesen`); integration README `## Ernster Tonfall` (`#ernster-tonfall`) | `**Reading selected text aloud:**`, `**Selected text:**`; `## Reading selected text aloud` (`#reading-selected-text-aloud`); `## Serious tone` (`#serious-tone`) |

### `webpage.sh` and `tools/webpage.py` (`webseite.sh`, `werkzeuge/webseite.py`, since v0.52.0)

| Stimmwerk | voicemill |
|---|---|
| shell `modus`, `fehler()`, `hilfe()`, `ORDNER` | `mode`, `error()`, `usage()`, `DIR` |
| parameters `stimme`, `wert`, `pfad`, `inhalt`, `prozess`, `ausgabe`, `stuecke`, `vorhanden`, `ordner`, `argumente`, `meldung`, `auftrag`, `jetzt`, `vorlage`, `uebernehmen`, `ziel`, `lauf`, `art`, `kopf`, `weg`, `seite` | `voice`, `value`, `path`, `content`, `process`, `output`, `chunks`, `available`, `dir`, `arguments`, `message`, `job`, `now`, `template`, `reuse`, `target`, `run`, `kind`, `header`, `route`, `page` |
| locals `summe`, `datei`, `absatz`, `zeile`, `treffer`, `zeilen`, `fertig`, `danach`, `stelle` (of an error; of a traceback), `ort`, `verbindung`, `adresse`, `protokoll`, `pfade`, `umgebung`, `ende`, `lief`, `ergebnis`, `teile`, `nummer`, `texte`, `zahlen`, `gefunden`, `grenze` | `digest`, `file`, `paragraph`, `line`, `hit`, `lines`, `done`, `after`, `passage`, `frame`, `place`, `connection`, `address`, `log_file`, `paths`, `environment`, `end`, `ran`, `result`, `parts`, `number`, `texts`, `numbers`, `found`, `limit` |
| locals `gescheitert`, `feld`, `befehl`, `erben`, `dauer`, `teil`, `anteil`, `eigene`, `herkunft`, `laengen`, `roh`, `stand`, `grund`, `klang`, `zahl`, `gesamt`, `uebernommen`, `alter`, `quellen`, `griff`, `lesbar`, `stueck`, `quelle`, `neu`, `sekunden` | `failed`, `field`, `command`, `inherit`, `duration`, `part`, `share`, `own`, `origin`, `lengths`, `raw`, `state`, `reason`, `key`, `count`, `total`, `reused`, `age`, `sources`, `handle`, `readable`, `chunk`, `source`, `new`, `seconds` |

### `tools/webpage.html` (`werkzeuge/webseite.html`, since v0.52.0)

| Stimmwerk | voicemill |
|---|---|
| state of the script: `stand`, `geladen`, `mp3` (`kennung`, `tempo`, `adresse`), `eigener`, `sicher`, `startet`, `position` (`original`, `spielt`), `anfrage`, `entprellen`, `listenbild`, `alleZeigen`, `naechster`, `getrennt`, `abfrage`; `KURZ`, `LEER`, `OHNE_SERVER` | `state`, `loaded`, `mp3` (`id`, `tempo`, `address`), `ownJob`, `safe`, `starting`, `position` (`original`, `playing`), `request`, `debounce`, `listImage`, `showAll`, `next`, `disconnected`, `query`; `SHORT`, `EMPTY`, `NO_SERVER` |
| functions: `zahl`, `tempoText`, `uhr`, `ungefaehr`, `merken`, `gemerkt`, `zeigen`, `rufen` (`vomServer`), `satz`, `absaetze`, `hartUmbrochen`, `textPruefen`, `zeilenVerbinden`, `textErsetzen`, `dateiLesen`, `stimmenZeigen`, `stimmeWaehlen`, `holen`, `endeAbwarten`, `fehlerText`, `fortschrittZeigen`, `ungefaehrGenau` | `formatNumber`, `tempoText`, `clock`, `roughly`, `remember`, `remembered`, `show`, `call` (`fromServer`), `sentence`, `paragraphs`, `hardWrapped`, `checkText`, `joinLines`, `replaceText`, `readFile`, `showVoices`, `chooseVoice`, `get`, `waitForEnd`, `errorText`, `showProgress`, `roughlyExact` |
| functions: `signalspieler`, `signaltoene`, `signalton(hoehen)`, `signal(art)` (`stille`, `fertig`, `gescheitert`), `vertonen`, `tun(weg, danach)`, `knopf(text, tat, beschreibung)`, `listeZeigen`, `eintrag`, `textUebernehmen`, `laden`, `entladen`, `tempoZeigen`, `umrechnen`, `speichern`, `mitDatei` | `signalPlayer`, `signalTones`, `signalTone(pitches)`, `signal(kind)` (`silence`, `done`, `failed`), `narrate`, `act(route, after)`, `button(text, action, description)`, `showList`, `entry`, `useText`, `load`, `unload`, `showTempo`, `convert`, `save`, `withFile` |
| IDs: `verbindung`, `ansage`, `eingabe`, `text`, `datei-knopf`, `datei`, `umfang`, `umbrueche`, `verbinden`, `datei-hinweis`, `stimme`, `uebernehmen-zeile`, `uebernehmen`, `signal`, `vertonen`, `abbrechen`, `fortschritt`, `balken`, `fortschritt-text`, `meldung` | `connection`, `announcement`, `input`, `text`, `file-button`, `file`, `size`, `line-breaks`, `join`, `file-notice`, `voice`, `reuse-line`, `reuse`, `signal`, `narrate`, `abort`, `progress`, `bar`, `progress-text`, `message` |
| IDs: `titel`, `einzelheiten`, `player`, `tempo`, `tempo-wert`, `speichern`, `tempo-stand`, `ton-meldung`, `liste-titel`, `alle-loeschen`, `frist`, `liste`, `alle-zeigen` | `title`, `details`, `player`, `tempo`, `tempo-value`, `save`, `tempo-state`, `audio-message`, `list-title`, `delete-all`, `deadline`, `list`, `show-all` |
| CSS variables: `--grund`, `--flaeche`, `--text`, `--leise`, `--linie`, `--rand`, `--akzent`, `--auf-akzent`, `--auswahl`, `--warnung`, `--warnflaeche`, `--fehler`, `--fehlerflaeche` | `--ground`, `--surface`, `--text`, `--quiet`, `--line`, `--border`, `--accent`, `--on-accent`, `--selection`, `--warning`, `--warning-surface`, `--error`, `--error-surface` |
| classes: `spalten`, `rechts`, `karte`, `ziel`, `beschriftung`, `haupt`, `klein`, `reihe`, `ende`, `abstand`, `leise`, `zuviel`, `nur-ansage`, `hinweis`, `fehler`, `haken`, `titel`, `geladen`, `eintrag`; `data-bild`, `data-tat`, `data-kennung` | `columns`, `right`, `card`, `target`, `label`, `main`, `small`, `row`, `end`, `spaced`, `quiet`, `too-many`, `announce-only`, `notice`, `error`, `checkbox`, `title`, `loaded`, `entry`; `data-image`, `data-action`, `data-id` |
| locals: `laenge`, `leer`, `grenze`, `umfang`, `ton`, `rechnen`, `vorlage`, `vorn`, `offen`, `breite`, `roh`, `auswahl`, `bild`, `bisher`, `gruppe`, `wiederDa`, `amFortschritt`, `l` (the running job), `huelle`, `kopf`, `amKnopf`, `anzahl`, `aktiv`, `stelle`, `selbe`, `knoepfe`, `wahl`, `zeit`, `angaben`, `passt`, `eigene`, `worte`, `feld`, `frage` | `length`, `empty`, `limit`, `size`, `audio`, `compute`, `template`, `front`, `open`, `width`, `raw`, `choice`, `image`, `previous`, `group`, `backAgain`, `atProgress`, `r`, `envelope`, `header`, `atButton`, `count`, `active`, `place`, `same`, `buttons`, `choice`, `moment`, `details`, `fits`, `own`, `words`, `field`, `question` |

### `tests/test_webpage.py` (`tests/test_webseite.py`, since v0.52.0)

| Stimmwerk | voicemill |
|---|---|
| `ABHAENGIG`, `QWEN_ATTRAPPE` (`werkzeuge`, `ort`, `ORT`, `erzeugen()`), `FFMPEG_ATTRAPPE`, `warten_bis(bedingung, frist)` | `DEPENDENCIES`, `QWEN_FAKE` (`tools`, `place`, `PLACE`, `generate()`), `FFMPEG_FAKE`, `wait_until(condition, deadline)` |
| control words `BREMSE`, `KLEMMT`; control files `weiter`, `heil`, `gerechnet.txt`, `ffmpeg-bremse`, `ffmpeg-kaputt` | `BRAKE`, `STUCK`; `go`, `healed`, `computed.txt`, `ffmpeg-brake`, `ffmpeg-broken` |
| classes `MitServer`, `Schutz`, `Auftrag`, `Stuecke`, `Tempo`, `Ablage`, `LaunchAgent`, `Launchd` (`geladen`, `bootstrap`, `aufrufe`), `Einrichten`, `Start`, `Aufruf` | `WithServer`, `Protection`, `Job`, `Chunks`, `Tempo`, `Storage`, `LaunchAgent`, `Launchd` (`loaded`, `bootstrap`, `calls`), `Setup`, `Start`, `Call` |
| `MitServer`: `self.eigene`, `self.protokoll`, `self.befehle`; `ablage()`, `roh(methode, weg, koepfe, inhalt)`, `koepfe(**ersetzt)`, `holen(weg)`, `stand()`, `senden(weg, **felder)`, `starten()`, `ende()`, `fertig()`, `gerechnet()` | `self.own`, `self.log_file`, `self.commands`; `storage()`, `raw(method, route, headers, body)`, `headers(**replaced)`, `get(route)`, `state()`, `send(route, **fields)`, `start()`, `end()`, `done()`, `computed()` |
| helpers: `Stuecke.nochmal()`, `self.vorlage`; `Tempo.aufrufe()`, inner `fragen(tempo)`; `Einrichten.mit(launchd, tat, *argumente, frei=)`, `self.meldungen`; `Start.bedienen(port, **ersetzt)`; `Aufruf.rufen(*argumente)` | `Chunks.again()`, `self.template`; `Tempo.calls()`, `ask(tempo)`; `Setup.with_launchd(launchd, action, *arguments, free=)`, `self.messages`; `Start.serve(port, **replaced)`; `Call.call(*arguments)` |
| `Schutz`: `test_seite_nur_unter_der_eigenen_adresse`, `test_localhost_leitet_um`, `test_lesen_nur_von_der_eigenen_seite`, `test_aendern_braucht_herkunft_und_json`, `test_andere_methoden`, `test_laenge_der_anfrage`, `test_kaputtes_json`, `test_alter_browser_bekommt_einen_eigenen_satz`, `test_kennung_verlaesst_die_ablage_nicht`, `test_kopfzeilen_und_nonce`, `test_seite_laedt_nichts_von_aussen`, `test_kaputte_anfragezeile` | `test_page_only_under_its_own_address`, `test_localhost_redirects`, `test_reading_only_from_the_own_page`, `test_changing_needs_origin_and_json`, `test_other_methods`, `test_length_of_the_request`, `test_broken_json`, `test_old_browser_gets_a_sentence_of_its_own`, `test_id_does_not_leave_the_storage`, `test_header_lines_and_nonce`, `test_page_loads_nothing_from_outside`, `test_broken_request_line` |
| `Auftrag`: `test_bis_zur_mp3`, `test_stimmen`, `test_ungueltige_eingaben`, `test_laengster_text_passt_in_die_anfrage`, `test_zweiter_auftrag_wird_abgewiesen`, `test_fortschritt_zaehlt_fertige_stuecke`, `test_ende_abwarten`, `test_abbrechen`, `test_fehler_mit_stelle_dann_erneut`, `test_fehlergrund`, `test_titel_endet_an_einer_wortgrenze`, `test_nach_einem_neustart_fortsetzen`, `test_modell_fehlt`, `test_modell_nicht_pruefbar`, `test_ende_ohne_brauchbaren_ton`, `test_ablage_nicht_beschreibbar` | `test_up_to_the_mp3`, `test_voices`, `test_invalid_input`, `test_longest_text_fits_into_the_request`, `test_second_job_is_rejected`, `test_progress_counts_finished_chunks`, `test_wait_for_end`, `test_abort`, `test_error_with_passage_then_retry`, `test_error_reason`, `test_title_ends_at_a_word_boundary`, `test_resume_after_a_restart`, `test_model_missing`, `test_model_cannot_be_checked`, `test_end_without_usable_audio`, `test_storage_not_writable` |
| `Stuecke`: `test_geaendertes_wort`, `test_eingefuegter_absatz_verschiebt_die_nummern`, `test_mehrfaches_stueck`, `test_andere_stimme`, `test_neue_aufnahme_unter_demselben_namen`, `test_unveraenderter_text_ist_eine_neue_fassung`, `test_abgeschaltet`, `test_vorlage_geloescht_oder_unsinnig` | `test_changed_word`, `test_inserted_paragraph_shifts_the_numbers`, `test_repeated_chunk`, `test_other_voice`, `test_new_recording_under_the_same_name`, `test_unchanged_text_is_a_new_take`, `test_switched_off`, `test_template_deleted_or_nonsense` |
| `Tempo`: `test_wie_vorlesen_sh`, `test_lesen_und_grenzen`, `test_neues_tempo_rechnet_nicht_neu`, `test_tempo_wird_gemerkt`, `test_ueberholte_anfrage_startet_kein_ffmpeg`, `test_fehler_von_ffmpeg`, `test_loeschen_waehrend_der_umrechnung` | `test_like_narrate_sh`, `test_reading_and_limits`, `test_new_tempo_does_not_compute_anew`, `test_tempo_is_remembered`, `test_outdated_request_starts_no_ffmpeg`, `test_error_of_ffmpeg`, `test_delete_during_the_conversion` |
| `Ablage`: `test_rechte`, `test_loeschen`, `test_alle_loeschen_laesst_den_laufenden`, `test_nach_dreissig_tagen`, `test_kaputter_eintrag_stoert_die_uebrigen_nicht`, `test_ein_server_je_ablage`, `test_sperre_gilt_bis_auch_das_rechnen_endet`, `test_loeschen_scheitert_nicht_still`, `test_laufender_auftrag_veraltet_nicht`, `test_protokoll_ohne_text_und_stimme` | `test_permissions`, `test_delete`, `test_delete_all_leaves_the_running_one`, `test_after_thirty_days`, `test_broken_entry_does_not_disturb_the_others`, `test_one_server_per_storage`, `test_lock_holds_until_the_computing_ends_too`, `test_delete_does_not_fail_silently`, `test_running_job_does_not_expire`, `test_log_without_text_and_voice` |
| `LaunchAgent`, `Einrichten`: `test_plist`, `test_nur_macos`, `test_port_zahl`; `test_einrichten_und_entfernen`, `test_entfernen_ohne_einrichtung`, `test_belegter_port_laesst_den_alten_dienst_laufen`, `test_bootstrap_scheitert` | `test_plist`, `test_macos_only`, `test_port_number`; `test_setup_and_remove`, `test_remove_without_setup`, `test_taken_port_leaves_the_old_service_running`, `test_bootstrap_fails` |
| `Start`, `Aufruf`: `test_laeuft_schon`, `test_laeuft_in_aelterer_fassung`, `test_port_gehoert_einem_anderen_programm`, `test_seite_fehlt`, `test_protokoll_wird_gekuerzt`, `test_ablage_gehoert_einem_anderen_server`; `test_falscher_aufruf`, `test_hilfe` | `test_already_running`, `test_running_in_an_older_build`, `test_port_belongs_to_another_program`, `test_page_missing`, `test_log_is_trimmed`, `test_storage_belongs_to_another_server`; `test_wrong_call`, `test_help` |
| locals: `attrappe`, `skript`, `maske`, `stufe`, `weiter`, `ersatz`, `alle`, `methode`, `zu_gross`, `verboten`, `gut`, `falsch`, `toene`, `bremse`, `weg` (closed connection), `heil`, `kaputt`, `stapel`, `oeffnen`, `offen`, `eigenes` | `fake`, `script`, `mask`, `level`, `propagate`, `patch`, `everything`, `method`, `too_large`, `forbidden`, `good`, `invalid`, `sounds`, `brake`, `gone`, `intact`, `broken`, `stack`, `opening`, `opened`, `own` |
| sample values: voices `probe-a`, `probe-b`, `probe-ohne-text`; `gibtsnicht`, `fremd.example`, `notizen`; texts `Null.`, `Eins.`, `Zwei.`, `Zwo.`, `Drei.`, `Geheimer Satz.`; `GEHEIM`, `Encoder nicht gefunden`, `Cache kaputt`; temp prefix `webseite` | `sample-a`, `sample-b`, `sample-without-text`; `nosuch`, `foreign.example`, `notes`; `Zero.`, `One.`, `Two.`, `Too.`, `Three.`, `Secret sentence.`; `SECRET`, `Encoder not found`, `Cache broken`; `webpage` |

### `tests/test_voices.py` (`tests/test_stimmen.py`, since v0.50.0)

| Stimmwerk | voicemill |
|---|---|
| `ABHAENGIG`, `_ordner(test, *namen)`; locals `ordner`, `name` | `DEPENDENCIES`, `_dir(test, *names)`; `dir`, `name` |
| classes `StimmePfad` (`self.q`, `self.repo`, `self.eigen`), `VorlesenListe` (`_liste(privat)`) | `VoicePath` (`self.q`, `self.repo`, `self.own`), `NarrateList` (`_list(private)`) |
| `test_privat_gefunden`, `test_repo_hat_vorrang_und_warnt_einmal`, `test_unbekannt_zeigt_auf_stimmen`, `test_liste_vereinigt_ohne_doppelte`, `test_fehlender_privater_ordner`, `test_vorgabe_aus_umgebung`; `test_mit_privatem_ordner`, `test_leerer_und_fehlender_ordner_ohne_stern` | `test_private_found`, `test_repo_wins_and_warns_once`, `test_unknown_points_to_voices`, `test_list_merges_without_duplicates`, `test_missing_private_dir`, `test_default_from_environment`; `test_with_private_dir`, `test_empty_and_missing_dir_without_star` |
| locals and sample values: `name`, `wert`, `protokoll`, `pfad`, `code`, `umgebung`, `erwartet`, `env`, `aus`, `namen`, `leer`, `privat`; voice names `erzaehler`, `doppelt`, `privat`, `gibtsnicht`, `zzprivat`; directories `fehlt`, `/x/stimmen`, `/cfg`; temp prefix `stimmen` | `name`, `value`, `log`, `path`, `code`, `environment`, `expected`, `env`, `out`, `names`, `empty`, `private`; `narrator`, `twice`, `private`, `nosuchvoice`, `zzprivate`; `missing`, `/x/voices`, `/cfg`; `voices` |
| since v0.51.0: `_haltungen(ordner, stimme, *haltungen)`; class `Haltungen` with `test_ohne_ordner_leer`, `test_vorhandene_aus_dem_ordner_der_stimme`, `test_ohne_text_bleibt_weg_mit_warnung`, `test_unterordner_ist_keine_stimme`, `test_wahl_frage_und_reihum`, `test_wahl_ueberspringt_fehlende`; locals `gefunden`, `stuecke`; file `unbekannt.wav` | `_manners(dir, voice, *manners)`; `Manners` with `test_without_folder_empty`, `test_present_ones_from_the_folder_of_the_voice`, `test_without_text_left_out_with_a_warning`, `test_subfolder_is_no_voice`, `test_choice_question_and_in_turn`, `test_choice_skips_missing_ones`; `found`, `chunks`; `unknown.wav` |

### `tests/test_fade_out.py` (`tests/test_ausklang.py`, since v0.50.0)

| Stimmwerk | voicemill |
|---|---|
| `ABHAENGIG`, `_ton(*teile)`, `SATZ`, `STILL_ANFANG`; locals `stuecke`, `sekunden`, `laut`, `n`, `t` | `DEPENDENCIES`, `_sound(*parts)`, `SENTENCE`, `SILENT_START`; `pieces`, `seconds`, `loud`, `n`, `t` |
| class `Nachlauf` (`self.qwen`, `_erzeuge(*toene)` with `rest`, `texte`, inner `erzeuge(text)`) | `RunOn` (`self.qwen`, `_generate(*sounds)` with `rest`, `texts`, `generate(text)`) |
| `test_schnitt_in_der_pause_vor_dem_fuellwort`, `test_kurze_pause_schneidet_in_der_mitte`, `test_muster_passt_nicht`, `test_erst_mit_fuellwort`, `test_neuer_versuch_dann_rueckweg`, `test_ohne_audio_none`, `test_schluessel_der_stuecke_kennt_den_nachlauf`, `test_ausklingen_blendet_nur_das_ende_aus` | `test_cut_in_the_pause_before_the_filler_word`, `test_short_pause_cuts_in_the_middle`, `test_pattern_does_not_fit`, `test_first_with_filler_word`, `test_new_attempt_then_fallback`, `test_without_audio_none`, `test_key_of_the_chunks_knows_the_run_on`, `test_fade_out_fades_only_the_end` |
| locals and sample values: `ton`, `aus`, `erwartet`, `gut`, `texte`, `audio`, `ohne`, `schlecht`, `allein`, `wav`, `mit`, `n`; chunk text `Amen.`, other filler `Anders.`, voice `erzaehler` | `sound`, `out`, `expected`, `good`, `texts`, `audio`, `without`, `bad`, `alone`, `wav`, `with_run_on`, `n`; `Amen.`, `Other.`, `narrator` |
| since v0.60.0: `test_schluessel_kennt_die_temperatur_nur_beim_vertonen`; inner `schluessel(temperatur, windows, **weitere)` | `test_key_knows_the_temperature_only_when_narrating`; `key(temperature, windows, **extra)` |

### `tests/test_chunk_check.py` (`tests/test_stueckpruefung.py`, since v0.60.0)

| Stimmwerk | voicemill |
|---|---|
| `ABHAENGIG`; class `BesteFassung` (`_lauf(*fassungen, versuche)`): `test_ohne_mangel_bleibt_es_bei_einer`, `test_mangel_bringt_eine_neue_fassung`, `test_nach_allen_versuchen_die_beste`, `test_ohne_audio`; flaw `Mangel` | `DEPENDENCIES`; `BestVersion` (`_run(*versions, attempts)`): `test_without_a_flaw_it_stays_at_one`, `test_a_flaw_brings_a_new_version`, `test_after_all_attempts_the_best`, `test_without_audio`; `flaw` |
| class `Lauf`: `_ton(pegel, sekunden)`, `_main(toene, *optionen)` (inner `erzeugen()`, `vektor()`), `_programm(inhalt)`, `self.erzeugt`; locals `ziel`, `rest`, `pegel`, `aufrufe`, `angaben`, `modell`, `zaehler`, `befehl`, `optionen`, `ohne`; files `pruefer.sh`, `zaehler`, `fehlt` | `Run`: `_sound(level, seconds)`, `_main(sounds, *options)` (`generate()`, `vector()`), `_program(content)`, `self.generated`; `target`, `rest`, `level`, `calls`, `values`, `model`, `counter`, `command`, `options`, `without`; `checker.sh`, `counter`, `missing` |
| `Lauf`: `test_vertonen_gibt_die_temperatur_an_das_modell`, `test_ohne_option_wird_nicht_geprueft`, `test_fremde_stimme_wird_ersetzt`, `test_kurzes_stueck_bleibt`, `test_bleibt_auffaellig_und_laeuft_durch`, `test_pruefbefehl_bekommt_text_und_ton`, `test_richtige_stimme_geht_dem_pruefbefehl_vor`, `test_gescheiterter_pruefbefehl_steht_im_log`, `test_falsche_angaben_brechen_vorher_ab`, `test_schluessel_der_stuecke_kennt_die_pruefung` | `Run`: `test_narrating_passes_the_temperature_to_the_model`, `test_without_an_option_nothing_is_checked`, `test_foreign_voice_is_replaced`, `test_short_chunk_stays`, `test_stays_flagged_and_runs_through`, `test_check_command_gets_text_and_sound`, `test_right_voice_goes_before_the_check_command`, `test_failed_check_command_stands_in_the_log`, `test_wrong_values_abort_beforehand`, `test_key_of_the_chunks_knows_the_check` |

### `tools/stock.py` (`werkzeuge/vorrat.py`, since v0.42.0)

The public names are in "Shared names" above.

| Stimmwerk | voicemill |
|---|---|
| locals: `wav`, `ref_text`, `teile`, `rahmen`, `n`, `rms`, `db`, `sprache`, `dauer`, `pegel`, `beginn`, `ende`, `ende_db`, `weg` (`zuschneiden`), `pfad`, `audio`, `rate`, `ziel`, `tmp`, `fd`, `datei`, `jetzt`, `muster`, `alter` | `wav`, `ref_text`, `parts`, `frame`, `n`, `rms`, `db`, `speech`, `duration`, `level`, `begin`, `end`, `end_db`, `cut`, `path`, `audio`, `rate`, `target`, `tmp`, `fd`, `file`, `now`, `pattern`, `age` |
| log messages: `Vorrat: %s nicht lesbar`, `Vorrat: %s passt nicht (Rate %s, Form %s)`, `Vorrat: %s nicht abgelegt`, `Vorrat: letzte Aufnahme nicht gemerkt` | `Stock: %s not readable`, `Stock: %s does not fit (rate %s, shape %s)`, `Stock: %s not stored`, `Stock: last recording not recorded` |

### `tests/test_stock.py` (`tests/test_vorrat.py`, since v0.42.0)

| Stimmwerk | voicemill |
|---|---|
| `ABHAENGIG`, `ANFANG` (`Claude wartet auf deine Freigabe für einen Befehl:`), `BESCHREIBUNG` (`Dateien im Ordner auflisten.`) | `DEPENDENCIES`, `START` (`Claude is waiting for your approval for a command:`, 50 characters as upstream, so the duration band holds), `DESCRIPTION` (`List the files in the directory.`) |
| `_ton(sekunden, still_vorn, still_hinten, abgeschnitten)`; locals `laut`, `teile` | `_sound(seconds, silent_front, silent_back, cut_off)`; `loud`, `parts` |
| classes `Schluessel`, `Pruefen`, `Ablage`, `ImDienst` | `Key`, `Check`, `Storage`, `InTheService` |
| `Schluessel`: `self.grund` (keyword arguments of `schluessel()`), `test_jeder_teil_aendert_den_schluessel`, `test_mit_atem_ohne_kennung_der_erkennung`, `test_text_der_stimme_zaehlt`, `test_ohne_mlx_audio_bleibt_der_schluessel_rechenbar`; since v0.50.0 `test_nachlauf_aendert_den_schluessel_nicht` (sample filler `Anders.`) | `self.args` (`grund` here means the base arguments, not a reason), `test_every_part_changes_the_key`, `test_keep_breath_without_ident_of_the_detection`, `test_text_of_the_voice_counts`, `test_without_mlx_audio_the_key_stays_computable`; `test_run_on_does_not_change_the_key` (`Other.`) |
| `Pruefen`: `test_saubere_aufnahme_taugt`, `test_abgeschnittenes_ende`, `test_falsche_dauer`, `test_lange_stille_am_anfang`, `test_leer`, `test_zuschneiden_laesst_einen_rest_stille`; checked words `Ende`, `Dauer`, `Stille`, `leer` | `test_clean_recording_is_fit`, `test_cut_off_end`, `test_wrong_duration`, `test_long_silence_at_the_start`, `test_empty`, `test_trim_leaves_a_rest_of_silence`; `end`, `duration`, `silence`, `empty` |
| `Ablage`: `self.vorrat`, `self.kennung`, `test_ablegen_und_lesen`, `test_schalter_aus`, `test_unpassende_dateien`, `test_alte_aufnahmen_gehen` | `self.stock`, `self.key`, `test_store_and_read`, `test_switch_off`, `test_unfit_files`, `test_old_recordings_go` |
| `ImDienst`: `self.gerechnet`, `self.gespielt`, inner `rechnen()`, `Player`, helpers `_auftrag(text, fest, **weitere)`, `_sprechen(auftrag)`; `test_fester_anfang_eigenes_stueck_mit_satzpause`, `test_fester_satz_am_ende`, `test_wie_bisher`, `test_leeres_fest_wie_ohne`, `test_erst_rechnen_und_ablegen_dann_aus_dem_vorrat`, `test_daempfen_bekommt_vorlauf`, `test_abgeschnittene_aufnahme_kommt_nicht_in_den_vorrat`, `test_ansage_verbindet_sich_mit_dem_festen_stueck`, `test_fortsetzung_behaelt_fest` | `self.computed`, `self.played`, `compute()`, `Player`, `_job(text, fixed, **extra)`, `_speak(job)`; `test_fixed_start_own_chunk_with_sentence_pause`, `test_fixed_sentence_at_the_end`, `test_as_before`, `test_empty_fixed_as_without`, `test_first_compute_and_store_then_from_the_stock`, `test_ducking_gets_lead_in`, `test_cut_off_recording_does_not_go_into_the_stock`, `test_announcement_joins_the_fixed_chunk`, `test_continuation_keeps_fixed` |
| locals and sample values: `basis`, `name`, `wert`, `mit`, `ordner`, `endung`, `vorher`, `fehlt`, `ton`, `rate`, `gelesen`, `datei`, `daten`, `kennung`, `kaputt`, `alt`, `vor_langem`, `neu`, `faden`, `marke`, `satz`, `antwort`, `ohne`, `erwartet`; `Anderer Text.`, `Ein anderer Referenztext.`, `RIFF kaputt`, `Ich lösche jetzt den Ordner mit den alten Bauständen.`, `Ich frage kurz nach, bevor ich weitermache.`, `Ganz anderer Text.`, `Liste zeigen.`, `Hallo du.`, `Aus stimmwerk.`; temp prefixes `stimmen`, `vorrat`, `vorrat-dienst` | `base`, `name`, `value`, `keep`, `dir`, `suffix`, `previous`, `missing`, `sound`, `rate`, `read_back`, `file`, `data`, `key`, `broken`, `old`, `long_ago`, `new`, `worker`, `marker`, `sentence`, `reply`, `without`, `expected`; `Other text.`, `Another reference text.`, `RIFF broken`, `I am now deleting the directory with the old builds.`, `I am checking briefly before I go on.`, `Entirely different text.`, `Show list.`, `Hello you.`, `From voicemill.`; `voices`, `stock`, `stock-service` |

### `tools/chain.py` (`werkzeuge/kette.py`, since v0.43.0)

The public names are in "Shared names" above.

| Stimmwerk | voicemill |
|---|---|
| link titles of `GLIEDER` (`Hook bis stdin gelesen` … `Eigenlatenz (Summe ohne Warten)`), table head `Glied` | `Hook to stdin read`, `Waiting for the transcript`, `Hook to handover`, `Start of play`, `Device choice`, `Waiting for playback.lock`, `speak.sh to receipt in the service`, `Queue in the service`, `Microphone query`, `Takeover`, `Voice and plan`, `Lock of the player`, `First chunk computed`, `Start threshold of the player`, `Stream to DAC`, `Silence at the start of the sound`, `Total: hook to first sound`, `Total: hook to enqueued`, `Own latency (total without waiting)`; `Link` |
| output headings `Aufgeteilt`, `Anteil an den langsamsten N Ketten (Summe bis Ton)`, `Gezählt, nicht in den Zahlen`, `Werte der kleinen Gruppen`, `Median/p90 in ms (n); unter 20 Fällen Median und Maximum`; errors `Protokoll nicht lesbar: …`, `kein Datum: …` | `Split`, `Share of the slowest N chains (total to sound)`, `Counted, not in the figures`, `Values of the small groups`, `Median/p90 in ms (n); under 20 cases median and maximum`; `Log not readable: …`, `not a date: …` |
| locals: `basis`, `marke`, `dekoder`, `gefunden`, `datei`, `zeile`, `stelle`, `wert`, `werte`, `vorher`, `stille`, `hoerbar`, `ergebnis`, `zaehler`, `zaehlen()`, `schluessel`, `nach_teil`, `tabelle`, `eingang_je_kette`, `auftraege`, `auftrag`, `ende`, `belegt`, `eingang_ms`, `ursache(eingang)`, `zeit`, `von`, `bis`, `anderer`, `reihen`, `summen`, `kette`, `ab`, `weg`, `eingang` (single line in `auswerten`, also the key of a job), `glieder`, `name`, `gruppe`, `zeichen`, `klasse`, `ohne_hook`, `schwanz`, `langsam`, `anteile`, `gruppen`, `weitere`, `titel`, `anzahl`, `anteil`, `klein`, `muster`, `hook_pfad`, `dienst_pfad`, `eingaenge`, `enden` | `base`, `mark`, `decoder`, `found`, `file`, `line`, `position`, `value`, `values`, `previous`, `silence`, `audible`, `result`, `counters`, `count()`, `key`, `by_part`, `table`, `received_by_chain`, `jobs`, `job`, `end`, `busy`, `received_ms`, `cause(receipt)`, `moment`, `start`, `until`, `other`, `series`, `totals`, `chain`, `play`, `path`, `receipt` (`received` is the list parameter), `links`, `name`, `group`, `chars`, `bucket`, `without_hook`, `tail`, `slow`, `shares`, `groups`, `extra`, `title`, `count`, `share`, `small`, `pattern`, `hook_path`, `service_path`, `received`, `ends` |
| output since v0.45.0 to v0.47.0: title `Lücken nach Unterlauf (Summe je Auftrag)`, heading `Wartezeit in der Schlange nach Verursacher (alle Eingänge im Dienst)`, table head `Wartender hinter Verursacher`, `Fälle`, `Summe s`, `bis Ende s`, `Anteil`, line `Rest der eigenen Ansage beim Eingang: N Fälle, Summe N s, Median N ms`, stderr `Hinweis: Die Protokolle reichen nur bis DATUM zurück, --seit davor zählt nicht mit` | `Gaps after an underrun (total per job)`, `Waiting time in the queue by cause (all receipts in the service)`, `Waiting job behind cause`, `Cases`, `Total s`, `to end s`, `Share`, `Rest of the own announcement at the receipt: N cases, total N s, median N ms`, `Notice: The logs only reach back to DATE, --since before that does not count` |
| locals since v0.45.0: `aeltere`, `teil` (`zeilen`); `teile`, `luecken`, `starts`, `weg` (`auswerten`); `belegt`, `basis`, `gruppen`, `reste`, `eingang`, `zeit`, `vor`, `bis`, `anderer`, `eigene`, `gewartet`, `schluessel`, `g`, `gesamt`, `tabelle`, `rest` (`verursacher`); `frueh`, `ab` (`main`) | `older`, `part`; `parts`, `gaps`, `starts`, `path`; `busy`, `base`, `groups`, `rests`, `receipt`, `moment`, `before`, `until`, `other`, `own`, `waited`, `key`, `g`, `total`, `table`, `rest`; `early`, `start` |

### `tests/test_chain.py` (`tests/test_kette.py`, since v0.43.0)

| Stimmwerk | voicemill |
|---|---|
| `ABHAENGIG`, `HOOK`, `ABSPIELEN`, `EINGANG`, `ENDE`, `FREMD_EINGANG`, `FREMD_ENDE`, `_zeile(zeit, quelle, art, werte)` | `DEPENDENCIES`, `HOOK`, `PLAY`, `RECEIVED`, `END`, `FOREIGN_RECEIVED`, `FOREIGN_END`, `_line(moment, source, kind, values)` |
| classes `Auswertung` (`hook`, `dienst`, `_schreiben()`, `_auswerten()`), `Pfade`; temp prefix `kette`; sample lines `Auftrag: 50 Zeichen`, `kaputt: Auftrag: {nicht json` | `Evaluation` (`hook`, `service`, `_write()`, `_evaluate()`), `Paths`; `chain`; `Job: 50 characters`, `broken: Job: {not json` |
| `test_glieder_einer_freigabe`, `test_warteschlange_nach_ursache`, `test_gezaehlt_statt_gerechnet`, `test_kleine_gruppen_mit_werten_grosse_mit_p90`, `test_abgebrochen_und_leise_ohne_ton`, `test_fortsetzung_zaehlt_nicht_fuer_den_ersten_ton`, `test_seit_filtert_nach_tag`, `test_falscher_aufruf_und_fehlendes_protokoll`, `test_tabelle_ohne_fehler`; `test_wiedergabe_log_wie_im_hook_skript`, `test_sprechdienst_log_wie_im_dienst` | `test_links_of_an_approval`, `test_queue_by_cause`, `test_counted_instead_of_computed`, `test_small_groups_with_values_large_with_p90`, `test_aborted_and_quiet_without_sound`, `test_continuation_does_not_count_for_the_first_sound`, `test_since_filters_by_day`, `test_wrong_call_and_missing_log`, `test_table_without_error`; `test_playback_log_as_in_the_hook_script`, `test_speech_service_log_as_in_the_service` |
| locals: `ergebnis`, `werte`, `glieder`, `stop`, `still`, `still_ab`, `offen`, `ohne_hook`, `rueckwaerts`, `zaehler`, `hooks`, `dienst`, `kennung`, `ende`, `fortsetzung`, `ausgabe`, `ordner`; sample values `gestern`, `fehlt.log`, `01.01.1970` | `result`, `values`, `links`, `stop`, `silent`, `silent_play`, `open_job`, `without_hook`, `backwards`, `counters`, `hooks`, `service`, `ident`, `end`, `continuation`, `output`, `dir`; `yesterday`, `missing.log`, `01/01/1970` |
| since v0.45.0: `test_streaming_und_unterlaeufe`, `test_wartezeit_nach_verursacher_und_rest_der_eigenen_ansage`, `test_liest_aeltere_generationen`, `test_nennt_den_anfang_wenn_seit_davor_liegt` | `test_streaming_and_underruns`, `test_waiting_time_by_cause_and_rest_of_the_own_announcement`, `test_reads_older_generations`, `test_names_the_start_when_since_lies_before` |
| locals since v0.45.0: `gestreamt`, `zweiter`, `am_stueck`, `frage`, `fremd`, `pause`, `dienst`, `fehler`, `t0` | `streamed`, `second`, `whole`, `question`, `foreign`, `pause`, `service`, `error`, `t0` |
| since v0.48.0: `test_geraetewahl_nach_art`; local `sofort` | `test_device_choice_by_kind`; `immediate` |
| locals since v0.58.0: `dritter`, `langsam` | `third`, `slow` |

### `tools/duck.py` (`werkzeuge/daempfen.py`, since v0.40.0)

The public names below are shared with the hook script and its tests; locals and private helpers
follow the word list (new words: `daempfen` duck, `daempfung` duck level, `staerke` level,
`wache` watch, `kurzbefehl` shortcut, `sicherung` backup, `zurueckstellen` restore, `weg` path,
`ausnehmen` exempt, `nachholen` catch up, `verantwortlich` responsible, `einrichten` setup).

| Stimmwerk | voicemill |
|---|---|
| CLI `--sperre PFAD --zustand PFAD` | `--lock PATH --state PATH` |
| stdout lines: `wache` (`bereit`), `version`, `kurzbefehle`, `daempfen`, `ausnehmen`, `faktor`, `soundsource`, `soundsource_daempft`, `kurzbefehle_fehler`, `lebt` | `watch` (`ready`), `version`, `shortcuts`, `duck`, `exempt`, `factor`, `soundsource`, `soundsource_ducks`, `shortcuts_error`, `alive` |
| backup file `{"seit", "gedaempft": {Name: {"normal", "ziel"}}, "zurueck_seit"}` | `{"since", "ducked": {name: {"normal", "target"}}, "back_since"}` |
| `RUNDE`, `TREFFER`, `NACHLAUF`, `VORLAUF`, `LEBT`, `SPERRE_ALTER`, `STAERKE_VORGABE`, `SOUNDSOURCE_RUNDE`, `VERSION`, `WACHE_WARTEN`, `SOUNDSOURCE`, `SOUNDSOURCE_BUNDLE` | `ROUND`, `HITS`, `RUN_ON`, `LEAD_IN`, `ALIVE`, `LOCK_AGE`, `LEVEL_DEFAULT`, `SOUNDSOURCE_ROUND`, `VERSION`, `WATCH_WAIT`, `SOUNDSOURCE`, `SOUNDSOURCE_BUNDLE` |
| `KURZBEFEHL_LESEN` (`Stimmwerk lesen`), `KURZBEFEHL_SETZEN` (`Stimmwerk setzen`), `KOPFZEILE` (`stimmwerk 1`), `STIMMEN` (`Stimmwerk`, `ffmpeg`, `sshd`, `sshd-session`), `PUNKT`, `KURZBEFEHLE` | `SHORTCUT_READ` (`voicemill read`), `SHORTCUT_SET` (`voicemill set`), `HEADER_LINE` (`voicemill 1`), `VOICE_NAMES` (`voicemill`, `ffmpeg`, `sshd`, `sshd-session`), `DOT`, `SHORTCUTS` |
| `LESEN_FRIST`, `LESEN_VERSUCHE`, `SETZEN_FRIST`, `NACHHOLEN`, `AUFGEBEN`, `SOUNDSOURCE_DAEMPFT`, `NACHHOLEN_RUHEND`, `KURZBEFEHLE_RUNDE`, `FEHLER_GRENZE`, `EINRICHTEN_FRIST`, `EINRICHTEN_VERSUCHE`, `EINRICHTEN_WARTEN` | `READ_DEADLINE`, `READ_ATTEMPTS`, `SET_DEADLINE`, `CATCH_UP`, `GIVE_UP`, `SOUNDSOURCE_DUCKS`, `CATCH_UP_RESTING`, `SHORTCUTS_ROUND`, `ERROR_LIMIT`, `SETUP_DEADLINE`, `SETUP_ATTEMPTS`, `SETUP_WAIT` |
| `SCHALTER` (`daempfen`), `DAEMPFUNG` (`daempfung`), `WACHE_SPERRE` (`daempfen.wache`), `SICHERUNG` (`daempfen.soundsource`), `SICHERUNG_SPERRE` (`daempfen.soundsource.lock`), `SPERRE_HALTER` (`dienst`), `SPIELT` (`spielt`), `MIKROFON_BELEGT` (`mikrofon_belegt`), `RC_LAEUFT_SCHON`; step results `OK`, `NICHTS`, `FEHLER` (`ok`, `nichts`, `fehler`) | `SWITCH` (`duck`), `LEVEL` (`duck-level`), `WATCH_LOCK` (`duck.watch`), `BACKUP` (`duck.soundsource`), `BACKUP_LOCK` (`duck.soundsource.lock`), `LOCK_HOLDER` (`service`), `PLAYING` (`playing`), `MICROPHONE_BUSY` (`microphone_busy`), `RC_ALREADY_RUNNING`; `OK`, `NOTHING`, `ERROR` (`ok`, `nothing`, `error`) |
| `staerke_lesen()`, `faktor()`, `sperre_pruefen()`, `zustand_lesen()`, `kinder()`, `prozesspfade()`, `soundsource_laeuft()`, `verantwortlich()`, `quellen_namen()`, `kurzbefehl_lesen()`, `kurzbefehl_setzen()`, `ausgabe_lesen()`, `setzen_eingabe()` | `level_read()`, `factor()`, `lock_check()`, `state_read()`, `children()`, `process_paths()`, `soundsource_running()`, `responsible()`, `source_names()`, `shortcut_read()`, `shortcut_set()`, `output_parse()`, `set_input()` |
| class `Ausfuehrer` (`abbrechen()`), class `Kurzbefehle` (`ausfuehrer`, `kennungen()`, `da()`, `lauf()`, `lesen()`, `setzen()`, `abbrechen()`) | `Runner` (`cancel()`), `Shortcuts` (`runner`, `ids()`, `present()`, `run()`, `read()`, `set()`, `cancel()`) |
| `sicherung_sperre()`, `sicherung_lesen()`, `sicherung_schreiben()`, `ziele()`, `daempfen_soundsource()`, `zurueckstellen()`, `sicherung_beschreiben()`, `einrichten()`, `sperre_nehmen()`, `abschliessen()`, `wache_laufen()` | `backup_lock()`, `backup_read()`, `backup_write()`, `targets()`, `duck_soundsource()`, `restore()`, `backup_describe()`, `setup()`, `lock_take()`, `finish()`, `watch_run()` |
| class `SoundSourceWeg` (`wollen()`, `abholen()`, `kurzbefehle_pruefen()`, `schritt()`, `starten()`, `beenden()`; wishes `halten`, `zurueck`), class `Wache` (`schalter_an()`, `klingt()`, `vorlauf_vorbei()`, `ausnehmen()`, `runde()`, `tap_melden()`, `weg_wollen()`, `zeilen_abholen()`, `leben()`, `zurueck()`, `eltern_fort()`) | `SoundSourcePath` (`want()`, `collect()`, `shortcuts_check()`, `step()`, `start()`, `stop()`; `hold`, `back`), `Watch` (`switch_on()`, `sounding()`, `lead_in_over()`, `exempt()`, `round()`, `tap_report()`, `path_want()`, `lines_collect()`, `alive()`, `back()`, `parent_gone()`) |
| private plist helpers `_kennung()`, `_aktion(bezeichner, parameter)`, `_soundsource(intent, parameter)`, `_anhang(wert)`, `_ausgabe(name, kennung)`, `_variable()`, `_element(eigenschaft)`, `_text(*teile)`, `_ende(bezeichner, gruppe, kennung)`, `_kurzbefehl(aktionen, eingabe)`, `_PLATZHALTER` | `_id()`, `_action(identifier, params)`, `_soundsource(intent, params)`, `_attachment(value)`, `_output(name, output_id)`, `_variable()`, `_item(prop)`, `_text(*parts)`, `_end(identifier, group, action_id)`, `_shortcut(actions, has_input)`, `_PLACEHOLDER` |
| `_zahl()`, `_gleich()`, `_nfc()`, `_bundle_namen()`, `_proc()`, `_libproc`, `_verantwortlich_fn`, `_signieren()`, `_setzen_pruefen()`; shortcut variable `gesetzt` | `_number()`, `_equal()`, `_nfc()`, `_bundle_names()`, `_proc()`, `_libproc`, `_responsible_fn`, `_sign()`, `_set_verify()`; `applied` |
| parameters: `ordner`, `pfad`, `pfade`, `verantwortlich_quelle`, `anteil`, `ausnahmen`, `wanduhr`, `uhr`, `schlafen`, `melden`, `warten`, `frist`, `versuche`, `eingabe` (stdin text), `wache` (bool in `sicherung_beschreiben`), `jetzt`, `weg`, `soundsource_quelle`, `namen_quelle`, `zustand_quelle`, `kinder_quelle`, `eltern`, `ausgabe`, `datei`, `ausfuehrer` | `dir`, `path`, `paths`, `responsible_source`, `share`, `exemptions`, `wall_clock`, `clock`, `sleep`, `report`, `wait`, `deadline`, `attempts`, `input_text`, `watch`, `now`, `path`, `soundsource_source`, `names_source`, `state_source`, `children_source`, `parent`, `output`, `file`, `runner` |
| `Ausfuehrer._sperre`, `_prozess`; `SoundSourceWeg.kb`, `ordner`, `_stopp`, `_bedingung`, `_soll`, `_neu`, `_zeilen`, `_faden`, `kurzbefehle`, `kurzbefehle_zuletzt`, `angewandt`, `pause_bis`, `nachholen_zuletzt`, `aufgegeben`, `fehler`, `fehler_gemeldet`, `daempft`, `_melden()`, `_zaehlen()`, `_daempft()`, `_laufen()` | `Runner._lock`, `_process`; `SoundSourcePath.sc`, `dir`, `_stop`, `_condition`, `_wanted`, `_new`, `_lines`, `_thread`, `shortcuts`, `shortcuts_last`, `applied`, `pause_until`, `catch_up_last`, `given_up`, `errors`, `error_reported`, `ducks`, `_report()`, `_count()`, `_ducks()`, `_run()` |
| `Wache.ordner`, `sperre`, `zustand`, `ausgabe`, `probe`, `zustand_quelle`, `kinder_quelle`, `soundsource_quelle`, `weg`, `soundsource_zuletzt`, `uhr`, `wanduhr`, `eltern`, `treffer`, `klang_seit`, `frei_seit`, `gedaempft`, `letzte`, `lebt_zuletzt`; wish `daempfen` | `Watch.dir`, `lock`, `state`, `output`, `probe`, `state_source`, `children_source`, `soundsource_source`, `path`, `soundsource_last`, `clock`, `wall_clock`, `parent`, `hits`, `sound_since`, `free_since`, `ducked`, `last`, `alive_last`; `duck` |
| locals: `inhalt`, `zeile`, `anfrage`, `typ`, `puffer`, `anzahl`, `direkt`, `namen`, `eigen`, `zustaendig`, `quellen`, `gruppe`, `schleife`, `zusammen`, `eingabe` (dictionary in `kurzbefehl_setzen`), `schluessel`, `bedingung`, `hat_wert`, `zeilen`, `werte`, `zahl`, `aus` (stdout, and the exempt set in `ziele`), `ergebnis`, `vorhanden`, `kennung`, `ziel`, `daten`, `roh`, `eintrag`, `neu`, `setzen`, `alt`, `aktiv`, `geprueft`, `zurueck`, `seit`, `wann`, `wer`, `fertig`, `modus`, `fehlen`, `dateien`, `ende`, `gewirkt`, `jetzt`, `abstand`, `rest`, `wurzeln`, `alle`, `klang`, `laeuft`, `meldung`, `einzig`, `schreiben()`, `vorher` | `content`, `line`, `request`, `lock_type`, `buffer`, `count`, `direct`, `names`, `own`, `in_charge`, `sources`, `group`, `loop`, `merged`, `dictionary`, `key`, `condition`, `has_value`, `lines`, `values`, `number`, `out`/`exempt`, `result`, `available`, `shortcut_id`, `target`, `data`, `raw`, `entry`, `new`, `to_set`, `old`, `active`, `checked`, `back`, `since`, `when`, `who`, `done`, `mode`, `missing`, `files`, `end`, `worked`, `now`, `interval`, `rest`, `roots`, `every`, `sound`, `running`, `message`, `single`, `write()`, `before` |
| temp prefix `stimmwerk-kurzbefehl`, file `ausgabe.txt`, suffix `.roh.shortcut`; argparse `prog="daempfen.py"` | `voicemill-shortcut`, `output.txt`, `.raw.shortcut`; `prog="duck.py"` |
| switch for live activities (since v0.44.0): `LIVE_AKTIVITAETEN`, `LIVE_KURZBEFEHLE`, `LIVE_HINWEIS`, `_live_stand`, `live_aktivitaeten()`, `live_aktivitaeten_aus()`, `soundsource_daempft()`; `SoundSourceWeg.kurzbefehle_gemeldet`; locals `stand`, `inhalt`, `datei`, `eintraege`, `wert`, `zustand`, `gemeldet` | `LIVE_ACTIVITIES`, `LIVE_SHORTCUTS`, `LIVE_HINT`, `_live_state`, `live_activities()`, `live_activities_off()`, `soundsource_ducks()` (beside the constant `SOUNDSOURCE_DUCKS`, as upstream); `SoundSourcePath.shortcuts_reported`; `stamp`, `content`, `file`, `entries`, `value`, `state`, `reported` |

### `tests/test_duck.py` (`tests/test_daempfen.py`, since v0.40.0)

| Stimmwerk | voicemill |
|---|---|
| `Uhr`, `weg_an(test)`, `WegProtokoll` (`wuensche`, `zeilen`, `wollen()`, `abholen()`), `LESEN`, `SETZEN` (`KENNUNG-LESEN`, `KENNUNG-SETZEN`) | `Clock`, `path_on(test)`, `PathLog` (`wishes`, `lines`, `want()`, `collect()`), `READ_ID`, `SET_ID` (`ID-READ`, `ID-SET`) |
| `SoundSourceAttrappe(quellen, da)`: `quellen`, `liste`, `aufrufe`, `verlieren`, `setzen_wirkt`, `beim_setzen`, `import_bei_open`, `signieren_geht`, `laeufe(kennung)`; listing name `Anderes`, `b"AEA1 signiert"` | `SoundSourceFake(sources, present)`: `sources`, `listing`, `calls`, `lose`, `set_works`, `on_set`, `import_on_open`, `signing_works`, `runs(run_id)`; `Other`, `b"AEA1 signed"` |
| classes `Wache`, `Ruhend`, `Kurzbefehle`, `SoundSource`, `Weg`, `Namen`, `Endpfade`, `Einrichten`, `Werte`, `EchteSperre`, `Kopplung` | `Watch`, `Resting`, `Shortcuts`, `SoundSource`, `PathOverSoundSource` (`Path` is taken by pathlib), `Names`, `EndPaths`, `Setup`, `Values`, `RealLock`, `Coupling` |
| helpers `runden()`, `meldungen()`, `mit_weg()`, `aktionen()`, `erste(aktionen, endung)`, `sicherung()`, `daempfen(anteil, ausnahmen)`, `laeuft()`, `schritt(zustand, anteil, soundsource, sekunden)`, `zeilen()`, `warten(bedingung, frist)`, `einrichten()`; `METADATEN`; inner `Haengt` | `rounds()`, `messages()`, `with_path()`, `actions()`, `first(actions, suffix)`, `backup()`, `duck(share, exemptions)`, `running()`, `step(state, share, soundsource, seconds)`, `lines()`, `wait(condition, deadline)`, `setup()`; `METADATA`; `Hangs` |
| `Wache`: `test_erst_nach_drei_treffern`, `test_kurzer_halt_ohne_ton_daempft_nicht`, `test_nachlauf_ohne_pumpen`, `test_dienst_dämpft_nach_vorlauf_oder_beim_ersten_ton`, `test_mikrofon_pause_ist_still`, `test_haengender_halter_ist_still`, `test_pid_des_dienstes_aus_der_sperrdatei`, `test_staerke_gilt_auch_beim_sprechen`, `test_lebenszeichen_jede_sekunde`, `test_soundsource_meldet_sich_einmal`, `test_mit_soundsource_kein_tap`, `test_soundsource_startet_beim_daempfen`, `test_luecke_zwischen_rueckfrage_und_antwort_haelt`, `test_neue_wache_stellt_beim_sprechen_nicht_zurueck`, `test_zeilen_des_wegs_gehen_ueber_die_runde`, `test_zurueck_meldet_nur_nach_daempfen` | `test_only_after_three_hits`, `test_short_hold_without_sound_does_not_duck`, `test_run_on_without_pumping`, `test_service_ducks_after_lead_in_or_at_the_first_audio`, `test_microphone_pause_is_silent`, `test_hung_holder_is_silent`, `test_pid_of_the_service_from_the_lock_file`, `test_level_also_applies_while_speaking`, `test_sign_of_life_every_second`, `test_soundsource_reports_once`, `test_with_soundsource_no_tap`, `test_soundsource_starts_while_ducking`, `test_gap_between_question_and_answer_holds`, `test_new_watch_does_not_restore_while_speaking`, `test_lines_of_the_path_go_through_the_round`, `test_back_reports_only_after_ducking` |
| `Ruhend`: `test_wache_wuenscht_nie_daempfen`, `test_keine_zeile_zu_den_kurzbefehlen_und_kein_daempfen`, `test_sicherung_wird_selten_zurueckgestellt` | `test_watch_never_wishes_duck`, `test_no_line_about_the_shortcuts_and_no_ducking`, `test_backup_is_restored_rarely` |
| `Kurzbefehle`: `test_plists_lassen_sich_schreiben`, `test_schleifen_und_bedingung_sind_geschlossen`, `test_setzen_nur_mit_wert_und_ohne_getsource`, `test_ausgabe_mit_kopfzeile`, `test_bezeichner_von_soundsource`, `test_ausgabe_lesen`, `test_kennungen_in_nfc`, `test_lesen_wiederholt_und_gibt_auf`, `test_punkt_im_namen`, `test_ausgabe_nur_ueber_datei` | `test_plists_can_be_written`, `test_loops_and_condition_are_closed`, `test_set_only_with_value_and_without_getsource`, `test_output_with_header_line`, `test_identifiers_of_soundsource`, `test_output_parse`, `test_ids_in_nfc`, `test_read_repeats_and_gives_up`, `test_dot_in_the_name`, `test_output_only_through_a_file` |
| `SoundSource`: `test_ziele`, `test_ziele_aus_der_sicherung`, `test_daempfen_und_zurueck`, `test_sicherung_vor_dem_setzen`, `test_zweites_daempfen_sichert_nicht_neu`, `test_rc_von_setzen_zaehlt_nicht_die_pruefung_schon`, `test_verlorenes_lesen_setzt_nichts`, `test_nur_nach_pruefung_aus_der_sicherung`, `test_pausierte_quelle_bleibt_gesichert`, `test_nutzer_hat_regler_bewegt`, `test_beschreibung_fuer_pruefen`, `test_kaputte_sicherung_ist_leer` | `test_targets`, `test_targets_from_the_backup`, `test_duck_and_back`, `test_backup_before_setting`, `test_second_ducking_does_not_back_up_anew`, `test_rc_of_set_does_not_count_the_verification_does`, `test_lost_read_sets_nothing`, `test_out_of_the_backup_only_after_verification`, `test_paused_source_stays_backed_up`, `test_user_moved_the_slider`, `test_description_for_check`, `test_broken_backup_is_empty` |
| `Weg`: `test_ohne_laufendes_soundsource_kein_aufruf`, `test_daempfen_halten_zurueck`, `test_ohne_soundsource_kein_aufruf`, `test_ohne_kurzbefehle_kein_aufruf`, `test_regler_100_ohne_aufruf`, `test_stimme_wechselt_beim_sprechen`, `test_nachholen_alle_fuenf_sekunden_bis_zum_aufgeben`, `test_fehlerzaehler`, `test_fehler_wartet_vor_dem_naechsten_versuch`, `test_faden_folgt_dem_juengsten_wunsch`, `test_beenden_bricht_laufenden_aufruf_ab` | `test_without_running_soundsource_no_call`, `test_duck_hold_back`, `test_without_soundsource_no_call`, `test_without_shortcuts_no_call`, `test_slider_100_without_call`, `test_voice_changes_while_speaking`, `test_catch_up_every_five_seconds_until_giving_up`, `test_error_counter`, `test_error_waits_before_the_next_attempt`, `test_thread_follows_the_latest_wish`, `test_stop_aborts_a_running_call` |
| `Namen`: `test_namensregel`, `test_bundle_namen_aus_info_plist`, `test_verantwortlich`; `Endpfade`: `test_sperre_nehmen_wartet`, `test_abschliessen_stellt_zurueck` | `test_naming_rule`, `test_bundle_names_from_info_plist`, `test_responsible`; `test_lock_take_waits`, `test_finish_restores` |
| `Einrichten`: `test_einrichten`, `test_setzen_ohne_zugriff_auf_soundsource`, `test_ohne_spielendes_programm`, `test_schon_da_ohne_import`, `test_signieren_scheitert`, `test_import_bleibt_aus`, `test_lesen_antwortet_nicht` | `test_setup`, `test_set_without_access_to_soundsource`, `test_without_a_playing_program`, `test_already_present_without_import`, `test_signing_fails`, `test_import_does_not_happen`, `test_read_does_not_answer` |
| `Werte`: `test_staerke_und_faktor`, `test_zustand_kaputt_ist_none`; `EchteSperre`: `test_probe_und_zweite_wache`, `test_prozesspfade`, `test_soundsource_am_pfad_erkannt`, `test_wache_endet_ohne_schalter`, `test_ohne_leser_wird_trotzdem_zurueckgestellt`; `Kopplung`: `test_wort_feld_und_pid`, `test_app_ist_beim_mikrofon_ausgenommen` | `test_level_and_factor`, `test_broken_state_is_none`; `test_probe_and_second_watch`, `test_process_paths`, `test_soundsource_recognized_by_path`, `test_watch_ends_without_switch`, `test_restored_even_without_a_reader`; `test_word_field_and_pid`, `test_app_is_exempt_from_the_microphone` |
| live activities (since v0.44.0): module names `LIVE_AKTIVITAETEN_AUS`, `_live_vorgabe`; classes `RuhendLive`, `LiveAktivitaeten` (`schreiben(inhalt, mtime_ns)`, `self.pfad`): `test_werte`, `test_fehlt_oder_kaputt_gilt_als_an`, `test_drei_zustaende`, `test_liest_nur_nach_neuem_zeitstempel`, `test_soundsource_daempft_braucht_beides`; in `Weg` `test_schalter_fuer_live_aktivitaeten_wechselt`; locals `nr`, `aus`, `live` (key `"aus"`), `laeufe` | `LIVE_ACTIVITIES_OFF`, `_live_default`; `RestingLive`, `LiveActivities` (`write(content, mtime_ns)`, `self.path`): `test_values`, `test_missing_or_broken_counts_as_on`, `test_three_states`, `test_reads_only_after_a_new_timestamp`, `test_soundsource_ducks_needs_both`; `test_switch_for_live_activities_changes`; `nr`, `off`, `live` (key `"off"`), `runs` |
| since v0.62.0: `daempfen.py` `PAUSE_VON_HAND`; `test_still_in_jeder_pause_des_dienstes`; local `feld` | `duck.py` `PAUSE_BY_HAND`; `test_silent_in_every_pause_of_the_service`; `field` |
| locals and sample values: `halter`, `zustand`, `ausnehmen`, `an`, `weg`, `zustaende`, `gesichert`, `gesehen`, `satz`, `bauen`, `offen`, `bezeichner`, `benutzt`, `bekannt`, `ersetzen`, `nachschlagen`, `lauf`, `aufrufe`, `abgebrochen`, `beginn`, `pfade`, `zustaendig`, `alt`, `neu`, `schlaefe`, `signiert`, `einzig`, `erwartet`, `quelle`, `wort`, `spielt`; `kaputt`, `fehlt`, `Probe`/`Kurz`/`Lang Name`, `/Nirgends/`, `/Programme/`; temp prefix `daempfen`, directory `kurzbefehle` | `holder`, `state`, `exempt`, `on`, `path`, `states`, `backed_up`, `seen`, `sentence`, `build`, `pending`, `identifier`, `used`, `known`, `replace`, `lookup`, `run`, `calls`, `aborted`, `begin`, `paths`, `in_charge`, `old`, `new`, `sleeps`, `signed`, `single`, `expected`, `source`, `word`, `playing`; `broken`, `missing`, `Sample`/`Short`/`Long Name`, `/Nowhere/`, `/Programs/`; `duck`, `shortcuts` |

### `tools/speech_service.py`

| Stimmwerk | voicemill |
|---|---|
| `SCRIPT`, `DEFAULT_SOCKET`, `DEFAULT_LOG`, `DEFAULT_TEMPO`, `LIMIT_DB` | unchanged |
| `CACHE_ORDNER`, `LOG_ORDNER`, `AUSGABE_NAME` (since v0.24.0) | `CACHE_DIR`, `LOG_DIR`, `OUTPUT_NAME` |
| `ausgabe_waehlen()`; local `wert` | `choose_output()`; `value` |
| `LEERLAUF` | `IDLE` |
| `LEERLAUF_NAME` | `IDLE_NAME` |
| `LEERLAUF_MIN` | `IDLE_MIN` |
| `START_WARTEN` | `START_WAIT` |
| `BEENDEN_WARTEN` | `QUIT_WAIT` |
| `KERN_RUHE` | `CORE_REST` |
| `LIMIT_VORAUS`, `LIMIT_RUECKGANG` | `LIMIT_LOOKAHEAD`, `LIMIT_RELEASE` |
| `kern_version()` | `core_version()` |
| `anheben()` | `amplify()` |
| `_tempo_gemeldet` | `_tempo_reported` |
| `Dienst.version`, `atem`, `attenuate`, `_kern_ersetzt()`, `_atem_laden()`; in `_sprechen()` (since v0.27.0) local `atemzuege` | `Service.version`, `breath`, `attenuate`, `_core_replaced()`, `_breath_load()`; `breaths` |
| `dienst_starten(warten=)` | `service_start(wait=)` |
| locals of `anheben()`: `noetig`, `voraus`, `breit`, `fenster`, `huelle`, `summe`, `mittel` | `needed`, `lookahead`, `padded`, `window`, `envelope`, `total`, `mean` |
| `WSOLA_RAHMEN`, `WSOLA_SUCHE`, `wsola()` | `WSOLA_FRAME`, `WSOLA_SEARCH`, `wsola()` |
| locals of `wsola()`: `rahmen`, `halb`, `suche`, `fenster`, `laenge`, `anzahl`, `versatz`, `vorige`, `stelle`, `vorbild`, `bereich` | `frame`, `half`, `search`, `window`, `length`, `count`, `offset`, `previous`, `position`, `template`, `area` |
| `Dienst.zustand_datei()`, `_zustand_melden()`; locals `zustand`, `ziel`, `neu` | `Service.state_file()`, `_state_report()`; `state`, `target`, `new` |
| argparse dest `vorstart` | `prestart` |
| `MIN_SATZ` | `MIN_SENTENCE` |
| `PAUSE_SATZ` | `PAUSE_SENTENCE` |
| `PAUSE_ABSATZ` | `PAUSE_PARAGRAPH` |
| `MAX_ANFRAGE` | `MAX_REQUEST` |
| `MAX_LAUTER` | `MAX_LOUDER` |
| `LIEFERN_TIMEOUT` | `DELIVER_TIMEOUT` |
| `DATEI_ORDNER` | `FILE_DIR` |
| `DATEI_ALTER` | `FILE_AGE` |
| `LETZTE_PCM` | `LAST_PCM` |
| `STUMM` | `MUTE` |
| `SPERRE` | `LOCK` |
| `SPERRE_HALTER` | `LOCK_HOLDER` |
| `SPERRE_ALTER` | `LOCK_AGE` |
| `SPERRE_RUNDE` | `LOCK_ROUND` |
| `_TYPNAME` | `_TYPE_NAME` |
| `socket_pfad()` | `socket_path()` |
| `konfig_pfad()` | `config_path()` |
| `_aus_konfig()` | `_from_config()` |
| `_ohne_kommentar()` | `_strip_comment()` |
| `leerlauf_vorgabe()` | `idle_default()` |
| `stuecke()` | `chunks()` |
| `text_mit_ansage()` | `text_with_announcement()` |
| `stimmen()` | `voices()` |
| `filterkette()` | `filter_chain()` |
| `nachbearbeiten()` | `postprocess()` |
| `_feld()` | `_field()` |
| class `Auftrag` | `Job` |
| `Auftrag.text`, `stimme`, `tempo`, `mit_atem`, `runde`, `lauter`, `quelle`, `ansage`, `eingang`, `fertig`, `abbruch`, `ergebnis`, `ziel`, `wartet`, `vorbei()` | `text`, `voice`, `tempo`, `keep_breath`, `round`, `louder`, `source`, `announce`, `received`, `done`, `abort`, `result`, `target`, `waiting`, `over()` |
| class `Dienst` | `Service` |
| `Dienst.pfad`, `leerlauf`, `auftraege`, `runde`, `zustand`, `fehler`, `ladezeit`, `letzter`, `spricht`, `aktiv`, `ende`, `player`, `aktuell`, `letzte_quelle`, `_gestoppt`, `_player_sperre`, `_sperre` | `path`, `idle`, `jobs`, `round`, `state`, `error`, `load_time`, `last`, `speaking`, `active`, `end`, `player`, `current`, `last_source`, `_stopped`, `_player_lock`, `_lock` |
| `Dienst.laufen()`, `_leerlauf_vorbei()`, `_verbindung()`, `_bearbeiten()`, `_liefern()`, `_stoppen()`, `_uebernehmen()`, `_sprecher()`, `_sprechen()`, `_sperre_nehmen()`, `_ausgeben()` | `run()`, `_idle_over()`, `_connection()`, `_handle()`, `_deliver()`, `_stop()`, `_take()`, `_speaker()`, `_speak()`, `_lock_take()`, `_output()` |
| `pcm()` | `pcm()` |
| `letzte_schreiben()` | `last_write()` |
| `_haengenden_beenden()` | `_end_hung()` |
| `_pcm_senden()` | `_pcm_send()` |
| `_zeile_lesen()` | `_read_line()` |
| `_erreichbar()` | `_reachable()` |
| `ende_abwarten()` | `await_end()` |
| `senden()` | `send()` |
| `empfangen()` | `receive()` |
| `datei_schreiben()` | `file_write()` |
| `dienst_starten()` | `service_start()` |
| logger `"sprechdienst"` | `"speech_service"` |
| argparse dest `stimme`, `lauter`, `mit_atem`, `warten`, `liefern`, `datei`, `stopp`, `beenden`, `dienst`, `quelle`, `sonst_aktuell`, `ansage`, `leerlauf` | `voice`, `louder`, `keep_breath`, `wait`, `deliver`, `file`, `stop`, `quit`, `serve`, `source`, `else_current`, `announce`, `idle` |
| Windows (since v0.29.0): `WINDOWS`, `ADRESSE_VERSUCHE`, `adresse_pfad()`, `_adresse_lesen()`, `_adresse_schreiben()`, `verbinden()`, `_anfrage_zeile()`, `_dienst_prozess()` | `WINDOWS`, `ADDRESS_ATTEMPTS`, `address_path()`, `_address_read()`, `_address_write()`, `connect()`, `_request_line()`, `_service_process()` |
| `Dienst.modell`, `token`, `_server_oeffnen()`, `_token_passt()`, `_rechenweg_tot()` | `Service.model`, `token`, `_server_open()`, `_token_matches()`, `_compute_path_dead()` |
| history (since v0.30.0): `VERLAUF_SKRIPT`, `VERLAUF_GEMERKT`, `ANSAGE_PROJEKT`, `fremden_auftrag_merken()` | `HISTORY_SCRIPT`, `HISTORY_NOTED`, `ANNOUNCE_PROJECT`, `note_foreign_job()` |
| locals of the new functions: `adresse`, `ziel`, `neu`, `ort`, `befehl`, `projekt`, `modul`, `datei` | `address`, `target`, `new`, `place`, `command`, `project`, `module`, `file` |
| mute with a deadline (since v0.34.0): `_stumm()`; local `frist`; constant `VERLAUF_QUELLE` (since v0.31.0) | `_muted()`; `deadline`; `HISTORY_SOURCE` |
| priority (since v0.33.0): `VORRANG`, `FORTSETZUNG`, `NORMAL`, `ABLAUF_RUNDE`, `_ansage_faellig()`, `plan_mit_ansage()`, class `Warteschlange` (`_zaehler`) | `PRIORITY`, `CONTINUATION`, `NORMAL`, `DRAIN_ROUND`, `_announcement_due()`, `plan_with_announcement()`, `JobQueue` (`_counter`) |
| `Auftrag.vorrang`, `fortsetzung`, `plan`, `angehalten`, `beginn`, `stufe`, `nummer`; `Dienst._vorrang_wartet()`, `_anhalten()`, `_ablaufen()`; argparse dest `vorrang` | `Job.priority`, `continuation`, `plan`, `paused`, `begin`, `level`, `number`; `Service._priority_waiting()`, `_pause()`, `_drain()`; `priority` |
| locals of the priority: `wartend`, `geordnet`, `zuruecknehmen`, `behalten`, `stueck`, `eigen`, `eingereiht`, `fortsetzung`, `ereignis`, `anhalten` (bool in `_ausgeben()`, `_ablaufen()`), `pause` (seconds), `vorab`, `werte`, `start`, `satz`, `absatzende` | `queued`, `ordered`, `take_back`, `keep`, `chunk`, `own`, `enqueued`, `continuation`, `event`, `may_pause` (`pause` is taken by the seconds of the pause), `pause`, `precomputed`, `values`, `start`, `sentence`, `paragraph_end` |
| volume and microphone pause (since v0.36.0, v0.37.0): `LAUTSTAERKE_RUNDE`, `MIKROFON_RUNDE`, `MIKROFON_PROZESSE`, `MIKROFON_ENTPRELLEN`, `MIKROFON_NACHLAUF`, `MIKROFON_HOECHSTENS`, `MIKROFON_HOECHSTENS_VORRANG`, `MIKROFON_WACH`, `MIKROFON_VERALTET`, `MIKROFON_VORAB`, `MIKROFON_SPERRE_FRIST`, `MIKROFON_SPERRE_RUNDE`, `MIKROFON_BLENDE_HOECHSTENS` | `VOLUME_ROUND`, `MICROPHONE_ROUND`, `MICROPHONE_PROCESSES`, `MICROPHONE_DEBOUNCE`, `MICROPHONE_RUN_ON`, `MICROPHONE_MAX`, `MICROPHONE_MAX_PRIORITY`, `MICROPHONE_AWAKE`, `MICROPHONE_STALE`, `MICROPHONE_AHEAD`, `MICROPHONE_LOCK_DEADLINE`, `MICROPHONE_LOCK_ROUND`, `MICROPHONE_FADE_MAX` |
| `_projekte_stand`; in `mit_lautstaerke` class `Player`, `_angewendet`; locals `pfad`, `info`, `kennung`, `inhalt`, `projekte`, `zeile`, `frist`, `tab`, `prozent`, `basis`, `ziel` | `_projects_state`; `Player`, `_applied`; `path`, `info`, `ident`, `content`, `projects`, `line`, `deadline`, `tab`, `percent`, `base`, `target` |
| `Auftrag.projekt`, `rest`, `wartet_seit` | `Job.project`, `rest`, `waiting_since` |
| `Dienst.geraetesperre`, `_zustand_sperre`, `plattform`, `mikrofon_abfrage`, `mikrofon_stand`, `mikrofon_bestaetigt`, `pause`, `pause_seit`, `mikrofon_belegt`, `_mikrofon_treffer`, `_pausiert`, `_eingereiht`, `_pause_wechsel`, `_geweckt`, `_abfrage_bitte`, `_abfrage_fertig` | `Service.device_lock`, `_state_lock`, `platform`, `microphone_query`, `microphone_state`, `microphone_confirmed`, `pause`, `pause_since`, `microphone_busy`, `_microphone_hit`, `_paused`, `_enqueued`, `_pause_change`, `_woken`, `_query_request`, `_query_done` |
| `Dienst._sprechendes_projekt()`, `_projekt_still()`, `_lautstaerke_setzen()`, `_lautstaerke_wache()`, `_mikrofon_an()`, `_mikrofon_status()`, `_mikrofon_laden()`, `_mikrofon_ignorieren()`, `_wache_aktiv(jetzt)`, `_mikrofon_wache()`, `_mikrofon_getroffen(namen, jetzt)`, `_pause_beginnen(namen)`, `_puffer_zuruecknehmen()`, `_pause_sperre_nehmen()`, `_pause_beenden(grund)`, `_mikrofon_haelt_an()`, `_pause_aufraeumen()`, `_zurueckstellen()`; `_anhalten(…, grund)` with value `"vorrang"` | `_speaking_project()`, `_project_silent()`, `_volume_set()`, `_volume_watch()`, `_microphone_on()`, `_microphone_status()`, `_microphone_load()`, `_microphone_ignore()`, `_watch_active(now)`, `_microphone_watch()`, `_microphone_hit_seen(names, now)`, `_pause_begin(names)`, `_buffer_take_back()`, `_pause_lock_take()`, `_pause_end(reason)`, `_microphone_holds()`, `_pause_clean_up()`, `_put_back()`; `_pause(…, reason)` with `"priority"` |
| locals of the microphone pause: `abfrage`, `geraet_lief`, `letzte_prozesse`, `letzter_treffer`, `frei`, `prozesse_bekannt`, `bitte`, `geraet`, `gefunden`, `puffer`, `sperre_puffer`, `klingt`, `latenz`, `warten`, `im_puffer`, `beendet`, `kopf`, `dauer`, `weg`, `verfallen`, `juengste`, `grenze`, `zurueck`, `vorhanden`, `pausiert`, `gesperrt`, `gehalten` | `query`, `device_ran`, `last_processes`, `last_hit`, `free`, `processes_known`, `request`, `device`, `found`, `buffer`, `buffer_lock`, `sounding`, `latency`, `wait`, `in_buffer`, `ended`, `head`, `duration`, `gone`, `expired`, `youngest`, `limit`, `back`, `available`, `paused`, `locked`, `held` |
| `_hook_modul()`, `fremden_auftrag_merken(…, projekt, still)` (returns the entry ID), `_fremd_still_vermerken(kennung)`, `projekte_befehl(args)`; locals `liste`, `frist_text`, `satz` | `_hook_module()`, `note_foreign_job(…, project, silent)`, `_foreign_silent_note(entry_id)`, `projects_command(args)`; `entries`, `deadline_text`, `sentence` |
| `_haengenden_beenden(inhalt)`, `_fremden_player_beenden(inhalt)`, class `Geraetesperre` (`_lock`, `_datei`, `halter`, `nehmen(halter)`, `freigeben(halter)`; holder words `auftrag`, `pause`) | `_end_hung(content)`, `_foreign_player_end(content)`, `DeviceLock` (`_lock`, `_file`, `holders`, `take(holder)`, `release(holder)`; `job`, `pause`) |
| `empfangen(anfrage, ausgabe, gezaehlt)`; argparse dest `projekte`, `projekt_stumm`, `projekt_laut`, `projekte_laut`; in `main()` `projekt`, `kennung`, `gezaehlt`, `rc` | `receive(request, output, counted)`; `projects`, `project_mute`, `project_unmute`, `projects_unmute`; `project`, `entry_id`, `counted`, `rc` |
| stock and chain (since v0.42.0, v0.43.0), locals: `genommen` (`nachbearbeiten`), `stelle`, `davor`, `danach`, `vorn`, `teile`, `vorlauf` (`_plan_mit_vorrat`), `kennung`, `ton`, `teile` (`_festes_stueck`), `grund` (`_vorrat_ablegen`, `_start_grund`), `roh`, `weg` (`_ausgeben`), `zeile`, `werte`, `name`, `zeit` (`_ende`, `_eingang_melden`), `senden_ms`, `info`, `m`, `block`, `dac`, `jetzt`, `mono`, `basis`, `stille` (`_player_messung`), `erster`, `stream`, `rate`, `sd` (`Player.start_stream`), `kette`, `neu_gestartet` (`main()`), `treffer` (`_stille_ms`), `wert`, `ms` (`_kette_lesen`); argparse dest `fest` | `taken`, `position`, `before`, `after`, `front`, `parts`, `lead_in`, `key`, `sound`, `parts`, `reason`, `raw`, `path`, `line`, `values`, `name`, `moment`, `send_ms`, `info`, `m`, `block`, `dac`, `now`, `mono`, `base`, `silence`, `first`, `stream`, `rate`, `sd`, `chain`, `newly_started`, `hits`, `value`, `ms`; `fixed` |
| log messages: `Vorrat: fester Teil nicht im Text`, `Vorrat: Stimme %s nicht lesbar`, `Vorrat: %.40s nicht abgelegt, anders gerechnet`, `… nicht abgelegt: %s`, `… abgelegt` | `Stock: fixed part not in the text`, `Stock: voice %s not readable`, `Stock: %.40s not stored, computed differently`, `… not stored: %s`, `… stored` |
| locals of `stream_possible()`: `stand`, `teile`; of `BlockStream._part()`: `von`, `fenster`, `versatz`, `laut`, `gleich`, `teil` | `version`, `parts`; `start`, `window`, `offset`, `loud`, `same`, `part` |
| in `_speak()` (since v0.45.0): `strom` (bool), `faktor`, `gerechnet_s`; in `_stream()`: `g`, `strom` (the `Strom`), `grenze`, `eintrag`, `alle`, `pausiert`, `entgleist`, `erzeuger`, `block`, `teile`, `vorn` | `stream`, `factor`, `computed_s`; `g`, `block_stream`, `limit`, `entry`, `everything`, `paused`, `derailed`, `generator`, `block`, `parts`, `front` |
| in `_pause()` (since v0.45.0): `im_puffer`, `weg`, `teile`; in `_supersede()`: `quelle`, `zeit`, `getroffen`, `kandidaten`, `aktuell` | `in_buffer`, `gone`, `parts`; `source`, `moment`, `hit`, `candidates`, `current` |
| in `_output_failed()`: `seit`; in `_output_opened()`: `war_gestoert`; in `_portaudio_restart()`: `ergebnis`, inner `neu()`, `thread`, `name` | `since`; `was_failing`; `result`, `restart()`, `thread`, `name` |
| in `log_rotate()`: `sperrdatei`, `aelter`; in `_log_detach()`: `kopie` | `lock_file`, `older`; `copy` |
| log messages since v0.45.0: `%d Auftrag/Aufträge mit Vorrang derselben Quelle abgelöst`, `Tonausgabe gestört: …`, `Tonausgabe wieder da nach %d …`, `Stream nicht geöffnet (%s), PortAudio startet neu`, `PortAudio antwortet nach %g s nicht; …`, `PortAudio nicht neu gestartet: %s`, `PortAudio neu gestartet in %d ms, Ausgabe %s`, `Stück entgleist, Strom abgebrochen: %.80s`, `Modell geladen in %.1f s, Streaming an\|aus`, `%s nicht gekürzt: %s`; error `abloesen darf nicht negativ sein` | `%d priority job(s) of the same source superseded`, `Audio output failing: …`, `Audio output back after %d …`, `Stream not opened (%s), PortAudio restarts`, `PortAudio does not answer after %g s; …`, `PortAudio not restarted: %s`, `PortAudio restarted in %d ms, output %s`, `Chunk derailed, stream aborted: %.80s`, `Model loaded in %.1f s, streaming on\|off`, `%s not rotated: %s`; `supersede must not be negative` |
| log messages since v0.51.0: `%d Auftrag/Aufträge derselben Quelle abgelöst` (before: `… mit Vorrang derselben Quelle …`), `Projekt %s ist nicht im Solo, Auftrag verworfen`, `… nicht angenommen`, `… in der Warteschlange verworfen`, `Stimme %s mit Haltungen: %s`, `Pegel der Stimme %s nicht messbar: %s`, `Solo nicht schreibbar: %s`; error `abloesen und zwischen dürfen nicht negativ sein` | `%d job(s) of the same source superseded`, `Project %s is not in the solo, job dropped`, `… job not accepted`, `… job dropped in the queue`, `Voice %s with manners: %s`, `Level of the voice %s cannot be measured: %s`, `Solo not writable: %s`; `supersede and interim must not be negative` |
| `_fremd_still_vermerken(kennung, grund)` (since v0.51.0 with the reason) | `_foreign_silent_note(entry_id, reason)` |
| locals since v0.51.0 in `_k_bewertung()` and `lautheit()` | `denominator`, `numerator`, `high`, `band`, `shelf`, `high_pass`, inner `filter_()`; `spectrum`, `block`, `step`, `total`, `begin`, `power`, inner `lufs()` |
| locals since v0.51.0 in `_abloesen()`, `_uebernehmen()`, `_projekt_still()`, `_ausgeben()`, `_angleichen()`, `main()` | `only_interim`; `expired`; `reason`; `recording`, `choice`, `correction`; `target`, `actual`; `with_origin`, `origin`, `solo_rc`, `interim` |
| since v0.54.0 to v0.57.0, locals: `ergebnis_datei`, `ergebnis_id`, `nur_erfolg`, `ergebnis_ab` (`_bearbeiten`), `grenze` (`_abloesen`, `_uebernehmen`), `gefunden`, `leser` (`_ergebnis_abwarten`), `groesse`, `gesucht`, `nachricht`, `inhalt` (`ErgebnisLeser`), `schluss` (`_liefern`), `kopf`, `ton` (`ganz_holen`), `rest` (`main`, `lieferung`) | `result_file`, `result_id`, `success_only`, `result_from`; `limit`; `found`, `reader`; `size`, `wanted`, `msg`, `content`; `final`; `header`, `sound`; `rest` |
| locals of the supervision and of loading the audio output (since v0.55.0, v0.57.0): `ich`, `fertig`, `puffer` (`Player`), `player_frei`, `steht`, `seit`, inner `laden()`, `lokale`, `weg`, `grund`, `bleibt`, `stand`, `haengt`, `aufrufe`, `block`, `letzter`, `gemeldet`, `befund`, `alle`, `laufend`, `offen`, `frueher`, `jetzt`, `datei`, `inhalt`, `erholt`, `auftraege` | `me`, `done`, `buffer`, `player_free`, `hanging`, `since`, `load()`, `local`, `gone`, `reason`, `stays`, `state`, `hung`, `calls`, `block`, `last`, `reported`, `finding`, `everything`, `running`, `open_ones` (`open` is a builtin), `earlier`, `now`, `file`, `content`, `recovered`, `jobs` |
| locals of the vocal sounds (since v0.55.0): `teile`, `teil`, `danach`, `saetze`, `name`, `ton`, `zahl`, `absatzende`, `pause` (`_mit_lauten`), `gesprochen`, `ist_laut`, `nach_laut`, `kurz` (`_ausgeben`) | `parts`, `part`, `after`, `sentences`, `name`, `sound`, `count`, `paragraph_end`, `pause`; `spoken`, `is_vocal`, `after_vocal`, `short` |
| log messages since v0.54.0: `Transkript nicht lesbar (%s), Auftrag %d spielt zu Ende`; `Dienst steht seit %d s (%s), %d Auftrag/Aufträge offen; Mitschnitt, dann Neustart`; `Der Aufruf kam doch zurück, kein Neustart`; `Nachfolger gestartet, %d Auftrag/Aufträge übergeben`; `Vorgänger hing, %d Auftrag/Aufträge übernommen`; `Schon %d Neustarts in %g min, der nächste Auftrag startet den Dienst`; `Tonausgabe geladen, lokale Aufträge laufen`; `Füllsatz nicht abtrennbar, ohne ihn: %.40s`; `Ton unvollständig: …`; `Dienst mit Ladefehler beendet, neuer Versuch`; `… %.0f s ohne Tonausgabe verfallen` | `Transcript not readable (%s), job %d plays to the end`; `Service stands still for %d s (%s), %d job(s) open; trace, then restart`; `The call returned after all, no restart`; `Successor started, %d job(s) handed over`; `Predecessor hung, %d job(s) taken over`; `Already %d restarts in %g min, the next job starts the service`; `Audio output loaded, local jobs run`; `Filler sentence cannot be cut off, without it: %.40s`; `Audio incomplete: …`; `Service with a load error ended, new attempt`; `Job expired after %.0f s without audio output` |
| output device (since v0.62.0): `AUSGABE_RUNDE`, `AUSGABE_RUHE`, `AUSGABE_FRISCH`, `AUSGABE_WARTEN`; `ausgabe_wunsch()`, class `KeinKopfhoerer`, class `Ausgabestand` (`geraet`, `seit`, `gelesen`), `_geraet_schluessel(geraet)` | `OUTPUT_ROUND`, `OUTPUT_REST`, `OUTPUT_FRESH`, `OUTPUT_WAIT`; `output_wish()`, `NoHeadphones`, `OutputState` (`device`, `since`, `read`), `_device_key(device)` |
| `Dienst.kopfhoerer_abfrage`, `_ausgabe_stand`, `_ausgabe_offen`; `_kopfhoerer_laden()`, `_nur_kopfhoerer()`, `_ausgabe_lesen()`, `_ausgabe_wache()`, `_ausgabe_frisch()`, `_kopfhoerer_status()`, `_ausgabe_folgen()`, `_kopfhoerer_still(auftrag)`, `_ausgabe_pruefen()`, `_ohne_kopfhoerer_beenden(auftrag, grund)`, `_portaudio_starten()` | `Service.headphones_query`, `_output_state`, `_output_open`; `_headphones_load()`, `_headphones_only()`, `_output_read()`, `_output_watch()`, `_output_fresh()`, `_headphones_status()`, `_output_follow()`, `_headphones_silent(job)`, `_output_check()`, `_without_headphones_end(job, reason)`, `_portaudio_start()` |
| player (since v0.62.0): `pruefen`, `bloecke`, `beendet`, `nach_ende`; `Dienst._abriss_aufraeumen()` | `check`, `blocks`, `ended`, `after_end`; `Service._broken_off_clean_up()` |
| pause by hand (since v0.62.0): `Dienst.pause_gruende`, `hand_seit`, `_hand_wechsel`; `_hand_zeiten()`, `_hand_status()`, `_hand_schalten(aktion)`, `_hand_ablaufen()`, `_ist_gestoppt(auftrag)`, `_verfallen_lassen(weg, verfallen, wobei, vermerken)`, `_stoppen_gesperrt(quelle, sonst_aktuell, verworfen)`; `_pause_beenden(anlass, grund)`; `pause_befehl(aktion)`, `_still_vermerken(auftrag, grund)`, `VERLAUF_KENNUNG`, `Auftrag.verlauf_kennung` | `Service.pause_reasons`, `hand_since`, `_hand_change`; `_hand_times()`, `_hand_status()`, `_hand_switch(action)`, `_hand_expire()`, `_is_stopped(job)`, `_let_expire(gone, expired, circumstance, note)`, `_stop_locked(source, else_current, dropped)`; `_pause_end(occasion, reason)`; `pause_command(action)`, `_silent_note(job, reason)`, `HISTORY_ID`, `Job.history_id` |
| foreign voice (since v0.61.0): `Dienst.stimme_pruefen`, `_stimme_ausgenommen`, `_stimme_vektoren`, `_stimmen_mitte`; `_stimme_fremd(model, auftrag, audio, ref_audio)`, `_stimme_ausnehmen(auftrag, satz)`, `_bloecke(…)`, `_am_stueck(…)` | `Service.check_voice`, `_voices_exempt`, `_voice_vectors`, `_voices_mean`; `_voice_foreign(model, job, audio, ref_audio)`, `_voice_exempt(job, sentence)`, `_blocks(…)`, `_in_one_piece(…)` |
| locals since v0.61.0: `abfrage`, `fehlte`, `fehlt`, `gescheitert`, `stand`, `alt`, `gleich`; `zeiten`, `offen`, `fragen`, `an`, `soll`, `juengste`, `schluessel`, `bleiben`, `bleibt`; `aehnlich`, `eigen`, `ist`, `genug`, `vorn`, `erzeuger`, `leer`, `fremd`, `neu` | `query`, `was_missing`, `missing`, `failed`, `state`, `old`, `same`; `times`, `open_ones`, `questions`, `on`, `wanted`, `youngest`, `key`, `stay`, `stays`; `similar`, `own`, `actual`, `enough`, `front`, `generator`, `empty`, `foreign`, `new` |
| since v0.65.0: `_fremder_player()`, `pause_befehl(aktion, als_json)`, inner `ende(rc, satz, pause, grund)` | `_foreign_player()`, `pause_command(action, as_json)`, `end(rc, sentence, pause, reason)` |
| since v0.66.0, selected text: `_stumm_stand()`, `_schweigt(auftrag)`, `_ton(eintrag)`, `_nachhoeren_beenden()`; `Auftrag.markiert`, `stumm_stand`, `nach_vorrang`; `Dienst._markiert`, `_markiert_seit`, `_markiert_wechsel`, `_annahme(auftrag, warten, **felder)`, `_nach_ladefehler_leeren()`, `_markiert_offen()`, `_markiert_annehmen(auftrag, warten, vom_vorgaenger)`, `_markiert_stoppen()`, `_markiert_platz_beenden()`, `_markiert_sperre_freigeben()`, `_mikrofon_belegt_jetzt()` (inner `fragen()`), `_abbrechen_gesperrt(auftrag)`, `_auftrag_beenden(auftrag)`, `_klingende_beenden()`; parameters `vom_vorgaenger` (`_bearbeiten`), `neu`, `alt` (`_pause_beginnen`) | `_mute_state()`, `_kept_silent(job)`, `_audio(entry)`, `_missed_end()`; `Job.selected`, `mute_state`, `after_priority`; `Service._selected`, `_selected_since`, `_selected_change`, `_acceptance(job, wait, **fields)`, `_empty_after_load_error()`, `_selected_open()`, `_selected_accept(job, wait, from_predecessor)`, `_selected_stop()`, `_selected_room_end()`, `_selected_lock_release()`, `_microphone_busy_now()` (`ask()`), `_abort_locked(job)`, `_job_end(job)`, `_sounding_end()`; `from_predecessor` (`_handle`), `new`, `old` (`_pause_begin`) |
| since v0.66.0, locals: `nur_markiert`, `bekannt`, `antwort`, `abfrage`, `laeuft`, `gefunden`, `hand`, `klang` | `only_selected`, `known`, `answer`, `query`, `running`, `found`, `hand`, `sounded` |
| since v0.66.1: `ErgebnisLeser._neu_genug(eintrag, fehler)`, local `vorlauf` | `ResultReader._new_enough(entry, error)`, `lead` |
| since v0.67.0: `Dienst._laute_plan(auftrag, text, weiter)`; locals `teile`, `teil`, `ernst`, `folgt`, `stueck`, `texte` (`_mit_lauten`) | `Service._vocals_plan(job, text, more)`; `parts`, `part`, `serious`, `follows`, `chunk`, `texts` (`_with_vocals`) |

### `integrations/claude-code/claude_speak.py`

| Stimmwerk | voicemill |
|---|---|
| `REPO`, `COMMAND`, `COMMAND_ARGS`, `LOG_FORMAT`, `TEMPO`, `TIMEOUT`, `PLAYER`, `HOOKS` | unchanged |
| `EINSCHALTEN` | `TURN_ON` |
| `BESTAETIGEN` | `CONFIRM` |
| `START_KENNUNG` | `START_MARKER` |
| `VORSPANN` | `PREAMBLE` |
| `DATEI_ABSCHNITT` | `FILE_SECTION` |
| `DATEI_BESTAETIGEN` | `FILE_CONFIRM` |
| `KNAPP` | `BRIEF` |
| `WAS_SONST` | `ALSO_APPLIES` |
| `VORSPANN_DATEI` | `PREAMBLE_FILE` |
| `SPRECHEN_EINGABE` | `SPEAK_INPUT` |
| `SCHALTER` | `SWITCHES` |
| `MODUS_HALTEN` | `MODE_KEEP` |
| `HINWEISE` | `NOTICES` |
| `RUECKFRAGE` | `QUESTION` |
| `ERSATZ` | `FALLBACK` |
| `SPRECHEN_COMMAND` | `SPEAK_COMMAND` |
| `LOG_ZEIT` | `LOG_TIME` |
| `MARKE` | `MARKER` |
| `STIMME` | `VOICE` |
| `LAUTER` | `LOUDER` |
| `SSH_OPTIONEN` | `SSH_OPTIONS` |
| `STOPP_TIMEOUT` | `STOP_TIMEOUT` |
| `TASTE_QUELLE` (value `tastenkuerzel`) | `KEY_SOURCE` (value `keyboard-shortcut`) |
| `OBERGRENZE_GRUND` | `LIMIT_BASE` |
| `OBERGRENZE_JE_ZEICHEN` | `LIMIT_PER_CHAR` |
| `NACHLAUF` | `RUN_ON` |
| `STOPPWORTE` | `STOP_WORDS` |
| `NUR_MACOS` | `MACOS_ONLY` |
| `HIER` (value `hier`) | `HERE` (value `here`) |
| `LEERLAUF_MAX` | `IDLE_MAX` |
| `ERKENNUNG_TIMEOUT` | `DETECT_TIMEOUT` |
| `LEERLAUF` (shell command) | `IDLE` |
| `FERN_PATH` | `REMOTE_PATH` |
| `SPIELER_WAHL` | `PLAYER_CHOICE` |
| `SPERRE_DATEI` | `LOCK_FILE` |
| `LETZTE_PCM` | `LAST_PCM` |
| `STUMM` | `MUTE` |
| `STUMM_RC` | `MUTE_RC` |
| `SPERRE_ALTER` | `LOCK_AGE` |
| `SPERRE_PY` | `LOCK_PY` |
| `SPERRE_DA` | `LOCK_AVAILABLE` |
| `FERN_STUMM` | `REMOTE_MUTE` |
| `FERN_PLAYER` | `REMOTE_PLAYER` |
| `STOPP_PY` | `STOP_PY` |
| `FERN_STOPP` | `REMOTE_STOP` |
| `FERN_STUMM_AN` | `REMOTE_MUTE_ON` |
| `FERN_STUMM_AUS` | `REMOTE_MUTE_OFF` |
| `FERN_STUMM_LESEN` | `REMOTE_MUTE_READ` |
| `FERN_PLAYER_NAME` | `REMOTE_PLAYER_NAME` |
| `HOOKS_NOETIG` | `HOOKS_REQUIRED` |
| `KONFIG_NAMEN` | `CONFIG_NAMES` |
| `LEERLAUF_DIENST` | `IDLE_SERVICE` |
| `VERGLEICH` | `COMPARISON` |
| `AUS_DATEI` | `FROM_FILE` |
| `ZUG_FENSTER` | `TURN_WINDOW` |
| `GESPROCHEN_HINWEIS` (value `hinweis`) | `SPOKEN_NOTICE` (value `notice`) |
| `GESPROCHEN_STOP` (value `stop`) | `SPOKEN_STOP` (value `stop`) |
| `FERN_BIN` | `REMOTE_BIN` |
| `DATEI_ALTER` | `FILE_AGE` |
| `WINDOWS`, `OHNE_RECHNER_WINDOWS`, `LEERLAUF_WIN_PY` (since v0.25.0; inside: fields `groesse`, `zeit`, local `jetzt`), `_ROHRE` | `WINDOWS`, `NO_COMPUTER_WINDOWS`, `IDLE_WIN_PY` (`size`, `moment`, `now`), `_PIPES` |
| `_rohr(zum_kind)`; locals `richtung`, `eigen`, `kind`, `datei` | `_pipe(to_child)`; `direction`, `own`, `child`, `file` |
| `_popen(befehl, **optionen)`; locals `eigene`, `fremde`, `prozess` | `_popen(command, **options)`; `own`, `foreign`, `process` |
| `_ausfuehren(befehl, eingabe, frist)`; locals `aus`, `fehler` | `_execute(command, payload, deadline)`; `out`, `error` |
| `_spielt_pfad()` (file `spielt`), `_sperren(datei)`, `_hintergrund()`, `_gruppe_beenden(pid)`, `_spielt_beenden()`; local `startzeit` | `_playing_path()` (file `playing`), `_lock(file)`, `_background()`, `_group_end(pid)`, `_playing_end()`; `start_time` |
| `_durchreichen(quelle, ziel)`, inner `reichen()` | `_pass_through(source, target)`, `pass_on()` |
| `_startzeit(pid)`; locals `kernel`, `griff`, `zeiten`, `z`; `_ich()` | `_start_time(pid)`; `kernel`, `handle`, `times`, `t`; `_me()` |
| `_im_hook(pfad)`, `utf8_unter_windows()`; local `strom`, `suchpfad` | `_in_hook(path)`, `utf8_on_windows()`; `stream`, `search_path` |
| logger `"claude_sprechen"` | `"claude_speak"` |
| `gesprochener_text()` | `spoken_text()` |
| `regeln()` | `rules()` |
| `_erstes_wort()` | `_first_word()` |
| `_modus_wort()` | `_mode_word()` |
| `modus_aus_eingabe()` | `mode_from_input()` |
| `schalter_aus_eingabe()` | `switch_from_input()` |
| `_modus_pfad()` | `_mode_path()` |
| `_alte_wegraeumen()` | `_clear_old()` |
| `modus_schreiben()` | `mode_write()` |
| `modus_lesen()` | `mode_read()` |
| `modus()` | `mode()` |
| `gespraechsmodus()` | `conversation_mode()` |
| `pausiert()` | `paused()` |
| `protokollieren()` | `log_line()` |
| `projekt()` | `project()` |
| `ansage()` | `announcement()` |
| `stimmen_paare()` | `voice_pairs()` |
| `vorhandene_stimmen()` | `available_voices()` |
| `projekt_stimme()` | `project_voice()` |
| `sprechen_sh()` | `speak_sh()` |
| `aufrufen()` | `invoke()` |
| `entfernter_befehl()` | `remote_command()` |
| `_fern_pfad()` | `_remote_path()` |
| `_repo_unter_home()` | `_repo_under_home()` |
| `player_befehl()` | `player_command()` |
| `rechen_befehl()` | `compute_command()` |
| `geraete()` | `devices()` |
| `_leerlauf_befehl()` | `_idle_command()` |
| `geraet_waehlen()` | `choose_device()` |
| `zustand_ordner()` | `state_dir()` |
| `player_sperre()` | `player_lock()` |
| `_kennung()` | `_ident()` |
| `wiedergabe_starten()` | `playback_start()` |
| `abspielen()` | `play()` |
| `_weiterleiten()` | `_forward()` |
| `_warten()` | `_wait()` |
| `wiedergabe_stoppen()` | `playback_stop()` |
| `_gehoert_uns()` | `_is_ours()` |
| `ist_stoppwort()` | `is_stop_word()` |
| `_stopp_hier()` | `_stop_here()` |
| `stopp_geraete()` | `stop_devices()` |
| `fremd_stoppen()` | `stop_others()` |
| `ausgabe_stoppen()` | `output_stop()` |
| `taste_stopp()` | `key_stop()` |
| `nochmal()` | `replay()` |
| `datei_ordner()` | `file_dir()` |
| `_aus_settings()` | `_from_settings()` |
| `_datei_ablegen()` | `_file_store()` |
| `datei_befehl()` | `file_command()` |
| `stumm_seit()` | `muted_since()` |
| `_seit()` | `_since()` |
| `stumm_ziele()` | `mute_targets()` |
| `stumm_schalten()` | `mute_set()` |
| `taste_stumm()` | `key_mute()` |
| `sprechen_lassen()` | `speak_out()` |
| `hinweis()` | `notice()` |
| `marke_im_zug()` | `marker_in_turn()` |
| `_gesprochen_pfad()` | `_spoken_path()` |
| `gesprochen_merken()` | `spoken_record()` |
| `gesprochen_vergessen()` | `spoken_forget()` |
| `gesprochen_von()` | `spoken_by()` |
| `offene_marke()` | `open_marker()` |
| `konfig_pfad()` | `config_path()` |
| `konfig_lesen()` | `config_read()` |
| `_ohne_kommentar()` | `_strip_comment()` |
| `konfig_anwenden()` | `config_apply()` |
| `settings_pfad()` | `settings_path()` |
| `_eigene()` | `_ours()` |
| `hooks_lesen()` | `hooks_read()` |
| `_abweichungen()` | `_mismatches()` |
| `_lauf()` | `_run()` |
| `_version_hier()` | `_version_here()` |
| `_dienst()` | `_service()` |
| `pruefen()` | `check()` |
| `melden()` (inner) | `report()` |
| argparse positional `ereignis` | `event` |
| `check` report areas `Hooks`, `Datei`, `Variable`, `Stimme`, `Version`, `Rechnen`, `Player`, `Gerät`, `Stumm`, `Ergebnis`, `Command` (Windows, since v0.25.0), `Tempo` (since v0.28.0) | `Hooks`, `File`, `Variable`, `Voice`, `Version`, `Compute`, `Player`, `Device`, `Mute`, `Result`, `Command`, `Tempo` |
| state subdirectory `gesprochen/` | `spoken/` |
| locals of the new functions: `paare`, `falsch`, `gleich`, `standard`, `vorhanden`, `grund`, `texte` | `pairs`, `invalid`, `equals`, `default`, `available`, `reason`, `texts` |
| `check` levels `FEHLER:`, `Hinweis:` | `ERROR:`, `Notice:` |
| `TEMPO_BEREICH`, `geltender_wert(name, datei, umgebung, praefixe)`, `tempo_gueltig(wert)`; local `zahl` (since v0.28.0) | `TEMPO_RANGE`, `effective_value(name, file, environment, prefixes)`, `tempo_valid(value)`; `number` |
| marker file prefix `laeuft-`, key without source `ohne` | `running-`, `none` |
| inside `LOCK_PY`/`STOP_PY`: `eltern`, `seit`, `ende()`, `wache()`, `ton`, `neu`, `aus`, `kind` | `parent`, `since`, `end()`, `watch()`, `sound`, `new`, `out`, `child` |
| `SKRIPT`, `DIENST_SOCKET` | `SCRIPT`, `SERVICE_SOCKET` |
| `SD_PLAYER_PY` (inside: `rest`, `strom`, `teil`, `ganz`), `APP_PYTHON` | `SD_PLAYER_PY` (`rest`, `stream`, `part`, `whole`), `APP_PYTHON` |
| `HOOK_FELDER`, `NOTIFICATION_MATCHER`, `ZUWEISUNG`, `SKRIPT_ENDUNG`, `PYTHON_NAME`, `OPERATOREN`, `SICHERUNGEN` | `HOOK_FIELDS`, `NOTIFICATION_MATCHER`, `ASSIGNMENT`, `SCRIPT_SUFFIX`, `PYTHON_NAME`, `OPERATORS`, `BACKUPS` |
| `PORT_SKRIPT` (path of the hook script of voicemill) | `ORIGINAL_SCRIPT` (mirrored: path of the hook script of Stimmwerk) |
| `_alle_befehle()`, `mit_schutz()`; locals `port`, `geschuetzt`, `roh`, `pruefen`, `wert` | `_all_commands()`, `with_guard()`; `original`, `guarded`, `raw`, `checks`, `value` |
| class `Eintrag`: `ereignis`, `gruppe`, `hook`, `befehl`, `praefix`, `python`, `skript`, `unterbefehl`, `anfang`, `aufruf`, `einfach`, `exec_form`, property `eigen` | `Entry`: `event`, `group`, `hook`, `command`, `prefix`, `python`, `script`, `subcommand`, `begin`, `call`, `simple`, `exec_form`, property `own` |
| `im_bundle()`, `kern_python()`, `bundle_abschirmen()` | `in_bundle()`, `core_python()`, `bundle_shield()` |
| `pfad_im_hook()`, `_woerter()`, `_wort()`, `_schutz()`, `eintrag_zerlegen()`, `eintraege()` | `path_in_hook()`, `_words()`, `_word()`, `_guard()`, `entry_parse()`, `entries()` |
| `hook_python()`, `_aufruf()`, `_schutz_text()`, `hook_befehl()`, `umgestellt()`, `command_link()` | `hook_python()`, `_call()`, `_guard_text()`, `hook_command()`, `switched()`, `command_link()` |
| `settings_lesen()`, `pruefwert()`, `_ersetzen()`, `settings_schreiben()`, `link_lage()` | `settings_read()`, `check_value()`, `_replace()`, `settings_write()`, `link_state()` |
| `plan_eintragen()`, `_entfernen()`, `plan_austragen()`, `_leere_entfernen()`, `_ausgeben()` | `plan_register()`, `_remove()`, `plan_unregister()`, `_empty_remove()`, `_output()` |
| `einrichten()`, `einstellen()`, `vorstarten()` | `setup()`, `config_set()`, `prestart()` |
| `pruefen(als_json=)`, inner `melden()` with `zeilen`, `vorsatz` | `check(as_json=)`, `report()` with `lines`, `lead` |
| argparse dest `immer_an`, `ansage_warten`, `umstellen`, `anwenden`, positional `zuweisung` | `always_on`, `announce_waiting`, `switch`, `apply`, `assignment` |
| Windows compute path (since v0.29.0): `kern_befehl()`, `_ohne_fenster()`, `_probe_windows()`, `WINDOWS_FLUESSIG`; locals `datei`, `probe`, `faktor`, `hinweis_tempo` | `core_command()`, `_no_window()`, `_probe_windows()`, `WINDOWS_FLUENT`; `file`, `probe`, `factor`, `tempo_notice` |
| history (since v0.30.0): `VERLAUF_ORDNER`, `VERLAUF_ALTER`, `VERLAUF_MAX`, `VERLAUF_KENNUNG`, `VERLAUF_ANFANG`, `VERLAUF_QUELLE`, `VERLAUF_GEMERKT`, `STILL_STUMM`, `STILL_KEIN_GERAET` | `HISTORY_DIR`, `HISTORY_AGE`, `HISTORY_MAX`, `HISTORY_ID`, `HISTORY_PREVIEW`, `HISTORY_SOURCE`, `HISTORY_NOTED`, `SILENT_MUTE`, `SILENT_NO_DEVICE` |
| `vertonen()`, `verlauf_ordner()`, `_verlauf_schreiben()`, `_verlauf_aufraeumen()`, `verlauf_merken(…, projekt_name=)`, `verlauf_still()`, `verlauf_lesen()`, `_wann()`, `_anfang()`, `verlauf_befehl()`, `verlauf_spielen()`, `nochmal_befehl()` | `render()`, `history_dir()`, `_history_write()`, `_history_clean()`, `history_note(…, project_name=)`, `history_silent()`, `history_read()`, `_when()`, `_preview()`, `history_command()`, `history_play()`, `replay_command()` |
| parameters `marke` (`sprechen_lassen`), `kennung` (`wiedergabe_starten`, job field `kennung`); locals `kennung`, `eintrag`, `eintraege`, `grenze`, `bleiben`, `zeit`, `jetzt`, `schnitt`, `gezeigt`, `breite`, `nummer`, `still`, `gruppe`, argparse `nummer`, `--kennung`, `--anzahl`, `--loeschen` | `marker`, `entry_id` (job field `entry_id`); `entry_id`, `entry`, `entries`, `limit`, `keep`, `moment`, `now`, `cut`, `shown`, `width`, `number`, `silent`, `group`, `number`, `--id`, `--count`, `--delete` |
| speech marker (since v0.33.0): `ZAUN`, `MARKE_EINZUG`, `_ohne_codebloecke()`, `marke_finden()`; locals `teile`, `offen`, `zaun`, `letzte`, `treffer`, `davor`, `zeilenanfang`, in `main()` `antwort`, `gefunden`, `grund` | `FENCE`, `MARKER_INDENT`, `_without_code_blocks()`, `marker_find()`; `parts`, `fence_open`, `fence`, `last`, `hit`, `before`, `line_start`, `reply`, `found`, `reason` |
| mute with a deadline (since v0.34.0): `STUMM_FUER`, `STUMM_BIS`, `STUMM_MORGEN`, `STUMM_UHR`, `STUMM_EINE`, `STUMM_HALBE_STUNDE`, `STUMM_MINUTEN`, `STUMM_STUNDEN`, `STUMM_DAUER_GRENZEN`, `STUMM_HINWEIS_MAX`, `STUMM_DAUER` | `MUTE_FOR`, `MUTE_UNTIL`, `MUTE_TOMORROW`, `MUTE_OCLOCK`, `MUTE_ONE`, `MUTE_HALF_HOUR`, `MUTE_MINUTES`, `MUTE_HOURS`, `MUTE_DURATION_LIMITS`, `MUTE_NOTICE_MAX`, `MUTE_DURATION` |
| `_worte()`, `_dauer_text()`, `dauer_sekunden()`, `stumm_dauer(text, jetzt)`, `stumm_aus_eingabe()`, `stumm_standard()`, `_stumm_frist()`, `stumm_lesen()`, `_abgelaufene_wegraeumen()`, `_bis_text()`, `fern_stumm_an(frist)` (replaces `FERN_STUMM_AN`), `stumm_schalten(stumm, frist, unverstanden)`, `taste_stumm(dauer)` | `_word_alternation()` (`_words()` is taken by the setup), `_duration_text()`, `duration_seconds()`, `mute_duration(text, now)`, `mute_from_input()`, `mute_default()`, `_mute_deadline()`, `mute_read()`, `_clear_expired()`, `_until_text()`, `remote_mute_on(deadline)` (replaces `REMOTE_MUTE_ON`), `mute_set(mute, deadline, not_understood)`, `key_mute(duration)` |
| locals of the mute deadline: `stunden`, `minuten`, `sekunden`, `gemischt`, `einfach`, `zahl`, `roh`, `uhrzeit`, `stunde`, `minute`, `um(tage)`, `frist`, `schalter`, `unverstanden`, `wert`, `gelesen`, `seit`, `alt`, `ziel`, `heute`, `uhr`, `morgen`, `ordner`, `neu`, `zeilen`, `inhalt`, `zeiten`, `dauer`, `woanders`, `fehlen` (in `pruefen()`, where `fehlt` is `missing` already) | `hours`, `minutes`, `seconds`, `mixed`, `simple`, `number`, `raw`, `clock`, `hour`, `minute`, `at(days)`, `deadline`, `switch`, `not_understood`, `value`, `read`, `since`, `old`, `target`, `today`, `hhmm`, `tomorrow`, `dir`, `new`, `lines`, `content`, `times`, `duration`, `elsewhere`, `lacking` |
| question and approval (since v0.32.0): `FRAGE_MATCHER`, `FRAGE_WERKZEUGE`, `PLAN`, `ORDNUNGSZAHLEN`, `WEITERE_FRAGEN`, `EMPFOHLEN`, `FRAGE_MAX`, `FREIGABE_GRUND_MAX`, `FREIGABE`, `FREIGABE_ZWECK`, `FREIGABE_MCP`, `ANSAGE_FENSTER`, `TRANSKRIPT_WARTEN`, `HOOKS_WARTEN`, `MATCHER` | `QUESTION_MATCHER`, `QUESTION_TOOLS`, `PLAN`, `ORDINALS`, `MORE_QUESTIONS`, `RECOMMENDED`, `QUESTION_MAX`, `APPROVAL_REASON_MAX`, `APPROVAL`, `APPROVAL_PURPOSE`, `APPROVAL_MCP`, `ANNOUNCE_WINDOW`, `TRANSCRIPT_WAIT`, `HOOKS_WAITING`, `MATCHER` |
| `_sprechbar()`, `_mit_punkt()`, `frage_satz()`, `freigabe_satz()`, `_angesagt_pfad()`, `angesagt_merken()`, `kuerzlich_angesagt()`, `angesagt_vergessen()`, `ansage_beim_warten(eingabe, ereignis)`, `_zug_rueckwaerts()`, `werkzeug_im_zug()`, `transkript_abwarten()`; parameter `vorrang` (`wiedergabe_starten`, `sprechen_lassen`, `vertonen`, job field `vorrang`) | `_speakable()`, `_with_period()`, `question_sentence()`, `approval_sentence()`, `_announced_path()`, `announced_record()`, `recently_announced()`, `announced_forget()`, `announcement_while_waiting(payload, event)`, `_turn_backwards()`, `tool_in_turn()`, `transcript_await()`; `priority` (job field `priority`) |
| locals of question and approval: `werkzeug`, `werte`, `fragen`, `erste`, `frage`, `optionen`, `namen`, `weitere`, `satz`, `zweck`, `grund`, `zeit`, `bloecke`, `kennung` (the `tool_use_id`) | `tool`, `values`, `questions`, `first`, `question`, `options`, `names`, `extra`, `sentence`, `purpose`, `reason`, `moment`, `blocks`, `tool_id` |
| abort by an error (since v0.33.0): `ABBRUCH_SAETZE`, `ABBRUCH_KONTO`, `ABBRUCH_KONTO_SATZ`, `ABBRUCH_SONST`, `LIMIT_TEXT`, `LIMIT_NAME`, `ZAHLWOERTER`, `ZEHNER`, `ABBRUCH_FENSTER`, `HOOKS_GRUND`; error key without a value `ohne` | `ABORT_SENTENCES`, `ABORT_ACCOUNT`, `ABORT_ACCOUNT_SENTENCE`, `ABORT_OTHER`, `LIMIT_TEXT`, `LIMIT_NAME`, `NUMBER_WORDS`, `TENS`, `ABORT_WINDOW`, `HOOKS_BASE`; `none` |
| `_zahlwort()`, `_limit_satz()`, `abbruch_fehler()`, `abbruch_satz()`, `_abbruch_pfad()`, `abbruch_neu()`, `abgebrochen_vergessen()`, `abbruch_ansage()`; locals `zehner`, `einer`, `art`, `tageszeit`, `fehler`, `zusatz`, `zeile`, `zustand` | `_number_word()`, `_limit_sentence()`, `abort_error()`, `abort_sentence()`, `_abort_path()`, `abort_new()`, `aborted_forget()`, `abort_announcement()`; `tens`, `ones`, `kind`, `meridiem`, `error`, `suffix`, `line`, `state` |
| credentials (since v0.32.0): `GEHEIMNIS`, `LANGE_KETTE`, `VERDACHT_MARKE`, `geheimnis_verdacht()`; in `plan_eintragen()` locals `stop_praefix`, `praefix` | `SECRET`, `LONG_STRING`, `SUSPECT_MARKER`, `secret_suspected()`; `stop_prefix`, `prefix` |
| locals of the setup: `gebuendelt`, `gefunden`, `alle`, `installationen`, `anzahl`, `woerter`, `skripte`, `folgt`, `unter`, `liste`, `optionen`, `roh`, `modus`, `stempel`, `weg`, `lage`, `hatte_hooks`, `beruehrt`, `ueberzaehlig`, `leer`, `settings_neu`, `link_neu`, `ziel_link`, `stelle`, `neue`, `ueberstimmt` | `bundled`, `found`, `all_entries`, `installations`, `count`, `words`, `scripts`, `follows`, `sub`, `items`, `options`, `raw`, `mode`, `stamp`, `gone`, `state`, `had_hooks`, `touched`, `surplus`, `empty`, `settings_new`, `link_new`, `target_link`, `position`, `new_line`, `overridden` |
| projects muted for a while (since v0.38.0): `PROJEKT_STUMM_STANDARD`, `PROJEKTE_ZEITRAUM`, `PROJEKTE_MAX`, `PROJEKT_WORT` | `PROJECT_MUTE_DEFAULT`, `PROJECTS_PERIOD`, `PROJECTS_MAX`, `PROJECT_WORD` |
| `_projekte_pfad()`, `_projekte_zeilen()`, `_projekte_entfernt()`, `projekt_schalten()`, `projekt_schalter_aus_eingabe()`, `_projekt_still_vermerken()`, `projekte_befehl()`, `projekt_schalten_befehl(argumente, stumm)` | `_projects_path()`, `_projects_lines()`, `_projects_remote()`, `project_switch()`, `project_switch_from_input()`, `_project_silent_note()`, `projects_command()`, `project_switch_command(arguments, mute)` |
| volume and microphone (since v0.36.0 and v0.37.0): `lautstaerke_befehl()`, `mikrofon_befehl()`, `MIKROFON_AUSNEHMEN`, `_mikrofon_pruefen()`, `NUR_DATEI`; parameter `still` of `verlauf_merken()` | `volume_command()`, `microphone_command()`, `MICROPHONE_EXEMPT`, `_microphone_check()`, `FILE_ONLY`; `silent` |
| inside `LOCK_PY` (since v0.36.0): `laut`, `faktor()`, `leiser()`, `alt`, `rest`, `z` | `vol`, `factor()`, `quieter()`, `old`, `rest`, `z` |
| locals of the new functions: `schluessel`, `projekte`, `streng`, `sperre`, `gesehen`, `gezeigt`, `stumm` (dict), `gemeldet`, `liste` (result dict), `bis`, `prozent`, `an`, `modul`, `mikrofon` (status dict), `belegt`, `ignorieren`, `status_hier`, `bereich`, `fuer`, `projekt_name`, `vorn` | `key`, `projects`, `strict`, `lock`, `seen`, `shown`, `muted`, `reported`, `listing`, `until`, `percent`, `on`, `module`, `microphone`, `busy`, `ignore`, `status_here`, `area`, `applies_to`, `project_name`, `front` |
| argparse positional `prozent`, `schalter` (`an`, `aus`) | `percent`, `switch` (`on`, `off`) |
| audible (since v0.39.0): `_CODEBLOCK`, `_INLINE_CODE`, `_PLATZ`, `_CODE_ZEILE`, `_MASKIERT`, `_TABELLE_TRENNER`, `_LISTENPUNKT`, `_UEBERSCHRIFT`, `_LINIE`, `_EMOJI`, `_ZELLE_ZEICHEN`, `_ABKUERZUNGEN`, `_ABKUERZUNGEN_SATZENDE`, `_ZAHLWORT` | `_CODE_BLOCK`, `_INLINE_CODE`, `_SLOT`, `_CODE_LINE`, `_ESCAPED`, `_TABLE_DIVIDER`, `_LIST_ITEM`, `_HEADING`, `_RULE`, `_EMOJI`, `_CELL_SIGNS`, `_ABBREVIATIONS`, `_ABBREVIATIONS_SENTENCE_END`, `_COUNT_WORDS` (`_number_word()` is taken) |
| `_inline_code()`, `_ohne_markup()`, `_satz()`, `_tabelle()` (inner `zellen()`), `_abkuerzungen()`, `_kuerzen()`; in `hoerbar()` inner `beiseite()`, `absatz_abschliessen()` | `_inline_code()`, `_without_markup()`, `_sentence()`, `_table()` (`cells()`), `_abbreviations()`, `_shorten()`; `aside()`, `paragraph_close()` |
| locals of audible: `teile`, `kern`, `kopf`, `daten`, `saetze`, `werte`, `erste`, `woerter`, `gekuerzt`, `zahl`, `behalten`, `minuten`, `bloecke`, `absatz`, `liste`, `roh`, `punkt`, `haken`, `inhalt`, `tabelle`, `titel`, `zeichen`, `ersatz`, `wort`, `muster`, `treffer`, `zelle` (since v0.41.0) | `parts`, `core`, `header`, `data`, `sentences`, `values`, `first`, `words`, `shortened`, `number`, `keep`, `minutes`, `blocks`, `paragraph`, `items`, `raw`, `item`, `check`, `content`, `table`, `title`, `char`, `substitute`, `word`, `pattern`, `hit`, `cell` |
| locals of the marker in apps (since v0.41.0): `stelle`, `anfang`, `ende`, `inhalt`, `zeilenanfang`, `davor`, `oeffnungen`, `umbruch`, `vorher`, `nachher`, `zeilenrest`; `eingetragen` | `position`, `start`, `end`, `content`, `line_start`, `before`, `openings`, `newline`, `previous`, `after`, `line_rest`; `registered` |
| since v0.44.0: `_soundsource_ruht(modul)`, locals `speicher`, `weg`, `live`, `zustand`; `MONATE` (keys `jan` … `dec`), `_ordnungszahl()`, locals `monat`, `tag`, `datum`, `name` | `_soundsource_rests(module)`, `memory`, `path`, `live`, `state`; `MONTHS` (same keys), `_ordinal()`, `month`, `day`, `date`, `name` |
| locals of the ducking (since v0.40.0): `modul`, `ordner`, `sperre`, `zustand`, `staerke`, `laeuft`, `ruht`, `kurzbefehle`, `meldung`, `als_json`, `rest`; in `main()` `ganz`, `satz`, `fuer_verlauf`; keyword `melden=` of `einrichten()` in `daempfen.py` | `module`, `dir`, `lock`, `state`, `level`, `running`, `rests`, `shortcuts`, `message`, `as_json`, `rest`; `full`, `sentence`, `for_history`; `report=` |
| locals of the chain and the stock (since v0.42.0, v0.43.0): in `abspielen` `kette`, `uhr`, `stand`, `melden()`, `beendet()`, `fest`, `ausgang`; in `vorrat_befehl` `aktion`, `schalter`, `ordner`, `geloescht`, `letzte`, `an`, `aufnahmen`; in `feste_saetze`/`freigabe_anfaenge` `zwecke`, `zweck`; in `fester_teil` `treffer`; in `subagent_transkripte` `ordner`, `dateien`; in `transkript_abwarten` `subagenten`, `beginn`; in `kette_melden` `werkzeug`, `werkzeug_id`, `name`, `kennung`; in `aufrufen` `umgebung`; in `Stoppuhr.zeile` `werte`; in `main()` `transkript` | `chain`, `clock`, `status`, `report()`, `ended()`, `fixed`, `outcome`; `action`, `switch`, `dir`, `deleted`, `last`, `on`, `recordings`; `purposes`, `purpose`; `hits`; `dir`, `files`; `subagents`, `begin`; `tool`, `tool_id`, `name`, `ident`; `environment`; `values`; `transcript` |
| argparse of `vorrat`: positional `aktion` (`an`, `aus`, `leeren`, `letzte-neu`), `prog="claude_sprechen.py vorrat"`, description `Vorrat fester Ansagen` | `action` (`on`, `off`, `clear`, `redo-last`), `prog="claude_speak.py stock"`, `Stock of fixed announcements` |
| log of `transkript_abwarten`: `agent_id da`/`fehlt` | `agent_id present`/`missing` |
| since v0.46.0, v0.47.0: `protokoll_kuerzen()` locals `sperrdatei`, `aelter`; `wiedergabe_log()` locals `ordner`, `pfad`; `wiedergabe_starten()` local `log_pfad`; `abspielen()` local `ms`, list `abloesen` | `lock_file`, `older`; `dir`, `path`; `log_path`; `ms`, `supersede` |
| since v0.47.0: `_ausgabe_pruefen()` locals `ausgabe`, `neustart`, `n`, `seit`, `um`, `meldung`, `neustarts`; in `pruefen()` local `ausgabe`; in `main()` local `abloesen` | `output`, `restart`, `n`, `since`, `at`, `message`, `restarts`; `output`; `supersede` |
| `_marke_treffer()`; group names `stimme`, `inhalt` in `MARKE`; parameter `muster` (since v0.51.0) | `_marker_match()`; `voice`, `content`; `pattern` |
| since v0.51.0, in `stimmen_paare()`, `eigene_stimmen_ordner()`, `vorhandene_stimmen()`, `projekt_stimme()`: `rest`, `namen`, `erlaubt`, `wunsch`; in `entfernter_befehl()`: `vorn` | `rest`, `names`, `allowed`, `requested`; `front` |
| `_projekte_entfernt(was=)`, `_projekt_still_vermerken(rc=)` (since v0.51.0) | `_projects_remote(what=)`, `_project_silent_note(rc=)` |
| since v0.51.0, in `projekte_liste()`: `name_von()`, `still_von()`; in `projekte_befehl()`: `zusatz`; in the solo functions: `streng`, `dazu`, `frist`, `bis`, `zeilen`, `unverstanden`, `satz` | `name_of()`, `silent_of()`; `suffix`; `strict`, `add`, `deadline`, `until`, `lines`, `not_understood`, `sentence` |
| since v0.51.0, in `sprechen_lassen()`: `herkunft`; in `ganz_sperre()`: `hinweis_solo`; in `nochmal_befehl()`: `neueste`; in `zwischensatz_moeglich()`: `eingetragen`; in `_textblock_mit(transcript, inhalt)`: `bloecke`, `block` | `origin`; `notice_solo`; `newest`; `registered`; `_text_block_with(transcript, content)`: `blocks`, `block` |
| since v0.54.0 to v0.57.0, locals: `ergebnis_optionen()` `kennung`, `datei`, `ab`; `freigabe_transkript()` `transcript`, `agent`; `aufrufe_der_freigabe()` `zeilen`, `treffer`, `eintrag`, `nachricht`, `inhalt`, `art`, `zeit`; `ergebnis_der_freigabe()` `vergeben`, `kennungen`; `_core_audio_zeile()` `stand`, `seit`, `um`, `zeit`, `heute`; `_ausgabe_pruefen()` `steht`, `woran`, `erholt`, `datei`; `pruefen()` `lauter`, `leerlauf`, `standard`; `settings_schreiben()` `jetzt`; `einrichten()`, `einstellen()` `sperre`; `_sperren()` `ende`; `leerlauf_grenze()` `wert`; `main()` `ergebnis`, `aufruf`, `frist`, `subagent` | `ident`, `file`, `start`; `transcript`, `agent`; `lines`, `hits`, `entry`, `msg`, `content`, `kind`, `moment`; `assigned`, `idents`; `state`, `since`, `at`, `moment`, `today`; `stuck`, `what`, `recovered`, `file`; `louder`, `idle`, `default`; `now`; `lock`; `end`; `value`; `result`, `call`, `deadline`, `subagent` |
| since v0.60.1: `SURROGAT`, `SURROGAT_MOEGLICH`, `_ohne_surrogate(wert)`, `json_lesen(text)`; `mit_unterbefehl(e)`; locals `schutz`, `ohne_pfad`, `davor` (`mit_schutz`), `richtig`, `erster`, `berichtigt`, `aktion` (`plan_eintragen`) | `SURROGATE`, `SURROGATE_POSSIBLE`, `_without_surrogates(value)`, `json_read(text)`; `with_subcommand(e)`; `guard`, `without_path`, `before`, `right`, `first`, `corrected`, `action` |
| since v0.62.0, missed answers: `NACHHOEREN_ALTER`, `NACHHOEREN_SPERRE`, `NACHHOEREN_STOPP`, `NACHHOEREN_TAKT`, `NACHHOEREN_RESERVE`, `NACHHOEREN_LAUF`, `NACHHOEREN_EINE`, `NACHHOEREN_MEHRERE`, `NACHHOEREN_PROJEKT` | `MISSED_AGE`, `MISSED_LOCK`, `MISSED_STOP`, `MISSED_TICK`, `MISSED_RESERVE`, `MISSED_RUN`, `MISSED_ONE`, `MISSED_SEVERAL`, `MISSED_PROJECT` |
| `nachhoeren_aus_eingabe(prompt)`, `_nachhoeren_pfad(name)`, `nachhoeren_liste(jetzt)`, `nachhoeren_beenden()`, `_nachhoeren_gestoppt(beginn)`, `_nachhoeren_laeuft()`, `_nachhoeren_vorspann(eintrag, anzahl)`, `_nachhoeren_spielen(eintrag, vorspann, beginn)`, `_nachhoeren_lauf(beginn)`, `nachhoeren_starten()`, `nachhoeren_befehl(argumente)` | `missed_from_input(prompt)`, `_missed_path(name)`, `missed_list(now)`, `missed_end()`, `_missed_stopped(begin)`, `_missed_running()`, `_missed_preamble(entry, count)`, `_missed_play(entry, preamble, begin)`, `_missed_run(begin)`, `missed_start()`, `missed_command(arguments)` |
| locals of the missed answers: `verpasst`, `ausgelassen`, `gesehen`, `stumme`, `teile`, `wort`, `umgebung`, `gestoppt`, `erledigt`, `gespielt`, `offen`, `vorspann`, `ausgang`, `rest`, `satz` | `missed`, `skipped`, `seen`, `muted`, `parts`, `word`, `environment`, `stopped`, `settled`, `played`, `pending`, `preamble`, `outcome`, `rest`, `sentence` |
| since v0.62.0, pause and waiting: `WARTEN_TAKT`, `taste_pause()`, `_hier_abwarten(auftrag)`, `_kennung_option(kennung)`, `dienst_pausiert()`, `_sprech_optionen(stimme, quelle, name)`, `_eintrag_stimme(eintrag)`; locals `lauf`, `aus`, `ergebnis`, `gehoert`, `feld`, `zustand` | `WAIT_TICK`, `key_pause()`, `_here_await(job)`, `_id_option(entry_id)`, `service_paused()`, `_speak_options(voice, source, name)`, `_entry_voice(entry)`; `run`, `out`, `result`, `heard`, `field`, `state` |
| since v0.62.0, headphones: `_kopfhoerer_text()`, `nur_kopfhoerer_an()`, `kopfhoerer_lesen()`, `kopfhoerer_fehlt()`, `_hoerer_geraet_merken(uid, an)`, `kopfhoerer_befehl(argumente)`, `_hoerer_bestaetigt(uid)`, `_kopfhoerer_pruefen(status)`; locals `wohin`, `stand`, `da`, `umgeleitet` | `_headphones_text()`, `headphones_only_on()`, `headphones_read()`, `headphones_missing()`, `_headphones_device_record(uid, on)`, `headphones_command(arguments)`, `_headphones_confirmed(uid)`, `_headphones_check(status)`; `where`, `state`, `present`, `rerouted` |
| in `SPERRE_PY` (since v0.62.0): `pruefer`, `hoerer()`, `nur`, `blick`, `weg`, `befehl`, `gebunden()`, `noch_da()`, `beobachten()`, `platz`; in `SD_PLAYER_PY` `soll` | in `LOCK_PY`: `checker`, `headphones()`, `only`, `look`, `gone`, `command`, `bound()`, `still_there()`, `observe()`, `place`; in `SD_PLAYER_PY` `target` |
| `ausgang` `kopfhoerer` of the hook log line (since v0.62.0) | `outcome` `headphones` |
| since v0.62.1, main part by hook: `_einrichtung(argv)`, `_befehl(argv)`, `_hook_start`, `_hook_prompt`, `_hook_notification`, `_hook_warten`, `_hook_abbruch`, `_hook_stop`, `_aussprechen(zu_sagen, …)`; local `modul` | `_hook_setup(argv)`, `_command(argv)`, `_hook_start`, `_hook_prompt`, `_hook_notification`, `_hook_waiting`, `_hook_abort`, `_hook_stop`, `_announce(to_say, …)`; `module` |
| class `HookAnsage` (since v0.62.1): `text`, `marke`, `wunsch`, `vorrang`, `fuer_verlauf`, `transkript`, `ergebnis`, `aufruf` | `HookAnnouncement`: `text`, `marker`, `requested`, `priority`, `for_history`, `transcript`, `result`, `call` |
| moved to `hook_einrichtung.py` in v0.62.1, names unchanged: `FRAGE_MATCHER`, `TEMPO_BEREICH`, `LAUTER_BEREICH`, `WINDOWS_FLUESSIG`, `FERN_STUMM_LESEN`, `FERN_PLAYER_NAME`, `HOOKS_NOETIG` to `HOOKS_ANZEIGE`, `NUR_DATEI`, `VERGLEICH`, `_allein()`, `pruefen()` and its lines, `eintragen`, `austragen`, `einstellen` | moved to `hook_setup.py`: `QUESTION_MATCHER`, `TEMPO_RANGE`, `LOUDER_RANGE`, `WINDOWS_FLUENT`, `REMOTE_MUTE_READ`, `REMOTE_PLAYER_NAME`, `HOOKS_REQUIRED` to `HOOKS_DISPLAY`, `FILE_ONLY`, `COMPARISON`, `_alone()`, `check()` and its lines, `register`, `unregister`, `set` |
| since v0.63.0: `FRAGE_GANZ`, `LIMIT_ERREICHT`, `nur_ansage(text)`, `_verlauf_eintrag(eintraege, nummer, kennung)`, `_ohne_eintrag(eintraege)`, `verlauf_stelle(eintrag)`, `verlauf_ab(ab, bis, jetzt)`, `_nachhoeren_abschnitt(nummer, kennung)`; parameters `nachhoeren_starten(nummer, kennung)`, `_nachhoeren_lauf(beginn, ab, bis)`, `_nachhoeren_vorspann(…, verlauf, davor)` | `QUESTION_WHOLE`, `LIMIT_REACHED`, `announcement_only(text)`, `_history_entry(entries, number, entry_id)`, `_without_entry(entries)`, `history_position(entry)`, `history_since(start, until, now)`, `_missed_section(number, entry_id)`; `missed_start(number, entry_id)`, `_missed_run(begin, start, until)`, `_missed_preamble(…, history, before)` |
| since v0.63.0, locals: `anfaenge`, `antworten`, `gewaehlt`, `grenzen`, `art`, `ab` (flag in `nachhoeren_starten()`), `zahl`, `gruppe` | `starts`, `answers`, `chosen`, `limits`, `kind`, `since`, `total`, `group` |
| since v0.65.0: `taste_laut()`, `_taste_schalten(stumm, frist)` (local `gefolgt`); `stumm_schalten()` returns the sentence and whether this device followed | `key_unmute()`, `_key_switch(mute, deadline)` (`followed`); `mute_set()` |
| since v0.66.0 to v0.67.0, locals: `ordner`, `paare`, `falsch`, `teil` (`namen_paare`, `projekt`), `eigenes` (`aufruf_eines_subagenten`), `im_subagenten` (`transkript_abwarten`), `ordner`, `direkt`, `im_workflow` (`freigabe_transkript`), `aufrufe`, `fertig`, `abgelehnt`, `ausgang` (`ergebnis_der_freigabe`), `abgelehnt` (`_aussprechen`) | `folder`, `pairs`, `invalid`, `part`; `own`; `in_subagent`; `dir`, `direct`, `in_workflow`; `calls`, `done`, `rejected`, `outcome`; `rejected` |
| `hook_einrichtung.py` `pruefen()` (since v0.66.1): `unlesbar` | `check()`: `unreadable` |

### `tools/models.py`

| Stimmwerk | voicemill |
|---|---|
| `ATEM_MODELL`, `RESERVE`, `TAKT`, `HUB` | `BREATH_MODEL`, `RESERVE`, `TICK`, `HUB` |
| `modelle()`, `cache_ordner()`, `geladen()`, `reste_wegraeumen()`, `vollstaendig()`, `gesamt()`, `hub_erreichbar(frist=)`, `frei()` | `models()`, `cache_dir()`, `loaded()`, `clear_leftovers()`, `complete()`, `total()`, `hub_reachable(deadline=)`, `free()` |
| class `Ausgabe` (`als_json`, `melden()`), `zaehler_klasse(stand, stumm)`, class `Zaehler` (attribute `stimmwerk_art`, kinds `geschrieben`, `uebertragen`) | `Output` (`as_json`, `report()`), `counter_class(counts, mute)`, `Counter` (`voicemill_kind`, `written`, `transferred`) |
| `laden_eines()`, `laden()`, `pruefen()`, positional `befehl` | `load_one()`, `load()`, `check()`, `command` |
| locals `liste`, `summe`, `sperren`, `weg`, `muster`, `stand`, `fertig`, `noetig`, `holen()`, `faden`, `fortschritt`, `alle`, `stumm`, `beschreibung`, `art` | `entries`, `size`, `locks`, `removed`, `patterns`, `snapshot`/`counts`/`state`, `done`, `needed`, `fetch()`, `worker`, `progress`, `every`, `mute`, `description`, `kind` |
| since v0.29.0: parameter `revision`; locals `ordner_liste`, `basis`; in `laden()` `datei` instead of `sperre` | `revision`; `dirs`, `base`; `file` instead of `lock` |

### `tests/test_models.py`

| Stimmwerk | voicemill |
|---|---|
| `ABHAENGIG`, class `Modelle` | `DEPENDENCIES`, `Models` |
| `test_groesse_samt_angefangener_dateien` | `test_size_including_started_files` |
| `test_reste_eines_abbruchs_weg` | `test_leftovers_of_an_abort_removed` |
| `test_laufender_download_bleibt` | `test_running_download_stays` |
| `test_zaehler_trennt_geschrieben_und_uebertragen` | `test_counter_separates_written_and_transferred` |
| `test_freier_platz_auch_fuer_einen_ordner_den_es_noch_nicht_gibt` | `test_free_space_also_for_a_dir_that_does_not_exist_yet` |
| `test_json_je_ereignis` | `test_json_per_event` |
| helpers `_laden()`, `_mit_hub()` | `_load()`, `_with_hub()` |
| `test_ohne_netz_ein_satz_und_exit_1` | `test_without_network_one_sentence_and_exit_1` |
| `test_zu_wenig_platz` | `test_too_little_space` |
| `test_fortschritt_beginnt_bei_dem_was_schon_da_ist` | `test_progress_starts_at_what_is_already_there` |
| `test_gescheiterter_download_ein_satz` | `test_failed_download_one_sentence` |
| `test_vollstaendig_laedt_nichts` | `test_complete_loads_nothing` |
| `test_zweiter_lauf_gleichzeitig_wird_abgewiesen` | `test_second_run_at_the_same_time_is_rejected` |
| since v0.29.0: locals `revisionen`, `holen()` | `revisions`, `fetch()` |
| since v0.66.1: `_abbruch(abbrechen)`, `NACHBAU` (`nachbau.py`), `test_abbrechen_beendet_den_download`, `test_ende_der_app_beendet_den_download` | `_abort(cancel)`, `REBUILT` (`rebuilt.py`), `test_cancel_ends_the_download`, `test_end_of_the_app_ends_the_download` |

### `app/`

| Stimmwerk | voicemill |
|---|---|
| `kennung.sh`: `NAME`, `KENNUNG`, `KERN`, `BAU`, `PY_VERSION`, `MACOS_MIN`, `BUNDLE` | `identity.sh`: `NAME` (`voicemill`), `IDENTIFIER` (`io.github.fidpa.voicemill`), `CORE` (`voicemill`), `BUILD_ROOT`, rest unchanged |
| placeholder `@KENNUNG@` | `@IDENTIFIER@` |
| shell `APP_ORDNER`, `fehler()`, `schritt()`, `lock_schreiben()`, `aufraeumen()` | `APP_DIR`, `error()`, `step()`, `lock_write()`, `cleanup()` |
| `bauen.sh`: `KURZ`, `QUELLE`, `ZIEL`, `STIMMEN`, `KERN_DATEIEN`, locals `zeile`, `datei`, `paket`, `lizenz` | `build.sh`: `SHORT`, `SOURCE`, `TARGET`, `VOICES`, `CORE_FILES`, `line`, `file`, `package`, `license` |
| `bauen.sh`: `KERN_CODE` (since v0.62.1), step `Module des Kerns laden`; in its Python `dateien`, `datei` | `build.sh`: `CORE_CODE`, `Load the modules of the core`; `files`, `file` |
| `signieren.sh`: `FRIST`, `LISTE`, `ROH`, `IDENTITAETEN`, `HAUPT`, `NOTAR`, `ZUGANG`, `EINREICHUNG`, `signatur_ok()`, `offen`, `versuch`, `antwort`, `ende`, suffixes `.alle`, `.roh.dmg` | `sign.sh`: `DEADLINE`, `LIST`, `RAW`, `IDENTITIES`, `MAIN`, `NOTARY`, `ACCESS`, `SUBMISSION`, `signature_ok()`, `pending`, `attempt`, `reply`, `end`, `.all`, `.raw.dmg` |
| `bundle_pruefen.py`: `PYC_ORDNER`, `_scheiben()`, `ist_macho()`, `_ziel()`, `pruefen()`; locals `wert`, `daten`, `anzahl`, `groesse`, `dateien`, `teile`, `grenze`, `befunde`, `pfad`, `zeile`, `treffer` | `check_bundle.py`: `PYC_DIR`, `_slices()`, `is_macho()`, `_target()`, `check()`; `value`, `data`, `count`, `size`, `files`, `parts`, `limit`, `findings`, `path`, `line`, `hits` |
| Swift `Kennung.kern`, `sprechenSkript`, `probeStimme`, `probeTempo`, `probeLauter` | `Identity.core`, `speakScript`, `sampleVoice`, `sampleTempo`, `sampleLouder` |
| Swift `Texte.symbolBeschreibung`, `probeSprechen`, `probeSatz`, `dienstBeenden`, `appBeenden`, `startFehlgeschlagen` | `Texts.symbolDescription`, `speakSample`, `sampleSentence`, `quitService`, `quitApp`, `startFailed` |
| Swift `sprechenSh`, `sprechen()`, `probe()`, `beenden()`, `Symbol.orgelpfeifen()`; in `Symbol`: `pfeifen`, `oben`, `breite`, `fussOben`, `fussUnten`, `labium`, `hoehe`, `bild`, `pfeife`, `koerper`, `fuss` | `speakSh`, `speak()`, `sample()`, `quitService()`, `Symbol.organPipes()`; `pipes`, `top`, `width`, `footTop`, `footBottom`, `mouth`, `height`, `image`, `pipe`, `body`, `foot` |
| Swift files `Einrichtung.swift`, `Kern.swift`, `Menue.swift`, `Zustand.swift` | `Setup.swift`, `Core.swift`, `MenuBar.swift`, `ServiceState.swift` (not `Menu` and `State`, which SwiftUI already uses) |
| `Kennung.probeStimme` (up to v0.21.0) | `Identity.sampleVoice`, now `defaultVoice` |
| `Kennung.pythonImBundle`, `pythonImKlon`, `hookSkript`, `modelleSkript`, `stimmenOrdner`, `standardStimme`, `dienstOrdner`, `socketDatei`, `zustandDatei`, `stummOrdner`, `stummDatei`, `protokoll`, `claudeOrdner`, `claudeOrte`, `pfad`, `platzNoetig`, `repo`, `neuesteRelease`, `claudeCodeAnleitung`, `brewUpgrade`, `caskOrdner`, `einrichtungGezeigt`, `home` | `Identity.pythonInBundle`, `pythonInClone`, `hookScript`, `modelsScript`, `voicesDir`, `defaultVoice`, `serviceDir`, `socketFile`, `stateFile`, `muteDir`, `muteFile`, `log`, `claudeDir`, `claudePlaces`, `path`, `spaceNeeded`, `repo`, `latestRelease`, `claudeCodeGuide`, `brewUpgrade`, `caskDir`, `setupShown`, `home` |
| `Texte`: `dienstAus`, `dienstLaedt`, `dienstBereit`, `dienstSpricht`, `dienstFehler`, `ausDerApp`, `ausDemKlon`, `stumm`, `stopp`, `nochmal`, `stimme`, `gespraechsmodus`, `einrichten`, `pruefen`, `entfernen`, `beiAnmeldung`, `protokollOeffnen`, `ueber`, `updates` | `Texts`: `serviceOff`, `serviceLoading`, `serviceReady`, `serviceSpeaking`, `serviceError`, `fromTheApp`, `fromTheClone`, `mute`, `stop`, `replay`, `voice`, `conversationMode`, `setUp`, `check`, `remove`, `startAtLogin`, `openLog`, `about`, `updates` |
| `Texte`: `ok`, `abbrechen`, `ueberstimmt`, `ueberstimmtText()`, `pruefenTitel`, `pruefenAllesDa`, `pruefenProbleme()`, `entfernenTitel`, `entfernenText`, `entfernenNichts`, `entfernt`, `fehlerTitel`, `ueberText`, `quelltext`, `aktuell`, `neuer()`, `neuerBrew`, `neuerLaden`, `zurRelease`, `updatesFehler` | `ok`, `cancel`, `overridden`, `overriddenText()`, `checkTitle`, `checkAllPresent`, `checkProblems()`, `removeTitle`, `removeText`, `removeNothing`, `removed`, `errorTitle`, `aboutText`, `sourceCode`, `upToDate`, `newer()`, `newerBrew`, `newerDownload`, `toRelease`, `updatesError` |
| `Texte`: `fensterTitel`, `schritte`, `weiter`, `zurueck`, `schliessen`, `erneut`, `ortFalsch`, `ortGut`, `platz()`, `platzZuWenig`, `claudeDa`, `claudeFehlt`, `claudeAnleitung`, `modelleDa`, `modelleFehlen`, `modelleLaden`, `modelleAbbruch`, `modelleStand()`, `probeText`, `probeLaeuft`, `zustimmung`, `immerAn`, `immerAnHinweis`, `ansageWarten`, `aenderungZeigen`, `eintragen`, `andereInstallation`, `behalten`, `umstellen`, `behaltenText`, `eingetragen`, `fertigImmerAn`, `fertigSprechen` | `windowTitle`, `steps`, `next`, `back`, `close`, `retry`, `placeWrong`, `placeGood`, `space()`, `spaceTooLittle`, `claudePresent`, `claudeMissing`, `claudeGuide`, `modelsPresent`, `modelsMissing`, `modelsLoad`, `modelsAbort`, `modelsProgress()`, `sampleText`, `sampleRunning`, `consent`, `alwaysOn`, `alwaysOnNotice`, `announceWaiting`, `showChange`, `register`, `otherInstallation`, `keep`, `switchToApp`, `keepText`, `registered`, `doneAlwaysOn`, `doneSpeak` |
| `Symbol.orgelpfeifen(_ lage:, stumm:)`, `umriss(_:_:innen:)`; locals `gefuellt`, `punkt`, `rahmen`, `maske`, `form`, `strich`, `oben0` | `Symbol.organPipes(_ phase:, mute:)`, `outline(_:_:inset:)`; `filled`, `dot`, `frame`, `mask`, `shape`, `slash`, `top0` |
| enum `Lage` (`aus`, `laedt`, `bereit`, `spricht`, `fehler`) | `Phase` (`off`, `loading`, `ready`, `speaking`, `error`) |
| class `Zustand`: `lage`, `stumm`, `geaendert`, `quellen`, `beobachten()`, `lesen()`, `status(fertig:)`, `anfrage()`; locals `ordner`, `quelle`, `neu`, `datei`, `daten`, `objekt`, `neuStumm`, `antwort`, `zeile`, `pfad`, `frist`, `adresse`, `ziel`, `verbunden`, `senden`, `puffer` | `ServiceState`: `phase`, `mute`, `changed`, `sources`, `watch()`, `read()`, `status(done:)`, `request()`; `dir`, `source`, `new`, `file`, `data`, `object`, `newMute`, `reply`, `line`, `path`, `deadline`, `address`, `target`, `connected`, `outgoing`, `buffer` (the C function is called as `Darwin.read`, the method `read()` would shadow it) |
| struct `Kern`: `ordner`, `python`, `imBundle`, `bundle`, `zuSkript()`, `hookSkript`, `modelleSkript`, `sprechenSh`, `stimmen`, `umgebung`, `prozess()`, `sprechen()`; locals `eigene`, `wert`, `skript`, `argumente`, `dateien` | `Core`: `dir`, `python`, `inBundle`, `bundle`, `forScript()`, `hookScript`, `modelsScript`, `speakSh`, `voices`, `environment`, `process()`, `speak()`; `own`, `value`, `script`, `arguments`, `files` |
| struct `Lauf` (`rc`, `aus`, `fehler`, `json`, `meldung`), enum `Aufruf` (`starten(_:fertig:)`, `zeilenweise(_:zeile:fertig:)`); locals: pipes `aus`, `fehler`, `fehlerDaten`, `ausDaten`, `gruppe`, `lauf`, `rest`, `griff`, `ende`, `prozess` | `Run` (`rc`, `out`, `error`, `json`, `message`), `Call` (`start(_:done:)`, `lines(_:line:done:)`); pipes `out`, `err` (`error` is taken by the catch clause), `errData`, `outData`, `group`, `run`, `rest`, `handle`, `end`, `proc` |
| class `Menue`: `zustand`, `einrichtung`, `kern`, `stimme`, `statuszeile`, `stummEintrag`, `stimmenMenue`, `anmeldeEintrag`, `starten()`, `eintrag()`, `menueBauen()`, `symbolSetzen()`, `statuszeileSetzen()`, `kernBestimmen()`, `hook()`, `stummSchalten()`, `stopp()`, `nochmal()`, `stimmeWaehlen()`, `probe()`, `einrichten()`, `pruefen()`, `entfernen()`, `dienstBeenden()`, `anmeldungSchalten()`, `protokoll()`, `ueber()`, `updates()`, `updateMelden()`, `beenden()`, `melden()` | `MenuBar`: `state`, `setup`, `core`, `voice`, `statusLine`, `muteEntry`, `voicesMenu`, `loginEntry`, `start()`, `entry()`, `menuBuild()`, `symbolSet()`, `statusLineSet()`, `coreDetermine()`, `hook()`, `muteToggle()`, `stop()`, `replay()`, `voiceChoose()`, `sample()`, `setUp()`, `check()`, `remove()`, `quitService()`, `loginToggle()`, `openLog()`, `about()`, `updates()`, `updateReport()`, `quit()`, `report()` |
| locals in `Menue`: `titel`, `aktion`, `taste`, `menue`, `modus`, `modusMenue`, `lage`, `ausApp`, `quellen`, `vorsatz`, `probleme`, `alarm`, `pruefwert`, `datei`, `seite` | `title`, `action`, `key`, `menu`, `mode`, `modeMenu`, `phase`, `fromApp`, `sources`, `lead`, `problems`, `alert`, `checkValue`, `file`, `page` |
| menu Tempo (since v0.28.0): `Kennung.tempoWerte`, `tempoBereich`; in `Menue` `tempo`, `tempoUngueltig`, `tempoBekannt`, `lesung`, `tempoMenue`, `tempoMenueFuellen()`, `gleich()`, `standardTempo`, `einstellungenLesen()`, `eingestellt(_:gewaehlt:bisher:)` returning `(gilt, wirkt)`, `tempoWaehlen()`, computed `probeTempo` | `Identity.tempoValues`, `tempoArea`; in `MenuBar` `tempo`, `tempoInvalid`, `tempoKnown`, `reading`, `tempoMenu`, `tempoMenuFill()`, `equal()`, `defaultTempo`, `settingsRead()`, `applied(_:chosen:previous:)` returning `(effective, takesEffect)`, `tempoChoose()`, computed `sampleTempo` |
| locals of the menu Tempo: `tempi`, `geltend`, `getroffen`, `wert`, `standard`, `trifft`, `an`, `zeilen`, `bereich`, `stufe`, `gewaehlt`, `start` | `tempos`, `effective`, `matched`, `value`, `isDefault` (`default` is a keyword in Swift), `matches`, `checked`, `lines`, `area`, `level`, `chosen`, `start` |
| `Texte.tempo`, `tempoEintrag(_:standard:)`, `tempoVonHand()`, `tempoUngueltig()`, `dieStimme`, `dasTempo`, `ueberstimmtText(_ was:, _ quellen:)`, `ueberstimmtEntferntText()`; local `zahl` | `Texts.tempo`, `tempoEntry(_:isDefault:)`, `tempoByHand()`, `tempoInvalid()`, `theVoice`, `theTempo`, `overriddenText(_ what:, _ sources:)`, `overriddenRemovedText()`; `number` |
| menu "Mute for" (since v0.35.0): `Kennung.stummMinuten`, `stummEinheit`, `symbolStummFuer`; `Texte.stummBis(_:)`, `stummFuer`, `stummDauer(_:)`, `stummKernZuAlt`; in `Menue` `stummFuerMenue`, `stummFuer(_:)`; locals `minuten`, `lauf`, `bis`, `format`, `uhr` | `Identity.muteMinutes`, `muteUnit`, `symbolMuteFor`; `Texts.muteUntil(_:)`, `muteFor`, `muteDuration(_:)`, `muteCoreTooOld`; in `MenuBar` `muteForMenu`, `muteFor(_:)`; `minutes`, `run`, `until`, `format`, `clock` |
| mute with a deadline in `Zustand` (since v0.34.0): `stummBis`, `fristTimer`, `stummLesen(jetzt:)`, `fristStellen(_:)`; locals `neuBis`, `zeilen`, `sekunden`, `bis`, `jetzt`, `timer`, `text` | `ServiceState.muteUntil`, `deadlineTimer`, `muteRead(now:)`, `deadlineSet(_:)`; `newUntil`, `lines`, `seconds`, `until`, `now`, `timer`, `text` |
| app icon (since v0.31.0): `icon.sh` `APP_ORDNER`, `fehler()`, `ARBEIT`, `SATZ`, `groesse`, `doppelt`; `icon.svg` gradients `grund`, `zinn` | `APP_DIR`, `error()`, `WORK`, `ICONSET`, `size`, `double`; `ground`, `tin` |
| menu History and new structure (since v0.30.0): `Kennung.verlaufImMenue`, `symbolStatus`, `symbolStumm`, `symbolStopp`, `symbolNochmal`, `symbolVerlauf`, `symbolStimme`, `symbolTempo`, `symbolProbe`, `symbolGespraechsmodus`, `symbolEinrichten`, `symbolPruefen`, `symbolEntfernen`, `symbolDienstBeenden`, `symbolAnmeldung`, `symbolProtokoll`, `symbolUeber`, `symbolUpdates`, `symbolBeenden` | `Identity.historyInMenu`, `symbolStatus`, `symbolMute`, `symbolStop`, `symbolReplay`, `symbolHistory`, `symbolVoice`, `symbolTempo`, `symbolSample`, `symbolConversationMode`, `symbolSetUp`, `symbolCheck`, `symbolRemove`, `symbolQuitService`, `symbolLogin`, `symbolLog`, `symbolAbout`, `symbolUpdates`, `symbolQuit` |
| `Texte.verlauf`, `verlaufLaedt`, `verlaufLeer`, `verlaufNichtLesbar`, `verlaufOhneAntwort`, `verlaufAbstand`, `nichtGespielt`, `verlaufEintrag(wann:projekt:anfang:still:)`, `verlaufWeitere()`, `verlaufLoeschen`, `verlaufLoeschenTitel`, `verlaufLoeschenText`, `loeschen`, `tempoZahl()`, `mitWert()`, `ungueltig`, `dienstStand()` | `Texts.history`, `historyLoading`, `historyEmpty`, `historyUnreadable`, `historyNoReply`, `historyGap`, `notPlayed`, `historyEntry(when:project:preview:silent:)`, `historyMore()`, `historyDelete`, `historyDeleteTitle`, `historyDeleteText`, `delete`, `tempoNumber()`, `withValue()`, `invalid`, `serviceStatus()` |
| in `Menue`: `kernStand`, `stimmenEintrag`, `tempoEintrag`, `dienstBeendenEintrag`, `protokollEintrag`, `verlaufMenue`, `verlauf`, `verlaufWeitere`, `verlaufFehler`, `verlaufLiest`, `untermenue()`, `symbol()`, `verlaufLesen()`, `verlaufSchluessel()`, `verlaufTitel()`, `verlaufFuellen()`, `verlaufSpielen()`, `verlaufLoeschen()`, `werteInTitel()`; locals `wahltaste`, `neu`, `fehler`, `weitere`, `geaendert`, `liste`, `schrift`, `fett`, `kursiv`, `teil()`, `grau()`, `tipp`, `wann`, `projekt`, `anfang`, `still`, `kennung`, `wert`, `zahl` | `coreState`, `voicesEntry`, `tempoEntry`, `quitServiceEntry`, `logEntry`, `historyMenu`, `history`, `historyMore`, `historyError`, `historyReading`, `submenu()`, `symbol()`, `historyRead()`, `historyKey()`, `historyTitle()`, `historyFill()`, `historyPlay()`, `historyDelete()`, `valuesInTitle()`; `option`, `new`, `error`, `more`, `changed`, `entries`, `font`, `bold`, `italic`, `part()` (font parameter `partFont`), `gray()`, `tip`, `when`, `project`, `preview`, `silent`, `id`, `value`, `number` |
| class `EinrichtungsModell`: `erledigt`, `schritt`, `ortGut`, `freiGB`, `platzGut`, `claudeDa`, `modelleDa`, `laedt`, `geladen`, `gesamt`, `modellFehler`, `ladeProzess`, `probeLaeuft`, `immerAn`, `ansageWarten`, `planUmstellen`, `konflikt`, `meldung`, `arbeitet`, `behalten`, `pruefwert`, `pruefwertUmstellen` | `SetupModel`: `done`, `step`, `placeGood`, `freeGB`, `spaceGood`, `claudePresent`, `modelsPresent`, `loading`, `loaded`, `total`, `modelError`, `loadProcess`, `sampleRunning`, `alwaysOn`, `announceWaiting`, `planSwitch`, `conflict`, `message`, `working`, `keep`, `checkValue`, `checkValueSwitch` |
| `EinrichtungsModell.macPruefen()`, `macGut`, `modelleLaden()`, `ladenAbbrechen()`, `probe()`, `stimmeSpeichern()`, `optionen`, `planHolen()`, `zeilen()`, `eintragen(umstellen:)`, `behaltenWaehlen()`; locals `werte`, `frei`, `ereignis`, `konflikte` | `macCheck()`, `macGood`, `modelsLoad()`, `loadCancel()`, `sample()`, `voiceSave()`, `options`, `planFetch()`, `lines()`, `register(switching:)` (`switch` is a keyword in Swift), `keepChoose()`; `values`, `free`, `event`, `conflicts` |
| struct `EinrichtungsAnsicht` (`modell`, `schliessen`, `weiterMoeglich`, `weiter()`, `zeile()`, views `macPruefen`, `modelle`, `hoerprobe`, `gespraechsmodus`, `fertig`), class `EinrichtungsFenster` (`fenster`, `zeigen(erledigt:)`, `schliessen()`) | `SetupView` (`model`, `close`, `nextPossible`, `next()`, `line()`, views `macCheck`, `models`, `listeningTest`, `conversationMode`, `done`), `SetupWindow` (`window`, `show(done:)`, `close()`) |
| volume, microphone pause, muted projects (since v0.36.0): `Kennung.stillProjekt`, `symbolLeise`, `symbolLaut`, `symbolProjekte`, `symbolMikrofon`, `lautstaerkeDatei`, `mikrofonDatei`, `projektDauer`, `projektDauerStandard`, `projektSpalte` | `Identity.silentProject`, `symbolQuiet`, `symbolLoud`, `symbolProjects`, `symbolMicrophone`, `volumeFile`, `microphoneFile`, `projectDuration`, `projectDurationDefault`, `projectColumn` |
| `Texte.dienstSprichtProjekt(_:)`, `dienstAngehalten(_:)`, `projekte`, `projekteTitel(stumm:)`, `projekteHinweis`, `projekteDauer(_:)`, `projektBis(_:)`, `projektSpricht`, `projektZuletzt(vor:)`, `projektTippStumm(_:)`, `projektTippLaut`, `alleWiederLaut`, `projekteLeer`, `projekteNichtLesbar`, `projekteWeitere(_:)`, `projekteKernZuAlt`, `projektStumm`, `lautstaerke`, `lautstaerkeKernZuAlt`, `mikrofon`, `mikrofonKernZuAlt`; `verlaufEintrag(…, vermerk:)`; locals `programme`, `sekunden` | `Texts.serviceSpeakingProject(_:)`, `servicePaused(_:)`, `projects`, `projectsTitle(muted:)`, `projectsNotice`, `projectsDuration(_:)`, `projectUntil(_:)`, `projectSpeaking`, `projectLast(ago:)`, `projectTipMute(_:)`, `projectTipUnmute`, `allUnmuted`, `projectsEmpty`, `projectsUnreadable`, `projectsMore(_:)`, `projectsCoreTooOld`, `projectMuted`, `volume`, `volumeCoreTooOld`, `microphone`, `microphoneCoreTooOld`; `historyEntry(…, note:)`; `programs`, `seconds` |
| `Zustand.lautstaerkeLesen()`, `mikrofonAn()`; locals `pfad`, `daten`, `text`, `zeile` | `ServiceState.volumeRead()`, `microphoneOn()`; `path`, `data`, `text`, `line` |
| in `Menue`: `lautstaerkeRegler`, `lautstaerkeLaeuft`, `lautstaerkeOffen`, `mikrofonEintrag`, `projekteMenue`, `projekteEintrag`, `projekte`, `projekteWeitere`, `projekteFehler`, `projekteLiest`, `sprechendesProjekt`, `lautstaerkeEintrag()`, `projekteLesen()`, `projekteSchluessel()`, `stummBis(_:)`, `zuletzt(_:)`, `projektDauer`, `projektTitel()`, `projekteFuellen()`, `projektDauerGewaehlt()`, `projektUmschalten()`, `alleProjekteLaut()`, `projektGeschaltet()`, `mikrofonSchalten()`, `lautstaerkeGewaehlt()`, `lautstaerkeSchreiben()`; `verlaufTitel(…, vermerk:)` | `volumeSlider`, `volumeRunning`, `volumePending`, `microphoneEntry`, `projectsMenu`, `projectsEntry`, `projects`, `projectsMore`, `projectsError`, `projectsReading`, `speakingProject`, `volumeEntry()`, `projectsRead()`, `projectsKey()`, `mutedUntil(_:)`, `last(_:)`, `projectDuration`, `projectTitle()`, `projectsFill()`, `projectDurationChosen()`, `projectToggle()`, `allProjectsUnmute()`, `projectSwitched()`, `microphoneToggle()`, `volumeChosen()`, `volumeWrite()`; `historyTitle(…, note:)` |
| locals in `Menue` (since v0.36.0): `bild()`, `ansicht`, `zeile`, `stumme`, `dauer`, `dauerMenue`, `dauerEintrag`, `spalte`, `bis`, `jetzt`, `absatz`, `wahl`, `argumente`, `offen`, `vermerk`, `projekt`, `mikrofon`, `belegt`; dictionary key `stumm` in `representedObject` | `image()`, `view`, `row`, `muted`, `duration`, `durationMenu`, `durationEntry`, `column`, `until`, `now`, `paragraph`, `choice`, `arguments`, `pending`, `note`, `project`, `microphone`, `busy`; `mute` |
| ducking (since v0.40.0): `Daempfer.swift`, class `Daempfer`, `DaempferPegel` (`faktor`, `ziel`, `schritt`), private class `Beginn` (`sperre`, `wert`, `datum`) | `Ducker.swift`, `Ducker`, `DuckerLevel` (`factor`, `target`, `step`), `Begin` (`lock`, `value`, `date`) |
| `Daempfer`: `geaendert`, `soundsource`, `kurzbefehle`, `gestoert`, `kurzbefehleFehler`, `abgebrochen`, `haengt`, `warteschlange` (label `stimmwerk.daempfer`), `beginn`, `protokollDatei`, `tap`, `aggregat`, `proc`, `beschreibung`, `ausgenommen`, `pids`, `zielFaktor`, `rate`, `pegel`, `aufloesen`, `wache`, `gestoppt`, `versuche`, `letztesLeben`, `aufsicht`, `schalter`, `schalterZuletzt` | `changed`, `soundsource`, `shortcuts`, `disturbed`, `shortcutsError`, `aborted`, `hung`, `queue` (`voicemill.ducker`), `begin`, `logFile`, `tap`, `aggregate`, `proc`, `description`, `exempted`, `pids`, `targetFactor`, `rate`, `level`, `dissolve`, `watch`, `stopped`, `attempts`, `lastAlive`, `supervision`, `switchTimer` (`switch` is a keyword in Swift), `switchLast` |
| `Daempfer`: `protokoll()`, `abgleichen()`, `schalterBeobachten()`, `setze(abgebrochen:haengt:kurzbefehleFehler:)`, `soundsourceVergessen()`, `starten()`, `beenden()`, `beendenVorEnde()`, `zeile(_:)`, `wacheEndete()`, `aufsehen()`, `aufCoreAudio()`, `adresse()`, `standardAusgang()`, `uid()`, `objekte()`, `beobachten()`, `aktiv`, `daempfen(_:_:)`, `hochfahren()`, `anlegen()`, `mischen()`, `ausnahmenAbgleichen()`, `geraetGewechselt()`, `aufloesenSofort()` | `log()`, `reconcile()`, `switchWatch()`, `set(aborted:hung:shortcutsError:)`, `soundsourceForget()`, `start()`, `stop()`, `stopBeforeEnd()`, `line(_:)`, `watchEnded()`, `supervise()`, `onCoreAudio()`, `address()`, `defaultOutput()`, `uid()`, `objects()`, `observe()` (`watch` is the process here), `active`, `duck(_:_:)`, `rampUp()`, `create()`, `mix()`, `exemptionsReconcile()`, `deviceChanged()`, `dissolveNow()` |
| locals in `Daempfer`: `pfad`, `groesse`, `alt`, `zeit`, `zeile`, `an`, `t`, `vorher`, `kern`, `aus`, `rest`, `griff`, `daten`, `ende`, `objekt`, `prozess`, `fertig`, `laeuft`, `da`, `fehler`, `gedaempft`, `faktor`, `lange`, `arbeit`, `adr`, `geraet`, `wert`, `w`, `neuePids`, `ausgang`, `eingang`, `quelle`, `qd`, `ziel`, `zd`, `qk`, `zk`, `qp`, `zp`, `soll`, `neu`; name of tap and aggregate `Stimmwerk` | `path`, `size`, `old`, `moment`, `line`, `on`, `t`, `before`, `core`, `out`, `rest`, `handle`, `data`, `end`, `object`, `process`, `done`, `running`, `present`, `error`, `ducked`, `factor`, `long`, `work`, `addr`, `device`, `value`, `v`, `newPids`, `output`, `input`, `source`, `sd`, `target`, `td`, `sc`, `tc`, `sp`, `tp`, `wanted`, `new`; `voicemill` |
| `Kennung.symbolMarke`, `symbolDaempfen`, `markeDatei`, `daempfenDatei`, `daempfungDatei`, `daempfungVorgabe`, `daempfenProtokoll`, `daempfenStill`, `daempfenNeustart`, `daempfenVersuche`, `daempfenLaeuftSchon`, `daempfenSchalterRunde`, `daempfenAbwaerts`, `daempfenAufwaerts` | `Identity.symbolMarker`, `symbolDuck`, `markerFile`, `duckFile`, `duckLevelFile`, `duckLevelDefault`, `duckLog`, `duckSilent`, `duckRestart`, `duckAttempts`, `duckAlreadyRunning`, `duckSwitchRound`, `duckDown`, `duckUp` |
| `Zustand.markeAn()`, `daempfenAn()`, `daempfungLesen()`; `EinrichtungsModell.anzeige` | `ServiceState.markerOn()`, `duckOn()`, `duckLevelRead()`; `SetupModel.display` |
| in `Menue`, since v0.39.0: `verlaufGanz(_:)`; since v0.40.0: `daempfer`, `daempfenEintrag`, `daempfungRegler`, `daempfungZeile`, `daempfungLaeuft`, `daempfungOffen`, `kurzbefehleEintrag`, `kurzbefehleLaeuft`, `daempfungEintrag()`, `daempfenAnzeigen()`, `vorEnde()`, `daempfenSchalten()`, `kurzbefehleEinrichten()`, `daempfungGewaehlt(_:)`, `daempfungSchreiben(_:)`; since v0.41.0: `markeEintrag`, `markeSchalten()`; locals of these `zeile`, `name`, `an`, `soundsource`, `ganz`, `anders`, `alternative`, `offen`, `text` | in `MenuBar`: `historyFull(_:)`; `ducker`, `duckEntry`, `duckLevelSlider`, `duckLevelRow`, `duckLevelRunning`, `duckLevelPending`, `shortcutsEntry`, `shortcutsRunning`, `duckLevelEntry()`, `duckShow()`, `beforeEnd()`, `duckToggle()`, `shortcutsSetUp()`, `duckLevelChosen(_:)`, `duckLevelWrite(_:)`; `markerEntry`, `markerToggle()`; `row`, `name`, `on`, `soundsource`, `full`, `other`, `alternative`, `pending`, `text` |
| `Texte.ganzVorlesen`, `nurKurzfassung`, `ganzTipp`, `marke`, `markeHilfe`, `markeOhneHook`, `markeKernZuAlt`, `daempfen`, `daempfung`, `daempfungHilfe`, `daempfenKernZuAlt`, `daempfenGestoert`, `daempfenGestoertHilfe`, `daempfenSoundSource`, `daempfenSoundSourceHilfe`, `daempfenKurzbefehleFehlen`, `daempfenKurzbefehleFehlenHilfe`, `daempfenUeberSoundSourceHilfe`, `kurzbefehleEinrichten`, `kurzbefehleLaeuft`, `kurzbefehleTitel`, `kurzbefehleImport`, `anzeige`, `anzeigeHinweis` | `Texts.readInFull`, `shortVersionOnly`, `fullTip`, `marker`, `markerHelp`, `markerWithoutHook`, `markerCoreTooOld`, `duck`, `duckLevel`, `duckLevelHelp`, `duckCoreTooOld`, `duckDisturbed`, `duckDisturbedHelp`, `duckSoundSource`, `duckSoundSourceHelp`, `duckShortcutsMissing`, `duckShortcutsMissingHelp`, `duckViaSoundSourceHelp`, `shortcutsSetUp`, `shortcutsRunning`, `shortcutsTitle`, `shortcutsImport`, `display`, `displayNotice` |
| since v0.42.0 in `Menue`: `vorratEintrag`, `vorratSchalten()`, `vorratLetzteNeu()`, `vorratAlleNeu()`, `vorratLoeschen(_ aktion:)`; locals `vorratMenue`, `anzahl`, `lauf` | in `MenuBar`: `stockEntry`, `stockToggle()`, `stockRedoLast()`, `stockRedoAll()`, `stockDelete(_ action:)`; `stockMenu`, `count`, `run` |
| hanging Core Audio (since v0.57.0): `CoreAudio.swift`, enum `CoreAudioNeustart` (`nichtGefunden`, `befehl`, `prozess()`, `abgebrochen(_:)`; shell variable `alt`), class `CoreAudioMitteilung` (`zentrale`, `verweigert`, `geaendert`, `an`, `erlaubnisLesen()`, `schalten(fertig:)`, `abgleichen(_:)`); locals `stand`, `erlaubt`, `fehler`, `speicher`, `inhalt` | `CoreAudioRestart` (`notFound`, `command`, `process()`, `cancelled(_:)`; `old`), `CoreAudioNotification` (`center`, `denied`, `changed`, `on`, `permissionRead()`, `toggle(done:)`, `reconcile(_:)`); `settings`, `allowed`, `error`, `store`, `content` |
| `Kennung.symbolCoreAudio`, `symbolCoreAudioMelden`, `coreAudioMelden`, `coreAudioGemeldet`, `coreAudioMitteilung`; `Zustand.coreAudioHaengt`, local `neuCoreAudio` | `Identity.symbolCoreAudio`, `symbolCoreAudioNotify`, `coreAudioNotify`, `coreAudioNotified`, `coreAudioNotificationID`; `ServiceState.coreAudioHung`, `newCoreAudio` |
| in `Menue`: `coreAudioEintrag`, `coreAudioLaeuft`, `mitteilung`, `mitteilungEintrag`, `coreAudioAnzeigen()`, `coreAudioNeuStarten()`, `mitteilungSchalten()`; local `gesperrt` | in `MenuBar`: `coreAudioEntry`, `coreAudioRunning`, `notification`, `notificationEntry`, `coreAudioShow()`, `coreAudioRestart()`, `notificationToggle()`; `blocked` |
| `EinrichtungsModell.probeFehler`, `stimmeHinweis`, `planHolen(nachFehler:)` (since v0.56.0) | `SetupModel.sampleError`, `voiceNotice`, `planFetch(afterError:)` |
| pause by hand, missed answers, headphones only (since v0.62.0): `Kennung.symbolPause`, `symbolWeiter`, `symbolNachhoeren`, `symbolKopfhoerer`, `nurKopfhoererDatei`; `Zustand.pausiert`, `kopfhoererFehlt`, `nurKopfhoererAn()`, locals `neuPausiert`, `neuOhneKopfhoerer` | `Identity.symbolPause`, `symbolResume`, `symbolMissed`, `symbolHeadphones`, `headphonesOnlyFile`; `ServiceState.paused`, `headphonesMissing`, `headphonesOnlyOn()`, `newPaused`, `newNoHeadphones` |
| `Menue.pauseEintrag`, `nachhoerenEintrag`, `kopfhoererEintrag`, `hoererGeraetEintrag`, `pauseUmschalten()`, `nachhoeren()`, `nachhoerenLesen()`, `kopfhoererSchalten()`, `hoererGeraetSchalten()`, `kopfhoererRufen(_:)`, `kopfhoererLesen()`; locals `liste`, `laeuft`, `bestaetigt`, `geraet` (since v0.62.0) | `MenuBar.pauseEntry`, `missedEntry`, `headphonesEntry`, `headphonesDeviceEntry`, `pauseToggle()`, `missed()`, `missedRead()`, `headphonesToggle()`, `headphonesDeviceToggle()`, `headphonesCall(_:)`, `headphonesRead()`; `list`, `running`, `confirmed`, `device` |
| `Symbol.orgelpfeifen(ohneKopfhoerer:)`, local `still` (since v0.62.0) | `Symbol.organPipes(noHeadphones:)`, `silent` |
| `Texte.dienstPausiert(warten:rueckfragen:)`, `symbolOhneKopfhoerer`, `pause`, `weitersprechen`, `pauseHilfe`, `pauseKernZuAlt`, `nachhoeren(_:)`, `nachhoerenLaeuft`, `nachhoerenHilfe(ausgelassen:)`, `nachhoerenKernZuAlt`, `kopfhoerer`, `kopfhoererHilfe`, `kopfhoererFehlt`, `kopfhoererGeraet(_:)`, `kopfhoererGeraetHilfe`, `kopfhoererKernZuAlt` (since v0.62.0) | `Texts.servicePausedByHand(waiting:questions:)`, `symbolNoHeadphones`, `pause`, `resume`, `pauseHelp`, `pauseCoreTooOld`, `missed(_:)`, `missedRunning`, `missedHelp(skipped:)`, `missedCoreTooOld`, `headphones`, `headphonesHelp`, `headphonesMissing`, `headphonesDevice(_:)`, `headphonesDeviceHelp`, `headphonesCoreTooOld` |
| since v0.63.0: `Menue.nachhoerenAktiv`, `verlaufZeile(_:_:vermerk:)` (inner name `eigener`), `verlaufAbEintrag()`, `verlaufAbSpielen(_:)`; locals `zeile`, `antwort`, `menue`; `Texte.verlaufAb`, `verlaufAbHilfe`, `verlaufAbLaeuft`, `verlaufAbKernZuAlt` | `MenuBar.missedActive`, `historyRow(_:_:note:)` (`own`), `historySinceEntry()`, `historySincePlay(_:)`; `row`, `answer`, `menu`; `Texts.historySince`, `historySinceHelp`, `historySinceRunning`, `historySinceCoreTooOld` |
| `Texte.coreAudioStatus`, `coreAudioStatusHilfe`, `coreAudioNeustart`, `coreAudioNeustartTitel`, `coreAudioNeustartText`, `neuStarten`, `coreAudioPasswort`, `coreAudioAbgebrochen`, `coreAudioFehlt`, `coreAudioVonHand`, `coreAudioMelden`, `coreAudioMeldenHilfe`, `coreAudioMeldenAus`, `coreAudioMeldenVerweigert`, `coreAudioHaengt`, `coreAudioMitteilung`, `stimmeNichtGespeichert(_:)` | `Texts.coreAudioStatus`, `coreAudioStatusHelp`, `coreAudioRestart`, `coreAudioRestartTitle`, `coreAudioRestartText`, `restart`, `coreAudioPassword`, `coreAudioCancelled`, `coreAudioMissing`, `coreAudioByHand`, `coreAudioNotify`, `coreAudioNotifyHelp`, `coreAudioNotifyOff`, `coreAudioNotifyDenied`, `coreAudioHung`, `coreAudioNotification`, `voiceNotSaved(_:)` |
| visible texts: `Core Audio neu starten …`, `Mitteilung, wenn Core Audio hängt`, `Core Audio hängt, hier kommt kein Ton` | `Restart Core Audio …`, `Notify when Core Audio hangs`, `Core Audio hangs, no sound here` |
| keyboard shortcuts (since v0.64.0): enum `KuerzelBefehl` (`stopp`, `pause`, `nochmal`, `stumm`; `titel`, `vorschlag`), struct `Kuerzel` (`taste`, `zusatz`, `alleZusatztasten`, `funktionstasten`, `namen`, `ziffernblock`, `genugZusatztasten`, `anzeige`, `tastenname`, `gross(_:)`, `zeichen(_:)`) | `HotkeyCommand` (`stop`, `pause`, `replay`, `mute`; `title`, `suggestion`), `Hotkey` (`key`, `modifiers`, `allModifiers`, `functionKeys`, `names`, `keypad`, `enoughModifiers`, `display`, `keyName`, `upper(_:)`, `char(_:)`) |
| enum `KuerzelFehler` (`zuWenigZusatztasten`, `doppelt`, `vonMacOS`, `belegt`, `abgelehnt`; `text`), protocol `KuerzelAnmeldung` (`gedrueckt`, `anmelden(_:fuer:)`, `abmelden(_:)`, `vonMacOS()`), class `CarbonAnmeldung` (`angemeldet`, `empfaengerStatus`) | `HotkeyError` (`tooFewModifiers`, `duplicate`, `fromMacOS`, `taken`, `rejected`; `text`), `HotkeyRegistration` (`pressed`, `register(_:for:)`, `unregister(_:)`, `fromMacOS()`), `CarbonRegistration` (`registered`, `receiverStatus`) |
| class `Tastenkuerzel`: `an`, `belegung`, `fehler`, `aufnahme`, `abgewiesen`, `speicher`, `anmeldung`, `starten()`, `gespeichert()`, `sichern()`, `abgleichen()`, `pruefen(_:fuer:)`, `anmelden(_:fuer:)`, `schalten(_:)`, `aufnehmen(_:)`, `aufnahmeBeenden()`, `taste(_:)`, `leeren(_:)`, `vorschlaegeWiederherstellen()` | `Hotkeys`: `on`, `assignment`, `errors`, `recording`, `refused`, `store`, `registration`, `start()`, `stored()`, `save()`, `reconcile()`, `check(_:for:)`, `register(_:for:)`, `turn(_:)`, `record(_:)`, `recordingEnd()`, `press(_:)`, `clear(_:)`, `suggestionsRestore()` |
| locals there: `quelle`, `roh`, `daten`, `tot`, `laenge`, `puffer`, `belegung` (keyboard layout), `nummer`, `werte`, `wert`, `zahlen`, `neu`, `anderer`, `grund`, `art`, `selbst`, `ereignis`, `zeiger`, `kennung`, `griff`, `liste`, `eintrag`, `maske` | `source`, `raw`, `data`, `dead`, `length`, `buffer`, `layout`, `number`, `values`, `value`, `numbers`, `new`, `other`, `reason`, `kind`, `own`, `event`, `pointer`, `id`, `handle`, `list`, `entry`, `mask` |
| `TastenkuerzelAnsicht` (`modell`, `zeile(_:)`; locals `nimmtAuf`, `grund`), `TastenkuerzelFenster` (`fenster`, `tasten`, `zeigen()`, `bauen()`; local `paare`) | `HotkeysView` (`model`, `row(_:)`; `isRecording`, `reason`), `HotkeysWindow` (`window`, `keys`, `show()`, `build()`; `pairs`) |
| in `Menue` (since v0.64.0): `tastenkuerzel`, `tastenkuerzelFenster`, `tastenkuerzelEintrag`, `offeneMeldungen`, `rechtsklickBeobachten()`, `tastenkuerzelZeigen()`, `kuerzelGedrueckt(_:)`, `meldenUndWarten(_:_:)`; locals `rechts`, `fenster`, `stoppEintrag` | in `MenuBar`: `hotkeys`, `hotkeysWindow`, `hotkeysEntry`, `openReports`, `rightClickWatch()`, `hotkeysShow()`, `hotkeyPressed(_:)`, `reportAndWait(_:_:)`; `right`, `window`, `stopEntry` |
| `Kennung.symbolTastenkuerzel`, `tastenkuerzelAn`, `tastenkuerzelBelegung`, `tastenkuerzelZeichen` | `Identity.symbolHotkeys`, `hotkeysOn`, `hotkeysAssignment`, `hotkeysSignature` |
| `Texte.stoppHilfe`, `tastenkuerzel(ohneWirkung:)`, `kuerzelTitel`, `kuerzelEinschalten`, `pauseUndWeiter`, `kuerzelKeines`, `kuerzelDruecken`, `kuerzelAendern(_:)`, `kuerzelLeeren(_:)`, `kuerzelVorschlaege`, `kuerzelHinweis`, `kuerzelAufnahmeHinweis`, `kuerzelZuWenig`, `kuerzelDoppelt(_:)`, `kuerzelVonMacOS`, `kuerzelBelegt`, `kuerzelAbgelehnt(_:)`, `leertaste`, `ziffernblock(_:)`, `tasteNummer(_:)` | `Texts.stopHelp`, `hotkeys(withoutEffect:)`, `hotkeysTitle`, `hotkeysTurnOn`, `pauseAndResume`, `hotkeyNone`, `hotkeyPress`, `hotkeyChange(_:)`, `hotkeyClear(_:)`, `hotkeysSuggestions`, `hotkeysNotice`, `hotkeyRecordingNotice`, `hotkeyTooFew`, `hotkeyDuplicate(_:)`, `hotkeyFromMacOS`, `hotkeyTaken`, `hotkeyRejected(_:)`, `spaceBar`, `keypad(_:)`, `keyNumber(_:)` |
| actions (since v0.65.0): `AktionFehler` (`satz`), struct `Auswahl` (`kern`, `stimme`, `tempo`), class `AuswahlStand` (`geteilt`, `sperre`, `auswahl`, `gerufen`, `setzen(_:)`, `aktionGerufen`, `aktionBeginnt()`, `abwarten(_:)`) | `ActionError` (`sentence`), `Selection` (`core`, `voice`, `tempo`; `choice` is the word for `Wahl`), `SelectionState` (`shared`, `lock`, `selection`, `called`, `set(_:)`, `actionCalled`, `actionBegins()`, `waitFor(_:)`) |
| enum `AktionenAblauf`: `sprechen(_:warten:frist:)`, `stoppen()`, `pausieren(_:)`, `stumm(_:)`, `laut()`, `lautstaerke(_:)`, `minuten(_:)`, `hook(_:)`, `pruefen(_:_:)`, `fehler(_:_:)`, `lauf(_:eingabe:)`; private class `Abbruch` (`prozess`, `laeuft`, `abgebrochen`, `gestartet()`, `abbrechen()`); locals `modelle`, `da`, `quelle`, `abbruch`, `ergebnis`, `satz`, `rest`, `weiter` | `ActionsRun`: `speak(_:wait:deadline:)`, `stop()`, `pause(_:)`, `mute(_:)`, `unmute()`, `volume(_:)`, `minutes(_:)`, `hook(_:)`, `check(_:_:)`, `error(_:_:)`, `run(_:input:)`; `Abort` (`process`, `running`, `aborted`, `started()`, `abort()`); `models`, `present`, `source`, `abort`, `result`, `sentence`, `rest`, `continuation` |
| `Lauf.nichtGestartet`; `Aufruf.starten(_:eingabe:auf:gestartet:fertig:)`, locals `schlange`, `ein`, `griff`; `Menue.auswahlTeilen()` | `Run.notStarted`; `Call.start(_:input:on:started:done:)`, `queue`, `into` (`in` is a keyword in Swift), `handle`; `MenuBar.selectionShare()` |
| `Kennung.aktionQuelle`, `aktionKernFrist`, `pauseLeer`; `Texte.aktionKernUnbekannt`, `aktionKernStartetNicht`, `aktionKlonStartetNicht(_:)`, `aktionModelleFehlen`, `aktionDauerGrenzen`, `aktionLautstaerkeGrenzen` | `Identity.actionSource`, `actionCoreDeadline`, `pauseEmpty`; `Texts.actionCoreUnknown`, `actionCoreDoesNotStart`, `actionCloneDoesNotStart(_:)`, `actionModelsMissing`, `actionDurationLimits`, `actionVolumeLimits` |
| `bauen.sh` (since v0.65.0): `METADATEN`, `PROZESSOR`, `SDK`, `XCODE_BUILD`, `ZIEL_SYSTEM`; files `quellen`, `werte`, `protokoll`; step `Aktionen für die Kurzbefehle-App` | `build.sh`: `METADATA`, `PROCESSOR`, `SDK`, `XCODE_BUILD`, `TARGET_SYSTEM`; `sources`, `values`, `log`; `Actions for the Shortcuts app` |
| `bundle_pruefen.py` (since v0.65.0): `METADATEN`, `AKTIONEN`, `AUSWAHLEN`, `_abweichungen(art, soll, ist)`, `aktionen_pruefen(bundle)`; locals `aktionen`, `auswahlen` | `check_bundle.py`: `METADATA`, `ACTIONS`, `CHOICES`, `_mismatches(kind, wanted, actual)`, `check_actions(bundle)`; `actions`, `choices` |
| `Kennung` (since v0.66.0): `markiertOption`, `markiertQuelle`, `markiertLaedt` (`Modell lädt`), `markiertTon` (`Bottle`), `markiertTonLautstaerke`, `vorlesenMitteilung` (`vorlesen`) | `Identity`: `selectedOption`, `selectedSource`, `selectedLoading` (`model loading`), `selectedSound` (`Bottle`), `selectedSoundVolume`, `selectedNotice` (`read-selection`) |
| `Kennung` (since v0.66.1): `daempfenStabil`, `daempfenHaengt`, `aktionenDienst` | `duckStable`, `duckHangs`, `actionsService` |
| `Texte`: `hooksUnbekannt`, `vorlesenNicht`, `vorlesenOhneText`, `vorlesenKernZuAlt` | `Texts`: `hooksUnknown`, `readingNot`, `readingWithoutText`, `readingCoreTooOld` |
| `Beenden` (since v0.66.1): `benutzt`, `antwort()`, `bleibt(absender:benutzt:)`, `absender(_:)`, `programm(_:)`; log category `beenden` | `Quitting`: `used`, `answer()`, `stays(sender:used:)`, `sender(_:)`, `program(_:)`; `quitting` |
| `HookStand` (since v0.66.1): `grund`, `kern(bisher:)`, `einstellungenGelten(_:gelesen:)`, `einrichtungFaellig(gezeigt:aktionGerufen:geoeffnet:)` | `HookState`: `reason`, `core(previous:)`, `settingsApply(_:read:)`, `setupDue(shown:actionCalled:opened:)` |
| `Zustand.daempfenSeit()` | `ServiceState.duckSince()` |
| `Menue` (since v0.66.0, v0.66.1): `hookStand`, `hookStandLiest`, `geoeffnet`, `vorlesenHinweis`, `vorleser`, `wiederGeoeffnet()`, `einrichtungAnbieten()`, `statusLesen(_:)`, `entfernenFragen(_:)`, `updateZeigen(_:_:)`; local `vorlesen` | `MenuBar`: `hookState`, `hookStateReading`, `opened`, `selectionNotice`, `selectionReader`, `openedAgain()`, `setupOffer()`, `statusRead(_:)`, `removeAsk(_:)`, `updateShow(_:_:)`; `notice` |
| `EinrichtungsModell` (since v0.66.1): `planFehlt`, `planAnfrage`, `planStand`; locals `anfrage`, `eingabe`, `wert`; `EinrichtungsAnsicht.groesse`, `gespraechsmodusKnoepfe` | `SetupModel`: `planMissing`, `planRequest`, `planState`; `request`, `input`, `value`; `SetupView.size`, `conversationModeButtons` |
| `Daempfer` (since v0.66.1): `tapFehlt`, `soll`, `sitzung`, `sitzungDesTons`, `wacheSeit`, `schalterJetzt`, `ohneTon()`, `nochEinmal(_:)`, `messen(_:)`, `anlegenUndMelden()` | `Ducker`: `tapMissing`, `wanted`, `session`, `sessionOfSound`, `watchSince`, `switchNow`, `withoutSound()`, `onceMore(_:)`, `measure(_:)`, `createAndReport()` |
| `Vorlesen.swift` (since v0.66.0): class `Vorleser` (`hinweis`, `einrichten`, `fokus`, `bestaetigen`, `aufruf`, `unterwegs`, `vorlesen(_:userData:error:)`, `ton()`, `angekommen(_:)`; locals `brett`, `davor`), class `FokusRueckgabe` (`frist`, `mitte`, `aktiv`, `ziel`, `beobachter`, `vormerken()`, `verwerfen()`, `programmDavor()`; locals `zurueck`, `bis`), class `VorlesenHinweis` (`offen`, `zeigen(_:)`, `ohneMitteilung(_:)`, `abholen()`; locals `zentrale`, `inhalt`, `erlaubt`) | `ReadSelection.swift`: `SelectionReader` (`notice`, `setUp`, `focus`, `confirm`, `call`, `underWay`, `readSelection(_:userData:error:)`, `sound()`, `arrived(_:)`; `board`, `before`), `FocusReturn` (`deadline`, `center`, `active`, `target`, `observer`, `remember()`, `discard()`, `programBefore()`; `back`, `until`), `SelectionNotice` (`open`, `show(_:)`, `withoutNotification(_:)`, `fetch()`; `center`, `content`, `allowed`) |
| `AktionenAblauf.sprechen(_:warten:markiert:frist:)` (since v0.66.0) | `ActionsRun.speak(_:wait:selected:deadline:)` |
| `bundle_pruefen.py` (since v0.66.0 to v0.67.0): `OHNE_GRENZEN`, `GRENZEN`, `DARSTELLUNG`, `ZAHLENFELD`, `IN_MINUTEN`, `EINHEIT`, `MINUTEN`, `DIENST_NACHRICHT`, `DIENST_TYPEN`, `_grenzen(aktionen)`, `_einheiten(aktionen)`, `dienst_pruefen(bundle)`; locals `aktion`, `angabe`, `metadaten`, `angaben`, `dienst`, `soll`, `ist`, `feld` | `check_bundle.py`: `WITHOUT_LIMITS`, `LIMITS`, `CONTROL_STYLE`, `NUMBER_FIELD`, `IN_MINUTES`, `UNIT`, `MINUTES`, `SERVICE_MESSAGE`, `SERVICE_TYPES`, `_limits(actions)`, `_units(actions)`, `check_service(bundle)`; `action`, `parameter`, `metadata`, `parameters`, `service`, `wanted`, `actual`, `field` |

### `tests/test_app_errors.py`, `tests/app_errors_check.swift` and `tests/ducker_check.swift` (since v0.66.1)

| Stimmwerk | voicemill |
|---|---|
| `QUELLEN`, `KENNUNG_IM_TEST`, `ERSATZ`; classes `Dialoge` (`test_jeder_dialog_aus_einem_ergebnis_geht_ueber_den_runloop`), `AppFehler` (`test_pruefungen_in_swift`); variable `BILDER`; argument `daempfer`; temp prefix `af`, directories `klon`, `ton`; files `aufrufe`, `verhalten`, `weiterN`; program `pruefung` | `SOURCES`, `IDENTITY_IN_TEST`, `REPLACEMENT`; `Dialogs` (`test_every_dialog_from_a_result_goes_through_the_runloop`), `AppErrors` (`test_checks_in_swift`); `PICTURES`; `ducker`; `ae`, `clone`, `sound`; `calls`, `behavior`, `goN`; `check` |
| `nachVerbinden`; in `Pruefung`: `warte(_:bis:)`, `warteAufAufruf(_:)`, `appPruefen()`, `fensterVerbergen()`, `planUeberholt()`, `planGleicheEingabe()`, `planFehlerUeberholt()`, `planNochNichtDa()`, `planUmstellenGescheitert()`, `planGescheitert()`, `planEintragen()`, `streifen(_:oben:)`, `einrichtungPasstInsFenster()`, `einrichtungGibtModellFrei()`, `hookStand()`, `beenden()`, `dialogLaesstWarteschlangeLaufen()`, `dienstSchliesstVorher()` | `afterConnecting`; in `Check`: `wait(_:until:)`, `waitForCall(_:)`, `appCheck()`, `windowsHide()`, `planOvertaken()`, `planSameInput()`, `planErrorOvertaken()`, `planNotThereYet()`, `planSwitchFailed()`, `planFailed()`, `planRegister()`, `strip(_:top:)`, `setupFitsIntoTheWindow()`, `setupReleasesTheModel()`, `hookState()`, `quitting()`, `dialogLetsTheQueueRun()`, `serviceClosesBefore()` |
| class `Ton` (`da`, `tapFehler`, `tapDa`, `angelegt`, `legtAn`, `zuruecksetzen()`, `stoppHaelt()`, `anlegenHaelt()`, `geraetWechselt()`, `hoeren(_:_:)`, `tapAnlegen()`, `tapAufloesen()`, `stoppen()`); in `Pruefung`: `schalter`, `an`, `aus`, `bis(_:)`, `weiter(_:)`, `daempfer(_:_:)`, `daempferPruefen()`, `tapScheitert()`, `wacheEndet()` | `Sound` (`there`, `tapError`, `tapThere`, `created`, `creating`, `reset()`, `stopHolds()`, `createHolds()`, `deviceChanges()`, `listen(_:_:)`, `tapCreate()`, `tapDissolve()`, `stopping()`); in `Check`: `switchFile`, `on`, `off`, `until(_:)`, `go(_:)`, `ducker(_:_:)`, `duckerCheck()`, `tapFails()`, `watchEnds()` |

### `tests/test_check_bundle.py` (`tests/test_bundle_pruefen.py`, since v0.65.0)

| Stimmwerk | voicemill |
|---|---|
| `AUFGEZEICHNET`; class `AktionenImBundle`: `self.b`, `self.bundle`, `self.datei`, `self.daten`, `_befunde()`; locals `faelle`, `aendern`, `inhalt`, `befund` | `RECORDED`; `ActionsInTheBundle`: `self.b`, `self.bundle`, `self.file`, `self.data`, `_findings()`; `cases`, `change`, `content`, `finding` |
| `test_vollstaendig`, `test_fehlende_metadaten_scheitern_auch_in_der_ganzen_pruefung`, `test_leere_metadaten`, `test_jede_abweichung_ist_ein_befund`, `test_unbekannte_form`; samples `Neu`, `frist`, `Schalter` | `test_complete`, `test_missing_metadata_fail_in_the_whole_check_too`, `test_empty_metadata`, `test_every_mismatch_is_a_finding`, `test_unknown_form`; `New`, `deadline`, `Switch` |
| `AktionenImBundle` (since v0.66.1, v0.67.0): `test_fester_bereich_an_der_lautstaerke`, `test_regler_an_der_lautstaerke`, `test_ohne_metadaten_ist_kein_bereich_nicht_belegt`, `test_vorgabe_der_dauer_nicht_in_minuten`, `test_ohne_metadaten_ist_die_einheit_nicht_belegt`; locals `grenze`, `prozent`, `dauer` | `ActionsInTheBundle`: `test_fixed_range_at_the_volume`, `test_slider_at_the_volume`, `test_without_metadata_no_range_is_not_proven`, `test_default_of_the_duration_not_in_minutes`, `test_without_metadata_the_unit_is_not_proven`; `limit`, `percent`, `duration` |
| class `DienstImBundle` (since v0.66.0): `test_die_info_plist_des_repos`, `test_jede_abweichung_ist_ein_befund`, `test_ohne_dienst_oder_unlesbar`; locals `dienste`, `inhalt`; name `Probe` | `ServiceInTheBundle`: `test_the_info_plist_of_the_repo`, `test_every_mismatch_is_a_finding`, `test_without_service_or_unreadable`; `services`, `content`; `Sample` |

### `tests/test_actions_app.py` and `tests/actions_check.swift` (since v0.65.0)

| Stimmwerk | voicemill |
|---|---|
| `QUELLEN`, `ERSATZ` (`@KERN@`, `@ART@`); class `Aktionen`: `_ersatzkern(kern, python)`, `test_pruefungen_in_swift`; locals `programm`, `bau`, `lauf` | `SOURCES`, `REPLACEMENT` (`@CORE@`, `@KIND@`); `Actions`: `_fake_core(core, python)`, `test_checks_in_swift`; `program`, `build`, `run` |
| files in the test directory `aufrufe`, `verhalten`, `eingabe`, `ungelesen`, `erstschreiben`, `klon`, `stimmwerk`, `da.*`, program `pruefung` | `calls`, `behavior`, `input`, `unread`, `writefirst`, `clone`, `voicemill`, `there.*`, `check` |
| enum `Pruefung`: `geprueft`, `falsch`, `gleich(_:_:_:)`, `verhalten(_:)`, `modelleDa`, `lesen(_:)`, `aufrufe()`, `warteAuf(_:_:)`, `ergebnis(_:)` (`abgebrochen`, `anderer Fehler`), `kaltstart()`, `zerlegt(_:)`, `sprechen()`, `langeTexte()`, `abbruch()`, `stoppenUndPause()`, `stummUndLaut()`, `lautstaerke()`, `zugleich()`, `offenerDialog()`, `ohnePython()`; last line `N geprüft, 0 falsch` | `Check`: `checked`, `wrong`, `equal(_:_:_:)`, `behavior(_:)`, `modelsPresent`, `read(_:)`, `calls()`, `waitFor(_:_:)`, `result(_:)` (`aborted`, `other error`), `coldStart()`, `split(_:)`, `speak()`, `longTexts()`, `abort()`, `stopAndPause()`, `muteAndUnmute()`, `volume()`, `atOnce()`, `openDialog()`, `withoutPython()`; `N checked, 0 wrong` |
| selected text (since v0.66.0): `vorlesen()`, `fokus()`, `rufen(_:)`, `hinweise`, `einrichtungen`, `bestaetigt`, `appAktiv`, `zurueckgegeben`, `mitte`, `vorleser`, inner `nachVorne()`; variable `DIENST` | `readSelection()`, `focus()`, `request(_:)`, `notices`, `setups`, `confirmed`, `appActive`, `givenBack`, `center`, `reader`, `toTheFront()`; `SERVICE` |

### `tests/test_hotkeys_app.py` and `tests/hotkeys_check.swift` (since v0.64.0)

| Stimmwerk | voicemill |
|---|---|
| class `Tastenkuerzel`: `test_pruefungen_in_swift`; directory `tastenkuerzel`, file `einstellungen` | `Hotkeys`: `test_checks_in_swift`; `hotkeys`, `settings` |
| class `Attrappe` (`angemeldet`, `fremd`, `system`); in `Pruefung`: `k(_:_:)`, `rueck`, `drei`, `vorschlaege`, `frisch()`, `modell()`, type `Bau`, `schalter()`, `aufnahme()`, `belegt()`, `gespeichertes()`, `anzeige()` | `Fake` (`registered`, `foreign`, `system`); in `Check`: `k(_:_:)`, `back`, `three`, `suggestions`, `fresh()`, `model()`, `Build`, `switching()`, `recording()`, `taken()`, `storedValues()`, `display()` |

### `tools/timings.py`

| Stimmwerk | voicemill |
|---|---|
| `umrechnen()`, inner `sekunden()`, `main()` | `convert()`, `seconds()`, `main()` |
| argparse `--stimme`, `--tempo`, positionals `roh`, `text`, `ziel`; locals `rate`, `ergebnis`, `tmp` | `--voice`, `--tempo`, `raw`, `text`, `target`; `rate`, `result`, `tmp` |
| in `qwen.py`: local `zeiten` | `timings` |
| in `narrate.sh`: local `zeiten`, temp file `zeiten.json` | `timings`, `timings.json` |

### `tests/test_timings.py`

| Stimmwerk | voicemill |
|---|---|
| `REPO`, `ABHAENGIG`, `ROH` | `REPO`, `DEPENDENCIES`, `RAW` |
| class `Umrechnen`: `test_tempo_eins_ist_exakt`, `test_tempo_teilt_alle_werte`; `self.z`, local `e` | `Convert`: `test_tempo_one_is_exact`, `test_tempo_divides_all_values`; `self.t`, `r` |
| class `Verdrahtung`: `test_jede_marke_samt_pausen`; locals `stuecke`, `stimme`, `laengen`, `laenge`, `ziel`, `roh`, `absatzpause` (temp prefix `zeiten`) | `Wiring`: `test_every_marker_with_pauses`; `chunks`, `voice`, `lengths`, `length`, `target`, `raw`, `paragraph_pause` (`timings`) |

### `tests/test_setup.py` (`tests/test_einrichten.py`, since v0.56.0)

| Stimmwerk | voicemill |
|---|---|
| `SKRIPT`, `UV` with `UV_PIP` values `ohne-netz`, `haengt`; variables `BEREIT`, `ziel` | `SCRIPT`, `UV` with `no-network`, `hangs`; `READY`, `target` |
| class `Einrichten`: `_umgebung(ordner, inhalt)`, `_lauf()`, `_uebrig()`, `_ist_alt()`; file `marke`, contents `alt`, `halb` | `Setup`: `_environment(dir, content)`, `_run()`, `_left()`, `_is_old()`; `marker`, `old`, `half` |
| `test_erste_einrichtung_und_update`, `test_gescheitertes_update_behaelt_die_alte`, `test_gescheiterte_erste_einrichtung_laesst_nichts_halbes`, `test_strg_c_behaelt_die_alte`, `test_nach_hartem_ende_gilt_die_beiseitegelegte`, `test_falscher_aufruf_fasst_nichts_an` | `test_first_setup_and_update`, `test_failed_update_keeps_the_old_one`, `test_failed_first_setup_leaves_nothing_half_done`, `test_ctrl_c_keeps_the_old_one`, `test_after_a_hard_end_the_one_put_aside_applies`, `test_wrong_call_touches_nothing` |

### `tests/test_core_audio_app.py` (since v0.57.0)

| Stimmwerk | voicemill |
|---|---|
| `QUELLE`, `befehl()`; class `Text`: `test_passt_unveraendert_in_den_applescript` | `SOURCE`, `command()`; `Text`: `test_fits_into_the_applescript_unchanged` |
| class `Neustart`: `_ersatz(taub)`, `_lauf(ersatz)`, `test_sigterm_genuegt`, `test_taub_endet_mit_sigkill`, `test_ohne_oder_mit_zwei_prozessen_kein_signal` | `Restart`: `_fake(deaf)`, `_run(fakes)`, `test_sigterm_is_enough`, `test_deaf_ends_with_sigkill`, `test_no_signal_without_or_with_two_processes` |

### `tests/test_linux.py`

| Stimmwerk | voicemill |
|---|---|
| `REPO`, `ABHAENGIG`, `BASH`, `attrappe()` | `REPO`, `DEPENDENCIES`, `BASH`, `fake()` |
| class `Einrichten`: `glibc()`, `system()`, `karte()`, `lauf()` | `SetupScript`: `glibc()`, `system()`, `card()`, `run_setup()` (`run` would override `TestCase.run`) |
| `test_linux_mit_karte_nimmt_linux_pins_ohne_index` (`…_und_cpu_index` up to v0.26.0), `test_mac_ohne_index`, `test_ohne_karte_verweist_auf_fernbetrieb`, `test_alter_treiber`, `test_alte_karte`, `test_wenig_freier_speicher_nur_hinweis` | `test_linux_with_card_takes_linux_pins_without_index`, `test_mac_without_index`, `test_without_card_points_to_remote_mode`, `test_old_driver`, `test_old_card`, `test_little_free_memory_only_a_notice` |
| `test_alte_glibc`, `test_glibc_genau_an_der_grenze`, `test_ohne_glibc`, `test_ohne_portaudio`, `test_anderes_system`, `test_gescheiterte_installation_raeumt_venv_weg`, `test_falscher_aufruf` | `test_old_glibc`, `test_glibc_exactly_at_the_limit`, `test_without_glibc`, `test_without_portaudio`, `test_other_system`, `test_failed_installation_removes_venv`, `test_wrong_call` |
| class `Pfade`: `pfade()`, `test_hook_skript`, `test_dienst_gleich_wie_hook_skript`, `test_jit_cache_nur_unter_linux` | `Paths`: `paths()`, `test_hook_script`, `test_service_same_as_hook_script`, `test_jit_cache_only_on_linux` |
| class `Ausgabe`: `waehlen()`, `test_ohne_wert_bleibt_standard`, `test_nummer`, `test_name`, `test_aus_der_einstellungsdatei` | `Output`: `choose()`, `test_without_value_the_default_stays`, `test_number`, `test_name`, `test_from_the_settings_file` |
| locals `ordner`, `inhalt`, `pfad`, `maschine`, `zeile`, `ausgabe`, `umgebung`, `aufrufe`, `plattform`, `modul`, `namen`, `vorab`, `werte`, `erwartet`; temp prefixes `einrichten`, `pfade`, `ausgabe`; files `aufrufe.log`, `pip_scheitert` | `dir`, `content`, `path`, `machine`, `line`, `output`, `environment`, `calls`, `platform`, `module`, `names`, `preload`, `values`, `expected`; `setup`, `paths`, `output`; `calls.log`, `pip_fails` |

### `.github/workflows/lint.yml`

| Stimmwerk | voicemill |
|---|---|
| shell `ausgabe.txt`, `uebersprungen`, `datei`, `norm()`, `fehlt` (since v0.24.0); since v0.29.0 `gemeinsam`, `paket`, `name()`, `mac`, `win`, directory `attrappen`, job `windows` | `output.txt`, `skipped`, `file`, `norm()`, `missing`; `shared`, `package`, `name()`, `mac`, `win`, `fakes`, `windows` |

### `.github/workflows/app.yml` and `release.yml`

| Stimmwerk | voicemill |
|---|---|
| jobs `bau`, `signiert`, `anhaengen` (`app.yml`) | `build`, `signed`, `attach` |
| jobs `entwurf`, `app`, `veroeffentlichen`, `cask`, `cask-pruefen` (`release.yml`) | `draft`, `app`, `publish`, `cask`, `cask-check` |
| input `ohne_app` | `without_app` |
| shell `fehlt`, `fertig`, `entwurf`, `TITEL`, `OHNE_APP`, `QUELLE`, `ANTWORT`, `DATEI_SHA`, `ALT`, `NEU`; `antwort` (job `veroeffentlichen`, since v0.24.0) | `missing`, `uploaded` (`done` is a shell keyword), `draft`, `TITLE`, `WITHOUT_APP`, `SOURCE`, `REPLY`, `FILE_SHA`, `OLD`, `NEW`; `reply` |
| files under `RUNNER_TEMP`: `signieren.keychain-db`, `zertifikat.p12`, `notar/`, build directory `bau` | `signing.keychain-db`, `certificate.p12`, `notary/`, `build` |

### `tools/pdf_to_text.py`

Identifiers are already English. Only strings and the language-bound word lists change (see
"Rewritten, not translated").

| Stimmwerk | voicemill |
|---|---|
| since v0.66.0 (1.4.0): `MARKIERT_ZEILE`, `MARKIERT_VOLL`, `_MARKIERT_URL_RE`, `_MARKIERT_URL_REST_RE`, `_MONATE`, `_MARKIERT_PUNKT_RE` (group `zeichen`), `_markiert_absaetze(zeilen)`, `_markiert_ohne_adressen(absatz)`; locals `ueblich`, `umbrochen`, `voll`, `in_liste`, `punkt`, `getrennt`, `nach_url`, `bloecke`, `roh` | `SELECTED_LINE`, `SELECTED_FULL`, `_SELECTED_URL_RE`, `_SELECTED_URL_REST_RE`, `_MONTHS`, `_SELECTED_ITEM_RE` (`mark`), `_selected_paragraphs(lines)`, `_selected_without_addresses(para)`; `usual`, `wrapped`, `full`, `in_list`, `item`, `hyphenated`, `after_url`, `blocks`, `raw` |

### `tools/readaloud.py`

| Stimmwerk | voicemill |
|---|---|
| `PDF_TO_TXT` (points to `pdf_zu_text.py`) | `PDF_TO_TXT` (points to `pdf_to_text.py`) |
| `_ORD`, `_ADVERB`, `_MONTHS`, `_ROMAN`, `_NUMWORD`, `_NUMWORD_TEENS`, `_ROMAN_DIGITS`, `_ROMAN_UNIT`, `_ROMAN_AFTER` | same names, English content |
| `ordinal()`, `_date()`, `_ordinals()`, `_roman_value()`, `_roman_numerals()`, `_arrows()`, `speakable()`, `_list_marker()`, `_item_end()`, `_ends_sentence()`, `_terminate()` | same names, English rules |
| `_ABBREVIATIONS`, `_SPELL`, `_EXPAND` | same names, English content |
| `_URL_RE`, `_FOOTREF_RE`, `_HEADING_RE`, `_BACK_MATTER_RE` | same names; `_HEADING_RE` and `_BACK_MATTER_RE` with English content |
| `_spell_if_listed()`, `_spell()` | same names |
| `_parse_table()`, `_join_hyphenated()`, `_table_text()` | same names |
| `convert()`, `_source_text()`, `main()` | same names |
| `_DATIVE`, `_NOMINATIVE`, `_sogenannt()` | dropped (German case endings) |
| `_GZ`, `_GENDER_IRREGULAR`, `_GENDER_SG_BARE`, `_DATIV_PL`, `_OBLIQUE_SG`, `_WEAK_SG`, `_gender_stem()`, `_gender_singular()`, `_gender_plural()`, `generic_masculine()` | dropped (German gender forms) |
| `_ENGINE`, `_QWEN_NO_SPELL`, `_ESPEAK_EXPAND`, `_QWEN_EXPAND`, `_PHRASES`, `_ANGLICISMS`, `_STEMS`, `_anglicisms()`, `_MAX_SENTENCE`, `_SPLIT_MARKS`, `_split_long()`, `_EN_WORDS`, `_DE_WORDS`, `_EN_NOTE`, `_is_english()`, `_drop_english_quotes()` | dropped (Piper branch and English quotes in German text) |
| heading labels `Kapitel`, `Abschnitt` | `Chapter`, `Section` |
| margin note label `Stichwort:` | `Note:` |
| item kinds `para`, `heading`, `caption`, `note`, `table` | unchanged |
| since v0.56.0: `_CAPTION_RE`, `_toc_line()`, `_chapter_title()`, `_main_part()`, `_report_skipped()`, `_write_whole()` and their locals | unchanged (English upstream) |
| messages on stderr since v0.56.0: `Ausgelassen vor „…“ (PDF-Seite N): N Wörter, vom Deckblatt bleibt der Titel`, `Ausgelassen ab „…“ (PDF-Seite N): N Wörter`, `Ausgelassen als Fußnoten: N Wörter auf N Seiten`, `vor der ersten Seitenmarke` | `Left out before "…" (PDF page N): N words, the title of the cover page stays`, `Left out from "…" (PDF page N) on: N words`, `Left out as footnotes: N words on N pages`, `before the first page marker` |

### `tests/sample_pdf.py`

| Stimmwerk | voicemill |
|---|---|
| `BREITE`, `HOEHE`, `LINKS`, `RECHTS`, `SATZSPIEGEL` | `WIDTH`, `HEIGHT`, `LEFT`, `RIGHT`, `TEXT_AREA` |
| `CSS` (class `.titel`) | `CSS` (class `.title`) |
| `DECKBLATT`, `INHALT`, `SEITE_3`, `SEITE_4` | `COVER`, `CONTENTS`, `PAGE_3`, `PAGE_4` |
| `_kopfzeile()`, `_fussnote()`, `erzeuge()` | `_header()`, `_footnote()`, `generate()` |
| locals `pdf`, `nummer`, `html`, `seite` | `pdf`, `number`, `html`, `page` |
| since v0.56.0: `erzeuge_seiten(ziel, seiten)`, `gitter(seite, spalten, zeilen, verbunden)`, `scan(seite, html)`; locals `inhalt`, `teil`, `innen`, `vorlage`, `blatt` | `generate_pages(target, pages)`, `grid(page, columns, rows, merged)`, `scan(page, html)`; `content`, `part`, `inner`, `template`, `sheet` |

### `tests/test_readaloud.py`

| Stimmwerk | voicemill |
|---|---|
| `REPO`, `ERWARTET`, `NEU` | `REPO`, `EXPECTED`, `UPDATE` |
| `_werkzeug()` | `_tool()` |
| class `Hoerfassung` | `ReadAloud` |
| `hoerfassung_pfad`, `_vergleiche()` | `readaloud_path`, `_compare()` |
| `test_hoerfassung`, `test_pruefen` | `test_readaloud`, `test_check` |
| since v0.56.0: `_absatz(marke)`; class `NichtsGehtVerloren` with `_lauf()`, `_enthaelt()`, `_seiten_mit_rand(anzahl, rand, tiefe)`, `_mit_strich(zeichnen)` | `_paragraph(marker)`; `NothingGetsLost` with `_run()`, `_contains()`, `_pages_with_margin(count, margin, depth)`, `_with_rule(draw)` |
| `test_glossar_im_inhaltsverzeichnis`, `test_satz_mit_glossar_am_anfang`, `test_verzeichnis_vor_dem_text_ohne_kapitelnummern`, `test_fussnote_ist_kein_erstes_kapitel`, `test_satz_mit_eins_am_anfang`, `test_beginn_beim_ersten_kapitel_bleibt_und_wird_gemeldet`, `test_text_neben_einer_tabelle`, `test_hinweiskasten_aus_einer_zeile`, `test_zahlen_aus_einem_diagramm_entfallen` | `test_glossary_in_the_table_of_contents`, `test_sentence_with_glossary_at_the_start`, `test_directory_before_the_text_without_chapter_numbers`, `test_footnote_is_no_first_chapter`, `test_sentence_with_one_at_the_start`, `test_start_at_the_first_chapter_stays_and_is_reported`, `test_text_beside_a_table`, `test_notice_box_from_one_row`, `test_numbers_from_a_chart_fall_away` |
| `test_ueberschrift_vor_einem_satz_ueber_eine_abbildung`, `test_letzte_zeile_vor_fussnoten`, `test_letzte_zeile_vor_zahlen_einer_tabelle`, `test_fussnoten_unter_gezeichnetem_strich_entfallen`, `test_andere_striche_beenden_die_seite_nicht`, `test_wert_einer_seitenzahl`, `test_seitenzahl_unten_entfaellt_mit_ihrer_fusszeile`, `test_gescheiterte_texterkennung_wird_gemeldet` | `test_heading_before_a_sentence_about_a_figure`, `test_last_line_before_footnotes`, `test_last_line_before_numbers_of_a_table`, `test_footnotes_below_a_drawn_rule_fall_away`, `test_other_strokes_do_not_end_the_page`, `test_value_of_a_page_number`, `test_page_number_at_the_bottom_falls_away_with_its_footer`, `test_failed_text_recognition_is_reported` |
| class `GanzOderGarNicht` (`_lauf(hoechstens)`, inner `grenze()`): `test_abbruch_beim_schreiben`, `test_ausgabe_nach_stdout` | `WholeOrNotAtAll` (`_run(at_most)`, `limit()`): `test_abort_while_writing`, `test_output_to_stdout` |
| class `MarkierterText` (since v0.66.0): `PDF`, `LANG`, `FAELLE`, `self.aufbereiten`, `test_faelle`, `test_grenzen_der_zeilenlaenge`, `test_gedicht_und_schmale_spalte_verlieren_kein_wort`, `test_ergibt_die_stuecke_die_der_dienst_spricht` | `SelectedText`: `PDF`, `LONG`, `CASES`, `self.prepare`, `test_cases`, `test_limits_of_the_line_length`, `test_poem_and_narrow_column_lose_no_word`, `test_gives_the_chunks_the_service_speaks` |

### `tests/test_narrate.py` (`tests/test_vorlesen.py`, since v0.56.0)

| Stimmwerk | voicemill |
|---|---|
| `SKRIPT`, `PYTHON`, `FFMPEG`; variables of the fakes `AUFRUFE`, `BEREIT`, `MODUS` (values `bricht-ab`, `haengt`), `vor` | `SCRIPT`, `PYTHON`, `FFMPEG`; `CALLS`, `READY`, `MODE` (`aborts`, `hangs`), `before` |
| class `Vorlesen`: `texte`, `skript`, `aufrufe`, `bereit`, `_text()`, `_lauf()`, `_mp3s()` | `Narrate`: `texts`, `script`, `calls`, `ready`, `_text()`, `_run()`, `_mp3s()` |
| `test_neue_mp3_ersetzt_die_alte`, `test_alte_mp3_bleibt_wenn_ffmpeg_abbricht`, `test_alte_mp3_bleibt_wenn_der_lauf_beendet_wird`, `test_zwei_eingaben_fuer_dieselbe_mp3`, `test_gleicher_name_bis_auf_grossbuchstaben`, `test_erlaubte_eingaben` | `test_new_mp3_replaces_the_old_one`, `test_old_mp3_stays_when_ffmpeg_aborts`, `test_old_mp3_stays_when_the_run_is_ended`, `test_two_inputs_for_the_same_mp3`, `test_same_name_except_for_upper_case`, `test_allowed_inputs` |
| since v0.60.0: `test_pruefungen_erreichen_qwen`; sample `/ein/programm` | `test_checks_reach_qwen`; `/a/program` |

### `tests/test_speech_service.py`

| Stimmwerk | voicemill |
|---|---|
| `REPO`, `MLX_AUDIO` | unchanged |
| `ABHAENGIG` | `DEPENDENCIES` |
| `_sockets_erlaubt()` | `_sockets_allowed()` |
| class `Stuecke` | `Chunks` |
| `test_kurze_saetze_werden_zusammengefasst` | `test_short_sentences_are_merged` |
| `test_lange_saetze_bleiben_getrennt` | `test_long_sentences_stay_separate` |
| `test_kurzer_schlusssatz_haengt_am_vorigen` | `test_short_final_sentence_joins_the_previous` |
| `test_absaetze_markieren_ihr_ende` | `test_paragraphs_mark_their_end` |
| `test_ordnungszahl_teilt_den_satz_nicht` | `test_abbreviation_does_not_split_the_sentence` (rewritten, see below) |
| `test_nur_leerraum_ergibt_nichts` | `test_only_whitespace_yields_nothing` |
| `test_ueberlange_saetze_werden_geteilt` | `test_overlong_sentences_are_split` |
| class `Nachbearbeitung` | `Postprocessing` |
| `test_neutral_ohne_filter` | `test_neutral_without_filter` |
| `test_filterkette` | `test_filter_chain` |
| `test_lauter_hebt_an_und_begrenzt_spitzen` | `test_louder_raises_and_limits_peaks` |
| `test_ohne_anhebung_unveraendert` | `test_without_gain_unchanged` |
| `test_leise_stelle_bekommt_die_volle_anhebung` | `test_quiet_spot_gets_the_full_gain` |
| `test_tempo_ohne_ffmpeg_ueber_wsola_und_meldet_es` (`…_bleibt_und_meldet_es` up to v0.21.0) | `test_tempo_without_ffmpeg_via_wsola_and_reports_it` |
| `test_wsola_haelt_tonhoehe_und_pegel`; locals `ton`, `schnell`, `spektrum`, `frequenz`, `mitte` | `test_wsola_keeps_pitch_and_level`; `sound`, `fast`, `spectrum`, `frequency`, `middle` |
| `_mp3()`, `MP3` | unchanged |
| class `StoppJeQuelle` | `StopPerSource` |
| `test_stopp_mit_quelle_trifft_nur_diese` | `test_stop_with_source_hits_only_that_source` |
| `test_stopp_mit_quelle_bricht_laufenden_auftrag_ab` | `test_stop_with_source_aborts_the_running_job` |
| `test_stopp_zwischen_entnahme_und_uebernahme_greift` | `test_stop_between_dequeue_and_take_applies` |
| `test_auftrag_nach_dem_stopp_laeuft` | `test_job_after_the_stop_runs` |
| `test_ansage_nur_beim_wechsel_der_quelle` | `test_announcement_only_when_the_source_changes` |
| `test_sonst_aktuell_trifft_die_laufende_fremde_ausgabe` | `test_else_current_hits_the_running_foreign_output` |
| `test_sonst_aktuell_nur_ohne_eigene_ausgabe` | `test_else_current_only_without_own_output` |
| `test_sonst_aktuell_trifft_keinen_gelieferten_auftrag` | `test_else_current_hits_no_delivered_job` |
| `test_ohne_sonst_aktuell_bleibt_die_fremde_ausgabe` | `test_without_else_current_the_foreign_output_stays` |
| `test_stopp_antwortet_mit_dem_treffer` | `test_stop_replies_with_the_hit` |
| `test_stopp_ohne_quelle_trifft_alle` | `test_stop_without_source_hits_all` |
| class `PlayerNurUnterSperre`, inner `OhneGeraet` | `PlayerOnlyUnderLock`, `NoDevice` |
| `test_kurzer_auftrag_startet_den_stream_unter_der_sperre` | `test_short_job_starts_the_stream_under_the_lock` |
| class `LetzteAusgabe` | `LastOutput` |
| `test_schreibt_ersetzend_und_nichts_ohne_ton` | `test_writes_by_replacing_and_nothing_without_sound` |
| `test_ohne_schreibrecht_nur_eine_warnung` | `test_without_write_access_only_a_warning` |
| class `Leerlaufzeit` | `IdleTime` |
| `test_ohne_einstellung_die_vorgabe` | `test_without_setting_the_default` |
| `test_aus_der_datei_und_die_umgebung_davor` | `test_from_the_file_and_the_environment_first` |
| `test_unbrauchbar_gilt_nicht` | `test_unusable_does_not_count` |
| `test_leer_zaehlt_wie_nicht_gesetzt` | `test_empty_counts_as_unset` |
| `test_keine_datei_an_der_stelle` | `test_not_a_file_at_the_path` |
| `test_dieselbe_zeile_ergibt_denselben_wert_wie_im_hook_skript` | `test_same_line_gives_the_same_value_as_in_the_hook_script` |
| class `Stummschalter` | `MuteSwitch` |
| `test_stumm_spielt_nichts_ab` | `test_mute_plays_nothing` |
| `test_geliefert_wird_trotzdem` | `test_delivery_continues` |
| class `SperreDesPlayers` | `PlayerLock` |
| `test_haelt_die_sperre_waehrend_der_wiedergabe` | `test_holds_the_lock_during_playback` |
| `test_wartet_bis_der_andere_player_fertig_ist` | `test_waits_until_the_other_player_is_done` |
| `test_stopp_beendet_das_warten` | `test_stop_ends_the_wait` |
| `test_haengender_halter_wird_beendet` | `test_hung_holder_is_ended` |
| `test_der_dienst_als_halter_wird_nie_beendet` | `test_the_service_as_holder_is_never_ended` |
| `test_geliefert_wird_ohne_sperre` | `test_delivery_runs_without_the_lock` |
| `test_ohne_sperrdatei_wie_bisher` | `test_without_lock_file_as_before` |
| class `SprecherUebersteht` | `SpeakerSurvives` |
| `test_fehler_im_auftrag_beendet_den_sprecher_nicht` | `test_error_in_a_job_does_not_end_the_speaker` |
| class `Datei` | `File` |
| `test_mp3_im_festen_ordner` | `test_mp3_in_the_fixed_dir` |
| `test_ohne_mp3_wav` (`test_ohne_ffmpeg_wav` up to v0.19.1) | `test_without_mp3_wav` |
| `test_datei_schliesst_liefern_und_warten_aus` | `test_file_excludes_deliver_and_wait` |
| `test_alte_dateien_verschwinden` | `test_old_files_disappear` |
| class `Liefern` | `Deliver` |
| `test_ton_kommt_als_pcm_beim_aufrufer_an` | `test_sound_reaches_the_caller_as_pcm` |
| `test_geschlossener_aufrufer_bricht_den_auftrag_ab` | `test_closed_caller_aborts_the_job` |
| `test_stopp_loest_ein_haengendes_senden` | `test_stop_releases_a_hung_send` |
| helper `_atemzuege()`; `test_ergebnis_zaehlt_die_atemzuege`, `test_ohne_absenkung_sind_die_atemzuege_null`, `test_gescheiterte_absenkung_setzt_die_atemzuege_auf_null`, local `kaputt()` (since v0.27.0) | `_breaths()`; `test_result_counts_the_breaths`, `test_without_attenuation_the_breaths_are_null`, `test_failed_attenuation_sets_the_breaths_to_null`, `broken()` |
| `test_pcm_begrenzt_auf_16_bit` | `test_pcm_clipped_to_16_bit` |
| class `Protokoll` | `Protocol` |
| `test_liefern_schickt_kopfzeile_und_ton` | `test_deliver_sends_header_and_sound` |
| `test_liefern_endet_still_wenn_der_player_schliesst` | `test_deliver_ends_quietly_when_the_player_closes` |
| `test_status` | `test_status` |
| `test_auftrag_wird_angenommen_und_stopp_leert` | `test_job_is_accepted_and_stop_empties` |
| `test_fehlerhafte_auftraege` | `test_invalid_jobs` |
| `test_nur_auftraege_halten_den_dienst_wach` | `test_only_jobs_keep_the_service_awake` |
| `test_zweiter_dienst_endet_sofort` | `test_second_service_ends_at_once` |
| `test_zustandsdatei_fuer_die_app`; locals `datei`, `inhalt` | `test_state_file_for_the_app`; `file`, `content` |
| `test_beenden_raeumt_den_socket_weg` | `test_quit_removes_the_socket` |
| class `Bundle` | `Bundle` |
| `test_anheben_haelt_nan_und_inf_aus_dem_rest` | `test_amplify_keeps_nan_and_inf_out_of_the_rest` |
| `test_anheben_mit_einer_probe` | `test_amplify_with_one_sample` |
| `test_status_nennt_version_kern_und_atem` | `test_status_names_version_core_and_breath` |
| `test_ohne_atem_py_spricht_der_dienst_mit_atem` | `test_without_breath_py_the_service_speaks_with_breath` |
| helper `_atem_attrappe()`, `test_ohne_gewichte_spricht_der_dienst_mit_atem`, `test_atem_an_erst_nach_den_gewichten`; locals `attrappe`, `laden()`, `geladen` (since v0.27.0) | `_breath_fake()`, `test_without_weights_the_service_speaks_with_breath`, `test_breath_on_only_after_the_weights`; `fake`, `load()`, `loaded` |
| `test_ohne_modell_bleibt_der_atem_ungeprueft` (temp prefix `ohnemodell`) | `test_without_model_the_breath_stays_unchecked` (`withoutmodel`) |
| `test_im_klon_kein_neustart_wegen_des_kerns` | `test_in_the_clone_no_restart_because_of_the_core` |
| `test_im_bundle_neustart_erst_nach_ruhe` | `test_in_the_bundle_restart_only_after_rest` |
| class `FremderVerlauf` (since v0.30.0): `_eintraege()`, `test_auftrag_eines_anderen_geraets`, `test_nur_ueber_ssh_mit_quelle_und_nicht_vom_eigenen_hook`, `test_fehlendes_hook_skript_kostet_nur_den_eintrag`, `test_liefern_schreibt_vor_dem_ton`; `self.ordner`, `self.module`, temp prefix `fremd`, locals `umgebung`, `eintrag`, `empfangen` | `ForeignHistory`: `_entries()`, `test_job_of_another_device`, `test_only_over_ssh_with_source_and_not_from_own_hook`, `test_missing_hook_script_costs_only_the_entry`, `test_deliver_writes_before_the_audio`; `self.dir`, `self.modules`, `foreign`, `environment`, `entry`, `receive` |
| in `FremderVerlauf` (since v0.31.0): `test_wiederholung_aus_dem_verlauf_kein_neuer_eintrag`; local `hook` | `test_replay_from_the_history_no_new_entry`; `hook` |
| in `Stummschalter` (since v0.34.0): `test_frist_in_der_zweiten_zeile`; locals `inhalt`, `stumm`, value `bald` | `test_deadline_in_the_second_line`; `content`, `muted`, `soon` |
| class `PufferPlayer` (since v0.33.0): `startet_sofort`, `anspielen()`, `zu_ende()`; helper `_warten_bis(bedingung, frist)`, local `ende` | `BufferPlayer`: `starts_at_once`, `play_some()`, `finish()`; `_wait_until(condition, deadline)`, `end` |
| class `Vorrang` (since v0.33.0): `S1`, `S2`, `S3`, `_auftrag(quelle, text, **weitere)`, `_reihe()`, `_ausgeben(auftrag, player, beim_rechnen)`, `_ohne_anhalten()`; `self.dienst`, `self.ordner`, temp prefix `vorrang`, file `unbenutzt.sock` | `Priority`: `S1`, `S2`, `S3` (English sentences), `_job(source, text, **extra)`, `_order()`, `_output(job, player, while_computing)`, `_without_pause()`; `self.service`, `self.dir`, `priority`, `unused.sock` |
| `test_vorrang_zieht_die_wartenden_seiner_quelle_mit`, `test_fortsetzung_vor_neueren_auftraegen_ihrer_quelle`, `test_vorrang_ohne_quelle_zieht_nichts_mit`, `test_stopp_je_quelle_trifft_eine_wartende_fortsetzung`, `test_verworfene_fortsetzung_meldet_abgebrochen_im_gemeinsamen_ergebnis`, `test_protokoll_nimmt_vorrang_nur_als_wahrheitswert`, `test_ansage_vor_dem_ersten_satz_der_fortsetzung` | `test_priority_takes_the_queued_ones_of_its_source_along`, `test_continuation_before_newer_jobs_of_its_source`, `test_priority_without_source_takes_nothing_along`, `test_stop_per_source_hits_a_queued_continuation`, `test_dropped_continuation_reports_aborted_in_the_shared_result`, `test_protocol_takes_priority_only_as_a_boolean`, `test_announcement_before_the_first_sentence_of_the_continuation` |
| `test_im_ablaufen_geht_der_nicht_begonnene_rest_zurueck`, `test_vor_dem_naechsten_satz_auf_langsamem_geraet`, `test_fortsetzung_spielt_den_zurueckgenommenen_ton_ohne_neu_zu_rechnen`, `test_kein_anhalten_fuer_vorrang_derselben_quelle`, `test_kein_anhalten_fuer_einen_gestoppten_vorrang`, `test_kein_anhalten_einer_laufenden_ansage`, `test_sprecher_setzt_fertig_erst_nach_der_fortsetzung` | `test_while_draining_the_unstarted_rest_goes_back`, `test_before_the_next_sentence_on_a_slow_device`, `test_continuation_plays_the_audio_taken_back_without_computing_anew`, `test_no_pause_for_priority_of_the_same_source`, `test_no_pause_for_a_stopped_priority`, `test_no_pause_of_a_running_announcement`, `test_speaker_sets_done_only_after_the_continuation` |
| locals of the priority tests: `aufrufe`, `rechnen()`, `faden`, `ton`, `gerechnet`, `modul(name, **inhalt)`, `stille`, `attrappen` (module `atem`), `gesprochen`, `sprechen()` | `calls`, `compute()`, `worker`, `sound`, `computed`, `module(name, **content)`, `silence`, `fakes` (module `breath`), `spoken`, `speak()` |
| class `VorrangMitEchtemPlayer` (since v0.33.0): `_fall(gespielt)`, inner `OhneGeraet`, `test_angespielter_satz_bleibt_ein_unberuehrter_geht_zurueck`; locals `saetze`, `eingereiht`, `satz`, `ende`, `ton`; sentences `eins`, `zwei`, `drei`; subtests `angespielt`, `ganz gespielt, der nächste unberührt` | `PriorityWithRealPlayer`: `_case(played)`, `NoDevice`, `test_started_sentence_stays_an_untouched_one_goes_back`; `sentences`, `enqueued`, `sentence`, `end`, `sound`; `one`, `two`, `three`; `started`, `played entirely, the next one untouched` |
| class `Lautstaerke` (since v0.36.0): `_player()` (inner `Ende`, `Basis`, attribute `letzter`), `test_lesen_wie_das_hook_skript`, `test_kurve`, `test_callback_macht_leiser_und_blendet_ueber`, `test_vor_jedem_auftrag_gelesen`; temp prefix `lautstaerke`; content `laut` | `Volume`: `_player()` (`End`, `Base`, `last`), `test_read_like_the_hook_script`, `test_curve`, `test_callback_makes_quieter_and_crossfades`, `test_read_before_every_job`; `volume`; `loud` |
| `PufferPlayer.blende`; in `Vorrang.test_sprecher_setzt_fertig_erst_nach_der_fortsetzung` inner class `Player` | `BufferPlayer.fade`; `Player` |
| class `Abfrage` (since v0.37.0): `anzeigename`, `geraet`, `liste`, `einmal`, `geraet_fragen`, `prozess_fragen`, `ignoriert`, `geraet_laeuft()`, `prozesse(ignorieren, ohne_pid)` | `Query`: `display_name`, `device`, `entries`, `once`, `device_asks`, `process_asks`, `ignored`, `device_running()`, `processes(ignore, except_pid)` |
| class `MikrofonPause`: `self.memos`, `self.schalter`, `self.faeden`, temp prefix `mikrofon`; helpers `_aufraeumen()`, `_wache()`, `_belegen()`, `_freigeben()`, `_auftrag()`, `_reihe()`, `_ausgeben(auftrag, player, beim_rechnen)`, `_belegt_fuer_andere()`, `_halter(inhalt)` (prints `bereit`, local `eigen`), `_pause_beim_rechnen(n_pause)`, `_pause_im_ablaufen(a)`, `_in_der_pause()` | `MicrophonePause`: `self.memos`, `self.switch`, `self.workers`, `microphone`; `_clean_up()`, `_watch()`, `_occupy()`, `_free()`, `_job()`, `_order()`, `_output(job, player, while_computing)`, `_busy_for_others()`, `_holder(content)` (`ready`, `own`), `_pause_while_computing(n_pause)`, `_pause_while_draining(a)`, `_in_the_pause()` |
| tests of `MikrofonPause`: `test_schalter_aus_fragt_nie`, `test_ohne_geraet_keine_prozessabfrage`, `test_kurzer_treffer_haelt_nicht_an`, `test_pause_beginnt_und_endet`, `test_dieselben_namen_wie_das_hook_skript`, `test_ignorieren_aus_der_einstellungsdatei`, `test_unbekannt_gilt_als_frei`, `test_schalter_aus_in_der_pause`, `test_fehler_in_der_abfrage_beendet_die_pause`, `test_tote_wache`, `test_belegt_vor_dem_auftrag_klingt_nichts`, `test_frei_vor_dem_auftrag`, `test_treffer_vor_dem_auftrag_beendet_keinen_fremden_player`, `test_ohne_mikrofon_py_spielt_der_dienst`, `test_belegt_waehrend_gerechnet_wird`, `test_alles_gerechnet_pause_im_ablaufen`, `test_rueckfrage_pausiert_und_behaelt_vorrang`, `test_vorrang_vor_der_pause_kein_satz_doppelt`, `test_fortsetzung_traegt_das_projekt`, `test_stoppwort_einer_anderen_sitzung_trifft_die_angehaltene_antwort`, `test_stopp_der_eigenen_quelle_in_der_pause`, `test_stopp_ohne_quelle_meldet_abgebrochen`, `test_verfallen_nach_wartezeit_rueckfrage_bleibt_laenger`, `test_zustandsdatei_traegt_belegt_nur_in_der_pause`, `test_sperre_bleibt_vom_auftrag_zur_pause`, `test_fremder_player_bekommt_sigterm`, `test_kein_signal_an_null_eigene_pid_und_dienst`, `test_blende_im_callback` | `test_switch_off_never_asks`, `test_without_device_no_process_query`, `test_short_hit_does_not_pause`, `test_pause_begins_and_ends`, `test_same_names_as_the_hook_script`, `test_ignore_from_the_settings_file`, `test_unknown_counts_as_free`, `test_switch_off_in_the_pause`, `test_error_in_the_query_ends_the_pause`, `test_dead_watch`, `test_busy_before_the_job_nothing_sounds`, `test_free_before_the_job`, `test_hit_before_the_job_ends_no_foreign_player`, `test_without_microphone_py_the_service_plays`, `test_busy_while_computing`, `test_all_computed_pause_while_draining`, `test_question_pauses_and_keeps_priority`, `test_priority_before_the_pause_no_sentence_twice`, `test_continuation_carries_the_project`, `test_stop_word_of_another_session_hits_the_paused_answer`, `test_stop_of_the_own_source_in_the_pause`, `test_stop_without_source_reports_aborted`, `test_expire_after_waiting_question_stays_longer`, `test_state_file_carries_busy_only_in_the_pause`, `test_lock_stays_from_the_job_to_the_pause`, `test_foreign_player_gets_sigterm`, `test_no_signal_to_zero_own_pid_and_service`, `test_fade_in_the_callback` |
| locals of `MikrofonPause`: `werte`, `umgebung`, `faden`, `halter`, `argumente`, `beim_rechnen()`, `antwort`, `frage_alt`, `frage_neu`, `frisch`, `alt`, `lesen()`, `sperre`, `protokoll` | `values`, `environment`, `worker`, `holder`, `arguments`, `while_computing()`, `reply`, `question_old`, `question_new`, `fresh`, `old`, `read()`, `lock`, `log` |
| in `VorrangMitEchtemPlayer` (since v0.37.0): `_pause(gespielt)`; subtests `Pause: der angespielte Satz kommt mit zurück`, `Pause: ein ganz gespielter nicht` | `_pause(played)`; `Pause: the started sentence comes back along`, `Pause: one played entirely does not` |
| class `ProjektStumm(FremderVerlauf)` (since v0.38.0): `self.datei`, `_main(*argv, projekt)`; `test_schluessel_wie_im_hook_skript`, `test_stummes_projekt_ueber_ssh`, `test_ohne_merkmal_oder_anderes_projekt_normal`, `test_in_der_warteschlange_verworfen`, `test_abgelaufene_frist_klingt`, `test_status_nennt_das_sprechende_projekt`, `test_dienst_verwirft_wartenden_auftrag`, `test_dienst_startet_ohne_merkmal`, `test_optionen_fuer_das_hook_skript`; locals `start`, `empfangen`, `verworfen()`, `mit_ton()`, `empfang`, `erwartet`, `still`, `ohne`, `liste`; project `notizen`, value `bald` | `ProjectMuted(ForeignHistory)`: `self.file`, `_main(*argv, project)`; `test_key_as_in_the_hook_script`, `test_muted_project_over_ssh`, `test_without_mark_or_other_project_normal`, `test_dropped_in_the_queue`, `test_expired_deadline_sounds`, `test_status_names_the_speaking_project`, `test_service_drops_queued_job`, `test_service_starts_without_mark`, `test_options_for_the_hook_script`; `start`, `receive`, `dropped()`, `with_sound()`, `receiving`, `expected`, `silent`, `without`, `entries`; `notes`, `soon` |
| chain (since v0.43.0): `_Ende`, `_zeit_info(dac, jetzt)`, class `KetteImDienst` with `_basis(zeit_info, start_fehler)` (inner class `Basis`: `puffer`, `letzter`), `_auftrag(**weitere)`, `_zeilen(protokoll, art)`, `_sprechen(auftrag, zeit_info)` | `_End`, `_time_info(dac, now)`, `ChainInTheService` with `_base(time_info, start_error)` (`Base`: `buffer`, `last`), `_job(**extra)`, `_lines(log, kind)`, `_speak(job, time_info)` |
| `KetteImDienst`: `test_callback_merkt_den_ersten_block_und_wirft_nie`, `test_start_stream_merkt_den_ersten_start_und_den_grund`, `test_fehler_der_messung_verhindern_den_start_nicht`, `test_fehler_beim_start_kommt_beim_aufrufer_an`, `test_endzeile_mit_zeiten_bis_zum_ton`, `test_ton_am_dac_wenn_die_uhr_passt`, `test_stille_leer_wenn_nichts_hoerbar_ist`, `test_eingang_mit_kennung_und_ohne`, `test_fortsetzung_erbt_nr_und_kennung`, `test_eine_endzeile_je_auftrag`, `test_client_reicht_die_kennung_weiter`, `test_dienst_erbt_die_kennung_nicht` | `test_callback_notes_the_first_block_and_never_raises`, `test_start_stream_notes_the_first_start_and_the_reason`, `test_errors_of_the_measurement_do_not_prevent_the_start`, `test_error_at_the_start_reaches_the_caller`, `test_end_line_with_times_up_to_the_sound`, `test_sound_at_the_dac_when_the_clock_fits`, `test_silence_empty_when_nothing_is_audible`, `test_received_with_id_and_without`, `test_continuation_inherits_nr_and_id`, `test_one_end_line_per_job`, `test_client_passes_the_id_on`, `test_service_does_not_inherit_the_id` |
| locals of the chain tests: `ton`, `zeilen`, `block`, `dac`, `jetzt`, `mono`, `Kaputt`, `info`, `zeile`, `reihe`, `anfrage`, `mit`, `ohne`, `zahl`, `fortsetzung`, `gesendet`, `starten()`, `senden()`, `umgebung`, `enden` (in `MikrofonPause`); samples `kaputt`, `kein Ausgabegerät`, `Hallo Welt.`, `Noch ein Satz.`, temp prefix `kette` | `sound`, `lines`, `block`, `dac`, `now`, `mono`, `Broken`, `info`, `line`, `order`, `request`, `with_id`, `without`, `number`, `continuation`, `sent`, `start()`, `send()`, `environment`, `ends`; `broken`, `no output device`, `Hello world.`, `One more sentence.`, `chain` |
| class `Ausgabe` (since v0.47.0): `self.ordner`, `self.geraet` (keys `kaputt`, `heilt`, `geoeffnet`, `neustarts`), `self.haengt`, `self.basis`, `self.sd`, `self.dienst`, inner `Basis`, `initialize()`, `modul()`, `attrappen`, `umgebung`; helpers `_sprecher_starten()` (inner `sprechen()`), `_auftrag(text, geliefert)`, `_status()`, `_datei(gestoert)` (inner `passt()`); temp prefix `ausgabe`; device name `Attrappe` | `Output`: `self.dir`, `self.device` (`broken`, `heals`, `opened`, `restarts`), `self.hangs`, `self.base`, `self.sd`, `self.service`, `Base`, `initialize()`, `module()`, `fakes`, `environment`; `_speaker_start()` (`speak()`), `_job(text, delivered)`, `_status()`, `_file(failing)` (`fits()`); `output`; `Fake` |
| `Ausgabe`: `test_tote_kennung_heilt_der_neustart`, `test_gestoert_nach_zwei_auftraegen_bis_ein_stream_aufgeht`, `test_gelieferte_auftraege_zaehlen_nicht`, `test_ein_neustart_je_auftrag`, `test_haengt_der_neustart_bleibt_portaudio_unberuehrt`, `test_ohne_schalter_kein_neustart`; locals `erster`, `neustarts`, `fehler`; samples `Ein Satz.`, `sitzung-a`, `Aufrufer nimmt keinen Ton mehr an` | `test_dead_id_is_healed_by_the_restart`, `test_failing_after_two_jobs_until_a_stream_opens`, `test_delivered_jobs_do_not_count`, `test_one_restart_per_job`, `test_if_the_restart_hangs_portaudio_stays_untouched`, `test_without_switch_no_restart`; `first`, `restarts`, `error`; `One sentence.`, `session-a`, `caller takes no more audio` |
| class `ProtokollKuerzen` (since v0.47.0): `self.log`, `_generationen()`, `test_generationen_ruecken_auf`, `test_klein_oder_gesperrt_bleibt`, `test_dienst_starten_kuerzt_vorher`; locals `sperre`, `kuerzen`; samples `jetzt`, `eins`, `zwei`, `drei`, `kurz`, `lang`, `alt`, `neu`, `fehlt.log`; temp prefix `kuerzen` | `LogRotate`: `self.log`, `_generations()`, `test_generations_move_up`, `test_small_or_locked_stays`, `test_service_start_rotates_first`; `lock`, `rotate`; `now`, `one`, `two`, `three`, `short`, `long`, `old`, `new`, `missing.log`; `rotate` |
| class `ProtokollAbgekoppelt` (since v0.47.0): `SKRIPT` (variables `alt`, `leer`; arguments `ja`, `nein`; lines `Zeile im Fenster`, `Zeile danach`), `_lauf(abkoppeln)`, `test_zeile_im_fenster_kommt_an`; locals `fehler`, `ohne` | `LogDetached`: `SCRIPT` (`old`, `empty`; `yes`, `no`; `Line in the window`, `Line after`), `_run(detach)`, `test_line_in_the_window_arrives`; `errors`, `without` |
| class `Abloesen` (since v0.46.0): `T`, `self.np`, `_auftrag(quelle, zeit, vorrang, **weitere)`, `_reihe()`, `_endzeilen(protokoll)`; temp prefix `abloesen` | `Supersede`: `T`, `self.np`, `_job(source, moment, priority, **extra)`, `_order()`, `_end_lines(log)`; `supersede` |
| `Abloesen`: `test_trifft_wartende_abgeholte_und_laufende_mit_vorrang_derselben_quelle`, `test_kein_flush_ohne_eigenen_laufenden_auftrag`, `test_juengere_und_gelieferte_bleiben`, `test_aelterer_der_spaeter_eintrifft_endet_bei_der_uebernahme`, `test_luecke_zwischen_abholen_und_in_arbeit`, `test_fortsetzung_teilt_den_abbruch`, `test_zeit_ms`, `test_protokoll_und_eingang`, `test_im_ablaufen_eines_vorrangs`, `test_fertig_gespielt_bleibt_fertig` | `test_hits_queued_fetched_and_running_priority_jobs_of_the_same_source`, `test_no_flush_without_own_running_job`, `test_younger_and_delivered_stay`, `test_older_one_arriving_later_ends_at_the_take`, `test_gap_between_fetching_and_in_progress`, `test_continuation_shares_the_abort`, `test_created_ms`, `test_protocol_and_received`, `test_while_a_priority_job_drains`, `test_played_to_the_end_stays_done` |
| locals of `Abloesen`: `frage`, `antwort`, `fremd`, `abgeholt`, `laufend`, `juenger`, `geliefert`, `aelter`, `gewoehnlich`, `rest`, `zeile`, `wert`, `eingang`, `andere`, `faden`; samples `Claude fragt, welche Farbe es sein soll.`, `Erstens Rot.`, `Satz.`, `Hallo.`, `Fertig.`; comment `(entschieden v0.7.0)` | `question`, `answer`, `foreign`, `fetched`, `running`, `younger`, `delivered`, `older`, `ordinary`, `rest`, `line`, `value`, `received`, `other`, `worker`; `Claude asks which color it should be.`, `First, red.`, `Sentence.`, `Hello.`, `Done.`; `(decided in Stimmwerk v0.7.0)` |
| in `KetteImDienst` (since v0.45.0): `_gekuerzt(auftrag, vorher_s)`, `test_stille_nur_im_ersten_stueck_gekuerzt`, `test_kurze_stille_bleibt`, `test_vorrat_bleibt_ungekuerzt`, `test_aufnahme_fuer_den_vorrat_ungekuerzt`; locals `eingereiht`, `original`, `ton`, `behalten`, `vorab`, `ablegen`, `roh`, `satz`; samples `Der erste Satz ist lang genug für ein eigenes Stück.`, `Der zweite Satz ist ebenfalls lang genug für ein Stück.`, `Claude wartet auf deine Freigabe für einen Befehl.`, `Danach folgt eine Beschreibung, die gerechnet wird.`, `kennung` | `_trimmed(job, before_s)`, `test_silence_trimmed_only_in_the_first_chunk`, `test_short_silence_stays`, `test_stock_stays_untrimmed`, `test_recording_for_the_stock_untrimmed`; `enqueued`, `original`, `sound`, `kept`, `precomputed`, `store`, `raw`, `sentence`; `The first sentence is long enough to form a chunk of its own.`, `The second sentence is also long enough for a chunk of its own.` (the sentences of `Chunks`), `Claude is waiting for your approval for a command.`, `After that follows a description that is computed.`, `key` |
| class `Streamen` (since v0.45.0): `BLOCK`, `self.zeit_info`, `_ton(still, laut, wert)`, `_bloecke(ton)`, `_gen(ton)`, `_auftrag(text, **weitere)`, `_sprechen(auftrag, quelle, chunk)`, `self.chunk_mock`, `self.protokoll`; temp prefix `strom` | `Streaming`: `BLOCK`, `self.time_info`, `_sound(silent, loud, value)`, `_blocks(sound)`, `_gen(sound)`, `_job(text, **extra)`, `_speak(job, feed, chunk)`, `self.chunk_mock`, `self.log`; `stream` |
| `Streamen`: `test_teile_ergeben_das_stueck_und_sind_eigene_arrays`, `test_letzte_ausgabe_und_audio_wie_eingereiht`, `test_ohne_streaming`, `test_faktor_nach_fertigem_auftrag_und_erster_nach_dem_laden`, `test_kein_block_faellt_auf_das_ganze_stueck_zurueck`, `test_fehler_nach_dem_ersten_block_ohne_zweiten_versuch`, `test_entgleistes_stueck_bricht_ab_und_schliesst_den_generator`, `test_abbruch_zwischen_bloecken_schliesst_den_generator`, `test_lieferweg_sendet_je_teil_mit_vorlauf`, `test_daempfen_bekommt_vorlauf`, `test_mikrofon_pause_mitten_im_stueck`, `test_starten_nach_vorlauf_und_luecke_messen`, `test_strom_moeglich_nach_version` | `test_parts_make_up_the_chunk_and_are_arrays_of_their_own`, `test_last_output_and_audio_as_enqueued`, `test_without_streaming`, `test_factor_after_a_finished_job_and_first_after_loading`, `test_no_block_falls_back_to_the_whole_chunk`, `test_error_after_the_first_block_without_a_second_attempt`, `test_derailed_chunk_aborts_and_closes_the_generator`, `test_abort_between_blocks_closes_the_generator`, `test_delivery_sends_each_part_with_lead_in`, `test_ducking_gets_lead_in`, `test_microphone_pause_in_the_middle_of_a_chunk`, `test_start_after_lead_in_and_measure_the_gap`, `test_stream_possible_by_version` |
| locals of `Streamen`: `erwartet`, `laut`, `gespielt`, `faelle`, `setzen`, `quelle()`, `endlos()`, `geschlossen`, `grenze`, `gesendet`, `still`, `anhalten`, `aufruf`, `absatzende`, `ganz`, `meta`, `stand`, `strom`, `am_stueck`; subtests `Tempo 1,1`, `aus`, `erster nach dem Laden`, `zu langsam`, `fester Satz`; samples `Ein Satz, der lang genug für ein eigenes Stück ist.`, `Kurz, aber lang genug für ein Stück allein.`, `Modell kaputt`, fail text `gestreamt` | `expected`, `loud`, `played`, `cases`, `settings`, `feed()`, `endless()`, `closed`, `limit`, `sent`, `silent`, `pause`, `call`, `paragraph_end`, `whole`, `meta`, `version`, `stream`, `in_one_piece`; `Tempo 1.1`, `off`, `first after loading`, `too slow`, `fixed sentence`; `A sentence that is long enough for a chunk of its own.`, `Short, but long enough for a chunk alone.`, `model broken`, `streamed` |
| class `StromMitEchtemPlayer` (since v0.45.0): `_fall(gespielt)`, inner `OhneGeraet`, `test_vorrang_nimmt_nur_ganze_stuecke_zurueck`, `test_pause_erkennt_ein_stueck_am_ausschnitt`; locals `teile`, `eingereiht`; sentences `eins`, `zwei`, `Frage.` | `StreamWithRealPlayer`: `_case(played)`, `NoDevice`, `test_priority_takes_back_only_whole_chunks`, `test_pause_recognizes_a_chunk_by_its_view`; `parts`, `enqueued`; `one`, `two`, `Question.` |
| class `StromFenster` (since v0.45.0): `_verstaerkung(y, sr)` (locals `atem`, `kanten`), `_blockweise(strom, ton, block)`, `test_atemzug_ueber_eine_blockgrenze_wie_am_stueck`, `test_limiter_wie_am_stueck`, `test_fehler_der_erkennung_laesst_den_atem`; locals `ganz`, `kaputt()` | `StreamWindow`: `_gains(y, sr)` (`breath`, `edges`), `_block_by_block(stream, sound, block)`, `test_breath_across_a_block_boundary_as_in_one_piece`, `test_limiter_as_in_one_piece`, `test_error_of_the_detection_keeps_the_breath`; `whole`, `broken()` |
| class `QwenStrom` (since v0.45.0): `self.q`, `_modell(bloecke, tokens, schluss)`, `test_unter_linux_leert_er_danach_den_speicher`, `test_bloecke_gekappt_eigen_leere_weg`, `test_vorzeitiges_ende_schliesst_den_generator_des_modells`, `test_token_grenze_nur_warnung`; locals `modul`, `modell`, `quelle`, `bloecke`, `strom`; samples `Ein Satz.`, `Satz.` | `QwenStream`: `self.q`, `_model(blocks, tokens, closing)`, `test_on_linux_it_clears_the_memory_afterwards`, `test_blocks_clipped_own_empty_ones_dropped`, `test_early_end_closes_the_generator_of_the_model`, `test_token_limit_only_a_warning`; `module`, `model`, `feed`, `blocks`, `stream`; `One sentence.`, `Sentence.` |
| `Nachbearbeitung` (since v0.51.0): `test_negativ_macht_leiser`, `test_lautheit_nach_ebu_r128`; locals `sinus`, `wert`, `mit_stille`, `brummen` | `test_negative_makes_quieter`, `test_loudness_after_ebu_r128`; `sine`, `value`, `with_silence`, `hum` |
| `Abloesen` (since v0.51.0): `_zwischensatz(quelle, zeit, **weitere)`, `test_zwischensatz_entfaellt_wenn_die_sitzung_weiter_ist`, `test_klingender_zwischensatz_spielt_zu_ende`, `test_juengerer_zwischensatz_ersetzt_nur_zwischensaetze`, `test_zwischensatz_verfaellt`, `test_zwischensatz_im_protokoll`, `test_gelieferter_zwischensatz_wird_nur_angeglichen`, `test_zeitpunkt_aus_der_umgebung_nur_mit_liefern` (inner `anfrage()`) | `_interim(source, moment, **extra)`, `test_interim_dropped_when_the_session_has_moved_on`, `test_sounding_interim_plays_to_the_end`, `test_younger_interim_replaces_only_interim_sentences`, `test_interim_expires`, `test_interim_in_the_protocol`, `test_delivered_interim_is_only_level_matched`, `test_moment_from_the_environment_only_with_deliver` (`request()`) |
| locals of these tests: `wartend`, `rechnet`, `spaet`, `klingt`, `alt`, `alter`, `uebernommen`, `satz`, `liefern`, `spielen` | `waiting`, `computing`, `late`, `sounding`, `old`, `age`, `taken`, `sentence`, `deliver`, `play` |
| class `Solo` (since v0.51.0): `_main(*argv, **umgebung)`, `_auftrag(dienst, **felder)`, `test_konstanten_wie_im_hook_skript`, `test_herkunft_ausserhalb_ueber_ssh`, `test_hook_ohne_solo_bekommt_den_bekannten_code`, `test_im_solo_ohne_projekt_oder_abgelaufen_normal`, `test_in_der_warteschlange_verworfen` (inner `verworfen()`), `test_dienst_verwirft_auch_eine_fortsetzung`, `test_stiller_vorrang_haelt_nichts_an`, `test_status_nennt_die_herkunft`, `test_dienst_startet_ohne_herkunft`, `test_optionen_fuer_das_hook_skript` (inner `aufruf()`) | `Solo`: `_main(*argv, **environment)`, `_job(service, **fields)`, `test_constants_as_in_the_hook_script`, `test_origin_outside_over_ssh`, `test_hook_without_solo_gets_the_known_code`, `test_in_the_solo_without_project_or_expired_normal`, `test_dropped_in_the_queue` (`dropped()`), `test_service_drops_a_continuation_too`, `test_silent_priority_pauses_nothing`, `test_status_names_the_origin`, `test_service_starts_without_origin`, `test_options_for_the_hook_script` (`call()`) |
| `Liefern` (since v0.51.0): `_referenzen(auftrag)` (inner `lesen()`), `HALTUNGEN_TEXT`, `test_referenz_je_stueck`, `test_zwischensatz_bei_der_grundaufnahme`, `test_festes_stueck_bei_der_grundaufnahme`; references `G`, `F`, `E`, `N`, key `kennung` | `_references(job)` (`read()`), `MANNERS_TEXT`, `test_reference_per_chunk`, `test_interim_with_the_base_recording`, `test_fixed_chunk_with_the_base_recording`; `B`, `A`, `N`, `T` (base, asking, narrating, thoughtful), `key` |
| `Streamen` (since v0.51.0): `test_zwischensatz_am_stueck_und_so_laut_wie_die_stimme`, `test_angleichen_ohne_messbaren_pegel`; locals `sinus`, `ziel`, `daneben`, `rest`, `lauter`; voice `gibt-es-nicht` | `test_interim_in_one_piece_and_as_loud_as_the_voice`, `test_level_match_without_a_measurable_level`; `sine`, `target`, `off`, `rest`, `louder`; `nosuchvoice` |
| `echter_player()` (since v0.56.0), used by `PlayerNurUnterSperre`, `VorrangMitEchtemPlayer`, `StromMitEchtemPlayer` | `real_player()` |
| `Abloesen` since v0.54.0: `test_freigabe_eines_subagenten_bleibt_beim_stop_des_hauptfadens`, `test_angehaltene_freigabe_bleibt_gekennzeichnet` | `test_approval_of_a_subagent_stays_at_the_stop_of_the_main_thread`, `test_paused_approval_stays_marked` |
| class `Ergebnis` (since v0.54.0): `ID`, `datei`, helpers `_eintrag(art, *bloecke)`, `_ergebnis(kennung, **weitere)`, `_schreiben(text)`, `_auftrag()`, `_beobachten(auftrag, nur_erfolg)`, `_klingt_weiter(auftrag, faden, lebt)` | `Result`: `ID`, `file`, `_entry(kind, *blocks)`, `_result(ident, **extra)`, `_write(text)`, `_job()`, `_watch(job, success_only)`, `_sounds_on(job, worker, alive)` |
| `Ergebnis`: `test_wartender_auftrag_entfaellt_nur_er_selbst`, `test_klingender_auftrag_verstummt`, `test_abgeholter_auftrag_endet_bei_der_uebernahme`, `test_fortsetzung_nach_der_mikrofonpause_verstummt_mit`, `test_angehaltener_auftrag_gibt_erledigt_weiter`, `test_anderes_ergebnis_und_blosse_nennung_beenden_nichts`, `test_fehler_zaehlt_ausser_mit_nur_erfolg`, `test_nicht_lesbare_datei_beendet_nur_die_beobachtung`, `test_angebrochene_zeile_und_neu_geschriebene_datei`, `test_fenster_am_ende_grosser_dateien`, `test_faden_endet_mit_auftrag_dienst_und_ladefehler`, `test_anfrage_startet_die_beobachtung`, `test_aufruf_schickt_die_felder_nur_zusammen`, `test_ergebnis_von_vor_der_freigabe_zaehlt_nicht` | `test_queued_job_is_dropped_only_itself`, `test_sounding_job_falls_silent`, `test_fetched_job_ends_at_the_take`, `test_continuation_after_the_microphone_pause_falls_silent_too`, `test_paused_job_passes_settled_on`, `test_other_result_and_mere_mention_end_nothing`, `test_error_counts_except_with_success_only`, `test_unreadable_file_ends_only_the_watching`, `test_started_line_and_rewritten_file`, `test_window_at_the_end_of_large_files`, `test_worker_ends_with_job_service_and_load_error`, `test_request_starts_the_watching`, `test_call_sends_the_fields_only_together`, `test_result_from_before_the_approval_does_not_count` |
| class `GanzerTon` (since v0.56.0): `stuecke`, `beim_stueck`, `ladeversuche`, `ladefehler`, `dienste`, helpers `_beenden()`, `_starten()`, `_modell()`, `_stueck()`, `_main()`, `_fehler_beim_ersten()`, `_fehler_beim_dritten()`, `_stopp_beim_dritten()` | `WholeSound`: `chunks`, `at_chunk`, `load_attempts`, `load_errors`, `services`, `_quit()`, `_start()`, `_model()`, `_chunk()`, `_main()`, `_error_at_the_first()`, `_error_at_the_third()`, `_stop_at_the_third()` |
| `GanzerTon`: `test_datei_nur_mit_dem_ganzen_ton`, `test_liefern_fuer_eine_datei_auf_einem_anderen_geraet`, `test_aelterer_dienst_ohne_schluss`, `test_warten_endet_nach_einem_fehler_mit_1`, `test_auftrag_waehrend_das_laden_scheitert`, `test_nach_einem_ladefehler_laedt_der_naechste_auftrag_neu` | `test_file_only_with_the_whole_sound`, `test_deliver_for_a_file_on_another_device`, `test_older_service_without_final`, `test_wait_ends_with_1_after_an_error`, `test_job_while_the_loading_fails`, `test_after_a_load_error_the_next_job_loads_anew` |
| since v0.58.0: `Ergebnis.test_nachgereichte_kennung`, `test_anfrage_mit_nachgereichter_kennung`; locals `kennung` (file), `spaeter`, `aus` | `Result.test_id_supplied_later`, `test_request_with_an_id_supplied_later`; `ident`, `later`, `out` |
| since v0.59.0: `ausreden_aus(ordner)`, `Vorrang.schalter`; class `Ausreden`: `test_vorgabe_haelt_vor_dem_naechsten_satz_nicht_an`, `test_vorgabe_haelt_im_ablaufen_nicht_an_und_der_vorrang_folgt_zuerst`, `test_umschalten_auf_aus_haelt_an_waehrend_der_vorrang_schon_wartet`, `test_umschalten_auf_an_verhindert_das_naechste_anhalten`, `test_stopp_ohne_eigene_auftraege_beendet_die_laufende_antwort`, `test_status_nennt_den_schalter`, `test_gesperrter_ordner_gilt_als_an_und_wirft_nichts` | `let_finish_off(dir)`, `Priority.switch`; `LetFinish`: `test_default_does_not_pause_before_the_next_sentence`, `test_default_does_not_pause_while_draining_and_the_priority_follows_first`, `test_switching_off_pauses_while_the_priority_already_waits`, `test_switching_on_prevents_the_next_pause`, `test_stop_without_own_jobs_ends_the_running_answer`, `test_status_names_the_switch`, `test_locked_directory_counts_as_on_and_raises_nothing` |
| since v0.62.0: class `Geraete` (`lautsprecher`, `airpods`, `jetzt`, `frei`), class `AusgabeFolgen` (`g`, `schalter`, `vermerkt`, `_bereit()`, `_wechseln(geraet)`, `_kopfhoerer()`, `_bleibt_still()`) | `Devices` (`speaker`, `airpods`, `now`, `free`), `OutputFollow` (`g`, `switch`, `noted`, `_ready()`, `_change(device)`, `_headphones()`, `_stays_silent()`) |
| since v0.63.0, `FremderVerlauf`: `test_zwischensatz_ist_im_verlauf_gekennzeichnet`; inner `aufruf(text, *optionen, umgebung, **ersatz)`, local `variable` | `ForeignHistory`: `test_interim_sentence_is_marked_in_the_history`; `call(text, *options, environment, **replacement)`, `variable` |
| class `HandPause` (`verlauf`, `_schalten(aktion)`, `_wartet(quelle, text, kennung)`, `_still(kennung)`, `_zustand()`); `MikrofonPause._stream_reisst_ab()`, `beim_stopp` | `HandPause` (`history`, `_switch(action)`, `_waits(source, text, entry_id)`, `_silent(entry_id)`, `_state()`); `MicrophonePause._stream_breaks_off()`, `at_stop` |
| since v0.61.0, `Streamen`: `_mit_vergleich(vektor)`, `_fassungen(*pegel)`, `gerechnet`, `geschlossen`, inner `nach_pegel()`, `kaputt()`, `fremd(roh, eigen, sekunden)` | `Streaming`: `_with_comparison(vector)`, `_versions(*levels)`, `computed`, `closed`, `by_level()`, `broken()`, `foreign(raw, own, seconds)` |
| since v0.65.0, `HandPause`: `_json_lauf(argument, erreichbar, antwort)`; `test_befehl_mit_json_trennt_leer_von_gescheitert`, `test_leer_heisst_nicht_still_wenn_ein_anderer_player_spielt`, `test_leer_auch_wenn_der_dienst_selbst_die_sperre_haelt`, `test_json_gilt_nur_fuer_die_pause`; locals `aus`, `senden`, `faelle`, `ist`, `leer`, `halter`, `ende` | `_json_run(argument, reachable, reply)`; `test_command_with_json_tells_empty_from_failed`, `test_empty_does_not_mean_silent_while_another_player_plays`, `test_empty_also_when_the_service_itself_holds_the_lock`, `test_json_applies_only_to_the_pause`; `out`, `sending`, `cases`, `actual`, `empty`, `holder`, `end` |
| `Ergebnis.test_ablehnung_kurz_vor_der_freigabe_zaehlt` (since v0.66.1) | `Result.test_rejection_shortly_before_the_approval_counts` |
| class `KlangPlayer` (`gespielt`, `klingt()`), class `Markiert` (since v0.66.0): `self.tor`, `self.gerechnet`, `_rechnen()`, `_wert()`, `_sprecher(laden)` (inner `player_bauen()`), `_sprecher_beenden()`, `_bis()`, `_sprich()`, `_markieren()`, `_klingt()`, `_frei()`, `_folge()`, `_aufruf()`, `self.nachhoeren` | `SoundingPlayer` (`played`, `sounds()`), `Selected`: `self.gate`, `self.computed`, `_compute()`, `_value()`, `_speaker(load)` (`player_build()`), `_speaker_end()`, `_until()`, `_speak()`, `_select()`, `_sounds()`, `_idle()`, `_sequence()`, `_call()`, `self.missed` |
| `Markiert`: `test_beendet_die_klingende_antwort_und_klingt_vor_den_wartenden`, `test_klingende_freigabe_folgt_danach_von_vorn`, `test_antwort_die_noch_nicht_klang_bleibt`, `test_schon_abgeholte_antwort_spielt_nicht_davor`, `test_schon_abgeholte_lieferung_wartet_auf_den_text`, `test_nichts_klingt`, `test_derselbe_text_beendet_ein_anderer_ersetzt`, `test_zwei_klicks_solange_der_sprecher_rechnet`, `test_klick_solange_gerechnet_wird_und_derselbe_noch_einmal`, `test_klingt_bei_stumm_eine_antwort_daneben_nicht`, `test_stumm_mittendrin_beendet_auch_von_einem_anderen_geraet`, `test_stumm_solange_noch_gerechnet_wird_leert_den_puffer` | `test_ends_the_sounding_answer_and_sounds_before_the_waiting_ones`, `test_sounding_approval_follows_afterwards_from_the_beginning`, `test_answer_that_has_not_sounded_yet_stays`, `test_answer_fetched_already_does_not_play_before_it`, `test_delivery_fetched_already_waits_for_the_text`, `test_nothing_sounds`, `test_the_same_text_ends_another_one_replaces`, `test_two_clicks_while_the_speaker_computes`, `test_click_while_computing_and_the_same_once_more`, `test_sounds_when_muted_an_answer_next_to_it_does_not`, `test_muting_in_the_middle_ends_it_also_from_another_device`, `test_muting_while_still_computing_empties_the_buffer` |
| `Markiert` (continued): `test_ohne_kopfhoerer`, `test_pause_von_hand_endet_und_die_angehaltene_antwort_folgt`, `test_pause_und_stopp_nach_dem_klick_waehrend_einer_lieferung`, `test_taste_stopp_trifft_den_wartenden_text`, `test_stopp_nur_fuer_markierten_text`, `test_mikrofon_belegt_wird_abgelehnt_mit_namen`, `test_mikrofon_ohne_den_schalter`, `test_mikrofon_antwortet_nicht`, `test_mikrofon_kommt_dazu`, `test_rueckfrage_unterbricht_nur_mit_dem_schalter`, `test_fremder_player_draengt_sich_nicht_dazwischen`, `test_letzte_ausgabe_und_protokoll_bleiben_ohne_den_text` | `test_without_headphones`, `test_pause_by_hand_ends_and_the_paused_answer_follows`, `test_pause_and_stop_after_the_click_during_a_delivery`, `test_key_stop_hits_the_waiting_text`, `test_stop_only_for_selected_text`, `test_busy_microphone_is_rejected_with_the_name`, `test_microphone_without_the_switch`, `test_microphone_does_not_answer`, `test_microphone_comes_on_top`, `test_question_interrupts_only_with_the_switch`, `test_foreign_player_does_not_push_in_between`, `test_last_output_and_log_stay_without_the_text` |
| `Markiert` (end): `test_verfallen_ohne_wortlaut`, `test_ladefehler_nach_der_annahme`, `test_ohne_tonausgabe_abgelehnt`, `test_haenger_waehrend_des_platzmachens_faellt_auf`, `test_uebergabe_an_einen_nachfolger`, `test_annahme_sagt_ob_das_modell_noch_laedt`, `test_unvertraegliche_felder`, `test_aufrufer`, `test_aufrufer_weist_zu_langen_text_ab`, `test_aufrufer_lehnt_andere_wege_ab` | `test_expired_without_the_wording`, `test_load_error_after_the_acceptance`, `test_rejected_without_audio_output`, `test_hang_while_making_room_is_noticed`, `test_handover_to_a_successor`, `test_acceptance_says_whether_the_model_is_still_loading`, `test_incompatible_fields`, `test_caller`, `test_caller_rejects_a_text_that_is_too_long`, `test_caller_rejects_other_ways` |

### `tests/test_microphone.py` (`tests/test_mikrofon.py`, since v0.37.0)

| Stimmwerk | voicemill |
|---|---|
| `REPO`, `ARK`, `MEMOS`, `CLAUDE`, `SOX` | unchanged |
| class `Auswerten`: `test_vorgabe_und_eigene_pid_fallen_weg`, `test_ignorieren_nach_bundle_und_nach_name`, `test_ignorieren_nur_genau`, `test_corespeechd_zaehlt` | `Evaluate`: `test_default_and_own_pid_drop_out`, `test_ignore_by_bundle_and_by_name`, `test_ignore_only_exactly`, `test_corespeechd_counts` |
| class `Anzeigename`: `test_name`, `test_version_als_name_nimmt_bundle`, `test_ohne_bundle` | `DisplayName`: `test_name`, `test_version_as_name_takes_bundle`, `test_without_bundle` |
| class `Stufen` (`geraet`, `roh`, `laeuft`, `prozesse`): `test_ohne_geraet_frei_ohne_prozessabfrage`, `test_geraet_unbekannt`, `test_geraet_laeuft_nur_fuer_ignorierte`, `test_geraet_laeuft_mit_aufnahme`, `test_eigene_pid_als_vorgabe`, `test_prozesse_unbekannt`, `test_hey_siri_ohne_geraet_frei` | `Stages` (`device`, `raw`, `running`, `processes`): `test_without_device_free_without_process_query`, `test_device_unknown`, `test_device_runs_only_for_ignored`, `test_device_runs_with_recording`, `test_own_pid_as_default`, `test_processes_unknown`, `test_hey_siri_without_device_free` |
| class `Ausgabe`: `lauf(argv, geraete, roh)`; `test_json_belegt`, `test_json_ohne_geraet_frei`, `test_json_unbekannt_endet_mit_1`, `test_text`, `test_falscher_aufruf` | `Output`: `run_main(argv, devices, raw)` (`run` would shadow `TestCase.run`); `test_json_busy`, `test_json_without_device_free`, `test_json_unknown_ends_with_1`, `test_text`, `test_wrong_call` |
| class `Plattform`: `test_ausserhalb_von_macos_unbekannt`, `test_echte_abfrage`, `test_zahlen` | `Platform`: `test_outside_of_macos_unknown`, `test_real_query`, `test_numbers` |
| locals `roh`, `diktat`, `aus`, `code`, `daten`, `laeuft` | `raw`, `dictation`, `out`, `code`, `data`, `running` |
| since v0.57.0: `test_probe`, `test_probe_ohne_geraet_oder_mit_fehler_antwortet_nicht`; locals `geraete_da`, `roh`, `erwartet` | `test_probe`, `test_probe_without_device_or_with_error_does_not_answer`; `devices_there`, `raw`, `expected` |

### `tests/test_standstill.py` (`tests/test_stillstand.py`, since v0.55.0)

| Stimmwerk | voicemill |
|---|---|
| `ABHAENGIG`, `STEHT` (words `taub`, `bereit`), `_warten_bis()`; `Basis.frei`, `ablauf` | `DEPENDENT`, `STANDS_STILL` (`deaf`, `ready`), `_wait_until()`; `Base.free`, `sequence` |
| helpers `_anfrage()`, `_haengen()`, `_laufend()`, `_starten(aufsicht)`, `_auftrag(text, geliefert)`, `_stand(code)`, `_bis(stand, bedingung, verdacht)`, `_aufsicht()`, `_annehmen()`, `_uebergabe()`, `_neustart_haengt()`, `_laufender()`, `_schreiben()`, `_stehender(art)` (`hört`, `taub`); `ausstiege`, `nachfolger`, `importe`, `importfehler`, `gesprochen` | `_request()`, `_hang()`, `_running()`, `_start(supervision)`, `_job(text, delivered)`, `_watch(code)`, `_until(watch, condition, suspicion)`, `_supervision()`, `_accept()`, `_handover()`, `_restart_hangs()`, `_running()`, `_write()`, `_hung_process(kind)` (`hears`, `deaf`); `exits`, `successors`, `imports`, `import_errors`, `spoken` |
| classes `Basis`, `MitDienst` | `Base`, `WithService` |
| `SanftesEnde`: `test_flush_wartet_auf_das_eigene_ende`, `test_ohne_eigenes_ende_bricht_flush_nach_der_frist_ab`, `test_stopp_nach_unterlauf_wartet_ebenso`, `test_aufrufe_nur_solange_sie_laufen` | `GentleEnd`: `test_flush_waits_for_the_own_end`, `test_without_own_end_flush_aborts_after_the_deadline`, `test_stop_after_underrun_waits_as_well`, `test_calls_only_while_they_run` |
| `Erkennen`: `test_haengender_aufruf_im_status`, `test_auftrag_ohne_fortschritt`, `test_gelieferter_auftrag_steht_nie` | `Detect`: `test_hanging_call_in_the_status`, `test_job_without_progress`, `test_delivered_job_never_stands_still` |
| `OhneTon`: `test_lieferung_kommt_an_der_lokale_auftrag_wartet`, `test_beim_normalen_start_bleibt_die_reihenfolge`, `test_wartende_lokale_stoppen_und_verfallen`, `test_lieferung_verfaellt_beim_aufraeumen_nicht`, `test_import_scheitert`, `test_haenger_bleibt_gemeldet_bis_die_probe_antwortet`, `test_langsamer_import_ohne_haenger`, `test_ende_waehrend_der_import_haengt` | `WithoutSound`: `test_delivery_arrives_the_local_job_waits`, `test_with_the_normal_start_the_order_stays`, `test_waiting_local_ones_stop_and_expire`, `test_delivery_does_not_expire_when_cleaning_up`, `test_import_fails`, `test_hang_stays_reported_until_the_probe_answers`, `test_slow_import_without_a_hang`, `test_end_while_the_import_hangs` |
| `Probe`: `test_ohne_verdacht_keine_probe`, `test_antwort_heisst_gesund`, `test_sofortiger_fehler_heisst_unbekannt`, `test_spaeter_fehler_erst_beim_zweiten_mal`, `test_nie_zwei_proben`, `test_probe_endet_mit_dem_dienst_auch_nach_sigkill` | `Probe`: `test_without_suspicion_no_probe`, `test_answer_means_healthy`, `test_immediate_error_means_unknown`, `test_late_error_only_at_the_second_time`, `test_never_two_probes`, `test_probe_ends_with_the_service_even_after_sigkill` |
| `Erholen`: `test_neustart_mit_allen_wartenden`, `test_haengender_neustart_von_portaudio`, `test_gegenprobe_neustart_haengt_ohne_aufsicht`, `test_gegenprobe_ohne_aufsicht_bleibt_der_dienst_stehen`, `test_gestoppte_und_gelieferte_kommen_nicht_mit`, `test_stopp_fuer_alle_gilt_auch_an_der_sperre`, `test_laufender_auftrag_einmal_wiederholt`, `test_laufender_auftrag_der_schon_klang_bleibt_weg`, `test_fortsetzung_nur_mit_ihrem_rest`, `test_kommt_der_aufruf_zurueck_kein_neustart`, `test_nach_zwei_neustarts_kein_nachfolger` | `Recover`: `test_restart_with_all_waiting_ones`, `test_hanging_restart_of_portaudio`, `test_counter_check_restart_hangs_without_supervision`, `test_counter_check_without_supervision_the_service_stands_still`, `test_stopped_and_delivered_ones_do_not_come_along`, `test_stop_for_all_counts_at_the_lock_too`, `test_running_job_repeated_once`, `test_running_job_that_already_sounded_stays_out`, `test_continuation_only_with_its_rest`, `test_if_the_call_returns_no_restart`, `test_after_two_restarts_no_successor` |
| `Uebernehmen`: `test_nachfolger_spricht_weiter`, `test_alte_und_kaputte_uebergabe_klingt_nie`, `test_nachfolger_wartet_auf_die_sperre` | `TakeOver`: `test_successor_speaks_on`, `test_old_and_broken_handover_never_sounds`, `test_successor_waits_for_the_lock` |
| `Beenden`: `test_dienst_endet_trotz_haengender_ausgabe`, `test_ohne_antwort_sigterm_dann_sigkill`, `test_fremder_prozess_bleibt_am_leben`, `test_ohne_dienst_nichts_zu_tun` | `Quit`: `test_service_ends_despite_hanging_output`, `test_without_reply_sigterm_then_sigkill`, `test_foreign_process_stays_alive`, `test_without_service_nothing_to_do` |
| `Mitschnitt`: `test_eigene_alte_weg_fremde_bleiben` | `Trace`: `test_own_old_ones_gone_foreign_ones_stay` |
| since v0.58.0: `ANGABEN` (files `los`, `neu`, `angaben`; keys `argumente`, `eltern`, `eigene_sitzung`, `umgebung`, `nachfolger`), class `Abgeloest` (`_starten(*argumente)`): `test_gehoert_nicht_dem_aufrufer`, `test_nachfolger_bekommt_leerlauf_und_merkmal`, `test_gescheiterter_start_wird_gemeldet` | `DETAILS` (`go`, `new`, `details`; `arguments`, `parent`, `own_session`, `environment`, `successor`), `Detached` (`_start(*arguments)`): `test_does_not_belong_to_the_caller`, `test_successor_gets_idle_time_and_mark`, `test_failed_start_is_reported` |
| since v0.58.0: `DIENST_OHNE_MODELL`, class `Dienstende` (`_laufen(ausloesen)`; locals `marke`, `skript`, `kind`, `gruende`, inner `aufrufen()`, `haengt()`; argument `geheim`): `test_beenden_nennt_den_aufrufer_und_seine_vorfahren`, `test_beenden_nach_ladefehler`, `test_leerlauf`, `test_ersetzter_kern`, `test_sigterm`, `test_fehler_beim_aufbau`, `test_stillstand`, `test_der_erste_grund_zaehlt`, `test_absender_endet_nach_seiner_frist`; class `Fristen`: `test_der_dienst_antwortet_vor_der_frist_des_aufrufers` | `SERVICE_WITHOUT_MODEL`, `ServiceEnd` (`_run(trigger)`; `mark`, `script`, `child`, `reasons`, `call()`, `hangs()`; `hidden`): `test_quit_names_the_caller_and_its_ancestors`, `test_quit_after_load_error`, `test_idle`, `test_replaced_core`, `test_sigterm`, `test_error_while_setting_up`, `test_standstill`, `test_the_first_reason_counts`, `test_sender_ends_after_its_deadline`; `Deadlines`: `test_the_service_answers_before_the_deadline_of_the_caller` |

### `tests/test_vocals.py` (`tests/test_laute.py`, since v0.55.0)

| Stimmwerk | voicemill |
|---|---|
| `STIMME` (`testerin`), `_sinus(dauer, hoehe, still)`, `MitStimme.LAENGEN`, `lautordner`, `_schreiben()`, `_teile()`, `_auftrag()`, `_sprecher()`, `_plan()`, `_anhalten(grund)`; `gerechnet`, `eingereiht`, `protokoll`, `zeilen`, `wahl`, `laengen`; sample sound `pfeifen` | `VOICE` (`tester`), `_sine(duration, height, silent)`, `WithVoice.LENGTHS`, `vocal_dir`, `_write()`, `_parts()`, `_job()`, `_speaker()`, `_plan()`, `_pause(reason)`; `computed`, `enqueued`, `log_lines`, `lines`, `choice`, `lengths`; `whistle` |
| class `MitStimme` | `WithVoice` |
| `Zerlegen`: `test_anfang_mitte_ende`, `test_satzzeichen_hinter_dem_laut_kommt_an_den_text_davor`, `test_unbekannter_laut_faellt_weg_und_der_satz_bleibt_ganz`, `test_was_kein_laut_ist`, `test_schreibweise_egal` | `Split`: `test_start_middle_end`, `test_punctuation_behind_the_sound_goes_to_the_text_before_it`, `test_unknown_sound_is_dropped_and_the_sentence_stays_whole`, `test_what_is_not_a_vocal_sound`, `test_spelling_does_not_matter` |
| `Aufnahmen`: `test_nur_der_ordner_laute`, `test_nie_zweimal_dieselbe`, `test_beschnitten_und_geblendet`, `test_unlesbare_werden_uebergangen`, `test_fuellsatz_wird_in_der_pause_abgeschnitten`, `test_kurz_sprechen_versucht_es_wieder` | `Recordings`: `test_only_the_folder_vocals`, `test_never_the_same_one_twice`, `test_cropped_and_faded`, `test_unreadable_ones_are_passed_over`, `test_filler_is_cut_off_in_the_pause`, `test_speak_short_tries_again` |
| `ImDienst`: `test_plan_am_anfang_in_der_mitte_und_am_ende`, `test_ganzer_weg_reihenfolge_pegel_und_pausen`, `test_ohne_aufnahme_wie_ohne_klammer`, `test_text_ohne_laut_nimmt_den_bisherigen_weg`, `test_kurzer_satzteil_mit_fuellsatz`, `test_kurzer_satzteil_ohne_trennbaren_fuellsatz`, `test_ansage_vor_einem_laut_am_anfang`, `test_marke_vor_einer_rueckfrage`, `test_haltungen_zaehlen_laute_nicht_mit`, `test_vorrang_nimmt_den_laut_samt_ton_mit`, `test_mikrofonpause_beginnt_das_angespielte_stueck_von_vorn`, `test_stopp_vor_dem_laut`, `test_streaming_mit_laut`, `test_auftrag_mit_laut_bremst_das_streaming_nicht_aus`, `test_liefern` | `InTheService`: `test_plan_at_the_start_in_the_middle_and_at_the_end`, `test_whole_way_order_level_and_pauses`, `test_without_recording_as_without_the_bracket`, `test_text_without_a_vocal_sound_takes_the_way_as_before`, `test_short_part_with_filler`, `test_short_part_without_separable_filler`, `test_announcement_before_a_vocal_sound_at_the_start`, `test_marker_before_a_question`, `test_manners_do_not_count_vocal_sounds`, `test_priority_takes_the_vocal_sound_along_with_its_audio`, `test_microphone_pause_begins_the_started_chunk_from_the_beginning`, `test_stop_before_the_vocal_sound`, `test_streaming_with_a_vocal_sound`, `test_job_with_a_vocal_sound_does_not_slow_the_streaming_down`, `test_deliver` |
| `ImHook`: `test_marke_behaelt_den_laut`, `test_ganze_antwort_und_rueckfrage_ohne_klammern` | `InTheHook`: `test_marker_keeps_the_vocal_sound`, `test_whole_reply_and_question_without_brackets` |
| since v0.67.0: `test_tonfall_gilt_fuer_genau_einen_satz`, `test_tonfall_mitten_im_satz_entfaellt`, `_mit_ernst(text, **weitere)`, `test_ernst_gilt_nur_fuer_den_satz_danach`, `test_ernst_ohne_aufnahme_wie_ohne_klammer`, `test_ernst_im_zwischensatz_bleibt_bei_der_grundaufnahme`, `test_ernst_mit_ansage_und_kurzem_satz`, `test_ernst_kurzer_satz_mit_fuellsatz`, `test_ernst_vor_einer_rueckfrage`, `test_ernst_ueberlebt_das_anhalten`; `"grund"` | `test_tone_counts_for_exactly_one_sentence`, `test_tone_in_the_middle_of_a_sentence_is_dropped`, `_with_serious(text, **extra)`, `test_serious_counts_only_for_the_sentence_after_it`, `test_serious_without_recording_as_without_the_bracket`, `test_serious_in_the_interim_sentence_stays_with_the_base_recording`, `test_serious_with_announcement_and_short_sentence`, `test_serious_short_sentence_with_filler`, `test_serious_before_a_question`, `test_serious_survives_the_pause`; `"base"` |

### `tests/test_claude_code.py`

| Stimmwerk | voicemill |
|---|---|
| `SKRIPT`, `START` | `SCRIPT`, `START` |
| `_ps_geht()`, `PS_GEHT` | `_ps_works()`, `PS_WORKS` |
| helpers `_env()`, `_settings()`, `_hook()`, `_player()`, `_stop()`, `_start()`, `_prompt()`, `_command()`, `_log()` | unchanged |
| helpers `_lauf()`, `_transkript()`, `_hinweis()`, `_modus()`, `_stoppwort()`, `_stumm()`, `_ton()`, `_ablauf()`, `_laufend()`, `_pruefen()`, `_standard()` | `_run()`, `_transcript()`, `_notice()`, `_mode()`, `_stop_word()`, `_mute()`, `_sound()`, `_sequence()`, `_running()`, `_check()`, `_default()` |
| helpers `_warten_auf()`, `_warten_auf_start()`, `_warten_bis()`, `_abspielen_mit_grenzen()`, `_halten()`, `_belegt()`, `_im_hintergrund()`, `_auftrag()` | `_wait_for()`, `_wait_for_start()`, `_wait_until()`, `_play_with_limits()`, `_hold()`, `_locked()`, `_in_background()`, `_job()` |
| locals of the new tests: `stimmen`, `aufruf`, `frage`, `eingabe`, `alt`, `ohne`, `ergebnis`, `lokal`, `kopie`, `rumpf`, `befehl`, `pfad`, `teil`, `fremd` | `voices`, `call`, `question`, `payload`, `old`, `without`, `result`, `local`, `copy`, `body`, `command`, `path`, `part`, `foreign` |
| locals `attrappen`, `bedingung`, `beim_spielen`, `dienst_seite`, `ohne_modell`, `ohne_sperre`, `sprecher_attrappe`, `ssh_skript`, `hier_ok`, `marken`, `namen`, `stil`, `wortanfang`, `zwischen` | `fakes`, `condition`, `while_playing`, `service_end`, `without_model`, `without_lock`, `fake_speaker`, `ssh_script`, `here_ok`, `markers`, `names`, `style`, `word_start`, `between` |
| class `Vorgaben` (since v0.23.0), `test_standardstimme_liegt_im_repo_und_gilt_auch_in_der_app`; locals `endung`, `kennung`, `werte` | `Defaults`, `test_default_voice_is_in_the_repo_and_applies_in_the_app_too`; `suffix`, `identity`, `values` |
| in `Vorgaben` (since v0.26.0 and v0.28.0): `test_tempo_werte_der_app`, `test_jede_stimme_vollstaendig_und_dokumentiert`; locals `liste`, `abstaende`, `dienst`, `grenzen`, `unten`, `oben`, `lizenzen`, `gespraech`, `namen` | `test_tempo_values_of_the_app`, `test_every_voice_complete_and_documented`; `items`, `gaps`, `service`, `limits`, `low`, `high`, `licenses`, `conversation`, `names` |
| in `Pruefen` (since v0.28.0): `_pruefen_json()`, `test_ungueltiges_tempo`, `test_geltender_wert_wie_pruefen`; locals `gueltig`, `zeilen`, `variable`, `fehler`, `gezeigt`, `z` | `_check_json()`, `test_invalid_tempo`, `test_effective_value_as_in_check`; `valid`, `lines`, `variable`, `errors`, `shown`, `x` |
| in `Einrichtung` (since v0.28.0): `test_einstellen_prueft_das_tempo`, `test_einstellen_meldet_was_gilt`; local `eigene` in `setUp` | `test_set_checks_the_tempo`, `test_set_reports_what_applies`; `own` |
| `test_eintrag_von_windows_wird_erkannt` (in `Einrichtung`, since v0.25.0); locals `py`, `skript` | `test_entry_from_windows_is_recognized`; `py`, `script` |
| class `Marke` | `Marker` |
| `test_ohne_marke_nichts` | `test_without_marker_nothing` |
| `test_marke_wird_gefunden_und_zusammengezogen` | `test_marker_is_found_and_collapsed` |
| `test_marke_von_voicemill_zaehlt_auch` | `test_marker_of_stimmwerk_counts_too` (mirrored) |
| `test_letzte_marke_gewinnt` | `test_last_marker_wins` |
| class `Ansage` | `Announcement` |
| `test_projektordner_und_geglaetteter_name` | `test_project_dir_and_smoothed_name` |
| `test_ohne_ordner_keine_ansage` | `test_without_dir_no_announcement` |
| `test_stimmen_paare` | `test_voice_pairs` |
| class `Hook` | `Hook` |
| `test_stop_spricht_den_markierten_text` | `test_stop_speaks_the_marked_text` |
| `test_einstellungen_aus_der_umgebung` | `test_settings_from_the_environment` |
| `test_sprechen_aus_schaltet_jeden_hook_ab` | `test_speak_off_disables_every_hook` |
| `test_stop_ohne_marke_ruft_nichts_auf` | `test_stop_without_marker_calls_nothing` |
| `test_neue_eingabe_laesst_zu_ende_sprechen` | `test_new_input_lets_the_answer_finish` |
| `test_stoppwort_stoppt_die_eigene_sitzung_und_erreicht_claude_nicht` | `test_stop_word_stops_the_own_session_and_does_not_reach_claude` |
| `test_stopp_und_saetze_sind_keine_stoppwoerter` | `test_stop_and_sentences_are_not_stop_words` |
| `test_unterbrechen_wie_bis_0_6_1` | `test_interrupt_as_up_to_0_6_1` (upstream version) |
| `test_sitzung_und_projekt_beim_sprechen` | `test_session_and_project_when_speaking` |
| helper `_projekt()` | `_project()` |
| `test_eigene_stimme_je_projekt_mit_ansage` | `test_own_voice_per_project_with_announcement` |
| `test_ansage_abschaltbar` | `test_announcement_can_be_turned_off` |
| `test_unbekannte_stimme_spricht_mit_der_vorgabe` | `test_unknown_voice_speaks_with_the_default` |
| `test_fernbetrieb_prueft_die_stimme_nicht_hier` | `test_remote_mode_does_not_check_the_voice_here` |
| `test_falsches_ereignis_sperrt_keine_eingabe` | `test_wrong_event_blocks_no_input` |
| `test_kaputte_eingabe_bricht_nicht_ab` | `test_broken_input_does_not_abort` |
| `test_freigabe_spricht_festen_satz` | `test_approval_speaks_a_fixed_sentence` |
| `test_rueckfrage_von_claude` | `test_question_from_claude` |
| helpers `_claude()`, `_rueckfrage()`, `_stop()` (in `Hook`) | `_claude()`, `_question()`, `_stop()` |
| `test_rueckfrage_spricht_zuerst_die_marke_davor` | `test_question_speaks_the_marker_before_it_first` |
| `test_marke_aus_einem_frueheren_zug_zaehlt_nicht` | `test_marker_from_an_earlier_turn_does_not_count` |
| `test_gleiche_marke_im_naechsten_zug_klingt_wieder` | `test_same_marker_in_the_next_turn_sounds_again` |
| `test_zeilentrenner_im_text_hebt_die_grenze_nicht_auf` | `test_line_separator_in_the_text_keeps_the_boundary` |
| `test_freigabe_spricht_eine_offene_marke_ebenso` | `test_approval_speaks_an_open_marker_too` |
| `test_ohne_gespraechsmodus_keine_marke` | `test_without_conversation_mode_no_marker` |
| `test_mcp_formular_spricht_eingabe` | `test_mcp_form_speaks_input` |
| `test_aus_und_datei_bleiben_stumm` | `test_off_and_file_stay_silent` |
| `test_der_letzte_aufruf_zaehlt` | `test_the_last_call_counts` |
| `test_ohne_gespraechsmodus_stumm` | `test_without_conversation_mode_silent` |
| `test_zitat_in_einem_werkzeugergebnis_zaehlt_nicht` | `test_quote_in_a_tool_result_does_not_count` |
| `test_leerlauf_hinweis_bleibt_stumm` | `test_idle_notice_stays_silent` |
| `test_fehlendes_transkript_bricht_nicht_ab` | `test_missing_transcript_does_not_abort` |
| `test_sprechen_haelt_den_modus_fest` | `test_speak_records_the_mode` |
| `test_stummschalter_aendert_den_modus_nicht` | `test_mute_switch_does_not_change_the_mode` |
| `test_stumm_haelt_den_dienst_hier_an` | `test_mute_stops_the_service_here` |
| `test_andere_eingaben_halten_nichts_fest` | `test_other_inputs_record_nothing` |
| `test_aus_uebersteht_das_kompaktieren` | `test_off_survives_compaction` |
| `test_datei_uebersteht_das_kompaktieren` | `test_file_survives_compaction` |
| `test_wieder_an_nach_aus` | `test_on_again_after_off` |
| `test_datei_geht_vor_dem_transkript` | `test_mode_file_comes_before_the_transcript` |
| `test_ohne_sitzung_und_ohne_schreibrecht_kein_abbruch` | `test_without_session_and_write_access_no_abort` |
| `test_alte_modus_dateien_werden_geraeumt` | `test_old_mode_files_are_removed` |
| `test_fork_uebernimmt_den_modus_aus_dem_transkript` | `test_fork_takes_the_mode_from_the_transcript` |
| `test_fork_im_datei_modus` | `test_fork_in_file_mode` |
| `test_neue_sitzung_liest_kein_transkript_und_haelt_an_fest` | `test_new_session_reads_no_transcript_and_records_on` |
| `test_fork_ohne_hinweis_im_transkript_beginnt_mit_ton` | `test_fork_without_hint_in_the_transcript_starts_with_sound` |
| `test_ohne_marke_im_gespraechsmodus_spricht_der_ersatzsatz` | `test_without_marker_in_conversation_mode_the_fallback_speaks` |
| `test_ersatzsatz_auch_nach_dem_transkript` | `test_fallback_also_from_the_transcript` |
| `test_kein_ersatzsatz_wenn_die_sitzung_nur_pausiert` | `test_no_fallback_when_the_session_only_pauses` |
| `test_kompaktieren_ohne_datei_liest_das_transkript` | `test_compaction_without_mode_file_reads_the_transcript` |
| `test_kein_ersatzsatz_ausserhalb_des_gespraechsmodus` | `test_no_fallback_outside_conversation_mode` |
| `test_ersatzsatz_ohne_schreibrecht_fuer_das_protokoll` | `test_fallback_without_write_access_to_the_log` |
| `test_fehlender_generator_bricht_nicht_ab` | `test_missing_voicemill_does_not_abort` |
| class `DateiOhneMlx` | `FileWithoutMlx` |
| helpers `_skript()`, `_lauf()` (in `DateiOhneMlx`), env `PROTOKOLL`, `EINGABE` | `_script()`, `_run()`, env `LOG_FILE`, `PAYLOAD` |
| `test_mp3_mit_ton_vom_mac` | `test_mp3_with_sound_from_the_mac` |
| `test_ohne_ffmpeg_eine_wav` | `test_without_ffmpeg_a_wav` |
| `test_mac_nicht_erreichbar_ein_satz_und_exit_1` | `test_mac_unreachable_one_sentence_and_exit_1` |
| `test_ohne_mac_ein_satz_und_exit_1` | `test_without_mac_one_sentence_and_exit_1` |
| `test_mac_aus_dem_praefix_des_stop_hooks` | `test_mac_from_the_stop_hook_prefix` |
| `test_praefix_vor_env_aus_settings_wie_im_hook` | `test_prefix_before_settings_env_as_in_the_hook` |
| `test_text_von_stdin_und_leerer_text` | `test_text_from_stdin_and_empty_text` |
| `test_alte_dateien_verschwinden` | `test_old_files_disappear` |
| `test_sprechen_sh_ohne_umgebung_leitet_weiter` | `test_speak_sh_without_environment_forwards` |
| class `Fernbetrieb` | `RemoteMode` |
| `test_stop_rechnet_entfernt_und_spielt_hier` | `test_stop_computes_remotely_and_plays_here` |
| `test_prompt_beendet_nur_die_eigene_wiedergabe_und_stoppt_dort` | `test_prompt_ends_only_the_own_playback_and_stops_there` |
| `test_fremde_pid_wird_nicht_beendet` | `test_foreign_pid_is_not_ended` |
| `test_prompt_ohne_wiedergabe_baut_keine_verbindung_auf` | `test_prompt_without_playback_opens_no_connection` |
| `test_stoppwort_ohne_eigene_wiedergabe_trifft_was_gerade_klingt` | `test_stop_word_without_own_playback_hits_what_is_playing` |
| `test_stoppwort_holt_die_geraete_aus_dem_stop_hook` | `test_stop_word_takes_the_devices_from_the_stop_hook` |
| `test_stoppwort_trifft_den_player_hier_und_keine_wartende_sitzung` | `test_stop_word_hits_the_player_here_and_no_waiting_session` |
| `test_befehl_quotet_fuer_die_shell_dort` | `test_command_quotes_for_the_remote_shell` |
| `test_player_der_erste_vorhandene` | `test_player_the_first_available` |
| `test_ffmpeg_ueber_audiotoolbox_nur_auf_macos` | `test_ffmpeg_via_audiotoolbox_only_on_macos` |
| helper `_kern()` (in `Fernbetrieb` and `KernImBundle`) | `_core()` |
| `test_ohne_ffmpeg_auf_macos_sounddevice_aus_dem_bundle` | `test_without_ffmpeg_on_macos_sounddevice_from_the_bundle` |
| `test_python_neben_einem_klon_zaehlt_nicht` (in `Fernbetrieb` and `KernImBundle`) | `test_python_next_to_a_clone_does_not_count` |
| `test_sounddevice_player_passt_in_einfache_anfuehrungszeichen` | `test_sounddevice_player_fits_into_single_quotes` |
| `test_version_aus_dem_bundle_ohne_git` | `test_version_from_the_bundle_without_git` |
| `test_ssh_gibt_eine_tote_verbindung_auf` | `test_ssh_gives_up_a_dead_connection` |
| `test_protokoll_mit_uhrzeit_auch_fuer_fremde_meldungen` | `test_log_with_time_also_for_foreign_messages` |
| `test_haengender_player_endet_an_der_obergrenze` | `test_hung_player_ends_at_the_upper_limit` |
| `test_haengender_rechenteil_endet_nach_dem_player` | `test_hung_compute_part_ends_after_the_player` |
| class `StoppwortNachDemDienst` | `StopWordAfterService` |
| `test_nur_ohne_eigene_wiedergabe_des_dienstes_die_sperre_hier` | `test_lock_here_only_without_the_services_own_playback` |
| `test_ohne_hier_bleiben_die_geraete` | `test_without_here_the_devices_remain` |
| class `SperreAmPlayer` | `LockAtPlayer` |
| `test_nacheinander_und_erst_wenn_ton_kommt` | `test_one_after_another_and_only_when_sound_arrives` |
| `test_stopp_beendet_den_halter_und_sonst_nichts` | `test_stop_ends_the_holder_and_nothing_else` |
| `test_stumm_startet_keinen_player` | `test_mute_starts_no_player` |
| `test_ohne_python3_prueft_die_shell_den_stummschalter` | `test_without_python3_the_shell_checks_the_mute_switch` |
| `test_der_ton_wird_fuer_nochmal_mitgeschrieben` | `test_the_sound_is_recorded_for_replay` |
| `test_stopp_beendet_auch_den_player_und_behaelt_den_anfang` | `test_stop_also_ends_the_player_and_keeps_the_start` |
| `test_endet_der_elternprozess_endet_auch_der_player` | `test_when_the_parent_ends_the_player_ends_too` |
| `test_obergrenze_beendet_auch_einen_haengenden_player` | `test_upper_limit_also_ends_a_hung_player` |
| `test_liest_der_halter_eine_datei_schreibt_er_nicht_mit` | `test_holder_reading_a_file_does_not_record` |
| `test_ohne_ssh_endet_der_wartende_still` | `test_without_ssh_the_waiting_one_ends_quietly` |
| `test_haengender_halter_wird_abgeloest` | `test_hung_holder_is_replaced` |
| `test_ohne_sperrdatei_spielt_er_trotzdem` | `test_without_lock_file_it_still_plays` |
| `test_platzhalter_von_macos_gilt_nicht_als_python` | `test_macos_placeholder_does_not_count_as_python` |
| class `Einstellungsdatei` | `SettingsFile` |
| `test_datei_setzt_vorgaben_und_die_umgebung_gilt_davor` | `test_file_sets_defaults_and_the_environment_comes_first` |
| `test_werte_wie_in_der_shell` | `test_values_as_in_the_shell` |
| `test_falsche_zeilen_gelten_nicht_und_brechen_nichts_ab` | `test_bad_lines_do_not_count_and_break_nothing` |
| `test_ohne_datei_wie_bisher` | `test_without_file_as_before` |
| `test_unlesbare_datei` | `test_unreadable_file` |
| `test_kommentar_nur_am_wortanfang` | `test_comment_only_at_word_start` |
| `test_nullzeichen_endet_nicht_mit_traceback` | `test_null_character_does_not_end_in_a_traceback` |
| `test_stoppwort_nimmt_das_praefix_des_stop_hooks_vor_der_datei` | `test_stop_word_takes_the_stop_hook_prefix_before_the_file` |
| class `Tastenkuerzel` | `KeyboardShortcuts` |
| `test_nochmal_spielt_die_letzte_antwort_unter_der_sperre` | `test_replay_plays_the_last_answer_under_the_lock` |
| `test_nochmal_ohne_antwort` | `test_replay_without_answer` |
| `test_stopp_trifft_den_halter_und_den_dienst_hier` | `test_stop_hits_the_holder_and_the_service_here` |
| `test_spielte_der_dienst_bleibt_der_naechste_halter` | `test_if_the_service_played_the_next_holder_stays` |
| `test_taste_stumm_schaltet_um_und_nochmal_bleibt_still` | `test_key_mute_toggles_and_replay_stays_silent` |
| class `Stummschalter` | `MuteSwitch` |
| `test_stumm_und_laut_auf_allen_geraeten` | `test_mute_and_unmute_on_all_devices` |
| `test_jedes_geraet_nur_einmal` | `test_each_device_only_once` |
| class `Sitzungsbeginn` | `SessionStart` |
| `test_regeln_als_kontext_ohne_bestaetigung` | `test_rules_as_context_without_confirmation` |
| `test_ohne_abschnitt_kein_kontext_und_kein_abbruch` | `test_without_section_no_context_and_no_abort` |
| `test_fehlende_datei_kein_abbruch` | `test_missing_file_no_abort` |
| class `Geraetewahl` | `DeviceChoice` |
| `test_spielt_auf_dem_zuletzt_benutzten_geraet` | `test_plays_on_the_last_used_device` |
| `test_alle_lange_unbenutzt_bleibt_stumm` | `test_all_long_unused_stays_silent` |
| `test_ohne_fernziel_rechnet_hier_und_spielt_dort` | `test_without_remote_computes_here_and_plays_there` |
| `test_hier_ohne_fernziel_spricht_der_dienst_selbst` | `test_here_without_remote_the_service_speaks_itself` |
| `test_linux_mit_gnome_ueber_dbus` | `test_linux_with_gnome_via_dbus` |
| `test_prompt_beendet_die_wiedergabe_auch_ohne_fernziel` | `test_prompt_ends_the_playback_also_without_remote` |
| `test_kein_geraet_antwortet` | `test_no_device_answers` |
| class `Pruefen` | `Check` |
| `test_alles_da` | `test_all_present` |
| `test_sprechen_aus_ist_ein_hinweis` | `test_speak_off_is_a_notice` |
| `test_stimmen_je_projekt` (directory `hg`) | `test_voices_per_project` (directory `vm`) |
| `test_schlafendes_geraet_ist_ein_hinweis` | `test_sleeping_device_is_a_notice` |
| `test_stumm_ist_ein_hinweis` | `test_mute_is_a_notice` |
| `test_antwortet_kein_geraet_ist_es_ein_problem` | `test_if_no_device_answers_it_is_a_problem` |
| `test_abweichende_variablen_zwischen_hooks` | `test_mismatched_variables_between_hooks` |
| `test_einstellungsdatei_statt_praefix` | `test_settings_file_instead_of_prefix` |
| `test_fehlender_stop_hook_und_fehlende_settings` | `test_missing_stop_hook_and_missing_settings` |
| `test_praefix_gilt_vor_settings_und_umgebung` | `test_prefix_comes_before_settings_and_environment` |
| `test_hooks_lesen` | `test_hooks_read` |
| `test_player_suche_spielt_nicht` | `test_player_search_does_not_play` |
| class `KernImBundle`, helper `_lauf()` | `CoreInBundle`, `_run()` |
| `test_sprechen_sh_nimmt_das_python_im_bundle_abgeschirmt` | `test_speak_sh_takes_the_python_in_the_bundle_shielded` |
| `test_hook_skript_schirmt_sich_im_bundle_ab` | `test_hook_script_shields_itself_in_the_bundle` |
| `test_im_klon_bleibt_die_umgebung` | `test_in_the_clone_the_environment_stays` |
| `test_pruefen_meldet_fehlende_atem_absenkung` | `test_check_reports_missing_breath_attenuation` |
| class `Einrichtung`, helpers `_lauf()`, `_json()`, `_schreiben()` | `Setup`, `_run()`, `_json()`, `_write()` |
| `test_leere_einrichtung_und_zurueck` | `test_empty_setup_and_back` |
| `test_fremdes_bleibt_und_austragen_stellt_den_inhalt_wieder_her` | `test_foreign_stays_and_unregister_restores_the_content` |
| `test_andere_installation_ist_ein_konflikt_und_umstellen_behaelt_das_praefix` | `test_other_installation_is_a_conflict_and_switch_keeps_the_prefix` |
| `test_ungueltiges_json_bleibt_unberuehrt` | `test_invalid_json_stays_untouched` |
| `test_geaenderter_pruefwert_schreibt_nicht` | `test_changed_check_value_writes_nothing` |
| `test_datei_statt_link_bleibt` | `test_file_instead_of_link_stays` |
| `test_sicherung_wird_nie_ueberschrieben` | `test_backup_is_never_overwritten` |
| `test_befehl_mit_leerzeichen_im_pfad_laesst_sich_wieder_zerlegen` | `test_command_with_spaces_in_the_path_can_be_parsed_again` |
| `test_schutz_laesst_den_hook_still_enden` | `test_guard_lets_the_hook_end_quietly` |
| `test_einstellen_schreibt_eine_zeile_und_meldet_ueberstimmen` | `test_set_writes_a_line_and_reports_overriding` |
| `test_einstellen_weist_falsches_ab` | `test_set_rejects_wrong_input` |
| `test_pruefen_meldet_doppelte_installation_und_fehlendes_skript` | `test_check_reports_double_installation_and_missing_script` |
| `test_pruefen_meldet_voicemill_daneben` | `test_check_reports_stimmwerk_next_to_it` (mirrored) |
| `test_symlink_bleibt_und_rechte_bleiben` | `test_symlink_stays_and_permissions_stay` |
| `test_sicherungen_haben_eine_grenze` | `test_backups_have_a_limit` |
| `test_schutz_endet_auch_ohne_skript_still` | `test_guard_also_ends_quietly_without_script` |
| `test_umstellen_behaelt_env_cd_und_unterbefehl` | `test_switch_keeps_env_cd_and_subcommand` |
| `test_zwei_fremde_ergeben_einen_eintrag` | `test_two_foreign_give_one_entry` |
| `test_zusammengesetzter_befehl_bleibt_beim_austragen` | `test_compound_command_stays_on_unregister` |
| `test_eigener_eintrag_ohne_schutz_bekommt_ihn` | `test_own_entry_without_guard_gets_it` |
| `test_schutz_nimmt_pfade_wie_geschrieben` | `test_guard_takes_paths_as_written` |
| `test_exec_form_wird_erkannt` | `test_exec_form_is_recognized` |
| `test_fremdes_projekt_mit_gleichem_dateinamen_zaehlt_nicht` | `test_foreign_project_with_the_same_file_name_does_not_count` |
| `test_leeres_des_nutzers_bleibt` | `test_empty_of_the_user_stays` |
| `test_pruefwert_deckt_die_optionen` | `test_check_value_covers_the_options` |
| `test_einstellen_weist_jeden_zeilenumbruch_ab_und_folgt_dem_link` | `test_set_rejects_every_line_break_and_follows_the_link` |
| `test_aus_dem_dmg_wird_nicht_eingetragen` | `test_from_the_dmg_nothing_is_registered` |
| class `Vorstart`, helper `_vorstarten()` | `Prestart`, `_prestart()` |
| `test_startet_den_dienst_ohne_zu_warten` | `test_starts_the_service_without_waiting` |
| `test_im_fernbetrieb_nicht` | `test_not_in_remote_mode` |
| `test_abgeschaltet_nicht` | `test_not_when_turned_off` |
| `test_stumm_nicht` | `test_not_when_muted` |
| locals of the new tests: `kern`, `vorher`, `daten`, `zweiter`, `sicherungen`, `inhalte`, `echt`, `bleibt`, `befehle`, `aus`, `umgebung`, `warten`, `frist` | `core`, `previous`, `data`, `second`, `backups`, `contents`, `real`, `stays`, `commands`, `out`, `environment`, `wait`, `deadline` |
| class `Verlauf` (since v0.30.0): `_env()`, `_lauf()`, `_aufruf()`, `_eintraege()`, `_anlegen(kennung, zeit, text, **felder)`, `_liste()`; `self.protokoll` (file `aufruf.txt`), `self.ordner`, temp prefix `verlauf` | `History`: `_env()`, `_run()`, `_call()`, `_entries()`, `_create(entry_id, moment, text, **fields)`, `_list()`; `self.log_file` (`call.txt`), `self.dir`, `history` |
| `test_stop_mit_marke_legt_einen_eintrag_an`, `test_feste_saetze_kommen_nicht_in_den_verlauf`, `test_stumm_vermerkt_die_stille_antwort`, `test_verlauf_ohne_ordner_ist_leer`, `test_nicht_lesbarer_verlauf_ist_ein_fehler`, `test_liste_neueste_zuerst_mit_anzahl_und_kurzem_anfang`, `test_falscher_aufruf_endet_mit_2`, `test_loeschen` | `test_stop_with_marker_creates_an_entry`, `test_fixed_sentences_do_not_go_into_the_history`, `test_mute_notes_the_silent_answer`, `test_history_without_directory_is_empty`, `test_unreadable_history_is_an_error`, `test_list_newest_first_with_count_and_short_preview`, `test_wrong_call_ends_with_2`, `test_delete` |
| `test_alte_eintraege_raeumt_das_naechste_schreiben_weg`, `test_hoechstzahl`, `test_nochmal_vertont_einen_eintrag_neu`, `test_nochmal_ohne_passenden_eintrag`, `test_nochmal_bei_stummem_geraet`, `test_hook_sagt_dem_dienst_dass_er_selbst_merkt`, `test_nochmal_liest_die_einstellungsdatei` | `test_old_entries_are_cleared_by_the_next_write`, `test_maximum`, `test_replay_renders_an_entry_anew`, `test_replay_without_matching_entry`, `test_replay_on_a_muted_device`, `test_hook_tells_the_service_that_it_notes_itself`, `test_replay_reads_the_settings_file` |
| locals of the history tests: `pfad`, `argumente`, `eingabe`, `eintrag`, `datei`, `transkript`, `hinweis`, `frage`, `jetzt`, `lang`, `liste`, `neu`, `mitte`, `alt`, `teil`, `kennungen`, `konfig`, `verlauf` | `path`, `arguments`, `payload`, `entry`, `file`, `transcript`, `notice`, `question`, `now`, `long`, `listing`, `new`, `middle`, `old`, `part`, `ids`, `config`, `history` |
| speech marker (since v0.33.0): `ZAUN3`, `MARKEN_FAELLE` (case names translated word by word, `voicemill` becomes `stimmwerk`), `Marke.test_faelle`, `test_marken_in_sprechen_md_sind_beispiele`; locals `antwort`, `gesprochen`, `erkannt`, `block`, subtest `fall` | `FENCE3`, `MARKER_CASES`, `Marker.test_cases`, `test_markers_in_speak_md_are_examples`; `reply`, `spoken`, `recognized`, `block`, `case` |
| class `Zugangsdaten` (since v0.32.0): `test_treffer`, `test_deutsche_saetze_gehen_durch` | `Credentials`: `test_hits`, `test_ordinary_sentences_pass` (English sentences that check the same) |
| class `Abbruch` (since v0.33.0): `_satz(fehler, text)`, `test_limit_mit_uhrzeit`, `test_limit_ohne_uhrzeit_und_andere_fehler`; locals `erwartet`, `limit` | `Abort`: `_sentence(error, text)`, `test_limit_with_time`, `test_limit_without_time_and_other_errors`; `expected`, `limit` |
| in `Vorgaben` (since v0.35.0): `test_stumm_dauern_der_app`; locals `einheit`, `minuten` | `test_mute_durations_of_the_app`; `unit`, `minutes` |
| constant `FARBE` (since v0.32.0, question `Welche Farbe?`, options `Rot (Empfohlen)`, `Blau`) | `COLOR` (`Which color?`, `Red (Recommended)`, `Blue`) |
| in `Hook` (since v0.32.0 and v0.33.0): `test_vorrang_nur_mit_festem_satz`, `test_kein_vorrang_im_weg_ueber_liefern`, `_warten(ereignis, werkzeug, werte, *eintraege, aufruf_da)`, `test_marke_noch_nicht_im_transkript_klingt_mit_der_notification`, `test_frage_wartet_auf_den_aufruf_im_transkript`, `test_frage_mit_nummerierten_optionen`, `test_frage_mehrfachauswahl_und_weitere_fragen`, `test_frage_ohne_lesbare_optionen_nennt_das_fenster`, `test_frage_zu_lang_oder_kaputt_spricht_festen_satz`, `test_frage_mit_zugangsdaten_spricht_festen_satz`, `test_plan_freigeben`, `test_frage_bei_anderem_werkzeug_stumm`, `test_frage_ohne_gespraechsmodus_stumm`, `test_frage_spricht_zuerst_die_offene_marke` | `test_priority_only_with_a_fixed_sentence`, `test_no_priority_on_the_way_over_deliver`, `_wait(event, tool, values, *entries, call_there)`, `test_marker_not_yet_in_the_transcript_sounds_with_the_notification`, `test_question_waits_for_the_call_in_the_transcript`, `test_question_with_numbered_options`, `test_question_multi_select_and_more_questions`, `test_question_without_readable_options_names_the_window`, `test_question_too_long_or_broken_speaks_a_fixed_sentence`, `test_question_with_credentials_speaks_a_fixed_sentence`, `test_plan_approve`, `test_question_for_another_tool_silent`, `test_question_without_conversation_mode_silent`, `test_question_speaks_the_open_marker_first` |
| `test_nach_der_frage_schweigen_freigabe_und_notification`, `test_neue_eingabe_hebt_die_ansage_auf`, `test_alte_ansage_haelt_notification_nicht_auf`, `test_freigabe_mit_beschreibung_ohne_befehl`, `test_freigabe_je_werkzeug`, `test_freigabe_beschreibung_mit_zugangsdaten_bleibt_weg`, `test_freigabe_ohne_gespraechsmodus_stumm`, `test_marke_mit_zugangsdaten_wird_verworfen`, `test_offene_marke_mit_zugangsdaten_bleibt_still` | `test_after_the_question_approval_and_notification_stay_silent`, `test_new_input_lifts_the_announcement`, `test_old_announcement_does_not_hold_up_notification`, `test_approval_with_description_without_command`, `test_approval_per_tool`, `test_approval_description_with_credentials_stays_out`, `test_approval_without_conversation_mode_silent`, `test_marker_with_credentials_is_dropped`, `test_open_marker_with_credentials_stays_silent` |
| `test_marke_nur_als_beispiel_spricht_den_ersatzsatz_mit_eigener_zeile`, `_abbruch(sitzung, fehler, text, transcript)`, `test_abbruch_spricht_den_satz_nie_den_fehlertext`, `test_abbruch_ohne_gespraechsmodus_still_mit_zeile`, `test_abbruch_spricht_zuerst_eine_offene_marke`, `test_abbruch_einmal_je_konto_oder_sitzung` | `test_marker_only_as_an_example_speaks_the_fallback_with_its_own_line`, `_abort(session, error, text, transcript)`, `test_abort_speaks_the_sentence_never_the_error_text`, `test_abort_without_conversation_mode_silent_with_a_line`, `test_abort_speaks_an_open_marker_first`, `test_abort_once_per_account_or_session` |
| locals of the new `Hook` tests: `starten`, `gerufen`, `werkzeug`, `werte`, `satz`, `beginn`, `marke`, `argument`, `limit`, `sitzung` | `start`, `called`, `tool`, `values`, `sentence`, `begin`, `marker`, `argument`, `limit`, `session` |
| in `SperreAmPlayer` (since v0.34.0): `test_abgelaufene_frist_spielt_und_raeumt_auf`, `test_laufende_oder_kaputte_frist_bleibt_stumm`, `test_fern_stumm_lesen_nennt_beginn_und_frist`; locals `stumm`, `inhalt`, `still` | `test_expired_deadline_plays_and_clears_away`, `test_running_or_broken_deadline_stays_muted`, `test_remote_mute_read_names_start_and_deadline`; `mute`, `content`, `silent` |
| in `Stummschalter` (since v0.34.0 and v0.35.0): `_zeilen(ort)`, `_taste_lauf(*dauer)`, `_taste(*dauer)`, `test_taste_mit_dauer_schaltet_immer_stumm`, `test_taste_mit_unverstandener_dauer_schaltet_nichts`, `test_frist_auf_allen_geraeten`, `test_unverstandene_dauer_schaltet_trotzdem`, `test_standarddauer_nur_aus_der_einstellungsdatei`, `test_abgelaufene_frist_gilt_als_laut`; locals `vorher`, `conf`, `beginn`, `frist`, `satz`; values `bitte`, `bald` | `_lines(place)`, `_key_run(*duration)`, `_key(*duration)`, `test_key_with_duration_always_mutes`, `test_key_with_duration_not_understood_switches_nothing`, `test_deadline_on_all_devices`, `test_duration_not_understood_mutes_anyway`, `test_default_duration_only_from_the_settings_file`, `test_expired_deadline_counts_as_unmuted`; `previous`, `conf`, `start`, `deadline`, `sentence`; `please`, `soon` |
| class `Dauer` (since v0.34.0): `_bis(text, jetzt)`, `test_dauern`, `test_uhrzeiten`, `test_unverstaendlich_zu_kurz_oder_zu_lang`, `test_morgen_ueber_die_zeitumstellung`, `test_bis_text_mit_datum`, `test_eingabe`, `test_dauer_fuer_die_einstellung`; `self.jetzt`, locals `alt`, `zurueck()`, `rest` | `Duration`: `_until(text, now)`, `test_durations`, `test_times_of_day`, `test_not_understood_too_short_or_too_long`, `test_tomorrow_over_the_clock_change`, `test_until_text_with_date`, `test_input`, `test_duration_for_the_setting`; `self.now`, `old`, `restore()`, `rest` (durations and times in the English words of the parser, see the glossary of `claude_speak.py`) |
| class `StummLesen` (since v0.34.0): `test_ohne_datei_laut`, `test_ohne_frist_oder_kaputt_stumm`, `test_abgelaufen_laut_und_aufgeraeumt`, `test_neues_stumm_beim_aufraeumen_kommt_zurueck`; `self.stumm`, temp prefix `stummlesen` | `MuteRead`: `test_without_file_unmuted`, `test_without_deadline_or_broken_muted`, `test_expired_unmuted_and_cleared_away`, `test_new_mute_while_clearing_away_comes_back`; `self.mute`, `muteread` |
| in `Pruefen` (since v0.34.0): `test_stumm_mit_frist`, `test_stumm_dauer_aus_der_datei_und_anderswo`; ssh fake target `abgelaufen`, local `praefix` | `test_mute_with_deadline`, `test_mute_duration_from_the_file_and_elsewhere`; `expired`, `prefix` |
| in `Einrichtung` (since v0.33.0 and v0.34.0): `test_stopfailure_bekommt_das_praefix_des_stop_hooks_und_fremdes_bleibt`, `test_einstellen_prueft_die_stumm_dauer`; locals `abbruch`, `frage`, `freigabe`, `schutz`, `aufruf`, `gruppen` | `test_stopfailure_gets_the_prefix_of_the_stop_hook_and_foreign_stays`, `test_set_checks_the_mute_duration`; `abort`, `question`, `approval`, `guard`, `call`, `groups` |
| since v0.36.0: `SperreAmPlayer._gespielt_mit(lautstaerke, teile)`, `test_lautstaerke_macht_den_ton_leiser_und_schreibt_ihn_unveraendert_mit`, `test_ohne_oder_mit_kaputter_lautstaerke_bleibt_der_ton_gleich`, `test_lautstaerke_null_ist_still`; `Pruefen.test_leiser_ist_ein_hinweis` | `LockAtPlayer._played_with(volume, parts)`, `test_volume_makes_the_sound_quieter_and_records_it_unchanged`, `test_without_or_with_broken_volume_the_sound_stays_the_same`, `test_volume_zero_is_silent`; `Check.test_quieter_is_a_notice` |
| class `Lautstaerke`: `_aufruf()`, `test_setzen_lesen_und_100_loescht`, `test_falscher_wert_schreibt_nichts`, `test_lesen_wie_der_halter`, `test_app_nennt_dieselbe_datei` | `Volume`: `_call()`, `test_set_read_and_100_deletes`, `test_wrong_value_writes_nothing`, `test_read_as_the_holder`, `test_app_names_the_same_file` |
| class `Mikrofon` (since v0.37.0): `_aufruf()`, `_zeile(ziel, status, lauf)`, `test_an_aus_und_lesen`, `test_an_lehnt_ab_wo_die_abfrage_nicht_geht`, `test_moeglich_nur_unter_macos`, `test_ausnahmen_gelten_nur_aus_der_datei`, `test_pruefen_mit_laufendem_dienst`, `test_pruefen_ohne_dienst_fragt_mikrofon_py`, `test_app_nennt_dieselbe_datei`, `test_pruefen_wo_es_nicht_wirkt` | `Microphone`: `_call()`, `_line(target, status, run)`, `test_on_off_and_read`, `test_on_refuses_where_the_query_does_not_work`, `test_possible_only_on_macos`, `test_exceptions_apply_only_from_the_file`, `test_check_with_running_service`, `test_check_without_service_asks_microphone_py`, `test_app_names_the_same_file`, `test_check_where_it_does_not_work` |
| class `ProjektStumm` (since v0.38.0): `_ssh(rumpf)`, `_env()`, `_hook(ereignis, eingabe, *argumente, env)`, `_aufruf()`, `_stop(ordner, text, env)`, `_verlauf()`; attribute `protokoll`; variable `SSH_PROTOKOLL` of the fake ssh | `ProjectMute`: `_ssh(body)`, `_env()`, `_hook(event, payload, *arguments, env)`, `_call()`, `_stop(dir, text, env)`, `_history()`; `log_file`; `SSH_LOG` |
| `test_schluessel_fuer_ordner_und_ansage`, `test_schalten_lesen_und_frist`, `test_unlesbare_datei_heisst_nichts_stumm`, `test_gleichzeitige_schreiber_verlieren_keine_zeile`, `test_stop_schweigt_im_stummen_projekt_und_merkt_die_marke`, `test_rueckfragen_tragen_nie_das_merkmal`, `test_fernbetrieb_schickt_das_merkmal_als_env`, `test_stumm_rc_vermerkt_den_verlauf`, `test_stumm_rc_ueber_liefern_vermerkt_den_verlauf` | `test_key_for_directory_and_announcement`, `test_switch_read_and_deadline`, `test_unreadable_file_means_nothing_muted`, `test_simultaneous_writers_lose_no_line`, `test_stop_stays_silent_in_a_muted_project_and_notes_the_marker`, `test_questions_never_carry_the_mark`, `test_remote_mode_sends_the_mark_as_env`, `test_muted_rc_notes_the_history`, `test_muted_rc_over_deliver_notes_the_history` |
| `test_prompt_schaltet_das_projekt_der_sitzung`, `test_prompt_im_fernbetrieb_schaltet_dort`, `test_projekte_liste`, `test_alle_laut_raeumt_eine_unlesbare_datei_weg`, `test_fehler_von_dort_mit_grund`, `test_unterbefehle`, `test_unterbefehle_im_fernbetrieb`, `test_pruefen_nennt_stumme_projekte` | `test_prompt_switches_the_project_of_the_session`, `test_prompt_in_remote_mode_switches_there`, `test_projects_list`, `test_all_unmute_clears_away_an_unreadable_file`, `test_error_from_there_with_reason`, `test_subcommands`, `test_subcommands_in_remote_mode`, `test_check_names_muted_projects` |
| locals of the new tests: `ton`, `roh`, `gespielt`, `bereit`, `frei`, `aufrufe`, `geerbt`, `transkript`, `laeufe`, `zuletzt`, `fern`, `texte`, `meldung`; sample projects `notizen`, `andere`, `anderes`, `alt`, `fern`, `kaputt` | `sound`, `raw`, `played`, `ready`, `free`, `calls`, `inherited`, `transcript`, `runs`, `last`, `remote`, `texts`, `message`; `notes`, `others`, `other`, `old`, `remote`, `broken` |
| since v0.41.0: `ZITAT_FAELLE`, `ZITAT_EXTRA` (cases `zitat-am-ende`, `tab-am-ende`, `text-in-der-zeile`, `ueber-codeblock`), `HOERBAR_FAELLE` | `QUOTE_CASES`, `QUOTE_EXTRA` (`quote-at-end`, `tab-at-end`, `text-in-the-line`, `over-code-block`), `AUDIBLE_CASES` |
| `Marke.test_zitatzeile`; class `Hoerbar`: `test_faelle`, `test_lange_antwort_mit_dauer_und_rest` | `Marker.test_quote_line`; `Audible`: `test_cases`, `test_long_answer_with_duration_and_rest` |
| `Hook.test_sprechen_ganz_geht_an_claude_und_aendert_den_modus_nicht`, `test_sprechen_ganz_blockt_wenn_niemand_hoerte` | `test_speak_full_goes_to_claude_and_does_not_change_the_mode`, `test_speak_full_blocks_when_nobody_heard` |
| `Verlauf.test_stop_merkt_die_ganze_antwort`, `test_ohne_ganze_antwort_kein_merkmal`, `test_lange_antwort_gekuerzt_gespeichert`, `test_nochmal_ganz_liest_die_aufbereitete_antwort`, `test_nochmal_ganz_ohne_antwort_ueberspringt_nicht`, `test_nochmal_ganz_bei_leerem_verlauf_und_stumm`, `test_zug_von_sprechen_ganz_merkt_keine_antwort`, `test_verlauf_ergaenzen_nur_passender_eintrag` | `History.test_stop_notes_the_whole_answer`, `test_without_whole_answer_no_mark`, `test_long_answer_stored_shortened`, `test_replay_full_reads_the_prepared_answer`, `test_replay_full_without_answer_does_not_skip`, `test_replay_full_with_empty_history_and_muted`, `test_turn_of_speak_full_notes_no_answer`, `test_history_complete_only_matching_entry` |
| class `Anzeige` (`ANTWORT`, `schalter`, `_lauf()`, `_eingabe()`): `test_zeigt_die_marke_als_zitatzeile`, `test_bleibt_still`, `test_schalter`; `Einrichtung.test_anzeige_nur_mit_option` | `Display` (`REPLY`, `switch`, `_run()`, `_payload()`): `test_shows_the_marker_as_a_quote_line`, `test_stays_silent`, `test_switch`; `Setup.test_display_only_with_option` |
| class `Shortcuts` (`modul`, `quellen`, `da`); class `Daempfen` (`ordner`, `_aufruf()`, `mit_sicherung()`): `test_an_aus_und_lesen`, `test_nur_unter_macos`, `test_staerke_setzen_und_lesen`, `test_gleiche_lesart_wie_daempfen_py`, `test_pruefen`, `test_aus_stellt_zurueck_wenn_keine_wache_laeuft`, `test_kurzbefehle`, `test_sicherung_in_pruefen_auch_ohne_schalter`, `test_app_nennt_dieselben_dateien` | `Shortcuts` (`module`, `sources`, `present`); `Duck` (`dir`, `_call()`, `with_backup()`): `test_on_off_and_read`, `test_only_on_macos`, `test_level_set_and_read`, `test_same_reading_as_duck_py`, `test_check`, `test_off_restores_when_no_watch_runs`, `test_shortcuts`, `test_backup_in_check_also_without_switch`, `test_app_names_the_same_files` |
| locals of the new tests: `stelle`, `angezeigt`, `erwartet`, `satz`, `bloecke`, `eintrag`, `gezeigt`, `lauf`, `ausgabe`, `stumm`, `vermerke`, `felder`, `befehl`, `daten`, `echt`, `attrappe`, `wache`, `soundsource`, `da`, `an`, `aufrufe`, `falsch`, `vorgabe`, `kennung`, `jetzt` | `position`, `displayed`, `expected`, `sentence`, `blocks`, `entry`, `shown`, `run`, `output`, `mute`, `notes`, `fields`, `command`, `data`, `real`, `fake`, `watch`, `soundsource`, `present`, `on`, `calls`, `invalid`, `default`, `identity`, `now` |
| since v0.42.0, v0.43.0: `Hook.test_fester_teil`, `test_fest_nur_an_das_eigene_sprechen_sh`, `_ketten()`, `test_kette_der_freigabe_mit_kennung_im_aufruf`, `test_kette_nur_bei_einer_uebergabe`, `test_freigabe_eines_subagenten_wartet_nicht`, `test_freigabe_ohne_aufruf_beim_subagenten_wartet` | `test_fixed_part`, `test_fixed_only_to_its_own_speak_sh`, `_chains()`, `test_chain_of_the_approval_with_the_id_in_the_call`, `test_chain_only_with_a_handover`, `test_approval_of_a_subagent_does_not_wait`, `test_approval_without_the_call_at_the_subagent_waits` |
| `Geraetewahl._ketten()`, `_teil(teil)`, `test_kette_hier_mit_kennung_beim_dienst`, `test_kette_beim_liefern`, `test_kette_meldet_fehler_des_aufrufs`, `test_kette_auch_wenn_abspielen_beim_warten_beendet_wird`; variables of the fake `sprechen.sh` `KETTE_DATEI`, `SPRECHEN_RC` | `DeviceChoice._chains()`, `_part(part)`, `test_chain_here_with_the_id_at_the_service`, `test_chain_when_delivering`, `test_chain_reports_an_error_of_the_call`, `test_chain_even_when_play_is_ended_while_waiting`; `CHAIN_FILE`, `SPEAK_RC` |
| class `Vorrat` (`_aufruf()`, `test_an_aus`, `test_leeren_und_letzte`, `test_dienst_und_app_nennen_dasselbe`; `ordner`) | `Stock` (`_call()`, `test_on_off`, `test_clear_and_last`, `test_service_and_app_name_the_same`; `dir`) |
| locals and sample values (since v0.42.0, v0.43.0): `satz`, `fest`, `gerufen`, `befehle`, `entfernt`, `kette_datei`, `werte`, `zeile`, `reihe`, `kennung`, `ordner`, `aufruf`, `fremd`, `beginn`, `marke`, `sperre`, `namen`, `kennung` (Swift text); `Merkwort`/`merkwort-verzeichnis`, `Liste das Merkwort auf`, `Dateien auflisten`, `Prüfe das`, `Ich lösche gleich.`, `Erst das.`, `Etwas tun.`, `Claude fragt: Welche Farbe?`, `Ganz normale Antwort.`, `Teil.`, `weg` (invalid action), `sitzung/subagents`, temp prefix `vorrat` | `sentence`, `fixed`, `called`, `commands`, `remote`, `chain_file`, `values`, `line`, `row`, `ident`, `dir`, `call`, `foreign`, `begin`, `marker`, `lock`, `names`, `identity`; `keyword`/`keyword-directory`, `List the keyword`, `List the files`, `Check this`, `I am about to delete.`, `First this.`, `Do something.`, `Claude asks: Which color?`, `Quite an ordinary answer.`, `Part.`, `away`, `session/subagents`, `stock` |
| since v0.46.0: `Hook._lauf()` locals `teile`, `kopf`; attribute `self.abloesen` | `Hook._run()`: `parts`, `head`; `self.supersede` |
| since v0.46.0: `test_abloesen_je_ereignis`, `test_abloesen_nur_an_das_eigene_sprechen_sh` | `test_supersede_per_event`, `test_supersede_only_to_the_own_speak_sh` |
| locals there: `vorher`, `nachher`, `werte`, `wert`, `ereignis`, `gerufen`, `aufrufen()`, `gerechnet`, `rechen_befehl()`, `starten`; sample values `Dateien zeigen`, `Halt nach dem Aufbau des Befehls`, the name of the other device | `before`, `after`, `values`, `value`, `event`, `called`, `invoke()`, `computed`, `compute_command()`, `start`; `Show files`, `Stop after building the command`, `laptop` (neutral example instead of a device name) |
| `ProjektStumm.test_mit_merkmal…` (v0.46.0 part): locals `vorn`, `hinten`, `ms` | `front`, `back`, `ms` |
| class `Ausgabe` (since v0.47.0): `test_zeile_in_pruefen`, `test_generationen_ruecken_auf`, `test_wer_die_sperre_nicht_bekommt_kuerzt_nicht`, `test_protokollieren_kuerzt_vorher`; temp prefix `ausgabe` | `Output`: `test_line_in_check`, `test_generations_move_up`, `test_who_does_not_get_the_lock_does_not_rotate`, `test_log_line_rotates_first`; `output` |
| locals of `Ausgabe`: `seit`, `anders`, `hinweis`, `inhalt`, `dateien`, `sperre`, `ordner`; sample contents `jetzt`, `eins`, `drei`, `lang`, `alt`, `neu`; directory `stimmwerk` | `since`, `other`, `notice`, `content`, `files`, `lock`, `dir`; `now..`, `one`, `three`, `long`, `old`, `new`; `voicemill` |
| since v0.48.0, `Geraetewahl`: variable `SCHLAF_<gerät>` of the fake ssh (local `schlaf`), `_waehlen(**env)`, `test_frisch_benutzt_gilt_sofort`, `test_ohne_frische_eingabe_wartet_auf_alle`, `test_verfehlt_wenn_der_nachzuegler_kuerzer_unbenutzt_ist`, `test_sprechen_leerlauf_begrenzt_auch_den_kurzschluss`, `test_abgeschaltet_wartet_auf_alle`, `test_frist_beendet_was_nicht_antwortet`, `test_kette_nennt_die_art_der_wahl`; locals `protokoll`, `beginn`, `geraet`, `dauer`, `zeilen`, `text` | `DeviceChoice`: `SLEEP_<device>` (`delay`), `_choose(**env)`, `test_freshly_used_applies_immediately`, `test_without_fresh_input_waits_for_all`, `test_missed_if_the_straggler_is_unused_for_less_time`, `test_speak_idle_also_limits_the_shortcut`, `test_turned_off_waits_for_all`, `test_deadline_ends_what_does_not_answer`, `test_chain_names_the_kind_of_choice`; `log`, `begin`, `device`, `duration`, `lines`, `text`; the search text `nachgereicht` becomes `Device choice late`, since `late` alone could match other lines |
| since v0.49.0, `Hook`: `test_lange_frage_nennt_ihr_thema`, `test_lange_frage_ohne_thema`, `test_grenze_der_frage_wie_in_sprechen_md`, `test_thema_mit_zugangsdaten_spricht_festen_satz`; locals `werte`, `grenze`, `text`; sample question `Lang ` × 30 | `test_long_question_names_its_topic`, `test_long_question_without_topic`, `test_limit_of_the_question_as_in_speak_md`, `test_topic_with_credentials_speaks_fixed_sentence`; `values`, `limit`, `text`; `Long ` × 30 |
| case `mit-stimme` in `MARKEN_FAELLE` and `ZITAT_FAELLE` (since v0.51.0); `test_stimme_vor_dem_doppelpunkt`, `test_private_stimme_je_projekt`, `test_marke_waehlt_eine_stimme_des_projekts`, `test_marke_vor_rueckfrage_waehlt_die_stimme` | `with-voice`; `test_voice_in_front_of_the_colon`, `test_private_voice_per_project`, `test_marker_chooses_a_voice_of_the_project`, `test_marker_before_a_question_chooses_the_voice` |
| class `Zwischensatz` (since v0.51.0): `MARKE`, `TEXT`, `_eingabe()`, `_lauf()`, `_aufruf()`, `_verlauf()`, `_transkript()` | `InterimSentence`: `MARKER`, `TEXT`, `_payload()`, `_run()`, `_call()`, `_history()`, `_transcript()` |
| `Zwischensatz`: `test_die_marken_verwechseln_sich_nicht`, `test_welche_marke_zaehlt`, `test_im_terminal_entscheidet_das_transkript`, `test_anzeige_startet_den_zwischensatz`, `test_anzeige_startet_nichts_ohne_anlass`, `test_anzeige_zeigt_ihn_als_zitatzeile`, `test_bleibt_still`, `test_stumm_nur_in_den_verlauf`, `test_stop_spricht_danach_wie_immer`, `test_variablen_vor_dem_stop_hook_gelten`, `test_veraltet`, `test_abspielen_laesst_einen_veralteten_weg`, `test_geliefert_kommt_der_zeitpunkt_als_umgebung`, `test_regeln_nur_mit_hook`, `test_ganz_uebergeht_ihn`, `test_frist_wie_im_dienst` | `test_the_markers_are_not_confused`, `test_which_marker_counts`, `test_in_the_terminal_the_transcript_decides`, `test_display_starts_the_interim_sentence`, `test_display_starts_nothing_without_a_reason`, `test_display_shows_it_as_a_quote_line`, `test_stays_silent`, `test_muted_only_into_the_history`, `test_stop_speaks_afterwards_as_always`, `test_variables_in_front_of_the_stop_hook_apply`, `test_outdated`, `test_play_drops_an_outdated_one`, `test_delivered_the_point_in_time_comes_as_environment`, `test_rules_only_with_the_hook`, `test_full_passes_over_it`, `test_limit_as_in_the_service` |
| class `Solo` (since v0.51.0): `self.solo`, `_prompt()`; `test_dazu_heraus_und_gemeinsame_frist`, `test_leser_nimmt_die_spaeteste_frist_und_abgelaufenes_gilt_nicht`, `test_unlesbar_heisst_kein_solo`, `test_schweigt_nur_mit_projekt_ausserhalb_der_liste`, `test_dazu_nimmt_aus_der_stummliste_und_stumm_gewinnt`, `test_jede_ansage_eines_anderen_projekts_schweigt`, `test_zwischensatz_schweigt_mit_eintrag`, `test_ohne_projekt_klingt_es`, `test_fernbetrieb_schickt_die_herkunft_und_prueft_dort` | `Solo`: `self.solo`, `_prompt()`; `test_add_remove_and_shared_deadline`, `test_reader_takes_the_latest_deadline_and_expired_does_not_apply`, `test_unreadable_means_no_solo`, `test_silences_only_with_a_project_outside_the_list`, `test_add_takes_out_of_the_muted_list_and_muted_wins`, `test_every_announcement_of_another_project_stays_silent`, `test_interim_sentence_stays_silent_with_an_entry`, `test_without_a_project_it_sounds`, `test_remote_mode_sends_the_origin_and_checks_there` |
| `Solo`: `test_solo_rc_vermerkt_den_verlauf`, `test_solo_rc_ueber_liefern_vermerkt_den_verlauf`, `test_prompt_schaltet_solo`, `test_prompt_im_fernbetrieb_schaltet_dort`, `test_unterbefehle`, `test_unterbefehle_im_fernbetrieb`, `test_gleichzeitige_schreiber_verlieren_keine_zeile`, `test_projekte_liste`, `test_nochmal_ganz_uebergeht_stille_solo_eintraege`, `test_pruefen_nennt_solo` | `test_solo_rc_notes_the_history`, `test_solo_rc_over_deliver_notes_the_history`, `test_prompt_switches_solo`, `test_prompt_in_remote_mode_switches_there`, `test_subcommands`, `test_subcommands_in_remote_mode`, `test_simultaneous_writers_lose_no_line`, `test_projects_list`, `test_replay_full_passes_over_silent_solo_entries`, `test_check_names_solo` |
| since v0.52.0: `Solo.test_marke_mit_zugangsdaten_steht_auch_nicht_als_ganze_antwort_im_verlauf`; sample `Passwort: Sommer2026!` | `test_marker_with_credentials_is_not_in_the_history_as_full_reply_either`; `Password: Summer2026!` |
| since v0.54.0: module helpers `_zeit(versatz)`, `_aufruf(kennung, werkzeug, werte, versatz)`, `_antwort(kennung, versatz)`; `Hook._warten(…, **weitere)`, `self.optionen`, local `beobachten` | `_moment(offset)`, `_call(ident, tool, values, offset)`, `_reply(ident, offset)`; `Hook._wait(…, **extra)`, `self.options`, `watch` |
| class `ErgebnisDesAufrufs` (since v0.54.0): `WERTE`, `datei`, `zustand`, `start`, `_suche(*eintraege, warten, **weitere)`, `nachtragen()`; sample IDs `toolu_neu`, `toolu_alt`, `toolu_haupt` | `ResultOfTheCall`: `VALUES`, `file`, `state`, `start`, `_search(*entries, wait, **extra)`, `add_later()`; `toolu_new`, `toolu_old`, `toolu_main` |
| `ErgebnisDesAufrufs`: `test_ein_aufruf_gehoert_zu_einer_freigabe`, `test_ohne_vermerk_keine_kennung`, `test_genau_ein_offener_aufruf`, `test_im_zweifel_keiner`, `test_kopie_einer_anfrage_ist_kein_ergebnis`, `test_wartet_auf_den_neuen_trotz_eines_frueheren`, `test_transkript_des_subagenten`, `test_konstante_schaltet_ab`, `test_optionen_nur_mit_beiden_angaben`, `test_nur_an_das_eigene_sprechen_sh` | `test_one_call_belongs_to_one_approval`, `test_without_a_note_no_id`, `test_exactly_one_open_call`, `test_in_doubt_none`, `test_copy_of_a_request_is_no_result`, `test_waits_for_the_new_one_despite_an_earlier_one`, `test_transcript_of_the_subagent`, `test_constant_turns_it_off`, `test_options_only_with_both_values`, `test_only_to_the_own_speak_sh` |
| `Hook` (since v0.54.0): `test_rueckfrage_nennt_dem_dienst_ihren_aufruf`, `test_freigabe_nennt_dem_dienst_ihren_aufruf`, `test_freigabe_nach_einer_marke_klingt_zu_ende`, `test_freigabe_mit_altem_gleichem_aufruf_wartet_nur_kurz`, `test_freigabe_ohne_lesbares_transkript_wartet_nicht` | `test_question_names_its_call_to_the_service`, `test_approval_names_its_call_to_the_service`, `test_approval_after_a_marker_sounds_to_the_end`, `test_approval_with_an_old_identical_call_waits_only_briefly`, `test_approval_without_a_readable_transcript_does_not_wait` |
| cases of `HOERBAR_FAELLE` (since v0.56.0): `kommentar-nur-erwaehnt`, `kommentar-im-codeblock`, `zugangsdaten-inline-code`, `…-inline-code-passwort`, `…-maskiert`, `…-fett`, `…-ueberschrift`, `…-liste`, `…-tabelle-inline-code`, `commit-und-langer-pfad-bleiben` | cases of `AUDIBLE_CASES`: `comment-only-mentioned`, `comment-in-the-code-block`, `credentials-inline-code`, `…-inline-code-password`, `…-escaped`, `…-bold`, `…-heading`, `…-list`, `…-table-inline-code`, `commit-and-long-path-stay` |
| since v0.56.0: `Vorgaben.test_werte_wie_im_dienst`; `DateiOhneMlx.test_verlangt_den_ganzen_ton`; `Einstellungsdatei._wiedergabe()`, `test_gescheiterte_uebergabe_steht_im_protokoll`, `test_zeitlimit_ohne_befehlszeile_im_protokoll`; `Geraetewahl.test_ungueltiges_sprechen_leerlauf_wird_gemeldet`; since v0.57.0 `Ausgabe.test_haengendes_core_audio` | `Defaults.test_values_as_in_the_service`; `FileWithoutMlx.test_demands_the_whole_sound`; `SettingsFile._playback()`, `test_failed_handover_stands_in_the_log`, `test_time_limit_without_the_command_line_in_the_log`; `DeviceChoice.test_invalid_speak_idle_is_reported`; `Output.test_hanging_core_audio` |
| `Einrichtung` (since v0.56.0): `_im_prozess()`, `test_einstellen_prueft_lauter_und_leerlauf`, `test_pruefen_meldet_werte_die_nicht_gelten`, `test_schreibt_claude_code_dazwischen_bleibt_dessen_fassung`, `test_gleichzeitige_einrichtungen_verlieren_nichts`, `test_gleichzeitiges_einstellen_verliert_keine_zeile`, `test_haengende_sperre_haelt_nicht_ewig_auf`; locals `fremd`, `echt`, `vorher`, `sicherungen`, `laeufe`, `ausgaben`, `halter` | `Setup`: `_in_process()`, `test_set_checks_louder_and_idle`, `test_check_reports_values_that_do_not_apply`, `test_if_claude_code_writes_in_between_its_version_stays`, `test_simultaneous_setups_lose_nothing`, `test_simultaneous_set_loses_no_line`, `test_hanging_lock_does_not_hold_up_forever`; `foreign`, `real`, `previous`, `backups`, `runs`, `outputs`, `holder` |
| since v0.58.0: `ErgebnisDesAufrufs.test_nachreichen_nur_mit_kennung`, `test_nachsuche_liest_nur_was_wuchs`; `Hook.test_freigabe_klingt_vor_ihrem_aufruf_und_reicht_ihn_nach`; locals `zwei`, `uhr`, `lesen`, `kopf`, `ziel`, `hook_zeile`, `danach`, script `kurz.py` | `ResultOfTheCall.test_supplying_only_with_an_id`, `test_later_search_reads_only_what_grew`; `Hook.test_approval_sounds_before_its_call_and_supplies_it_later`; `two`, `clock`, `read`, `header`, `target`, `hook_line`, `after`, `short.py` |
| since v0.59.0: class `AusredenSchalter` (`datei`, `_aufruf()`, `_zeile(status, ziel, windows, python, geraete)`, inner `lauf()`): `test_an_aus_und_lesen`, `test_nicht_schreibbar_ist_ein_fehler`, `test_durch_main_mit_eigenem_home`, `test_pruefen_bei_an`, `test_pruefen_bei_aus`, `test_dienst_und_app_nennen_dieselbe_datei`; word `weg`, local `lage` | `LetFinishSwitch` (`file`, `_call()`, `_line(status, target, windows, python, devices)`, `run()`): `test_on_off_and_read`, `test_not_writable_is_an_error`, `test_through_main_with_its_own_home`, `test_check_when_on`, `test_check_when_off`, `test_service_and_app_name_the_same_file`; `gone`, `case` |
| since v0.62.0: `ohne_kennung(aufruf)` | `without_id(call)` |
| since v0.60.1, `Hook`: `test_halbes_emoji_macht_nichts_stumm`, `test_halbes_emoji_im_aufruf_wird_im_transkript_gefunden`; `Zwischensatz`: `test_halbes_emoji_im_zwischensatz`; locals `halb`, `ganz` | `test_half_an_emoji_silences_nothing`, `test_half_an_emoji_in_the_call_is_found_in_the_transcript`; `InterimSentence`: `test_half_an_emoji_in_the_interim_sentence`; `half`, `whole` |
| since v0.60.1, `Einrichtung`: `test_falscher_unterbefehl_wird_berichtigt`, `test_falscher_unterbefehl_neben_dem_richtigen`, `test_falscher_unterbefehl_in_fremdem_befehl_ist_ein_konflikt`, `test_umstellen_berichtigt_den_unterbefehl`, `test_schutz_findet_python_ohne_pfad_im_suchpfad`, `test_eintragen_zweimal_ergibt_einen_eintrag`; locals `falsch`, `richtig`, `suchpfad`, `mit`, `ohne`, `gruppen`, `befehle` | `Setup`: `test_wrong_subcommand_is_corrected`, `test_wrong_subcommand_next_to_the_right_one`, `test_wrong_subcommand_in_a_foreign_command_is_a_conflict`, `test_switch_corrects_the_subcommand`, `test_guard_finds_python_without_a_path_in_the_search_path`, `test_registering_twice_gives_one_entry`; `wrong`, `right`, `search_path`, `with_it`, `without`, `groups`, `commands` |
| class `Pause` (since v0.62.0): `self.zustand`, `_dienst(rumpf)`, `_programm(name, rumpf)`, `_python()`, `_pausiert(feld, pid)`, `_lieferung(player, ssh, erwartet)`; `test_taste_pause_reicht_satz_und_ablehnung_weiter`, `test_antwort_traegt_ihre_kennung`, `test_nochmal_und_nachhoeren_warten_auf_das_ende`, `test_pause_zaehlt_nicht_zur_obergrenze`, `test_verfallene_lieferung_gilt_als_verpasst`, `test_player_ohne_kopfhoerer_gilt_als_verpasst`, `test_dienst_ohne_kopfhoerer_ist_kein_abbruch`; program `stiller` | `Pause`: `self.state`, `_service(body)`, `_program(name, body)`, `_python()`, `_paused(field, pid)`, `_delivery(player, ssh, expected)`; `test_key_pause_passes_on_sentence_and_refusal`, `test_answer_carries_its_id`, `test_replay_and_missed_wait_for_the_end`, `test_pause_does_not_count_towards_the_limit`, `test_expired_delivery_counts_as_missed`, `test_player_without_headphones_counts_as_missed`, `test_service_without_headphones_is_no_abort`; `silent` |
| class `Nachhoeren` (since v0.62.0): `self.ergebnis`, `self.warten`, `_verpasst(sitzung, text, vor, still, gemerkt)`, `_still()`, `_liste()`, `_gesprochen()`, `_bis(bedingung, meldung)`, `_zu_ende()`, `_log()` | `Missed`: `self.result`, `self.wait`, `_missed(session, text, ago, silent, noted)`, `_silent()`, `_list()`, `_spoken()`, `_until(condition, message)`, `_to_the_end()`, `_log()` |
| tests of `Nachhoeren`: `test_liste_nimmt_je_sitzung_nur_die_verpasste_letzte_antwort`, `test_stille_projekte_bleiben_aus_und_zaehlen`, `test_leer_ist_nicht_unlesbar`, `test_spielt_der_reihe_nach_und_leert_den_vermerk`, `test_ohne_ton_oder_abgebrochen_bleibt_es_verpasst`, `test_stopp_beendet_den_ganzen_lauf`, `test_stopp_zwischen_zwei_eintraegen`, `test_scheitert_der_vermerk_wiederholt_sich_nichts`, `test_stummes_projekt_beim_rechner_haelt_den_lauf_nicht_auf`, `test_laenger_als_die_frist_eines_hooks`, `test_eingabe_startet_und_behaelt_das_eigene_verpasste`, `test_stumm_oder_schon_im_gang_startet_nichts`, `test_ueber_einen_player_auf_einem_anderen_geraet` | `test_list_takes_per_session_only_the_missed_last_answer`, `test_silent_projects_stay_out_and_count`, `test_empty_is_not_unreadable`, `test_plays_in_order_and_empties_the_note`, `test_without_sound_or_aborted_it_stays_missed`, `test_stop_ends_the_whole_run`, `test_stop_between_two_entries`, `test_if_the_note_fails_nothing_repeats`, `test_muted_project_at_the_computer_does_not_hold_up_the_run`, `test_longer_than_the_deadline_of_a_hook`, `test_input_starts_and_keeps_the_own_missed_one`, `test_muted_or_already_running_starts_nothing`, `test_over_a_player_on_another_device` |
| class `HalterMitKopfhoerer` (since v0.62.0): `PRUEFER`, `self.da`, `self.gespielt`, `_geraet(hoerer)`, `_halter(ton, haengt)`, `_still()`, `_spielt_und_haengt()`; `test_spielt_an_das_gepruefte_geraet_gebunden`, `test_ohne_schalter_der_gewohnte_player`, `test_im_zweifel_still`, `test_ohne_gebundenen_player_still`, `test_geprueft_wird_noch_einmal_nach_dem_warten`, `test_ohne_kopfhoerer_wartet_er_nicht_auf_die_sperre`, `test_geraet_verschwindet_mitten_im_satz`, `test_stopp_beendet_auch_einen_haengenden_player`; file `ungebunden` | `HolderWithHeadphones`: `CHECKER`, `self.there`, `self.played`, `_device(headphones)`, `_holder(sound, hangs)`, `_silent()`, `_plays_and_hangs()`; `test_plays_bound_to_the_checked_device`, `test_without_the_switch_the_usual_player`, `test_silent_when_in_doubt`, `test_without_a_bound_player_silent`, `test_checked_once_more_after_the_waiting`, `test_without_headphones_it_does_not_wait_for_the_lock`, `test_device_disappears_in_the_middle_of_the_sentence`, `test_stop_also_ends_a_hanging_player`; `unbound` |
| class `NurKopfhoerer` (since v0.62.0): `_lesen()`, device `Kiste`; `test_an_aus_und_lesen`, `test_geraet_bestaetigen_und_vergessen`, `test_nur_unter_macos`, `test_dieselben_namen_wie_kopfhoerer_py`, `test_nochmal_verlauf_und_nachhoeren_sagen_warum`, `test_pruefen` | `HeadphonesOnly`: `_read()`, `Box`; `test_on_off_and_read`, `test_confirm_a_device_and_forget_it`, `test_only_on_macos`, `test_same_names_as_headphones_py`, `test_replay_history_and_missed_say_why`, `test_check` |
| since v0.62.1: helper `einrichtung()`; `Verlauf.test_marke_mit_zugangsdaten_kommt_nicht_in_den_verlauf`; `Zwischensatz.test_zwischensatz_schreibt_seine_zeile_der_kette`; local `geheim` | `hook_setup()`; `History.test_marker_with_credentials_does_not_go_into_the_history`; `InterimSentence.test_interim_sentence_writes_its_line_of_the_chain`; `secret` |
| class `EinrichtungAlsModul` (since v0.62.1): `HOOKS`, `_lauf()`, `_lokale(tabelle)`, inner `geladen()`; `test_kein_lokaler_name_verdeckt_einen_der_datei`, `test_zugriffe_auf_das_hook_skript`, `test_kein_hook_laedt_die_einrichtung`, `test_aufruf_isoliert_und_ueber_einen_link`, `test_ohne_modul_ein_satz_und_die_hooks_laufen` | `SetupAsModule`: `HOOKS`, `_run()`, `_locals(table)`, `loaded()`; `test_no_local_name_hides_one_of_the_file`, `test_accesses_to_the_hook_script`, `test_no_hook_loads_the_setup`, `test_call_isolated_and_over_a_link`, `test_without_the_module_a_sentence_and_the_hooks_run` |
| `Nachhoeren`, since v0.63.0: `_ab()`, `_ab_im_prozess(spielen, ab, bis)`, `self.start`; `test_ab_spielt_alles_ab_der_stelle_auch_gehoertes`, `test_ab_laesst_zwischensaetze_und_ansagen_aus`, `test_ab_erkennt_was_der_hook_wirklich_ansagt`, `test_ab_laesst_stille_projekte_aus_und_nennt_die_zahl`, `test_ab_ohne_etwas_zu_spielen_ist_exit_1`, `test_ab_falscher_aufruf_und_unbekannter_eintrag`, `test_ab_endet_beim_neuesten_eintrag_des_starts`, `test_ab_stopp_zwischen_zwei_eintraegen`, `test_ab_projekt_nach_einem_ausgelassenen`, `test_ab_schreibt_nur_eintraege_mit_vermerk_neu` | `Missed`: `_since()`, `_since_in_process(play, start, until)`, `self.start`; `test_since_plays_everything_from_the_point_also_what_was_heard`, `test_since_leaves_out_interim_sentences_and_announcements`, `test_since_recognizes_what_the_hook_really_announces`, `test_since_leaves_out_silent_projects_and_names_the_number`, `test_since_without_anything_to_play_is_exit_1`, `test_since_wrong_call_and_unknown_entry`, `test_since_ends_at_the_newest_entry_of_the_start`, `test_since_stop_between_two_entries`, `test_since_project_after_one_left_out`, `test_since_rewrites_only_entries_with_a_note` |
| `Stummschalter`, since v0.65.0: `_befehl(*argumente)`, `_nur_in_der_datei()`; `test_taste_laut_kennt_die_geraete_der_einstellungsdatei`, `test_taste_laut_nimmt_keine_angabe`, `test_taste_scheitert_wenn_dieses_geraet_nicht_folgt`, `test_taste_haelt_den_naechsten_druck_nicht_fuer_ein_scheitern`, `test_taste_kennt_den_rechner_aus_settings_json`, `test_taste_gelingt_auch_wenn_ein_anderes_geraet_schlaeft`; locals `vorher`, `dort`, `ort`; in `Vorgaben` `grenzen` | `_command(*arguments)`, `_only_in_the_file()`; `test_key_unmute_knows_the_devices_of_the_settings_file`, `test_key_unmute_takes_no_argument`, `test_key_fails_when_this_device_does_not_follow`, `test_key_does_not_take_the_next_press_for_a_failure`, `test_key_knows_the_computer_from_settings_json`, `test_key_succeeds_even_when_another_device_sleeps`; `previous`, `there`, `place`; `limits` |
| `Ansage.test_anderer_name_aus_sprechen_namen`, `Vorgaben.test_mitgelieferte_ernste_aufnahme_vollstaendig`, `Hook.test_anderer_name_laesst_die_stimme_am_ordner`, `ProjektStumm.test_anderer_name_gilt_auch_beim_stummschalten`; case `tonfall` of `ZITAT_EXTRA` | `test_other_name_from_speak_names`, `test_included_serious_recording_complete`, `test_other_name_leaves_the_voice_with_the_folder`, `test_other_name_also_applies_when_muting`; `tone` |
| `ErgebnisDesAufrufs` (since v0.66.1): `_ergebnis_vor(kennung, ms, **weitere)`, `test_vor_dem_hook_abgelehnt`, `test_neben_einem_abgelehnten_sucht_der_hook_nach_dem_offenen` (inner `nachtragen()`, `warten`), `test_abgelehnter_einer_anderen_freigabe_zaehlt_nicht`, `test_abgelehnte_freigabe_bleibt_still`, `test_vorlauf_wie_im_dienst`, `test_transkript_eines_subagenten_im_workflow` (inner `ablegen()`, `laeufe`), `test_gleicher_aufruf_eines_anderen_subagenten` | `_result_before(ident, ms, **extra)`, `test_rejected_before_the_hook`, `test_next_to_a_rejected_one_the_hook_searches_for_the_open_one` (`add_later()`, `pause`), `test_rejected_one_of_another_approval_does_not_count`, `test_rejected_approval_stays_silent`, `test_lead_as_in_the_service`, `test_transcript_of_a_subagent_in_a_workflow` (`put()`, `runs`), `test_identical_call_of_another_subagent` |
| `Stummschalter.test_taste_beendet_bei_stumm_zuerst_markierten_text`, `Einrichtung.test_pruefen_trennt_unlesbar_von_nichts_eingetragen` | `MuteSwitch.test_key_ends_selected_text_first_when_muted`, `Setup.test_check_tells_unreadable_from_nothing_registered` |

### Word list for local names and helpers

Locals, parameters and private test helpers follow this list. One German word, one English
word; where a German word has two meanings, both are listed with their context.

| German | English | | German | English |
|---|---|---|---|---|
| abbruch | abort | | laeufe | runs |
| ablauf | sequence | | lauf | run |
| absatz | paragraph | | laufen | run |
| absatzende | paragraph_end | | laufend | running |
| abspielen | play | | laut (switch) | unmute |
| abweichung | mismatch | | lauter | louder |
| aktiv | active | | leerlauf | idle |
| aktuell | current | | leise | quiet |
| alt | old | | lesen | read |
| anfang | start (in `rules()`: begin, because `start` is the parameter there) | | leser | reader |
| anfrage | request | | letzter | last |
| anhang | attachment | | liefern | deliver |
| ansage | announcement | | links | left |
| antwort | reply | | logdatei | log_file |
| argumente | arguments | | marke | marker |
| atem | breath | | maskiert | escaped |
| aufruf | call | | melden | report |
| aufrufe | calls | | meldung | message |
| aufrufen | invoke | | meldungen | messages |
| aufrufer | caller | | modul | module |
| auftraege | jobs | | modus | mode |
| auftrag | job | | muster | pattern |
| aus (mode value) | off | | nachricht | msg |
| aus (stdout of a run) | out | | neu | new |
| ausgabe | output | | nummer | number |
| ausgelassen | skipped | | obergrenze | upper_limit |
| basis | base | | offen | open_quote |
| befehl | command | | ordner | dir |
| befehle | commands | | ort | place |
| befunde | findings | | orte | places |
| beginn | begin (in `qwen_gguf.probe()`: start) | | pfad | path |
| bereich | area | | plattform | platform |
| dabei | involved | | praefix | prefix |
| datei | file | | praefixe | prefixes |
| dateien | files | | probleme | problems |
| daten | data | | protokoll (file, log) | log_file |
| dauer | duration | | Protokoll (class, socket) | Protocol |
| davor | before | | prozess | process |
| dienst | service | | prozesse | processes |
| eigen, eigene, eigener | own | | puffer | buffer |
| eingabe (hook input) | payload | | quelle | source |
| eingang | received | | rechnen | compute |
| eingetragen | registered | | rechts | right |
| eintrag | entry | | runde | round |
| eintraege | entries | | saetze | sentences |
| eltern | parent | | satz | sentence |
| empfangen | receive | | schalter | switch |
| ende | end | | seit | since |
| entfernt | remote | | seite | page |
| ereignis | event | | sekunden | seconds |
| ereignisse | events | | sitzung | session |
| ergebnis | result | | skript | script |
| erreicht | reached | | sonst | else_current |
| erster_ton | first_audio | | sperre | lock |
| erstes | first | | spieler | player_proc |
| erwartet | expected | | spricht | speaking |
| faden | worker | | stille | silent |
| faeden | workers | | stimme | voice |
| fehler | error | | stimmen | voices |
| fehlt | missing | | stopp | stop |
| feld | field | | stoppwort | stop_word |
| fertig | done | | strom | stream |
| frist | deadline | | stueck | chunk |
| fremd | foreign | | stuecke | chunks |
| gefunden | found | | stufe | level |
| geraet | device | | stumm (switch) | mute |
| | | | stumm (device without answer in `check`) | silent_one |
| geraete | devices | | teil | part |
| gesetzt | recorded | | teile | parts |
| gespielt | played | | ton | sound |
| gesprochen | spoken | | treffer | hits |
| gestartet | started | | typ | expected_type |
| getroffen | hit | | umgebung | environment |
| gewartet | waited | | unterbefehl | subcommand |
| gleich | equals | | verlauf | history |
| gnade | grace | | vorbei | over |
| grenze | limit | | vorgabe | default |
| gruppe | group | | vorher | previous |
| gruppen | groups | | vorspann | preamble |
| haengend | hung | | warten | wait |
| halter | holder | | wartend | queued |
| herkunft | origin | | wartende | queued_found |
| hier | here | | wartet | waiting |
| hinweis | notice | | weitere | extra |
| hinweise | notices | | wert | value |
| inhalt | content | | werte | values |
| ist | actual | | woerter, worte | words |
| kandidat, kandidaten | candidate, candidates | | wort | word |
| keines | none_reached | | zeichen | char |
| kette | chain | | zeile | line |
| kind | child | | zeilen | lines |
| kontext | context | | zeit | moment |
| kopf | header | | ziel | target |
| kuerzel | acronyms | | zitat | quote |
| kurz | short | | zusammen | merged |
| sprechen (test helper) | speak | | zusatz | suffix |
| | | | zustand | state |
| | | | zweiter | second |
| von, bis (parameters of `rules()`) | start, until | | | |
| falsch (not a pair, in `voice_pairs()`) | invalid | | projekt | project |
| frage, rueckfrage | question | | rumpf | body |
| grund | reason | | standard | default |
| kopie | copy | | texte | texts |
| lokal | local | | vorhanden | available |
| paare | pairs | | zug | turn |
| summe (sum, in `breath.py`) | total | | summe (checksum, in `qwen_gguf.py`) | digest |

## Rewritten, not translated

Places in Stimmwerk `v0.67.0` that depend on German and get English replacements instead of a
translation. Line numbers refer to the upstream file at the tag.

| Upstream place | What it does | English replacement |
|---|---|---|
| `werkzeuge/hoerfassung.py:109` `_ORD` | German ordinal stems | English ordinals (`first` … `thirty-first`) |
| `hoerfassung.py:117` `_ADVERB` | `Erstens` … `Zehntens` for numbered list items | `First` … `Tenth` |
| `hoerfassung.py:119` `_MONTHS` | German month names | English month names |
| `hoerfassung.py:127-129` `_DATIVE`, `_NOMINATIVE` | case endings of ordinals | dropped: English ordinals do not inflect |
| `hoerfassung.py:140` `_ABBREVIATIONS` | `z. B.`, `vgl.`, `§`-style legal abbreviations | English abbreviations: `e.g.`, `i.e.`, `cf.`, `etc.`, `vs.`, `approx.` (also capitalized), `Dr.`, `Prof.`, `Mr.`, `Mrs.`, `No.`, `p.`/`pp.`, `ch.`, `fig.`, `vol.`, `ed.`, `et al.`; `§` becomes `section` |
| `hoerfassung.py:212-218` `_SPELL`, `_QWEN_NO_SPELL` | acronyms espeak read as words | English list of acronyms the voice reads as words but should spell; starts with `IT` and `US`, not yet checked by listening, and grows from listening tests |
| `hoerfassung.py:223` `_EXPAND` | German compound abbreviations and law codes | English expansions found in the sample texts (`U.S.` and units such as `TWh`); `EUR 50` becomes `50 euros` (amount first, as spoken); German law codes dropped |
| `hoerfassung.py:278-303` `_ESPEAK_EXPAND`, `_QWEN_EXPAND` | Piper phonetic spellings | dropped with the Piper branch |
| `hoerfassung.py:313-396` gender rules | generic masculine | dropped: English has no gender star forms |
| `hoerfassung.py:399-448` `_PHRASES`, `_ANGLICISMS`, `_STEMS` | English terms respelled for espeak | dropped with the Piper branch |
| `hoerfassung.py:453` `_HEADING_RE` | heading start `[A-ZÄÖÜ„"]` | `[A-Z"“]` |
| `hoerfassung.py:454` `_BACK_MATTER_RE` | `Glossar` alone or with up to 60 more characters without a sentence end (since v0.56.0), `Literaturverzeichnis`, … | `Glossary` in the same way (`Glossary of Terms` counts, `Glossary terms help with reading.` does not), `Bibliography`, `References`, `Index`, `List of Abbreviations`, `Works Cited`, `Table of Cases` |
| `hoerfassung.py:816` `_chapter_title()` (since v0.56.0) | title starts with `[A-ZÄÖÜ]` | `[A-Z]` |
| `hoerfassung.py:825` docstring of `_main_part()`, `tests/test_hoerfassung.py:151-155` (since v0.56.0) | a sentence that looks like a first chapter: `1 Million Euro …` | `1 May 1950 was …`, a date in British order; English writes `1 million` in lower case |
| `pdf_zu_text.py:246-250`, `tests/test_hoerfassung.py:328-341` (since v0.56.0) | message when Tesseract fails: missing German data, `brew install tesseract-lang`, `apt install tesseract-ocr-deu` | `English comes with tesseract, other languages with brew install tesseract-lang (Linux: apt install tesseract-ocr-<language>)`; the fake in the test fails for `eng` |
| `tests/test_hoerfassung.py:72-378` (since v0.56.0) | German sample pages (harbor, archive, `Abkürzungsverzeichnis`, `3,7 %`) | English sample pages (`List of Abbreviations`, `3.7 %`); the word counts in the messages follow the English sentences (7 and 13 instead of 6 and 11) |
| `hoerfassung.py:473` `_sogenannt()` | ending of `sog.` | dropped: `so-called` does not inflect |
| `hoerfassung.py:483` `_date()` | `25.05.2018` to `25. Mai 2018` | ISO `2018-05-25` to `May 25, 2018`; slashed dates stay, they are ambiguous between US and UK order |
| `hoerfassung.py:490` `_ordinals()` | ordinals before months and after articles | `May 3` and `3 May` read as `May third`, `the third of May`; `3rd edition` to `third edition` |
| `hoerfassung.py:528` `_ROMAN_AFTER` | Roman numerals after `Anhang`, `Kapitel`, … | after `Annex`, `Appendix`, `Chapter`, `Part`, `Volume`, `Book`, `Title`, `Section`, `Class`, `Phase`, `Stage`, `Act`, `World War`; `München` and `Artikel N` dropped |
| `hoerfassung.py:558` `_arrows()` | `→` as `zu`, `also`, `Daraus folgt:` | `to`, `so`, `It follows:` |
| `hoerfassung.py:568` `speakable()` | German rules (`Abs.`, `S.`, `ff.`, `bis`, `oder`, `Strich`, `hoch`, `bedeutet`, `plus`, `und`, `Euro`) | English rules (`p.`, `ff.` as `and following`, ranges with `to`, `or`, `slash`, `to the power of`, `means`, `plus`, `and`, `euros`, `dollars`) |
| `hoerfassung.py:657` `_list_marker()` | `Erstens:`, `Nummer n:`, `Ziffer`, `Buchstabe`; `(?!Jh\.)` keeps `19. Jh.` from becoming a list item | `First:`, `Number n:`, `Item`, `Letter`; the `Jh.` exception dropped, English writes `19th c.` without a period after the number |
| `hoerfassung.py:673-699` `_item_end()`, `_terminate()` | conjunctions `und`, `oder`, `sowie`, `beziehungsweise` | `and`, `or`, `as well as`, `respectively` |
| `hoerfassung.py:746-805` English quote handling | drops English quotes in German text | dropped: in English text there is nothing foreign to drop |
| `hoerfassung.py:459` `_CAPTION_RE` (since v0.56.0) | captions `Abbildung`, `Tabelle` with a colon or a title after the number, class `[^a-zäöüß\s]` | `Figure`, `Table`, class `[^a-z\s]`: `Figure 3: …` and `Figure 5 Flow` are captions, `Figure 3 shows` is running text |
| `hoerfassung.py:921`, `pdf_zu_text.py:908` | margin note marker `[Randnotiz: …]` | `[Margin note: …]` |
| `hoerfassung.py:949`, `:955` | `Kapitel`, `Abschnitt`, `Stichwort:` | `Chapter`, `Section`, `Note:` |
| `hoerfassung.py:983` | OCR language `deu` | `eng` |
| `hoerfassung.py:1036` | output suffix `_hoerfassung.txt` | `_readaloud.txt` |
| `pdf_zu_text.py:289` `_PAGE_NUMBER_RE` | `Seite`, `von` beside `Page`, `of` | `Page`, `of` only |
| `pdf_zu_text.py:312` `_COORDINATING` | German conjunctions after a hyphen (`Rechts- und`) | `and`, `or`, `nor`, `to`, `as`, `than`, `versus`, `vs`, `vs.` |
| `pdf_zu_text.py:854` `_NOTE_FUNCTION_WORDS` | German function words | English function words (`and`, `or`, `the`, `of`, `for`, `in`, `with`, …) |
| `pdf_zu_text.py:1085` | page markers `[Seite N]`, `[PDF-Seite N]` | `[Page N]`, `[PDF page N]`; `readaloud.py` splits on the English markers |
| `pdf_zu_text.py:189`, `:1097` | install hint `apt install tesseract-ocr-deu` (German OCR data) | `apt install tesseract-ocr`, which brings the English data along |
| `werkzeuge/pruefen.py:25` `WPM_ROH` | 125 words per minute, measured on German | kept at 125 until measured on English (Phase 4) |
| `werkzeuge/pruefen.py:46-67` | German report lines, tempo with a decimal comma, `[A-ZÄÖÜ]` in the acronym pattern, `Nummer 19: Jh.` | English report lines, tempo with a decimal point, `[A-Z]`, `Number 19: c.` |
| `hoerfassung.py:132` `ordinal(n, ending)` | ordinal with a case ending | `ordinal(n, written)`: the word from `_ORD`, else the written form unchanged |
| `hoerfassung.py:785-805` `_drop_english_quotes()` | besides dropping quotes it capitalizes every sentence start | the capitalization stays as `_sentence_case()`; the dropping is gone |
| `werkzeuge/qwen.py:345,377` | `lang_code="german"` | `lang_code="english"` |
| `werkzeuge/sprechdienst.py:1172` sentence split | no split after `digit.` (German ordinals: `am 26. November`) | no split after common English abbreviations (`Mr.`, `Mrs.`, `Ms.`, `Dr.`, `St.`, `No.`, `vs.`, `e.g.`, `i.e.`); English ordinals have no period |
| `integrationen/claude-code/claude_sprechen.py:335-351` | headings and preambles quoted from `sprechen.md` | the English headings of `speak.md` |
| `claude_sprechen.py:381-503` `HINWEISE`, `RUECKFRAGE`, `ERSATZ` | spoken notices | `Claude is waiting for your approval.`, `Claude is waiting for your input.`, `Claude has a question for you.`, `Done, the answer is in the text.` |
| `claude_sprechen.py:521-522` `MARKE` | reads `sprechen` and, since v0.19.1, `speak`, the marker of voicemill | mirrored: reads `speak` and `sprechen`, the marker of Stimmwerk; the comment says the measurement (20 of 52) was taken in the opposite direction |
| `claude_sprechen.py:558` `STOPPWORTE` | `psst`, `pst`, `still`, `ruhe` | `shh`, `shush`, `hush`, `quiet` |
| `claude_sprechen.py:1596` `ansage()` | `Aus <Projekt>.` | `From <Project>.` |
| `claude_sprechen.py:3056-3062`, `:6678` | replies of the mute switch and stop word | English sentences |
| `hook_einrichtung.py:726` | `Hinweis`/`Hinweise` plural | `notice`/`notices` |
| `hook_einrichtung.py:227-273` `_ausgabe_pruefen()` (since v0.47.0); `tests/test_claude_code.py:5525`, `:5530`, `:5555-5556` | lines of the check area `Ausgabe`: `Tonausgabe gestört seit …: N lokale Aufträge in Folge ohne Ton …`, `zuletzt ein Auftrag ohne Ton …`, `Tonausgabe ok, PortAudio N-mal neu gestartet (siehe Protokoll)`, `PortAudio hing beim Neustart …`, and the assertions on them | `Audio output failing since …: N local jobs in a row without sound …`, `last job without sound …`, `Audio output ok, PortAudio restarts: N (see the log)`, `PortAudio hung at its restart …`; restart hint `speak.sh --quit restarts the service` |
| `claude_sprechen.py:591`, `:747`, `hook_einrichtung.py:651`, `:1122` | `Stimmwerk.app` in the app path and the player messages; `Stimmwerk läuft aus …` | `voicemill.app`; `voicemill runs from …, first drag the app into the Applications folder` |
| `hook_einrichtung.py:827` `pruefwert()` | salt bytes `b"leer"`, `b"datei\0"` | `b"empty"`, `b"file\0"`; the check value is only compared within one installation |
| `hook_einrichtung.py:117` `_seit()` | mute time as `%d.%m. %H:%M` (German date order, no year) | `%Y-%m-%d %H:%M` (ISO, unambiguous in English) |
| `hook_einrichtung.py:89-92` `PORT_SKRIPT`, `:492-495` | path of the hook script of voicemill; `auch voicemill ist eingetragen …` | mirrored: `ORIGINAL_SCRIPT` with the path of the hook script of Stimmwerk; `Stimmwerk is registered too …`; the test asserts the mirrored sentence and a path of Stimmwerk |
| `hook_einrichtung.py:942` comment `vor v0.21.0` | version in which the guard came | `before v0.3.0`, the voicemill release that ported it |
| `integrationen/claude-code/sprechen.md:88-215` | rules for spoken German (`Du-Ansprache`, numbers as spoken German, `Täg`) | rules for spoken English; the rule "write by ear where the voice reads German" is dropped, "Always in German" (since v0.64.0) becomes "Always in English" |
| `stimmen/*.txt` | German reference texts | English reference texts (Phase 4) |
| `tests/beispiel_pdf.py` | German sample script | English sample script with the English cases |
| `tests/erwartet/*.txt` | expected German output | regenerated from the English sample |
| tests asserting German strings (`test_claude_code.py`, `test_sprechdienst.py`) | `Aus Notizen.`, `Fertig, …`, stop words, `Gesprächsmodus: stumm hier …`, check output, markers before a question (`Version null Komma fünfzehn ist draußen.`), messages of `datei` (`Kein Rechner zum Rechnen`, `Kein Ton von`, since v0.24.0), messages of `einrichten.sh` in `test_linux.py` | English strings from the replacements above (`Version zero point fifteen is out.`, `No computer to compute`, `No sound from`), the English messages of `setup.sh` |
| all scripts and docs | German messages, help texts, comments | English |
| `app/Quellen/Stimmwerk/Texte.swift:7-466` | menu, messages and setup window, sample sentence | English texts of the same length and tone; sample sentence `This is how voicemill sounds when Claude answers.`; `Lokale deutsche Sprachausgabe` becomes `Local English speech output`, `/sprechen` becomes `/speak`, `vorlesen.sh` becomes `narrate.sh` |
| `app/Quellen/Stimmwerk/Kern.swift:49` | `LANG` default `de_DE.UTF-8` | `en_US.UTF-8` |
| `app/Quellen/Stimmwerk/Einrichtung.swift:159`, `:188` | conflict recognized by `andere Installation` (text of `eintragen`); `Command /sprechen` | `other installation` (text of `register`); `Command /speak` |
| `app/Quellen/Stimmwerk/Menue.swift:1407` | levels shown as `FEHLER: `, `Hinweis: ` | `ERROR: `, `Notice: ` as in `check` |
| `tests/test_zeiten.py:25-39`, `:60-70` | sample texts `Eins.`, `Zwei.`, `Erster Satz. Zweiter Satz.`, `Dritter Satz.` | `One.`, `Two.`, `First sentence. Second sentence.`, `Third sentence.` |
| `app/Info.plist:6` | `CFBundleDevelopmentRegion` `de` | `en` |
| `app/signieren.sh:9` | version example `0.19.1-dirty` instead of `0.20.0` | `0.2.0-dirty` instead of `0.3.0` |
| `werkzeuge/modelle.py` messages | `Keine Verbindung zu Hugging Face …`, `Zu wenig Platz …`, `… wird schon geladen.` | `No connection to Hugging Face …`, `Too little space …`, `… is already being loaded.`; the tests assert the English sentences |
| `app/Quellen/Stimmwerk/Texte.swift:209-215` `tempoZahl()`, `tempoEintrag()` | tempo with a decimal comma (`1,10 (Standard)`, since v0.30.0 also in the title `Tempo: 1,00`) | decimal point (`1.10 (default)`, `Tempo: 1.00`); `Identity.tempoValues` keeps the values as `set` writes them, as upstream |
| `app/Quellen/Stimmwerk/Menue.swift:1061` comment `Ein Kern vor v0.28.0` | version that brought `gilt` | `A core before v0.6.0`, the voicemill release that ports it |
| `tests/test_claude_code.py:544` | README line starts with `- \`<name>\`: „` (German opening quote) | `- \`<name>\`: "` as in the English README |
| `tests/test_atem.py:134-149` | error messages matched by `Länge`, `zusammenhängend`, `hinaus`, `Schlüssel` | `length`, `contiguous`, `beyond`, `keys`, words of the English messages in `breath.py` |
| `tests/atem_referenz.py:86` comment `atem.py in v0.26.0` | last version with the PyTorch rebuild | `breath.py in v0.5.0`, the last voicemill release with it |
| `claude_sprechen.py:4506` `_wann()` | history time as `%d.%m. %H:%M` when not from today | `%m/%d %H:%M` (American order, no month names, so independent of the locale); `test_list_newest_first_with_count_and_short_preview` asserts it |
| `claude_sprechen.py:4824`, `:4841`, `:4846` | `Einträge gelöscht.`, `Der Verlauf ist leer.`, `(nicht gespielt)` | `entries deleted.`, `The history is empty.`, `(not played)`; the tests and `Texts.notPlayed` match them |
| `claude_sprechen.py` `STILL_STUMM`, `STILL_KEIN_GERAET`, `VERLAUF_QUELLE` | values `stumm`, `kein-geraet`, `verlauf` in the history files | `muted`, `no-device`, `history` |
| `werkzeuge/sprechdienst.py:510` `ANSAGE_PROJEKT` | project from the announcement `Aus <Projekt>.` | `From (.+?)\.?`, the announcement of `claude_speak.py` |
| `werkzeuge/qwen_gguf.py:78` `SPRACHE` | `"german"` for `clone()` | `"english"` |
| `qwen_gguf.py:90-94` `PROBE_SAETZE` | three German sentences of the conversation mode for the probe | three English sentences of the same kind and length |
| `qwen_gguf.py:99`, `:340-347` `FERNBETRIEB`, `einordnen()` | German ratings of the measured factor | English sentences; `test_rate` asserts `fluently`, `pauses`, `Not recommended` |
| `werkzeuge/qwen3_tts_gguf/` | comments, docstrings, messages and identifiers that Stimmwerk added in German to the adopted code (`DATEIEN`, `ELTERN_TAKT`, `STILLSTAND_FRIST`, `abbruch`, `Abgebrochen`, `_abbrechbar`, `schritte`, `eltern`, `dateien`, `namen`) | English (`FILES`, `PARENT_TICK`, `STALL_LIMIT`, `abort`, `Aborted`, `_abortable`, `steps`, `parent`, `files`, `names`); the Chinese comments of the original stay |
| `tests/test_windows.py` | German strings (`Hallo Welt.`, `Größe.`, `flüssig`, `Fernbetrieb`, `modelle.py laden`) | `Hello world.`, `Café.` (still not ASCII), `fluently`, `remote mode`, `models.py load` |
| `claude_sprechen.py:360-370` `STUMM_*` | words of the mute duration (`für`, `bis`, `morgen`, `uhr`, `eine`, `halbe stunde`, `minuten`, `stunden`) | `for`, `until`, `tomorrow`, `o'clock`, `an`, `half an hour`, `minutes`, `hours` plus `mins`, `hr`, `hrs`; `MUTE_ONE` stays a single word as upstream, so `an hour` counts and `a minute` does not; times stay on the 24-hour clock and a decimal comma (`1,5h`) is still accepted, as upstream; `compare_structure.py` reports the tuples of other length as one unit |
| `claude_sprechen.py:2959` `_bis_text()`, `Texte.swift:80` `stummBis()`, `:39` `ausgabeGestoert()` (since v0.47.0) | end of the deadline with a date as `%d.%m.` (`dd.MM.`) | `%m/%d` (`MM/dd`), as `_when()` |
| `claude_sprechen.py:2993`, `:3087` | messages of `stumm_schalten()` (`bis 17:30`, the duration not understood) and of `taste-stumm` | English sentences (`until 17:30`, `I did not understand the duration …`, `key-mute: "…" is not a duration`) |
| `claude_sprechen.py:395-419`, `:5309`, `:5358` | announcements of a question and an approval (`Claude fragt:`, `Erstens` … `Viertens`, `empfohlen`, `Dazu kommt eine weitere Frage`, `Claude wartet auf deine Freigabe für einen Befehl`) | `Claude asks:`, `First` … `Fourth`, `recommended`, `There is one more question in the window.`, `Claude is waiting for your approval for a command`; `RECOMMENDED` mirrored: matches `(Recommended)` and `(Empfohlen)` |
| `claude_sprechen.py:425-453`, `:5429-5468` `ABBRUCH_*`, `LIMIT_NAME`, `ZAHLWOERTER`, `ZEHNER`, `_zahlwort()`, `_limit_satz()`; since v0.44.0 `MONATE`, `_ordnungszahl()` | fixed sentences of an abort; time of the limit as spoken German on the 24-hour clock (`dreiundzwanzig Uhr vierzig`, `ein Uhr`); the day of the weekly limit as a German ordinal (`am achtzehnten Dezember`) | English sentences; the time stays on the 12-hour clock of the message (`eleven forty PM`, `one PM`, minutes below ten as `oh five`), English number words with a hyphen (`twenty-one`); the day after the month (`on December eighteenth at two PM`), `_ordinal()` with the English exceptions (`first`, `second`, `third`, `fifth`, `eighth`, `ninth`, `twelfth`, `twentieth`, `thirty-first`) instead of the German ones; `compare_structure.py` reports `_number_word`, `_ordinal` and `_limit_sentence` as different, not yet checked by listening |
| `app/Quellen/Stimmwerk/Texte.swift:19-36`, `:98-143`, `:186`, `:284-294` | status line with project and microphone pause, menu "Projekte", `(Projekt stumm)`, volume and microphone texts | English texts of the same length and tone (`Service is speaking: Notes`, `Paused, microphone in use by zoom.us`, `Projects (1 muted)`, `A click mutes for`, `until 15:40`, `4 min. ago`, `(project muted)`, `Pause for microphone`); `projectUntil()` cuts `Mute ` off `muteUntil()` as upstream cuts `Stumm ` |
| `claude_sprechen.py:3202-3207` `projekt_satz()`, `:3266`, `:3284-3582`, `:6617` | sentences after switching a project, messages of `projekte`, `projekt-stumm`, `projekt-laut` (`Gesprächsmodus: … wieder laut.`, `kennt {was} noch nicht`, `Aufruf: …`, `und N weitere`) | English sentences (`Conversation mode: … unmuted again.`, `does not know {what} yet`, `Usage: …`, `and N more`) |
| `claude_sprechen.py:3639`, `:3776`, `hook_einrichtung.py:70-365`, `:674`, `:693` | output of `lautstaerke` and `mikrofon`, lines `Mikrofon`, `Lautstärke` and muted projects in `pruefen` | English sentences (`Volume 40 %`, `Pause while the microphone is busy on`, `Pause on, microphone free`, `the voice plays here at 0 %, so silent`, `Project <name> until …`) |
| `claude_sprechen.py:724` `PROJEKT_WORT` | `projekt` after `stumm`/`laut` | `project` after `mute`/`unmute` |
| `tests/test_claude_code.py:7677` | `ansage(…)[4:-1]` cuts `Aus ` and the period | `announcement(…)[5:-1]`, `From ` has five characters; `compare_structure.py` reports `test_key_for_directory_and_announcement` as different |
| `integrationen/claude-code/README.md:511` | hook `vor v0.38.0` | `before v0.9.0`, the voicemill release that ports it |
| `claude_sprechen.py:4551-4558` `_ABKUERZUNGEN`, `_ABKUERZUNGEN_SATZENDE`, `_ZAHLWORT`; `:4674` `[A-ZÄÖÜ]` | German abbreviations spelled out for `nochmal --ganz` (`z. B.`, `d. h.`, `usw.`), number words of the duration | `e.g.`, `i.e.`, `vs.`, `approx.`, `incl.`, `cf.`, `esp.`, `resp.` (8, as upstream), at sentence end `etc.` and `et al.` (2, as upstream); `one` … `six`; `[A-Z]` |
| `claude_sprechen.py:4548`, `:4749`, `:658-662` `HOERBAR_*` | table signs `ja`, `nein`, `Achtung`; task items `erledigt:`/`offen:`; fixed sentences of the version for listening | `yes`, `no`, `warning`; `done:`/`open:`; `There is a code block in the text.`, `There is a table with {} rows in the text.`, `A paragraph is left out.`, `The rest is in the text.`, `The whole answer, about {} minutes.` |
| `claude_sprechen.py:4435-4461` `ganz_sperre()`, `:4851`, `:4930-4943` | sentences of `/sprechen ganz` when nobody hears, history list line, messages of `nochmal --ganz` | `Conversation mode: Codex does not have /speak full yet …`, `… it is off in this session …`, `… file mode has no /speak full …`, `… this device is muted …`, `… this project is muted until …, /speak unmute project lifts it.`; `+ whole answer in the history, replay --full N reads it out`; `The history is empty`, `only the short version`, `nothing to read out` |
| `claude_sprechen.py:3692-3723`, `:3996-4129`, `hook_einrichtung.py:276-319`, `:709-711` | messages of `marke`, `daempfen`, `daempfen kurzbefehle`, `daempfung` and the lines `Dämpfen`, `Marke` in `pruefen` | `Speech marker in apps shown`, `Duck other sounds on`, `Other sounds while speaking at N %`, `rests in this version`, `SoundSource is not running`, `the Mac app ducks through SoundSource`, `no watch runs`; areas `Ducking`, `Marker`; since v0.44.0 the reasons of `_soundsource_rests()` (`as long as live activities for Shortcuts are on`, `there is no switch for live activities of Shortcuts on this Mac`, `Until then voicemill does not set up the shortcuts`) |
| `claude_sprechen.py:4529` comment on `hoerfassung.py` | measured misreadings `Kohd`, `Artikel Danach`, chains of `oder` | marked as measured on Stimmwerk, applied in sense to `readaloud.py` |
| `sprechen.md:64-88`, `:159-171` | section `## Bei \`ganz\``, rules `### Wenn es auf dich ankommt` | `## With \`full\``, `### When it is up to you`; written sentence `I am reading out the last answer in full.` |
| `tests/test_claude_code.py:129-160`, `:244-329` `ZITAT_*`, `HOERBAR_FAELLE` | German sample answers and expected outputs | English cases written by hand; heading case `🖥` with an escaped U+FE0F |
| `tests/test_claude_code.py:6874`, `:7397`, `:7607` | path `app/Quellen/Stimmwerk/Kennung.swift` | `app/Sources/voicemill/Identity.swift` (in `Duck` with `duckFile`, `duckLevelFile`, `duckLevelDefault`) |
| `werkzeuge/sprechdienst.py:4883` `projekte_befehl()`, log lines `:3942`, `:4019`, `:4080`, `:4200-4201` | `Gesprächsmodus: alle Projekte wieder laut.`; `nur kurz belegt`, `belegt von`, `für die Pause beendet`, `verfallen` | the shared sentence (see "Shared names"); `busy only briefly`, `in use by`, `ended for the pause`, `expired`; `MicrophonePause` asserts all but `in use by` |
| `tests/test_sprechdienst.py:580`, `:2987-2988`, `:4457`, `:4460` | contents `laut`, `Erste Frage.`, `Zweite Frage.`, `notizen stumm bis`, deadline `bald` | `loud`, `First question.`, `Second question.`, `notes muted until` (sentence of `project_sentence` in `claude_speak.py`), `soon` |
| `tests/test_mikrofon.py:143-144` | `Gerät: Logi`, `Ergebnis: belegt von claude-code` | `Device: Logi`, `Result: in use by claude-code`, the output of `tools/microphone.py` |
| `claude_sprechen.py:2928` comment `die App vor v0.34.0`, `Zustand.swift:207`, `app/README.md:130`, `integrationen/claude-code/README.md:475`, `:479` | version that brought the mute deadline | `v0.8.0`, the voicemill release that ports it |
| `werkzeuge/daempfen.py:122-128` `KURZBEFEHL_LESEN`, `KURZBEFEHL_SETZEN`, `KOPFZEILE`, `STIMMEN` | shortcut names, header line and voice name of Stimmwerk | `voicemill read`, `voicemill set`, `voicemill 1`, `voicemill` in `VOICE_NAMES` |
| `daempfen.py:132` `PUNKT`, `:392` `_PLATZHALTER`; `claude_sprechen.py:4541` `_MASKIERT`, `:4547-4548` `_EMOJI`, `_ZELLE_ZEICHEN` | U+2024 and U+FFFC; U+E000 to U+E002 (private use); U+FE0F and U+200D, all written raw | escapes (`"\U00002024"`, `"\U0000fffc"`, `"\U0000e000"` …, `\U0000fe0f`, `\U0000200d`), in `duck.py` with a comment naming the character; Edit would turn `\uXXXX` into the raw character; same at runtime |
| `daempfen.py:520`, `:525` | shortcut variable `gesetzt` | `applied` (a name inside the plist only) |
| `daempfen.py:882-883` | `auf „Kurzbefehl hinzufügen“ klicken` (German button label of Shortcuts) | `click "Add Shortcut"`, the English label |
| `daempfen.py:152-153`, `:823-831`, `:871-905`, `:918-940`, `:1089-1090`, `:1312-1316`, `:1325-1335` | `LIVE_HINWEIS` (way to the switch in the German System Settings, since v0.44.0), messages of `sicherung_beschreiben`, `einrichten`, `_setzen_pruefen` and of the watch | `LIVE_HINT` with the English labels (`System Settings`, `Menu Bar > Live Activities`, `Shortcuts`), English sentences (`Check the sliders in SoundSource: …`, `ducked in SoundSource since …`, `duck off restores them …`, `could not be signed`, `Not imported: …`, `does not answer`, `has no effect`, `first ducking`); the tests assert them |
| `tests/test_daempfen.py:695-701`, `:1005`, `:1012`, `:1023`, `:1030`, `:1037` | asserts German sentences of `daempfen.py` | the English sentences above (`duck off`, `Check the sliders in SoundSource: Music (50 %)`, `has no effect`, `first ducking`, `signed`, `Not imported`, `does not answer`) |
| `tests/test_daempfen.py:720`, `:805`, `:902`, `:908` | voice name `Stimmwerk`, bundle path `/Nirgends/Stimmwerk.app/…` | `voicemill`, `/Nowhere/voicemill.app/…` |
| `tests/test_daempfen.py:1164-1179` | coupling reads `werkzeuge/sprechdienst.py` (`SPERRE_HALTER`, `SPERRE_SPIELT`, `inhalt[…]`, `datei.write`) and `app/kennung.sh` `KENNUNG` | `tools/speech_service.py` (`LOCK_HOLDER`, `LOCK_PLAYING`, `content[…]`, `file.write`), `app/identity.sh` `IDENTIFIER`, `microphone.IGNORE_DEFAULT` |
| `app/Info.plist:56-57` `NSAudioCaptureUsageDescription` | German purpose text of the system audio permission | `voicemill makes other programs quieter while it speaks, if "Lower other sounds" is turned on. …` |
| `app/Quellen/Stimmwerk/Texte.swift:190-192`, `:306-365`, `:449-452` | ⌥ entries of the history, speech marker, ducking, shortcuts and setup texts | `(read in full)`, `(short version only)`, `Show the speech marker in apps`, `Lower other sounds`, `Other sounds`, `Lower other sounds: resting, SoundSource runs`, `Allow showing the speech marker in apps`; button name `"Add Shortcut"` as in the English Shortcuts app |
| `app/Quellen/Stimmwerk/Daempfer.swift:70`, `:456`, `:465` | queue label `stimmwerk.daempfer`, name of tap and aggregate `Stimmwerk` | `voicemill.ducker`, `voicemill` |
| `app/README.md:259-295` (since v0.44.0) | shortcut names `Stimmwerk lesen`, `Stimmwerk setzen`, cache path `~/.cache/stimmwerk/`, the way to the switch in the German System Settings | `voicemill read`, `voicemill set`, `~/.cache/voicemill/`, `System Settings > Menu Bar > Live Activities`; the measurements marked as measured on Stimmwerk |
| `sprechen.md:143-144` | rule "Wörter ankündigen, über die gesprochen wird" with the example `nach gelang fehlt ein Komma` | "Name the words you talk about", example `after however a comma is missing` / `after the word however a comma is missing` |
| `claude_sprechen.py:3960-3961` `vorrat_befehl()`, `:5662`, `:5666` | `Vorrat fester Ansagen an/aus, N Aufnahmen, N gelöscht`; `agent_id da`/`fehlt` in the log of `transkript_abwarten()` | `Stock of fixed announcements on/off, N recordings, N deleted`; `present`/`missing` |
| `app/Quellen/Stimmwerk/Texte.swift:314-329` `vorrat` … `vorratKernZuAlt` | visible texts of the submenu "Feste Ansagen" | `Fixed announcements`, `Keep in stock`, `Re-record last`, `Re-record all`, `Re-record fixed announcements`; counts as "There was no recording to delete.", "1 recording deleted. It will be recorded anew next time.", "N recordings deleted. They will be recorded anew next time." |
| `werkzeuge/kette.py:434-435,446,465` `_seit()`, the help of `--seit` and the date of `protokolle_ab` (since v0.47.0); `tests/test_kette.py:225,245-246` | dates `JJJJ-MM-TT` or `TT.MM.JJJJ`, `protokolle_ab` as `TT.MM.JJJJ` | `_since()` reads `YYYY-MM-DD` or `MM/DD/YYYY` (US order, as the voices speak American English), `logs_from` as `MM/DD/YYYY`; tests with `01/01/1970` and `12/10/2026` |
| `tests/test_sprechdienst.py:2996` `"Pause verfallen" in z` | counts the log lines of expired jobs, not the end lines | `"expired after" in line`: the English log line `Job expired after N s of pause` puts the time between the two words, and `"expired"` alone also matches the end lines with `"reason": "expired"` |
| `tests/test_vorrat.py` `ANFANG` | the fixed start of an approval as sample, 50 characters | `Claude is waiting for your approval for a command:`, also 50 characters, so the duration band of the check holds for the sample sounds |
| `werkzeuge/qwen.py:126` `NACHLAUF` (since v0.50.0) | the filler word `Ja.` that the model speaks behind every chunk of `vorlesen.sh` | `Yes.`: a short English word that ends a sentence of its own; the thresholds `RUN_ON_WORD` and `RUN_ON_GAP` stay as measured on German `Ja.` (180 to 440 ms), and the share of chunks that fall back has not been measured on a longer English text yet; one run of 6 English chunks on 2026-12-20 fell back in none (not listened to) |
| `claude_sprechen.py:408` `FRAGE_THEMA` (since v0.49.0); `tests/test_claude_code.py:1620` | `Claude fragt zu <Thema>.`, the sentence for a question over 120 characters | `Claude asks about <topic>.` |
| `sprechen.md:197-215` `### Zwischendurch` (since v0.51.0); `integrationen/claude-code/README.md:1029-1063` | rules of the interim sentence, example `Ich schaue kurz nach, was du dort schon probiert hast.` | `### Interim`, example `Let me take a quick look at what you already tried there.` |
| `app/Quellen/Stimmwerk/Texte.swift:73`, `:99-121`, `:187`, `:450-452` (since v0.51.0) | texts of solo and of the setup option for MessageDisplay | see "visible texts" in the shared names of solo; `silent` for `still`, `(solo)` for `(Solo)` |
| `tests/test_sprechdienst.py:4943` `HALTUNGEN_TEXT`, `:4963` (since v0.51.0) | four German sentences that fall into four chunks, the third with a question | `MANNERS_TEXT`, four English sentences of similar length that fall into four chunks as well |
| `tests/test_sprechdienst.py:2102`, `:2160`, `:2176`, `:2191`, `:2197` (since v0.51.0) | `Ich sehe nach.`, value `morgen` | `I am taking a look.`, `tomorrow` |
| `tests/test_sprechdienst.py:4521-4528`, `:4616`, `:4621`, `:4628` (since v0.51.0) | `Aus B.`, `Welche Farbe?`, `Solo für Dta agent und Notizen`, `bald`, `Gesprächsmodus: Solo beendet, …` | `From B.`, `Which color?`, `solo for Dta agent and Notes`, `soon`, `Conversation mode: solo ended, …` (sentences of `solo_sentence` in `claude_speak.py`) |
| `hook_einrichtung.py:208-224` `_core_audio_zeile()` (since v0.57.0); `tests/test_claude_code.py:5566` | `Core Audio antwortet seit mindestens … nicht, …`; date `%d.%m. %H:%M` when not from today | `Core Audio has not responded since … at the latest, nothing plays on this device; …`; `%m/%d %H:%M` as in `_when()`; the two `sudo killall` commands unchanged |
| `hook_einrichtung.py:242-246`, `:255-258`, `:264-268` `_ausgabe_pruefen()` (since v0.55.0, v0.57.0); `tests/test_claude_code.py:5542`, `:5546` | `Dienst steht seit N s, …`; `die Tonausgabe antwortet nicht`, `der laufende Auftrag kommt nicht weiter`; `… versucht es neu`; `Dienst hing am 10.12. 09:38 und hat sich selbst neu gestartet, Mitschnitt …` | `Service at a standstill for N s, …`; `the audio output does not respond`, `the running job makes no progress`; `… the next job here tries it again`; `Service hung on 12/10 09:38 and restarted itself, trace …` |
| `claude_sprechen.py:1860`, `hook_einrichtung.py:516`, `:520`, `:541`, `:1225`, `:1228` (since v0.56.0); `tests/test_claude_code.py:6205-6207` | `… ist keine Zahl von …`, `… keine Zahl von Sekunden …`, `SPRECHEN_STIMME: … gibt es nicht` | `… is not a number from …`, `… is not a number of seconds …`, `SPEAK_VOICE: there is no …` |
| `claude_sprechen.py:1736`, `:2057`, `:4262`, `hook_einrichtung.py:1089`, `:1236` (since v0.56.0) | `nicht fertig`, `seit N Sekunden gesperrt`, `Antwort ohne Ton, …`, `Nichts geändert: …`, `… nicht geändert: …` | `not finished after`, `has been locked for N seconds`, `Reply without sound, …`, `Nothing changed: …`, `… not changed: …` |
| `tests/test_claude_code.py:343` (since v0.56.0) | sample `Datenbankpasswort: Sommer2026!` for a name with the keyword inside | `Userpassword: Summer2026!`; `GEHEIMNIS` (`claude_sprechen.py:478-491`) keeps `passwort` and `kennwort`, as before, because Claude may answer in German |
| `tests/test_claude_code.py:879` (since v0.54.0) | sample device named after a laptop model | `laptop`, so that the privacy scan of `/release` finds no new hit |
| `tests/test_sprechdienst.py:2367`, `:2379`, `:2491`, `:4703-4704` (since v0.54.0, v0.56.0) | samples with German characters and words: `Größe „M“`, `ä` as the two-byte character that the window may cut, the unreadable timestamp `gestern`, five sentences long enough for one chunk each | `Size “M”`, `é`, `yesterday`, `This is the sentence number one, long enough for one chunk.` |
| `tests/test_stimmen.py:134`, `:139` (since v0.51.0) | `Eins.`, `Zwei.`, `Geht das? Gut.`, `Drei.`, `Vier.`; `Zwei?` | `One.`, `Two.`, `Does that work? Good.`, `Three.`, `Four.`; `Two?` |
| `claude_sprechen.py:526` `ZWISCHENMARKE`, `:532` `ZWISCHEN_ABSCHNITT` (since v0.51.0) | word `zwischendurch` in the marker; heading `### Zwischendurch` | `interim`, not mirrored: only the word of the port is read; `### Interim` |
| `claude_sprechen.py:3419-3442` `_namen_text()`, `solo_satz()`, `solo_hinweis()` (since v0.51.0) | `A, B und C`; `Gesprächsmodus: Solo beendet …`, `… Solo für … bis …`, ` Solo gilt bis … für …` | `A, B and C`; `Conversation mode: solo ended …`, `… solo for … until …`, ` Solo applies until … for …` |
| `claude_sprechen.py:3467`, `:3519-3524`, `:3536-3553`, `:6604`, `:6608-6609` (since v0.51.0) | messages of `projekt-solo`, `projekt-solo-aus`, `projekte` and of the prompt hook for solo | English sentences (`solo not writable`, `Solo until …`, `solo`/`silent` as suffix, `Usage: project-solo …`, `I did not understand the duration …`) |
| `claude_sprechen.py:4460` `ganz_sperre()` (since v0.51.0) | `Gesprächsmodus: Die Antwort bleibt still.` | `Conversation mode: the answer stays silent.` |
| `hook_einrichtung.py:548-550`, `:684-689` `pruefen()` (since v0.51.0) | `… statt ihr spricht SPRECHEN_STIMME`; `Solo bis …: …; andere Projekte schweigen ganz …`; `… nicht lesbar (…); Solo gilt nicht` | `… SPEAK_VOICE speaks instead of it`; `Solo until …: …; other projects stay silent entirely …`; `… not readable (…); solo does not apply` |
| `tests/test_claude_code.py:5685`, `:5809` (since v0.51.0) | `Ich sehe nach.`; a sentence that looks like a password | `Let me look.`; the same sentence in English |
| `tests/test_claude_code.py` `test_stimme_vor_dem_doppelpunkt` (since v0.51.0) | the marker of the other project is `speak dozent` | mirrored: `sprechen lecturer` |
| `werkzeuge/webseite.html:2`, `:186-187`, `:524` (since v0.52.0) | page language, numbers and dates in `de-DE`, tempo as `1,25-fach` | `lang="en"`, `en-US`, tempo as `1.25×` |
| `werkzeuge/webseite.html:188-193` (since v0.52.0) | times with `Min.` | `min` |
| `werkzeuge/webseite.html:236-246` (since v0.52.0) | size line; `Zeichen` has one form for singular and plural | `character` or `characters` chosen by number |
| `werkzeuge/webseite.html:289-290` (since v0.52.0) | file read as Windows text: check the umlauts | check accented characters and quotation marks |
| `werkzeuge/webseite.html:93-157`, `:181-184`, `:358`, `:379`, `:393-400`, `:616` (since v0.52.0) | visible texts, German quotation marks | visible texts rewritten in English (`Narrate`, `Cancel`, `Try again`, `Use text`, `Take 2`), `“…”` |
| `werkzeuge/laute.py:50-58` `FUELLSATZ`, `FUELLSATZ_SCHWELLE_DB` (since v0.55.0) | filler sentence `Das war der ganze Satz.` behind a short part of a sentence, cut off in the pause before it; pause from 35 dB below the loudest frame on | `That was the whole sentence.`, 22 dB: the pauses of `colleague` are only about 25 dB quieter than its speech, at 35 dB only 5 of 30 runs had a cut, at 22 dB 29 of 30; with seven voices 144 of 150, and Whisper large-v3 found exactly the part in 143 of the 144 cuts (2026-12-24); nobody has listened to the cuts yet. `test_filler_is_cut_off_in_the_pause` therefore also has a pause at -25 dB, `compare_structure.py` reports it as one unit of `tests/test_vocals.py`. `FILLER_DURATION` and `FILLER_PAUSE` as upstream, confirmed by the same runs. `compare_structure.py` reports one unit of `tools/vocals.py` for it |
| `claude_sprechen.py:3890-3907` `ausreden_befehl()`, `hook_einrichtung.py:393-409` `_ausreden_pruefen()` (since v0.59.0) | `Antworten ausreden lassen: an/aus`; line `Ausreden` in `pruefen` | `Let answers finish: on/off`; `on, but the running service is older and goes on interrupting answers; …`, `off: questions and approvals of other sessions interrupt running answers; …`, `off, but it does not work here: …` |
| `app/Quellen/Stimmwerk/Texte.swift:287-291` (since v0.59.0) | menu entry `Antworten ausreden lassen`, its help and the message for an older core | `Let answers finish`, `Questions and approvals of other sessions wait until the running answer is over. …` |
| `app/Quellen/Stimmwerk/Texte.swift:27-35`, `:74`, `:144-150`, `:154-166`, `:295-305` (since v0.62.0) | status line of the pause by hand, texts of the menu entries for pause, missed answers and headphones only | English texts (see "Shared names"); `waiting` needs no singular form of its own, so the case `1 wartet` is dropped |
| `README.md:162` "Stücke prüfen", `integrationen/claude-code/README.md:715-721` "Fremde Stimme" (since v0.61.0) | limits of the voice comparison, with `kollegin-jung`, `erzaehler` and `kollegin` | the measured values as those of German voices of Stimmwerk without their names; as example of a very similar voice `coworker` instead of `coworker-young` |
| `claude_sprechen.py:678-681` `NACHHOEREN_WORTE`, `NACHHOEREN_EINE`, `NACHHOEREN_MEHRERE`, `NACHHOEREN_PROJEKT` (since v0.62.0) | `/sprechen nachhören` with its ASCII spelling; spoken `Eine verpasste Antwort.`, `{} verpasste Antworten.`, `Aus Projekt {}.` | one word `missed`, English has no second spelling, so `compare_structure.py` reports one unit for it; `One missed answer.`, `{} missed answers.`, `From project {}.` |
| `claude_sprechen.py:5185`, `:5198-5202`, `:5217-5221` `nachhoeren_starten()` (since v0.62.0) | sentences for the user, singular and plural | `Several answers are playing already, stop ends that`, because it also stands for a run with `--since`; `N more from silent projects stay out.` (`stays` for one); `Nothing missed.`; `1 missed answer`, `N missed answers` |
| `claude_sprechen.py:407` `FRAGE_GANZ`, `:446` `LIMIT_ERREICHT` (since v0.63.0) | `Claude fragt:`, `ist erreicht. Es geht`, now constants, because `nur_ansage()` recognizes announcements by them | `Claude asks:`, `is reached. It continues` |
| `claude_sprechen.py:683-684` `VERLAUF_AB_*`, `:5198-5202`, `:5217-5220` `nachhoeren_starten()` (since v0.63.0) | spoken `Eine Antwort aus dem Verlauf.`; `Ab dieser Stelle gibt es nichts zu spielen.`, `N Antworten ab HH:MM Uhr (Projekt X), die älteste zuerst.` | `One answer from the history.`; `From this point there is nothing to play.`, `N answers from HH:MM (project X), the oldest first.` (no word for `Uhr`) |
| `claude_sprechen.py:6406`, `hook_einrichtung.py:1-14` (since v0.62.1) | message when `hook_einrichtung.py` is missing; header of the module | `hook_setup.py next to claude_speak.py is missing or does not match it: …`; header English |
| `tests/test_claude_code.py:4147-4175` (since v0.63.0) | sample announcements and answers for `nur_ansage()` (`Claude wartet auf deine Freigabe, sagt der Test.`, `Claude fragt zurück.`) | `Claude is waiting for your approval, says the test.`, `Claude asks back.` |
| `integrationen/claude-code/README.md:1334` (since v0.63.0) | version up to which interim sentences for another device are not marked: `bis v0.62.1` | `up to v0.19.0`, the last voicemill release without the mark |
| `sprechen.md:55-62` (since v0.62.0) | section `## Bei \`stumm\`, \`laut\`, \`solo\` oder \`nachhören\``, answer `Das erledigt der Prompt-Hook. …` | `## With \`mute\`, \`unmute\`, \`solo\` or \`missed\``, `The prompt hook takes care of that. …` |
| `tests/test_claude_code.py:3957-3960`, `:4039-4040`, `:4063` (since v0.62.0) | `Zwei verpasste Antworten. Aus Projekt Notizen. Erste.`, `Eine verpasste Antwort. Aus Projekt B.` | `Two missed answers. From project Notes. First.`, `One missed answer. From project B.` |
| `werkzeuge/sprechdienst.py:5389-5430` `pause_befehl()`, `:3367-3372`, `:4474` texts of `KeinKopfhoerer` (since v0.62.0) | `Angehalten. Nach … Minuten endet die Pause von selbst …`, `Es ist nichts angehalten.`, `Es geht weiter.`; `Ausgabe auf …`, `Das Ausgabegerät hat eben gewechselt` | `Paused. After … minutes the pause ends by itself …`, `Nothing is paused.`, `Speaking on.`; `Output on …`, `The output device has just changed` |
| `tests/test_sprechdienst.py:3221`, `:3372-3378` (since v0.62.0) | `Aus Minute 29.`, `Erste Frage.`, `Freigabe des Subagenten.`; parts of messages `Angehalten`, `weiter`, `wartet nichts`, `anderer Rechner`, `--beenden` | `From minute 29.`, `First question.`, `Approval of the subagent.`; `Paused`, `Speaking on`, `Nothing is sounding`, `Another computer`, `--quit` |
| `tests/test_kopfhoerer.py:34-35` (since v0.62.0) | names of the built-in outputs on a German system, one with the model of the Mac | `External Headphones`, `Built-in Speakers` |
| `tests/test_claude_code.py:7020-7033` (since v0.59.0) | names of real devices as samples | `mac`, `laptop`, `office` |
| `tests/test_laute.py:78-111`, `:214`, `:354`, `:369` (since v0.55.0) | German sample sentences, `Das ist ja,`, `Ach,` | English ones, `That is just,`, `Oh,` |
| `tests/test_laute.py:148-149` `test_schreibweise_egal` (since v0.55.0) | `gähnen` in four spellings gives `gaehnen` | `touché` in four spellings (case, NFD) gives `touché` |
| `app/Quellen/Stimmwerk/Texte.swift:152`, `:235-263`, `:378-389` (since v0.64.0, v0.65.0) | texts of the keyboard shortcuts and errors of the actions | English texts of the same length and tone (`Keyboard shortcuts …`, `Press keys …`, `Another program has reserved this shortcut for itself.`, `voicemill is not ready yet. Try again in a minute.`) |
| `app/Quellen/Stimmwerk/Aktionen.swift:17-28`, `:34-47`, `:58-62`, `:72-80`, `:91-109`, `:124-136` (since v0.65.0) | titles, descriptions, summaries and names of the choices; the choice stands in the middle of the German sentence (`Schalte Stimmwerk stumm für 2 Stunden`, `Schalte die Pause von Stimmwerk: Umschalten`) | the choice begins the English sentence (`Mute voicemill for 2 hours`, `Pause/Resume voicemill`), so its names are capitalized and `umschalten` is shown as `Pause/Resume`; the raw value is `toggle` |
| `app/Quellen/Stimmwerk/Tastenkuerzel.swift:35` `vorschlag`, `tests/tastenkuerzel_pruefung.swift:46`, `app/README.md:135-137`, `integrationen/claude-code/README.md:946` (since v0.64.0) | suggestion ⌃⌥⌘N for `Nochmal`, M "like mute" as an exception from the initial letters | ⌃⌥⌘R for `Replay` (virtual key 15 instead of 45); all four are initial letters |
| `tests/aktionen_pruefung.swift:135`, `:167`, `:142`, `tests/tastenkuerzel_pruefung.swift:178-181` (since v0.64.0, v0.65.0) | sample texts with umlauts, length 47 of `kurzbefehl-UUID`, `Leertaste` | `Greetings from the café`, `Cafés`, 45 for `shortcut-UUID`, `Space`; the sharp s and the umlaut as escapes |
| `werkzeuge/sprechdienst.py:5424` (since v0.65.0) | `Hier spielt gerade ein anderer Rechner oder „Nochmal“ …` | `Another computer or "Replay" is playing here right now …` |
| `werkzeuge/sprechdienst.py:2321`, `:2324`, `:2327`, `:2392`, `:3764`, `:4013`, `:4119`, `:5642`, `:5781` | messages for selected text: chosen once more, no audio output, microphone in use, microphone does not answer, muted, room for it, pause, too long, older service | `Selected text chosen once more, reading ended`; `The audio output does not respond, nothing sounds here right now`; `Microphone in use by …`; `Microphone does not answer, selected text without a query`; `Muted, selected text ended`; `Room for selected text`; `Pause for selected text ended after …`; `The text is too long (…)`; `The running service is older than this state …; speak.sh --quit restarts it` |
| `tests/test_sprechdienst.py:3480-3485`, `:3989`, `:4087-4089` | sample sentences of `Markiert`, the length of `T` in the log (64 characters), a text with a hyphen at the line end | English sentences of similar length, 65 characters; `A selec-\nted text.` becomes `A selected text.` |
| `tests/test_sprechdienst.py:3887` | `Sprachmemos` as another spelling of the microphone program | `Voice-Memos` |
| `werkzeuge/laute.py:68-69` `_SATZENDE`, `_ABKUERZUNG` | end of the sentence after `[ernst]`: not after `digit.`, not after `Dr`, `Prof`, `Nr`, `bzw` … | no rule for `digit.` ("since May 3. Good." ends there); `Mr`, `Mrs`, `Ms`, `Dr`, `St`, `Prof` only with a capital ("300 ms." ends a sentence), `vs`, `approx`, `incl`, `cf`, single letters (`e.g.`, `i.e.`); `No.`, `Fig.`, `Sec.`, `Ch.`, `Vol.` and the short months only before a number; `etc.` and `et al.` only if the text goes on in lower case |
| `werkzeuge/pdf_zu_text.py:715` `_MONATE` | "3. Januar" at the start of a line is no list item | English month names without `March` and `May`, which begin list items as verbs ("2. May I …"); the English order "January 3" needs no rule |
| `tests/test_laute.py:116-466` sample texts of the tone; `tests/test_hoerfassung.py:425-547` `MarkierterText` | German samples | English samples with the same wraps; "des\n19. Jahrhunderts" becomes "on page\n19. It"; the second list item begins with "May" |
| `integrationen/claude-code/sprechen.md:181-183` | rule for `[ernst]`, example `[ernst] Der Release ist gescheitert.` | `[serious] The release failed.`; same rule |
| `claude_sprechen.py:245`, `integrationen/claude-code/README.md:648`, `tests/test_claude_code.py:427`, `:7845` | example names `.claude=Leitstand dta-agent=Rechnungs-Agent` | `.claude=Control-Center web-shop=Order-Desk` (in the tests `Control`) |
| `claude_sprechen.py:3112`, `:6740` | `Vorlesen beendet, der Gesprächsmodus bleibt stumm.`; `Freigabe nicht angesagt: Befehl schon abgelehnt (…)` | see "Shared names" |
| `tests/test_claude_code.py:158` | marker `[seufzen] [ernst]: Gescheitert. Gut.` | `[sigh] [serious]: Failed. Good.` |
| `app/Quellen/Stimmwerk/Texte.swift:15`, `:339`, `:392-395` | status line `Gesprächsmodus nicht prüfbar`; tooltip of the disturbed ducking, now with a refused tap; notices of the selected text | `Conversation mode cannot be checked`; `… Core Audio does not answer or refuses the lowering …`; `Reading aloud does not work right now`, `The selection contains no text.`, `The clone is older than the app and does not know reading aloud yet. Update it with git pull.` |
| `app/Info.plist:39`, `:45`, `app/bundle_pruefen.py:78`, `:232` | service `vorlesen`, entry `Mit Stimmwerk vorlesen` | `readSelection`, `Read aloud with voicemill` |
| `app/bundle_pruefen.py:172-191`, `:226-229` | findings `Metadaten in unbekannter Form`, `hat einen festen Bereich`, `ist kein Zahlenfeld`, `hat ihre Vorgabe nicht in Minuten`, `Info.plist nicht lesbar`, `Dienst für markierten Text nicht in Info.plist` | `metadata in an unknown form`, `has a fixed range`, `is not a number field`, `does not have its default in minutes`, `Info.plist not readable`, `service for selected text not in Info.plist` |
| `app/bauen.sh:181` | probe `mar-` / `kiert` of the joined hyphenation | `selec-` / `ted` |
| `tests/aktionen_pruefung.swift:327`, `:353-374` | texts `Grüße aus Köln`, `Wörter 😀`, `Erster`, `Zweiter` | `Greetings from the café`, `Cafés 😀`, `First`, `Second` |
| `tests/test_bundle_pruefen.py:95`, `:125`, `:177` | versions `v0.66.0`, `v0.66.1`; typo `vorlesn` | `v0.21.0` for both (voicemill ports the three tags together); `readSelction` |
| `app/README.md:371-378` | submenu `Dienste`, in programs with an English interface `Services` | `Services` only |

Language-neutral (ported by glossary only): `.github/workflows/*.yml`, `.gitignore`, `LICENSE`,
`requirements.txt`, `ruff.toml`, `einrichten.sh`, `sprechen.sh`, `vorlesen.sh`,
`werkzeuge/atem.py`, the remaining code of `werkzeuge/pdf_zu_text.py`, `werkzeuge/qwen.py` and
`werkzeuge/sprechdienst.py`, the logic of `claude_sprechen.py`, `tests/test_hoerfassung.py`,
`THIRD_PARTY_LICENSES.md` (except the voices), the `.wav` files (replaced, not ported); since
v0.21.0 also the code of `werkzeuge/modelle.py` and of `app/` except `Texte.swift`, the region
in `Info.plist`, the version example in `signieren.sh` and `app/README.md`; since v0.22.1 also
`werkzeuge/zeiten.py` and the new Swift files except the places listed above; since v0.25.0
also `requirements-linux.txt`, `einrichten.sh` and `tests/test_linux.py` except their messages,
and the Windows code of `claude_sprechen.py`; since v0.27.0 the whole new `werkzeuge/atem.py`,
`tests/atem_referenz.py` and `tests/test_atem.py` except the places listed above, and the
reference values in `tests/erwartet/atem_referenz.json` (copied, keys translated); since
v0.29.0 `werkzeuge/sperre.py`, `requirements-windows.txt`, the Windows code of `einrichten.sh`,
`sprechen.sh`, `vorlesen.sh`, `werkzeuge/sprechdienst.py`, `werkzeuge/modelle.py` and
`werkzeuge/qwen.py`, and the code of `werkzeuge/qwen3_tts_gguf/` (copied, then the German parts
translated); since v0.30.0 the history of `claude_sprechen.py` and of the app; since v0.35.0 the
priority of `werkzeuge/sprechdienst.py`, the mute deadline in the hook script, service and app,
the marker rules (`marke_finden()`), the credential filter `GEHEIMNIS` (kept with its German
keywords `passwort` and `kennwort`, which do no harm in English text) and `app/icon.*`; since
v0.38.0 the volume, the microphone pause (`werkzeuge/mikrofon.py` whole) and the muted projects
in hook script, service and app; since v0.41.0 the ducking (`werkzeuge/daempfen.py` and
`Daempfer.swift` whole), the marker in apps and the history of the full reply, but not
`hoerbar()`, whose rules are rewritten; since v0.50.0 the immediate device choice, the private
folder of voices and the run-on of `werkzeuge/qwen.py`; since v0.51.0 solo, the interim sentence
and the voice per answer in hook script, service and app, the loudness and the manners; since
v0.52.0 `webseite.sh`, the code of `werkzeuge/webseite.py` and `werkzeuge/webseite.html`, and
`SECURITY.md`; since v0.57.0 `werkzeuge/stillstand.py`, `werkzeuge/laute.py`,
`app/Quellen/Stimmwerk/CoreAudio.swift`, `integrationen/claude-code/stimmwerk-debug.md` and the
tests `test_einrichten.py`, `test_core_audio_app.py`, `test_stillstand.py`, `test_laute.py` and
`test_vorlesen.py`; since v0.60.0 the end of the service with its reason, the detached start, the ID
supplied later, the switch "let answers finish" and the check of finished chunks with
`test_stueckpruefung.py`; since v0.62.0 `werkzeuge/kopfhoerer.py`, the pause by hand, the missed
answers, the switch "only with headphones", the following of the output device and the comparison of
the voice in the service, with `test_kopfhoerer.py`; since v0.65.0 the keyboard shortcuts and the
actions of the app with their tests, the metadata in `bauen.sh` and `bundle_pruefen.py`,
`taste-laut` and the JSON of the pause; since v0.67.0 the selected text in service and app, the
rejected commands, `SPRECHEN_NAMEN` and `test_app_fehler.py` with its Swift checks; each except the
places listed above.

## Deliberate differences

| What | voicemill | Reason |
|---|---|---|
| Piper branch of the read-aloud text (`--engine piper`, espeak spellings, sentence splitting at 220 characters, `_tts.txt` output) | dropped; `readaloud.py` always prepares for Qwen | Stimmwerk keeps it unused for comparisons; its content is German phonetics for espeak and has no English counterpart |
| Gender forms (`Kund*innen`) | dropped | German only |
| Case endings of ordinals and `sog.` | dropped | German only |
| Dropping English quotes in German text | dropped | German only |
| `sprechen.md` rule "Nach Gehör schreiben" (`Täg`, `Mätter-Most`, since v0.17.1 also `Bak` and the words that sound right as written, since v0.44.0 also `gemörtscht`, `mörtschen`, `Mörtsch Rikwest`, since v0.60.0 also `Päist` for the app Paste) | dropped | the English voice reads English words as English |
| Spellings for Qwen in `hoerfassung.py` 1.4.0 (`KI` as `Ka-I`, `Mail` and `Web` at the front of a compound with a hyphen, `_MAIL_WEB_RE`) and their tests, class `QwenSchreibweisen` in `tests/test_hoerfassung.py` (4 tests) | dropped; `tests/test_readaloud.py` keeps 21 tests against 25 upstream | German compounds and a German abbreviation; English writes `AI`, `email`, `website` |
| Table "Hörfassung prüfen" in the README beyond the first five cases (since v0.44.0 nine cases from the scripts of two training videos and the Bible references) and the note on `Bias` under "Nur Deutsch geprüft" | dropped | heard on the German voice with German text; which cases English texts bring is still open, as the README says above the table |
| Sentence split after `digit.` | replaced by an abbreviation list | German ordinals end with a period, English ones do not; English abbreviations do |
| References to the internal backlog of Stimmwerk in comments and docstrings (since v0.45.0, `Backlog B15`, `Backlog E` in `sprechdienst.py`, `kette.py`, `claude_sprechen.py`; since v0.48.0 `B14` in `kette.py` and `tests/test_claude_code.py`, since v0.49.0 `Backlog D` in `claude_sprechen.py`) | left out; date and measurements stay | the backlog is not part of the Stimmwerk repo, the reference points nowhere in voicemill |
| OCR language of `readaloud.py` | `eng` | English text |
| Character classes with `äöüß` and `ÄÖÜ„` in `pdf_to_text.py` (hyphenation in running text and URLs, Word sub-items after `o`) | kept | language-neutral layout code; they keep names such as `Gödel` intact and change nothing for English text |
| Check of the main part, the page numbers and the drawn footnote rule on real documents (Stimmwerk v0.56.0: three expert reports of the research services of the German Bundestag) | old and new version compared on seven public English PDFs on 2026-12-24 (four papers, two NIST documents, a court opinion) | the rules depend on the layout and the language of the documents. A Federal Reserve paper lost title and abstract before, because a footnote `1 For example, …` counted as the first chapter; another lost its first chapter heading and the first line of many pages, because superscript numbers counted as page numbers |
| Tool versions in the file headers | `readaloud.py` starts at 1.0.0 (based on `hoerfassung.py` 1.3.0), stayed there with `hoerfassung.py` 1.4.0 (Stimmwerk v0.44.0), which only adds German spellings for Qwen, and is at 1.1.0 since the changes of `hoerfassung.py` 1.5.0 (Stimmwerk v0.56.0); `pdf_to_text.py` has the version of upstream, 1.4.0 | `readaloud.py` is rewritten and gets a new version only when a ported change reaches it, `pdf_to_text.py` is the same code |
| Measurements in README and code comments | German measurements are marked as measured on German text until repeated in English | the numbers were taken with German voices and texts |
| Former name note (`hoerbuch-generator`) and the move of the directories to `stimmwerk` (v0.19.0) | dropped | voicemill never had another name; its directories were always called `voicemill` |
| Example directory in `test_project_dir_and_smoothed_name` | `voice-mill` | upstream replaced `hoerbuch-generator` with `cc-telegram-bot` in v0.19.0 only to drop the former name |
| `/release` language rule | English artifacts | Stimmwerk's exception is German; voicemill follows the workbench default |
| `.claude/skills/sync-upstream/` | voicemill only | the sync procedure; it has no upstream counterpart |
| Coexistence note in the README | voicemill only | both projects on one device would play over each other and each hold a model in memory |
| Comment in `app/Sources/voicemill/Symbol.swift` (`Symbol.swift:3-4` upstream) | the explanation "Stimme ist an der Orgel ein Register, Werk ein Teil der Orgel" is dropped; the drawing (four organ pipes, one per voice) is the same | it explains the German name |
| Measurements in `app/README.md` and `app/sign.sh` (8 of 141 files without timestamp, 221 MB instead of 105 MB, macOS 27.2, 2026-11-29) | kept, marked as measured on the Stimmwerk build | the voicemill build has not been measured yet (one unsigned build on 2026-11-30, 522 MB) |
| Volume measurement of `--louder 8` in the README (−14.0 LUFS, −1.3 dBTP, 2026-11-29) | not taken over | it was measured on the German `marketing.wav`; the English voices are not measured yet |
| Test of the Mac app in two virtual machines (README, "How it was tested") and the measured deviation of the timings (0.02 s) | taken over, marked as tested on Stimmwerk | the app of voicemill has the same shell and core but has not been tested as an app on its own |
| Linux and Windows (Stimmwerk v0.24.0 and v0.25.0): speed on the RTX 2000 Ada, memory on the card, the first sentence after a restart, the Windows test on 2026-11-30 | taken over, marked as measured or tested on Stimmwerk; README says that voicemill has not run on Linux or Windows yet | the code is the same, but voicemill was never run there |
| Voice `colleague` (`kollege` upstream) | three runs with one description, run 2 discarded (it dropped "I'm" in the reference), the operator chose run 1 of the remaining two by ear; pitch range measured on 2026-11-30 (12.4 semitones), the comparison with `marketing` not | upstream chose from six runs with three descriptions and measured pitch range and duration; the English voice was made like the other four voicemill voices (two valid candidates) |
| Voice `coworker` (`kollegin` upstream) | one English description, three runs, all three female and word for word; the operator chose run 3 by ear; raised by 3.0 dB to the loudness of `colleague.wav` (−20.8 LUFS); fundamental frequency and pitch range measured, the loudness of answers and the breath count not | upstream chose from nine runs with three descriptions (its two German descriptions gave male voices) and lowered its recording by 2.9 dB to the loudness of `kollege.wav`; the English description of upstream worked at once, so one description was enough |
| Name `coworker` for `kollegin` | its own word | English has no female form of `colleague`; the operator chose the name on 2026-11-30 |
| Measurements of the breath detection without PyTorch (25 files, blind listening comparison, Linux) and the size of the `.venv` (0.5 GB, Linux 3.4 GB) | taken over, marked as measured on Stimmwerk | the code is the same; voicemill compared old and new detection only on four English files (same breaths, same boundaries, 2026-11-30), and its `.venv` has not been rebuilt yet |
| Package list date in `THIRD_PARTY_LICENSES.md` ("Included in the Mac app") | marked as read from the Stimmwerk bundle | `packages.lock` names the same packages except `kernels` and `tomlkit`, which came with transformers 5.25.1 and are added; the rest of the package list of the voicemill bundle has not been read out yet |
| Model files on Windows (`qwen_gguf.MODEL`) | the Hugging Face repo of Stimmwerk, `fidpa/stimmwerk-qwen3-tts-1.7b-base-gguf`, in the same revision | the GGUF and ONNX files are converted from the base model and do not depend on the language; the Hugging Face cache is shared on purpose (see "Runtime names") |
| Windows (Stimmwerk v0.29.0): speed and memory on the Intel Arc A310, the test on 2026-12-01, the note on the speech service and `narrate.sh` at the same time | taken over, marked as measured or tested on Stimmwerk with German text; README says that voicemill has not run on Windows yet | the code is the same, but voicemill was never run there |
| Module `werkzeuge/sperre.py` | `tools/file_lock.py` with `try_lock()`, `release()` | `lock.py` would collide with locals named `lock`, `filelock.py` with the package of huggingface_hub; isort then puts `import file_lock` before `import numpy as np` in `speech_service.py`, which `compare_structure.py` reports as two units (`insert`/`delete` of an import) |
| Measurements of Stimmwerk v0.32.0 to v0.35.0: order of the hooks PreToolUse, PermissionRequest and Notification, StopFailure against a rebuilt server, the marker rule on about 1,000 answers, the priority on the M4 Pro (4.4 to 4.6 s) and the M1 (11 s instead of about 60), the Codex test with 0.172.0 and 0.173.0, the end-to-end tests of the mute deadline | taken over, marked as measured or checked in Stimmwerk | the code is the same; the hooks of voicemill and its menu "Mute for" have not been measured on their own |
| Measurements of Stimmwerk v0.36.0 to v0.38.0 (volume curve and limiter, the programs seen on 2026-12-03 with the microphone pause, the cost of the Core Audio queries, up to 17 projects a day) | taken over, marked as measured on Stimmwerk where they appear (`tools/microphone.py`, `tools/speech_service.py`, `integrations/claude-code/README.md`) | the code is the same; the volume, the microphone pause and the muted projects of voicemill have not been tested on their own |
| Adopted package `werkzeuge/qwen3_tts_gguf/` | copied from the tag, then the German comments, messages and identifiers translated; code, Chinese comments and line structure unchanged, except the docstrings of `__init__.py` (37 lines instead of 34) and `proxy.py` (304 instead of 305) | voicemill is English in the repo; the package stays close to the original so that a comparison with new versions stays easy |
| Measurements of Stimmwerk v0.44.0 (`WidgetRenderer_Activities` under macOS 27.3 with the switch for Shortcuts on and off, 20 calls each; 125 real limits at the StopFailure hook, 12 weekly limits with a date; the flip of the switch in the preferences file within two minutes) | taken over, marked as measured on Stimmwerk (`tools/duck.py`, `claude_speak.py`, `app/README.md`, tests) | the code is the same; the ducking through SoundSource of voicemill has not been tested on its own, and `duck shortcuts` refused to set up `voicemill read` and `voicemill set` in every release before, because the path rested |
| `AUDIBLE_WORDS_PER_MINUTE` (`HOERBAR_WOERTER_JE_MINUTE`, `claude_sprechen.py:657`) and the limit of 600 words | kept at 140 and 600, as upstream | upstream measured the pace on the German voice (since v0.48.0: median 138 words per minute at tempo 1.0, 342 answers); English words are shorter, so the announced duration may run long, but the limit stays safely below `LOCK_AGE`; to be measured on the English voice |
| Character class `[^\w\s.,:äöüÄÖÜß]` in `_inline_code()` (`claude_sprechen.py:4579`) | `[^\w\s.,:]` | in a str pattern `\w` matches Unicode letters, so `äöüÄÖÜß` were redundant; same behaviour |
| Typographic quotes in the messages of `tools/duck.py` | straight quotes `"…"` | as in the rest of the port |
| Measurements of Stimmwerk v0.39.0 to v0.41.0 (history size and reply length, ducking with SoundSource 6.2.0, the tap, the memory of `WidgetRenderer_Activities`, the MessageDisplay hook with Claude Code 2.1.334 and 2.1.337) | taken over, marked as measured on Stimmwerk | the code is the same; the full reply, the ducking and the marker in apps of voicemill have not been tested on their own |
| Measurements of Stimmwerk v0.41.1 to v0.43.0 (1829 speech markers against the rules of `sprechen.md`, 156 of 163 approvals from subagents, the stock on the M4 Pro from 4.9 to 5.7 s down to 0.24 s, 11 of 50 recordings cut off, the timing points in a throwaway session, the SoundSource symptom on 2026-12-07; `README.md:374-376` and `integrationen/claude-code/README.md` upstream) | taken over, marked as measured or checked on Stimmwerk with German sentences | the code is the same; the stock and the timing chain of voicemill have not been tested on their own |
| Measurements of Stimmwerk v0.48.0 to v0.50.0 (device choice from 2026-12-08 to 2026-12-18 with a second device, 1924 and 1954 choices; questions with a median of 29 s, 277 questions; the cut-off sentence ends and the run-on on the voice `andacht`, 177 s instead of 153 s; the noisy recording from a lecture video, 0, 6 and 10 of 12 chunks) | taken over, marked as measured on Stimmwerk; the names of the devices of the measurement are left out ("the main device", "a second device") | the code is the same; for the run-on with English text and the filler word `Yes.` see the row on v0.60.0 |
| Measurements of Stimmwerk v0.51.0 (the first sound of the interim sentence after a median of 2.1 s instead of 1.3 s, the loudness of nine voices, the limit of 200 characters from transcripts of eight days, MessageDisplay with Claude Code 2.1.353, the blind listening tests on the manners and on whole paragraphs with a penalty of 1.2) | taken over, marked as measured on Stimmwerk with German sentences | the code is the same; voicemill has no additional recordings of its own voices, and the interim sentence of voicemill has not been listened to |
| Texts in the checksum of `qwen.sound_key()` (`f"nachlauf:{NACHLAUF}"`, since v0.60.0 also `f"temperatur:{TEMPERATUR}"` and `f"pruefung:{pruefung}"` upstream, `werkzeuge/qwen.py:531-535`) | `f"run-on:{RUN_ON}"`, `f"temperature:{TEMPERATURE}"`, `f"check:{check}"` | German words in byte strings; the keys of voicemill never meet those of Stimmwerk |
| Port of the web page (`webseite.sh:8`, `:34`, `werkzeuge/webseite.py:72`, `tests/test_webseite.py:745`, `:750-751`, `:909`, README and `SECURITY.md`; since v0.52.0) | default 8096, example of another port 8097, instead of 8095 and 8096 | both pages may run on one device (see "Runtime names"); `compare_structure.py` reports one unit of `tests/test_webpage.py` for it |
| Speed for the estimate of the web page (`werkzeuge/webseite.py:84-86`, since v0.52.0) | 16.0 characters per second of audio and 34.0 per second of compute time instead of 13.8 and 30.0 | measured with English text on a Mac mini M4 Pro on 2026-12-23: 855 characters gave 54 to 56 s of audio with `narrator` and 51 s with `coworker` (16.0 lies between the two), in 25 to 28 s of compute time with `narrator` and 22 s with `coworker`. The compute time of `qwen.py` begins after the model is loaded, so the load time comes on top; the slower run with `narrator` took 29.6 s in all, the page estimates 29 s. That was at temperature 0.9; at 0.5 `narrator` came to 32 characters per second on 2026-12-27 (20834 characters in 648 s), so 34.0 stays. With `colleague` the estimate is far too short, 10 characters per second at 0.9, because almost every chunk is computed four times |
| Line of the check area `Ausgabe` for `"stillstand": "laden"` (`hook_einrichtung.py:238-241`, only for a service of Stimmwerk v0.56.0) | dropped; `compare_structure.py` reports `_output_check()` for it | voicemill never released a service that reports it: v0.53.0 to v0.57.0 are ported together |
| Measurements of Stimmwerk v0.53.0 to v0.57.0 (351 approvals and their calls, the result 0.03 to 0.12 s after the answer, 1218 aborts over a virtual output device, 3 hangs in 1045 aborts and 2638 jobs, the fading of laughs and sighs on 2026-12-23, the restart of a hanging service after 13 s, 431 loads, the probe of Core Audio, the hang of coreaudiod on 2026-12-24, 6207 answers against the filter for credentials, SoundSource 6.3.1, the web page on Linux, 28 PDFs with PyMuPDF 1.26.7) | taken over where they appear, marked as measured or checked on Stimmwerk | the code is the same; the restart, the report of a hanging Core Audio and the settled questions of voicemill have not been tried in operation |
| Measurements of Stimmwerk v0.58.0 and v0.59.0 (469 approvals from 2026-12-22 to 2026-12-24 of which 128 waited the full three seconds, 316 approvals and the command finished after a second, 60 approvals up to 24.5 s, the 18 ends of the service by T3 Code on 2026-12-24, 91 interruptions from 2026-12-07 to 2026-12-26) | taken over where they appear, marked as measured on Stimmwerk | the code is the same; the switch, the ID supplied later and the detached service of voicemill have not been tried in operation |
| Measurements of Stimmwerk v0.60.0 (temperature 0.5 against 0.9 on 211 chunks with three seeds, 30 instead of 88 of 633 without run-on, 22 % less compute time; the threshold 0.95 on 196 chunks of one cloned voice; the blind listening tests; the rejected ways temperature 0.7 and `top_p` 0.9 with 19 and 21 instead of 38 of 211) | taken over, marked as measured on Stimmwerk with German text; the English values stand next to them in `README.md`, the one for the temperature also in `tools/qwen.py` | measured on 2026-12-27 with 45 chunks of the README and two seeds: `narrator` 1 of 90 without run-on at 0.9 and at 0.5 (1.24 and 1.14 attempts per chunk), `colleague` 89 of 90 at 0.9, voice similarity 0.987 or higher throughout. One attempt per chunk at 0.5: `colleague` 0 of 22 (also 0 of 22 at 0.9, and none at the eight silence thresholds tried from −45 to −25 dB), `coworker` 9 of 9, `coworker-young` and `lecturer` 8, `devotional` 3, `marketing` 2. The value 0.5 and the threshold of the run-on stay as upstream; the rejected ways have not been repeated and 0.5 has not been compared by ear |
| Section "Vocal sounds" in the integration README: the slip of the voice after a single exclamation (4 of 17 runs) | taken over, marked as heard on one German voice and not checked in English | listening finding of upstream |
| Folding of `ä`, `ö`, `ü` to `ae`, `oe`, `ue` in the name of a vocal sound (`werkzeuge/laute.py:72-76`, since v0.55.0) | dropped; `vocal_name()` only normalizes to NFC and ignores case | German file names only; `compare_structure.py` reports one unit of `tools/vocals.py` for it |
| Order of the imports in `WithVoice.setUp` (`tests/test_laute.py:46-49`, since v0.55.0) | `vocals` after `soundfile` instead of `laute` before `numpy` | isort; `compare_structure.py` reports one unit of `tests/test_vocals.py` for it |
| Checks of the web page (Stimmwerk v0.52.0: signal, failing server, start at login, Safari by hand, 876 characters in 34 s) | README names what ran with the English page on 2026-12-23 and marks the rest as checked on Stimmwerk | the code is the same; only the page in Chromium and WebKit was run again |
| Voice `coworker-young` (`kollegin-jung` upstream, since v0.52.0) | one description, four runs, all four female and complete; the operator chose run 2 by ear; raised by 0.7 dB to the loudness of `colleague.wav` | upstream chose from 36 runs with six descriptions; the description that kept the pitch low was taken over from there. Fundamental frequency and pitch range measured on the reference only, the cloned answers not |
| Half emoji in `SURROGAT`, `SURROGAT_MOEGLICH` (`claude_sprechen.py:1058-1059`, since v0.60.1) and in `tests/test_claude_code.py` | written as `\U0000d800` instead of `\ud800`; the docstring of `json_read()` describes the half emoji in words | the same escape in Python, as for the other invisible characters |
| Thresholds of the foreign voice in the service (`werkzeuge/sprechdienst.py`, 0.945, 0.965 and 0.4, measured upstream on 2026-12-28 on 788 chunks of a cloned German voice, since v0.61.0) | same values, checked in English | measured on 2026-12-29 with 48 streamed sentence beginnings of each of the seven voices: none of the 336 counts as foreign to its own voice (similarity from 0.966 on, without the common part from 0.28 on, `devotional`); a sentence of another voice is caught in 1693 of 2016 comparisons, for `colleague` in 279 of 288, for `narrator` in 72 %, between `coworker` and `coworker-young` in 7 of 96. 0.98 with 0.25 instead of 0.965 with 0.4 would catch 1786 without a false alarm, but only 0.03 away from a correct sentence |
| Measurements of Stimmwerk v0.61.0 and v0.62.0 (up to 3.1 s per device query and the 11 s hang while AirPods come or go, what the devices report, ffmpeg ignoring SIGTERM, 2026-12-29) and the check of the headphones switch on two device models (`integrationen/claude-code/README.md:1240`, `:1260`) | taken over where they appear, marked as measured or checked on Stimmwerk; the device models are named as "a desktop Mac" and "a laptop" | the code is the same; the pause by hand, the missed answers and the headphones switch of voicemill have not been tried in operation |
| Titles of the actions for Shortcuts (since v0.65.0) | the name stays in lower case (`Stop voicemill`), also at `Set voicemill volume` | the app writes its name that way everywhere (`Quit voicemill`); titles may change later, the identifiers may not |
| Paragraph on Stimmwerk and voicemill on one Mac in `app/README.md`, "Keyboard shortcuts" (since v0.64.0) | added; upstream does not have it | three of the four suggestions are the same in both apps, and both register exclusively |
| Measurements of Stimmwerk v0.64.0 and v0.65.0 (registration of the keyboard shortcuts, the ⌃-click and T3 Code on 2026-12-30 under macOS 27.3.1; 1 to 2 MB per shortcut from the terminal) and the trial of the actions in the Shortcuts app | taken over where they appear, marked as measured on Stimmwerk | the code is the same; keyboard shortcuts and actions of voicemill have been checked only with a fake core and in the metadata of an unsigned build |
| More cases in `test_tone_counts_for_exactly_one_sentence` (`tests/test_laute.py:116`, since v0.67.0) and two in `SelectedText` (`tests/test_hoerfassung.py:425-547`) | where an abbreviation ends the sentence (`No.` as an answer, `300 ms.`, `May 3.`, `etc.`) and where not (`Prof.`, `Fig. 3`, `etc. are`); a month after the end of a sentence, `March` as a verb | they secure the English rules of `_SENTENCE_END`, `_ABBREVIATION` and `_MONTHS`; `compare_structure.py` reports one unit of `tests/test_vocals.py` and one of `tests/test_readaloud.py` for it |
| Serious recording (`werkzeuge/qwen.py:105-107`, `integrationen/claude-code/README.md:1109`; 8.0 instead of 11.2 semitones, 188 instead of 202 Hz with `kollegin-jung`) | measured with `coworker-young` on 2027-01-02, four sentences, four runs each: 7.4 instead of 9.5 semitones, 208 instead of 209 Hz | depends on the voice |
| Length of the serious recording in `tests/test_claude_code.py:555` (8 to 20 seconds) | 7 to 20 seconds | the chosen recording is 7.52 s long; `compare_structure.py` reports one unit for it |
| Measurements of Stimmwerk v0.66.0 to v0.67.0 (59 of 235 approvals rejected 0.05 to 0.07 s before the hook, transcripts of workflow subagents with Claude Code 2.1.358, the cheerful recording, the download that went on after the abort, the memory while streaming; in the app the request of `linkd` after 30 s, the service entry after 1 s instead of 11 s, the sound `Bottle`, the focus and the parameters in Shortcuts, 2026-12-31 and 2027-01-01 under macOS 27.3) | taken over, marked as measured, checked or seen on Stimmwerk | the code is the same; the app of voicemill has not been tried with them yet |

## Voices

Made on 2026-11-28 (`colleague` and `coworker` on 2026-11-30, `coworker-young` on 2026-12-23) with `mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit`
(`lang_code="english"`, at most 400 tokens), two candidates per role, each cloned with the
same sample text at tempo 1.2. The operator chose by ear. Every reference was transcribed back
with Whisper large-v3 and matched its text word for word ("one" written as "1").

Every description includes "clear pronunciation in a neutral American accent".

| Voice | Chosen | Reference | Sample | Description |
|---|---|---|---|---|
| `narrator` | candidate 2 | 14.0 s | 22.0 s | An American audiobook narrator, male, middle-aged, sonorous warm voice. Expressive and narrative like a non-fiction podcast: strong intonation, questions sound like questions, important points are stressed. |
| `lecturer` | candidate 2 | 12.0 s | 20.9 s | An American male speaker, middle-aged, warm voice. Lively, engaged delivery like an enthusiastic lecturer: stresses key words, varies pitch and pace clearly, makes small suspense pauses before important points. |
| `devotional` | candidate 1 | 14.9 s | 21.9 s | An American male speaker, older, deep, warm and gentle voice. Calm, reflective delivery like a pastor leading a quiet devotional: slow pace, relaxed intonation, thoughtful pauses, quiet intensity, never rushed and never theatrical. |
| `marketing` | candidate 2 | 14.3 s | 21.8 s | An American male speaker, middle-aged, warm, natural voice. Calm conversational tone, close to the listener, like someone showing a colleague a tool at their desk: friendly, confident and low-key. |
| `colleague` | candidate 1 of 3 (run 2 dropped "I'm" in the reference) | 12.9 s | 18.1 s | An American male speaker, middle-aged, calm, deep and dry voice. Matter-of-fact, focused tone like an experienced developer who briefly tells a colleague where things stand: even, relaxed, little pitch variation, no suspense pauses, questions sound like questions. |
| `coworker` | candidate 3 of 3 (all three valid), raised by 3.0 dB to −20.8 LUFS | 13.8 s | 19.5 s | An American woman in her late thirties, calm, natural female voice in a low to medium pitch. Matter-of-fact, focused conversational tone, like an experienced software developer briefly telling a colleague the status: even, relaxed, little pitch variation, no dramatic pauses, questions sound like questions. |
| `coworker-young` | candidate 2 of 4 (all four valid), raised by 0.7 dB to −20.8 LUFS | 13.9 s | 19.3 s | An American woman in her mid-twenties, warm, natural female voice in a low to medium pitch. Relaxed, friendly conversational tone, like a trusted colleague at the next desk telling you how things stand: awake and curious, calm and unhurried, lively melodic intonation, a gentle smile in the voice, questions sound like questions. Her voice is soft and round, full and mellow, not breathy. |

The reference texts are in `voices/<name>.txt`; `narrator` and `lecturer` share one, as in
Stimmwerk, and so do `colleague` and `coworker`, as `kollege` and `kollegin` upstream. The
description of `coworker` follows the English description upstream gave `kollegin` (made with
`.claude/sync/make_voice.py`); fundamental frequency 186 Hz against 94 Hz for `colleague`. The sample text was two paragraphs, 64 words; for `colleague` two other paragraphs,
72 words, also transcribed back word for word. The reference of `colleague` sounds like an answer
in Claude Code, as upstream: technical words (hook, release, commit) and a question at the end,
because the cloned voice takes over the intonation of the recording. The recommended tempo of
`marketing` and `colleague` was not tested by listening; the hook script keeps 1.1 from
Stimmwerk. Since Stimmwerk v0.23.0 `colleague` is the default voice of the hook script, of
`speak.md` and of the app (`Identity.defaultVoice`) instead of `marketing`.

`coworker-young` was made on 2026-12-23 with a text of its own, good news with a question at the
end, as `kollegin-jung` upstream. Fundamental frequency 230 Hz, pitch range 16.2 semitones, against
186 Hz and 9.2 semitones for `coworker`. Whisper wrote "docks" for "docs" in three of the four
candidates; the two words sound the same, so they counted as complete.

`coworker-young/serious` was made on 2027-01-02 from the voice itself: the base model
(`mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit`) cloned the text in `voices/coworker-young/serious.txt`
from `coworker-young.wav` in eight runs, all word for word. The operator chose run 7 by ear from the
three with the flattest or lowest samples; raised by 2.3 dB to −20.8 LUFS, 7.5 s.

## Sync log

One line per run: date, Stimmwerk tag from and to, voicemill version.

| Date | Stimmwerk from | Stimmwerk to | voicemill |
|---|---|---|---|
| 2026-11-28 | (none) | v0.16.2 | 0.1.0 |
| 2026-11-29 | v0.16.2 | v0.19.0 | 0.2.0 |
| 2026-11-29 | v0.19.0 | v0.21.0 | 0.3.0 |
| 2026-11-30 | v0.21.0 | v0.22.1 | 0.4.0 |
| 2026-11-30 | v0.22.1 | v0.25.0 | 0.5.0 |
| 2026-11-30 | v0.25.0 | v0.28.0 | 0.6.0 |
| 2026-12-02 | v0.28.0 | v0.30.0 | 0.7.0 |
| 2026-12-02 | v0.30.0 | v0.35.0 | 0.8.0 |
| 2026-12-04 | v0.35.0 | v0.38.0 | 0.9.0 |
| 2026-12-06 | v0.38.0 | v0.41.0 | 0.10.0 |
| 2026-12-08 | v0.41.0 | v0.43.0 | 0.11.0 |
| 2026-12-17 | v0.43.0 | v0.44.0 | 0.12.0 |
| 2026-12-18 | v0.44.0 | v0.47.0 | 0.13.0 |
| 2026-12-20 | v0.47.0 | v0.50.0 | 0.14.0 |
| 2026-12-22 | v0.50.0 | v0.51.0 | 0.15.0 |
| 2026-12-23 | v0.51.0 | v0.52.0 | 0.16.0 |
| 2026-12-24 | v0.52.0 | v0.57.0 | 0.17.0 |
| 2026-12-27 | v0.57.0 | v0.60.0 | 0.18.0 |
| 2026-12-29 | v0.60.0 | v0.62.0 | 0.19.0 |
| 2026-12-30 | v0.62.0 | v0.63.0 | 0.20.0 |
| 2026-12-31 | v0.63.0 | v0.65.0 | 0.21.0 |
| 2027-01-02 | v0.65.0 | v0.67.0 | 0.22.0 |
