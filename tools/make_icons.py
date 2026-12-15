# -*- coding: utf-8 -*-
"""Generate PWA / home-screen icons from the site's red «法» mark."""
import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "icons")
FONT = r"C:\Windows\Fonts\msyhbd.ttc"
RED = (140, 28, 19, 255)
WHITE = (255, 255, 255, 255)


def make_icon(size, rounded, font_ratio, name):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if rounded:
        radius = round(size * 0.22)
        d.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=RED)
    else:
        d.rectangle((0, 0, size, size), fill=RED)

    font = ImageFont.truetype(FONT, round(size * font_ratio))
    box = d.textbbox((0, 0), "法", font=font)
    w, h = box[2] - box[0], box[3] - box[1]
    x = (size - w) / 2 - box[0]
    y = (size - h) / 2 - box[1]
    d.text((x, y), "法", font=font, fill=WHITE)
    img.save(os.path.join(OUT, name), format="PNG", optimize=True)
    print(name, size, os.path.getsize(os.path.join(OUT, name)))


def main():
    os.makedirs(OUT, exist_ok=True)
    make_icon(192, True, 0.60, "icon-192.png")
    make_icon(512, True, 0.60, "icon-512.png")
    make_icon(512, False, 0.52, "icon-maskable-512.png")
    make_icon(180, False, 0.60, "apple-touch-icon.png")


if __name__ == "__main__":
    main()
