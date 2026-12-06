#!/usr/bin/env bash
# Builds a Petaltime package from this checkout:   packaging/build.sh deb|rpm|apk [amd64|arm64]
# Puts it in dist/packages/. Needs nfpm (https://nfpm.goreleaser.com) and what `make` needs.
# Signing (for the release only): RPM_KEY_FILE (GPG key) and APK_KEY_FILE (RSA key).
set -euo pipefail
fmt=${1:?usage: packaging/build.sh deb|rpm|apk [amd64|arm64]}
arch=${2:-}
if [[ -z $arch ]]; then
    case $(uname -m) in x86_64) arch=amd64 ;; aarch64) arch=arm64 ;; *) arch=$(uname -m) ;; esac
fi
cd "$(dirname "$0")/.."
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' src/core.py)
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
make -s install DESTDIR="$STAGE" PACKAGED="$fmt"
mkdir -p dist/packages
# (nfpm doesn't fill in ${...} everywhere, e.g. not in file paths: do it here)
sed -e "s|\${VERSION}|$VERSION|g" -e "s|\${ARCH}|$arch|g" -e "s|\${STAGE}|$STAGE|g" \
    -e "s|\${RPM_KEY_FILE}|${RPM_KEY_FILE:-}|g" -e "s|\${APK_KEY_FILE}|${APK_KEY_FILE:-}|g" \
    packaging/nfpm.yaml > "$STAGE/nfpm.yaml"
if grep -n '\${' "$STAGE/nfpm.yaml"; then echo "unfilled value in nfpm.yaml"; exit 1; fi
nfpm package --config "$STAGE/nfpm.yaml" --packager "$fmt" --target dist/packages/
ls -l dist/packages/
