#!/bin/sh
# CI: installs a Petaltime package in a fresh container, sets it up for a normal user, checks it,
# then removes it.   packaging/test-package.sh FILE.deb|.rpm|.apk   (or "installed" for the AUR test)
set -eu
pkg=$1
case $pkg in installed|/*|./*) ;; *) pkg=./$pkg ;; esac   # (apt and dnf want a path, not a name)
# tools for the test itself (minimal containers lack them)
if command -v dnf >/dev/null; then dnf install -y -q shadow-utils util-linux; fi
if command -v zypper >/dev/null; then zypper --non-interactive install shadow util-linux; fi
case $pkg in
    *.deb) apt-get update -q && apt-get install -y -q "$pkg" ;;
    *.rpm) if command -v zypper >/dev/null; then
               zypper --non-interactive --no-gpg-checks install --allow-unsigned-rpm "$pkg"
           else dnf install -y "$pkg"; fi ;;
    *.apk) apk add --allow-untrusted "$pkg" bash ;;
    installed) ;;
esac

# Run a command as the test user, in their home folder.
as_tester() {
    if command -v runuser >/dev/null; then runuser -l tester -c "$1"; else su - tester -c "$1"; fi
}

echo "--- files"
test -x /usr/lib/petaltime/linux/idle/petaltime-idle
test -f /usr/lib/petaltime/.packaged
test -f /usr/lib/petaltime/dist/petaltime-firefox.xpi
if command -v ldd >/dev/null && ldd /usr/lib/petaltime/linux/idle/petaltime-idle | grep 'not found'; then exit 1; fi
if [ -d /usr/lib/systemd/user ]; then test -f /usr/lib/systemd/user/petaltimed.service; fi
python3 /usr/lib/petaltime/src/petaltimed.py --version

echo "--- setting up for a normal user"
if command -v useradd >/dev/null; then useradd -m tester; else adduser -D tester; fi
as_tester 'cd ~ && touch .bashrc && petaltime --version && petaltime setup --yes --no-autostart'
as_tester 'grep -q "/usr/lib/petaltime/linux/shell/hook.bash" ~/.bashrc'
as_tester 'test -f ~/.config/petaltime/apps.conf && test -f ~/.config/petaltime/.setup-version'
as_tester 'test ! -e ~/Downloads/petaltime-firefox.xpi'   # (nobody chose a browser yet)
as_tester 'petaltime browser chromium | grep /usr/lib/petaltime/dist/chromium && test ! -e ~/Downloads/petaltime-firefox.xpi'
as_tester 'petaltime browser firefox && test -f ~/Downloads/petaltime-firefox.xpi'
as_tester 'petaltime update' | tee /tmp/update.txt
grep -q "installed as a package" /tmp/update.txt
as_tester 'petaltime today'   # (no tracker running: reads the database directly)

echo "--- uninstalling"
as_tester '/usr/lib/petaltime/uninstall.sh --yes'
if as_tester 'grep -q petaltime ~/.bashrc'; then echo "hooks left in .bashrc"; exit 1; fi
case $pkg in
    *.deb) apt-get remove -y -q petaltime ;;
    *.rpm) if command -v zypper >/dev/null; then zypper --non-interactive remove petaltime; else dnf remove -y petaltime; fi ;;
    *.apk) apk del petaltime ;;
    installed) pacman -R --noconfirm petaltime ;;
esac
test ! -e /usr/lib/petaltime/src/core.py
test ! -e /usr/bin/petaltime
echo "--- all good"
