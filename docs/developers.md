# For developers

```
src/          the tracker (core.py, store.py, recap.py, webext.py), Linux daemon (petaltimed.py), Windows app (petaltime_windows.py),
              terminal command + live view, dashboard.html, default apps.conf, system-apps.conf,
              kinds.conf
linux/        KWin script, GNOME Shell extensions, Wayland idle helper (C), shell hooks, systemd unit
packaging/    .deb/.rpm/.apk (nfpm), the AUR PKGBUILD, the package repositories' build script and start page
extension/    the browser extension (one script, Firefox and Chromium manifests)
windows/      Windows build script, requirements, icon
tests/        unit tests, Linux desktop integration tests, shell hook tests
assets/       icon, screenshots, and scripts that make them from demo data
```

- Run the tests: `make test`.
- **Parts of the system that aren't apps** are listed in `src/system-apps.conf`, per system (`[linux]`, `[windows]`), plus
  `[sound]` for programs that only pass other apps' sound along. Time with one of them focused is saved as kind `system`
  (in the total, never listed). The KWin script, the GNOME extensions and the X11 backend also report the desktop,
  docks, splash screens and notifications as `desktop-shell`, whatever draws them; Windows reports the taskbar, desktop
  and explorer.exe's other windows as `windows-shell`, and File Explorer windows as `file-explorer`. Sound from PipeWire
  loopbacks and filters (`node.link-group`) and event sounds (`media.role` event, notification...) never counts.
  When a name that older versions saved changes meaning, add it to `OLD_SYSTEM_WINDOWS`/`OLD_SYSTEM_SOUNDS` in core.py
  and raise `SYSTEM_CLEANUP`.
- Changed the browser extension? Raise `version` in `extension/manifest.firefox.json` and run `extension/sign.sh`, which has
  Mozilla sign it (needs your own Mozilla API keys), then commit `extension/petaltime-firefox.xpi`. A test checks this.
- The icon is drawn in `assets/icon.svg` (and `assets/icon-small.svg`, a simpler one for browser tabs and the tray).
  After changing it, run `python3 assets/make_icons.py` (needs Playwright) to make all the icon files
  and the banner at the top of the README (`assets/banner.png`, also GitHub's social preview).
- The screenshots are made from demo data. After changing how the dashboard or the terminal view looks, run
  `python3 assets/make_screenshots.py` (needs Playwright and the JetBrains Mono font) to make them all again.
- The dashboard is one file, `src/dashboard.html`, with everything in it. Its font (Google Sans, the Latin and Cyrillic
  letters only) is at the end of the file; the licence is `src/OFL-GoogleSans.txt` and ships with every package.
- Try the dashboard with made-up data: `python3 assets/demo.py`, then open http://127.0.0.1:47777. With `--long` there's
  more than a year of it, for recaps. `python3 assets/demo.py --long --live` opens the terminal's live view with it.
- Build the Windows app (on Windows): `pip install -r windows\requirements.txt`, then `windows\build.ps1` → `dist\petaltime.exe`.
- Debug logging of web requests: run the tracker with `PETALTIME_DEBUG=1`.
- Build a package: `packaging/build.sh deb` (or `rpm`, `apk`) → `dist/packages/`. Needs [nfpm](https://nfpm.goreleaser.com).
  `make install DESTDIR=… PACKAGED=deb` makes the same file tree the packages contain.
- Every push runs the checks in `.github/workflows/ci.yml` (Linux desktops, five distros, the packages on six, Windows).
  Before a release, describe what's new in `CHANGELOG.md` (it goes to the top of the release page).
  Pushing a tag like `v2.0.1` builds the Windows app, the extensions and the Linux packages, publishes a release,
  updates the package sources at https://fugaiii.github.io/petaltime/ (GitHub Pages), and the AUR package once
  an `AUR_SSH_KEY` secret is set (the AUR isn't taking new accounts right now).
