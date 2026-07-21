"""Mixed text/formula block splitting and formula grouping helpers."""
from __future__ import annotations
import copy
import re
from typing import List
from common.schemas import Block
from common.geometry_utils import normalize_bbox, get_union_bbox, get_line_gap
from .ocr_config import *
from .ocr_signals import _text, evaluate_formula_score
from .block_utils import sort_blocks_by_geometry

def _char_visual_weight(ch: str) -> float:
    """估算 OCR 行内字符的视觉宽度，用于把混合文本框近似切成子框。"""
    if "\u4e00" <= ch <= "\u9fff":
        return 1.0
    if ch.isspace():
        return 0.30
    if ch in "ilI1|.,:;'`":
        return 0.32
    if ch in "mwMW@%":
        return 0.85
    return 0.56


def _substring_bbox(bbox, text: str, start: int, end: int) -> List[float]:
    box = normalize_bbox(bbox)
    if not box or not text:
        return list(box or [0.0, 0.0, 0.0, 0.0])
    start = max(0, min(int(start), len(text)))
    end = max(start, min(int(end), len(text)))
    weights = [_char_visual_weight(ch) for ch in text]
    total = max(sum(weights), 1e-6)
    left_ratio = sum(weights[:start]) / total
    right_ratio = sum(weights[:end]) / total
    x1, y1, x2, y2 = box
    w = x2 - x1
    return [x1 + w * left_ratio, y1, x1 + w * right_ratio, y2]


def _clone_block_span(block: Block, start: int, end: int, content: str, role: str) -> Block:
    child = copy.deepcopy(block)
    child.content = content
    child.bbox = _substring_bbox(getattr(block, "bbox", []), str(block.content or ""), start, end)
    child.metadata = dict(getattr(child, "metadata", {}) or {})
    child.metadata.update({
        "split_from_mixed_text": True,
        "mixed_formula_fragment": role == "formula",
        "formula_fragment_role": role,
        "source_content": str(getattr(block, "content", "") or ""),
        "source_bbox": list(getattr(block, "bbox", []) or []),
        "source_span": [int(start), int(end)],
    })
    try:
        if role == "formula" and "mixed_formula_fragment" not in child.provenance.modifiers:
            child.provenance.modifiers.append("mixed_formula_fragment")
        elif role != "formula" and "mixed_text_split" not in child.provenance.modifiers:
            child.provenance.modifiers.append("mixed_text_split")
    except Exception:
        pass
    return child


def _find_mixed_formula_span(text: str) -> Optional[Tuple[int, int, str]]:
    """
    找混合 OCR 行中的主要公式片段。

    支持两种高频结构：
    1. “……为 x=...”：保留“为”之前的正文，把其后的数学后缀拆出；
    2. “公式……请计算/其中……”：把首个中文提示词之前的数学前缀拆出。
    """
    t = str(text or "")
    if not t or not re.search(r"[\u4e00-\u9fff]", t):
        return None

    # 数学前缀 + 中文说明，例如 “/101+20cosqa请计算出...”
    first_cn = re.search(r"[\u4e00-\u9fff]", t)
    if first_cn and first_cn.start() > 0:
        prefix = t[:first_cn.start()].strip()
        if (
            len(prefix) >= 2
            and evaluate_formula_score(prefix) >= OCR_MIXED_FORMULA_MIN_SCORE
            and re.search(r"[=≈≤≥<>+\-*/^_]|[A-Za-z]\d|\d[A-Za-z]", prefix)
        ):
            return (0, first_cn.start(), "prefix")

    # 中文正文 + 数学后缀。用最后一个触发词，避免把前面的 w(q) 一并切走。
    trigger_re = re.compile(r"(?:写为|表示为|可得|得到|满足|等于|为|即|有)")
    matches = list(trigger_re.finditer(t))
    for m in reversed(matches):
        suffix_start = m.end()
        suffix = t[suffix_start:].strip()
        if (
            len(suffix) >= 2
            and evaluate_formula_score(suffix) >= OCR_MIXED_FORMULA_MIN_SCORE
            and re.search(r"[=≈≤≥<>+\-*/^_]", suffix)
        ):
            return (suffix_start, len(t), "suffix")

    return None


def split_mixed_formula_text_blocks(blocks: List[Block]) -> List[Block]:
    """把同一 OCR 框里的正文与公式拆开，避免中文正文阻止公式候选生成。"""
    if not blocks or not OCR_SPLIT_MIXED_FORMULA_TEXT:
        return blocks

    out: List[Block] = []
    for block in blocks:
        if not getattr(block, "is_text", False) or getattr(block, "is_code", False):
            out.append(block)
            continue
        text = str(getattr(block, "content", "") or "")
        span = _find_mixed_formula_span(text)
        if not span:
            out.append(block)
            continue

        start, end, wrap_role = span
        pieces = []
        if start > 0 and text[:start].strip():
            pieces.append(_clone_block_span(block, 0, start, text[:start].strip(), "text"))
        formula_piece = _clone_block_span(block, start, end, text[start:end].strip(), "formula")
        formula_piece.metadata["formula_wrap_role"] = wrap_role
        # 字符宽度估算对数学斜体/上下标通常偏窄：上行尾部向左补偿，
        # 下行头部在中文边界前略微收缩，减少把“请/其中”等正文带入公式图。
        fb = normalize_bbox(formula_piece.bbox)
        if fb:
            fh = max(1.0, fb[3] - fb[1])
            source_box = normalize_bbox(getattr(block, "bbox", [])) or fb
            if wrap_role == "suffix":
                fb[0] = max(source_box[0], fb[0] - 0.46 * fh)
            elif wrap_role == "prefix":
                fb[2] = max(fb[0] + 2.0, fb[2] - 0.30 * fh)
            formula_piece.bbox = fb
        pieces.append(formula_piece)
        if end < len(text) and text[end:].strip():
            pieces.append(_clone_block_span(block, end, len(text), text[end:].strip(), "text"))
        out.extend(pieces)

    return sort_blocks_by_geometry(out)


