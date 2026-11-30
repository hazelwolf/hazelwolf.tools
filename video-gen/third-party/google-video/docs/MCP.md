# MCP server

```bash
uv run --directory <tool dir> google-video-mcp                               # stdio (default)
uv run --directory <tool dir> google-video-mcp --transport streamable-http   # http://127.0.0.1:8161/mcp
```

Env (root `.env`): `GEMINI_API_KEY` for `omni`; `GOOGLE_VIDEO_GCP_PROJECT` + ADC (`gcloud auth
application-default login`) for `veo`; `GOOGLE_VIDEO_BACKEND` for the default. The server starts with nothing
configured, and `check_health` shows what is missing for each backend.

**Billing:** every `generate_video` without `dry_run` queues a paid clip. Tell the user the estimate and get a yes.

Clips take one to several minutes, so they run as **background jobs** inside the MCP process: `generate_video`
returns a job at once, and `get_video_job` waits for and reports it. Jobs end with the process; finished MP4s stay
in `outputs/`.

## Tools

| Tool | Params | Returns |
|---|---|---|
| `check_health` | – | `{default_backend, backends: {omni: {ready, detail, model}, veo: {ready, detail, model, location}}, active_jobs}` (free) |
| `list_video_models` | – | models per backend, resolutions, durations, price per second, aliases (free) |
| `generate_video` | `prompt`, `backend?`, `model?`, `image_path?`, `last_frame_path?`, `reference_image_paths?`, `aspect_ratio?`, `resolution?`, `duration_s?`, `negative_prompt?` (veo), `seed?` (veo), `generate_audio?` (veo), `output_name?`, `dry_run=false` | `{job_id, status: "queued", backend, model, estimated_cost_usd, ...}` or, with `dry_run`, the plan plus `backend_ready` |
| `get_video_job` | `job_id`, `wait_s=45` (max 300) | `{status, phase, result?, error?, ...}` |
| `list_video_jobs` | – | all jobs, newest first |

`result` on a finished job: `{path, name, backend, model, mode, duration_s, audio, estimated_cost_usd, vendor_id,
usage, generation_time_s, mime_type, bytes}`.

Example flow:

```json
{"tool": "generate_video", "arguments": {"prompt": "Slow dolly through a misty pine forest at sunrise, birdsong", "duration_s": 8, "dry_run": true}}
{"tool": "generate_video", "arguments": {"prompt": "Slow dolly through a misty pine forest at sunrise, birdsong", "duration_s": 8, "output_name": "forest"}}
{"tool": "get_video_job", "arguments": {"job_id": "a1b2c3d4e5f6"}}
{"tool": "generate_video", "arguments": {"prompt": "The statue turns its head", "image_path": "/abs/statue.png", "backend": "veo", "duration_s": 6}}
```

Validation errors (bad duration or resolution, an Omni-unsupported option, a missing file) are raised by
`generate_video` before anything is queued or billed, as is a full queue (`GOOGLE_VIDEO_MAX_QUEUED` clips, default
10, already waiting for a worker).

## Testing

```bash
uv run pytest
npx @modelcontextprotocol/inspector uv run --directory "$(pwd)" google-video-mcp
```

From the repo root, `skills/hazelwolf/hw test google-video` (once that command is on `main`) starts the server
over stdio, lists its tools and calls `check_health`.
