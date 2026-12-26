"""Build the app icon from assets/icon-source.jpg (a Z-Image Turbo NVFP4 render made in HazelWolf Studio itself).

Crops to the wolf head, rounds the corners and writes src-tauri/icons/icon.png (512) and ui/logo.png (128).
Run from creative/custom/studio: uv run --with pillow python assets/make_icon.py
Source prompt: "app icon of a majestic wolf head, geometric low poly facets, glowing violet magenta and orange
gradient, dark charcoal background, centered, symmetrical, minimal vector logo, clean edges, no text"
(z_image_turbo_nvfp4, 1024x1024, 8 steps, seed 39665568846235).
"""

from pathlib import Path

from PIL import Image, ImageDraw

here = Path(__file__).resolve().parents[1]
src = Image.open(here / "assets" / "icon-source.jpg").convert("RGBA")
cx, cy, half = 512, 540, 360  # wolf head centre and half the crop size, in source pixels
square = src.crop((cx - half, cy - half, cx + half, cy + half))


def rounded(size: int) -> Image.Image:
    big = square.resize((size * 4, size * 4), Image.LANCZOS)
    mask = Image.new("L", big.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big.width - 1, big.height - 1), radius=big.width * 0.22, fill=255)
    big.putalpha(mask)
    return big.resize((size, size), Image.LANCZOS)


rounded(512).save(here / "src-tauri" / "icons" / "icon.png")
rounded(128).save(here / "ui" / "logo.png")
print("wrote src-tauri/icons/icon.png and ui/logo.png")
