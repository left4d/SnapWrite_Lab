"""Public OCR block post-processing orchestration."""
from __future__ import annotations
from typing import List
from common.schemas import Block
from .mixed_formula import split_mixed_formula_text_blocks
from .code_detection import mark_code_blocks
from .block_utils import sort_blocks_by_geometry
from .formula_recovery import recover_suspected_formulas
from .sparse_formula import recover_sparse_formula_canvas

def postprocess_ocr_blocks(blocks: List[Block]) -> List[Block]:
    if not blocks:
        return blocks
    blocks = mark_code_blocks(blocks)
    blocks = split_mixed_formula_text_blocks(blocks)
    blocks = recover_suspected_formulas(blocks)
    blocks = recover_sparse_formula_canvas(blocks)
    return sort_blocks_by_geometry(blocks)

def fix_fragmented_formulas_mbr(blocks, margin_x=40.0, margin_y=60.0):
    return recover_suspected_formulas(mark_code_blocks(blocks))

def merge_suspected_formulas(blocks, max_iters=1):
    return blocks
