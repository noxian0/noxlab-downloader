"""Render the desktop app's PNG and multi-size Windows icon."""

from pathlib import Path

from PIL import Image, ImageDraw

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
icon.save(assets / "downloader.png")
icon.save(
    assets / "downloader.ico",
    sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)],
)
