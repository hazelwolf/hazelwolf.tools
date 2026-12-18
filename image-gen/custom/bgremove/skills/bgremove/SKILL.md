---
name: bgremove
description: >-
  Make an image's background transparent and save a PNG with alpha. Flat mode (default) strips a plain background
  from diagrams, infographics, slides, logos, icons, screenshots and renders while keeping text, arrows, photos and
  white areas inside shapes, with clean anti-aliased edges and no white halo on dark pages. Subject mode cuts a
  person or product out of a photo with an ML model. Use when the user asks to remove a background, make an image
  transparent, cut out a subject, get a PNG with alpha, or put a diagram/logo on a dark or coloured slide.
---

# bgremove: background removal

Runs locally, no cost. CLI only (no MCP server yet). Tool dir: `image-gen/custom/bgremove`.

## Pick the mode

| Image | Mode | How it works |
|---|---|---|
| Diagram, flowchart, infographic, chart, slide, logo, icon, screenshot, sticker, render on a plain/near-plain background | `flat` (default) | Removes background-coloured pixels connected to the image border, plus small letter holes; colour-to-alpha on edges |
| Photo of a person, animal or product on a busy or gradient background | `subject` | ML matting (rembg, `isnet-general-use`); needs `uv sync --extra ml` once (downloads ~180 MB model on first run) |

Never use `subject` on diagrams: it keeps one "main object" and drops the rest of the labels and arrows.

## Run it

Always pass **absolute** paths (the command runs inside the tool folder). From any directory:

```bash
HW=~/.claude/skills/hazelwolf/hw          # or "$(git rev-parse --show-toplevel)/skills/hazelwolf/hw" in the workspace
$HW bgremove run /abs/in.webp --preview   # -> /abs/in-transparent.png and /abs/in-transparent-preview.jpg
```

From the workspace root: `uv run --directory image-gen/custom/bgremove bgremove-run "$(pwd)/in.png" --preview`.

Prints one JSON line per input: `output`, `size`, `background` (the colour removed), `transparent_fraction`,
`preview`. Never overwrites: an existing output gets `-2`, `-3`... unless `--overwrite`.

| Option | Default | Use |
|---|---|---|
| `-o /abs/out.png` | `<name>-transparent.png` beside the input | `.png` or `.webp` (lossless) |
| `--bg '#ffffff'` | auto (median of border pixels) | Background colour is not what the border shows |
| `--tolerance 0.08` | 0.08 | Raise (0.12-0.2) for JPEG noise or faint gradients left behind; lower if pale fills vanish |
| `--remove-enclosed` | off | Also clear large white areas fully enclosed by content (e.g. inside a ring or a donut chart) |
| `--hole-area N` | 0.02% of the image | Max size of a letter hole to clear |
| `--edge 1` | 1 px | Soft colour-to-alpha band at edges; 0 for pixel art |
| `--trim PAD` | off | Crop to content with PAD px margin |
| `--preview` | off | Writes a sheet of the result on checkerboard, black and grey |
| `--mode subject --model u2net` | `isnet-general-use` | Other rembg models: `u2net`, `birefnet-general`, `u2net_human_seg` |

## Verify before handing it over

Always run with `--preview` and look at the preview image (Read it). Check for:

- **Specks** left in the background → raise `--tolerance`.
- **Holes** in white paper/cards inside shapes → they are enclosed pockets close to the outer background; lower
  `--hole-area`, or this is the real page showing through a gap in the original.
- **White halo** around text on the black panel → raise `--edge` to 2.
- Dark text on the black panel is hard to read: that is the design's contrast, not a defect. Tell the user if they
  plan a dark slide.
