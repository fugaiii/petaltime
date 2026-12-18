# All options

Everything you can type, press or set, in one place. Explanations are in the [guide](guide.md).

## `petaltime` command (Linux)

| Command | What it does |
|---|---|
| `petaltime` (or `petaltime live`) | Live full-screen view |
| `petaltime today` · `yesterday` · `week` · `last-week` · `month` · `last-month` | Print a report (`lastweek`, `last_week` and so on also work) |
| `petaltime recap` | This month in a few numbers: the total, what you did (coding, games, music...), your top apps and websites, your busiest day, and how it compares with the month before |
| `petaltime recap week` · `half-year` · `year` | The same for another period. Add `last` for the one before, e.g. `petaltime recap year last` |
| `petaltime kinds` | What kind of app everything is, for recaps |
| `petaltime kinds Krita creating` | Correct one. Kinds: `coding` `games` `music` `videos` `chatting` `browsing` `creating` `work` `other`, or `guess` to let Petaltime decide again |
| `petaltime status` | What's counted right now, and which methods Petaltime uses on your desktop |
| `petaltime color` | Show the current colours and the ready-made ones (`colour` and `theme` work too) |
| `petaltime color MAIN` | Set the main colour; the accent becomes a darker shade of it |
| `petaltime color MAIN ACCENT` | Set both colours |
| `petaltime color reset` | Back to pink (`default` works too) |
| `petaltime apps` | Which apps aren't counted (see [choosing which apps count](guide.md#choosing-which-apps-count)) |
| `petaltime apps hide NAME` | Don't count an app or website, its earlier time too (`exclude` works too) |
| `petaltime apps count NAME` | Count an app that isn't counted: one left out before, or a part of the system (`include` works too) |
| `petaltime dashboard` | Open the web dashboard (without a desktop, e.g. over SSH, it says how to reach it) |
| `petaltime reset today` · `week` · `month` | Delete tracked time and commands for that period (asks first) |
| `petaltime history` | Show how long your time is kept, how far it goes back and how much space it takes |
| `petaltime history 6 months` | Keep it for `2 months`, `6 months`, `1 year` or `forever`. Asks first if a shorter time would delete something (`--yes` skips the question) |
| `petaltime export` | Save your whole history as a file in this folder, for spreadsheets (CSV). `petaltime export json` for programs; a file name at the end saves it there (`-` prints it). `--commands` adds terminal commands |
| `petaltime browser` | Choose your browser and get the extension for it. Or say it right away: `petaltime browser firefox` · `chromium` · `both` · `none` |
| `petaltime update` | Update to the newest version (keeps your data and settings). Installed with a package, it shows the command for your package manager instead, and copies it to the clipboard |
| `petaltime setup` | Set Petaltime up for you again: settings file, command timing, GNOME extension, autostart. Takes the same options as `install.sh`. With a package this happens by itself; this is for redoing it |
| `petaltime updates` | Show whether the twice-a-day check for new versions is on |
| `petaltime updates on` · `off` | Turn the check for new versions on or off |
| `petaltime reminder on` · `off` | Whether the live view mentions the web version when you quit it |
| `petaltime --version` | Show the version |
| `petaltime --help` | Show the command list |

Colours can be a name (`pink` `red` `orange` `yellow` `green` `teal` `cyan` `blue` `purple` `lavender` `gray`;
also `grey`, `petal`, `rose`, `violet`, `aqua` and `mint`) or a hex code: `#87afff`, `87afff` or the short `#8af`.

## Live view keys

