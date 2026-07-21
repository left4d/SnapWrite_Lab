from __future__ import annotations
import re
from typing import List
from common.schemas import Block
from common.geometry_utils import normalize_bbox, box_area, get_overlap_metrics
from ocr.paddleEnter import evaluate_formula_score
from .config import *
from .types import Candidate

class RescueSignalMixin:
    @staticmethod
    def _is_hard_rescue_text(text: str) -> bool:
        """
        判断文本是否明显属于标题/正文，而不是公式碎片。

        纵向兜底只能处理数学碎片，不能把英文标题、术语说明等一起送进公式模型。
        """
        t = str(text or "").strip()
        if not t:
            return False

        if re.search(r"[\u4e00-\u9fff]", t):
            return True

        score = evaluate_formula_score(t)
        has_strong_math = bool(
            re.search(r"[=≈≤≥∑∫√∞∂+\-*/<>^_]|\\[A-Za-z]+|[α-ωΑ-Ω]", t)
        )
        words = re.findall(r"[A-Za-z]{4,}", t)

        # 两个以上长英文词且没有强数学符号，基本就是标题或正文。
        if len(words) >= 2 and not has_strong_math and score < 18:
            return True

        # 长英文短语即使带括号，也不能因为括号被当成数学表达式。
        alpha_count = sum(ch.isalpha() for ch in t)
        if len(t) >= 14 and alpha_count / max(len(t), 1) >= 0.65:
            if not has_strong_math and score < 18:
                return True

        return False

    @classmethod
    def _is_rescue_math_fragment(cls, text: str) -> bool:
        """筛选可进入 OCR 公式抢救流程的数学碎片。"""
        t = str(text or "").strip()
        if not t or cls._is_hard_rescue_text(t):
            return False

        score = evaluate_formula_score(t)
        if score >= 15:
            return True

        if re.search(r"[=≈≤≥∑∫√∞∂+\-*/<>^_]|\\[A-Za-z]+|[α-ωΑ-Ω]", t):
            return True

        # 允许 L、dν、L,dv、c3 等短弱碎片参与组合，但拒绝长英文词。
        compact = re.sub(r"\s+", "", t)
        if len(compact) <= 10 and re.fullmatch(
            r"[A-Za-z0-9α-ωΑ-Ω]+(?:[,.;:]?[A-Za-z0-9α-ωΑ-Ω]+){0,2}",
            compact,
        ):
            return True

        return False

    @staticmethod
    def _vertical_pair_ok(a, b) -> bool:
        """
        纵向候选必须具有真实的上下堆叠关系。

        旧逻辑只判断 gap_x<=95 且 gap_y<=75，会把宽英文标题与其右下方公式
        通过“边缘接近”误合并。这里改为投影重合或中心对齐判定。
        """
        ab = a["bbox"]
        bb = b["bbox"]

        ax1, ay1, ax2, ay2 = ab
        bx1, by1, bx2, by2 = bb
        aw, ah = max(1.0, ax2 - ax1), max(1.0, ay2 - ay1)
        bw, bh = max(1.0, bx2 - bx1), max(1.0, by2 - by1)

        overlap_x = max(0.0, min(ax2, bx2) - max(ax1, bx1))
        overlap_y = max(0.0, min(ay2, by2) - max(ay1, by1))
        gap_y = max(0.0, max(ay1, by1) - min(ay2, by2))

        x_overlap_ratio = overlap_x / max(1.0, min(aw, bw))
        y_overlap_ratio = overlap_y / max(1.0, min(ah, bh))
        acx, acy = (ax1 + ax2) / 2.0, (ay1 + ay2) / 2.0
        bcx, bcy = (bx1 + bx2) / 2.0, (by1 + by2) / 2.0
        center_dx = abs(acx - bcx)
        center_dy = abs(acy - bcy)

        # 同一行的碎片交给 1.5 横向框，不再重复生成 1.2 纵向框。
        if y_overlap_ratio >= 0.55 and center_dy <= 0.55 * max(ah, bh):
            return False

        max_gap_y = max(55.0, 0.90 * max(ah, bh))
        if gap_y > max_gap_y:
            return False

        projected_stack = x_overlap_ratio >= 0.15
        center_aligned = center_dx <= max(60.0, 0.65 * max(aw, bw))
        return bool(projected_stack or center_aligned)

    @classmethod
    def _rescue_has_hard_text_collision(cls, candidate_box, group, all_blocks) -> bool:
        """
        抢救框若覆盖未参与本组的明显正文/标题，则直接拒绝。

        这一步专门阻止大纵向框把“bolometric luminosity”等文字和公式一起裁进去。
        """
        group_block_ids = {id(f["block"]) for f in group}
        for block in all_blocks:
            if id(block) in group_block_ids:
                continue

            text = str(getattr(block, "content", "") or "").strip()
            if not text or not cls._is_hard_rescue_text(text):
                continue

            bbox = normalize_bbox(getattr(block, "bbox", []))
            if not bbox:
                continue

            metrics = get_overlap_metrics(candidate_box, bbox)
            if metrics.get("inter", 0.0) <= 0:
                continue

            text_area = max(box_area(bbox), 1.0)
            covered_text_ratio = metrics.get("inter", 0.0) / text_area
            cx = (bbox[0] + bbox[2]) / 2.0
            cy = (bbox[1] + bbox[3]) / 2.0
            center_inside = (
                candidate_box[0] <= cx <= candidate_box[2]
                and candidate_box[1] <= cy <= candidate_box[3]
            )

            if covered_text_ratio >= 0.32 or center_inside:
                return True

        return False

    @staticmethod
    def _fragment_text(block: Block) -> str:
        """
        优先使用 OCR content；若该块已被 OCR 后处理转成空公式壳，
        则回退到 metadata.ocr_text。
        """
        text = str(getattr(block, "content", "") or "").strip()
        if text:
            return text
        metadata = dict(getattr(block, "metadata", {}) or {})
        return str(metadata.get("ocr_text", "") or "").strip()

    @classmethod
    def _is_local_formula_atom(cls, block: Block) -> bool:
        """
        混合页面局部公式岛中的短数学原子。

        允许 K、κ、α、ν、ρ、0、dν、K,. 等 OCR 碎片；
        拒绝中文和长英文正文。
        """
        text = cls._fragment_text(block)
        if not text:
            return False
        if re.search(r"[\u4e00-\u9fff]", text):
            return False
        if cls._is_hard_rescue_text(text):
            return False

        compact = re.sub(r"\s+", "", text)
        if len(compact) > FORMULA_REC_LOCAL_ISLAND_MAX_FRAGMENT_LEN:
            return False

        score = evaluate_formula_score(text)
        if score >= 8:
            return True
        if re.search(
            r"[=≈≤≥∑∫√∞∂+\-*/<>^_]|\\[A-Za-z]+|[α-ωΑ-Ω]",
            text,
        ):
            return True
        if re.fullmatch(
            r"[A-Za-z0-9α-ωΑ-Ωκρν]+(?:[,.;:]?[A-Za-z0-9α-ωΑ-Ωκρν]+){0,2}",
            compact,
        ):
            return True
        return False

    def _layout_block_has_math_structure(self, layout_bbox, ocr_blocks) -> bool:
        texts = [str(getattr(b, "content", "") or "").strip() for b in ocr_blocks]
        non_empty_texts = [t for t in texts if t]
        if not non_empty_texts: return False
        joined = " ".join(non_empty_texts)
        if not joined: return False

        chinese_count = len([ch for ch in joined if "\u4e00" <= ch <= "\u9fff"])


        if chinese_count / max(len(joined), 1) > FORMULA_REC_LAYOUT_TEXT_MATH_CHINESE_RATIO_MAX:
            return False

        strong_scores = [evaluate_formula_score(t) for t in non_empty_texts]
        strong_count = sum(1 for s in strong_scores if s >= 18)
        weak_math_count = sum(1 for s in strong_scores if s >= 8)
        has_operator = any(ch in joined for ch in "=≈≤≥<>+-*/^_∑∫√∞∂πΠαβγδεζηθικλμνξοπρστυφχψωΩΔ−–—")

        ys = []
        for b in ocr_blocks:
            box = normalize_bbox(getattr(b, "bbox", []))
            if box: ys.append((box[1] + box[3]) / 2.0)
        vertical_span = (max(ys) - min(ys)) if len(ys) >= 2 else 0.0
        layout_h = max(1.0, layout_bbox[3] - layout_bbox[1])
        has_vertical_structure = vertical_span >= 0.22 * layout_h

        return (
                strong_count >= 2
                or (strong_count >= 1 and weak_math_count >= 2 and has_operator)
                or (strong_count >= 1 and has_vertical_structure and has_operator)
        )
