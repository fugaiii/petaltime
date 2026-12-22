<h1 align="center"><img src="assets/banner.png" width="640" alt="Petaltime: a private screen-time tracker for Linux and Windows"></h1>

<p align="center">
See the apps you actually use, the websites you listen to, and how long your terminal commands take.
</p>

<p align="center">
<a href="https://fugaiii.github.io/petaltime/"><b>Website</b></a> ·
<a href="#install"><b>Install</b></a> ·
<a href="docs/guide.md">Guide</a> ·
<a href="docs/options.md">All options</a> ·
<a href="CHANGELOG.md">What's new</a>
</p>

<p align="center">
<img src="assets/screenshot-dashboard.png" width="880" alt="The web dashboard showing this week's screen time">
</p>
<p align="center"><i>The web dashboard (Linux and Windows)</i></p>

<p align="center">
<img src="assets/screenshot-recap.png" width="880" alt="A recap of a month: the total, a spider graph of kinds of apps, top apps, the busiest day and hour">
</p>
<p align="center"><i>A recap of a month. There's one for every week, half a year and year too</i></p>

<p align="center">
<img src="assets/screenshot-terminal-week.png" width="880" alt="The live view in a terminal showing this week's screen time">
</p>
<p align="center"><i>The same in the terminal (Linux)</i></p>

## Why Petaltime?

