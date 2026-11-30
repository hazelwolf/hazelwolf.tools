"""HTTP API (FastAPI). Docs at /docs, OpenAPI at /openapi.json.

Clips take minutes, so /generate and /img2video queue a job and return 202 at once; poll /jobs/{job_id}.
Every job is a paid Google request; dry_run returns the plan and estimate without queuing anything.
"""

from __future__ import annotations

import anyio
import uvicorn
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import config, core


def _auth(authorization: str | None = Header(None)):
    if config.API_KEY and authorization != f"Bearer {config.API_KEY}":
        raise HTTPException(401, "Missing or invalid bearer token")


app = FastAPI(
    title="Google Video Service",
    version="0.1.0",
    description="Paid text/image-to-video with Google: Gemini Omni Flash (Gemini API, default) or Veo 3.1 "
    "(Vertex AI). Generation runs as background jobs; use dry_run to see the estimate first.",
    dependencies=[Depends(_auth)],
)


@app.exception_handler(core.ServiceError)
async def _service_error(_: Request, e: core.ServiceError):
    return JSONResponse({"error": str(e)}, status_code=e.status)


class GenerateRequest(BaseModel):
    prompt: str = Field(..., description="Subject, action, camera, lighting, style and sound, in plain sentences.")
    backend: str | None = Field(None, description="omni (Gemini API) or veo (Vertex AI). Default GOOGLE_VIDEO_BACKEND.")
    model: str | None = Field(None, description="Model id or alias (omni, veo, veo-fast, veo-lite).")
    image_path: str | None = Field(None, description="Local image to use as the first frame (image-to-video).")
    last_frame_path: str | None = Field(None, description="Local image for the last frame (needs image_path).")
    reference_image_paths: list[str] | None = Field(
        None, description="Local subject/style reference images (Omni up to 6, Veo up to 3)."
    )
    aspect_ratio: str | None = Field(None, description="16:9 (default) or 9:16.")
    resolution: str | None = Field(None, description="Omni: 360p, 720p, 1080p, 4k. Veo: 720p, 1080p, 4k (model).")
    duration_s: int | None = Field(None, description="Omni 3-15 (default 10). Veo 4, 6 or 8 (default 8).")
    negative_prompt: str | None = Field(None, description="Veo only.")
    seed: int | None = Field(None, description="Veo only.")
    generate_audio: bool | None = Field(None, description="Veo only (default true). Omni always has audio.")
    output_name: str | None = Field(None, description="Output file stem; a unique name is generated if omitted.")
    dry_run: bool = Field(False, description="Validate and return the cost estimate without calling Google.")


def _with_url(job: dict, request: Request) -> dict:
    res = job.get("result")
    if res and res.get("name"):
        res["url"] = f"{str(request.base_url).rstrip('/')}/files/{res['name']}"
    return job


async def _read_upload(upload: UploadFile) -> bytes:
    """Read an upload, rejecting anything over the configured limit before it is fully in memory."""
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    if upload.size is not None and upload.size > limit:
        raise core.ServiceError(f"Image exceeds {config.MAX_UPLOAD_MB} MB")
    raw = await upload.read(limit + 1)
    if len(raw) > limit:
        raise core.ServiceError(f"Image exceeds {config.MAX_UPLOAD_MB} MB")
    return raw


@app.get("/health", tags=["meta"])
def health():
    """Readiness of each backend (key / project + ADC). Local only: sends nothing to Google."""
    return core.health()


@app.get("/models", tags=["meta"])
def models():
    return core.list_models()


@app.post("/generate", status_code=202, tags=["video"])
def generate(req: GenerateRequest):
    return core.submit(**req.model_dump())


@app.post("/img2video", status_code=202, tags=["video"])
async def img2video(
    prompt: str = Form(...),
    image: UploadFile = File(..., description="First frame (png/jpg/webp)"),
    last_frame: UploadFile | None = File(None, description="Optional last frame"),
    backend: str | None = Form(None),
    model: str | None = Form(None),
    aspect_ratio: str | None = Form(None),
    resolution: str | None = Form(None),
    duration_s: int | None = Form(None),
    negative_prompt: str | None = Form(None),
    seed: int | None = Form(None),
    generate_audio: bool | None = Form(None),
    output_name: str | None = Form(None),
    dry_run: bool = Form(False),
):
    saved = [core.save_upload(image.filename or "", await _read_upload(image))]
    try:
        if last_frame is not None and last_frame.filename:
            saved.append(core.save_upload(last_frame.filename, await _read_upload(last_frame)))
        job = core.submit(
            cleanup_paths=None if dry_run else [str(p) for p in saved],
            dry_run=dry_run,
            prompt=prompt,
            backend=backend,
            model=model,
            image_path=str(saved[0]),
            last_frame_path=str(saved[1]) if len(saved) > 1 else None,
            aspect_ratio=aspect_ratio,
            resolution=resolution,
            duration_s=duration_s,
            negative_prompt=negative_prompt,
            seed=seed,
            generate_audio=generate_audio,
            output_name=output_name,
        )
    except BaseException:
        for p in saved:
            p.unlink(missing_ok=True)
        raise
    if dry_run:
        for p in saved:
            p.unlink(missing_ok=True)
    return job


@app.get("/jobs", tags=["video"])
def list_jobs(request: Request):
    return [_with_url(j, request) for j in core.list_jobs()]


@app.get("/jobs/{job_id}", tags=["video"])
async def get_job(job_id: str, request: Request, wait_s: float = 0.0):
    """With ?wait_s=N, hold the request up to N seconds (max 300) until the job finishes."""
    job = await anyio.to_thread.run_sync(lambda: core.get_job(job_id, wait_s))
    return _with_url(job, request)


@app.get("/files/{name}", tags=["video"])
def get_file(name: str):
    return FileResponse(core.output_file(name), media_type="video/mp4")


def main():
    uvicorn.run("google_video_service.api:app", host=config.API_HOST, port=config.API_PORT, reload=False)


if __name__ == "__main__":
    main()
