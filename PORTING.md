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
| Tag | `v0.35.0` |
| Commit | `999f982a055466b45c1cd80a115501ca4ee1e1fa` |
| Read from | the tag (`git show v0.35.0:<path>`), never the working tree |

## Port status

Update this table at the end of each session; a new session continues from here.

| Phase | State | Notes |
|---|---|---|
| 1. Read upstream, list language-bound places | done (2026-11-28) | all 35 files of `v0.16.2` read; list in "Rewritten, not translated" |
| 2. Glossary and runtime names | done (2026-11-28) | confirmed by the operator: `SPEAK_*`, `readaloud`, stop words `shh`, `shush`, `hush`, `quiet`, rest of the glossary as written |
| 3. Port code, tests, workflows | done (2026-11-28) | all code, tests and workflows of the file map ported; 169 tests as upstream, all passing on 2026-11-28 (including the ones that need `voices/narrator.*` and Metal); `LICENSE` identical to upstream, file modes as upstream |
| 4. English voices | done (2026-11-28) | four voices in `voices/`, see "Voices" below |
| 5. Documentation, local commands, workbench | done (2026-11-28) | README, CHANGELOG, THIRD_PARTY_LICENSES, integration README, `.claude/commands/release.md` and `sync-upstream.md`; workbench: `VOICEMILL.md`, `STIMMWERK.md`, `CLAUDE.md`, `docs/README.md`, `bin/sync.sh` |
| 6. Review and release v0.1.0 | done (2026-11-28) | release review in its own session, verdict: ready to release; v0.1.0 published by `release.yml`, `lint.yml` green on `main` |

## File map

Every tracked file of Stimmwerk `v0.35.0` (96 files) and its counterpart.

