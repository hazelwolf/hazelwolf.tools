"""Vendor clients: the official google-genai SDK, two backends.

- `omni`: Gemini Omni Flash on the Gemini API (API key), `client.interactions.create` with a video response format.
- `veo`: Veo 3.1 on Vertex AI (GCP project + Application Default Credentials), `client.models.generate_videos`,
  a long-running operation polled with `client.operations.get`.

Every generate call here is billable. Tests replace `_omni_client` / `_veo_client` with fakes.
"""

from __future__ import annotations

import base64
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from . import config

_TERMINAL = {"completed", "failed", "cancelled", "incomplete", "budget_exceeded"}


class VendorError(Exception):
    """A Google API failure, with the HTTP status Google returned when there was one."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


@dataclass
class VideoResult:
    data: bytes | None
    mime_type: str = "video/mp4"
    remote_uri: str | None = None  # set when the video stays remote (Veo with an output GCS bucket)
    text: str = ""
    vendor_id: str | None = None
    usage: dict = field(default_factory=dict)


@dataclass
class Media:
    data: bytes
    mime_type: str


_lock = threading.Lock()
_cache: dict[tuple, object] = {}


def _cached(key: tuple, make: Callable[[], object]):
    with _lock:
        if key not in _cache:
            _cache.clear()  # changed credentials replace the old client
            _cache[key] = make()
        return _cache[key]


def _status_of(e: Exception) -> int | None:
    for attr in ("status_code", "code", "status"):
        val = getattr(e, attr, None)
        if isinstance(val, int):
            return val
    return None


def _wrap(e: Exception) -> VendorError:
    return e if isinstance(e, VendorError) else VendorError(f"{type(e).__name__}: {e}", _status_of(e))


# ---------------------------------------------------------------- readiness (local checks, no network)


def omni_ready() -> tuple[bool, str]:
    if config.gemini_api_key():
        return True, "Gemini API key configured"
    return False, "set GEMINI_API_KEY (or GOOGLE_VIDEO_GEMINI_API_KEY) in the root .env"


def veo_ready() -> tuple[bool, str]:
    if not config.gcp_project():
        return False, "set GOOGLE_VIDEO_GCP_PROJECT (or GOOGLE_CLOUD_PROJECT) in the root .env"
    try:
        import google.auth

        google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    except Exception as e:  # noqa: BLE001 - any failure means no usable credentials
        return (
            False,
            f"no Application Default Credentials ({type(e).__name__}); run `gcloud auth application-default login`",
        )
    return True, f"project {config.gcp_project()}, location {config.gcp_location()}, ADC found"


# ---------------------------------------------------------------- omni


def _omni_client():
    key = config.gemini_api_key()
    if not key:
        raise VendorError(omni_ready()[1], 401)

    def make():
        from google import genai

        return genai.Client(api_key=key)

    return _cached(("omni", key), make)


def _file_name(uri: str) -> str | None:
    m = re.search(r"(files/[A-Za-z0-9_-]+)", uri)
    return m.group(1) if m else None


def _download_omni_file(c, uri: str, deadline: float) -> bytes:
    """A URI-delivered Omni video: wait until the file is ACTIVE, then download it."""
    name = _file_name(uri) or uri
    while True:
        state = getattr(getattr(c.files.get(name=name), "state", None), "name", "ACTIVE")
        if state == "ACTIVE":
            break
        if state == "FAILED":
            raise VendorError("Gemini reported the video file as FAILED", 502)
        if time.monotonic() > deadline:
            raise VendorError("timed out waiting for the video file", 504)
        time.sleep(5)
    return c.files.download(file=name)


def omni_generate(
    *,
    model: str,
    prompt: str,
    images: list[Media],
    task: str | None,
    aspect_ratio: str | None,
    resolution: str | None,
    duration_s: int | None,
    on_progress: Callable[[str], None] | None = None,
) -> VideoResult:
    """One Omni clip. Images go before the text, as in Google's examples (first frame, or first + last, or refs)."""
    deadline = time.monotonic() + config.TIMEOUT_S
    fmt: dict = {"type": "video"}
    if aspect_ratio:
        fmt["aspect_ratio"] = aspect_ratio
    if resolution:
        fmt["resolution"] = resolution
    if duration_s:
        fmt["duration"] = f"{duration_s}s"
    items = [
        {"type": "image", "data": base64.b64encode(m.data).decode("ascii"), "mime_type": m.mime_type} for m in images
    ]
    kwargs: dict = {
        "model": model,
        "input": [*items, {"type": "text", "text": prompt}] if items else prompt,
        "response_format": fmt,
        "timeout": config.TIMEOUT_S,
    }
    if task:
        kwargs["generation_config"] = {"video_config": {"task": task}}
    try:
        c = _omni_client()
        if on_progress:
            on_progress("generating")
        interaction = c.interactions.create(**kwargs)
        while getattr(interaction, "status", "completed") not in _TERMINAL:
            if time.monotonic() > deadline:
                raise VendorError(f"timed out after {config.TIMEOUT_S:.0f} s", 504)
            time.sleep(config.POLL_S)
            interaction = c.interactions.get(interaction.id, timeout=60)
        status = getattr(interaction, "status", None)
        text = getattr(interaction, "output_text", "") or ""
        video = getattr(interaction, "output_video", None)
        if status != "completed" or video is None or not (getattr(video, "data", None) or getattr(video, "uri", None)):
            raise VendorError(f"Gemini returned no video (status {status}; {text.strip()[:500] or 'no message'})", 422)
        if on_progress:
            on_progress("downloading")
        data = base64.b64decode(video.data) if video.data else _download_omni_file(c, video.uri, deadline)
    except Exception as e:  # noqa: BLE001 - the SDK raises several error families; normalise them here
        raise _wrap(e) from None
    usage = getattr(interaction, "usage", None)
    return VideoResult(
        data=data,
        mime_type=getattr(video, "mime_type", None) or "video/mp4",
        text=text,
        vendor_id=getattr(interaction, "id", None),
        usage=usage.model_dump(exclude_none=True) if hasattr(usage, "model_dump") else {},
    )


