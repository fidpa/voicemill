"""
qwen.py - Qwen3-TTS for narrate.sh (text file -> WAV, 24 kHz mono)

Called by narrate.sh and runs in the venv .venv of this directory
(mlx-audio, on the Mac via Metal, on Linux via CUDA on an NVIDIA card; on
Windows via qwen_gguf.py with llama.cpp and Vulkan).

Usage:
    .venv/bin/python tools/qwen.py [--voice NAME] [--chunks DIR] [--timings FILE.json]
        [--check-voice SCORE] [--check-command PROGRAM] INPUT.txt OUTPUT.wav

What happens:
    - Voice: clone of a reference recording voices/NAME.wav (spoken text in
      NAME.txt), default "narrator"; narrate.sh -l lists all. The references come from
      the VoiceDesign model; description and recipe are in the README. Voices that do not
      belong in the repo are in OWN_VOICES (see voice_path).
      Cloning instead of a description, because VoiceDesign rolls the voice anew for
      every chunk and skipped sentences in long texts (test of 2026-10-23, German text).
    - Paragraphs: if the text contains blank lines, they separate the paragraphs and
      single line breaks are joined (pdftotext, hard-wrapped .txt).
      Without blank lines every line is a paragraph (output of readaloud.py).
    - Long paragraphs are split at sentence ends into chunks of up to MAX_CHARS,
      overlong sentences as a fallback at a semicolon, comma or space. The model
      produces long chunks unreliably.
    - Pauses: PAUSE_CHUNK between chunks of a paragraph, PAUSE_PARAGRAPH after
      every paragraph.
    - Check per chunk: no audio or a stop at the token limit (the model finds no end
      and produces noise) counts as a failed attempt; after MAX_ATTEMPTS failed
      attempts the run stops with exit 1.
    - Run-on: at the end of a chunk the model cuts off the last sound. Therefore it speaks the
      filler word RUN_ON behind every chunk, and run_on_trim cuts in the pause before it. If
      the pattern does not fit, a new attempt; after RUN_ON_ATTEMPTS the fallback without the
      filler word. The last FADE_OUT seconds are faded out. Only here, not in the speech
      service: there the wait until the first audio counts.
    - Breath: Qwen breathes in audibly, above all at the start of every chunk.
      breath.py detects the breaths (model Respiro-en) and attenuates them by 18 dB
      without cutting anything out. --keep-breath leaves the breath unchanged.
    - Check of finished chunks, only on request: --check-voice compares the voice of every
      chunk with the reference, --check-command asks a program of your own, say whether a
      speech recognizer hears the right words. A rejected chunk is made anew up to
      CHECK_ATTEMPTS times (best_version); if that does not help, the best version stays, and
      the log names it. The run does not stop for it.
    - Every chunk is written to the WAV at once (no collecting in memory).
    - Resume: with --chunks DIR every finished chunk is also stored as a WAV in DIR,
      named after its number and a checksum. The checksum covers everything that
      determines the sound: chunk text, model, voice, --keep-breath and the check. A restart
      takes over matching chunks and produces only the missing ones; files that no
      longer match are deleted. narrate.sh deletes the directory after the finished
      MP3.
    - Timings: with --timings FILE.json that file records for every chunk at which sample it
      begins and ends (without the pause after it), plus the total number of samples.
      qwen.py does not know the tempo; timings.py converts to seconds, called by narrate.sh
      after the finished MP3. From this, videos with the currently spoken text in the
      picture can be made.
    - The model is downloaded on the first run to ~/.cache/huggingface (about 3 GB).
"""

import argparse
import contextlib
import contextvars
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf

SCRIPT_DIR = Path(__file__).resolve().parent
# MLX via CUDA compiles its kernels on the first run and otherwise puts them in the temp directory.
# Without a fixed directory the first sentence after every restart took 83 s instead of 7 s (RTX
# 2000 Ada, measured on Stimmwerk on 2026-11-30). Set before any import of mlx; the service and
# narrate.sh load this module first
PTX_DIR = Path.home() / ".cache" / "voicemill" / "mlx-ptx"
if sys.platform.startswith("linux"):
    os.environ.setdefault("MLX_PTX_CACHE_DIR", str(PTX_DIR))
