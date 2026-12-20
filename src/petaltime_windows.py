"""Petaltime for Windows: a tray app that tracks the focused app, apps and websites playing
sound, and Zoom meetings, and shows everything on the dashboard at http://127.0.0.1:7777.

    petaltime.exe              start (or, if already running, just open the dashboard)
    petaltime.exe --background start without opening the dashboard (used at Windows sign-in)
    petaltime.exe --selftest F check that tracking works and write a report to file F
"""
import ctypes
import json
import os
import sys
import threading
import time
import webbrowser
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core  # noqa: E402
import store  # noqa: E402
import webext  # noqa: E402
from core import log  # noqa: E402

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
version = ctypes.WinDLL("version", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")

DASHBOARD = f"http://127.0.0.1:{core.PORT}"
POLL = 1
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "Petaltime"
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
DWMWA_CLOAKED = 14
ZOOM_MEETING_CLASSES = {"confmultitabcontentwndclass", "zpcontentviewwndclass"}
SHELL_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW"}   # taskbar, desktop
FILE_EXPLORER_CLASSES = {"CabinetWClass", "ExploreWClass"}   # explorer.exe's own windows that are an app
TH32CS_SNAPPROCESS = 0x2
INVALID_HANDLE = ctypes.c_void_p(-1).value

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.EnumChildWindows.argtypes = [wintypes.HWND, WNDENUMPROC, wintypes.LPARAM]
user32.OpenInputDesktop.restype = wintypes.HANDLE
user32.SwitchDesktop.argtypes = [wintypes.HANDLE]
user32.CloseDesktop.argtypes = [wintypes.HANDLE]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
version.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
version.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
version.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p),
                                   ctypes.POINTER(wintypes.UINT)]
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


# ---------------------------------------------------------------- window helpers
def window_pid(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def window_class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def window_title(hwnd):
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def exe_path(pid):
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(32768)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        kernel32.CloseHandle(h)


_exe_cache = {}


def exe_ids(pid):
    """['spotify.exe', 'spotify'] for a process: config files can use either.
    Cached for a minute: this runs for every open window every second."""
    now = time.monotonic()
    hit = _exe_cache.get(pid)
    if hit and now - hit[0] < 60:
        return hit[1]
    if len(_exe_cache) > 500:
        _exe_cache.clear()
    ids = _exe_ids(pid)
    _exe_cache[pid] = (now, ids)
    return ids


def _exe_ids(pid):
    path = exe_path(pid)
    if not path:
        return []
    base = os.path.basename(path).lower()
    return [base, core.plain_id(base)]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
_parents = (0.0, {})


def parent_pids():
    """{process id: its parent's id} for every running process (cached for a few seconds)."""
    global _parents
    if time.time() - _parents[0] < 10:
        return _parents[1]
    out = {}
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap and snap != INVALID_HANDLE:
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(entry)
            ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                out[entry.th32ProcessID] = entry.th32ParentProcessID
                ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(snap)
    _parents = (time.time(), out)
    return out


def sound_owner(pid):
    """Apps built on WebView2 (Widgets, the new Outlook and Teams, Copilot...) play sound from
    msedgewebview2.exe; the app it belongs to is the first parent that isn't WebView2."""
    for _ in range(5):
        if "msedgewebview2.exe" not in exe_ids(pid):
            return pid
        pid = parent_pids().get(pid)
        if not pid:
            return None
    return None


def is_cloaked(hwnd):
    val = ctypes.c_int(0)
    dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(val), ctypes.sizeof(val))
    return val.value != 0


def top_windows():
    """Visible, not minimized, not cloaked top-level windows."""
    out = []

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd) and not is_cloaked(hwnd) \
                and window_title(hwnd):
            out.append(hwnd)
        return True
    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


def real_app_pid(hwnd):
    """Store apps live inside ApplicationFrameHost.exe; find the app's own process."""
    pid = window_pid(hwnd)
    if not exe_path(pid).lower().endswith("applicationframehost.exe"):
        return pid
    found = []

    def cb(child, _):
        cpid = window_pid(child)
        if cpid != pid:
            found.append(cpid)
            return False
        return True
    user32.EnumChildWindows(hwnd, WNDENUMPROC(cb), 0)
    return found[0] if found else pid


