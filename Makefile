# Builds the Wayland idle helper and the browser extension packages.  Run: make
# (install.sh runs this for you.)
IDLE    := linux/idle
PROTO   := $(IDLE)/ext-idle-notify-v1.xml
VERSION := $(shell sed -n 's/^VERSION = "\(.*\)"/\1/p' src/core.py)

all: idle extensions

idle: $(IDLE)/petaltime-idle

$(IDLE)/ext-idle-notify-v1-client-protocol.h: $(PROTO)
	wayland-scanner client-header $< $@
$(IDLE)/ext-idle-notify-v1-protocol.c: $(PROTO)
	wayland-scanner private-code $< $@
$(IDLE)/petaltime-idle: $(IDLE)/petaltime-idle.c $(IDLE)/ext-idle-notify-v1-client-protocol.h $(IDLE)/ext-idle-notify-v1-protocol.c
	$(CC) -O2 -Wall $(CFLAGS) $(LDFLAGS) -I$(IDLE) -o $@ $(IDLE)/petaltime-idle.c $(IDLE)/ext-idle-notify-v1-protocol.c $$(pkg-config --cflags --libs wayland-client)

# Firefox-family (Firefox, Zen, LibreWolf, Floorp...) and Chromium-family (Chrome, Brave, Edge...)
extensions: dist/petaltime-firefox.xpi dist/petaltime-chromium.zip

dist/petaltime-firefox.xpi: extension/manifest.firefox.json extension/background.js extension/icon.png
	@mkdir -p dist/firefox && rm -f dist/firefox/*
	cp extension/background.js extension/icon.png dist/firefox/
	sed 's/"version": "[^"]*"/"version": "$(VERSION)"/' extension/manifest.firefox.json > dist/firefox/manifest.json
	cd dist/firefox && zip -q -X -FS ../petaltime-firefox.xpi manifest.json background.js icon.png

dist/petaltime-chromium.zip: extension/manifest.chromium.json extension/background.js extension/icon.png
	@mkdir -p dist/chromium && rm -f dist/chromium/*
	cp extension/background.js extension/icon.png dist/chromium/
	sed 's/"version": "[^"]*"/"version": "$(VERSION)"/' extension/manifest.chromium.json > dist/chromium/manifest.json
	cd dist/chromium && zip -q -X -FS ../petaltime-chromium.zip manifest.json background.js icon.png

# Puts a ready-to-run copy into $(DESTDIR)$(PREFIX) for .deb/.rpm/.apk/AUR packages (packaging/).
# PACKAGED names the package type (deb, rpm, apk, arch): it's how Petaltime knows it was installed
# by a package manager (it then sets itself up per person and tells you to update with that tool).
PREFIX   ?= /usr
PACKAGED ?= deb
APPDIR   := $(PREFIX)/lib/petaltime
install: idle extensions
	install -d $(DESTDIR)$(APPDIR)/src $(DESTDIR)$(APPDIR)/linux/idle $(DESTDIR)$(APPDIR)/linux/shell \
	           $(DESTDIR)$(APPDIR)/linux/gnome-extension $(DESTDIR)$(APPDIR)/linux/gnome-extension-legacy \
	           $(DESTDIR)$(APPDIR)/assets $(DESTDIR)$(APPDIR)/dist/chromium $(DESTDIR)$(PREFIX)/bin
	install -m644 src/core.py src/webext.py src/store.py src/petaltime_live.py src/dashboard.html src/apps.default.conf $(DESTDIR)$(APPDIR)/src/
	install -m755 src/petaltime_cli.py src/petaltimed.py $(DESTDIR)$(APPDIR)/src/
	install -m755 $(IDLE)/petaltime-idle $(DESTDIR)$(APPDIR)/linux/idle/
	install -m644 linux/kwin-script.js $(DESTDIR)$(APPDIR)/linux/
	install -m644 linux/shell/hook.bash linux/shell/hook.zsh linux/shell/hook.fish $(DESTDIR)$(APPDIR)/linux/shell/
	install -m644 linux/gnome-extension/* $(DESTDIR)$(APPDIR)/linux/gnome-extension/
	install -m644 linux/gnome-extension-legacy/* $(DESTDIR)$(APPDIR)/linux/gnome-extension-legacy/
	install -m644 assets/icon.png assets/icon-small.png $(DESTDIR)$(APPDIR)/assets/
	install -m644 dist/petaltime-firefox.xpi $(DESTDIR)$(APPDIR)/dist/
	install -m644 dist/chromium/* $(DESTDIR)$(APPDIR)/dist/chromium/
	install -m755 install.sh uninstall.sh $(DESTDIR)$(APPDIR)/
	echo $(PACKAGED) > $(DESTDIR)$(APPDIR)/.packaged
	ln -sf ../lib/petaltime/src/petaltime_cli.py $(DESTDIR)$(PREFIX)/bin/petaltime
	ln -sf ../lib/petaltime/src/petaltime_cli.py $(DESTDIR)$(PREFIX)/bin/petal
	install -Dm644 LICENSE $(DESTDIR)$(PREFIX)/share/licenses/petaltime/LICENSE
ifeq ($(PACKAGED),apk)
	@# Alpine has no systemd: start the tracker from the desktop's autostart instead.
	install -d $(DESTDIR)/etc/xdg/autostart
	printf '[Desktop Entry]\nType=Application\nName=Petaltime tracker\nExec=%s\nNoDisplay=true\nX-GNOME-Autostart-enabled=true\n' \
	    "/usr/bin/python3 $(APPDIR)/src/petaltimed.py" > $(DESTDIR)/etc/xdg/autostart/petaltimed.desktop
else
	install -d $(DESTDIR)$(PREFIX)/lib/systemd/user
	sed -e 's|@PYTHON@|/usr/bin/python3|' -e 's|@DIR@|$(APPDIR)|' -e '/^# Template/d' \
	    linux/petaltimed.service > $(DESTDIR)$(PREFIX)/lib/systemd/user/petaltimed.service
endif

test:
	python3 -m unittest discover -s tests -v

.PHONY: all idle extensions install test
