"""Nano Banana (Gemini image models) logic shared by the API and MCP server.

Text-to-image and image editing are the same call: a prompt plus zero or more input images (the image to edit,
or reference images for subjects, objects and style). Each request is a paid Gemini API call; `dry_run` validates
and returns the price estimate without calling Google. Prices are list prices recorded in docs/COSTS.md.
"""

from __future__ import annotations

import os
import re
import time
import uuid
from pathlib import Path

from . import client, config

_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
_EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}

_RATIOS = ["1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"]
_WIDE = ["1:4", "4:1", "1:8", "8:1"]

# Standard-tier USD per output image by image_size, from https://ai.google.dev/gemini-api/docs/pricing (2026-11-24).
MODELS: dict[str, dict] = {
    "gemini-nano-banana-2.1": {
        "name": "Nano Banana 2.1",
        "note": "Google's default for new projects: fast, cheap, strong text rendering",
        "sizes": ["1K", "2K", "4K"],
        "aspect_ratios": _RATIOS + _WIDE,
        "max_images": 14,
        "price_usd": {"1K": 0.0336, "2K": 0.0504, "4K": 0.113},
    },
    "gemini-3.1-flash-image": {
        "name": "Nano Banana 2",
        "note": "Previous Flash model; the only one with 512 px output",
        "sizes": ["512", "1K", "2K", "4K"],
        "aspect_ratios": _RATIOS + _WIDE,
        "max_images": 14,
        "price_usd": {"512": 0.045, "1K": 0.067, "2K": 0.101, "4K": 0.151},
    },
    "gemini-3.1-flash-lite-image": {
        "name": "Nano Banana 2 Lite",
        "note": "Cheapest, 1K only, not tuned for many reference images",
        "sizes": ["1K"],
        "aspect_ratios": _RATIOS,
        "max_images": 14,  # no limit documented; Google says it is not optimised for several references
        "price_usd": {"1K": 0.0336},
    },
    "gemini-3-pro-image": {
        "name": "Nano Banana Pro",
        "note": "Highest quality and reasoning: complex layouts, infographics, precise edits; about 4x the price",
        "sizes": ["1K", "2K", "4K"],
        "aspect_ratios": _RATIOS,
        "max_images": 14,
        "price_usd": {"1K": 0.134, "2K": 0.134, "4K": 0.24},
    },
}
ALIASES = {
    "nano-banana": "gemini-nano-banana-2.1",
    "2.1": "gemini-nano-banana-2.1",
    "flash": "gemini-nano-banana-2.1",
    "2": "gemini-3.1-flash-image",
    "lite": "gemini-3.1-flash-lite-image",
    "pro": "gemini-3-pro-image",
}
DEFAULT_SIZE = "1K"


