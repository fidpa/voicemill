"""
vocals.py - Recorded vocal sounds in the spoken text, such as [laugh], for the speech service

A word in square brackets stands in the text for a vocal sound: "That went well. [laugh] And now?"
The speech service speaks the text before it, plays a recording and speaks the text after it. The
recordings belong to a voice and lie next to it, voluntarily:

    <voice>.wav, <voice>.txt             the voice itself (qwen.voice_path)
    <voice>/vocals/<sound>_<nr>.wav      its vocal sounds, 24 kHz; without _<nr> if there is only one

The folder of its own, vocals/, keeps them apart from the additional recordings, which lie directly
in <voice>/ (qwen.load_manners). If there are several recordings of a sound, the same one never
comes twice in a row while the service runs. If the voice does not have the sound, the bracket is
dropped, and the sentence sounds without it. [word](target), numbers, spaces and single letters in
brackets are not vocal sounds and stay in the text.

The recordings may be raw: the audio is cropped to the sound here and faded in and out, the level is
matched to the voice by the service.
"""

import itertools
import logging
import random
import re
import unicodedata
from pathlib import Path

import numpy as np
import qwen

log = logging.getLogger("speech_service")

VOCAL = re.compile(r"\[([^\W\d_]{2,30})\](?!\()")
DIR = "vocals"
FILE = re.compile(r"([^\W\d_]{2,30})(?:_\d+)?")
MAX_SECONDS = 10.0  # a longer file is not a vocal sound but a mistake

# Crop: The sound reaches from the first to the last frame that lies at most this many dB below the
# loudest one, plus MARGIN. Measured on Stimmwerk on 2026-12-23: laughing and sighing fade between
# -25 and -40 dB for another 0.1 to 0.3 s, that belongs to them
THRESHOLD_DB = 40.0
MARGIN = 0.02
FADE_IN = 0.01
FADE_OUT = 0.06
FRAME = 0.01

# A short part of a sentence often fails on its own: with the voice colleague 5 of 10 runs with
# "Oh,", "Well," and the like gave no audio (2026-12-24). The model therefore speaks FILLER behind
# it, and the cut is made in the pause before it, as with qwen.RUN_ON. The threshold is lower than
# the 35 dB of Stimmwerk, because the pauses of colleague are only about 25 dB quieter than its
# speech: at 35 dB 5 of 30 runs had a cut, at 22 dB 29 of 30. With all seven voices 144 of 150
# runs had one, and Whisper found exactly the part in 143 of the 144 cuts (measured on 2026-12-24)
FILLER = "That was the whole sentence."
FILLER_DURATION = (0.8, 1.7)  # seconds from the end of the pause to the last sound
FILLER_PAUSE = 0.12  # shorter gaps are stops within a word
FILLER_THRESHOLD_DB = 22.0
FILLER_ATTEMPTS = 3

_MARKS = ".,;:!?…"
_PARAGRAPH_END = re.compile(r"\n[ \t]*\n\s*\Z")
_PARAGRAPH_START = re.compile(r"[ \t]*\n[ \t]*\n")


def vocal_name(word: str) -> str:
    """Name of a vocal sound as it is compared in the marker and in the file name: lower case, in
    one Unicode form. So [Yawn] finds yawn_1.wav too."""
    return unicodedata.normalize("NFC", word).casefold()


def is_vocal(entry: tuple) -> bool:
    """Whether an entry in the plan of the service is a vocal sound: bracket as text and finished
    audio."""
    return len(entry) > 2 and VOCAL.fullmatch(entry[0]) is not None


def _join(before: str, after: str) -> tuple[str, str]:
    """Punctuation right behind the bracket belongs to the text before it: "Good [laugh]." becomes
    "Good." and nothing. A mark that already stands there stays; only the end of a sentence replaces
    a comma."""
    hit = re.match(rf"[ \t]*([{re.escape(_MARKS)}]+)", after)
    if not hit:
        return before, after
    after = after[hit.end():]
    marks, text = hit.group(1), before.rstrip()
    if not text:
        return before, after
    if text[-1] not in _MARKS:
        return text + marks, after
    if text[-1] in ",;:" and marks[0] in ".!?…":
        return text.rstrip(",;: ") + marks, after
    return before, after


def split(text: str, recording) -> list:
    """Split the text at the vocal sounds: parts of text as str, sounds as (name, sound).
    recording(name) returns the audio or None; then the bracket is dropped and the text runs
    through. Parts of text without a word are left out."""
    parts: list = []
    pending, position = "", 0
    for hit in VOCAL.finditer(text):
        pending += text[position:hit.start()]
        position = hit.end()
        name = vocal_name(hit.group(1))
        sound = recording(name)
        pending, rest = _join(pending, text[position:])
        position = len(text) - len(rest)
        if sound is not None:
            parts += [pending, (name, sound)]
            pending = ""
        elif pending[-1:].isspace() or not pending:
            # Otherwise two spaces would remain; the text keeps a change of paragraph
            position += len(rest) - len(rest.lstrip(" \t"))
    parts.append(pending + text[position:])
    return [t for t in parts if not isinstance(t, str) or re.search(r"\w", t)]


