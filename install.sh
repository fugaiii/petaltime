#!/usr/bin/env bash
# Petaltime installer for Linux. Run from the folder you cloned:   ./install.sh
# Safe to run again (e.g. after `git pull`) — it updates everything in place.
#
#   --yes            don't ask before installing packages
#   --skip-deps      don't check/install system packages
#   --deps-only      only install system packages, then stop
#   --no-shell-hook  don't time shell commands (bash/zsh/fish)
#   --no-autostart   don't start the tracker automatically at login
#   --browser=NAME   which browser extension to get: firefox, chromium, both or none (otherwise it asks)
#
# Installed Petaltime as a package (.deb, .rpm, .apk, AUR)? Then this only sets it up for you
# (settings, shell hooks, GNOME extension, autostart): run it as  petaltime setup
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Installed by a package manager (see `make install`): the program, its packages and the
# `petaltime` command are already in place, so only the per-person steps run.
PACKAGED=""; [[ -f $DIR/.packaged ]] && PACKAGED=$(<"$DIR/.packaged")
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$DIR/src/core.py")
YES=0 SKIP_DEPS=0 DEPS_ONLY=0 HOOKS=1 AUTOSTART=1 BROWSER=""
for a in "$@"; do
    case "$a" in
        -y|--yes) YES=1 ;;
        --skip-deps) SKIP_DEPS=1 ;;
        --deps-only) DEPS_ONLY=1 ;;
        --no-shell-hook) HOOKS=0 ;;
        --no-autostart) AUTOSTART=0 ;;
        --browser=firefox|--browser=chromium|--browser=both|--browser=none) BROWSER=${a#*=} ;;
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
ask()  {   # (no terminal to ask on: that's a no)
    [[ $YES == 1 ]] && return 0; local r; ( : </dev/tty ) 2>/dev/null || return 1
    read -r -p "  $1 [Y/n] " r </dev/tty || return 1; [[ -z $r || $r == [yY]* ]]
}

# ------------------------------------------------------------------ can Petaltime run here?
# (Plain bash 3 until the system is known: macOS still ships it.)
RELEASES="https://github.com/fugaiii/petaltime/releases"
case "$(uname -s)" in
    Linux) ;;
    Darwin) die "Petaltime runs on Linux and Windows, not on macOS (there's no Mac version yet). macOS has its own Screen Time in System Settings." ;;
    MINGW*|MSYS*|CYGWIN*) die "This is the Linux installer, and this is Windows ($(uname -s)). For Windows, download petaltime.exe from $RELEASES" ;;
    *) die "Petaltime runs on Linux and Windows, and this is $(uname -s), so it can't run here." ;;
esac
if [[ -n ${TERMUX_VERSION:-} || ${PREFIX:-} == *com.termux* ]]; then
    die "Petaltime can't run on Android: Android doesn't let apps see which app is open. Android has its own screen time: Settings → Digital Wellbeing."
fi
IS_WSL=0
if [[ -n ${WSL_DISTRO_NAME:-} ]] || grep -qsi microsoft /proc/sys/kernel/osrelease; then IS_WSL=1; fi

