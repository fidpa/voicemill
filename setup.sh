#!/bin/bash
# setup.sh - create the Python environment .venv for narrate.sh and the speech service (once)
#
# Call:   ./setup.sh (without arguments)
# Exit:   0 done, 1 error (message on stderr), 2 wrong call
#
# Needs: a Mac with Apple Silicon or Linux x86_64 with an NVIDIA card (driver 580 or newer,
# compute capability 7.5 or higher), Python 3.10 to 3.12 (or uv), ffmpeg; on Linux also PortAudio
# (libportaudio2). The .venv takes about 0.5 GB on the Mac (measured on Stimmwerk, 2026-11-30).
# The speech models (about 3 GB) are downloaded by the first call of narrate.sh or speak.sh.
#
# Windows 11 x64 (in Git Bash): a graphics card with Vulkan and 2.5 GB of free graphics memory,
# Python 3.12 (py launcher from python.org or uv), ffmpeg with ffplay, the Visual C++ runtime.
# There this call also fetches llama.cpp and the model files (about 3 GB) and at the end measures
# how fast the card speaks. Without a Vulkan card it ends with exit 1 and names the remote mode.

set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Windows Python does not understand /c/..., C:/... is understood by Git Bash as well
[[ "$(uname -s)" == MINGW* ]] && DIR="$(cygpath -m "${DIR}")"
readonly DIR
readonly VENV="${DIR}/.venv"
readonly VENV_OLD="${VENV}.old"  # the previous environment, while the new one is being created
readonly DRIVER_MIN=580
readonly COMPUTE_MIN=75  # compute capability 7.5 times 10, lower limit of MLX via CUDA
readonly FREE_MIN=6000  # MiB on the card, measured 7.2 GB at the peak (audiobook, Stimmwerk, 2026-11-30)
readonly GLIBC_MIN=235  # glibc 2.35 times 100: the packages mlx and mlx-cuda-13 are manylinux_2_35

CREATED=0
error() {
    echo "ERROR: $*" >&2
    exit 1
}

# At the end, also after Ctrl+C: speak.sh and the hook script would take half a .venv for valid,
# hence remove it. If there was one before, it applies again
clean_up() {
    [[ "${CREATED}" == 1 ]] || return 0
    rm -rf "${VENV}"
    if [[ -e "${VENV_OLD}" || -L "${VENV_OLD}" ]]; then
        mv "${VENV_OLD}" "${VENV}" && echo "The previous environment stays in force." >&2
    fi
}
trap clean_up EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Before creating: the previous .venv waits under VENV_OLD until the new one is checked. If one
# lies there already, an earlier run was ended hard, and the .venv next to it is only half done
make_room() {
    if [[ -e "${VENV_OLD}" || -L "${VENV_OLD}" ]]; then
        rm -rf "${VENV}" || error "${VENV} cannot be replaced"
    elif [[ -e "${VENV}" || -L "${VENV}" ]]; then
        mv "${VENV}" "${VENV_OLD}" \
            || error "${VENV} cannot be replaced, is a program still using it?"
    fi
    CREATED=1
}

