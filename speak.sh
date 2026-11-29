#!/bin/bash
# speak.sh - speak text right away, with Qwen3-TTS locally on a Mac with Apple Silicon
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
#   ./speak.sh --stop [--source ID [--else-current]] | --status | --quit
#
# The first call starts a service that keeps the model loaded; after 20 minutes
# without a job it ends itself (SPEECH_SERVICE_IDLE in seconds sets another time).
# For long texts and MP3: narrate.sh.
# All options: ./speak.sh -h
# Once beforehand: ./setup.sh

set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly DIR
readonly PY="${DIR}/.venv/bin/python"

if [[ ! -x "${PY}" ]]; then
    # Without an environment, say on a Linux server without MLX: --file fetches the sound from
    # the Mac in SPEAK_REMOTE and stores the file here (claude_speak.py file). This way the
    # call in speak.md stays the same on every device
    for arg in "$@"; do
        [[ "${arg}" == "--file" ]] && exec python3 "${DIR}/integrations/claude-code/claude_speak.py" file "$@"
    done
    echo "ERROR: Environment missing, run ./setup.sh first" >&2
    exit 1
fi
# The models are public; without this Hugging Face asks for a token on every run
export HF_HUB_VERBOSITY=error
# Over ssh, Homebrew is missing from PATH. A service started that way would not find ffmpeg
# and would speak without tempo and gain; it inherits the PATH of this call
[[ -d /opt/homebrew/bin && ":${PATH}:" != *":/opt/homebrew/bin:"* ]] && PATH="/opt/homebrew/bin:${PATH}"
exec "${PY}" "${DIR}/tools/speech_service.py" "$@"
