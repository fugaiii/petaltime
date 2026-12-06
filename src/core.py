"""Platform-independent parts of the petaltime daemon: app rules, the tracker that turns
"what's happening right now" into time intervals, and the local web server.

Each platform (petaltimed.py for Linux, petaltime_windows.py for Windows) supplies a
`Platform` object that knows how to name apps and which apps are playing sound."""
import json
import os
import shutil
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import store

VERSION = "3.2.0"
RELEASES_API = "https://api.github.com/repos/fugaiii/petaltime/releases/latest"
PORT = 7777
TICK = 5            # seconds between samples
GAP = 20            # a gap longer than this starts a new interval (e.g. after suspend)
FLUSH = 60          # seconds between database writes
IDLE_SECS = 300     # 5 minutes without keyboard/mouse = idle
WEB_FRESH = 45      # browser extension silent for longer than this = browser closed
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
    except (OSError, IndexError) as e:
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

# How to update, per package type ("make install PACKAGED=..." writes the type into .packaged).
PACKAGE_UPDATE = {
    "deb": ("sudo apt update && sudo apt upgrade",
            "Update it with your system's updater, or run `sudo apt update && sudo apt upgrade`."),
    "rpm": ("sudo dnf upgrade --refresh",
            "Update it with your system's updater, or run `sudo dnf upgrade --refresh` "
            "(openSUSE: `sudo zypper update`)."),
    "apk": ("doas apk upgrade -U",
            "Update it with `doas apk upgrade -U` (or `sudo apk upgrade -U`)."),
    "arch": ("yay -Syu",
             "Update it with your AUR helper, for example `yay -Syu` or `paru`."),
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
    """The command to type to update: `petaltime update`, or the package manager's."""
    kind = packaged(app_dir)
    return PACKAGE_UPDATE[kind][0] if kind else "petaltime update"


def package_update_how(app_dir=None):
    kind = packaged(app_dir)
    return PACKAGE_UPDATE[kind][1] if kind else ""


def version_on_disk(app_dir=None):
    """VERSION as written in src/core.py right now (None if the file is gone).
    Differs from VERSION when a package manager has updated the files under a running tracker."""
    import re
    try:
        with open(os.path.join(app_dir or APP_DIR, "src", "core.py"), encoding="utf-8") as f:
            m = re.search(r'^VERSION = "([^"]+)"', f.read(), re.M)
    except OSError:
        return None
    return m.group(1) if m else VERSION


_log_file = None


def log(*a):
    msg = " ".join(str(x) for x in a)
    if _log_file:
        _log_file.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
        _log_file.flush()
    elif sys.stderr:
        print(msg, file=sys.stderr, flush=True)


def log_to_file(path):
    """For the Windows app, which has no console. Keeps the log small."""
    global _log_file
    try:
        if os.path.getsize(path) > 1_000_000:
            os.replace(path, path + ".old")
    except OSError:
        pass
    _log_file = open(path, "a", encoding="utf-8")


# ---------------------------------------------------------------- app rules
class AppRules:
    """apps.conf: [hidden] apps never count; [always] apps count whenever their window is
    open and you're active; [names] renames apps; [listen] adds apps whose sound counts even
    while you're away (see LISTEN_APPS; "-name" removes a built-in one). Reloaded when the file changes."""

    def __init__(self, path):
        self.path = path
        self.mtime = None
        self.hidden = set()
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

    def refresh(self):
        try:
            mtime = os.path.getmtime(self.path)
        except OSError:
            mtime = 0
        if mtime == self.mtime:
            return
        self.mtime = mtime
        hidden, always, names, listen = set(), {}, {}, set(LISTEN_APPS)   # built aside, then swapped in (other threads read these)
        section = None
        try:
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    line = line.split("#", 1)[0].strip()
                    if not line:
                        continue
                    if line.startswith("[") and line.endswith("]"):
                        section = line[1:-1].strip().lower()
                    elif section == "hidden":
                        hidden.add(line.lower())
                    elif section == "listen":
                        if line.startswith("-"):
                            listen -= {plain_id(line[1:]), line[1:].strip().lower()}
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
        self.hidden, self.always, self.names, self.listen = hidden, always, names, listen
        log(f"app rules: {len(self.hidden)} hidden, {len(self.always)} always-count, {len(self.names)} renamed, "
            f"{len(self.listen)} listened to")

    def is_hidden(self, *ids):
        return any(i and str(i).lower() in self.hidden for i in ids)

    def is_listen(self, *ids):
        """Whether this app's sound counts even while you're away (music, video, calls)."""
        return any(i and plain_id(i) in self.listen for i in ids)

    def rename(self, *ids):
        for i in ids:
            if i and str(i).lower() in self.names:
                return self.names[str(i).lower()]
        return None


# ---------------------------------------------------------------- platform interface
class Platform:
    """What the tracker needs from the operating system. Subclassed per platform."""
    name = "unknown"
    commands_supported = False   # whether shell commands are timed on this platform
    cmd_log = None               # path of the command log the shell hooks write
    update_how = ""              # one line telling people how to update (shown with update notices)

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


# ---------------------------------------------------------------- tracker
class Tracker:
    def __init__(self, platform, config_path):
        self.platform = platform
        self.lock = threading.RLock()
        self.db = store.connect()
        self.rules = AppRules(config_path)
        self.rules.refresh()
        self.update = None          # {"version", "url"} when a newer release exists (Windows)
        self.open_windows = set()   # window classes / app ids currently open (not minimized)
        self.idle = False
        self.locked = False
        self.away_since = None      # your last keyboard/mouse input, while idle or locked
        self._sound_cut = False     # whether sound has been trimmed back to away_since yet
        self.quiet_apps = set()     # names of sound apps that stop counting while you're away
        self.focus = None
        self.zoom_meeting = False
        self.web = {}               # browser family -> (set of sites, last report time)
        self.open = {}              # (kind, name) -> [rowid|None, start, end, (kind, name)]
        self.closed = []            # intervals closed since last flush
        self._audio = (0.0, [])
        self.last_loud = {}         # stream key -> last time it made sound
        self.last_prune = 0.0
        self._last_window = None

    def name(self, ids, pid=None):
        return self.rules.rename(*ids) or self.platform.app_name(ids, pid)

    # --- inputs
    def set_window(self, ids, pid=None, zoom=False, windows=()):
        """ids: identifiers of the focused window (class, app id, program...), most specific first."""
        state = (tuple(ids), pid, bool(zoom), frozenset(w.lower() for w in windows if w))
        with self.lock:
            if state == self._last_window:
                return
            self._last_window = state
            ids = [i for i in ids if i]
            if ids and not self.rules.is_hidden(*ids):
                self.focus = self.name(ids, pid)
            else:
                self.focus = None
            self.zoom_meeting = bool(zoom)
            self.open_windows = set(state[3])
            self.tick()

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
            self.web[family] = ({str(s)[:253] for s in sites[:50] if s}, time.time())

    def web_alive(self, now):
        return {f for f, (_, seen) in self.web.items() if now - seen < WEB_FRESH}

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
            return rules.is_hidden(*ids) or browser_family(*ids) in alive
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
                if now - self.last_loud.get(key, 0) < AUDIO_HOLD:
                    name, family = self.name(ids, pid) or "Unknown", browser_family(*ids)
                    listen = family is not None or rules.is_listen(*ids)   # (browsers: videos)
                    if not listen:
                        self.quiet_apps.add(name)
                    apps.add((name, family, listen))
            self.last_loud = {k: t for k, t in self.last_loud.items() if now - t < AUDIO_HOLD}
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
                stale = now - iv[2] > GAP
                if k not in keys or stale:
                    if not stale:
                        iv[2] = now
                    self.closed.append(iv)
                    del self.open[k]
            for k in keys:
                if k in self.open:
                    self.open[k][2] = now
                else:
                    self.open[k] = [None, now, now, k]
        return True

    def cut_sound(self, cut):
        """You left the computer at `cut`: sound from apps that don't count while you're away
        stops counting from then on, including what was already counted or saved since."""
        names = sorted(self.quiet_apps)
        if not names:
            return
        for k in [k for k in self.open if k[0] == "audio" and k[1] in self.quiet_apps]:
            self.closed.append(self.open.pop(k))
        for iv in self.closed:
            if iv[3][0] == "audio" and iv[3][1] in self.quiet_apps and iv[2] > cut:
                iv[2] = max(iv[1], cut)
        with self.db:
            marks = ",".join("?" * len(names))
            self.db.execute(f"UPDATE intervals SET end = max(start, ?) WHERE kind = 'audio' AND end > ? "
                            f"AND name IN ({marks})", [cut, cut] + names)

    def flush(self):
        with self.lock:
            pending, self.closed = self.closed, []
            with self.db:
                for iv in pending + list(self.open.values()):
                    rowid, a, b, (kind, name) = iv
                    if rowid is None:
                        if b - a >= 1:
                            iv[0] = self.db.execute(
                                "INSERT INTO intervals(kind, name, start, end) VALUES (?,?,?,?)",
                                (kind, name, a, b)).lastrowid
                    else:
                        self.db.execute("UPDATE intervals SET end=? WHERE id=?", (b, rowid))
                self.ingest_commands()
                self.prune()
        return True

    def prune(self):
        """Keep only this month and last month. Runs at most once an hour (caller commits)."""
        if time.time() - self.last_prune < 3600:
            return
        self.last_prune = time.time()
        cutoff = store.retention_cutoff()
        deleted = store.prune(self.db, cutoff.timestamp())
        if deleted["intervals"] or deleted["commands"]:
            log(f"retention: removed data from before {cutoff:%d %b %Y}: {deleted}")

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
                        if cmd:
                            rows.append((int(parts[0]) / 1e6, int(parts[1]) / 1e6, int(parts[2]),
                                         store.clean_text(parts[3]), cmd))
                    except ValueError:
                        continue
        except FileNotFoundError:
            pass
        return rows

    def ingest_commands(self):
        path = self.platform.cmd_log
        if not path:
            return
        tmp = path + ".ingest"
        rows = self.read_cmd_log(tmp)   # left over if we stopped mid-save last time
        try:
            os.replace(path, tmp)   # (the leftover, if any, was read above)
            rows += self.read_cmd_log(tmp)
        except FileNotFoundError:
            if not rows:
                return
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
            with self.db:
                deleted = store.reset(self.db, since)
            now = time.time()  # anything still open continues as a fresh interval from now
            for k in self.open:
                self.open[k] = [None, now, now, k]
            return deleted

    def summary(self, rng):
        """Report without writing to disk: unsaved intervals and commands come from memory
        (live views refresh every second, so they must not cause a write each time)."""
        with self.lock:
            extra = [(k[0], k[1], a, b) for _, a, b, k in self.closed + list(self.open.values())]
            cmds = [(cmd, dur, ex, st) for st, dur, ex, _cwd, cmd in self.read_cmd_log(self.platform.cmd_log)]
            out = store.summarize(self.db, rng, extra_intervals=extra, extra_commands=cmds)
        out["commands_supported"] = self.platform.commands_supported
        out["theme"] = store.load_theme()
        out["update"] = self.update
        return out

    def status(self):
        now = time.time()
        with self.lock:
            return {
                "version": VERSION,
                "platform": self.platform.name,
                "backends": self.platform.describe(),
                "idle": self.idle, "locked": self.locked, "away": self.away(now), "focus": self.focus,
                "zoom_meeting": self.zoom_meeting,
                "open_windows": sorted(self.open_windows),
                "counting_now": sorted(f"{k}: {n}" for k, n in self.open),
                "browser_extension_seen_secs_ago": {f: round(now - seen) for f, (_, seen) in self.web.items()},
                "update_available": self.update,
                "config": self.rules.path,
                "database": store.DB_PATH,
            }


# ---------------------------------------------------------------- web server
EXT_ORIGINS = ("moz-extension://", "chrome-extension://", "extension://")


def make_handler(tracker):
    allowed_hosts = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            if (os.environ.get("PETALTIME_DEBUG") or os.environ.get("SCREENTIME_DEBUG")):
                log(self.command, self.path, "Host=" + str(self.headers.get("Host")),
                    "Origin=" + str(self.headers.get("Origin")), fmt % a)

        def _ext_origin(self):
            # Only browser extensions may post data; ordinary web pages may not.
            origin = self.headers.get("Origin") or ""
            return origin if origin.startswith(EXT_ORIGINS) else None

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            if self._ext_origin():
                self.send_header("Access-Control-Allow-Origin", self._ext_origin())
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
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
            if not self._host_ok():
                return
            url = urlparse(self.path)
            if url.path == "/":
                with open(resource("dashboard.html"), "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            elif url.path == "/api/theme":
                self._send(200, store.load_theme())
            elif url.path == "/api/status":
                self._send(200, tracker.status())
            elif url.path == "/api/summary":
                rng = parse_qs(url.query).get("range", ["today"])[0]
                if rng not in store.RANGES:
                    return self._send(400, {"error": "bad range"})
                self._send(200, tracker.summary(rng))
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

        def do_POST(self):
            if not self._host_ok():
                return
            # Custom header: web pages can't send it cross-origin; the extension and CLI can.
            if self.headers.get("X-Screentime") != "1":
                return self._send(403, {"error": "forbidden"})
            try:
                length = max(0, min(int(self.headers.get("Content-Length") or 0), 65536))
            except ValueError:
                return self._send(400, {"error": "bad length"})
            body = self.rfile.read(length)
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
            elif url.path == "/api/theme":
                try:
                    data = json.loads(body)
                    theme = store.save_theme(data.get("primary"), data.get("secondary") or None)
                except (ValueError, AttributeError) as e:
                    return self._send(400, {"error": str(e)})
                self._send(200, theme)
            elif url.path == "/api/flush":
                tracker.flush()
                self._send(200, {"ok": True})
            else:
                self._send(404, {"error": "not found"})

    return Handler


# ---------------------------------------------------------------- update check
def version_tuple(text):
    """'v2.1.10' -> (2, 1, 10); None if it isn't a version."""
    parts = str(text).strip().lstrip("vV").split(".")
    try:
        return tuple(int(p) for p in parts) if parts and all(parts) else None
    except ValueError:
        return None


def newer_release(release, current=VERSION):
    """From GitHub's 'latest release' answer: {"version", "url"} if it's newer than `current`."""
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    new, cur = version_tuple(release.get("tag_name", "")), version_tuple(current)
    if not new or not cur or new <= cur:
        return None
    url = str(release.get("html_url", ""))
    if not url.startswith("https://github.com/"):
        url = "https://github.com/fugaiii/petaltime/releases/latest"
    return {"version": ".".join(map(str, new)), "url": url}


def check_for_update():
    """Ask GitHub for the newest release. Sends nothing but a normal request with
    'Petaltime/<version>' as the user agent. Returns {"version", "url"} or None."""
    import urllib.request
    req = urllib.request.Request(RELEASES_API, headers={
        "User-Agent": f"Petaltime/{VERSION}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return newer_release(json.load(r))


UPDATE_EVERY = 12 * 3600


def updates_enabled():
    return store.load_settings().get("check_updates", True) is not False


def update_loop(tracker, on_new, first_delay=60):
    """Check GitHub for a newer version shortly after starting, then twice a day.
    on_new(found) is called once per new version (from this thread)."""
    time.sleep(first_delay)
    told = None
    while True:
        if updates_enabled():
            try:
                found = check_for_update()
                if found:
                    found["how"] = tracker.platform.update_how
                with tracker.lock:
                    tracker.update = found
                if found and found["version"] != told:
                    told = found["version"]
                    log("update available:", found["version"])
                    on_new(found)
            except Exception as e:   # offline, GitHub down, ...: just try again later
                log("update check failed:", repr(e))
        else:
            with tracker.lock:
                tracker.update = None
        time.sleep(UPDATE_EVERY)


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
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0
