#!/bin/bash
# narrate.sh - text to audiobook (MP3) with Qwen3-TTS, locally (Mac with Apple Silicon, Linux with NVIDIA,
# Windows 11 with a Vulkan graphics card in Git Bash)
#
# Usage:
#   ./narrate.sh text.txt                  # -> text.mp3 next to it
#   ./narrate.sh script.pdf                # PDF: first the read-aloud text script_readaloud.txt, then MP3
#   ./narrate.sh -v lecturer text.txt      # another voice from voices/ or the private folder
#   ./narrate.sh -t 1.0 text.txt           # without speed-up
#   ./narrate.sh chapter*.txt              # several files, one MP3 each
#   ./narrate.sh -z text.json text.txt     # plus start and end of every chunk in seconds
#
# Once beforehand: ./setup.sh

set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY_REL=".venv/bin/python"
if [[ "$(uname -s)" == MINGW* ]]; then
    # Windows Python does not understand /c/..., C:/... is understood by Git Bash as well. Other
    # paths (inputs, temp directory) are rewritten by Git Bash itself on the call
    DIR="$(cygpath -m "${DIR}")"
    PY_REL=".venv/Scripts/python.exe"
    export PYTHONUTF8=1
fi
readonly DIR
readonly PY="${DIR}/${PY_REL}"
readonly DEFAULT_VOICE="narrator"
# Private voices outside the repo, like OWN_VOICES in tools/qwen.py
OWN_VOICES="${VOICEMILL_VOICES:-${XDG_CONFIG_HOME:-${HOME}/.config}/voicemill/voices}"
readonly OWN_VOICES
# Qwen speaks about 125 words per minute; 1.20 gives about 150 (pitch stays the same)
readonly DEFAULT_TEMPO="1.20"

TMP_DIR=""
PART=""  # MP3 in the making, next to its target
# The models are public; without this Hugging Face asks for a token on every run
export HF_HUB_VERBOSITY=error

info()  { echo "$(date '+%H:%M:%S') $*" >&2; }
error() { echo "$(date '+%H:%M:%S') ERROR: $*" >&2; }

