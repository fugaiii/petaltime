// Runs the browser extension's background script with pretend tabs and a pretend clock, and checks
// which websites it reports. Run: node tests/extension_test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const code = readFileSync(new URL("../extension/background.js", import.meta.url), "utf8");

function extension({ firefox }) {
  let clock = 1_000_000, tabs = [], sent = [];
  const listeners = { updated: [], removed: [], message: [] };
  const api = {
    tabs: {
      query: async () => tabs.map(t => ({ ...t })),
      onUpdated: { addListener: f => listeners.updated.push(f) },
      onRemoved: { addListener: f => listeners.removed.push(f) },
    },
    runtime: { onMessage: { addListener: f => listeners.message.push(f) },
               ...(firefox ? { getBrowserInfo: () => ({}) } : {}) },
    alarms: { create() {}, onAlarm: { addListener() {} } },
  };
  const context = {
    URL, JSON, Promise, Set, Object,
    Date: { now: () => clock },
    setInterval: () => 0,
    fetch: async (url, init) => { sent.push(JSON.parse(init.body)); return {}; },
    [firefox ? "browser" : "chrome"]: api,
  };
  vm.runInNewContext(code, context);
  const settle = () => new Promise(r => setTimeout(r, 0));
  return {
    async sites() {            // what the extension reports right now
      sent = [];
      context.report ? await context.report() : null;
      await settle(); await settle();
      return [...(sent.at(-1)?.sites ?? [])].sort();
    },
    tabs: list => { tabs = list; },
    wait: minutes => { clock += minutes * 60_000; },
    page: (id, live) => listeners.message.forEach(f => f({ meet: live }, { tab: { id } })),
  };
}

// (report() is a function declaration, so it's on the script's global object.)
const CALL = "https://meet.google.com/abc-defg-hij";

{ // Firefox: from the first sound to leaving the call, quiet moments included
  const ff = extension({ firefox: true });
  const tab = (extra) => ({ id: 1, url: CALL, audible: false, mutedInfo: { muted: false }, ...extra });
  ff.tabs([tab({ sharingState: { microphone: true, camera: true } })]);          // waiting room: camera preview, no sound
  assert.deepEqual(await ff.sites(), [], "the waiting room doesn't count");
  ff.wait(3);
  ff.tabs([tab({ audible: true, sharingState: { microphone: true, camera: false } })]);   // in the call: someone talks
  assert.deepEqual(await ff.sites(), ["meet.google.com"]);
  ff.tabs([tab({ sharingState: { microphone: true, camera: false } })]);
  ff.wait(45);                                                                    // everyone quiet for 45 minutes
  assert.deepEqual(await ff.sites(), ["meet.google.com"], "a quiet call still counts");
  ff.tabs([tab({ audible: true, mutedInfo: { muted: true }, sharingState: { microphone: true } })]);
  assert.deepEqual(await ff.sites(), ["meet.google.com"], "a muted tab still has the call");
  ff.tabs([tab({ sharingState: { microphone: false, camera: false } })]);         // left: microphone let go
  assert.deepEqual(await ff.sites(), [], "leaving ends it");
  ff.tabs([tab({ audible: true, sharingState: { microphone: false, camera: false } })]);   // a sound on the "you left" page:
  assert.deepEqual(await ff.sites(), ["meet.google.com"], "(a sound is a sound)");
  ff.tabs([tab({ sharingState: { microphone: false, camera: false } })]);
  assert.deepEqual(await ff.sites(), [], "...but it doesn't start a call again");
  ff.tabs([tab({ audible: true, sharingState: { microphone: true } })]);          // rejoined
  assert.deepEqual(await ff.sites(), ["meet.google.com"]);
  ff.tabs([tab({ url: "https://meet.google.com/landing", sharingState: { microphone: true } })]);
  assert.deepEqual(await ff.sites(), [], "going to another page ends it");
}

{ // Firefox, joined without a microphone or camera: 20 quiet minutes end it
  const ff = extension({ firefox: true });
  const tab = (extra) => ({ id: 7, url: CALL + "?authuser=0", audible: false, ...extra, sharingState: { microphone: false, camera: false } });
  ff.tabs([tab({ audible: true })]);
  assert.deepEqual(await ff.sites(), ["meet.google.com"]);
  ff.tabs([tab()]); ff.wait(19);
  assert.deepEqual(await ff.sites(), ["meet.google.com"]);
  ff.wait(2);
  assert.deepEqual(await ff.sites(), [], "no signs of the call: a long silence ends it");
  ff.tabs([tab({ audible: true })]);
  assert.deepEqual(await ff.sites(), ["meet.google.com"], "...and the next sound starts it again");
}

{ // Chromium: meet.js tells whether the call's media is live
  const ch = extension({ firefox: false });
  const tab = (extra) => ({ id: 3, url: CALL, audible: false, ...extra });
  ch.tabs([tab()]); ch.page(3, true);                                             // waiting room: preview video
  assert.deepEqual(await ch.sites(), []);
  ch.tabs([tab({ audible: true })]);
  assert.deepEqual(await ch.sites(), ["meet.google.com"]);
  ch.tabs([tab()]); ch.wait(60);
  assert.deepEqual(await ch.sites(), ["meet.google.com"], "an hour of quiet in a call");
  ch.page(3, false);
  assert.deepEqual(await ch.sites(), [], "the page's call media stopped: left");
}

{ // Other sites: audible and not muted, as before; other Meet pages don't count without sound
  const ch = extension({ firefox: false });
  ch.tabs([
    { id: 1, url: "https://www.youtube.com/watch?v=x", audible: true, mutedInfo: { muted: false } },
    { id: 2, url: "https://music.example.org/", audible: true, mutedInfo: { muted: true } },
    { id: 3, url: "https://meet.google.com/landing", audible: false },
    { id: 4, url: "https://meet.google.com/abc-defg-hijk", audible: false },
    { id: 5, url: "about:blank", audible: true },
  ]);
  assert.deepEqual(await ch.sites(), ["youtube.com"]);
}

console.log("extension tests passed");
