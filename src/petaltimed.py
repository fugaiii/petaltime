#!/usr/bin/env python3
"""petaltimed (Linux): tracks focused apps, apps and websites playing sound, Zoom meetings and
shell command timings, and serves the dashboard on http://127.0.0.1:7777.

Works out which desktop it's running under and picks a way to see the focused window:
  KDE Plasma (Wayland or X11)  KWin script, loaded automatically
  GNOME (Wayland or X11)       the petaltime GNOME Shell extension (install.sh installs it)
  Sway / Hyprland / niri       their window-manager IPC
  other X11 desktops           X11 window properties (Xfce, Cinnamon, MATE, LXQt, i3, ...)
Set PETALTIME_FOCUS=kwin|gnome|sway|hyprland|niri|x11|none to override."""
import ctypes
import ctypes.util
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core  # noqa: E402
import recap  # noqa: E402
import store  # noqa: E402
import webext  # noqa: E402
from core import log  # noqa: E402

try:
    import dbus
    import dbus.service
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib
except ImportError as e:  # pragma: no cover
    sys.exit(f"petaltimed: missing Python module ({e.name}). Run ./install.sh to install dependencies.")

ROOT = os.path.dirname(HERE)
KWIN_SCRIPT = os.path.join(ROOT, "linux", "kwin-script.js")
IDLE_BIN = os.path.join(ROOT, "linux", "idle", "petaltime-idle")
RUNTIME = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/petaltime-{os.getuid()}", "petaltime")
CMD_LOG = os.path.join(RUNTIME, "commands.log")
BUS_NAME = "io.github.fugaiii.Screentime"
BUS_PATH = "/io/github/fugaiii/Screentime"
POLL = 1            # seconds between focus/idle polls for backends that need polling
GONE = 10           # polls in a row without an answer: the desktop is gone (you logged out)
SILENCE = 30        # peak sample level (of 32767) below which a stream counts as silent
AUDIO_LISTEN = 0.4  # seconds spent listening to each sound stream per sample
# Sounds that aren't listening to anything: notification dings and clicks, screen readers, test sounds.
SKIP_ROLES = {"event", "notification", "a11y", "test"}


