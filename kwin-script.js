// screentime: tells the screentime daemon which window is focused, which windows
// are open, and whether a Zoom meeting window is open. Loaded by the daemon at startup.
const SVC = "org.screentime.Daemon", PATH = "/org/screentime/Daemon", IFACE = "org.screentime.Daemon";

function report() {
    const w = workspace.activeWindow;
    const open = new Set();
    let zoomMeeting = false;
    for (const x of workspace.windowList()) {
        if (x.minimized) continue;
        if (x.resourceClass) open.add(String(x.resourceClass));
        if (x.desktopFileName) open.add(String(x.desktopFileName));
        if (/zoom/i.test(String(x.resourceClass)) && /meeting/i.test(String(x.caption))) zoomMeeting = true;
    }
    callDBus(SVC, PATH, IFACE, "Window",
        w ? String(w.resourceClass || "") : "",
        w ? String(w.desktopFileName || "") : "",
        zoomMeeting,
        [...open].join("\n"),
        w ? Number(w.pid || 0) : 0);
}

function watch(w) {
    if (!w) return;
    w.minimizedChanged.connect(report);
    w.captionChanged.connect(report);
}

workspace.windowActivated.connect(report);
workspace.windowAdded.connect(w => { watch(w); report(); });
workspace.windowRemoved.connect(report);
workspace.windowList().forEach(watch);
report();
