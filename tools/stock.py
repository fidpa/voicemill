"""
stock.py - Stock of recorded fixed announcements for the speech service

The hook script announces questions, approvals and aborts with a few fixed sentences, such as
"Claude is waiting for your approval for a command:". The service computes such a sentence
once, checks it and stores it here; after that it plays it without computing. Which part of a
job is fixed, the caller says (field fixed, speech_service.py --fixed).

The key of a recording holds everything that determines its sound, except the volume: that only
acts in the player. A new voice, another tempo or an update of mlx-audio therefore gives new
recordings. A recording is computed anew after STOCK_AGE, even if it plays often: Qwen3-TTS
samples its output at random, and a botched take should not stay forever. Whoever wants to be
rid of it earlier deletes it (claude_speak.py stock).

Storage: WAV with 32-bit float, so that the sound from the stock is the same as the freshly
computed one; file 600, directory 700. While the switch STOCK_OFF lies, the stock counts as
empty. On Windows it is off: the service only delivers there, and mlx-audio is missing.
"""

import functools
import hashlib
import logging
import os
import sys
import time
from importlib import metadata
from pathlib import Path

import numpy as np
import qwen

log = logging.getLogger("speech_service")

# Raise when the way a recording is made changes without the key seeing it
FORMAT = "1"
STOCK_AGE = 30 * 24 * 3600  # seconds from storing; set, not measured
TMP_AGE = 3600  # seconds; a leftover .tmp of an aborted write
STOCK_OFF = "stock-off"  # switch next to LAST_PCM of the service, as in the hook script
LAST = "last"  # key of the recording played or stored last

# Check before storing (check). Measured on Stimmwerk on 2026-12-07 with its German voice kollegin, tempo 1.0,
# louder 8, breath lowered: 25 fixed sentences and approval starts twice each, 50 recordings.
# - Seconds per character 0.054 to 0.084; the band leaves about half as margin and only catches
#   gross derailments
# - Silence before the first sound 0.16 to 0.8 s, median 0.46 s
# - 11 of 50 ended without silence, in the middle of a sound (mlx-audio 0.6.1); their last 40 ms
#   lay 4 to 19 dB below the speech level, all others 21 dB and more
S_PER_CHAR_MIN = 0.035
S_PER_CHAR_MAX = 0.13
START_SILENCE_MAX = 1.5  # seconds of silence before the first sound
END_GAP_MIN = 20.0  # dB by which the last 40 ms must lie below the speech level
# Silence before the first sound that a recording in the stock keeps; the rest cost time with
# every announcement. A rest stays so that an output device that only wakes up swallows no word
# (set, not measured)
START_KEEP = 0.15
FRAME = 0.02  # seconds per frame of the level measurement


@functools.lru_cache(maxsize=1)
def compute_path() -> str:
    """Version of mlx-audio: an update changes the sound, such as the sentence endings. Read once
    per process, just as the service keeps the loaded mlx-audio until its restart."""
    try:
        return "mlx-audio " + metadata.version("mlx-audio")
    except metadata.PackageNotFoundError:
        return ""


def key(text: str, voice: str, tempo: float, louder: float, keep_breath: bool,
        tempo_path: str, breath_ident: str) -> str:
    """Checksum over everything that determines the sound of a recording. qwen.sound_key hashes
    model, WAV and text of the voice on every call; a replaced voice so gives new recordings.
    tempo_path: ffmpeg, wsola or none; breath_ident: state of the breath detection, if lowered."""
    wav = qwen.VOICES_DIR / f"{voice}.wav"
    ref_text = (qwen.VOICES_DIR / f"{voice}.txt").read_text(encoding="utf-8").strip()
    parts = (FORMAT, qwen.sound_key(wav, ref_text, keep_breath), compute_path(),
             "" if keep_breath else breath_ident, f"{tempo:.2f}", f"{louder:.1f}", tempo_path,
             text)
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def _level(audio: np.ndarray) -> tuple[float, int] | None:
    """Speech level in dB (median of the frames up to 30 dB below the loudest) and the sample at
    which the first frame up to 25 dB below it begins; None with fewer than three frames."""
    frame = int(FRAME * qwen.SAMPLE_RATE)
    n = len(audio) // frame
    if n < 3:
        return None
    rms = np.sqrt((audio[:n * frame].reshape(n, frame).astype(np.float64) ** 2).mean(axis=1))
    db = 20 * np.log10(rms + 1e-12)
    speech = float(np.median(db[db > db.max() - 30]))
    return speech, int(np.flatnonzero(db > speech - 25)[0]) * frame


