---
name: nanobanana
description: >-
  Paid cloud text-to-image and image editing with Google's Nano Banana models (Gemini API: Nano Banana 2.1, Pro,
  2, Lite), about $0.03-0.24 per image. Strong at legible text, product shots, combining several reference images
  and precise edits of an existing photo. Use when the user asks for Nano Banana or Gemini images, wants to edit a
  photo with an instruction, combine people or objects from several images, or needs higher quality than the local
  imagegen tool; confirm cost first.
---

# Nano Banana (paid Gemini image API)

Every generation **costs money** on the user's Gemini API key: about $0.034 per 1K image on the default model, up
to $0.24 per 4K Pro image. For free, local images use the `imagegen` tool. Prefer the MCP tools (`nanobanana`
server); fall back to the HTTP API.

Tool dir: `image-gen/third-party/nanobanana`

## Before generating

1. `check_health`. If `key_configured` is false, ask the user to put `GEMINI_API_KEY=...` in the workspace root
   `.env` (billing must be enabled on the Google project). Never ask them to paste the key into chat.
2. Tell the user the model and the estimated cost. For anything beyond a single image at 1K-2K on the default
   model (a batch, 4K, Pro), call `generate_image` with `"dry_run": true` and get a yes first.

## MCP

Text-to-image:

```json
{"prompt": "A minimalist poster for a jazz night, the words \"BLUE HOUR\" in tall serif letters, deep navy and brass", "aspect_ratio": "2:3", "output_name": "blue-hour"}
```

Edit or combine images (absolute paths; the first image is the one edited unless the prompt says otherwise):

```json
{"prompt": "Put the woman from image 1 in the cafe from image 2, same lighting as image 2", "image_paths": ["/abs/person.jpg", "/abs/cafe.jpg"]}
```

The result has `path` (open on macOS with `open <path>`), `estimated_cost_usd` and `text` (the model's note,
usually empty). On an error saying Google returned no image, the prompt was usually refused; rephrase.

Options:
- `model`: `2.1` (default), `pro` (best for complex layouts, infographics, exact edits; ~4x price), `2`, `lite`
  (cheapest, 1K only). `list_image_models` shows sizes, ratios and prices.
- `aspect_ratio`: `1:1`, `3:2`, `2:3`, `4:3`, `3:4`, `4:5`, `5:4`, `16:9`, `9:16`, `21:9`; Flash also `1:4`, `4:1`,
  `1:8`, `8:1`. Defaults to the first input image's ratio.
- `image_size`: `1K` (default), `2K`, `4K`; `512` only on `2`.
- Up to 14 input images (people, products, style references).

Prompt tips: describe the scene in full sentences, quote any text that must appear, and for edits say what to
keep as well as what to change. All images carry Google's invisible SynthID watermark.

## HTTP fallback

```bash
uv run --directory image-gen/third-party/nanobanana nanobanana-api   # :8170
curl -s localhost:8170/generate -H 'Content-Type: application/json' -d '{"prompt":"a red fox in snow","dry_run":true}'
curl -s localhost:8170/edit -F prompt='make it night' -F images=@/abs/photo.jpg
```

Details: `docs/MCP.md`, `docs/API.md`, `docs/COSTS.md`.
