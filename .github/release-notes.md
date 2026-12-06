## Downloads

In the same order as the **Assets** list below (GitHub sorts it by name):

| File | What it is |
|---|---|
| **Petaltime-…-windows-x64.exe** | **The Windows app.** Download, double-click, done. It lives in the tray (near the clock) and opens the dashboard in your browser. Works on almost every Windows 10/11 computer. |
| **Petaltime-…-windows-x86.exe** | The same Windows app for old **32-bit** Windows. Only take this one if the x64 one won't start (Settings → System → About shows "32-bit operating system"). |
| **petaltime-chromium.zip** | Browser extension for Chrome, Brave, Edge, Vivaldi, Opera, so websites with sound are counted. |
| **petaltime-firefox.xpi** | The same extension for Firefox-based browsers (Zen, LibreWolf, Floorp, Firefox Developer/Nightly/ESR). |
| **petaltime_…_amd64.apk** | Linux package for Alpine (normal PCs). |
| **petaltime_…_amd64.deb** | Linux package for Debian, Ubuntu, Linux Mint, Pop!_OS (normal PCs). |
| **petaltime_…_amd64.rpm** | Linux package for Fedora and openSUSE (normal PCs). |
| **petaltime_…_arm64.apk** | Alpine, for ARM computers like the Raspberry Pi. |
| **petaltime_…_arm64.deb** | Debian, Ubuntu, Raspberry Pi OS..., for ARM computers. |
| **petaltime_…_arm64.rpm** | Fedora and openSUSE, for ARM computers. |

**Source code (zip / tar.gz)** at the bottom are added by GitHub automatically. You don't need them: on Windows, take the **x64 .exe**.

**Linux:** the easiest way is to [add Petaltime's package source](https://github.com/fugaiii/petaltime#install-with-a-package) (apt, dnf, zypper or apk): then it updates with the rest of your system. The package files above are for installing by hand (amd64 for normal PCs, arm64 for ARM computers like the Raspberry Pi); installed that way, they don't update by themselves.

**Windows warning:** the app isn't code-signed, so Windows SmartScreen may say *"Windows protected your PC"*. Click **More info → Run anyway**. All the code is in this repository and the .exe is built by GitHub Actions from it.

See the [README](https://github.com/fugaiii/petaltime#readme) for full instructions.
