"""
qwen_gguf.py - Qwen3-TTS on Windows: talker and predictor via llama.cpp on the graphics card
(Vulkan), decoder via ONNX Runtime on the CPU in a process of its own.

Imported only on Windows, from qwen.load_tts_model(). The compute path is provided by the adopted
package qwen3_tts_gguf next to it (origin and differences in its __init__.py).

Model files: Hugging Face repo MODEL in revision MODEL_REVISION, converted from
Qwen/Qwen3-TTS-12Hz-1.7B-Base (revision fd4b254389122332181a7c3db7f27e918eec64e3) with the
export scripts of the package (commit PACKAGE_COMMIT, scripts 11 to 16, 21 to 24, 31 to 34), the
talker afterwards with llama-quantize from llama.cpp LLAMA_RELEASE to q8_0. Origin, commands and
SHA-256 per file are in the model card of the repo. The repo belongs to Stimmwerk; the model
files do not depend on the language, so voicemill loads the same ones.

llama.cpp: the package binds the DLLs via ctypes, the structures only apply to LLAMA_RELEASE.
setup.sh fetches LLAMA_ZIP, checks LLAMA_ZIP_SHA256 and puts LLAMA_FILES into .venv/llama/;
when loading, check_dlls() checks llama.dll against LLAMA_DLL_SHA256.

Measured on an Intel Arc A310 (4 GB, on Stimmwerk, 2026-12-01): 0.83 seconds of sound per
second of computing over 300 sentences, 1.97 GB of graphics memory, 4.3 GB of memory in the main
process and 1.5 GB in the decoder process.

Commands for setup.sh (exit 0 good, 1 error with a message on stderr, 2 wrong call):
    .venv/Scripts/python.exe tools/qwen_gguf.py llama     fetch, check and unpack the ZIP
    .venv/Scripts/python.exe tools/qwen_gguf.py devices   check the Vulkan card, without a model
    .venv/Scripts/python.exe tools/qwen_gguf.py probe     three sentences, measure the factor
"""

from __future__ import annotations

import ctypes
import fnmatch
import hashlib
import json
import logging
import os
import random
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
MODEL = "fidpa/stimmwerk-qwen3-tts-1.7b-base-gguf"
MODEL_REVISION = "f789e843c869e039bcc7a1af410fc401078db4c5"
PACKAGE_COMMIT = "74feb581bc8cefb835fc608107e857036d7580a1"
LLAMA_RELEASE = "b10621"
LLAMA_ZIP = f"llama-{LLAMA_RELEASE}-bin-win-vulkan-x64.zip"
LLAMA_URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_RELEASE}/{LLAMA_ZIP}"
LLAMA_ZIP_SHA256 = "2672d85bf87c8280d94dee01eb6a86280046878f70a07d786a93637fa9081163"
LLAMA_DLL_SHA256 = "9992c500c0224838b4e049fb85f06029d1b5826ebf865f60b87895280bbebc7b"
# From the ZIP into .venv/llama/: core, Vulkan, the CPU variants (ggml picks the right one when
# loading) and OpenMP, which the CPU variants need
LLAMA_FILES = ("ggml.dll", "ggml-base.dll", "ggml-vulkan.dll", "llama.dll", "libomp.dll",
               "ggml-cpu-*.dll", "LICENSE*")
DLL_DIR = SCRIPT_DIR.parent / ".venv" / "llama"

# All files of the model repo that the compute path reads; models.py loads and checks exactly
# these. If a table under embeddings/ is missing, the others shift silently in the package.
MODEL_FILES = (
    "qwen3_tts_talker.q8_0.gguf",
    "qwen3_tts_predictor.q8_0.gguf",
    "qwen3_tts_decoder.fp16.onnx",
    "qwen3_tts_codec_encoder.fp16.onnx",
    "qwen3_tts_speaker_encoder.fp16.onnx",
    "tokenizer.json",
    *(f"embeddings/codec_embedding_{i}.npy" for i in range(16)),
    "embeddings/proj_bias.npy",
    "embeddings/proj_weight.npy",
    "embeddings/text_embedding_projected.npy",
)