class ServiceError(Exception):
    """Error with an HTTP-ish status code, surfaced by both the API and MCP layers."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- files


def _reserve_output(name: str | None, suffix: str) -> Path:
    """Reserve a new file under OUTPUT_DIR with O_CREAT|O_EXCL so concurrent processes never share a path."""
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", name or "").strip("-.")[:80]
    base = Path(stem).stem or f"image-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    n = 0
    for _ in range(10_000):
        out = config.OUTPUT_DIR / (f"{base}{suffix}" if n == 0 else f"{base}-{n}{suffix}")
        try:
            os.close(os.open(out, flags, 0o644))
        except FileExistsError:
            n = 2 if n == 0 else n + 1
            continue
        return out
    raise ServiceError("could not allocate a unique output filename", status=500)


def _input_image(path: str) -> Path:
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = (Path.cwd() / p).resolve()
    if not p.is_file():
        raise ServiceError(f"Image file not found: {p}", status=404)
    if p.suffix.lower() not in _MIME:
        raise ServiceError(f"Unsupported image type {p.suffix!r}; use one of {sorted(_MIME)}")
    if p.stat().st_size > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise ServiceError(f"Image file exceeds {config.MAX_UPLOAD_MB} MB")
    return p


def save_upload(filename: str, raw: bytes) -> Path:
    """Store an uploaded input image under OUTPUT_DIR/inputs so a request can read it by path."""
    suffix = Path(filename or "").suffix.lower()
    if suffix not in _MIME:
        raise ServiceError(f"Unsupported image type {suffix!r}; use one of {sorted(_MIME)}")
    inputs = config.OUTPUT_DIR / "inputs"
    inputs.mkdir(exist_ok=True)
    p = inputs / f"{uuid.uuid4().hex}{suffix}"
    p.write_bytes(raw)
    return p


def output_file(name: str) -> Path:
    p = (config.OUTPUT_DIR / name).resolve()
    if p.parent != config.OUTPUT_DIR.resolve() or not p.is_file():
        raise ServiceError(f"Output not found: {name}", status=404)
    return p


def media_type(path: Path) -> str:
    return _MIME.get(path.suffix.lower(), "application/octet-stream")


# ---------------------------------------------------------------- generation


def resolve_model(model: str | None) -> str:
    """A known id or alias. Other `gemini-*` ids pass through unvalidated so a new Google model works at once."""
    m = (model or config.DEFAULT_MODEL).strip()
    m = ALIASES.get(m, m)
    if m not in MODELS and not m.startswith("gemini-"):
        raise ServiceError(f"Unknown model {m!r}; use one of {sorted(MODELS)} or aliases {sorted(ALIASES)}")
    return m


def _validate(prompt: str, model: str, aspect_ratio: str | None, image_size: str | None, n_images: int):
    if not prompt.strip():
        raise ServiceError("prompt is empty")
    spec = MODELS.get(model)
    if spec is None:
        return
    if aspect_ratio and aspect_ratio not in spec["aspect_ratios"]:
        raise ServiceError(
            f"{model} does not support aspect_ratio {aspect_ratio!r}; use one of {spec['aspect_ratios']}"
        )
    if image_size and image_size not in spec["sizes"]:
        raise ServiceError(f"{model} does not support image_size {image_size!r}; use one of {spec['sizes']}")
    if n_images > spec["max_images"]:
        raise ServiceError(f"{model} accepts at most {spec['max_images']} input images, got {n_images}")


def estimate_cost(model: str, image_size: str | None) -> float | None:
    """List price of one output image in USD, or None for a model not in the table. Input tokens are extra (small)."""
    spec = MODELS.get(model)
    if spec is None:
        return None
    return spec["price_usd"].get(image_size or DEFAULT_SIZE)


def generate(
    prompt: str,
    model: str | None = None,
    image_paths: list[str] | None = None,
    aspect_ratio: str | None = None,
    image_size: str | None = None,
    output_name: str | None = None,
    dry_run: bool = False,
) -> dict:
    """Text-to-image, or editing / reference-guided generation when image_paths are given. Paid unless dry_run.

    Writes the image into OUTPUT_DIR and returns its path. Without aspect_ratio the model matches the first input
    image, or makes a square image.
    """
    model = resolve_model(model)
    image_paths = [p for p in (image_paths or []) if p]
    _validate(prompt, model, aspect_ratio, image_size, len(image_paths))
    # Send the size we price, so the image and the bill match the estimate whatever Google's default is.
    # Unlisted gemini-* models keep Google's default: we do not know which sizes they accept.
    if image_size is None and model in MODELS:
        image_size = DEFAULT_SIZE
    inputs = [_input_image(p) for p in image_paths]
    estimate = estimate_cost(model, image_size)
    plan = {
        "model": model,
        "mode": "edit" if inputs else "text-to-image",
        "input_images": [str(p) for p in inputs],
        "aspect_ratio": aspect_ratio,
        "image_size": image_size,
        "estimated_cost_usd": estimate,
    }
    if dry_run:
        return {**plan, "dry_run": True, "key_configured": config.gemini_api_key() is not None}

    images = [(p.read_bytes(), _MIME[p.suffix.lower()]) for p in inputs]
    t0 = time.perf_counter()
    try:
        res = client.create_image(
            model=model, prompt=prompt, images=images, aspect_ratio=aspect_ratio, image_size=image_size
        )
    except client.VendorError as e:
        status = e.status if e.status in (400, 401, 403, 404, 422, 429) else 502
        raise ServiceError(f"Gemini API error: {e}", status=status) from None
    elapsed = round(time.perf_counter() - t0, 1)
    out = _reserve_output(output_name, _EXT.get(res.mime_type, ".png"))
    try:
        out.write_bytes(res.data)
    except BaseException:
        out.unlink(missing_ok=True)
        raise
    return {
        **plan,
        "path": str(out),
        "name": out.name,
        "mime_type": res.mime_type,
        "bytes": len(res.data),
        "text": res.text,
        "interaction_id": res.interaction_id,
        "usage": res.usage,
        "generation_time_s": elapsed,
    }


def list_models() -> list[dict]:
    return [{"id": k, **v, "default": k == config.DEFAULT_MODEL} for k, v in MODELS.items()]


def health() -> dict:
    """Local check only: no request is sent to Google, so it costs nothing."""
    return {
        "status": "ok",
        "vendor": "Google Gemini API (paid)",
        "key_configured": config.gemini_api_key() is not None,
        "default_model": config.DEFAULT_MODEL,
        "models": sorted(MODELS),
        "aliases": ALIASES,
        "output_dir": str(config.OUTPUT_DIR),
    }
