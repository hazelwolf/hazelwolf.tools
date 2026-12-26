# Design: HazelWolf Studio

## Goal

A small desktop app for making images with the local ComfyUI, in the style of Leonardo.ai and Higgsfield. Write a
prompt, pick a saved workflow and its few options, press Generate, look at the results in a gallery and sort them into
project folders. ComfyUI does all the work; the app holds no model code and never touches the GPU itself.

Agents keep using comfyflow (CLI, HTTP API, MCP). This tool is for a person, so it has no API, MCP server or skill.

## Architecture

```
ui/ (HTML, CSS, JS)  ──invoke / events──>  src-tauri/ (Rust)
                                            ├─ workflow.rs  load API-format JSON, find @name params, apply values (pure)
                                            ├─ comfy.rs     ComfyUI HTTP: /prompt, /history, /queue, /view, /object_info,
                                            │               /interrupt, /system_stats
                                            ├─ library.rs   projects = folders, generations = image + JSON sidecar (pure fs)
                                            ├─ catalog.rs   menu: sections > workflows > tested models (catalog.json)
                                            ├─ config.rs    workspace root, root .env, STUDIO_* variables
                                            └─ main.rs      Tauri commands, job tasks, studio:// file protocol
```

- **Tauri 2 with a plain HTML/CSS/JS front end.** No Node, no bundler: `cargo build` is the whole build, and the UI
  files are embedded into the binary. One window, dark theme.
- **Rust talks to ComfyUI directly** instead of going through comfyflow's HTTP API, so only ComfyUI has to run.
  `workflow.rs` follows the same rules as comfyflow's `workflows.py` (see
  `creative/custom/comfyflow/docs/DESIGN.md`): a node titled `@name` exposes its literal inputs, one input gives `name`,
  several give `name.input`, and seed inputs are randomized when not given. Both tools read the same files in
  `creative/os/creative-workflows/workflows/api/`, so a workflow imported with comfyflow shows up here unchanged.
- **Workflow first, then model (catalog).** The user picks *what to do* (a workflow such as Text to image, a sub-item
  of the Creative menu, laid out like T3 Code's sidebar), then a model from a dropdown. `catalog.json` maps each
  workflow to the ComfyUI files tested for it, so the dropdown never offers an untested combination. A model is
  available only when its file exists, parses and saves images; a workflow marked `planned`, or with no available
  model, shows as "soon". Each image records its workflow (`task`) next to the model file, so a workflow's view lists
  its images and Reuse returns to the right workflow. Without `catalog.json` every image file is offered under Text
  to image.
- **Options come from the workflow, choices come from ComfyUI.** For each parameter the app asks
  `/object_info/<class>` for the input's spec, so `sampler_name`, `scheduler` and `aspect_ratio` become dropdowns and
  numbers get their min, max and step. Known names get a nicer control: `prompt` is the prompt bar, `size.width` +
  `size.height` become aspect-ratio chips plus a resolution, `*.seed` gets a lock/random toggle. Everything else is in
  "Advanced", rendered by type.
- **Batch = several submissions.** A batch of N sends the workflow N times with N seeds (random, or seed, seed+1, ... when
  the seed is locked). Each image keeps its own seed, so "Reuse" reproduces exactly that image. `size.batch_size` is
  hidden and left at 1.
- **Jobs.** Each submission gets a Rust task that polls `/history/<id>` (and `/queue` for "queued" vs "running") every
  0.5 s and emits a `job` event to the UI. On success the images are fetched through `/view` and saved into the
  library, so the app does not depend on where ComfyUI's `output/` folder is. ComfyUI keeps its own copy.

## Library: projects and generations

```
<STUDIO_LIBRARY_DIR>/          default creative/custom/studio/library (gitignored)
├── Unsorted/                  new generations land here (or in the project selected when you press Generate)
│   ├── 20261226-153012-a1b2.png
│   └── 20261226-153012-a1b2.json   prompt, workflow, params, seed, size, seconds, created, favorite
├── <project>/                 one folder per project
└── .trash/                    deleted generations (moved, not erased)
```

- **A project is a folder.** Creating a project makes a folder; moving a generation renames its two files into another
  folder. The library stays usable from a file manager, and nothing else (no database) has to stay in sync.
- **Ids are timestamp + random suffix**, unique across folders, so a move never collides. Files are created with
  `create_new` so two jobs never overwrite each other.
- **Delete moves to `.trash/`.** Nothing is erased by the app. Deleting a project is allowed only when it is empty.
- Images are shown through a `studio://` URI scheme that serves files from the library folder only (paths are checked
  to stay inside it).

## Kept from Leonardo.ai and Higgsfield, and dropped

Kept: prompt bar with Ctrl/Cmd+Enter, model (workflow) picker, aspect-ratio chips, batch count 1-4, seed lock,
masonry gallery newest first, placeholder tiles while running, failed tiles with the reason and a retry, lightbox with
metadata, "Reuse" (restores workflow, options and prompt), favorites, multi-select (shift-click range) with bulk move
and delete, drag tiles onto a project, search by prompt.

Dropped: accounts, credits, cloud upload, prompt enhancement by an LLM, image-to-image and video, style presets,
community feed, upscalers. They can come later as workflows (image input = a `file` parameter).

## Open questions

- Live step progress through ComfyUI's websocket (`/ws`) instead of only queued / running / done.
- `file` parameters (image-to-image, edits) need an image picker; the app currently shows them as a path field.
- Export / share a project (zip) and favorites across projects as a view only.
