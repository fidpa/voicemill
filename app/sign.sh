#!/bin/bash
# sign.sh - sign voicemill.app, package it as a DMG, notarize and staple it
#
# Usage:
#   app/sign.sh [--no-notary]
#
# Takes the bundle that app/build.sh built under $VOICEMILL_BUILD and puts
# voicemill-<VERSION>.dmg and .dmg.sha256 next to it; VERSION is the file in the core of the
# bundle, so for a development build say 0.2.0-dirty instead of 0.3.0.
#
# First every Mach-O file is signed on its own (app/check_bundle.py macho; none of them contains
# another, so the order among them does not matter), then the bundle. Hardened
# Runtime and timestamp, without --deep and without entitlements: afterwards every library carries
# the same Team ID, an exception from Library Validation is not needed. Notarized once, the DMG, and without --wait: submissions sometimes hang at Apple
# for hours, so the query has a deadline.
#
# Identity: SIGNING_ID (SHA-1 from the keychain), else the first identity
# "Developer ID Application". The name of the identity stands nowhere in the repo.
# Notarization, depending on the environment:
#   NOTARY_KEY (path to the .p8), NOTARY_KEY_ID, NOTARY_ISSUER  (CI, App Store Connect API)
#   else NOTARY_PROFILE in the keychain (default: voicemill-notary)  (local)
# NOTARY_DEADLINE: seconds to wait for the result (default 5400).
#
# Exit codes: 0 done, 1 error (message on stderr), 2 wrong call.

set -uo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || exit 1
readonly APP_DIR
# shellcheck source=app/identity.sh
source "${APP_DIR}/identity.sh" || exit 1
readonly DEADLINE="${NOTARY_DEADLINE:-5400}"

error() { echo "ERROR: $*" >&2; exit 1; }
step() { echo "== $*" >&2; }

# The trap removes list, log and staging directory also after an abort
LIST=""
STAGING=""
RAW=""
cleanup() {
    [[ -n "${LIST}" ]] && rm -f "${LIST}" "${LIST}.all" "${LIST}.log"
    [[ -n "${STAGING}" ]] && rm -rf "${STAGING}"
    [[ -n "${RAW}" ]] && rm -f "${RAW}"
    return 0
}
trap cleanup EXIT

NOTARY=1
case "${1:-}" in
    "") ;;
    --no-notary) NOTARY="" ;;
    *) echo "ERROR: Unknown option: $1" >&2; exit 2 ;;
esac
[[ -d "${BUNDLE}" ]] || error "Bundle missing, run app/build.sh first: ${BUNDLE}"

# Read it all first, then evaluate: awk with exit would otherwise end the pipe before security
IDENTITIES="$(security find-identity -v -p codesigning)" || IDENTITIES=""
ID="${SIGNING_ID:-}"
if [[ -z "${ID}" ]]; then
    ID="$(awk '/"Developer ID Application/ {print $2; exit}' <<< "${IDENTITIES}")"
fi
[[ -n "${ID}" ]] || error "No identity Developer ID Application in the keychain"
# Team ID from the name of the identity ("… (TEAMID)"), for the check of each file below
TEAM="$(awk -v id="${ID}" '$2 == id' <<< "${IDENTITIES}" | sed -nE 's/.*\(([A-Z0-9]{10})\)"$/\1/p')"
[[ -n "${TEAM}" ]] || error "Team ID of the identity ${ID} not readable"

VERSION="$(cat "${BUNDLE}/Contents/Resources/${CORE}/VERSION")" \
    || error "VERSION missing in the core of the bundle"
readonly DMG="${BUILD_ROOT}/${NAME}-${VERSION#v}.dmg"
readonly MAIN="${BUNDLE}/Contents/MacOS/${NAME}"

step "Sign Mach-O files"
LIST="$(mktemp)" || error "mktemp failed"
python3 -I "${APP_DIR}/check_bundle.py" macho "${BUNDLE}" > "${LIST}.all" \
    || error "Mach-O files cannot be determined"
# codesign signs the shell with the bundle; grep ends with 1 when nothing is left
grep -vxF "${MAIN}" "${LIST}.all" > "${LIST}"
rm -f "${LIST}.all"
[[ -s "${LIST}" ]] || error "No Mach-O files found"
# An aborted codesign leaves FILE.cstemp behind; the bundle is then no longer clean
if grep -q '\.cstemp$' "${LIST}"; then
    error "Remains of an aborted signing in the bundle (*.cstemp), run app/build.sh first"
fi
echo "$(wc -l < "${LIST}" | tr -d ' ') files" >&2
# In groups of 20, six at a time; the paths contain no line breaks. The timestamp service
# sometimes rejects single requests ("A timestamp was expected but was not found", 8 of 141 on
# 2026-11-29 in the Stimmwerk build); the loop below catches up on those one by one
tr '\n' '\0' < "${LIST}" | xargs -0 -n 20 -P 6 \
    codesign --force --options runtime --timestamp --sign "${ID}" 2> "${LIST}.log"
