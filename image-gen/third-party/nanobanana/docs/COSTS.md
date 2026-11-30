# Costs, quotas and cheap testing

Every generation is a **paid** Gemini API request billed to the key's Google Cloud project. Image models have no
free tier. Prices below are Google's Standard-tier list prices per output image, recorded on 2026-11-24 from
https://ai.google.dev/gemini-api/docs/pricing; check that page before relying on them.

| Model | 512 | 1K | 2K | 4K | Batch API (not used here) |
|---|---|---|---|---|---|
| `gemini-nano-banana-2.1` | – | $0.0336 | $0.0504 | $0.113 | half price |
| `gemini-3.1-flash-image` | $0.045 | $0.067 | $0.101 | $0.151 | – |
| `gemini-3.1-flash-lite-image` | – | $0.0336 | – | – | half price |
| `gemini-3-pro-image` | – | $0.134 | $0.134 | $0.24 | – |

- Input images and the prompt are billed as input tokens on top (a fraction of a cent per image).
- Gemini 3 image models think before drawing; thinking tokens are billed, the interim "thought images" are not.
- `estimated_cost_usd` in every response is the output-image list price from this table (`null` for a model the
  tool does not know). It is an estimate, not an invoice; `usage` carries Google's token counts for the call.

## Rate limits and quotas

Limits are per Google Cloud project and depend on the billing tier; see
https://ai.google.dev/gemini-api/docs/rate-limits and your project's quota page in AI Studio. A 429 from Google is
returned as HTTP 429 (MCP: an error) with Google's message.

## Cheapest way to test

1. `uv run pytest`: fake SDK client, plus the real SDK against mocked HTTP (`tests/test_sdk.py`), free.
2. `dry_run: true`: validates the request and returns the estimate, nothing is sent to Google, free.
3. One real 1K image on `gemini-nano-banana-2.1` or `lite` (about $0.03).

Agents must confirm with the user before bulk jobs, 4K images or Pro.
