"""Font discovery without renderer side effects."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List

from .paths import resource_path


@dataclass(frozen=True, slots=True)
class FontEntry:
    name: str
    path: str


def discover_fonts(font_dir: str = "ttf_library") -> List[FontEntry]:
    root = resource_path(font_dir)
    if not root.is_dir():
        return []
    return [
        FontEntry(path.stem, str(path))
        for path in sorted(root.glob("*.ttf"), key=lambda item: item.name.lower())
        if path.is_file()
    ]