def _same_formula_group_blocks(a: Block, b: Block) -> bool:
    if _same_formula_group(getattr(a, "bbox", []), getattr(b, "bbox", [])):
        return True

    ma = dict(getattr(a, "metadata", {}) or {})
    mb = dict(getattr(b, "metadata", {}) or {})
    role_a = str(ma.get("formula_wrap_role", "") or "")
    role_b = str(mb.get("formula_wrap_role", "") or "")
    if not ({role_a, role_b} == {"suffix", "prefix"}):
        return False

    upper, lower = (a, b)
    if normalize_bbox(a.bbox)[1] > normalize_bbox(b.bbox)[1]:
        upper, lower = lower, upper
    um = dict(getattr(upper, "metadata", {}) or {})
    lm = dict(getattr(lower, "metadata", {}) or {})
    if um.get("formula_wrap_role") != "suffix" or lm.get("formula_wrap_role") != "prefix":
        return False

    ub = normalize_bbox(upper.bbox)
    lb = normalize_bbox(lower.bbox)
    if not ub or not lb:
        return False
    gap_y = max(0.0, lb[1] - ub[3])
    h_ref = max(1.0, ub[3] - ub[1], lb[3] - lb[1])
    # 下行从左侧重新开始，是排版换行的典型形态。
    wrapped_back_to_left = lb[0] + 0.20 * (lb[2] - lb[0]) < ub[0]
    return bool(gap_y <= max(OCR_FORMULA_WRAP_MAX_GAP_Y, 1.25 * h_ref) and wrapped_back_to_left)


def _build_formula_segments(cluster: List[Block]) -> List[List[float]]:
    """按 suffix/prefix 锚点把跨行公式整理为可拼接的视觉分段。

    重要：普通中文说明块即使含有 q=0、q=±π/a，也不能被并入主公式裁图。
    否则拼接图会把“请计算出……”送给公式模型，导致模型输出正文并覆盖公式。
    """
    filtered_cluster: List[Block] = []
    for b in cluster:
        text = _text(getattr(b, "content", ""))
        meta = dict(getattr(b, "metadata", {}) or {})
        if re.search(r"[\u4e00-\u9fff]", text) and not meta.get("mixed_formula_fragment"):
            continue
        filtered_cluster.append(b)

    if filtered_cluster:
        cluster = filtered_cluster

    anchors = [
        b for b in cluster
        if str(dict(getattr(b, "metadata", {}) or {}).get("formula_wrap_role", "")) in {"suffix", "prefix"}
    ]
    if len(anchors) < 2:
        union = get_union_bbox([getattr(b, "bbox", []) for b in cluster])
        return [union] if union else []

    anchors = sorted(anchors, key=lambda b: normalize_bbox(b.bbox)[1])
    groups = [[] for _ in anchors]
    anchor_centers = [
        (normalize_bbox(a.bbox)[1] + normalize_bbox(a.bbox)[3]) / 2.0
        for a in anchors
    ]
    for block in cluster:
        box = normalize_bbox(getattr(block, "bbox", []))
        if not box:
            continue
        cy = (box[1] + box[3]) / 2.0
        idx = min(range(len(anchor_centers)), key=lambda i: abs(cy - anchor_centers[i]))
        groups[idx].append(box)

    segments = []
    for boxes in groups:
        union = get_union_bbox(boxes)
        if union:
            segments.append([float(v) for v in union])
    return segments


def _same_formula_group(a, b) -> bool:
    ab = normalize_bbox(a)
    bb = normalize_bbox(b)
    if not ab or not bb:
        return False

    gap_x, gap_y, overlap_x, overlap_y = get_line_gap(ab, bb)
    ah, bh = max(1.0, ab[3] - ab[1]), max(1.0, bb[3] - bb[1])
    aw, bw = max(1.0, ab[2] - ab[0]), max(1.0, bb[2] - bb[0])

    if overlap_y / min(ah, bh) >= OCR_FORMULA_SAME_LINE_OVERLAP_Y_RATIO and gap_x <= OCR_FORMULA_MERGE_X:
        return True

    if overlap_x / min(aw, bw) >= OCR_FORMULA_STACKED_OVERLAP_X_RATIO and gap_y <= OCR_FORMULA_MERGE_Y:
        return True

    # ---------- 👇 新增：二维邻近兜底规则 👇 ----------
    # 只要两个框在 X 和 Y 方向的绝对间距都小于一个较小的值（比如 60px），
    # 即使没有投影重叠，也认为它们是同一个大型 2D 公式被切碎的产物。
    # if gap_x <= 60.0 and gap_y <= 60.0:
    #     return True
    # ------------------------------------------------

    return False
