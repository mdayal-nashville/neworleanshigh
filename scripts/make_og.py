#!/usr/bin/env python3
"""Draw static/og.png, the 1200x630 image shown when someone shares a link.

Needs cairosvg and Pillow, and the fonts from scripts/fetch_fonts.sh.
"""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import art  # noqa: E402

import cairosvg  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

W, H = 1200, 630
FONTS = ROOT / "static" / "fonts"


def font(name, size):
    return ImageFont.truetype(str(FONTS / f"{name}.woff"), size)


svg = art.skyline_svg(animated=False)
# Render the skyline wide enough to cover 1200x630 from the bottom (like object-fit: cover)
scale = max(W / 1600, H / 760)
png = cairosvg.svg2png(bytestring=svg.encode(), output_width=round(1600 * scale), output_height=round(760 * scale))
sky = Image.open(io.BytesIO(png)).convert("RGB")
left = (sky.width - W) // 2
img = sky.crop((left, sky.height - H, left + W, sky.height))

# darken the left side so the words read cleanly
shade = Image.new("L", (W, 1))
for x in range(W):
    t = max(0.0, 1 - x / (W * 0.7))
    shade.putpixel((x, 0), int(235 * t))
shade = shade.resize((W, H))
night = Image.new("RGB", (W, H), (14, 28, 36))
img = Image.composite(night, img, shade)

# neon wordmark with a glow
logo_font = font("yellowtail-latin-400-normal", 66)
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ImageDraw.Draw(glow).text((70, 62), "New Orleans High", font=logo_font, fill=(255, 176, 58, 255))
glow = glow.filter(ImageFilter.GaussianBlur(9))
img = img.convert("RGBA")
for _ in range(3):  # stack the blur for a stronger neon halo
    img = Image.alpha_composite(img, glow)
d = ImageDraw.Draw(img)
d.text((70, 62), "New Orleans High", font=logo_font, fill=(255, 246, 230))

head = font("big-shoulders-display-latin-900-normal", 118)
d.text((70, 175), "Above the ordinary", font=head, fill="white")
d.text((70, 290), "in New Orleans.", font=head, fill="white")
d.text((72, 445), "Rooftops, pools and river views", font=font("figtree-latin-600-normal", 32), fill=(232, 241, 242))

img.convert("RGB").save(ROOT / "static" / "og.png")
print("Wrote static/og.png")