# Decode in parts instead of in one piece, only on Linux (synthesize_chunk)
IN_PARTS = sys.platform.startswith("linux")
# Seconds of audio per block of synthesize_stream: 4 codec frames at 12.5 Hz. First block after
# 0.37 s instead of a whole chunk after about 2 s (mlx-audio 0.6.12, M4 Pro, measured on
# Stimmwerk 2026-12-17)
STREAM_INTERVAL = 0.32
# On Windows qwen_gguf.py (llama.cpp via Vulkan) computes instead of mlx-audio
WINDOWS = sys.platform == "win32"
MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit"
VOICES_DIR = SCRIPT_DIR.parent / "voices"
# Private voices outside the repo, such as the clone of a real person with their permission:
# they do not belong in a public repo. $VOICEMILL_VOICES, else the folder under
# $XDG_CONFIG_HOME (default ~/.config) like speak.conf
OWN_VOICES = Path(
    os.environ.get("VOICEMILL_VOICES")
    or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "voicemill" / "voices")
DEFAULT_VOICE = "narrator"
# Additional references of a voice for the speech service, optional: <voice>/<manner>.wav and .txt
# next to <voice>.wav. Every sentence continues the reference it is made from; with only one
# recording every sentence begins with the same melody. A chunk with a question takes "asking",
# the others go in turn through MANNERS_ROTATION (choose_manners). Listening tests on Stimmwerk on
# 2026-12-22: with a voice of little pitch range it rose by about 1.5 semitones, and the change
# sounded more natural in a blind test; with one of a wide range it brought nothing. Therefore
# only where the files lie.
# SERIOUS is taken only by a sentence with [serious] before it in the text (vocals.split_tone).
# Measured on 2027-01-02 with coworker-young on four sentences, four runs with the recording and
# four without: pitch range 7.4 instead of 9.5 semitones, fundamental frequency 208 instead of
# 209 Hz; used in turn the recording would make the voice flatter
SERIOUS = "serious"
MANNERS = ("asking", "thoughtful", "narrating", SERIOUS)
MANNERS_ROTATION = ("recording", "narrating", "thoughtful")
MAX_CHARS = 450
PAUSE_CHUNK = 0.35
PAUSE_PARAGRAPH = 0.8
SAMPLE_RATE = 24000
# 12.5 tokens per second of audio; measured about 1 token per character (German text).
# Factor 3 allows slow speech and cuts off a chunk that finds no end.
TOKENS_PER_CHAR = 3
MIN_TOKENS = 240
MAX_ATTEMPTS = 2
# Run-on: at the end of a chunk the model cuts off the last sound. From -15 dB to -45 dB
# (relative to the whole chunk) the sound falls there within 10 to 40 ms, in the middle of the
# text between two sentences within 40 to 100 ms (voice andacht, 12 and 14 samples, measured on
# Stimmwerk 2026-12-19); the operator heard it as choppy. Therefore the model speaks a filler
# word behind every chunk, and the cut is made in the pause before it (160 to 690 ms measured).
# Whisper found no rest of the filler word in the cut samples. Generating anew instead of only
# fading out merely halved the hard ends.
RUN_ON = "Yes."
RUN_ON_ATTEMPTS = 3
# A level per 10 ms below this threshold counts as a pause.
RUN_ON_SILENCE_DB = -45.0
# The filler word lasted 180 to 440 ms. Longer means: it hangs on the last words of the
# sentence, a cut before it would hit text.
RUN_ON_WORD = (0.10, 0.50)
RUN_ON_GAP = 0.12
# The cut is made this far behind the sentence end, at most in the middle of the pause.
RUN_ON_CUT = 0.15
# The last 20 ms of every chunk to zero: no click, even if the fallback without run-on applies.
FADE_OUT = 0.02
# Temperature when narrating; without it mlx-audio takes 0.9 from the model. Measured on Stimmwerk
# on 211 chunks of a cloned voice (German text), three times each with the same seed
# (2026-12-26): 30 instead of 88 of 633 stayed without run-on, 1.4 instead of 1.8 attempts per
# chunk. Below a voice similarity of 0.95 there was none instead of five; for a proof that is too
# few. In blind listening tests with three voices 0.5 never sounded worse. The speech service
# keeps the default of the model, and so does Windows: nothing is measured there.
# With English text and the voice narrator (45 chunks, two seeds, 2026-12-27) 1 of 90 stayed
# without run-on at 0.9 as at 0.5, with 1.24 and 1.14 attempts per chunk.
TEMPERATURE = 0.5
# This many more versions a chunk gets that a check rejects.
CHECK_ATTEMPTS = 3
# --check-voice does not check shorter chunks: "Amen." (0.8 s) lay between 0.917 and 0.940 with
# the right voice, 196 chunks from 1.5 s on except for two at 0.958 and more (clone of a real
# voice, measured on Stimmwerk 2026-12-26). One of the two (0.931) was audibly another speaker.
VOICE_FROM_SECONDS = 1.5
CHECK_COMMAND_TIMEOUT = 120
CHUNK_FILE_RE = re.compile(r"^\d{5}_[0-9a-f]{16}\.wav(\.tmp)?$")