| Stimmwerk | voicemill | How |
|---|---|---|
| `.github/workflows/app.yml` | `.github/workflows/app.yml` | ported; environment `signing`, paths, jobs and messages English |
| `.github/workflows/lint.yml` | `.github/workflows/lint.yml` | ported; job `hoerfassung` becomes `readaloud`, paths and messages English |
| `.github/workflows/release.yml` | `.github/workflows/release.yml` | ported; release chain with tap `fidpa/homebrew-voicemill`, jobs and messages English |
| `.gitignore` | `.gitignore` | ported; `*_hoerfassung.txt` becomes `*_readaloud.txt`, `*.stuecke/` becomes `*.chunks/` |
| `app/Info.plist` | `app/Info.plist` | ported; `@KENNUNG@` becomes `@IDENTIFIER@`, development region `en` |
| `app/Quellen/Stimmwerk/Einrichtung.swift` | `app/Sources/voicemill/Setup.swift` | ported; options and JSON keys after the glossary |
| `app/Quellen/Stimmwerk/Kennung.swift` | `app/Sources/voicemill/Identity.swift` | ported; names and paths of voicemill |
| `app/Quellen/Stimmwerk/Kern.swift` | `app/Sources/voicemill/Core.swift` | ported; `LANG` default `en_US.UTF-8` |
| `app/Quellen/Stimmwerk/Menue.swift` | `app/Sources/voicemill/MenuBar.swift` | ported; subcommands and JSON keys after the glossary |
| `app/Quellen/Stimmwerk/Symbol.swift` | `app/Sources/voicemill/Symbol.swift` | ported; same drawing |
| `app/Quellen/Stimmwerk/Texte.swift` | `app/Sources/voicemill/Texts.swift` | rewritten (visible texts English) |
| `app/Quellen/Stimmwerk/Zustand.swift` | `app/Sources/voicemill/ServiceState.swift` | ported; state values after the glossary |
| `app/Quellen/Stimmwerk/main.swift` | `app/Sources/voicemill/main.swift` | ported |
| `app/README.md` | `app/README.md` | ported |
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
| `README.md` | `README.md` | rewritten in English, same sections; first paragraph names Stimmwerk as the original |
| `THIRD_PARTY_LICENSES.md` | `THIRD_PARTY_LICENSES.md` | ported; voice section describes the English voices |
| `einrichten.sh` | `setup.sh` | ported |
| `integrationen/claude-code/README.md` | `integrations/claude-code/README.md` | ported |
| `integrationen/claude-code/claude_sprechen.py` | `integrations/claude-code/claude_speak.py` | ported; spoken sentences and stop words rewritten |
| `integrationen/claude-code/sprechen.md` | `integrations/claude-code/speak.md` | rewritten (rules for spoken English) |
| `requirements.txt` | `requirements.txt` | copied; same pins |
| `requirements-linux.txt` | `requirements-linux.txt` | ported; same pins, comments English |
| `requirements-windows.txt` | `requirements-windows.txt` | ported; same pins, comments English |
| `ruff.toml` | `ruff.toml` | ported; comments English |
| `sprechen.sh` | `speak.sh` | ported |
| `stimmen/andacht.txt`, `.wav` | `voices/devotional.txt`, `.wav` | new English recording (Phase 4) |
| `stimmen/dozent.txt`, `.wav` | `voices/lecturer.txt`, `.wav` | new English recording (Phase 4) |
| `stimmen/erzaehler.txt`, `.wav` | `voices/narrator.txt`, `.wav` | new English recording (Phase 4) |
| `stimmen/kollege.txt`, `.wav` | `voices/colleague.txt`, `.wav` | new English recording (2026-11-30, see "Voices") |
| `stimmen/kollegin.txt`, `.wav` | `voices/coworker.txt`, `.wav` | new English recording (2026-11-30, see "Voices"); text the same as `colleague.txt`, as upstream |
| `stimmen/marketing.txt`, `.wav` | `voices/marketing.txt`, `.wav` | new English recording (Phase 4) |
| `tests/atem_referenz.py` | `tests/breath_reference.py` | ported |
| `tests/beispiel_pdf.py` | `tests/sample_pdf.py` | rewritten: English sample text with the English cases |
| `tests/erwartet/atem_referenz.json` | `tests/expected/breath_reference.json` | copied (one line); only the keys `erzeugt_mit` and `varianz` change |
| `tests/erwartet/hoerfassung.txt` | `tests/expected/readaloud.txt` | regenerated from the English sample PDF |
| `tests/erwartet/pruefen.txt` | `tests/expected/check.txt` | regenerated from the English sample PDF |
| `tests/test_atem.py` | `tests/test_breath.py` | ported |
| `tests/test_claude_code.py` | `tests/test_claude_code.py` | ported |
| `tests/test_hoerfassung.py` | `tests/test_readaloud.py` | ported |
| `tests/test_linux.py` | `tests/test_linux.py` | ported; messages of `setup.sh` English |
| `tests/test_modelle.py` | `tests/test_models.py` | ported |
| `tests/test_sprechdienst.py` | `tests/test_speech_service.py` | ported |
| `tests/test_windows.py` | `tests/test_windows.py` | ported; messages of `setup.sh` and `qwen_gguf.py` English |
| `tests/test_zeiten.py` | `tests/test_timings.py` | ported; English sample sentences |
| `vorlesen.sh` | `narrate.sh` | ported |
| `werkzeuge/atem.py` | `tools/breath.py` | ported (since v0.27.0 numpy and scipy instead of PyTorch) |
| `werkzeuge/hoerfassung.py` | `tools/readaloud.py` | rewritten for English text (see below); structure kept |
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
| `werkzeuge/zeiten.py` | `tools/timings.py` | ported |

Untracked upstream files with a local counterpart (gitignored on both sides):

| Stimmwerk | voicemill | How |
|---|---|---|
| `.claude/commands/release.md` | `.claude/commands/release.md` | derived, English release texts |
| (none) | `.claude/commands/sync-upstream.md` | voicemill only: the sync procedure |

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
| probe file of `qwen_gguf.py probe` (since v0.29.0): `faktor`, `geraet`, `zeit`; device list of `geraete()`: `name`, `beschreibung`, `typ`, `frei`, `gesamt` | `factor`, `device`, `time`; `devices()`: `name`, `description`, `type`, `free`, `total` |

### Files and directories inside the repo

| Stimmwerk | voicemill |
|---|---|
| `werkzeuge/` | `tools/` |
| `integrationen/` | `integrations/` |
| `stimmen/` | `voices/` |
| `tests/erwartet/` | `tests/expected/` |
| `<name>_hoerfassung.txt` | `<name>_readaloud.txt` |
| `<name>.stuecke/` | `<name>.chunks/` |
| voices `erzaehler`, `dozent`, `andacht`, `marketing`, `kollege` (since v0.23.0), `kollegin` (since v0.26.0) | `narrator`, `lecturer`, `devotional`, `marketing`, `colleague`, `coworker` (English has no female form of `colleague`) |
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

