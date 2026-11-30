# screentime

Personal screen-time tracker for KDE Plasma (Wayland).

**What counts:** the focused app (until 5 min without keyboard/mouse input), anything playing sound
(Zen tabs by website, via the extension), Zoom meetings (no timeout), and "always" apps from
`config/apps.conf` while you're at the computer. Overlaps count once. Bash commands are timed too.
Data is kept for this month and last month.

## Use
- `screentime` — live full-screen view (clickable tabs, `?` for keys)
- `screentime today|yesterday|week|last-week|month|last-month` — print a report
- `screentime reset today|week|month`
- Dashboard: http://127.0.0.1:7777

## Files
| File | Purpose |
|---|---|
| `screentimed.py` | background tracker + dashboard server (systemd user service `screentimed`) |
| `store.py` | database, ranges, totals, retention |
| `screentime_cli.py` / `screentime_live.py` | the `screentime` command / live view |
| `dashboard.html` | web dashboard |
| `kwin-script.js` | reports focused/open windows from KWin |
| `hook.bash` | command timing, sourced from `~/.bashrc` |
| `idle/` | Wayland idle detector (C) |
| `zen-extension/` | Zen extension reporting audible tabs |
| `config/apps.conf` | hidden / always-count apps (linked from `~/.config/screentime/`) |
| `systemd/screentimed.service` | service file (linked from `~/.config/systemd/user/`) |

Data: `~/.local/share/screentime/screentime.db`. Build the idle helper and `.xpi`: `make`.
After editing Python files: `systemctl --user restart screentimed`.