# ---------------------------------------------------------------- veo (Vertex AI)


def _veo_client():
    project, location = config.gcp_project(), config.gcp_location()
    if not project:
        raise VendorError(veo_ready()[1], 401)

    def make():
        from google import genai

        return genai.Client(vertexai=True, project=project, location=location)

    return _cached(("veo", project, location), make)


def veo_generate(
    *,
    model: str,
    prompt: str,
    image: Media | None,
    last_frame: Media | None,
    references: list[Media],
    aspect_ratio: str | None,
    resolution: str | None,
    duration_s: int | None,
    negative_prompt: str | None,
    seed: int | None,
    generate_audio: bool | None,
    on_progress: Callable[[str], None] | None = None,
) -> VideoResult:
    """One Veo clip as a Vertex long-running operation, polled every POLL_S seconds."""
    from google.genai import types

    def img(m: Media):
        return types.Image(image_bytes=m.data, mime_type=m.mime_type)

    deadline = time.monotonic() + config.TIMEOUT_S
    cfg = types.GenerateVideosConfig(
        number_of_videos=1,
        aspect_ratio=aspect_ratio,
        resolution=resolution,
        duration_seconds=duration_s,
        negative_prompt=negative_prompt,
        seed=seed,
        generate_audio=generate_audio,
        last_frame=img(last_frame) if last_frame else None,
        reference_images=[types.VideoGenerationReferenceImage(image=img(r), reference_type="asset") for r in references]
        or None,
        output_gcs_uri=config.VEO_OUTPUT_GCS_URI,
    )
    try:
        c = _veo_client()
        if on_progress:
            on_progress("submitting")
        op = c.models.generate_videos(model=model, prompt=prompt, image=img(image) if image else None, config=cfg)
        if on_progress:
            on_progress("generating")
        while not op.done:
            if time.monotonic() > deadline:
                raise VendorError(f"timed out after {config.TIMEOUT_S:.0f} s (operation {op.name})", 504)
            time.sleep(config.POLL_S)
            op = c.operations.get(op)
        if op.error:
            raise VendorError(f"Veo operation failed: {op.error}", 502)
        resp = op.response or op.result
        videos = getattr(resp, "generated_videos", None) or []
        if not videos or videos[0].video is None:
            reasons = getattr(resp, "rai_media_filtered_reasons", None) or ["no video returned"]
            raise VendorError(f"Veo returned no video ({'; '.join(map(str, reasons))[:500]})", 422)
        video = videos[0].video
    except Exception as e:  # noqa: BLE001
        raise _wrap(e) from None
    return VideoResult(
        data=video.video_bytes,
        mime_type=video.mime_type or "video/mp4",
        remote_uri=None if video.video_bytes else video.uri,
        vendor_id=getattr(op, "name", None),
    )
