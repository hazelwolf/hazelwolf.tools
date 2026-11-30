"""Vendor client: the official google-genai SDK, Interactions API (`client.interactions.create`).

Kept tiny so tests replace `create_image` (or `_client`) and never touch the network. Every call here is billable.
"""

from __future__ import annotations

import base64
import threading
from dataclasses import dataclass, field

from . import config


class VendorError(Exception):
    """A Gemini API failure, with the HTTP status Google returned when there was one."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


@dataclass
class ImageResult:
    data: bytes
    mime_type: str
    text: str = ""
    interaction_id: str | None = None
    usage: dict = field(default_factory=dict)


_client_lock = threading.Lock()
_client_cache: dict[str, object] = {}


def _client():
    key = config.gemini_api_key()
    if not key:
        raise VendorError("No Gemini API key: set GEMINI_API_KEY (or NANOBANANA_GEMINI_API_KEY) in the root .env", 401)
    with _client_lock:
        if key not in _client_cache:
            from google import genai

            _client_cache.clear()  # a changed key replaces the old client
            _client_cache[key] = genai.Client(api_key=key)
        return _client_cache[key]


def _status_of(e: Exception) -> int | None:
    for attr in ("status_code", "code", "status"):
        val = getattr(e, attr, None)
        if isinstance(val, int):
            return val
    return None


def create_image(
    *,
    model: str,
    prompt: str,
    images: list[tuple[bytes, str]],
    aspect_ratio: str | None,
    image_size: str | None,
) -> ImageResult:
    """One Nano Banana request: the prompt plus optional input images (bytes, mime type) in, one image out."""
    parts: list[dict] = [{"type": "text", "text": prompt}]
    parts += [
        {"type": "image", "data": base64.b64encode(raw).decode("ascii"), "mime_type": mime} for raw, mime in images
    ]
    response_format: dict = {"type": "image"}
    if aspect_ratio:
        response_format["aspect_ratio"] = aspect_ratio
    if image_size:
        response_format["image_size"] = image_size
    try:
        interaction = _client().interactions.create(
            model=model,
            input=parts if images else prompt,
            response_format=response_format,
            timeout=config.TIMEOUT_S,
        )
    except VendorError:
        raise
    except Exception as e:  # noqa: BLE001 - the SDK raises several error families; normalise them here
        raise VendorError(f"{type(e).__name__}: {e}", _status_of(e)) from None

    status = getattr(interaction, "status", None)
    image = getattr(interaction, "output_image", None)
    text = getattr(interaction, "output_text", "") or ""
    if image is None or not getattr(image, "data", None):
        reason = text.strip() or f"status {status}"
        raise VendorError(f"Gemini returned no image ({reason[:500]})", 422)
    usage = getattr(interaction, "usage", None)
    return ImageResult(
        data=base64.b64decode(image.data),
        mime_type=getattr(image, "mime_type", None) or "image/png",
        text=text,
        interaction_id=getattr(interaction, "id", None),
        usage=usage.model_dump(exclude_none=True) if hasattr(usage, "model_dump") else {},
    )
