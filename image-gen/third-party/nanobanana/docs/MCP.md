# MCP server

```bash
uv run --directory <tool dir> nanobanana-mcp                               # stdio (default)
uv run --directory <tool dir> nanobanana-mcp --transport streamable-http   # http://127.0.0.1:8171/mcp
```

Env: `GEMINI_API_KEY` (or `NANOBANANA_GEMINI_API_KEY`) in the root `.env`. The server starts without it, and
`check_health` reports `key_configured: false`.

**Billing:** `generate_image` is a paid Gemini API call unless `dry_run` is true. Agents confirm with the user
before bulk, 4K or Pro jobs.

## Tools

| Tool | Params | Returns |
|---|---|---|
| `check_health` | – | `{key_configured, default_model, models, aliases, output_dir}` (free, no Google call) |
| `list_image_models` | – | models with `sizes`, `aspect_ratios`, `max_images`, `price_usd` (free) |
| `generate_image` | `prompt`, `model?`, `image_paths?` (≤14), `aspect_ratio?`, `image_size?` (`1K`), `output_name?`, `dry_run=false` | `{path, name, model, mode, estimated_cost_usd, mime_type, text, usage, generation_time_s, ...}` |

Examples:

```json
{"tool": "generate_image", "arguments": {"prompt": "Isometric illustration of a tiny bakery, warm morning light", "dry_run": true}}
{"tool": "generate_image", "arguments": {"prompt": "Isometric illustration of a tiny bakery, warm morning light", "aspect_ratio": "4:3", "output_name": "bakery"}}
{"tool": "generate_image", "arguments": {"prompt": "Make this photo look like a 1970s film still", "image_paths": ["/abs/photo.jpg"], "model": "pro"}}
```

Errors (bad parameters, missing file, no key, Google refusal or quota) come back as MCP tool errors with the
message. Nothing is billed for errors raised before the request is sent.

## Testing

```bash
uv run pytest                                   # includes an in-process MCP list/call test with a fake client
npx @modelcontextprotocol/inspector uv run --directory "$(pwd)" nanobanana-mcp
```

From the repo root, `skills/hazelwolf/hw test nanobanana` (once that command is on `main`) starts the server over
stdio, lists its tools and calls `check_health`.
