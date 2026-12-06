#!/usr/bin/env bash
# Petaltime installer for Linux. Run from the folder you cloned:   ./install.sh
# Safe to run again (e.g. after `git pull`) — it updates everything in place.
#
#   --yes            don't ask before installing packages
#   --skip-deps      don't check/install system packages
#   --deps-only      only install system packages, then stop
#   --no-shell-hook  don't time shell commands (bash/zsh/fish)
#   --no-autostart   don't start the tracker automatically at login
#
# Installed Petaltime as a package (.deb, .rpm, .apk, AUR)? Then this only sets it up for you
# (settings, shell hooks, GNOME extension, autostart): run it as  petaltime setup
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Installed by a package manager (see `make install`): the program, its packages and the
# `petaltime` command are already in place, so only the per-person steps run.
PACKAGED=""; [[ -f $DIR/.packaged ]] && PACKAGED=$(<"$DIR/.packaged")
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$DIR/src/core.py")
YES=0 SKIP_DEPS=0 DEPS_ONLY=0 HOOKS=1 AUTOSTART=1
for a in "$@"; do
    case "$a" in
        -y|--yes) YES=1 ;;
        --skip-deps) SKIP_DEPS=1 ;;
        --deps-only) DEPS_ONLY=1 ;;
        --no-shell-hook) HOOKS=0 ;;
        --no-autostart) AUTOSTART=0 ;;
        -h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $a (see --help)"; exit 1 ;;
    esac
done

B="" P="" G="" Y="" R="" N=""
if [[ -t 1 ]]; then B=$'\e[1m' P=$'\e[1;38;5;218m' G=$'\e[32m' Y=$'\e[33m' R=$'\e[31m' N=$'\e[0m'; fi
step() { echo; echo "${P}==>${N} ${B}$*${N}"; }
ok()   { echo "  ${G}✓${N} $*"; }
warn() { echo "  ${Y}!${N} $*"; }
die()  { echo "  ${R}✗${N} $*" >&2; exit 1; }
ask()  { [[ $YES == 1 ]] && return 0; local r; read -r -p "  $1 [Y/n] " r </dev/tty || return 1; [[ -z $r || $r == [yY]* ]]; }

[[ $(uname -s) == Linux ]] || die "This installer is for Linux. On Windows, download petaltime.exe from the Releases page."
[[ $EUID == 0 && $DEPS_ONLY == 0 ]] && die "Run this as your normal user, not root (it will ask for sudo when needed)."
if [[ -n $PACKAGED ]]; then
    [[ $DEPS_ONLY == 1 ]] && die "Petaltime was installed as a package, so its package manager already installed what it needs."
    SKIP_DEPS=1
fi
# The tracker runs this by itself after a package install or upgrade, and you might run it at
# the same time: take turns, so .bashrc isn't edited twice at once.
if command -v flock >/dev/null; then
    exec 9>"${XDG_RUNTIME_DIR:-/tmp}/petaltime-install-$EUID.lock" && flock 9 || true
fi

# ------------------------------------------------------------------ what are we running on?
DESKTOP="${XDG_CURRENT_DESKTOP:-${XDG_SESSION_DESKTOP:-}}"
SESSION="${XDG_SESSION_TYPE:-}"
[[ -z $SESSION && -n ${WAYLAND_DISPLAY:-} ]] && SESSION=wayland
[[ -z $SESSION && -n ${DISPLAY:-} ]] && SESSION=x11
IS_GNOME=0; [[ ${DESKTOP,,} == *gnome* || ${DESKTOP,,} == *unity* ]] && IS_GNOME=1
# The Wayland idle helper is needed on Wayland, except on GNOME (which has its own idle monitor).
NEED_IDLE_HELPER=0; [[ $SESSION != x11 && $IS_GNOME == 0 ]] && NEED_IDLE_HELPER=1
[[ $DEPS_ONLY == 1 ]] && NEED_IDLE_HELPER=1   # (CI / containers: install everything)

