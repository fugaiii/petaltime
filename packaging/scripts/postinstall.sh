#!/bin/sh
# After the Petaltime package is installed or upgraded.
# Starts the tracker at login for everyone (systemd), and right away for people who are logged in.
# The tracker sets itself up for each person the first time it runs (settings, shell hooks...),
# and restarts itself into the new version after an upgrade.
if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
    systemctl --global enable petaltimed.service >/dev/null 2>&1 || true
    for uid in $(loginctl list-users --no-legend 2>/dev/null | awk '{print $1}'); do
        [ "$uid" -ge 1000 ] 2>/dev/null || continue
        user=$(id -nu "$uid" 2>/dev/null) || continue
        systemctl --user -M "$user@" daemon-reload >/dev/null 2>&1 || true
        systemctl --user -M "$user@" start petaltimed.service >/dev/null 2>&1 || true
    done
fi
echo "Petaltime is installed. It starts by itself when you log in."
echo "To see your screen time: open http://127.0.0.1:7777 or type  petaltime  in a terminal."
echo "To get the extension for your browser (websites with sound), type  petaltime browser"
exit 0
