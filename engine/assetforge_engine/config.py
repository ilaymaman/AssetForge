"""Runtime paths and constants. No machine-specific paths are hardcoded."""
from __future__ import annotations

import os
from pathlib import Path

HOST = "127.0.0.1"  # never bind publicly by default
PORT = int(os.environ.get("ASSETFORGE_PORT", "8765"))

ENGINE_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = ENGINE_ROOT / "blender_toolkit"


def data_dir() -> Path:
    """User data lives outside the source tree (%LOCALAPPDATA%/AssetForge by default)."""
    override = os.environ.get("ASSETFORGE_DATA")
    if override:
        base = Path(override)
    else:
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "AssetForge"
    base.mkdir(parents=True, exist_ok=True)
    (base / "assets").mkdir(exist_ok=True)
    (base / "jobs").mkdir(exist_ok=True)
    return base


ALLOWED_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        "ASSETFORGE_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,app://assetforge"
    ).split(",")
    if o.strip()
]

BLENDER_TIMEOUT_S = int(os.environ.get("ASSETFORGE_BLENDER_TIMEOUT", "300"))
