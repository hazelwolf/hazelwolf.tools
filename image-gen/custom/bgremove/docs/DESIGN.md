# bgremove design

## Goal

Agents need transparent PNGs of diagrams and logos for decks and sites, and occasionally cut-outs of photos.

## Flat mode

1. Background colour = median of border pixels (or `--bg`).
2. `near` = pixels whose max channel difference from it is within `tolerance`.
3. Label `near` with 4-connectivity (does not leak through diagonal anti-aliasing). Components touching the border
   are background. Small enclosed components (`hole_area`) are background only if within `hole_reach` (6 px) of
   that outer background: letter holes qualify, gaps between text on a white card inside a framed photo do not.
4. The background mask dilated by `edge` px gets GIMP-style colour-to-alpha with un-premultiplied colour; everything
   else stays opaque. Colour-to-alpha denominators are floored at 0.1 so a `#ffffff` pixel on a `#fefefe` page does
   not read as opaque. Alphas below 0.04 are cut to 0 to drop compression noise.

ML segmenters are the wrong tool for diagrams: they keep a single salient object and drop labels and arrows.

## Decisions

- CLI + skill only for now (the user asked for a skill). Images move as paths, like the other tools.
- `subject` mode is an optional extra so the default install stays small (no onnxruntime).

## Open questions

- Add `bgremove-api` / `bgremove-mcp` (INSTRUCTIONS.md rule 2) if agents need it as an MCP tool.
- Gradient backgrounds: flat mode assumes one colour; a gradient needs `--tolerance` raised or subject mode.
