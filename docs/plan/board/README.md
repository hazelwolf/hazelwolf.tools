# Kanban board

An interactive view of [`../KANBAN.md`](../KANBAN.md) for deciding what to work on next, in three columns:

- **Backlog**: open cards you have not prioritised yet, in `KANBAN.md` order.
- **Ongoing**: your priorities, in three sections, **Now**, **Next** and **Later**. Drag cards in (or use
  the buttons on each card) and reorder them with ↑ ↓. A card whose status in `KANBAN.md` is "In progress"
  appears at the end of **Now** on its own, unless you have already placed it in a section. It is not written to
  `priorities.json` until you move it yourself, so it leaves Now again when its status changes. To send one back
  to Backlog, change its status in `KANBAN.md`.
- **Completed**: finished cards from [`../archive.md`](../archive.md), read-only.

Filter by area, search text or "In progress only".

## Launch

From the repository root (Python 3.10+, standard library only, no `uv sync` needed):

```bash
python3 docs/plan/board/board.py --open
```

It serves on <http://127.0.0.1:8190> and stays up until Ctrl+C. Options:

| Option | What it does |
|---|---|
| `--open` | Open the board in the default browser |
| `--port 8200` | Use another port (or set `KANBAN_BOARD_PORT`) |
| `--check` | Parse `KANBAN.md`, print card counts and exit (no server) |

In the Claude desktop app, the `kanban-board` entry in `.claude/launch.json` starts it in the Browser pane.
Opening `index.html` directly from disk does not work; it needs the server.

## What it reads and writes

- `KANBAN.md` stays the source of truth. The board only reads it; edit the file to add, change or finish
  cards, then press **Reload**.
- Your priority order is saved to `docs/plan/priorities.json` (card IDs per lane) on every change. Commit it
  if you want the order shared with other sessions and machines. Cards that leave `KANBAN.md` drop out of the
  lanes on the next load.
- **Copy plan for Claude** copies the Now and Next cards, in order, as a prompt to paste into a Claude Code
  session.

The server binds to `127.0.0.1` only and accepts nothing but lane lists of card IDs.
