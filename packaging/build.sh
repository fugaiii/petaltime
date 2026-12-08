#!/usr/bin/env bash
# Builds a Petaltime package from this checkout:   packaging/build.sh deb|rpm|apk [amd64|arm64|i386]
# (i386 = 32-bit PCs: .deb and .apk only, and it has to run on a 32-bit system or container)
# Puts it in dist/packages/. Needs nfpm (https://nfpm.goreleaser.com) and what `make` needs.
# Signing (for the release only): RPM_KEY_FILE (GPG key) and APK_KEY_FILE (RSA key).
set -euo pipefail
fmt=${1:?usage: packaging/build.sh deb|rpm|apk [amd64|arm64|i386]}
arch=${2:-}
if [[ -z $arch ]]; then
    case $(uname -m) in x86_64) arch=amd64 ;; aarch64) arch=arm64 ;; i?86) arch=i386 ;; *) arch=$(uname -m) ;; esac
fi
[[ $arch == i386 && $fmt == rpm ]] && { echo "no 32-bit .rpm: Fedora has no 32-bit edition"; exit 1; }
[[ $arch == i386 ]] && arch=386   # (nfpm's name for it: becomes i386 in a .deb, x86 in an .apk)
cd "$(dirname "$0")/.."
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' src/core.py)
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
make -s install DESTDIR="$STAGE" PACKAGED="$fmt"
# (the 5th byte of a program is 1 if it's 32-bit, 2 if it's 64-bit)
bits=$(od -An -tu1 -j4 -N1 "$STAGE/usr/lib/petaltime/linux/idle/petaltime-idle" | tr -d ' ')
case $arch in 386) want=1 ;; amd64|arm64) want=2 ;; *) want=$bits ;; esac
[[ $bits == "$want" ]] || { echo "petaltime-idle was built for the wrong kind of computer: run make -B idle on a system of that kind ($arch)"; exit 1; }
mkdir -p dist/packages
# (nfpm doesn't fill in ${...} everywhere, e.g. not in file paths: do it here)
sed -e "s|\${VERSION}|$VERSION|g" -e "s|\${ARCH}|$arch|g" -e "s|\${STAGE}|$STAGE|g" \
    -e "s|\${RPM_KEY_FILE}|${RPM_KEY_FILE:-}|g" -e "s|\${APK_KEY_FILE}|${APK_KEY_FILE:-}|g" \
    packaging/nfpm.yaml > "$STAGE/nfpm.yaml"
if grep -n '\${' "$STAGE/nfpm.yaml"; then echo "unfilled value in nfpm.yaml"; exit 1; fi
nfpm package --config "$STAGE/nfpm.yaml" --packager "$fmt" --target dist/packages/
ls -l dist/packages/
