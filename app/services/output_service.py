"""Read-only access to generated preview folders and images."""
from __future__ import annotations

import base64
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict


def _open_with_default_app(path: Path) -> None:
    """Open *path* with the operating system's default application."""
    resolved = str(path.resolve())
    if sys.platform.startswith("win"):
        os.startfile(resolved)  # type: ignore[attr-defined]
        return
    command = ["open", resolved] if sys.platform == "darwin" else ["xdg-open", resolved]
    subprocess.Popen(
        command,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


class OutputService:
    def __init__(self, outputs_dir: Path):
        self.outputs_dir = outputs_dir.resolve()

    def _safe_child(self, *parts: str) -> Path:
        candidate = self.outputs_dir.joinpath(*map(str, parts)).resolve()
        if self.outputs_dir != candidate and self.outputs_dir not in candidate.parents:
            raise ValueError("非法输出路径")
        return candidate

    def folders(self) -> Dict[str, Any]:
        if not self.outputs_dir.is_dir():
            return {"status": "success", "folders": []}
        names = [
            item.name
            for item in self.outputs_dir.iterdir()
            if item.is_dir() and item.name != "del"
        ]
        names.sort(key=lambda value: (0, int(value)) if value.isdigit() else (1, value.lower()))
        return {"status": "success", "folders": names}

    def pages(self, folder_name: str) -> Dict[str, Any]:
        folder = self._safe_child(folder_name)
        if not folder.is_dir():
            return {"status": "success", "pages": []}
        pages = sorted(
            (item.stem for item in folder.glob("*.png") if item.stem.isdigit()),
            key=int,
        )
        return {"status": "success", "pages": pages}

    def _image_path(self, folder_name: str, page_name: str) -> Path:
        if not str(page_name).isdigit():
            raise ValueError("页码无效")
        return self._safe_child(folder_name, f"{page_name}.png")

    def image_base64(self, folder_name: str, page_name: str) -> Dict[str, Any]:
        try:
            image = self._image_path(folder_name, page_name)
        except ValueError as exc:
            return {"status": "error", "message": str(exc)}
        if not image.is_file():
            return {"status": "error", "message": "图片文件不存在"}
        encoded = base64.b64encode(image.read_bytes()).decode("ascii")
        return {"status": "success", "data": f"data:image/png;base64,{encoded}"}

    def open_image(self, folder_name: str, page_name: str) -> Dict[str, Any]:
        try:
            image = self._image_path(folder_name, page_name)
        except ValueError as exc:
            return {"status": "error", "message": str(exc)}
        if not image.is_file():
            return {"status": "error", "message": "图片文件不存在"}
        try:
            _open_with_default_app(image)
        except Exception as exc:
            return {"status": "error", "message": f"无法打开图片：{exc}"}
        return {"status": "success", "path": str(image)}
