// screentime: tells the screentime daemon which window is focused, which windows are open,
// and whether a Zoom meeting window is open. Loaded by the daemon at startup.
// Works on Plasma 6 (windowList/activeWindow) and Plasma 5 (clientList/activeClient).
const SVC = "io.github.fugaiii.Screentime", PATH = "/io/github/fugaiii/Screentime", IFACE = SVC;
const plasma6 = typeof workspace.windowList === "function";
const windows = () => plasma6 ? workspace.windowList() : workspace.clientList();
const active = () => plasma6 ? workspace.activeWindow : workspace.activeClient;

function report() {
    const w = active();
    const open = new Set();
    let zoomMeeting = false;
    for (const x of windows()) {
        if (x.minimized) continue;
        if (x.resourceClass) open.add(String(x.resourceClass));
        if (x.desktopFileName) open.add(String(x.desktopFileName));
        if (/zoom/i.test(String(x.resourceClass)) && /meeting/i.test(String(x.caption))) zoomMeeting = true;
    }
    callDBus(SVC, PATH, IFACE, "Window",
        w ? String(w.resourceClass || "") : "",
        w ? String(w.desktopFileName || "") : "",
        zoomMeeting,
        Array.from(open).join("\n"),
        w ? Number(w.pid || 0) : 0);
}

function watch(w) {
    if (!w) return;
    w.minimizedChanged.connect(report);
    w.captionChanged.connect(report);
}

(plasma6 ? workspace.windowActivated : workspace.clientActivated).connect(report);
(plasma6 ? workspace.windowAdded : workspace.clientAdded).connect(function (w) { watch(w); report(); });
(plasma6 ? workspace.windowRemoved : workspace.clientRemoved).connect(report);
windows().forEach(watch);
report();
