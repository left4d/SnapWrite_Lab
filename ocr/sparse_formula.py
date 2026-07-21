"""Sparse-canvas formula rescue logic, isolated from normal recovery."""
from __future__ import annotations
import re
from typing import List
from common.schemas import Block
from common.geometry_utils import normalize_bbox, get_union_bbox, get_line_gap
from .ocr_config import *
from .ocr_signals import _text, _words, evaluate_formula_score, is_suspected_formula, looks_like_code
from .formula_recovery import _is_weak_formula_atom, _new_formula_block
from .block_utils import sort_blocks_by_geometry

def recover_sparse_formula_canvas(blocks: List[Block]) -> List[Block]:
    """
    回收“整张图是一个二维公式，但 OCR 把它切成多个普通文本块”的场景。

    典型情况：
    - 积分号、等号或分式线没有被 OCR 识别；
    - 只剩 T、V、ds、S、0、α_v ds 等短碎片；
    - 普通强 seed 规则无法把这些碎片合成一个公式。

    本规则非常保守：
    1. 页面中不能有中文或长自然语言；
    2. 至少 4 个短数学碎片；
    3. 必须存在希腊字母、运算符或其他强数学信号；
    4. 碎片必须在二维方向上形成一个足够大的公式画布；
    5. 横向最大断裂不能过大，避免把多个无关标签强行合并。
    """
    if not blocks:
        return blocks

    # 已有真正公式块时，优先沿用原有公式结果，避免重复造框。
    if any(
        getattr(b, "is_formula", False)
        or getattr(b, "is_formula_recovered", False)
        for b in blocks
    ):
        return blocks

    indexed_text_blocks = [
        (i, b)
        for i, b in enumerate(blocks)
        if getattr(b, "is_text", False)
        and not getattr(b, "is_code", False)
        and normalize_bbox(getattr(b, "bbox", []))
        and _text(getattr(b, "content", ""))
    ]
    if len(indexed_text_blocks) < 4:
        return blocks

    selected = []
    atom_count = 0
    short_count = 0
    strong_signal_count = 0

    for i, b in indexed_text_blocks:
        t = _text(getattr(b, "content", ""))
        compact = re.sub(r"\s+", "", t)

        # 中文、代码和明显自然语言直接否决整页公式回收。
        if re.search(r"[\u4e00-\u9fff]", t):
            return blocks
        if looks_like_code(t):
            return blocks

        long_words = [
            w for w in _words(t)
            if len(w) >= 5 and w.lower() not in MATH_FUNCS
        ]
        if long_words and evaluate_formula_score(t) < OCR_FORMULA_THRESHOLD:
            return blocks

        if len(compact) <= 12:
            short_count += 1

        if (
            _is_weak_formula_atom(b)
            or is_suspected_formula(t, getattr(b, "score", 1.0))
            or bool(re.fullmatch(r"[=≈≤≥+\-*/^_]+", compact))
        ):
            atom_count += 1

        if re.search(
            r"[=≈≤≥∑∫√∞∂^_+\-*/]|\\[A-Za-z]+|[α-ωΑ-Ω]",
            t,
        ):
            strong_signal_count += 1

        selected.append((i, b))

    total = len(selected)
    if short_count / max(total, 1) < 0.75:
        return blocks
    if atom_count / max(total, 1) < 0.75:
        return blocks
    if strong_signal_count < 1:
        return blocks

    boxes = [
        normalize_bbox(getattr(b, "bbox", []))
        for _, b in selected
    ]
    boxes = [box for box in boxes if box]
    mbr = get_union_bbox(boxes)
    if not mbr:
        return blocks

    widths = [max(1.0, box[2] - box[0]) for box in boxes]
    heights = [max(1.0, box[3] - box[1]) for box in boxes]
    median_w = sorted(widths)[len(widths) // 2]
    median_h = sorted(heights)[len(heights) // 2]

    span_w = max(1.0, mbr[2] - mbr[0])
    span_h = max(1.0, mbr[3] - mbr[1])

    # 必须是明显的二维公式画布，而不是一排普通短标签。
    if span_w < max(240.0, 4.0 * median_w):
        return blocks
    if span_h < max(120.0, 2.0 * median_h):
        return blocks

    y_centers = sorted((box[1] + box[3]) / 2.0 for box in boxes)
    if y_centers[-1] - y_centers[0] < 1.20 * median_h:
        return blocks

    # 防止把相距极远的多个独立区域合并。
    x_sorted = sorted(boxes, key=lambda box: box[0])
    max_gap_x = 0.0
    current_right = x_sorted[0][2]
    for box in x_sorted[1:]:
        max_gap_x = max(max_gap_x, max(0.0, box[0] - current_right))
        current_right = max(current_right, box[2])

    if max_gap_x > max(220.0, 0.28 * span_w):
        return blocks

    cluster = [b for _, b in selected]
    formula_block = _new_formula_block(cluster, mbr)

    joined_text = " ".join(_text(getattr(b, "content", "")) for b in cluster)
    formula_block.metadata.update({
        "formula_canvas_rescued": True,
        "formula_canvas_reason": "sparse_2d_math_fragments",
        "formula_score": max(
            OCR_FORMULA_STRONG_THRESHOLD + 10,
            evaluate_formula_score(joined_text),
        ),
        "cluster_size": len(cluster),
        "ocr_text": joined_text[:240],
        "canvas_span_w": round(span_w, 2),
        "canvas_span_h": round(span_h, 2),
        "canvas_max_gap_x": round(max_gap_x, 2),
    })
    try:
        if "sparse_formula_canvas_recovered" not in formula_block.provenance.modifiers:
            formula_block.provenance.modifiers.append(
                "sparse_formula_canvas_recovered"
            )
    except Exception:
        pass

    remove_indices = {i for i, _ in selected}
    out = [b for i, b in enumerate(blocks) if i not in remove_indices]
    out.append(formula_block)
    return sort_blocks_by_geometry(out)