log = logging.getLogger("qwen")
# Whether the log may name the wording of the chunks (quote). The speech service turns it off for
# selected text from other programs, such as from a mail
_WITHOUT_WORDING = contextvars.ContextVar("without_wording", default=False)


@contextlib.contextmanager
def without_wording(on: bool = True):
    """In this block (and thread) quote names only the length, if on."""
    mark = _WITHOUT_WORDING.set(on)
    try:
        yield
    finally:
        _WITHOUT_WORDING.reset(mark)


def quote(text: str, chars: int = 80) -> str:
    """Beginning of text for a log line; in without_wording only its length."""
    return f"({len(text)} characters)" if _WITHOUT_WORDING.get() else text[:chars]


def read_paragraphs(text: str) -> list[str]:
    """Paragraphs: blank lines separate them if there are any; otherwise every line is one."""
    if re.search(r"\n\s*\n", text):
        blocks = re.split(r"\n\s*\n", text)
        return [" ".join(b.split()) for b in blocks if b.strip()]
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def split_long(sentence: str) -> list[str]:
    """Split a sentence over MAX_CHARS at a semicolon, comma or, last, at a space."""
    parts: list[str] = []
    rest = sentence
    while len(rest) > MAX_CHARS:
        window = rest[:MAX_CHARS]
        cut = max(window.rfind("; "), window.rfind(", "))
        if cut < MAX_CHARS // 3:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = MAX_CHARS - 1
        parts.append(rest[:cut + 1].strip())
        rest = rest[cut + 1:].strip()
    if rest:
        parts.append(rest)
    return parts


def split_paragraph(paragraph: str) -> list[str]:
    """Split a paragraph at sentence ends into chunks of up to MAX_CHARS."""
    sentences = []
    for sentence in re.split(r"(?<=[.!?:])\s+", paragraph.strip()):
        sentences.extend(split_long(sentence) if len(sentence) > MAX_CHARS else [sentence])
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if current and len(current) + len(sentence) + 1 > MAX_CHARS:
            chunks.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks


def load_tts_model():
    """Load the model of the compute path of this platform.

    Import only here: mlx-audio takes a few seconds, qwen_gguf loads DLLs and ONNX Runtime;
    for --help and the tests without a model both are not needed."""
    if WINDOWS:
        import qwen_gguf
        return qwen_gguf.load_tts_model()
    from mlx_audio.tts.utils import load_model
    return load_model(MODEL)


_DUPLICATES_REPORTED: set[str] = set()


def voice_path(voice: str) -> Path:
    """WAV of the voice: first voices/ in the repo, then OWN_VOICES. The TXT lies beside it.

    If the name is in both folders, voices/ applies and the log warns once per name (the
    service asks per sentence). If it is in neither, the path in voices/ comes back; the caller
    then reports the missing file."""
    in_repo = VOICES_DIR / f"{voice}.wav"
    own = OWN_VOICES / f"{voice}.wav"
    if in_repo.is_file():
        if own.is_file() and voice not in _DUPLICATES_REPORTED:
            _DUPLICATES_REPORTED.add(voice)
            log.warning("Voice %s is in %s and %s; voices/ applies", voice, VOICES_DIR,
                        OWN_VOICES)
        return in_repo
    return own if own.is_file() else in_repo


def voices() -> list[str]:
    """Names of all voices from voices/ and OWN_VOICES, sorted and without duplicates.
    A missing private folder is not an error."""
    return sorted({f.stem for dir in (VOICES_DIR, OWN_VOICES) for f in dir.glob("*.wav")})


