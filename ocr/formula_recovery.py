"""Recovery of fragmented or weak formula candidates from OCR blocks."""
from __future__ import annotations
import re
from typing import List
from common.schemas import Block, Provenance
from common.geometry_utils import normalize_bbox, get_ioa, get_union_bbox, get_line_gap
from .ocr_config import *
from . import ocr_config as cfg
from .ocr_signals import (
    _text,
    _words,
    evaluate_formula_score,
    is_suspected_formula,
    is_formula_related,
    looks_like_code,
    looks_like_text,
)
from .mixed_formula import _build_formula_segments, _same_formula_group_blocks
from .block_utils import sort_blocks_by_geometry

def _new_formula_block(cluster: List[Block], bbox: List[float]) -> Block:
    scores = []
    texts = []
    for b in cluster:
        try:
            scores.append(float(getattr(b, "score", 1.0)))
        except Exception:
            pass
        content = _text(getattr(b, "content", ""))
        if content:
            texts.append(content)
    avg_score = sum(scores) / len(scores) if scores else 1.0
    formula_score = max((evaluate_formula_score(t) for t in texts), default=0)
    segments = _build_formula_segments(cluster)

    return Block(
        content_type="formula",
        layout_type="inline_formula",
        score=avg_score,
        bbox=[float(v) for v in bbox],
        content="",
        provenance=Provenance(detector="ocr_recovered", recognizer="ocr", modifiers=["fast_formula_recovered"]),
        metadata={
            "cls_id": 3,
            "formula_score": formula_score,
            "ocr_text": " ".join(texts)[:180],
            "cluster_size": len(cluster),
            "formula_segments": segments,
            "formula_segmented_crop": len(segments) > 1,
            "formula_stitch_mode": "horizontal",
        },
    )



def _is_weak_formula_atom(block: Block) -> bool:
    """
    弱公式碎片：不能单独生成公式候选，但可以被强公式 seed 吸附。

    典型场景：
    - 分式中的单独数字：1、2、3；
    - 短变量：x、v、Pv、rho、c3；
    - OCR 没识别出内容但有框的分式线/根号/局部墨迹；
    - 含少量希腊字母、上下标、运算符的短碎片。

    误伤控制：中文、长自然语言、代码块都不作为弱公式碎片。
    """
    if getattr(block, "is_code", False):
        return False

    t = _text(getattr(block, "content", ""))
    try:
        rec_score = float(getattr(block, "score", 1.0) or 0.0)
    except Exception:
        rec_score = 1.0

    # 空内容框只作为吸附碎片，常见于分式横线、根号线或 OCR 漏识别区域。
    if not t:
        return rec_score <= 0.08

    # 有中文基本按正文处理，避免吞掉标题/段落。
    if re.search(r"[\u4e00-\u9fff]", t):
        return False

    if looks_like_code(t):
        return False

    # 普通长英文词不要当公式碎片。
    words = _words(t)
    long_words = [w for w in words if len(w) >= 5 and w.lower() not in MATH_FUNCS]
    if long_words and evaluate_formula_score(t) < OCR_FORMULA_THRESHOLD:
        return False

    if evaluate_formula_score(t) >= 8:
        return True

    # 去除空格后匹配短变量/数字，避免漏掉 "dA dt" 这类公式碎片。
    t_clean = t.replace(" ", "")
    if re.fullmatch(r"\d+|[A-Za-z]{1,4}\d*|[A-Za-z]{1,4}", t_clean):
        return True

    return False


