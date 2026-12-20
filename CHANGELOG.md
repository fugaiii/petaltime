# What's new

Every version, newest first. The part for each version is also shown at the top of its
[release page](https://github.com/fugaiii/petaltime/releases).

## 4.2.3

- **Fixed:** when the disk was already full as Petaltime started, it didn't start at all (Linux kept trying in the
  background; on Windows it stayed off). Now it starts, counts in memory, shows the red note, and saves everything as
  soon as there's room again.

## 4.2.2

- **New: Petaltime tells you when it can't save**, for example because your disk is full. A red note on the dashboard and in
  the terminal says why, and goes away by itself when saving works again.
- **Fixed (Linux):** after logging out, the last app you used could keep counting.
- **Fixed (Linux):** Petaltime could think you were still away after you came back, and not count the time.
- **Fixed (Windows):** a full disk could stop the tracking until you started Petaltime again.
- **Fixed:** two settings changed at the same moment could undo each other.
- **More private (Linux):** other people with an account on the same computer can't open Petaltime's folders anymore.
- **Fixed (Linux):** terminal commands weren't counted in zsh with `noclobber` turned on, and a shell that outlived your
  login printed an error after every command.
- **Fixed (openSUSE):** `petaltime` didn't start when Python's curses module was missing. The installer adds it now.
- **Faster:** with a long history, showing today or this week takes much less work. A dashboard you can't see rests.

## 4.2.1

This version is about trust: your numbers should be right even when something goes wrong.

- **Fixed: time could get lost when saving failed**, for example because the disk was full. Petaltime now keeps
  everything it hasn't saved yet and tries again every minute. Terminal commands too.
- **Fixed:** one damaged website name or command could stop everything after it from being saved.
- **Fixed:** when the computer's clock was set back, the app you were using could lose its time.
- If the computer starts with a wrong date far in the future, Petaltime no longer deletes your history as "too old".
  When nothing was tracked for over a month, it waits a day before it deletes anything.
- **Fixed (Linux):** with a full disk, shutting down could take a minute and a half longer.

## 4.2.0

- **Recaps!** The new **Recaps** tab sums up a week, a month, half a year or a whole year: your total, your top apps and
  websites, your busiest day and hours, and other stats like your longest time without a break. Each is compared with
  the one before.
- **What do you do all day?** A spider graph shows how much of your time was coding, games, music, videos, chatting,
  browsing, creating or work. Petaltime guesses what kind of app something is, and you can correct it.
- **A picture to share:** save a recap as an image, with only the things on it that you choose.
- Want recaps of half a year or a year? Keep your history for longer in **Settings**: it's 2 months until you change it.
- **Linux, the terminal can do it all too.** In the live view, **7** shows recaps, and **m** opens the settings: how long
  your time is kept, saving a copy, and deleting time (it always asks first). Today and yesterday are listed hour by hour.
  The keys stay at the bottom, and **?** lists all of them. New commands: `petaltime recap`, `petaltime kinds`.
- **Linux:** when you quit the live view, it mentions the web version. Turn that off in its settings (**m**) or with
  `petaltime reminder off`.
- **Fixed (Linux):** with a menu open in the live view, the grey bars turned white.

## 4.1.0

- **Keep your history for longer.** Petaltime still deletes time older than 2 months, unless you choose **6 months**,
  **1 year** or **forever**: in **Settings**, or on Linux with `petaltime history 1 year`. Choosing a shorter time asks
  before it deletes anything. Terminal commands are always deleted after 2 months, because they can hold private things.
- **Save a copy of your history** as a file, with your time for every day: for spreadsheets (CSV) or for programs (JSON).
  In **Settings**, or on Linux with `petaltime export`. Terminal commands are only in it if you want them to be.
- **Fixed:** "Show fewer" at the bottom of a long list left you looking at an empty page.
- The browser tab now says what it shows ("Petaltime: your screen time today"), and the hours under the chart no longer
  run into each other in narrow windows.

## 4.0.1

- **A new logo:** a cherry blossom that is a clock, flat and simple like the new dashboard. It's in the browser tab, the
  Windows app and tray, notifications and the browser extension.
- The browser extension only got the new logo. Firefox updates it by itself; in Chrome-type browsers it shows up after
  you click the extension's reload arrow in `chrome://extensions` or restart the browser.