# A computer without a desktop (a server): there are no windows or sound to count, only terminal commands.
HAS_DESKTOP=1
if [[ -z ${DISPLAY:-} && -z ${WAYLAND_DISPLAY:-} ]] && ! ls /usr/share/xsessions/*.desktop /usr/share/wayland-sessions/*.desktop \
        /usr/local/share/xsessions/*.desktop /usr/local/share/wayland-sessions/*.desktop >/dev/null 2>&1; then
    HAS_DESKTOP=0
fi
[[ $DEPS_ONLY == 1 ]] && HAS_DESKTOP=1   # (CI / containers: install everything)

if [[ $EUID == 0 && $DEPS_ONLY == 0 && $HAS_DESKTOP == 1 ]]; then
    die "Run this as your normal user, not root (it will ask for sudo when needed). Petaltime counts the time of the person who installs it."
fi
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
if [[ $IS_WSL == 1 && $DEPS_ONLY == 0 ]]; then
    step "This is Linux inside Windows (WSL)"
    echo "  From here, Petaltime can't see your Windows apps. For those, use petaltime.exe on Windows:"
    echo "  $RELEASES"
    echo "  Installed here, it counts the commands you run in this Linux terminal (and Linux apps with windows)."
    ask "Install it here anyway?" || { echo "  Nothing was installed."; exit 0; }
fi
if [[ -e /dev/.cros_milestone && $DEPS_ONLY == 0 ]]; then
    warn "ChromeOS: Petaltime only sees the Linux apps and terminal here, not Chrome or Android apps."
fi
if [[ $HAS_DESKTOP == 0 ]]; then
    step "No desktop on this computer (a server?)"
    echo "  Petaltime will count the commands you run in the terminal; there are no windows or sound to count here."
    echo "  The dashboard can be opened from your own computer through SSH (see the end)."
    [[ $EUID == 0 ]] && warn "You're root: Petaltime will count root's commands. Run it as another user to count theirs."
fi

DESKTOP="${XDG_CURRENT_DESKTOP:-${XDG_SESSION_DESKTOP:-}}"
SESSION="${XDG_SESSION_TYPE:-}"
[[ -z $SESSION && -n ${WAYLAND_DISPLAY:-} ]] && SESSION=wayland
[[ -z $SESSION && -n ${DISPLAY:-} ]] && SESSION=x11
IS_GNOME=0; [[ ${DESKTOP,,} == *gnome* || ${DESKTOP,,} == *unity* ]] && IS_GNOME=1
# The Wayland idle helper is needed on Wayland, except on GNOME (which has its own idle monitor).
NEED_IDLE_HELPER=0; [[ $SESSION != x11 && $IS_GNOME == 0 && $HAS_DESKTOP == 1 ]] && NEED_IDLE_HELPER=1
[[ $DEPS_ONLY == 1 ]] && NEED_IDLE_HELPER=1   # (CI / containers: install everything)

PM=""
for p in apt-get dnf zypper pacman xbps-install apk; do command -v $p >/dev/null && { PM=$p; break; }; done

# package names per package manager: apt dnf zypper pacman xbps apk
declare -A PKG=(
    [python3]="python3|python3|python3|python|python3|python3"
    [dbus]="python3-dbus|python3-dbus|python3-dbus-python|python-dbus|python3-dbus|py3-dbus"
    [gi]="python3-gi|python3-gobject|python3-gobject|python-gobject|python3-gobject|py3-gobject3"
    [curses]="python3|python3|python3-curses|python|python3|python3"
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
    need "Python curses module (the live view)" 'python3 -c "import curses"' curses
    if pgrep -x pipewire >/dev/null 2>&1 || [[ $DEPS_ONLY == 1 ]]; then
        need "pw-dump (PipeWire tools)" 'command -v pw-dump' pw-dump
    fi
    [[ $HAS_DESKTOP == 1 ]] && need "parec (sound level check)"   'command -v parec' parec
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
    [[ $DEPS_ONLY == 1 ]] && need "zip (make packs the extensions with it)" 'command -v zip' zip

    if (( ${#missing[@]} )); then
        if [[ -e /run/ostree-booted ]] && command -v rpm-ostree >/dev/null; then
            # Fedora Silverblue / Kinoite, Bazzite...: packages are layered onto the system image.
            PM=dnf; pkgs=(); for m in "${missing[@]}"; do pkgs+=("$(pkg_for "$m")"); done
            echo
            echo "  This system's programs are part of its image. Add the missing ones with:"
            echo "    ${B}rpm-ostree install $(printf '%s\n' "${pkgs[@]}" | sort -u | tr '\n' ' ')${N}"
            die "then restart the computer and run ./install.sh again."
        fi
        if [[ -f /etc/NIXOS ]]; then
            die "On NixOS, add the missing items above to your configuration (python3 with the dbus-python and pygobject3 modules, plus pipewire and pulseaudio's tools), then run ./install.sh --skip-deps."
        fi
        if [[ -z $PM ]]; then
            die "Couldn't find a package manager I know (apt, dnf, zypper, pacman, xbps, apk). Install the missing items above yourself, then run ./install.sh again (or ./install.sh --skip-deps)."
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
# (The package for "python3" can be too old on an old system, even when it's installed.)
if ! python3 -c 'import sys; assert sys.version_info >= (3, 9)' >/dev/null 2>&1; then
    die "Petaltime needs Python 3.9 or newer, and this system has $(python3 -V 2>&1 || echo "no python3"). Update the system (for example to Debian 11, Ubuntu 22.04 or Fedora 34 or newer), then run ./install.sh again."
fi

# ------------------------------------------------------------------ 2. build
cd "$DIR"
if [[ -z $PACKAGED && $NEED_IDLE_HELPER == 1 ]]; then
    step "Building"
    make -s idle && ok "Wayland idle helper (linux/idle/petaltime-idle)"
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
        mkdir -p "$XCONF/fish/conf.d"
        echo 'fish_add_path -g $HOME/.local/bin' > "$XCONF/fish/conf.d/petaltime-path.fish"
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
if [[ $HAS_DESKTOP == 1 ]] && { [[ $IS_GNOME == 1 ]] || command -v gnome-shell >/dev/null; }; then
    step "GNOME Shell extension (lets petaltime see the focused window)"
    UUID="screentime@fugaiii.github.io"
    EXT="$XDATA/gnome-shell/extensions/$UUID"
    ver=$(gnome-shell --version 2>/dev/null | grep -oE '[0-9]+' | head -1 || echo 45)
    src="$DIR/linux/gnome-extension"; (( ${ver:-45} < 45 )) && src="$DIR/linux/gnome-extension-legacy"
    mkdir -p "$EXT"
    cp "$src/extension.js" "$src/metadata.json" "$EXT/"
    # GNOME refuses an extension that doesn't list its version. This one only uses long-stable parts of
    # GNOME Shell, so a newer GNOME than the list knows is added here (GNOME 3.x-44 get the legacy copy).
    if [[ $src == */gnome-extension && -n $ver ]] && ! grep -q "\"$ver\"" "$EXT/metadata.json"; then
        sed -i "s/\"shell-version\": \[/\"shell-version\": [\"$ver\", /" "$EXT/metadata.json"
    fi
    ok "installed for GNOME ${ver:-?} in $EXT"
    if gnome-extensions enable "$UUID" 2>/dev/null; then
        ok "enabled"
    else
        # GNOME only finds new extensions when it starts: switch it on now, so it runs from the next login.
        enabled=$(gsettings get org.gnome.shell enabled-extensions 2>/dev/null || true)
        if [[ -n $enabled && $enabled != *"'$UUID'"* ]]; then
            enabled=$(python3 -c 'import ast, sys; v = ast.literal_eval(sys.argv[1].replace("@as ", "")); print(repr(list(v) + [sys.argv[2]]))' "$enabled" "$UUID") \
                && gsettings set org.gnome.shell enabled-extensions "$enabled" || true
        fi
        warn "GNOME only notices new extensions when you log in: log out and back in once, and it starts by itself."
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
        FISH_DIR="$XCONF/fish/conf.d"
        mkdir -p "$FISH_DIR"
        ln -sfn "$DIR/linux/shell/hook.fish" "$FISH_DIR/petaltime.fish" && ok "fish ($FISH_DIR/petaltime.fish)"
    fi
    echo "  New terminals will time commands. (Commands starting with a space are never logged.)"
