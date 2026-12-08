"""The browser extension: is it in a browser already, and getting it ready for people to add."""
import ctypes
import glob
import json
import os
import shutil
import subprocess
import uuid
import zipfile

import store

ID = "screentime@fugaiii.github.io"     # in Firefox-type browsers (Chrome-type ones make up an id from the folder)
XPI = "petaltime-firefox.xpi"
HELP = "https://github.com/fugaiii/petaltime#add-the-browser-extension"
WINDOWS = os.name == "nt"
HOME = os.path.expanduser("~")

# Where browsers keep their profiles.
if WINDOWS:
    ROAMING, LOCAL = os.environ.get("APPDATA") or HOME, os.environ.get("LOCALAPPDATA") or HOME
    FIREFOX_PROFILES = [os.path.join(ROAMING, d, "Profiles", "*")
                        for d in (r"Mozilla\Firefox", "zen", "librewolf", "Floorp", "Waterfox")]
    CHROMIUM_PROFILES = [os.path.join(LOCAL, d, "User Data", "*")
                         for d in (r"Google\Chrome*", "Chromium", r"BraveSoftware\Brave-Browser*", "Vivaldi", r"Microsoft\Edge*")]
    CHROMIUM_PROFILES += [os.path.join(ROAMING, "Opera Software", "Opera*"), os.path.join(ROAMING, "Opera Software", "Opera*", "*")]
else:
    CONFIG = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
    FLATPAK, SNAP = os.path.join(HOME, ".var", "app", "*"), os.path.join(HOME, "snap", "*", "common")
    FIREFOX_PROFILES = [os.path.join(base, d, "*") for base in (HOME, FLATPAK, SNAP)
                        for d in (".mozilla/firefox", ".zen", ".librewolf", ".floorp", ".waterfox")]
    FIREFOX_PROFILES += [os.path.join(base, d, "*") for base in (CONFIG, os.path.join(FLATPAK, "config"), os.path.join(FLATPAK, ".config"))
                         for d in ("mozilla/firefox", "zen", "librewolf/librewolf", "floorp", "waterfox")]
    CHROMIUM_PROFILES = [os.path.join(base, d, "*") for base in (CONFIG, os.path.join(FLATPAK, "config"), SNAP)
                         for d in ("google-chrome*", "chromium", "BraveSoftware/Brave-Browser*", "vivaldi*", "microsoft-edge*", "opera*")]
    CHROMIUM_PROFILES += [os.path.join(base, "opera*") for base in (CONFIG, os.path.join(FLATPAK, "config"))]


# ---------------------------------------------------------------- is it there?
def is_ours(folder):
    try:
        with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
            return "github.com/fugaiii/" in json.load(f).get("homepage_url", "")
    except (OSError, ValueError, AttributeError):
        return False


def in_chromium(preferences):
    """Whether this profile loads our extension, and the folder it loads it from is still there."""
    try:
        with open(preferences, encoding="utf-8") as f:
            entries = json.load(f)["extensions"]["settings"].values()
        return any(is_ours(e["path"]) for e in entries if isinstance(e, dict) and os.path.isabs(e.get("path") or ""))
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return False


def find():
    """Looks in the browsers' own folders: Firefox-type browsers keep a copy of the extension in the
    profile (the downloaded file may be moved or deleted), Chrome-type ones remember its folder.
    Returns "ok", "downloaded" (the file is in Downloads, but in no browser) or "missing"."""
    if any(glob.glob(os.path.join(p, "extensions", ID + ".xpi")) for p in FIREFOX_PROFILES):
        return "ok"
    for p in CHROMIUM_PROFILES:
        for name in ("Preferences", "Secure Preferences"):
            if any(in_chromium(path) for path in glob.glob(os.path.join(p, name))):
                return "ok"
    return "downloaded" if glob.glob(os.path.join(glob.escape(downloads_dir()), "petaltime-firefox*.xpi")) else "missing"


# ---------------------------------------------------------------- getting it ready
def downloads_dir():
    """The Downloads folder, also when it has another name or was moved."""
    path = ""
    try:
        if WINDOWS:
            folder_id = (ctypes.c_ubyte * 16).from_buffer_copy(
                uuid.UUID("374DE290-123F-4565-9164-39C4925E467B").bytes_le)   # FOLDERID_Downloads
            found = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(found)) == 0:
                path = found.value
        else:
            path = subprocess.run(["xdg-user-dir", "DOWNLOAD"], text=True, capture_output=True).stdout.strip()
    except OSError:
        pass
    return path if path and path.rstrip("/") != HOME else os.path.join(HOME, "Downloads")


def files(family):
    """{file name: contents} of the extension for "firefox" or "chromium" (the Makefile does the same for releases)."""
    import core
    folder = core.resource("extension")          # (inside the Windows .exe)
    if not os.path.isdir(folder):
        folder = os.path.join(core.APP_DIR, "extension")
    out = {}
    for name in (f"manifest.{family}.json", "background.js", "icon.png"):
        with open(os.path.join(folder, name), "rb") as f:
            out[name] = f.read()
    manifest = json.loads(out.pop(f"manifest.{family}.json"))
    manifest["version"] = core.VERSION
    return {"manifest.json": json.dumps(manifest, indent=2).encode(), **out}


def dist_dir():
    """Where the ready-made extensions are. Chrome-type browsers keep loading theirs from here."""
    import core
    return store.DATA_DIR if WINDOWS else os.path.join(core.APP_DIR, "dist")


def chromium_dir():
    return os.path.join(dist_dir(), "chromium-extension" if WINDOWS else "chromium")


def build(choice):
    """Packs the chosen extensions (a package install already has them ready)."""
    import core
    if core.packaged():
        return
    for family in store.BROWSER_CHOICES[choice]:
        if family == "chromium":
            os.makedirs(chromium_dir(), exist_ok=True)
            for name, data in files(family).items():
                with open(os.path.join(chromium_dir(), name), "wb") as f:
                    f.write(data)
        else:
            os.makedirs(dist_dir(), exist_ok=True)
            with zipfile.ZipFile(os.path.join(dist_dir(), XPI), "w") as z:
                for name, data in files(family).items():   # (no dates: the same version is always the same file)
                    z.writestr(zipfile.ZipInfo(name), data, zipfile.ZIP_DEFLATED)


def prepare(choice):
    """Puts the chosen extensions where people can add them to their browser. Returns {family: path}.
    The Firefox one goes to Downloads: browsers installed as Flatpak or Snap can only open files from there."""
    build(choice)
    paths = {}
    for family in store.BROWSER_CHOICES[choice]:
        if family == "chromium":
            paths[family] = chromium_dir()
        else:
            os.makedirs(downloads_dir(), exist_ok=True)
            paths[family] = shutil.copyfile(os.path.join(dist_dir(), XPI), os.path.join(downloads_dir(), XPI))
    return paths


def also(family):
    """The new choice after picking one more: firefox, then chromium = both. "none" never undoes a choice."""
    families = set(store.BROWSER_CHOICES[store.browser_choice() or "none"]) | set(store.BROWSER_CHOICES[family])
    return next(key for key, value in store.BROWSER_CHOICES.items() if set(value) == families)
