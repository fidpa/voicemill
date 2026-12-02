#!/bin/bash
# icon.sh - generate app/icon.icns from app/icon.svg
#
# Usage:
#   app/icon.sh    # after a change to icon.svg; the result is checked in along with it
#
# The .icns is in the repo so that build.sh and the CI get by without librsvg. build.sh copies it
# into the bundle, Info.plist names it under CFBundleIconFile. Every size is rendered from the
# SVG, not scaled down from the largest.
#
# Exit codes: 0 written, 1 error (message on stderr), 2 wrong call.
#
# Needs: macOS (iconutil), rsvg-convert (brew install librsvg).

set -uo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || exit 1
readonly APP_DIR

error() { echo "ERROR: $*" >&2; exit 1; }

[[ $# -eq 0 ]] || { echo "ERROR: icon.sh takes no arguments" >&2; exit 2; }
command -v rsvg-convert >/dev/null 2>&1 || error "rsvg-convert missing: brew install librsvg"
command -v iconutil >/dev/null 2>&1 || error "iconutil missing, macOS only"

WORK=""
trap '[[ -n "${WORK}" ]] && rm -rf "${WORK}"' EXIT
WORK="$(mktemp -d)" || error "mktemp failed"
readonly ICONSET="${WORK}/icon.iconset"
mkdir "${ICONSET}" || error "mkdir failed"

# The ten images iconutil expects for a complete .icns
for size in 16 32 128 256 512; do
    double=$(( size * 2 ))
    rsvg-convert -w "${size}" -h "${size}" "${APP_DIR}/icon.svg" \
        -o "${ICONSET}/icon_${size}x${size}.png" || error "rsvg-convert ${size} failed"
    rsvg-convert -w "${double}" -h "${double}" "${APP_DIR}/icon.svg" \
        -o "${ICONSET}/icon_${size}x${size}@2x.png" || error "rsvg-convert ${double} failed"
done
iconutil -c icns "${ICONSET}" -o "${APP_DIR}/icon.icns" || error "iconutil failed"
echo "app/icon.icns written" >&2
