# Changelog

## Unreleased

- New workflows: `z_image_turbo_nvfp4` (about 5 s at 1024x1024, preferred) and `qwen_image_2_1_turbo` (Qwen-Image 2.1 Turbo int8, non-commercial license), both tested against ComfyUI.
- New Qwen-Image 2.1 workflows: `qwen_image_2_1` (base text to image), `qwen_image_2_1_edit` (instruction edit) and `qwen_image_2_1_bgremove` (transparent cutout), with an `enhance` switch for the Qwen 3.5 prompt enhancer; all tested live (non-commercial license).
- Switches with a fixed value (`ComfySwitchNode`, e.g. `enhance=false`) are resolved before submitting and the unused branch is dropped, so its model files no longer have to be installed.
- Z-Image workflows now use the 5.6 GB fp8 text encoder (`qwen_3_4b_fp8_mixed`); same speed and quality as fp16.

## 0.1.0

- Run ComfyUI API-format workflows by name; parameters come from node titles (`@name`) or raw `node_id.input`.
- Local file parameters are uploaded to ComfyUI; seeds are randomized unless supplied.
- Import a workflow from ComfyUI's run history, with automatic `@` titles for common nodes.
- CLI (`comfyflow`), HTTP API (`comfyflow-api`) and MCP server (`comfyflow-mcp`).
- First workflows: `z_image_turbo` and `video_ltx2_3_id_lora`, both tested against ComfyUI 0.38.0.