def _near_formula_group(
        group_box: List[float],
        atom_box: List[float],
        group_text: str,
        atom_text: str
) -> bool:
    """判断弱碎片是否应该吸附到当前公式组。"""
    gb = normalize_bbox(group_box)
    ab = normalize_bbox(atom_box)
    if not gb or not ab:
        return False

    gap_x, gap_y, overlap_x, overlap_y = get_line_gap(gb, ab)
    gh, ah = max(1.0, gb[3] - gb[1]), max(1.0, ab[3] - ab[1])
    gw, aw = max(1.0, gb[2] - gb[0]), max(1.0, ab[2] - ab[0])
    h_ref = max(gh, ah)

    # 🌟 找回丢失的逻辑：检查合并体或当前碎片中是否包含等号/不等号
    has_eq = bool(re.search(r'[=≈≤≥<>]', group_text + atom_text))

    # 如果有等号，横向引力暴增到 3 倍字符高度（跨越巨大排版留白）；否则保持 1.1 倍
    limit_x = max(250.0, 3.0 * h_ref) if has_eq else max(120.0, 1.1 * h_ref)

    # 同一行左右相邻
    if overlap_y / min(gh, ah) >= 0.25 and gap_x <= limit_x:
        return True

    # 上下堆叠：分子、分母、指数、上下标。
    if overlap_x / min(gw, aw) >= 0.12 and gap_y <= max(85.0, 0.85 * h_ref):
        return True

    # 二维邻近兜底：适合大型二维公式被切成多个孤立小块。
    if gap_x <= 95.0 and gap_y <= 75.0:
        return True

    return False


def _has_hard_text_collision(candidate_box: List[float], blocks: List[Block], group_indices: set) -> bool:
    """
    只把真正正文视为碰撞。
    短变量、数字、空框、数学碎片不应阻止公式 MBR 合并。
    """
    cbox = normalize_bbox(candidate_box)
    if not cbox:
        return True

    for i, b in enumerate(blocks):
        if i in group_indices:
            continue
        if getattr(b, "is_formula", False) or getattr(b, "is_formula_recovered", False):
            continue

        bbox = normalize_bbox(getattr(b, "bbox", []))
        if not bbox:
            continue
        if get_ioa(cbox, bbox) < OCR_FORMULA_COLLISION_IOA:
            continue

        t = _text(getattr(b, "content", ""))
        if not t:
            # 空框如果不是弱公式碎片，就不作为硬碰撞。
            continue

        # 其它数学相关碎片允许被同一公式候选覆盖。
        if is_formula_related(b) or _is_weak_formula_atom(b):
            continue

        if re.search(r"[\u4e00-\u9fff]", t):
            return True

        if looks_like_text(t, len(t)) and evaluate_formula_score(t) < OCR_FORMULA_THRESHOLD:
            return True

    return False



def _atom_is_embedded_in_hard_text(atom_index: int, blocks: List[Block], group_indices: set) -> bool:
    """弱原子若位于中文/自然语言大框内部，不允许跨正文吸附到公式。"""
    atom = blocks[atom_index]
    abox = normalize_bbox(getattr(atom, "bbox", []))
    if not abox:
        return True
    atom_area = max(1.0, (abox[2] - abox[0]) * (abox[3] - abox[1]))
    for i, other in enumerate(blocks):
        if i == atom_index or i in group_indices:
            continue
        if not getattr(other, "is_text", False) or getattr(other, "is_code", False):
            continue
        text = _text(getattr(other, "content", ""))
        if not text:
            continue
        hard_text = bool(re.search(r"[\u4e00-\u9fff]", text)) or (
            looks_like_text(text, len(text)) and evaluate_formula_score(text) < OCR_FORMULA_THRESHOLD
        )
        if not hard_text:
            continue
        obox = normalize_bbox(getattr(other, "bbox", []))
        if not obox:
            continue
        inter_x = max(0.0, min(abox[2], obox[2]) - max(abox[0], obox[0]))
        inter_y = max(0.0, min(abox[3], obox[3]) - max(abox[1], obox[1]))
        if inter_x * inter_y / atom_area >= 0.35:
            return True
    return False


