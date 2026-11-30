#!/bin/bash
# setup.sh - create the Python environment .venv for narrate.sh and the speech service (once)
#
# Call:   ./setup.sh (without arguments)
# Exit:   0 done, 1 error (message on stderr), 2 wrong call
#
# Needs: a Mac with Apple Silicon or Linux x86_64 with an NVIDIA card (driver 580 or newer,
# compute capability 7.5 or higher), Python 3.10 to 3.12 (or uv), ffmpeg; on Linux also PortAudio
# (libportaudio2). The .venv takes about 1.5 GB on the Mac. The speech models (about 3 GB) are
# downloaded by the first call of narrate.sh or speak.sh.

set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly DIR
readonly VENV="${DIR}/.venv"
readonly TORCH_CPU="https://download.pytorch.org/whl/cpu"
readonly DRIVER_MIN=580
readonly COMPUTE_MIN=75  # compute capability 7.5 times 10, lower limit of MLX via CUDA
readonly FREE_MIN=6000  # MiB on the card, measured 7.2 GB at the peak (audiobook, Stimmwerk, 2026-11-30)
readonly GLIBC_MIN=235  # glibc 2.35 times 100: the packages mlx and mlx-cuda-13 are manylinux_2_35

CREATED=0
# speak.sh and the hook script would take half a .venv for valid; hence remove it
error() {
    echo "ERROR: $*" >&2
    [[ "${CREATED}" == 1 ]] && rm -rf "${VENV}"
    exit 1
}

[[ $# -eq 0 ]] || { echo "Call: $0 (without arguments)" >&2; exit 2; }

# Linux: glibc, then card, driver and compute capability from nvidia-smi (first into a variable,
# then checked). Only Ubuntu 24.04 is tested; the package names apply to Debian and Ubuntu, in
# parentheses for Fedora
linux_check() {
    local output line driver capability free glibc
    glibc="$(getconf GNU_LIBC_VERSION 2>/dev/null)" \
        || error "No glibc found (say Alpine with musl); voicemill needs glibc 2.35 or newer."
    glibc="${glibc##* }"
    [[ "${glibc}" =~ ^[0-9]+\.[0-9]+ ]] || error "glibc version not readable: ${glibc}"
    local minor="${glibc#*.}"
    (( ${glibc%%.*} * 100 + ${minor%%.*} >= GLIBC_MIN )) \
        || error "glibc ${glibc} is too old, MLX needs 2.35 or newer (Ubuntu 22.04, Debian 12, Fedora 36 and later)."
    command -v nvidia-smi >/dev/null 2>&1 \
        || error "On Linux voicemill needs an NVIDIA graphics card with a driver (nvidia-smi missing); without one, remote mode via a Mac works (integrations/claude-code/README.md)."
    output="$(nvidia-smi --query-gpu=driver_version,compute_cap,memory.free \
        --format=csv,noheader,nounits 2>&1)" \
        || error "nvidia-smi reports no card: ${output}"
    line="${output%%$'\n'*}"
    IFS=', ' read -r driver capability free <<< "${line}"
    [[ "${driver%%.*}" =~ ^[0-9]+$ && "${capability}" =~ ^[0-9]+\.[0-9]+$ ]] \
        || error "nvidia-smi returned something unexpected: ${line}"
    (( ${driver%%.*} >= DRIVER_MIN )) \
        || error "NVIDIA driver ${driver} is too old, MLX via CUDA 13 needs ${DRIVER_MIN} or newer."
    (( ${capability%%.*} * 10 + ${capability#*.} >= COMPUTE_MIN )) \
        || error "The card has compute capability ${capability}, MLX via CUDA needs 7.5 or higher (RTX 20xx and later)."
    if [[ "${free}" =~ ^[0-9]+$ ]] && (( free < FREE_MIN )); then
        echo "Note: the card has only ${free} MiB free, voicemill needs up to about 7 GB." >&2
    fi
    if grep -qi microsoft /proc/version 2>/dev/null; then
        echo "Note: WSL detected. Computing works, playback under WSL is untested." >&2
    fi
    local libs
    libs="$(ldconfig -p 2>/dev/null)"
    [[ "${libs}" == *libportaudio.so.2* ]] \
        || error "PortAudio missing: sudo apt install libportaudio2 (Fedora: sudo dnf install portaudio)"
    command -v ffmpeg >/dev/null 2>&1 \
        || error "ffmpeg missing: sudo apt install ffmpeg (Fedora: sudo dnf install ffmpeg-free)"
    command -v pandoc >/dev/null 2>&1 || echo "Note: pandoc missing (sudo apt install pandoc, Fedora: sudo dnf install pandoc), only needed for .md, .docx, .odt, .epub" >&2
}

SYSTEM="$(uname -s)/$(uname -m)"
case "${SYSTEM}" in
    Darwin/arm64)
        PACKAGES="${DIR}/requirements.txt"
        INDEX=()
        PROBE='import mlx_audio, torch, librosa, soundfile, fitz'
        command -v ffmpeg >/dev/null 2>&1 || error "ffmpeg missing: brew install ffmpeg"
        command -v pandoc >/dev/null 2>&1 || echo "Note: pandoc missing (brew install pandoc), only needed for .md, .docx, .odt, .epub" >&2
        PY_NOTICE="brew install python@3.12 (or uv: brew install uv)"
        ;;
    Linux/x86_64)
        linux_check
        PACKAGES="${DIR}/requirements-linux.txt"
        INDEX=(--extra-index-url "${TORCH_CPU}")
        # Computes once for real on the card: import mlx_audio alone does not load mlx yet
        PROBE='import mlx.core as mx, mlx_audio, torch, librosa, soundfile, fitz, sounddevice; mx.eval(mx.ones(4).sum())'
        PY_NOTICE="sudo apt install python3.12 python3.12-venv (Fedora: sudo dnf install python3.12), or uv"
        ;;
    *)
        error "Not supported (${SYSTEM}): voicemill computes on a Mac with Apple Silicon or on Linux x86_64 with an NVIDIA card."
        ;;
esac

if command -v uv >/dev/null 2>&1; then
    echo "Creating ${VENV} with uv ..."
    uv venv -q --python 3.12 "${VENV}" || error "uv venv failed"
    CREATED=1
    # Otherwise uv takes every package only from the first index that has it; the CPU index of
    # PyTorch also has requests, numpy and others in older versions
    uv pip install -q --python "${VENV}/bin/python" ${INDEX[@]+"${INDEX[@]}"} \
        ${INDEX[@]+--index-strategy unsafe-best-match} -r "${PACKAGES}" || error "Installation failed"
else
    py=""
    for candidate in python3.12 python3.11 python3.10; do
        command -v "${candidate}" >/dev/null 2>&1 && { py="${candidate}"; break; }
    done
    [[ -n "${py}" ]] || error "Python 3.10 to 3.12 missing: ${PY_NOTICE}"
    echo "Creating ${VENV} with ${py} ..."
    "${py}" -m venv "${VENV}" || error "venv failed (on Linux the package ${py}-venv is often missing)"
    CREATED=1
    "${VENV}/bin/pip" install -q --upgrade pip \
        && "${VENV}/bin/pip" install -q ${INDEX[@]+"${INDEX[@]}"} -r "${PACKAGES}" \
        || error "Installation failed"
fi

"${VENV}/bin/python" -c "${PROBE}" || error "Packages cannot be imported or the card does not compute"
echo "Done. Test: echo 'This is a test.' > /tmp/test.txt && ${DIR}/narrate.sh /tmp/test.txt"
echo "The first call downloads the speech models (about 3 GB) and therefore takes a few minutes."
