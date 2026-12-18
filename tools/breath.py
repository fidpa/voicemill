"""
breath.py - detect and attenuate breathing (for qwen.py and the speech service)

Qwen3-TTS breathes in audibly, above all at the start of every text chunk. This module finds the
breaths with the model Respiro-en and attenuates them by ATTENUATION_DB. Nothing is cut out, the
length stays the same; soft cosine ramps inside the breath avoid clicks.

Why this way: a level gate (attenuate everything quiet) also hit quiet word endings in the
listening test, and cutting made the transitions choppy. A reference voice with muted breaths
made the clone audibly worse (tests of 2026-10-24).

Model: Respiro-en (Dong Yang, MIT, https://huggingface.co/DongYANG/Respiro-en), network and
features after breath-removal (Lukasz Liniewicz, MIT); mel filters and levels as in librosa (ISC).
It computes in numpy and scipy on the CPU, without PyTorch, so that the detection also runs in
the bundle of the Mac app and in CI. The first call downloads the weights (35 MB) to
~/.cache/huggingface; a restricted unpickler reads only tensors from them, after a verified
checksum. Checked against the rebuild with torch 2.14.1, torchaudio 2.11.0 and librosa 1.0.0:
the same breaths, boundaries at most 10 ms apart (measured on 2026-11-30 for Stimmwerk).

Usage (for existing files):
    .venv/bin/python tools/breath.py IN.wav|.mp3 OUT.wav [--db 18]
"""

import argparse
import collections
import hashlib
import logging
import math
import pickle
import sys
import zipfile

import numpy as np
import soundfile as sf
from scipy.signal import firwin, kaiserord, resample_poly
from scipy.special import expit

ATTENUATION_DB = 18.0
THRESHOLD = 0.064     # threshold from the Respiro-en paper
MIN_FRAMES = 20       # shortest breath: 20 frames of 10 ms
FADE = 0.03           # ramp at the start and end of a breath (s)
WINDOW = 30.0         # detect long files in windows of this length (s) ...
OVERLAP = 2.0         # ... with this overlap

MODEL_REPO = "DongYANG/Respiro-en"
MODEL_FILE = "respiro-en.pt"
# State the detection is checked against. If the file changes on the Hub, load() fetches this
# revision instead of using foreign weights (full hash, otherwise the Hub asks every time)
MODEL_REVISION = "ea478afd15a27ec4f24598cb77dc8199a9bcf35e"
MODEL_SHA256 = "1f4a9b96f96645c480bf0e07b1e18cd68878ac0b4bb5dc920ad93f9b17df858a"

SR = 16000            # rate the model computes at
N_FFT, HOP, N_MELS = 400, 160, 128  # 25 ms window, 10 ms step
MIN_SAMPLES = 480     # shorter does not fit the first convolution step; then there are no hits
EPS = 1e-5            # LayerNorm and BatchNorm as in torch

log = logging.getLogger("breath")
_weights: dict | None = None


class ChecksumError(ValueError):
    """The file does not have the checksum the detection is checked against."""


# --- Weights without torch ------------------------------------------------------------------

class _StorageType:
    def __init__(self, dtype: str) -> None:
        self.dtype = np.dtype(dtype)


_FLOAT = _StorageType("<f4")
_LONG = _StorageType("<i8")


def _rebuild_tensor_v2(storage, offset, size, stride, requires_grad, hooks):
    """Stand-in for torch._utils._rebuild_tensor_v2: only contiguous tensors that lie wholly in
    their storage; the values from the file never go into a view unchecked."""
    size, stride = tuple(size), tuple(stride)
    expected, step = [], 1
    for n in reversed(size):
        expected.append(step)
        step *= n
    if tuple(reversed(expected)) != stride:
        raise pickle.UnpicklingError(f"tensor not contiguous: {size} {stride}")
    count = math.prod(size)
    if not isinstance(offset, int) or offset < 0 or offset + count > len(storage):
        raise pickle.UnpicklingError("tensor reaches beyond its storage")
    return storage[offset:offset + count].reshape(size)


