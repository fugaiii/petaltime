#!/usr/bin/env bash
# Removes Screentime from this computer. Your tracked data is kept unless you add --purge.
#   ./uninstall.sh           remove the app, keep data and settings
#   ./uninstall.sh --purge   also delete all tracked data and your apps.conf
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PURGE=0; [[ ${1:-} == --purge ]] && PURGE=1
CONF="${XDG_CONFIG_HOME:-$HOME/.config}"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"

systemctl --user disable --now screentimed.service 2>/dev/null
rm -f "$CONF/systemd/user/screentimed.service" "$CONF/autostart/screentimed.desktop"
systemctl --user daemon-reload 2>/dev/null
pkill -f "$DIR/src/screentimed.py" 2>/dev/null
echo "✓ tracker stopped and removed from autostart"

[[ $(readlink -f "$HOME/.local/bin/screentime" 2>/dev/null) == "$DIR/src/screentime_cli.py" ]] && rm -f "$HOME/.local/bin/screentime"
echo "✓ screentime command removed"

for f in "$HOME/.bashrc" "$HOME/.zshrc"; do
    [[ -f $f ]] && sed -i -e '/# >>> screentime >>>/,/# <<< screentime <<</d' -e '/# >>> screentime path >>>/,/# <<< screentime path <<</d' "$f"
done
rm -f "$CONF/fish/conf.d/screentime.fish" "$CONF/fish/conf.d/screentime-path.fish"
echo "✓ shell hooks removed (open a new terminal)"

UUID="screentime@fugaiii.github.io"
if [[ -d $DATA/gnome-shell/extensions/$UUID ]]; then
    gnome-extensions disable "$UUID" 2>/dev/null
    rm -rf "$DATA/gnome-shell/extensions/$UUID"
    echo "✓ GNOME extension removed"
fi

if [[ $PURGE == 1 ]]; then
    rm -rf "$DATA/screentime" "$CONF/screentime"
    echo "✓ tracked data and settings deleted"
else
    echo "  Kept your data ($DATA/screentime) and settings ($CONF/screentime). Use --purge to delete them."
fi
echo "  Remove the browser extension from your browser's add-ons page, and delete this folder if you like."
