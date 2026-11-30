---
name: google-video
description: >-
  Paid cloud text-to-video and image-to-video with Google: Gemini Omni Flash (default, Gemini API key, 3-15 s with
  native sound) or Veo 3.1 on Vertex AI (4-8 s, negative prompt, seed, audio on or off). Costs about $0.07 per
  second on Omni at 720p, up to about $0.40 per second on Veo. Use when the user asks for Veo, Gemini Omni or Google
  video, or wants a higher-quality or faster clip than the local ltx or wan tools; confirm the cost first.
---

# Google video (paid: Gemini Omni Flash / Veo 3.1)

Every clip **costs money**. A default Omni clip (10 s, 720p) is about $0.70, and an 8 s Veo 3.1 clip with audio
is about $3.20. For free local clips use `ltx` (fast, with sound) or `wan`. Prefer the MCP tools (`google-video`
server), and fall back to the HTTP API.

Tool dir: `video-gen/third-party/google-video`

## Backends

| | `omni` (default) | `veo` |
|---|---|---|
| Model | `gemini-omni-1.2-flash` | `veo-3.1-generate-001`, `veo-fast`, `veo-lite` (preview) |
| Needs | `GEMINI_API_KEY` in the workspace `.env` | `GOOGLE_VIDEO_GCP_PROJECT` + `gcloud auth application-default login` |
| Length | 3-15 s (3-10 s with last frame or references) | 4, 6 or 8 s (references: 8 s) |
| Sound | always on; describe it in the prompt | `generate_audio` true/false |
| Extras | up to 6 reference images, 360p-4k | `negative_prompt`, `seed`, up to 3 references, 720p-4k |

`backend` picks one per request; a `veo-*` model also picks Veo.

## Steps

1. `check_health`. Each backend shows `ready` and a `detail` saying what is missing. Never ask the user to paste a
   key into chat; it goes in the workspace root `.env`.
2. Call `generate_video` with `"dry_run": true`. Tell the user the backend, length and `estimated_cost_usd` (for
   Veo it is an unverified estimate), and wait for a yes.
3. Queue it with the same arguments minus `dry_run`. It returns `{job_id, ...}` at once:
   ```json
   {"prompt": "Slow dolly through a misty pine forest at sunrise, birdsong and a distant stream", "duration_s": 8, "output_name": "forest"}
   ```
4. Follow it with `get_video_job` (`{"job_id": "..."}`). Each call waits up to 45 s, so one call a minute is
   enough. A clip usually takes one to several minutes. Give the user an occasional update.
5. When `status` is `done`, `result.path` is the MP4 (open it on macOS with `open <path>`). On `failed`, report
   `error`. A safety refusal or "no video" error usually means rephrasing the prompt.

Options:
- Animate a still: `"image_path": "/abs/frame.png"`. Add `"last_frame_path"` to set the ending frame.
- Keep a character or product consistent: `"reference_image_paths": ["/abs/a.png", ...]` (not with `image_path`).
- `aspect_ratio`: `16:9` (default) or `9:16`. `resolution`: `720p` default; `1080p` and `4k` cost more.
- Veo only: `"backend": "veo"` with `negative_prompt`, `seed`, `"generate_audio": false` (cheaper, silent).
  Omni rejects these options; put exclusions in the prompt instead.

Prompt tips: describe the subject and action, camera move, lighting, style, and the sound or dialogue (in quotes)
in plain sentences. All Google output carries an invisible SynthID watermark.

## HTTP fallback

```bash
uv run --directory video-gen/third-party/google-video google-video-api   # :8160
curl -s localhost:8160/generate -H 'Content-Type: application/json' -d '{"prompt":"waves at sunset","duration_s":4,"dry_run":true}'
curl -s "localhost:8160/jobs/<job_id>?wait_s=60"
```

Details: `docs/MCP.md`, `docs/API.md`, `docs/COSTS.md`.
