"""Render the preview's original geometric icon and Windows icon sizes."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
assets = ROOT / "assets"
scale = 4
tile = Image.new("RGBA", (256 * scale, 256 * scale))
draw = ImageDraw.Draw(tile)


def shape(points, fill):
    draw.polygon([(x * scale, y * scale) for x, y in points], fill=fill)


draw.rounded_rectangle(
    (4 * scale, 4 * scale, 252 * scale, 252 * scale),
    radius=49 * scale,
    fill="#18191d",
    outline="#36383f",
    width=3 * scale,
)
shape(
    [
        (109, 45),
        (147, 45),
        (147, 103),
        (177, 103),
        (177, 115),
        (128, 164),
        (79, 115),
        (79, 103),
        (109, 103),
    ],
    "#ff655c",
)
shape(
    [
        (48, 154),
        (72, 154),
        (72, 182),
        (184, 182),
        (184, 154),
        (208, 154),
        (208, 193),
        (195, 206),
        (61, 206),
        (48, 193),
    ],
    "#66d3c1",
)
resample = Image.Resampling.LANCZOS
icon = tile.resize((256, 256), resample)
icon.save(assets / "downloader-preview.png")
icon.save(
    assets / "downloader-preview.ico",
    sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)],
)
sheet = Image.new("RGB", (600, 332), "#222328")
labels = ImageDraw.Draw(sheet)
font = ImageFont.truetype("segoeui.ttf", 16)
for x, side, label in [(62, 16, "16 px"), (173, 32, "32 px"), (416, 256, "256 px")]:
    frame = icon.resize((side, side), resample)
    sheet.paste(frame, (x - side // 2, 146 - side // 2), frame)
    labels.text((x, 295), label, font=font, fill="#e9e8e6", anchor="mm")
sheet.save(ROOT / "design" / "icon-sizes.png")
