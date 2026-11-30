# Agent configs

Launch via `uv run --directory` so the tool venv is used. Secrets are not inlined: the tool reads
`GEMINI_API_KEY` from the workspace root `.env`. Paths below are relative to the repo root; build absolute ones at
run time (`"$(git rev-parse --show-toplevel)/image-gen/third-party/nanobanana"`) where an agent needs them.

Tool directory: `image-gen/third-party/nanobanana`

This tool calls a **paid** API. Agents should use `dry_run` and confirm with the user before bulk, 4K or Pro jobs.

## Claude Code

```bash
claude mcp add nanobanana -- uv run --frozen --directory "$(pwd)/image-gen/third-party/nanobanana" nanobanana-mcp
```

Or `.mcp.json`:

```json
{
  "mcpServers": {
    "nanobanana": {
      "command": "uv",
      "args": ["run", "--frozen", "--directory", "image-gen/third-party/nanobanana", "nanobanana-mcp"]
    }
  }
}
```

Skill symlink: `.claude/skills/nanobanana` → `image-gen/third-party/nanobanana/skills/nanobanana`. Invoke as
`/nanobanana`. From other projects, `skills/hazelwolf/hw install` registers it at user scope with the other tools.

## Cursor

`.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "nanobanana": {
      "command": "uv",
      "args": ["run", "--frozen", "--directory", "image-gen/third-party/nanobanana", "nanobanana-mcp"]
    }
  }
}
```

Skill symlink: `.cursor/skills/nanobanana` → `image-gen/third-party/nanobanana/skills/nanobanana`.

## OpenCode

`opencode.json`:

```json
{
  "mcp": {
    "nanobanana": {
      "type": "local",
      "command": ["uv", "run", "--frozen", "--directory", "image-gen/third-party/nanobanana", "nanobanana-mcp"]
    }
  }
}
```

Point OpenCode's skill directory at `image-gen/third-party/nanobanana/skills/nanobanana`, or reuse the
`.claude/skills/nanobanana` symlink.

## Pi

Add an MCP server entry whose command is:

```text
uv run --frozen --directory image-gen/third-party/nanobanana nanobanana-mcp
```

Reference the skill at `image-gen/third-party/nanobanana/skills/nanobanana/SKILL.md`.
