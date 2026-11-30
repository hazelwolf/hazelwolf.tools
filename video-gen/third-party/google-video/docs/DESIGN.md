# Design

## Goal

A paid, cloud video option next to the local MLX tools (ltx, wan): Google's video models for text-to-video and
image-to-video, with the same three surfaces as every tool (HTTP API, MCP, skill).

## Why two backends

The brief asked for Veo through a Gemini API key. When this was built (2026-11-24) that path no longer existed:
Google shut down `veo-3.1-*-preview` in the Gemini API on 2026-10-22 and named Gemini Omni Flash as the successor.
GA Veo 3.1 (`veo-3.1-generate-001`, `-fast-`, and `-lite-` in preview) is only on Vertex AI, which authenticates
with a Google Cloud project and Application Default Credentials rather than an API key. The user chose both:

- `omni` (default): `gemini-omni-1.2-flash`, Gemini API key, `client.interactions.create`.
- `veo`: Veo 3.1 on Vertex, `genai.Client(vertexai=True, project, location)`, `client.models.generate_videos`, then
  `client.operations.get` until done.

`GOOGLE_VIDEO_BACKEND` sets the default; each request may pass `backend`, or a `veo-*` / `gemini-*` model id picks
it. `health()` reports each backend's readiness separately, so one being unconfigured never hides the other.

## Layout decision

`INSTRUCTIONS.md` groups tools by domain and reserves `creative/` for workflow hosts that span media types. Images
and video are separate Google APIs with different call shapes, so the image side is
`image-gen/third-party/nanobanana` and this tool is `video-gen/third-party/google-video`. The name describes the
capability, not one model, because it fronts two model families.

## Architecture

```
api.py / mcp_server.py  ->  core.py (plan, jobs, files)  ->  client.py (omni_generate | veo_generate)  ->  google-genai
```

- `core.plan()` validates everything and prices the clip before anything is queued or billed: backend/model,
  duration ranges (Omni 3-15 s, or 3-10 s with a last frame or references; Veo 4/6/8, references 8 s only),
  resolution per model, reference limits (Omni 6, Veo 3, none on Veo Lite), and Omni-unsupported options
  (`negative_prompt`, `seed`, silent audio). An option Omni ignores is rejected with a hint, not silently dropped.
- Jobs: the wan pattern (`submit` / `get_job(wait_s)` / `list_jobs`, in memory, eviction of finished jobs past
  `MAX_JOBS`), but run on a small thread pool (`GOOGLE_VIDEO_WORKERS`, default 2), since the work is remote and
  there is no local GPU to serialise on. At most `GOOGLE_VIDEO_MAX_QUEUED` (default 10) jobs wait for a worker;
  further submits fail with 429 before a job is created, so a runaway batch cannot queue unbounded spend.
- `client.py` is the only module importing `google.genai`. It builds one SDK client per credential set, lazily, so
  the server starts and `/health` works with nothing configured. It turns every SDK error family into
  `VendorError(message, status)`, and core maps those to `ServiceError` statuses.
- Readiness checks are local: key present; project set and `google.auth.default()` finds credentials. No token
  refresh, no request, no cost.

## Decisions

- **Omni call is the documented synchronous form.** Google's sample calls `interactions.create` and reads
  `output_video`. The client also handles a non-terminal status by polling `interactions.get`, and a URI delivery
  by waiting for the file to be `ACTIVE` and calling `files.download`. Request and response shapes were checked
  against the SDK's own pydantic types (`CreateModelInteraction`, `Interaction`).
- **Veo bytes come back inline** unless `GOOGLE_VIDEO_VEO_OUTPUT_GCS_URI` is set. Then the result has `remote_uri`
  and no local file, because downloading from Cloud Storage would add another dependency and permission.
- **Images move as files.** Inputs are local paths (or uploads stored under `outputs/inputs/` and deleted after the
  job). Outputs are reserved with `O_CREAT|O_EXCL`.
- **Unknown `gemini-*` / `veo-*` ids pass through** without validation or an estimate, so a new model works at once.

## Open questions

- Veo prices are third-party figures until checked on Google's Vertex pricing page (see COSTS.md).
- Omni video editing and extension (`edit`, `extend` tasks, `previous_interaction_id`) are not exposed.
- Several Veo outputs per request (`number_of_videos` up to 4) are not exposed; it is fixed at 1.
- The first real call of each backend has not been made yet (it needs the user's go-ahead, since it is billed).
