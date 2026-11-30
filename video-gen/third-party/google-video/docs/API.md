# HTTP API

```bash
uv run --directory video-gen/third-party/google-video google-video-api   # http://127.0.0.1:8160
```

OpenAPI at `/openapi.json`, interactive docs at `/docs`. `/health` and `/models` work with nothing configured.

**Billing:** every job queued by `/generate` or `/img2video` is a paid Google request (see [COSTS.md](COSTS.md)).
`dry_run: true` validates and estimates without queuing.

## Auth

If `GOOGLE_VIDEO_API_KEY` is set, every request needs `Authorization: Bearer <GOOGLE_VIDEO_API_KEY>`. Google
credentials (Gemini key, ADC) stay on the server and are never accepted from clients.

## Errors

`{"error": "<message>"}`. Validation fails before queuing with 400 (bad input) or 404 (missing input file, unknown
job or file), or 429 when `GOOGLE_VIDEO_MAX_QUEUED` clips (default 10) are already waiting for a worker. Failures while a job runs (no credentials, Google refusal, quota, safety filter, timeout) end the
job with `status: "failed"` and an `error` message starting with `Google API error:`.

## Endpoints

### `GET /health`

```json
{"status": "ok", "vendor": "Google (paid)", "default_backend": "omni",
 "backends": {
   "omni": {"ready": true, "detail": "Gemini API key configured", "model": "gemini-omni-1.2-flash", "api": "Gemini API"},
   "veo": {"ready": false, "detail": "set GOOGLE_VIDEO_GCP_PROJECT (or GOOGLE_CLOUD_PROJECT) in the root .env",
           "model": "veo-3.1-generate-001", "api": "Vertex AI", "location": "us-central1"}},
 "active_jobs": 0, "output_dir": "/abs/outputs"}
```

### `GET /models`

Models per backend with resolutions, durations, reference support and price per second; aliases; aspect ratios.

### `POST /generate` → 202

| Field | Type | Default | Notes |
|---|---|---|---|
| `prompt` | string | required | Subject, action, camera, light, style, sound |
| `backend` | string | `GOOGLE_VIDEO_BACKEND` | `omni` or `veo`; a `veo-*` model implies `veo` |
| `model` | string | backend default | Aliases: `omni`, `veo`, `veo-fast`, `veo-lite` |
| `image_path` | string | – | First frame (local file on the server) |
| `last_frame_path` | string | – | Last frame; needs `image_path` |
| `reference_image_paths` | string[] | – | Subject/style refs instead of a first frame (Omni ≤6, Veo ≤3) |
| `aspect_ratio` | string | `16:9` | `16:9` or `9:16` |
| `resolution` | string | `720p` | Omni `360p 720p 1080p 4k`; Veo `720p 1080p` (+`4k` on veo-3.1-generate-001) |
| `duration_s` | int | Omni 10, Veo 8 | Omni 3-15 (3-10 with last frame or refs); Veo 4/6/8 (refs: 8) |
| `negative_prompt` | string | – | Veo only |
| `seed` | int | – | Veo only |
| `generate_audio` | bool | true | Veo only; Omni always has audio |
| `output_name` | string | generated | File stem |
| `dry_run` | bool | false | Plan + estimate + backend readiness, nothing queued |

```bash
curl -s localhost:8160/generate -H 'Content-Type: application/json' \
  -d '{"prompt": "A paper boat drifts down a rain-filled gutter, low tracking shot, rain patter", "duration_s": 6, "output_name": "boat"}'
```

```json
{"job_id": "a1b2c3d4e5f6", "status": "queued", "phase": "queued", "backend": "omni", "model": "gemini-omni-1.2-flash",
 "mode": "text-to-video", "estimated_cost_usd": 0.42, "created_at": 1795000000.0, "prompt": "A paper boat ...",
 "result": null, "error": null}
```

Veo for one request:

```bash
curl -s localhost:8160/generate -H 'Content-Type: application/json' \
  -d '{"prompt": "A fox trots through fresh snow at dawn", "backend": "veo", "duration_s": 8, "negative_prompt": "blurry", "seed": 7}'
```

### `POST /img2video` → 202

Multipart form: `prompt`, `image` (first frame), optional `last_frame`, and any of `backend`, `model`,
`aspect_ratio`, `resolution`, `duration_s`, `negative_prompt`, `seed`, `generate_audio`, `output_name`, `dry_run`.
Uploads are deleted when the job ends.

```bash
curl -s localhost:8160/img2video -F prompt='The lantern flickers and the camera slowly pushes in' -F image=@/abs/frame.png -F duration_s=5
```

### `GET /jobs/{job_id}?wait_s=N`

Holds up to `N` seconds (max 300) until the job finishes. While running, `phase` is `starting`, `submitting`,
`generating` or `downloading`. When done:

```json
{"job_id": "a1b2c3d4e5f6", "status": "done", "phase": "done", "result": {
  "backend": "omni", "model": "gemini-omni-1.2-flash", "mode": "text-to-video", "duration_s": 6, "audio": true,
  "estimated_cost_usd": 0.42, "vendor_id": "...", "text": "", "usage": {"total_output_tokens": 34752},
  "generation_time_s": 95.3, "path": "/abs/outputs/boat.mp4", "name": "boat.mp4", "mime_type": "video/mp4",
  "bytes": 5123456, "url": "http://127.0.0.1:8160/files/boat.mp4"}, "error": null}
```

With `GOOGLE_VIDEO_VEO_OUTPUT_GCS_URI` set, a Veo result has `path: null` and `remote_uri: "gs://..."`.

### `GET /jobs`

All jobs in this process, newest first (in memory; a restart clears them).

### `GET /files/{name}`

Serves a finished MP4.

## Postman

Import `postman/google-video.postman_collection.json` and `postman/google-video.postman_environment.json` (or
import `http://127.0.0.1:8160/openapi.json`). Set `baseUrl`. Set `apiKey` only if `GOOGLE_VIDEO_API_KEY` is set.
Google credentials are not Postman variables. Run "Generate (dry run)" first: it is free.
