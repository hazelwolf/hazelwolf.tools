# bgremove

Make an image's background transparent. Custom tool (no upstream).

- **flat** (default): diagrams, infographics, slides, logos, screenshots on a plain background. Removes
  background-coloured pixels connected to the border plus small letter holes, keeps white areas enclosed by content,
  and uses colour-to-alpha on edges so anti-aliased text has no light halo on dark pages. Pure numpy/scipy.
- **subject**: photos, via [rembg](https://github.com/danielgatis/rembg) (MIT) ML matting. Optional:
  `uv sync --extra ml`; the model downloads to `~/.u2net` on first use.

```bash
cd image-gen/custom/bgremove
uv sync
uv run bgremove-run "/abs/diagram.png" --preview     # -> diagram-transparent.png + preview sheet
uv run pytest
```

Interface: CLI and skill (`skills/bgremove/SKILL.md`). No HTTP API or MCP server yet; see `docs/DESIGN.md`.