## 4.0.0

**A completely new dashboard.** Everything it could do is still there, but it's calmer, easier to read and looks like
Petaltime.

- **A fresh look:** one big number, a plain chart, and lists without the thick boxes, with a cherry twig from the icon.
  Every shade on the page comes from the colour you pick. It uses the width of your window, and text is a bit bigger.
- **Light or dark:** it still follows your system, and now you can choose one yourself in **Settings**.
- **One Settings button** for the colours, light or dark, which apps count, the browser extension, and deleting tracked
  time (now with a clear red warning first). It replaces the round colour button, the ⚙ on Apps and the Reset button.
- **Easier to read:** the week chart says each day's time right on its bar, and today stands out. Long lists show the
  first few, with a button for the rest. Commands that failed have a red mark.
- **Smoother:** switching between days glides. Bars grow or shrink, numbers count to their new value, and lines move to
  their new place. (All of it is off when your system is set to reduce animations.)
- **Linux:** one menu sorts the commands: longest, shortest, newest, oldest, most used or least used first.

Your data, colours and settings stay as they are. The terminal view hasn't changed.

## 3.7.0

- **Choose which apps count, right where you see them.** The new **⚙** on the dashboard's Apps box, **a** in the live
  view, or `petaltime apps hide Discord` / `petaltime apps count Discord`. Petaltime checks the name first (installed,
  in your history, or a website; typos get a "did you mean"), then it applies at once. An app you don't count is left
  out completely, its earlier time included, and counting it brings that time back. Parts of the system (Spectacle,
  Klipper...) can be counted as apps the same way. `apps.conf` also takes the names reports show now (`Zen Browser`),
  not only ids. Menus on the dashboard are frosted glass like the top bar
  now, over the dimmed page, and fade away when you close them.
- **Sorting commands, renamed and both ways:** **Duration**, **Date** and **Times run**, and a button next to them
  (**o** in the live view) turns the order round: shortest, oldest or fewest first.
- **No more big gaps between days of commands.** With a week or a month shown by date, each day goes into the shortest
  column, so short days fill the space next to a long one (on the dashboard and in the terminal).
- **A smoother "copy a command" frame:** it glides to the next command instead of jumping. And while you choose a
  command, the tabs and menus don't react: a click anywhere else only cancels.
- **Google Meet calls count through their quiet moments** (with the browser extension): from the first sound of the
  call until you leave, even when everyone's quiet. The waiting room before a call doesn't count. Firefox updates the
  extension by itself; in Chrome-type browsers, click its reload arrow in `chrome://extensions` once.
- **Servers and other systems.** On Linux without a desktop (a server), Petaltime counts terminal commands and the
  installer skips everything desktop-only; it used to stop with an error there. Run on macOS, Android, BSD or Windows'
  Git Bash, the installer explains instead of failing, and in WSL it says what can and can't be counted first. It also
  says so when Python is too old, and how to add packages on Fedora Silverblue / Kinoite, Bazzite and NixOS.
- **GNOME, tried for real** (GNOME 51 on Fedora 45, in a virtual machine), workspaces included: switching workspaces
  counts each app as it should. Found and fixed on the way: GNOME 51 refused the extension because it wasn't on its
  list (the installer now adds newer GNOME versions by itself); the extension now switches itself on at your next login
  instead of asking you to run a command; windows that tell GNOME their name a moment late are named right away; and
  time on an empty workspace counts in your total (like an empty desktop on KDE) instead of not at all.
- **Live view:** the key help at the bottom stays for 30 seconds (**?** shows it again), fits on two lines instead of
  running under the clock, and lists the new keys. Bold text always has its own colour, so it isn't drawn blue in
  Konsole.
