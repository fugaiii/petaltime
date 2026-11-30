// Every 5 seconds, tell the local screentime daemon which websites are making sound
// (any tab, focused or not; muted tabs don't count). Nothing leaves this computer.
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
    const tabs = await browser.tabs.query({ audible: true });
    const sites = [...new Set(
      tabs.filter(t => !(t.mutedInfo && t.mutedInfo.muted)).map(t => siteOf(t.url)).filter(Boolean)
    )];
    await fetch(ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Screentime": "1" },
      body: JSON.stringify({ sites }),
    });
  } catch (e) {
    // Daemon not running — try again next time.
  }
}

report();
setInterval(report, 5000);
