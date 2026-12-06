#!/bin/sh
# CI: downloads nfpm (the tool that makes the .deb/.rpm/.apk files) and checks it wasn't tampered with.
#   packaging/install-nfpm.sh x86_64|arm64
set -eu
v=${NFPM_VERSION:-2.49.0}
case $1 in
    x86_64) sum=2afaa5ffb5e3493402e31e7c67a5a1fb42133e3f66fc315ca0051934125561c7 ;;
    arm64)  sum=d4eee71839e92c68cbd3b101640bad32d2856fc551acae0635be9118e48c9d9c ;;
    *) echo "unknown architecture: $1"; exit 1 ;;
esac
[ "$v" = 2.49.0 ] || { echo "update the checksums in $0 for nfpm $v"; exit 1; }
curl -fsSL -o /tmp/nfpm.tgz "https://github.com/goreleaser/nfpm/releases/download/v$v/nfpm_${v}_Linux_$1.tar.gz"
echo "$sum  /tmp/nfpm.tgz" | sha256sum -c -
tar -xzf /tmp/nfpm.tgz -C /usr/local/bin nfpm
rm /tmp/nfpm.tgz
nfpm --version | head -1