- **Fixed** after trying everything the "wrong" way: a crash when opening the new menu with nothing hidden yet; the
  colour box in the live view now handles Esc, Backspace and non-English letters; `petaltime updates maybe`,
  `petaltime update --whatever`, an empty colour and `petaltime live` without a terminal say what's wrong instead of
  doing something else; `petaltime dashboard` says where the dashboard is when there's no desktop to open it on;
  `grey`, `petal`, `violet` and a few more colour names work; Ctrl+C or Ctrl+D at `petaltime reset`'s question
  means no instead of a Python error; the tracker no longer waits forever for a request that stops halfway; and in
  Firefox-type browsers, sorting commands by date (or the minute's refresh) no longer scrolls the page up.

## 3.6.0

- **Parts of the system are no longer listed as apps.** Things like "Pipewire" (the sound system) and "Add Bluetooth
  Device" showed up next to real apps. Now the desktop, panels, app launchers, lock screens, password prompts, pop-up
  wizards, the Windows taskbar and Start menu and the sound system are left out, on Windows and on every Linux desktop.
  Time with them in front still counts in your total. Apps you really use stay listed: file managers, terminals,
  image viewers, System Settings, System Monitor, Task Manager...
  The full list is [`src/system-apps.conf`](https://github.com/fugaiii/petaltime/blob/main/src/system-apps.conf).
  Missing something? Please open an issue.
- **Your earlier days are tidied too:** entries like these are taken out of your history once.
- **Notification sounds no longer count** as time in an app (Linux), and neither does sound that an equalizer or
  virtual mixer only passes along.
- **File Explorer counts as "File Explorer" (Windows).** Before, it was hidden together with the taskbar. Task Manager
  counts now too, like System Monitor on Linux.
- **Sound from apps built on WebView2 (Windows)**, like Widgets or the new Outlook and Teams, is counted for that app instead
  of "Microsoft Edge WebView2".
- **Even gaps in the chart.** Some bars looked closer together than others. Every gap is now exactly the same, at any screen
  scaling and zoom.
- **`apps.conf`:** `[hidden]` takes `*` (for example `my-launcher*`), and `-name` lists a built-in system part as an app
  after all (for example `-spectacle`). The long list older versions copied into `[hidden]` is taken out, keeping
  anything you added yourself.
- **Fixed (Windows):** an `apps.conf` saved in an older text format (by old versions of Notepad, for example) could stop
  Petaltime from starting. Now its rules just work.

## 3.5.1

- **Packages for 32-bit PCs (Linux):** there's now an i386 `.deb` (Debian and systems based on it) and `.apk` (Alpine).
  The install steps are the same as for other computers.
- **No more notice in `apt update` (Linux):** on 64-bit PCs that also use 32-bit packages (for Steam, for example), apt said
  that Petaltime's package source "doesn't support architecture 'i386'". Now it does.

## 3.5.0

- **The Firefox extension is now signed by Mozilla.** Regular Firefox keeps it after a restart, and you no longer have to
  change anything in `about:config`.
- **Add it with one click:** open the dashboard in Firefox, Zen, LibreWolf, Floorp or Waterfox, click **Get the extension** →
  **Firefox type** → **Add to this browser**. From now on your browser also updates the extension by itself.
- **Already have the extension?** It keeps working. To get the signed one, open http://127.0.0.1:7777/petaltime-firefox.xpi
  in that browser once.
- The signed extension needs Firefox 140 or newer (or a browser based on it).

## 3.4.0

- **Only the browser extension you need (Linux):** Petaltime now asks whether you use a Firefox-type or a Chrome-type
  browser, and gets you that extension only. `install.sh` asks in the terminal; after installing a package, a small
  terminal window asks once. To choose again, type `petaltime browser`.
- **The same on Windows:** the dashboard asks which browser you use the first time. To choose again, right-click the tray
  icon → **Get the browser extension**.
- **Petaltime notices when the extension is missing.** "Websites with sound" then says so, on the dashboard and in the
  terminal, with a button (in the terminal: click it or press **e**) that gets the right extension ready and shows the
  steps. The dashboard also tells you as soon as the extension works.
- **Full hours are full hours:** short breaks of up to 30 seconds (switching windows, a panel, the desktop) now count in
  your total and in the chart, so an hour at the computer no longer shows as 59 minutes. This also fixes earlier days.
- **Smoother scrolling** on the dashboard with a mouse wheel: it speeds up and slows down gently instead of jumping off.
- Buttons that sit in a row (Today, Yesterday..., Longest, Latest...) get a soft outline when you point at them.
- The **Petaltime** name at the top of the dashboard is now a button that opens Petaltime's GitHub page.
- The round colour button is no longer squashed in narrow windows.
- Installer: it no longer needs `zip`, or `make` on GNOME and X11 (where it was used but never checked for). On systems
  without systemd, running it a second time no longer gets stuck.

## 3.3.2

- **Clearer package names** (Linux): a downloaded package now shows up in your software centre with its full version and author, like "petaltime_v3-3-2-by-fugaiii", instead of "petaltime_3".
- Shorter release pages: the list explaining every file is now in the README.
- New screenshots in the README, also of the terminal view.

## 3.3.1

- **The dashboard is faster:** the effects need much less work, and fades and scrolling are quicker.
- The light that follows your cursor is now white, smaller and softer.
- Choosing a command to copy follows the arrow keys about twice as fast.
- The chart's popup has a small animation, and no longer appears while you sweep the mouse across the bars.

## 3.3.0

- **Copy a command** (Linux): press **Copy a command** on the dashboard and click one, or use the arrow keys and Enter. In the terminal, press **y**.
- The dashboard has a soft light that follows your cursor, smooth scrolling, and things that fade in as you scroll.
- "Spent in commands" and "commands run" are shown for every period, in the terminal too (Linux).
- No more popup on the chart for hours and days with nothing in them.

## 3.2.7

- **Latest commands in columns** (Linux): each day is its own block, side by side when the window is wide enough.
- All the latest commands of a week fit now (up to about 200, always whole days).
- The dashboard's tabs no longer run off the side in narrow windows.

## 3.2.6

- The dashboard no longer flashes pink before showing the colours you chose.

## 3.2.5

- Sorted by "Latest", commands are listed day by day, and the number of runs is counted for each day instead of the whole week or month (Linux).

## 3.2.4

- **A new icon** with a cherry blossom. It's also shown in the browser tab now.

## 3.2.3

- **Sort your commands** by longest, latest or most run, on the dashboard and in the terminal (Linux).
- Petaltime checks for a new version right after it starts, and tries again soon if you're offline.

## 3.2.2

- **Steam games always show their real name** instead of "Steam_app_" and a number. Games saved under the old name are corrected (Linux).
- Update messages always lead to the newest version, even if you skipped a few.
- A **Copy command** button for the update command (Linux).

## 3.2.1

- **A 32-bit Windows app**, for old computers.
- Clearer file names and order on the release page.

## 3.2.0

- **Linux packages:** install Petaltime with apt, dnf, zypper or apk, and it updates with the rest of your system.
- `petaltime setup` sets Petaltime up for you again if something is missing (Linux).

## 3.1.1

- Fixed the bars in "By day" in the terminal: only the biggest day reaches the end now (Linux).

## 3.1.0

- **Games no longer count while you're away:** when the screen is locked, or after 15 minutes without keyboard or mouse, sound from games and similar apps stops counting. Music, videos, calls and browsers keep counting.
- You can choose which apps keep counting, in the new `[listen]` part of `apps.conf`.

## 3.0.0

- **Screentime is now called Petaltime.** Your tracked time and settings move over by themselves, and on Linux the old `screentime` command keeps working.
- A shorter command: `petal` (Linux).
- Windows: started from the source code, it now runs in the background instead of keeping a terminal window open.

## 2.3.0

- **Linux tells you about new versions too**, and can update itself: click **Update now** or run `screentime update`.
- `screentime updates off` turns the check off.

## 2.2.0

- **Windows tells you when there's a new version**, with a notification, a tray menu item and a banner on the dashboard. You can turn it off in the tray menu.

## 2.1.2

- Stray characters from mistyped keys are removed from your commands (Linux).
- The `screentime` command works right after installing, without logging out first (Linux).
- The uninstaller removes everything, or keeps your data if you ask it to (Linux).
- The installer puts the Firefox extension in your Downloads folder, where it's easy to find (Linux).

## 2.1.1

- **Smoother and more accurate:** checking for sound no longer pauses the rest of the tracker.
- Many small fixes, for example quick tab clicks on the dashboard showing the wrong period.

## 2.1.0

- **Choose your own colours**, on the dashboard or in the terminal. Both use the same ones.
- The dashboard's tabs stay on screen while you scroll.

## 2.0.0

- **The first public version.** It counts the apps you use, apps and websites that play sound, Zoom meetings and, on Linux, terminal commands.
- Works on Linux (KDE, GNOME, Sway, Hyprland, niri, X11) and Windows.
- A web dashboard, a live view in the terminal (Linux), and an extension for Firefox- and Chrome-based browsers.
