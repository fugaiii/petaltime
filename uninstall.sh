#!/usr/bin/env bash
# Removes Petaltime from this computer completely: the tracker, the `petaltime` command,
# shell hooks, the GNOME extension, all tracked data and settings, and this folder itself.
#
#   ./uninstall.sh              asks first, then removes everything
#   ./uninstall.sh --yes        don't ask
#   ./uninstall.sh --keep-data  keep your tracked data and settings (for reinstalling later)
#
# Not removed: the browser extension (remove it in your browser's add-ons page) and system
# packages such as python3-dbus (other programs may use them).
#
# Installed Petaltime as a package? This removes your part (data, settings, shell hooks...);
# then remove the package itself, e.g.  sudo apt remove petaltime
set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
YES=0 KEEP=0
for a in "$@"; do
    case "$a" in
        -y|--yes) YES=1 ;;
        --keep-data) KEEP=1 ;;
        --purge) ;;   # (older option name; removing everything is now the default)
        -h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $a (see --help)"; exit 1 ;;
    esac
done

CONF="${XDG_CONFIG_HOME:-$HOME/.config}"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
RUNTIME="${XDG_RUNTIME_DIR:-/tmp/petaltime-$(id -u)}/petaltime"
UNIT="$CONF/systemd/user/petaltimed.service"
UUID="screentime@fugaiii.github.io"

# Only delete the program folder if it really is a Petaltime folder (never $HOME or /),
# and never one a package manager installed (that one goes with the package).
PACKAGED=""; [[ -f $DIR/.packaged ]] && PACKAGED=$(<"$DIR/.packaged")
case $PACKAGED in
    "") REMOVE_PKG="" ;;
    rpm) REMOVE_PKG="sudo dnf remove petaltime   (openSUSE: sudo zypper remove petaltime)" ;;
    apk) REMOVE_PKG="doas apk del petaltime" ;;
    arch) REMOVE_PKG="sudo pacman -Rs petaltime" ;;
    *) REMOVE_PKG="sudo apt remove petaltime" ;;
esac
OWN_DIR=0
[[ -z $PACKAGED && -f $DIR/src/petaltimed.py && -f $DIR/install.sh && $DIR != "$HOME" && $DIR != / ]] && OWN_DIR=1

echo "This removes Petaltime completely:"
echo "  • the tracker and its autostart, the petaltime command, shell hooks, GNOME extension"
if [[ $KEEP == 0 ]]; then
    echo "  • ALL your tracked screen time and settings ($DATA/petaltime, $CONF/petaltime)"
fi
[[ $OWN_DIR == 1 ]] && echo "  • this folder: $DIR"
[[ -n $REMOVE_PKG ]] && echo "  (Petaltime itself is a package: remove it afterwards with  $REMOVE_PKG)"
if [[ $YES == 0 ]]; then
    read -r -p "Continue? [y/N] " r </dev/tty || r=""
    [[ $r == [yY]* ]] || { echo "Nothing removed."; exit 0; }
fi
echo

# 1. Stop the tracker (only if it's this copy's tracker).
if [[ -n $PACKAGED ]]; then
    systemctl --user disable --now petaltimed.service >/dev/null 2>&1
elif [[ -f $UNIT ]] && grep -qF "$DIR/" "$UNIT"; then
    systemctl --user disable --now petaltimed.service >/dev/null 2>&1
    rm -f "$UNIT"
    systemctl --user daemon-reload >/dev/null 2>&1
fi
if [[ -f $CONF/autostart/petaltimed.desktop ]] && grep -qF "$DIR/" "$CONF/autostart/petaltimed.desktop"; then
    rm -f "$CONF/autostart/petaltimed.desktop"
fi
pkill -f "$DIR/src/petaltimed.py" 2>/dev/null
echo "✓ tracker stopped and removed from autostart"

# 2. Unload the KWin script from the running KWin (KDE only).
if [[ -f $RUNTIME/kwin-script-name ]]; then
    name=$(<"$RUNTIME/kwin-script-name")
    busctl --user call org.kde.KWin /Scripting org.kde.kwin.Scripting unloadScript s "$name" >/dev/null 2>&1 \
        || gdbus call --session --dest org.kde.KWin --object-path /Scripting \
               --method org.kde.kwin.Scripting.unloadScript "$name" >/dev/null 2>&1
fi
rm -rf "$RUNTIME"
[[ -L ${RUNTIME%/*}/screentime ]] && rm -f "${RUNTIME%/*}/screentime"   # (left from the move from Screentime)

# 3. The commands (petaltime, petal, and the old name screentime).
for c in petaltime petal screentime; do
    if [[ $(readlink -f "$HOME/.local/bin/$c" 2>/dev/null) == "$DIR/src/petaltime_cli.py" ]]; then
        rm -f "$HOME/.local/bin/$c"
    fi
done
[[ -z $PACKAGED ]] && echo "✓ petaltime command removed"

# 4. Shell hooks and PATH lines.
for f in "$HOME/.bashrc" "$HOME/.zshrc"; do
    [[ -f $f ]] && sed -i -e '/# >>> petaltime >>>/,/# <<< petaltime <<</d' \
                          -e '/# >>> petaltime path >>>/,/# <<< petaltime path <<</d' \
                          -e '/# >>> screentime >>>/,/# <<< screentime <<</d' \
                          -e '/# >>> screentime path >>>/,/# <<< screentime path <<</d' "$f"
done
rm -f "$CONF/fish/conf.d/petaltime.fish" "$CONF/fish/conf.d/petaltime-path.fish" \
      "$CONF/fish/conf.d/screentime.fish" "$CONF/fish/conf.d/screentime-path.fish"
echo "✓ shell hooks removed (open a new terminal)"

# 5. GNOME extension.
if [[ -d $DATA/gnome-shell/extensions/$UUID ]]; then
    gnome-extensions uninstall "$UUID" >/dev/null 2>&1 || {
        gnome-extensions disable "$UUID" >/dev/null 2>&1
        rm -rf "$DATA/gnome-shell/extensions/$UUID"
    }
    echo "✓ GNOME extension removed"
fi

# The extension copy the installer put in Downloads (only if it's still the same file).
DL=$(xdg-user-dir DOWNLOAD 2>/dev/null || true)
[[ -n $DL && $DL != "$HOME" ]] || DL="$HOME/Downloads"
if [[ -f $DL/petaltime-firefox.xpi && -f $DIR/dist/petaltime-firefox.xpi ]] \
   && cmp -s "$DL/petaltime-firefox.xpi" "$DIR/dist/petaltime-firefox.xpi"; then
    rm -f "$DL/petaltime-firefox.xpi"
fi

# 6. Data and settings.
if [[ $KEEP == 0 ]]; then
    rm -rf "$DATA/petaltime" "$CONF/petaltime"
    echo "✓ tracked data and settings deleted"
else
    echo "  kept your data ($DATA/petaltime) and settings ($CONF/petaltime)"
    rm -f "$CONF/petaltime/.setup-version"   # (so a reinstalled package sets itself up again)
fi

echo
echo "Last step: remove the browser extension from your browser's add-ons page, if you added it."
if [[ -n $REMOVE_PKG ]]; then
    echo "And remove the Petaltime package:  $REMOVE_PKG"
    echo "(Until then, the tracker starts again the next time you log in.)"
fi

# 7. This folder, including this script (last: bash has already read what it needs).
if [[ $OWN_DIR == 1 ]]; then
    cd / && rm -rf "$DIR"
    echo "✓ removed $DIR"
fi
exit 0
