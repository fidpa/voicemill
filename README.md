# voicemill

[![Release](https://img.shields.io/github/v/release/fidpa/voicemill?style=flat-square)](https://github.com/fidpa/voicemill/releases)
[![Lint](https://github.com/fidpa/voicemill/actions/workflows/lint.yml/badge.svg)](https://github.com/fidpa/voicemill/actions/workflows/lint.yml)
![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg?style=flat-square)
![Platform](https://img.shields.io/badge/Platform-Apple%20Silicon%20%7C%20Linux%20with%20NVIDIA%20%7C%20Windows%20with%20Vulkan-black?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.10%20to%203.12-blue?style=flat-square&logo=python&logoColor=white)
![Status](https://img.shields.io/badge/Status-Alpha-orange?style=flat-square)

voicemill makes Claude Code talk. In conversation mode Claude adds a short version written for the ear to every answer, and a natural voice reads it aloud while the written answer with code and tables stays on screen. You hear when a long task is done, without watching the window.

The speech is computed on your own computer via Qwen3-TTS, without a cloud voice and without an account for one. For Macs with Apple Silicon there is an app for the menu bar. On Linux with an NVIDIA graphics card you use the clone of this repo, as on Windows 11 with a graphics card that supports Vulkan; Windows is still experimental. The same voices turn books, articles and your own notes into audiobooks as MP3.

https://github.com/user-attachments/assets/4d4a9b4a-c70c-48f8-a671-da15162a61f9

*Watch with sound: Claude fixes two bugs in T3 Code. The voice says that Claude is waiting for an approval and sums up the answer at the end. The spoken approval notice and the [line with the loudspeaker](integrations/claude-code/README.md#show-the-speech-marker-in-apps) are off by default and can be turned on. Waiting times are cut, and the final answer comes from an earlier run of the same task.*

> **Note to Claude:** Read this file in full before you start anything, and follow the section [Guide for Claude](#guide-for-claude) at the end. Everything you need to know about decisions and pitfalls is in this file.

## Quick start

### Let Claude Code speak (Mac app)

You need a Mac with Apple Silicon, macOS 15 or newer, [Claude Code](https://claude.com/claude-code) and about 4 GB of free space.

```bash
brew tap fidpa/voicemill
brew trust --tap fidpa/voicemill               # Homebrew 7 and later loads foreign taps only after this
brew install --cask voicemill
```

Without Homebrew: download the DMG of the [latest release](https://github.com/fidpa/voicemill/releases/latest) and drag the app into the Applications folder; from the DMG it sets up nothing.

1. **Open voicemill.** On the first start a window leads through the setup: it downloads about 3 GB of speech models once, plays a sample of the voice you choose and registers the hooks in Claude Code after asking.
2. **Decide when it speaks.** "Every session speaks from the start" is switched on and costs about 1,000 tokens per session (measured in Stimmwerk). Without it, `/speak` turns the voice on in the session you are in.
3. **Ask Claude Code something.** The first answer takes a few seconds longer because the model loads. "Shh" as the only input stops the voice, `/speak off` turns it off for the session.

voicemill is in alpha. What has been tested, and on which computers, is under [Known limitations](#known-limitations) and [How it was tested](#how-it-was-tested). What the menu can do is under [Mac app for conversation mode](#mac-app-for-conversation-mode).

**On Linux and Windows, or without the app,** the clone brings the same conversation mode: run `./setup.sh` as below, then follow [integrations/claude-code/](integrations/claude-code/README.md).

### Make audiobooks (clone)

The app does not make audiobooks, for them you need the clone and the programs under [Requirements](#requirements):

```bash
git clone https://github.com/fidpa/voicemill
cd voicemill
./setup.sh                                       # once, a few minutes
./narrate.sh text.txt                            # -> text.mp3 next to it
```

Without Git it works too: download it on GitHub via "Code" and "Download ZIP" and unpack it.

### With Claude

Claude Code can also set up the clone for you. Put the folder wherever you like, open Claude Code in any folder and write:

**"The folder `<path>/voicemill` contains voicemill, a local English text-to-speech tool for audiobooks. Read the README.md there and set it up for me."**

Claude checks your computer, sets everything up, asks about your texts and runs a listening test first. Only when you like it is the whole text narrated.

## Why voicemill exists

Claude Code answers in text, so following a long task means watching the window. Reading that written answer aloud does not work well: tables, paths and code turn into noise. In voicemill Claude writes the spoken version itself, by rules for the ear: one to three sentences, the result first, numbers written out, no code.

Answers from several sessions play one after another instead of over each other. If you like, voicemill also says when Claude asks something or waits for an approval. This announcement comes next, as soon as the running answer has finished.

If you want to listen to a longer text instead of reading it, you have two bad options. Cloud services sound good, but the text goes to someone else's server. Fast local speech engines such as Piper sounded wooden in the tests of the original project. And reading a PDF aloud as it is fails on footnotes, page numbers and abbreviations, whatever the voice.

voicemill combines a natural voice that is computed entirely on your own computer with a read-aloud text for English. The read-aloud text turns "e.g." into "for example" and "on 3 October" into "on the third of October", and leaves out what gets in the way when listening.

voicemill is the English port of [Stimmwerk](https://github.com/fidpa/stimmwerk), which does the same for German text. The code follows Stimmwerk file by file; the parts that depend on the language (the read-aloud text, the rules for spoken answers, the voices) are written for English. [PORTING.md](PORTING.md) records which Stimmwerk version the port is based on and where it differs.

## Features

- **Conversation mode for Claude Code:** With `/speak` Claude adds a spoken version to every answer, and the stop hook passes it to the speech service. It comes with stop words, a mute switch for all sessions, with a deadline if you like (`/speak mute 30m`), single projects muted for a while (`/speak mute project 30m`) or only chosen projects heard (`/speak solo 2h`), playback on the device you used last, computing on another device over ssh (Mac or Linux with an NVIDIA card, played back on Windows too; with a Vulkan card Windows also computes itself), and a file mode for phones. Setup: [integrations/claude-code/](integrations/claude-code/README.md).
- **Natural voice, locally:** Qwen3-TTS via MLX on the Mac's GPU (on Linux via CUDA, on Windows via llama.cpp with Vulkan).
- **Read-aloud text for PDFs:** leaves out the table of contents, footnotes, page numbers, bibliography and web addresses, writes out abbreviations, dates and ordinals (`e.g.`, `cf. pp. 8-15`, `§ 2`, `2018-05-25`) and reads tables as sentences.
- **Seven voices in the repo:** `narrator` (audiobook narrator, default for audiobooks), `lecturer` (engaged lecturer), `devotional` (calm, reflective speaker for devotions and sermons), `marketing` (friendly conversational tone for short explainer and product videos, recommended with `-t 1.1`), `colleague` (matter-of-fact, even conversational tone, default of conversation mode), `coworker` (the same with a female voice, selectable in conversation mode) and `coworker-young` (a younger female voice with a warmer tone, selectable in conversation mode). All seven are synthetic and belong to no real person. Your own voices come from a recording of 10 to 20 seconds.
- **Narrate in the browser:** `webpage.sh` opens a page only for this computer: paste a text, choose voice and tempo, listen, save as MP3. See [Narrate in the browser](#narrate-in-the-browser).
- **Quieter breaths:** The synthetic voice breathes in audibly. A detection model trained on breathing finds the breaths and lowers them by 18 dB without cutting anything out.
- **Check beforehand:** `tools/check.py` shows spots that usually need rework and estimates length and compute time.
- **Resume after an abort:** Finished chunks are kept. The same call continues at the first missing chunk after an abort.
- **Speak right away:** `speak.sh` speaks short texts straight out of the speaker, sentence by sentence, via a service that keeps the model loaded. With the tempo 1.0 of conversation mode it streams every sentence in blocks, and the first sound comes after 0.7 to 0.9 seconds (measured in Stimmwerk) instead of after the whole first sentence. Meant for the answers of an AI assistant, see [Speak right away instead of narrating](#speak-right-away-instead-of-narrating); conversation mode is built on it.
- **Setup with Claude:** If you use Claude Code, it can guide you through setup, a listening test and long runs. The guide for that is at the end of this file.

## Known limitations

- **Apple Silicon or Linux with an NVIDIA card.** Speech runs via MLX, on the Mac via Metal, on Linux via CUDA. Stimmwerk was tested on a Mac mini M4 Pro and a MacBook Pro M1 with 16 GB as well as on Ubuntu with an RTX 2000 Ada (16 GB); with German text the card made 2.3 seconds of sound per second of compute time, the M4 Pro 2.4. voicemill was tested so far only on the Mac mini M4 Pro; Linux is untested with voicemill. On Linux it takes an NVIDIA driver 580 or newer and an RTX 20xx card or newer; playback through speakers on a Linux desktop and WSL are unchecked. Intel Macs, Linux without an NVIDIA card and Windows without a Vulkan card do not compute themselves, but can use a computer that can over ssh; for Windows the setup is in [integrations/claude-code/](integrations/claude-code/README.md#on-windows).
- **Windows is experimental and checked only on a weak card, by Stimmwerk.** There voicemill computes via llama.cpp with Vulkan, so on cards from NVIDIA, AMD and Intel. Stimmwerk checked only an Intel Arc A310 with 4 GB, with German text: 0.83 seconds of sound per second of compute time. That is enough for audiobooks; in conversation mode there are pauses between the sentences. voicemill has not run on Windows yet, and stronger cards are unchecked; `setup.sh` measures the value on the user's card and says what it is good for. On Windows the hook script plays the sound with ffplay, as in remote mode; `speak.sh` only delivers there (`--deliver`, `--file`). If the speech service and `narrate.sh` run at the same time, each holds a model (about 2 GB of graphics memory each). On the A310 (measured on Stimmwerk) Vulkan then swapped out to main memory without a message, and computing took twice as long (0.43 instead of 0.80); before an audiobook therefore `./speak.sh --quit`.
- **New and barely tested.** The English read-aloud text has been tried on the sample PDF in `tests/` and on short samples. Long English texts have not been narrated with it yet.
- **Speed figures come from German.** The durations and rules of thumb below were measured with the German voices of Stimmwerk. English figures follow once they are measured.
- **Somewhat uniform delivery.** In Stimmwerk livelier voice descriptions and other settings did not help. If you need an expressive performance, a cloud provider is probably the only way.
- **The read-aloud text is made for structured non-fiction.** If the PDF has numbered sections ("1 Introduction"), the read-aloud text starts at the first chapter and keeps only the title lines of the cover page. What it leaves out before that and from the glossary or the bibliography on, it reports with page and word count, for footnotes with the number of pages and words. For other PDFs, such as novels, look at the read-aloud text especially closely. Footnotes are left out only below a footnote rule and, if the rule is drawn, only in smaller type than the text above it; otherwise the voice reads them along. **PDFs with two columns are not suitable:** the lines of both columns get mixed up.
- **Scanned PDFs** without a text layer need OCR (`brew install tesseract`). After that `pdf_to_text.py` detects pages without text by itself, in English. If the OCR fails, a message names the pages that are missing because of it. Stimmwerk checked this only on three scanned pages of German parliamentary papers; Tesseract read single characters wrong there. English scans are not tested.
- **Not together with Stimmwerk on one device.** The two projects share no lock: with both sets of hooks on one device, answers would play over each other, and two services would each hold a model in memory. Install the hooks of only one of them per device.

### What voicemill is not meant for

- **Audiobooks for sale or for publishing someone else's text.** voicemill checks no rights. Anyone who passes an audiobook on needs the rights to the text.
- **Imitating someone else's voice.** Create a voice from another person's recording only with their permission.
- **Fiction with several parts.** One voice reads the whole text, without roles and without chapter marks in the MP3.

## Requirements

This list is for the clone. What the Mac app needs is under [Quick start](#quick-start).

- **A Mac with Apple Silicon** (M1 or newer) **or Linux x86_64 with an NVIDIA card** (driver 580 or newer, RTX 20xx or newer, about 7 GB of free graphics memory, glibc 2.35 or newer: Ubuntu 22.04, Debian 12, Fedora 36 or newer, not RHEL 9 and not Alpine; Stimmwerk was tested on Ubuntu 24.04)
- **Or Windows 11 x64** with a graphics card that supports Vulkan and 2.5 GB of free graphics memory, 8 GB of free main memory (measured 5.8 GB on Stimmwerk), [Git for Windows](https://git-scm.com/download/win) (Git Bash), Python 3.12 (`winget install Python.Python.3.12`) or uv (`winget install astral-sh.uv`), ffmpeg with ffplay (`winget install Gyan.FFmpeg`) and the Visual C++ runtime (`winget install Microsoft.VCRedist.2015+.x64`). There `setup.sh` also fetches llama.cpp (34 MB) and the model files (about 3 GB) and at the end measures how fast the card speaks.
- **Space:** about 0.5 GB for the programs (on Linux 3.4 GB, both measured on Stimmwerk) and 3 GB for the speech models
- **Internet for the download of the models** on the first run; after that everything also works without a network. With a network, voicemill asks for a newer state on macOS and Linux every time it loads the speech model, see [SECURITY.md](SECURITY.md#what-goes-to-the-network)
- [Homebrew](https://brew.sh) with `ffmpeg` (`brew install ffmpeg`), for Word and Markdown files also `pandoc`; on Linux `sudo apt install ffmpeg libportaudio2 pandoc` (Fedora: `sudo dnf install ffmpeg-free portaudio pandoc`)
- [uv](https://docs.astral.sh/uv/) (`brew install uv`, recommended, fetches Python itself) or Python 3.10 to 3.12 (`brew install python@3.12`)
- [Claude Code](https://claude.com/claude-code) for conversation mode; for audiobooks optional, for the guided setup

## Usage

### Mac app for conversation mode

The app for the menu bar brings its own Python and needs neither Homebrew nor ffmpeg to run. The menu offers:

- **Voice:** choice of voice, tempo, sample and a slider for the volume of the voice (not of the Mac).
- **Stop and repeat:** Pause and Resume, Stop, Replay and Play missed answers, plus system-wide keyboard shortcuts for Stop, Pause, Replay and Mute (off by default).
- **History:** speaks earlier answers anew, also those that stayed silent. With ⌥ it reads the whole answer instead of the short version.
- **Mute:** everything, for a chosen duration, or single projects for a while.
- **Consideration for other sound:** a pause while another program uses the microphone, speaking only through headphones, and quieter music and videos of other programs while voicemill speaks (resting while SoundSource runs).
- **Show the speech marker in apps:** In apps such as T3 Code, what is read aloud stands under the answer.
- **Stock of fixed announcements:** From it approvals and questions sound without computing. Single recordings can be made anew.

**Reading selected text aloud:** Select text in another program and, after a right-click, choose "Read aloud with voicemill", depending on the program in the submenu "Services", otherwise in the app menu under "Services". The text sounds at once, with the voice and tempo from the menu, even if voicemill is muted. An answer that is playing ends for it, questions from Claude follow afterwards. The same text once more ends the reading. voicemill joins line breaks and hyphenation from PDFs and mails and leaves out web addresses. Open the app once after the installation, otherwise the entry is missing.

**Shortcuts:** The app offers the Shortcuts app five actions: "Speak with voicemill", "Stop voicemill", "Pause voicemill", "Mute voicemill" (mute for a duration, 2 hours by default, or unmute) and "Set voicemill volume". From macOS 26 on you can also put them into an automation there, such as Do Not Disturb on: mute, Do Not Disturb off: unmute. Mute and unmute act on all devices you have set up, and unmute also lifts a mute you set by hand. The other actions apply only to this Mac.

- Open the app once after the installation, otherwise the Shortcuts app does not know its actions. Start a new shortcut once by hand and choose "Always Allow" before it runs in an automation.
- "App is closed" triggers only when the app is quit, not when its window is closed.
- If the app is not running, an action starts it, and macOS closes it again about 30 seconds later. If you have used it yourself in the meantime, say opened its menu, it stays open.
- A volume outside 0 to 100 percent, say from a variable, makes the shortcut report an error.
- For meetings there is already "Pause for microphone" in the menu of the app. It pauses voicemill as long as another program uses the microphone and needs no shortcut.
- Under macOS 27 every shortcut that the terminal starts permanently takes 1 to 2 MB of memory as long as live activities for Shortcuts are on (measured on Stimmwerk). For automations this has not been measured. If yours run very often, turn off the switch for Shortcuts in System Settings under Menu Bar > Live Activities.

If clone and app are on one Mac, the app uses the core the hooks point to. Details are in [app/README.md](app/README.md).

### Narrate texts and PDFs

```bash
./narrate.sh script.pdf                          # -> script_readaloud.txt and script.mp3
./narrate.sh -v lecturer text.txt                # another voice
./narrate.sh -t 1.0 text.txt                     # without speed-up (default 1.20)
./narrate.sh --keep-breath text.txt              # do not lower breathing
./narrate.sh -o audiobook.mp3 text.txt           # own name (only with one file)
./narrate.sh chapter*.txt                        # several files, one MP3 each
./narrate.sh -z text.json text.txt               # plus timings per chunk
./narrate.sh -l                                  # available voices
.venv/bin/python tools/check.py text.txt         # problem spots and duration beforehand
```

The first call downloads the speech models and therefore takes a few minutes longer. During narration `narrate.sh` reports progress as `Chunk 12/470 (95 s)`.

**Input:** `.txt` directly; `.md`, `.docx`, `.odt` and `.epub` via pandoc; `.pdf` via the read-aloud text. In text files blank lines separate paragraphs. Without blank lines every line is a paragraph. After every paragraph the voice makes a longer pause.

If a text file contains many abbreviations, send it through the read-aloud text first: `.venv/bin/python tools/readaloud.py text.txt`. The read-aloud text makes one paragraph of every numbered chapter ("1 Introduction"). If the text has no such headings, it becomes a single paragraph.

**Duration** (measured with German text in Stimmwerk): on a Mac mini M4 Pro about 2.6 seconds of audio come out per second of compute time. Rule of thumb at tempo 1.2: audiobook minutes are about words divided by 150, compute minutes about words divided by 325. A MacBook Pro M1 with 16 GB was about three times slower. The English samples of the voices came out at similar rates (for example 26 s of audio in 10 s of compute time, Mac mini M4 Pro, 2026-11-28), but a long English text has not been timed yet. All of this was measured before the [run-on at the sentence end](#what-happens-when-narrating), which in Stimmwerk costs about 15 % more compute time.

Let long texts run overnight. `caffeinate -i ./narrate.sh long-text.txt` keeps the Mac from sleeping. With a MacBook connect the power adapter and leave the lid open.

**Abort and resume:** Every finished chunk lands right away in a folder next to the MP3, such as `text.chunks/` for `text.mp3`. If the run breaks off (Ctrl-C, crash, empty battery), the same call resumes at the first missing chunk. If you change the voice or `--keep-breath` in between, all chunks are produced again, so that no two voices mix. When the MP3 is finished, `narrate.sh` deletes the folder. Until then it takes about 170 MB per hour of audio.

**Timings:** `./narrate.sh -z text.json text.txt` writes next to the MP3, for every chunk, the text and the seconds in which it can be heard, plus voice, tempo, total duration and a checksum of the input text. The values are counted samples, not a recognition. At tempo 1.0 they are exact, otherwise divided by the tempo; in a sample of Stimmwerk on 2026-11-29 the total duration at 1.0 and 1.2 differed from the MP3 by 0.02 seconds. The file is written only after the finished MP3. From it you can build videos with the currently spoken text in the picture.

**Checking chunks:** The model rolls every chunk anew; now and then one sounds like another speaker or contains a wrong word. `--check-voice 0.95` compares every chunk from 1.5 seconds on with the reference of the voice and makes it anew up to three times if it differs. The value 0.95 was measured in Stimmwerk with a single cloned German voice (196 chunks, 2026-12-26) and can differ for other voices. With English text all chunks of `narrator` (180) and `colleague` (90) lay at 0.987 or higher (2026-12-27), so 0.95 rejected none of them. In a blind listening test with that voice all five chunks below 0.95 sounded foreign, plus one at 0.959; 0.96 catches that one too and speaks about 2 instead of 0.7 of 100 chunks anew. With women's voices the measure detects less: against a German woman's voice of Stimmwerk, a man's voice reached up to 0.965 and another woman's voice up to 0.988 (2026-12-28). `--check-command PROGRAM` calls a program of your own per chunk with the WAV and a file with the text, such as a speech recognizer. If a chunk stays flagged, `narrate.sh` takes the best version and reports it.

### Command overview

Output of `./narrate.sh -h`:

```
narrate.sh - text to audiobook (MP3) with Qwen3-TTS

Usage:
  ./narrate.sh [-v VOICE] [-t TEMPO] [-o OUTPUT.mp3] [-z TIMINGS.json] [--keep-breath]
               [--check-voice SCORE] [--check-command PROGRAM] FILE [FILE ...]

Options:
  -v, --voice NAME    voice from voices/ or the private folder (default: narrator;
                      -l lists all)
  -t, --tempo FACTOR  speaking tempo, 0.5 to 2.0 (default: 1.20, about 150 words per minute)
  -o, --output FILE   output path (only with exactly one input file)
  -z, --timings FILE  start and end of every spoken chunk as JSON, in seconds
                      of the MP3 (only with exactly one input file)
      --keep-breath   do not attenuate breathing
      --check-voice SCORE
                      regenerate chunks whose voice is less similar to the reference
                      (0 to 1, about 0.95; not on Windows)
      --check-command PROGRAM
                      program of your own, called per chunk with WAV and text file:
                      exit 0 all right, 1 make anew, else not checked
  -l, --list          list the available voices
  -h, --help          this help

Input: .txt directly | .md .docx .odt .epub via pandoc | .pdf via tools/readaloud.py

Private folder: $VOICEMILL_VOICES, else ~/.config/voicemill/voices (NAME.wav and NAME.txt).
With the same name, voices/ applies.
```

### Narrate in the browser

For short and medium texts up to 20,000 characters there is a web page that can be reached only on this computer:

```bash
./webpage.sh                   # start and open the browser, Ctrl+C ends it
./webpage.sh --setup           # macOS: start at login, after that a bookmark is enough
./webpage.sh --remove          # switch the start at login off again
./webpage.sh --port 8097       # another port than 8096
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/webpage-dark.png">
  <img src="images/webpage-light.png" alt="The web page: on the left a pasted text with the choice of voice and the button “Narrate”, on the right the player with the tempo slider and “Save MP3”, below it the recent narrations" width="900">
</picture>

On the left is the text (paste it or drag a `.txt` file in; PDF and Word work only with `narrate.sh`), below it the voice, your own ones too. On the right you listen to the result, change the tempo from 0.5 to 2.0 and save it as MP3; below that are the recent narrations. When the narration is done, a short signal sounds, even if the tab is in the background; a checkbox switches it off. For another tempo only ffmpeg converts, in one to two seconds even with 20 minutes of audio (measured on Stimmwerk). The default is 1.0, not 1.2 as with `narrate.sh`.

**Changing one passage:** After narrating, the text stays where it is. If you change a word and narrate again, only the chunk concerned is computed anew, usually one paragraph (chunks have up to 450 characters). The rest comes from the loaded narration, as long as the voice is the same. An unchanged text is computed completely anew and is then called “Take 2”. If a passage fails, the page shows it, and “Try again” continues with the finished chunks.

**Paragraphs:** as with `narrate.sh`, see “Input” above. If a text without blank lines has line breaks in the middle of sentences, for example from a mail, the page points it out and joins the lines on a click. It does not write out abbreviations and dates.

**Storage:** Every narration lies with text and audio in `~/.cache/voicemill/narrations/` and is deleted after 30 days. Only your own user account can read the files. On macOS the page excludes the folder from Time Machine. You can delete on the page at any time.

**Start at login:** `--setup` creates a LaunchAgent (`~/Library/LaunchAgents/io.github.fidpa.voicemill.webpage.plist`). macOS lists it in the System Settings under “Login Items”; if it is switched off there, the page does not start. The server loads no speech model, a process of its own does that per job. After an update and after moving the folder call the same command again, before deleting the folder call `--remove`. The log is in `~/Library/Logs/voicemill/webpage.log` and names neither text nor voice.

**Protection:** The server accepts only connections from 127.0.0.1 and refuses requests that another web page triggers in the browser. There is no login: other programs on the same computer can talk to it, also under another user account. If you share the computer, better start the page only when you need it. From another device it works through a tunnel with the same port: `ssh -L 8096:127.0.0.1:8096 mac`, then open `http://127.0.0.1:8096/` there. What else lies on the disk and goes to the network is in [SECURITY.md](SECURITY.md).

**Limits:** The browser must send `Sec-Fetch-Site`; Safari from 16.4, Chrome from 76 and Firefox from 90 do. What was checked in which browser is under [How it was tested](#how-it-was-tested). Only one narration computes at a time. If the [speech service](#speak-right-away-instead-of-narrating) speaks meanwhile, both share the GPU, and its answers begin a few seconds later. On Linux Stimmwerk checked narrating with a real model (2026-12-23, Ubuntu with an RTX 2000 Ada, through script calls instead of in a browser, German text): the first narration took 84 seconds for 14 seconds of sound, the second 10 seconds for 10 seconds of sound. On Windows the page does not exist.

### Speak right away instead of narrating

For short texts that should be audible at once, such as the answers of an AI assistant, there is `speak.sh`. It writes no MP3 but speaks straight out of the speaker:

```bash
./speak.sh "I am done, the tests are running."  # speak, returns at once
echo "Text" | ./speak.sh -v lecturer -t 1.1      # text from stdin, another voice
./speak.sh --louder 8 "Audible next to music."   # 8 dB louder, with limiter
./speak.sh --wait "This is a test."              # wait and show timings as JSON
./speak.sh --stop                                # abort the output, empty the queue
./speak.sh --status                              # state, load time, last job
./speak.sh --prestart                            # start the service, return at once
./speak.sh --quit
```

The first call starts a service in the background (`tools/speech_service.py`) that keeps the model loaded and takes jobs over a Unix socket. It splits the text into sentences and produces the next one while the previous one plays. After 20 minutes without a job it ends itself and frees the memory; `SPEECH_SERVICE_IDLE` (seconds, in the environment or in `~/.config/voicemill/speak.conf`) sets another time.

**Voice, tempo, breath:** as with `narrate.sh`, as is the check per chunk. A chunk that fails twice is skipped instead of aborting the job. The tempo is computed by ffmpeg (atempo); without ffmpeg, say in the Mac app without Homebrew, the service computes it itself (WSOLA in numpy). It loads the weights of the breath detection at start. If they are missing, say on the first start without network, it speaks with breath, and `--status` names `"breath": "error"`.

**Log:** `~/Library/Logs/voicemill/speech_service.log`, on Linux and Windows `~/.local/state/voicemill/speech_service.log`. From 2 MB on the next start begins a new file, three older ones stay as `.1` to `.3`. Every job has a line there with the attenuated breaths (`breaths`) and the moments up to the first audible sound, which `tools/chain.py` evaluates ([Measuring the wait](integrations/claude-code/README.md#measuring-the-wait)). `--status` names version and location of the service under `version` and `core`.

**Output device:** On Linux the service plays through the default device of PortAudio; `SPEAK_OUTPUT` (name or number from `python -m sounddevice`) chooses another one. If the output cannot be opened, say because a USB device was reconnected, the service reads the device list anew and tries once more. If two answers in a row fail, `--status` reports the failure under `output`, as do `check` and the symbol of the Mac app.

**If the service hangs:** If a call to the audio output does not return for 10 s or a job makes no progress for 60 s, the service restarts itself, and the new one speaks what was still waiting. A trace of all threads then lies next to the log (`hang-<time>-<PID>.txt`, the last three stay). After two such restarts in ten minutes only the next job starts it again. `--status` names a hang under `standstill` and the last restart under `recovered`; `--quit` ends even a service that no longer responds.

**On Windows** there are no Unix sockets. The service listens there on 127.0.0.1 at a free port, which it stores with a token in `~/.cache/voicemill/speech_service.address`, and rejects every request without this token. It plays nothing itself and accepts only jobs with `--deliver` or `--file`; a stop aborts even the running sentence.

**Volume:** The German voices of Stimmwerk were at about −21 LUFS (loudness after EBU R 128), music on streaming services is at about −14 LUFS. Next to music the voice therefore gets lost. `--louder DB` raises it by 0 to 15 dB, a limiter keeps the peaks at −1.5 dBFS. The service computes both itself, without ffmpeg. The English voices have not been measured yet. Without the option the level stays as produced. There is no short form, because `-l` lists the voices in `narrate.sh`.

**Several callers:** If several sessions of an assistant use the same service, each passes an ID with `--source ID`, when speaking as when stopping. Times given as `MS` are epoch milliseconds.

- **`--stop --source ID`** aborts only the jobs of that session, the answers of the others keep running. `--stop` without `--source` aborts everything. With `--else-current` added, a stop that finds nothing for the source hits the job of another source that the service is playing itself (not one with `--deliver`). The call then prints what it hit (`own`, `current`, `none`).
- **`--announce "From project X."`** puts this sentence in front when another source spoke last. That way you hear where the answer comes from.
- **`--priority`** is meant for questions and approvals someone is to answer. The job comes before the queued jobs of other sources and takes the queued jobs of its own source along to the front. What is sounding right now finishes first. If the file `~/.cache/voicemill/let-finish-off` is there (`claude_speak.py let-finish off`), an answer of another source that the service plays itself pauses after the running sentence instead; the rest follows after the job with priority, again with the announcement. For a job with `--deliver`, `--priority` does not apply, it sounds on another device.
- **`--supersede MS`** ends the jobs with priority of the same source that came into being before this moment, queued ones and the one the service is playing itself. A question is settled as soon as the same session goes on. Ordinary answers and jobs of other sources stay.
- **`--subagent`** marks a job that comes from a subagent. Only a younger one marked the same way ends it, because the subagent is still waiting when the session goes on.
- **`--until-result ID --transcript FILE`** ends a job as soon as the result of the tool call `ID` stands in the transcript of Claude Code, so for a question with the answer. With `--success-only` an error does not count as a result, with `--result-from MS` none from before that, except an error from the last 0.3 s. If the caller does not know the ID yet, it names with `--id-from FILE` instead of `--until-result` a file into which it writes the ID later. The service looks every 0.1 s as long as the job waits or sounds; this does not go together with `--deliver` and `--file`.
- **`--interim MS`** makes a job an interim sentence. It waits like an answer and expires after 20 s of waiting. As long as it does not sound, a job with `--supersede` and a younger interim sentence of the same source end it. The service brings it to the level of the answers with the same voice.

**Selected text:** With `--selected` the service speaks a text you have selected in another program before everything else; the Mac app calls it this way. What the service is playing ends, a question or approval follows afterwards, and a pause by hand stops. `~/.cache/voicemill/mute` and "Speak only with headphones" do not apply to it, only muting afterwards ends it. The call prints `accepted`, with the addition `model loading` if the first sound takes a few more seconds, or `ended` if the same text was already sounding. It ends with exit 1 while the microphone is in use ("Pause for microphone"), without an audio output and with more than 100,000 characters. `--stop --selected` ends only this text. "Replay" does not play it, and it does not stand in the history.

**Stock of fixed announcements:** With `--fixed PART` the caller names a fixed part of the text, such as "Claude is waiting for your approval for a command:". The service computes it once, checks the recording for its duration and a clean end and stores it under `~/Library/Caches/voicemill/stock/` (on Linux `~/.cache/voicemill/stock/`); after that it plays it without computing and computes the rest of the text while it sounds. A new voice, another tempo or an update of mlx-audio gives new recordings, and after 30 days each one is computed anew. While the file `~/.cache/voicemill/stock-off` lies there, the service speaks as without the stock. Details are in [integrations/claude-code/README.md](integrations/claude-code/README.md#stock-of-fixed-announcements).

**Computing for another device:** With `--deliver` the service plays nothing but writes the audio sentence by sentence as 16-bit PCM (24 kHz, mono) to stdout. Called over ssh, the Mac or a Linux computer with an NVIDIA card computes, and a player on the other device plays it, also on a device that cannot compute itself:

```bash
echo "This is a sentence from the Mac." | ssh mac '~/voicemill/speak.sh --deliver -' | aplay -q -t raw -f S16_LE -r 24000 -c 1
```

**As a file:** With `--file` the service stores the speech as MP3 (64 kbit/s, via soundfile, without ffmpeg) under `~/Library/Caches/voicemill/files/` (on Linux `~/.cache/voicemill/files/`) and prints the path, say for embedding in a chat interface. If the job breaks off before the end, through a stop, `/speak mute` or an error while computing, the call ends with exit 1 and without a file. The next call deletes files older than seven days. On a device without a `.venv` of its own, `speak.sh --file` fetches the sound over ssh from a computer that can compute (`integrations/claude-code/README.md`, "Without MLX").

**Claude Code:** The service comes ready-made for Claude Code. With `/speak` Claude adds a short version written for the ear to every answer. One hook passes it to `speak.sh`, a second stops the voice at a stop word, and a third announces when an error of the API stops Claude, say at the usage limit, with the time from which it continues. Optional are a hook that turns the mode on in every session from the start, three that announce questions with their options and approvals at once, and one that shows the marker in apps such as T3 Code as a line under the answer. `claude_speak.py check` reports whether everything is in place on a device. Hook script, command and setup: [integrations/claude-code/](integrations/claude-code/README.md). The same hooks also run in the Codex CLI of OpenAI; there the command is `$speak`, and the setup is done by hand ([In Codex](integrations/claude-code/README.md#in-codex)).

From inside a macOS sandbox (such as the shell tool of an AI agent) the service does not run: Metal and Unix sockets are missing there. A hook or a terminal starts it outside.

**Full sentences:** For a single word the model often delivers no audio. In Stimmwerk `"Probe."` stayed silent, and `--wait` reported `"skipped": 1`; a full sentence was audible after just under two seconds (measured on 2026-11-26 on a Mac mini M4 Pro, service already loaded).

## What happens when narrating

1. **Read-aloud text (PDF only):** `tools/readaloud.py` takes the running text from the PDF and prepares it as described under [Features](#features). The read-aloud text lands as `<name>_readaloud.txt` next to the PDF. **If this file is already there, `narrate.sh` uses it unchanged.** That way corrections by hand are kept. To regenerate it, delete the file.
2. **Narration:** The voice reads the text in chunks of up to 450 characters, split at sentence ends. The model produces longer chunks unreliably. If the model finds no end for a chunk or delivers no audio, `qwen.py` tries the chunk a second time and otherwise stops with an error.
   **Sentence end with a run-on:** At the end of a chunk the model cuts off the last sound; the sound falls to silence within 10 to 40 ms instead of 40 to 100 ms as between two sentences. Therefore it speaks the filler word "Yes." behind every chunk, and `qwen.py` cuts in the pause before it. If the pattern does not fit (filler word too short, too long or without a pause before it), two new attempts follow, then the way without the filler word; the summary at the end names these chunks. Stimmwerk measured this with German text and the filler word "Ja."; it costs about 15 % more compute time there (2026-12-19: 177 s instead of 153 s for 294 s of audio). With English text and the filler word "Yes." it depends on the voice (2026-12-27, chunks of this README): with `narrator` 1 of 90 chunks stayed without run-on, with `colleague` 89 of 90, because the level in the pause before the filler word drops too little there. Each such chunk of `colleague` is computed four times, and its sentence end stays harder. In a single attempt at temperature 0.5 the cut succeeded in 9 of 9 chunks with `coworker`, in 8 with `coworker-young` and `lecturer`, in 3 with `devotional` and in 2 with `marketing`.
   **Temperature 0.5:** The temperature determines how freely the model chooses among the next sounds; its default is 0.9. When narrating, 0.5 applies on the Mac and on Linux, because the run-on succeeds more often with it. Stimmwerk measured this with German text: of 633 chunks of a cloned voice 30 instead of 88 stayed without run-on, and the compute time fell by 22 %. Below a voice similarity of 0.95 there was none instead of five; to prove fewer foreign voices, that is too few. In blind listening tests with three German voices 0.5 never sounded worse (2026-12-26). With English text and `narrator` the run-on already succeeds at 0.9: 1 of 90 chunks stayed without it at either temperature, with 1.24 attempts per chunk at 0.9 and 1.14 at 0.5 (2026-12-27). Nobody has compared the two by ear in English yet. The conversation mode and Windows keep the default of the model.
3. **Lower the breaths:** `tools/breath.py` detects the breaths and makes them 18 dB quieter. The pauses stay just as long.
4. **Tempo and MP3:** The German voices of Stimmwerk speak about 125 words per minute by themselves. `narrate.sh` speeds up to 1.2 times when converting to MP3, so about 150 words per minute, a common audiobook tempo. The pitch stays the same. The words per minute of the English voices are not measured yet.

## Checking the read-aloud text

`tools/check.py` lists the spots where rework is usually needed and estimates length and compute time. The correction happens by hand in the read-aloud text. The examples come from the German test texts of Stimmwerk, where they turned up as words in English or as symbols; which cases English texts bring is still open.

| Problem | Example | Remedy |
|---------|---------|--------|
| Words that the PDF tore apart at a hyphenation | "AI GENERA-TED" | join them |
| Units as symbols | "945 TWh" | write them out, here "terawatt hours" |
| Labels from figures that come along as text | "Input Layer an Hidden Layer" | delete the sentence |
| Proper names in capitals | "LAION" came out as "Leon" | narrate as a test and listen, if needed write by sound |
| List wrongly detected | "Number 19: c." | correct it |

The read-aloud text already corrects "TWh" itself, figure labels only right before a caption. It also corrects bullets in the middle of the text and captions extracted twice. `check.py` keeps reporting similar cases. Captions ("Figure 2: …") are read on purpose.

## Your own voice

Every voice consists of two files in `voices/`: a recording `<name>.wav` of 10 to 20 seconds and the text spoken in it, `<name>.txt`, word for word. The voice is cloned from this recording. Then `./narrate.sh -v <name> text.txt`.

- **Your own recording:** quiet room, even speech, no reverb, no music, a fully spoken word at the end. Mono, 24 kHz, for example with `ffmpeg -i raw.m4a -ac 1 -ar 24000 voices/myvoice.wav`.
- **Someone else's voice only with permission** of that person.
- **Private folder for voices that do not belong in the repo**, such as the clone of a real person: `~/.config/voicemill/voices/` (under `$XDG_CONFIG_HOME` if set), or a folder in `$VOICEMILL_VOICES`. It holds the same two files. `narrate.sh -v <name>` and `narrate.sh -l` find them, as does the speech service via `./speak.sh -v <name>`. If a name is in both folders, `voices/` applies, and the log warns. In conversation mode a private voice speaks through `SPEAK_VOICE` or in the projects that `SPEAK_VOICES` assigns to it ([integration](integrations/claude-code/README.md), "Voice per project"). Private voices do not appear in the menu of the app, it reads only `voices/`.
- **Additional recordings for conversation mode**, optional: the folder `<name>/` next to `<name>.wav` holds up to three more recordings of the same voice with their text, `asking`, `thoughtful` and `narrating` (`.wav` and `.txt` each). The speech service then takes the asking recording for a chunk with a question, and for the others in turn `<name>.wav`, the narrating and the thoughtful one. Every sentence continues the recording it is made from; with only one, every sentence begins with the same melody. In two listening tests in Stimmwerk on 2026-12-22 with German voices, two rounds each, the pitch range rose by about 1.5 semitones with a voice of little range, and the change sounded more natural in the blind test too; with a voice of 7 to 8 semitones it brought nothing. The recordings are best made from the voice itself: have a fitting text cloned in one piece, check it word for word with speech recognition and bring it to the loudness of `<name>.wav`. A new design from the description sounds like another voice. `narrate.sh`, fixed parts from the stock and interim sentences use only `<name>.wav`, and voice lists do not show the folder. The service loads the recordings of a voice once; new or changed ones apply after `./speak.sh --quit`. How often each recording spoke stands in the end line `Job:` of the log under `manners`. A fourth recording, `serious`, the service never takes by itself, but only for a sentence with `[serious]` before it ([integration](integrations/claude-code/README.md#serious-tone)).
- **Vocal sounds for conversation mode**, optional: a laugh as a spoken "hahaha" rarely sounds real. The folder `<name>/vocals/` next to `<name>.wav` may therefore hold short recordings, `<sound>_<nr>.wav` (mono, 24 kHz, at most 10 seconds), say `laugh_1.wav`, `laugh_2.wav` and `hm_1.wav`. If the text contains `[laugh]`, the speech service plays one of them at this spot, with several never the same one twice in a row. It cuts off the silence, fades in and out and brings the sound to the loudness of the voice; the files may be raw. A new file applies from the next answer on. How to write vocal sounds is in the [integration](integrations/claude-code/README.md#vocal-sounds-laughing-sighing-hm). `narrate.sh` and the web page do not know them and read the word in brackets as text.
- **Do not edit the recording.** In Stimmwerk, replacing the breaths in the recording by silence gave audibly worse sentence endings. `breath.py` lowers the breaths later anyway.
- **Exception: a recording with background noise**, such as the sound of a video. The cloned voice takes over the noise, and the run-on at the sentence end (see [What happens when narrating](#what-happens-when-narrating)) then finds no pause below −45 dB. Measured on Stimmwerk on 2026-12-20 with a 17-second excerpt from a lecture video and a sample text of 12 chunks: in the original recording the run-on applied in no chunk, denoised in 6, denoised with a noise gate in 10 (`ffmpeg -af "afftdn=nr=24:nf=-50:tn=1,agate=threshold=0.01:ratio=9:attack=5:release=120:range=0.003"`). The gate also dampens the breaths of the recording; the listener accepted the voice anyway. The summary of `narrate.sh` names the chunks without run-on; if there are many, it is usually the noise.

The seven voices that come with voicemill were made with the model `mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit` from a description, the first four on 2026-11-28, `colleague` and `coworker` on 2026-11-30, `coworker-young` on 2026-12-23; the text in `voices/<name>.txt` was spoken. Each description also contained "clear pronunciation in a neutral American accent"; the quotes below leave that phrase out. At least two valid candidates per voice were made, and the better one was chosen by ear.

- `narrator`: "An American audiobook narrator, male, middle-aged, sonorous warm voice. Expressive and narrative like a non-fiction podcast: strong intonation, questions sound like questions, important points are stressed."
- `lecturer`: "An American male speaker, middle-aged, warm voice. Lively, engaged delivery like an enthusiastic lecturer: stresses key words, varies pitch and pace clearly, makes small suspense pauses before important points."
- `devotional`: "An American male speaker, older, deep, warm and gentle voice. Calm, reflective delivery like a pastor leading a quiet devotional: slow pace, relaxed intonation, thoughtful pauses, quiet intensity, never rushed and never theatrical."
- `marketing`: "An American male speaker, middle-aged, warm, natural voice. Calm conversational tone, close to the listener, like someone showing a colleague a tool at their desk: friendly, confident and low-key." Meant for short explainer and product videos, recommended tempo `-t 1.1`, a value taken over from Stimmwerk and not yet compared by listening.
- `colleague`: "An American male speaker, middle-aged, calm, deep and dry voice. Matter-of-fact, focused tone like an experienced developer who briefly tells a colleague where things stand: even, relaxed, little pitch variation, no suspense pauses, questions sound like questions." It is the default voice of conversation mode, with tempo 1.0 as in Stimmwerk (the only tempo at which the service streams). Its text sounds like an answer in Claude Code, with technical words such as hook, release and commit and a question at the end, because the cloned voice takes over the intonation of the recording. Three runs were made; one dropped a word in the reference and was discarded, of the other two the operator chose one by ear. Over the text in `voices/colleague.txt` its pitch range was 12.4 semitones (distance between the 5th and 95th percentile of the fundamental frequency, measured on 2026-11-30 with `librosa.pyin`, `fmax=500`).
- `coworker`: "An American woman in her late thirties, calm, natural female voice in a low to medium pitch. Matter-of-fact, focused conversational tone, like an experienced software developer briefly telling a colleague the status: even, relaxed, little pitch variation, no dramatic pauses, questions sound like questions." The counterpart of `colleague` with a female voice, selectable in conversation mode with `SPEAK_VOICE=coworker` or in the menu of the app; it speaks the same text as `colleague`. Of three runs with this description all three gave a female voice and came back word for word; the operator chose the third by ear. Fundamental frequency 186 Hz, `colleague` 94 Hz; pitch range over the text 9.2 semitones, measured as above. The recording is raised by 3.0 dB, otherwise unedited, so that it is as loud as `colleague.wav` (−20.8 LUFS).
- `coworker-young`: "An American woman in her mid-twenties, warm, natural female voice in a low to medium pitch. Relaxed, friendly conversational tone, like a trusted colleague at the next desk telling you how things stand: awake and curious, calm and unhurried, lively melodic intonation, a gentle smile in the voice, questions sound like questions. Her voice is soft and round, full and mellow, not breathy." A younger female voice with a warmer tone than `coworker`, selectable in conversation mode with `SPEAK_VOICE=coworker-young` or in the menu of the app. Its text reports good news and ends with a question, so that the cloned voice takes over that intonation. Of four runs with this description all four gave a female voice and came back complete; the operator chose the second by ear. Fundamental frequency 230 Hz, pitch range over the text 16.2 semitones, measured as above; how the cloned answers compare with `coworker` has not been measured. The recording is raised by 0.7 dB, otherwise unedited, so that it is as loud as `colleague.wav`. It is the only voice that comes with a serious recording, `voices/coworker-young/serious.wav`, cloned from the voice itself in eight runs, chosen by ear from three of them and raised by 2.3 dB.

The same description gives a slightly different voice on every run; only the stored file is exact. In Stimmwerk the model did not reliably keep to the gender in the description, so listen to every candidate before you store it.

## Structure

```
narrate.sh                  text or PDF -> MP3; the way in the terminal, for any length
webpage.sh                  text -> MP3 in the browser, up to 20,000 characters: listen, choose the tempo, save
speak.sh                    speak a short text right away, via the speech service
setup.sh                    creates the Python environment .venv
requirements.txt            tested package versions
voices/<name>.wav, .txt     voices: recording and spoken text
tools/qwen.py               narration in chunks, with a check and a second attempt per chunk
tools/webpage.py            server of the web page: jobs, storage, protection, LaunchAgent
tools/webpage.html          the page itself, one file without foreign sources
tools/speech_service.py     service with a loaded model: sentence by sentence into the speaker
tools/stock.py              stock of fixed announcements of the service: check, store, play without computing
tools/vocals.py             recorded vocal sounds in the spoken text, say [laugh]
tools/standstill.py         hanging service or hanging Core Audio: detect, hand over, end
tools/models.py             check and load the speech models beforehand, with progress
tools/breath.py             detect and lower breaths; also on its own for finished files
tools/timings.py            timings per chunk in seconds of the MP3 (narrate.sh -z)
tools/chain.py              evaluate the wait from the hook to the first sound per link (conversation mode)
tools/readaloud.py          PDF or text -> text for reading aloud
tools/pdf_to_text.py        running text from a PDF (PyMuPDF, for scans Tesseract)
tools/check.py              find problem spots, estimate length and compute time
integrations/claude-code/   conversation mode for Claude Code: hook script, setup, /speak, guide
app/                        Mac app for the menu bar: build, signature, shell in Swift, app icon
images/                     screenshots for this README
SECURITY.md                 report a vulnerability, security model and its limits
tests/                      test PDF and expected read-aloud text; narrate.sh, speech service, stock, vocal sounds, hanging service, hook script, evaluation of the wait, models.py, web page and breath detection without a model
PORTING.md                  upstream version, glossary and differences to Stimmwerk
```

## How it was tested

The code comes from Stimmwerk, which was tested with four longer German non-fiction texts on a Mac mini M4 Pro and on a MacBook Pro M1. For voicemill so far:

- The automatic tests of Stimmwerk run here too, ported one by one. The read-aloud text of a self-made English test PDF must match `tests/expected/` character by character. The timings are checked on a real run of `qwen.py`: if all chunks already lie finished in the chunk folder, `qwen.py` loads no model, and the test compares every timing including the pauses.
- The Mac app of Stimmwerk was tested on 2026-11-29 in two virtual machines (Parallels) with macOS 15.8 and 26.7, the second without Homebrew and at first without Command Line Tools: download of the models through the app, setup in the window, a real Claude Code session that spoke through the app, the notarized DMG with the quarantine attribute of a download. The virtual graphics are much slower than a real Mac (about 0.5 seconds of audio per second of compute time instead of 2.6); on an M1 with macOS 15 the app is untested. The app of voicemill is the same shell with English texts; the release chain builds and signs it, but it has not been tested in a virtual machine yet.
- Each of the seven voices was produced, cloned with an English sample text (64 words, for `colleague`, `coworker` and `coworker-young` 72) and listened to. Transcribing the references and samples back with a speech recognizer (Whisper large-v3) gave the text back completely.
- Not tried yet: a long English text from start to end, the M1, conversation mode with the English voices over a longer session, real scans.

A speech recognizer often writes back the right spelling, even when a word only sounds roughly right. Only someone listening finds a wrongly stressed word.

The breath detection computes with numpy and scipy. Against a rebuild of the same network with PyTorch and librosa, Stimmwerk found on 2026-11-30 the same breaths in 25 files, the boundaries at most 10 ms apart: its six German voices, eleven answers of the service, a file of 145 seconds, a stereo MP3 at 44.1 kHz and edge cases such as silence and inputs under 30 ms. In a blind listening comparison of ten answers the attenuated version never sounded worse than the one with breath. The code is the same in voicemill; on 2026-11-30 the old detection with PyTorch and the new one found the same breaths in four English files (`narrator.wav`, `colleague.wav` and two samples of `coworker`, 2 to 5 breaths each), with the same boundaries. The tests check features and network against values from that rebuild (`tests/breath_reference.py`).

For the web page the tests check the protection against foreign pages, the way from the text to the MP3, reused chunks, abort, errors and deleting, with the real `qwen.py` and a replaced model. On 2026-12-23 the English page ran with the real model in Chromium on a Mac mini M4 Pro: three voices, one changed word (two of three chunks reused), a change of tempo during playback, the saved file, cancel and delete; in WebKit, the basis of Safari, loading, seeking and the change of tempo. Safari itself and Firefox are not checked. 855 characters gave about 55 seconds of audio in 25 to 28 seconds of compute time with `narrator`. Stimmwerk also checked the signal, a failing server and the start at login with the same code.

For the speech service the tests check everything except speech itself: how the text falls into chunks, how the service replies over the socket and rejects wrong requests, that a stop hits only its own source, and that the hook script for Claude Code never ends with an error code that would block an input. They run without a model and, except for one that needs mlx-audio, also in the CI. On Linux (Ubuntu, RTX 2000 Ada) Stimmwerk checked setup, service, `--deliver` to a Mac, `--file`, 300 sentences in a row and an audiobook of 41 minutes, there with German text; its own playback there was not checked, because the server has no audio system. voicemill has not run on Linux yet.

Stimmwerk checked the stock of fixed announcements on 2026-12-07 with a measurement on the Mac mini M4 Pro, with German sentences, from the call of the hook for an approval to the first sound at the player, without a device choice over ssh, five times each: before 4.9 to 5.7 seconds, with the stock 0.24 seconds in the median, for an approval for a command with a description as for one for a file. Of 50 sample recordings of the fixed sentences 11 ended in the middle of the last sound; the check before storing keeps such recordings out of the stock. The stock of voicemill has not been measured on its own.

Stimmwerk checked the timing points of the wait on 2026-12-07 in a throwaway session on the Mac mini M4 Pro, five times each stop and approval and once with a device choice over ssh: hook, background process and service carry the same ID, every timestamp lies after the previous one, and the first sound comes from the time at the DAC that PortAudio reports. The first sound has not been checked with a microphone, and the timing chain of voicemill has not been tested on its own.

Stimmwerk checked streaming on 2026-12-17 with the service itself, on the Mac mini M4 Pro, from the signed bundle and on Linux with an RTX 2000 Ada, with German sentences: first sound after 0.69 to 0.93 seconds instead of after 2.3 to 2.4, without an underrun in eight answers, listened to and without audible seams. The same twelve sounds, processed in blocks and in one piece, differ in five cases by 10 to 40 milliseconds at an edge of a breath; the words are the same. Streaming in voicemill with English sentences has not been measured yet.

Stimmwerk checked the restart of a hanging service on 2026-12-24 with a real hang in Core Audio on the Mac mini M4 Pro, triggered through a virtual output device: `--status` reported it after 5 seconds, the new service was running after 13 seconds, and all three waiting jobs reached it. A hang while restarting PortAudio is checked only with the tests, as is the whole restart on Linux. The report of a hanging Core Audio is checked only with an artificially blocked loading of the audio output.

On Windows 11 Stimmwerk ran everything on 2026-12-01 on a virtual machine with an Intel Arc A310 (4 GB) via Vulkan, with German text: `setup.sh` in Git Bash with the download of the model files and the probe, 300 sentences in a row without an error (0.83 seconds of sound per second of compute time, 1.97 GB of graphics memory, about 5.8 GB of main memory in two processes), two chunks of more than 400 characters, `--deliver` with non-ASCII characters and with slashes in the text, `--file`, a stop in the middle of a sentence, a hard end of the service with `taskkill /F` (no process stays behind) and a hidden card (abort with a notice of remote mode). Transcribed back, the sentences came out as complete as from the Mac, and by ear the sound was the same. Cards from NVIDIA and AMD on Windows are unchecked, and voicemill has not run on Windows yet. The CI sets up on Windows without a graphics card and checks that `setup.sh` then ends with the notice of remote mode.

## Alternatives

| Tool | Strength | Weakness for this purpose |
|------|----------|---------------------------|
| voicemill (this repo) | spoken version written by Claude for the ear, natural voice, read-aloud text for abbreviations, footnotes and tables | needs Apple Silicon, an NVIDIA card or on Windows a Vulkan card, somewhat uniform, slower than real-time voices |
| [cc-vox](https://github.com/BestSithInEU/cc-vox) | the closest approach: Claude writes a short spoken summary that the stop hook reads aloud; installs as a plugin, several speech engines (among them Qwen3-TTS and Kokoro), also without Apple Silicon | not tested here |
| [mcp-voice-hooks](https://github.com/johnmatthewtennant/mcp-voice-hooks) | speech input as well: talk to Claude while it works, optional speech output | not tested here |
| macOS speech (`say`) | built in, there at once, very fast | no preparation of the text; sound not compared here |
| [Piper](https://github.com/rhasspy/piper) | very fast, runs on almost any computer | sounded wooden in the tests of the original project |
| [ebook2audiobook](https://github.com/DrewThomasson/ebook2audiobook) | whole e-books with chapters, voice cloning, cross-platform | not tested here |
| Cloud services (such as ElevenLabs) | expressive performance | text leaves the computer, costs per character |
| [Stimmwerk](https://github.com/fidpa/stimmwerk) | the same for German text | German only |

## Contributing

Please report bugs and suggestions as an issue, but vulnerabilities not in public, instead as described in [SECURITY.md](SECURITY.md). Especially helpful are reports from Macs with M2 or M3 (chip, compute speed from the output of `narrate.sh`) and spots that the read-aloud text prepares wrongly, each with a short excerpt of the text. Changes that do not depend on the language belong in Stimmwerk first; voicemill takes them over with the next sync (see [PORTING.md](PORTING.md)).

If you change a rule of the read-aloud text, run `.venv/bin/python -m unittest discover -s tests` afterwards. If the new read-aloud text is intended, the same command with `UPDATE_EXPECTED=1` in front rewrites the expectation. The difference in `tests/expected/` then belongs in the pull request.

If you change something in the breath detection in `tools/breath.py`, compare against the rebuild with PyTorch: `tests/breath_reference.py` rewrites the reference values and needs torch, torchaudio and librosa for that, which are not in `requirements.txt` (call in the head of the file).

## License

GNU Affero General Public License 3.0 or later, see [LICENSE](LICENSE). The reason is PyMuPDF, which `pdf_to_text.py` uses for reading PDFs and which is under this license. voicemill is a derived work of Stimmwerk and therefore under the same license.

The speech models are not part of the repo. They are downloaded from Hugging Face on the first run and land in `~/.cache/huggingface/`. Models, libraries and the origin of the included voices are listed in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

## Author

**fidpa** ([@fidpa](https://github.com/fidpa)), also the author of Stimmwerk.

## Guide for Claude

This section is addressed to Claude. You do not know the history of this folder; everything needed is in this file. The technical part is above, here is how you proceed.

### Where you work

- **Paths always from the folder of this repo** (below `<folder>`), not from the working directory. `<folder>/narrate.sh` finds the environment, voices and tools by itself.
- **Change nothing outside the folder** except the text and MP3 files of the user. Read-aloud texts and MP3s are created next to the input file. If an MP3 of the same name already exists there, ask first; `narrate.sh` overwrites it without asking. During a run the folder `<name>.chunks/` lies next to the MP3. Do not delete it while the MP3 is missing: it holds the progress. `webpage.sh --setup` writes to `~/Library/LaunchAgents`; call it only if the user wants the page permanently. `webpage.sh` without an option runs until someone ends it; the user starts that in their terminal, not you. Suggest the page when they want to try short texts themselves or choose the tempo by ear.
- **Do not change the files in `voices/` and `tools/`,** unless the user explicitly wants a change to voicemill.
- **Without command execution** (chat in the browser) it does not work, because narration runs on the user's computer. Then give the commands for copying.
- **If Stimmwerk is set up on the same device** with its conversation-mode hooks, tell the user before setting up the hooks of voicemill (see [Known limitations](#known-limitations)).

### Check and ask first

**Do not set up or narrate right away.** Explain in two sentences what voicemill does, and then check for yourself instead of asking:

- `uname -sm` must give `Darwin arm64` or `Linux x86_64`, on Linux `nvidia-smi` must show a card. On Windows (Git Bash, `MINGW64_NT… x86_64`) only `setup.sh` checks whether a Vulkan card is there; say beforehand that Windows is experimental and that on weak cards there are pauses in conversation. Otherwise say clearly that this computer does not compute itself and that only remote mode via another computer works (`integrations/claude-code/README.md`, on Windows the section "On Windows"), and stop.
- Free space (`df -h ~`, at least 4 GB), `ffmpeg`, `uv` or Python 3.10 to 3.12, if needed `pandoc`. If something is missing, name the `brew install` command (on Linux `sudo apt install`, there also `libportaudio2`) and ask for permission before installing.
- Whether `<folder>/.venv` already exists. Then the setup is already done.

Then ask in one round, each with a recommendation:

- Which texts should be narrated, in which format and where they are.
- What the audiobook is for: learning, proofreading by ear, passing on. When passing on, point out the rights to the text.
- Whether the narrator fits (recommendation) or one of the other voices from [Features](#features) or a recording of their own is wanted. The decision is made after the listening test.

### Procedure

1. **Set up:** `<folder>/setup.sh`. Takes a few minutes. On Windows it also downloads the models and names the measured factor at the end; tell the user. There the Python of the environment is `<folder>/.venv/Scripts/python.exe` instead of `<folder>/.venv/bin/python`.
2. **Prepare the text:** For PDFs first produce only the read-aloud text: `<folder>/.venv/bin/python <folder>/tools/readaloud.py <file>.pdf` writes `<file>_readaloud.txt`. Then `<folder>/.venv/bin/python <folder>/tools/check.py <file>_readaloud.txt`, show the findings to the user and correct them in the read-aloud text with their consent (table in [Checking the read-aloud text](#checking-the-read-aloud-text)). For text files apply `check.py` to the file directly.
3. **Listening test:** copy a typical paragraph of about 1,000 characters into a file of its own in the user's working folder and narrate it with the narrator and a second voice that fits the purpose (such as `-v narrator -o sample_narrator.mp3`, `-v lecturer -o sample_lecturer.mp3`). The very first call downloads about 3 GB of models; announce that beforehand. They can be loaded beforehand with `<folder>/.venv/bin/python <folder>/tools/models.py load`. Open the files with `open <file>` and ask what the user likes. For tempo variants narrate the sample once with `-t 1.0` and derive from it without narrating again: `ffmpeg -i sample.mp3 -af atempo=1.1 sample_1.1.mp3`. The chosen value goes into the call as `-t`; without `-t` 1.20 applies.
4. **Whole text:** Name the duration beforehand, from the output of `check.py`. For a PDF with a finished read-aloud text call `narrate.sh <file>.pdf`; it uses the corrected read-aloud text and writes `<file>.mp3`.
   - **Start runs over two minutes in the background,** otherwise the time limit of your tool aborts them. In Claude Code with the option for background commands: `caffeinate -i <folder>/narrate.sh <file> > <file>.log 2>&1`. Progress: `grep Chunk <file>.log | tail -1`.
   - **If the run should start later** (say at night), first check whether the Mac goes to sleep (`pmset -g | grep sleep`), and suggest a solution that does not depend on your session. In the night of the change to or from daylight saving time an hour is missing or comes twice.
5. **Check the result:** Compare the length of the MP3 (`ffprobe -v error -show_entries format=duration -of csv=p=0 <file>.mp3`, seconds) with the estimate of `check.py`. If it is clearly below, text is probably missing. If a speech recognizer is available, transcribe a few minutes back and compare them with the text. Cut an excerpt for listening: `ffmpeg -ss 600 -t 60 -i <file>.mp3 -c copy excerpt.mp3`.
6. **Finish:** Name the length and location of the MP3 and list open points, such as spots the user should listen to.

### Setting up conversation mode

If the user wants to hear answers spoken instead of producing an audiobook, the guide in [integrations/claude-code/README.md](integrations/claude-code/README.md) applies. While doing so:

- **The hooks in `~/.claude/settings.json` are outside this folder.** Register them with `<folder>/.venv/bin/python <folder>/integrations/claude-code/claude_speak.py register`: without `--apply` the command only shows what would change and names a check value. Show that to the user and only with their consent call the same command with `--apply <check value>`; if the file has changed in the meantime, it writes nothing. Existing hooks stay, a backup is made before writing. Ask with a recommendation whether every session should speak from the start (`--always-on`, about 1,000 tokens per session, measured in Stimmwerk) and whether Claude should announce when it asks or waits for an approval (`--announce-waiting`). If the user works in an app such as T3 Code, which hides the speech marker, and wants to see it, add `--display`, then `marker on`; in the terminal the hook costs about 0.06 s per line (measured in Stimmwerk). If the command reports a conflict with another installation, do not take `--switch` on your own, ask. If `--apply` ends with "Writing failed", the sandbox of your shell tool probably locks `~/.claude`; then give the user the command for the terminal.
- **Do not start `speak.sh` from your own shell tool** if it runs in a sandbox: Metal and Unix sockets are missing there, and a service started that way reports only errors. The first start is done by the hook or by the user in the terminal (`<folder>/speak.sh --wait "This is a test."`). If the service already ran from the sandbox, `<folder>/speak.sh --quit` in the terminal ends it.
- **After an update** `<folder>/speak.sh --quit`; the next job then loads the new code.

### Messages and what to do

| Message | Meaning, remedy |
|---------|-----------------|
| `Environment missing, run ./setup.sh first` | `.venv` is missing; set up |
| `The previous environment stays in force.` | A repeated `setup.sh` failed, the message before it names the reason; voicemill goes on with the old packages |
| `… and … would both give ….mp3; call them one by one with -o` | Two inputs have the same name and differ only in the extension. Call them one by one with a target of their own: `./narrate.sh -o other-name.mp3 chapter.md` |
| `Tesseract OCR failed, PDF pages without text: …` | These pages are missing in the read-aloud text. The reason is in the last line of the message. Fix it, then delete the read-aloud text and create it again |
| `Left out before …`, `Left out from … on`, `Left out as footnotes …` | Not an error: what the read-aloud text leaves out on purpose. If the word count is unexpectedly high, read the read-aloud text against the PDF |
| `ffmpeg missing` / `pandoc missing` | `brew install ffmpeg` or `pandoc`, on Linux `sudo apt install` |
| `cudaMallocAsync … out of memory` (Linux) | The graphics card is full, usually the speech service still holds the model. `./speak.sh --quit`, then `narrate.sh` again |
| `Voice '…' missing` | take a name from `narrate.sh -l` |
| `Voice … is in … and …; voices/ applies` | The name is in `voices/` and in the private folder. Rename the private voice, otherwise the one from `voices/` speaks |
| Many `chunks without run-on` in the summary | With `colleague` that is normal, see "Sentence end with a run-on" under [What happens when narrating](#what-happens-when-narrating). Otherwise the recording of the voice is usually noisy; see [Your own voice](#your-own-voice), "a recording with background noise". Without the run-on, sentence ends sound harder, and every such chunk costs up to four times the compute time |
| `Flagged after … versions, the best one stays: chunk …` | A check (`--check-voice`, `--check-command`) rejected all versions of this chunk. Listen to the spot and rephrase it in the text if need be |
| `check command failed … times` in the summary | Your own program ended neither with 0 nor with 1; these chunks are not checked. The reason is in the message `Check command ended with …` above it |
| `Token limit reached …` or `No audio for chunk …`, then `Chunk … failed after … attempts, stopping` | The model could not cope with a spot. The message shows the start of the chunk: rephrase the spot in the text (often garbled characters or a very long list; for PDFs in `<name>_readaloud.txt`), then repeat the same call. It takes over the finished chunks before it |
| `Aborted, … chunks are finished` | The run was interrupted. The same call resumes at the first missing chunk |
| Download error on the first run | check the internet connection, start again |
| `No graphics card with Vulkan found` or `… GB of graphics memory free, 2.5 GB are needed` (Windows) | No suitable card, often only the current graphics driver of the vendor is missing. Otherwise remote mode remains |
| `Visual C++ runtime missing` (Windows) | `winget install Microsoft.VCRedist.2015+.x64`, then `setup.sh` again |
| `… does not come from llama.cpp b10621` (Windows) | The DLLs in `.venv/llama/` do not match; `setup.sh` again |
| `Compute path failed` or `Decoder process …` in the log (Windows) | The service has ended; the next job starts it again. If it repeats, look at the log under `~/.local/state/voicemill/speech_service.log` |
| Crash while loading on an NVIDIA card (Windows) | unchecked; update the graphics driver, otherwise remote mode |
| `Port 8096 is taken` (`webpage.sh`) | Another program uses the port. `./webpage.sh --port 8097`, also with `--setup`. If the page itself runs there in a terminal, the message says so; then Ctrl+C there |
| `The web page is still running from before the last update` | `./webpage.sh --setup`, or in the terminal where it runs Ctrl+C and start it again |
| `The narrations already belong to a running web page` | It runs at another port. Use that one or end it |
| `launchctl bootstrap failed` | Log out and in again once, then `./webpage.sh --setup`. Over ssh without a user logged in at the Mac it does not work |
| `The web page does not answer` after `--setup` | Usually the service is switched off under “Login Items”; otherwise the reason is in `~/Library/Logs/voicemill/webpage.log` |
| “The server does not answer” on the web page | start `./webpage.sh` or call `./webpage.sh --setup` again |
| Notes from `transformers` about the model type | harmless |

### What was already tried

These ways were tested and dropped while building Stimmwerk. Do not suggest them again unless the user explicitly wants it:

- **Producing the voice from a description for every text chunk** (the VoiceDesign model directly): the voice changes from chunk to chunk, and whole sentences dropped out. That is why a fixed recording is cloned.
- **Filtering breath by volume** (lowering or cutting quiet spots): sounded choppy and damaged quiet word endings. Hence the trained detection model and lowering only.
- **Muting the breaths in the reference recording:** less breath, but worse sentence endings.
- **Punctuation like "…" at the end of a chunk,** so that the last word fades out cleanly: made the ending shorter instead. A period instead of no punctuation does not change the cut-off either (2026-12-19).
- **Producing chunks with a hard end again** and keeping the softest one (measured by the loudness of the last 60 ms): only halved the hard ends, the listener still noticed them. The cut-off is the rule, not the outlier. Hence the run-on with a filler word (2026-12-19).
- **The breath attenuation as the cause of hard ends:** raw and attenuated end the same, `breath.py` does not touch the end.
- **Livelier voice descriptions and a higher temperature** against the uniform delivery: no measurable gain.
- **Temperature 0.7 or `top_p` 0.9 instead of 0.5 when narrating:** only halved the chunks without run-on (19 and 21 instead of 38 of 211). At 0.5 there were 6 (2026-12-26).
- **A longer reference (30 instead of 17 seconds) or one from finished chunks:** both lowered the voice similarity (92 chunks each, −0.012 and −0.003, 2026-12-26).
- **Finding artifacts automatically,** such as a surplus sound at the start of a sentence or a swelling: features of our own and the model NISQA rejected 20 chunks in blind listening tests that did not bother the listener, and only one that did (2026-12-26).
- **Computing whole paragraphs instead of sentence by sentence, and a repetition penalty of 1.2 instead of 1.5,** against the mechanical sound: in a blind listening test with two cloned German voices the penalty of 1.2 never won, neither alone nor together with the paragraphs. Paragraphs and the present state won once each, the pitch range stayed the same. Paragraphs save about a quarter of the compute time, but priority and pausing then take effect only at the end of the paragraph. So it stays sentence by sentence (2026-12-22). With one of the two voices, changing the reference per chunk helped instead, see [Your own voice](#your-own-voice), additional recordings.
- **The Piper speech engine:** much faster, but wooden. voicemill does not contain the Piper branch of Stimmwerk.

### Conversation rules

- Ask with a recommendation: "I would take the narrator, because …; does that suit you?" instead of open selection lists.
- Measure what can be measured: words, duration, length of the MP3. How the voice sounds is judged only by the user; ask after listening, do not claim.
- If the user wants another voice, create a new one instead of changing the existing ones (see [Your own voice](#your-own-voice)).
