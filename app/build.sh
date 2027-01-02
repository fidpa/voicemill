#!/bin/bash
# build.sh - build voicemill.app: shell in Swift, bundled Python, partial copy of the core
#
# Usage:
#   app/build.sh [--version vX.Y.Z]   # build the bundle under $VOICEMILL_BUILD and check it
#   app/build.sh --lock               # rewrite app/packages.lock from app/packages.txt and requirements.txt
#
# Built outside the repo (VOICEMILL_BUILD, default in app/identity.sh), so that ruff, the
# strings scan and gitleaks in the release procedure do not check the bundle. Without --version,
# git describe applies. Signing, notarization and the DMG are done by app/sign.sh.
#
# Exit codes: 0 done and checked, 1 error (message on stderr), 2 wrong call.
#
# Needs: Mac with Apple Silicon, uv, Xcode. The Command Line Tools alone are not enough: they lack
# appintentsmetadataprocessor, which describes the actions for the Shortcuts app.

set -uo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || exit 1
readonly APP_DIR
readonly REPO="${APP_DIR%/app}"
# shellcheck source=app/identity.sh
source "${APP_DIR}/identity.sh" || exit 1

error() { echo "ERROR: $*" >&2; exit 1; }
step() { echo "== $*" >&2; }

[[ "$(uname -s)" == "Darwin" && "$(uname -m)" == "arm64" ]] || error "Only on a Mac with Apple Silicon"
command -v uv >/dev/null 2>&1 || error "uv missing: brew install uv"

export MACOSX_DEPLOYMENT_TARGET="${MACOS_MIN}"

# Working directory for the metadata of the actions; the trap clears it away after an abort too
METADATA=""
cleanup() {
    [[ -n "${METADATA}" ]] && rm -rf -- "${METADATA}"
    return 0
}
trap cleanup EXIT

