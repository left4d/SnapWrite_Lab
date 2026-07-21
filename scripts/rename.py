"""Image normalization utilities.

The desktop OCR flow no longer renames files in the user's source directory.
This module remains as a compatibility utility for manual use.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import tempfile
from typing import List

from PIL import Image

SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg"}


def _ordered_images(directory: Path) -> List[Path]:
    return sorted(
        (
            path
            for path in directory.iterdir()
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
        ),
        key=lambda path: (path.stat().st_mtime, path.name.lower()),
    )


def normalize_images_by_date(source: str | Path, target: str | Path) -> List[Path]:
    """Copy images to ``target`` as valid numeric PNG files.

    Source files are never modified. JPEG files are decoded and encoded as PNG,
    rather than merely receiving a misleading ``.png`` suffix.
    """
    source_path = Path(source).expanduser().resolve()
    target_path = Path(target).expanduser().resolve()
    if not source_path.is_dir():
        raise NotADirectoryError(source_path)
    if source_path == target_path:
        raise ValueError("source and target must be different directories")

    images = _ordered_images(source_path)
    if not images:
        return []

    target_path.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="snapwrite-normalize-", dir=target_path.parent) as tmp:
        staging = Path(tmp)
        staged: List[Path] = []
        for index, source_file in enumerate(images, start=1):
            output = staging / f"{index}.png"
            with Image.open(source_file) as image:
                image.convert("RGB").save(output, format="PNG")
            staged.append(output)

        for existing in target_path.glob("*.png"):
            if existing.stem.isdigit():
                existing.unlink()
        outputs = []
        for staged_file in staged:
            destination = target_path / staged_file.name
            shutil.move(str(staged_file), destination)
            outputs.append(destination)
    return outputs


def rename_images_by_date(directory: str = ".") -> None:
    """Compatibility wrapper using a non-destructive ``numeric_png`` folder."""
    source = Path(directory).expanduser().resolve()
    target = source / "numeric_png"
    outputs = normalize_images_by_date(source, target)
    if outputs:
        print(f"完成：已在 {target} 生成 {len(outputs)} 个数字 PNG；源文件未修改。")
    else:
        print("没有找到 PNG/JPG/JPEG 图片。")


def main() -> None:
    parser = argparse.ArgumentParser(description="按修改时间复制并规范化为数字 PNG")
    parser.add_argument("source", help="源图片目录")
    parser.add_argument("target", nargs="?", help="输出目录，默认 <source>/numeric_png")
    args = parser.parse_args()
    source = Path(args.source)
    target = Path(args.target) if args.target else source / "numeric_png"
    outputs = normalize_images_by_date(source, target)
    print(f"生成 {len(outputs)} 个文件到 {target.resolve()}")


if __name__ == "__main__":
    main()
