"""bgremove CLI: make an image's background transparent."""

from __future__ import annotations

import argparse
import json
import sys

from .core import ServiceError, remove_background


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="bgremove", description=__doc__)
    p.add_argument("input", nargs="+", help="image file(s)")
    p.add_argument("-o", "--output", help="output .png/.webp (single input only); default <name>-transparent.png")
    p.add_argument(
        "--mode",
        choices=["flat", "subject"],
        default="flat",
        help="flat: diagrams/logos/slides on a plain background (default); subject: photos, ML model",
    )
    p.add_argument("--bg", default="auto", help="background colour to remove, e.g. '#ffffff' (default: auto)")
    p.add_argument("--tolerance", type=float, default=0.08, help="max channel difference counted as background, 0-1")
    p.add_argument("--edge", type=int, default=1, help="px of soft edge (colour-to-alpha) around removed areas")
    p.add_argument("--hole-area", type=int, help="enclosed background pockets up to this many px are removed too")
    p.add_argument(
        "--remove-enclosed",
        action="store_true",
        help="also remove large enclosed background-coloured areas (e.g. white inside shapes)",
    )
    p.add_argument("--trim", type=int, metavar="PAD", help="crop to content, keeping PAD px of margin")
    p.add_argument("--preview", action="store_true", help="also write <out>-preview.jpg on checker/black/grey")
    p.add_argument("--overwrite", action="store_true", help="overwrite the output instead of picking a new name")
    p.add_argument("--model", default="isnet-general-use", help="rembg model for --mode subject")
    a = p.parse_args(argv)
    if a.output and len(a.input) > 1:
        p.error("--output works with a single input")

    code = 0
    for path in a.input:
        try:
            r = remove_background(
                path,
                a.output,
                a.mode,
                a.bg,
                a.tolerance,
                a.edge,
                a.hole_area,
                not a.remove_enclosed,
                a.trim,
                a.preview,
                a.overwrite,
                a.model,
            )
            print(
                json.dumps(
                    {
                        "input": path,
                        "output": str(r.output),
                        "mode": r.mode,
                        "size": r.size,
                        "background": r.background,
                        "transparent_fraction": round(r.transparent_fraction, 3),
                        "preview": str(r.preview) if r.preview else None,
                    }
                )
            )
        except ServiceError as e:
            print(json.dumps({"input": path, "error": e.message}), file=sys.stderr)
            code = 1
    return code


if __name__ == "__main__":
    raise SystemExit(main())
