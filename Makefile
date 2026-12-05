# Builds the Wayland idle helper and the browser extension packages.  Run: make
# (install.sh runs this for you.)
IDLE    := linux/idle
PROTO   := $(IDLE)/ext-idle-notify-v1.xml
VERSION := $(shell sed -n 's/^VERSION = "\(.*\)"/\1/p' src/core.py)

all: idle extensions

idle: $(IDLE)/screentime-idle

$(IDLE)/ext-idle-notify-v1-client-protocol.h: $(PROTO)
	wayland-scanner client-header $< $@
$(IDLE)/ext-idle-notify-v1-protocol.c: $(PROTO)
	wayland-scanner private-code $< $@
$(IDLE)/screentime-idle: $(IDLE)/screentime-idle.c $(IDLE)/ext-idle-notify-v1-client-protocol.h $(IDLE)/ext-idle-notify-v1-protocol.c
	$(CC) -O2 -Wall -I$(IDLE) -o $@ $(IDLE)/screentime-idle.c $(IDLE)/ext-idle-notify-v1-protocol.c $$(pkg-config --cflags --libs wayland-client)

# Firefox-family (Firefox, Zen, LibreWolf, Floorp...) and Chromium-family (Chrome, Brave, Edge...)
extensions: dist/screentime-firefox.xpi dist/screentime-chromium.zip

dist/screentime-firefox.xpi: extension/manifest.firefox.json extension/background.js extension/icon.png
	@mkdir -p dist/firefox && rm -f dist/firefox/*
	cp extension/background.js extension/icon.png dist/firefox/
	sed 's/"version": "[^"]*"/"version": "$(VERSION)"/' extension/manifest.firefox.json > dist/firefox/manifest.json
	cd dist/firefox && zip -q -X -FS ../screentime-firefox.xpi manifest.json background.js icon.png

dist/screentime-chromium.zip: extension/manifest.chromium.json extension/background.js extension/icon.png
	@mkdir -p dist/chromium && rm -f dist/chromium/*
	cp extension/background.js extension/icon.png dist/chromium/
	sed 's/"version": "[^"]*"/"version": "$(VERSION)"/' extension/manifest.chromium.json > dist/chromium/manifest.json
	cd dist/chromium && zip -q -X -FS ../screentime-chromium.zip manifest.json background.js icon.png

test:
	python3 -m unittest discover -s tests -v

.PHONY: all idle extensions test