def file_description(path):
    """The app's friendly name from its .exe (e.g. 'Google Chrome'), if it has one."""
    try:
        size = version.GetFileVersionInfoSizeW(path, None)
        if not size:
            return None
        buf = ctypes.create_string_buffer(size)
        if not version.GetFileVersionInfoW(path, 0, size, buf):
            return None
        ptr, length = ctypes.c_void_p(), wintypes.UINT()
        if not version.VerQueryValueW(buf, r"\VarFileInfo\Translation", ctypes.byref(ptr), ctypes.byref(length)) \
                or length.value < 4:
            return None
        lang, codepage = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_ushort * 2)).contents
        for cp in (f"{lang:04x}{codepage:04x}", "040904b0", "040904e4"):
            if version.VerQueryValueW(buf, rf"\StringFileInfo\{cp}\FileDescription",
                                      ctypes.byref(ptr), ctypes.byref(length)) and length.value > 1:
                text = ctypes.wstring_at(ptr, length.value - 1).strip()
                if text:
                    return text
    except OSError:
        pass
    return None


# ---------------------------------------------------------------- platform
class WindowsPlatform(core.Platform):
    name = "windows"
    asks_on_dashboard = True
    update_how = ("Download the newest .exe (x64, or x86 on 32-bit Windows), quit this version from the tray, "
                  "then run the new one.")

    def __init__(self):
        self._names = {}
        self.steam = core.SteamGames()
        self._audio_warned = False
        self.sound = "windows audio sessions"
        try:
            import comtypes  # noqa: F401
            from pycaw.pycaw import AudioUtilities, IAudioMeterInformation  # noqa: F401
        except Exception as e:  # pragma: no cover
            log("sound tracking unavailable:", e)
            self.sound = None

    def app_kinds(self):
        played = {name.lower(): "games" for path, name in list(self._names.items()) if "\\steamapps\\common\\" in path.lower()}
        return {**self.steam.kinds(), **played}

    def app_name(self, ids, pid=None):
        if ids and ids[0] == "file-explorer":
            return "File Explorer"
        path = exe_path(pid) if pid else ""
        key = path or (ids[0] if ids else "")
        if key in self._names:
            return self._names[key]
        name = file_description(path) if path else None
        if not name or name.lower() in ("application", "app"):
            base = (ids[0] if ids else os.path.basename(path)) or "Unknown"
            base = base[:-4] if base.lower().endswith(".exe") else base
            name = base[:1].upper() + base[1:]
        self._names[key] = name
        return name

    def give_extensions(self, choice):
        return webext.prepare(choice)

    def find_extension(self):
        return webext.find()

    def thread_init(self):
        import comtypes
        comtypes.CoInitialize()  # sound sessions are COM objects, read from the sound thread

    def read_audio(self, skip=None):
        if not self.sound:
            return []
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
        try:
            sessions = AudioUtilities.GetAllSessions()
        except Exception as e:  # e.g. no sound device right now
            if not self._audio_warned:
                log("can't read sound sessions (no sound device?):", e)
                self._audio_warned = True
            return []
        self._audio_warned = False
        out = []
        for s in sessions:
            if not s.Process or s.State != 1:  # 1 = AudioSessionStateActive
                continue
            try:
                peak = s._ctl.QueryInterface(IAudioMeterInformation).GetPeakValue()
            except Exception:
                peak = None
            pid = sound_owner(s.ProcessId) or s.ProcessId
            ids = exe_ids(pid)
            if skip and skip(ids):
                continue
            out.append((f"pid{pid}", ids, pid, None if peak is None else peak > 0.001))
        return out

    def describe(self):
        return {"focus": "win32 foreground window", "idle": "GetLastInputInfo", "sound": self.sound}


