# CLAUDE.md

ComfyUI for video and image generation workflows. Paths here are relative to this folder.

`upstream/` is ComfyUI itself, a pinned submodule: never edit it. Models, workflows, inputs and outputs live next to it. The repo-wide rules are in `INSTRUCTIONS.md` at the repo root.

## Docs

Reference notes live in `docs/`. Read the relevant file before picking models instead of re-checking.

| File | Contents |
| --- | --- |
| `docs/HARDWARE.md` | GPU, VRAM, RAM, disk, which model sizes fit, and the models installed. Update it when models are added or removed. |
| `docs/WORKFLOWS.md` | The workflows in `workflows/` (Z-Image and Qwen-Image text to image, edit and background removal; person swap, lip sync, upscale): inputs, settings, measured timings and the models each needs. |

Add new notes to `docs/` and list them in this table.

## Hardware

12 GB VRAM and 62 GB RAM, from `docs/HARDWARE.md`. Choose models accordingly:

- Prefer fp8 or Q8_0 GGUF for 14B video models. Avoid Q4/Q5 when output quality matters.
- Start at 480x832, and move to 720p only with block offloading.
- Quality is the top priority. Use distill and few-step LoRAs for previews, and render finals with full steps.

## Working on workflows

- Use native nodes from `upstream/comfy_extras/` and `upstream/comfy_api_nodes/` before adding custom nodes. Check `grep node_id=` in the node files to confirm a node exists in this version.
- `models/`, `input/`, `output/`, `temp/` and `user/` are gitignored. `custom_nodes/` is not, so check `git status` after adding one. Model files and custom nodes never go in git.
- Put models in the matching `models/<type>/` folder: `diffusion_models`, `text_encoders`/`clip`, `vae`, `loras`, `clip_vision`.
- Save workflows worth keeping in `workflows/`, and their API-format JSON in `workflows/api/`, which `comfyflow` runs.
- Test on a short clip at low resolution first, then render the final.
- Run ComfyUI with `./run.sh`. It listens on `127.0.0.1:8188` and uses the folders here, not the ones in `upstream/`.

## Downloads

- Download models, skills or custom nodes only when the user asks, and name the source and size first.
- Verify the file after downloading: check the size and load it once.
- Update `docs/HARDWARE.md` after adding models.

## Skills

Skills load from `.claude/skills/` at the repo root or `~/.claude/skills/`. Install one only when the user names it.
