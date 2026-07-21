"""Filesystem layout used by the desktop application."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from common.paths import project_root


@dataclass(frozen=True, slots=True)
class AppPaths:
    root: Path
    web_dir: Path
    render_server: Path
    outputs_dir: Path
    ocr_dir: Path
    workspace_dir: Path

    @classmethod
    def discover(cls, root: Path | None = None) -> "AppPaths":
        base = (root or project_root()).resolve()
        return cls(
            root=base,
            web_dir=base / "web",
            render_server=base / "render_server.js",
            outputs_dir=base / "outputs",
            ocr_dir=base / "ocr_temp",
            workspace_dir=base / ".runtime" / "ocr_input",
        )

    def ensure_runtime_dirs(self) -> None:
        self.outputs_dir.mkdir(parents=True, exist_ok=True)
        self.ocr_dir.mkdir(parents=True, exist_ok=True)
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
