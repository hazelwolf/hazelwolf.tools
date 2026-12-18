---
name: hazelwolf
description: >-
  Local HazelWolf AI tools, usable from any project: text-to-image and img2img with Z-Image, plus Boogu for
  text-heavy images like posters and menus (imagegen), LTX-2.5
  text/image-to-video with audio (ltx), Wan 2.2 Apache-licensed text/image-to-video (wan), VoiceStudio text to
  speech, voice cloning and transcription (voicestudio), saved ComfyUI workflows run by name (comfyflow),
  Localbox to drop images or videos into ComfyUI input (localbox), background removal to transparent PNG
  (bgremove), paid Google Nano Banana image generation and editing (nanobanana), and paid Google video with Gemini
  Omni Flash or Veo 3.1 (google-video). Use when the user wants to generate an image or a video, animate a still,
  speak or narrate text, clone a voice, transcribe audio, run a ComfyUI workflow, copy media into ComfyUI, make an
  image's background transparent, or asks what HazelWolf tools are available.
---

# HazelWolf tools

The tools live in the hazelwolf.tools workspace, not in the current project. Reach them with the launcher next
to this file, which finds the workspace from any directory:

```bash
HW=~/.claude/skills/hazelwolf/hw
$HW list               # tools and what they do
$HW skill imagegen       # path of a tool's own SKILL.md
$HW test               # check every MCP server starts, lists its tools and reports healthy
```

## How to use a tool

1. Read the tool's own skill (`$HW skill <tool>`) for its MCP tools, prompt tips and first-use steps.
2. Prefer its MCP server. `hw install` registers each one at user scope under the tool's name (`imagegen`,
   `ltx`, `wan`, `voicestudio`, `comfyflow`, `localbox`, `nanobanana`, `google-video`), so its tools work in every
   project. `comfyflow` needs ComfyUI running (`<workspace>/creative/os/creative-workflows/run.sh`); `voicestudio`
   needs its backend (`$HW voicestudio backend`). `nanobanana` and `google-video` are paid Google APIs: confirm the
   cost with the user first (their skills explain `dry_run`).
3. If MCP is not connected, use the HTTP fallback. The tool skills show commands like
   `uv run --directory image-gen/os/imagegen imagegen-api`. Those paths are relative to the workspace, so run them
   through the launcher instead:

   ```bash
   $HW imagegen api           # = uv run --directory <workspace>/image-gen/os/imagegen imagegen-api
   $HW imagegen prepare       # first-use model download
   $HW ltx prepare          # first-use download of the gated LTX pack (needs HF_TOKEN + accepted license)
   $HW wan prepare          # first-use download of Wan 2.2 (~18 GB)
   $HW voicestudio backend
   $HW comfyflow api
   $HW localbox api
   $HW nanobanana api       # paid Gemini API; needs GEMINI_API_KEY in the workspace .env
   $HW google-video api     # paid; Omni needs GEMINI_API_KEY, Veo needs GOOGLE_VIDEO_GCP_PROJECT + gcloud ADC
   ```

   Start servers and long jobs in the background.

   `bgremove` has no MCP server or API: run its CLI through the launcher with an **absolute** input path (the
   launcher changes directory, so relative paths break). It writes `<name>-transparent.png` next to the input, or
   to the path given with `-o`, not to `outputs/`:

   ```bash
   $HW bgremove run /abs/path/diagram.png --preview            # flat mode: diagrams, slides, logos, screenshots
   $HW bgremove run /abs/path/photo.jpg --mode subject         # people and products; needs `uv sync --extra ml` once
   ```

For images, the `imagegen` tool holds two models: Z-Image (default) for people, photos, scenes and styles, and Boogu
(`model: "boogu"`) for text-heavy images such as posters, menus, labels and book covers. Its skill has the routing
table.

Generated files go to the tool's `outputs/` folder inside the workspace (`$HW dir <tool>`), except bgremove (above). Copy results into the
current project when the user wants them there.

## Setup on a new machine

```bash
<workspace>/skills/hazelwolf/hw install
```

This links this skill into `~/.claude/skills/hazelwolf`, links each tool's own skill (`/imagegen`, `/ltx`, ...) into
`~/.claude/skills/<tool>`, and registers the MCP servers with `claude mcp add -s user`, launched with
`uv run --frozen` so startup stays well under Claude Code's 30 s MCP timeout. Re-run it after adding a tool, then
start a new session and run `$HW test`.
