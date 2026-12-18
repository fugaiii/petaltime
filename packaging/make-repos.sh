#!/usr/bin/env bash
# Builds the apt, dnf/zypper and apk repositories that GitHub Pages serves at
# https://fugaiii.github.io/petaltime/, from the packages in one folder:
#   packaging/make-repos.sh PACKAGES_DIR SITE_DIR
# Needs apt-ftparchive (apt-utils), createrepo_c, docker (for Alpine's index), the GPG signing
# key in gpg's keyring (GPG_KEY_ID) and the Alpine signing key in a file (APK_KEY_FILE).
# (CI tries it out with throwaway keys: their public halves go in PUBLIC_GPG_KEY and PUBLIC_APK_KEY.)
set -euo pipefail
pkgs=$(realpath "${1:?packages folder}")
mkdir -p "${2:?site folder}"
site=$(realpath "$2")
here=$(cd "$(dirname "$0")" && pwd)
: "${GPG_KEY_ID:?}" "${APK_KEY_FILE:?}"
sign() { gpg --batch --yes --local-user "$GPG_KEY_ID" "$@"; }
have() { compgen -G "$pkgs/$1" >/dev/null; }

# Start page and keys
cp "$here"/site/* "$here/../src/OFL-GoogleSans.txt" "$here/../assets/banner.png" "$site/"
for picture in dashboard:screenshot-dashboard dashboard-light:screenshot-dashboard-light \
    recap:screenshot-recap recap-light:screenshot-recap-light terminal:screenshot-terminal-week; do
    cp "$here/../assets/${picture#*:}.png" "$site/${picture%%:*}.png"
done
cp "${PUBLIC_GPG_KEY:-$here/keys/petaltime.asc}" "$site/petaltime.asc"
cp "${PUBLIC_APK_KEY:-$here/keys/petaltime.rsa.pub}" "$site/petaltime.rsa.pub"
gpg --dearmor < "$site/petaltime.asc" > "$site/petaltime.gpg"

# The Firefox extension, and the list Firefox checks for newer versions of it ("update_url" in its manifest)
xpi=$here/../extension/petaltime-firefox.xpi
cp "$xpi" "$site/"
python3 - "$xpi" > "$site/firefox-updates.json" <<'EOF'
import hashlib, json, sys, zipfile
manifest = json.loads(zipfile.ZipFile(sys.argv[1]).read("manifest.json"))
gecko = manifest["browser_specific_settings"]["gecko"]
with open(sys.argv[1], "rb") as f:
    digest = hashlib.sha256(f.read()).hexdigest()
print(json.dumps({"addons": {gecko["id"]: {"updates": [{
    "version": manifest["version"],
    "update_link": "https://fugaiii.github.io/petaltime/petaltime-firefox.xpi",
    "update_hash": "sha256:" + digest,
    "applications": {"gecko": {"strict_min_version": gecko["strict_min_version"]}}}]}}}, indent=2))
EOF

# apt (Debian, Ubuntu, Mint, Pop!_OS...)
if have '*.deb'; then
mkdir -p "$site/deb/pool"
# apt-ftparchive only finds files called NAME_VERSION_ARCH.deb, but the release has friendlier names
# (see release-names.sh): take the version and architecture from inside the package.
for f in "$pkgs"/*.deb; do
    v=$(dpkg-deb -f "$f" Version) a=$(dpkg-deb -f "$f" Architecture)
    cp "$f" "$site/deb/pool/petaltime_${v}_$a.deb"
done
cd "$site/deb"
# (i386 is also there for 64-bit PCs with 32-bit packages switched on, e.g. for Steam: without it,
# every `apt update` says that this source "doesn't support architecture 'i386'".)
for arch in amd64 arm64 i386; do
    mkdir -p "dists/stable/main/binary-$arch"
    apt-ftparchive --arch "$arch" packages pool > "dists/stable/main/binary-$arch/Packages"
    gzip -9kf "dists/stable/main/binary-$arch/Packages"
done
cd dists/stable
apt-ftparchive -o APT::FTPArchive::Release::Origin=Petaltime -o APT::FTPArchive::Release::Label=Petaltime \
    -o APT::FTPArchive::Release::Suite=stable -o APT::FTPArchive::Release::Codename=stable \
    -o APT::FTPArchive::Release::Architectures="amd64 arm64 i386" -o APT::FTPArchive::Release::Components=main \
    release . > ../Release.new   # (written outside, so it doesn't list itself)
mv ../Release.new Release
sign --clearsign -o InRelease Release
sign --armor --detach-sign -o Release.gpg Release
fi

# dnf / zypper (Fedora, openSUSE...)
if have '*.rpm'; then
mkdir -p "$site/rpm"
cp "$pkgs"/*.rpm "$site/rpm/"
createrepo_c --quiet "$site/rpm"
sign --armor --detach-sign -o "$site/rpm/repodata/repomd.xml.asc" "$site/rpm/repodata/repomd.xml"
fi

# apk (Alpine)
arches=""
for arch in x86_64 aarch64 x86; do
    case $arch in
        x86_64)  have '*amd64.apk' || have '*x86_64*.apk' || continue ;;
        aarch64) have '*arm64.apk' || have '*aarch64*.apk' || continue ;;
        x86)     have '*i386.apk' || have '*_x86.apk' || continue ;;
    esac
    mkdir -p "$site/alpine/$arch"
    # apk looks for NAME-VERSION-rN.apk, but the files have friendlier names (see release-names.sh):
    # take the version from inside the package.
    for f in "$pkgs"/*.apk; do
        case ${f##*/} in
            *amd64*|*x86_64*) a=x86_64 ;;
            *arm64*|*aarch64*) a=aarch64 ;;
            *i386*|*_x86.apk) a=x86 ;;
            *) continue ;;
        esac
        [[ $a == "$arch" ]] || continue
        v=$(tar -xzOf "$f" --ignore-zeros --warning=no-unknown-keyword .PKGINFO | sed -n 's/^pkgver = //p')
        [[ -n $v ]] || { echo "no version in $f"; exit 1; }
        cp "$f" "$site/alpine/$arch/petaltime-$v.apk"
    done
    arches="$arches $arch"
done
[[ -n $arches ]] && docker run --rm -v "$site/alpine:/repo" -v "$(realpath "$APK_KEY_FILE"):/keys/petaltime.rsa:ro" alpine:3.21 sh -euc '
    apk add -q abuild
    for arch in '"$arches"'; do
        cd /repo/$arch
        apk index --quiet --allow-untrusted --rewrite-arch $arch -o APKINDEX.tar.gz *.apk
        abuild-sign -q -k /keys/petaltime.rsa APKINDEX.tar.gz
    done
    chown -R '"$(id -u):$(id -g)"' /repo'
find "$site" -type f | sort
