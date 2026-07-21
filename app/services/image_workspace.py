"""Image workspace preparation and optional source-folder organization."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re
import shutil
import tempfile
from typing import List, Optional, Tuple

SUPPORTED_SUFFIXES = {".png", ".jpg", ".jpeg"}
_NUMERIC_PNG = re.compile(r"^\d+\.png$", re.IGNORECASE)


@dataclass(frozen=True)
class SourceOrganizationResult:
    performed: bool
    normalized_count: int = 0
    archived_count: int = 0
    backup_dir: Optional[Path] = None
    reason: str = ""


def _source_images(source_dir: Path) -> List[Path]:
    images = [
        item
        for item in source_dir.iterdir()
        if item.is_file() and item.suffix.lower() in SUPPORTED_SUFFIXES
    ]
    images.sort(key=lambda item: (item.stat().st_mtime, item.name.lower()))
    return images


def _write_png(source: Path, destination: Path) -> None:
    if source.suffix.lower() == ".png":
        shutil.copy2(source, destination)
        return
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("转换 JPG/JPEG 需要安装 Pillow") from exc
    with Image.open(source) as opened:
        opened.convert("RGB").save(destination, format="PNG")


def organize_source_folder(source: str | Path) -> SourceOrganizationResult:
    """Optionally restore the legacy in-place source-folder organization.

    Safety changes compared with the historical implementation:
    - it runs only when explicitly requested by the UI;
    - old numeric PNG files and original named images are moved to a timestamped
      ``del/source_cleanup-*`` backup rather than permanently deleted;
    - JPEG files are actually decoded and re-encoded as PNG;
    - if the folder contains only numeric PNG files, no destructive action is
      taken because those files may be the user's originals.
    """
    source_dir = Path(source).expanduser().resolve()
    if not source_dir.is_dir():
        raise FileNotFoundError(f"图片目录不存在: {source_dir}")

    all_images = _source_images(source_dir)
    named_sources = [path for path in all_images if not _NUMERIC_PNG.match(path.name)]
    numeric_pngs = [path for path in all_images if _NUMERIC_PNG.match(path.name)]

    if not named_sources:
        return SourceOrganizationResult(
            performed=False,
            reason="未找到非数字命名的原图；为避免误清理可能的原始数字图片，已跳过整理。",
        )

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_dir = source_dir / "del" / f"source_cleanup-{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=False)

    moved: List[Tuple[Path, Path]] = []
    created: List[Path] = []
    try:
        with tempfile.TemporaryDirectory(prefix="snapwrite-source-stage-", dir=source_dir.parent) as tmp:
            staging = Path(tmp)
            staged_outputs: List[Path] = []
            for index, original in enumerate(named_sources, start=1):
                output = staging / f"{index}.png"
                _write_png(original, output)
                staged_outputs.append(output)

            # Archive both stale numeric PNGs and the named originals that are
            # about to be replaced by normalized numeric PNGs.
            for original in [*numeric_pngs, *named_sources]:
                archived = backup_dir / original.name
                if archived.exists():
                    archived = backup_dir / f"{original.stem}-{len(moved) + 1}{original.suffix}"
                shutil.move(str(original), archived)
                moved.append((archived, original))

            for staged in staged_outputs:
                destination = source_dir / staged.name
                shutil.move(str(staged), destination)
                created.append(destination)
    except Exception:
        for path in created:
            try:
                path.unlink(missing_ok=True)
            except Exception:
                pass
        for archived, original in reversed(moved):
            try:
                original.parent.mkdir(parents=True, exist_ok=True)
                if archived.exists():
                    shutil.move(str(archived), original)
            except Exception:
                pass
        try:
            if backup_dir.exists() and not any(backup_dir.iterdir()):
                backup_dir.rmdir()
        except Exception:
            pass
        raise

    return SourceOrganizationResult(
        performed=True,
        normalized_count=len(named_sources),
        archived_count=len(moved),
        backup_dir=backup_dir,
    )


def prepare_image_workspace(source: str | Path, target: str | Path) -> List[Path]:
    """Copy source images into a clean numeric PNG runtime workspace."""
    source_dir = Path(source).expanduser().resolve()
    target_dir = Path(target).expanduser().resolve()
    if not source_dir.is_dir():
        raise FileNotFoundError(f"图片目录不存在: {source_dir}")
    if source_dir == target_dir or source_dir in target_dir.parents:
        raise ValueError("运行工作区不能位于用户图片目录内部")

    target_dir.mkdir(parents=True, exist_ok=True)
    for item in target_dir.iterdir():
        if item.is_file() or item.is_symlink():
            item.unlink()
        elif item.is_dir():
            shutil.rmtree(item)

    sources = _source_images(source_dir)
    if not sources:
        raise ValueError("目录中没有找到 PNG/JPG/JPEG 图片")

    outputs: List[Path] = []
    for index, image in enumerate(sources, start=1):
        destination = target_dir / f"{index}.png"
        _write_png(image, destination)
        outputs.append(destination)
    return outputs
