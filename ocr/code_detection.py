"""Code-context tagging for OCR blocks."""
from __future__ import annotations
import re
from typing import List
from common.schemas import Block, Provenance
from .ocr_config import *
from . import ocr_config as cfg
from .ocr_signals import _text, evaluate_code_score
from .block_utils import sort_blocks_by_geometry
from common.geometry_utils import get_line_gap, normalize_bbox

def _sort_blocks(blocks: List[Block]) -> List[Block]:
    """Compatibility wrapper around the shared geometry sorter."""
    return sort_blocks_by_geometry(blocks)

def _mark_as_code(block: Block) -> None:
    try:
        block.mark_as_code()
        return
    except Exception:
        pass
    try:
        block.content_type = "code"
    except Exception:
        pass
    try:
        block.layout_type = "code"
    except Exception:
        pass
    try:
        block.metadata = dict(getattr(block, "metadata", {}) or {})
        block.metadata["is_code"] = True
    except Exception:
        pass

def mark_code_blocks(blocks: List[Block]) -> List[Block]:
    """先强规则标记代码，再用相邻上下文补全代码片段。"""
    if not blocks:
        return blocks

    blocks = _sort_blocks(blocks)
    scores = [evaluate_code_score(getattr(b, "content", "")) if getattr(b, "is_text", False) else 0 for b in blocks]
    strong = [s >= OCR_CODE_STRONG_THRESHOLD for s in scores]

    # 先标记强代码块；再根据开关决定是否用上下文补全弱代码片段。
    for is_strong, block in zip(strong, blocks):
        if is_strong and getattr(block, "is_text", False):
            _mark_as_code(block)

    if not cfg.OCR_MARK_CODE_CONTEXT:
        return blocks

    def weak_code_fragment(block, score):
        content = _text(getattr(block, "content", "")).lower()
        return (
            score >= OCR_CODE_CONTEXT_THRESHOLD
            or content in {"end", "else", "case", "otherwise", "}"}
            or bool(re.search(r"^[\]\)};]+$", content))
        )

    loose = [weak_code_fragment(b, s) for b, s in zip(blocks, scores)]

    for i, block in enumerate(blocks):
        if strong[i] or not loose[i] or not getattr(block, "is_text", False):
            continue
        b_box = normalize_bbox(getattr(block, "bbox", []))
        if not b_box:
            continue

        b_h = max(1.0, b_box[3] - b_box[1])
        for j in range(max(0, i - OCR_CODE_CONTEXT_LOOKAROUND), min(len(blocks), i + OCR_CODE_CONTEXT_LOOKAROUND + 1)):
            if i == j or not strong[j]:
                continue
            o_box = normalize_bbox(getattr(blocks[j], "bbox", []))
            if not o_box:
                continue

            y_gap = max(0.0, max(b_box[1], o_box[1]) - min(b_box[3], o_box[3]))
            _, _, overlap_x, _ = get_line_gap(b_box, o_box)

            x_aligned = abs(b_box[0] - o_box[0]) <= OCR_CODE_CONTEXT_X_ALIGN or overlap_x > 0
            if x_aligned and y_gap <= max(OCR_CODE_CONTEXT_MIN_Y_GAP, OCR_CODE_CONTEXT_HEIGHT_FACTOR * b_h):
                _mark_as_code(block)
                break

    return blocks
