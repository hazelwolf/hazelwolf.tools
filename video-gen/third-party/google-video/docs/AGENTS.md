# Agent configs

Launch via `uv run --directory` so the tool venv is used. Secrets are not inlined: the tool reads
`GEMINI_API_KEY` (omni) and `GOOGLE_VIDEO_GCP_PROJECT` plus ADC (veo) from the workspace root `.env` and the gcloud config. Paths below are relative to the repo root; build absolute ones at
run time (`"$(git rev-parse --show-toplevel)/video-gen/third-party/google-video"`) where an agent needs them.

Tool directory: `video-gen/third-party/google-video`

This tool calls a **paid** API. Agents should use `dry_run` and confirm the estimate with the user before every clip. Clips run as jobs inside the MCP process (`generate_video` → `get_video_job`); keep the session open until a job finishes.

## Claude Code

```bash
claude mcp add google-video -- uv run --frozen --directory "$(pwd)/video-gen/third-party/google-video" google-video-mcp
```

Or `.mcp.json`:

```json
{
  "mcpServers": {
    "google-video": {
      "command": "uv",
      "args": ["run", "--frozen", "--directory", "video-gen/third-party/google-video", "google-video-mcp"]
    }
  }
}
```

Skill symlink: `.claude/skills/google-video` → `video-gen/third-party/google-video/skills/google-video`. Invoke as
`/google-video`. From other projects, `skills/hazelwolf/hw install` registers it at user scope with the other tools.

## Cursor

`.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "google-video": {
      "command": "uv",
      "args": ["run", "--frozen", "--directory", "video-gen/third-party/google-video", "google-video-mcp"]
    }
  }
}
```

Skill symlink: `.cursor/skills/google-video` → `video-gen/third-party/google-video/skills/google-video`.

## OpenCode

`opencode.json`:

```json
{
  "mcp": {
    "google-video": {
      "type": "local",
      "command": ["uv", "run", "--frozen", "--directory", "video-gen/third-party/google-video", "google-video-mcp"]
    }
  }
}
```

Point OpenCode's skill directory at `video-gen/third-party/google-video/skills/google-video`, or reuse the
`.claude/skills/google-video` symlink.

## Pi

Add an MCP server entry whose command is:

```text
uv run --frozen --directory video-gen/third-party/google-video google-video-mcp
```

Reference the skill at `video-gen/third-party/google-video/skills/google-video/SKILL.md`.