# The new environment is checked and stays, even if something fails afterwards
take_over() {
    CREATED=0
    # Rename first: if the run ends in the middle of deleting, the next one would otherwise take
    # the rest for the good old environment
    if [[ -e "${VENV_OLD}" || -L "${VENV_OLD}" ]]; then
        rm -rf "${VENV}.gone"
        mv "${VENV_OLD}" "${VENV}.gone" && rm -rf "${VENV}.gone"
    fi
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

# Windows (Git Bash): ffmpeg with ffplay (the hook script plays with it) and the
# Visual C++ runtime that llama.cpp needs. The card is checked by qwen_gguf.py after the installation
windows_check() {
    command -v ffmpeg >/dev/null 2>&1 && command -v ffplay >/dev/null 2>&1 \
        || error "ffmpeg with ffplay missing: winget install Gyan.FFmpeg (then reopen Git Bash)"
    local system32="${SYSTEMROOT:-C:\\Windows}"
    system32="$(cygpath -u "${system32}")/System32"
    [[ -f "${system32}/msvcp140.dll" && -f "${system32}/vcruntime140_1.dll" ]] \
        || error "Visual C++ runtime missing: winget install Microsoft.VCRedist.2015+.x64"
    command -v pandoc >/dev/null 2>&1 || echo "Note: pandoc missing (winget install JohnMacFarlane.Pandoc), only needed for .md, .docx, .odt, .epub" >&2
}

VENV_PY="${VENV}/bin/python"
SYSTEM="$(uname -s)/$(uname -m)"
case "${SYSTEM}" in
    Darwin/arm64)
        PACKAGES="${DIR}/requirements.txt"
        PROBE='import mlx_audio, scipy.signal, soundfile, fitz'
        command -v ffmpeg >/dev/null 2>&1 || error "ffmpeg missing: brew install ffmpeg"
        command -v pandoc >/dev/null 2>&1 || echo "Note: pandoc missing (brew install pandoc), only needed for .md, .docx, .odt, .epub" >&2
        PY_NOTICE="brew install python@3.12 (or uv: brew install uv)"
        ;;
    Linux/x86_64)
        linux_check
        PACKAGES="${DIR}/requirements-linux.txt"
        # Computes once for real on the card: import mlx_audio alone does not load mlx yet
        PROBE='import mlx.core as mx, mlx_audio, scipy.signal, soundfile, fitz, sounddevice; mx.eval(mx.ones(4).sum())'
        PY_NOTICE="sudo apt install python3.12 python3.12-venv (Fedora: sudo dnf install python3.12), or uv"
        ;;
    MINGW64_NT*/x86_64)
        windows_check
        PACKAGES="${DIR}/requirements-windows.txt"
        PROBE='import onnxruntime, gguf, tokenizers, scipy.signal, soundfile, fitz'
        PY_NOTICE="winget install Python.Python.3.12 (or uv: winget install astral-sh.uv)"
        VENV_PY="${VENV}/Scripts/python.exe"
        # Non-ASCII characters between Git Bash and Python
        export PYTHONUTF8=1
        # A running service keeps DLLs and files of the .venv open
        if [[ -x "${VENV_PY}" ]]; then
            "${VENV_PY}" "${DIR}/tools/speech_service.py" --quit >/dev/null 2>&1 || true
        fi
        ;;
    *)
        error "Not supported (${SYSTEM}): voicemill computes on a Mac with Apple Silicon, on Linux x86_64 with an NVIDIA card or on Windows 11 with a Vulkan graphics card."
        ;;
esac
readonly VENV_PY

if command -v uv >/dev/null 2>&1; then
    echo "Creating ${VENV} with uv ..."
    make_room
    uv venv -q --python 3.12 "${VENV}" || error "uv venv failed"
    uv pip install -q --python "${VENV_PY}" -r "${PACKAGES}" || error "Installation failed"
else
    py=()
    if [[ "${SYSTEM}" == MINGW* ]]; then
        # On Windows python3 is often only the placeholder of the Microsoft Store (WindowsApps);
        # py is the launcher from python.org. Only 3.12: tested packages are missing for 3.10 and 3.11
        if command -v py >/dev/null 2>&1 && py -3.12 -c '' >/dev/null 2>&1; then
            py=(py -3.12)
        else
            for candidate in python3.12 python; do
                path="$(command -v "${candidate}" 2>/dev/null)" || continue
                [[ "${path}" == *WindowsApps* ]] && continue
                "${candidate}" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' \
                    >/dev/null 2>&1 && { py=("${candidate}"); break; }
            done
        fi
    else
        for candidate in python3.12 python3.11 python3.10; do
            command -v "${candidate}" >/dev/null 2>&1 && { py=("${candidate}"); break; }
        done
    fi
    [[ ${#py[@]} -gt 0 ]] || error "Python missing: ${PY_NOTICE}"
    echo "Creating ${VENV} with ${py[*]} ..."
    make_room
    "${py[@]}" -m venv "${VENV}" || error "venv failed (on Linux the package ${py[*]}-venv is often missing)"
    "${VENV_PY}" -m pip install -q --upgrade pip \
        && "${VENV_PY}" -m pip install -q -r "${PACKAGES}" \
        || error "Installation failed"
fi

"${VENV_PY}" -c "${PROBE}" || error "Packages cannot be imported or the card does not compute"

if [[ "${SYSTEM}" == MINGW* ]]; then
    "${VENV_PY}" "${DIR}/tools/qwen_gguf.py" llama || error "llama.cpp not set up"
    "${VENV_PY}" "${DIR}/tools/qwen_gguf.py" devices \
        || error "Without a Vulkan graphics card voicemill does not compute on Windows itself. The remote mode via a Mac or Linux computer keeps working (integrations/claude-code/README.md, section On Windows)."
    # From here the .venv stays even after an error: only the download is missing then
    take_over
    "${VENV_PY}" "${DIR}/tools/models.py" load \
        || error "Model files not downloaded. To catch up: ${VENV_PY} ${DIR}/tools/models.py load"
    "${VENV_PY}" "${DIR}/tools/qwen_gguf.py" probe || error "Probe failed, see above"
    echo "Done. Test: ${DIR}/speak.sh --file 'This is a test.'"
    exit 0
fi
take_over
echo "Done. Test: echo 'This is a test.' > /tmp/test.txt && ${DIR}/narrate.sh /tmp/test.txt"
echo "The first call downloads the speech models (about 3 GB) and therefore takes a few minutes."
