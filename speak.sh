#!/bin/bash
# speak.sh - speak text right away, with Qwen3-TTS locally (Mac with Apple Silicon, Linux with
# NVIDIA, Windows 11 with a Vulkan graphics card; there only --deliver and --file, the hook script plays)
#
# Usage:
#   ./speak.sh "Hello, I am almost done."          # speak, return at once
#   echo "Text" | ./speak.sh                       # text from stdin
#   ./speak.sh -v lecturer -t 1.1 "Text"           # another voice, another tempo
#   ./speak.sh --louder 8 "Text"                   # 8 dB louder, say against music
#   ./speak.sh --wait "Text"                       # wait and show timings
#   ./speak.sh --deliver "Text" | <player>         # audio as PCM on stdout, say over ssh
#   ./speak.sh --file "Text"                       # store as MP3, print the path
#   ./speak.sh --source ID --announce "From X." -  # pass an ID of the caller
#   ./speak.sh --source ID --priority "Question"   # ahead of queued answers of other sources
#   ./speak.sh --source ID --supersede MS "Text"   # end older questions of the source
#                                                  # with --subagent also those of a subagent
#   ./speak.sh --source ID --interim MS "Text"     # interim sentence, dropped if it comes too late
#   ./speak.sh --until-result ID --transcript FILE [--success-only] [--result-from MS] "Question"
#                                                  # ends as soon as the answer is in the transcript
#                                                  # --id-from FILE: ID comes only later
#   ./speak.sh --fixed "Part." "Text Part."        # fixed part from the stock
#   ./speak.sh --selected -                        # selected text: at once, also when muted; the
#                                                  # same once more ends it, so does --stop
#                                                  # --selected
#   ./speak.sh --stop [--source ID [--else-current]] | --status | --quit
#   ./speak.sh --pause | --resume | --pause-toggle # pause what plays and waits here
#                                                  # with --json the result as JSON
#   ./speak.sh --prestart                          # start the service, return at once
#
# The first call starts a service that keeps the model loaded; after 20 minutes
# without a job it ends itself (SPEECH_SERVICE_IDLE in seconds sets another time).
# For long texts and MP3: narrate.sh.
# All options: ./speak.sh -h
# Once beforehand: ./setup.sh

set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Windows Python does not understand /c/..., C:/... is understood by Git Bash as well
[[ "$(uname -s)" == MINGW* ]] && DIR="$(cygpath -m "${DIR}")"
readonly DIR
PY="${DIR}/.venv/bin/python"
# In the bundle of the app (app/build.sh): Python lies next to the core. Recognized only by
# VERSION and by the path in the bundle, so that a directory python/ next to a clone is never
# chosen. The user's environment stays out, and Python writes no bytecode into the signed bundle
if [[ ! -x "${PY}" && -f "${DIR}/VERSION" && "${DIR}" == *.app/Contents/Resources/* \
      && -x "${DIR}/../python/bin/python3" ]]; then
    PY="$(cd "${DIR}/../python/bin" && pwd)/python3"
    unset PYTHONPATH PYTHONHOME
    export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
fi
WINDOWS=0
if [[ "$(uname -s)" == MINGW* ]]; then
    WINDOWS=1
    # venv on Windows; non-ASCII characters between Git Bash and Python; Git Bash otherwise
    # rewrites arguments with / into Windows paths, also in the text (paths here are C:/... already)
    PY="${DIR}/.venv/Scripts/python.exe"
    export PYTHONUTF8=1 MSYS2_ARG_CONV_EXCL='*'
fi
readonly PY WINDOWS

if [[ ! -x "${PY}" || "${WINDOWS}" == 1 ]]; then
    # Without an environment, say on a Linux server without MLX: --file fetches the sound from
    # the Mac in SPEAK_REMOTE and stores the file here (claude_speak.py file). This way the
    # call in speak.md stays the same on every device. On Windows always there: the hook script
    # reads SPEAK_REMOTE from its settings file as well and computes here otherwise
    for arg in "$@"; do
        [[ "${arg}" == "--file" ]] || continue
        [[ -x "${PY}" ]] && exec "${PY}" "${DIR}/integrations/claude-code/claude_speak.py" file "$@"
        # On Windows (Git Bash) python3 is often only the placeholder of the Microsoft Store; py
        # is the launcher that Python from python.org brings along
        if [[ "${WINDOWS}" == 1 ]] && command -v py >/dev/null 2>&1; then
            exec py -3 "${DIR}/integrations/claude-code/claude_speak.py" file "$@"
        fi
        # Intended: exec ends the loop at the first --file. shellcheck 0.12 takes the rest of
        # the loop for reachable (SC2093), older versions such as the one in the CI do not
        # shellcheck disable=SC2093
        exec python3 "${DIR}/integrations/claude-code/claude_speak.py" file "$@"
    done
    if [[ ! -x "${PY}" ]]; then
        echo "ERROR: Environment missing, run ./setup.sh first" >&2
        exit 1
    fi
fi
# The models are public; without this Hugging Face asks for a token on every run
export HF_HUB_VERBOSITY=error
# Over ssh and from the app, Homebrew is missing from PATH. A service started that way would
# not find ffmpeg and would speak at tempo 1; it inherits the PATH of this call. Also in the
# bundle: clone and app share the service, and whoever starts it should not decide how it
# sounds for everyone
[[ -d /opt/homebrew/bin && ":${PATH}:" != *":/opt/homebrew/bin:"* ]] \
    && PATH="/opt/homebrew/bin:${PATH}"
exec "${PY}" "${DIR}/tools/speech_service.py" "$@"