# The checkpoint contains nothing more (pickletools, 2026-11-30); everything else is rejected
_ALLOWED = {
    ("collections", "OrderedDict"): collections.OrderedDict,
    ("torch._utils", "_rebuild_tensor_v2"): _rebuild_tensor_v2,
    ("torch", "FloatStorage"): _FLOAT,
    ("torch", "LongStorage"): _LONG,
}


class _Unpickler(pickle.Unpickler):
    def __init__(self, file, archive: zipfile.ZipFile, prefix: str) -> None:
        super().__init__(file)
        self._archive, self._prefix = archive, prefix
        self._cache: dict[str, np.ndarray] = {}

    def find_class(self, module, name):
        try:
            return _ALLOWED[(module, name)]
        except KeyError:
            raise pickle.UnpicklingError(f"not allowed: {module}.{name}") from None

    def persistent_load(self, pid):
        if (not isinstance(pid, tuple) or len(pid) != 5 or pid[0] != "storage"
                or not isinstance(pid[1], _StorageType) or not isinstance(pid[4], int)):
            raise pickle.UnpicklingError(f"unknown reference: {pid!r}")
        _, storage_type, key, _location, numel = pid  # the location (say cuda:0) does not matter
        key = str(key)
        if key in self._cache:
            # Several tensors share one storage (the eight of the LSTM)
            data = self._cache[key]
            if data.dtype != storage_type.dtype or len(data) != numel:
                raise pickle.UnpicklingError(f"storage {key} contradictory")
            return data
        try:
            raw = self._archive.read(f"{self._prefix}/data/{key}")
        except KeyError:
            raise pickle.UnpicklingError(f"storage {key} missing") from None
        if len(raw) != numel * storage_type.dtype.itemsize:
            raise pickle.UnpicklingError(f"storage {key}: length does not match")
        data = np.frombuffer(raw, dtype=storage_type.dtype)
        self._cache[key] = data
        return data


def expected_shapes() -> dict[str, tuple[int, ...]]:
    """Every key of the network with its shape; load_checkpoint demands exactly these."""
    s: dict[str, tuple[int, ...]] = {
        "downsampling.conv1.0.weight": (1, 3, 3, 3), "downsampling.conv1.0.bias": (1,),
        "downsampling.conv2.0.weight": (1, 1, 3, 3), "downsampling.conv2.0.bias": (1,),
        "upsampling.deconv.0.weight": (128, 128, 3), "upsampling.deconv.0.bias": (128,),
        "upsampling.deconv.2.weight": (128, 128, 3), "upsampling.deconv.2.bias": (128,),
        "linear.weight": (128, 31), "linear.bias": (128,),
        "fc.weight": (1, 512), "fc.bias": (1,)}
    for i in range(8):
        p = f"conformer.conformer_layers.{i}."
        for ffn in ("ffn1.", "ffn2."):
            q = p + ffn + "sequential."
            s.update({q + "0.weight": (128,), q + "0.bias": (128,),
                      q + "1.weight": (256, 128), q + "1.bias": (256,),
                      q + "4.weight": (128, 256), q + "4.bias": (128,)})
        for norm in ("self_attn_layer_norm.", "final_layer_norm.", "conv_module.layer_norm."):
            s[p + norm + "weight"] = s[p + norm + "bias"] = (128,)
        q = p + "conv_module.sequential."
        s.update({p + "self_attn.in_proj_weight": (384, 128),
                  p + "self_attn.in_proj_bias": (384,),
                  p + "self_attn.out_proj.weight": (128, 128),
                  p + "self_attn.out_proj.bias": (128,),
                  q + "0.weight": (256, 128, 1), q + "0.bias": (256,),
                  q + "2.weight": (128, 1, 31), q + "2.bias": (128,),
                  q + "3.weight": (128,), q + "3.bias": (128,),
                  q + "3.running_mean": (128,), q + "3.running_var": (128,),
                  q + "5.weight": (128, 128, 1), q + "5.bias": (128,)})
    for d in ("", "_reverse"):
        s.update({f"lstm.weight_ih_l0{d}": (1024, 128), f"lstm.weight_hh_l0{d}": (1024, 256),
                  f"lstm.bias_ih_l0{d}": (1024,), f"lstm.bias_hh_l0{d}": (1024,)})
    return s


