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


# Credentials are read at call time so a changed .env or a test needs no restart. Values are never logged.
def gemini_api_key() -> str | None:
    """Gemini API key for the `omni` backend."""
    return os.environ.get("GOOGLE_VIDEO_GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY") or None


def gcp_project() -> str | None:
    """Google Cloud project for the `veo` backend (Vertex AI, auth by Application Default Credentials)."""
    return os.environ.get("GOOGLE_VIDEO_GCP_PROJECT") or os.environ.get("GOOGLE_CLOUD_PROJECT") or None


def gcp_location() -> str:
    return os.environ.get("GOOGLE_VIDEO_GCP_LOCATION", "us-central1")


DEFAULT_BACKEND = os.environ.get("GOOGLE_VIDEO_BACKEND", "omni").strip().lower()
OMNI_MODEL = os.environ.get("GOOGLE_VIDEO_OMNI_MODEL", "gemini-omni-1.2-flash")
VEO_MODEL = os.environ.get("GOOGLE_VIDEO_VEO_MODEL", "veo-3.1-generate-001")
# Optional gs:// prefix for Veo output; without it Vertex returns the video bytes inline.
VEO_OUTPUT_GCS_URI = os.environ.get("GOOGLE_VIDEO_VEO_OUTPUT_GCS_URI") or None

OUTPUT_DIR = _path("GOOGLE_VIDEO_OUTPUT_DIR", TOOL_ROOT / "outputs")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
# Longest one clip may take end to end, and how often a running Veo operation is polled.
TIMEOUT_S = float(os.environ.get("GOOGLE_VIDEO_TIMEOUT_S", "900"))
POLL_S = float(os.environ.get("GOOGLE_VIDEO_POLL_S", "10"))
# Clips rendered at once (each is a cloud request; this only bounds spend rate and local threads).
WORKERS = int(os.environ.get("GOOGLE_VIDEO_WORKERS", "2"))
MAX_JOBS = int(os.environ.get("GOOGLE_VIDEO_MAX_JOBS", "100"))
# Paid clips waiting for a worker; submit() rejects more with 429 so a large batch cannot pile up unbounded spend.
MAX_QUEUED = int(os.environ.get("GOOGLE_VIDEO_MAX_QUEUED", "10"))

API_HOST = os.environ.get("GOOGLE_VIDEO_API_HOST") or os.environ.get("API_HOST", "127.0.0.1")
API_PORT = int(os.environ.get("GOOGLE_VIDEO_PORT", "8160"))
MCP_PORT = int(os.environ.get("GOOGLE_VIDEO_MCP_PORT", "8161"))
API_KEY = os.environ.get("GOOGLE_VIDEO_API_KEY") or None  # optional bearer token for our HTTP API (not a Google key)
MAX_UPLOAD_MB = int(os.environ.get("GOOGLE_VIDEO_MAX_UPLOAD_MB", "20"))
