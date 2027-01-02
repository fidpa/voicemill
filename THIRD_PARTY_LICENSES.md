# Third-party components and their licenses

voicemill itself is under the GNU Affero General Public License 3.0 or later
(see [LICENSE](LICENSE)). It is a derived work of [Stimmwerk](https://github.com/fidpa/stimmwerk),
which is under the same license. This file names what comes from others and whether it lies in
the repo or is fetched only during setup.

## Included in the repo

### The voices `narrator`, `lecturer`, `devotional`, `marketing`, `colleague`, `coworker` and `coworker-young`

`voices/narrator.wav`, `voices/lecturer.wav`, `voices/devotional.wav`, `voices/marketing.wav`, `voices/colleague.wav`, `voices/coworker.wav` and `voices/coworker-young.wav` are synthetic, made on 2026-11-28 (`colleague` and `coworker` on 2026-11-30, `coworker-young` on 2026-12-23) with the model
[`mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit`](https://huggingface.co/mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit)
(Qwen3-TTS, Apache 2.0) from a text description. They imitate no real person.
The descriptions are in the README under "Your own voice". `voices/coworker-young/serious.wav` was
cloned from `voices/coworker-young.wav` on 2027-01-02 with
`mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit` (Qwen3-TTS, Apache 2.0). The German voices of
Stimmwerk are not part of voicemill.

### Network and features of the breath detection

`tools/breath.py` rebuilds the network and the feature computation of breath-removal,
in order to load the weights of Respiro-en.

```
breath-removal, https://github.com/lukaszliniewicz/breath-removal

MIT License

Copyright (c) 2024 Lukasz Liniewicz

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

`breath.py` computes the features in numpy the way librosa computes them: mel filters after
Slaney, spectrum and level in dB. The computations follow librosa 1.0.0:

```
librosa, https://github.com/librosa/librosa

ISC License

Copyright (c) 2013--2026, librosa development team.

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
```

`breath.py` rebuilds the Conformer after the structure of `torchaudio.models.Conformer`
(torchaudio, BSD-2-Clause), without taking over its code. `tests/breath_reference.py` makes the
reference values of the tests with PyTorch, torchaudio and librosa, which are installed by hand
for that; `requirements.txt` does not contain them.

### Compute path for Windows (`tools/qwen3_tts_gguf/`)

The directory is taken over from [Qwen3-TTS-GGUF](https://github.com/HaujetZhao/Qwen3-TTS-GGUF)
(commit `74feb581`, only `qwen3_tts_gguf/inference/` without the parts for playback, recording,
batch operation and PyTorch) and adapted, first by Stimmwerk; which differences there are is in
the docstring of `tools/qwen3_tts_gguf/__init__.py`. The license lies next to it as `LICENSE`:

```
Qwen3-TTS-GGUF, https://github.com/HaujetZhao/Qwen3-TTS-GGUF

MIT License

Copyright (c) 2026 HaujetZhao

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

`inference/utils/mel.py` in it computes mel filters and spectrum like librosa by its own
account; whether code was taken over is not checked. The license of librosa (ISC) is above with
the breath detection.

## Fetched during setup or on the first run

These components are not in the repo and are not distributed with it. The terms of the
respective source apply.

### Models (from Hugging Face, to `~/.cache/huggingface/`)

| Model | Purpose | License |
|--------|-------|--------|
| [`mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit`](https://huggingface.co/mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit) | speech with voice cloning | Apache 2.0 |
| [`DongYANG/Respiro-en`](https://huggingface.co/DongYANG/Respiro-en) | detect breaths | MIT |
| [`fidpa/stimmwerk-qwen3-tts-1.7b-base-gguf`](https://huggingface.co/fidpa/stimmwerk-qwen3-tts-1.7b-base-gguf) (only on Windows; the repo of Stimmwerk, the model files do not depend on the language) | speech with voice cloning via llama.cpp; converted from `Qwen/Qwen3-TTS-12Hz-1.7B-Base` (GGUF and ONNX), origin and checksums in the model card | Apache 2.0 (Copyright 2026 Alibaba Cloud) |

### Python packages (from `requirements.txt`, via pip or uv)

| Package | Purpose | License |
|-------|-------|--------|
| [mlx-audio](https://github.com/Blaizzy/mlx-audio) | Qwen3-TTS on MLX | MIT |
| [MLX](https://github.com/ml-explore/mlx) | computing on the Mac's GPU | MIT |
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) | text from PDFs | AGPL-3.0 or commercial |
| [SciPy](https://github.com/scipy/scipy) | breath detection (resampling, filters) | BSD-3-Clause, with parts under other free licenses |
| [transformers](https://github.com/huggingface/transformers), huggingface-hub | load models | Apache 2.0 |
| [NumPy](https://github.com/numpy/numpy) | audio data | BSD-3-Clause, with parts under other free licenses |
| [soundfile](https://github.com/bastibe/python-soundfile) | read and write WAV | BSD-3-Clause |
| [sounddevice](https://github.com/spatialaudio/python-sounddevice) | playback of the speech service, brings PortAudio along | MIT; PortAudio also MIT |

PyMuPDF is the reason for the AGPL of this repo. The license details come from the package
data of the tested versions (checked for Stimmwerk on 2026-10-24, sounddevice on 2026-11-26,
SciPy on 2026-11-30; voicemill pins the same versions).

### Additionally on Linux (from `requirements-linux.txt`)

| Package | Purpose | License |
|-------|-------|--------|
| [mlx-cuda-13](https://pypi.org/project/mlx-cuda-13/) | MLX via CUDA on an NVIDIA card | MIT |
| nvidia-cublas, -cuda-runtime, -cuda-nvrtc, -cudnn-cu13, -cufft, -cusolver, -cusparse, -nccl-cu13, -nvjitlink | CUDA libraries that mlx-cuda-13 loads | proprietary (NVIDIA, `LicenseRef-NVIDIA-Proprietary`) |

pip or uv installs the NVIDIA libraries from PyPI during setup;
this repo neither contains nor distributes them. Details from the package data of the tested
versions (checked for Stimmwerk on 2026-11-30; voicemill pins the same versions). On Linux
ffmpeg, pandoc, tesseract and PortAudio (`libportaudio2`, MIT) come from the package manager of
the system.

### Additionally on Windows (from `requirements-windows.txt` and from GitHub)

| Component | Purpose | License |
|-------------|-------|--------|
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | decoder and encoders on the CPU | MIT |
| [gguf](https://pypi.org/project/gguf/) | read GGUF files | MIT |
| [tokenizers](https://github.com/huggingface/tokenizers) | text to tokens | Apache 2.0 |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) b10621 (`llama-b10621-bin-win-vulkan-x64.zip`, only the DLLs, to `.venv/llama/`) | talker and predictor on the graphics card via Vulkan | MIT |
| LLVM OpenMP (`libomp.dll`, in the same ZIP) | computing on several CPU cores | Apache 2.0 with LLVM exception |

`setup.sh` fetches the ZIP from the release page of llama.cpp and checks its SHA-256. The other
packages of `requirements.txt` apply on Windows as above, without mlx, mlx-audio, transformers
and sounddevice. Programs come there via winget: ffmpeg with ffplay (build by Gyan, GPL) and the
Visual C++ runtime by Microsoft.

### Programs (via Homebrew)

`ffmpeg` (LGPL or GPL, depending on the build), `pandoc` (GPL-2.0 or later), optionally
`tesseract` (Apache 2.0). voicemill calls them as separate programs.

## Included in the Mac app

The DMG of the Mac app (`app/`) passes on what above is only fetched: its own Python and the
packages from `app/packages.lock`, without PyMuPDF.
`app/build.sh` puts the license files of the packages into
`voicemill.app/Contents/Resources/Licenses/`. kernels, sentencepiece and tokenizers bring none of
their own; the text of the Apache License 2.0 they are under lies there with transformers. The app,
too, loads the models only on the first start. The source code of the app is the tag of the
respective release, including `app/build.sh`, `app/sign.sh` and `app/packages.lock`.

| Component | License |
|-------------|--------|
| Python 3.12 ([python-build-standalone](https://github.com/astral-sh/python-build-standalone)), with the libraries of the build (among others OpenSSL, SQLite, libffi, zlib, xz, bzip2, mpdecimal) | PSF-2.0; the libraries under their own free licenses, listed in the Python folder of the bundle |
| MLX, mlx-metal, mlx-audio, miniaudio, sounddevice with PortAudio, cffi, pydantic, pydantic-core, PyYAML, rich, typer, anyio, h11, filelock, truststore, markdown-it-py, mdurl, annotated-types, annotated-doc, typing-inspection, urllib3, charset-normalizer, tomlkit | MIT (cffi MIT-0) |
| transformers, tokenizers, safetensors, huggingface-hub, hf-xet, kernels, sentencepiece, packaging, requests | Apache 2.0 (packaging alternatively BSD-2-Clause) |
| NumPy, SciPy, soundfile, click, fsspec, idna, pycparser, httpx2, httpcore2, Pygments, Jinja2, MarkupSafe | BSD (NumPy with parts under 0BSD, MIT, Zlib and CC0) |
| certifi | MPL-2.0 |
| regex | Apache 2.0 and CNRI-Python |
| tqdm | MPL-2.0 and MIT |
| typing_extensions | PSF-2.0 |
| shellingham | ISC |
| libsndfile 1.2.2 with LAME and mpg123 (in soundfile, for WAV and MP3) | LGPL-2.1 or later |
| libgfortran and libgcc_s (in SciPy) | GPL-3.0 with GCC Runtime Library Exception |
| libquadmath (in SciPy) | LGPL-2.1 or later |

**LGPL libraries:** they lie as separate, dynamically loaded files in the bundle
(`site-packages/_soundfile_data/libsndfile_arm64.dylib`, `site-packages/scipy/.dylibs/libquadmath.0.dylib`) and can
be swapped for your own version; afterwards the bundle must be signed again, otherwise macOS
does not start it. Source code: [libsndfile 1.2.2](https://github.com/libsndfile/libsndfile/releases/tag/1.2.2),
built with LAME and mpg123 via [libsndfile-binaries](https://github.com/bastibe/libsndfile-binaries);
libquadmath belongs to [GCC](https://gcc.gnu.org/). On request via the issues of this repo we
name the exact source versions.

The package list comes from the bundle of Stimmwerk itself (`importlib.metadata`, 2026-12-17). The
`packages.lock` of voicemill differs in the versions of transformers and huggingface-hub and adds
`kernels` and `tomlkit`, which are included above.
