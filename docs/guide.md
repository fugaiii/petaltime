# The Petaltime guide

Everything that didn't fit in the [README](../README.md). Looking for one command, key or setting? See [All options](options.md).

- [What it counts](#what-it-counts)
- [Supported systems](#supported-systems)
- [Installing: the details](#installing-the-details)
- [Browser extension help](#browser-extension-help)
- [Using it](#using-it)
- [Colours](#colours)
- [Settings (`apps.conf`)](#settings-appsconf)
- [Privacy and how it works](#privacy-and-how-it-works)
- [Updating](#updating) · [Uninstalling](#uninstalling)
- [Troubleshooting](#troubleshooting)

## What it counts

| What | When it counts |
|---|---|
| **The app you're using** | While its window is focused, until you've been away from the keyboard and mouse for **5 minutes**. Locking the screen stops it immediately. |
| **Anything playing sound** | Music, videos, games, calls: even in the background and even when you're not touching the computer. Petaltime checks for *real* sound, so apps that keep a silent audio channel open don't count. |
| **...unless you've left** | If you lock the screen or don't touch the keyboard and mouse for **15 minutes**, sound from games and other apps stops counting, and the time since you last touched anything is taken off. So a game left in its lobby while you make food doesn't count. Music, videos and calls (Spotify, VLC, Discord, Zoom, browsers...) keep counting; you can [add more](#settings-appsconf). |
| **Websites with sound** | With the [browser extension](../README.md#add-the-browser-extension), sound from your browser is listed **by website** (youtube.com, music.apple.com, ...) instead of just "Firefox". |
| **Zoom meetings** | The whole meeting, even if you just listen and never touch the keyboard. |
| **Google Meet calls** | With the [browser extension](../README.md#add-the-browser-extension): from the first sound of the call until you leave it, quiet moments included (everyone listening, or working together in silence). The waiting room before a call doesn't count, even though it has the same address. Leaving is noticed when the call stops using your microphone and camera, or the tab goes to another page or closes. |
| **"Always" apps** | Apps you choose (a desktop pet, a timer...) count whenever they're open and you're at the computer. See [Settings](#settings-appsconf). |
| **Terminal commands** *(Linux)* | How long each command in bash, zsh or fish takes, grouped by command, with exit codes when they fail. |

Things happening at the same time (e.g. music while you code) are **counted once** in your total.
Short breaks of up to 30 seconds (switching windows, clicking a panel) count in the total too; longer ones don't.
Apps and websites you used for less than 15 seconds aren't listed (they still count towards the total).
**Parts of the system are never listed as apps**: the desktop, panels and docks, app launchers, lock screens, password
prompts, pop-up wizards (like KDE's "Add Bluetooth Device"), the Windows taskbar and Start menu, and the sound system
itself (PipeWire). Time with one of them in front still counts in your total, since you were at the computer. Their
sound, and notification sounds, never count. Apps you really use stay listed, including the system's own: file managers
(Dolphin, Files, File Explorer), terminals, image viewers, System Settings, System Monitor and Task Manager.
The full list, for every system and desktop, is [`src/system-apps.conf`](../src/system-apps.conf).

### How long it's kept

Your time is kept for **2 months** (this month and last month), and anything older is deleted automatically. You can
keep it for **6 months**, **1 year** or **forever** instead: in **Settings** on the dashboard, or on Linux with
`petaltime history 1 year` or **m** in the live view. A year takes up roughly 15 MB. Choosing a shorter time asks first if that would
delete something. Terminal commands are always deleted after 2 months, because they can hold private things.

Older months show up in [recaps](#recaps), and in [a copy of your history](#saving-a-copy-of-your-history).

## Supported systems

| System | What you get |
|---|---|
| **Windows 10 / 11** | Tray app + web dashboard. |
| **Linux: KDE Plasma 5 and 6** (Wayland or X11) | Everything: web dashboard, `petaltime` terminal command, live view, command timing. |
| **Linux: GNOME 40+** (Wayland or X11) | Everything (installs a tiny GNOME Shell extension; log out and back in once). |
| **Linux: Sway, Hyprland, niri** | Everything. |
| **Linux: Xfce, Cinnamon, MATE, LXQt, Budgie, i3, Openbox...** (X11) | Everything. |
| Other Wayland compositors | Sound, websites and commands are counted; the focused app isn't (there's no standard way to see it). |
| **Linux without a desktop** (a server, e.g. Debian with no desktop installed) | Terminal commands only: there are no windows or sound to count. The installer notices and skips everything desktop-only. To see the dashboard from your own computer: `ssh -L 7777:127.0.0.1:7777 you@server`, then open http://127.0.0.1:7777 there. |
| **WSL** (Linux inside Windows) | Only what happens inside WSL: its terminal commands (and Linux apps with windows). For your Windows apps, use the Windows version; the installer says so first. |
| macOS, Android, ChromeOS, BSD | Not supported. The installer stops with a short explanation (on ChromeOS, its Linux part works like any Linux without a desktop). |

Windows 7 and 8 aren't supported (the Windows app needs Windows 10 or newer). On Linux, Petaltime needs Python 3.9 or
newer (Debian 11, Ubuntu 22.04, Fedora 34 and newer have it); the installer says so if the system's is too old.

How well tested: KDE Plasma 6 (Wayland) is used every day. Windows, X11 (Openbox) and Sway are tested automatically
on every change, and the installer is tested on Debian, Ubuntu, Fedora, Arch and openSUSE. GNOME 51 (Fedora 45) was
tried in a virtual machine, including switching between workspaces. Plasma 5, Hyprland and niri support is written to
their documentation but hasn't been tried on a real machine yet. If something doesn't
work there, please [open an issue](https://github.com/fugaiii/petaltime/issues) with the output of `petaltime status`.

Linux distributions: anything with **apt** (Debian, Ubuntu, Mint, Pop!_OS), **dnf** (Fedora), **pacman** (Arch, Manjaro, EndeavourOS),
**zypper** (openSUSE), **xbps** (Void) or **apk** (Alpine). The installer is tested on Debian, Ubuntu, Fedora, Arch and openSUSE,
and the packages on Debian, Ubuntu, Fedora, openSUSE, Alpine and Arch.
Sound needs **PipeWire** or **PulseAudio** (every mainstream distro has one of them).

## Installing: the details

The steps themselves are in the [README](../README.md#install).

### Windows

You can put the .exe anywhere (e.g. in `Documents`); it doesn't need installing.

- **Open the dashboard:** click the tray icon, or run the .exe again, or visit http://127.0.0.1:7777 (bookmark it!).
- **Start with Windows:** on by default. Right-click the tray icon to turn **Start with Windows** off or on.
- **Quit:** right-click the tray icon → **Quit Petaltime**.
- **Websites with sound:** the first time, the dashboard asks **which browser you use** and gets the right
  [browser extension](../README.md#add-the-browser-extension) ready. To choose again, right-click the tray icon →
  **Get the browser extension**.

On Windows, Petaltime is web-only: there's no terminal command, and terminal commands aren't timed.

### Linux, with a package

**Arch, Manjaro, EndeavourOS:** Petaltime isn't in the AUR yet, so [install it with git](../README.md#install-with-git) for now.
(If you know makepkg: `packaging/aur/PKGBUILD` in this repository builds a package.)

When asked whether to trust the key (apt and dnf do this once), say yes: it's Petaltime's own signing key.
The first two lines only add Petaltime as a package source. You don't need to do that again.

**After installing:** the tracker starts by itself (right away, and every time you log in) and sets itself up for
you: your settings file, command timing for bash/zsh/fish, and on GNOME the GNOME Shell extension (log out and back
in once). Open **http://127.0.0.1:7777**, or type `petaltime` in a **new** terminal. On another account on the same
computer, the same happens the first time that person logs in.

The first time, a small terminal window also opens and asks **which browser you use**, to get the right
[browser extension](../README.md#add-the-browser-extension) ready (it counts websites with sound). Closed it, or it didn't open?
Type `petaltime browser`.

> **Just want the file?** Every [release](https://github.com/fugaiii/petaltime/releases/latest) also has the
> packages ([which one?](../README.md#which-file-do-i-need)). Open it with your software centre, or go to the folder it's in and
> type `sudo apt install ./petaltime_v*.deb` (Fedora: `sudo dnf install ./petaltime_v*.rpm`, Alpine:
> `doas apk add --allow-untrusted ./petaltime_v*.apk`). Installed that way it
> **doesn't update by itself**: Petaltime tells you when there's a new version, and you download the new file.
>
> Petaltime isn't available as a Flatpak or Snap: those keep apps in a sandbox that can't see other apps'
> windows or sound, and that is exactly what Petaltime has to see.

### Linux, with git

You can clone to any folder you like; just don't delete or move it afterwards (Petaltime runs from there).

The installer explains each step and asks before it installs anything with `sudo`. It:

1. **Checks for what it needs and offers to install anything missing** (see the list below).
2. **Builds** a tiny helper that notices when you're idle (where it's needed).
3. **Adds the `petaltime` command** (to `~/.local/bin`).
4. **Creates your settings file**, `~/.config/petaltime/apps.conf` (an existing one is kept).
5. On GNOME, **installs the GNOME Shell extension** (log out and back in once afterwards).
6. **Sets up command timing** for bash, zsh and fish (whichever you have).
7. **Starts the tracker** and makes it start automatically every time you log in.
8. **Asks which browser you use** and gets only that [browser extension](../README.md#add-the-browser-extension) ready
   (it counts websites with sound). It remembers your answer, so updates don't ask again.

Then open **http://127.0.0.1:7777**, or type `petaltime` in a new terminal.

The installer's options are listed under [All options](options.md#installsh-linux).

#### Dependencies

The installer installs these for you; this list is for reference.

| Needed for | Debian / Ubuntu | Fedora | Arch | openSUSE |
|---|---|---|---|---|
| Python 3.9 or newer | `python3` | `python3` | `python` | `python3` |
| The live view in the terminal | (with Python) | (with Python) | (with Python) | `python3-curses` |
| Talking to the desktop | `python3-dbus` `python3-gi` | `python3-dbus` `python3-gobject` | `python-dbus` `python-gobject` | `python3-dbus-python` `python3-gobject` |
| Seeing which apps play sound | `pipewire-bin` | `pipewire-utils` | `pipewire` | `pipewire-tools` |
| Telling sound from silence | `pulseaudio-utils` | `pulseaudio-utils` | `libpulse` | `pulseaudio-utils` |
| Idle detection on Wayland (not GNOME) | `gcc` `make` `pkg-config` `libwayland-dev` `libwayland-bin` | `gcc` `make` `pkgconf-pkg-config` `wayland-devel` | `gcc` `make` `pkgconf` `wayland` | `gcc` `make` `pkgconf-pkg-config` `wayland-devel` |
| Idle detection on X11 | `libxss1` | `libXScrnSaver` | `libxss` | `libXss1` |

On **Sway, Hyprland or niri**, the tracker finds your session on its own. If your window manager doesn't use
systemd, the installer adds an autostart entry instead; for Sway/Hyprland add
`exec python3 ~/.local/share/petaltime-app/src/petaltimed.py` to your config (the installer tells you the exact line).

## Browser extension help

How to add it is in the [README](../README.md#add-the-browser-extension).

**Firefox type** (Firefox, Zen, LibreWolf, Floorp, Waterfox): needs Firefox 140 or newer, or a browser based on it.

> **"The developer says this extension collects: browsing activity"**: Mozilla requires this message, because the
> extension tells Petaltime which websites are playing sound. It only tells Petaltime on your own computer
> (127.0.0.1). Nothing is sent to the developer or anyone else.

**If that doesn't work,** add the file yourself: `petaltime browser firefox` (Linux) puts **`petaltime-firefox.xpi`** in your
Downloads folder, or download it from the [Releases page](https://github.com/fugaiii/petaltime/releases/latest) (under
**Assets**; right-click → **Save Link As…**). Then type **`about:addons`** in the address bar, click the **⚙ gear** →
**Install Add-on From File…** and pick it. You can delete the file afterwards.

**Added it before version 3.5.0?** It keeps working. Do the two steps above once to get the signed one. If you changed
`xpinstall.signatures.required` in `about:config` only for Petaltime, you can set it back to `true` after that.

**Chrome type** (Chrome, Brave, Edge, Vivaldi, Opera): the folder you load has to stay where it is afterwards.

- **Windows:** the dashboard shows the folder after you choose your browser, with a **Copy** button.
  (Downloaded **`petaltime-chromium.zip`** yourself? Right-click it → **Extract All…** → to a folder you'll keep.)
- **Linux:** `petaltime browser` shows the folder, usually `~/.local/share/petaltime-app/dist/chromium`
  (installed with a package: `/usr/lib/petaltime/dist/chromium`). In the file picker, press **Ctrl+H** to show hidden
  folders like `.local`, or **Ctrl+L** and paste the path.

Petaltime updates the files in that folder, but Chrome-type browsers only read them again when you click the
**reload** arrow on the extension in `chrome://extensions` (or restart the browser). Do that once after updating to
3.7.0, so Google Meet calls are counted through their quiet moments; Meet tabs that were already open count that way
after you reload them.

## Using it

### The dashboard (Linux and Windows)

Open **http://127.0.0.1:7777** in any browser. Tabs: **Today, Yesterday, This week, Last week, This month, Last month, [Recaps](#recaps)**
(they stay at the top while you scroll; the name **Petaltime** on the left opens Petaltime on GitHub).
It shows your total, a chart by hour or day, apps, websites with sound, and (on Linux) your terminal commands. Long
lists show the first few lines; **Show all** opens the rest. The menu next to the commands changes their order:
longest, shortest, newest, oldest, most used or least used first.

**Settings**, at the top right, has everything else: [light or dark and the colours](#colours),
[which apps count](#choosing-which-apps-count), the [browser extension](../README.md#add-the-browser-extension),
[how long your time is kept](#how-long-its-kept), [saving a copy of it](#saving-a-copy-of-your-history), and deleting the
tracked time for today, this week or this month.

### The terminal (Linux)

`petaltime` opens the live view; `petaltime today`, `week`, `month` and so on print a report, and `petaltime recap` looks back
on a week, month, half a year or year. The most important keys are always at the bottom of the live view: **7** for recaps,
**m** for the settings, **?** for all keys. `petal` is a shorter name for the same command. [All commands](options.md#petaltime-command-linux) · [All live view keys](options.md#live-view-keys)

<p align="center">
<img src="../assets/screenshot-terminal-month.png" width="880" alt="The live view in a terminal, showing the month as a calendar">
</p>

### Terminal commands (Linux)

Every command you run in bash, zsh or fish is timed. Identical commands are grouped, e.g.
`(3×)  make — 2 m  (1 failed, exit 2)`. Exit codes are only shown when a command failed.
**Start a command with a space** and it won't be logged (handy for anything private).

## Recaps

The **Recaps** tab sums up a **week**, **month**, **half a year** or **year**: your total, what kinds of things you did,
your top apps and websites, your busiest day and hours, and other stats like your longest time without a break.
Choose an earlier one, or another year, in the menus above it.
Everything is compared with the period before. One that isn't over yet is compared with the same part of the last one, so
the first week of December with the first week of November. When a month, half a year or year is over, the dashboard says
once that its recap is ready.

- **Kinds of apps:** the spider graph shows up to six kinds (coding, games, music, videos, chatting, browsing, creating,
  work and study). Petaltime knows many apps and websites, and on Linux it also reads what an app's own menu entry says.
  If it's wrong, click **Something in the wrong place?** and choose the right kind. The list it starts with is
  [`src/kinds.conf`](../src/kinds.conf); please tell us when something should be different for everyone.
- The further out a corner is, the more time you spent. Small ones are drawn a bit bigger than they are, so you can see
  them; the exact times are next to them. The dashed line is the period before.
- **Make a picture** draws a recap as an image to save or copy. You choose what's on it. It's made on your computer, and
  nothing is uploaded.
- Petaltime keeps 2 months unless you choose more, so for longer recaps, [keep your history for longer](#how-long-its-kept).
  Terminal commands are only kept for 2 months, so longer recaps know only the newest ones.

## Saving a copy of your history

In **Settings** on the dashboard, or on Linux with `petaltime export` or **m** in the live view. The file has your time for every day Petaltime
still has: the total, and each app and website. Apps you left out aren't in it, and terminal commands only if you ask.

- **CSV** opens in LibreOffice, Excel and Google Sheets. One line per day and app, with the time in seconds.
- **JSON** has the same, for programs and scripts.

## Colours

Petaltime is pink by default, but you can pick any colour. There are two:

- the **main colour**: in the terminal, headings, bars and the selected tab. The dashboard is made of shades of it;
- the **accent colour**: totals in the terminal, and the strong colour on the dashboard (the selected tab, today's bar).

Pick just the main colour and the accent is made automatically as a darker shade of it, or pick both yourself.
The choice is shared: change it on the dashboard and the terminal follows within a second, and the other way round.

| Where | How |
|---|---|
| Dashboard | Click **Settings**. Choose a ready-made colour or any colour, and switch off "Choose the accent for me" to choose the accent too. |
| Live view (Linux) | Press **c**. Pick with ↑/↓ and Enter (or click). Press **a** to switch to the accent colour. "custom…" lets you type a hex code like `#88c0d0`. |
| Command (Linux) | `petaltime color green`, `petaltime color "#88c0d0" "#5e81ac"`, `petaltime color reset` |

The dashboard is light or dark like your system. To choose one yourself, click **Settings** → **Light** or **Dark**.

Ready-made colours: pink, red, orange, yellow, green, teal, cyan, blue, purple, lavender, gray.
They're saved in `theme.json` next to `apps.conf`. In terminals that show only 256 colours, the nearest one is used.

## Choosing which apps count

Don't want an app counted (a game launcher left open, a chat you only keep in the background)? Or want one counted
that isn't (one you left out before, or a part of the system like Spectacle)?

| Where | How |
|---|---|
| Dashboard | Click **Settings** → **Choose apps**. Choose **Don't count an app** or **Count an app**, type its name (suggestions appear as you type) and press Enter or **Apply**. The list below shows what isn't counted, with a button to count each one. |
| Live view (Linux) | Press **a**. Pick with ↑/↓ and Enter (or click); Tab completes the name you're typing, Esc cancels. |
| Command (Linux) | `petaltime apps` lists them; `petaltime apps hide Discord`, `petaltime apps count Discord`. |

Petaltime checks the name first: it has to be an app installed on this computer, one already in your history, or a
website. A typo gets a "did you mean" suggestion instead of a change. An app you don't count is left out completely,
**its earlier time included** (count it and that time comes back). Websites work the same (`youtube.com`).
Parts of the system (panels, launchers, the sound system...) aren't counted as apps; "Count an app" on one of them
lists it as an app after all. Everything is saved in the `[hidden]` section of `apps.conf`, below.

## Settings (`apps.conf`)

| System | File |
|---|---|
| Linux | `~/.config/petaltime/apps.conf` |
| Windows | `%APPDATA%\petaltime\apps.conf` (paste that into the File Explorer address bar) |

Open it in any text editor. Changes apply within a few seconds; no restart needed. It has four sections:

```ini
[hidden]
# Never count these at all, even when focused or playing sound: ids, or names as reports show them. * matches anything.
discord
Zen Browser
spotify.exe
my-game-launcher*
# "-name" lists one of the built-in system parts as an app after all.
-spectacle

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
Linux: open the app, then run `petaltime status` and look at **open windows** (the names of the focused one are shown
next to **focused app**).
Windows: open http://127.0.0.1:7777/api/status and look at `open_windows` (e.g. `spotify.exe`).

## Privacy and how it works

- **Everything stays on your computer.** Petaltime has no account, no cloud and no telemetry. The dashboard is served
  only to your own machine (127.0.0.1); other devices on your network can't open it.
- **The one exception: checking for updates.** When it starts, and then about twice a day, Petaltime asks GitHub what the newest
  version is (the same as opening the Releases page). Nothing about you or your screen time is sent.
  Turn it off with `petaltime updates off` (Linux) or right-click the tray icon → **Check for updates** (Windows).
  (If you add the Firefox extension, your browser also checks for new versions of it, as it does for every extension.)
- It records **which app** and **which website** (just the name, like `youtube.com`, never the full address or page title),
  and **when**. On Linux it also records the terminal commands you run (not their output).
- **Google Meet:** the extension sees only whether a Meet tab's address has a meeting code and whether the call is still
  going (in Firefox: whether the tab uses the microphone or camera; in Chrome-type browsers a small script on
  meet.google.com checks whether the call's live sound and video are still playing). Nothing about the call itself
  (who's in it, what's said or shown) is read, and only "meet.google.com" is reported.
- **Looking for its own extension:** to tell you when it's missing, Petaltime checks your browsers' profile folders for its
  own browser extension, and nothing else. Nothing from there is saved or sent.
- **Your data:** Linux `~/.local/share/petaltime/petaltime.db`, Windows `%LOCALAPPDATA%\petaltime\petaltime.db`.
  It's a normal SQLite database.
- **Gentle on your SSD:** tracked time is collected in memory and saved once a minute, not every time something changes.
  So are terminal commands (on Linux, in `$XDG_RUNTIME_DIR`). [The numbers](#how-much-does-it-write-to-the-ssd) are below.
- **If saving doesn't work** (a full disk, for example), the dashboard and the terminal say so. Your time stays in memory and is
  saved as soon as it's possible again, so make some space before you shut down the computer.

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

### How much does it write to the SSD?

Measured with Linux's own per-program counter (`write_bytes` in `/proc/PID/io`) on one KDE computer in normal use, December 2026:

| Program | Written per hour, on average | Measured over |
|---|---|---|
| **Petaltime 3.5.1** | **about 7 MB** (about 2 MB in a quiet stretch) | 1 hour |
| Discord | about 40 MB | 20 hours |
| A web browser (Firefox-based) | about 330 MB | 2½ hours |

It's one computer, so take it as a rough idea: your numbers depend on what you do. At 8 MB an hour, day and night,
Petaltime would write about 70 GB a year. A typical 1 TB SSD is rated for around 600 TB, so that's about 0.01% of it per year.

To check your own (Linux): `grep ^write_bytes /proc/$(systemctl --user show -p MainPID --value petaltimed)/io` shows the
bytes written since the tracker started.

## Updating

**Updating always gets you the newest version.** Even if you skipped a few versions, you go straight to the newest
one: no need to install the ones in between. [What's new in each version](../CHANGELOG.md). The update notice always names the newest version and links to it.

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

## Troubleshooting

<details>
<summary><b>The dashboard says it can't reach Petaltime / the page doesn't load</b></summary>

The tracker isn't running.
Linux: `systemctl --user status petaltimed` and `journalctl --user -u petaltimed -n 30` show what happened;
`systemctl --user restart petaltimed` restarts it.
Windows: run the .exe again (check the tray for the pink flower).
</details>

<details>
<summary><b>The focused app isn't counted (Linux)</b></summary>

Run `petaltime status` and look at **focused window from**.
- `gnome extension` but nothing counted: log out and back in once (the installer switches the extension on for the
  next login). Still nothing? `gnome-extensions info screentime@fugaiii.github.io` should say `State: ACTIVE`; if it
  says it's out of date, run `./install.sh` again (or `petaltime setup`): it adds your GNOME version.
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
If it's a part of the system, please open an issue with its names (`petaltime status` shows them next to
**focused app**), so it can go on the [list](../src/system-apps.conf) for everyone.
</details>

<details>
<summary><b>Terminal commands aren't counted</b></summary>

Open a **new** terminal after installing. Commands starting with a space are deliberately not logged.
</details>

<details>
<summary><b>Port 7777 is already used by something else</b></summary>

Petaltime always uses port 7777 (the browser extension expects it). Stop the other program, or open an issue.
</details>
