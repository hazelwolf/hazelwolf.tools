# Kanban archive

Completed cards moved out of [KANBAN.md](KANBAN.md). Last updated: 2026-12-18.

| ID | Area | Task | Status | Notes |
|---|---|---|---|---|
| PL-6 | Platform | Workspace structure (`audio-gen`, `video-gen`, `image-gen`; `os` / `custom` / `third-party`) and `INSTRUCTIONS.md` | Done | |
| PL-7 | Platform | Shared `.env.example`, loaded from the workspace root by every tool | Done | |
| PL-8 | Platform | Git repo, OS upstreams as submodules, fetch/clone recursion configured | Done | |
| PL-9 | Platform | Gitleaks and Ruff pre-commit hooks (submodules excluded from linting) | Done | |
| PL-10 | Platform | Apache 2.0 `LICENSE`, `NOTICE`, `docs/legal/`, `docs/ACKNOWLEDGEMENTS.md`, root `README.md` | Done | |
| PL-11 | Platform | NVIDIA driver fixed: open 580 kernel module for the RTX PRO 3000 Blackwell | Done | Was loading the proprietary module |
| AC-0 | AudioCraft | Service: uv env (torch cu128 for Blackwell), HTTP API (20 routes), MCP server (12 tools), registry (22 models) | Done | Commit `15a51a1` |
| SN-0 | SenseNova | Submodule, uv env, U1.5-8B-MoT weights (35 GB) and 8-step LoRA, engine infographic, base vs LoRA comparison | Done | LoRA about 3x faster, similar quality; see `image-gen/os/sensenova-u1/outputs/compare/EVALUATION.md` |
| CW-6 | Creative workflows | Z-Image Turbo smoke test on the new ComfyUI setup (1024x1024 cold and warm, 1344x768, text rendering check) | Done | 3 of 3 runs succeeded: 18.6 s cold, about 12 s warm; about 8.6 GB VRAM used. Run over the API, not the GUI |
| VG-1 | Video-gen | Choose the first video-gen model / whether to build a custom tool | Done | Decision: use ComfyUI. LTX-2.3 22B fp8 timed on this GPU: 832x480 5 s with audio in 73 s cold; 1280x704 5 s in 89 s warm (about 3.4 s per step at 832, 5.3 s at 1280). Peak VRAM about 7.4 GB after the run |
| CW-6 | Creative workflows | Comfyflow: thin CLI, HTTP API and MCP wrapper that runs ComfyUI workflows by name (`creative/custom/comfyflow`) | Done | 13 unit tests pass. Tested live against ComfyUI 0.38.0: Z-Image Turbo (about 12 s) and LTX-2.3 talking-person video with file uploads (56 s for 3 s), via CLI, MCP stdio and the HTTP API; imported both from the UI run history |
| EV-1 | Evals | Image-gen eval (`evals/image-gen`): runner, 40-prompt set, blind review page, tally; smoke run of Z-Image, FLUX.2 klein 4B, Qwen-Image 2.1 Turbo, Boogu | Done | 2026-11-12. Kept Z-Image (people, general) and Boogu (text-heavy), now both served by `image-gen/os/imagegen` (then named zimage) |
| PL-12 | Platform | Rename the image tool `zimage` → `imagegen` (folder, package, entrypoints, `IMAGEGEN_*` env vars, MCP server, `/imagegen` skill, Postman, docs, eval paths) | Done | 2026-11-12. Model key `zimage` unchanged. Submodule keeps its internal name `image-gen/os/zimage/upstream`; path updated. `hw install` re-registered the MCP server; 25 + 8 tests and `hw test imagegen` pass |
| PL-13 | Platform | Interactive Kanban board (`docs/plan/board/`): Backlog, Ongoing (Now / Next / Later) and Completed columns, filters, priorities saved to `priorities.json` | Done | Verified in the browser 2026-12-18: moves, drag and drop, reorder, reload, filters, bad input rejected |
| CW-1 | Creative workflows | Lower-VRAM Z-Image Turbo so it fits in 12 GB without streaming weights from RAM | Done | Used NVFP4 (`z_image_turbo_nvfp4.safetensors`, 4.51 GB, from `zhengnh/z_image_turbo`, sha256 checked against Hugging Face). Same seed and prompt at 1024x1024: 5.1 s vs 12.2 s for bf16 (2.4x), VRAM 4.9 GB vs 8.6 GB, quality equivalent by eye. New workflow `z_image_turbo_nvfp4` |
| CW-11 | Creative workflows | Get Qwen's latest image model (Qwen-Image-2.1 Turbo, int8) and wrap it as a comfyflow workflow | Done | 17.3 GB from `Comfy-Org/Qwen-Image-2.1`, all three sha256 verified. `qwen_image_2_1_turbo`: about 7 s warm at 1 MP, 33 s at 2K, about 10 GB VRAM in use; photoreal and chalkboard text prompts both correct. License is non-commercial (see `docs/legal/LICENSE-NOTES.md`). The prompt-enhancer branch of the official template was removed (encoder not downloaded) |
