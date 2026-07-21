"""Backward-compatible resource and UI option helpers."""
from __future__ import annotations

from .fonts import discover_fonts
from .paths import project_root, resource_path


def _get_project_root() -> str:
    return str(project_root())


def get_resource_path(relative_path: str) -> str:
    return str(resource_path(relative_path))


class BasicTools:
    def __init__(self):
        self.font_color_dict = {
            "black": (0, 0, 0, 255),
            "white": (255, 255, 255, 255),
            "red": (255, 0, 0, 255),
            "blue": (0, 0, 255, 255),
        }
        self.background_color_dict = {
            "transparent": (0, 0, 0, 0),
            "white": (255, 255, 255, 255),
        }
        self.default_rate_dict = {f"x{value}": value for value in (1, 2, 4, 8, 16, 32, 64)}

    @staticmethod
    def get_ttf_file_path() -> tuple[list[str], list[str]]:
        entries = discover_fonts()
        return [entry.name for entry in entries], [entry.path for entry in entries]