def load_checkpoint(path, sha256: str | None = MODEL_SHA256) -> dict[str, np.ndarray]:
    """Weights of the network from a torch checkpoint (zip with data.pkl), without torch.
    sha256=None only for tests with their own files."""
    with open(path, "rb") as f:
        content = f.read()
    if sha256 is not None and hashlib.sha256(content).hexdigest() != sha256:
        raise ChecksumError(f"{path}: checksum does not match")
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        pkl = [n for n in names if n.endswith("/data.pkl")]
        if len(pkl) != 1:
            raise pickle.UnpicklingError("data.pkl missing or ambiguous")
        prefix = pkl[0][:-len("/data.pkl")]
        byte_order = z.read(f"{prefix}/byteorder") if f"{prefix}/byteorder" in names else b""
        if byte_order.strip() != b"little":
            raise pickle.UnpicklingError(f"byte order not little: {byte_order!r}")
        with z.open(pkl[0]) as f:
            obj = _Unpickler(f, z, prefix).load()
    if not isinstance(obj, dict) or not isinstance(obj.get("model"), dict):
        raise ValueError("checkpoint without weights under 'model'")
    weights = {k: v for k, v in obj["model"].items() if not k.endswith("num_batches_tracked")}
    expected = expected_shapes()
    if set(weights) != set(expected):
        differing = sorted(set(weights) ^ set(expected))
        raise ValueError(f"keys do not match the network: {differing[:5]}")
    for k, shape in expected.items():
        if not isinstance(weights[k], np.ndarray) or weights[k].shape != shape \
                or weights[k].dtype != np.float32:
            raise ValueError(f"{k}: shape or type does not match")
    return weights


def load() -> None:
    """Load the weights unless done already; the service calls this at start. An error (no
    network and nothing in the cache, wrong file) reaches the caller."""
    global _weights
    if _weights is not None:
        return
    from huggingface_hub import hf_hub_download  # lazy: the tests do not need the Hub
    try:
        _weights = load_checkpoint(hf_hub_download(MODEL_REPO, MODEL_FILE))
    except ChecksumError:
        log.warning("%s has changed on the Hub, loading the checked state %s",
                    MODEL_REPO, MODEL_REVISION[:8])
        _weights = load_checkpoint(
            hf_hub_download(MODEL_REPO, MODEL_FILE, revision=MODEL_REVISION))


# --- Features (as librosa 1.0.0) ------------------------------------------------------------

def _hz_to_mel(f):
    """Slaney scale: linear up to 1 kHz, logarithmic above."""
    f = np.asanyarray(f, dtype=np.float64)
    f_sp, min_log_hz = 200.0 / 3, 1000.0
    logstep = np.log(6.4) / 27.0
    return np.where(f >= min_log_hz,
                    min_log_hz / f_sp + np.log(np.maximum(f, min_log_hz) / min_log_hz) / logstep,
                    f / f_sp)


def _mel_to_hz(m):
    m = np.asanyarray(m, dtype=np.float64)
    f_sp, min_log_hz = 200.0 / 3, 1000.0
    min_log_mel, logstep = min_log_hz / f_sp, np.log(6.4) / 27.0
    return np.where(m >= min_log_mel, min_log_hz * np.exp(logstep * (m - min_log_mel)), f_sp * m)


def _mel_filters() -> np.ndarray:
    """Triangular filters with Slaney normalization, computed as librosa.filters.mel (float32)."""
    weights = np.zeros((N_MELS, 1 + N_FFT // 2), dtype=np.float32)
    fftfreqs = np.fft.rfftfreq(n=N_FFT, d=1.0 / SR)
    mel_f = _mel_to_hz(np.linspace(_hz_to_mel(0.0), _hz_to_mel(SR / 2.0), N_MELS + 2))
    fdiff = np.diff(mel_f)
    ramps = np.subtract.outer(mel_f, fftfreqs)
    for i in range(N_MELS):
        weights[i] = np.maximum(0, np.minimum(-ramps[i] / fdiff[i], ramps[i + 2] / fdiff[i + 1]))
    weights *= (2.0 / (mel_f[2:N_MELS + 2] - mel_f[:N_MELS]))[:, np.newaxis]
    return weights


_MEL = _mel_filters()
# Periodic Hann window in float64 as scipy.signal.get_window, which librosa uses
_HANN = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N_FFT) / N_FFT)


