# Builds dist\screentime.exe (one file, no console window). Run from the repo folder:
#   pip install -r windows\requirements.txt
#   windows\build.ps1
$ErrorActionPreference = "Stop"
python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name screentime --icon windows/screentime.ico `
    --paths src `
    --add-data "src/dashboard.html;." `
    --add-data "src/apps.default.conf;." `
    --add-data "assets/icon.png;." `
    --hidden-import pystray._win32 `
    --collect-submodules pycaw `
    src/screentime_windows.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Get-Item dist/screentime.exe