PM=""
for p in apt-get dnf zypper pacman xbps-install apk; do command -v $p >/dev/null && { PM=$p; break; }; done

# package names per package manager: apt dnf zypper pacman xbps apk
declare -A PKG=(
    [python3]="python3|python3|python3|python|python3|python3"
    [dbus]="python3-dbus|python3-dbus|python3-dbus-python|python-dbus|python3-dbus|py3-dbus"
    [gi]="python3-gi|python3-gobject|python3-gobject|python-gobject|python3-gobject|py3-gobject3"
    [pw-dump]="pipewire-bin|pipewire-utils|pipewire-tools|pipewire|pipewire|pipewire-tools"
    [parec]="pulseaudio-utils|pulseaudio-utils|pulseaudio-utils|libpulse|pulseaudio-utils|pulseaudio-utils"
    [cc]="gcc|gcc|gcc|gcc|gcc|gcc"
    [make]="make|make|make|make|make|make"
    [pkg-config]="pkg-config|pkgconf-pkg-config|pkgconf-pkg-config|pkgconf|pkgconf|pkgconf"
    [wayland-scanner]="libwayland-bin|wayland-devel|wayland-devel|wayland|wayland-devel|wayland-dev"
    [wayland-client]="libwayland-dev|wayland-devel|wayland-devel|wayland|wayland-devel|wayland-dev"
    [zip]="zip|zip|zip|zip|zip|zip"
    [xss]="libxss1|libXScrnSaver|libXss1|libxss|libXScrnSaver|libxscrnsaver"
)
pkg_for() {
    local i; case $PM in apt-get) i=1;; dnf) i=2;; zypper) i=3;; pacman) i=4;; xbps-install) i=5;; apk) i=6;; *) return 1;; esac
    cut -d'|' -f$i <<<"${PKG[$1]}"
}