### `tools/qwen.py`

Already English except: `VOICES_DIR` points to `voices`, `DEFAULT_VOICE = "narrator"`,
`lang_code="english"`, `--stuecke` becomes `--chunks`, log messages English. Since v0.24.0
`PTX_ORDNER` becomes `PTX_DIR` and `IN_TEILEN` becomes `IN_PARTS`. Since v0.29.0 `WINDOWS`
stays, `modell_laden()` becomes `load_tts_model()` (`load_model` is the name in mlx-audio),
`referenz_laden(model, stimme)` becomes `load_reference(model, voice)`, `modell_kennung()`
becomes `model_id()`, the parameter `abbruch` of `synthesize_chunk()` becomes `abort`, and its
locals `ton`, `schritte` become `sound`, `steps`.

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

### `app/`

| Stimmwerk | voicemill |
|---|---|
| `kennung.sh`: `NAME`, `KENNUNG`, `KERN`, `BAU`, `PY_VERSION`, `MACOS_MIN`, `BUNDLE` | `identity.sh`: `NAME` (`voicemill`), `IDENTIFIER` (`io.github.fidpa.voicemill`), `CORE` (`voicemill`), `BUILD_ROOT`, rest unchanged |
| placeholder `@KENNUNG@` | `@IDENTIFIER@` |
| shell `APP_ORDNER`, `fehler()`, `schritt()`, `lock_schreiben()`, `aufraeumen()` | `APP_DIR`, `error()`, `step()`, `lock_write()`, `cleanup()` |
| `bauen.sh`: `KURZ`, `QUELLE`, `ZIEL`, `STIMMEN`, `KERN_DATEIEN`, locals `zeile`, `datei`, `paket`, `lizenz` | `build.sh`: `SHORT`, `SOURCE`, `TARGET`, `VOICES`, `CORE_FILES`, `line`, `file`, `package`, `license` |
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

### `tests/sample_pdf.py`

| Stimmwerk | voicemill |
|---|---|
| `BREITE`, `HOEHE`, `LINKS`, `RECHTS`, `SATZSPIEGEL` | `WIDTH`, `HEIGHT`, `LEFT`, `RIGHT`, `TEXT_AREA` |
| `CSS` (class `.titel`) | `CSS` (class `.title`) |
| `DECKBLATT`, `INHALT`, `SEITE_3`, `SEITE_4` | `COVER`, `CONTENTS`, `PAGE_3`, `PAGE_4` |
| `_kopfzeile()`, `_fussnote()`, `erzeuge()` | `_header()`, `_footnote()`, `generate()` |
| locals `pdf`, `nummer`, `html`, `seite` | `pdf`, `number`, `html`, `page` |

### `tests/test_readaloud.py`

| Stimmwerk | voicemill |
|---|---|
| `REPO`, `ERWARTET`, `NEU` | `REPO`, `EXPECTED`, `UPDATE` |
| `_werkzeug()` | `_tool()` |
| class `Hoerfassung` | `ReadAloud` |
| `hoerfassung_pfad`, `_vergleiche()` | `readaloud_path`, `_compare()` |
| `test_hoerfassung`, `test_pruefen` | `test_readaloud`, `test_check` |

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

Places in Stimmwerk `v0.35.0` that depend on German and get English replacements instead of a
translation. Line numbers refer to the upstream file at the tag.

