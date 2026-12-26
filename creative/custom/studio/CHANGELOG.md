# Changelog

## Unreleased

- Sidebar menu in the style of T3 Code: collapsible Creative section with workflows as sub-items (Text to image; Image
  edit and Background removal marked "soon"), then Library and Projects.
- `catalog.json`: workflows and the models tested for each. The model picker is now a dropdown with only those
  models, their license (non-commercial marked ⚠) and a note. Images record their workflow (`task`).
- Verified with the release build: switching to Qwen-Image 2.1 Turbo loads its own options and rendered legible
  text in 11.8 s; the image appears under Text to image.

- Review fixes: deleting a project refuses any non-empty folder (it could erase images without a sidecar); the
  lightbox and shift-click ranges follow image ids, not positions; cancelled jobs show as cancelled, not failed; a
  prompt that finishes between the history and queue reads is still imported; job events that arrive before a
  batch's tickets are applied; integer parameters (seeds up to 2^64 - 1) are passed exactly.

- Binary renamed to `hazelwolf-studio` (unique window class), window icon set at startup.
- `install-desktop-entry.sh`: per-user desktop entry and icon, so GNOME's dock and app grid show the wolf icon.
  Verified with the release build on GNOME 46 (X11).

## 0.1.0 - 2026-12-26

- Tauri 2 desktop app with a plain HTML/CSS/JS UI (no Node). Generates through ComfyUI's HTTP API using the API-format
  workflows and `@name` parameters shared with comfyflow.
- Model picker, aspect-ratio chips and resolution, 1-4 images per press, seed lock, sampler options from
  `/object_info`, "Advanced" for the rest; prompt bar with Ctrl+Enter.
- Live placeholder tiles (queued / generating, cancel), failed tiles with retry.
- Gallery with search, lightbox, Reuse, favorites, multi-select.
- Projects as folders: create, rename, delete when empty, open in the file manager; move images by picker, drag or
  bulk "Move to…"; delete to `.trash/` with undo.
- HazelWolf Studio name and a wolf app icon generated with `z_image_turbo_nvfp4` in the app itself.
- Verified on Linux (RTX PRO 3000 Blackwell, ComfyUI 0.38.0): generation, gallery, project creation, moving, delete
  and undo.
