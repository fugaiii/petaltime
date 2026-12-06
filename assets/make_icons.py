"""Turns the app icon's drawings into the files Petaltime uses (only needed when the icon changes).
Needs Playwright with Chromium: python3 assets/make_icons.py

assets/icon.svg        the icon          -> assets/icon.png, extension/icon.png, big sizes in the .ico
assets/icon-small.svg  simpler, for tabs -> assets/icon-small.png, packaging/site/icon.png, small sizes in the .ico"""
import os
import struct

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def write(path, data):
    with open(os.path.join(ROOT, path), "wb") as f:
        f.write(data)


def ico(images):
    """A Windows .ico from {size: png bytes}."""
    out, offset = struct.pack("<HHH", 0, 1, len(images)), 6 + 16 * len(images)
    for size, png in images.items():
        out += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    return out + b"".join(images.values())


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()

    def render(name, size):
        with open(os.path.join(ROOT, "assets", name), encoding="utf-8") as f:
            svg = f.read()
        page.set_viewport_size({"width": size, "height": size})
        page.set_content(f"<style>body{{margin:0}}svg{{display:block;width:{size}px;height:{size}px}}</style>{svg}")
        return page.screenshot(omit_background=True)

    write("assets/icon.png", render("icon.svg", 512))
    write("extension/icon.png", render("icon.svg", 128))
    small = render("icon-small.svg", 64)
    write("assets/icon-small.png", small)
    write("packaging/site/icon.png", small)
    write("windows/petaltime.ico", ico({s: render("icon-small.svg" if s <= 48 else "icon.svg", s)
                                        for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)}))
    browser.close()