cleanup() {
    [[ -n "${TMP_DIR}" && -d "${TMP_DIR}" ]] && rm -rf "${TMP_DIR}"
    [[ -n "${PART}" ]] && rm -f "${PART}"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

usage() {
    cat <<'EOF'
narrate.sh - text to audiobook (MP3) with Qwen3-TTS

Usage:
  ./narrate.sh [-v VOICE] [-t TEMPO] [-o OUTPUT.mp3] [-z TIMINGS.json] [--keep-breath]
               [--check-voice SCORE] [--check-command PROGRAM] FILE [FILE ...]

Options:
  -v, --voice NAME    voice from voices/ or the private folder (default: narrator;
                      -l lists all)
  -t, --tempo FACTOR  speaking tempo, 0.5 to 2.0 (default: 1.20, about 150 words per minute)
  -o, --output FILE   output path (only with exactly one input file)
  -z, --timings FILE  start and end of every spoken chunk as JSON, in seconds
                      of the MP3 (only with exactly one input file)
      --keep-breath   do not attenuate breathing
      --check-voice SCORE
                      regenerate chunks whose voice is less similar to the reference
                      (0 to 1, about 0.95; not on Windows)
      --check-command PROGRAM
                      program of your own, called per chunk with WAV and text file:
                      exit 0 all right, 1 make anew, else not checked
  -l, --list          list the available voices
  -h, --help          this help

Input: .txt directly | .md .docx .odt .epub via pandoc | .pdf via tools/readaloud.py

Private folder: $VOICEMILL_VOICES, else ~/.config/voicemill/voices (NAME.wav and NAME.txt).
With the same name, voices/ applies.
EOF
}

voice_list() {
    local f
    # Without a match the pattern would stay and give the name "*"
    for f in "${DIR}"/voices/*.wav "${OWN_VOICES}"/*.wav; do
        [ -e "${f}" ] || continue
        basename "${f}" .wav
    done | sort -u
}

# Input -> path without extension, the same for all inputs that would give the same MP3
target_ident() {
    local dir path small
    dir="$(cd "$(dirname "$1")" 2>/dev/null && pwd -P)"
    path="${dir}/$(basename "$1")"
    # The file systems of macOS and Windows mostly do not tell upper from lower case
    small="$(printf '%s' "${path}" | tr '[:upper:]' '[:lower:]')"
    [[ "${path}" -ef "${small}" ]] && path="${small}"
    printf '%s' "${path%.*}"
}

# Stops before the first computation if two inputs would give the same MP3
targets_check() {
    local src ident i
    local -a seen=() sources=()
    for src in "$@"; do
        ident="$(target_ident "${src}")"
        for ((i = 0; i < ${#seen[@]}; i++)); do
            [[ "${seen[i]}" == "${ident}" ]] || continue
            [[ "${sources[i]}" -ef "${src}" ]] && continue  # named twice, the same result
            error "${sources[i]} and ${src} would both give ${src%.*}.mp3; call them one by one with -o"
            return 1
        done
        seen+=("${ident}")
        sources+=("${src}")
    done
}

# Input -> text file for qwen.py; path on stdout
text_from() {
    local src="$1" ext
    ext="$(printf '%s' "${src##*.}" | tr '[:upper:]' '[:lower:]')"
    case "${ext}" in
        pdf)
            local readaloud="${src%.*}_readaloud.txt"
            # Use an existing read-aloud text: it may have been corrected by hand
            if [[ -s "${readaloud}" ]]; then
                info "Using existing read-aloud text ${readaloud} (delete it to regenerate)"
            else
                info "Read-aloud text: ${readaloud}"
                "${PY}" "${DIR}/tools/readaloud.py" "${src}" -o "${readaloud}" >&2 || return 1
            fi
            echo "${readaloud}"
            ;;
        md|markdown|docx|odt|epub)
            command -v pandoc >/dev/null 2>&1 || { error "pandoc missing (brew install pandoc, on Linux apt install pandoc), needed for .${ext}"; return 1; }
            # --wrap=none: one line per paragraph; qwen.py reads lines as paragraphs
            pandoc "${src}" -t plain --wrap=none -o "${TMP_DIR}/text.txt" 2>/dev/null || { error "pandoc failed: ${src}"; return 1; }
            echo "${TMP_DIR}/text.txt"
            ;;
        *)
            echo "${src}"
            ;;
    esac
}

narrate() {
    local src="$1" target="$2" voice="$3" tempo="$4" breath="$5" timings="$6" voice_score="$7" check_command="$8" text
    [[ -s "${src}" ]] || { error "File missing or empty: ${src}"; return 1; }
    text="$(text_from "${src}")" || return 1

    # Finished chunks next to the MP3, not in the temp directory: after an abort the
    # same call resumes there. The directory is deleted only with the finished MP3.
    local chunks="${target%.*}.chunks"
    local -a opts=(--voice "${voice}" --chunks "${chunks}")
    [[ "${breath}" == "1" ]] && opts+=(--keep-breath)
    [[ -n "${timings}" ]] && opts+=(--timings "${TMP_DIR}/timings.json")
    [[ -n "${voice_score}" ]] && opts+=(--check-voice "${voice_score}")
    [[ -n "${check_command}" ]] && opts+=(--check-command "${check_command}")
    info "Narrating: ${src} (voice ${voice}, tempo ${tempo})"
    "${PY}" "${DIR}/tools/qwen.py" "${opts[@]}" "${text}" "${TMP_DIR}/audio.wav" || { error "Narration failed: ${src}"; return 1; }

    local -a filter=()
    [[ "${tempo}" != "1" && "${tempo}" != "1.0" && "${tempo}" != "1.00" ]] && filter=(-af "atempo=${tempo}")
    # First write next to it, then rename: if ffmpeg aborts, an existing MP3 stays intact.
    # The extension stays at the end, ffmpeg recognizes the format by it
    PART="${target%.*}.part-$$.${target##*.}"
    ffmpeg -v error -y -i "${TMP_DIR}/audio.wav" "${filter[@]+"${filter[@]}"}" -codec:a libmp3lame -q:a 2 "${PART}" \
        && mv -f "${PART}" "${target}" \
        || { error "MP3 failed: ${src}"; rm -f "${PART}"; PART=""; return 1; }
    PART=""
    # Only after the finished MP3, so that no new timings file lies next to an old MP3
    if [[ -n "${timings}" ]]; then
        "${PY}" "${DIR}/tools/timings.py" --voice "${voice}" --tempo "${tempo}" \
            "${TMP_DIR}/timings.json" "${text}" "${timings}" || { error "Timings failed: ${src}"; return 1; }
    fi
    rm -f "${TMP_DIR}/audio.wav" "${TMP_DIR}/text.txt" "${TMP_DIR}/timings.json"
    rm -rf "${chunks}"
    info "Done: ${target} ($(du -h "${target}" | cut -f1))"
}

main() {
    local voice="${DEFAULT_VOICE}" tempo="${DEFAULT_TEMPO}" output="" breath=0 timings="" voice_score="" check_command=""
    local -a inputs=()
    while [[ $# -gt 0 ]]; do
        case "$1" in
            -v|--voice)    voice="${2:?voice missing after $1}"; shift 2 ;;
            -t|--tempo)    tempo="${2:?tempo missing after $1}"; shift 2 ;;
            -o|--output)   output="${2:?output path missing after $1}"; shift 2 ;;
            -z|--timings)  timings="${2:?path missing after $1}"; shift 2 ;;
            --keep-breath) breath=1; shift ;;
            --check-voice) voice_score="${2:?score missing after $1}"; shift 2 ;;
            --check-command) check_command="${2:?program missing after $1}"; shift 2 ;;
            -l|--list)     voice_list; exit 0 ;;
            -h|--help)     usage; exit 0 ;;
            -*)            error "Unknown option: $1"; usage; exit 1 ;;
            *)             inputs+=("$1"); shift ;;
        esac
    done

    [[ ${#inputs[@]} -gt 0 ]] || { usage; exit 1; }
    [[ -z "${output}" || ${#inputs[@]} -eq 1 ]] || { error "-o works only with exactly one input file"; exit 1; }
    [[ -z "${timings}" || ${#inputs[@]} -eq 1 ]] || { error "-z works only with exactly one input file"; exit 1; }
    [[ -x "${PY}" ]] || { error "Environment missing, run ./setup.sh first"; exit 1; }
    command -v ffmpeg >/dev/null 2>&1 || { error "ffmpeg missing (brew install ffmpeg, on Linux apt install ffmpeg)"; exit 1; }
    [[ -f "${DIR}/voices/${voice}.wav" || -f "${OWN_VOICES}/${voice}.wav" ]] || { error "Voice '${voice}' missing; available: $(voice_list | tr '\n' ' ')"; exit 1; }
    awk -v t="${tempo}" 'BEGIN { exit !(t+0 >= 0.5 && t+0 <= 2.0) }' || { error "Tempo ${tempo} is not between 0.5 and 2.0"; exit 1; }

    targets_check "${inputs[@]}" || exit 1

    # Explicitly under TMPDIR: macOS mktemp puts -t under /var/folders and ignores
    # TMPDIR, which fails in a sandbox with its own temp directory
    TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/narrate.XXXXXX")" || { error "Cannot create temp directory"; exit 1; }

    local rc=0 src
    for src in "${inputs[@]}"; do
        narrate "${src}" "${output:-${src%.*}.mp3}" "${voice}" "${tempo}" "${breath}" "${timings}" "${voice_score}" "${check_command}" || rc=1
    done
    exit "${rc}"
}

main "$@"
