# Costs, quotas and cheap testing

Every clip is a **paid** Google request. `estimated_cost_usd` in each plan, job and result is price per second ×
duration from the tables below. It is an estimate, not an invoice.

## Omni (Gemini API), verified 2026-11-24

Source: https://ai.google.dev/gemini-api/docs/pricing (now aistudio.google.com/docs/pricing). Omni is billed as
video output tokens at $12.00 per 1M (input $1.50 per 1M); paid tier only.

| Model | 360p | 720p (default) | 1080p (upscaled) | 4k (upscaled) |
|---|---|---|---|---|
| `gemini-omni-1.2-flash` | $0.023/s | ~$0.07/s | $0.104/s | $0.209/s |

A default clip (10 s, 720p) costs about $0.70; 15 s at 4k about $3.14. From 2026-12-03 `gemini-omni-1.1-flash`
requests route to 1.2 and bill at 1.2 rates.

## Veo 3.1 (Vertex AI): NOT verified

Google's Vertex pricing page (https://cloud.google.com/gemini-enterprise-agent-platform/generative-ai/pricing#veo)
did not render for automated reading. The figures below come from third-party summaries, which disagree with each
other. Check the official page before relying on them, and update `core.VEO_MODELS` when you do.

| Model | With audio | Silent |
|---|---|---|
| `veo-3.1-generate-001` | $0.40/s (720p/1080p), $0.60/s (4k) | $0.20/s (720p/1080p), 4k unknown |
| `veo-3.1-fast-generate-001` | $0.15/s | $0.10/s |
| `veo-3.1-lite-generate-001` (preview) | unknown (`null` estimate) | unknown |

An 8 s Veo 3.1 clip with audio is about $3.20.

## Rate limits and quotas

- Omni: per Gemini API project and billing tier, https://ai.google.dev/gemini-api/docs/rate-limits.
- Veo: Vertex AI quotas per project and region (Cloud console → IAM & Admin → Quotas).
- A 429 from Google fails the job with Google's message. `GOOGLE_VIDEO_WORKERS` (default 2) caps how many clips
  this server renders at once, which also caps how fast it spends. `GOOGLE_VIDEO_MAX_QUEUED` (default 10) caps how
  many more may wait; past it, submit returns 429 and nothing is queued or billed.
- Without `resolution`, clips are requested at 720p, the resolution the estimate prices.

## Cheapest way to test

1. `uv run pytest`: fake SDK clients, plus the real SDK against mocked HTTP (`tests/test_sdk.py`), free.
2. `dry_run: true`: validates, returns the estimate and backend readiness; nothing is queued or sent, free.
3. One real clip: Omni at `360p`, `duration_s: 3` (about $0.07), or `veo-fast` silent at 4 s (about $0.40).

Agents must confirm with the user before any real clip, and always before bulk or 4k jobs.
