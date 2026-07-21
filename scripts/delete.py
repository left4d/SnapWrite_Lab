"""Explicit filesystem maintenance commands.

No operation runs on an embedded machine-specific path. Destructive CLI actions
require a user-supplied directory and support ``--dry-run``.
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import re
import shutil
from typing import Iterable, List

_NUMERIC_PNG = re.compile(r"^\d+\.png$", re.IGNORECASE)
_NUMERIC_TXT = re.compile(r"^\d+\.txt$", re.IGNORECASE)


def _files_matching(directory: Path, predicate) -> List[Path]:
    if not directory.is_dir():
        raise NotADirectoryError(directory)
    return [path for path in directory.iterdir() if path.is_file() and predicate(path.name)]


def _replace_backup_dir(directory: Path, name: str = "del") -> Path:
    backup = directory / name
    if backup.exists():
        shutil.rmtree(backup)
    backup.mkdir(parents=True)
    return backup


def _move_files(files: Iterable[Path], target: Path) -> List[Path]:
    moved = []
    for source in files:
        destination = target / source.name
        shutil.move(str(source), destination)
        moved.append(destination)
    return moved


def move_json_to_del(directory: str) -> None:
    root = Path(directory).expanduser().resolve()
    backup = _replace_backup_dir(root)
    moved = _move_files(_files_matching(root, lambda name: name.lower().endswith(".json")), backup)
    print(f"已备份 {len(moved)} 个 JSON 到 {backup}")


def delete_specific_images(directory: str, *, dry_run: bool = False) -> List[Path]:
    root = Path(directory).expanduser().resolve()
    matches = _files_matching(root, _NUMERIC_PNG.match)
    for path in matches:
        print(("将删除" if dry_run else "已删除") + f": {path}")
        if not dry_run:
            path.unlink()
    return matches


def move_txt_to_del(directory: str) -> None:
    root = Path(directory).expanduser().resolve()
    backup = _replace_backup_dir(root)
    moved = _move_files(_files_matching(root, _NUMERIC_TXT.match), backup)
    print(f"已备份 {len(moved)} 个数字 TXT 到 {backup}")


def backup_outputs(outputs_dir: str) -> Path:
    """Move current output entries into a timestamped backup directory."""
    root = Path(outputs_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    backup_root = root / "del"
    backup_root.mkdir(exist_ok=True)
    snapshot = backup_root / datetime.now().strftime("%Y%m%d-%H%M%S")
    snapshot.mkdir()
    for item in list(root.iterdir()):
        if item == backup_root:
            continue
        shutil.move(str(item), snapshot / item.name)
    print(f"输出已备份到 {snapshot}")
    return snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description="SnapWrite 文件维护工具")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("backup-json", "backup-txt", "backup-outputs"):
        command = sub.add_parser(name)
        command.add_argument("directory")
    delete = sub.add_parser("delete-numeric-images")
    delete.add_argument("directory")
    delete.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.command == "backup-json":
        move_json_to_del(args.directory)
    elif args.command == "backup-txt":
        move_txt_to_del(args.directory)
    elif args.command == "backup-outputs":
        backup_outputs(args.directory)
    else:
        delete_specific_images(args.directory, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
