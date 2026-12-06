## Downloads

| File | What it is |
|---|---|
| **Petaltime-…-windows.exe** | The Windows app. Download, double-click, done. It lives in the tray (near the clock) and opens the dashboard in your browser. |
| **petaltime-firefox.xpi** | Browser extension for Firefox-based browsers (Zen, LibreWolf, Floorp, Firefox Developer/Nightly/ESR) so websites with sound are counted. |
| **petaltime-chromium.zip** | The same extension for Chrome, Brave, Edge, Vivaldi, Opera. |
| **petaltime_…_amd64.deb** / **_arm64.deb** | Linux package for Debian, Ubuntu, Linux Mint, Pop!_OS. |
| **petaltime-….x86_64.rpm** / **.aarch64.rpm** | Linux package for Fedora and openSUSE. |
| **petaltime_…_x86_64.apk** / **_aarch64.apk** | Linux package for Alpine. |

**Source code (zip / tar.gz)** at the bottom are added by GitHub automatically. You don't need them: on Windows, take the **.exe**.

**Linux:** the easiest way is to [add Petaltime's package source](https://github.com/fugaiii/petaltime#install-with-a-package) (apt, dnf, zypper or apk): then it updates with the rest of your system. The package files above are for installing by hand (amd64/x86_64 for normal PCs, arm64/aarch64 for ARM computers like the Raspberry Pi); installed that way, they don't update by themselves.

**Windows warning:** the app isn't code-signed, so Windows SmartScreen may say *"Windows protected your PC"*. Click **More info → Run anyway**. All the code is in this repository and the .exe is built by GitHub Actions from it.

See the [README](https://github.com/fugaiii/petaltime#readme) for full instructions.
