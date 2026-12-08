#!/usr/bin/env bash
# Renames nfpm's package files to the names used on the Releases page, for example for version 3.3.2:
#   petaltime_v3-3-2-by-fugaiii.amd64.deb / .rpm / .apk, and the same with arm64 and i386 (no .rpm)
# Software centres like KDE's Discover show a downloaded file by its name up to the first dot. So the version
# is written with dashes and the architecture comes after a dot: people see "petaltime_v3-3-2-by-fugaiii".
#   packaging/release-names.sh FOLDER VERSION
set -euo pipefail
dir=${1:?folder} v=${2:?version}
for f in "$dir"/*.deb "$dir"/*.rpm "$dir"/*.apk; do
    [[ -e $f ]] || continue
    case ${f##*/} in
        *amd64*|*x86_64*) arch=amd64 ;;
        *arm64*|*aarch64*) arch=arm64 ;;
        *i386*|*_x86.apk) arch=i386 ;;
        *) echo "unknown architecture: $f"; exit 1 ;;
    esac
    new="$dir/petaltime_v${v//./-}-by-fugaiii.$arch.${f##*.}"
    [[ $f == "$new" ]] || mv -v "$f" "$new"
done