def check(audio: np.ndarray, text: str, tempo: float) -> str:
    """Reason why a recording may not go into the stock; empty if it is fit. audio is the
    postprocessed sound without the appended pause. Recognizes a recording that is far too long
    or too short for its text (derailed, swallowed), long silence at the start and an end that
    breaks off in the middle of a sound. Fine faults such as a wrong stress it does not catch."""
    if not len(audio) or not text:
        return "empty"
    duration = len(audio) / qwen.SAMPLE_RATE
    if not S_PER_CHAR_MIN <= duration * tempo / len(text) <= S_PER_CHAR_MAX:
        return f"duration {duration:.2f} s for {len(text)} characters"
    level = _level(audio)
    if level is None:
        return "too short"
    speech, begin = level
    if begin / qwen.SAMPLE_RATE > START_SILENCE_MAX:
        return "long silence at the start"
    end = audio[-int(0.04 * qwen.SAMPLE_RATE):].astype(np.float64)
    end_db = 20 * np.log10(np.sqrt((end ** 2).mean()) + 1e-12)
    if speech - end_db < END_GAP_MIN:
        return f"end only {speech - end_db:.0f} dB below the speech level"
    return ""


def trim(audio: np.ndarray) -> np.ndarray:
    """Shorten the silence before the first sound to START_KEEP."""
    level = _level(audio)
    if level is None:
        return audio
    cut = level[1] - int(START_KEEP * qwen.SAMPLE_RATE)
    return audio[cut:] if cut > 0 else audio


class Stock:
    """Storage in dir; switch is the file STOCK_OFF."""

    def __init__(self, dir: Path, switch: Path):
        self.dir = dir
        self.switch = switch

    def on(self) -> bool:
        return sys.platform != "win32" and not self.switch.exists()

    def _path(self, key: str) -> Path:
        return self.dir / f"{key[:32]}.wav"

    def sound(self, key: str) -> np.ndarray | None:
        """The recording without pause as a new float32 array, or None: stock off, no
        recording, file unreadable or unfit. An error only costs the stock, the sentence is then
        computed and the file replaced when storing."""
        if not self.on():
            return None
        path = self._path(key)
        if not path.is_file():
            return None
        try:
            import soundfile as sf
            audio, rate = sf.read(str(path), dtype="float32", always_2d=False)
        # LibsndfileError is a RuntimeError
        except (OSError, RuntimeError, ValueError) as e:
            log.warning("Stock: %s not readable: %s", path.name, e)
            return None
        if (rate != qwen.SAMPLE_RATE or audio.ndim != 1 or not len(audio)
                or not np.isfinite(audio).all()):
            log.warning("Stock: %s does not fit (rate %s, shape %s)", path.name, rate,
                        audio.shape)
            return None
        return np.ascontiguousarray(audio, np.float32)

    def store(self, key: str, audio: np.ndarray) -> bool:
        """Store a recording (checked, without pause) with shortened silence at the start
        atomically and clear away old ones. Errors only go to the log: the sound has already
        played, only the stock is missing then."""
        if not self.on():
            return False
        audio = trim(np.asarray(audio, np.float32))
        target = self._path(key)
        tmp = target.with_name(target.name + ".tmp")
        try:
            import soundfile as sf
            self.dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as file:
                sf.write(file, np.asarray(audio, np.float32), qwen.SAMPLE_RATE,
                         subtype="FLOAT", format="WAV")
            os.replace(tmp, target)
        except (OSError, RuntimeError, ValueError) as e:
            log.warning("Stock: %s not stored: %s", target.name, e)
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            return False
        self.last_record(key)
        self._clean_up()
        return True

    def last_record(self, key: str) -> None:
        """For "Re-record last" (claude_speak.py stock redo-last)."""
        try:
            self.dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            (self.dir / LAST).write_text(self._path(key).name + "\n", encoding="utf-8")
        except OSError as e:
            log.warning("Stock: last recording not recorded: %s", e)

    def _clean_up(self) -> None:
        now = time.time()
        for pattern, age in (("*.wav", STOCK_AGE), ("*.wav.tmp", TMP_AGE)):
            for path in self.dir.glob(pattern):
                try:
                    if now - path.stat().st_mtime > age:
                        path.unlink(missing_ok=True)
                except OSError:
                    pass  # another call was faster
