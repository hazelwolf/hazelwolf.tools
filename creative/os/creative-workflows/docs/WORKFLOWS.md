# Workflows

Official ComfyUI workflows, copied from the bundled templates into `workflows/`. Load them in the UI with Workflow > Open. They use subgraphs. Models for the person swap, lip sync and upscale workflows are not all installed yet, see the lists below.

## Text to image: `workflows/image_z_image_turbo.json`

Z-Image Turbo (Tongyi-MAI, 6B, Apache-2.0). Fast, good with people, photos and short text such as signs. The agent
versions are `workflows/api/z_image_turbo.json` (bf16) and `workflows/api/z_image_turbo_nvfp4.json` (NVFP4); run
them with comfyflow.

Models (under `models/`):

| File | Folder | Size | Source (Hugging Face) |
| --- | --- | --- | --- |
| `z_image_turbo_nvfp4.safetensors` (preferred) | `diffusion_models` | 4.5 GB | `zhengnh/z_image_turbo` |
| `z_image_turbo_bf16.safetensors` | `diffusion_models` | 12.3 GB | `Comfy-Org/z_image_turbo` |
| `qwen_3_4b_fp8_mixed.safetensors` (used) | `text_encoders` | 5.6 GB | `Comfy-Org/z_image_turbo` |
| `qwen_3_4b.safetensors` (optional) | `text_encoders` | 8 GB | `Comfy-Org/z_image_turbo` |
| `ae.safetensors` | `vae` | 0.3 GB | `Comfy-Org/z_image_turbo` |