def remove(text: str) -> str:
    """Text without the brackets of all vocal sounds."""
    return "".join(split(text, lambda _: None))


def ends_with_paragraph(text: str) -> bool:
    return _PARAGRAPH_END.search(text) is not None


def begins_with_paragraph(text: str) -> bool:
    return _PARAGRAPH_START.match(text) is not None


def _level(audio: np.ndarray) -> np.ndarray:
    """Level per FRAME in dB."""
    n = int(FRAME * qwen.SAMPLE_RATE)
    frames = audio[:len(audio) // n * n].reshape(-1, n).astype(np.float64)
    return 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-9)


def crop(audio: np.ndarray) -> np.ndarray | None:
    """The vocal sound without the silence before and after it, faded in and out; None without
    sound."""
    db = _level(audio)
    if not len(db) or db.max() < -60:
        return None
    loud = np.flatnonzero(db > db.max() - THRESHOLD_DB)
    sr = qwen.SAMPLE_RATE
    start = max(0, int((loud[0] * FRAME - MARGIN) * sr))
    until = min(len(audio), int(((loud[-1] + 1) * FRAME + MARGIN) * sr))
    sound = np.array(audio[start:until], np.float32)
    fade_in, fade_out = (min(len(sound) // 2, int(s * sr)) for s in (FADE_IN, FADE_OUT))
    sound[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
    sound[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)
    return sound


def _read(path: Path) -> np.ndarray | None:
    """Recording, cropped, or None with a warning in the log."""
    try:
        import soundfile as sf
        audio, rate = sf.read(str(path), dtype="float32", always_2d=True)
    # LibsndfileError is a RuntimeError
    except (OSError, RuntimeError, ValueError) as e:
        log.warning("Vocal sound %s not readable: %s", path.name, e)
        return None
    audio = audio.mean(axis=1)
    if rate != qwen.SAMPLE_RATE or len(audio) > MAX_SECONDS * rate or not np.isfinite(audio).all():
        log.warning("Vocal sound %s does not fit (%s Hz, %.1f s; expected %s Hz, at most %g s)",
                    path.name, rate, len(audio) / rate, qwen.SAMPLE_RATE, MAX_SECONDS)
        return None
    sound = crop(audio)
    if sound is None:
        log.warning("Vocal sound %s is silent", path.name)
    return sound


def recordings(voice: str) -> dict[str, list[Path]]:
    """Vocal sounds of the voice with their recordings, empty without any. Read per job: a new file
    applies from the next answer on."""
    found: dict[str, list[Path]] = {}
    dir = qwen.voice_path(voice).with_suffix("") / DIR
    for path in sorted(dir.glob("*.wav")):
        hit = FILE.fullmatch(unicodedata.normalize("NFC", path.stem))
        if hit:
            found.setdefault(vocal_name(hit.group(1)), []).append(path)
    return found


class Vocals:
    """Chooses the recordings and remembers the last one per voice and vocal sound."""

    def __init__(self):
        self._last: dict[tuple[str, str], Path] = {}

    def sound(self, voice: str, name: str) -> np.ndarray | None:
        """A recording of the vocal sound, random, but not the last one while there is another. It
        passes over an unreadable one. None if the voice does not have the sound."""
        choice = recordings(voice).get(name, [])
        random.shuffle(choice)
        choice.sort(key=lambda path: path == self._last.get((voice, name)))
        for path in choice:
            sound = _read(path)
            if sound is not None:
                self._last[voice, name] = path
                return sound
        log.info("Vocal sound [%s] is missing for the voice %s, it is dropped", name, voice)
        return None


def filler_cut(audio: np.ndarray) -> np.ndarray | None:
    """The chunk without FILLER at the end, cut in the pause before it; None if no gap fits. Among
    several the longest one counts."""
    db = _level(audio)
    if not len(db):
        return None
    loud = np.flatnonzero(db > db.max() - FILLER_THRESHOLD_DB)
    best = None
    for a, b in itertools.pairwise(loud):
        pause, rest = (b - a - 1) * FRAME, (loud[-1] - b + 1) * FRAME
        if (pause >= FILLER_PAUSE and FILLER_DURATION[0] <= rest <= FILLER_DURATION[1]
                and (best is None or pause > best[1])):
            best = (a, pause)
    if best is None:
        return None
    end = (best[0] + 1) * FRAME + min(0.1, best[1] / 2)
    return qwen.fade_out(audio[:int(end * qwen.SAMPLE_RATE)])


def speak_short(generate, sentence: str) -> np.ndarray | None:
    """Compute a short part of a sentence through generate(text) (returns audio or None), with
    FILLER behind it. None if the filler could never be cut off cleanly."""
    text = sentence.rstrip()
    if text[-1:] not in tuple(".!?…"):
        text = text.rstrip(",;: ") + "."
    for _ in range(FILLER_ATTEMPTS):
        audio = generate(f"{text} {FILLER}")
        sound = filler_cut(audio) if audio is not None else None
        if sound is not None:
            return sound
    return None
