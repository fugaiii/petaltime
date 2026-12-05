"""Draws the app icon (needs Pillow; only used when the icon changes).
Writes assets/icon.png, extension/icon.png and windows/screentime.ico."""
import math
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 1024
PINK, WHITE = (215, 135, 175, 255), (255, 255, 255, 255)

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle([40, 40, S - 40, S - 40], radius=220, fill=PINK)
c, r = S / 2, 300
d.ellipse([c - r, c - r, c + r, c + r], outline=WHITE, width=64)
for ang, length in ((-90, 210), (25, 150)):          # minute hand to 12, hour hand towards 4
    a = math.radians(ang)
    d.line([c, c, c + length * math.cos(a), c + length * math.sin(a)], fill=WHITE, width=64)
d.ellipse([c - 44, c - 44, c + 44, c + 44], fill=WHITE)

img.resize((512, 512), Image.LANCZOS).save(os.path.join(ROOT, "assets", "icon.png"))
img.resize((128, 128), Image.LANCZOS).save(os.path.join(ROOT, "extension", "icon.png"))
img.save(os.path.join(ROOT, "windows", "screentime.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
