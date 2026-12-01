"""
test_breath.py - breath detection without PyTorch: loading weights, features, network, low-pass, attenuation

Features and network are checked against values from the original rebuild with torch and librosa
(tests/expected/breath_reference.json, made by tests/breath_reference.py). No test needs the real
weights of Respiro-en; the test builds the checkpoints itself, in the format of torch (zip with
data.pkl), from raw pickle opcodes.

Usage:
    .venv/bin/python -m unittest tests.test_breath -v
"""

import importlib.util
import json
import pickle
import shutil
import struct
import sys
import tempfile
import unittest
import unittest.mock
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

DEPENDENCIES = all(importlib.util.find_spec(m) for m in ("numpy", "scipy", "soundfile"))
REFERENCE = REPO / "tests" / "expected" / "breath_reference.json"

# Pickle opcodes (protocol 2), as torch.save writes them for a state dict
PROTO, STOP, MARK, TUPLE, REDUCE = b"\x80\x02", b".", b"(", b"t", b"R"
EMPTY_TUPLE, EMPTY_DICT, SETITEMS, BINPERSID, NEWFALSE = b")", b"}", b"u", b"Q", b"\x89"


def _text(s: str) -> bytes:
    raw = s.encode("utf-8")
    return b"X" + struct.pack("<I", len(raw)) + raw


def _int(n: int) -> bytes:
    return b"J" + struct.pack("<i", n)


def _global(module: str, name: str) -> bytes:
    return b"c" + f"{module}\n{name}\n".encode()


def _ordered_dict() -> bytes:
    return _global("collections", "OrderedDict") + EMPTY_TUPLE + REDUCE


def _tensor(key: str, storage_type: str, numel: int, offset: int, size: tuple,
            stride: tuple) -> bytes:
    pid = MARK + _text("storage") + _global("torch", storage_type) + _text(key) \
        + _text("cuda:0") + _int(numel) + TUPLE
    return (_global("torch._utils", "_rebuild_tensor_v2") + MARK + pid + BINPERSID
            + _int(offset) + MARK + b"".join(_int(n) for n in size) + TUPLE
            + MARK + b"".join(_int(n) for n in stride) + TUPLE
            + NEWFALSE + _ordered_dict() + TUPLE + REDUCE)


def _checkpoint(path: Path, entries: list[tuple[str, bytes]], storage: dict[str, bytes],
                whole: bytes | None = None) -> Path:
    """Zip as torch.save: data.pkl with {"model": OrderedDict}, storage under data/."""
    if whole is None:
        model = _ordered_dict() + MARK + b"".join(_text(k) + v for k, v in entries) + SETITEMS
        whole = PROTO + EMPTY_DICT + MARK + _text("model") + model + SETITEMS + STOP
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("archive/data.pkl", whole)
        z.writestr("archive/byteorder", "little")
        for key, raw in storage.items():
            z.writestr(f"archive/data/{key}", raw)
    return path