# ---------------------------------------------------------------- app names
class Names:
    """Maps window classes / desktop ids / program names to the app's name from its .desktop file."""
    SKIP_EXEC = {"sh", "bash", "env", "flatpak", "python", "python3", "java", "electron", "gio", "xdg-open"}

    def __init__(self, steam=None):
        self.idx = None
        self.stamp = None
        self.checked = 0.0
        self.steam = steam or core.SteamGames()
        dirs = [os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")]
        dirs += (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
        dirs += ["/var/lib/flatpak/exports/share", os.path.expanduser("~/.local/share/flatpak/exports/share"),
                 "/var/lib/snapd/desktop"]
        self.app_dirs = list(dict.fromkeys(os.path.join(d, "applications") for d in dirs if d))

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
        exact, by_exec, self.kinds = {}, {}, {}
        for d in self.app_dirs:
            for path in sorted(glob.glob(os.path.join(d, "*.desktop"))):
                entry = self._parse(path)
                name = entry.get("Name")
                if not name or entry.get("Type", "Application") != "Application":
                    continue
                kind = recap.menu_kind(entry.get("Categories", ""))
                if kind:
                    self.kinds.setdefault(name.lower(), kind)
                did = os.path.basename(path)[: -len(".desktop")]
                exec_line = entry.get("Exec", "")
                keys = [did, entry.get("StartupWMClass", "")]
                # Steam game shortcuts: Steam names the game's window steam_app_<id>.
                m = re.search(r"steam://rungameid/(\d+)", exec_line)
                if m:
                    keys.append(f"steam_app_{m.group(1)}")
                # Snap apps: "firefox_firefox.desktop" -> also "firefox".
                if "_" in did and d.startswith("/var/lib/snapd"):
                    keys.append(did.split("_", 1)[1])
                for k in keys:
                    if k:
                        exact.setdefault(k.lower(), name)
                exe = exec_line.split()
                if exe and os.path.basename(exe[0]) not in self.SKIP_EXEC:
                    by_exec.setdefault(os.path.basename(exe[0]).lower(), set()).add(name)
        # A program name only identifies an app if exactly one app launches it
        # (every Steam game launches "steam", so "steam" must not map to any of them).
        idx = {k: next(iter(v)) for k, v in by_exec.items() if len(v) == 1}
        idx.update(exact)  # exact ids always win over program names
        if "steam" in idx:
            idx.setdefault("steamwebhelper", idx["steam"])  # Steam's interface process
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

    def everything(self):
        """{id, program or name: the app's name} for every installed app."""
        self._maybe_rebuild()
        out = {name: name for name in self.idx.values()}
        out.update(self.idx)
        return out

    SETTINGS_WINDOWS = ("kcmshell5", "kcmshell6", "systemsettings5")

    def lookup(self, *candidates):
        self._maybe_rebuild()
        cands = [str(c) for c in candidates if c]
        # A single page of KDE's System Settings opened on its own (e.g. from a panel): System Settings.
        plain = [c.lower().removesuffix(".desktop").rsplit(".", 1)[-1] for c in cands]   # (org.kde.kcmshell6)
        if any(c.startswith("kcm_") or c in self.SETTINGS_WINDOWS for c in plain):
            return self.idx.get("systemsettings") or "System Settings"
        for c in cands:
            hit = self.idx.get(c.lower()) or self.idx.get(c.lower().removesuffix(".desktop"))
            if hit:
                return hit
        if not cands:
            return None
        # A Steam game without a shortcut: its name from Steam's files, never "Steam_app_<id>".
        for c in cands:
            if core.steam_app_id(c):
                return self.steam.name(c)
        base = cands[0].removesuffix(".desktop").split(".")[-1] or cands[0]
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


def has(cmd):
    return shutil.which(cmd) is not None


def desktop_installed():
    """Whether this computer has a desktop to log in to (servers don't)."""
    for folder in ("/usr/share/xsessions", "/usr/share/wayland-sessions", "/usr/local/share/xsessions",
                   "/usr/local/share/wayland-sessions"):
        if glob.glob(os.path.join(folder, "*.desktop")):
            return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def run_json(cmd, timeout=3):
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=timeout).stdout
        return json.loads(out.decode("utf-8", "replace") or "null")
    except Exception:
        return None


# ---------------------------------------------------------------- sound
class Audio:
    """Finds apps with an open playback stream (PipeWire, or PulseAudio as a fallback), then
    listens to each stream for a moment: many apps keep a stream open while silent."""

    def __init__(self):
        self.kind = "pipewire" if has("pw-dump") else "pulseaudio" if has("pactl") else None
        self.can_listen = has("parec")
        if not self.kind:
            log("sound: neither pw-dump nor pactl found; sound won't be counted")
        elif not self.can_listen:
            log("sound: parec not found, so silent streams can't be told apart and will count")

    def streams(self):
        """[(index, ids, pid)] for every playback stream that's running."""
        if self.kind == "pipewire":
            return self._pipewire()
        if self.kind == "pulseaudio":
            return self._pulse()
        return []

    def _pipewire(self):
        objs = run_json(["pw-dump"], timeout=4) or []
        clients = {o.get("id"): (o.get("info") or {}).get("props") or {}
                   for o in objs if o.get("type") == "PipeWire:Interface:Client"}
        out = []
        for o in objs:
            info = o.get("info") or {}
            p = info.get("props") or {}
            if p.get("media.class") != "Stream/Output/Audio" or info.get("state") != "running":
                continue
            # Loopbacks, filters and combined outputs only pass other streams' sound along
            # (PipeWire made them, so they'd show up as "Pipewire"); the app making the sound is counted.
            if p.get("node.link-group") or str(p.get("media.role", "")).lower() in SKIP_ROLES:
                continue
            # Some apps (e.g. Telegram via OpenAL) only name themselves on their PipeWire client.
            c = clients.get(p.get("client.id")) or {}

            def get(k):
                return p.get(k) or c.get(k)
            ids = [get("pipewire.access.portal.app_id"), get("application.process.binary"),
                   get("application.name"), p.get("node.name")]
            out.append((p.get("object.serial"), [i for i in ids if i], get("application.process.id")))
        return out

    def _pulse(self):
        try:
            text = subprocess.run(["pactl", "list", "sink-inputs"], capture_output=True, timeout=4,
                                  env=dict(os.environ, LC_ALL="C")).stdout.decode("utf-8", "replace")
        except Exception:
            return []
        out = []
        for block in text.split("Sink Input #")[1:]:
            index = block.split("\n", 1)[0].strip()
            if re.search(r"^\s*Corked: yes", block, re.M) or re.search(r"^\s*Owner Module: \d", block, re.M):
                continue   # (a module's stream, like a loopback, passes other apps' sound along)
            props = dict(re.findall(r'^\s*([\w.-]+) = "(.*)"\s*$', block, re.M))
            if props.get("media.role", "").lower() in SKIP_ROLES:
                continue
            ids = [props.get("pipewire.access.portal.app_id"), props.get("application.process.binary"),
                   props.get("application.name")]
            out.append((index, [i for i in ids if i], props.get("application.process.id")))
        return out

    def loud(self, indexes):
        """Which streams made actual sound during the last AUDIO_LISTEN seconds."""
        if not self.can_listen:
            return set(indexes)
        procs, loud = {}, set()
        for i in indexes:
            try:
                procs[i] = subprocess.Popen(
                    ["parec", f"--monitor-stream={i}", "--format=s16le", "--rate=8000",
                     "--channels=1", "--latency-msec=50", "--raw",
                     # KDE ignores volume-meter streams, so no microphone icon flashes
                     "--property=application.id=org.PulseAudio.pavucontrol"],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            except OSError:
                loud.add(i)
        if procs:
            time.sleep(AUDIO_LISTEN)
            for i, proc in procs.items():
                proc.kill()
                data = proc.communicate()[0]
                samples = memoryview(data[: len(data) // 2 * 2]).cast("h")
                if any(abs(x) > SILENCE for x in samples):
                    loud.add(i)
        return loud


class LinuxPlatform(core.Platform):
    name = "linux"
    commands_supported = True
    cmd_log = CMD_LOG
    update_how = "Click Update now in the notification, or run `petaltime update` in a terminal."
    update_command = "petaltime update"

    def __init__(self):
        if core.packaged():
            self.update_how = core.package_update_how()
            self.update_command = core.update_command()
        self.names = Names()
        self.audio = Audio()
        self.focus_backend = "none"
        self.idle_backend = "none"

    def app_name(self, ids, pid=None):
        return self.names.lookup(steam_app_of(pid), *ids)

    def installed_apps(self):
        return self.names.everything()

    def app_kinds(self):
        self.names.everything()      # (reads the menu entries again if something was installed)
        return {**self.names.steam.kinds(), **self.names.kinds}

    def has_desktop(self):
        """A desktop was found, or this computer has one installed (it may still be starting)."""
        return self.focus_backend not in ("none", "") or desktop_installed()

    def read_audio(self, skip=None):
        # Streams that are hidden or already logged by the browser extension aren't listened to.
        streams = [s for s in self.audio.streams() if s[0] is not None and not (skip and skip(s[1]))]
        loud = self.audio.loud([s[0] for s in streams])
        return [(index, ids, pid, index in loud) for index, ids, pid in streams]

    def find_extension(self):
        return webext.find()

    def give_extensions(self, choice):
        return webext.prepare(choice)

    def describe(self):
        return {"focus": self.focus_backend, "idle": self.idle_backend, "sound": self.audio.kind,
                "silence_check": self.audio.can_listen, "desktop": os.environ.get("XDG_CURRENT_DESKTOP", ""),
                "session": os.environ.get("XDG_SESSION_TYPE", "")}


def is_zoom_meeting(ident, title):
    return "zoom" in str(ident).lower() and "meeting" in str(title).lower()


# ---------------------------------------------------------------- session environment
def refresh_session_env(bus):
    """A user service may start before the desktop has published WAYLAND_DISPLAY etc.
    Pick them up from systemd's user environment, or find the sockets ourselves."""
    try:
        mgr = bus.get_object("org.freedesktop.systemd1", "/org/freedesktop/systemd1")
        env = mgr.Get("org.freedesktop.systemd1.Manager", "Environment",
                      dbus_interface="org.freedesktop.DBus.Properties")
        for item in env:
            k, _, v = str(item).partition("=")
            if k in ("WAYLAND_DISPLAY", "DISPLAY", "XAUTHORITY", "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE",
                     "SWAYSOCK", "HYPRLAND_INSTANCE_SIGNATURE", "NIRI_SOCKET", "XDG_SESSION_DESKTOP"):
                os.environ.setdefault(k, v)
    except dbus.DBusException:
        pass
    rt = os.environ.get("XDG_RUNTIME_DIR", "")
    if rt:
        if "SWAYSOCK" not in os.environ:
            socks = glob.glob(os.path.join(rt, "sway-ipc.*.sock"))
            if socks:
                os.environ["SWAYSOCK"] = max(socks, key=os.path.getmtime)
        if "HYPRLAND_INSTANCE_SIGNATURE" not in os.environ:
            sigs = glob.glob(os.path.join(rt, "hypr", "*", ".socket.sock"))
            if sigs:
                os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = os.path.basename(os.path.dirname(
                    max(sigs, key=os.path.getmtime)))
        if "NIRI_SOCKET" not in os.environ:
            socks = glob.glob(os.path.join(rt, "niri.*.sock"))
            if socks:
                os.environ["NIRI_SOCKET"] = max(socks, key=os.path.getmtime)
        if "WAYLAND_DISPLAY" not in os.environ:
            socks = sorted(glob.glob(os.path.join(rt, "wayland-[0-9]")))
            if socks:
                os.environ["WAYLAND_DISPLAY"] = os.path.basename(socks[0])


def bus_has(bus, name):
    try:
        return bool(bus.name_has_owner(name))
    except dbus.DBusException:
        return False


# ---------------------------------------------------------------- focus: pushed over D-Bus
class Service(dbus.service.Object):
    """KWin script and GNOME extension call Window() whenever the focused window changes."""

    def __init__(self, bus, tracker):
        super().__init__(bus, BUS_PATH)
        self.tracker = tracker
        self.last_report = 0.0

    @dbus.service.method(BUS_NAME)
    def Window(self, rclass, desktop, zoom, windows="", pid=0):
        self.last_report = time.time()
        self.tracker.set_window([str(desktop), str(rclass)], int(pid or 0), bool(zoom),
                                str(windows).split("\n"))


def load_kwin_script(bus):
    """Load the KWin script, replacing any copy from an earlier daemon run."""
    name_file = os.path.join(RUNTIME, "kwin-script-name")
    try:
        scripting = dbus.Interface(bus.get_object("org.kde.KWin", "/Scripting"), "org.kde.kwin.Scripting")
        old_names = {"petaltime", "screentime"}
        try:
            with open(name_file) as f:
                old_names.add(f.read().strip())
        except OSError:
            pass
        for old in old_names:
            if old and scripting.isScriptLoaded(old):
                scripting.unloadScript(old)
        name = f"petaltime-{os.getpid()}-{int(time.time())}"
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


# ---------------------------------------------------------------- focus: polled
class X11:
    """Minimal Xlib access through ctypes (no extra Python packages needed)."""

    def __init__(self):
        lib = ctypes.util.find_library("X11") or "libX11.so.6"
        x = self.x = ctypes.cdll.LoadLibrary(lib)
        c = ctypes
        x.XOpenDisplay.restype = c.c_void_p
        x.XOpenDisplay.argtypes = [c.c_char_p]
        x.XDefaultRootWindow.restype = c.c_ulong
        x.XDefaultRootWindow.argtypes = [c.c_void_p]
        x.XInternAtom.restype = c.c_ulong
        x.XInternAtom.argtypes = [c.c_void_p, c.c_char_p, c.c_int]
        x.XGetWindowProperty.argtypes = [
            c.c_void_p, c.c_ulong, c.c_ulong, c.c_long, c.c_long, c.c_int, c.c_ulong,
            c.POINTER(c.c_ulong), c.POINTER(c.c_int), c.POINTER(c.c_ulong), c.POINTER(c.c_ulong),
            c.POINTER(c.c_void_p)]
        x.XFree.argtypes = [c.c_void_p]
        # Windows can vanish between listing and reading them; ignore those errors
        # (Xlib's default handler would exit the program).
        self._handler = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_void_p)(lambda d, e: 0)
        x.XSetErrorHandler(self._handler)
        self.dpy = x.XOpenDisplay(None)
        if not self.dpy:
            raise OSError("cannot open X display " + os.environ.get("DISPLAY", "(unset)"))
        self.root = x.XDefaultRootWindow(self.dpy)
        self.atoms = {}

    def atom(self, name):
        if name not in self.atoms:
            self.atoms[name] = self.x.XInternAtom(self.dpy, name.encode(), False)
        return self.atoms[name]

    def prop(self, win, name):
        c = ctypes
        typ, fmt, n, after, data = c.c_ulong(), c.c_int(), c.c_ulong(), c.c_ulong(), c.c_void_p()
        ok = self.x.XGetWindowProperty(self.dpy, win, self.atom(name), 0, 1 << 16, False, 0,
                                       c.byref(typ), c.byref(fmt), c.byref(n), c.byref(after), c.byref(data))
        if ok != 0 or not data.value:
            return None
        try:
            if fmt.value == 8:
                return c.string_at(data.value, n.value)
            if fmt.value == 32:  # 32-bit X data is stored as C longs
                return list((c.c_ulong * n.value).from_address(data.value))
            return None
        finally:
            self.x.XFree(data)

    def text(self, win, name):
        raw = self.prop(win, name)
        return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else ""


class X11Focus:
    name = "x11"
    # Not apps: the desktop background, panels and docks, splash screens, notifications.
    SHELL_TYPES = ("_NET_WM_WINDOW_TYPE_DESKTOP", "_NET_WM_WINDOW_TYPE_DOCK", "_NET_WM_WINDOW_TYPE_SPLASH",
                   "_NET_WM_WINDOW_TYPE_NOTIFICATION")

    def __init__(self, x11):
        self.x = x11

    def ids(self, w):
        cls = (self.x.prop(w, "WM_CLASS") or b"").split(b"\0")
        return [s.decode("utf-8", "replace") for s in reversed(cls[:2]) if s]  # class, then instance

    def poll(self):
        x = self.x
        active = (x.prop(x.root, "_NET_ACTIVE_WINDOW") or [0])[0]
        hidden = x.atom("_NET_WM_STATE_HIDDEN")
        open_ids, zoom = set(), False
        for w in x.prop(x.root, "_NET_CLIENT_LIST") or []:
            if hidden in (x.prop(w, "_NET_WM_STATE") or []):
                continue
            ids = self.ids(w)
            title = x.text(w, "_NET_WM_NAME") or x.text(w, "WM_NAME")
            open_ids.update(ids)
            zoom = zoom or any(is_zoom_meeting(i, title) for i in ids)
        if not active:
            return [], 0, zoom, open_ids
        types = x.prop(active, "_NET_WM_WINDOW_TYPE") or []
        if any(x.atom(t) in types for t in self.SHELL_TYPES):
            return ["desktop-shell"], 0, zoom, open_ids    # (see system-apps.conf)
        return self.ids(active), (x.prop(active, "_NET_WM_PID") or [0])[0], zoom, open_ids


class SwayFocus:
    name = "sway"

    def poll(self):
        tree = run_json(["swaymsg", "-t", "get_tree", "-r"])
        if not tree:
            return None
        found, stack = [], [tree]
        while stack:
            n = stack.pop()
            stack += n.get("nodes", []) + n.get("floating_nodes", [])
            if n.get("pid") and n.get("type") in ("con", "floating_con"):
                wp = n.get("window_properties") or {}
                ids = [n.get("app_id"), wp.get("class"), wp.get("instance")]
                found.append(([i for i in ids if i], n["pid"], n.get("focused"), n.get("name") or ""))
        focus = next(((ids, pid) for ids, pid, f, _ in found if f), ([], 0))
        zoom = any(is_zoom_meeting(i, t) for ids, _, _, t in found for i in ids)
        return focus[0], focus[1], zoom, {i for ids, _, _, _ in found for i in ids}


class HyprlandFocus:
    name = "hyprland"

    def poll(self):
        clients = run_json(["hyprctl", "-j", "clients"])
        active = run_json(["hyprctl", "-j", "activewindow"]) or {}
        if clients is None:
            return None
        open_ids, zoom = set(), False
        for c in clients:
            ids = [c.get("class"), c.get("initialClass")]
            if not c.get("hidden"):
                open_ids.update(i for i in ids if i)
            zoom = zoom or any(is_zoom_meeting(i, c.get("title")) for i in ids if i)
        ids = [i for i in (active.get("class"), active.get("initialClass")) if i]
        return ids, active.get("pid") or 0, zoom, open_ids


class NiriFocus:
    name = "niri"

    def poll(self):
        wins = run_json(["niri", "msg", "-j", "windows"])
        if wins is None:
            return None
        focus = next((w for w in wins if w.get("is_focused")), {})
        zoom = any(is_zoom_meeting(w.get("app_id"), w.get("title")) for w in wins)
        return ([focus["app_id"]] if focus.get("app_id") else [], focus.get("pid") or 0, zoom,
                {w["app_id"] for w in wins if w.get("app_id")})


# ---------------------------------------------------------------- idle
class WaylandIdle:
    """Runs the small C helper that uses the ext-idle-notify-v1 Wayland protocol
    (KWin, Sway, Hyprland, niri, wlroots compositors)."""
    name = "wayland ext-idle-notify"

    def __init__(self, tracker):
        self.tracker = tracker
        self.proc = None
        self.failures = 0
        self.rest = b""      # the beginning of a line that hasn't arrived completely
        self.start()

    def start(self):
        try:
            self.proc = subprocess.Popen([IDLE_BIN, str(core.IDLE_SECS)], stdout=subprocess.PIPE)
        except OSError as e:
            log("idle helper failed to start:", e, "(run ./install.sh to build it)")
            return
        GLib.io_add_watch(self.proc.stdout, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, self._on_line)

    def _on_line(self, src, _cond):
        # (Read past Python's buffer: of two lines arriving together, the second would stay in there unnoticed.)
        data = os.read(src.fileno(), 4096)
        if not data:  # helper exited (compositor restarted, or it lacks the protocol)
            self.proc.wait()
            src.close()
            self.rest = b""
            self.tracker.set_idle(False)     # (the next helper only says when that changes)
            self.failures += 1
            delay = min(300, 10 * self.failures)
            log(f"idle helper exited; restarting in {delay}s")
            GLib.timeout_add_seconds(delay, self.start)
            return False
        self.failures = 0
        *lines, self.rest = (self.rest + data).split(b"\n")
        for line in lines:
            self.tracker.set_idle(line.strip() == b"idle")
        return True

    def poll(self):
        pass


class MutterIdle:
    """GNOME: ask Mutter how long since the last input."""
    name = "gnome mutter"

    def __init__(self, tracker, bus):
        self.tracker = tracker
        self.bus = bus

    def poll(self):
        try:
            mon = self.bus.get_object("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core")
            ms = int(mon.GetIdletime(dbus_interface="org.gnome.Mutter.IdleMonitor"))
        except dbus.DBusException:
            return
        self.tracker.set_idle(ms >= core.IDLE_SECS * 1000)


class X11Idle:
    """X11: the MIT-SCREEN-SAVER extension reports time since the last input."""
    name = "x11 screensaver extension"

    class Info(ctypes.Structure):
        _fields_ = [("window", ctypes.c_ulong), ("state", ctypes.c_int), ("kind", ctypes.c_int),
                    ("til_or_since", ctypes.c_ulong), ("idle", ctypes.c_ulong), ("eventMask", ctypes.c_ulong)]

    def __init__(self, tracker, x11):
        self.tracker = tracker
        self.x = x11
        self.xss = ctypes.cdll.LoadLibrary(ctypes.util.find_library("Xss") or "libXss.so.1")
        self.xss.XScreenSaverQueryInfo.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(self.Info)]
        self.info = self.Info()

    def poll(self):
        if self.xss.XScreenSaverQueryInfo(self.x.dpy, self.x.root, ctypes.byref(self.info)):
            self.tracker.set_idle(self.info.idle >= core.IDLE_SECS * 1000)


# ---------------------------------------------------------------- putting it together
class Session:
    """Chooses the focus/idle backends once a graphical session is available."""

    def __init__(self, bus, tracker, platform, service):
        self.bus, self.tracker, self.platform, self.service = bus, tracker, platform, service
        self.focus = None     # poller, or "push" for KWin/GNOME
        self.idle = None
        self.x11 = None
        self.warned = False
        self.silent = 0       # how many times in a row the poller got no answer

    def _x11(self):
        if self.x11 is None:
            self.x11 = X11()
        return self.x11

    def choose(self):
        if self.focus is not None:
            return False  # done; stop retrying
        refresh_session_env(self.bus)
        env = os.environ
        wanted = (env.get("PETALTIME_FOCUS") or env.get("SCREENTIME_FOCUS") or "").lower()
        desktop = (env.get("XDG_CURRENT_DESKTOP", "") + ":" + env.get("XDG_SESSION_DESKTOP", "")).lower()
        wayland = bool(env.get("WAYLAND_DISPLAY")) or env.get("XDG_SESSION_TYPE") == "wayland"
        try:
            if wanted == "kwin" or (not wanted and bus_has(self.bus, "org.kde.KWin")):
                self.focus, kind = "push", "kwin"
                self.bus.watch_name_owner("org.kde.KWin", lambda owner: GLib.idle_add(load_kwin_script, self.bus)
                                          if owner else self.tracker.desktop_gone())
            elif wanted == "gnome" or (not wanted and bus_has(self.bus, "org.gnome.Shell")):
                self.focus, kind = "push", "gnome extension"
                self.bus.watch_name_owner("org.gnome.Shell", lambda owner: owner or self.tracker.desktop_gone())
                GLib.timeout_add_seconds(60, self._check_gnome_extension)
            elif wanted == "sway" or (not wanted and env.get("SWAYSOCK") and has("swaymsg")):
                self.focus = SwayFocus()
            elif wanted == "hyprland" or (not wanted and env.get("HYPRLAND_INSTANCE_SIGNATURE") and has("hyprctl")):
                self.focus = HyprlandFocus()
            elif wanted == "niri" or (not wanted and env.get("NIRI_SOCKET") and has("niri")):
                self.focus = NiriFocus()
            elif wanted == "x11" or (not wanted and env.get("DISPLAY") and not wayland):
                self.focus = X11Focus(self._x11())
            elif wanted == "none":
                self.focus, kind = "push", "none"
            else:
                if not self.warned:
                    self.warned = True
                    log("no supported desktop found yet (KDE, GNOME, Sway, Hyprland, niri or X11); "
                        "will keep looking. Sound and commands are still counted.")
                return True  # retry later
        except OSError as e:
            log("focus backend failed:", e)
            return True
        if self.focus != "push":
            kind = self.focus.name
        self.platform.focus_backend = kind
        log("focused window from:", kind)

        # Idle detection
        try:
            if "gnome" in desktop or kind == "gnome extension":
                self.idle = MutterIdle(self.tracker, self.bus)
            elif wayland and env.get("WAYLAND_DISPLAY"):
                self.idle = WaylandIdle(self.tracker)
            elif env.get("DISPLAY"):
                self.idle = X11Idle(self.tracker, self._x11())
        except OSError as e:
            log("idle detection unavailable:", e)
        self.platform.idle_backend = self.idle.name if self.idle else "none"
        log("idle from:", self.platform.idle_backend)
        return False

    def _check_gnome_extension(self):
        if not self.service.last_report:
            log("no reports from the GNOME Shell extension yet. Run ./install.sh, then log out and back in "
                "(or: gnome-extensions enable screentime@fugaiii.github.io)")
        return False

    def poll(self):
        if self.focus is not None and self.focus != "push":
            try:
                got = self.focus.poll()
            except Exception as e:
                log("focus poll failed:", e)
                got = None
            if got is not None:
                self.silent = 0
                self.tracker.set_window(*got)
            else:
                self.silent += 1
                if self.silent == GONE:
                    self.tracker.desktop_gone()
        if self.idle:
            self.idle.poll()


def watch_lock(bus, system_bus, tracker):
    """Screen lock: desktop screensaver signals, plus logind's LockedHint."""
    for iface in ("org.freedesktop.ScreenSaver", "org.gnome.ScreenSaver", "org.cinnamon.ScreenSaver",
                  "org.mate.ScreenSaver", "org.xfce.ScreenSaver"):
        bus.add_signal_receiver(tracker.set_locked, signal_name="ActiveChanged", dbus_interface=iface)
    if not system_bus:
        return
    try:
        user = system_bus.get_object("org.freedesktop.login1", f"/org/freedesktop/login1/user/_{os.getuid()}")
        display = user.Get("org.freedesktop.login1.User", "Display", dbus_interface="org.freedesktop.DBus.Properties")
        path = str(display[1])
        if path == "/":
            return

        def changed(iface, props, _invalid):
            if "LockedHint" in props:
                tracker.set_locked(bool(props["LockedHint"]))
        system_bus.add_signal_receiver(changed, signal_name="PropertiesChanged",
                                       dbus_interface="org.freedesktop.DBus.Properties",
                                       bus_name="org.freedesktop.login1", path=path)
    except dbus.DBusException:
        pass


def add_signal(sig, handler):
    try:
        from gi.repository import GLibUnix
        GLibUnix.signal_add(GLib.PRIORITY_HIGH, sig, handler)
    except (ImportError, AttributeError):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, handler)


# ---------------------------------------------------------------- notifications + updates
UPDATED_MARKER = os.path.join(store.DATA_DIR, ".updated-from")


class LogNotifier:
    """Without a desktop there's nowhere to show a notification: it goes to the log instead."""
    def send(self, summary, body, actions=()):
        log(summary + ":", body)


class Notifier:
    """Desktop notifications (org.freedesktop.Notifications: KDE, GNOME, Xfce, Sway with mako/dunst...)."""
    PATH = "/org/freedesktop/Notifications"

    def __init__(self, bus):
        self.bus = bus
        self.actions = {}   # notification id -> {action key: callback}
        bus.add_signal_receiver(self._invoked, "ActionInvoked", "org.freedesktop.Notifications", path=self.PATH)
        bus.add_signal_receiver(self._closed, "NotificationClosed", "org.freedesktop.Notifications", path=self.PATH)

    def send(self, summary, body, actions=()):
        """actions: [(key, label, callback)]. Must be called from the main loop."""
        flat = []
        for key, label, _ in actions:
            flat += [key, label]
        icon = os.path.join(ROOT, "assets", "icon.png")

        def sent(nid):
            if actions:
                self.actions[int(nid)] = {key: cb for key, _, cb in actions}
        try:
            obj = self.bus.get_object("org.freedesktop.Notifications", self.PATH)
            obj.Notify("Petaltime", dbus.UInt32(0), icon if os.path.exists(icon) else "", summary, body,
                       dbus.Array(flat, signature="s"), {"urgency": dbus.Byte(1)}, dbus.Int32(-1),
                       dbus_interface="org.freedesktop.Notifications",
                       reply_handler=sent, error_handler=lambda e: log("notification failed:", e))
        except dbus.DBusException as e:
            log("no notification service:", e)
        return False   # (so it can be used with GLib.idle_add)

    def _invoked(self, nid, key):
        cb = self.actions.get(int(nid), {}).get(str(key))
        if cb:
            self.actions.pop(int(nid), None)
            cb()

    def _closed(self, nid, *_):
        self.actions.pop(int(nid), None)


def is_git_install():
    return os.path.isdir(os.path.join(ROOT, ".git")) and has("git")


def run_update_in_background():
    """`petaltime update --auto`, outside this service: the installer restarts the service."""
    cmd = [sys.executable, os.path.join(HERE, "petaltime_cli.py"), "update", "--auto"]
    if has("systemd-run"):
        cmd = ["systemd-run", "--user", "--collect", "--quiet", "--unit", f"petaltime-update-{int(time.time())}"] + cmd
    try:
        subprocess.Popen(cmd, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        log("updating:", " ".join(cmd))
    except OSError as e:
        log("could not start the update:", e)


def open_url(url):
    try:
        subprocess.Popen(["xdg-open", url], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def copy_update_command(notifier, command):
    """The notification's Copy command button: copy it, then say what to do with it."""
    if core.copy_to_clipboard(command):
        notifier.send("Update command copied",
                      f"Open a terminal, paste it (Ctrl+Shift+V) and press Enter:\n{command}\n"
                      "It updates Petaltime to the newest version.")
    else:
        notifier.send("Couldn't copy the command", f"Type this into a terminal and press Enter:\n{command}")


def setup_updates(tracker, notifier):
    def announce(found):
        command = tracker.platform.update_command
        can_click = is_git_install() and not core.packaged()
        actions = [("default", "What's new", lambda: open_url(found["url"]))]
        if can_click:
            actions.append(("update", "Update now", run_update_in_background))
        if command:
            actions.append(("copy", "Copy command", lambda: copy_update_command(notifier, command)))
        actions.append(("notes", "What's new", lambda: open_url(found["url"])))
        body = core.update_text(found, command, can_click)
        GLib.idle_add(notifier.send, "Petaltime update available", body, actions)

    core.start_update_checks(tracker, announce)

    # Just updated? Say so once.
    try:
        with open(UPDATED_MARKER, encoding="utf-8") as f:
            old = f.read().strip()
        os.unlink(UPDATED_MARKER)
        if old and old != core.VERSION:
            GLib.timeout_add_seconds(3, notifier.send, "Petaltime updated",
                                     f"Updated from {old} to {core.VERSION}. Your data and settings are unchanged.")
    except OSError:
        pass


# ---------------------------------------------------------------- installed as a package
SETUP_MARKER = os.path.join(store.CONFIG_DIR, ".setup-version")


# Terminals and how each one is told to run a command, the system's own choice first.
TERMINALS = [("xdg-terminal-exec",), ("x-terminal-emulator", "-e"), ("konsole", "-e"), ("ptyxis", "--"), ("kgx", "--"),
             ("gnome-terminal", "--"), ("xfce4-terminal", "-x"), ("mate-terminal", "-x"), ("qterminal", "-e"),
             ("foot",), ("kitty",), ("alacritty", "-e"), ("ghostty", "-e"), ("wezterm", "start", "--"),
             ("tilix", "-e"), ("terminator", "-x"), ("lxterminal", "-e"), ("deepin-terminal", "-e"),
             ("urxvt", "-e"), ("st", "-e"), ("xterm", "-e")]


def has_screen():
    """Can a window be opened yet? (At login, the tracker can start before the desktop does.)"""
    if has("systemd-run"):
        try:
            env = subprocess.run(["systemctl", "--user", "show-environment"], text=True, capture_output=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return False
        return any(line.startswith(("DISPLAY=", "WAYLAND_DISPLAY=")) for line in env.splitlines())
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def ask_browser_in_window():
    """Opens a terminal window that asks which browser extension to get. Software centres have no
    terminal to ask in, and package managers shouldn't stop for questions."""
    terminal = next((t for t in TERMINALS if has(t[0])), None)
    if not terminal:
        return log("no terminal found to ask about the browser extension in")
    cmd = [*terminal, sys.executable, os.path.join(HERE, "petaltime_cli.py"), "browser", "--window"]
    if has("systemd-run"):   # (outside this service, so restarting the tracker doesn't close it)
        cmd = ["systemd-run", "--user", "--collect", "--quiet", *cmd]
    try:
        subprocess.Popen(cmd, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        log("could not open a terminal:", e)


def ask_browser_when_ready(tries=60):
    """Waits for the desktop (up to 5 minutes), then asks, unless they've already chosen."""
    for _ in range(tries):
        if store.browser_choice():
            return
        if has_screen():
            return ask_browser_in_window()
        time.sleep(5)


def setup_if_needed(notifier):
    """A package can't set anything up in people's home folders, so the tracker does it the first
    time it runs for someone (and again after an upgrade): install.sh, which for a package only
    adds the shell hooks, settings and the GNOME extension. Then the tracker says hello once."""
    try:
        with open(SETUP_MARKER, encoding="utf-8") as f:
            done = f.read().strip()
    except OSError:
        done = ""
    if done == core.VERSION:
        return
    os.makedirs(store.DATA_DIR, exist_ok=True)
    try:
        with open(os.path.join(store.DATA_DIR, "setup.log"), "w") as out:
            proc = subprocess.Popen([os.path.join(ROOT, "install.sh"), "--yes", "--no-autostart"], cwd=ROOT,
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
    except OSError as e:
        log("could not set up:", e)
        return
    log("setting up for this person (install.sh), log in", out.name)

    def wait():
        proc.wait()
        ok = proc.returncode == 0
        log("setup", "finished" if ok else "failed, see " + out.name)
        if ok and not done:
            GLib.idle_add(notifier.send, "Petaltime is running",
                          "Open http://127.0.0.1:7777 to see your screen time, or type petaltime in a terminal. "
                          "New terminals will also time your commands. "
                          "To choose your browser's extension, type petaltime browser.")
            ask_browser_when_ready()
    threading.Thread(target=wait, name="setup", daemon=True).start()


def own_children():
    """Process ids of the helpers this tracker started (idle helper, sound checks)."""
    me, kids = os.getpid(), []
    for entry in os.listdir("/proc"):
        if entry.isdigit():
            try:
                with open(f"/proc/{entry}/stat") as f:
                    stat = f.read()
                if int(stat[stat.rindex(")") + 2:].split()[1]) == me:
                    kids.append(int(entry))
            except (OSError, ValueError, IndexError):
                pass
    return kids


class PackageWatch:
    """When the package manager upgrades or removes Petaltime, the running tracker's files change
    under it. Restart into the new version (saying "Petaltime updated"), or stop if it was removed.
    Acts only when it sees the same change twice in a row, so a half-finished upgrade is left alone."""
    EVERY = 60

    def __init__(self, tracker, quit_loop):
        self.tracker, self.quit_loop, self.seen = tracker, quit_loop, None

    def check(self):
        on_disk = core.version_on_disk()
        change = None if on_disk == core.VERSION else on_disk or "removed"
        if change is None or change != self.seen:
            self.seen = change
            return True
        self.tracker.tick()
        self.tracker.flush()
        if change == "removed":
            log("Petaltime was uninstalled: stopping")
            self.quit_loop()
            return False
        log(f"Petaltime {change} was installed: restarting into it")
        try:
            with open(UPDATED_MARKER, "w", encoding="utf-8") as f:
                f.write(core.VERSION)
        except OSError:
            pass
        for pid in own_children():
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        os.execv(sys.executable, [sys.executable, os.path.join(HERE, "petaltimed.py"), *sys.argv[1:]])


def main():
    if "--version" in sys.argv:
        print("petaltimed", core.VERSION)
        return
    store.private_folder(RUNTIME)
    if core.port_in_use():
        sys.exit(f"petaltimed: port {core.PORT} is already in use (is petaltimed already running?)")
    DBusGMainLoop(set_as_default=True)
    try:
        bus = dbus.SessionBus()
    except dbus.DBusException as e:
        # A computer without a desktop (a server, or a login over SSH without dbus-user-session):
        # no windows, no sound, no notifications. Terminal commands are still counted.
        bus = None
        log("no session bus, so no desktop to watch: only terminal commands are counted", f"({e})")
    try:
        system_bus = dbus.SystemBus()
    except dbus.DBusException:
        system_bus = None

    platform = LinuxPlatform()
    tracker = core.Tracker(platform, store.CONFIG_PATH)
    if bus is not None:
        for attempt in range(5):   # (right after a restart, the bus may still be letting go of the old name)
            try:
                bus_name = dbus.service.BusName(BUS_NAME, bus, do_not_queue=True)  # noqa: F841
                break
            except dbus.NameExistsException:
                if attempt == 4:
                    sys.exit("petaltimed: already running")
                time.sleep(1)
        service = Service(bus, tracker)
        watch_lock(bus, system_bus, tracker)
        session = Session(bus, tracker, platform, service)
        if session.choose():
            GLib.timeout_add_seconds(10, session.choose)   # (returns False once a desktop is found)
        notifier = Notifier(bus)
    else:
        session, notifier = None, LogNotifier()
        platform.focus_backend = platform.idle_backend = "none"

    core.start_server(tracker)
    if bus is not None:
        tracker.start_audio()
    setup_updates(tracker, notifier)
    if session:
        GLib.timeout_add_seconds(POLL, core.safe(session.poll))
    GLib.timeout_add_seconds(core.TICK, core.safe(tracker.tick))
    GLib.timeout_add_seconds(core.FLUSH, core.safe(tracker.flush))

    loop = GLib.MainLoop()

    def stop(*_):
        core.safe(tracker.tick)()       # (a failed save mustn't keep the computer from shutting down)
        core.safe(tracker.flush)()
        loop.quit()
        return False

    add_signal(signal.SIGTERM, stop)
    add_signal(signal.SIGINT, stop)
    if core.packaged():
        setup_if_needed(notifier)
        GLib.timeout_add_seconds(PackageWatch.EVERY, core.safe(PackageWatch(tracker, loop.quit).check))
    log(f"petaltimed {core.VERSION} running; dashboard at http://127.0.0.1:{core.PORT}")
    loop.run()


if __name__ == "__main__":
    main()