# Language of the model for clone(); without it the package takes Chinese
LANGUAGE = "english"
# Context of the talker in tokens. A chunk needs reference codes (12.5 per second), reference
# text, chunk text and up to max_tokens steps; GENERATE_RESERVE covers everything but the steps.
CONTEXT = 2048
GENERATE_RESERVE = 600
# Below this free graphics memory load_tts_model() aborts (measured 1.97 GB on the A310)
MIN_GPU_MEMORY = int(2.5 * 1024**3)
# Types from ggml-backend.h (enum ggml_backend_dev_type)
DEVICE_GPU, DEVICE_IGPU = 1, 2
ANCHOR_DIR = Path.home() / ".cache" / "voicemill" / "qwen-gguf-anchor"
# Result of the probe from setup.sh; check in the hook script reads the factor from here
PROBE_FILE = Path.home() / ".cache" / "voicemill" / "qwen-gguf-probe.json"
PROBE_SENTENCES = (
    "I am done, the tests pass, and the hook is registered now.",
    "Two things are still missing: the start of the service and a short look at the notes.",
    "The error was in the configuration, not in the code. Shall I prepare the commit?",
)
# Seconds of sound per second of computing: from FACTOR_FLUENT the conversation mode speaks
# without pauses between the sentences (tempo 1.2 and lead time included), from FACTOR_USABLE
# the card is good for audiobooks
FACTOR_FLUENT = 1.3
FACTOR_USABLE = 0.6
REMOTE_MODE = ("Without a suitable graphics card voicemill does not compute on Windows itself; "
               "the remote mode (SPEAK_REMOTE) lets a Mac or Linux computer speak.")

log = logging.getLogger("qwen")


