<p align="center"><img src="assets/icon.png" width="96" alt=""></p>

<h1 align="center">Screentime</h1>

<p align="center">
A private, local screen-time tracker for <b>Linux</b> and <b>Windows</b>.<br>
It counts the apps you actually use, the websites you listen to, and how long your terminal commands take.<br>
Nothing ever leaves your computer.
</p>

<p align="center">
<img src="assets/screenshot-dashboard.png" width="760" alt="The web dashboard showing this week's screen time">
</p>

---

## Contents

- [What it counts](#what-it-counts)
- [Supported systems](#supported-systems)
- [Install on Windows](#install-on-windows)
- [Install on Linux](#install-on-linux)
- [Add the browser extension](#add-the-browser-extension) (for websites with sound)
- [Using it](#using-it): dashboard, terminal commands, live view
- [Colours](#colours)
- [Settings (`apps.conf`)](#settings-appsconf)
- [Privacy and how it works](#privacy-and-how-it-works)
- [Updating](#updating) · [Uninstalling](#uninstalling)
- [Troubleshooting](#troubleshooting)
- [For developers](#for-developers)

---

## What it counts

| What | When it counts |
|---|---|
| **The app you're using** | While its window is focused, until you've been away from the keyboard and mouse for **5 minutes**. Locking the screen stops it immediately. |
| **Anything playing sound** | Music, videos, games, calls: even in the background and even when you're not touching the computer. Screentime checks for *real* sound, so apps that keep a silent audio channel open don't count. |
| **Websites with sound** | With the [browser extension](#add-the-browser-extension), sound from your browser is listed **by website** (youtube.com, music.apple.com, ...) instead of just "Firefox". |
| **Zoom meetings** | The whole meeting, even if you just listen and never touch the keyboard. |
| **"Always" apps** | Apps you choose (a desktop pet, a timer...) count whenever they're open and you're at the computer. See [Settings](#settings-appsconf). |
| **Terminal commands** *(Linux)* | How long each command in bash, zsh or fish takes, grouped by command, with exit codes when they fail. |

Things happening at the same time (e.g. music while you code) are **counted once** in your total.
Apps you used for less than 15 seconds aren't listed (they still count towards the total).
System parts (panels, the lock screen, screenshot tools, the Windows taskbar...) are never counted.

Data is kept for **this month and last month**; anything older is deleted automatically.

---

## Supported systems

| System | What you get |
|---|---|
| **Windows 10 / 11** | Tray app + web dashboard. |
| **Linux: KDE Plasma 5 and 6** (Wayland or X11) | Everything: web dashboard, `screentime` terminal command, live view, command timing. |
| **Linux: GNOME 40+** (Wayland or X11) | Everything (installs a tiny GNOME Shell extension; log out and back in once). |
| **Linux: Sway, Hyprland, niri** | Everything. |
| **Linux: Xfce, Cinnamon, MATE, LXQt, Budgie, i3, Openbox...** (X11) | Everything. |
| Other Wayland compositors | Sound, websites and commands are counted; the focused app isn't (there's no standard way to see it). |

How well tested: KDE Plasma 6 (Wayland) is used every day. Windows, X11 (Openbox) and Sway are tested automatically
on every change, and the installer is tested on Debian, Ubuntu, Fedora, Arch and openSUSE. GNOME, Plasma 5, Hyprland
and niri support is written to their documentation but hasn't been tried on a real machine yet. If something doesn't
work there, please [open an issue](https://github.com/fugaiii/screentime/issues) with the output of `screentime status`.

Linux distributions: anything with **apt** (Debian, Ubuntu, Mint, Pop!_OS), **dnf** (Fedora), **pacman** (Arch, Manjaro, EndeavourOS),
**zypper** (openSUSE), **xbps** (Void) or **apk** (Alpine). The installer is tested on Debian, Ubuntu, Fedora, Arch and openSUSE.
Sound needs **PipeWire** or **PulseAudio** (every mainstream distro has one of them).

---

## Install on Windows

1. Go to the [**Releases page**](https://github.com/fugaiii/screentime/releases/latest) and download **`Screentime-…-windows.exe`**.
2. Double-click it.
   - Windows may show **"Windows protected your PC"**, because the app isn't signed with a paid certificate.
     Click **More info → Run anyway**. (The .exe is built automatically from the code in this repository.)
3. Your browser opens the dashboard at **http://127.0.0.1:7777**, and a pink clock icon appears in the
   **tray** (bottom right, next to the clock; it may be hidden under the **^** arrow).

That's it. You can put the .exe anywhere (e.g. in `Documents`); it doesn't need installing.

- **Open the dashboard:** click the tray icon, or run the .exe again, or visit http://127.0.0.1:7777 (bookmark it!).
- **Start with Windows:** on by default. Right-click the tray icon to turn **Start with Windows** off or on.
- **Quit:** right-click the tray icon → **Quit Screentime**.
- To count **websites with sound**, also [add the browser extension](#add-the-browser-extension).

On Windows, Screentime is web-only: there's no terminal command, and terminal commands aren't timed.

---

## Install on Linux

You'll need a terminal. Copy and paste these lines one at a time:

```bash
git clone https://github.com/fugaiii/screentime.git ~/.local/share/screentime-app
cd ~/.local/share/screentime-app
./install.sh
```

> Don't have `git`? Install it first: `sudo apt install git` (Debian/Ubuntu/Mint), `sudo dnf install git` (Fedora),
> `sudo pacman -S git` (Arch), `sudo zypper install git` (openSUSE).
> You can clone to any folder you like; just don't delete or move it afterwards (Screentime runs from there).

The installer explains each step and asks before it installs anything with `sudo`. It:

1. **Checks for what it needs and offers to install anything missing** (see the list below).
2. **Builds** a tiny helper that notices when you're idle, and packs the browser extensions.
3. **Adds the `screentime` command** (to `~/.local/bin`).
4. **Creates your settings file**, `~/.config/screentime/apps.conf` (an existing one is kept).
5. On GNOME, **installs the GNOME Shell extension** (log out and back in once afterwards).
6. **Sets up command timing** for bash, zsh and fish (whichever you have).
7. **Starts the tracker** and makes it start automatically every time you log in.

Then open **http://127.0.0.1:7777**, or type `screentime` in a new terminal.
To count **websites with sound**, [add the browser extension](#add-the-browser-extension).

### Installer options

| Option | What it does |
|---|---|
| `--yes` | Don't ask before installing packages. |
| `--skip-deps` | Don't check or install system packages (you've installed them yourself). |
| `--deps-only` | Only install the system packages, then stop. |
| `--no-shell-hook` | Don't time terminal commands. |
| `--no-autostart` | Don't start the tracker automatically at login. |

### Dependencies

The installer installs these for you; this list is for reference.

| Needed for | Debian / Ubuntu | Fedora | Arch | openSUSE |
|---|---|---|---|---|
| Python 3.9 or newer | `python3` | `python3` | `python` | `python3` |
| Talking to the desktop | `python3-dbus` `python3-gi` | `python3-dbus` `python3-gobject` | `python-dbus` `python-gobject` | `python3-dbus-python` `python3-gobject` |
| Seeing which apps play sound | `pipewire-bin` | `pipewire-utils` | `pipewire` | `pipewire-tools` |
| Telling sound from silence | `pulseaudio-utils` | `pulseaudio-utils` | `libpulse` | `pulseaudio-utils` |
| Idle detection on Wayland (not GNOME) | `gcc` `make` `pkg-config` `libwayland-dev` `libwayland-bin` | `gcc` `make` `pkgconf-pkg-config` `wayland-devel` | `gcc` `make` `pkgconf` `wayland` | `gcc` `make` `pkgconf-pkg-config` `wayland-devel` |
| Idle detection on X11 | `libxss1` | `libXScrnSaver` | `libxss` | `libXss1` |
| Packing the browser extension | `zip` | `zip` | `zip` | `zip` |

On **Sway, Hyprland or niri**, the tracker finds your session on its own. If your window manager doesn't use
systemd, the installer adds an autostart entry instead; for Sway/Hyprland add
`exec python3 ~/.local/share/screentime-app/src/screentimed.py` to your config (the installer tells you the exact line).

---

## Add the browser extension

The extension tells Screentime which **websites** are playing sound, so you see "youtube.com: 2 h" instead of "Firefox: 2 h".
It only talks to Screentime on your own computer (127.0.0.1) and never sends anything anywhere else.

Without it, browser sound is still counted, just under the browser's name.

Get the extension file from the [Releases page](https://github.com/fugaiii/screentime/releases/latest)
(on Linux it's also in the `dist/` folder after running `./install.sh`).

### Zen, LibreWolf, Floorp, Firefox Developer Edition / Nightly / ESR

These browsers let you install extensions that aren't from Mozilla's add-on store:

1. Type **`about:config`** in the address bar, accept the warning, search for
   **`xpinstall.signatures.required`** and set it to **`false`** (double-click it).
2. Open **`about:addons`**, click the **⚙ gear** → **Install Add-on From File…**, and pick **`screentime-firefox.xpi`**.
3. Click **Add**.

### Regular Firefox

Regular Firefox only allows extensions signed by Mozilla, and this one isn't published there yet. You can load it until
Firefox restarts: open **`about:debugging#/runtime/this-firefox`** → **Load Temporary Add-on…** → pick `screentime-firefox.xpi`.

### Chrome, Brave, Edge, Vivaldi, Opera

1. Unzip **`screentime-chromium.zip`** into a folder you'll keep (e.g. `Documents\screentime-extension`).
   On Linux you can use the ready folder `dist/chromium` instead.
2. Open the extensions page: `chrome://extensions` (Brave: `brave://extensions`, Edge: `edge://extensions`).
3. Turn on **Developer mode** (top right; on Edge it's on the left).
4. Click **Load unpacked** and choose the folder.

To check it's working, play a YouTube video for a minute and look at **Websites with sound** on the dashboard.

---

## Using it

### The dashboard (Linux and Windows)

Open **http://127.0.0.1:7777** in any browser. Tabs: **Today, Yesterday, This week, Last week, This month, Last month**
(the tab bar stays at the top while you scroll; the round button next to it changes the [colours](#colours)).
It shows your total, a chart by hour or day, apps, websites with sound, and (on Linux) your top terminal commands.
The **Reset** button at the bottom deletes the tracked time for today, this week or this month.

### The `screentime` command (Linux)

| Command | What it does |
|---|---|
| `screentime` | **Live view**: full-screen, updates every second, clickable tabs. |
| `screentime today` | Print today's report. |
| `screentime yesterday` | Print yesterday's report. |
| `screentime week` | This week (Monday to Sunday). Also: `last-week`. |
| `screentime month` | This month, as a calendar of weeks. Also: `last-month`. |
| `screentime status` | What's being counted right now, and how Screentime sees your desktop. Handy when something looks wrong. |
| `screentime color` | Show the colours and the list of ready-made ones. See [Colours](#colours). |
| `screentime color blue` | Change the main colour (the accent becomes a darker shade of it). Also: `screentime color "#88c0d0" "#5e81ac"` to pick both, `screentime color reset` for pink. |
| `screentime dashboard` | Open the web dashboard in your browser. |
| `screentime reset today` | Delete today's tracked time (asks first). Also: `reset week`, `reset month`. |
| `screentime --version` | Show the version. |
| `screentime --help` | Show the list of commands. |

<p align="center">
<img src="assets/screenshot-terminal-month.png" width="700" alt="The live view in a terminal, showing the month as a calendar">
</p>

**Live view keys:** click a tab or press **1–6** · **←/→** or **Tab** switch tabs · **↑/↓**, **PgUp/PgDn** or the
mouse wheel scroll · **c** choose colours · **?** shows the key help again · **q** or **Esc** quits.

### Terminal commands (Linux)

Every command you run in bash, zsh or fish is timed. Identical commands are grouped, e.g.
`(3×)  make — 2 m  (1 failed, exit 2)`. Exit codes are only shown when a command failed.
**Start a command with a space** and it won't be logged (handy for anything private).

---

## Colours

Screentime is pink by default, but you can pick any colour. There are two:

- the **main colour**: headings, bars, the selected tab;
- the **accent colour**: totals and the outlines around the dashboard's boxes.

Pick just the main colour and the accent is made automatically as a darker shade of it, or pick both yourself.
The choice is shared: change it on the dashboard and the terminal follows within a second, and the other way round.

| Where | How |
|---|---|
| Dashboard | Click the round two-coloured button at the top right. Choose a ready-made colour or any colour, and untick "a darker shade of the main colour" to choose the accent too. |
| Live view (Linux) | Press **c**. Pick with ↑/↓ and Enter (or click). Press **a** to switch to the accent colour. "custom…" lets you type a hex code like `#88c0d0`. |
| Command (Linux) | `screentime color green`, `screentime color "#88c0d0" "#5e81ac"`, `screentime color reset` |

Ready-made colours: pink, red, orange, yellow, green, teal, cyan, blue, purple, lavender, gray.
They're saved in `theme.json` next to `apps.conf`. In terminals that show only 256 colours, the nearest one is used.

---

## Settings (`apps.conf`)

| System | File |
|---|---|
| Linux | `~/.config/screentime/apps.conf` |
| Windows | `%APPDATA%\screentime\apps.conf` (paste that into the File Explorer address bar) |

Open it in any text editor. Changes apply within a few seconds; no restart needed. It has three sections:

```ini
[hidden]
# Never count these, even when focused or playing sound.
discord
spotify.exe

[always]
# Count these whenever they're open and you're at the computer, even if never focused.
# Optional "= Name" sets the name shown in reports.
clawd-pet = Clawd

[names]
# Rename apps in reports.
org.kde.konsole = Terminal
```

**How do I find an app's name for this file?**
Linux: open the app, then run `screentime status` and look at **open windows**.
Windows: open http://127.0.0.1:7777/api/status and look at `open_windows` (e.g. `spotify.exe`).

---

## Privacy and how it works

- **Everything stays on your computer.** Screentime has no account, no cloud and no telemetry. The dashboard is served
  only to your own machine (127.0.0.1); other devices on your network can't open it.
- It records **which app** and **which website** (just the name, like `youtube.com`, never the full address or page title),
  and **when**. On Linux it also records the terminal commands you run (not their output).
- **Your data:** Linux `~/.local/share/screentime/screentime.db`, Windows `%LOCALAPPDATA%\screentime\screentime.db`.
  It's a normal SQLite database.
- **Gentle on your SSD:** it writes to disk once a minute, a few kilobytes at a time. Terminal commands are collected in
  memory (`$XDG_RUNTIME_DIR`) first.

<details>
<summary><b>How does it see the focused window / idle time / sound?</b></summary>

| | Linux | Windows |
|---|---|---|
| Focused window | KDE: a small KWin script. GNOME: a small GNOME Shell extension. Sway/Hyprland/niri: their IPC. X11: window properties. | `GetForegroundWindow` |
| Idle (5 min) | Wayland `ext-idle-notify` (a tiny C helper), GNOME's idle monitor, or the X11 screensaver extension | `GetLastInputInfo` |
| Screen locked | the desktop's screensaver signal and logind | the lock screen / secure desktop |
| Sound | PipeWire or PulseAudio streams, each briefly "listened to" like a volume meter to tell sound from silence | per-app volume meters (Windows audio sessions) |
| Websites | the browser extension | the browser extension |

On Linux, Steam games are named from Steam's own shortcuts, so you see "Portal 2" rather than "hl2_linux".
</details>

---

## Updating

**Windows:** quit Screentime from the tray, download the new .exe from Releases, run it, and delete the old .exe.
Your data and settings stay. "Start with Windows" automatically switches to the new .exe.

**Linux:**

```bash
cd ~/.local/share/screentime-app     # wherever you cloned it
git pull
./install.sh
```

---

## Uninstalling

**Windows:** right-click the tray icon → turn off **Start with Windows** → **Quit Screentime**, then delete the .exe.
To also delete your data, delete the folders `%LOCALAPPDATA%\screentime` and `%APPDATA%\screentime`.

**Linux:**

```bash
~/.local/share/screentime-app/uninstall.sh
```

This removes **everything**, after asking you to confirm:
- the tracker and its autostart
- the `screentime` command
- the shell hooks and PATH lines in `.bashrc`, `.zshrc` and fish
- the GNOME extension
- **all your tracked screen time and settings** (`~/.local/share/screentime`, `~/.config/screentime`)
- the program folder itself (`~/.local/share/screentime-app`)

| Option | What it does |
|---|---|
| `--keep-data` | Keep your tracked data and settings, for reinstalling later |
| `--yes` | Don't ask for confirmation |

Afterwards, remove the browser extension from your browser's add-ons page. System packages
installed for Screentime (Python, PipeWire tools and so on) are left alone, since other programs use them.

---

## Troubleshooting

<details>
<summary><b>The dashboard says it can't reach Screentime / the page doesn't load</b></summary>

The tracker isn't running.
Linux: `systemctl --user status screentimed` and `journalctl --user -u screentimed -n 30` show what happened;
`systemctl --user restart screentimed` restarts it.
Windows: run the .exe again (check the tray for the pink clock).
</details>

<details>
<summary><b>The focused app isn't counted (Linux)</b></summary>

Run `screentime status` and look at **focused window from**.
- `gnome extension` but nothing counted: log out and back in, then `gnome-extensions enable screentime@fugaiii.github.io`.
- `none`: your desktop isn't one Screentime knows (see [Supported systems](#supported-systems)).
  You can force a method by adding `Environment=SCREENTIME_FOCUS=x11` (or `sway`, `hyprland`, `niri`, `kwin`, `gnome`)
  with `systemctl --user edit screentimed`.
</details>

<details>
<summary><b>Websites with sound stays empty</b></summary>

Check the extension is installed and enabled. `screentime status` (Linux) or http://127.0.0.1:7777/api/status shows
when the extension last reported in. Muted tabs don't count.
</details>

<details>
<summary><b>An app shows up with a strange name, or something that isn't really an app shows up</b></summary>

Rename it in the `[names]` section of [`apps.conf`](#settings-appsconf), or hide it in `[hidden]`.
If it's a system part that should be hidden for everyone, please open an issue.
</details>

<details>
<summary><b>Terminal commands aren't counted</b></summary>

Open a **new** terminal after installing. Commands starting with a space are deliberately not logged.
</details>

<details>
<summary><b>Port 7777 is already used by something else</b></summary>

Screentime always uses port 7777 (the browser extension expects it). Stop the other program, or open an issue.
</details>

---

## For developers

```
src/          the tracker (core.py, store.py), Linux daemon (screentimed.py), Windows app (screentime_windows.py),
              terminal command + live view, dashboard.html, default apps.conf
linux/        KWin script, GNOME Shell extensions, Wayland idle helper (C), shell hooks, systemd unit
extension/    the browser extension (one script, Firefox and Chromium manifests)
windows/      Windows build script, requirements, icon
tests/        unit tests, Linux desktop integration tests, shell hook tests
assets/       icon, screenshots, and scripts that make them from demo data
```

- Run the tests: `make test`.
- Try the dashboard with made-up data: `python3 assets/demo.py`, then open http://127.0.0.1:47777.
- Build the Windows app (on Windows): `pip install -r windows\requirements.txt`, then `windows\build.ps1` → `dist\screentime.exe`.
- Debug logging of web requests: run the tracker with `SCREENTIME_DEBUG=1`.
- Every push runs the checks in `.github/workflows/ci.yml` (Linux desktops, five distros, Windows).
  Pushing a tag like `v2.0.1` builds the Windows app and extensions and publishes a release.

## License

[GPL-3.0](LICENSE). You can use, study, change and share Screentime; if you share a changed version, it has to stay
open source under the same license.
