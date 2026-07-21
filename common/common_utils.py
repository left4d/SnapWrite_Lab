# common_utils.py
"""Small shared helpers for OCR / layout / formula pipelines.

This module deliberately keeps only dependency-light utilities here so every
pipeline stage can reuse the same behavior without circular imports.
"""
from __future__ import annotations
import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from common.schemas import Block

_TRUE_SET = {"1", "true", "yes", "y", "on"}
_FALSE_SET = {"0", "false", "no", "n", "off"}


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = str(value).strip().lower()
    if normalized in _TRUE_SET:
        return True
    if normalized in _FALSE_SET:
        return False
    return default


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except Exception:
        return default


def env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except Exception:
        return default


def safe_float(value: Any, default: float = 0.0, *, min_value: Optional[float] = None,
               max_value: Optional[float] = None) -> float:
    try:
        out = float(value)
    except Exception:
        out = default
    if min_value is not None:
        out = max(min_value, out)
    if max_value is not None:
        out = min(max_value, out)
    return out


def ensure_parent_dir(path: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)


def write_json(path: str, data: Dict[str, Any], *, indent: int = 2) -> None:
    ensure_parent_dir(path)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent, default=str)


def write_blocks_json(path: str, blocks: Sequence[Block], *, merged_text: Optional[str] = None,
                      indent: int = 2) -> None:
    data: Dict[str, Any] = {"blocks": [b.to_dict() if isinstance(b, Block) else b for b in blocks]}
    if merged_text is not None:
        data["merged_text"] = merged_text
    write_json(path, data, indent=indent)


def load_json(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_blocks_json(path: str) -> List[Block]:
    data = load_json(path)
    return [Block.from_dict(b) for b in data.get("blocks", [])]


def natural_sort_key(path: str) -> Tuple[int, Any]:
    stem = os.path.splitext(os.path.basename(path))[0]
    return (0, int(stem)) if stem.isdigit() else (1, stem)


def collect_image_files(input_dir: str, pattern: str = r"^\d+\.png$", recursive: bool = False) -> List[str]:
    matcher = re.compile(pattern)
    paths: List[str] = []
    if recursive:
        for root, _, files in os.walk(input_dir):
            for filename in files:
                if matcher.match(filename):
                    paths.append(os.path.join(root, filename))
    else:
        for filename in os.listdir(input_dir):
            if matcher.match(filename):
                paths.append(os.path.join(input_dir, filename))
    paths.sort(key=natural_sort_key)
    return paths


def output_json_path_for_image(img_path: str, input_dir: str, output_dir: str, suffix: str,
                               recursive: bool = False) -> str:
    base_name = os.path.splitext(os.path.basename(img_path))[0]
    if not recursive:
        return os.path.join(output_dir, base_name + suffix)

    rel_path = os.path.relpath(os.path.dirname(img_path), input_dir)
    out_subdir = os.path.join(output_dir, rel_path)
    os.makedirs(out_subdir, exist_ok=True)
    return os.path.join(out_subdir, base_name + suffix)


def safe_predict_batch(items: List[Any], predict_batch: Callable[[List[Any]], Any], *,
                       label: str = "batch_predict") -> List[Any]:
    """Run a batch predictor defensively and normalize the result length."""
    if not items:
        return []
    try:
        results = predict_batch(items)
    except Exception as exc:
        print(f"⚠️ {label} 失败：{exc}")
        return [None] * len(items)

    if results is None:
        return [None] * len(items)
    if not isinstance(results, list):
        results = list(results)
    if len(results) < len(items):
        results += [None] * (len(items) - len(results))
    elif len(results) > len(items):
        results = results[:len(items)]
    return results


def batched(items: Sequence[Any], batch_size: int) -> Iterable[Sequence[Any]]:
    batch_size = max(1, int(batch_size or 1))
    for i in range(0, len(items), batch_size):
        yield items[i:i + batch_size]
