"""
breath_reference.py - reference values for tests/test_breath.py from the rebuild with torch and librosa

breath.py computes without PyTorch. So that the tests can check that it computes the same as the
network of breath-removal, tests/expected/breath_reference.json keeps values from the original
rebuild: the features of a short sample from librosa and the output of the network in torch for
fixed weights and fixed inputs. Both, sample and weights, are made by the functions here without
a random generator (splitmix64 over integers), so that test and script get the same numbers with
every numpy version.

Only needed when the network or the features change. Computed with torch 2.14.1,
torchaudio 2.11.0 and librosa 1.0.0, which requirements.txt no longer contains:
    .venv/bin/pip install torch==2.14.1 torchaudio==2.11.0 librosa==1.0.0
    .venv/bin/python tests/breath_reference.py

Exit codes: 0 written, 1 output of the network unusable (not finite or too flat).
"""

import json
import sys
from pathlib import Path

import numpy as np

TARGET = Path(__file__).resolve().parent / "expected" / "breath_reference.json"
SR = 16000
SAMPLE_COUNT = 4800       # 0.3 s, 31 frames
NET_FRAMES = 40           # frames of the fixed input for the network
MIN_SPREAD = 0.3          # below that the comparison of the logits checks too little (chosen)


def splitmix(n: int, seed: int) -> np.ndarray:
    """n values in [-1, 1) from splitmix64, computed with integers only."""
    x = (np.arange(n, dtype=np.uint64) + np.uint64(seed)) * np.uint64(0x9E3779B97F4A7C15)
    x = (x ^ (x >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    x = (x ^ (x >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    x = x ^ (x >> np.uint64(31))
    return ((x >> np.uint64(11)).astype(np.float64) / 2.0 ** 52 - 1.0)


def sample() -> np.ndarray:
    """Two tones, in the second half noise like a breath."""
    t = np.arange(SAMPLE_COUNT) / SR
    y = 0.3 * np.sin(2 * np.pi * 220 * t) + 0.1 * np.sin(2 * np.pi * 3100 * t)
    y[SAMPLE_COUNT // 2:] += 0.05 * splitmix(SAMPLE_COUNT - SAMPLE_COUNT // 2, 7)
    return y.astype(np.float32)


def net_input() -> np.ndarray:
    """(3, 128, NET_FRAMES) in the value range of the real features (dB, variance, ZCR)."""
    mel = -40.0 + 40.0 * splitmix(128 * NET_FRAMES, 11).reshape(128, NET_FRAMES)
    var = np.broadcast_to(60.0 + 40.0 * splitmix(NET_FRAMES, 12), (128, NET_FRAMES))
    zcr = np.broadcast_to(0.1 + 0.1 * splitmix(NET_FRAMES, 13), (128, NET_FRAMES))
    return np.stack([mel, var, zcr]).astype(np.float32)


def weights(shapes: dict) -> dict:
    """Fixed weights for every shape of the network, scaled so that the output neither saturates
    nor vanishes: matrices with 2/sqrt(fan_in), the output layer eight times as strong (with
    simple scaling the logits spread only by 0.04), norms around 1, variances positive."""
    w = {}
    for nr, (name, shape) in enumerate(sorted(shapes.items())):
        u = splitmix(int(np.prod(shape)), 1000 + nr).reshape(shape)
        if name.endswith("running_var"):
            w[name] = 0.5 + np.abs(u)
        elif name.endswith("running_mean") or name.endswith("bias") or "bias_" in name:
            w[name] = 0.1 * u
        elif len(shape) == 1:  # weight of a LayerNorm or BatchNorm
            w[name] = 1.0 + 0.1 * u
        else:
            w[name] = u * np.sqrt(3.0 / np.prod(shape[1:])) * (8.0 if name == "fc.weight" else 2.0)
        w[name] = w[name].astype(np.float32)
    return w


def main() -> int:
    import librosa
    import torch
    import torch.nn as nn
    from torch.nn import functional as nnf
    from torchaudio.models import Conformer

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    from breath import expected_shapes

    # Network and features of the original rebuild (breath.py in v0.5.0, after breath-removal)
    class Down(nn.Module):
        def __init__(self):
            super().__init__()
            self.conv1 = nn.Sequential(nn.Conv2d(3, 1, 3, stride=2), nn.ReLU())
            self.conv2 = nn.Sequential(nn.Conv2d(1, 1, 3, stride=2), nn.ReLU())

        def forward(self, x, length):
            for conv in (self.conv1, self.conv2):
                pad = 1 - x.shape[-1] % 2
                x = conv(nnf.pad(x, (0, pad, 0, 0)))
                length = (length - 3 + pad) // 2 + 1
            return x, length

    class Up(nn.Module):
        def __init__(self):
            super().__init__()
            self.deconv = nn.Sequential(nn.ConvTranspose1d(128, 128, 3, stride=2), nn.ReLU(),
                                        nn.ConvTranspose1d(128, 128, 3, stride=2), nn.ReLU())

        def forward(self, x):
            return self.deconv(x)

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.downsampling, self.upsampling = Down(), Up()
            self.linear, self.dropout = nn.Linear(31, 128), nn.Dropout(0.1)
            self.conformer = Conformer(input_dim=128, num_heads=4, ffn_dim=256, num_layers=8,
                                       depthwise_conv_kernel_size=31, dropout=0.1)
            self.lstm = nn.LSTM(128, 256, bidirectional=True, batch_first=True)
            self.fc = nn.Linear(512, 1)

        def forward(self, x, length):  # logits, without the final sigmoid
            seq = x.shape[-1]
            x, length = self.downsampling(x, length)
            x = self.dropout(self.linear(x.squeeze(1).transpose(1, 2).contiguous()))
            x = self.conformer(x, length)[0].transpose(1, 2).contiguous()
            x = self.upsampling(x).transpose(1, 2).contiguous()
            return self.fc(self.lstm(x)[0]).squeeze(-1)[:, :seq]

    y = sample()
    mel = librosa.power_to_db(librosa.feature.melspectrogram(
        y=y, sr=SR, n_fft=int(SR * 0.025), hop_length=int(SR * 0.01), n_mels=128), ref=np.max)
    var = torch.var(torch.tensor(mel), dim=0).numpy()

    net = Net()
    state = {k: torch.tensor(v) for k, v in weights(expected_shapes()).items()}
    missing = net.load_state_dict(state, strict=False)
    if missing.unexpected_keys or any(not k.endswith("num_batches_tracked")
                                      for k in missing.missing_keys):
        print(f"Keys do not match: {missing}", file=sys.stderr)
        return 1
    net.eval()
    inputs = net_input()
    with torch.no_grad():
        logits = net(torch.tensor(inputs)[None], torch.tensor([NET_FRAMES]))[0].numpy()
    if not np.isfinite(logits).all() or logits.std() < MIN_SPREAD:
        print(f"Logits unusable: spread {logits.std():.3f}", file=sys.stderr)
        return 1

    TARGET.write_text(json.dumps({
        "generated_with": {"torch": torch.__version__, "librosa": librosa.__version__},
        "mel": np.round(mel.astype(np.float64), 4).tolist(),
        "variance": np.round(var.astype(np.float64), 4).tolist(),
        "logits": np.round(logits.astype(np.float64), 6).tolist()}) + "\n", encoding="utf-8")
    print(f"{TARGET.name}: spread of the logits {logits.std():.3f}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
