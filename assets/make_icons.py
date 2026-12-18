"""Turns the app icon's drawings into the files Petaltime uses (only needed when the icon changes).
Needs Playwright with Chromium: python3 assets/make_icons.py

assets/icon.svg        the icon          -> assets/icon.png, extension/icon.png, big sizes in the .ico
assets/icon-small.svg  simpler, for tabs -> assets/icon-small.png, packaging/site/icon.png, small sizes in the .ico
Both also make assets/banner.png: the picture at the top of the README, and GitHub's social preview
(upload it by hand: repository Settings -> Social preview)."""
import os
import re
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
    write("windows/petaltime.ico", ico({s: render("icon-small.svg" if s <= 32 else "icon.svg", s)
                                        for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)}))

    with open(os.path.join(ROOT, "src", "dashboard.html"), encoding="utf-8") as f:
        font = re.search(r"@font-face \{.*?\}", f.read(), re.S).group()      # (the same font as the dashboard)
    with open(os.path.join(ROOT, "assets", "icon.svg"), encoding="utf-8") as f:
        icon = f.read()
    page.set_viewport_size({"width": 1280, "height": 640})
    page.set_content(f"""<style>{font}
        body {{ margin: 0; width: 1280px; height: 640px; display: flex; align-items: center; justify-content: center; gap: 60px;
               background: #181315; font-family: "Google Sans"; }}
        svg {{ width: 368px; height: 368px; }}
        h1 {{ margin: 0; font-size: 116px; line-height: 120px; font-weight: 500; letter-spacing: -.03em; color: #f0e6ea; }}
        p {{ margin: 16px 0 0; font-size: 35px; line-height: 46px; color: #c5b7bd; }}</style>
        {icon}<div><h1>Petaltime</h1><p>A private screen-time tracker<br>for Linux and Windows</p></div>""")
    page.evaluate("document.fonts.ready")
    write("assets/banner.png", page.screenshot())
    browser.close()
