// Petaltime (Chrome-type browsers), on Google Meet only: tells the extension whether this tab still
// has a call going, so quiet moments in a call keep counting and leaving it stops the count.
// It only checks whether the page plays live sound or video from a call: nothing about the call
// (who's in it, what's said or shown) is read, kept or sent anywhere. (Firefox tells the extension
// itself whether a tab uses the microphone or camera, so it doesn't need this.)
const api = globalThis.chrome;

function callIsLive() {
  for (const media of document.querySelectorAll("audio, video")) {
    const stream = media.srcObject;
    if (stream && typeof stream.getTracks === "function" && stream.getTracks().some(t => t.readyState === "live")) {
      return true;
    }
  }
  return false;
}

function tell() {
  try {
    api.runtime.sendMessage({ meet: callIsLive() }).catch(() => {});
  } catch (e) {
    clearInterval(timer);   // the extension was updated or removed: this copy has nobody to tell
  }
}

const timer = setInterval(tell, 5000);
tell();
