# Builds dist\petaltime.exe (one file, no console window). Run from the repo folder:
#   pip install -r windows\requirements.txt
#   windows\build.ps1
$ErrorActionPreference = "Stop"
python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name petaltime --icon windows/petaltime.ico `
    --paths src `
    --add-data "src/dashboard.html;." `
    --add-data "src/OFL-GoogleSans.txt;." `
    --add-data "src/apps.default.conf;." `
    --add-data "src/system-apps.conf;." `
    --add-data "src/kinds.conf;." `
    --add-data "assets/icon-small.png;." `
    --add-data "extension;extension" `
    --hidden-import pystray._win32 `
    --collect-submodules pycaw `
    src/petaltime_windows.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Get-Item dist/petaltime.exe