| Upstream place | What it does | English replacement |
|---|---|---|
| `werkzeuge/hoerfassung.py:100` `_ORD` | German ordinal stems | English ordinals (`first` … `thirty-first`) |
| `hoerfassung.py:108` `_ADVERB` | `Erstens` … `Zehntens` for numbered list items | `First` … `Tenth` |
| `hoerfassung.py:110` `_MONTHS` | German month names | English month names |
| `hoerfassung.py:118-120` `_DATIVE`, `_NOMINATIVE` | case endings of ordinals | dropped: English ordinals do not inflect |
| `hoerfassung.py:131` `_ABBREVIATIONS` | `z. B.`, `vgl.`, `§`-style legal abbreviations | English abbreviations: `e.g.`, `i.e.`, `cf.`, `etc.`, `vs.`, `approx.` (also capitalized), `Dr.`, `Prof.`, `Mr.`, `Mrs.`, `No.`, `p.`/`pp.`, `ch.`, `fig.`, `vol.`, `ed.`, `et al.`; `§` becomes `section` |
| `hoerfassung.py:203-209` `_SPELL`, `_QWEN_NO_SPELL` | acronyms espeak read as words | English list of acronyms the voice reads as words but should spell; starts with `IT` and `US`, not yet checked by listening, and grows from listening tests |
| `hoerfassung.py:214` `_EXPAND` | German compound abbreviations and law codes | English expansions found in the sample texts (`U.S.` and units such as `TWh`); `EUR 50` becomes `50 euros` (amount first, as spoken); German law codes dropped |
| `hoerfassung.py:269-294` `_ESPEAK_EXPAND`, `_QWEN_EXPAND` | Piper phonetic spellings | dropped with the Piper branch |
| `hoerfassung.py:297-380` gender rules | generic masculine | dropped: English has no gender star forms |
| `hoerfassung.py:383-432` `_PHRASES`, `_ANGLICISMS`, `_STEMS` | English terms respelled for espeak | dropped with the Piper branch |
| `hoerfassung.py:437` `_HEADING_RE` | heading start `[A-ZÄÖÜ„"]` | `[A-Z"“]` |
| `hoerfassung.py:438` `_BACK_MATTER_RE` | `Glossar`, `Literaturverzeichnis`, … | `Glossary`, `Bibliography`, `References`, `Index`, `List of Abbreviations`, `Works Cited`, `Table of Cases` |
| `hoerfassung.py:454` `_sogenannt()` | ending of `sog.` | dropped: `so-called` does not inflect |
| `hoerfassung.py:464` `_date()` | `25.05.2018` to `25. Mai 2018` | ISO `2018-05-25` to `May 25, 2018`; slashed dates stay, they are ambiguous between US and UK order |
| `hoerfassung.py:471` `_ordinals()` | ordinals before months and after articles | `May 3` and `3 May` read as `May third`, `the third of May`; `3rd edition` to `third edition` |
| `hoerfassung.py:509` `_ROMAN_AFTER` | Roman numerals after `Anhang`, `Kapitel`, … | after `Annex`, `Appendix`, `Chapter`, `Part`, `Volume`, `Book`, `Title`, `Section`, `Class`, `Phase`, `Stage`, `Act`, `World War`; `München` and `Artikel N` dropped |
| `hoerfassung.py:539` `_arrows()` | `→` as `zu`, `also`, `Daraus folgt:` | `to`, `so`, `It follows:` |
| `hoerfassung.py:549` `speakable()` | German rules (`Abs.`, `S.`, `ff.`, `bis`, `oder`, `Strich`, `hoch`, `bedeutet`, `plus`, `und`, `Euro`) | English rules (`p.`, `ff.` as `and following`, ranges with `to`, `or`, `slash`, `to the power of`, `means`, `plus`, `and`, `euros`, `dollars`) |
| `hoerfassung.py:632` `_list_marker()` | `Erstens:`, `Nummer n:`, `Ziffer`, `Buchstabe`; `(?!Jh\.)` keeps `19. Jh.` from becoming a list item | `First:`, `Number n:`, `Item`, `Letter`; the `Jh.` exception dropped, English writes `19th c.` without a period after the number |
| `hoerfassung.py:648-674` `_item_end()`, `_terminate()` | conjunctions `und`, `oder`, `sowie`, `beziehungsweise` | `and`, `or`, `as well as`, `respectively` |
| `hoerfassung.py:715-774` English quote handling | drops English quotes in German text | dropped: in English text there is nothing foreign to drop |
| `hoerfassung.py:823` captions `Abbildung`, `Tabelle` | figure captions read aloud | `Figure`, `Table` |
| `hoerfassung.py:834`, `pdf_zu_text.py:703` | margin note marker `[Randnotiz: …]` | `[Margin note: …]` |
| `hoerfassung.py:862`, `:868` | `Kapitel`, `Abschnitt`, `Stichwort:` | `Chapter`, `Section`, `Note:` |
| `hoerfassung.py:896` | OCR language `deu` | `eng` |
| `hoerfassung.py:939` | output suffix `_hoerfassung.txt` | `_readaloud.txt` |
| `pdf_zu_text.py:269` `_PAGE_NUMBER_RE` | `Seite`, `von` beside `Page`, `of` | `Page`, `of` only |
| `pdf_zu_text.py:289` `_COORDINATING` | German conjunctions after a hyphen (`Rechts- und`) | `and`, `or`, `nor`, `to`, `as`, `than`, `versus`, `vs`, `vs.` |
| `pdf_zu_text.py:649` `_NOTE_FUNCTION_WORDS` | German function words | English function words (`and`, `or`, `the`, `of`, `for`, `in`, `with`, …) |
| `pdf_zu_text.py:868` | page markers `[Seite N]`, `[PDF-Seite N]` | `[Page N]`, `[PDF page N]`; `readaloud.py` splits on the English markers |
| `pdf_zu_text.py:183`, `:880` | install hint `apt install tesseract-ocr-deu` (German OCR data) | `apt install tesseract-ocr`, which brings the English data along |
| `werkzeuge/pruefen.py:25` `WPM_ROH` | 125 words per minute, measured on German | kept at 125 until measured on English (Phase 4) |
| `werkzeuge/pruefen.py:46-67` | German report lines, tempo with a decimal comma, `[A-ZÄÖÜ]` in the acronym pattern, `Nummer 19: Jh.` | English report lines, tempo with a decimal point, `[A-Z]`, `Number 19: c.` |
| `hoerfassung.py:123` `ordinal(n, ending)` | ordinal with a case ending | `ordinal(n, written)`: the word from `_ORD`, else the written form unchanged |
| `hoerfassung.py:754-774` `_drop_english_quotes()` | besides dropping quotes it capitalizes every sentence start | the capitalization stays as `_sentence_case()`; the dropping is gone |
| `werkzeuge/qwen.py:190` | `lang_code="german"` | `lang_code="english"` |
| `werkzeuge/sprechdienst.py:405` sentence split | no split after `digit.` (German ordinals: `am 26. November`) | no split after common English abbreviations (`Mr.`, `Mrs.`, `Ms.`, `Dr.`, `St.`, `No.`, `vs.`, `e.g.`, `i.e.`); English ordinals have no period |
| `integrationen/claude-code/claude_sprechen.py:190-205` | headings and preambles quoted from `sprechen.md` | the English headings of `speak.md` |
| `claude_sprechen.py:232-324` `HINWEISE`, `RUECKFRAGE`, `ERSATZ` | spoken notices | `Claude is waiting for your approval.`, `Claude is waiting for your input.`, `Claude has a question for you.`, `Done, the answer is in the text.` |
| `claude_sprechen.py:335-336` `MARKE` | reads `sprechen` and, since v0.19.1, `speak`, the marker of voicemill | mirrored: reads `speak` and `sprechen`, the marker of Stimmwerk; the comment says the measurement (20 of 52) was taken in the opposite direction |
| `claude_sprechen.py:363` `STOPPWORTE` | `psst`, `pst`, `still`, `ruhe` | `shh`, `shush`, `hush`, `quiet` |
| `claude_sprechen.py:946` `ansage()` | `Aus <Projekt>.` | `From <Project>.` |
| `claude_sprechen.py:1995-2001`, `:4028` | replies of the mute switch and stop word | English sentences |
| `claude_sprechen.py:3135` | `Hinweis`/`Hinweise` plural | `notice`/`notices` |
| `claude_sprechen.py:392`, `:457`, `:3109`, `:3681` | `Stimmwerk.app` in the app path and the player messages; `Stimmwerk läuft aus …` | `voicemill.app`; `voicemill runs from …, first drag the app into the Applications folder` |
| `claude_sprechen.py:3411` `pruefwert()` | salt bytes `b"leer"`, `b"datei\0"` | `b"empty"`, `b"file\0"`; the check value is only compared within one installation |
| `claude_sprechen.py:1897` `_seit()` | mute time as `%d.%m. %H:%M` (German date order, no year) | `%Y-%m-%d %H:%M` (ISO, unambiguous in English) |
| `claude_sprechen.py:3162-3165` `PORT_SKRIPT`, `:2990-2993` | path of the hook script of voicemill; `auch voicemill ist eingetragen …` | mirrored: `ORIGINAL_SCRIPT` with the path of the hook script of Stimmwerk; `Stimmwerk is registered too …`; the test asserts the mirrored sentence and a path of Stimmwerk |
| `claude_sprechen.py:3519` comment `vor v0.21.0` | version in which the guard came | `before v0.3.0`, the voicemill release that ported it |
| `integrationen/claude-code/sprechen.md:61-129` | rules for spoken German (`Du-Ansprache`, numbers as spoken German, `Täg`) | rules for spoken English; the rule "write by ear where the voice reads German" is dropped |
| `stimmen/*.txt` | German reference texts | English reference texts (Phase 4) |
| `tests/beispiel_pdf.py` | German sample script | English sample script with the English cases |
| `tests/erwartet/*.txt` | expected German output | regenerated from the English sample |
| tests asserting German strings (`test_claude_code.py`, `test_sprechdienst.py`) | `Aus Notizen.`, `Fertig, …`, stop words, `Gesprächsmodus: stumm hier …`, check output, markers before a question (`Version null Komma fünfzehn ist draußen.`), messages of `datei` (`Kein Rechner zum Rechnen`, `Kein Ton von`, since v0.24.0), messages of `einrichten.sh` in `test_linux.py` | English strings from the replacements above (`Version zero point fifteen is out.`, `No computer to compute`, `No sound from`), the English messages of `setup.sh` |
| all scripts and docs | German messages, help texts, comments | English |
| `app/Quellen/Stimmwerk/Texte.swift:7-183` | menu, messages and setup window, sample sentence | English texts of the same length and tone; sample sentence `This is how voicemill sounds when Claude answers.`; `Lokale deutsche Sprachausgabe` becomes `Local English speech output`, `/sprechen` becomes `/speak`, `vorlesen.sh` becomes `narrate.sh` |
| `app/Quellen/Stimmwerk/Kern.swift:49` | `LANG` default `de_DE.UTF-8` | `en_US.UTF-8` |
| `app/Quellen/Stimmwerk/Einrichtung.swift:118`, `:139` | conflict recognized by `andere Installation` (text of `eintragen`); `Command /sprechen` | `other installation` (text of `register`); `Command /speak` |
| `app/Quellen/Stimmwerk/Menue.swift:507` | levels shown as `FEHLER: `, `Hinweis: ` | `ERROR: `, `Notice: ` as in `check` |
| `tests/test_zeiten.py:25-39`, `:60-70` | sample texts `Eins.`, `Zwei.`, `Erster Satz. Zweiter Satz.`, `Dritter Satz.` | `One.`, `Two.`, `First sentence. Second sentence.`, `Third sentence.` |
| `app/Info.plist:6` | `CFBundleDevelopmentRegion` `de` | `en` |
| `app/signieren.sh:9` | version example `0.19.1-dirty` instead of `0.20.0` | `0.2.0-dirty` instead of `0.3.0` |
| `werkzeuge/modelle.py` messages | `Keine Verbindung zu Hugging Face …`, `Zu wenig Platz …`, `… wird schon geladen.` | `No connection to Hugging Face …`, `Too little space …`, `… is already being loaded.`; the tests assert the English sentences |
| `app/Quellen/Stimmwerk/Texte.swift:66-72` `tempoZahl()`, `tempoEintrag()` | tempo with a decimal comma (`1,10 (Standard)`, since v0.30.0 also in the title `Tempo: 1,00`) | decimal point (`1.10 (default)`, `Tempo: 1.00`); `Identity.tempoValues` keeps the values as `set` writes them, as upstream |
| `app/Quellen/Stimmwerk/Menue.swift:403` comment `Ein Kern vor v0.28.0` | version that brought `gilt` | `A core before v0.6.0`, the voicemill release that ports it |
| `tests/test_claude_code.py:294` | README line starts with `- \`<name>\`: „` (German opening quote) | `- \`<name>\`: "` as in the English README |
| `tests/test_atem.py:134-149` | error messages matched by `Länge`, `zusammenhängend`, `hinaus`, `Schlüssel` | `length`, `contiguous`, `beyond`, `keys`, words of the English messages in `breath.py` |
| `tests/atem_referenz.py:86` comment `atem.py in v0.26.0` | last version with the PyTorch rebuild | `breath.py in v0.5.0`, the last voicemill release with it |
| `claude_sprechen.py:2175` `_wann()` | history time as `%d.%m. %H:%M` when not from today | `%m/%d %H:%M` (American order, no month names, so independent of the locale); `test_list_newest_first_with_count_and_short_preview` asserts it |
| `claude_sprechen.py:2226`, `:2242`, `:2247` | `Einträge gelöscht.`, `Der Verlauf ist leer.`, `(nicht gespielt)` | `entries deleted.`, `The history is empty.`, `(not played)`; the tests and `Texts.notPlayed` match them |
| `claude_sprechen.py` `STILL_STUMM`, `STILL_KEIN_GERAET`, `VERLAUF_QUELLE` | values `stumm`, `kein-geraet`, `verlauf` in the history files | `muted`, `no-device`, `history` |
| `werkzeuge/sprechdienst.py:196` `ANSAGE_PROJEKT` | project from the announcement `Aus <Projekt>.` | `From (.+?)\.?`, the announcement of `claude_speak.py` |
| `werkzeuge/qwen_gguf.py:78` `SPRACHE` | `"german"` for `clone()` | `"english"` |
| `qwen_gguf.py:90-94` `PROBE_SAETZE` | three German sentences of the conversation mode for the probe | three English sentences of the same kind and length |
| `qwen_gguf.py:99`, `:340-347` `FERNBETRIEB`, `einordnen()` | German ratings of the measured factor | English sentences; `test_rate` asserts `fluently`, `pauses`, `Not recommended` |
| `werkzeuge/qwen3_tts_gguf/` | comments, docstrings, messages and identifiers that Stimmwerk added in German to the adopted code (`DATEIEN`, `ELTERN_TAKT`, `STILLSTAND_FRIST`, `abbruch`, `Abgebrochen`, `_abbrechbar`, `schritte`, `eltern`, `dateien`, `namen`) | English (`FILES`, `PARENT_TICK`, `STALL_LIMIT`, `abort`, `Aborted`, `_abortable`, `steps`, `parent`, `files`, `names`); the Chinese comments of the original stay |
| `tests/test_windows.py` | German strings (`Hallo Welt.`, `Größe.`, `flüssig`, `Fernbetrieb`, `modelle.py laden`) | `Hello world.`, `Café.` (still not ASCII), `fluently`, `remote mode`, `models.py load` |
| `claude_sprechen.py:214-224` `STUMM_*` | words of the mute duration (`für`, `bis`, `morgen`, `uhr`, `eine`, `halbe stunde`, `minuten`, `stunden`) | `for`, `until`, `tomorrow`, `o'clock`, `an`, `half an hour`, `minutes`, `hours` plus `mins`, `hr`, `hrs`; `MUTE_ONE` stays a single word as upstream, so `an hour` counts and `a minute` does not; times stay on the 24-hour clock and a decimal comma (`1,5h`) is still accepted, as upstream; `compare_structure.py` reports the tuples of other length as one unit |
| `claude_sprechen.py:1901` `_bis_text()`, `Texte.swift:21` `stummBis()` | end of the deadline with a date as `%d.%m.` (`dd.MM.`) | `%m/%d` (`MM/dd`), as `_when()` |
| `claude_sprechen.py:1935`, `:2009` | messages of `stumm_schalten()` (`bis 17:30`, the duration not understood) and of `taste-stumm` | English sentences (`until 17:30`, `I did not understand the duration …`, `key-mute: "…" is not a duration`) |
| `claude_sprechen.py:247-263`, `:2336`, `:2375` | announcements of a question and an approval (`Claude fragt:`, `Erstens` … `Viertens`, `empfohlen`, `Dazu kommt eine weitere Frage`, `Claude wartet auf deine Freigabe für einen Befehl`) | `Claude asks:`, `First` … `Fourth`, `recommended`, `There is one more question in the window.`, `Claude is waiting for your approval for a command`; `RECOMMENDED` mirrored: matches `(Recommended)` and `(Empfohlen)` |
| `claude_sprechen.py:269-291`, `:2446-2470` `ABBRUCH_*`, `LIMIT_NAME`, `ZAHLWOERTER`, `ZEHNER`, `_zahlwort()`, `_limit_satz()` | fixed sentences of an abort; time of the limit as spoken German on the 24-hour clock (`dreiundzwanzig Uhr vierzig`, `ein Uhr`) | English sentences; the time stays on the 12-hour clock of the message (`eleven forty PM`, `one PM`, minutes below ten as `oh five`), English number words with a hyphen (`twenty-one`); `compare_structure.py` reports `_number_word` and `_limit_sentence` as different, not yet checked by listening |
| `claude_sprechen.py:1864` comment `die App vor v0.34.0`, `Zustand.swift:88`, `app/README.md:99`, `integrationen/claude-code/README.md:347`, `:351` | version that brought the mute deadline | `v0.8.0`, the voicemill release that ports it |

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
keywords `passwort` and `kennwort`, which do no harm in English text) and `app/icon.*`; each
except the places listed above.

