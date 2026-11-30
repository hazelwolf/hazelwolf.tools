"""Google video generation shared by the API and MCP server: two paid backends behind one job queue.

- `omni` (default): Gemini Omni Flash on the Gemini API, with a Gemini API key. 3-15 s, native audio.
- `veo`: Veo 3.1 on Vertex AI, with a GCP project and Application Default Credentials. 4/6/8 s, audio optional.

A clip takes minutes, longer than an MCP or HTTP client should block, so callers `submit` a job and poll `get_job`
(the same pattern as video-gen/os/wan). A small thread pool runs jobs; jobs live in memory. `dry_run` validates a
request and returns the price estimate without calling Google. Prices are recorded in docs/COSTS.md.
"""

from __future__ import annotations

import os
import re
import threading
import time
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import client, config

_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
_EXT = {"video/mp4": ".mp4", "video/webm": ".webm", "video/quicktime": ".mov"}
ASPECT_RATIOS = ["16:9", "9:16"]
BACKENDS = ("omni", "veo")

# Omni: USD per second of output by resolution (1080p and 4k are upscaled), from the Gemini API pricing page,
# 2026-11-24 (billed as output tokens: 1,931 / 5,792 / 8,688 / 17,376 tokens per second at $12 per 1M).
OMNI_MODELS: dict[str, dict] = {
    "gemini-omni-1.2-flash": {
        "name": "Gemini Omni 1.2 Flash",
        "resolutions": ["360p", "720p", "1080p", "4k"],
        "price_per_s": {"360p": 0.023, "720p": 0.0695, "1080p": 0.104, "4k": 0.209},
    },
}
OMNI_DURATION = (3, 15)
OMNI_INTERP_MAX_S = 10  # first + last frame interpolation and reference-to-video accept 3-10 s
OMNI_MAX_IMAGES = 6
OMNI_DEFAULT_DURATION = 10

# Veo on Vertex AI. Prices are third-party figures, not confirmed on Google's pricing page (see docs/COSTS.md).
VEO_MODELS: dict[str, dict] = {
    "veo-3.1-generate-001": {
        "name": "Veo 3.1",
        "resolutions": ["720p", "1080p", "4k"],
        "references": True,
        "price_per_s": {"audio": {"720p": 0.40, "1080p": 0.40, "4k": 0.60}, "silent": {"720p": 0.20, "1080p": 0.20}},
    },
    "veo-3.1-fast-generate-001": {
        "name": "Veo 3.1 Fast",
        "resolutions": ["720p", "1080p"],
        "references": True,
        "price_per_s": {"audio": {"720p": 0.15, "1080p": 0.15}, "silent": {"720p": 0.10, "1080p": 0.10}},
    },
    "veo-3.1-lite-generate-001": {
        "name": "Veo 3.1 Lite (preview)",
        "resolutions": ["720p", "1080p"],
        "references": False,
        "price_per_s": {},
    },
}
VEO_DURATIONS = (4, 6, 8)
VEO_MAX_REFERENCES = 3
VEO_DEFAULT_DURATION = 8
# Sent when the caller omits resolution, so the clip and the bill match the estimate whatever Google's default is.
DEFAULT_RESOLUTION = "720p"
ALIASES = {
    "omni": "gemini-omni-1.2-flash",
    "veo": "veo-3.1-generate-001",
    "veo-fast": "veo-3.1-fast-generate-001",
    "veo-lite": "veo-3.1-lite-generate-001",
}


