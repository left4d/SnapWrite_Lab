"""Fail when two repository paths collide on a case-insensitive filesystem."""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    collisions = defaultdict(list)
    for path in ROOT.rglob('*'):
        if '__pycache__' in path.parts or '.git' in path.parts:
            continue
        rel = path.relative_to(ROOT).as_posix()
        collisions[rel.casefold()].append(rel)
    bad = [items for items in collisions.values() if len(items) > 1]
    if bad:
        details = '\n'.join('  - ' + ' / '.join(items) for items in bad)
        raise SystemExit('Case-insensitive path collisions detected:\n' + details)
    print('Case-insensitive path collision check passed.')


if __name__ == '__main__':
    main()
