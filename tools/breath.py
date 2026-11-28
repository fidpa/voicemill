"""
breath.py - detect and attenuate breathing (for qwen.py)

Qwen3-TTS breathes in audibly, above all at the start of every text chunk. This module
finds the breaths with the model Respiro-en and attenuates them by ATTENUATION_DB.
Nothing is cut out, the length stays the same; soft cosine ramps inside the breath
avoid clicks.

Why this way: a level gate (attenuate everything quiet) also hit quiet word endings in
the listening test, and cutting made the transitions choppy. A reference voice with
muted breaths made the clone audibly worse (tests of 2026-10-24).

Model: Respiro-en (Dong Yang, MIT, https://huggingface.co/DongYANG/Respiro-en),
network and features after breath-removal (Lukasz Liniewicz, MIT). Runs on the CPU;
the first call downloads the weights (35 MB) to ~/.cache/huggingface.

Usage (for existing files):
    .venv/bin/python tools/breath.py IN.wav|.mp3 OUT.wav [--db 18]
"""

import argparse
import logging
import sys

import librosa
import numpy as np
import soundfile as sf
import torch
import torch.nn as nn
from torch.nn import functional as nnf
from torchaudio.models import Conformer

ATTENUATION_DB = 18.0
THRESHOLD = 0.064     # threshold from the Respiro-en paper
MIN_FRAMES = 20       # shortest breath: 20 frames of 10 ms
FADE = 0.03           # ramp at the start and end of a breath (s)
WINDOW = 30.0         # detect long files in windows of this length (s) ...
OVERLAP = 2.0         # ... with this overlap

log = logging.getLogger("breath")
_net = None


def _zcr(wav: np.ndarray, win: int, hop: int) -> np.ndarray:
    wav = np.pad(wav, (win // 2, win // 2))
    n = 1 + (len(wav) - win) // hop
    return np.array([np.sum(np.abs(np.sign(wav[i * hop + 1:i * hop + win]) - np.sign(wav[i * hop:i * hop + win - 1])))
                     * 0.5 / win for i in range(n)], dtype=np.float32)


def _features(wav: np.ndarray, sr: int = 16000) -> tuple[torch.Tensor, torch.Tensor]:
    mel = librosa.power_to_db(librosa.feature.melspectrogram(
        y=wav, sr=sr, n_fft=int(sr * 0.025), hop_length=int(sr * 0.01), n_mels=128), ref=np.max)
    zcr = torch.tensor(_zcr(wav, int(sr * 0.025), int(sr * 0.01))).unsqueeze(0)
    mel = torch.tensor(mel).unsqueeze(0)
    zcr = zcr.unsqueeze(1).expand(-1, 128, -1)
    vms = torch.var(mel, dim=1).unsqueeze(1).expand(-1, mel.shape[1], -1)
    return torch.stack((mel, vms, zcr), dim=1), torch.tensor([zcr.shape[-1]])


class _Down(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.conv1 = nn.Sequential(nn.Conv2d(3, 1, 3, stride=2), nn.ReLU())
        self.conv2 = nn.Sequential(nn.Conv2d(1, 1, 3, stride=2), nn.ReLU())

    def forward(self, x, length):
        for conv in (self.conv1, self.conv2):
            pad = 1 - x.shape[-1] % 2
            x = conv(nnf.pad(x, (0, pad, 0, 0)))
            length = (length - 3 + pad) // 2 + 1
        return x, length


class _Up(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.deconv = nn.Sequential(nn.ConvTranspose1d(128, 128, 3, stride=2), nn.ReLU(),
                                    nn.ConvTranspose1d(128, 128, 3, stride=2), nn.ReLU())

    def forward(self, x):
        return self.deconv(x)


class _DetectionNet(nn.Module):
    """Respiro-en: Conformer and BiLSTM, one breath probability per 10 ms."""

    def __init__(self) -> None:
        super().__init__()
        self.downsampling, self.upsampling = _Down(), _Up()
        self.linear, self.dropout = nn.Linear(31, 128), nn.Dropout(0.1)
        self.conformer = Conformer(input_dim=128, num_heads=4, ffn_dim=256, num_layers=8,
                                   depthwise_conv_kernel_size=31, dropout=0.1)
        self.lstm = nn.LSTM(128, 256, bidirectional=True, batch_first=True)
        self.fc, self.sigmoid = nn.Linear(512, 1), nn.Sigmoid()

    def forward(self, x, length):
        seq = x.shape[-1]
        x, length = self.downsampling(x, length)
        x = self.dropout(self.linear(x.squeeze(1).transpose(1, 2).contiguous()))
        x = self.conformer(x, length)[0].transpose(1, 2).contiguous()
        x = self.upsampling(x).transpose(1, 2).contiguous()
        return self.sigmoid(self.fc(self.lstm(x)[0]).squeeze(-1))[:, :seq]


def _model() -> _DetectionNet:
    global _net
    if _net is None:
        from huggingface_hub import hf_hub_download
        path = hf_hub_download("DongYANG/Respiro-en", "respiro-en.pt")
        _net = _DetectionNet()
        # weights_only: loads only tensors, runs no code from the file
        _net.load_state_dict(torch.load(path, map_location="cpu", weights_only=True)["model"])
        _net.eval()
    return _net


def _detect_window(y16: np.ndarray) -> list[tuple[float, float]]:
    feat, length = _features(y16)
    with torch.no_grad():
        prob = _model()(feat, length)[0].numpy()
    idx = np.flatnonzero(prob > THRESHOLD)
    if not len(idx):
        return []
    runs = np.split(idx, np.flatnonzero(np.diff(idx) != 1) + 1)
    return [(r[0] * 0.01, (r[-1] + 1) * 0.01) for r in runs if len(r) > MIN_FRAMES]


def detect(y: np.ndarray, sr: int) -> list[tuple[float, float]]:
    """Breaths as (start, end) in seconds."""
    y16 = librosa.resample(y, orig_sr=sr, target_sr=16000) if sr != 16000 else y
    step, win = int((WINDOW - OVERLAP) * 16000), int(WINDOW * 16000)
    segs: list[tuple[float, float]] = []
    for start in range(0, max(1, len(y16) - int(OVERLAP * 16000)), step):
        offset = start / 16000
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
    return y * gain, len(segs)


def main() -> int:
    parser = argparse.ArgumentParser(description="Attenuate breathing (Respiro-en)")
    parser.add_argument("input", help="audio file (WAV or MP3)")
    parser.add_argument("output", help="output WAV")
    parser.add_argument("--db", type=float, default=ATTENUATION_DB,
                        help=f"attenuation in dB (default {ATTENUATION_DB:.0f})")
    args = parser.parse_args()
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(message)s")
    log.setLevel(logging.INFO)

    y, sr = librosa.load(args.input, sr=None, mono=True)
    out, n = attenuate(y, sr, args.db)
    sf.write(args.output, out, sr, subtype="PCM_16")
    log.info("%s: %d breaths attenuated by %.0f dB", args.output, n, args.db)
    return 0


if __name__ == "__main__":
    sys.exit(main())
