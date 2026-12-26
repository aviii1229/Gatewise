"""Isolated demo launcher. Keeps hosted previews independent of any live configuration."""

import os
from pathlib import Path

os.environ.update(
    MODE="demo",
    DATA_DIR=str(Path(__file__).resolve().parent / "data" / "preview"),
    PYTHON_DOTENV_DISABLED="1",
)
from app import app as app
