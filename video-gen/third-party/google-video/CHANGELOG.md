# Changelog

## 0.1.0 - 2026-11-24

- First version: text-to-video, image-to-video (first frame, first + last frame) and reference-image video with two
  paid backends: Gemini Omni Flash (`gemini-omni-1.2-flash`, Gemini API key, default) and Veo 3.1 on Vertex AI
  (`veo-3.1-generate-001`, `-fast-`, `-lite-` preview; GCP project + ADC). Backend from `GOOGLE_VIDEO_BACKEND`,
  overridable per request.
- In-memory job queue (`submit` / `get_job` / `list_jobs`) on a small thread pool; `dry_run` cost estimate;
  per-backend readiness in `health()`.
- HTTP API, MCP server, skill and Postman collection; tests run against fake SDK clients.
