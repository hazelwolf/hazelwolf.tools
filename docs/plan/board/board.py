"""Interactive Kanban board for docs/plan/KANBAN.md: drag cards into Now / Next / Later to prioritise.

    python3 docs/plan/board/board.py            # http://127.0.0.1:8190
    python3 docs/plan/board/board.py --port 8200 --open
    python3 docs/plan/board/board.py --check    # parse KANBAN.md and print counts, no server

Standard library only. KANBAN.md stays the source of truth and is never written here; the board saves only
your priorities, to docs/plan/priorities.json. Binds to 127.0.0.1.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "INSTRUCTIONS.md").exists())
PLAN = ROOT / "docs" / "plan"
KANBAN = PLAN / "KANBAN.md"
ARCHIVE = PLAN / "archive.md"
PRIORITIES = PLAN / "priorities.json"
LANES = ("now", "next", "later")
CARD_ID = re.compile(r"^[A-Z]{2,4}-\d+$")
MAX_BODY = 200_000


def parse_cards(path: Path) -> list[dict]:
    """Rows of every `| ID | Area | Task | Status | Notes |` table, with the section they sit under."""
    cards, section = [], ""
    if not path.exists():
        return cards
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4 or not CARD_ID.match(cells[0]):
            continue
        cards.append(
            {
                "id": cells[0],
                "area": cells[1],
                "task": cells[2],
                "status": cells[3],
                "notes": cells[4] if len(cells) > 4 else "",
                "section": section,
            }
        )
    return cards


def load_priorities() -> dict:
    try:
        data = json.loads(PRIORITIES.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        data = {}
    lanes = data.get("lanes", {}) if isinstance(data, dict) else {}
    return {"lanes": {k: [i for i in lanes.get(k, []) if isinstance(i, str)] for k in LANES}}


def save_priorities(body: dict) -> dict:
    lanes = body.get("lanes") if isinstance(body, dict) else None
    if not isinstance(lanes, dict) or set(lanes) - set(LANES):
        raise ValueError(f"lanes must be an object with keys {', '.join(LANES)}")
    seen, clean = set(), {}
    for k in LANES:
        ids = lanes.get(k, [])
        if not isinstance(ids, list) or not all(isinstance(i, str) and CARD_ID.match(i) for i in ids):
            raise ValueError(f"lane '{k}' must be a list of card ids like AC-1")
        clean[k] = [i for i in ids if not (i in seen or seen.add(i))]
    data = {"lanes": clean}
    fd, tmp = tempfile.mkstemp(dir=PLAN, prefix=".priorities-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, PRIORITIES)
    return data


def board() -> dict:
    return {
        "cards": parse_cards(KANBAN),
        "done": parse_cards(ARCHIVE),
        "priorities": load_priorities(),
        "kanban": str(KANBAN.relative_to(ROOT)),
        "priorities_file": str(PRIORITIES.relative_to(ROOT)),
    }


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict) -> None:
        self._send(code, json.dumps(obj).encode(), "application/json")

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        if self.path in ("/", "/index.html"):
            self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/board":
            self._json(200, board())
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        if self.path != "/api/priorities":
            return self._json(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._json(413, {"error": "too large"})
        try:
            self._json(200, save_priorities(json.loads(self.rfile.read(n) or b"{}")))
        except (ValueError, json.JSONDecodeError) as e:
            self._json(400, {"error": str(e)})

    def log_message(self, fmt: str, *args) -> None:
        pass


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=int(os.environ.get("KANBAN_BOARD_PORT", 8190)))
    p.add_argument("--open", action="store_true", help="open the board in the default browser")
    p.add_argument("--check", action="store_true", help="parse KANBAN.md, print counts and exit")
    a = p.parse_args()
    if a.check:
        b = board()
        by: dict[str, int] = {}
        for c in b["cards"]:
            by[c["status"]] = by.get(c["status"], 0) + 1
        ranked = sum(len(v) for v in b["priorities"]["lanes"].values())
        print(json.dumps({"cards": len(b["cards"]), "by_status": by, "done": len(b["done"]), "prioritised": ranked}))
        return
    url = f"http://127.0.0.1:{a.port}"
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"Kanban board: {url}  (Ctrl+C to stop)")
    if a.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