def _expand_formula_group_with_atoms(group_indices: set, blocks: List[Block]) -> List[int]:
    """以强公式 seed 为中心，迭代吸附弱公式碎片。"""
    changed = True
    while changed:
        changed = False
        # 1. 计算当前的物理引力场 (合并包围盒)
        mbr = get_union_bbox([getattr(blocks[i], "bbox", []) for i in group_indices])
        if not mbr:
            break

        # 2. 动态拼接当前组内所有碎片的文本，用于判断是否吸附到了“等号”等特权符号
        current_group_text = "".join([_text(getattr(blocks[i], "content", "")) for i in group_indices])

        for j, b in enumerate(blocks):
            if j in group_indices:
                continue
            if not getattr(b, "is_text", False):
                continue
            if not _is_weak_formula_atom(b):
                continue
            if _atom_is_embedded_in_hard_text(j, blocks, group_indices):
                continue

            # 提取游离碎片的文本
            atom_text = _text(getattr(b, "content", ""))

            # 🌟 修复：传入四个参数
            if _near_formula_group(mbr, getattr(b, "bbox", []), current_group_text, atom_text):
                group_indices.add(j)
                changed = True
                # 一旦吸附成功，引力场(mbr)和特权状态(group_text)都会改变
                # 直接 break 掉 for 循环，通过 while 重新计算新的大引力场进行下一轮吸附
                break

    return sorted(group_indices)

def recover_suspected_formulas(blocks: List[Block]) -> List[Block]:
    """
    轻量公式回收 2.0：强公式 seed + 弱碎片扩张。

    相比旧版：
    1. 不再要求每个碎片都能单独通过公式判断；
    2. 先用强数学信号建立 seed，再吸附数字、短变量、空框等弱碎片；
    3. collision 只拦截真正正文，不拦截公式内部碎片。
    """
    if not blocks or not cfg.OCR_RECOVER_FORMULAS:
        return blocks

    blocks = sort_blocks_by_geometry(blocks)
    suspect_indices: List[int] = []
    strong_suspect_indices = set()

    for i, b in enumerate(blocks):
        if getattr(b, "is_code", False) or not getattr(b, "is_text", False):
            continue
        content = _text(getattr(b, "content", ""))
        metadata = dict(getattr(b, "metadata", {}) or {})

        # 中文说明句中即使含 q=0、x=1，也不能把整句当作公式 seed。
        # 只有 split_mixed_formula_text_blocks 明确切出的数学片段才允许参与公式聚类。
        if re.search(r"[\u4e00-\u9fff]", content) and not metadata.get("mixed_formula_fragment"):
            continue

        score = evaluate_formula_score(content)

        if is_suspected_formula(content, getattr(b, "score", 1.0)):
            suspect_indices.append(i)
            if score >= OCR_FORMULA_STRONG_THRESHOLD:
                strong_suspect_indices.add(i)

    if not suspect_indices:
        return blocks

    parent: Dict[int, int] = {i: i for i in suspect_indices}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # 先把强/弱疑似公式碎片按几何关系合并。
    for pos, i in enumerate(suspect_indices):
        for j in suspect_indices[pos + 1:]:
            if _same_formula_group_blocks(blocks[i], blocks[j]):
                union(i, j)

    groups: Dict[int, List[int]] = {}
    for idx in suspect_indices:
        groups.setdefault(find(idx), []).append(idx)

    remove_indices = set()
    new_formula_blocks: List[Block] = []

    for raw_group_indices in groups.values():
        raw_group_set = set(raw_group_indices)

        # 必须至少含一个强 seed，避免纯数字/短变量误合并成公式。
        if not (raw_group_set & strong_suspect_indices):
            continue

        # 关键改动：吸附弱公式碎片，如 1、Pv、空框、c3 等。
        group_indices = _expand_formula_group_with_atoms(raw_group_set, blocks)
        group_set = set(group_indices)

        group_blocks = [blocks[i] for i in group_indices]
        mbr = get_union_bbox([getattr(b, "bbox", []) for b in group_blocks])
        if not mbr:
            continue

        formula_segments = _build_formula_segments(group_blocks)
        collision_boxes = formula_segments if len(formula_segments) >= 2 else [mbr]
        if any(_has_hard_text_collision(box, blocks, group_set) for box in collision_boxes):
            continue

        new_formula_blocks.append(_new_formula_block(group_blocks, mbr))
        remove_indices.update(group_indices)

    if not new_formula_blocks:
        return blocks

    out = [b for i, b in enumerate(blocks) if i not in remove_indices]
    out.extend(new_formula_blocks)
    return sort_blocks_by_geometry(out)
