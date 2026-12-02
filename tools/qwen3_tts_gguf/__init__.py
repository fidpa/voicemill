"""Qwen3-TTS via llama.cpp and ONNX Runtime, adopted for voicemill on Windows.

Origin: https://github.com/HaujetZhao/Qwen3-TTS-GGUF, commit
74feb581bc8cefb835fc608107e857036d7580a1 (2026-09-19), MIT license (file LICENSE next to it).
Adopted is only `qwen3_tts_gguf/inference/` without `capturer.py`, `batch.py`,
`workers/speaker.py` and `workers/recorder.py`. The package is imported only on Windows,
through `tools/qwen_gguf.py`. Adapted by Stimmwerk, ported from there with the comments and
messages in English.

Differences from the original:
- No file logger and no directory `log/`; whoever needs messages attaches a handler to the
  logger `qwen3_tts_gguf` (as `qwen_gguf.py` does for the device proof).
- `workers/__init__.py` and `proxy.py` without a playback and recording process; voicemill plays
  by itself.
- `llama.py` loads the DLLs only on a call of `init(dll_dir)`, not on import, and looks for the
  ggml backends in this directory instead of via `os.chdir`. The decoder process does not load
  llama.cpp.
- `engine.py` takes the file names as parameters and raises on every error while loading.
- `workers/decoder.py` and `proxy.py` report errors of the decoder process as an exception
  instead of returning cut-off or empty sound; the decoder process ends with its parent process.
- `stream.py`: `clone` and `set_voice` raise instead of returning `None`; an abort event is
  checked at every step.
- No output via `print`.

The code does not follow the rules of voicemill (narrow exceptions, ruff); it stays close to the
original, so that a comparison with new versions is easy.
"""

import logging

logger = logging.getLogger("qwen3_tts_gguf")
logger.setLevel(logging.DEBUG)
logger.propagate = False
if not logger.handlers:
    logger.addHandler(logging.NullHandler())

__all__ = ['logger', 'inference']
