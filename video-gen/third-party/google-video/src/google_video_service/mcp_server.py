"""MCP server (stdio by default; --transport streamable-http for HTTP).

Clips run as background jobs inside this process: generate_video returns a job id at once, get_video_job reports
progress and the result. Videos move by file path, never base64. Every job is a paid Google request.
"""

from __future__ import annotations

import argparse

import anyio
from mcp.server.fastmcp import FastMCP

from . import config, core

mcp = FastMCP("google-video", host=config.API_HOST, port=config.MCP_PORT)


async def _run(fn, *args, **kwargs):
    try:
        return await anyio.to_thread.run_sync(lambda: fn(*args, **kwargs))
    except core.ServiceError as e:
        raise ValueError(str(e)) from None


@mcp.tool()
async def check_health() -> dict:
    """Check the Google video tool: which backends are ready (omni needs a Gemini API key; veo needs a GCP project and Application Default Credentials), the default backend and active jobs. Free: it sends nothing to Google."""
    return await _run(core.health)


@mcp.tool()
async def list_video_models() -> dict:
    """Models per backend with resolutions, durations and the estimated price per second in USD. Free."""
    return await _run(core.list_models)


@mcp.tool()
async def generate_video(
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
    dry_run: bool = False,
) -> dict:
    """Queue a text-to-video or image-to-video clip with Google's paid video models. Returns a job at once ({job_id, status, estimated_cost_usd}); call get_video_job to follow it and get the MP4 path.

    COSTS MONEY: a 10 s Omni clip at 720p is about $0.70; Veo 3.1 is about $0.40 per second with audio ($3.20 for 8 s). Tell the user the estimate and get a yes before queuing; use dry_run=true to get the estimate without calling Google. For free local clips use the ltx or wan tools.

    Backends: "omni" (default, Gemini Omni Flash via the Gemini API: 3-15 s, sound always on, follows sound and dialogue described in the prompt) or "veo" (Veo 3.1 on Vertex AI: 4/6/8 s, negative_prompt, seed, audio on/off). A clip takes one to several minutes.

    Args:
        prompt: Subject and action, camera movement, lighting, style, and the sound or dialogue you want, in plain sentences.
        backend: "omni" or "veo". If omitted, a veo-* model picks veo, otherwise GOOGLE_VIDEO_BACKEND (omni).
        model: Omni: gemini-omni-1.2-flash ("omni"). Veo: veo-3.1-generate-001 ("veo"), veo-3.1-fast-generate-001 ("veo-fast", cheaper), veo-3.1-lite-generate-001 ("veo-lite", preview).
        image_path: Absolute path of a local image to animate as the first frame.
        last_frame_path: Absolute path of the last frame (with image_path; Omni then allows 3-10 s).
        reference_image_paths: Absolute paths of subject/style references instead of a first frame (Omni up to 6, 3-10 s; Veo up to 3, 8 s only, not on lite).
        aspect_ratio: "16:9" (default) or "9:16".
        resolution: Omni "360p", "720p" (default), "1080p", "4k" (upscaled, cost more). Veo "720p" (default), "1080p", "4k" (veo-3.1-generate-001 only).
        duration_s: Omni 3-15 (default 10). Veo 4, 6 or 8 (default 8).
        negative_prompt: Veo only. What to avoid.
        seed: Veo only. 0-4294967295.
        generate_audio: Veo only; false makes a silent clip at a lower price. Omni always generates audio.
        output_name: Output file stem.
        dry_run: true = validate and return the estimate and backend readiness; nothing is queued or billed.
    """
    return await _run(
        core.submit,
        dry_run=dry_run,
        prompt=prompt,
        backend=backend,
        model=model,
        image_path=image_path,
        last_frame_path=last_frame_path,
        reference_image_paths=reference_image_paths,
        aspect_ratio=aspect_ratio,
        resolution=resolution,
        duration_s=duration_s,
        negative_prompt=negative_prompt,
        seed=seed,
        generate_audio=generate_audio,
        output_name=output_name,
    )


@mcp.tool()
async def get_video_job(job_id: str, wait_s: float = 45) -> dict:
    """Status of a video job: status (queued/running/done/failed), phase while running, result (path, duration, backend, model, estimated cost) when done, error when failed.

    Waits up to wait_s seconds (max 300, default 45) for the job to finish before answering, so one call per minute is enough."""
    return await _run(core.get_job, job_id, wait_s)


@mcp.tool()
async def list_video_jobs() -> list[dict]:
    """All jobs in this server process, newest first. Jobs are kept in memory and cleared when the server restarts; finished MP4s stay in outputs/."""
    return await _run(core.list_jobs)


def main():
    parser = argparse.ArgumentParser(description="Google video MCP server")
    parser.add_argument("--transport", choices=["stdio", "streamable-http", "sse"], default="stdio")
    args = parser.parse_args()
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
