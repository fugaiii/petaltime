// Petaltime for GNOME 45+: tells the petaltime daemon which window is focused and which
// windows are open. GNOME doesn't let other programs see this on Wayland, hence the extension.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const BUS = 'io.github.fugaiii.Screentime', PATH = '/io/github/fugaiii/Screentime';

export default class PetaltimeExtension extends Extension {
    enable() {
        this._watched = new Map();
        this._handlers = [
            global.display.connect('notify::focus-window', () => this._report()),
            global.display.connect('window-created', (_d, w) => { this._watch(w); this._report(); }),
        ];
        for (const actor of global.get_window_actors())
            this._watch(actor.meta_window);
        // Report again whenever the daemon (re)starts.
        this._nameWatch = Gio.bus_watch_name(Gio.BusType.SESSION, BUS, Gio.BusNameWatcherFlags.NONE,
            () => this._report(), null);
        this._report();
    }

    disable() {
        for (const id of this._handlers) global.display.disconnect(id);
        for (const [w, ids] of this._watched) for (const id of ids) w.disconnect(id);
        Gio.bus_unwatch_name(this._nameWatch);
        this._watched = null;
        this._handlers = null;
    }

    _watch(w) {
        if (!w || this._watched.has(w)) return;
        this._watched.set(w, [
            w.connect('notify::minimized', () => this._report()),
            w.connect('notify::title', () => this._report()),
            // (On Wayland an app says who it is just after its window appears: report again then.)
            w.connect('notify::wm-class', () => this._report()),
            w.connect('notify::gtk-application-id', () => this._report()),
            w.connect('unmanaged', () => {
                this._watched?.delete(w);
                this._report();
            }),
        ]);
    }

    _report() {
        const tracker = Shell.WindowTracker.get_default();
        const appId = w => {
            const app = tracker.get_window_app(w);
            return app?.get_id() ? app.get_id().replace(/\.desktop$/, '') : '';
        };
        const open = new Set();
        let zoom = false;
        for (const actor of global.get_window_actors()) {
            const w = actor.meta_window;
            if (!w || w.minimized || w.skip_taskbar) continue;
            for (const id of [w.get_wm_class(), appId(w)]) if (id) open.add(id);
            if (/zoom/i.test(w.get_wm_class() ?? '') && /meeting/i.test(w.get_title() ?? '')) zoom = true;
        }
        const f = global.display.focus_window;
        // Not apps: the desktop (e.g. desktop icons), docks, splash screens, notifications, and nothing
        // focused at all (an empty workspace, the overview). Reported as "desktop-shell" (see system-apps.conf):
        // in the total, since you're at the computer, but not listed as an app.
        const shell = !f || [Meta.WindowType.DESKTOP, Meta.WindowType.DOCK, Meta.WindowType.SPLASHSCREEN,
            Meta.WindowType.NOTIFICATION].includes(f.get_window_type());
        Gio.DBus.session.call(BUS, PATH, BUS, 'Window',
            new GLib.Variant('(ssbsu)', [
                shell ? 'desktop-shell' : f.get_wm_class() ?? '', shell ? '' : appId(f), zoom, [...open].join('\n'), !shell && f.get_pid() > 0 ? f.get_pid() : 0,
            ]),
            null, Gio.DBusCallFlags.NO_AUTO_START, 1000, null, null);
    }
}
