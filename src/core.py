"""Platform-independent parts of the petaltime daemon: app rules, the tracker that turns
"what's happening right now" into time intervals, and the local web server.

Each platform (petaltimed.py for Linux, petaltime_windows.py for Windows) supplies a
`Platform` object that knows how to name apps and which apps are playing sound."""
import datetime
import difflib
import fnmatch
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import recap
import store
import webext

VERSION = "4.2.3"
RELEASES_API = "https://api.github.com/repos/fugaiii/petaltime/releases/latest"
LATEST_URL = "https://github.com/fugaiii/petaltime/releases/latest"   # always the newest release
PORT = 7777
TICK = 5            # seconds between samples
MAX_TIME = 4102444800   # the year 2100 (unix seconds): later times in the command log are damage, not times
LONG_PAUSE = 30 * 86400 # nothing tracked for longer than this: maybe the clock is wrong (see Tracker.clock_is_odd)
GAP = 20            # a gap longer than this starts a new interval (e.g. after suspend)
FLUSH = 60          # seconds between database writes
IDLE_SECS = 300     # 5 minutes without keyboard/mouse = idle
WEB_FRESH = 45      # browser extension silent for longer than this = browser closed
EXTENSION_EVERY = 15   # seconds between looking for the extension in the browsers' files
AUDIO_HOLD = 15     # a sound stream counts this long after its last sound (pauses between songs)
AWAY_SECS = 900     # 15 minutes without keyboard/mouse (or a locked screen) = you've left the computer:
                    # sound stops counting, back to your last input, except from LISTEN_APPS

# Apps people listen to without touching the computer (music, video, calls). Their sound keeps
# counting while you're away; sound from anything else (a game sitting in its lobby, ...) doesn't.
# More can be added in the [listen] section of apps.conf. Matched like apps.conf (".exe" optional).
LISTEN_APPS = {
    # music and video players
    "spotify", "com.spotify.client", "vlc", "org.videolan.vlc", "mpv", "io.mpv.mpv",
    "celluloid", "io.github.celluloid_player.celluloid", "totem", "org.gnome.totem", "org.gnome.showtime",
    "haruna", "org.kde.haruna", "dragon", "dragonplayer", "org.kde.dragonplayer", "elisa", "org.kde.elisa",
    "rhythmbox", "org.gnome.rhythmbox3", "strawberry", "org.strawberrymusicplayer.strawberry",
    "clementine", "audacious", "lollypop", "org.gnome.lollypop", "amberol", "io.bassi.amberol",
    "cider", "sh.cider.cider", "tidal-hifi", "com.mastermindzh.tidal-hifi", "deezer", "smplayer",
    "kodi", "tv.kodi.kodi", "jellyfinmediaplayer", "com.github.iwalton3.jellyfin-media-player",
    "plex", "plexamp", "foobar2000", "musicbee", "aimp", "itunes", "applemusic", "wmplayer",
    "mpc-hc", "mpc-hc64", "mpc-be", "mpc-be64", "potplayer", "potplayermini", "potplayermini64",
    "microsoft.media.player", "video.ui", "obs", "com.obsproject.studio", "obs64",
    # calls and voice chat
    "discord", "com.discordapp.discord", "vesktop", "dev.vencord.vesktop", "webcord",
    "telegram-desktop", "org.telegram.desktop", "telegram", "ayugram-desktop",
    "teamspeak", "teamspeak3", "ts3client_linux_amd64", "ts3client_win64", "com.teamspeak.teamspeak",
    "mumble", "info.mumble.mumble", "skype", "teams", "ms-teams", "teams-for-linux",
    "com.github.isaacmarovitz.teams-for-linux", "signal", "signal-desktop", "org.signal.signal",
    "element", "element-desktop", "im.riot.riot", "slack", "com.slack.slack", "whatsapp",
    "zoom", "us.zoom.zoom", "jitsi-meet", "org.jitsi.jitsi-meet",
}

# Browsers the extension can report for, by program name / app id. Sound from these is
# logged per website while the extension is running in that browser family.
BROWSERS = {
    "firefox": {"firefox", "firefox-esr", "firefox-bin", "firefox.exe", "org.mozilla.firefox",
                "librewolf", "librewolf.exe", "io.gitlab.librewolf-community",
                "zen", "zen-bin", "zen.exe", "app.zen_browser.zen",
                "floorp", "floorp.exe", "one.ablaze.floorp", "waterfox", "waterfox.exe", "net.waterfox.waterfox"},
    "chromium": {"chrome", "google-chrome", "google-chrome-stable", "chrome.exe", "com.google.chrome",
                 "chromium", "chromium-browser", "org.chromium.chromium",
                 "brave", "brave-browser", "brave.exe", "com.brave.browser",
                 "vivaldi", "vivaldi-bin", "vivaldi.exe", "com.vivaldi.vivaldi",
                 "msedge", "microsoft-edge", "msedge.exe", "com.microsoft.edge",
                 "opera", "opera.exe", "com.opera.opera"},
}


def browser_family(*ids):
    for i in ids:
        if not i:
            continue
        i = str(i).lower()
        for family, names in BROWSERS.items():
            if i in names:
                return family
    return None


