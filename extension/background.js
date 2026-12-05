// Screentime: tells your local screentime app which websites are making sound
// (any tab, focused or not; muted tabs don't count). Nothing leaves this computer:
// the only address it talks to is 127.0.0.1 (your own machine).
const api = globalThis.browser ?? globalThis.chrome;
const BROWSER = globalThis.browser?.runtime?.getBrowserInfo ? "firefox" : "chromium";
const ENDPOINT = "http://127.0.0.1:7777/api/web";

function siteOf(url) {
  try {
    const u = new URL(url);
    if (u.protocol !== "http:" && u.protocol !== "https:") return null;
    return u.hostname.replace(/^www\./, "");
  } catch (e) {
    return null;
  }
}

async function report() {
  try {
    const tabs = await api.tabs.query({ audible: true });
    const sites = [...new Set(
      tabs.filter(t => !(t.mutedInfo && t.mutedInfo.muted)).map(t => siteOf(t.url)).filter(Boolean)
    )];
    await fetch(ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Screentime": "1" },
      body: JSON.stringify({ sites, browser: BROWSER }),
    });
  } catch (e) {
    // The screentime app isn't running right now; try again next time.
  }
}

// Report right away when a tab starts/stops playing or is muted/closed...
api.tabs.onUpdated.addListener((id, change) => {
  if ("audible" in change || "mutedInfo" in change || "url" in change) report();
});
api.tabs.onRemoved.addListener(report);
// ...and every few seconds anyway. (Chromium may pause this script when idle;
// the alarm wakes it at least every 30 seconds.)
api.alarms.create("screentime", { periodInMinutes: 0.5 });
api.alarms.onAlarm.addListener(report);
setInterval(report, 5000);
report();
