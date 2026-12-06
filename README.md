<p align="center"><img src="assets/icon.png" width="96" alt=""></p>

<h1 align="center">Petaltime</h1>

<p align="center">
A private, local screen-time tracker for <b>Linux</b> and <b>Windows</b>.<br>
It counts the apps you actually use, the websites you listen to, and how long your terminal commands take.<br>
Nothing about you ever leaves your computer.
</p>

> **Petaltime used to be called Screentime.** Updating from Screentime moves your tracked time and settings over
> automatically, and the old `screentime` command keeps working. See [Updating](#updating).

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
- [All options](#all-options): every command, option, key and setting in one place
- [For developers](#for-developers)

---

## What it counts

| What | When it counts |
|---|---|
| **The app you're using** | While its window is focused, until you've been away from the keyboard and mouse for **5 minutes**. Locking the screen stops it immediately. |
| **Anything playing sound** | Music, videos, games, calls: even in the background and even when you're not touching the computer. Petaltime checks for *real* sound, so apps that keep a silent audio channel open don't count. |
| **...unless you've left** | If you lock the screen or don't touch the keyboard and mouse for **15 minutes**, sound from games and other apps stops counting, and the time since you last touched anything is taken off. So a game left in its lobby while you make food doesn't count. Music, videos and calls (Spotify, VLC, Discord, Zoom, browsers...) keep counting; you can [add more](#settings-appsconf). |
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
| **Linux: KDE Plasma 5 and 6** (Wayland or X11) | Everything: web dashboard, `petaltime` terminal command, live view, command timing. |
| **Linux: GNOME 40+** (Wayland or X11) | Everything (installs a tiny GNOME Shell extension; log out and back in once). |
| **Linux: Sway, Hyprland, niri** | Everything. |
| **Linux: Xfce, Cinnamon, MATE, LXQt, Budgie, i3, Openbox...** (X11) | Everything. |
| Other Wayland compositors | Sound, websites and commands are counted; the focused app isn't (there's no standard way to see it). |

How well tested: KDE Plasma 6 (Wayland) is used every day. Windows, X11 (Openbox) and Sway are tested automatically
on every change, and the installer is tested on Debian, Ubuntu, Fedora, Arch and openSUSE. GNOME, Plasma 5, Hyprland
and niri support is written to their documentation but hasn't been tried on a real machine yet. If something doesn't
work there, please [open an issue](https://github.com/fugaiii/petaltime/issues) with the output of `petaltime status`.

Linux distributions: anything with **apt** (Debian, Ubuntu, Mint, Pop!_OS), **dnf** (Fedora), **pacman** (Arch, Manjaro, EndeavourOS),
**zypper** (openSUSE), **xbps** (Void) or **apk** (Alpine). The installer is tested on Debian, Ubuntu, Fedora, Arch and openSUSE.
Sound needs **PipeWire** or **PulseAudio** (every mainstream distro has one of them).

---

## Install on Windows

1. Go to the [**Releases page**](https://github.com/fugaiii/petaltime/releases/latest), scroll down to **Assets**, and
   download **`Petaltime-…-windows.exe`**.
   - ⚠️ **Not** "Source code (zip)" and not the green **Code** button: those are the raw program code. Run like that,
     it needs Python installed and shows a black terminal window. The `.exe` is the real app and runs quietly in the tray.
2. Double-click it.
   - Windows may show **"Windows protected your PC"**, because the app isn't signed with a paid certificate.
     Click **More info → Run anyway**. (The .exe is built automatically from the code in this repository.)
3. Your browser opens the dashboard at **http://127.0.0.1:7777**, and a pink clock icon appears in the
   **tray** (bottom right, next to the clock; it may be hidden under the **^** arrow).

That's it. You can put the .exe anywhere (e.g. in `Documents`); it doesn't need installing.

- **Open the dashboard:** click the tray icon, or run the .exe again, or visit http://127.0.0.1:7777 (bookmark it!).
- **Start with Windows:** on by default. Right-click the tray icon to turn **Start with Windows** off or on.
- **Quit:** right-click the tray icon → **Quit Petaltime**.
- To count **websites with sound**, also [add the browser extension](#add-the-browser-extension).

On Windows, Petaltime is web-only: there's no terminal command, and terminal commands aren't timed.

---

## Install on Linux

You'll need a terminal. Copy and paste these lines one at a time:

```bash
git clone https://github.com/fugaiii/petaltime.git ~/.local/share/petaltime-app
cd ~/.local/share/petaltime-app
./install.sh
```

> Don't have `git`? Install it first: `sudo apt install git` (Debian/Ubuntu/Mint), `sudo dnf install git` (Fedora),
> `sudo pacman -S git` (Arch), `sudo zypper install git` (openSUSE).
> You can clone to any folder you like; just don't delete or move it afterwards (Petaltime runs from there).

The installer explains each step and asks before it installs anything with `sudo`. It:

1. **Checks for what it needs and offers to install anything missing** (see the list below).
2. **Builds** a tiny helper that notices when you're idle, and packs the browser extensions.
3. **Adds the `petaltime` command** (to `~/.local/bin`).
4. **Creates your settings file**, `~/.config/petaltime/apps.conf` (an existing one is kept).
5. On GNOME, **installs the GNOME Shell extension** (log out and back in once afterwards).
6. **Sets up command timing** for bash, zsh and fish (whichever you have).
7. **Starts the tracker** and makes it start automatically every time you log in.

Then open **http://127.0.0.1:7777**, or type `petaltime` in a new terminal.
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
`exec python3 ~/.local/share/petaltime-app/src/petaltimed.py` to your config (the installer tells you the exact line).

---

## Add the browser extension

The extension tells Petaltime which **websites** are playing sound, so you see "youtube.com: 2 h" instead of "Firefox: 2 h".
It only talks to Petaltime on your own computer (127.0.0.1) and never sends anything anywhere else.
Without it, browser sound is still counted, just under the browser's name.

### Step 1: get the file

There are two extension files. Which one you need depends on your browser:

| Your browser | File you need |
|---|---|
| Firefox, Zen, LibreWolf, Floorp, Waterfox | **`petaltime-firefox.xpi`** |
| Chrome, Brave, Edge, Vivaldi, Opera, Chromium | **`petaltime-chromium.zip`** |

**Where to find it:**

- **Linux, Firefox-type browsers:** the installer already put **`petaltime-firefox.xpi` in your Downloads folder**.
  (Its last lines also print the exact path.)
- **Windows, or if you can't find it:** open the [Releases page](https://github.com/fugaiii/petaltime/releases/latest),
  scroll down to **Assets**, and click the file to download it. It goes to your Downloads folder.

> The extension isn't a folder or command you need to find inside Petaltime. It's a single file, and the steps
> below tell your browser where it is.

### Step 2: add it to your browser

#### Zen, LibreWolf, Floorp, Firefox Developer Edition / Nightly / ESR

These browsers let you install extensions that aren't from Mozilla's add-on store:

1. Type **`about:config`** in the address bar and press Enter. Accept the warning. Search for
   **`xpinstall.signatures.required`** and double-click it so it says **`false`**.
2. Type **`about:addons`** in the address bar, click the **⚙ gear** → **Install Add-on From File…**.
3. Go to your **Downloads** folder, pick **`petaltime-firefox.xpi`**, and click **Add**.
4. Done. You can delete the `.xpi` file from Downloads now.

#### Regular Firefox

Regular Firefox only allows extensions signed by Mozilla, and this one isn't published there yet. You can load it until
Firefox restarts: type **`about:debugging#/runtime/this-firefox`** in the address bar → **Load Temporary Add-on…** →
pick `petaltime-firefox.xpi` from Downloads.

#### Chrome, Brave, Edge, Vivaldi, Opera

Chrome-type browsers need a **folder**, not a single file, and that folder must stay where it is afterwards:

1. **Windows:** right-click **`petaltime-chromium.zip`** in Downloads → **Extract All…** → extract it to a folder you'll
   keep, e.g. `Documents\petaltime-extension`.
   **Linux:** the folder is already made for you: `~/.local/share/petaltime-app/dist/chromium`.
   (In the file picker, press **Ctrl+H** to show hidden folders like `.local`, or **Ctrl+L** and paste the path.)
2. Type **`chrome://extensions`** in the address bar (Brave: `brave://extensions`, Edge: `edge://extensions`).
3. Turn on **Developer mode** (top right; on Edge it's on the left).
4. Click **Load unpacked** and choose that folder.

To check it's working, play a YouTube video for a minute and look at **Websites with sound** on the dashboard.

---

## Using it

### The dashboard (Linux and Windows)

Open **http://127.0.0.1:7777** in any browser. Tabs: **Today, Yesterday, This week, Last week, This month, Last month**
(the tab bar stays at the top while you scroll; the round button next to it changes the [colours](#colours)).
It shows your total, a chart by hour or day, apps, websites with sound, and (on Linux) your top terminal commands.
The **Reset** button at the bottom deletes the tracked time for today, this week or this month.

### The `petaltime` command (Linux)

| Command | What it does |
|---|---|
| `petaltime` | **Live view**: full-screen, updates every second, clickable tabs. Every command also works with the short name **`petal`**, e.g. `petal today`. |
| `petaltime today` | Print today's report. |
| `petaltime yesterday` | Print yesterday's report. |
| `petaltime week` | This week (Monday to Sunday). Also: `last-week`. |
| `petaltime month` | This month, as a calendar of weeks. Also: `last-month`. |
| `petaltime status` | What's being counted right now, and how Petaltime sees your desktop. Handy when something looks wrong. |
| `petaltime color` | Show the colours and the list of ready-made ones. See [Colours](#colours). |
| `petaltime color blue` | Change the main colour (the accent becomes a darker shade of it). Also: `petaltime color "#88c0d0" "#5e81ac"` to pick both, `petaltime color reset` for pink. |
| `petaltime dashboard` | Open the web dashboard in your browser. |
| `petaltime reset today` | Delete today's tracked time (asks first). Also: `reset week`, `reset month`. |
| `petaltime update` | Update to the newest version. See [Updating](#updating). |
| `petaltime --version` | Show the version. |
| `petaltime --help` | Show the list of commands. |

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

Petaltime is pink by default, but you can pick any colour. There are two:

- the **main colour**: headings, bars, the selected tab;
- the **accent colour**: totals and the outlines around the dashboard's boxes.

Pick just the main colour and the accent is made automatically as a darker shade of it, or pick both yourself.
The choice is shared: change it on the dashboard and the terminal follows within a second, and the other way round.

| Where | How |
|---|---|
| Dashboard | Click the round two-coloured button at the top right. Choose a ready-made colour or any colour, and untick "a darker shade of the main colour" to choose the accent too. |
| Live view (Linux) | Press **c**. Pick with ↑/↓ and Enter (or click). Press **a** to switch to the accent colour. "custom…" lets you type a hex code like `#88c0d0`. |
| Command (Linux) | `petaltime color green`, `petaltime color "#88c0d0" "#5e81ac"`, `petaltime color reset` |

Ready-made colours: pink, red, orange, yellow, green, teal, cyan, blue, purple, lavender, gray.
They're saved in `theme.json` next to `apps.conf`. In terminals that show only 256 colours, the nearest one is used.

---

## Settings (`apps.conf`)

| System | File |
|---|---|
| Linux | `~/.config/petaltime/apps.conf` |
| Windows | `%APPDATA%\petaltime\apps.conf` (paste that into the File Explorer address bar) |

Open it in any text editor. Changes apply within a few seconds; no restart needed. It has four sections:

```ini
[hidden]
# Never count these, even when focused or playing sound.
discord
spotify.exe

[always]
# Count these whenever they're open and you're at the computer, even if never focused.
# Optional "= Name" sets the name shown in reports.
clawd-pet = Clawd

[listen]
# Sound from these keeps counting while you're away (music, videos, calls).
# Players, call apps and browsers are already included; "-name" removes one.
my-radio-app
-discord

[names]
# Rename apps in reports.
org.kde.konsole = Terminal
```

**How do I find an app's name for this file?**
Linux: open the app, then run `petaltime status` and look at **open windows**.
Windows: open http://127.0.0.1:7777/api/status and look at `open_windows` (e.g. `spotify.exe`).

---

## Privacy and how it works

- **Everything stays on your computer.** Petaltime has no account, no cloud and no telemetry. The dashboard is served
  only to your own machine (127.0.0.1); other devices on your network can't open it.
- **The one exception: checking for updates.** About twice a day Petaltime asks GitHub what the newest version
  is (the same as opening the Releases page). Nothing about you or your screen time is sent.
  Turn it off with `petaltime updates off` (Linux) or right-click the tray icon → **Check for updates** (Windows).
- It records **which app** and **which website** (just the name, like `youtube.com`, never the full address or page title),
  and **when**. On Linux it also records the terminal commands you run (not their output).
- **Your data:** Linux `~/.local/share/petaltime/petaltime.db`, Windows `%LOCALAPPDATA%\petaltime\petaltime.db`.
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

**Windows:** Petaltime tells you when there's a new version: a Windows notification, a **Download update** item
in the tray menu, and a banner on the dashboard. To update, download the new .exe (the banner and menu item open the
right page), quit Petaltime from the tray, run the new .exe, and delete the old one.
Your data and settings stay. "Start with Windows" automatically switches to the new .exe.
**Coming from Screentime** (the old name)? Quit Screentime from its tray icon, run the Petaltime .exe, then delete the
old Screentime .exe. Your tracked time, settings and "Start with Windows" move over by themselves.

**Linux:** Petaltime tells you when there's a new version: a desktop notification with an **Update now** button,
a banner on the dashboard, and a line at the bottom of the live view. Click **Update now**, or run:

```bash
petaltime update
```

That downloads the new version and reinstalls it (it's `git pull` + `./install.sh` for you), then shows
"Petaltime updated". If you'd rather do it by hand:

```bash
cd ~/.local/share/petaltime-app     # wherever you cloned it
git pull
./install.sh
```

> Versions before 2.3 don't have the update command yet: update those once by hand, as above.
> Coming from **Screentime** (the old name)? `screentime update` or the steps above work. The installer stops the old
> tracker, moves your data from `~/.local/share/screentime` to `~/.local/share/petaltime` (and settings likewise), and
> keeps `screentime` working as another name for `petaltime`. Your folder can stay where it is.
> The browser extension keeps working: no need to add it again.

**Updating never touches your tracked time or settings.** `git pull` only changes the program files in
`petaltime-app`. Your data lives in a separate folder (`~/.local/share/petaltime`), and your settings
are in `~/.config/petaltime`. The installer keeps your existing `apps.conf` and colours.

---

## Uninstalling

**Windows:** right-click the tray icon → turn off **Start with Windows** → **Quit Petaltime**, then delete the .exe.
To also delete your data, delete the folders `%LOCALAPPDATA%\petaltime` and `%APPDATA%\petaltime`.

**Linux:**

```bash
~/.local/share/petaltime-app/uninstall.sh
```

This removes **everything**, after asking you to confirm:
- the tracker and its autostart
- the `petaltime` command
- the shell hooks and PATH lines in `.bashrc`, `.zshrc` and fish
- the GNOME extension
- **all your tracked screen time and settings** (`~/.local/share/petaltime`, `~/.config/petaltime`)
- the program folder itself (`~/.local/share/petaltime-app`)

| Option | What it does |
|---|---|
| `--keep-data` | Keep your tracked data and settings, for reinstalling later |
| `--yes` | Don't ask for confirmation |

Afterwards, remove the browser extension from your browser's add-ons page. System packages
installed for Petaltime (Python, PipeWire tools and so on) are left alone, since other programs use them.

---

## Troubleshooting

<details>
<summary><b>The dashboard says it can't reach Petaltime / the page doesn't load</b></summary>

The tracker isn't running.
Linux: `systemctl --user status petaltimed` and `journalctl --user -u petaltimed -n 30` show what happened;
`systemctl --user restart petaltimed` restarts it.
Windows: run the .exe again (check the tray for the pink clock).
</details>

<details>
<summary><b>The focused app isn't counted (Linux)</b></summary>

Run `petaltime status` and look at **focused window from**.
- `gnome extension` but nothing counted: log out and back in, then `gnome-extensions enable screentime@fugaiii.github.io`.
- `none`: your desktop isn't one Petaltime knows (see [Supported systems](#supported-systems)).
  You can force a method by adding `Environment=PETALTIME_FOCUS=x11` (or `sway`, `hyprland`, `niri`, `kwin`, `gnome`)
  with `systemctl --user edit petaltimed`.
</details>

<details>
<summary><b>Websites with sound stays empty</b></summary>

Check the extension is installed and enabled. `petaltime status` (Linux) or http://127.0.0.1:7777/api/status shows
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

Petaltime always uses port 7777 (the browser extension expects it). Stop the other program, or open an issue.
</details>

---

## All options

Everything you can type, press or set, in one place.

### `petaltime` command (Linux)

| Command | What it does |
|---|---|
| `petaltime` (or `petaltime live`) | Live full-screen view |
| `petaltime today` · `yesterday` · `week` · `last-week` · `month` · `last-month` | Print a report (`lastweek`, `last_week` and so on also work) |
| `petaltime status` | What's counted right now, and which methods Petaltime uses on your desktop |
| `petaltime color` | Show the current colours and the ready-made ones (`colour` and `theme` work too) |
| `petaltime color MAIN` | Set the main colour; the accent becomes a darker shade of it |
| `petaltime color MAIN ACCENT` | Set both colours |
| `petaltime color reset` | Back to pink (`default` works too) |
| `petaltime dashboard` | Open the web dashboard |
| `petaltime reset today` · `week` · `month` | Delete tracked time and commands for that period (asks first) |
| `petaltime update` | Update to the newest version (keeps your data and settings) |
| `petaltime updates` | Show whether the twice-a-day check for new versions is on |
| `petaltime updates on` · `off` | Turn the check for new versions on or off |
| `petaltime --version` | Show the version |
| `petaltime --help` | Show the command list |

Colours can be a name (`pink` `red` `orange` `yellow` `green` `teal` `cyan` `blue` `purple` `lavender` `gray`)
or a hex code: `#87afff`, `87afff` or the short `#8af`.

### Live view keys

| Key | What it does |
|---|---|
| **1**–**6**, or click a tab | Today, Yesterday, This week, Last week, This month, Last month |
| **→** **Tab** **l** / **←** **Shift+Tab** **h** | Next / previous tab |
| **↓** **j** / **↑** **k**, mouse wheel | Scroll |
| **PgDn** / **PgUp** | Scroll a page |
| **c** | Open the colour picker |
| **?** | Show the key help |
| **q** or **Esc** | Quit |

**In the colour picker:** **↑/↓** (or **j/k**) to move · **Enter**, **Space** or a click to choose · **a** to switch between the main
and accent colour · "automatic" (accent only) makes it a darker shade of the main colour · "custom…" lets you type a hex
code · **Esc**, **c** or **q** to close.

### Dashboard

| What | How |
|---|---|
| Address | http://127.0.0.1:7777 |
| Open straight on a tab | add `#r=` and the tab: `#r=today`, `yesterday`, `week`, `last-week`, `month`, `last-month` (e.g. http://127.0.0.1:7777/#r=week) |
| Colours | the round button at the top right |
| Delete tracked time | **Reset** button at the bottom: today, this week or this month |

### `install.sh` (Linux)

| Option | What it does |
|---|---|
| *(none)* | Install everything, asking before installing system packages |
| `--yes` (`-y`) | Don't ask before installing packages |
| `--skip-deps` | Don't check or install system packages |
| `--deps-only` | Only install system packages, then stop |
| `--no-shell-hook` | Don't time terminal commands |
| `--no-autostart` | Don't start the tracker automatically at login |
| `--help` (`-h`) | Show these options |

Running `./install.sh` again is safe: it updates everything and keeps your data, `apps.conf` and colours.

### `uninstall.sh` (Linux)

| Option | What it does |
|---|---|
| *(none)* | Remove everything (asks first). See [Uninstalling](#uninstalling) |
| `--keep-data` | Keep your tracked time and settings |
| `--yes` (`-y`) | Don't ask |
| `--help` (`-h`) | Show these options |

### Windows app

| Where | Options |
|---|---|
| Tray icon (click) | Opens the dashboard |
| Tray icon (right-click) | **Open dashboard** · **Download update** (only when there is one) · **Start with Windows** (on/off) · **Check for updates** (on/off) · **Quit Petaltime** |
| Command line | `Petaltime.exe --background` starts without opening the dashboard (that's what "Start with Windows" uses) · `--version` shows the version |

### `apps.conf`

| Section | Line format | Meaning |
|---|---|---|
| `[hidden]` | `appname` | Never count this app |
| `[always]` | `appname` or `appname = Name` | Count it whenever it's open and you're at the computer |
| `[listen]` | `appname` or `-appname` | Its sound keeps counting while you're away (music, videos, calls); `-` removes a built-in one |
| `[names]` | `appname = Name` | Show it under a different name |

Lines starting with `#` are comments. Changes apply within a few seconds, without restarting. See [Settings](#settings-appsconf).

### Files

| What | Linux | Windows |
|---|---|---|
| Tracked time (database) | `~/.local/share/petaltime/petaltime.db` | `%LOCALAPPDATA%\petaltime\petaltime.db` |
| App rules | `~/.config/petaltime/apps.conf` | `%APPDATA%\petaltime\apps.conf` |
| Colours | `~/.config/petaltime/theme.json` | `%APPDATA%\petaltime\theme.json` |
| Other settings (update check) | `~/.config/petaltime/settings.json` | `%APPDATA%\petaltime\settings.json` |
| The program | `~/.local/share/petaltime-app` (where you cloned it) | wherever you put the .exe |

### Environment variables (advanced)

| Variable | What it does |
|---|---|
| `PETALTIME_FOCUS` | Force how the focused window is found: `kwin`, `gnome`, `sway`, `hyprland`, `niri`, `x11`, or `none`. See [Troubleshooting](#troubleshooting) |
| `PETALTIME_DEBUG=1` | Log every web request the tracker gets |
| `COLORTERM=truecolor` | Use exact colours in the terminal (most terminals set this already; otherwise the nearest of 256 colours is used) |

---

## For developers

```
src/          the tracker (core.py, store.py), Linux daemon (petaltimed.py), Windows app (petaltime_windows.py),
              terminal command + live view, dashboard.html, default apps.conf
linux/        KWin script, GNOME Shell extensions, Wayland idle helper (C), shell hooks, systemd unit
extension/    the browser extension (one script, Firefox and Chromium manifests)
windows/      Windows build script, requirements, icon
tests/        unit tests, Linux desktop integration tests, shell hook tests
assets/       icon, screenshots, and scripts that make them from demo data
```

- Run the tests: `make test`.
- Try the dashboard with made-up data: `python3 assets/demo.py`, then open http://127.0.0.1:47777.
- Build the Windows app (on Windows): `pip install -r windows\requirements.txt`, then `windows\build.ps1` → `dist\petaltime.exe`.
- Debug logging of web requests: run the tracker with `PETALTIME_DEBUG=1`.
- Every push runs the checks in `.github/workflows/ci.yml` (Linux desktops, five distros, Windows).
  Pushing a tag like `v2.0.1` builds the Windows app and extensions and publishes a release.

## License

[GPL-3.0](LICENSE). You can use, study, change and share Petaltime; if you share a changed version, it has to stay
open source under the same license.
