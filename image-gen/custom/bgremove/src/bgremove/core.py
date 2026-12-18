"""Background removal.

Two modes:

- ``flat``: for diagrams, slides, logos, screenshots and renders on a plain background. Pixels close to the background
  colour that connect to the image border become transparent; small enclosed pockets (letter holes) go too, larger
  enclosed areas (white paper inside a framed photo) stay. Edges get colour-to-alpha so anti-aliased text and lines
  keep smooth edges with no light halo on a dark page.
- ``subject``: for photos, via an ML matting model (rembg). Needs the ``ml`` extra.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


class ServiceError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


@dataclass
class Result:
    output: Path
    mode: str
    size: tuple[int, int]
    background: str | None
    transparent_fraction: float
    preview: Path | None = None


def parse_color(value: str) -> np.ndarray:
    v = value.strip().lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    if len(v) != 6:
        raise ServiceError(f"Background colour must be #rgb or #rrggbb, got {value!r}")
    try:
        return np.array([int(v[i : i + 2], 16) for i in (0, 2, 4)], dtype=np.float32) / 255.0
    except ValueError as e:
        raise ServiceError(f"Background colour must be hex, got {value!r}") from e


def to_hex(rgb: np.ndarray) -> str:
    return "#" + "".join(f"{round(float(c) * 255):02x}" for c in rgb)


def estimate_background(rgb: np.ndarray) -> np.ndarray:
    """Median of the border pixels."""
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    return np.median(border, axis=0)


def color_to_alpha(rgb: np.ndarray, bg: np.ndarray) -> np.ndarray:
    """Smallest alpha such that the pixel is some colour composited over ``bg`` (GIMP's colour-to-alpha)."""
    # Denominators are floored: with bg #fefefe a #ffffff pixel would otherwise read as fully opaque.
    up = (rgb - bg) / np.maximum(1 - bg, 0.1)
    down = (bg - rgb) / np.maximum(bg, 0.1)
    return np.clip(np.where(rgb > bg, up, down).max(axis=-1), 0, 1)


def remove_flat(
    rgba: np.ndarray,
    bg: np.ndarray | None = None,
    tolerance: float = 0.08,
    edge: int = 1,
    hole_area: int | None = None,
    keep_enclosed: bool = True,
    floor: float = 0.04,
    hole_reach: float = 6.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (rgba float 0-1 with new alpha, background colour used)."""
    rgb = rgba[..., :3]
    src_alpha = rgba[..., 3]
    h, w = rgb.shape[:2]
    if bg is None:
        bg = estimate_background(rgb)

    dist = np.abs(rgb - bg).max(axis=-1)
    near = dist <= tolerance

    labels, n = ndimage.label(near)  # 4-connectivity: does not leak through diagonal anti-aliasing
    if not keep_enclosed:
        bg_mask = near
    elif n:
        border_ids = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
        is_outer = np.zeros(n + 1, dtype=bool)
        is_outer[border_ids] = True
        is_outer[0] = False
        outer = is_outer[labels]
        # A small enclosed pocket is a letter hole (remove it) only if it lies within a stroke's width of the outer
        # background. Pockets between text on paper inside a framed photo are far from it and stay opaque.
        if hole_area is None:
            hole_area = max(16, int(h * w * 0.0002))
        areas = np.bincount(labels.ravel(), minlength=n + 1)
        reach = ndimage.distance_transform_edt(~outer)
        closest = ndimage.minimum(reach, labels, index=np.arange(n + 1))
        is_hole = (areas <= hole_area) & (np.asarray(closest) <= hole_reach)
        is_hole[0] = False
        bg_mask = (is_outer | is_hole)[labels]
    else:
        bg_mask = near

    # Background itself is cleared fully; colour-to-alpha only softens the edge band around it, so every pixel
    # within the tolerance really disappears.
    band = (ndimage.binary_dilation(bg_mask, iterations=edge) & ~bg_mask) if edge > 0 else np.zeros_like(bg_mask)
    a = color_to_alpha(rgb, bg)
    a = np.clip((a - floor) / (1 - floor), 0, 1)
    alpha = np.where(bg_mask, 0.0, np.where(band, a, 1.0))

    safe = np.maximum(alpha, 1e-6)[..., None]
    out_rgb = np.where(alpha[..., None] > 0, (rgb - bg * (1 - alpha[..., None])) / safe, 0)
    out = np.dstack([np.clip(out_rgb, 0, 1), alpha * src_alpha])
    return out, bg


def remove_subject(img: Image.Image, model: str = "isnet-general-use") -> Image.Image:
    try:
        from rembg import new_session, remove
    except ImportError as e:
        msg = "subject mode needs the ml extra: run `uv sync --extra ml` in image-gen/custom/bgremove"
        raise ServiceError(msg) from e
    return remove(img.convert("RGBA"), session=new_session(model)).convert("RGBA")


def trim(img: Image.Image, pad: int) -> Image.Image:
    box = img.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if not box:
        return img
    x0, y0, x1, y1 = box
    return img.crop((max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad)))


def make_preview(img: Image.Image, path: Path) -> Path:
    """Side by side: checkerboard, black, mid-grey. Used to eyeball halos and lost content."""
    w, h = img.size
    tile = 16
    yy, xx = np.mgrid[0:h, 0:w]
    checker = np.where(((yy // tile + xx // tile) % 2)[..., None] == 0, 0.8, 0.6) * np.ones(3)
    panels = []
    for base in (checker, np.zeros((h, w, 3)), np.full((h, w, 3), 0.45)):
        canvas = Image.fromarray((base * 255).astype(np.uint8)).convert("RGBA")
        canvas.alpha_composite(img)
        panels.append(canvas.convert("RGB"))
    sheet = Image.new("RGB", (w, h * 3))
    for i, p in enumerate(panels):
        sheet.paste(p, (0, i * h))
    sheet.save(path)
    return path


def default_output(src: Path) -> Path:
    return src.with_name(f"{src.stem}-transparent.png")


def reserve(path: Path) -> Path:
    """Pick a free name next to ``path`` atomically (never overwrite)."""
    stem, suffix, n = path.stem, path.suffix, 1
    while True:
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return path
        except FileExistsError:
            n += 1
            path = path.with_name(f"{stem}-{n}{suffix}")


def remove_background(
    input_path: str | Path,
    output_path: str | Path | None = None,
    mode: str = "flat",
    background: str = "auto",
    tolerance: float = 0.08,
    edge: int = 1,
    hole_area: int | None = None,
    keep_enclosed: bool = True,
    trim_pad: int | None = None,
    preview: bool = False,
    overwrite: bool = False,
    model: str = "isnet-general-use",
) -> Result:
    src = Path(input_path).expanduser().resolve()
    if not src.is_file():
        raise ServiceError(f"Input not found: {src}", 404)
    if mode not in ("flat", "subject"):
        raise ServiceError(f"mode must be 'flat' or 'subject', got {mode!r}")
    if not 0 < tolerance < 1:
        raise ServiceError("tolerance must be between 0 and 1")

    dst = Path(output_path).expanduser().resolve() if output_path else default_output(src)
    if dst.suffix.lower() not in (".png", ".webp"):
        raise ServiceError("Output must be .png or .webp (formats with alpha)")
    try:
        img = Image.open(src)
        img.load()
    except Exception as e:  # noqa: BLE001 - any decode failure is a bad input
        raise ServiceError(f"Cannot read image {src}: {e}") from e

    dst.parent.mkdir(parents=True, exist_ok=True)
    if not overwrite:
        dst = reserve(dst)

    bg_hex = None
    if mode == "flat":
        rgba = np.asarray(img.convert("RGBA"), dtype=np.float32) / 255.0
        bg = None if background == "auto" else parse_color(background)
        out, bg = remove_flat(rgba, bg, tolerance, edge, hole_area, keep_enclosed)
        result = Image.fromarray(np.round(out * 255).astype(np.uint8), "RGBA")
        bg_hex = to_hex(bg)
    else:
        result = remove_subject(img, model)

    if trim_pad is not None:
        result = trim(result, trim_pad)

    save_kw = {"lossless": True} if dst.suffix.lower() == ".webp" else {"optimize": True}
    result.save(dst, **save_kw)

    alpha = np.asarray(result.getchannel("A"))
    prev = make_preview(result, dst.with_name(f"{dst.stem}-preview.jpg")) if preview else None
    return Result(dst, mode, result.size, bg_hex, float((alpha == 0).mean()), prev)
