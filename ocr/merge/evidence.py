"""Collision/NMS behavior split by responsibility."""
from __future__ import annotations
from typing import List

from common.schemas import Block
import re
from common.text_classifier import has_natural_language, is_math_heavy, norm_text, text_similarity
from common.geometry_utils import box_area, get_overlap_metrics
from .context import BaseStage, DocumentContext

class CollisionEvidenceMixin:
    @staticmethod
    def _norm_text(text: str) -> str:
        return norm_text(text)

    @classmethod
    def _text_similarity(cls, a: str, b: str) -> float:
        return text_similarity(a, b)

    @staticmethod
    def _is_math_heavy(text: str) -> bool:
        """评估文本内容是否含有明显数学特征。"""
        return is_math_heavy(text)

    @staticmethod
    def _has_natural_language(text: str) -> bool:
        """判断是否像正文，而不是纯公式/碎片。中英文均尽量兼容。"""
        return has_natural_language(text)

    @staticmethod
    def _is_empty(block: Block) -> bool:
        return not str(block.content or "").strip()

    @staticmethod
    def _metadata(block: Block) -> dict:
        try:
            if block.metadata is None:
                block.metadata = {}
            return block.metadata
        except Exception:
            return {}

    @classmethod
    def _is_layout_math_shell(cls, block: Block) -> bool:
        """NMS 前由 layout text block 挽救出的整块公式框。"""
        meta = cls._metadata(block)
        return bool(meta.get("layout_text_math_rescued") or meta.get("layout_math_shell"))

    @staticmethod
    def _append_modifier(block: Block, modifier: str) -> None:
        try:
            modifiers = getattr(block.provenance, "modifiers", None)
            if modifiers is None:
                block.provenance.modifiers = []
                modifiers = block.provenance.modifiers
            if modifier not in modifiers:
                modifiers.append(modifier)
        except Exception:
            pass

    @staticmethod
    def _center_inside(inner_bbox, outer_bbox, margin: float = 0.0) -> bool:
        if not inner_bbox or not outer_bbox:
            return False
        cx = (inner_bbox[0] + inner_bbox[2]) / 2.0
        cy = (inner_bbox[1] + inner_bbox[3]) / 2.0
        return (
            outer_bbox[0] - margin <= cx <= outer_bbox[2] + margin
            and outer_bbox[1] - margin <= cy <= outer_bbox[3] + margin
        )

    @classmethod
    def _math_token_score(cls, text: str) -> float:
        """对子 OCR 碎片做轻量数学证据评分，避免只靠 is_math_heavy。"""
        t = str(text or "").strip()
        if not t:
            return 0.25  # 空框可作为分式线/漏识别区域的弱证据

        score = 0.0
        if cls._is_math_heavy(t):
            score += 2.0
        if re.search(r"[=≈≤≥<>+\-*/^_∑∫√∞πΠαβγδεθλμρσΩΔ∂]", t):
            score += 1.2
        if re.fullmatch(r"[A-Za-z]{1,4}\d*|\d+|[A-Za-z]{0,3}[α-ωΑ-Ωδεπβθλμρσ]+\d*", t):
            score += 0.9
        if re.search(r"\\(?:frac|sqrt|sum|int|left|right|over|cdot)\b", t):
            score += 2.2

        # 明显自然语言不作为强数学证据，但允许它作为公式附注被 shell 吸收。
        if cls._has_natural_language(t) and not re.search(r"[=≈≤≥<>+\-*/^_∑∫√∞πΠαβγδεθλμρσΩΔ∂]", t):
            score -= 1.0
        return max(0.0, score)

    @classmethod
    def _ocr_children_in_layout(cls, layout_block: Block, ocr_blocks: List[Block]) -> List[Block]:
        """找出落在 layout text 框内部的 OCR 子块。"""
        bbox = getattr(layout_block, "bbox", None)
        if not bbox:
            return []
        children: List[Block] = []
        for ob in ocr_blocks:
            obox = getattr(ob, "bbox", None)
            if not obox:
                continue
            try:
                m = get_overlap_metrics(bbox, obox)
                if m["inter"] > 0 and m["io_min"] >= cls.LAYOUT_MATH_CHILD_IO_MIN:
                    children.append(ob)
                    continue
            except Exception:
                pass
            if cls._center_inside(obox, bbox, cls.LAYOUT_MATH_CHILD_CENTER_MARGIN):
                children.append(ob)
        return children

    @classmethod
    def _layout_text_has_formula_evidence(cls, layout_block: Block, children: List[Block]) -> bool:
        """
        判断 layout text block 是否其实是整块公式。

        触发条件依赖“内部 OCR 数学碎片 + 二维结构”，而不是 layout 自己的空 content。
        这样可以挽救 dε/dt 这种被 layout 标成 paragraph 的公式框，同时避免正文段落误转公式。
        """
        if not children or len(children) < 2:
            return False

        texts = [str(getattr(b, "content", "") or "").strip() for b in children]
        non_empty = [t for t in texts if t]
        if not non_empty:
            return False

        joined = " ".join(non_empty)
        total_len = max(1, len(joined))
        chinese_count = len(re.findall(r"[\u4e00-\u9fff]", joined))
        if chinese_count / total_len > cls.LAYOUT_MATH_CHINESE_RATIO_MAX:
            return False

        scores = [cls._math_token_score(t) for t in texts]
        strong_math = sum(1 for v in scores if v >= 1.2)
        weak_math = sum(1 for v in scores if v >= 0.6)
        math_ratio = weak_math / max(len(texts), 1)
        has_operator = bool(re.search(r"[=≈≤≥<>+\-*/^_∑∫√∞πΠαβγδεθλμρσΩΔ∂]", joined))

        ys = []
        xs = []
        for b in children:
            box = getattr(b, "bbox", None)
            if box:
                xs.append((box[0] + box[2]) / 2.0)
                ys.append((box[1] + box[3]) / 2.0)
        vertical_span = (max(ys) - min(ys)) if len(ys) >= 2 else 0.0
        layout_h = max(1.0, float(layout_block.bbox[3] - layout_block.bbox[1]))
        has_vertical_structure = vertical_span >= 0.20 * layout_h

        # 分式特征：至少两个数学碎片 x 中心接近且 y 上下分层。
        math_children = [b for b, v in zip(children, scores) if v >= 0.6]
        fraction_like = False
        for i, a in enumerate(math_children):
            ab = getattr(a, "bbox", None)
            if not ab:
                continue
            acx, acy = (ab[0] + ab[2]) / 2.0, (ab[1] + ab[3]) / 2.0
            for b in math_children[i + 1:]:
                bb = getattr(b, "bbox", None)
                if not bb:
                    continue
                bcx, bcy = (bb[0] + bb[2]) / 2.0, (bb[1] + bb[3]) / 2.0
                if abs(acx - bcx) <= max(70.0, 0.08 * (layout_block.bbox[2] - layout_block.bbox[0])) and abs(acy - bcy) >= 0.16 * layout_h:
                    fraction_like = True
                    break
            if fraction_like:
                break

        return bool(
            strong_math >= 2
            or (strong_math >= 1 and weak_math >= 2 and has_vertical_structure)
            or (fraction_like and weak_math >= 2)
            or (has_operator and math_ratio >= 0.45 and has_vertical_structure)
        )

    @classmethod
    def _build_layout_formula_content(cls, children: List[Block]) -> str:
        """用 OCR 子块构造一个可追溯的近似文本；真正 LaTeX 仍应由公式识别阶段产生。"""
        items = []
        for b in children:
            text = str(getattr(b, "content", "") or "").strip()
            if not text:
                continue
            box = getattr(b, "bbox", None) or [0, 0, 0, 0]
            items.append((box[1], box[0], box, text))
        if not items:
            return ""

        # 尝试识别一个简单纵向分式：上方数学 token / 下方数学 token。
        math_items = [it for it in items if cls._math_token_score(it[3]) >= 0.6 and not cls._has_natural_language(it[3])]
        fraction_pair = None
        best = None
        for i, a in enumerate(math_items):
            ay, ax, abox, atext = a
            acx, acy = (abox[0] + abox[2]) / 2.0, (abox[1] + abox[3]) / 2.0
            for b in math_items[i + 1:]:
                by, bx, bbox, btext = b
                bcx, bcy = (bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0
                dy = abs(acy - bcy)
                dx = abs(acx - bcx)
                if dy <= 25 or dx > 90:
                    continue
                candidate = (dx, -dy, a, b)
                if best is None or candidate < best:
                    best = candidate
        if best:
            _, _, a, b = best
            top, bottom = (a, b) if a[0] <= b[0] else (b, a)
            fraction_pair = (top, bottom)

        if fraction_pair:
            top, bottom = fraction_pair
            frac_text = f"{top[3]}/{bottom[3]}"
            used = {id(top), id(bottom)}
            rest = [it for it in sorted(items, key=lambda x: (x[0], x[1])) if id(it) not in used]
            return " ".join([frac_text] + [it[3] for it in rest]).strip()

        return " ".join(it[3] for it in sorted(items, key=lambda x: (x[0], x[1]))).strip()

    @classmethod
    def _rescue_layout_text_formulas(cls, layout_blocks: List[Block], ocr_blocks: List[Block]) -> List[Block]:
        """在 CollisionNmsStage 之前，把明显是公式壳的 layout text block 转成公式候选。"""
        for b in layout_blocks:
            if not getattr(b, "bbox", None):
                continue
            if getattr(b, "is_formula", False) or getattr(b, "is_code", False):
                continue
            if not (getattr(b, "content_type", "") == "text" or getattr(b, "is_text", False)):
                continue

            children = cls._ocr_children_in_layout(b, ocr_blocks)
            if not cls._layout_text_has_formula_evidence(b, children):
                continue

            meta = cls._metadata(b)
            meta["layout_text_math_rescued"] = True
            meta["layout_math_shell"] = True
            meta["rescue_stage"] = "CollisionNmsStage.pre_nms"
            meta["rescue_reason"] = "layout_text_block_contains_math_ocr_structure"
            meta["rescued_ocr_child_count"] = len(children)
            meta["rescued_ocr_text"] = " ".join(str(getattr(c, "content", "") or "").strip() for c in children if str(getattr(c, "content", "") or "").strip())[:240]

            if not str(getattr(b, "content", "") or "").strip():
                b.content = cls._build_layout_formula_content(children)
                meta["content_filled_from_ocr_children"] = bool(b.content)

            b.content_type = "formula"
            b.layout_type = "display_formula"
            try:
                b.layout_info.is_display_formula = True
            except Exception:
                pass
            cls._append_modifier(b, "layout_text_math_rescued_pre_nms")
        return layout_blocks
