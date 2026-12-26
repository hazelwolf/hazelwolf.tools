# HazelWolf Studio

A desktop app for making images with the local [ComfyUI](../../os/creative-workflows/README.md), in the spirit of
Leonardo.ai and Higgsfield: write a prompt, pick a model (a saved ComfyUI workflow) and its options, press Generate,
browse the results in a gallery and sort them into project folders.

Built with Tauri 2 (Rust) and a plain HTML/CSS/JS front end: no Node, no bundler. The Rust side talks to ComfyUI's HTTP
API directly and reads the same API-format workflows as [comfyflow](../comfyflow/README.md), so the two always see the
same models and parameters. Agents should keep using comfyflow; this app is for people, so it has no HTTP API, MCP
server or skill. Our own code, Apache 2.0 (see the repo `LICENSE`). Design notes: [docs/DESIGN.md](docs/DESIGN.md).

## Requirements

- Rust (stable, via rustup) and the Tauri 2 Linux libraries: `libwebkit2gtk-4.1-dev`, `libgtk-3-dev`,
  `libsoup-3.0-dev`, `libjavascriptcoregtk-4.1-dev` (Debian/Ubuntu names). macOS needs only Xcode command-line tools.
- ComfyUI running with the workflow models in place (see `creative/os/creative-workflows/README.md`).

## Build and run

From the repo root:

```bash
creative/os/creative-workflows/run.sh            # ComfyUI on 127.0.0.1:8188, in its own terminal
cargo run --manifest-path creative/custom/studio/src-tauri/Cargo.toml
```

Release build (optimized, about 10 MB, UI files embedded) and app-menu entry:

```bash
cargo build --release --manifest-path creative/custom/studio/src-tauri/Cargo.toml
creative/custom/studio/install-desktop-entry.sh
```

The binary is `creative/custom/studio/src-tauri/target/release/hazelwolf-studio`. It runs from anywhere inside the
repo, since it finds the repo root by walking up to `INSTRUCTIONS.md` (set `STUDIO_ROOT` to run it from elsewhere).
`install-desktop-entry.sh` writes `~/.local/share/applications/hazelwolf-studio.desktop` and the icon, so the app
shows up in the app grid and the dock (GNOME) with the wolf icon instead of a generic one: GNOME matches windows
to desktop entries by window class (`hazelwolf-studio`). Run it again after moving the repo;
`--uninstall` removes both files. The first build downloads crates and takes a few minutes.

## Using it

- **Menu**: the sidebar's **Creative** section lists workflows (Text to image now; Image edit and Background
  removal show as "soon" until they are tested). Opening a workflow shows its images and sets up the right-hand
  panel for it.
- **Model**: a dropdown with only the models tested for that workflow, each with its license and a short note.
  For Text to image: Z-Image Turbo NVFP4 (default, fastest), Z-Image Turbo bf16, and Qwen-Image 2.1 Turbo (best
  text, **non-commercial only**, marked ⚠). The list lives in [`catalog.json`](catalog.json): add a model to a
  workflow there once it has been tested for it, and drop `"status": "planned"` when a workflow is ready.
- **Options** come from the workflow's `@name` nodes: aspect-ratio chips and resolution for `size.width` /
  `size.height` (or the `aspect_ratio` and `megapixels` of a resolution node), images per press (1-4), seed (random or
  locked), steps, CFG, sampler and scheduler with the choices ComfyUI reports. Anything else is under "Advanced". To
  expose a new option, title its node `@something` in ComfyUI (see `creative/custom/comfyflow/docs/DESIGN.md`).
- **Prompt bar**: Ctrl+Enter (Cmd+Enter) generates. Running jobs show as placeholder tiles with their queue position
  and a Cancel button; failed jobs keep a tile with ComfyUI's error and a Retry button.
- **Gallery**: newest first, search by prompt, click for a lightbox (← / → to browse, F to favorite) with the full
  settings. **Reuse** loads that image's model, options, prompt and seed.
- **Projects**: "＋" creates a project, and new images go to the project picked under "Save to" (opening a project picks
  it). Move images with the lightbox's Project picker, by dragging tiles onto a project, or select several (checkbox,
  Shift-click for a range) and use "Move to…". The ⋯ menu on a project opens its folder, renames it, or deletes it when
  it is empty. Delete moves images into `.trash/` and can be undone from the toast.

## Library on disk

Projects are plain folders under `creative/custom/studio/library/` (gitignored). Each generation is an image plus a
JSON sidecar with the same id holding the prompt, workflow, every option and seed used, timing and the ComfyUI prompt
id. You can browse, back up or sync the folder with any tool. Images are fetched from ComfyUI over `/view`, so
ComfyUI's own `output/` folder keeps its copy too.

## Configuration (root `.env`)

| Variable | Default |
|---|---|
| `STUDIO_COMFY_URL` | `COMFYFLOW_COMFY_URL`, else `http://127.0.0.1:8188` |
| `STUDIO_WORKFLOWS_DIR` | `COMFYFLOW_WORKFLOWS_DIR`, else `creative/os/creative-workflows/workflows/api` |
| `STUDIO_LIBRARY_DIR` | `creative/custom/studio/library` |
| `STUDIO_CATALOG` | `creative/custom/studio/catalog.json` (menu: workflows and their tested models) |

Relative paths resolve against the repo root. A `creative/custom/studio/.env` overrides the root file.

## Test

```bash
cargo test --manifest-path creative/custom/studio/src-tauri/Cargo.toml
```

The unit tests cover the catalog (and that every model it lists for Text to image exists), workflow parameter discovery and application (including every workflow in the repo), the
library (save, move, trash, restore, favorites, path checks) and ComfyUI reply parsing. They need no GPU or ComfyUI.

## App icon

`src-tauri/icons/icon.png` and `ui/logo.png` were generated in the app itself with `z_image_turbo_nvfp4`
(Z-Image Turbo, Apache-2.0); the render and its prompt and seed are in `assets/`. Rebuild them with
`uv run --with pillow python assets/make_icon.py` from this folder.