| Key | What it does |
|---|---|
| **1**–**7**, or click a tab | Today, Yesterday, This week, Last week, This month, Last month, Recaps |
| **→** **Tab** **l** / **←** **Shift+Tab** **h** | Next / previous tab |
| **↓** **j** / **↑** **k**, mouse wheel | Scroll |
| **PgDn** / **PgUp** | Scroll a page |
| **s**, or click the sort line under "Top commands" | Sort the commands by **Duration** (total time), **Date** (when it last ran) or **Times run**. "Date" shows each day as its own block, packed into as many columns as fit, and counts each day separately. Remembered, and used by `petaltime today` and the other reports too |
| **o**, or click the **↓/↑** button after the sort line | Turn the order round: shortest, oldest or fewest first (and back). Remembered too |
| **y**, or click **copy (y)** under "Top commands" | Copy a command: **↑/↓** choose one, **←/→** switch between columns, **Enter** or a click copies it, **Esc** cancels. The numbers pause meanwhile. (Outside KDE this needs `wl-clipboard`, `xclip` or `xsel`) |
| **p** (in Recaps), or click a period | Week, month, half a year or year |
| **b** / **n** (in Recaps), or click **earlier** / **later** | The recap before / after this one |
| **y** (in Recaps), or click a year | Another year, at about the same time of the year |
| **w** (in Recaps), or click **wrong kind?** | Choose what kind of app something is, when Petaltime guessed wrong |
| **m** or **,** | Settings: how long your time is kept, saving a copy of it (CSV or JSON, in the folder you started `petaltime` in), and deleting tracked time. Also leads to the colours, which apps count, kinds of apps and the browser extension. Deleting always asks first, with "Keep it" chosen |
| **c** | Open the colour picker |
| **a** | Choose which apps count: don't count one, or count one that isn't counted. **↑/↓** and **Enter** (or a click) choose; while typing a name, **Tab** completes it (again: the next match), **Ctrl+U** clears, **Esc** cancels |
| **e**, or click the button under "Websites with sound" | Get the browser extension: **←/→** and **Enter** (or a click) choose your browser, then it shows the steps. **y** copies the path, **←** goes back, **Esc** closes |
| **u** | Copy the update command, when there's a new version (then quit, paste it and press Enter) |
| **?** | All keys, with what they do. (The most important ones are always at the bottom) |
| **q** or **Esc** | Quit |

**In the colour picker:** **↑/↓** (or **j/k**) to move · **Enter**, **Space** or a click to choose · **a** to switch between the main
and accent colour · "automatic" (accent only) makes it a darker shade of the main colour · "custom…" lets you type a hex
code · **Esc**, **c** or **q** to close.

**In the other menus:** **↑/↓** to move · **Enter**, **Space** or a click to choose · **Esc**, or a click next to the menu, to close.

## Dashboard