lock_write() {
    # Direct pins from requirements.txt for the names in packages.txt; uv resolves the rest. Via
    # stdin instead of a temp file: its path would otherwise stand in the origin lines of the file
    local pins="" name line
    while read -r name; do
        [[ -z "${name}" || "${name}" == \#* ]] && continue
        line="$(grep -iE "^${name}==" "${REPO}/requirements.txt")" \
            || error "${name} missing in requirements.txt"
        pins+="${line}"$'\n'
    done < "${APP_DIR}/packages.txt"
    printf '%s' "${pins}" | uv pip compile -q - --python-version 3.12 \
        --python-platform aarch64-apple-darwin --generate-hashes \
        --custom-compile-command "app/build.sh --lock" -o "${APP_DIR}/packages.lock" \
        || error "uv pip compile failed"
    echo "app/packages.lock rewritten" >&2
}

VERSION=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --lock) lock_write; exit 0 ;;
        --version)
            [[ $# -ge 2 && -n "$2" ]] || { echo "ERROR: --version needs vX.Y.Z" >&2; exit 2; }
            VERSION="$2"; shift 2 ;;
        *) echo "ERROR: Unknown option: $1" >&2; exit 2 ;;
    esac
done
if [[ -z "${VERSION}" ]]; then
    VERSION="$(git -C "${REPO}" describe --tags --always --dirty 2>/dev/null)" || VERSION="v0.0.0"
fi
[[ -f "${APP_DIR}/packages.lock" ]] || error "app/packages.lock missing: app/build.sh --lock"
# Right at the start, not only after minutes behind Python and packages
PROCESSOR="$(xcrun --find appintentsmetadataprocessor 2>/dev/null)" \
    || error "appintentsmetadataprocessor missing: install Xcode and choose it with xcode-select"
SDK="$(xcrun --sdk macosx --show-sdk-path)" || error "SDK for macOS not found"
XCODE_BUILD="$(xcodebuild -version | awk '/^Build version/ {print $3}')" || XCODE_BUILD=""
[[ -n "${XCODE_BUILD}" ]] || error "Build number of Xcode not readable"
readonly PROCESSOR SDK XCODE_BUILD

# CFBundleShortVersionString needs X.Y.Z, CFBundleVersion a growing number
SHORT="$(echo "${VERSION#v}" | grep -oE '^[0-9]+\.[0-9]+\.[0-9]+')" || SHORT="0.0.0"
IFS=. read -r X Y Z <<< "${SHORT}"
BUILD=$(( X * 10000 + Y * 100 + Z ))

step "Bundle ${VERSION} to ${BUNDLE}"
rm -rf "${BUNDLE}" || error "old bundle cannot be deleted: ${BUNDLE}"
mkdir -p "${BUNDLE}/Contents/MacOS" "${BUNDLE}/Contents/Resources" || error "mkdir failed"
readonly RES="${BUNDLE}/Contents/Resources"

step "Python ${PY_VERSION}"
uv python install -q "${PY_VERSION}" || error "uv python install ${PY_VERSION} failed"
UV_PYTHON="$(uv python dir)" || error "uv python dir failed"
readonly SOURCE="${UV_PYTHON}/cpython-${PY_VERSION}-macos-aarch64-none"
[[ -x "${SOURCE}/bin/python3" ]] || error "python-build-standalone missing: ${SOURCE}"
ditto "${SOURCE}" "${RES}/python" || error "Python cannot be copied"
readonly PY="${RES}/python/bin/python3"
readonly LIB="${RES}/python/lib/python3.12"
# Never needed: Tcl/Tk, IDLE, tests of the standard library, pip and build tools
rm -rf "${RES}/python/lib/"{libtcl,libtk,tcl,tk,itcl,thread}* "${RES}/python/lib/pkgconfig" \
       "${RES}/python/include" "${RES}/python/share" \
       "${LIB}/"{test,idlelib,tkinter,turtledemo,ensurepip,lib2to3,config-3.12-darwin} \
       "${LIB}/lib-dynload/_tkinter"* "${LIB}/site-packages/pip" "${LIB}/site-packages/pip-"* \
       "${RES}/python/bin/"{2to3,idle,pip,pydoc,python3-config,python3.12-config}* \
    || error "Thinning out failed"
# uv marks its Pythons as externally managed; in the bundle only this script manages
rm -f "${LIB}/EXTERNALLY-MANAGED"

step "Packages from app/packages.lock"
uv pip install -q --python "${PY}" --python-platform aarch64-apple-darwin --no-deps \
    -r "${APP_DIR}/packages.lock" || error "Packages cannot be installed"
# Test modules of the packages: never loaded, but space and signatures
find "${LIB}/site-packages" -type d -name tests -prune -exec rm -rf {} + \
    || error "Test modules cannot be deleted"
rm -f "${LIB}/site-packages/numpy/_core/"_*_tests*.so
# sounddevice brings PortAudio for all platforms; on the Mac only the .dylib applies
rm -f "${LIB}/site-packages/_sounddevice_data/portaudio-binaries/"*.dll

step "Core"
readonly TARGET="${RES}/${CORE}"
# Code also when it is not committed yet (a development build needs a new file right away);
# voices only when git knows them: own, untracked voices in the working tree do not belong in
# a DMG that becomes public. Every file stands here by name, because a pattern such as *.py would
# also take drafts along. The compute path for Windows (tools/qwen_gguf.py,
# tools/qwen3_tts_gguf/) is left out on purpose: nothing imports it on the Mac, and every file
# would have to be signed on its own
readonly CORE_CODE=(
    speak.sh LICENSE THIRD_PARTY_LICENSES.md
    tools/speech_service.py tools/qwen.py tools/breath.py tools/models.py
    tools/file_lock.py tools/microphone.py tools/duck.py tools/stock.py
    tools/vocals.py tools/standstill.py tools/headphones.py tools/pdf_to_text.py
    integrations/claude-code/claude_speak.py integrations/claude-code/hook_setup.py
    integrations/claude-code/speak.md integrations/claude-code/README.md
)
CODE="$(git -C "${REPO}" ls-files --cached --others --exclude-standard -- "${CORE_CODE[@]}")" \
    || error "git ls-files failed"
VOICES="$(git -C "${REPO}" ls-files -- voices)" || error "git ls-files failed"
for file in "${CORE_CODE[@]}"; do
    [[ $'\n'"${CODE}"$'\n' == *$'\n'"${file}"$'\n'* ]] || error "Core incomplete, missing: ${file}"
done
CORE_FILES="${CODE}"$'\n'"${VOICES}"
while read -r file; do
    mkdir -p "${TARGET}/$(dirname "${file}")" && cp "${REPO}/${file}" "${TARGET}/${file}" \
        || error "cannot be copied: ${file}"
done <<< "${CORE_FILES}"
# Format as git describe, so that the version comparison in check matches
echo "${VERSION}" > "${TARGET}/VERSION" || error "VERSION cannot be written"

step "Licenses"
mkdir -p "${RES}/Licenses/python" || error "mkdir failed"
cp "${SOURCE}/lib/python3.12/LICENSE.txt" "${RES}/Licenses/python/" 2>/dev/null \
    || echo "Notice: no LICENSE.txt in python-build-standalone" >&2
for info in "${LIB}/site-packages/"*.dist-info; do
    package="$(basename "${info}" .dist-info)"
    for license in "${info}"/LICENSE* "${info}"/COPYING* "${info}"/licenses/*; do
        [[ -f "${license}" ]] || continue
        mkdir -p "${RES}/Licenses/${package}" && cp "${license}" "${RES}/Licenses/${package}/" \
            || error "License cannot be copied: ${license}"
    done
done

step "Bytecode (unchecked-hash)"
# Over everything, not just the core: child processes without -B would otherwise find stale
# bytecode and write new bytecode into the signed bundle
"${PY}" -I -m compileall -q -f -j 0 --invalidation-mode unchecked-hash "${LIB}" "${TARGET}" \
    >/dev/null || error "compileall failed"

step "Load the modules of the core"
# A file that a module imports and that is missing in CORE_CODE would otherwise only surface on the user's Mac
"${PY}" -I -B -c '
import importlib, sys
from pathlib import Path
files = [Path(d) for d in sys.argv[1:] if d.endswith(".py")]
sys.path[:0] = dict.fromkeys(str(d.parent) for d in files)
for file in files:
    importlib.import_module(file.stem)
# The hook script loads this module only in the command
if sys.modules["claude_speak"]._hook_setup([]) is None:
    sys.exit(1)
# speech_service.py loads pdf_to_text only for selected text, without the packages for PDFs
import pdf_to_text
if pdf_to_text.prepare_selected_text("selec-\nted") != "selected":
    sys.exit("prepare_selected_text returns something else")
print(len(files), "modules loaded", file=sys.stderr)
' "${CORE_CODE[@]/#/${TARGET}/}" || error "A module of the core does not load in the bundle"

step "Shell in Swift"
readonly TARGET_SYSTEM="arm64-apple-macos${MACOS_MIN}"
METADATA="$(mktemp -d "${BUILD_ROOT}/actions.XXXXXX")" || error "mktemp failed"
# -wmo writes the fixed values of all files into one; from it and from the source code the metadata
# of the actions (App Intents) come into being below. actions_protocols.json names the protocols
# whose types the compiler records for that
xcrun swiftc -O -wmo -module-name "${NAME}" -target "${TARGET_SYSTEM}" -sdk "${SDK}" \
    -emit-const-values-path "${METADATA}/${NAME}.swiftconstvalues" \
    -Xfrontend -const-gather-protocols-file -Xfrontend "${APP_DIR}/actions_protocols.json" \
    "${APP_DIR}/Sources/${NAME}/"*.swift -o "${BUNDLE}/Contents/MacOS/${NAME}" \
    || error "swiftc failed"

step "Actions for the Shortcuts app"
printf '%s\n' "${APP_DIR}/Sources/${NAME}/"*.swift > "${METADATA}/sources" \
    && printf '%s\n' "${METADATA}/${NAME}.swiftconstvalues" > "${METADATA}/values" \
    || error "Lists for the metadata cannot be written"
# Ends with 0 even if it writes nothing; check_bundle.py checks what ends up in the bundle
"${PROCESSOR}" --force --output "${RES}" --toolchain-dir "${PROCESSOR%/usr/bin/*}" \
    --module-name "${NAME}" --sdk-root "${SDK}" --xcode-version "${XCODE_BUILD}" \
    --platform-family macOS --deployment-target "${MACOS_MIN}" --target-triple "${TARGET_SYSTEM}" \
    --source-file-list "${METADATA}/sources" --swift-const-vals-list "${METADATA}/values" \
    > "${METADATA}/log" 2>&1 \
    || { cat "${METADATA}/log" >&2; error "Metadata of the actions cannot be created"; }
sed -e "s/@NAME@/${NAME}/g" -e "s/@IDENTIFIER@/${IDENTIFIER}/g" -e "s/@VERSION@/${SHORT}/g" \
    -e "s/@BUILD@/${BUILD}/g" -e "s/@MACOS_MIN@/${MACOS_MIN}/g" \
    "${APP_DIR}/Info.plist" > "${BUNDLE}/Contents/Info.plist" || error "Info.plist failed"
plutil -lint -s "${BUNDLE}/Contents/Info.plist" || error "Info.plist invalid"
# Generated by app/icon.sh from icon.svg, checked in so that the build gets by without librsvg
cp "${APP_DIR}/icon.icns" "${RES}/icon.icns" || error "icon.icns missing: app/icon.sh"

step "Check"
"${PY}" -I -c "import mlx.core, mlx_audio, sounddevice, soundfile, numpy, scipy.signal, transformers" \
    || error "Packages in the bundle cannot be imported"
python3 -I "${APP_DIR}/check_bundle.py" check "${BUNDLE}" "${MACOS_MIN}" \
    || error "Bundle does not meet the requirements (findings above)"

echo "Done: ${BUNDLE} ($(du -sh "${BUNDLE}" | cut -f1))" >&2
