/* screentime-idle: prints "idle" / "active" when the user has had no
 * keyboard/mouse input for N seconds (default 300). Uses the Wayland
 * ext-idle-notify-v1 protocol, which KWin supports. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wayland-client.h>
#include "ext-idle-notify-v1-client-protocol.h"

static struct wl_seat *seat;
static struct ext_idle_notifier_v1 *notifier;
static uint32_t notifier_ver;

static void on_global(void *data, struct wl_registry *reg, uint32_t name,
                      const char *iface, uint32_t ver) {
    if (!strcmp(iface, wl_seat_interface.name) && !seat) {
        seat = wl_registry_bind(reg, name, &wl_seat_interface, 1);
    } else if (!strcmp(iface, ext_idle_notifier_v1_interface.name)) {
        notifier_ver = ver < 2 ? ver : 2;
        notifier = wl_registry_bind(reg, name, &ext_idle_notifier_v1_interface, notifier_ver);
    }
}
static void on_global_remove(void *data, struct wl_registry *reg, uint32_t name) {}
static const struct wl_registry_listener reg_listener = { on_global, on_global_remove };

static void on_idled(void *data, struct ext_idle_notification_v1 *n) { puts("idle"); fflush(stdout); }
static void on_resumed(void *data, struct ext_idle_notification_v1 *n) { puts("active"); fflush(stdout); }
static const struct ext_idle_notification_v1_listener idle_listener = { on_idled, on_resumed };

int main(int argc, char **argv) {
    uint32_t ms = (argc > 1 ? (uint32_t)atoi(argv[1]) : 300) * 1000;
    struct wl_display *dpy = wl_display_connect(NULL);
    if (!dpy) { fprintf(stderr, "screentime-idle: cannot connect to Wayland\n"); return 1; }
    struct wl_registry *reg = wl_display_get_registry(dpy);
    wl_registry_add_listener(reg, &reg_listener, NULL);
    wl_display_roundtrip(dpy);
    if (!seat || !notifier) { fprintf(stderr, "screentime-idle: compositor lacks ext-idle-notify-v1\n"); return 1; }
    /* v2 "input idle" ignores idle inhibitors (e.g. a video keeping the screen on),
     * so it reflects real keyboard/mouse activity. */
    struct ext_idle_notification_v1 *n = notifier_ver >= 2
        ? ext_idle_notifier_v1_get_input_idle_notification(notifier, ms, seat)
        : ext_idle_notifier_v1_get_idle_notification(notifier, ms, seat);
    ext_idle_notification_v1_add_listener(n, &idle_listener, NULL);
    fprintf(stderr, "screentime-idle: using ext-idle-notify v%u, timeout %us\n", notifier_ver, ms / 1000);
    while (wl_display_dispatch(dpy) != -1) {}
    return 0;
}
