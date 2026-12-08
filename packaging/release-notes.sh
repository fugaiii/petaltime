#!/usr/bin/env bash
# Prints the text for a release page: what's new in that version (from CHANGELOG.md), then a link to the README's list of downloads.
#   packaging/release-notes.sh VERSION [FILE WITH THE REST]
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
version=${1#v}
news=$(awk -v want="## $version" '/^## / { on = ($0 == want); next } on' "$root/CHANGELOG.md")
if [[ -z ${news//[[:space:]]/} ]]; then
    echo "CHANGELOG.md has nothing about version $version: add a \"## $version\" part first" >&2
    exit 1
fi
printf "## What's new\n%s\n\n" "$news"
cat "${2:-$root/.github/release-notes.md}"