| What | How |
|---|---|
| Address | http://127.0.0.1:7777 |
| Open straight on a tab | add `#r=` and the tab: `#r=today`, `yesterday`, `week`, `last-week`, `month`, `last-month`, `recap` (e.g. http://127.0.0.1:7777/#r=week) |
| Light or dark | **Settings** → **Automatic** (follows your system), **Light** or **Dark**. Your browser remembers it |
| Colours | **Settings** → **Colour** |
| Which apps count | **Settings** → **Choose apps** (see [choosing which apps count](guide.md#choosing-which-apps-count)) |
| Sort the commands (Linux) | the menu next to "Terminal commands": **Longest** or **Shortest first** (total time), **Newest** or **Oldest first** (when it last ran; each day gets its own list and is counted separately), **Most** or **Least used first** (how many times it ran). Your browser remembers it |
| Copy a command (Linux) | **Copy a command** next to "Terminal commands", then click one. Or choose with the **arrow keys** and press **Enter**. **Esc**, or a click anywhere else, cancels |
| Browser extension | when no browser has it, "Websites with sound" says so: click **Get the extension**, choose your browser and follow the steps. It's also under **Settings** → **Set up**. On Windows this menu also opens by itself the first time, and from the tray icon → **Get the browser extension** |
| Keep my history for | **Settings** → **2 months**, **6 months**, **1 year** or **Forever** (see [how long it's kept](guide.md#how-long-its-kept)) |
| Save a copy of my history | **Settings** → **CSV** or **JSON**, with or without terminal commands |
| Recaps | the **Recaps** tab: a week, month, half a year or year (see [recaps](guide.md#recaps)) |
| What kind of app something is | **Recaps** → **Something in the wrong place?** |
| A recap as a picture | **Recaps** → **Make a picture** → **Save it** or **Copy it** |
| Long lists | the first few lines are shown; **Show all** opens the rest |
| Less movement | the fades, gliding and smooth scrolling are off when your system is set to reduce animations |
| Delete tracked time | **Settings** → **Delete tracked time**: today, this week or this month (asks first) |
| Update | when there's a new version, a banner at the top: **What's new** opens the newest version's page, and on Linux **Copy command** copies the update command |

## `install.sh` (Linux)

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

## `uninstall.sh` (Linux)

| Option | What it does |
|---|---|
| *(none)* | Remove everything (asks first). See [Uninstalling](guide.md#uninstalling) |
| `--keep-data` | Keep your tracked time and settings |
| `--yes` (`-y`) | Don't ask |
| `--help` (`-h`) | Show these options |

Installed with a package, it's `/usr/lib/petaltime/uninstall.sh`. It removes your part only; then remove the package
itself (see [Uninstalling](guide.md#uninstalling)).

## Windows app

| Where | Options |
|---|---|
| Tray icon (click) | Opens the dashboard |
| Tray icon (right-click) | **Open dashboard** · **Download update** (only when there is one) · **Start with Windows** (on/off) · **Check for updates** (on/off) · **Quit Petaltime** |
| Command line | `Petaltime.exe --background` starts without opening the dashboard (that's what "Start with Windows" uses) · `--version` shows the version |

## `apps.conf`

| Section | Line format | Meaning |
|---|---|---|
| `[hidden]` | `appname`, `appname*` or `-appname` | Never count this app (not even in the total); `*` matches anything; `-` lists a built-in [system part](../src/system-apps.conf) as an app after all |
| `[always]` | `appname` or `appname = Name` | Count it whenever it's open and you're at the computer |
| `[listen]` | `appname` or `-appname` | Its sound keeps counting while you're away (music, videos, calls); `-` removes a built-in one |
| `[names]` | `appname = Name` | Show it under a different name |

Lines starting with `#` are comments. Changes apply within a few seconds, without restarting. See [Settings](guide.md#settings-appsconf).
Parts of the system (panels, launchers, lock screens, the sound system...) are never listed as apps; they're in
[`src/system-apps.conf`](../src/system-apps.conf), the same for everyone.

## Files

| What | Linux | Windows |
|---|---|---|
| Tracked time (database) | `~/.local/share/petaltime/petaltime.db` | `%LOCALAPPDATA%\petaltime\petaltime.db` |
| App rules | `~/.config/petaltime/apps.conf` | `%APPDATA%\petaltime\apps.conf` |
| Colours | `~/.config/petaltime/theme.json` | `%APPDATA%\petaltime\theme.json` |
| Other settings (update check, command order in the terminal) | `~/.config/petaltime/settings.json` | `%APPDATA%\petaltime\settings.json` |
| The program | `~/.local/share/petaltime-app` (where you cloned it), or `/usr/lib/petaltime` if installed with a package | wherever you put the .exe |
| Setup log (package installs) | `~/.local/share/petaltime/setup.log` | |

## Environment variables (advanced)

| Variable | What it does |
|---|---|
| `PETALTIME_FOCUS` | Force how the focused window is found: `kwin`, `gnome`, `sway`, `hyprland`, `niri`, `x11`, or `none`. See [Troubleshooting](guide.md#troubleshooting) |
| `PETALTIME_DEBUG=1` | Log every web request the tracker gets |
| `COLORTERM=truecolor` | Use exact colours in the terminal (most terminals set this already; otherwise the nearest of 256 colours is used) |
