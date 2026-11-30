"""HTTP API (FastAPI). Docs at /docs, OpenAPI at /openapi.json.

Every /generate and /edit call without dry_run is a paid Gemini API request.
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
    title="Nano Banana Image Service",
    version="0.1.0",
    description="Text-to-image and image editing with Google's Nano Banana models (Gemini API). "
    "Paid: each generation is billed to the Gemini API key; use dry_run to see the estimate first.",
    dependencies=[Depends(_auth)],
)


@app.exception_handler(core.ServiceError)
async def _service_error(_: Request, e: core.ServiceError):
    return JSONResponse({"error": str(e)}, status_code=e.status)


class GenerateRequest(BaseModel):
    prompt: str = Field(..., description="What to draw, or for edits what to change. Plain sentences work best.")
    model: str | None = Field(None, description="Model id or alias (pro, lite, 2, 2.1). Default NANOBANANA_MODEL.")
    image_paths: list[str] | None = Field(
        None, description="Local images to edit or use as references (subjects, objects, style). Up to 14."
    )
    aspect_ratio: str | None = Field(None, description="e.g. 1:1, 16:9, 9:16, 4:3. Default: first input image or 1:1.")
    image_size: str | None = Field(None, description="512, 1K, 2K or 4K (per model). Default 1K.")
    output_name: str | None = Field(None, description="Output file stem; a unique name is generated if omitted.")
    dry_run: bool = Field(False, description="Validate and return the cost estimate without calling Google.")


def _with_url(result: dict, request: Request) -> dict:
    if result.get("name"):
        result["url"] = f"{str(request.base_url).rstrip('/')}/files/{result['name']}"
    return result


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
    """Local check: whether a key is configured. Sends nothing to Google."""
    return core.health()


@app.get("/models", tags=["meta"])
def models():
    return core.list_models()


@app.post("/generate", tags=["image"])
async def generate(req: GenerateRequest, request: Request):
    """Text-to-image, or editing when image_paths (local files on this machine) are given."""
    result = await anyio.to_thread.run_sync(lambda: core.generate(**req.model_dump()))
    return _with_url(result, request)


@app.post("/edit", tags=["image"])
async def edit(
    request: Request,
    prompt: str = Form(...),
    images: list[UploadFile] = File(..., description="Image(s) to edit or use as references (png/jpg/webp)"),
    model: str | None = Form(None),
    aspect_ratio: str | None = Form(None),
    image_size: str | None = Form(None),
    output_name: str | None = Form(None),
    dry_run: bool = Form(False),
):
    """Same as /generate with uploaded images instead of local paths."""
    saved = []
    try:
        for upload in images:
            saved.append(core.save_upload(upload.filename or "", await _read_upload(upload)))
        result = await anyio.to_thread.run_sync(
            lambda: core.generate(
                prompt=prompt,
                model=model,
                image_paths=[str(p) for p in saved],
                aspect_ratio=aspect_ratio,
                image_size=image_size,
                output_name=output_name,
                dry_run=dry_run,
            )
        )
    finally:
        for p in saved:
            p.unlink(missing_ok=True)
    result.pop("input_images", None)  # temporary upload paths, already deleted
    return _with_url(result, request)


@app.get("/files/{name}", tags=["image"])
def get_file(name: str):
    path = core.output_file(name)
    return FileResponse(path, media_type=core.media_type(path))


def main():
    uvicorn.run("nanobanana_service.api:app", host=config.API_HOST, port=config.API_PORT, reload=False)


if __name__ == "__main__":
    main()
