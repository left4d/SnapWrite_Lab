"""Configuration-file persistence independent from webview dialogs."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Mapping


class ConfigService:
    @staticmethod
    def save(path: str, data: Mapping[str, Any]) -> Dict[str, Any]:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(dict(data), ensure_ascii=False, indent=2), encoding="utf-8")
        return {"status": "success", "path": str(target)}

    @staticmethod
    def load(path: str) -> Dict[str, Any]:
        target = Path(path)
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("配置文件根节点必须是 JSON 对象")
        return {"status": "success", "data": data, "path": str(target)}
