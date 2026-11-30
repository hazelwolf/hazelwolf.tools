# HTTP API

```bash
uv run --directory image-gen/third-party/nanobanana nanobanana-api   # http://127.0.0.1:8170
```

OpenAPI at `/openapi.json`, interactive docs at `/docs`. Needs `GEMINI_API_KEY` in the root `.env` for generation;
`/health` and `/models` work without it.

**Billing:** `/generate` and `/edit` without `dry_run` are paid Gemini API calls (see [COSTS.md](COSTS.md)).

## Auth

If `NANOBANANA_API_KEY` is set, every request needs `Authorization: Bearer <NANOBANANA_API_KEY>`. This protects our
server only; the Google key never leaves the server and is never accepted from clients.

## Errors

`{"error": "<message>"}` with a status: 400 bad input, 401 no Gemini key or Google rejected it, 403 Google denied
the request, 404 missing input file or output, 422 Google returned no image (its text reply is in the message, for
example a safety refusal), 429 Google rate limit or quota, 502 any other Google failure.

## Endpoints

### `GET /health`

```bash
curl -s localhost:8170/health
```

```json
{"status": "ok", "vendor": "Google Gemini API (paid)", "key_configured": true, "default_model": "gemini-nano-banana-2.1",
 "models": ["gemini-3-pro-image", "..."], "aliases": {"pro": "gemini-3-pro-image", "...": "..."}, "output_dir": "/abs/outputs"}
```

### `GET /models`

Each known model with `sizes`, `aspect_ratios`, `max_images` and `price_usd` per size.

### `POST /generate`

JSON body. Text-to-image, or editing when `image_paths` (local files on the server machine) are given.

| Field | Type | Default | Notes |
|---|---|---|---|
| `prompt` | string | required | What to draw or change |
| `model` | string | `NANOBANANA_MODEL` | Id or alias: `2.1`, `pro`, `2`, `lite` |
| `image_paths` | string[] | none | Up to 14 images to edit or use as references |
| `aspect_ratio` | string | input image's, else `1:1` | `1:1 2:3 3:2 3:4 4:3 4:5 5:4 9:16 16:9 21:9`; Flash also `1:4 4:1 1:8 8:1` |
| `image_size` | string | `1K` | `512` (Nano Banana 2 only), `1K`, `2K`, `4K` |
| `output_name` | string | generated | File stem; `-2`, `-3` ... appended on collision |
| `dry_run` | bool | false | Validate and estimate only; nothing is sent to Google |

```bash
curl -s localhost:8170/generate -H 'Content-Type: application/json' \
  -d '{"prompt": "A neon sign that reads \"OPEN LATE\" above a rainy noodle bar, night photo", "aspect_ratio": "16:9", "output_name": "noodle"}'
```

```json
{"model": "gemini-nano-banana-2.1", "mode": "text-to-image", "input_images": [], "aspect_ratio": "16:9",
 "image_size": "1K", "estimated_cost_usd": 0.0336, "path": "/abs/outputs/noodle.png", "name": "noodle.png",
 "mime_type": "image/png", "bytes": 1534012, "text": "", "interaction_id": "...", "usage": {"total_tokens": 1400},
 "generation_time_s": 8.2, "url": "http://127.0.0.1:8170/files/noodle.png"}
```

Edit a local image with Pro:

```bash
curl -s localhost:8170/generate -H 'Content-Type: application/json' \
  -d '{"prompt": "Replace the sky with a stormy sunset, keep everything else", "image_paths": ["/abs/photo.jpg"], "model": "pro"}'
```

Dry run: add `"dry_run": true`; the response has the plan fields, `"dry_run": true` and `key_configured`, no `path`.

### `POST /edit`

Multipart form: `prompt`, one or more `images` files (png/jpg/webp, up to `NANOBANANA_MAX_UPLOAD_MB` each), and
optional `model`, `aspect_ratio`, `image_size`, `output_name`, `dry_run`. Same response as `/generate`. Uploads are
deleted after the call.

```bash
curl -s localhost:8170/edit -F prompt='Put the mug from image 1 on the desk in image 2' \
  -F images=@/abs/mug.png -F images=@/abs/desk.jpg -F image_size=2K
```

### `GET /files/{name}`

Serves a generated image from the output folder.

## Postman

Import `postman/nanobanana.postman_collection.json` and `postman/nanobanana.postman_environment.json` (or import
`http://127.0.0.1:8170/openapi.json`). Set `baseUrl`; set `apiKey` only if `NANOBANANA_API_KEY` is set. The
Google key is not a Postman variable: it stays in the server's `.env`. Run "Generate (dry run)" first: it is free.