def load_reference(model, voice: str):
    """Reference of the voice (voice_path) for synthesize_chunk: (ref_audio, ref_text).

    On Windows ref_audio is the voice anchor of qwen_gguf (codes and speaker vector)."""
    wav = voice_path(voice)
    ref_text = wav.with_suffix(".txt").read_text(encoding="utf-8").strip()
    return _reference(model, wav, ref_text), ref_text


def _reference(model, wav: Path, ref_text: str):
    if WINDOWS:
        import qwen_gguf
        return qwen_gguf.load_reference(model, wav, ref_text)
    from mlx_audio.utils import load_audio
    return load_audio(str(wav), sample_rate=SAMPLE_RATE)


def load_manners(model, voice: str) -> dict[str, tuple]:
    """Additional references of the voice (MANNERS) like load_reference: {manner: (ref_audio,
    ref_text)}, only those present. They lie in the folder <voice> next to voice_path; if it is
    missing, the result is empty, and the voice speaks with one recording. A WAV without a TXT is
    left out with a warning in the log."""
    dir = voice_path(voice).with_suffix("")
    found: dict[str, tuple] = {}
    for manner in MANNERS:
        wav = dir / f"{manner}.wav"
        if not wav.is_file():
            continue
        try:
            ref_text = wav.with_suffix(".txt").read_text(encoding="utf-8").strip()
        except OSError as e:
            log.warning("Manner %s of the voice %s without text, left out: %s", manner, voice, e)
            continue
        found[manner] = (_reference(model, wav, ref_text), ref_text)
    return found


def choose_manners(chunks: list[str], available) -> list[str]:
    """Manner per chunk: "asking" for a chunk with a question, the others in turn through
    MANNERS_ROTATION, counted only over these. "recording" is the recording of the voice itself;
    what is missing in available is skipped. Without additional references "recording"
    everywhere."""
    rotation = [m for m in MANNERS_ROTATION if m == "recording" or m in available]
    choice, n = [], 0
    for chunk in chunks:
        if "?" in chunk and "asking" in available:
            choice.append("asking")
        else:
            choice.append(rotation[n % len(rotation)])
            n += 1
    return choice


def model_id() -> str:
    """Model with revision; keeps the chunks of the compute paths apart in sound_key."""
    if WINDOWS:
        import qwen_gguf
        return f"{qwen_gguf.MODEL}@{qwen_gguf.MODEL_REVISION}"
    return MODEL


def synthesize_chunk(model, chunk: str, ref_audio, ref_text: str,
                     abort=None, temperature: float | None = None) -> np.ndarray | None:
    """Produce one chunk; None for an empty result or a stop at the token limit.

    temperature counts only for mlx-audio; None leaves the default of the model.

    On Linux (CUDA) mlx-audio decodes the chunk in parts (stream=True), and the memory is
    cleared afterwards: decoded in one piece, a sentence of 145 characters needed 7.4 GB instead
    of 4.3 GB, and narrate.sh ran into "out of memory" on a card with 16 GB after 30 to 100
    chunks (measured on Stimmwerk on 2026-11-30). On the Mac it stays with decoding in one
    piece.

    On Windows qwen_gguf computes; errors of the compute path are raised there, not turned into
    None. abort (threading.Event) ends the generation there after the running step."""
    max_tokens = max(MIN_TOKENS, len(chunk) * TOKENS_PER_CHAR)
    if WINDOWS:
        import qwen_gguf
        sound, steps = qwen_gguf.generate(model, chunk, ref_audio, max_tokens, abort)
        if sound is None:
            log.warning("No audio for chunk: %s", quote(chunk))
            return None
        if steps >= max_tokens:
            log.warning("Token limit reached (%d), chunk probably derailed: %s",
                        max_tokens, quote(chunk))
            return None
        return np.clip(np.asarray(sound, dtype=np.float32), -1.0, 1.0)
    audio: list[np.ndarray] = []
    tokens = 0
    extra = {} if temperature is None else {"temperature": temperature}
    for result in model.generate(text=chunk, lang_code="english", max_tokens=max_tokens,
                                 ref_audio=ref_audio, ref_text=ref_text, stream=IN_PARTS,
                                 **extra):
        audio.append(np.array(result.audio, dtype=np.float32))
        tokens += result.token_count
    if IN_PARTS:
        import mlx.core as mx
        mx.clear_cache()
    if not audio:
        log.warning("No audio for chunk: %s", quote(chunk))
        return None
    if tokens >= max_tokens:
        log.warning("Token limit reached (%d), chunk probably derailed: %s", max_tokens,
                    quote(chunk))
        return None
    # Clip before PCM_16: values over 1.0 would otherwise wrap around as a click
    return np.clip(np.concatenate(audio), -1.0, 1.0)


