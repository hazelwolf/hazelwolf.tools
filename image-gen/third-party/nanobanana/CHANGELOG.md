# Changelog

## 0.1.0 - 2026-11-24

- First version: text-to-image and image editing / reference images with Nano Banana 2.1 (default), Nano Banana 2,
  Nano Banana 2 Lite and Nano Banana Pro via the Gemini Interactions API (`google-genai` 3.6.1).
- HTTP API (`/health`, `/models`, `/generate`, `/edit`, `/files/{name}`), MCP server (`check_health`,
  `list_image_models`, `generate_image`), skill, Postman collection.
- `dry_run` cost estimate; tests run against a fake SDK client.
