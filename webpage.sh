#!/bin/bash
# webpage.sh - narrate texts in the browser, listen and save as MP3, only on this computer
#
# Usage:
#   ./webpage.sh                  # start and open the browser, Ctrl+C ends it
#   ./webpage.sh --setup          # start at login (macOS), also after an update
#   ./webpage.sh --remove         # switch the start at login off again
#   ./webpage.sh --port 8097      # another port, also together with --setup
#
# Exit codes: 0 fine, 1 error, 2 wrong call
# Once beforehand: ./setup.sh

set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly DIR
readonly PY="${DIR}/.venv/bin/python"

error() { echo "ERROR: $*" >&2; }

usage() {
    cat <<'EOF'
webpage.sh - narrate texts in the browser, listen and save as MP3

Usage:
  ./webpage.sh [--port PORT] [--no-browser]
  ./webpage.sh --setup [--port PORT]
  ./webpage.sh --remove

Options:
      --setup         start at login (LaunchAgent, macOS only); after an update
                      the same call
      --remove        switch the start at login off again
      --port PORT     port on 127.0.0.1 (default: 8096)
      --no-browser    do not open the browser
  -h, --help          this help

Without an option the page runs in the foreground, Ctrl+C ends it. It can be reached only on
this computer. The narrations stay in ~/.cache/voicemill/narrations for 30 days.
EOF
}

main() {
    local mode="" port=""
    local -a opts=()
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --setup|--remove)
                [[ -z "${mode}" ]] || { error "Only one of --setup and --remove"; exit 2; }
                mode="$1"; opts+=("$1"); shift ;;
            --port)
                [[ "${2:-}" =~ ^[1-9][0-9]{3,4}$ && "${2}" -ge 1024 && "${2}" -le 65535 ]] \
                    || { error "--port needs a number from 1024 to 65535"; exit 2; }
                port="$2"; opts+=(--port "$2"); shift 2 ;;
            --no-browser)   opts+=("$1"); shift ;;
            -h|--help)      usage; exit 0 ;;
            *)              error "Unknown option: $1"; usage >&2; exit 2 ;;
        esac
    done
    [[ "${mode}" != "--remove" || -z "${port}" ]] || { error "--port does not belong to --remove"; exit 2; }

    if [[ "$(uname -s)" == MINGW* ]]; then
        error "The web page runs on macOS and Linux. On Windows ./narrate.sh works"
        exit 1
    fi
    [[ -x "${PY}" ]] || { error "Environment missing, run ./setup.sh first"; exit 1; }
    if [[ "${mode}" != "--remove" ]]; then
        command -v ffmpeg >/dev/null 2>&1 || { error "ffmpeg missing (brew install ffmpeg, on Linux apt install ffmpeg)"; exit 1; }
    fi
    exec "${PY}" "${DIR}/tools/webpage.py" "${opts[@]+"${opts[@]}"}"
}

main "$@"
