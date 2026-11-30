# Nano Banana (Google Gemini image models, paid API)

Text-to-image and image editing with Google's Nano Banana models through the **paid** Gemini API, exposed as an
HTTP API, an MCP server and the `/nanobanana` skill. A thin client over the official
[`google-genai`](https://pypi.org/project/google-genai/) SDK: no weights, no GPU, every generation is billed to your
Gemini API key. For free local images use `image-gen/os/imagegen` instead.

- Vendor docs: https://ai.google.dev/gemini-api/docs/image-generation (now served from aistudio.google.com/docs)
- API: Gemini API, Interactions API (`client.interactions.create`), SDK `google-genai` 3.6.1 (tested; pinned `<4`)
- Pricing and quotas: [docs/COSTS.md](docs/COSTS.md). Terms: [Gemini API Additional Terms of Service](https://ai.google.dev/gemini-api/terms)

## Models

| Id | Alias | Name | Sizes | List price per image |
|---|---|---|---|---|
| `gemini-nano-banana-2.1` (default) | `2.1`, `flash`, `nano-banana` | Nano Banana 2.1 | 1K, 2K, 4K | $0.034 / $0.050 / $0.113 |
| `gemini-3.1-flash-image` | `2` | Nano Banana 2 | 512, 1K, 2K, 4K | $0.045 / $0.067 / $0.101 / $0.151 |
| `gemini-3.1-flash-lite-image` | `lite` | Nano Banana 2 Lite | 1K | $0.034 |
| `gemini-3-pro-image` | `pro` | Nano Banana Pro | 1K, 2K, 4K | $0.134 / $0.134 / $0.24 |

Any other `gemini-*` image id passes through unvalidated (no cost estimate), so a new Google model works without a
code change. `gemini-2.5-flash-image` (the original Nano Banana) is deprecated by Google and is not listed.
Every image carries Google's invisible SynthID watermark.

## Setup

1. Create a key at https://aistudio.google.com/apikey on a project with billing enabled (image models have no free
   tier).
2. Put it in the workspace root `.env` (gitignored): `GEMINI_API_KEY=...`. `NANOBANANA_GEMINI_API_KEY` overrides it
   for this tool only (for example a separate billing project). The key is never logged or returned.
3. From this folder:

```bash
uv sync
uv run pytest                 # fake + real SDK on mocked HTTP: no network, no key, nothing billed
uv run nanobanana-api         # http://127.0.0.1:8170/docs
uv run nanobanana-mcp         # MCP over stdio
```

`check_health` / `GET /health` only report whether a key is configured; they never call Google.

## Config (root `.env`)

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | – | Google Gemini API key (shared with other Google tools) |
| `NANOBANANA_GEMINI_API_KEY` | – | Overrides `GEMINI_API_KEY` for this tool |
| `NANOBANANA_MODEL` | `gemini-nano-banana-2.1` | Default model |
| `NANOBANANA_OUTPUT_DIR` | `outputs/` | Where images are written |
| `NANOBANANA_TIMEOUT_S` | `300` | Per-request timeout |
| `NANOBANANA_PORT` / `NANOBANANA_MCP_PORT` | `8170` / `8171` | HTTP API / streamable-HTTP MCP ports |
| `NANOBANANA_API_KEY` | – | Optional bearer token for **our** HTTP API (not the Google key) |
| `NANOBANANA_MAX_UPLOAD_MB` | `20` | Largest input image |

Docs: [API](docs/API.md), [MCP](docs/MCP.md), [agent configs](docs/AGENTS.md), [design](docs/DESIGN.md),
[costs](docs/COSTS.md), [changelog](CHANGELOG.md).
