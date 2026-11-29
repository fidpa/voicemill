# identity.sh - names of the Mac app in one place, read by build.sh and sign.sh
#
# Sourced, not executed. This is the place where name, bundle ID and directories differ from
# Stimmwerk.
# shellcheck shell=bash
# build.sh and sign.sh use the values; for this file alone they would look unused
# shellcheck disable=SC2034

readonly NAME="voicemill"
readonly IDENTIFIER="io.github.fidpa.voicemill"
readonly CORE="voicemill"                  # subdirectory of the core in Contents/Resources
readonly PY_VERSION="3.12.13"              # python-build-standalone via uv
readonly MACOS_MIN="15.0"                  # wheels and shell; see app/README.md
# Built outside the repo, so that the checks before a release do not read the bundle
readonly BUILD_ROOT="${VOICEMILL_BUILD:-${HOME}/Library/Caches/voicemill-build}"
readonly BUNDLE="${BUILD_ROOT}/${NAME}.app"
