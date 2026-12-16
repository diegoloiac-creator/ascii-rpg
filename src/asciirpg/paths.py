"""Filesystem locations. Override the data/save roots with env vars for tests or mods."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    return Path(os.environ.get("ASCIIRPG_DATA", PROJECT_ROOT / "data"))


def save_dir() -> Path:
    return Path(os.environ.get("ASCIIRPG_SAVES", PROJECT_ROOT / "saves"))


FONTS_DIR = PROJECT_ROOT / "assets" / "fonts"
DEFAULT_FONT = "terminal10x16_gs_ro.png"  # any 16x16-grid CP437 sheet works


def font_path(name: str | None = None) -> Path:
    return FONTS_DIR / (name or os.environ.get("ASCIIRPG_FONT", DEFAULT_FONT))