def synthesize_stream(model, chunk: str, ref_audio, ref_text: str):
    """One chunk in blocks of about STREAM_INTERVAL seconds of audio, each as soon as it is done.

    For the speech service on the MLX path, only from mlx-audio 0.6.4 on: before that, mlx-audio
    decodes the first block without the reference of the voice, and the first half second sounds
    different (mlx-audio #1067). Every block is an array of its own, clipped to -1 to 1. The end
    counts at the end of the generator, not at is_final_chunk, which is missing when the end
    falls exactly on a block boundary (mlx-audio #1324). At the token limit there is only a
    warning in the log, because the blocks are already on their way; the caller aborts a
    derailed chunk before that. Whoever stops early closes the generator (close), then mlx-audio
    cleans up as well."""
    max_tokens = max(MIN_TOKENS, len(chunk) * TOKENS_PER_CHAR)
    tokens = 0
    generator = model.generate(text=chunk, lang_code="english", max_tokens=max_tokens,
                               ref_audio=ref_audio, ref_text=ref_text, stream=True,
                               streaming_interval=STREAM_INTERVAL)
    try:
        for result in generator:
            tokens += result.token_count
            block = np.clip(np.array(result.audio, dtype=np.float32), -1.0, 1.0)
            if len(block):
                yield block
    finally:
        generator.close()
        if IN_PARTS:
            import mlx.core as mx
            mx.clear_cache()
    if tokens >= max_tokens:
        log.warning("Token limit reached (%d), chunk probably derailed: %s", max_tokens,
                    quote(chunk))


def level(audio: np.ndarray) -> np.ndarray:
    """Level per 10 ms in dB, relative to the mean level (RMS) of the whole chunk."""
    window = SAMPLE_RATE // 100
    n = len(audio) // window
    if n == 0:
        return np.zeros(0)
    parts = audio[:n * window].reshape(n, window)
    rms = np.sqrt(np.mean(np.square(parts), axis=1)) + 1e-9
    total = float(np.sqrt(np.mean(np.square(audio)))) + 1e-9
    return 20 * np.log10(rms / total)


def run_on_trim(audio: np.ndarray) -> np.ndarray | None:
    """The chunk without the filler word at the end, cut in the pause before it; None if the
    pattern does not fit (filler word too short, too long or without a pause before it).

    From the back: silence, filler word, pause, then the end of the actual text."""
    p = level(audio)
    silent = p < RUN_ON_SILENCE_DB
    i = len(p) - 1
    while i >= 0 and silent[i]:
        i -= 1
    word_end = i
    while i >= 0 and not silent[i]:
        i -= 1
    word_start = i + 1
    while i >= 0 and silent[i]:
        i -= 1
    gap_start = i + 1
    word = (word_end - word_start + 1) / 100
    gap = (word_start - gap_start) / 100
    if i < 0 or not RUN_ON_WORD[0] <= word <= RUN_ON_WORD[1] or gap < RUN_ON_GAP:
        return None
    cut = gap_start / 100 + min(RUN_ON_CUT, gap / 2)
    return audio[:int(cut * SAMPLE_RATE)]


def chunk_generate(generate, chunk: str, attempts: int = MAX_ATTEMPTS,
                   run_on_attempts: int = RUN_ON_ATTEMPTS) -> tuple[np.ndarray | None, bool]:
    """A chunk via generate(text) (returns audio or None), plus whether the fallback without
    run-on applied.

    First with the filler word, up to run_on_attempts times, until the filler word can be cut
    off cleanly. Otherwise as before without the filler word; a failed attempt (None) counts
    against attempts there. Returns None only if that brought no audio either."""
    for _ in range(run_on_attempts):
        audio = generate(f"{chunk} {RUN_ON}")
        if audio is not None:
            trimmed = run_on_trim(audio)
            if trimmed is not None:
                return trimmed, False
    for _ in range(attempts):
        audio = generate(chunk)
        if audio is not None:
            return audio, True
    return None, True