fi

# ------------------------------------------------------------------ 6. start at login
step "Starting the tracker"
PY="$(command -v python3)"
start_service() {
    systemctl --user restart petaltimed.service
    sleep 2
    if systemctl --user is-active --quiet petaltimed.service; then
        ok "running, and starts automatically when you log in (systemd user service)"
    else
        warn "it didn't start. See:  journalctl --user -u petaltimed -n 30"
    fi
}
start_without_systemd() {  # autostart folder
    pkill -f "$DIR/src/petaltimed.py" 2>/dev/null || true
    nohup "$PY" "$DIR/src/petaltimed.py" >/dev/null 2>&1 9>&- &   # (9: don't keep the lock above)
    ok "running, and starts at login via $1/petaltimed.desktop"
    warn "Window managers like Sway/Hyprland ignore that folder: add  exec $PY $DIR/src/petaltimed.py  to your config."
}
if [[ $AUTOSTART == 1 && -n $PACKAGED ]] && systemctl --user show-environment >/dev/null 2>&1; then
    # The package put petaltimed.service in /usr/lib/systemd/user and switched it on for everyone.
    systemctl --user daemon-reload
    systemctl --user enable petaltimed.service >/dev/null 2>&1 || true
    start_service
elif [[ $AUTOSTART == 1 && -n $PACKAGED ]]; then
    # (Alpine and other systems without systemd: the package added /etc/xdg/autostart/petaltimed.desktop.)
    start_without_systemd "/etc/xdg/autostart"