class Capture(logging.Handler):
    """Collects the messages of llama.cpp for the device proof."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(record.getMessage()[:300])


@dataclass
class Model:
    engine: object
    stream: object
    device: str
    lock: threading.Lock = field(default_factory=threading.Lock)

    def release(self) -> None:
        self.engine.shutdown()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def check_dlls(dir: Path = DLL_DIR) -> None:
    """Raises if the DLLs are missing or do not come from LLAMA_RELEASE."""
    dll = dir / "llama.dll"
    if not dll.is_file():
        raise RuntimeError(f"llama.cpp missing in {dir}; run setup.sh again")
    if sha256_file(dll) != LLAMA_DLL_SHA256:
        raise RuntimeError(f"{dll} does not come from llama.cpp {LLAMA_RELEASE}; "
                           "run setup.sh again")


def devices(dir: Path = DLL_DIR) -> list[dict]:
    """Devices that ggml reports after loading the backends: name, description, type, memory."""
    from qwen3_tts_gguf.inference import llama

    check_dlls(dir)
    llama.init(dir)
    g, gb = llama.ggml, llama.ggml_base
    g.ggml_backend_dev_count.restype = ctypes.c_size_t
    g.ggml_backend_dev_get.argtypes = [ctypes.c_size_t]
    g.ggml_backend_dev_get.restype = ctypes.c_void_p
    for name in ("ggml_backend_dev_name", "ggml_backend_dev_description"):
        getattr(gb, name).argtypes = [ctypes.c_void_p]
        getattr(gb, name).restype = ctypes.c_char_p
    gb.ggml_backend_dev_type.argtypes = [ctypes.c_void_p]
    gb.ggml_backend_dev_type.restype = ctypes.c_int
    gb.ggml_backend_dev_memory.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
                                           ctypes.POINTER(ctypes.c_size_t)]
    gb.ggml_backend_dev_memory.restype = None
    entries = []
    for i in range(g.ggml_backend_dev_count()):
        dev = g.ggml_backend_dev_get(i)
        free, total = ctypes.c_size_t(), ctypes.c_size_t()
        gb.ggml_backend_dev_memory(dev, ctypes.byref(free), ctypes.byref(total))
        entries.append({
            "name": gb.ggml_backend_dev_name(dev).decode("utf-8", "replace"),
            "description": gb.ggml_backend_dev_description(dev).decode("utf-8", "replace"),
            "type": gb.ggml_backend_dev_type(dev),
            "free": free.value, "total": total.value,
        })
    return entries


def graphics_card(dir: Path = DLL_DIR) -> dict:
    """The Vulkan card with the most free memory; raises without a suitable card."""
    cards = [d for d in devices(dir)
             if d["type"] in (DEVICE_GPU, DEVICE_IGPU) and d["name"].lower().startswith("vulkan")]
    if not cards:
        raise RuntimeError(f"No graphics card with Vulkan found. {REMOTE_MODE}")
    card = max(cards, key=lambda d: d["free"])
    if card["free"] < MIN_GPU_MEMORY:
        raise RuntimeError(
            f"{card['description']}: {card['free'] / 1024**3:.1f} GB of graphics memory free, "
            f"{MIN_GPU_MEMORY / 1024**3:.1f} GB are needed. {REMOTE_MODE}")
    return card


def model_dir() -> Path:
    """Directory of the model files in the Hugging Face cache (loaded by models.py). With
    the same patterns as when loading: without them huggingface_hub 2.3.0 requires every file
    of the repo's file list, LICENSE and NOTICE too, which models.py does not fetch, and
    reports the snapshot as incomplete offline (measured on 2026-12-02 on win11)."""
    from huggingface_hub import snapshot_download

    return Path(snapshot_download(MODEL, revision=MODEL_REVISION,
                                  allow_patterns=list(MODEL_FILES), local_files_only=True))


def load_tts_model() -> Model:
    """Check the card, load the model and prove that all layers lie on the card."""
    card = graphics_card()
    from qwen3_tts_gguf import logger as package_log
    from qwen3_tts_gguf.inference import TTSEngine

    capture = Capture()
    package_log.addHandler(capture)
    try:
        engine = TTSEngine(model_dir=model_dir(), dll_dir=DLL_DIR, onnx_provider="CPU",
                           llm_use_gpu=True, subprocess_decoder=True)
    finally:
        package_log.removeHandler(capture)
    offloaded = [z for z in capture.lines if "offloaded" in z and "layers" in z]
    complete = len(offloaded) == 2 and all(_all_layers(z) for z in offloaded)
    vulkan = any("using device Vulkan" in z for z in capture.lines)
    if not (complete and vulkan):
        engine.shutdown()
        raise RuntimeError("llama.cpp does not compute fully on the graphics card "
                           f"({'; '.join(offloaded) or 'no message'}). {REMOTE_MODE}")
    stream = engine.create_stream(n_ctx=CONTEXT)
    log.info("Computing on %s", card["description"])
    return Model(engine=engine, stream=stream, device=card["description"])


def _all_layers(line: str) -> bool:
    """'load_tensors: offloaded 29/29 layers to GPU' -> True"""
    part = line.split("offloaded", 1)[1].split("layers", 1)[0].strip()
    count, _, of = part.partition("/")
    return count.isdigit() and count == of


def anchor_key(wav: Path, text: str) -> str:
    h = hashlib.sha256()
    for part in (MODEL_REVISION.encode(), PACKAGE_COMMIT.encode(), wav.read_bytes(),
                 text.encode()):
        h.update(hashlib.sha256(part).digest())
    return h.hexdigest()[:32]


def load_reference(model: Model, wav: Path, text: str):
    """Voice anchor of a reference; from the cache, otherwise computed (10 s on the A310) and
    stored.

    An unreadable cache is discarded and computed anew."""
    cache = ANCHOR_DIR / f"{anchor_key(wav, text)}.json"
    with model.lock:
        if cache.is_file():
            try:
                return model.stream.set_voice(cache)
            except (ValueError, RuntimeError, KeyError, OSError) as e:
                log.warning("Voice anchor in the cache unusable, computing anew: %s", e)
                cache.unlink(missing_ok=True)
        anchor = model.stream.set_voice(wav, text)
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_name(f"{cache.name}.{os.getpid()}.tmp")
        anchor.save_json(str(tmp), light=True)
        os.replace(tmp, cache)
        return anchor


def generate(model: Model, chunk: str, anchor, max_tokens: int, abort=None):
    """Produce one chunk. Returns (sound or None, number of steps); raises on errors.

    The anchor is set on every call, because the service holds several voices."""
    from qwen3_tts_gguf.inference import TTSConfig

    if max_tokens + GENERATE_RESERVE > CONTEXT:
        raise ValueError(f"Chunk too long for the context ({max_tokens} steps, {CONTEXT} tokens)")
    with model.lock:
        model.engine.decoder.check_alive()
        stream = model.stream
        stream.voice = anchor
        stream.abort = abort
        cfg = TTSConfig(max_steps=max_tokens, streaming=True,
                        seed=random.randrange(1, 2**31), sub_seed=random.randrange(1, 2**31))
        try:
            res = stream.clone(text=chunk, language=LANGUAGE, config=cfg)
        finally:
            stream.abort = None
    steps = len(res.codes) if res.codes is not None else 0
    if res.audio is None or len(res.audio) == 0:
        return None, steps
    return res.audio, steps


# --- Commands for setup.sh --------------------------------------------------------------------

def llama_setup(dir: Path = DLL_DIR) -> None:
    """Fetch LLAMA_ZIP, check it against LLAMA_ZIP_SHA256 and unpack LLAMA_FILES into dir.
    The directory is emptied first, so that no DLL of an earlier state stays behind."""
    with tempfile.TemporaryDirectory(prefix="voicemill-llama-") as tmp:
        zip_path = Path(tmp) / LLAMA_ZIP
        print(f"Downloading llama.cpp {LLAMA_RELEASE} ...", flush=True)
        with urllib.request.urlopen(LLAMA_URL, timeout=60) as response, open(zip_path, "wb") as f:
            shutil.copyfileobj(response, f, 1 << 20)
        digest = sha256_file(zip_path)
        if digest != LLAMA_ZIP_SHA256:
            raise RuntimeError(f"Checksum of {LLAMA_ZIP} wrong: {digest}")
        if dir.exists():
            shutil.rmtree(dir)
        dir.mkdir(parents=True)
        with zipfile.ZipFile(zip_path) as z:
            for entry in z.infolist():
                name = Path(entry.filename).name
                if entry.is_dir() or not any(fnmatch.fnmatch(name, m) for m in LLAMA_FILES):
                    continue
                with z.open(entry) as source, open(dir / name, "wb") as target:
                    shutil.copyfileobj(source, target)
    check_dlls(dir)


def probe(voice: str = "colleague") -> float:
    """Load the model, speak PROBE_SENTENCES, factor over sentences 2 and 3 (the first warms up)."""
    import qwen

    model = qwen.load_tts_model()
    try:
        anchor, ref_text = qwen.load_reference(model, voice)
        sound = compute = 0.0
        for i, sentence in enumerate(PROBE_SENTENCES):
            start = time.monotonic()
            audio = qwen.synthesize_chunk(model, sentence, anchor, ref_text)
            duration = time.monotonic() - start
            if audio is None:
                raise RuntimeError(f"Probe without sound: {sentence}")
            if i:
                sound += len(audio) / qwen.SAMPLE_RATE
                compute += duration
    finally:
        model.release()
    factor = sound / compute if compute else 0.0
    PROBE_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROBE_FILE.write_text(json.dumps({"factor": round(factor, 2), "device": model.device,
                                      "time": time.strftime("%Y-%m-%d %H:%M")},
                                     ensure_ascii=False) + "\n", encoding="utf-8")
    return factor


def rate(factor: float) -> str:
    if factor >= FACTOR_FLUENT:
        return "The conversation mode speaks fluently."
    if factor >= FACTOR_USABLE:
        return ("Audiobooks work well; in the conversation mode there are pauses between the "
                "sentences. For conversation the remote mode via a Mac or Linux computer is "
                "more fluent.")
    return ("The card is too slow: a sentence takes more than twice as long as it sounds. "
            "Not recommended; the remote mode (SPEAK_REMOTE) is the better way.")


def main() -> int:
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(message)s")
    if len(sys.argv) != 2 or sys.argv[1] not in ("llama", "devices", "probe"):
        print("Call: qwen_gguf.py llama | devices | probe", file=sys.stderr)
        return 2
    command = sys.argv[1]
    try:
        if command == "llama":
            llama_setup()
            print(f"llama.cpp {LLAMA_RELEASE} is in {DLL_DIR}")
        elif command == "devices":
            card = graphics_card()
            print(f"Graphics card: {card['description']}, "
                  f"{card['free'] / 1024**3:.1f} GB of graphics memory free")
        else:
            factor = probe()
            print(f"Measured: {factor:.2f} seconds of sound per second of computing. "
                  f"{rate(factor)}")
    # Every error should arrive at setup.sh as one sentence, not as a traceback
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