def add_missing_section(path, section):
    """Settings files made by older versions: append a newer section (with its explanation)."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if f"[{section}]" in text.lower():
            return
        with open(resource("apps.default.conf"), encoding="utf-8") as f:
            block = f.read().split(f"[{section}]", 1)[1].split("\n[", 1)[0]
        with open(path, "a", encoding="utf-8") as f:
            f.write(("" if text.endswith("\n") else "\n") + f"\n[{section}]" + block.rstrip() + "\n")
        log(f"added a [{section}] section to {path}")
    except (OSError, IndexError, ValueError) as e:   # (ValueError: saved in another encoding; leave it be)
        log(f"could not add [{section}] to app rules:", e)


def plain_id(i):
    """App id for matching LISTEN_APPS: lower case, without ".exe"."""
    i = str(i).strip().lower()
    return i[:-4] if i.endswith(".exe") else i


def resource(name):
    """A file shipped with the code: inside the Windows .exe, in src/, or in assets/."""
    here = os.path.dirname(os.path.abspath(__file__))
    for base in (getattr(sys, "_MEIPASS", None), here, os.path.join(os.path.dirname(here), "assets")):
        if base and os.path.exists(os.path.join(base, name)):
            return os.path.join(base, name)
    return os.path.join(here, name)


# ---------------------------------------------------------------- installed by a package?
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# How to update, per package type ("make install PACKAGED=..." writes the type into .packaged):
# a command that updates just Petaltime, straight to the newest version, and a line for people.
PACKAGE_UPDATE = {
    "deb": ("sudo apt update && sudo apt install --only-upgrade petaltime",
            "Update it with your system's updater, or run `{cmd}`."),
    "rpm": ("sudo dnf upgrade --refresh petaltime",
            "Update it with your system's updater, or run `{cmd}`."),
    "apk": ("doas apk upgrade -U petaltime",
            "Update it with `{cmd}`."),
    "arch": ("yay -S petaltime",
             "Update it with your AUR helper, for example `{cmd}`."),
}


def packaged(app_dir=None):
    """'deb', 'rpm', 'apk' or 'arch' when a package manager installed this copy; '' otherwise."""
    try:
        with open(os.path.join(app_dir or APP_DIR, ".packaged"), encoding="utf-8") as f:
            kind = f.read().strip()
    except OSError:
        return ""
    return kind if kind in PACKAGE_UPDATE else "deb" if kind else ""


def update_command(app_dir=None):
    """The command to type to update to the newest version: `petaltime update`, or the
    package manager's (for this computer: zypper on openSUSE, sudo when there's no doas)."""
    kind = packaged(app_dir)
    if not kind:
        return "petaltime update"
    cmd = PACKAGE_UPDATE[kind][0]
    if kind == "rpm" and shutil.which("zypper") and not shutil.which("dnf"):
        cmd = "sudo zypper refresh && sudo zypper update petaltime"
    if kind == "apk" and shutil.which("sudo") and not shutil.which("doas"):
        cmd = cmd.replace("doas ", "sudo ", 1)
    return cmd


def package_update_how(app_dir=None):
    kind = packaged(app_dir)
    return PACKAGE_UPDATE[kind][1].format(cmd=update_command(app_dir)) if kind else ""


def copy_to_clipboard(text):
    """Put text on the clipboard (KDE, Wayland or X11). True if it worked."""
    tries = []
    if "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper():
        tries.append(["dbus-send", "--session", "--print-reply", "--dest=org.kde.klipper", "/klipper",
                      "org.kde.klipper.klipper.setClipboardContents", "string:" + text])
    if os.environ.get("WAYLAND_DISPLAY"):
        tries.append(["wl-copy"])
    if os.environ.get("DISPLAY"):
        tries += [["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]]
    for cmd in tries:
        if not shutil.which(cmd[0]):
            continue
        try:
            r = subprocess.run(cmd, input=text.encode(), stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=5)
            if r.returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    return False


def version_on_disk(app_dir=None):
    """VERSION as written in src/core.py right now (None if the file is gone).
    Differs from VERSION when a package manager has updated the files under a running tracker."""
    try:
        with open(os.path.join(app_dir or APP_DIR, "src", "core.py"), encoding="utf-8") as f:
            m = re.search(r'^VERSION = "([^"]+)"', f.read(), re.M)
    except OSError:
        return None
    return m.group(1) if m else VERSION


_log_file = None


def log(*a):
    msg = " ".join(str(x) for x in a)
    try:
        if _log_file:
            _log_file.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
            _log_file.flush()
        elif sys.stderr:
            print(msg, file=sys.stderr, flush=True)
    except OSError:      # (a full disk: writing about a problem mustn't become the next problem)
        pass


def log_to_file(path):
    """For the Windows app, which has no console. Keeps the log small."""
    global _log_file
    try:
        if os.path.getsize(path) > 1_000_000:
            os.replace(path, path + ".old")
    except OSError:
        pass
    _log_file = open(path, "a", encoding="utf-8", errors="backslashreplace")


# ---------------------------------------------------------------- app rules
class IdSet:
    """App ids (window classes, app ids, program names), matched without caring about case.
    Entries with * or ? in them are wildcards, e.g. "gsd-*"."""

    def __init__(self, entries=()):
        self.exact, self.patterns = set(), []
        for e in entries:
            self.add(e)

    def add(self, entry):
        entry = str(entry).strip().lower()
        if entry:
            (self.patterns.append if "*" in entry or "?" in entry else self.exact.add)(entry)

    def matches(self, *ids):
        for i in ids:
            if i:
                i = str(i).lower()
                if i in self.exact or any(fnmatch.fnmatchcase(i, p) for p in self.patterns):
                    return True
        return False

    __contains__ = matches

    def __len__(self):
        return len(self.exact) + len(self.patterns)


_system_apps = {}


def system_apps(platform="linux"):
    """The parts of the system that aren't apps (src/system-apps.conf), for "linux" or "windows":
    (IdSet of system parts, IdSet of programs whose sound is really other apps' sound)."""
    platform = "windows" if platform == "windows" else "linux"
    if platform not in _system_apps:
        sections = {}
        section = None
        try:
            with open(resource("system-apps.conf"), encoding="utf-8") as f:
                for line in f:
                    line = line.split("#", 1)[0].strip()
                    if line.startswith("[") and line.endswith("]"):
                        section = sections.setdefault(line[1:-1].strip().lower(), IdSet())
                    elif line and section is not None:
                        section.add(line)
        except OSError as e:
            log("could not read the list of system parts:", e)
        _system_apps[platform] = (sections.get(platform, IdSet()), sections.get("sound", IdSet()))
    return _system_apps[platform]


# Everything older versions put in the [hidden] section of new apps.conf files. It's all in
# system-apps.conf now (except taskmgr.exe: Task Manager counts, like System Monitor on Linux),
# so tidy_hidden_section() takes these out of people's apps.conf, keeping anything they added.
OLD_DEFAULT_HIDDEN = {
    "applicationframehost.exe", "caja-desktop", "cinnamon", "consent.exe", "dunst", "explorer.exe", "fuzzel",
    "gnome-shell", "gsd-media-keys", "kaccess", "kdeconnectd", "kded5", "kded6", "kdesu", "krunner",
    "kscreenlocker_greet", "ksmserver", "ksmserver-logout-greeter", "ksplashqml", "kwalletd5", "kwalletd6",
    "kwin", "kwin_wayland", "kwin_x11", "lockapp.exe", "lxqt-panel", "mako", "mate-panel", "nemo-desktop",
    "org.freedesktop.impl.portal.desktop.kde", "org.gnome.screenshot", "org.gnome.shell.extensions",
    "org.kde.kdesu", "org.kde.krunner", "org.kde.kwalletd6", "org.kde.plasmashell",
    "org.kde.polkit-kde-authentication-agent-1", "org.kde.powerdevil", "org_kde_powerdevil", "org.kde.spectacle",
    "pcmanfm-qt-desktop", "petaltime.exe", "plasmashell", "polkit-gnome-authentication-agent-1",
    "polkit-kde-authentication-agent-1", "powerdevil", "rofi", "screentime.exe", "searchapp.exe",
    "searchhost.exe", "shellexperiencehost.exe", "spectacle", "startmenuexperiencehost.exe", "swaync",
    "systemsettingsbroker.exe", "taskmgr.exe", "textinputhost.exe", "waybar", "windows-shell", "wofi",
    "xdg-desktop-portal", "xdg-desktop-portal-gnome", "xdg-desktop-portal-gtk", "xdg-desktop-portal-hyprland",
    "xdg-desktop-portal-kde", "xdg-desktop-portal-wlr", "xfce4-notifyd", "xfce4-panel", "xfce4-screensaver",
    "xfdesktop", "xwaylandvideobridge",
}
OLD_HIDDEN_COMMENTS = {
    "# background/system parts that never count, even when focused or making sound.",
    "# background/system stuff that never counts, even when focused or making sound.",
    "# --- kde plasma", "# --- gnome", "# --- xfce / cinnamon / mate / lxqt", "# --- portals and other helpers",
    "# --- windows",
}


# What older versions saved for some of those system parts (Tracker.forget_system_apps tidies them
# once). Raise SYSTEM_CLEANUP when adding names, so it runs again for everyone.
SYSTEM_CLEANUP = 1
OLD_SYSTEM_WINDOWS = {
    "Add Bluetooth Device", "Bluetooth File Transfer", "Emoji Selector", "KDialog", "Access Prompt", "Zenity",
    "SSH Credentials", "Secret Prompter", "KDE Wallet Service", "PolicyKit Authentication Agent", "Dr Konqi",
    "KWin Kill Helper", "Configure Printer", "Plasma Print Queue Manager", "KNetAttach", "Plasma Windowed",
    "KTelnetService", "Xwayland",
}
OLD_SYSTEM_SOUNDS = OLD_SYSTEM_WINDOWS | {
    "Pipewire", "Pipewire-pulse", "Wireplumber", "Pulseaudio", "Pw-loopback", "Paplay", "Pw-play", "Pw-cat",
    "Aplay", "Canberra-gtk-play", "Speaker-test", "Speech-dispatcher", "Sd_espeak-ng", "Easy Effects",
}


def tidy_hidden_section(path):
    """apps.conf files made by older versions have a long list of system parts in [hidden]. Those
    are built in now (system-apps.conf), so take them out, keeping what people added themselves,
    and explain the section the new way. Changes nothing else in the file."""
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines(keepends=True)
        start = next(n for n, line in enumerate(lines) if line.strip().lower() == "[hidden]")
    except (OSError, ValueError, StopIteration):   # (ValueError: saved in another encoding; leave it be)
        return
    end = next((n for n in range(start + 1, len(lines)) if lines[n].strip().startswith("[")), len(lines))
    kept = [line for line in lines[start + 1:end]
            if line.strip().lower() not in OLD_DEFAULT_HIDDEN | OLD_HIDDEN_COMMENTS]
    if len(kept) == end - start - 1:
        return
    try:
        with open(resource("apps.default.conf"), encoding="utf-8") as f:
            block = f.read().split("[hidden]", 1)[1].split("\n[", 1)[0].strip("\n")
        explain = [line + "\n" for line in block.splitlines() if line.startswith("#")]
        kept = [line if line.endswith("\n") else line + "\n" for line in kept if line.strip()]
        text = "".join(lines[:start + 1] + explain + kept + (["\n"] if end < len(lines) else []) + lines[end:])
        with open(path + ".new", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(path + ".new", path)
        log(f"app rules: system parts are built in now, took the old list out of {path}")
    except (OSError, IndexError) as e:
        log("could not tidy app rules:", e)


class AppRules:
    """apps.conf: [hidden] apps never count; [always] apps count whenever their window is
    open and you're active; [names] renames apps; [listen] adds apps whose sound counts even
    while you're away (see LISTEN_APPS; "-name" removes a built-in one). Reloaded when the file changes.
    Parts of the system (system-apps.conf) are never listed as apps; "-name" in [hidden] lists one."""

    def __init__(self, path, platform="linux"):
        self.path = path
        self.mtime = None
        self.hidden = IdSet()
        self.shown = set()  # system parts that count as apps after all ("-name" in [hidden])
        self.system, self.sound_only = system_apps(platform)
        self.always = {}  # id -> display name (or None)
        self.names = {}   # id -> display name
        self.listen = set(LISTEN_APPS)
        if not os.path.exists(path):
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                shutil.copyfile(resource("apps.default.conf"), path)
                log(f"created {path}")
            except OSError as e:
                log("could not create app rules:", e)
        else:
            add_missing_section(path, "listen")
            tidy_hidden_section(path)

    def refresh(self):
        try:
            mtime = os.path.getmtime(self.path)
        except OSError:
            mtime = 0
        if mtime == self.mtime:
            return
        self.mtime = mtime
        # Built aside, then swapped in: other threads read these.
        hidden, shown, always, names, listen = IdSet(), set(), {}, {}, set(LISTEN_APPS)
        section = None
        try:
            with open(self.path, encoding="utf-8", errors="replace") as f:   # (saved by old Notepad: still works)
                for line in f:
                    line = line.split("#", 1)[0].strip()
                    if not line:
                        continue
                    if line.startswith("[") and line.endswith("]"):
                        section = line[1:-1].strip().lower()
                    elif section == "hidden":
                        if line.startswith("-"):
                            shown.add(line[1:].strip().lower())
                        else:
                            hidden.add(line)
                    elif section == "listen":
                        if line.startswith("-"):
                            listen.discard(plain_id(line[1:]))
                        else:
                            listen.add(plain_id(line))
                    elif section in ("always", "names"):
                        key, _, name = line.partition("=")
                        key, name = key.strip().lower(), name.strip()
                        if section == "always":
                            always[key] = name or None
                        elif name:
                            names[key] = name
        except OSError:
            pass
        self.hidden, self.shown, self.always, self.names, self.listen = hidden, shown, always, names, listen
        log(f"app rules: {len(self.hidden)} hidden, {len(self.always)} always-count, {len(self.names)} renamed, "
            f"{len(self.listen)} listened to, {len(self.system)} system parts ({len(self.shown)} counted anyway)")

    def is_hidden(self, *ids):
        """Hidden by the person: never counts, not even in the total. Matches ids and the names
        shown in reports ("Zen Browser"), so people can write either."""
        return self.hidden.matches(*ids)

    def _shown(self, ids):
        return any(i and str(i).lower() in self.shown for i in ids)

    def is_system(self, *ids, name=None):
        """A part of the system, not an app (system-apps.conf), unless they've asked to count it
        ("-name" in [hidden], by id or by the name shown in reports)."""
        if self._shown((*ids, name)):
            return False
        return self.system.matches(*ids)

    def ignores_sound(self, *ids):
        """Sound that doesn't count: from hidden apps, from system parts, and from programs that
        only pass other apps' sound along (an equalizer: the sound is the music player's)."""
        return self.is_hidden(*ids) or self.is_system(*ids) or (self.sound_only.matches(*ids) and not self._shown(ids))

    def is_listen(self, *ids):
        """Whether this app's sound counts even while you're away (music, video, calls)."""
        return any(i and plain_id(i) in self.listen for i in ids)

    def rename(self, *ids):
        for i in ids:
            if i and str(i).lower() in self.names:
                return self.names[str(i).lower()]
        return None


# ---------------------------------------------------------------- changing which apps count
# (the dashboard's Apps ⚙ menu and the live view's "a" menu)
APP_NAME_MAX = 120


def clean_app_name(text):
    """What someone typed as an app's name: (name, None), or (None, why it can't be used)."""
    if not isinstance(text, str):
        return None, "Type the name of an app."
    name = " ".join(text.split())          # (pasted line breaks and tabs become spaces)
    if not name:
        return None, "Type the name of an app first."
    if len(name) > APP_NAME_MAX:
        return None, f"That's too long for an app's name (at most {APP_NAME_MAX} characters)."
    if any(unicodedata.category(c).startswith("C") for c in name):
        return None, "That name has invisible characters in it. Type it again."
    if "#" in name:
        return None, "An app's name can't have # in it."
    if "*" in name or "?" in name:
        return None, "Type one app's name, without * or ?. (Patterns can go into apps.conf itself.)"
    if name[0] in "-[" or name.endswith("]") or name.startswith("="):
        return None, "An app's name can't start with " + repr(name[0]) + "."
    return name, None


def _rule_text(line):
    return line.split("#", 1)[0].strip()


def edit_hidden_section(path, add=(), remove=()):
    """Adds lines to apps.conf's [hidden] section and takes lines out of it (case doesn't matter).
    Keeps everything else as it is. Raises OSError or ValueError (a file that isn't UTF-8)."""
    remove = {r.lower() for r in remove}
    try:
        with open(path, encoding="utf-8", newline="") as f:
            lines = f.read().splitlines(keepends=True)
    except FileNotFoundError:
        with open(resource("apps.default.conf"), encoding="utf-8", newline="") as f:
            lines = f.read().splitlines(keepends=True)
    nl = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    start = next((n for n, line in enumerate(lines) if line.strip().lower() == "[hidden]"), None)
    if start is None:                                   # (someone deleted the section)
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += nl
        lines += [nl, "[hidden]" + nl]
        start = len(lines) - 1
    end = next((n for n in range(start + 1, len(lines)) if lines[n].strip().startswith("[")), len(lines))
    section = [line for line in lines[start + 1:end] if _rule_text(line).lower() not in remove]
    last = max((n for n, line in enumerate(section) if line.strip()), default=-1)   # (before the blank lines)
    if section and last >= 0 and not section[last].endswith(("\n", "\r")):
        section[last] += nl
    section[last + 1:last + 1] = [a + nl for a in add]
    if end < len(lines) and (not section or section[-1].strip()):
        section.append(nl)                              # (a blank line before the next section)
    text = "".join(lines[:start + 1] + section + lines[end:])
    tmp = path + ".new"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


def app_rule_lines(path):
    """The person's own [hidden] lines: (left out, counted after all ("-name"))."""
    hidden, shown, section = [], [], None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                text = _rule_text(line)
                if text.startswith("[") and text.endswith("]"):
                    section = text[1:-1].strip().lower()
                elif text and section == "hidden":
                    (shown.append(text[1:].strip()) if text.startswith("-") else hidden.append(text))
    except OSError:
        pass
    return hidden, shown


def system_names(rules, known):
    """{lower case: name} of the parts of the system among the apps Petaltime knows (known: {lower case id
    or name: name}): listed in system-apps.conf by that name, or every program behind the name is ("Emoji
    Selector" is plasma-emojier; "Discover" isn't one, though its update notifier is)."""
    ids = {}
    for key, name in known.items():
        if key != name.lower():
            ids.setdefault(name, []).append(rules.system.matches(key))
    return {name.lower(): name for name in set(known.values()) if name.lower() != "desktop-shell"
            and (rules.system.matches(name.lower()) or (ids.get(name) and all(ids[name])))}


def system_suggestions(rules, known, shown):
    """Parts of the system among the apps Petaltime knows that aren't counted: what "count an app" can
    offer besides the apps someone left out. shown: the "-name" lines."""
    counted = {s.lower() for s in shown}
    return sorted((name for low, name in system_names(rules, known).items() if low not in counted), key=str.lower)


def change_app_rules(rules, action, text, known):
    """Checks what someone typed, then changes apps.conf. known: {lower case: name} of the apps and
    websites Petaltime knows. Returns {"ok": bool, "message": str, "suggestions": [...]}."""
    def no(message, suggestions=()):
        return {"ok": False, "message": message, "suggestions": list(suggestions)}
    if action not in ("hide", "count"):
        return no("Choose whether to count the app or not.")
    name, why = clean_app_name(text)
    if why:
        return no(why)
    rules.refresh()
    low = name.lower()
    hidden, shown = app_rule_lines(rules.path)
    mine = [h for h in hidden if h.lower() == low]                     # its own line(s)
    patterns = [h for h in hidden if ("*" in h or "?" in h) and IdSet([h]).matches(low)]
    system = rules.system.matches(low) or low in system_names(rules, known)
    counted_anyway = [x for x in shown if x.lower() == low]
    nice = known.get(low, name)
    typed = name if len(name) <= 40 else name[:39] + "…"      # (for messages)
    try:
        if action == "hide":
            if mine or patterns:
                return no(f"Petaltime already doesn't count “{nice}”" +
                          (f" (because of the line “{patterns[0]}” in apps.conf)." if patterns and not mine else "."))
            if system and not counted_anyway:
                return no(f"Petaltime already doesn't count “{nice}”: it's a part of the system.")
            if low not in known and not system:
                return no(f"Petaltime doesn't know an app called “{typed}”. Check the spelling, or choose one "
                          "from the list.", [known[k] for k in difflib.get_close_matches(low, list(known), 3, 0.6)])
            if counted_anyway:              # (it's a part of the system again: not listed)
                edit_hidden_section(rules.path, remove=["-" + x for x in counted_anyway])
                message = f"Petaltime doesn't count “{nice}” as an app anymore: it's a part of the system again."
            else:
                edit_hidden_section(rules.path, add=[nice])
                message = f"Petaltime doesn't count “{nice}” anymore. Its time so far is left out too."
        else:
            if patterns and not mine:
                return no(f"“{nice}” isn't counted because of the line “{patterns[0]}” in apps.conf, which can match "
                          "other apps too. Change that line there.")
            if mine:
                edit_hidden_section(rules.path, remove=mine)
                message = f"Petaltime counts “{nice}” now, its earlier time too."
            elif system and not counted_anyway:
                edit_hidden_section(rules.path, add=["-" + nice])
                message = (f"Petaltime counts “{nice}” as an app now. It's a part of the system, so it wasn't "
                           "counted before.")
            elif low in known or counted_anyway:
                return no(f"Petaltime already counts “{nice}”. Apps count by themselves as soon as you use them.")
            else:
                close = difflib.get_close_matches(low, list(known), 3, 0.6)
                return no(f"Petaltime doesn't know an app called “{typed}”. Check the spelling, or choose one "
                          "from the list.", [known[k] for k in close])
    except ValueError:
        return no("apps.conf isn't saved as UTF-8 text, so Petaltime can't change it. Open it, save it as UTF-8, "
                  "and try again.")
    except OSError as e:
        return no(f"Couldn't save apps.conf: {e.strerror or e}.")
    return {"ok": True, "message": message, "suggestions": []}


# ---------------------------------------------------------------- Steam games
STEAM_APP = re.compile(r"^(?:steam_app_|steam game )(\d+)$", re.I)


def steam_app_id(ident):
    """'steam_app_620' (how Steam names a game's window) -> '620'. Also matches 'Steam game 620'."""
    m = STEAM_APP.match(str(ident or "").strip())
    return m.group(1) if m and m.group(1) != "0" else None


def _vdf_values(text, key):
    """Every value of "key" in one of Steam's text (VDF/ACF) files."""
    return [v.replace('\\"', '"').replace("\\\\", "\\")
            for v in re.findall(r'^\s*"%s"\s+"((?:[^"\\]|\\.)*)"' % re.escape(key), text, re.M | re.I)]


class SteamGames:
    """Names of the Steam games installed on this computer, read from Steam's own files
    (steamapps/appmanifest_<id>.acf in every Steam library folder). Nothing is downloaded."""
    RECHECK = 30   # seconds between looks for newly installed games

    def __init__(self, roots=None):
        self.roots = roots
        self.names, self.stamp, self.checked = {}, None, 0.0

    @staticmethod
    def default_roots():
        home = os.path.expanduser("~")
        if sys.platform == "win32":
            return [os.path.join(os.environ.get(v, ""), "Steam") for v in ("ProgramFiles(x86)", "ProgramFiles")
                    if os.environ.get(v)]
        return [os.path.join(home, p) for p in (
            ".steam/steam", ".steam/root", ".steam/debian-installation", ".local/share/Steam",
            ".var/app/com.valvesoftware.Steam/.local/share/Steam", "snap/steam/common/.local/share/Steam")]

    def _libraries(self):
        libs = []
        for root in self.roots if self.roots is not None else self.default_roots():
            apps = os.path.join(root, "steamapps")
            if not os.path.isdir(apps):
                continue
            libs.append(apps)
            try:
                with open(os.path.join(apps, "libraryfolders.vdf"), encoding="utf-8", errors="replace") as f:
                    libs += [os.path.join(p, "steamapps") for p in _vdf_values(f.read(), "path")]
            except OSError:
                pass
        return [lib for lib in dict.fromkeys(map(os.path.realpath, libs)) if os.path.isdir(lib)]

    def _refresh(self):
        now = time.time()
        if self.stamp is not None and now - self.checked < self.RECHECK:
            return
        self.checked = now
        libs = self._libraries()
        stamp = []
        for lib in libs:
            try:
                stamp.append((lib, os.stat(lib).st_mtime))
            except OSError:
                pass
        if stamp == self.stamp:
            return
        self.stamp, names = stamp, {}
        for lib in libs:
            try:
                files = [f for f in os.listdir(lib) if f.startswith("appmanifest_") and f.endswith(".acf")]
            except OSError:
                continue
            for fn in files:
                try:
                    with open(os.path.join(lib, fn), encoding="utf-8", errors="replace") as f:
                        text = f.read()
                except OSError:
                    continue
                appid, name = _vdf_values(text, "appid"), _vdf_values(text, "name")
                appid = appid[0] if appid else fn[len("appmanifest_"):-len(".acf")]
                if name and name[0].strip():
                    names.setdefault(appid, name[0].strip())
        self.names = names

    def kinds(self):
        """{name in lower case: "games"} for everything installed with Steam, except Steam's own helpers."""
        self._refresh()
        return {n.lower(): "games" for n in self.names.values() if not n.lower().startswith(("proton", "steam linux", "steamworks"))}

    def name(self, ident):
        """The game's real name for 'steam_app_<id>', 'Steam game <id>' or a bare id;
        'Steam game <id>' when it isn't installed (so a raw 'steam_app_<id>' is never shown)."""
        appid = str(ident) if str(ident).isdigit() else steam_app_id(ident)
        if not appid:
            return None
        self._refresh()
        return self.names.get(appid) or f"Steam game {appid}"


# ---------------------------------------------------------------- platform interface
class Platform:
    """What the tracker needs from the operating system. Subclassed per platform."""
    name = "unknown"
    commands_supported = False   # whether shell commands are timed on this platform
    cmd_log = None               # path of the command log the shell hooks write
    update_how = ""              # one line telling people how to update (shown with update notices)
    update_command = ""          # the command that updates it, when there is one (copied for people)

    def app_name(self, ids, pid=None):
        """Display name for an app identified by window class / app id / program name."""
        raise NotImplementedError

    def read_audio(self, skip=None):
        """[(stream_key, ids, pid, loud_now)] for every stream currently playing.
        loud_now: whether it actually made sound just now (None = can't tell, counts).
        skip(ids) -> True for streams that don't need checking (hidden, or logged by the extension)."""
        return []

    def thread_init(self):
        """Called once in the background sound thread (Windows sets up COM there)."""

    def describe(self):
        return {}

    def installed_apps(self):
        """The apps installed here, for checking names people type: {id or name: the name shown in reports}."""
        return {}

    def app_kinds(self):
        """What this system says about its apps: {name in lower case: one of recap.KINDS}."""
        return {}

    def has_desktop(self):
        """False on a computer without a desktop (a server): then only terminal commands are counted."""
        return True

    asks_on_dashboard = False    # whether the dashboard asks for the browser the first time (Linux asks in a terminal)

    def find_extension(self):
        """Whether a browser has the extension: "ok", "downloaded" or "missing" (see webext.find)."""
        return "ok"

    def give_extensions(self, choice):
        """Gets the chosen extensions ready to add (see webext.prepare). Returns {family: path}."""
        return {}


# ---------------------------------------------------------------- tracker
# Errors about one value (broken text, a number that's too big), not about the database.
UNSAVABLE = (UnicodeError, OverflowError, sqlite3.IntegrityError, sqlite3.InterfaceError, sqlite3.ProgrammingError)


def save_problem(error):
    """Why saving failed and what to do about it, for people: (why, what to do)."""
    text = str(error).lower()
    try:
        full = "full" in text or shutil.disk_usage(store.DATA_DIR).free < 1_000_000
    except OSError:
        full = False
    if full:
        return "the disk is full", "Free up some space before you shut down the computer."
    if "readonly" in text or "unable to open" in text:
        return "it isn't allowed to write to its folder", f"The folder is {store.DATA_DIR}."
    if "locked" in text:
        return "another program is using its database", "If you opened it in another program, close that one."
    if "malformed" in text or "not a database" in text:
        return "its database is damaged", f"The file is {store.DB_PATH}."
    return f"the database said “{error}”", ""


def savable(name):
    """A name without broken characters, which a database can't store (half an emoji in a window's name...)."""
    return name and str(name).encode("utf-8", "replace").decode("utf-8")


class Tracker:
    def __init__(self, platform, config_path):
        self.platform = platform
        self.lock = threading.RLock()
        self.trouble = None         # why the last save failed (an sqlite3.Error)
        self.saved_at = time.time() # when everything was last saved
        self.real = True            # False: the database couldn't be opened, self.db only stands in (see store.stand_in)
        self.shown = True           # whether self.db has the history in it
        try:
            self.db = store.connect()
        except sqlite3.Error as e:  # (a full disk, at start: count in memory, and keep trying)
            log("can't open the database, counting in memory and trying again every minute:", repr(e))
            self.trouble, self.real = e, False
            self.db, self.shown = store.stand_in()
        self.rules = AppRules(config_path, platform.name)
        self.rules.refresh()
        self.update = None          # what newer_release() found, when there's a newer version
        self.open_windows = set()   # window classes / app ids currently open (not minimized)
        self.idle = False
        self.locked = False
        self.away_since = None      # your last keyboard/mouse input, while idle or locked
        self._sound_cut = False     # whether sound has been trimmed back to away_since yet
        self.quiet_apps = set()     # names of sound apps that stop counting while you're away
        self.focus = None           # name of the focused app, if it's one that counts
        self.focus_system = False   # a part of the system is focused (counts in the total, not as an app)
        self.zoom_meeting = False
        self.web = {}               # browser family -> (set of sites, last report time)
        self.open = {}              # (kind, name) -> [rowid|None, start, end, (kind, name)]
        self.closed = []            # closed intervals that aren't saved yet
        self.cuts = []              # trimmed sound that isn't saved yet: (left at, trimmed at, app names)
        self._audio = (0.0, [])
        self._extension = (0.0, "ok")     # when we last looked for the extension in the browsers, and the answer
        self._extension_in_files = False  # whether looking there has ever found it
        self.last_loud = {}         # stream key -> last time it made sound
        self.last_prune = 0.0
        self.first_start = None     # when the history starts, once looked up (see _first)
        self._last_window = None
        self.started = time.monotonic()
        self.newest_at_start = self.db.execute("SELECT MAX(end) FROM intervals").fetchone()[0]
        if self.real:
            self.tidy()

    def tidy(self):
        """Once at start: older versions' leftovers in the database."""
        with store.transaction(self.db):
            self.fix_steam_names()
            self.forget_system_apps()

    def reconnect(self):
        """The database couldn't be opened when Petaltime started: try again. Raises sqlite3.Error if it still can't."""
        if self.real:
            return
        db = store.connect()
        old, self.db, self.real, self.shown = self.db, db, True, True
        old.close()
        self.newest_at_start = db.execute("SELECT MAX(end) FROM intervals").fetchone()[0]
        self.first_start = None
        log("the database can be opened again")
        self.tidy()

    def name(self, ids, pid=None):
        return savable(self.rules.rename(*ids) or self.platform.app_name(ids, pid))

    # --- inputs
    def set_window(self, ids, pid=None, zoom=False, windows=()):
        """ids: identifiers of the focused window (class, app id, program...), most specific first."""
        state = (tuple(ids), pid, bool(zoom), frozenset(w.lower() for w in windows if w))
        with self.lock:
            if state == self._last_window:
                return
            self._last_window = state
            ids = [i for i in ids if i]
            self.focus, self.focus_system = None, False
            name = self.name(ids, pid) if ids else None
            if not ids or self.rules.is_hidden(*ids, name):
                pass
            elif self.rules.is_system(*ids, name=name):
                self.focus_system = True
            else:
                self.focus = name
            self.zoom_meeting = bool(zoom)
            self.open_windows = set(state[3])
            self.tick()

    def desktop_gone(self):
        """You logged out, or the desktop stopped: nothing is focused or locked until it reports again."""
        with self.lock:
            self.set_window([])
            self.set_idle(False)
            self.set_locked(False)

    def set_idle(self, idle):
        with self.lock:
            if idle != self.idle:
                self.idle = idle
                self._note_away()
                self.tick()

    def set_locked(self, locked):
        with self.lock:
            if bool(locked) != self.locked:
                self.locked = bool(locked)
                self._note_away()
                self.tick()

    def _note_away(self):
        if self.idle or self.locked:
            left = time.time() - (IDLE_SECS if self.idle else 0)   # idle is reported IDLE_SECS late
            if self.away_since is None or left < self.away_since:
                self.away_since = left
        else:
            self.away_since, self._sound_cut = None, False

    def away(self, now):
        """Away from the computer: screen locked, or no keyboard/mouse for AWAY_SECS."""
        return self.away_since is not None and (self.locked or now - self.away_since >= AWAY_SECS)

    def set_web(self, sites, family="firefox"):
        family = family if family in BROWSERS else "firefox"
        with self.lock:
            self.web[family] = ({savable(s)[:253] for s in sites[:50]
                                 if s and isinstance(s, str) and not self.rules.is_hidden(s)}, time.time())

    def web_alive(self, now):
        return {f for f, (_, seen) in self.web.items() if abs(now - seen) < WEB_FRESH}   # (abs: the clock can be set back)

    def extension_state(self):
        """"ok" if a browser has the extension, else "downloaded" or "missing"."""
        now = time.time()
        with self.lock:
            if self.web_alive(now):
                return "ok"
            seen = max((t for _, t in self.web.values()), default=0)
            checked, state = self._extension
        if now - checked > EXTENSION_EVERY:
            try:
                state = self.platform.find_extension()
            except Exception as e:
                log("looking for the browser extension failed:", repr(e))
                state = "ok"     # (don't bother people about something we can't check)
            with self.lock:
                self._extension = (now, state)
                self._extension_in_files |= state == "ok"
        if state != "ok" and not self._extension_in_files and now - seen < 86400:
            return "ok"          # a browser with its files somewhere unusual, closed at the moment
        return state

    def start_audio(self):
        """Check sound in a background thread: listening to streams takes a moment, and that
        mustn't hold up window switches, idle changes or the dashboard."""
        threading.Thread(target=self._audio_loop, name="sound", daemon=True).start()

    def _audio_loop(self):
        try:
            self.platform.thread_init()
        except Exception as e:
            log("sound thread setup failed:", e)
        while True:
            started = time.time()
            self.sample_audio()
            time.sleep(max(1.0, TICK - (time.time() - started)))

    def sample_audio(self):
        now = time.time()
        with self.lock:
            alive = self.web_alive(now)
        rules = self.rules

        def skip(ids):
            return rules.ignores_sound(*ids) or browser_family(*ids) in alive
        try:
            streams = self.platform.read_audio(skip)
        except Exception as e:  # never let a sound-system hiccup stop tracking
            log("reading sound failed:", repr(e))
            streams = []
        apps = set()
        with self.lock:
            for key, ids, pid, loud in streams:
                if skip(ids):
                    continue
                if loud is None or loud:
                    self.last_loud[key] = now
                if abs(now - self.last_loud.get(key, 0)) < AUDIO_HOLD:
                    name, family = self.name(ids, pid) or "Unknown", browser_family(*ids)
                    if rules.is_hidden(name):      # (hidden by the name shown in reports)
                        continue
                    listen = family is not None or rules.is_listen(*ids)   # (browsers: videos)
                    if not listen:
                        self.quiet_apps.add(name)
                    apps.add((name, family, listen))
            self.last_loud = {k: t for k, t in self.last_loud.items() if abs(now - t) < AUDIO_HOLD}
            changed = set(self._audio[1]) != apps
            self._audio = (now, list(apps))
            if changed:
                self.tick()   # start/stop counting now rather than at the next tick

    def audio_apps(self, now):
        """(name, browser family, listen) for every app that made sound in the last AUDIO_HOLD
        seconds. listen: its sound counts even while you're away (see LISTEN_APPS)."""
        if now - self._audio[0] > 3 * TICK + 5:   # sound thread stuck: don't keep counting old results
            return []
        return self._audio[1]

    # --- sampling
    def active_keys(self, now):
        keys = set()
        here = not self.idle and not self.locked
        if self.focus and here:
            keys.add(("focus", self.focus))
        elif self.focus_system and here:
            keys.add(("system", "system"))   # at the computer, but not in an app: the total only
        alive = self.web_alive(now)
        for f in alive:
            keys |= {("web", s) for s in self.web[f][0]}
        away = self.away(now)
        for name, family, listen in self.audio_apps(now):
            if family in alive:
                continue  # the extension already logs this browser's sound by website
            if away and not listen:
                continue  # e.g. a game's lobby music while you're making food
            keys.add(("audio", name))
        if self.zoom_meeting:
            keys.add(("meeting", self.name(["zoom", "zoom.exe", "us.zoom.zoom"])))
        if here:
            for app_id, name in self.rules.always.items():
                if app_id in self.open_windows:
                    keys.add(("always", name or self.name([app_id])))
        return keys

    def tick(self):
        with self.lock:
            self.rules.refresh()
            now = time.time()
            if self.away(now) and not self._sound_cut:
                self._sound_cut = True
                self.cut_sound(self.away_since)
            keys = self.active_keys(now)
            for k in list(self.open):
                iv = self.open[k]
                # A long gap (suspend), or the clock was set back: what was counted until then stays as it is.
                stale = not -1 <= now - iv[2] <= GAP
                if k not in keys or stale:
                    if not stale:
                        iv[2] = max(iv[2], now)
                    self.closed.append(iv)
                    del self.open[k]
            for k in keys:
                if k in self.open:
                    self.open[k][2] = max(self.open[k][2], now)
                else:
                    self.open[k] = [None, now, now, k]

    def cut_sound(self, cut):
        """You left the computer at `cut`: sound from apps that don't count while you're away
        stops counting from then on, including what was already counted or saved since."""
        names, now = sorted(self.quiet_apps), time.time()
        if not names:
            return
        for k in [k for k in self.open if k[0] == "audio" and k[1] in self.quiet_apps]:
            self.closed.append(self.open.pop(k))
        for iv in self.closed:
            # (one that starts later than now is from before the clock was set back: leave it alone)
            if iv[3][0] == "audio" and iv[3][1] in self.quiet_apps and iv[1] <= now and iv[2] > cut:
                iv[2] = max(iv[1], cut)
        self.cuts.append((cut, now, names))
        try:
            with store.transaction(self.db):
                self.save_cuts()
            self.cuts = []
        except sqlite3.Error as e:      # (counting goes on; the next flush tries again)
            log("trimming sound failed, trying again later:", repr(e))

    def save_cuts(self):
        """Trim saved sound (see cut_sound), by the same rules. Caller commits."""
        for cut, when, names in self.cuts:
            self.db.execute(f"UPDATE intervals SET end = max(start, ?) WHERE kind = 'audio' AND end > ? AND start <= ? "
                            f"AND name IN ({','.join('?' * len(names))})", [cut, cut, when] + names)

    def flush(self):
        """Write everything to disk. Saving can fail (a full disk, a locked database...): then this raises, and
        everything that wasn't saved is still in memory (or in the command log) for the next flush.
        So nothing is forgotten, and no interval gets its row id, until the commit has succeeded."""
        with self.lock:
            try:
                self.reconnect()
                self.save_intervals()
                self.ingest_commands()
            except sqlite3.Error as e:
                self.trouble = e
                raise
            self.trouble, self.saved_at, self.first_start = None, time.time(), None
            self.prune()

    def save_intervals(self):
        rowids = []      # (interval, its row id once this is saved)
        gone = []        # intervals whose row was deleted by someone else
        with store.transaction(self.db):
            self.save_cuts()
            for iv in self.closed + list(self.open.values()):
                rowid, a, b, (kind, name) = iv
                try:
                    if rowid is not None:
                        if not self.db.execute("UPDATE intervals SET end=? WHERE id=?", (b, rowid)).rowcount:
                            gone.append(iv)
                    elif b - a >= 1:
                        rowids.append((iv, self.db.execute(
                            "INSERT INTO intervals(kind, name, start, end) VALUES (?,?,?,?)",
                            (kind, name, a, b)).lastrowid))
                except UNSAVABLE as e:      # (trying again won't help, and it mustn't hold up the rest)
                    log(f"can't save {kind} {name!r}, leaving it out:", repr(e))
        for iv, rowid in rowids:
            iv[0] = rowid
        for iv in gone:      # (deleted on purpose: count on from here)
            iv[0], iv[1] = None, iv[2]
        self.closed, self.cuts = [], []

    def cant_save(self):
        """The note for the dashboard and the terminal while saving fails; None when all is well."""
        with self.lock:
            error, since = self.trouble, time.localtime(self.saved_at)
        if error is None:
            return None
        why, todo = save_problem(error)
        when = time.strftime("%H:%M" if since[:3] == time.localtime()[:3] else "%d %B, %H:%M", since)
        hidden = "" if self.shown else " Your earlier time isn't shown until then, but it's still there."
        return (f"Petaltime can't save right now: {why}. Your time since {when} is only in memory, "
                f"and Petaltime tries again every minute.{hidden} {todo}").strip()

    def fix_steam_names(self):
        """Older versions could save a Steam game as "Steam_app_<id>", and a game that isn't installed
        is saved as "Steam game <id>". Give those the game's real name as soon as it's known."""
        with self.lock:
            olds = [r[0] for r in self.db.execute(
                "SELECT DISTINCT name FROM intervals WHERE kind != 'web' "
                "AND (lower(name) LIKE 'steam_app_%' OR lower(name) LIKE 'steam game %')")]
            for old in olds:
                appid = steam_app_id(old)
                new = appid and self.name([f"steam_app_{appid}"])
                if new and new != old and not new.lower().startswith("steam_app_"):
                    n = self.db.execute("UPDATE intervals SET name=? WHERE name=? AND kind != 'web'",
                                        (new, old)).rowcount
                    log(f"renamed {old} to {new} ({n} entries)")

    def forget_system_apps(self):
        """Older versions listed some parts of the system as apps. Once: their window time becomes
        plain screen time (in the total, not listed), and sound they passed along is dropped
        (the app that really made the sound was counted too)."""
        if store.load_settings().get("system_apps_cleanup", 0) >= SYSTEM_CLEANUP:
            return
        with self.lock:
            moved = self.db.execute(
                f"UPDATE intervals SET kind='system', name='system' WHERE kind='focus' "
                f"AND name IN ({','.join('?' * len(OLD_SYSTEM_WINDOWS))})", sorted(OLD_SYSTEM_WINDOWS)).rowcount
            dropped = self.db.execute(
                f"DELETE FROM intervals WHERE kind='audio' "
                f"AND name IN ({','.join('?' * len(OLD_SYSTEM_SOUNDS))})", sorted(OLD_SYSTEM_SOUNDS)).rowcount
        if moved or dropped:
            log(f"system parts are no longer listed as apps: {moved} window and {dropped} sound entries tidied")
        try:
            store.save_setting("system_apps_cleanup", SYSTEM_CLEANUP)
        except OSError as e:      # (a full disk: it runs again next time, which does no harm)
            log("could not note that system parts were tidied:", e)

    def clock_is_odd(self):
        """The clock says nothing was tracked for over a month. Perhaps that's true (a long holiday), but if the
        computer started with a wrong date, deleting "old" time now would delete everything. So wait a day."""
        return (self.newest_at_start is not None and time.time() - self.newest_at_start > LONG_PAUSE
                and time.monotonic() - self.started < 86400)

    def prune(self):
        """Delete what's older than the history is kept. Runs at most once an hour."""
        if abs(time.time() - self.last_prune) < 3600:
            return
        self.last_prune = time.time()
        with store.transaction(self.db):
            self.fix_steam_names()
            self.remember_kinds()
        if self.clock_is_odd():
            return log("nothing was tracked for over a month: waiting a day before deleting old time, in case the clock is wrong")
        with store.transaction(self.db):
            keep = store.history(self.db)
            deleted = store.prune(self.db, *store.history_cutoffs(keep))
        self.first_start = None
        if deleted["intervals"] or deleted["commands"]:
            log(f"history ({store.HISTORY[keep][0]}; commands {store.COMMAND_MONTHS} months): removed {deleted}")

    @staticmethod
    def read_cmd_log(path):
        rows = []
        if not path:
            return rows
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    parts = line.rstrip("\n").split("\t", 4)
                    if len(parts) != 5:
                        continue
                    try:
                        cmd = store.clean_text(parts[4])
                        start, took, code = int(parts[0]) / 1e6, max(0, int(parts[1]) / 1e6), int(parts[2])
                    except (ValueError, OverflowError):
                        continue
                    # (a damaged line must not get into the database, or stop everything else from being saved)
                    if cmd and 0 < start < MAX_TIME and took < MAX_TIME and abs(code) < 2 ** 32:
                        rows.append((start, took, code, store.clean_text(parts[3]), cmd))
        except FileNotFoundError:
            pass
        except OSError as e:      # (e.g. made by a root shell)
            log("can't read the command log:", repr(e))
        return rows

    def unsaved_commands(self):
        """Commands that aren't in the database yet, for reports: (command, seconds, exit code, start)"""
        path = self.platform.cmd_log
        return [(cmd, took, code, start) for p in ((path + ".ingest", path) if path else ())
                for start, took, code, _cwd, cmd in self.read_cmd_log(p)]

    def ingest_commands(self):
        """Move the command log into the database. The file is only deleted once its commands are saved."""
        path = self.platform.cmd_log
        if not path:
            return
        tmp = path + ".ingest"
        for leftover in (True, False):      # first what an earlier try couldn't save
            if not leftover:
                try:
                    os.replace(path, tmp)
                except FileNotFoundError:
                    return
            rows = self.read_cmd_log(tmp)
            if leftover:      # (maybe we were stopped between saving these and deleting the file)
                rows = [r for r in rows if not self.db.execute(
                    "SELECT 1 FROM commands WHERE start = ? AND cmd = ?", (r[0], r[4])).fetchone()]
            if rows:
                with store.transaction(self.db):
                    self.db.executemany("INSERT INTO commands(start, duration, exit, cwd, cmd) VALUES (?,?,?,?,?)", rows)
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass

    def reset(self, rng):
        """Delete everything tracked since the start of today / this week / this month."""
        with self.lock:
            self.flush()
            since = store.range_bounds(rng)[0].timestamp()
            with store.transaction(self.db):
                deleted = store.reset(self.db, since)
            self.first_start = None
            now = time.time()  # anything still open continues as a fresh interval from now
            for k in self.open:
                self.open[k] = [None, now, now, k]
            return deleted

    def kind_finder(self):
        with self.lock:
            remembered = store.remembered_kinds(self.db)
        return recap.kind_finder(recap.read_kinds(resource("kinds.conf")), {**remembered, **self.platform.app_kinds()}, recap.chosen_kinds())

    def remember_kinds(self):
        """The system only knows what kind of app something is while it's installed. Note it down for everything that
        was used, so a game is still a game in a recap after it's gone (caller commits)."""
        try:
            kinds = self.platform.app_kinds()
        except Exception as e:      # (a broken shortcut file mustn't stop anything else)
            log("looking up kinds of apps failed:", repr(e))
            return
        store.remember_kinds(self.db, kinds)

    def recaps(self, period):
        """Which recaps there are, and the kinds an app can have."""
        now = store.range_bounds("today")[2]
        return {"periods": recap.periods(period, self._first(), now), "kinds": recap.KINDS, "keep": self.history()["keep"]}

    def _first(self):
        """When the history starts. (Remembered until the next save: looking it up means reading all of it.)"""
        with self.lock:
            if self.first_start is None:
                self.first_start = self.db.execute("SELECT MIN(start) FROM intervals").fetchone()[0]
            return self.first_start

    def recap(self, period, start):
        """On its own connection: a year is a lot to add up, and counting mustn't wait for it."""
        with self.lock:
            self.rules.refresh()
            extra = [(k[0], k[1], a, b) for _, a, b, k in self.closed + list(self.open.values())]
            cmds = self.unsaved_commands()
            here = store.range_bounds("today")[2], self.kind_finder(), self.rules.is_hidden, extra, cmds
            if not self.real:           # (no database of its own to be had: the stand-in, then)
                return recap.recap(self.db, period, start, *here)
        db = store.connect()
        try:
            return recap.recap(db, period, start, *here)
        finally:
            db.close()

    def history(self):
        with self.lock:
            return store.history_info(self.db)

    def change_history(self, keep, sure=False):
        with self.lock:
            self.flush()
            self.first_start = None
            return store.change_history(self.db, keep, sure)

    def export(self, form, commands=False):
        with self.lock:
            self.flush()       # (an interval that's partly saved would be counted from both places)
            self.rules.refresh()
            return store.export_text(store.export_days(self.db, hidden=self.rules.is_hidden, commands=commands), form)

    def summary(self, rng, sort="time", order="desc"):
        """Report without writing to disk: unsaved intervals and commands come from memory
        (live views refresh every second, so they must not cause a write each time)."""
        with self.lock:
            self.rules.refresh()
            extra = [(k[0], k[1], a, b) for _, a, b, k in self.closed + list(self.open.values())]
            cmds = self.unsaved_commands()
            out = store.summarize(self.db, rng, extra_intervals=extra, extra_commands=cmds, sort=sort, order=order,
                                  hidden=self.rules.is_hidden)
        out["commands_supported"] = self.platform.commands_supported
        out["theme"] = store.load_theme()
        out["update"] = self.update
        out["cant_save"] = self.cant_save()
        out["extension"] = self.extension_state()
        out["ask_browser"] = (self.platform.asks_on_dashboard and out["extension"] != "ok"
                              and store.browser_choice() is None)
        out["desktop"] = self.platform.has_desktop()
        out["recap"] = recap.newest_finished(self._first(), store.range_bounds("today")[2])
        return out

    # --- which apps count (the dashboard's Apps menu, the live view's "a")
    def known_apps(self):
        """Every app and website Petaltime knows of: installed, open, or in the history.
        {lower case: as it's written}"""
        known = {}
        try:
            installed = self.platform.installed_apps()
        except Exception as e:      # (a broken shortcut file mustn't break the menu)
            log("looking for installed apps failed:", repr(e))
            installed = {}
        for key, name in installed.items():      # ids and names -> the name shown in reports
            known.setdefault(str(key).lower(), str(name))
        with self.lock:
            for (name,) in self.db.execute("SELECT DISTINCT name FROM intervals WHERE kind != 'system'"):
                known[name.lower()] = name       # (the names shown in reports win)
            for i in self.open_windows:
                known.setdefault(i.lower(), self.name([i]) or i)
        return known

    def app_rules(self):
        """For the Apps menu: what isn't counted, the parts of the system that are counted after all,
        and suggestions (known: every app and website; system: parts of the system that could be counted)."""
        known = self.known_apps()
        with self.lock:
            self.rules.refresh()
            hidden, shown = app_rule_lines(self.rules.path)
            system = system_suggestions(self.rules, known, shown)
        return {"hidden": hidden, "shown": shown, "known": sorted(set(known.values()), key=str.lower), "system": system}

    def change_apps(self, action, text):
        """action "hide" (don't count it) or "count" (count it). Returns {"ok", "message", ...}."""
        result = change_app_rules(self.rules, action, text, self.known_apps())
        if result["ok"]:
            self.reapply_rules()
        return {**result, **self.app_rules()}

    def reapply_rules(self):
        """apps.conf changed: count (or stop counting) the focused window right away."""
        with self.lock:
            self.rules.mtime = None
            self.rules.refresh()
            state, self._last_window = self._last_window, None
            if state:
                self.set_window(list(state[0]), state[1], state[2], state[3])
            self.tick()

    def status(self):
        now, extension = time.time(), self.extension_state()
        with self.lock:
            return {
                "version": VERSION,
                "platform": self.platform.name,
                "backends": self.platform.describe(),
                "idle": self.idle, "locked": self.locked, "away": self.away(now),
                "focus": self.focus or ("(a part of the system, not an app)" if self.focus_system else None),
                "zoom_meeting": self.zoom_meeting,
                "open_windows": sorted(self.open_windows),
                "focused_ids": list(dict.fromkeys(i for i in (self._last_window or ((),))[0] if i)),
                "counting_now": sorted(f"{k}: {n}" if k != "system" else "screen time only (a part of the system)"
                                       for k, n in self.open),
                "browser_extension_seen_secs_ago": {f: round(now - seen) for f, (_, seen) in self.web.items()},
                "extension": extension,
                "update_available": self.update,
                "cant_save": self.cant_save(),
                "config": self.rules.path,
                "database": store.DB_PATH,
            }


# ---------------------------------------------------------------- web server
EXT_ORIGINS = ("moz-extension://", "chrome-extension://", "extension://")


def make_handler(tracker):
    allowed_hosts = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}

    class Handler(BaseHTTPRequestHandler):
        timeout = 10    # (seconds: a client that stops halfway through doesn't keep a thread forever)

        def log_message(self, fmt, *a):
            if os.environ.get("PETALTIME_DEBUG") or os.environ.get("SCREENTIME_DEBUG"):
                log(self.command, self.path, "Host=" + str(self.headers.get("Host")),
                    "Origin=" + str(self.headers.get("Origin")), fmt % a)

        def _ext_origin(self):
            # Only browser extensions may post data; ordinary web pages may not.
            origin = self.headers.get("Origin") or ""
            return origin if origin.startswith(EXT_ORIGINS) else None

        def _send(self, code, body, ctype="application/json", filename=None):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            if self._ext_origin():
                self.send_header("Access-Control-Allow-Origin", self._ext_origin())
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _host_ok(self):
            # Blocks DNS rebinding: only answer requests addressed to localhost.
            if self.headers.get("Host") not in allowed_hosts:
                self._send(403, {"error": "forbidden"})
                return False
            return True

        def do_GET(self):
            self._answer(self._get)

        def do_POST(self):
            self._answer(self._post)

        def _answer(self, handle):
            try:
                handle()
            except ConnectionError:          # (the page was closed before the answer was finished)
                self.close_connection = True
            except (sqlite3.Error, OSError) as e:      # (a full disk...: say so, instead of just hanging up)
                log(self.command, urlparse(self.path).path, "failed:", repr(e))
                self._send(500, {"error": "Petaltime couldn't save that: " + save_problem(e)[0]})

        def _get(self):
            if not self._host_ok():
                return
            url = urlparse(self.path)
            if url.path == "/":
                # The chosen colours are put into the page itself, so it never flashes pink while loading.
                theme = store.load_theme()
                style = f'<html lang="en" style="--c1: {theme["primary"]}; --c2: {theme["secondary"]}">'
                with open(resource("dashboard.html"), "rb") as f:
                    page = f.read().replace(b'<html lang="en">', style.encode(), 1)
                self._send(200, page, "text/html; charset=utf-8")
            elif url.path in ("/icon.png", "/favicon.ico"):   # the browser tab's icon
                try:
                    with open(resource("icon-small.png"), "rb") as f:
                        self._send(200, f.read(), "image/png")
                except FileNotFoundError:
                    self._send(404, {"error": "not found"})
            elif url.path == "/" + webext.XPI:   # Firefox-type browsers offer to add it when you open this
                try:
                    with open(webext.signed_xpi(), "rb") as f:
                        self._send(200, f.read(), "application/x-xpinstall")
                except FileNotFoundError:
                    self._send(404, {"error": "not found"})
            elif url.path == "/api/theme":
                self._send(200, store.load_theme())
            elif url.path == "/api/now":      # (what open pages and live views ask for every few seconds)
                self._send(200, {"theme": store.load_theme(), "cant_save": tracker.cant_save()})
            elif url.path == "/api/status":
                self._send(200, tracker.status())
            elif url.path == "/api/summary":
                query = parse_qs(url.query)
                rng, sort = query.get("range", ["today"])[0], query.get("sort", ["time"])[0]
                order = query.get("order", ["desc"])[0]
                if rng not in store.RANGES:
                    return self._send(400, {"error": "bad range"})
                if sort not in store.COMMAND_SORTS:
                    return self._send(400, {"error": "bad sort"})
                if order not in store.COMMAND_ORDERS:
                    return self._send(400, {"error": "bad order"})
                self._send(200, tracker.summary(rng, sort, order))
            elif url.path == "/api/apps":
                self._send(200, tracker.app_rules())
            elif url.path == "/api/history":
                self._send(200, tracker.history())
            elif url.path in ("/api/recaps", "/api/recap"):
                query = parse_qs(url.query)
                period, start = query.get("period", ["month"])[0], query.get("start", [""])[0]
                if period not in recap.PERIODS:
                    return self._send(400, {"error": "bad period"})
                if url.path == "/api/recaps":
                    return self._send(200, tracker.recaps(period))
                try:
                    start = datetime.datetime.strptime(start, "%Y-%m-%d")
                    if not 2000 <= start.year <= 2200:
                        raise ValueError
                except ValueError:
                    return self._send(400, {"error": "bad start"})
                self._send(200, tracker.recap(period, start))
            elif url.path == "/api/export":
                query = parse_qs(url.query)
                form = query.get("format", ["csv"])[0]
                if form not in ("csv", "json"):
                    return self._send(400, {"error": "bad format"})
                text = tracker.export(form, commands=query.get("commands", ["0"])[0] == "1")
                self._send(200, text.encode("utf-8-sig" if form == "csv" else "utf-8"),    # (Excel needs the mark at the start)
                           "text/csv; charset=utf-8" if form == "csv" else "application/json",
                           filename=f"petaltime-{time.strftime('%Y-%m-%d')}.{form}")
            else:
                self._send(404, {"error": "not found"})

        def do_OPTIONS(self):
            # CORS preflight from the browser extension (sent because of the X-Screentime header).
            if not self._host_ok():
                return
            origin = self._ext_origin()
            if not origin or self.path not in ("/api/web", "/api/flush"):
                return self._send(403, {"error": "forbidden"})
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Screentime")
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _post(self):
            if not self._host_ok():
                return
            # Custom header: web pages can't send it cross-origin; the extension and CLI can.
            if self.headers.get("X-Screentime") != "1":
                return self._send(403, {"error": "forbidden"})
            try:
                length = max(0, min(int(self.headers.get("Content-Length") or 0), 65536))
            except ValueError:
                return self._send(400, {"error": "bad length"})
            try:
                body = self.rfile.read(length)
            except OSError:      # (it stopped sending: give up on it)
                self.close_connection = True
                return
            url = urlparse(self.path)
            if url.path == "/api/web":
                try:
                    data = json.loads(body)
                    sites = data.get("sites", [])
                    assert isinstance(sites, list)
                except Exception:
                    return self._send(400, {"error": "bad body"})
                tracker.set_web(sites, str(data.get("browser") or "firefox"))
                self._send(200, {"ok": True})
            elif url.path == "/api/reset":
                rng = parse_qs(url.query).get("range", [""])[0]
                if rng not in ("today", "week", "month"):
                    return self._send(400, {"error": "bad range"})
                self._send(200, {"ok": True, "deleted": tracker.reset(rng)})
            elif url.path == "/api/history":
                try:
                    data = json.loads(body)
                    out = tracker.change_history(data["keep"], data.get("sure") is True)
                except (ValueError, KeyError, TypeError, AttributeError):
                    return self._send(400, {"error": "bad body"})
                self._send(200, out)      # ("ok": false: it would delete "days" days, so ask first)
            elif url.path == "/api/kinds":
                try:
                    data = json.loads(body)
                    recap.choose_kind(data["name"], data.get("kind"))
                except (ValueError, KeyError, TypeError, AttributeError):
                    return self._send(400, {"error": "bad kind"})
                self._send(200, {"ok": True})
            elif url.path == "/api/theme":
                try:
                    data = json.loads(body)
                    assert isinstance(data, dict)
                except (ValueError, AssertionError):
                    return self._send(400, {"error": "bad body"})
                try:
                    theme = store.save_theme(data.get("primary"), data.get("secondary") or None)
                except ValueError as e:      # ("not a colour: ...")
                    return self._send(400, {"error": str(e)})
                self._send(200, theme)
            elif url.path == "/api/browser":
                try:
                    data = json.loads(body)
                    choice, files = data["browser"], data.get("files", True)   # files: false = just remember it
                    if choice not in store.BROWSER_CHOICES:
                        raise ValueError
                except (ValueError, KeyError, TypeError):
                    return self._send(400, {"error": "bad browser"})
                try:
                    paths = tracker.platform.give_extensions(choice) if files else {}
                except OSError as e:
                    log("could not save the browser extension:", e)
                    return self._send(500, {"error": str(e)})
                store.save_setting("browser", webext.also(choice))
                self._send(200, {"paths": paths})
            elif url.path == "/api/apps":
                try:
                    data = json.loads(body)
                    action, text = data["action"], data["app"]
                except (ValueError, KeyError, TypeError):
                    return self._send(400, {"error": "bad body"})
                self._send(200, tracker.change_apps(action, text))   # ("ok": false says why, for people)
            elif url.path == "/api/flush":
                tracker.flush()
                self._send(200, {"ok": True})
            else:
                self._send(404, {"error": "not found"})

    return Handler


# ---------------------------------------------------------------- update check
UPDATE_EVERY = 12 * 3600
UPDATE_RETRY = 300   # after a failed check (not online yet at login, ...), try again this soon


def version_tuple(text):
    """'v2.1.10' -> (2, 1, 10); None if it isn't a version."""
    parts = str(text).strip().lstrip("vV").split(".")
    try:
        return tuple(int(p) for p in parts) if parts and all(parts) else None
    except ValueError:
        return None


def newer_release(release, current=VERSION):
    """From GitHub's 'latest release' answer: {"version", "url", "current"} if it's newer than `current`.
    The url is always the newest release's page, so a notice read days later still leads to the
    newest version, never to one in between."""
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    new, cur = version_tuple(release.get("tag_name", "")), version_tuple(current)
    if not new or not cur or new <= cur:
        return None
    return {"version": ".".join(map(str, new)), "url": LATEST_URL, "current": str(current)}


def update_text(found, command="", can_click=False):
    """The update notice. It always talks about the newest version: updating (with the command, the
    package manager or a fresh download) jumps straight to it, skipping any versions in between."""
    text = f"Petaltime {found['version']} is the newest version (you have {found.get('current', VERSION)})."
    if can_click:
        text += " Click Update now and it updates itself, or click Copy command and paste it into a terminal."
    elif command:
        text += " Click Copy command, open a terminal, paste it (Ctrl+Shift+V) and press Enter."
    return text


def check_for_update():
    """Ask GitHub for the newest release. Sends nothing but a normal request with
    'Petaltime/<version>' as the user agent. Returns newer_release()'s answer."""
    req = urllib.request.Request(RELEASES_API, headers={
        "User-Agent": f"Petaltime/{VERSION}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return newer_release(json.load(r))


def updates_enabled():
    return store.load_settings().get("check_updates", True) is not False


def update_loop(tracker, on_new, first_delay=5):
    """Check GitHub for a newer version right after starting, then every UPDATE_EVERY seconds.
    on_new(found) is called once per new version (from this thread)."""
    time.sleep(first_delay)
    told = None
    while True:
        wait = UPDATE_EVERY
        if updates_enabled():
            try:
                found = check_for_update()
                if found:
                    found["how"] = tracker.platform.update_how
                    found["command"] = tracker.platform.update_command
                with tracker.lock:
                    tracker.update = found
                if found and found["version"] != told:
                    told = found["version"]
                    log("update available:", found["version"])
                    on_new(found)
            except Exception as e:   # offline, GitHub down, ...
                log("update check failed:", repr(e))
                wait = UPDATE_RETRY
        else:
            with tracker.lock:
                tracker.update = None
        time.sleep(wait)


def start_update_checks(tracker, on_new):
    threading.Thread(target=update_loop, args=(tracker, on_new), name="updates", daemon=True).start()


def safe(fn):
    """Wrap a timer callback so one unexpected error doesn't cancel the timer for good."""
    def run(*a):
        try:
            fn(*a)
        except Exception as e:
            log(f"{getattr(fn, '__name__', 'task')} failed:", repr(e))
        return True
    return run


def start_server(tracker):
    """Serve the dashboard + API on 127.0.0.1 in a background thread."""
    server = ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(tracker))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def port_in_use():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0