- 🔒 **Private.** No account, no cloud, no telemetry. Your screen time stays in one file on your computer, and only your
  computer can open the dashboard. Petaltime goes online only to ask GitHub if there's a new version, and you can
  [turn that off](docs/guide.md#privacy-and-how-it-works).
- 🌸 **Honest numbers.** It stops counting when you walk away, ignores silent apps, and counts music while you work only once.
- 💾 **Gentle on your SSD.** It saves once a minute instead of all the time (see below).
- 🔔 **No forced updates.** Petaltime tells you about new versions and never installs one behind your back. Updating is
  recommended, but it's up to you.
- 💗 **Free and open source.** No ads, no paid version. Anyone can read [the code](src) and check all of this.

**How much it writes to the SSD**, next to two everyday apps on the same computer:

| App | Written per hour |
|---|---|
| **Petaltime** | **about 7 MB** |
| Discord | about 40 MB |
| A web browser | about 330 MB |

Even running day and night, that's around 0.01% of what a typical 1 TB SSD is built to handle, per year.
[How this was measured](docs/guide.md#how-much-does-it-write-to-the-ssd)

## What it counts

- **The app you're using**, until you've been away for 5 minutes or lock the screen.
- **Apps playing sound**, even in the background: music, videos, games, calls.
- **Websites playing sound**, by name (youtube.com), with the [browser extension](#add-the-browser-extension). Google Meet calls count until you leave, quiet moments too.
- **Terminal commands** (Linux: bash, zsh, fish). Start one with a space to keep it out.

You choose which apps count (**Settings** on the dashboard, or **a** in the terminal). It keeps your
history for 2 months, or for longer if you want, and deletes anything older. [The exact rules](docs/guide.md#what-it-counts)

## Install

Works on **Windows 10 and 11**, and on **Linux** with KDE Plasma, GNOME, Sway, Hyprland, niri or any X11 desktop.
[More about supported systems](docs/guide.md#supported-systems)

### Install on Windows

1. On the [**Releases page**](https://github.com/fugaiii/petaltime/releases/latest), under **Assets**, download
   **`Petaltime-…-windows-x64.exe`** (not "Source code").
2. Double-click it. If Windows says **"Windows protected your PC"**, click **More info → Run anyway**: the app isn't
   signed with a paid certificate.
3. The dashboard opens in your browser, and a pink flower appears next to the clock. Can't see it?
   Click the **^** arrow there: Windows hides new icons behind it.

### Install with a package

For Linux. Petaltime then updates together with the rest of your system. Copy the lines into a terminal one at a time.

**Debian, Ubuntu, Linux Mint, Pop!_OS** (no `curl`? `sudo apt install curl` first):

```bash
curl -fsSL https://fugaiii.github.io/petaltime/petaltime.gpg | sudo tee /usr/share/keyrings/petaltime.gpg >/dev/null
echo "deb [signed-by=/usr/share/keyrings/petaltime.gpg] https://fugaiii.github.io/petaltime/deb stable main" | sudo tee /etc/apt/sources.list.d/petaltime.list
sudo apt update && sudo apt install petaltime
```

<details>
<summary><b>Fedora</b></summary>

```bash
sudo curl -fsSL -o /etc/yum.repos.d/petaltime.repo https://fugaiii.github.io/petaltime/petaltime.repo
sudo dnf install petaltime
```
</details>

<details>
<summary><b>openSUSE</b></summary>

```bash
sudo zypper addrepo https://fugaiii.github.io/petaltime/petaltime.repo
sudo zypper install petaltime
```
</details>

<details>
<summary><b>Alpine</b></summary>

Use `sudo` instead of `doas` if that's what you have.

```bash
doas wget -O /etc/apk/keys/petaltime.rsa.pub https://fugaiii.github.io/petaltime/petaltime.rsa.pub
echo https://fugaiii.github.io/petaltime/alpine | doas tee -a /etc/apk/repositories
doas apk add petaltime
```
</details>

If it asks whether to trust the key, say yes: it's Petaltime's own.

### Install with git

For Arch and every other Linux distribution. The installer explains each step and asks before using `sudo`.

```bash
git clone https://github.com/fugaiii/petaltime.git ~/.local/share/petaltime-app
cd ~/.local/share/petaltime-app
./install.sh
```

[Installer options](docs/options.md#installsh-linux) · [Dependencies and other details](docs/guide.md#installing-the-details)

## Add the browser extension

Optional. It shows "youtube.com: 2 h" instead of "Firefox: 2 h", and only talks to Petaltime on your own computer.

**Firefox, Zen, LibreWolf, Floorp, Waterfox:** with Petaltime running, open
**http://127.0.0.1:7777/petaltime-firefox.xpi** in that browser and click **Add**.

**Chrome, Brave, Edge, Vivaldi, Opera:**
1. Get the extension's folder: on the dashboard, under "Websites with sound", click **Get the extension**
   (or type `petaltime browser` on Linux).
2. Open **`chrome://extensions`** and turn on **Developer mode**.
3. Click **Load unpacked** and choose that folder. Keep the folder afterwards.

[Something not working?](docs/guide.md#browser-extension-help)

## Using it

Open **http://127.0.0.1:7777** in your browser, or on Windows click the tray icon. On Linux there's also the terminal:

| Command | What it does |
|---|---|
| `petaltime` | Live view (press **?** for the keys, **q** to quit) |
| `petaltime today` | Print a report. Also `yesterday`, `week`, `last-week`, `month`, `last-month` |
| `petaltime recap` | This month in a few numbers. Also `week`, `half-year`, `year` (add `last` for the one before) |
| `petaltime color blue` | Change the colour, here and on the dashboard |
| `petaltime history 1 year` | How long your time is kept: `2 months`, `6 months`, `1 year` or `forever` |
| `petaltime export` | Save your history as a file for spreadsheets (`petaltime export json` for programs) |
| `petaltime status` | What's being counted right now |
| `petaltime update` | Update, or get the right command for it |

You can also [hide or rename apps](docs/guide.md#settings-appsconf) and [pick any colours](docs/guide.md#colours).
Everything else is under [All options](docs/options.md).

**[Updating](docs/guide.md#updating)** (also from Screentime, Petaltime's old name) ·
**[Uninstalling](docs/guide.md#uninstalling)** ·
**[Troubleshooting](docs/guide.md#troubleshooting)**

## Which file do I need?

All downloads are on the [**Releases page**](https://github.com/fugaiii/petaltime/releases/latest), under **Assets**, in this
order. On Linux you don't need any of them if you [install with a package source](#install-with-a-package).

| File | What it's for |
|---|---|
| **`Petaltime-…-windows-x64.exe`** | **Windows 10 and 11** |
| `Petaltime-…-windows-x86.exe` | Old 32-bit Windows, if the x64 one won't start |
| `petaltime-chromium.zip` | Browser extension for Chrome, Brave, Edge, Vivaldi, Opera |
| `petaltime-firefox.xpi` | Browser extension for Firefox, Zen, LibreWolf, Floorp |
| `petaltime_v…amd64.apk` | Alpine |
| **`petaltime_v…amd64.deb`** | **Debian, Ubuntu, Linux Mint, Pop!_OS** |
| **`petaltime_v…amd64.rpm`** | **Fedora, openSUSE** |
| `petaltime_v…arm64` `.apk` / `.deb` / `.rpm` | The same for ARM computers like the Raspberry Pi |
| `petaltime_v…i386` `.apk` / `.deb` | Alpine and Debian on old 32-bit PCs |

You never need "Source code": GitHub adds that by itself.

## Help and license

Found a bug or have an idea? [Open an issue](https://github.com/fugaiii/petaltime/issues/new/choose).
Just a question? [Ask in Discussions](https://github.com/fugaiii/petaltime/discussions/categories/q-a).
A security problem? [Tell me privately](SECURITY.md). Want to work on the code? See [For developers](docs/developers.md).

Petaltime is free software under the [GPL-3.0](LICENSE): use it, change it and share it, as long as shared versions stay open source.

Made by fugaiii with Claude Code.
