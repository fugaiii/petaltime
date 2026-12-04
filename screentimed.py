#!/usr/bin/env python3
"""screentimed: tracks focused apps, audible apps/websites, Zoom meetings and shell
command timings, and serves a small dashboard on http://127.0.0.1:7777."""
import glob
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib, GLibUnix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import store  # noqa: E402

PORT = 7777
TICK = 5            # seconds between samples
GAP = 20            # a gap longer than this starts a new interval (e.g. after suspend)
FLUSH = 60          # seconds between database writes
IDLE_SECS = 300     # 5 minutes without keyboard/mouse = idle
WEB_FRESH = 20      # extension report older than this = extension not running
AUDIO_LISTEN = 0.4  # seconds spent listening to each audio stream per sample
AUDIO_HOLD = 15     # a stream counts this long after its last sound (pauses between songs)
SILENCE = 30        # peak sample level (of 32767) below which a stream counts as silent
BROWSER_IDS = {"app.zen_browser.zen", "zen", "zen-bin"}
KWIN_SCRIPT = os.path.join(HERE, "kwin-script.js")
IDLE_BIN = os.path.join(HERE, "idle", "screentime-idle")
DASHBOARD = os.path.join(HERE, "dashboard.html")
CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                      "screentime", "apps.conf")
RUNTIME = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "screentime")
CMD_LOG = os.path.join(RUNTIME, "commands.log")


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- app names
class Names:
    """Maps window classes / desktop ids / binaries to the app's display name."""
    SKIP_EXEC = {"sh", "bash", "env", "flatpak", "python", "python3", "java", "electron", "gio", "xdg-open"}

    def __init__(self):
        self.idx = None
        self.stamp = None
        self.checked = 0.0
        dirs = [os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")]
        dirs += (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
        dirs += ["/var/lib/flatpak/exports/share", os.path.expanduser("~/.local/share/flatpak/exports/share")]
        self.app_dirs = [os.path.join(d, "applications") for d in dirs]

    def _stamp(self):
        out = []
        for d in self.app_dirs:
            try:
                out.append(os.stat(d).st_mtime)
            except OSError:
                out.append(None)
        return out

    def _maybe_rebuild(self):
        """Rebuild when an applications folder changes (e.g. a newly installed game's shortcut)."""
        now = time.time()
        if self.idx is not None and now - self.checked < 30:
            return
        self.checked = now
        stamp = self._stamp()
        if self.idx is None or stamp != self.stamp:
            self.stamp = stamp
            self._build()

    def _build(self):
        exact, by_exec = {}, {}
        for d in self.app_dirs:
            for path in sorted(glob.glob(os.path.join(d, "*.desktop"))):
                entry = self._parse(path)
                name = entry.get("Name")
                if not name:
                    continue
                did = os.path.basename(path)[: -len(".desktop")]
                exec_line = entry.get("Exec", "")
                keys = [did, entry.get("StartupWMClass", "")]
                # Steam game shortcuts: Steam names the game's window steam_app_<id>.
                m = re.search(r"steam://rungameid/(\d+)", exec_line)
                if m:
                    keys.append(f"steam_app_{m.group(1)}")
                for k in keys:
                    if k:
                        exact.setdefault(k.lower(), name)
                exe = exec_line.split()
                if exe and os.path.basename(exe[0]) not in self.SKIP_EXEC:
                    by_exec.setdefault(os.path.basename(exe[0]).lower(), set()).add(name)
        # A program name only identifies an app if exactly one app launches it
        # (16 Steam games all launch "steam", so "steam" must not map to any of them).
        idx = {k: next(iter(v)) for k, v in by_exec.items() if len(v) == 1}
        idx.update(exact)  # exact ids always win over program names
        # Steam's interface runs as steamwebhelper; show it as Steam.
        if "steam" in idx:
            idx.setdefault("steamwebhelper", idx["steam"])
        self.idx = idx

    @staticmethod
    def _parse(path):
        out, in_entry = {}, False
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("["):
                        if in_entry:
                            break
                        in_entry = line == "[Desktop Entry]"
                    elif in_entry and "=" in line:
                        k, v = line.split("=", 1)
                        out.setdefault(k.strip(), v.strip())
        except OSError:
            pass
        return out

    def lookup(self, *candidates):
        self._maybe_rebuild()
        cands = [str(c) for c in candidates if c]
        for c in cands:
            hit = self.idx.get(c.lower()) or self.idx.get(c.lower().removesuffix(".desktop"))
            if hit:
                return hit
        if not cands:
            return None
        base = cands[0].split(".")[-1] or cands[0]
        return base[:1].upper() + base[1:]


def steam_app_of(pid):
    """Steam games run with SteamAppId in their environment; map them to steam_app_<id>,
    the same name Steam gives their windows, so a game's sound and window match."""
    try:
        with open(f"/proc/{int(pid)}/environ", "rb") as f:
            env = f.read().split(b"\0")
    except (OSError, ValueError, TypeError):
        return None
    for var in env:
        if var.startswith((b"SteamAppId=", b"SteamGameId=")):
            app = var.split(b"=", 1)[1].decode(errors="ignore")
            if app.isdigit() and app != "0":
                return f"steam_app_{app}"
    return None


# ---------------------------------------------------------------- app rules
class AppRules:
    """~/.config/screentime/apps.conf: [hidden] apps never count; [always] apps count
    whenever their window is open and you're active. Reloaded when the file changes."""

    def __init__(self):
        self.mtime = None
        self.hidden = set()
        self.always = {}  # id -> display name (or None)

    def refresh(self):
        try:
            mtime = os.path.getmtime(CONFIG)
        except OSError:
            mtime = 0
        if mtime == self.mtime:
            return
        self.mtime, self.hidden, self.always = mtime, set(), {}
        section = None
        try:
            with open(CONFIG, encoding="utf-8") as f:
                for line in f:
                    line = line.split("#", 1)[0].strip()
                    if not line:
                        continue
                    if line.startswith("[") and line.endswith("]"):
                        section = line[1:-1].strip().lower()
                    elif section == "hidden":
                        self.hidden.add(line.lower())
                    elif section == "always":
                        key, _, name = line.partition("=")
                        self.always[key.strip().lower()] = name.strip() or None
        except OSError:
            pass
        log(f"app rules: {len(self.hidden)} hidden, {len(self.always)} always-count")

    def is_hidden(self, *ids):
        return any(i and str(i).lower() in self.hidden for i in ids)


# ---------------------------------------------------------------- tracker
class Tracker:
    def __init__(self):
        self.lock = threading.RLock()
        self.db = store.connect()
        self.names = Names()
        self.rules = AppRules()
        self.rules.refresh()
        self.open_windows = set()   # window classes / desktop ids currently open (not minimized)
        self.idle = False
        self.locked = False
        self.focus = None
        self.zoom_meeting = False
        self.web_sites = set()
        self.web_seen = 0.0
        self.open = {}      # (kind, name) -> [rowid|None, start, end]
        self.closed = []    # intervals closed since last flush
        self._audio = (0.0, [])
        self.last_loud = {}  # audio stream serial -> last time it made actual sound
        self.last_prune = 0.0

    # --- inputs
    def set_window(self, rclass, desktop, zoom, windows="", pid=0):
        with self.lock:
            if (rclass or desktop) and not self.rules.is_hidden(rclass, desktop):
                # Steam games: name them by their Steam app id, not their window class
                # (CS:GO's window is just "csgo_linux64").
                self.focus = self.names.lookup(steam_app_of(pid), desktop, rclass)
            else:
                self.focus = None
            self.zoom_meeting = bool(zoom)
            self.open_windows = {w.lower() for w in str(windows).split("\n") if w}
            self.tick()

    def set_idle(self, idle):
        with self.lock:
            self.idle = idle
            self.tick()

    def set_locked(self, locked):
        with self.lock:
            self.locked = bool(locked)
            self.tick()

    def set_web(self, sites):
        with self.lock:
            self.web_sites = {str(s)[:253] for s in sites[:50] if s}
            self.web_seen = time.time()

    def audio_apps(self):
        """(name, is_browser) for every app currently playing sound (cached ~4s)."""
        if time.time() - self._audio[0] < TICK - 1:
            return self._audio[1]
        self._audio = (time.time(), self._read_audio())
        return self._audio[1]

    def _read_audio(self):
        try:
            out = subprocess.run(["pw-dump"], capture_output=True, timeout=4, text=True).stdout
            objs = json.loads(out or "[]")
        except Exception as e:  # pw-dump missing/hung: just skip audio this tick
            log("pw-dump failed:", e)
            return []
        clients = {o.get("id"): (o.get("info") or {}).get("props") or {}
                   for o in objs if o.get("type") == "PipeWire:Interface:Client"}
        ext_alive = time.time() - self.web_seen < WEB_FRESH
        streams = []
        for o in objs:
            info = o.get("info") or {}
            p = info.get("props") or {}
            if p.get("media.class") != "Stream/Output/Audio" or info.get("state") != "running":
                continue
            # Some apps (Telegram, via OpenAL) only name themselves on their PipeWire client.
            c = clients.get(p.get("client.id")) or {}
            get = lambda k: p.get(k) or c.get(k)
            app_id = get("pipewire.access.portal.app_id")
            binary = get("application.process.binary")
            app_name = get("application.name") or p.get("node.name")
            if self.rules.is_hidden(app_id, binary, app_name):
                continue
            is_browser = app_id in BROWSER_IDS or binary in BROWSER_IDS
            if is_browser and ext_alive:
                continue  # the extension logs these by website
            steam = steam_app_of(get("application.process.id"))
            name = self.names.lookup(steam, app_id, binary, app_name) or "Unknown"
            streams.append((p.get("object.serial"), name, is_browser))
        loud = self._audible({serial for serial, _, _ in streams})
        return list({(name, b) for serial, name, b in streams if serial in loud})

    def _audible(self, serials):
        """Streams that actually made sound in the last AUDIO_HOLD seconds. Many apps keep a
        stream "running" while silent (Telegram keeps one open all the time), so listen to
        each one for a moment, the way a volume meter does."""
        now = time.time()
        procs = {}
        for serial in serials:
            try:
                procs[serial] = subprocess.Popen(
                    ["parec", f"--monitor-stream={serial}", "--format=s16le", "--rate=8000",
                     "--channels=1", "--latency-msec=50", "--raw"],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            except OSError:  # parec missing: can't tell silence apart, so count it
                self.last_loud[serial] = now
        if procs:
            time.sleep(AUDIO_LISTEN)
            for serial, proc in procs.items():
                proc.kill()
                data = proc.communicate()[0]
                samples = memoryview(data[: len(data) // 2 * 2]).cast("h")
                if any(abs(x) > SILENCE for x in samples):
                    self.last_loud[serial] = now
        self.last_loud = {k: t for k, t in self.last_loud.items() if now - t < AUDIO_HOLD}
        return set(self.last_loud) & serials

    # --- sampling
    def active_keys(self, now):
        keys = set()
        if self.focus and not self.idle and not self.locked:
            keys.add(("focus", self.focus))
        ext_alive = now - self.web_seen < WEB_FRESH
        if ext_alive:
            keys |= {("web", s) for s in self.web_sites}
        for name, is_browser in self.audio_apps():
            if is_browser and ext_alive:
                continue  # the extension already logs this by website
            keys.add(("audio", name))
        if self.zoom_meeting:
            keys.add(("meeting", self.names.lookup("zoom")))
        if not self.idle and not self.locked:
            for app_id, name in self.rules.always.items():
                if app_id in self.open_windows:
                    keys.add(("always", name or self.names.lookup(app_id)))
        return keys

    def tick(self):
        with self.lock:
            self.rules.refresh()
            now = time.time()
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
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    parts = line.rstrip("\n").split("\t", 4)
                    if len(parts) != 5:
                        continue
                    try:
                        rows.append((int(parts[0]) / 1e6, int(parts[1]) / 1e6, int(parts[2]), parts[3], parts[4]))
                    except ValueError:
                        continue
        except FileNotFoundError:
            pass
        return rows

    def ingest_commands(self):
        tmp = CMD_LOG + ".ingest"
        try:
            os.rename(CMD_LOG, tmp)
        except FileNotFoundError:
            return
        rows = self.read_cmd_log(tmp)
        self.db.executemany("INSERT INTO commands(start, duration, exit, cwd, cmd) VALUES (?,?,?,?,?)", rows)
        os.unlink(tmp)

    def reset(self, rng):
        """Delete everything tracked since the start of today / this week / this month."""
        with self.lock:
            self.flush()
            since = store.range_bounds(rng)[0].timestamp()
            with self.db:
                deleted = store.reset(self.db, since)
            # Anything still open continues as a fresh interval from now.
            now = time.time()
            for k in self.open:
                self.open[k] = [None, now, now, k]
            return deleted

    def summary(self, rng):
        """Report without writing to disk: unsaved intervals and commands come from memory
        (live views refresh every second, so they must not cause a write each time)."""
        with self.lock:
            extra = [(k[0], k[1], a, b) for _, a, b, k in self.closed + list(self.open.values())]
            cmds = [(cmd, dur, ex, st) for st, dur, ex, _cwd, cmd in self.read_cmd_log(CMD_LOG)]
            return store.summarize(self.db, rng, extra_intervals=extra, extra_commands=cmds)


# ---------------------------------------------------------------- D-Bus side
class Service(dbus.service.Object):
    def __init__(self, bus, tracker):
        super().__init__(bus, "/org/screentime/Daemon")
        self.tracker = tracker

    @dbus.service.method("org.screentime.Daemon")
    def Window(self, rclass, desktop, zoom, windows="", pid=0):
        self.tracker.set_window(str(rclass), str(desktop), bool(zoom), str(windows), int(pid))


def load_kwin_script(bus):
    """Load the KWin script, replacing any copy from an earlier daemon run."""
    name_file = os.path.join(RUNTIME, "kwin-script-name")
    try:
        scripting = dbus.Interface(bus.get_object("org.kde.KWin", "/Scripting"), "org.kde.kwin.Scripting")
        old_names = {"screentime"}
        try:
            with open(name_file) as f:
                old_names.add(f.read().strip())
        except OSError:
            pass
        for old in old_names:
            if old and scripting.isScriptLoaded(old):
                scripting.unloadScript(old)
        name = f"screentime-{os.getpid()}-{int(time.time())}"
        sid = int(scripting.loadScript(KWIN_SCRIPT, name, signature="ss"))
        with open(name_file, "w") as f:
            f.write(name)
        # Start it via Scripting.start(), not /Scripting/Script<id>.run(): KWin reuses ids after
        # an unload while the old script still holds that D-Bus path, so run() can hit the dead one.
        # Asynchronous, because the script reports to us immediately.
        scripting.start(
            reply_handler=lambda: log(f"KWin script running: {name} (id {sid})"),
            error_handler=lambda e: log("KWin script failed to start:", e))
    except dbus.DBusException as e:
        log("could not load KWin script:", e)


class IdleWatcher:
    def __init__(self, tracker):
        self.tracker = tracker
        self.start()

    def start(self):
        try:
            self.proc = subprocess.Popen([IDLE_BIN, str(IDLE_SECS)], stdout=subprocess.PIPE, text=True)
        except OSError as e:
            log("idle helper failed to start:", e)
            GLib.timeout_add_seconds(30, self._restart)
            return
        GLib.io_add_watch(self.proc.stdout, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, self._on_line)

    def _on_line(self, src, cond):
        line = src.readline()
        if not line:  # helper exited
            self.proc.wait()
            log("idle helper exited; restarting in 10s")
            GLib.timeout_add_seconds(10, self._restart)
            return False
        self.tracker.set_idle(line.strip() == "idle")
        return True

    def _restart(self):
        self.start()
        return False


# ---------------------------------------------------------------- HTTP side
def make_handler(tracker):
    allowed_hosts = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            if os.environ.get("SCREENTIME_DEBUG"):
                log(self.command, self.path, "Host=" + str(self.headers.get("Host")),
                    "Origin=" + str(self.headers.get("Origin")), fmt % a)

        def _ext_origin(self):
            # Only browser extensions (our Zen extension) may post data; web pages may not.
            origin = self.headers.get("Origin") or ""
            return origin if origin.startswith("moz-extension://") else None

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
            # Blocks DNS-rebinding: only answer requests addressed to localhost.
            if self.headers.get("Host") not in allowed_hosts:
                self._send(403, {"error": "forbidden"})
                return False
            return True

        def do_GET(self):
            if not self._host_ok():
                return
            url = urlparse(self.path)
            if url.path == "/":
                with open(DASHBOARD, "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            elif url.path == "/api/status":
                with tracker.lock:
                    self._send(200, {
                        "idle": tracker.idle, "locked": tracker.locked, "focus": tracker.focus,
                        "open_windows": sorted(tracker.open_windows),
                        "counting_now": sorted(f"{k}: {n}" for k, n in tracker.open),
                        "extension_seen_secs_ago": round(time.time() - tracker.web_seen),
                    })
            elif url.path == "/api/summary":
                rng = parse_qs(url.query).get("range", ["today"])[0]
                if rng not in store.RANGES:
                    return self._send(400, {"error": "bad range"})
                self._send(200, tracker.summary(rng))
            else:
                self._send(404, {"error": "not found"})

        def do_OPTIONS(self):
            # CORS preflight from the Zen extension (sent because of the X-Screentime header).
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
            # Custom header: web pages can't send it cross-origin, the extension can.
            if self.headers.get("X-Screentime") != "1":
                return self._send(403, {"error": "forbidden"})
            body = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 65536))
            if self.path == "/api/web":
                try:
                    sites = json.loads(body).get("sites", [])
                    assert isinstance(sites, list)
                except Exception:
                    return self._send(400, {"error": "bad body"})
                tracker.set_web(sites)
                self._send(200, {"ok": True})
            elif urlparse(self.path).path == "/api/reset":
                rng = parse_qs(urlparse(self.path).query).get("range", [""])[0]
                if rng not in ("today", "week", "month"):
                    return self._send(400, {"error": "bad range"})
                self._send(200, {"ok": True, "deleted": tracker.reset(rng)})
            elif self.path == "/api/flush":
                tracker.flush()
                self._send(200, {"ok": True})
            else:
                self._send(404, {"error": "not found"})

    return Handler


# ---------------------------------------------------------------- main
def main():
    os.makedirs(RUNTIME, exist_ok=True)
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    tracker = Tracker()

    bus_name = dbus.service.BusName("org.screentime.Daemon", bus, do_not_queue=True)  # noqa: F841
    Service(bus, tracker)

    bus.add_signal_receiver(tracker.set_locked, signal_name="ActiveChanged",
                            dbus_interface="org.freedesktop.ScreenSaver")

    # (Re)load the KWin script whenever KWin (re)appears on the bus.
    bus.watch_name_owner("org.kde.KWin", lambda owner: owner and GLib.idle_add(lambda: load_kwin_script(bus)))

    IdleWatcher(tracker)

    server = ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(tracker))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    GLib.timeout_add_seconds(TICK, tracker.tick)
    GLib.timeout_add_seconds(FLUSH, tracker.flush)

    loop = GLib.MainLoop()

    def stop(*_):
        tracker.tick()
        tracker.flush()
        loop.quit()
        return False

    GLibUnix.signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, stop)
    GLibUnix.signal_add(GLib.PRIORITY_HIGH, signal.SIGINT, stop)
    log(f"screentimed running; dashboard at http://127.0.0.1:{PORT}")
    loop.run()


if __name__ == "__main__":
    main()
