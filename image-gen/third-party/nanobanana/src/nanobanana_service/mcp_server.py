"""MCP server (stdio by default; --transport streamable-http for HTTP).

Images move by file path, never base64. Generation is a paid Gemini API call.
"""

from __future__ import annotations

import argparse

import anyio
from mcp.server.fastmcp import FastMCP

from . import config, core

mcp = FastMCP("nanobanana", host=config.API_HOST, port=config.MCP_PORT)


async def _run(fn, *args, **kwargs):
    try:
        return await anyio.to_thread.run_sync(lambda: fn(*args, **kwargs))
    except core.ServiceError as e:
        raise ValueError(str(e)) from None


@mcp.tool()
async def check_health() -> dict:
    """Check the Nano Banana tool: whether a Gemini API key is configured (key_configured), the default model and the output folder. Free: it sends nothing to Google."""
    return await _run(core.health)


@mcp.tool()
async def list_image_models() -> list[dict]:
    """The Nano Banana models this tool knows, with supported sizes, aspect ratios, input-image limits and the list price per image in USD. Free."""
    return await _run(core.list_models)


@mcp.tool()
async def generate_image(
    prompt: str,
    model: str | None = None,
    image_paths: list[str] | None = None,
    aspect_ratio: str | None = None,
    image_size: str | None = None,
    output_name: str | None = None,
    dry_run: bool = False,
) -> dict:
    """Generate or edit an image with Google's Nano Banana (Gemini image models) through the paid Gemini API. Returns {path, name, model, estimated_cost_usd, text, ...}; the image is saved locally.

    COSTS MONEY: each call bills the user's Gemini API key (about $0.03-0.24 per image depending on model and size; see list_image_models). Confirm with the user before bulk or 4K/Pro jobs. Use dry_run=true to validate the request and see the estimate without calling Google. For free local images, use the imagegen tool instead.

    Without image_paths it is text-to-image. With image_paths it edits the first image or uses the images as references (people, products, objects, style) as the prompt describes, e.g. "Put the cat from image 1 on the sofa in image 2". All images carry Google's invisible SynthID watermark.

    Args:
        prompt: What to draw or what to change, in plain sentences. Nano Banana renders legible text well; quote the exact words.
        model: gemini-nano-banana-2.1 (default, alias "2.1"), gemini-3-pro-image ("pro", best quality, ~4x price), gemini-3.1-flash-image ("2"), gemini-3.1-flash-lite-image ("lite", cheapest, 1K only). Any other gemini-* image id is passed through.
        image_paths: Absolute local paths (png/jpg/webp) of images to edit or use as references; up to 14.
        aspect_ratio: 1:1, 2:3, 3:2, 3:4, 4:3, 4:5, 5:4, 9:16, 16:9, 21:9 (Flash models also 1:4, 4:1, 1:8, 8:1). Default: the first input image's ratio, else 1:1.
        image_size: "1K" (default), "2K", "4K"; "512" only on gemini-3.1-flash-image; lite is 1K only. Larger costs more.
        output_name: Output file stem.
        dry_run: true = check parameters and return the cost estimate only; nothing is generated or billed.
    """
    return await _run(
        core.generate,
        prompt=prompt,
        model=model,
        image_paths=image_paths,
        aspect_ratio=aspect_ratio,
        image_size=image_size,
        output_name=output_name,
        dry_run=dry_run,
    )


def main():
    parser = argparse.ArgumentParser(description="Nano Banana image MCP server")
    parser.add_argument("--transport", choices=["stdio", "streamable-http", "sse"], default="stdio")
    args = parser.parse_args()
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
