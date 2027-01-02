# Security

## Reporting a vulnerability

Please do not open a public issue. Instead,
[report it privately here](https://github.com/fidpa/voicemill/security/advisories/new), in English
or German; you need a GitHub account for that. Helpful are a description, steps to reproduce, the
suspected effect and, if you have one, a suggestion for a fix.

A first answer comes within 72 hours, a status within 7 days. How fast the fix follows depends on
the severity. Once it is published, the vulnerability appears as a
[security advisory](https://github.com/fidpa/voicemill/security/advisories), with your name if you
like.

In scope are the scripts, the speech service, the web page, the hooks and the Mac app. Please
report vulnerabilities in Claude Code, MLX, ffmpeg or the speech models there; they belong here if
only voicemill makes them exploitable. Much of the code is the same in
[Stimmwerk](https://github.com/fidpa/stimmwerk), the German original. One report is enough, also
if both are affected.

## Supported versions

Only the latest [release](https://github.com/fidpa/voicemill/releases) gets fixes. Older versions
get none.

## Security model

voicemill runs under your user account and protects against other web pages and, with the gaps
named below, against other accounts on the same computer. It does not protect against programs
that run under your own account: they could read the same files directly.

### What accepts connections

| Part | Where | Who can reach it |
|---|---|---|
| Speech service on macOS and Linux | Unix socket `speech_service.sock` in `~/Library/Caches/voicemill/`, on Linux in `~/.cache/voicemill/` | only your user account, through the permissions of the socket file |
| Speech service on Windows | 127.0.0.1 on a free port | whoever knows the token from `%USERPROFILE%\.cache\voicemill\speech_service.address`; it is a new one at every start |
| Web page (`webpage.sh`, only if you start it) | `http://127.0.0.1:8096/` | every program on this computer, also under another account; there is no login |

No part of voicemill listens on the network. Remote mode in conversation mode runs over the ssh of
the system with your configuration and your keys.

**The web page** can also be reached by foreign pages: whatever you have open in the browser can
send requests to 127.0.0.1. That is why the server checks every request:

- The header `Host` must be exactly `127.0.0.1:<port>`. That fends off DNS rebinding, where a
  foreign name points to your own computer. `localhost` is redirected there.
- Everything except the page itself demands `Sec-Fetch-Site: same-origin`, for reading too. If the
  header is missing, the server refuses.
- Whatever changes something also needs the page's own `Origin` and `application/json`.
- A Content Security Policy allows only the page's own script and forbids embedding it in other
  pages. The page shows entered texts only as text, never as HTML.

Programs outside the browser set these headers themselves. On a computer with several accounts,
another account can therefore fetch texts and audio, read the names of your voices, narrate and
delete narrations as long as the page is running. After `--setup` it runs as long as you are
logged in. If it is not running, another account can take the port itself and show you a copy of
the page there. If you share the computer with people you do not trust, start the web page only
when you need it and end it afterwards.

### What lies on the disk

| Content | Place | Permissions | How long |
|---|---|---|---|
| History: the answers of Claude in conversation mode, up to 32,000 characters per answer verbatim | `~/.cache/voicemill/history/` | folder 700, files 600 | 7 days, earlier with `claude_speak.py history --delete`; the next entry tidies up |
| Narrations of the web page, text and audio | `~/.cache/voicemill/narrations/` | folder 700, files 600 | 30 days, earlier on the page; tidied up while the server runs and at every start |
| the audio spoken last | `~/.cache/voicemill/last.pcm` | file 600 | until the next spoken answer |
| Audio files from `--file` and `/speak file` | `~/Library/Caches/voicemill/files/`, on Linux `~/.cache/voicemill/files/` | folder 700 | 7 days; the next file tidies up |
| Logs of the speech service and the web page; messages of the speech service can contain the beginning of a sentence (not with selected text), and the process that ends the service is logged with name and PID, along with its parent processes | `~/Library/Logs/voicemill/`, on Linux and Windows `~/.local/state/voicemill/` | system default | the speech service keeps at most four files of 2 MB, the web page empties its log at the start once it is larger than 1 MB |
| Traces of a hanging speech service: stacks of all threads with paths and loaded libraries, without the spoken texts | `hang-<time>-<PID>.txt` next to the logs | system default | the last three |
| Handover to the successor of a hanging speech service: the texts of the waiting jobs verbatim | `speech_service.handover` next to the socket | file 600 | until the next start of the service, usually a few seconds; older than two minutes it expires there unspoken |
| State of conversation mode: mode per session, muted and solo projects with their names, the log `playback.log` without the spoken texts | `~/.cache/voicemill/`, on Linux partly `$XDG_RUNTIME_DIR/voicemill/` | system default | `playback.log` at most four files of 2 MB |
| Headphones you confirmed with `headphones device-on`: their identifier, with Bluetooth including the address of the device; it does not go into the log | `~/.cache/voicemill/headphones-devices` | file 600 | until `headphones device-off` |
| your own voices: recording and spoken text | `~/.config/voicemill/voices/` | as you created them | until you delete them |

"System default" usually means that other accounts may read the file if they can get into your home
directory. On macOS `~/Library` is closed to them, `~/.cache` and `~/.config` usually are not. If
you share the computer, close both folders of voicemill once; the permissions stay that way:

```bash
chmod 700 ~/.cache/voicemill ~/.config/voicemill
```

The permissions 600 and 700 apply on macOS and Linux. On Windows the permissions of the user folder
apply.

### What goes to the network

Texts, audio and voices go to no foreign service, and there is no telemetry. Between your own
devices remote mode transfers them over ssh; the history then also lies on the device that
computes. voicemill uses the network for:

- **Packages and models during setup.** The Python packages come from PyPI in fixed versions,
  without checksums. The models come from Hugging Face, on Windows also llama.cpp from GitHub.
  - On macOS and Linux voicemill loads the speech model in its current state and without a checksum
    of its own. It thereby relies on Hugging Face and on the account that publishes the model
    there. On Windows the model is pinned to a fixed revision.
  - voicemill accepts the weights of the breath detection only with the stored SHA-256 checksum.
    They are a pickle file, a format that could run code while loading; `tools/breath.py` reads
    only tensors from it and refuses everything else.
  - llama.cpp is pinned to SHA-256 checksums.
- **The question for a newer state of the models** on macOS and Linux, every time the speech model
  is loaded, so at the start of the speech service and for every narration. Hugging Face sees your
  IP address and the name of the model, no texts. If there is a newer state, voicemill loads it.
  With `HF_HUB_OFFLINE=1` in the environment neither happens; without a network voicemill by itself
  takes what is there.
- **The search for updates in the Mac app,** only on a click, at the GitHub API. The app installs
  nothing itself. The DMG is signed and notarized by Apple, the checksum is attached to the release
  as `.sha256`.

### Conversation mode

- **Hooks:** `register` first only shows what would change in `~/.claude/settings.json`, and writes
  only with `--apply`. With the check value from the preview it writes only if the file has stayed
  the same since then, without a check value only if it does not change during the call. After that
  Claude Code starts the hook script in every session. So whoever may write to the folder of
  voicemill decides what runs there.
- **Credentials:** If a speech marker looks like a key or a password, the hook speaks a fixed
  sentence instead and does not take the answer into the history. It checks interim sentences and
  what it announces for questions and approvals in the same way. It recognizes only common forms,
  and it does not check the written part of an answer. If a key stands only in the written part, it
  lies in the history with the answer for up to 7 days. When reading the whole answer aloud, the
  hook leaves out suspicious paragraphs.
- **Listening in:** Claude speaks aloud. Whoever is in the room hears project names and contents
  too. `/speak mute` switches the sound off.

### Selected text from other programs

The service "Read aloud with voicemill" of the Mac app gets the text only when you choose it; the app
watches neither the clipboard nor other programs. The text does not go into the history,
its audio not to `last.pcm`, and messages of the speech service name only its length. The only
exception is the handover to the successor of a hanging service (table above). voicemill does not check
it for credentials: what you select, it reads aloud, even on a muted device.

### Elevated rights

voicemill runs without administrator rights and sets none up, neither in `sudoers` nor as a helper
service. The only exception is "Restart Core Audio …" in the Mac app: the entry appears only while
the sound service of macOS hangs, and works only on a click. macOS asks for the password, voicemill
neither sees nor stores it. What runs with these rights is a fixed command without inserted values
that only ends the process `coreaudiod` (`app/Sources/voicemill/CoreAudio.swift`).

## What voicemill does not protect against

- **Crafted documents.** PyMuPDF reads PDFs, for scans together with Tesseract, pandoc reads Word
  and e-book files, all with your permissions and without a sandbox. Files from an unsafe source do
  not belong in there. PyMuPDF comes in the version from `requirements.txt`; you update Tesseract,
  pandoc and ffmpeg yourself, for example with Homebrew or apt.
- **Backups.** Time Machine takes the history, the audio spoken last and your own voices along as
  long as you do not exclude the folders. voicemill itself excludes only the narrations of the web
  page.
- **Misuse of a voice.** A short recording is enough for a clone, and voicemill does not check
  whether the person agreed. Clone only voices you have permission for, and put them into the
  private folder instead of `voices/`, otherwise they land in your fork with the next push.
