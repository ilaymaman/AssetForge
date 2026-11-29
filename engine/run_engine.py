"""Start the AssetForge Engine on 127.0.0.1:8765 (works from any working directory)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn  # noqa: E402

from assetforge_engine.api import create_app  # noqa: E402
from assetforge_engine.config import HOST, PORT  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(create_app(), host=HOST, port=PORT, log_level="info")
