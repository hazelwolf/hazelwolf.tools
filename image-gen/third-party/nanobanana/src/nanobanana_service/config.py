"""Environment + path configuration. Imported first by the package __init__."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

TOOL_ROOT = Path(__file__).resolve().parents[2]


def _find_workspace_root() -> Path:
    for p in Path(__file__).resolve().parents:
        if (p / "INSTRUCTIONS.md").exists():
            return p
    return TOOL_ROOT


WORKSPACE_ROOT = _find_workspace_root()
load_dotenv(WORKSPACE_ROOT / ".env")  # shared; real env vars still win
load_dotenv(TOOL_ROOT / ".env", override=True)  # optional tool-local overrides


def _path(name: str, default: Path) -> Path:
    raw = os.environ.get(name)
    if not raw:
        return default
    p = Path(raw).expanduser()
    return p if p.is_absolute() else (WORKSPACE_ROOT / p).resolve()


def gemini_api_key() -> str | None:
    """The Google key, read at call time so tests and a changed .env need no restart. Never logged."""
    return os.environ.get("NANOBANANA_GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY") or None


DEFAULT_MODEL = os.environ.get("NANOBANANA_MODEL", "gemini-nano-banana-2.1")
OUTPUT_DIR = _path("NANOBANANA_OUTPUT_DIR", TOOL_ROOT / "outputs")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
# Seconds one Gemini request may take (4K Pro images can take a minute or more).
TIMEOUT_S = float(os.environ.get("NANOBANANA_TIMEOUT_S", "300"))

API_HOST = os.environ.get("NANOBANANA_API_HOST") or os.environ.get("API_HOST", "127.0.0.1")
API_PORT = int(os.environ.get("NANOBANANA_PORT", "8170"))
MCP_PORT = int(os.environ.get("NANOBANANA_MCP_PORT", "8171"))
API_KEY = os.environ.get("NANOBANANA_API_KEY") or None  # optional bearer token for our HTTP API (not the Google key)
MAX_UPLOAD_MB = int(os.environ.get("NANOBANANA_MAX_UPLOAD_MB", "20"))
