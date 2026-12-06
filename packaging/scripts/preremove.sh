#!/bin/sh
# Before the Petaltime package is removed (not before an upgrade: deb says "upgrade", rpm says 1).
case "${1:-remove}" in
    remove|purge|0) ;;
    *) exit 0 ;;
esac
if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
    systemctl --global disable petaltimed.service >/dev/null 2>&1 || true
    for uid in $(loginctl list-users --no-legend 2>/dev/null | awk '{print $1}'); do
        [ "$uid" -ge 1000 ] 2>/dev/null || continue
        user=$(id -nu "$uid" 2>/dev/null) || continue
        systemctl --user -M "$user@" stop petaltimed.service >/dev/null 2>&1 || true
    done
fi
exit 0