elif [[ $AUTOSTART == 1 ]] && systemctl --user show-environment >/dev/null 2>&1; then
    UNIT_DIR="$XCONF/systemd/user"
    mkdir -p "$UNIT_DIR"
    systemctl --user disable petaltimed.service >/dev/null 2>&1 || true
    rm -f "$UNIT_DIR/petaltimed.service"  # (older versions linked it into the repo)
    sed -e "s|@PYTHON@|$PY|" -e "s|@DIR@|$DIR|" "$DIR/linux/petaltimed.service" > "$UNIT_DIR/petaltimed.service"
    systemctl --user daemon-reload
    systemctl --user enable petaltimed.service >/dev/null 2>&1
    start_service
elif [[ $AUTOSTART == 1 ]]; then
    AUTO="$XCONF/autostart"
    mkdir -p "$AUTO"
    cat > "$AUTO/petaltimed.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Petaltime tracker
Exec=$PY $DIR/src/petaltimed.py
X-GNOME-Autostart-enabled=true
NoDisplay=true
EOF
    start_without_systemd "$AUTO"
else
    ok "skipped (start it yourself with: $PY $DIR/src/petaltimed.py)"
fi

# ------------------------------------------------------------------ 7. browser extension
# Only the one for their browser. A choice is remembered, so updates don't ask again.
browser() { "$PY" "$DIR/src/petaltime_cli.py" browser "$@"; }
if [[ $HAS_DESKTOP == 0 ]]; then
    :   # (no browser on a server)
elif [[ -n $BROWSER ]]; then
    step "Browser extension"
    browser "$BROWSER"
elif grep -qs '"browser"' "$CONF_DIR/settings.json"; then
    browser --rebuild
elif [[ $YES == 0 && -t 0 && -t 1 ]]; then
    step "Browser extension"
    browser
elif [[ -n $PACKAGED ]]; then
    :   # (the tracker asks in a window of its own, the first time)
elif [[ -f $CONF_DIR/.setup-version ]]; then
    browser --rebuild   # an update with nobody to ask: keep both up to date
else
    step "Browser extension"
    browser --auto
fi

# ------------------------------------------------------------------ done
echo "$VERSION" > "$CONF_DIR/.setup-version"   # (a package install sets itself up again when this changes)

step "Done!"
if [[ $HAS_DESKTOP == 0 ]]; then
    cat <<EOF
  ${B}petaltime${N}             live view in the terminal
  ${B}petaltime status${N}      check what's being tracked
  The web dashboard, from your own computer:
    ${B}ssh -L 7777:127.0.0.1:7777 $(id -un)@$(hostname)${N}   then open http://127.0.0.1:7777 there
EOF
    exit 0
fi
cat <<EOF
  ${B}petaltime${N}             live view in the terminal
  ${B}petaltime status${N}      check what's being tracked
  ${B}http://127.0.0.1:7777${N}  web dashboard
  ${B}petaltime browser${N}     get the browser extension (counts websites with sound)
EOF
[[ $IS_GNOME == 1 ]] && echo "  ${Y}GNOME:${N} log out and back in once so the extension starts."
exit 0
