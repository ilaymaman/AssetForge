"""Run the engine: python -m assetforge_engine"""
import uvicorn

from .api import create_app
from .config import HOST, PORT

if __name__ == "__main__":
    uvicorn.run(create_app(), host=HOST, port=PORT, log_level="info")