def voice_vector(model, audio: np.ndarray) -> np.ndarray:
    """Features of the speaker at length 1, from the encoder with which the model reads the
    reference. The dot product of two vectors is their similarity."""
    import mlx.core as mx
    v = np.array(model.extract_speaker_embedding(mx.array(audio)), dtype=np.float64).ravel()
    return v / np.linalg.norm(v)


def voices_mean(model) -> np.ndarray:
    """Mean of the vectors of all voices shipped along: what they have in common. Without this
    share different speakers lie further apart than in the dot product of voice_vector."""
    return np.mean([voice_vector(model, np.array(load_reference(model, wav.stem)[0]))
                    for wav in sorted(VOICES_DIR.glob("*.wav"))], axis=0)


def ask_command(command: str, audio: np.ndarray, chunk: str) -> bool | None:
    """Ask the check program of your own: command CHUNK.wav TEXT.txt. True for exit 0 (all
    right), False for 1 (rejected), None if it could not check."""
    with tempfile.TemporaryDirectory(prefix="voicemill-check-") as dir:
        wav, text = Path(dir) / "chunk.wav", Path(dir) / "text.txt"
        sf.write(wav, audio, SAMPLE_RATE, subtype="PCM_16")
        text.write_text(chunk, encoding="utf-8")
        try:
            run = subprocess.run([command, str(wav), str(text)], stdin=subprocess.DEVNULL,
                                 capture_output=True, timeout=CHECK_COMMAND_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired) as e:
            log.warning("Check command failed: %s", e)
            return None
    if run.returncode in (0, 1):
        return run.returncode == 0
    log.warning("Check command ended with %d: %s", run.returncode,
                run.stderr.decode("utf-8", "replace").strip()[-300:])
    return None


def best_version(generate, check, attempts: int = CHECK_ATTEMPTS):
    """A version from generate() in which check finds no flaw: (version, flaws, count).

    check(version) returns (flaws, rank). If flaws remain after attempts more versions, the
    highest rank wins. The version is None if already the first brought no audio; if only a later
    one fails, the best so far stays."""
    best, flaws, best_rank = None, [], None
    n = 0
    while n <= attempts:
        version = generate()
        if version is None:
            break
        n += 1
        new_flaws, rank = check(version)
        if best_rank is None or rank > best_rank:
            best, flaws, best_rank = version, new_flaws, rank
        if not new_flaws:
            break
    return best, flaws, n


def fade_out(audio: np.ndarray) -> np.ndarray:
    """The last FADE_OUT seconds linearly to zero; an end that is already quiet hardly changes."""
    n = min(len(audio), int(FADE_OUT * SAMPLE_RATE))
    if n == 0:
        return audio
    audio = audio.copy()
    audio[-n:] *= np.linspace(1.0, 0.0, n, dtype=np.float32)
    return audio


def sound_key(ref_audio_path: Path, ref_text: str, keep_breath: bool,
              run_on: bool = True, check: str = "") -> str:
    """Checksum over everything except the text that determines the sound of a chunk.

    Run-on and TEMPERATURE belong to it, both count only when narrating. The speech service
    computes without them and asks with run_on=False; its stock keeps the keys from before.
    check names the checks switched on: a run with them takes over no chunks that were made
    without them."""
    parts = [model_id().encode(), ref_audio_path.read_bytes(), ref_text.encode(),
             b"keep-breath" if keep_breath else b"breath-attenuated"]
    if run_on:
        parts.append(f"run-on:{RUN_ON}".encode())
        if not WINDOWS:
            parts.append(f"temperature:{TEMPERATURE}".encode())
    if check:
        parts.append(f"check:{check}".encode())
    h = hashlib.sha256()
    for part in parts:
        h.update(hashlib.sha256(part).digest())
    return h.hexdigest()


def chunk_file(number: int, chunk: str, key: str) -> str:
    digest = hashlib.sha256(f"{key}\n{chunk}".encode()).hexdigest()[:16]
    return f"{number:05d}_{digest}.wav"