Settings (the template's, kept in both API copies):
- KSampler: 8 steps, cfg 1.0, `res_multistep`, `simple` scheduler, denoise 1.0. Turbo is distilled, so keep cfg at 1;
  the negative prompt is zeroed out (`ConditioningZeroOut`) and has no effect.
- `ModelSamplingAuraFlow` shift 3.0.
- Latent `EmptySD3LatentImage` 1024x1024. Other sizes such as 832x1216 or 1344x768 work; keep each side a multiple
  of 16.
- Text encoder `CLIPLoader` type `lumina2`, file `qwen_3_4b_fp8_mixed`. Compared with the fp16 `qwen_3_4b` on
  2026-12-26 (NVFP4, same seed, portrait / neon sign text / illustration): same speed (about 6.1 s warm), same quality
  by eye, sign text correct with both; composition shifts slightly per seed. fp8 saves 2.4 GB. To use fp16, pass
  `57:30.clip_name=qwen_3_4b.safetensors` to comfyflow.

Measured on this machine (RTX PRO 3000 Blackwell 12 GB, ComfyUI 0.38.0), 1024x1024:

| Weights | Cold | Warm | VRAM |
| --- | --- | --- | --- |
| NVFP4 | 10.4 s | 5.1 s | 4.9 GB |
| bf16 | 18.6 s | about 12 s | 8.6 GB |

bf16 (12.3 GB) does not fit in VRAM next to the encoder, so ComfyUI streams it from RAM each run. NVFP4 fits fully and
looks the same by eye at a fixed seed. Use it unless you are comparing against bf16.

From an agent or the shell:

```bash
uv run --directory creative/custom/comfyflow comfyflow run z_image_turbo_nvfp4 prompt="a red fox in snow" size.width=832 size.height=1216 sampler.seed=42
```

## Qwen-Image 2.1: text to image, edit, background removal

The best text rendering here, native 2K. **Qwen Research License: non-commercial only** (see
`docs/legal/LICENSE-NOTES.md`). UI templates (official, unchanged): `workflows/image_qwen_image_2_1_t2i.json`,
`workflows/image_qwen_image_2_1_image_edit.json`, `workflows/image_qwen_image_2_1_background_removal.json`.

| Agent workflow (`workflows/api/`) | What it does | Parameters | Measured (warm, this machine) |
| --- | --- | --- | --- |
| `qwen_image_2_1_turbo` | Text to image, Turbo, 8 steps | `prompt`, `size.*`, `sampler.*` | about 7 s at 1 MP, 33 s at 2K |
| `qwen_image_2_1` | Text to image, base model, 25 steps, higher quality | `prompt`, `enhance`, `size.*`, `sampler.*` | 19 s at 1 MP (21 s cold); 56 s with `enhance=true` (loads the enhancer) |
| `qwen_image_2_1_edit` | Edit one image by instruction ("change the sweater to a red leather jacket"); keeps the input's aspect ratio | `image`, `prompt`, `enhance`, `custom_size`, `size.*`, `sampler.*` | 25-29 s; 76 s with `enhance=true` |
| `qwen_image_2_1_bgremove` | Cut out the subject; saves a transparent PNG (RGBA) | `image`, `custom_size`, `size.*`, `sampler.*` | 24-28 s |

Notes:
- `enhance=true` runs the Qwen 3.5 9B prompt enhancer first: it rewrites a short prompt into a long, detailed one
  (the text comes back in comfyflow's `texts`). It made "a cat astronaut" a full lunar scene. It is 9.5 GB and does
  not fit in VRAM next to the image model, so it costs about 40-50 s per run. Its output includes a short reasoning
  preamble that also reaches the image model; results were still good.
- Edit and background removal size the output from the input image (`resolution` 0). Set `custom_size=true` to use
  `size.width` / `size.height` instead.
- Background removal on the fox test image: 75% of pixels near fully transparent, 22% opaque, 3% soft edge, no halo.
  On a seated person it kept the stool seat but dropped its legs, so check the cutout.
- For one-image edits the UI template's second `LoadImage` (reference clothing) was removed before importing.

Models (all from `Comfy-Org/Qwen-Image-2.1`):

| File | Folder | Size | Used by |
| --- | --- | --- | --- |
| `qwen_image_2.1_turbo_int8_convrot.safetensors` | `diffusion_models` | 7.3 GB | Turbo |
| `qwen_image_2.1_int8_convrot.safetensors` | `diffusion_models` | 7.3 GB | base, edit, background removal |
| `qwen3vl_8b_int8_convrot.safetensors` | `text_encoders` | 9.4 GB | all |
| `qwen3.5_9b_qwen_image_2.1_pe_t2i.int8_convrot.safetensors` | `text_encoders` | 9.5 GB | `enhance` in text to image |
| `qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot.safetensors` | `text_encoders` | 9.5 GB | `enhance` in edit |
| `qwen_image_2.1_vae_bf16.safetensors` | `vae` | - | all |

```bash
uv run --directory creative/custom/comfyflow comfyflow run qwen_image_2_1_edit image="$PWD/photo.png" prompt="make it night" enhance=true
```

File paths passed to comfyflow are resolved against its working directory, which `uv run --directory` changes, so
pass absolute paths.

## Person swap: `workflows/swap_person_scail2_int8.json`

SCAIL-2 character replacement. It tracks the person in the driving video with SAM3, then replaces them with the person in the reference image. The original background stays. The int8 model is the variant that fits 12 GB VRAM.

Inputs: driving video (`pose_video`), reference image of the new person, and a prompt describing the output. Keep the reference framing similar to the video, for example full body to full body.

Settings:
- `replace_mode` true (default) swaps the person. False animates the reference image instead.
- `sam3_video_object` and `sam3_image_object` are the SAM3 text prompts. The default is `human`. Use something more specific in a crowded scene, such as `man playing guitar`.
- `width` x `height`: start at 896x512. `frame_count` 81.
- `turbo_mode` uses the lightx2v preset for fast previews. Turn it off for final renders.
- Longer clips: each segment is 76 new frames. Run the Base subgraph first, then duplicate Extend and chain `previous_frames`, increasing `segment_index`. There is no automatic loop, so run each segment yourself.

Models:

| File | Folder |
| --- | --- |
| `wan2.1_14B_SCAIL_2_int8_convrot.safetensors` | `diffusion_models` |
| `wan2.1_SCAIL_2_DPO_lora_bf16.safetensors` | `loras` |
| `lightx2v_I2V_14B_480p_cfg_step_distill_rank64_bf16.safetensors` (installed) | `loras` |
| `umt5_xxl_fp8_e4m3fn_scaled.safetensors` | `text_encoders` |
| `clip_vision_h.safetensors` | `clip_vision` |
| `Wan2_1_VAE_bf16.safetensors` | `vae` |
| `sam3.1_multiplex_fp16.safetensors` | `checkpoints` |

Sources are listed in the template's note, under Model Links (Comfy-Org/SCAIL-2, Comfy-Org/Wan_2.1_ComfyUI_repackaged, Comfy-Org/sam3.1 on Hugging Face).

## Lip sync

The audio is the original, so there is no separate lip-sync model. The swapped person's mouth follows the driving video, and the original audio is added back onto the output video. How closely SCAIL-2 matches the original mouth movement has not been tested.

`workflows/lipsync_infinitetalk.json` is an audio-driven option for new audio. It makes a video from a still image plus audio and cannot re-sync an existing video. Its models are not downloaded: `Wan2_1-I2V-14B-480p_fp8_e4m3fn_scaled_KJ.safetensors` (15.5 GB, `diffusion_models`), `wan2.1_infiniteTalk_multi_fp16.safetensors` (`model_patches`), `wav2vec2-chinese-base_fp16.safetensors` (`audio_encoders`).

## Upscale: `workflows/upscale_video_seedvr2.json`

SeedVR2 3B int8 video upscale. Run it last on the swapped video.

Models: `seedvr2_3b_int8_convrot.safetensors` (`diffusion_models`), `seedvr2_ema_vae_fp16.safetensors` (`vae`).

## Order

1. Swap with SCAIL-2 at 896x512.
2. Upscale with SeedVR2.
3. Optionally interpolate frames with `Frame Interpolation` from `blueprints/`.

## Running workflows from agents

`workflows/*.json` are UI-format templates. To run one without the UI, use `creative/custom/comfyflow`: it runs
API-format copies in `workflows/api/` by name (`z_image_turbo`, `z_image_turbo_nvfp4`, `qwen_image_2_1_turbo`,
`qwen_image_2_1`, `qwen_image_2_1_edit`, `qwen_image_2_1_bgremove`, `video_ltx2_3_id_lora`). Run a workflow once in the
UI, then `comfyflow import <name>` saves it there. See `creative/custom/comfyflow/README.md`.