# A file is done only with a timestamp, its own Team ID and Hardened Runtime; a file that stayed
# signed by someone else would otherwise fail only when loaded, at Library Validation. The
# output is read in full first, then checked: "codesign | grep -q" fails under pipefail,
# because grep ends at the first hit and codesign then dies at the closed pipe (exit 141)
signature_ok() {
    local info
    info="$(codesign -dvv "$1" 2>&1)" || return 1
    [[ "${info}" == *$'\n'Timestamp=* && "${info}" == *$'\n'TeamIdentifier="${TEAM}"* \
       && "${info}" == *"(runtime)"* ]]
}
pending=0
while read -r file; do
    signature_ok "${file}" && continue
    for attempt in 1 2 3; do
        codesign --force --options runtime --timestamp --sign "${ID}" "${file}" 2>> "${LIST}.log" \
            && signature_ok "${file}" && break
        echo "Signature incomplete, attempt ${attempt}: ${file}" >&2
        sleep 5
    done
    signature_ok "${file}" || pending=$(( pending + 1 ))
done < "${LIST}"
(( pending == 0 )) || { cat "${LIST}.log" >&2; error "${pending} files without a valid signature"; }

step "Sign bundle"
codesign --force --options runtime --timestamp --sign "${ID}" "${BUNDLE}" \
    || error "Bundle cannot be signed"
codesign --verify --deep --strict --verbose=1 "${BUNDLE}" || error "Signature of the bundle invalid"

step "DMG"
STAGING="$(mktemp -d "${BUILD_ROOT}/dmg.XXXXXX")" || error "mktemp failed"
ditto "${BUNDLE}" "${STAGING}/${NAME}.app" && ln -s /Applications "${STAGING}/Applications" \
    || error "Content of the DMG cannot be prepared"
rm -f "${DMG}"
# Raw first, then to lzma (ULMO): hdiutil create with -srcfolder took lzfse despite -format ULMO
# and gave 221 MB instead of 105 MB (measured on the Stimmwerk build on 2026-11-29, macOS 27.2)
RAW="${DMG}.raw.dmg"
hdiutil create -quiet -volname "${NAME}" -srcfolder "${STAGING}" -format UDRO -ov "${RAW}" \
    && hdiutil convert -quiet "${RAW}" -format ULMO -ov -o "${DMG}" \
    || error "DMG cannot be created"
codesign --force --timestamp --sign "${ID}" "${DMG}" || error "DMG cannot be signed"

if [[ -n "${NOTARY}" ]]; then
    if [[ -n "${NOTARY_KEY:-}" ]]; then
        [[ -n "${NOTARY_KEY_ID:-}" && -n "${NOTARY_ISSUER:-}" ]] \
            || error "NOTARY_KEY needs NOTARY_KEY_ID and NOTARY_ISSUER"
        ACCESS=(--key "${NOTARY_KEY}" --key-id "${NOTARY_KEY_ID}"
                --issuer "${NOTARY_ISSUER}")
    else
        ACCESS=(--keychain-profile "${NOTARY_PROFILE:-voicemill-notary}")
    fi
    step "Notarize"
    reply="$(xcrun notarytool submit "${DMG}" "${ACCESS[@]}" --no-wait --output-format json)" \
        || error "Submission failed"
    SUBMISSION="$(plutil -extract id raw - <<< "${reply}")" \
        || error "No submission ID in the reply of notarytool"
    echo "Submission ${SUBMISSION}" >&2
    end=$(( SECONDS + DEADLINE ))
    while :; do
        status="$(xcrun notarytool info "${SUBMISSION}" "${ACCESS[@]}" --output-format json \
                  | plutil -extract status raw -)" || status="unknown"
        case "${status}" in
            Accepted) break ;;
            Invalid|Rejected)
                xcrun notarytool log "${SUBMISSION}" "${ACCESS[@]}" >&2
                error "Notarization: ${status}" ;;
        esac
        (( SECONDS < end )) || error "Notarization after ${DEADLINE} s still ${status} (${SUBMISSION})"
        sleep 30
    done
    xcrun stapler staple -q "${DMG}" && xcrun stapler validate -q "${DMG}" \
        || error "Stapling failed"
    spctl -a -t open --context context:primary-signature -v "${DMG}" \
        || error "Gatekeeper rejects the DMG"
fi

shasum -a 256 "${DMG}" | sed "s|  .*/|  |" > "${DMG}.sha256" || error "Checksum failed"
echo "Done: ${DMG} ($(du -h "${DMG}" | cut -f1))" >&2
