"""Font-related caches used by handwriting renderers."""
from __future__ import annotations

from functools import lru_cache
import os
from typing import Tuple

from fontTools.ttLib import TTFont
from PIL import ImageFont

from .mathjax_client import fetch_mathjax_svg as _fetch_mathjax_svg


@lru_cache(maxsize=512)
def load_font_cached(font_path: str = "", size: int = 60):
    """Cache PIL font objects by path and size."""
    size = int(max(1, size))
    try:
        return ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default()
    except Exception:
        return ImageFont.load_default()


@lru_cache(maxsize=128)
def scan_variant_font_paths(variant_font_dir: str = "") -> Tuple[str, ...]:
    if not variant_font_dir or not os.path.isdir(variant_font_dir):
        return tuple()
    return tuple(
        os.path.join(variant_font_dir, filename)
        for filename in sorted(os.listdir(variant_font_dir))
        if filename.lower().endswith(".ttf")
    )


@lru_cache(maxsize=512)
def load_variant_font_entry(path: str, size: int):
    pil_font = load_font_cached(path, int(size))
    tt_file = None
    try:
        tt_file = TTFont(path)
        cmap = tt_file.getBestCmap() or {}
        return {
            "font": pil_font,
            "supported_chars": frozenset(chr(codepoint) for codepoint in cmap),
        }
    finally:
        if tt_file is not None:
            try:
                tt_file.close()
            except Exception:
                pass
