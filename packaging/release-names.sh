#!/usr/bin/env bash
# Renames nfpm's package files to the names used on the Releases page:
#   petaltime_VERSION_amd64.deb / .rpm / .apk and petaltime_VERSION_arm64.deb / .rpm / .apk
# (nfpm adds the package revision, "-1" or "-r1", and each format spells the architecture its own way.)
#   packaging/release-names.sh FOLDER VERSION
set -euo pipefail
dir=${1:?folder} v=${2:?version}
for f in "$dir"/*.deb "$dir"/*.rpm "$dir"/*.apk; do
    [[ -e $f ]] || continue
    case $f in
        *amd64*|*x86_64*) arch=amd64 ;;
        *arm64*|*aarch64*) arch=arm64 ;;
        *) echo "unknown architecture: $f"; exit 1 ;;
    esac
    new="$dir/petaltime_${v}_$arch.${f##*.}"
    [[ $f == "$new" ]] || mv -v "$f" "$new"
done
