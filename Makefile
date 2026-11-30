# Builds the idle helper and the Zen extension package.  Run: make
PROTO := /usr/share/wayland-protocols/staging/ext-idle-notify/ext-idle-notify-v1.xml

all: idle/screentime-idle screentime-zen.xpi

idle/ext-idle-notify-v1-client-protocol.h: $(PROTO)
	wayland-scanner client-header $< $@
idle/ext-idle-notify-v1-protocol.c: $(PROTO)
	wayland-scanner private-code $< $@
idle/screentime-idle: idle/screentime-idle.c idle/ext-idle-notify-v1-client-protocol.h idle/ext-idle-notify-v1-protocol.c
	gcc -O2 -Wall -Iidle -o $@ idle/screentime-idle.c idle/ext-idle-notify-v1-protocol.c $$(pkg-config --cflags --libs wayland-client)

# -FS keeps the archive exactly in sync with the listed files
screentime-zen.xpi: zen-extension/manifest.json zen-extension/background.js
	zip -q -j -FS $@ $^

.PHONY: all
