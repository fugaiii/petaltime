#!/usr/bin/env bash
# Screentime installer for Linux. Run from the folder you cloned:   ./install.sh
# Safe to run again (e.g. after `git pull`) — it updates everything in place.
#
#   --yes            don't ask before installing packages
#   --skip-deps      don't check/install system packages
#   --deps-only      only install system packages, then stop
#   --no-shell-hook  don't time shell commands (bash/zsh/fish)
#   --no-autostart   don't start the tracker automatically at login
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
YES=0 SKIP_DEPS=0 DEPS_ONLY=0 HOOKS=1 AUTOSTART=1
for a in "$@"; do
    case "$a" in
        -y|--yes) YES=1 ;;
        --skip-deps) SKIP_DEPS=1 ;;
        --deps-only) DEPS_ONLY=1 ;;
        --no-shell-hook) HOOKS=0 ;;
        --no-autostart) AUTOSTART=0 ;;
        -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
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

[[ $(uname -s) == Linux ]] || die "This installer is for Linux. On Windows, download screentime.exe from the Releases page."
[[ $EUID == 0 && $DEPS_ONLY == 0 ]] && die "Run this as your normal user, not root (it will ask for sudo when needed)."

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
step "Building"
cd "$DIR"
if [[ $NEED_IDLE_HELPER == 1 ]]; then
    make -s idle && ok "Wayland idle helper (linux/idle/screentime-idle)"
fi
make -s extensions && ok "browser extensions (dist/screentime-firefox.xpi, dist/screentime-chromium.zip)"

# ------------------------------------------------------------------ 3. command + config
step "Installing the screentime command"
BIN="$HOME/.local/bin"
mkdir -p "$BIN"
chmod +x "$DIR/src/screentime_cli.py" "$DIR/src/screentimed.py"
ln -sfn "$DIR/src/screentime_cli.py" "$BIN/screentime"
ok "$BIN/screentime"
# Many distros only add ~/.local/bin to PATH if it existed when you logged in, so a fresh
# install wouldn't find `screentime` until the next login. Add it to the shells' startup files.
path_block() {  # file
    [[ -f $1 ]] || return 0
    sed -i '/# >>> screentime path >>>/,/# <<< screentime path <<</d' "$1"
    # shellcheck disable=SC2016
    printf '\n# >>> screentime path >>>\ncase ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH" ;; esac\n# <<< screentime path <<<\n' >> "$1"
}
path_block "$HOME/.bashrc"
command -v zsh >/dev/null && { touch "$HOME/.zshrc"; path_block "$HOME/.zshrc"; }
if command -v fish >/dev/null; then
    mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/fish/conf.d"
    echo 'fish_add_path -g $HOME/.local/bin' > "${XDG_CONFIG_HOME:-$HOME/.config}/fish/conf.d/screentime-path.fish"
fi
case ":$PATH:" in *":$BIN:"*) ;; *) warn "open a new terminal to use the screentime command (or run $BIN/screentime)" ;; esac

CONF_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/screentime"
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
    step "GNOME Shell extension (lets screentime see the focused window)"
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
        sed -i '/# >>> screentime >>>/,/# <<< screentime <<</d' "$f"
        printf '\n# >>> screentime >>>\n%s\n# <<< screentime <<<\n' "$line" >> "$f"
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
        ln -sfn "$DIR/linux/shell/hook.fish" "$FISH_DIR/screentime.fish" && ok "fish ($FISH_DIR/screentime.fish)"
    fi
    echo "  New terminals will time commands. (Commands starting with a space are never logged.)"
fi

# ------------------------------------------------------------------ 6. start at login
step "Starting the tracker"
PY="$(command -v python3)"
if [[ $AUTOSTART == 1 ]] && systemctl --user show-environment >/dev/null 2>&1; then
    UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
    mkdir -p "$UNIT_DIR"
    systemctl --user disable screentimed.service >/dev/null 2>&1 || true
    rm -f "$UNIT_DIR/screentimed.service"  # (older versions linked it into the repo)
    sed -e "s|@PYTHON@|$PY|" -e "s|@DIR@|$DIR|" "$DIR/linux/screentimed.service" > "$UNIT_DIR/screentimed.service"
    systemctl --user daemon-reload
    systemctl --user enable screentimed.service >/dev/null 2>&1
    systemctl --user restart screentimed.service
    sleep 2
    if systemctl --user is-active --quiet screentimed.service; then
        ok "running, and starts automatically when you log in (systemd user service)"
    else
        warn "it didn't start. See:  journalctl --user -u screentimed -n 30"
    fi
elif [[ $AUTOSTART == 1 ]]; then
    AUTO="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
    mkdir -p "$AUTO"
    cat > "$AUTO/screentimed.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Screentime tracker
Exec=$PY $DIR/src/screentimed.py
X-GNOME-Autostart-enabled=true
NoDisplay=true
EOF
    pkill -f "$DIR/src/screentimed.py" 2>/dev/null || true
    nohup "$PY" "$DIR/src/screentimed.py" >/dev/null 2>&1 &
    ok "running, and starts at login via $AUTO/screentimed.desktop"
    warn "Window managers like Sway/Hyprland ignore that folder: add  exec $PY $DIR/src/screentimed.py  to your config."
else
    ok "skipped (start it yourself with: $PY $DIR/src/screentimed.py)"
fi

# ------------------------------------------------------------------ done
# Put the Firefox/Zen extension in Downloads: browsers installed as Flatpak or Snap can only open
# files from there, and it's where people look first.
DL=$(xdg-user-dir DOWNLOAD 2>/dev/null || true)
[[ -n $DL && $DL != "$HOME" ]] || DL="$HOME/Downloads"
XPI="$DIR/dist/screentime-firefox.xpi"
if [[ -f $XPI ]] && mkdir -p "$DL" 2>/dev/null && cp "$XPI" "$DL/screentime-firefox.xpi" 2>/dev/null; then
    XPI="$DL/screentime-firefox.xpi"
fi

step "Done!"
cat <<EOF
  ${B}screentime${N}             live view in the terminal
  ${B}screentime status${N}      check what's being tracked
  ${B}http://127.0.0.1:7777${N}  web dashboard

  To count ${B}websites with sound${N}, add the browser extension (steps in the README):
    Firefox / Zen / LibreWolf:  ${B}$XPI${N}
                                (you can delete this file once it's added)
    Chrome / Brave / Edge:      Developer mode → Load unpacked → choose the folder
                                ${B}$DIR/dist/chromium${N}
EOF
[[ $IS_GNOME == 1 ]] && echo "  ${Y}GNOME:${N} log out and back in once so the extension starts."
exit 0
