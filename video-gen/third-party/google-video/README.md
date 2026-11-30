# Google video (Gemini Omni Flash / Veo 3.1, paid APIs)

Text-to-video and image-to-video with Google's paid video models, exposed as an HTTP API, an MCP server and the
`/google-video` skill. Two backends sit behind one job queue, and you pick one per request or set a default:

| Backend | Model (default) | API and auth | Clip | Audio |
|---|---|---|---|---|
| `omni` (default) | `gemini-omni-1.2-flash` | Gemini API, `GEMINI_API_KEY` | 3-15 s, 360p-4k, 16:9 / 9:16 | always on, follows the prompt |
| `veo` | `veo-3.1-generate-001` (also `-fast-`, `-lite-` preview) | Vertex AI, GCP project + Application Default Credentials | 4 / 6 / 8 s, 720p-4k, 16:9 / 9:16 | optional (`generate_audio`) |

Why two: Google shut down the Veo 3.1 preview models in the Gemini API on 2026-10-22, so Veo can no longer be
reached with a Gemini API key. Its successor there is Gemini Omni Flash. GA Veo 3.1 lives on Vertex AI (Gemini
Enterprise Agent Platform), which needs a Google Cloud project instead of an API key.

A thin client over the official [`google-genai`](https://pypi.org/project/google-genai/) SDK (3.6.1 tested,
pinned `<4`). There are no weights and no GPU, and **every clip is billed**: about $0.70 for 10 s of Omni at 720p,
and about $3.20 for 8 s of Veo 3.1 with audio. See [docs/COSTS.md](docs/COSTS.md). For free local clips use
`video-gen/os/ltx` or `video-gen/os/wan`.

- Omni docs: https://ai.google.dev/gemini-api/docs/video (now at aistudio.google.com/docs/video), Interactions API
  (`client.interactions.create`)
- Veo docs: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/veo/3-1-generate, Vertex
  `models.generate_videos` long-running operation
- Terms: [Gemini API Additional Terms](https://ai.google.dev/gemini-api/terms) (Omni),
  [Google Cloud Service Specific Terms](https://cloud.google.com/terms/service-terms) (Veo on Vertex)

## Setup

Omni (default):

1. Create a key at https://aistudio.google.com/apikey on a billed project (Omni has no free tier).
2. Put `GEMINI_API_KEY=...` in the workspace root `.env` (shared with `nanobanana`). `GOOGLE_VIDEO_GEMINI_API_KEY`
   overrides it for this tool.

Veo on Vertex AI (optional):

1. Enable the Vertex AI API on a Google Cloud project with billing, and give your account the Vertex AI User role.
2. `gcloud auth application-default login`. This stores Application Default Credentials outside the repo.
3. Set `GOOGLE_VIDEO_GCP_PROJECT=<project id>` (or `GOOGLE_CLOUD_PROJECT`), and optionally
   `GOOGLE_VIDEO_GCP_LOCATION` (default `us-central1`, the documented Veo region).

Then from this folder:

```bash
uv sync
uv run pytest                 # fakes + real SDK on mocked HTTP: no network, no key, nothing billed
uv run google-video-api       # http://127.0.0.1:8160/docs
uv run google-video-mcp       # MCP over stdio
```

`check_health` / `GET /health` report each backend's readiness separately (key present; project set and ADC
found). They are local checks and never call Google.

## Config (root `.env`)

| Variable | Default | Meaning |
|---|---|---|
| `GOOGLE_VIDEO_BACKEND` | `omni` | Default backend (`omni` or `veo`); requests can override it |
| `GEMINI_API_KEY` / `GOOGLE_VIDEO_GEMINI_API_KEY` | – | Gemini API key for `omni` (tool-specific one wins) |
| `GOOGLE_VIDEO_OMNI_MODEL` | `gemini-omni-1.2-flash` | Default Omni model |
| `GOOGLE_VIDEO_GCP_PROJECT` / `GOOGLE_CLOUD_PROJECT` | – | Vertex project for `veo` |
| `GOOGLE_VIDEO_GCP_LOCATION` | `us-central1` | Vertex location |
| `GOOGLE_VIDEO_VEO_MODEL` | `veo-3.1-generate-001` | Default Veo model |
| `GOOGLE_VIDEO_VEO_OUTPUT_GCS_URI` | – | `gs://` prefix to keep Veo output in Cloud Storage instead of returning bytes |
| `GOOGLE_VIDEO_OUTPUT_DIR` | `outputs/` | Where MP4s are written |
| `GOOGLE_VIDEO_TIMEOUT_S` / `GOOGLE_VIDEO_POLL_S` | `900` / `10` | Per-clip deadline / Veo poll interval |
| `GOOGLE_VIDEO_WORKERS` / `GOOGLE_VIDEO_MAX_JOBS` | `2` / `100` | Clips rendered at once / finished jobs kept in memory |
| `GOOGLE_VIDEO_MAX_QUEUED` | `10` | Clips waiting for a worker; further submits get 429 |
| `GOOGLE_VIDEO_PORT` / `GOOGLE_VIDEO_MCP_PORT` | `8160` / `8161` | HTTP API / streamable-HTTP MCP ports |
| `GOOGLE_VIDEO_API_KEY` | – | Optional bearer token for **our** HTTP API (not a Google key) |
| `GOOGLE_VIDEO_MAX_UPLOAD_MB` | `20` | Largest input image |

Docs: [API](docs/API.md), [MCP](docs/MCP.md), [agent configs](docs/AGENTS.md), [design](docs/DESIGN.md),
[costs](docs/COSTS.md), [changelog](CHANGELOG.md).