## Deliberate differences

| What | voicemill | Reason |
|---|---|---|
| Piper branch of the read-aloud text (`--engine piper`, espeak spellings, sentence splitting at 220 characters, `_tts.txt` output) | dropped; `readaloud.py` always prepares for Qwen | Stimmwerk keeps it unused for comparisons; its content is German phonetics for espeak and has no English counterpart |
| Gender forms (`Kund*innen`) | dropped | German only |
| Case endings of ordinals and `sog.` | dropped | German only |
| Dropping English quotes in German text | dropped | German only |
| `sprechen.md` rule "Nach Gehör schreiben" (`Täg`, `Mätter-Most`, since v0.17.1 also `Bak` and the words that sound right as written) | dropped | the English voice reads English words as English |
| Sentence split after `digit.` | replaced by an abbreviation list | German ordinals end with a period, English ones do not; English abbreviations do |
| OCR language of `readaloud.py` | `eng` | English text |
| Character classes with `äöüß` and `ÄÖÜ„` in `pdf_to_text.py` (hyphenation in running text and URLs, Word sub-items after `o`) | kept | language-neutral layout code; they keep names such as `Gödel` intact and change nothing for English text |
| Tool versions in the file headers | `readaloud.py` starts at 1.0.0 (based on `hoerfassung.py` 1.3.0); `pdf_to_text.py` keeps 1.3.0 | `readaloud.py` is rewritten, `pdf_to_text.py` is the same code |
| Measurements in README and code comments | German measurements are marked as measured on German text until repeated in English | the numbers were taken with German voices and texts |
| Former name note (`hoerbuch-generator`) and the move of the directories to `stimmwerk` (v0.19.0) | dropped | voicemill never had another name; its directories were always called `voicemill` |
| Example directory in `test_project_dir_and_smoothed_name` | `voice-mill` | upstream replaced `hoerbuch-generator` with `cc-telegram-bot` in v0.19.0 only to drop the former name |
| `/release` language rule | English artifacts | Stimmwerk's exception is German; voicemill follows the workbench default |
| `.claude/commands/sync-upstream.md` | voicemill only | the sync procedure; it has no upstream counterpart |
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
| Package list date in `THIRD_PARTY_LICENSES.md` ("Included in the Mac app") | marked as read from the Stimmwerk bundle | `packages.lock` is the same; the package list of the voicemill bundle has not been read out yet |
| Model files on Windows (`qwen_gguf.MODEL`) | the Hugging Face repo of Stimmwerk, `fidpa/stimmwerk-qwen3-tts-1.7b-base-gguf`, in the same revision | the GGUF and ONNX files are converted from the base model and do not depend on the language; the Hugging Face cache is shared on purpose (see "Runtime names") |
| Windows (Stimmwerk v0.29.0): speed and memory on the Intel Arc A310, the test on 2026-12-01, the note on the speech service and `narrate.sh` at the same time | taken over, marked as measured or tested on Stimmwerk with German text; README says that voicemill has not run on Windows yet | the code is the same, but voicemill was never run there |
| Module `werkzeuge/sperre.py` | `tools/file_lock.py` with `try_lock()`, `release()` | `lock.py` would collide with locals named `lock`, `filelock.py` with the package of huggingface_hub; isort then puts `import file_lock` before `import numpy as np` in `speech_service.py`, which `compare_structure.py` reports as two units (`insert`/`delete` of an import) |
| Measurements of Stimmwerk v0.32.0 to v0.35.0: order of the hooks PreToolUse, PermissionRequest and Notification, StopFailure against a rebuilt server, the marker rule on about 1,000 answers, the priority on the M4 Pro (4.4 to 4.6 s) and the M1 (11 s instead of about 60), the Codex test with 0.172.0 and 0.173.0, the end-to-end tests of the mute deadline | taken over, marked as measured or checked in Stimmwerk | the code is the same; the hooks of voicemill and its menu "Mute for" have not been measured on their own |
| Adopted package `werkzeuge/qwen3_tts_gguf/` | copied from the tag, then the German comments, messages and identifiers translated; code, Chinese comments and line structure unchanged, except the docstrings of `__init__.py` (37 lines instead of 34) and `proxy.py` (304 instead of 305) | voicemill is English in the repo; the package stays close to the original so that a comparison with new versions stays easy |

## Voices

Made on 2026-11-28 (`colleague` and `coworker` on 2026-11-30) with `mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit`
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
