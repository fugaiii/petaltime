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
<img src="assets/screenshot-dashboard.png" width="880" alt="The web dashboard showing this week's screen time">
</p>
<p align="center"><i>The web dashboard (Linux and Windows)</i></p>

<p align="center">
<img src="assets/screenshot-terminal-week.png" width="880" alt="The live view in a terminal showing this week's screen time">
</p>
<p align="center"><i>The same in the terminal (Linux)</i></p>

---

## Contents

- [What it counts](#what-it-counts)
- [Supported systems](#supported-systems)
- [Which file do I need?](#which-file-do-i-need): every download explained
- [Install on Windows](#install-on-windows)
- [Install on Linux](#install-on-linux): [with a package](#install-with-a-package) (apt, dnf, zypper, apk) or [with git](#install-with-git)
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
Short breaks of up to 30 seconds (switching windows, clicking a panel) count in the total too; longer ones don't.
Apps and websites you used for less than 15 seconds aren't listed (they still count towards the total).
System parts (panels, the lock screen, screenshot tools, the Windows taskbar...) are never listed as apps.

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
**zypper** (openSUSE), **xbps** (Void) or **apk** (Alpine). The installer is tested on Debian, Ubuntu, Fedora, Arch and openSUSE,
and the packages on Debian, Ubuntu, Fedora, openSUSE, Alpine and Arch.
Sound needs **PipeWire** or **PulseAudio** (every mainstream distro has one of them).

---

## Which file do I need?

All downloads are on the [**Releases page**](https://github.com/fugaiii/petaltime/releases/latest), under **Assets**
(click it if the list is closed). They're in the same order there as here. The **…** stands for the version.

| File | What it is |
|---|---|
| **`Petaltime-…-windows-x64.exe`** | **The Windows app**, for almost every Windows 10/11 computer. See [Install on Windows](#install-on-windows). |
| `Petaltime-…-windows-x86.exe` | The same app for old **32-bit** Windows. Only take it if the x64 one won't start. |
| `petaltime-chromium.zip` | [Browser extension](#add-the-browser-extension) for Chrome, Brave, Edge, Vivaldi, Opera. |
| `petaltime-firefox.xpi` | [Browser extension](#add-the-browser-extension) for Firefox, Zen, LibreWolf, Floorp. |
| `petaltime_v…-by-fugaiii.amd64.apk` | Linux package for Alpine. |
| **`petaltime_v…-by-fugaiii.amd64.deb`** | Linux package for Debian, Ubuntu, Linux Mint, Pop!_OS. |
| **`petaltime_v…-by-fugaiii.amd64.rpm`** | Linux package for Fedora and openSUSE. |
| `petaltime_v…-by-fugaiii.arm64.apk` / `.deb` / `.rpm` | The same three for ARM computers like the Raspberry Pi. |

- **On Linux, you don't have to download anything here:** [adding Petaltime's package source](#install-with-a-package)
  is better, because Petaltime then updates with the rest of your system.
- You don't need **Source code (zip / tar.gz)**: GitHub adds those to every release by itself.
- Linux packages up to version 3.3.1 have shorter names, like `petaltime_3.3.1_amd64.deb`.

---

## Install on Windows

1. Go to the [**Releases page**](https://github.com/fugaiii/petaltime/releases/latest), scroll down to **Assets**, and
   download **`Petaltime-…-windows-x64.exe`**.
   - On an old **32-bit** Windows, take **`Petaltime-…-windows-x86.exe`** instead. Not sure? Take x64: almost every
     computer from the last 10+ years is 64-bit. (Settings → System → About shows "32-bit operating system" if not.)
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
- **Websites with sound:** the first time, the dashboard asks **which browser you use** and gets the right
  [browser extension](#add-the-browser-extension) ready. To choose again, right-click the tray icon →
  **Get the browser extension**.

On Windows, Petaltime is web-only: there's no terminal command, and terminal commands aren't timed.

---

## Install on Linux

There are two ways. Both give you exactly the same Petaltime.

- **[With a package](#install-with-a-package)** (easiest): add Petaltime's package source once, and it then updates
  together with the rest of your system. For Debian, Ubuntu, Linux Mint, Pop!_OS, Fedora, openSUSE and Alpine.
- **[With git](#install-with-git)**: works on any distribution, and `petaltime update` updates it.

### Install with a package

You'll need a terminal. Pick your system and copy the lines **one at a time**. They ask for your password.

**Debian, Ubuntu, Linux Mint, Pop!_OS** (apt):

```bash
curl -fsSL https://fugaiii.github.io/petaltime/petaltime.gpg | sudo tee /usr/share/keyrings/petaltime.gpg >/dev/null
echo "deb [signed-by=/usr/share/keyrings/petaltime.gpg] https://fugaiii.github.io/petaltime/deb stable main" | sudo tee /etc/apt/sources.list.d/petaltime.list
sudo apt update && sudo apt install petaltime
```

> No `curl`? Install it first with `sudo apt install curl`.

**Fedora** (dnf):

```bash
sudo curl -fsSL -o /etc/yum.repos.d/petaltime.repo https://fugaiii.github.io/petaltime/petaltime.repo
sudo dnf install petaltime
```

**openSUSE** (zypper):

```bash
sudo zypper addrepo https://fugaiii.github.io/petaltime/petaltime.repo
sudo zypper install petaltime
```

**Alpine** (apk; use `sudo` instead of `doas` if that's what you have):

```bash
doas wget -O /etc/apk/keys/petaltime.rsa.pub https://fugaiii.github.io/petaltime/petaltime.rsa.pub
echo https://fugaiii.github.io/petaltime/alpine | doas tee -a /etc/apk/repositories
doas apk add petaltime
```

**Arch, Manjaro, EndeavourOS:** Petaltime isn't in the AUR yet, so [install it with git](#install-with-git) for now.
(If you know makepkg: `packaging/aur/PKGBUILD` in this repository builds a package.)

When asked whether to trust the key (apt and dnf do this once), say yes: it's Petaltime's own signing key.
The first two lines only add Petaltime as a package source. You don't need to do that again.

**After installing:** the tracker starts by itself (right away, and every time you log in) and sets itself up for
you: your settings file, command timing for bash/zsh/fish, and on GNOME the GNOME Shell extension (log out and back
in once). Open **http://127.0.0.1:7777**, or type `petaltime` in a **new** terminal. On another account on the same
computer, the same happens the first time that person logs in.

The first time, a small terminal window also opens and asks **which browser you use**, to get the right
[browser extension](#add-the-browser-extension) ready (it counts websites with sound). Closed it, or it didn't open?
Type `petaltime browser`.

> **Just want the file?** Every [release](https://github.com/fugaiii/petaltime/releases/latest) also has the
> packages ([which one?](#which-file-do-i-need)). Open it with your software centre, or go to the folder it's in and
> type `sudo apt install ./petaltime_v*.deb` (Fedora: `sudo dnf install ./petaltime_v*.rpm`, Alpine:
> `doas apk add --allow-untrusted ./petaltime_v*.apk`). Installed that way it
> **doesn't update by itself**: Petaltime tells you when there's a new version, and you download the new file.
>
> Petaltime isn't available as a Flatpak or Snap: those keep apps in a sandbox that can't see other apps'
> windows or sound, and that is exactly what Petaltime has to see.

### Install with git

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
2. **Builds** a tiny helper that notices when you're idle (where it's needed).
3. **Adds the `petaltime` command** (to `~/.local/bin`).
4. **Creates your settings file**, `~/.config/petaltime/apps.conf` (an existing one is kept).
5. On GNOME, **installs the GNOME Shell extension** (log out and back in once afterwards).
6. **Sets up command timing** for bash, zsh and fish (whichever you have).
7. **Starts the tracker** and makes it start automatically every time you log in.
8. **Asks which browser you use** and gets only that [browser extension](#add-the-browser-extension) ready
   (it counts websites with sound). It remembers your answer, so updates don't ask again.

Then open **http://127.0.0.1:7777**, or type `petaltime` in a new terminal.

#### Installer options

| Option | What it does |
|---|---|
| `--yes` | Don't ask before installing packages. |
| `--skip-deps` | Don't check or install system packages (you've installed them yourself). |
| `--deps-only` | Only install the system packages, then stop. |
| `--no-shell-hook` | Don't time terminal commands. |
| `--no-autostart` | Don't start the tracker automatically at login. |
| `--browser=NAME` | Which browser extension to get: `firefox`, `chromium`, `both` or `none`. Without it, the installer asks (with `--yes`, it goes by the browsers you have). |

#### Dependencies

The installer installs these for you; this list is for reference.

| Needed for | Debian / Ubuntu | Fedora | Arch | openSUSE |
|---|---|---|---|---|
| Python 3.9 or newer | `python3` | `python3` | `python` | `python3` |
| Talking to the desktop | `python3-dbus` `python3-gi` | `python3-dbus` `python3-gobject` | `python-dbus` `python-gobject` | `python3-dbus-python` `python3-gobject` |
| Seeing which apps play sound | `pipewire-bin` | `pipewire-utils` | `pipewire` | `pipewire-tools` |
| Telling sound from silence | `pulseaudio-utils` | `pulseaudio-utils` | `libpulse` | `pulseaudio-utils` |
| Idle detection on Wayland (not GNOME) | `gcc` `make` `pkg-config` `libwayland-dev` `libwayland-bin` | `gcc` `make` `pkgconf-pkg-config` `wayland-devel` | `gcc` `make` `pkgconf` `wayland` | `gcc` `make` `pkgconf-pkg-config` `wayland-devel` |
| Idle detection on X11 | `libxss1` | `libXScrnSaver` | `libxss` | `libXss1` |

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

- **Linux:** type **`petaltime browser`** and choose your browser (if you did that while installing, it's already done).
  For Firefox-type browsers it puts **`petaltime-firefox.xpi` in your Downloads folder**; for Chrome-type browsers it
  shows the folder to use in step 2.
- **Windows:** choose your browser on the dashboard (it asks the first time; later, right-click the tray icon →
  **Get the browser extension**). It puts `petaltime-firefox.xpi` in your Downloads folder, or makes the folder for
  Chrome-type browsers, and shows the steps.
- **If you can't find it:** open the [Releases page](https://github.com/fugaiii/petaltime/releases/latest),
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

1. **Windows:** the dashboard shows the folder after you choose your browser, with a **Copy** button: paste it in step 4.
   (Downloaded **`petaltime-chromium.zip`** yourself? Right-click it → **Extract All…** → to a folder you'll keep.)
   **Linux:** `petaltime browser` shows the folder, usually `~/.local/share/petaltime-app/dist/chromium`
   (installed with a package: `/usr/lib/petaltime/dist/chromium`).
   (In the file picker, press **Ctrl+H** to show hidden folders like `.local`, or **Ctrl+L** and paste the path.)
2. Type **`chrome://extensions`** in the address bar (Brave: `brave://extensions`, Edge: `edge://extensions`).
3. Turn on **Developer mode** (top right; on Edge it's on the left).
4. Click **Load unpacked** and choose that folder.

To check it's working, play a YouTube video for a minute and look at **Websites with sound** on the dashboard.

---

## Using it

### The dashboard (Linux and Windows)

Open **http://127.0.0.1:7777** in any browser. Tabs: **Today, Yesterday, This week, Last week, This month, Last month**
(the tab bar stays at the top while you scroll; the round button next to it changes the [colours](#colours), and the **Petaltime** button on the left opens this page).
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
| `petaltime browser` | Choose your browser and get the extension for it |
| `petaltime update` | Update to the newest version. See [Updating](#updating). |
| `petaltime --version` | Show the version. |
| `petaltime --help` | Show the list of commands. |

<p align="center">
<img src="assets/screenshot-terminal-month.png" width="880" alt="The live view in a terminal, showing the month as a calendar">
</p>

**Live view keys:** click a tab or press **1–6** · **←/→** or **Tab** switch tabs · **↑/↓**, **PgUp/PgDn** or the
mouse wheel scroll · **s** (or a click on the sort line) sorts the commands by longest, latest or most run · **y** copies a command · **c** choose colours · **u** copies the update command (when there's a new version) · **?** shows the key help again · **q** or **Esc** quits.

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
- **The one exception: checking for updates.** When it starts, and then about twice a day, Petaltime asks GitHub what the newest
  version is (the same as opening the Releases page). Nothing about you or your screen time is sent.
  Turn it off with `petaltime updates off` (Linux) or right-click the tray icon → **Check for updates** (Windows).
- It records **which app** and **which website** (just the name, like `youtube.com`, never the full address or page title),
  and **when**. On Linux it also records the terminal commands you run (not their output).
- **Looking for its own extension:** to tell you when it's missing, Petaltime checks your browsers' profile folders for its
  own browser extension, and nothing else. Nothing from there is saved or sent.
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

On Linux, Steam games are named from Steam's own files (its shortcuts, and the list of installed games in every
Steam library folder), so you see "Portal 2" rather than "hl2_linux" or "steam_app_620". A game Steam no longer
lists shows as "Steam game 620" until it's installed again, and older entries saved as "Steam_app_620" get the
game's real name automatically. Nothing is downloaded for this.
</details>

---

## Updating

**Updating always gets you the newest version.** Even if you skipped a few versions, you go straight to the newest
one: no need to install the ones in between. [What's new in each version](CHANGELOG.md). The update notice always names the newest version and links to it.

**Windows:** Petaltime tells you when there's a new version: a Windows notification, a **Download update** item
in the tray menu, and a banner on the dashboard. To update, download the new .exe (the banner and menu item open the
newest version's page; take x64, or x86 on 32-bit Windows), quit Petaltime from the tray, run the new .exe, and delete the old one.
Your data and settings stay. "Start with Windows" automatically switches to the new .exe.
**Coming from Screentime** (the old name)? Quit Screentime from its tray icon, run the Petaltime .exe, then delete the
old Screentime .exe. Your tracked time, settings and "Start with Windows" move over by themselves.

**Linux, installed with a package:** it updates together with the rest of your system (Software Updater, Discover,
GNOME Software). To update just Petaltime, run the command for your system:

| System | Command |
|---|---|
| Debian, Ubuntu, Mint | `sudo apt update && sudo apt install --only-upgrade petaltime` |
| Fedora | `sudo dnf upgrade --refresh petaltime` |
| openSUSE | `sudo zypper refresh && sudo zypper update petaltime` |
| Alpine | `doas apk upgrade -U petaltime` |

You don't have to remember it: the update notification has a **Copy command** button (so does the banner on the
dashboard, and in the live view you press **u**). It copies the right command for your computer. Then open a
terminal, paste it with **Ctrl+Shift+V**, press **Enter** and type your password. `petaltime update` also shows the
command and copies it for you.
The tracker notices the new version within a couple of minutes, restarts into it, and shows "Petaltime updated".
Petaltime also tells you when a new version is out, in case your system hasn't fetched it yet.
If you installed a downloaded file instead of adding the package source, download and install the new file.

**Linux, installed with git:** Petaltime tells you when there's a new version: a desktop notification with
**Update now** and **Copy command** buttons, a banner on the dashboard (with a **Copy command** button), and a line at
the bottom of the live view (press **u** there to copy the command). Click **Update now**, or run:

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

**Linux, installed with a package:** first remove your own part (tracked time, settings, shell hooks, GNOME
extension), then the package:

```bash
/usr/lib/petaltime/uninstall.sh
sudo apt remove petaltime     # Fedora: sudo dnf remove petaltime · openSUSE: sudo zypper remove petaltime
                              # Alpine: doas apk del petaltime · Arch: sudo pacman -Rs petaltime
```

Removing only the package keeps your tracked time and settings, in case you install it again. To also remove the
package source: `sudo rm /etc/apt/sources.list.d/petaltime.list /usr/share/keyrings/petaltime.gpg` (apt),
`sudo rm /etc/yum.repos.d/petaltime.repo` (dnf), `sudo zypper removerepo petaltime` (openSUSE), or delete the
Petaltime line from `/etc/apk/repositories` (Alpine).

**Linux, installed with git:**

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

If Petaltime can't find the extension in any browser, the card says so and helps you add it. If it doesn't say so, check
that the extension is switched on in your browser. `petaltime status` (Linux) or http://127.0.0.1:7777/api/status shows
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
| `petaltime browser` | Choose your browser and get the extension for it. Or say it right away: `petaltime browser firefox` · `chromium` · `both` · `none` |
| `petaltime update` | Update to the newest version (keeps your data and settings). Installed with a package, it shows the command for your package manager instead, and copies it to the clipboard |
| `petaltime setup` | Set Petaltime up for you again: settings file, command timing, GNOME extension, autostart. Takes the same options as `install.sh`. With a package this happens by itself; this is for redoing it |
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
| **s**, or click the sort line under "Top commands" | Sort the commands: longest, latest or most run. "Latest" shows each day as its own block (side by side when the window is wide enough) and counts each day separately. Remembered, and used by `petaltime today` and the other reports too |
| **y**, or click **copy (y)** under "Top commands" | Copy a command: **↑/↓** choose one, **←/→** switch between columns, **Enter** or a click copies it, **Esc** cancels. The numbers pause meanwhile. (Outside KDE this needs `wl-clipboard`, `xclip` or `xsel`) |
| **c** | Open the colour picker |
| **e**, or click the button under "Websites with sound" | Get the browser extension: **←/→** and **Enter** (or a click) choose your browser, then it shows the steps. **y** copies the path, **←** goes back, **Esc** closes |
| **u** | Copy the update command, when there's a new version (then quit, paste it and press Enter) |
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
| Sort the commands (Linux) | the **Longest / Latest / Most run** switch next to "Top commands": total time, when it last ran, or how many times it ran. **Latest** shows each day as its own block (side by side when the window is wide enough) and counts each day separately. Your browser remembers it |
| Copy a command (Linux) | **Copy a command** next to "Top commands", then click one. Or choose with the **arrow keys** and press **Enter**. **Esc**, or a click anywhere else, cancels |
| Browser extension | when no browser has it, "Websites with sound" says so: click **Get the extension**, choose your browser and follow the steps. On Windows this menu also opens by itself the first time, and from the tray icon → **Get the browser extension** |
| Less movement | the fades and smooth scrolling are off when your system is set to reduce animations |
| Delete tracked time | **Reset** button at the bottom: today, this week or this month |
| Update | when there's a new version, a banner at the top: **What's new** opens the newest version's page, and on Linux **Copy command** copies the update command |

### `install.sh` (Linux)

| Option | What it does |
|---|---|
| *(none)* | Install everything, asking before installing system packages |
| `--yes` (`-y`) | Don't ask before installing packages |
| `--skip-deps` | Don't check or install system packages |
| `--deps-only` | Only install system packages, then stop |
| `--no-shell-hook` | Don't time terminal commands |
| `--no-autostart` | Don't start the tracker automatically at login |
| `--browser=NAME` | Which browser extension to get: `firefox`, `chromium`, `both` or `none` (otherwise it asks) |
| `--help` (`-h`) | Show these options |

Running `./install.sh` again is safe: it updates everything and keeps your data, `apps.conf` and colours.
Installed with a package, `install.sh` (that's what `petaltime setup` runs) only does the steps for you, the person:
settings, command timing, GNOME extension and autostart. The package already took care of the rest.

### `uninstall.sh` (Linux)

| Option | What it does |
|---|---|
| *(none)* | Remove everything (asks first). See [Uninstalling](#uninstalling) |
| `--keep-data` | Keep your tracked time and settings |
| `--yes` (`-y`) | Don't ask |
| `--help` (`-h`) | Show these options |

Installed with a package, it's `/usr/lib/petaltime/uninstall.sh`. It removes your part only; then remove the package
itself (see [Uninstalling](#uninstalling)).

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
| Other settings (update check, command order in the terminal) | `~/.config/petaltime/settings.json` | `%APPDATA%\petaltime\settings.json` |
| The program | `~/.local/share/petaltime-app` (where you cloned it), or `/usr/lib/petaltime` if installed with a package | wherever you put the .exe |
| Setup log (package installs) | `~/.local/share/petaltime/setup.log` | |

### Environment variables (advanced)

| Variable | What it does |
|---|---|
| `PETALTIME_FOCUS` | Force how the focused window is found: `kwin`, `gnome`, `sway`, `hyprland`, `niri`, `x11`, or `none`. See [Troubleshooting](#troubleshooting) |
| `PETALTIME_DEBUG=1` | Log every web request the tracker gets |
| `COLORTERM=truecolor` | Use exact colours in the terminal (most terminals set this already; otherwise the nearest of 256 colours is used) |

---

## For developers

```
src/          the tracker (core.py, store.py, webext.py), Linux daemon (petaltimed.py), Windows app (petaltime_windows.py),
              terminal command + live view, dashboard.html, default apps.conf
linux/        KWin script, GNOME Shell extensions, Wayland idle helper (C), shell hooks, systemd unit
packaging/    .deb/.rpm/.apk (nfpm), the AUR PKGBUILD, the package repositories' build script and start page
extension/    the browser extension (one script, Firefox and Chromium manifests)
windows/      Windows build script, requirements, icon
tests/        unit tests, Linux desktop integration tests, shell hook tests
assets/       icon, screenshots, and scripts that make them from demo data
```

- Run the tests: `make test`.
- The icon is drawn in `assets/icon.svg` (and `assets/icon-small.svg`, a simpler one for browser tabs and the tray).
  After changing it, run `python3 assets/make_icons.py` (needs Playwright) to make all the icon files.
- The screenshots are made from demo data. After changing how the dashboard or the terminal view looks, run
  `python3 assets/make_screenshots.py` (needs Playwright and the JetBrains Mono font) to make them all again.
- Try the dashboard with made-up data: `python3 assets/demo.py`, then open http://127.0.0.1:47777.
- Build the Windows app (on Windows): `pip install -r windows\requirements.txt`, then `windows\build.ps1` → `dist\petaltime.exe`.
- Debug logging of web requests: run the tracker with `PETALTIME_DEBUG=1`.
- Build a package: `packaging/build.sh deb` (or `rpm`, `apk`) → `dist/packages/`. Needs [nfpm](https://nfpm.goreleaser.com).
  `make install DESTDIR=… PACKAGED=deb` makes the same file tree the packages contain.
- Every push runs the checks in `.github/workflows/ci.yml` (Linux desktops, five distros, the packages on six, Windows).
  Before a release, describe what's new in `CHANGELOG.md` (it goes to the top of the release page).
  Pushing a tag like `v2.0.1` builds the Windows app, the extensions and the Linux packages, publishes a release,
  updates the package sources at https://fugaiii.github.io/petaltime/ (GitHub Pages), and the AUR package once
  an `AUR_SSH_KEY` secret is set (the AUR isn't taking new accounts right now).

## License

[GPL-3.0](LICENSE). You can use, study, change and share Petaltime; if you share a changed version, it has to stay
open source under the same license.
