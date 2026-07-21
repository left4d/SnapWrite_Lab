"""Small geometry-only helpers shared by OCR post-processing stages."""
from __future__ import annotations

from typing import Iterable, List

from common.geometry_utils import normalize_bbox
from common.schemas import Block


def sort_blocks_by_geometry(blocks: Iterable[Block]) -> List[Block]:
    """Return blocks in stable top-to-bottom, left-to-right order."""
    def key_fn(block: Block):
        box = normalize_bbox(getattr(block, "bbox", [])) or [0.0, 0.0, 0.0, 0.0]
        return box[1], box[0]

    return sorted(blocks, key=key_fn)
