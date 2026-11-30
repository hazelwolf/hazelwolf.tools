# Design

## Goal

Give agents a paid, cloud option next to the local MLX image tools: Google's Nano Banana models for text-to-image
and image editing with reference images, with the same three surfaces as every other tool (HTTP API, MCP, skill).

## Layout decision

`INSTRUCTIONS.md` groups tools by domain first (`image-gen`, `video-gen`, ...) and reserves `creative/` for
workflow hosts that span media types (ComfyUI). Google's image and video APIs are separate products with different
call shapes (one synchronous request for an image; a long-running job for a video), so they are two tools:
`image-gen/third-party/nanobanana` (this one) and `video-gen/third-party/google-video`. Each keeps its own
venv, docs and skill, and they only share the `GEMINI_API_KEY` variable.

## Architecture

```
api.py / mcp_server.py  ->  core.py  ->  client.py  ->  google-genai SDK (interactions.create)
```

- `client.py` is the only module that imports `google.genai`. It builds one SDK client per key (lazily, so the
  server starts and `/health` works without a key), sends one request, and converts the SDK's several error
  families into `VendorError(message, status)`.
- `core.py` owns validation (model, aspect ratio, size, number of input images), the price table, `dry_run`,
  output naming (`O_CREAT|O_EXCL`), and maps vendor errors to `ServiceError` statuses (400/401/403/404/422/429 pass
  through, everything else is 502).
- Text-to-image and editing are one function: input images are optional. That matches the API, where an edit is
  just a prompt with images attached, and keeps one MCP tool for agents to learn.

## Decisions

- **Interactions API, not `generate_content`.** Google's current image-generation docs only document
  `client.interactions.create` with `response_format={"type": "image", "aspect_ratio", "image_size"}`; the request
  and response shapes were checked against the SDK's own pydantic types (`CreateModelInteraction`, `Interaction`).
- **Synchronous calls.** An image takes seconds to about a minute, within MCP and HTTP timeouts, so there is no job
  queue (unlike the video tool).
- **Unknown `gemini-*` ids pass through.** Google ships image models often; a new id works at once, without
  validation or an estimate.
- **Health is free.** It only checks that a key is set. Validating the key would need a request to Google.
- **Key name.** `GEMINI_API_KEY` is the SDK's own variable and is shared with other Google tools;
  `NANOBANANA_GEMINI_API_KEY` overrides it. `NANOBANANA_API_KEY` keeps its workspace-wide meaning (bearer token for
  our HTTP API).
- **Default `store`.** The tool does not set `store`, so Google's default interaction retention applies; it does not
  use `previous_interaction_id` multi-turn edits, since inputs are passed as files each time.

## Open questions

- Google Search grounding (`tools=[{"type": "google_search"}]`) and `thinking_level` are not exposed yet.
- Multiple output images per call and the Batch API (half price) are not used.