class ServiceError(Exception):
    """Error with an HTTP-ish status code, surfaced by both the API and MCP layers."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- files


def _reserve_output(name: str | None, suffix: str) -> Path:
    """Reserve a new file under OUTPUT_DIR with O_CREAT|O_EXCL so concurrent processes never share a path."""
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", name or "").strip("-.")[:80]
    base = Path(stem).stem or f"video-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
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


def _media(p: Path) -> client.Media:
    return client.Media(p.read_bytes(), _MIME[p.suffix.lower()])


def save_upload(filename: str, raw: bytes) -> Path:
    """Store an uploaded input image under OUTPUT_DIR/inputs so a job can read it by path."""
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


# ---------------------------------------------------------------- planning (validation + estimate, no network)


def _resolve(backend: str | None, model: str | None) -> tuple[str, str]:
    """Backend and model id. A model alone picks its backend (veo-* is Vertex, gemini-* is Omni)."""
    m = ALIASES.get((model or "").strip(), (model or "").strip()) or None
    if backend:
        b = backend.strip().lower()
    elif m and m.startswith("veo-"):
        b = "veo"
    elif m and m.startswith("gemini-"):
        b = "omni"
    else:
        b = config.DEFAULT_BACKEND
    if b not in BACKENDS:
        raise ServiceError(f"Unknown backend {b!r}; use one of {list(BACKENDS)}")
    m = m or (config.OMNI_MODEL if b == "omni" else config.VEO_MODEL)
    if b == "omni" and not m.startswith("gemini-"):
        raise ServiceError(f"Model {m!r} is not an Omni model; use backend 'veo' for Veo models")
    if b == "veo" and not m.startswith("veo-"):
        raise ServiceError(f"Model {m!r} is not a Veo model; use backend 'omni' for Gemini models")
    return b, m


def plan(
    prompt: str,
    backend: str | None = None,
    model: str | None = None,
    image_path: str | None = None,
    last_frame_path: str | None = None,
    reference_image_paths: list[str] | None = None,
    aspect_ratio: str | None = None,
    resolution: str | None = None,
    duration_s: int | None = None,
    negative_prompt: str | None = None,
    seed: int | None = None,
    generate_audio: bool | None = None,
    output_name: str | None = None,
) -> dict:
    """Validate a request and price it. Raises ServiceError before anything is queued or billed."""
    if not prompt or not prompt.strip():
        raise ServiceError("prompt is empty")
    b, m = _resolve(backend, model)
    refs = [p for p in (reference_image_paths or []) if p]
    if last_frame_path and not image_path:
        raise ServiceError("last_frame_path needs image_path (the first frame)")
    if refs and image_path:
        raise ServiceError("use either image_path (first frame) or reference_image_paths, not both")
    if aspect_ratio and aspect_ratio not in ASPECT_RATIOS:
        raise ServiceError(f"aspect_ratio must be one of {ASPECT_RATIOS}")
    resolution = resolution.lower() if resolution else None

    if b == "omni":
        unsupported = [k for k, v in (("negative_prompt", negative_prompt), ("seed", seed)) if v is not None]
        if generate_audio is False:
            unsupported.append("generate_audio=false")
        if unsupported:
            raise ServiceError(
                f"Omni does not support {', '.join(unsupported)}: describe exclusions and sound in the prompt, "
                "or use backend 'veo'"
            )
        spec = OMNI_MODELS.get(m)
        lo, hi = OMNI_DURATION
        if last_frame_path or refs:
            hi = OMNI_INTERP_MAX_S
        if duration_s is not None and not lo <= duration_s <= hi:
            raise ServiceError(f"Omni duration_s must be {lo}-{hi} s for this request")
        if spec and resolution and resolution not in spec["resolutions"]:
            raise ServiceError(f"{m} supports resolution {spec['resolutions']}")
        if spec and resolution is None:
            resolution = DEFAULT_RESOLUTION
        if len(refs) > OMNI_MAX_IMAGES:
            raise ServiceError(f"Omni accepts at most {OMNI_MAX_IMAGES} reference images")
        seconds = duration_s or OMNI_DEFAULT_DURATION
        per_s = spec["price_per_s"].get(resolution) if spec else None
        audio = True
    else:
        spec = VEO_MODELS.get(m)
        if duration_s is not None and duration_s not in VEO_DURATIONS:
            raise ServiceError(f"Veo duration_s must be one of {list(VEO_DURATIONS)}")
        if refs:
            if spec and not spec["references"]:
                raise ServiceError(f"{m} does not support reference images")
            if len(refs) > VEO_MAX_REFERENCES:
                raise ServiceError(f"Veo accepts at most {VEO_MAX_REFERENCES} reference images")
            if duration_s not in (None, 8):
                raise ServiceError("Veo reference-image video is 8 s only")
        if spec and resolution and resolution not in spec["resolutions"]:
            raise ServiceError(f"{m} supports resolution {spec['resolutions']}")
        if spec and resolution is None:
            resolution = DEFAULT_RESOLUTION
        if seed is not None and not 0 <= seed <= 2**32 - 1:
            raise ServiceError("seed must be 0-4294967295")
        seconds = duration_s or VEO_DEFAULT_DURATION
        audio = generate_audio is not False
        per_s = spec["price_per_s"].get("audio" if audio else "silent", {}).get(resolution) if spec else None

    inputs = {
        "image_path": str(_input_image(image_path)) if image_path else None,
        "last_frame_path": str(_input_image(last_frame_path)) if last_frame_path else None,
        "reference_image_paths": [str(_input_image(p)) for p in refs],
    }
    mode = "reference-to-video" if refs else "image-to-video" if image_path else "text-to-video"
    return {
        "backend": b,
        "model": m,
        "mode": mode,
        "prompt": prompt,
        **inputs,
        "aspect_ratio": aspect_ratio,
        "resolution": resolution,
        "duration_s": seconds,
        "negative_prompt": negative_prompt,
        "seed": seed,
        "audio": audio,
        "output_name": output_name,
        "estimated_cost_usd": round(per_s * seconds, 2) if per_s is not None else None,
    }


# ---------------------------------------------------------------- generation (blocking, paid)


def generate(p: dict, on_progress=None) -> dict:
    """Render one planned clip (output of `plan`). Blocks for minutes; called from the job workers."""
    t0 = time.perf_counter()
    try:
        if p["backend"] == "omni":
            images = [_media(Path(x)) for x in (p["image_path"], p["last_frame_path"]) if x]
            images += [_media(Path(x)) for x in p["reference_image_paths"]]
            res = client.omni_generate(
                model=p["model"],
                prompt=p["prompt"],
                images=images,
                task="reference_to_video" if p["reference_image_paths"] else None,
                aspect_ratio=p["aspect_ratio"],
                resolution=p["resolution"],
                duration_s=p["duration_s"],
                on_progress=on_progress,
            )
        else:
            res = client.veo_generate(
                model=p["model"],
                prompt=p["prompt"],
                image=_media(Path(p["image_path"])) if p["image_path"] else None,
                last_frame=_media(Path(p["last_frame_path"])) if p["last_frame_path"] else None,
                references=[_media(Path(x)) for x in p["reference_image_paths"]],
                aspect_ratio=p["aspect_ratio"],
                resolution=p["resolution"],
                duration_s=p["duration_s"],
                negative_prompt=p["negative_prompt"],
                seed=p["seed"],
                generate_audio=p["audio"],
                on_progress=on_progress,
            )
    except client.VendorError as e:
        status = e.status if e.status in (400, 401, 403, 404, 422, 429, 504) else 502
        raise ServiceError(f"Google API error: {e}", status=status) from None
    result = {
        "backend": p["backend"],
        "model": p["model"],
        "mode": p["mode"],
        "duration_s": p["duration_s"],
        "audio": p["audio"],
        "estimated_cost_usd": p["estimated_cost_usd"],
        "vendor_id": res.vendor_id,
        "text": res.text,
        "usage": res.usage,
        "generation_time_s": round(time.perf_counter() - t0, 1),
    }
    if res.data is None:  # Veo wrote to the configured GCS bucket; nothing local
        return {**result, "path": None, "name": None, "remote_uri": res.remote_uri}
    out = _reserve_output(p["output_name"], _EXT.get(res.mime_type, ".mp4"))
    try:
        out.write_bytes(res.data)
    except BaseException:
        out.unlink(missing_ok=True)
        raise
    return {**result, "path": str(out), "name": out.name, "mime_type": res.mime_type, "bytes": len(res.data)}


# ---------------------------------------------------------------- jobs

_jobs: OrderedDict[str, dict] = OrderedDict()
_jobs_lock = threading.Lock()
_jobs_changed = threading.Condition(_jobs_lock)
_pool: ThreadPoolExecutor | None = None


def _public(job: dict) -> dict:
    return {k: v for k, v in job.items() if not k.startswith("_")}


def _update(job_id: str, **fields):
    with _jobs_changed:
        _jobs[job_id].update(fields)
        _jobs_changed.notify_all()


def _run_job(job_id: str):
    with _jobs_lock:
        job = _jobs[job_id]
    _update(job_id, status="running", phase="starting", started_at=time.time())
    try:
        result = generate(job["_plan"], on_progress=lambda phase: _update(job_id, phase=phase))
        _update(job_id, status="done", phase="done", result=result, finished_at=time.time())
    except ServiceError as e:
        _update(job_id, status="failed", phase="failed", error=str(e), finished_at=time.time())
    except Exception as e:  # noqa: BLE001 - a failed job must not kill the worker
        _update(job_id, status="failed", phase="failed", error=f"{type(e).__name__}: {e}", finished_at=time.time())
    finally:
        for path in job.get("_cleanup") or []:
            Path(path).unlink(missing_ok=True)


def submit(cleanup_paths: list[str] | None = None, dry_run: bool = False, **params) -> dict:
    """Validate, then queue a clip (paid) and return the job at once; or with dry_run return the plan only."""
    p = plan(**params)
    if dry_run:
        ready, reason = (client.omni_ready if p["backend"] == "omni" else client.veo_ready)()
        return {
            **{k: v for k, v in p.items() if k != "prompt"},
            "dry_run": True,
            "backend_ready": ready,
            "reason": reason,
        }
    global _pool
    job_id = uuid.uuid4().hex[:12]
    job = {
        "job_id": job_id,
        "status": "queued",
        "phase": "queued",
        "backend": p["backend"],
        "model": p["model"],
        "mode": p["mode"],
        "estimated_cost_usd": p["estimated_cost_usd"],
        "created_at": time.time(),
        "prompt": p["prompt"][:200],
        "result": None,
        "error": None,
        "_plan": p,
        "_cleanup": cleanup_paths,
    }
    with _jobs_changed:
        # MAX_JOBS only evicts finished jobs and WORKERS only bounds running ones, so cap the paid backlog here.
        queued = sum(1 for j in _jobs.values() if j["status"] == "queued")
        if queued >= config.MAX_QUEUED:
            raise ServiceError(
                f"{queued} clips already queued (GOOGLE_VIDEO_MAX_QUEUED={config.MAX_QUEUED}); "
                "wait for some to finish before submitting more",
                status=429,
            )
        _jobs[job_id] = job
        while len(_jobs) > config.MAX_JOBS:
            oldest = next(iter(_jobs))
            if _jobs[oldest]["status"] in ("queued", "running"):
                break
            _jobs.pop(oldest)
        if _pool is None:
            _pool = ThreadPoolExecutor(max_workers=max(1, config.WORKERS), thread_name_prefix="google-video")
        _pool.submit(_run_job, job_id)
    return _public(job)


def get_job(job_id: str, wait_s: float = 0.0) -> dict:
    """Current state of a job. With wait_s > 0, block up to that long (max 300 s) until it finishes or fails."""
    deadline = time.monotonic() + max(0.0, min(wait_s, 300.0))
    with _jobs_changed:
        job = _jobs.get(job_id)
        if job is None:
            raise ServiceError(f"Unknown job: {job_id} (jobs are kept in memory; a restart clears them)", status=404)
        # Hold the dict object: submit() may evict finished jobs from _jobs while we wait.
        while job["status"] in ("queued", "running"):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            _jobs_changed.wait(remaining)
        return _public(job)


def list_jobs() -> list[dict]:
    with _jobs_lock:
        return [_public(j) for j in reversed(_jobs.values())]


def list_models() -> dict:
    return {
        "omni": {"default": config.OMNI_MODEL, "models": OMNI_MODELS, "duration_s": list(OMNI_DURATION)},
        "veo": {"default": config.VEO_MODEL, "models": VEO_MODELS, "duration_s": list(VEO_DURATIONS)},
        "aliases": ALIASES,
        "aspect_ratios": ASPECT_RATIOS,
    }


def health() -> dict:
    """Local checks only: no request is sent to Google, so it costs nothing."""
    omni_ok, omni_why = client.omni_ready()
    veo_ok, veo_why = client.veo_ready()
    with _jobs_lock:
        active = sum(1 for j in _jobs.values() if j["status"] in ("queued", "running"))
    return {
        "status": "ok",
        "vendor": "Google (paid)",
        "default_backend": config.DEFAULT_BACKEND,
        "backends": {
            "omni": {"ready": omni_ok, "detail": omni_why, "model": config.OMNI_MODEL, "api": "Gemini API"},
            "veo": {
                "ready": veo_ok,
                "detail": veo_why,
                "model": config.VEO_MODEL,
                "api": "Vertex AI",
                "location": config.gcp_location(),
            },
        },
        "active_jobs": active,
        "output_dir": str(config.OUTPUT_DIR),
    }
