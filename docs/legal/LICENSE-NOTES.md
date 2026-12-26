# Licenses of included and used third-party material

Our own code is under the [Apache License 2.0](../../LICENSE). The items below are separate works with their own
terms. Check each upstream project for the authoritative text before relying on this summary.

## Open-source submodules (`<domain>/os/<tool>/upstream`)

| Tool | Upstream | Code license | Model weights license |
|---|---|---|---|
| audio-gen/os/audiocraft | https://github.com/facebookresearch/audiocraft | MIT (`upstream/LICENSE`) | **CC-BY-NC 4.0 - non-commercial only** (`upstream/LICENSE_weights`) |
| audio-gen/os/voicestudio | https://github.com/debpalash/VoiceStudio | AGPL-3.0-only (`upstream/LICENSE`); bundled `omnivoice/` Apache-2.0 | Default `k2-fsa/OmniVoice`: **CC-BY-NC - non-commercial only**; other engines vary |
| creative/os/creative-workflows | https://github.com/Comfy-Org/ComfyUI | GPL-3.0 (`upstream/LICENSE`) | Not shipped here. Each file under `models/` keeps its own license |

| image-gen/os/imagegen | https://github.com/filipstrand/mflux | MIT (`upstream/LICENSE`) | `Tongyi-MAI/Z-Image-Turbo` and `Boogu/Boogu-Image-0.1-Turbo`: Apache-2.0 (commercial use allowed) |
| image-gen/custom/bgremove | none (own code); optional dependency https://github.com/danielgatis/rembg | Apache-2.0 (ours); rembg MIT | `subject` mode only: rembg models (`isnet-general-use` Apache-2.0, `u2net` Apache-2.0); flat mode uses no model |
| creative/custom/studio | none (own code); Tauri 2 https://github.com/tauri-apps/tauri | Apache-2.0 (ours); Tauri MIT or Apache-2.0 | None shipped. App icon generated with Z-Image Turbo (Apache-2.0); images it makes follow the license of the workflow's model |
| video-gen/os/ltx | https://github.com/dgrauet/ltx-2-mlx | MIT (`upstream/LICENSE`) | LTX-2.5: **LTX-2.x Community License** - free under $10M annual revenue, paid license above (gated) |
| video-gen/os/wan | https://github.com/lpalbou/mlx-gen | MIT (`upstream/LICENSE`) | `Wan-AI/Wan2.2-TI2V-5B` (8-bit package by AbstractFramework): Apache-2.0 (commercial use allowed) |

Submodules are referenced, not copied: this repo stores only a pinned commit pointer. Our wrapper code
(`src/`, docs, skills) is Apache 2.0; it does not change the upstream's license.

### AudioCraft weights (non-commercial)

The pretrained MusicGen, MusicGen-Style, AudioGen, MAGNeT, JASCO, EnCodec, Multi-Band Diffusion and AudioSeal
weights are downloaded on first use from Hugging Face and are licensed **CC-BY-NC 4.0**. Do not use them, or
audio generated with them, commercially unless the model owner's license allows it. Our Apache 2.0 license does
not grant you rights to the weights.

### VoiceStudio (AGPL code, non-commercial default weights)

The VoiceStudio application is AGPL-3.0: commercial use is allowed, but a modified version offered over a network
must publish its source. We do not modify it; our wrapper talks to it over HTTP. The default OmniVoice weights are
CC-BY-NC. See `audio-gen/os/voicestudio/LICENSE-NOTES.md`.

### LTX-2.5 (revenue-limited weights)

The ltx-2-mlx port is MIT, but the LTX-2.5 weights are under Lightricks' LTX-2.x Community License: entities with
$10M or more in annual revenue need a paid commercial agreement. The packs are gated, so each user accepts the
license on Hugging Face. See `video-gen/os/ltx/LICENSE-NOTES.md`.

### ComfyUI model weights (`creative/os/creative-workflows/models`, not in git)

Each checkpoint keeps its own license; check it before commercial use.

- **Qwen-Image-2.1 / 2.1 Turbo** (`qwen_image_2.1_turbo_int8_convrot`, `qwen3vl_8b_int8_convrot`, VAE): Qwen Research
  License. Non-commercial use only (research or evaluation). Commercial use needs a separate license from Alibaba
  (model-business@notice.qwencloud.com). Do not use its outputs in client or paid work without that license. Using
  outputs to train a distributed AI model requires the "Built with Qwen" notice.
- **Z-Image Turbo** (bf16 and the community NVFP4 repack): Apache-2.0 per the Hugging Face model cards. The NVFP4
  file is a third-party quantization.

## Evals (`evals/`)

Evals download extra model weights to compare against our tools. They run locally, and the weights stay in a
gitignored `models/` folder. Being in an eval does not make a model fit for production use. Check its license
first.

| Eval | Code | Model | Weights license |
|---|---|---|---|
| evals/image-gen | mflux (MIT), shared with `image-gen/os/imagegen` | Z-Image-Turbo and Boogu, the same weights as `image-gen/os/imagegen` | Apache-2.0 (commercial use allowed) |

FLUX.2 klein 4B (Apache-2.0) and Qwen-Image 2.1 Turbo (**Qwen Research License - non-commercial**) were part of the
first image-gen comparison and were dropped. They are no longer in the eval.

## Third-party paid APIs (`<domain>/third-party/<tool>`)

Use is governed by each vendor's terms of service and usage policies, not by this repo's license. Record the
vendor's terms URL and any restrictions (commercial use, voice cloning, output ownership) in the tool's README.

| Tool | Vendor / API | Terms | Notes |
|---|---|---|---|
| image-gen/third-party/nanobanana | Google Gemini API (Nano Banana image models), via the Apache-2.0 [`google-genai`](https://github.com/googleapis/python-genai) SDK | [Gemini API Additional Terms of Service](https://ai.google.dev/gemini-api/terms), [Generative AI Prohibited Use Policy](https://policies.google.com/terms/generative-ai/use-policy) | **Paid, billed per image.** Google claims no ownership of generated content; all images carry a SynthID watermark. Free-tier / unpaid-service data may be used by Google to improve products; paid-tier data is not (see the terms). Users in the EEA, Switzerland and the UK must use the paid tier |
| video-gen/third-party/google-video | Google Gemini API (Gemini Omni Flash) and Google Cloud Vertex AI (Veo 3.1), via `google-genai` | Omni: [Gemini API Additional Terms of Service](https://ai.google.dev/gemini-api/terms). Veo: [Google Cloud Terms](https://cloud.google.com/terms) and [Service Specific Terms](https://cloud.google.com/terms/service-terms). Both: [Generative AI Prohibited Use Policy](https://policies.google.com/terms/generative-ai/use-policy) | **Paid, billed per second of video.** Output carries SynthID. Omni: uploading user videos or images of minors is not available in the EEA, Switzerland or the UK, and some images of recognisable people are refused. Veo runs under the GCP project's own agreement and data terms |

## Adding a tool

Record in the tool README: upstream URL, pinned commit/tag, code license, weights license, and whether
commercial use is allowed. Add a row here for open-source tools.