# ------------------------------------------------------------------ 1. dependencies
if [[ $SKIP_DEPS == 0 ]]; then
    step "Checking what's needed"
    missing=()
    need() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else warn "$1 — missing"; missing+=("$3"); fi; }
    need "Python 3.9+"                 'python3 -c "import sys; assert sys.version_info >= (3, 9)"' python3
    need "Python D-Bus module"         'python3 -c "import dbus"' dbus
    need "Python GObject module"       'python3 -c "from gi.repository import GLib"' gi
    if pgrep -x pipewire >/dev/null 2>&1 || [[ $DEPS_ONLY == 1 ]]; then
        need "pw-dump (PipeWire tools)" 'command -v pw-dump' pw-dump
    fi
    need "parec (sound level check)"   'command -v parec' parec
    if [[ $NEED_IDLE_HELPER == 1 ]]; then
        need "C compiler"              'command -v cc || command -v gcc' cc
        need "make"                    'command -v make' make
        need "pkg-config"              'command -v pkg-config || command -v pkgconf' pkg-config
        need "wayland-scanner"         'command -v wayland-scanner' wayland-scanner
        need "Wayland client library"  'pkg-config --exists wayland-client' wayland-client
    fi
    if [[ $SESSION == x11 || $DEPS_ONLY == 1 ]]; then
        need "X11 screensaver library" 'python3 -c "import ctypes.util as u; assert u.find_library(\"Xss\")"' xss
    fi
    need "zip (packs the browser extension)" 'command -v zip' zip

    if (( ${#missing[@]} )); then
        if [[ -z $PM ]]; then
            die "Couldn't find a package manager I know (apt, dnf, zypper, pacman, xbps, apk). Install the missing items above yourself, then run ./install.sh again."
        fi
        pkgs=(); for m in "${missing[@]}"; do pkgs+=("$(pkg_for "$m")"); done
        mapfile -t pkgs < <(printf '%s\n' "${pkgs[@]}" | sort -u)
        SUDO=(); [[ $EUID != 0 ]] && SUDO=(sudo)
        pre=()
        case $PM in
            apt-get) cmd=("${SUDO[@]}" apt-get install -y "${pkgs[@]}"); pre=("${SUDO[@]}" apt-get update) ;;
            dnf) cmd=("${SUDO[@]}" dnf install -y "${pkgs[@]}") ;;
            zypper) cmd=("${SUDO[@]}" zypper --non-interactive install "${pkgs[@]}") ;;
            pacman) cmd=("${SUDO[@]}" pacman -S --needed --noconfirm "${pkgs[@]}") ;;
            xbps-install) cmd=("${SUDO[@]}" xbps-install -Sy "${pkgs[@]}") ;;
            apk) cmd=("${SUDO[@]}" apk add "${pkgs[@]}") ;;
        esac
        echo
        echo "  To install them I'll run:  ${B}${cmd[*]}${N}"
        if ask "Install now?"; then
            (( ${#pre[@]} )) && "${pre[@]}"
            "${cmd[@]}"
        else
            die "Install those packages, then run ./install.sh again."
        fi
    fi
fi
[[ $DEPS_ONLY == 1 ]] && { ok "dependencies installed"; exit 0; }

# ------------------------------------------------------------------ 2. build
cd "$DIR"
if [[ -z $PACKAGED ]]; then
    step "Building"
    if [[ $NEED_IDLE_HELPER == 1 ]]; then
        make -s idle && ok "Wayland idle helper (linux/idle/petaltime-idle)"
    fi
    make -s extensions && ok "browser extensions (dist/petaltime-firefox.xpi, dist/petaltime-chromium.zip)"
fi

# ------------------------------------------------------------------ moving from Screentime
# Petaltime used to be called Screentime. Stop the old tracker and carry everything over.
BIN="$HOME/.local/bin"
XCONF="${XDG_CONFIG_HOME:-$HOME/.config}"
XDATA="${XDG_DATA_HOME:-$HOME/.local/share}"
OLD_UNIT="$XCONF/systemd/user/screentimed.service"
HAD_SCREENTIME=0
if [[ -f $OLD_UNIT || -e $BIN/screentime || -d $XDATA/screentime || -f $XCONF/autostart/screentimed.desktop ]]; then
    step "Moving from Screentime (the old name)"
    HAD_SCREENTIME=1
    if [[ -f $OLD_UNIT ]]; then
        systemctl --user disable --now screentimed.service >/dev/null 2>&1 || true
        rm -f "$OLD_UNIT"
        systemctl --user daemon-reload >/dev/null 2>&1 || true
    fi
    rm -f "$XCONF/autostart/screentimed.desktop"
    pkill -f "/src/screentimed.py" 2>/dev/null || true
    for pair in "$XDATA/screentime:$XDATA/petaltime" "$XCONF/screentime:$XCONF/petaltime"; do
        old=${pair%%:*} new=${pair#*:}
        # (never move a folder that holds the program itself)
        if [[ -d $old && ! -L $old && ! -e $new && ! -e $old/src/core.py ]]; then
            mv "$old" "$new" && ok "moved $old → $new"
        fi
    done
    for suffix in "" -wal -shm; do
        if [[ -f $XDATA/petaltime/screentime.db$suffix && ! -e $XDATA/petaltime/petaltime.db$suffix ]]; then
            mv "$XDATA/petaltime/screentime.db$suffix" "$XDATA/petaltime/petaltime.db$suffix"
        fi
    done
    # Terminals that are already open keep writing to the old folder until they're closed: point it at the new one.
    if [[ -n ${XDG_RUNTIME_DIR:-} && -d $XDG_RUNTIME_DIR/screentime && ! -L $XDG_RUNTIME_DIR/screentime ]]; then
        mkdir -p "$XDG_RUNTIME_DIR/petaltime"
        cp -a "$XDG_RUNTIME_DIR/screentime/." "$XDG_RUNTIME_DIR/petaltime/" 2>/dev/null || true
        rm -rf "$XDG_RUNTIME_DIR/screentime"
        ln -s petaltime "$XDG_RUNTIME_DIR/screentime"
    fi
    for f in "$HOME/.bashrc" "$HOME/.zshrc"; do
        if [[ -f $f ]]; then
            sed -i -e '/# >>> screentime >>>/,/# <<< screentime <<</d' \
                   -e '/# >>> screentime path >>>/,/# <<< screentime path <<</d' "$f"
        fi
    done
    rm -f "$XCONF/fish/conf.d/screentime.fish" "$XCONF/fish/conf.d/screentime-path.fish"
    old_dl=$(xdg-user-dir DOWNLOAD 2>/dev/null || true)
    rm -f "${old_dl:-$HOME/Downloads}/screentime-firefox.xpi" "$HOME/Downloads/screentime-firefox.xpi"   # (old installer's copy)
    ok "your tracked time and settings come along; the old 'screentime' command keeps working too"
fi
# The project moved to github.com/fugaiii/petaltime (the old address redirects, but use the new one).
if [[ -d $DIR/.git ]] && command -v git >/dev/null; then
    url=$(git -C "$DIR" remote get-url origin 2>/dev/null || true)
    if [[ $url == *fugaiii/screentime* ]]; then
        git -C "$DIR" remote set-url origin "${url/fugaiii\/screentime/fugaiii/petaltime}" || true
    fi
fi

# ------------------------------------------------------------------ 3. command + config
if [[ -n $PACKAGED ]]; then
    step "Setting Petaltime up for you (it was installed as a package: $PACKAGED)"
    if [[ $HAD_SCREENTIME == 1 ]]; then
        mkdir -p "$BIN" && ln -sfn "$DIR/src/petaltime_cli.py" "$BIN/screentime"   # old name, for habits and scripts
    fi
else
step "Installing the petaltime command"
mkdir -p "$BIN"
chmod +x "$DIR/src/petaltime_cli.py" "$DIR/src/petaltimed.py"
ln -sfn "$DIR/src/petaltime_cli.py" "$BIN/petaltime"
ln -sfn "$DIR/src/petaltime_cli.py" "$BIN/petal"
ok "$BIN/petaltime (and the short version: petal)"
if [[ $HAD_SCREENTIME == 1 ]]; then
    ln -sfn "$DIR/src/petaltime_cli.py" "$BIN/screentime"   # old name, for habits and scripts
fi
# Many distros only add ~/.local/bin to PATH if it existed when you logged in, so a fresh
# install wouldn't find `petaltime` until the next login. Add it to the shells' startup files.
path_block() {  # file
    [[ -f $1 ]] || return 0
    sed -i '/# >>> petaltime path >>>/,/# <<< petaltime path <<</d' "$1"
    # shellcheck disable=SC2016
    printf '\n# >>> petaltime path >>>\ncase ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH" ;; esac\n# <<< petaltime path <<<\n' >> "$1"
}
path_block "$HOME/.bashrc"
command -v zsh >/dev/null && { touch "$HOME/.zshrc"; path_block "$HOME/.zshrc"; }
if command -v fish >/dev/null; then
    mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/fish/conf.d"
    echo 'fish_add_path -g $HOME/.local/bin' > "${XDG_CONFIG_HOME:-$HOME/.config}/fish/conf.d/petaltime-path.fish"
fi
case ":$PATH:" in *":$BIN:"*) ;; *) warn "open a new terminal to use the petaltime command (or run $BIN/petaltime)" ;; esac
fi

CONF_DIR="$XCONF/petaltime"
mkdir -p "$CONF_DIR"
if [[ -L $CONF_DIR/apps.conf ]]; then          # older versions linked it into the repo
    cp --remove-destination "$(readlink -f "$CONF_DIR/apps.conf")" "$CONF_DIR/apps.conf" 2>/dev/null || rm -f "$CONF_DIR/apps.conf"
fi
if [[ ! -e $CONF_DIR/apps.conf ]]; then
    cp "$DIR/src/apps.default.conf" "$CONF_DIR/apps.conf"
    ok "app rules: $CONF_DIR/apps.conf (new)"
else
    ok "app rules: $CONF_DIR/apps.conf (kept yours)"
fi

# ------------------------------------------------------------------ 4. GNOME extension
if [[ $IS_GNOME == 1 ]] || command -v gnome-shell >/dev/null; then
    step "GNOME Shell extension (lets petaltime see the focused window)"
    UUID="screentime@fugaiii.github.io"
    EXT="${XDG_DATA_HOME:-$HOME/.local/share}/gnome-shell/extensions/$UUID"
    ver=$(gnome-shell --version 2>/dev/null | grep -oE '[0-9]+' | head -1 || echo 45)
    src="$DIR/linux/gnome-extension"; (( ${ver:-45} < 45 )) && src="$DIR/linux/gnome-extension-legacy"
    mkdir -p "$EXT"
    cp "$src/extension.js" "$src/metadata.json" "$EXT/"
    ok "installed for GNOME ${ver:-?} in $EXT"
    if gnome-extensions enable "$UUID" 2>/dev/null; then
        ok "enabled"
    else
        warn "GNOME only notices new extensions after you log out and back in. Then run:  gnome-extensions enable $UUID"
    fi
fi

# ------------------------------------------------------------------ 5. shell hooks
if [[ $HOOKS == 1 ]]; then
    step "Timing shell commands"
    add_block() {  # file, line
        local f=$1 line=$2
        [[ -f $f ]] || return 1
        sed -i '/# >>> petaltime >>>/,/# <<< petaltime <<</d' "$f"
        printf '\n# >>> petaltime >>>\n%s\n# <<< petaltime <<<\n' "$line" >> "$f"
    }
    add_block "$HOME/.bashrc" "[ -f \"$DIR/linux/shell/hook.bash\" ] && . \"$DIR/linux/shell/hook.bash\"" \
        && ok "bash (~/.bashrc)" || warn "no ~/.bashrc, skipped bash"
    if command -v zsh >/dev/null; then
        touch "$HOME/.zshrc"
        add_block "$HOME/.zshrc" "[ -f \"$DIR/linux/shell/hook.zsh\" ] && . \"$DIR/linux/shell/hook.zsh\"" && ok "zsh (~/.zshrc)"
    fi
    if command -v fish >/dev/null; then
        FISH_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/fish/conf.d"
        mkdir -p "$FISH_DIR"
        ln -sfn "$DIR/linux/shell/hook.fish" "$FISH_DIR/petaltime.fish" && ok "fish ($FISH_DIR/petaltime.fish)"
    fi
    echo "  New terminals will time commands. (Commands starting with a space are never logged.)"
fi

# ------------------------------------------------------------------ 6. start at login
step "Starting the tracker"
PY="$(command -v python3)"
if [[ $AUTOSTART == 1 && -n $PACKAGED ]] && systemctl --user show-environment >/dev/null 2>&1; then
    # The package put petaltimed.service in /usr/lib/systemd/user and switched it on for everyone.
    systemctl --user daemon-reload
    systemctl --user enable petaltimed.service >/dev/null 2>&1 || true
    systemctl --user restart petaltimed.service
    sleep 2
    if systemctl --user is-active --quiet petaltimed.service; then
        ok "running, and starts automatically when you log in (systemd user service)"
    else
        warn "it didn't start. See:  journalctl --user -u petaltimed -n 30"
    fi
elif [[ $AUTOSTART == 1 && -n $PACKAGED ]]; then
    # (Alpine and other systems without systemd: the package added /etc/xdg/autostart/petaltimed.desktop.)
    pkill -f "$DIR/src/petaltimed.py" 2>/dev/null || true
    nohup "$PY" "$DIR/src/petaltimed.py" >/dev/null 2>&1 &
    ok "running, and starts at login via /etc/xdg/autostart/petaltimed.desktop"
    warn "Window managers like Sway/Hyprland ignore that folder: add  exec $PY $DIR/src/petaltimed.py  to your config."
elif [[ $AUTOSTART == 1 ]] && systemctl --user show-environment >/dev/null 2>&1; then
    UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
    mkdir -p "$UNIT_DIR"
    systemctl --user disable petaltimed.service >/dev/null 2>&1 || true
    rm -f "$UNIT_DIR/petaltimed.service"  # (older versions linked it into the repo)
    sed -e "s|@PYTHON@|$PY|" -e "s|@DIR@|$DIR|" "$DIR/linux/petaltimed.service" > "$UNIT_DIR/petaltimed.service"
    systemctl --user daemon-reload
    systemctl --user enable petaltimed.service >/dev/null 2>&1
    systemctl --user restart petaltimed.service
    sleep 2
    if systemctl --user is-active --quiet petaltimed.service; then
        ok "running, and starts automatically when you log in (systemd user service)"
    else
        warn "it didn't start. See:  journalctl --user -u petaltimed -n 30"
    fi
elif [[ $AUTOSTART == 1 ]]; then
    AUTO="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
    mkdir -p "$AUTO"
    cat > "$AUTO/petaltimed.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Petaltime tracker
Exec=$PY $DIR/src/petaltimed.py
X-GNOME-Autostart-enabled=true
NoDisplay=true
EOF
    pkill -f "$DIR/src/petaltimed.py" 2>/dev/null || true
    nohup "$PY" "$DIR/src/petaltimed.py" >/dev/null 2>&1 &
    ok "running, and starts at login via $AUTO/petaltimed.desktop"
    warn "Window managers like Sway/Hyprland ignore that folder: add  exec $PY $DIR/src/petaltimed.py  to your config."
else
    ok "skipped (start it yourself with: $PY $DIR/src/petaltimed.py)"
fi

# ------------------------------------------------------------------ done
# Put the Firefox/Zen extension in Downloads: browsers installed as Flatpak or Snap can only open
# files from there, and it's where people look first.
DL=$(xdg-user-dir DOWNLOAD 2>/dev/null || true)
[[ -n $DL && $DL != "$HOME" ]] || DL="$HOME/Downloads"
XPI="$DIR/dist/petaltime-firefox.xpi"
# (A package sets itself up again after every upgrade: only put the file there the first time.)
FIRST=1; [[ -n $PACKAGED && -f $CONF_DIR/.setup-version ]] && FIRST=0
if [[ $FIRST == 1 && -f $XPI ]] && mkdir -p "$DL" 2>/dev/null && cp "$XPI" "$DL/petaltime-firefox.xpi" 2>/dev/null; then
    XPI="$DL/petaltime-firefox.xpi"
fi

echo "$VERSION" > "$CONF_DIR/.setup-version"   # (a package install sets itself up again when this changes)

step "Done!"
cat <<EOF
  ${B}petaltime${N}             live view in the terminal
  ${B}petaltime status${N}      check what's being tracked
  ${B}http://127.0.0.1:7777${N}  web dashboard

  To count ${B}websites with sound${N}, add the browser extension (steps in the README):
    Firefox / Zen / LibreWolf:  ${B}$XPI${N}
                                (you can delete this file once it's added)
    Chrome / Brave / Edge:      Developer mode → Load unpacked → choose the folder
                                ${B}$DIR/dist/chromium${N}
EOF
[[ $IS_GNOME == 1 ]] && echo "  ${Y}GNOME:${N} log out and back in once so the extension starts."
exit 0
