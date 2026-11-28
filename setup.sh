#!/bin/bash
# setup.sh - create the Python environment .venv for narrate.sh (once, about 1.5 GB)
#
# Needs: Mac with Apple Silicon, Python 3.10 to 3.12 (or uv), ffmpeg.
# The speech models (about 2 GB) are downloaded by the first call of narrate.sh.

set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly DIR
readonly VENV="${DIR}/.venv"

error() { echo "ERROR: $*" >&2; exit 1; }

[[ "$(uname -s)" == "Darwin" && "$(uname -m)" == "arm64" ]] \
    || error "Only on a Mac with Apple Silicon (M1 or newer): Qwen runs on the GPU via MLX."
command -v ffmpeg >/dev/null 2>&1 || error "ffmpeg missing: brew install ffmpeg"
command -v pandoc >/dev/null 2>&1 || echo "Note: pandoc missing (brew install pandoc), only needed for .md, .docx, .odt, .epub" >&2

if command -v uv >/dev/null 2>&1; then
    echo "Creating ${VENV} with uv ..."
    uv venv -q --python 3.12 "${VENV}" || error "uv venv failed"
    uv pip install -q --python "${VENV}/bin/python" -r "${DIR}/requirements.txt" || error "Installation failed"
else
    py=""
    for candidate in python3.12 python3.11 python3.10; do
        command -v "${candidate}" >/dev/null 2>&1 && { py="${candidate}"; break; }
    done
    [[ -n "${py}" ]] || error "Python 3.10 to 3.12 missing: brew install python@3.12 (or uv: brew install uv)"
    echo "Creating ${VENV} with ${py} ..."
    "${py}" -m venv "${VENV}" || error "venv failed"
    "${VENV}/bin/pip" install -q --upgrade pip && "${VENV}/bin/pip" install -q -r "${DIR}/requirements.txt" \
        || error "Installation failed"
fi

"${VENV}/bin/python" -c 'import mlx_audio, torch, librosa, soundfile, fitz' || error "Packages cannot be imported"
echo "Done. Test: echo 'This is a test.' > /tmp/test.txt && ${DIR}/narrate.sh /tmp/test.txt"
echo "The first call downloads the speech models (about 2 GB) and therefore takes a few minutes."
