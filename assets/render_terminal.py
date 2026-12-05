"""Renders the live terminal view (with made-up demo data) to a PNG for the README.
Needs Pillow and the JetBrains Mono font.  Usage: python3 assets/render_terminal.py week 100 out.png"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

rng, cols, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo  # noqa: E402  (fills a temporary database with made-up data)
import screentime_cli as cli  # noqa: E402
import store  # noqa: E402

FONT = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-{}.ttf"
reg, bold = ImageFont.truetype(FONT.format("Regular"), 15), ImageFont.truetype(FONT.format("Bold"), 15)
CW, LH = reg.getlength("M"), 21
BG, FG = (35, 38, 41), (230, 230, 230)
STYLE = {None: (FG, reg), "bar": (FG, reg), "bar2": ((128, 128, 128), reg), "dim": ((150, 150, 150), reg),
         "bold": ((215, 135, 175), bold), "head": ((255, 175, 215), bold)}

d = store.summarize(demo.db, rng)
lines = cli.report(d, True, cols - 1)[1:]
tabs = [[("  ", None)]]
for i, r in enumerate(store.RANGES):
    tabs[0].append((f" {store.TITLES[r]} ", "tab-on" if r == rng else "dim"))
    tabs[0].append(("  ", None))
lines = tabs + [[("─" * (cols - 1), "dim")]] + lines
img = Image.new("RGB", (int(CW * cols) + 24, LH * len(lines) + 24), BG)
draw = ImageDraw.Draw(img)
for y, line in enumerate(lines):
    x = 12
    for text, style in line:
        if style == "tab-on":
            w = reg.getlength(text)
            draw.rectangle([x, 12 + y * LH, x + w, 12 + y * LH + LH - 2], fill=FG)
            draw.text((x, 12 + y * LH), text, font=bold, fill=BG)
        else:
            color, font = STYLE.get(style, (FG, reg))
            draw.text((x, 12 + y * LH), text, font=font, fill=color)
        x += sum(CW * (2 if cli.width(ch) == 2 else 1) for ch in text)
img.save(out)