def save_chunk(path: Path, audio: np.ndarray) -> None:
    """Write under .tmp first, then rename: an abort while writing would otherwise leave
    half a WAV that would count as finished on restart."""
    tmp = path.with_name(path.name + ".tmp")
    sf.write(tmp, audio, SAMPLE_RATE, subtype="PCM_16", format="WAV")
    os.replace(tmp, path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Qwen3-TTS: text file -> WAV (voice clone)")
    parser.add_argument("--voice", default=DEFAULT_VOICE,
                        help=f"voice from voices/ or {OWN_VOICES} (default: {DEFAULT_VOICE})")
    parser.add_argument("--keep-breath", action="store_true",
                        help="do not attenuate breathing")
    parser.add_argument("--chunks", type=Path, metavar="DIR",
                        help="store finished chunks here and take them over on restart")
    parser.add_argument("--timings", type=Path, metavar="FILE",
                        help="write start and end of every chunk in samples as JSON")
    parser.add_argument("--check-voice", type=float, metavar="SCORE",
                        help="regenerate chunks whose voice is less similar to the reference "
                             "(0 to 1, about 0.95; not on Windows)")
    parser.add_argument("--check-command", metavar="PROGRAM",
                        help="program called per chunk with the WAV and a text file: "
                             "exit 0 all right, 1 make anew, else not checked")
    parser.add_argument("input", type=Path, help="text file (UTF-8)")
    parser.add_argument("output", type=Path, help="output WAV")
    args = parser.parse_args()

    # Root on WARNING: otherwise httpx reports every model request to Hugging Face
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(message)s")
    log.setLevel(logging.INFO)

    if args.check_voice is not None:
        if WINDOWS:
            log.error("--check-voice is not available on Windows")
            return 1
        if not 0 < args.check_voice < 1:
            log.error("--check-voice needs a value between 0 and 1")
            return 1
    if args.check_command and not shutil.which(args.check_command):
        log.error("Check command missing or not executable: %s", args.check_command)
        return 1

    ref_audio_path = voice_path(args.voice)
    ref_text_path = ref_audio_path.with_suffix(".txt")
    if not ref_audio_path.is_file():
        log.error("Unknown voice: %s (available: %s)", args.voice, ", ".join(voices()))
        return 1
    for path in (args.input, ref_text_path):
        if not path.is_file():
            log.error("File missing: %s", path)
            return 1

    paragraphs = read_paragraphs(args.input.read_text(encoding="utf-8"))
    if not paragraphs:
        log.error("No text in %s", args.input)
        return 1
    # Per chunk: text and whether it ends a paragraph (longer pause after it)
    plan = [(chunk, i == len(pc) - 1)
            for pc in (split_paragraph(p) for p in paragraphs) for i, chunk in enumerate(pc)]
    total = len(plan)
    ref_text = ref_text_path.read_text(encoding="utf-8").strip()

    files: list[Path | None] = [None] * total
    if args.chunks:
        args.chunks.mkdir(parents=True, exist_ok=True)
        check = (f"{args.check_voice or ''}|{args.check_command or ''}"
                 if args.check_voice or args.check_command else "")
        key = sound_key(ref_audio_path, ref_text, args.keep_breath, check=check)
        files = [args.chunks / chunk_file(n, chunk, key) for n, (chunk, _) in enumerate(plan, 1)]
        wanted = {f.name for f in files if f}
        for old in args.chunks.iterdir():
            if CHUNK_FILE_RE.match(old.name) and old.name not in wanted:
                old.unlink()
        cached = sum(1 for f in files if f and f.is_file())
        if cached:
            log.info("Resuming: %d of %d chunks are already in %s", cached, total, args.chunks)
    missing = [f is None or not f.is_file() for f in files]

    model = ref_audio = attenuate = None
    if any(missing):
        if not args.keep_breath:
            from breath import attenuate

        model = load_tts_model()
        ref_audio, ref_text = load_reference(model, args.voice)
    ref_vector = (voice_vector(model, np.array(ref_audio))
                  if args.check_voice and model is not None else None)
    unchecked = 0

    def version_generate(chunk: str):
        """A finished chunk including breath and fade-out: (audio, without run-on, breaths)."""
        audio, without = chunk_generate(
            lambda text: synthesize_chunk(model, text, ref_audio, ref_text,
                                          temperature=TEMPERATURE), chunk)
        if audio is None:
            return None
        breaths = 0
        if attenuate is not None:
            audio, breaths = attenuate(audio, SAMPLE_RATE)
        return fade_out(audio), without, breaths

    def version_check(chunk: str, version) -> tuple[list[str], tuple]:
        """Flaws and rank: first the right voice counts, then the check command."""
        nonlocal unchecked
        audio, flaws, similar, voice_good, command_good = version[0], [], 1.0, True, True
        if ref_vector is not None and len(audio) >= VOICE_FROM_SECONDS * SAMPLE_RATE:
            similar = float(voice_vector(model, audio) @ ref_vector)
            voice_good = similar >= args.check_voice
            if not voice_good:
                flaws.append(f"voice {similar:.3f}")
        if args.check_command:
            reply = ask_command(args.check_command, audio, chunk)
            unchecked += reply is None
            command_good = reply is not False
            if not command_good:
                flaws.append("check command")
        return flaws, (voice_good, command_good, similar)

    pause_chunk = np.zeros(int(SAMPLE_RATE * PAUSE_CHUNK), dtype=np.float32)
    pause_paragraph = np.zeros(int(SAMPLE_RATE * PAUSE_PARAGRAPH), dtype=np.float32)

    resume_hint = (f"Finished chunks stay in {args.chunks}; the same call resumes there."
                   if args.chunks else "")
    samples = 0
    breaths = 0
    without_run_on = 0
    replaced = flagged = 0
    n = 0
    timings: list[dict] = []
    start = time.time()
    try:
        with sf.SoundFile(args.output, "w", SAMPLE_RATE, 1, subtype="PCM_16") as out:
            for n, ((chunk, ends_paragraph), path, todo) in enumerate(
                    zip(plan, files, missing, strict=True), 1):
                if not todo:
                    audio, _ = sf.read(path, dtype="float32")
                else:
                    version, flaws, count = best_version(
                        lambda c=chunk: version_generate(c),
                        lambda v, c=chunk: version_check(c, v))
                    if version is None:
                        log.error("Chunk %d/%d failed after %d attempts, stopping. %s",
                                  n, total, RUN_ON_ATTEMPTS + MAX_ATTEMPTS, resume_hint)
                        return 1
                    audio, without, k = version
                    without_run_on += without
                    breaths += k
                    replaced += count > 1 and not flaws
                    flagged += bool(flaws)
                    if flaws:
                        log.warning("Flagged after %d versions, the best one stays: chunk %d/%d (%s)",
                                    count, n, total, ", ".join(flaws))
                    elif count > 1:
                        log.info("Version %d taken: chunk %d/%d", count, n, total)
                    if path:
                        save_chunk(path, audio)
                    log.info("Chunk %d/%d (%.0f s)", n, total, time.time() - start)
                pause = pause_paragraph if ends_paragraph else pause_chunk
                timings.append({"text": chunk, "paragraph_end": ends_paragraph,
                                "start": samples, "end": samples + len(audio)})
                out.write(audio)
                out.write(pause)
                samples += len(audio) + len(pause)
    except KeyboardInterrupt:
        if args.chunks:
            ready = sum(1 for f in files if f and f.is_file())
            log.info("Aborted, %d of %d chunks are finished. %s", ready, total, resume_hint)
        else:
            log.info("Aborted at chunk %d/%d.", max(n, 1), total)
        return 130

    if args.timings:
        # Only after the last chunk: an aborted run leaves no timings that belong to half a
        # WAV.
        tmp = args.timings.with_name(args.timings.name + ".tmp")
        tmp.write_text(json.dumps({"sample_rate": SAMPLE_RATE, "total": samples, "chunks": timings},
                                  ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, args.timings)

    reused = total - sum(missing)
    summary = [f"Audio {samples / SAMPLE_RATE:.0f} s", f"compute time {time.time() - start:.0f} s"]
    if reused < total:
        summary.append("breath unchanged" if args.keep_breath else f"{breaths} breaths attenuated")
        summary.append(f"{without_run_on} chunks without run-on")
        if args.check_voice or args.check_command:
            summary.append(f"after the check {replaced} chunks replaced, {flagged} still flagged")
        if unchecked:
            summary.append(f"check command failed {unchecked} times")
    if reused:
        summary.append(f"{reused} chunks taken over")
    log.info(", ".join(summary))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