@unittest.skipUnless(DEPENDENCIES, "numpy, scipy and soundfile missing")
class Weights(unittest.TestCase):
    """The restricted unpickler reads tensors and rejects everything else."""

    def setUp(self):
        import breath
        import numpy as np
        self.np, self.breath = np, breath
        self.tmp = Path(tempfile.mkdtemp(prefix="breath"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _small(self, tensor: bytes, raw: bytes) -> Path:
        return _checkpoint(self.tmp / "small.pt", [("fc.bias", tensor)], {"0": raw})

    def _load(self, path: Path):
        return self.breath.load_checkpoint(path, sha256=None)

    def test_loads_the_checkpoint_with_shared_storage(self):
        import breath_reference
        np = self.np
        weights = breath_reference.weights(self.breath.expected_shapes())
        entries, storage = [], {}
        # As in the real checkpoint: the eight tensors of the LSTM in one storage with an
        # offset, num_batches_tracked as a zero-dimensional LongStorage
        lstm = sorted(k for k in weights if k.startswith("lstm."))
        storage["lstm"] = b"".join(weights[k].tobytes() for k in lstm)
        total, offset = sum(weights[k].size for k in lstm), 0
        for k in lstm:
            shape = weights[k].shape
            stride = tuple(int(np.prod(shape[i + 1:])) for i in range(len(shape)))
            entries.append((k, _tensor("lstm", "FloatStorage", total, offset, shape, stride)))
            offset += weights[k].size
        for nr, (k, w) in enumerate(sorted(x for x in weights.items() if x[0] not in lstm)):
            stride = tuple(int(np.prod(w.shape[i + 1:])) for i in range(w.ndim))
            entries.append((k, _tensor(str(nr), "FloatStorage", w.size, 0, w.shape, stride)))
            storage[str(nr)] = w.tobytes()
            if k.endswith("sequential.3.running_var"):
                counter = k.replace("running_var", "num_batches_tracked")
                entries.append((counter, _tensor(f"n{nr}", "LongStorage", 1, 0, (), ())))
                storage[f"n{nr}"] = struct.pack("<q", 1000)
        loaded = self._load(_checkpoint(self.tmp / "full.pt", entries, storage))
        self.assertEqual(set(loaded), set(weights))
        for k, w in weights.items():
            np.testing.assert_array_equal(loaded[k], w, err_msg=k)

    def test_rejects_a_foreign_global(self):
        evil = PROTO + _global("os", "system") + MARK + _text("echo") + TUPLE + REDUCE + STOP
        with self.assertRaisesRegex(pickle.UnpicklingError, "os.system"):
            self._load(_checkpoint(self.tmp / "evil.pt", [], {}, whole=evil))

    def test_rejects_a_foreign_storage_type(self):
        tensor = _tensor("0", "DoubleStorage", 128, 0, (128,), (1,))
        with self.assertRaises(pickle.UnpicklingError):
            self._load(self._small(tensor, b"\x00" * 1024))

    def test_rejects_too_short_storage(self):
        tensor = _tensor("0", "FloatStorage", 128, 0, (128,), (1,))
        with self.assertRaisesRegex(pickle.UnpicklingError, "length"):
            self._load(self._small(tensor, b"\x00" * 100))

    def test_rejects_non_contiguous_tensors(self):
        tensor = _tensor("0", "FloatStorage", 6, 0, (2, 3), (1, 2))
        with self.assertRaisesRegex(pickle.UnpicklingError, "contiguous"):
            self._load(self._small(tensor, b"\x00" * 24))

    def test_rejects_tensors_beyond_the_storage(self):
        tensor = _tensor("0", "FloatStorage", 6, 4, (4,), (1,))
        with self.assertRaisesRegex(pickle.UnpicklingError, "beyond"):
            self._load(self._small(tensor, b"\x00" * 24))

    def test_rejects_missing_keys(self):
        tensor = _tensor("0", "FloatStorage", 128, 0, (128,), (1,))
        with self.assertRaisesRegex(ValueError, "keys"):
            self._load(self._small(tensor, b"\x00" * 512))

    def test_rejects_a_foreign_checksum(self):
        tensor = _tensor("0", "FloatStorage", 128, 0, (128,), (1,))
        with self.assertRaises(self.breath.ChecksumError):
            self.breath.load_checkpoint(self._small(tensor, b"\x00" * 512))

    def test_falls_back_to_the_checked_revision_for_a_foreign_file(self):
        calls = []

        def download(repo, file, revision=None):
            calls.append(revision)
            return str(self.tmp / ("old.pt" if revision else "new.pt"))

        def load(path, sha256=self.breath.MODEL_SHA256):
            if path.endswith("new.pt"):
                raise self.breath.ChecksumError(path)
            return {"loaded": path}

        hub = unittest.mock.MagicMock(hf_hub_download=download)
        with unittest.mock.patch.dict(sys.modules, {"huggingface_hub": hub}), \
                unittest.mock.patch.object(self.breath, "load_checkpoint", load), \
                unittest.mock.patch.object(self.breath, "_weights", None), \
                self.assertLogs("breath", "WARNING"):
            self.breath.load()
            self.assertEqual(self.breath._weights, {"loaded": str(self.tmp / "old.pt")})
        self.assertEqual(calls, [None, self.breath.MODEL_REVISION])
        self.assertEqual(len(self.breath.MODEL_REVISION), 40)  # full hash, else the Hub asks


@unittest.skipUnless(DEPENDENCIES, "numpy, scipy and soundfile missing")
class AsTorch(unittest.TestCase):
    """Features and network against the original rebuild with librosa and torch."""

    @classmethod
    def setUpClass(cls):
        cls.ref = json.loads(REFERENCE.read_text(encoding="utf-8"))

    def test_features_as_librosa(self):
        import breath
        import breath_reference
        import numpy as np
        y = breath_reference.sample()
        f = breath.features(y)
        np.testing.assert_allclose(f[0], np.array(self.ref["mel"]), atol=0.01, rtol=0)
        np.testing.assert_allclose(f[1, 0], np.array(self.ref["variance"]), atol=0.01, rtol=0)
        # ZCR as the loop of breath-removal
        p = np.pad(y, (200, 200))
        loop = [np.sum(np.abs(np.sign(p[i * 160 + 1:i * 160 + 400])
                              - np.sign(p[i * 160:i * 160 + 399]))) * 0.5 / 400
                for i in range(f.shape[2])]
        np.testing.assert_allclose(f[2, 0], loop, rtol=1e-6)

    def test_net_as_torch(self):
        import breath
        import breath_reference
        import numpy as np
        expected = np.array(self.ref["logits"])
        # A flat reference would check too little (breath_reference.MIN_SPREAD)
        self.assertGreater(expected.std(), breath_reference.MIN_SPREAD)
        logits = breath.logits(breath_reference.net_input(),
                               breath_reference.weights(breath.expected_shapes()))
        self.assertTrue(np.isfinite(logits).all())
        np.testing.assert_allclose(logits, expected, atol=1e-3, rtol=0, equal_nan=False)


@unittest.skipUnless(DEPENDENCIES, "numpy, scipy and soundfile missing")
class Detection(unittest.TestCase):
    """Low-pass before the resampling, short inputs, attenuation with ramps."""

    def setUp(self):
        import breath
        import numpy as np
        self.np, self.breath = np, breath

    def test_lowpass_as_soxr_hq(self):
        from scipy.signal import freqz
        h = self.breath._lowpass(2, 3)  # 24 to 16 kHz, computed at 48 kHz
        _, reply = freqz(h, worN=[7000, 7300, 8000, 8500], fs=48000)
        db = 20 * self.np.log10(self.np.abs(reply))
        self.assertLess(abs(db[0]), 0.01)  # pass band up to 91.3 % of 8 kHz
        self.assertLess(abs(db[1]), 0.01)
        self.assertLess(db[2], -120)  # stopped from 8 kHz on
        self.assertLess(db[3], -120)

    def test_resampling_keeps_the_length(self):
        y = self.np.zeros(24000, self.np.float32)
        self.assertEqual(len(self.breath._resample16(y, 24000)), 16000)
        self.assertEqual(len(self.breath._resample16(self.np.zeros(44100), 44100)), 16000)

    def test_short_input_without_hits_and_without_weights(self):
        # Below 480 samples at 16 kHz the first convolution step does not fit
        def must_not_load():
            raise AssertionError("load() must not run here")

        with unittest.mock.patch.object(self.breath, "load", must_not_load):
            self.assertEqual(self.breath.detect(self.np.zeros(479, self.np.float32), 16000), [])
            self.assertEqual(self.breath.detect(self.np.zeros(700, self.np.float32), 24000), [])

    def test_attenuation_with_ramps(self):
        sr = 16000
        y = self.np.ones(2 * sr, self.np.float32)
        hits = [(0.5, 1.0), (1.5, 1.52)]  # the second is shorter than two ramps
        with unittest.mock.patch.object(self.breath, "detect", return_value=hits):
            out, n = self.breath.attenuate(y, sr, db=18.0)
        self.assertEqual((n, len(out)), (2, len(y)))
        self.assertAlmostEqual(float(out[int(0.75 * sr)]), 10 ** (-18 / 20), places=6)
        self.assertEqual(float(out[int(0.25 * sr)]), 1.0)
        self.assertEqual(float(out[int(1.51 * sr)]), 1.0)
        ramp = out[int(0.5 * sr):int(0.53 * sr)]
        self.assertTrue((self.np.diff(ramp) <= 0).all())  # falls softly, without a jump


if __name__ == "__main__":
    unittest.main()