# ---------------------------------------------------------------- sampling
def idle_seconds():
    info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return 0
    return ((kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000


def is_locked(foreground_ids):
    if "lockapp.exe" in foreground_ids:
        return True
    desk = user32.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
    if not desk:
        return True  # the secure desktop (lock / UAC screen) is showing
    try:
        return not user32.SwitchDesktop(desk)
    finally:
        user32.CloseDesktop(desk)


def sample():
    """(ids, pid, zoom meeting open, open window ids) for the current moment."""
    fg = user32.GetForegroundWindow()
    ids, pid = [], 0
    if fg:
        pid = real_app_pid(fg)
        ids = exe_ids(pid)
        cls = window_class(fg)
        if cls in SHELL_CLASSES:
            ids = ["windows-shell"]  # taskbar / desktop: not an app (see system-apps.conf)
        elif "explorer.exe" in ids:
            # File Explorer is an app; explorer.exe's other windows (Alt+Tab, the Run box, copy
            # progress...) are the shell.
            ids = ["file-explorer"] if cls in FILE_EXPLORER_CLASSES else ["windows-shell"]
    open_ids, zoom = set(), False
    for hwnd in top_windows():
        wids = exe_ids(real_app_pid(hwnd))
        open_ids.update(wids)
        if "zoom.exe" in wids and (window_class(hwnd).lower() in ZOOM_MEETING_CLASSES
                                   or "meeting" in window_title(hwnd).lower()):
            zoom = True
    return ids, pid, zoom, open_ids


class Runner:
    def __init__(self):
        self.platform = WindowsPlatform()
        self.tracker = core.Tracker(self.platform, store.CONFIG_PATH)
        self.stopping = threading.Event()

    def loop(self):
        last_tick = last_flush = time.time()
        last_error = None
        while not self.stopping.wait(POLL):
            try:
                ids, pid, zoom, windows = sample()
                self.tracker.set_locked(is_locked(ids))
                self.tracker.set_idle(idle_seconds() >= core.IDLE_SECS)
                self.tracker.set_window(ids, pid, zoom, windows)
                now = time.time()
                if now - last_tick >= core.TICK:
                    last_tick = now
                    self.tracker.tick()
                if now - last_flush >= core.FLUSH:
                    last_flush = now         # (first: if saving fails, try again in a minute, not every second)
                    self.tracker.flush()
            except Exception as e:
                if repr(e) != last_error:   # don't fill the log with the same error every second
                    log("sampling failed:", repr(e))
                    last_error = repr(e)

    def stop(self):
        self.stopping.set()
        core.safe(self.tracker.tick)()       # (a failed save mustn't keep it from stopping)
        core.safe(self.tracker.flush)()


# ---------------------------------------------------------------- start with Windows
def autostart_command():
    if getattr(sys, "frozen", False):
        cmd = f'"{sys.executable}"'
    else:
        pyw = sys.executable.replace("python.exe", "pythonw.exe")
        cmd = f'"{pyw}" "{os.path.abspath(__file__)}"'
    return cmd + " --background"


def autostart_enabled():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(on):
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass


def migrate_old_autostart():
    """Petaltime used to be called Screentime: carry 'Start with Windows' over to the new name."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_ALL_ACCESS) as k:
            winreg.QueryValueEx(k, "Screentime")
            winreg.DeleteValue(k, "Screentime")
    except OSError:
        return
    set_autostart(True)


def first_run_setup():
    """On the very first start, turn on 'Start with Windows' (can be turned off from the tray)."""
    marker = os.path.join(store.DATA_DIR, ".installed")
    if os.path.exists(marker):
        return
    try:
        set_autostart(True)
    except OSError as e:
        log("could not enable start with Windows:", e)
    try:
        os.makedirs(store.DATA_DIR, exist_ok=True)
        with open(marker, "w") as f:
            f.write(core.VERSION)
    except OSError as e:      # (a full disk: then it's done again next time, which does no harm)
        log("could not note the first start:", e)


# ---------------------------------------------------------------- tray icon
def run_tray(runner):
    import pystray
    from PIL import Image

    image = Image.open(core.resource("icon-small.png"))
    tracker = runner.tracker

    def open_dashboard(*_):
        webbrowser.open(DASHBOARD)

    def choose_browser(*_):
        webbrowser.open(DASHBOARD + "/?browser")

    def toggle_autostart(*_):
        set_autostart(not autostart_enabled())

    def quit_app(icon, _):
        runner.stop()
        icon.stop()

    def update_label(_):
        u = tracker.update
        return f"Download update ({u['version']})" if u else "Download update"

    def download_update(*_):
        if tracker.update:
            webbrowser.open(tracker.update["url"])

    def toggle_updates(icon, _):
        on = not core.updates_enabled()
        store.save_setting("check_updates", on)
        if not on:
            with tracker.lock:
                tracker.update = None
        icon.update_menu()

    menu = pystray.Menu(
        pystray.MenuItem("Open dashboard", open_dashboard, default=True),
        pystray.MenuItem("Get the browser extension", choose_browser),
        pystray.MenuItem(update_label, download_update, visible=lambda _: tracker.update is not None),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Start with Windows", toggle_autostart, checked=lambda _: autostart_enabled()),
        pystray.MenuItem("Check for updates", toggle_updates, checked=lambda _: core.updates_enabled()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit Petaltime", quit_app),
    )
    icon = pystray.Icon(APP_NAME, image, "Petaltime", menu)

    def on_new(found):
        icon.update_menu()
        try:
            icon.notify(core.update_text(found) + " Right-click the Petaltime tray icon → Download update.",
                        "Petaltime update available")
        except Exception as e:
            log("could not show the update notification:", repr(e))

    core.start_update_checks(tracker, on_new)
    icon.run()


# ---------------------------------------------------------------- self-test (used by CI)
def selftest(path):
    report = {"version": core.VERSION}
    platform = WindowsPlatform()

    def attempt(name, fn):
        try:
            report[name] = fn()
        except Exception as e:
            report[name] = f"ERROR: {e!r}"
    attempt("sample", lambda: [list(x) if isinstance(x, set) else x for x in sample()])
    attempt("idle_seconds", idle_seconds)

    def tray_icon():
        from PIL import Image
        with Image.open(core.resource("icon-small.png")) as im:
            return list(im.size)
    attempt("tray_icon", tray_icon)
    attempt("locked", lambda: is_locked([]))

    def audio():
        platform.thread_init()
        return [list(map(str, s)) for s in platform.read_audio()]
    attempt("audio", audio)
    attempt("name_of_this_process", lambda: platform.app_name(exe_ids(os.getpid()), os.getpid()))
    attempt("update_check", lambda: core.newer_release({"tag_name": "v999.0.0"}))
    attempt("update_check_live", core.check_for_update)   # (None: this is the newest version)
    attempt("downloads", webext.downloads_dir)
    attempt("find_extension", webext.find)
    attempt("extensions", lambda: {family: os.path.exists(path) for family, path in platform.give_extensions("both").items()})
    attempt("explorer_description", lambda: file_description(os.path.join(os.environ["WINDIR"], "explorer.exe")))
    attempt("system_parts", lambda: len(core.system_apps("windows")[0]))     # (system-apps.conf is in the .exe)
    attempt("parent_of_this_process", lambda: parent_pids().get(os.getpid()))
    attempt("sound_owner_of_this_process", lambda: sound_owner(os.getpid()) == os.getpid())
    runner = Runner()
    server = core.start_server(runner.tracker)
    runner.tracker.set_window(["notepad.exe", "notepad"], 0, False, ["notepad"])
    runner.tracker.tick()
    time.sleep(1.2)
    runner.tracker.tick()
    import urllib.request
    with urllib.request.urlopen(f"{DASHBOARD}/api/summary?range=today", timeout=5) as r:
        report["summary_apps"] = json.load(r)["apps"]
    with urllib.request.urlopen(f"{DASHBOARD}/", timeout=5) as r:
        report["dashboard_bytes"] = len(r.read())
    with urllib.request.urlopen(f"{DASHBOARD}/api/status", timeout=5) as r:
        report["status"] = json.load(r)
    server.shutdown()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, default=str)


def relaunch_hidden(args):
    """Started from the source code with python.exe (e.g. double-clicked), which opens a terminal
    window that would stop the tracker when closed. Start again with pythonw.exe, which has no
    window, and let this one exit. Returns False if that isn't possible."""
    exe = os.path.basename(sys.executable).lower()
    if getattr(sys, "frozen", False) or exe != "python.exe" or "--console" in args:
        return False
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pythonw):
        return False
    import subprocess
    try:
        subprocess.Popen([pythonw, os.path.abspath(__file__), *args],
                         creationflags=0x00000008 | 0x00000200,   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
                         close_fds=True)
    except OSError:
        return False
    print("Started in the background (look for the icon next to the clock). You can close this window.")
    return True


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        return selftest(args[args.index("--selftest") + 1])
    if "--version" in args:
        print("petaltime", core.VERSION)
        return
    if relaunch_hidden(args):
        return
    if core.port_in_use():
        # Already running: just show the dashboard.
        if "--background" not in args:
            webbrowser.open(DASHBOARD)
        return
    os.makedirs(store.DATA_DIR, exist_ok=True)
    if getattr(sys, "frozen", False) or not sys.stderr:
        try:
            core.log_to_file(os.path.join(store.DATA_DIR, "petaltime.log"))
        except OSError:      # (a full disk: no log, but tracking all the same)
            pass
    try:
        migrate_old_autostart()
    except OSError as e:
        log("could not move 'Start with Windows' from Screentime:", e)
    first_run_setup()
    try:  # keep "Start with Windows" pointing at this .exe (e.g. after downloading a new version)
        if autostart_enabled():
            set_autostart(True)
    except OSError:
        pass
    try:  # a new version brings a new extension: refresh the folder Chrome-type browsers load it from
        if os.path.isdir(webext.chromium_dir()):
            webext.build("chromium")
    except OSError as e:
        log("could not update the browser extension:", e)
    runner = Runner()
    core.start_server(runner.tracker)
    runner.tracker.start_audio()
    threading.Thread(target=runner.loop, daemon=True).start()
    log(f"petaltime {core.VERSION} running; dashboard at {DASHBOARD}")
    if "--background" not in args:
        webbrowser.open(DASHBOARD)
    run_tray(runner)


if __name__ == "__main__":
    main()