def _mel_db(y: np.ndarray) -> np.ndarray:
    """Log mel as librosa.power_to_db(melspectrogram(...), ref=np.max): centered frames with
    zeros at the edges, power, relative to the maximum, floor 80 dB below it."""
    y = np.pad(y.astype(np.float32), (N_FFT // 2, N_FFT // 2))
    frames = np.lib.stride_tricks.sliding_window_view(y, N_FFT)[::HOP]
    spec = np.fft.rfft(frames * _HANN, axis=-1).astype(np.complex64)
    s = _MEL @ (np.abs(spec) ** 2).T
    db = 10.0 * np.log10(np.maximum(1e-10, s))
    db -= 10.0 * np.log10(np.maximum(1e-10, np.max(s)))
    return np.maximum(db, db.max() - 80.0).astype(np.float32)


def _zcr(wav: np.ndarray) -> np.ndarray:
    """Zero crossings per frame (25 ms, centered), as breath-removal."""
    wav = np.pad(wav, (N_FFT // 2, N_FFT // 2))
    n = 1 + (len(wav) - N_FFT) // HOP
    changes = np.abs(np.diff(np.sign(wav).astype(np.int8).astype(np.int16)))
    total = np.concatenate([[0], np.cumsum(changes, dtype=np.int64)])
    start = np.arange(n) * HOP
    return ((total[start + N_FFT - 1] - total[start]) * 0.5 / N_FFT).astype(np.float32)


def features(y16: np.ndarray) -> np.ndarray:
    """(3, 128, frames): log mel, variance over the mel bands (ddof=1 as torch.var), ZCR."""
    mel = _mel_db(y16)
    frames = mel.shape[1]
    vms = np.var(mel, axis=0, ddof=1).astype(np.float32)
    zcr = _zcr(y16)[:frames]
    return np.stack([mel, np.broadcast_to(vms, (N_MELS, frames)),
                     np.broadcast_to(zcr, (N_MELS, frames))])


# --- Network: convolution, Conformer (as torchaudio 2.11), BiLSTM ---------------------------

def _layer_norm(x, w, b):
    mu = x.mean(-1, keepdims=True)
    var = ((x - mu) ** 2).mean(-1, keepdims=True)
    return (x - mu) / np.sqrt(var + EPS) * w + b


def _silu(x):
    return x * expit(x)


def _down(x: np.ndarray, w: dict) -> np.ndarray:
    """Two 3x3 convolutions with stride 2 and ReLU; padded on the right to an even length."""
    for name in ("conv1", "conv2"):
        x = np.pad(x, ((0, 0), (0, 0), (0, 1 - x.shape[-1] % 2)))
        win = np.lib.stride_tricks.sliding_window_view(x, (3, 3), axis=(1, 2))[:, ::2, ::2]
        kernel = w[f"downsampling.{name}.0.weight"][0]
        x = np.maximum(np.einsum("chwij,cij->hw", win, kernel, optimize=True)
                       + w[f"downsampling.{name}.0.bias"][0], 0)[np.newaxis]
    return x[0]  # (31, frames/4)


def _ffn(x, w, p):
    h = _layer_norm(x, w[p + "sequential.0.weight"], w[p + "sequential.0.bias"])
    h = _silu(h @ w[p + "sequential.1.weight"].T + w[p + "sequential.1.bias"])
    return h @ w[p + "sequential.4.weight"].T + w[p + "sequential.4.bias"]


def _attention(x, w, p):
    """Self-attention with four heads; q, k, v are one matrix in torch."""
    t = x.shape[0]
    qkv = x @ w[p + "in_proj_weight"].T + w[p + "in_proj_bias"]
    q, k, v = (a.reshape(t, 4, 32).transpose(1, 0, 2) for a in np.split(qkv, 3, axis=-1))
    scores = q @ k.transpose(0, 2, 1) / np.float32(np.sqrt(32.0))
    scores = np.exp(scores - scores.max(-1, keepdims=True))
    scores /= scores.sum(-1, keepdims=True)
    out = (scores @ v).transpose(1, 0, 2).reshape(t, 128)
    return out @ w[p + "out_proj.weight"].T + w[p + "out_proj.bias"]


def _conv_module(x, w, p):
    q = p + "sequential."
    h = _layer_norm(x, w[p + "layer_norm.weight"], w[p + "layer_norm.bias"])
    h = h @ w[q + "0.weight"][:, :, 0].T + w[q + "0.bias"]
    h = h[:, :128] * expit(h[:, 128:])  # GLU
    win = np.lib.stride_tricks.sliding_window_view(np.pad(h, ((15, 15), (0, 0))), 31, axis=0)
    h = np.einsum("tck,ck->tc", win, w[q + "2.weight"][:, 0, :], optimize=True) + w[q + "2.bias"]
    h = ((h - w[q + "3.running_mean"]) / np.sqrt(w[q + "3.running_var"] + EPS)
         * w[q + "3.weight"] + w[q + "3.bias"])
    return _silu(h) @ w[q + "5.weight"][:, :, 0].T + w[q + "5.bias"]


def _conformer_block(x, w, i):
    p = f"conformer.conformer_layers.{i}."
    x = 0.5 * _ffn(x, w, p + "ffn1.") + x
    x = _attention(_layer_norm(x, w[p + "self_attn_layer_norm.weight"],
                               w[p + "self_attn_layer_norm.bias"]), w, p + "self_attn.") + x
    x = _conv_module(x, w, p + "conv_module.") + x
    x = 0.5 * _ffn(x, w, p + "ffn2.") + x
    return _layer_norm(x, w[p + "final_layer_norm.weight"], w[p + "final_layer_norm.bias"])


def _deconv(x, weight, bias):
    """Transposed convolution, kernel 3, stride 2, with ReLU. x has the shape (channels, length)."""
    n = x.shape[1]
    y = np.zeros((weight.shape[1], 2 * n + 1), dtype=np.float32)
    for k in range(3):
        y[:, k:k + 2 * n:2] += weight[:, :, k].T @ x
    return np.maximum(y + bias[:, np.newaxis], 0)


def _lstm(x, w, suffix):
    """One direction of the LSTM; gates in the order of torch (i, f, g, o)."""
    pre = x @ w[f"lstm.weight_ih_l0{suffix}"].T + (w[f"lstm.bias_ih_l0{suffix}"]
                                                     + w[f"lstm.bias_hh_l0{suffix}"])
    whh = np.ascontiguousarray(w[f"lstm.weight_hh_l0{suffix}"].T)
    h = np.zeros(256, dtype=np.float32)
    c = np.zeros(256, dtype=np.float32)
    out = np.empty((len(x), 256), dtype=np.float32)
    for t in range(len(x)):
        g = pre[t] + h @ whh
        c = expit(g[256:512]) * c + expit(g[:256]) * np.tanh(g[512:768])
        h = expit(g[768:]) * np.tanh(c)
        out[t] = h
    return out


def logits(feat: np.ndarray, w: dict) -> np.ndarray:
    """Respiro-en without the final sigmoid: one value per 10 ms frame."""
    seq = feat.shape[-1]
    x = _down(feat, w).T @ w["linear.weight"].T + w["linear.bias"]
    for i in range(8):
        x = _conformer_block(x, w, i)
    x = _deconv(x.T, w["upsampling.deconv.0.weight"], w["upsampling.deconv.0.bias"])
    x = _deconv(x, w["upsampling.deconv.2.weight"], w["upsampling.deconv.2.bias"]).T
    # The LSTM sees all frames from the upsampling, it is cut only afterwards
    h = np.concatenate([_lstm(x, w, ""), _lstm(x[::-1], w, "_reverse")[::-1]], axis=1)
    return (h @ w["fc.weight"].T + w["fc.bias"])[:seq, 0]


# --- Detection and attenuation --------------------------------------------------------------

_FIR: dict[tuple[int, int], np.ndarray] = {}


def _lowpass(up: int, down: int) -> np.ndarray:
    """Low-pass after the specification of soxr_hq, which librosa.resample takes: pass band up
    to 91.3 % of the Nyquist frequency, 126 dB stop band attenuation. The default filter of
    resample_poly let more through above 8 kHz and found one breath more in a test."""
    if (up, down) not in _FIR:
        m = max(up, down)
        taps, beta = kaiserord(126.0, (1.0 - 0.913) / m)
        _FIR[(up, down)] = firwin(taps | 1, (1.0 + 0.913) / 2 / m, window=("kaiser", beta))
    return _FIR[(up, down)]


def _resample16(y: np.ndarray, sr: int) -> np.ndarray:
    if sr == SR:
        return y.astype(np.float32)
    g = math.gcd(sr, SR)
    up, down = SR // g, sr // g
    return resample_poly(y, up, down, window=_lowpass(up, down)).astype(np.float32)


def _detect_window(y16: np.ndarray) -> list[tuple[float, float]]:
    if len(y16) < MIN_SAMPLES:
        return []
    load()
    prob = expit(logits(features(y16), _weights))
    idx = np.flatnonzero(prob > THRESHOLD)
    if not len(idx):
        return []
    runs = np.split(idx, np.flatnonzero(np.diff(idx) != 1) + 1)
    return [(r[0] * 0.01, (r[-1] + 1) * 0.01) for r in runs if len(r) > MIN_FRAMES]


def detect(y: np.ndarray, sr: int) -> list[tuple[float, float]]:
    """Breaths as (start, end) in seconds."""
    y16 = _resample16(y, sr)
    step, win = int((WINDOW - OVERLAP) * SR), int(WINDOW * SR)
    segs: list[tuple[float, float]] = []
    for start in range(0, max(1, len(y16) - int(OVERLAP * SR)), step):
        offset = start / SR
        segs += [(offset + a, offset + b) for a, b in _detect_window(y16[start:start + win])]
    segs.sort()
    merged: list[tuple[float, float]] = []
    for a, b in segs:  # merge hits from overlapping windows
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def attenuate(y: np.ndarray, sr: int, db: float = ATTENUATION_DB) -> tuple[np.ndarray, int]:
    """Attenuate breaths by db; returns the audio and the number of breaths."""
    gain, segs = gains(y, sr, db)
    return y * gain, len(segs)


def gains(y: np.ndarray, sr: int,
          db: float = ATTENUATION_DB) -> tuple[np.ndarray, list[tuple[float, float]]]:
    """Gain per sample that attenuates the breaths by db, and the breaths (detect). Separate
    from attenuate for the speech service, which gets a chunk in blocks: it detects over a
    window and needs the gain and the position of the breaths separately."""
    segs = detect(y, sr)
    gain = np.ones(len(y), dtype=np.float32)
    target = 10 ** (-db / 20)
    fade = int(FADE * sr)
    ramp = (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fade))).astype(np.float32)  # 1 -> 0
    for s, e in segs:
        a, b = int(s * sr), min(len(y), int(e * sr))
        if b - a < 2 * fade:
            continue
        gain[a:a + fade] = np.minimum(gain[a:a + fade], target + (1 - target) * ramp)
        gain[a + fade:b - fade] = target
        gain[b - fade:b] = np.minimum(gain[b - fade:b], target + (1 - target) * ramp[::-1])
    return gain, segs


def main() -> int:
    parser = argparse.ArgumentParser(description="Attenuate breathing (Respiro-en)")
    parser.add_argument("input", help="audio file (WAV or MP3)")
    parser.add_argument("output", help="output WAV")
    parser.add_argument("--db", type=float, default=ATTENUATION_DB,
                        help=f"attenuation in dB (default {ATTENUATION_DB:.0f})")
    args = parser.parse_args()
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(message)s")
    log.setLevel(logging.INFO)

    y, sr = sf.read(args.input, dtype="float32", always_2d=True)
    out, n = attenuate(y.mean(axis=1), sr, args.db)
    sf.write(args.output, out, sr, subtype="PCM_16")
    log.info("%s: %d breaths attenuated by %.0f dB", args.output, n, args.db)
    return 0


if __name__ == "__main__":
    sys.exit(main())
