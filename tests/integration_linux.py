"""Starts the real Linux tracker in the current graphical session (CI: Xvfb or headless Sway)
and checks it picks the expected backends and sees the focused window.
Usage: python3 tests/integration_linux.py <focus backend> <idle backend substring> <focused app substring>"""
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
want_focus, want_idle, want_app = sys.argv[1:4]

proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "src", "screentimed.py")])
status = {}
try:
    for _ in range(40):
        time.sleep(0.5)
        try:
            with urllib.request.urlopen("http://127.0.0.1:7777/api/status", timeout=2) as r:
                status = json.load(r)
        except OSError:
            continue
        if status.get("focus"):
            break
    print(json.dumps(status, indent=2))
    b = status.get("backends", {})
    assert b.get("focus") == want_focus, f"focus backend {b.get('focus')!r}, wanted {want_focus!r}"
    assert want_idle in (b.get("idle") or ""), f"idle backend {b.get('idle')!r}, wanted {want_idle!r}"
    assert want_app.lower() in (status.get("focus") or "").lower(), f"focused app {status.get('focus')!r}"
    assert any(c.startswith("focus:") for c in status.get("counting_now", [])), "focused app isn't being counted"
    print("OK")
finally:
    proc.terminate()
    proc.wait(10)
