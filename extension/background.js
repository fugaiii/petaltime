// Petaltime: tells your local petaltime app which websites are making sound
// (any tab, focused or not; muted tabs don't count), and when you're in a Google Meet call.
// Nothing leaves this computer: the only address it talks to is 127.0.0.1 (your own machine).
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

// ---- Google Meet
// Calls are often quiet (everyone listening, or working together in silence), and a quiet tab isn't
// "audible". So a meeting's tab (meet.google.com/abc-defg-hij) counts from the first sound it makes
// (that's the call: the waiting room before it has the same address) until the call is over, quiet
// or not. Over: the tab goes to another address or closes, or the call stops using the microphone and
// camera (Firefox says so; in Chrome-type browsers meet.js looks whether the call's live sound and video
// are still in the page). With no way to tell, a call that's been silent for 20 minutes is over.
const MEET_CODE = /^\/([a-z]{3}-[a-z]{4}-[a-z]{3})\/?$/;
const QUIET_END = 20 * 60 * 1000;
const MEET = "meet.google.com";
let meets = {};         // tab id -> {code, since (first sound), heard (last sound), signs (seen a sign of the call), over}
const pageSays = {};    // tab id -> what meet.js last said: is the call's sound or video live in the page?
const saved = api.storage?.session;   // (Chromium stops this script when it's idle: keep the calls there)
const ready = saved ? saved.get("meets").then(r => { meets = r.meets || {}; }, () => {}) : Promise.resolve();

function meetCode(url) {
  try {
    const u = new URL(url);
    return u.hostname === MEET ? (MEET_CODE.exec(u.pathname) || [])[1] || null : null;
  } catch (e) {
    return null;
  }
}

// true: the call is on; false: it's over; null: no way to tell.
function callSign(tab) {
  const share = tab.sharingState;   // (Firefox only)
  const shared = share ? !!(share.microphone || share.camera || share.screen) : null;
  const page = tab.id in pageSays ? pageSays[tab.id] : null;
  if (shared || page) return true;
  return shared === false || page === false ? false : null;
}

function followMeets(tabs, now) {
  const next = {};
  for (const tab of tabs) {
    const code = meetCode(tab.url);
    if (!code) continue;
    let m = meets[tab.id];
    if (!m || m.code !== code) m = { code, since: 0, heard: 0, signs: false, over: false };
    const sign = callSign(tab);
    // (After leaving, a sound on the "you left" page isn't a call: joining again uses the microphone again.)
    if (tab.audible && (!m.over || sign)) {
      m = { ...m, since: m.since || now, heard: now, over: false };
    }
    if (m.since) {
      if (sign) m.signs = true;
      if (m.signs && sign === false) {
        m = { code, since: 0, heard: 0, signs: false, over: true };    // left the call
      } else if (!m.signs && now - m.heard > QUIET_END) {
        m = { code, since: 0, heard: 0, signs: false, over: false };   // (no signs: a long silence ends it)
      }
    }
    next[tab.id] = m;
  }
  meets = next;
}

async function report() {
  try {
    await ready;
    const tabs = await api.tabs.query({});
    followMeets(tabs, Date.now());
    if (saved) saved.set({ meets }).catch(() => {});
    const sites = new Set();
    for (const t of tabs) {
      if (t.audible && !(t.mutedInfo && t.mutedInfo.muted)) {
        const site = siteOf(t.url);
        if (site) sites.add(site);
      }
      if (meets[t.id]?.since) sites.add(MEET);   // (in a call: even when it's quiet, or the tab is muted)
    }
    await fetch(ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Screentime": "1" },
      body: JSON.stringify({ sites: [...sites], browser: BROWSER }),
    });
  } catch (e) {
    // The petaltime app isn't running right now; try again next time.
  }
}

// Report right away when a tab starts/stops playing or is muted/closed...
api.tabs.onUpdated.addListener((id, change) => {
  if ("audible" in change || "mutedInfo" in change || "url" in change || "sharingState" in change) report();
});
api.tabs.onRemoved.addListener(id => { delete pageSays[id]; report(); });
api.runtime.onMessage?.addListener((message, sender) => {
  if (!sender.tab || typeof message?.meet !== "boolean") return;
  const changed = pageSays[sender.tab.id] !== message.meet;
  pageSays[sender.tab.id] = message.meet;
  if (changed) report();
});
// ...and every few seconds anyway. (Chromium may pause this script when idle;
// the alarm wakes it at least every 30 seconds.)
api.alarms.create("petaltime", { periodInMinutes: 0.5 });
api.alarms.onAlarm.addListener(report);
setInterval(report, 5000);
report();
