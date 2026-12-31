"""File logging that works from any working directory."""

from __future__ import annotations

import logging
from pathlib import Path

from .paths import log_file


def setup_logging(launched_from_toolkit: bool = False) -> Path:
    path = log_file()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(path, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
    logging.info("Android Adware Scanner starting")
    if launched_from_toolkit:
        logging.info("Launched from toolkit (--launched-from-toolkit)")
    return path
