"""CandidateBuilder behavior split by responsibility."""
from __future__ import annotations
import re
from typing import List, Tuple
from common.schemas import Block
from common.geometry_utils import normalize_bbox, box_area, get_iou, get_ioa, get_overlap_metrics
from ocr.paddleEnter import evaluate_formula_score, looks_like_text
from .config import *
from .types import Candidate

class GlobalFallbackMixin:
    @classmethod
    def _global_fallback_is_formula_dominant(cls, ocr_all_blocks) -> bool:
        """
        全局兜底只处理“整张图基本就是公式”的场景。

        旧逻辑只要页面中出现 ×、/、= 等任一数学符号，就可能把整张中文说明图
        送入公式模型。公式模型随后会把正文强行转成超长 LaTeX，造成空白渲染，
        并在 merge 阶段覆盖正常 OCR 文本。
        """
        texts = [
            str(getattr(b, "content", "") or "").strip()
            for b in (ocr_all_blocks or [])
        ]
        texts = [t for t in texts if t]
        if not texts:
            return False

        hard_prose_count = 0
        math_block_count = 0
        strong_math_count = 0
        chinese_chars = 0
        visible_chars = 0

        strong_math_re = re.compile(
            r"[=≈≤≥∑∫√∞∂^_]|\\[A-Za-z]+|[α-ωΑ-Ω]"
        )

        for text in texts:
            compact = re.sub(r"\s+", "", text)
            visible_chars += len(compact)
            chinese_chars += len(re.findall(r"[\u4e00-\u9fff]", text))

            hard_prose = cls._is_hard_rescue_text(text)
            if hard_prose:
                hard_prose_count += 1

            formula_score = evaluate_formula_score(text)
            has_strong_math = bool(strong_math_re.search(text))
            if has_strong_math:
                strong_math_count += 1

            # 只有非正文块才计入数学块。单纯括号、冒号、单位斜杠不足以触发。
            if not hard_prose and (has_strong_math or formula_score >= 25):
                math_block_count += 1

        block_count = len(texts)
        prose_ratio = hard_prose_count / max(block_count, 1)
        math_ratio = math_block_count / max(block_count, 1)
        chinese_ratio = chinese_chars / max(visible_chars, 1)

        if prose_ratio > FORMULA_REC_GLOBAL_MAX_PROSE_BLOCK_RATIO:
            return False
        if chinese_ratio > FORMULA_REC_GLOBAL_MAX_CHINESE_CHAR_RATIO:
            return False
        if math_ratio < FORMULA_REC_GLOBAL_MIN_MATH_BLOCK_RATIO:
            return False
        if strong_math_count < 1:
            return False

        return True

    def _generate_global_fallback(self, ocr_all_blocks, image_shape) -> Candidate:
        """
        针对紧凑纯公式截图的终极兜底。

        必须先通过“公式占主导”检查；混合中文说明、参数列表、标题页不允许
        生成覆盖整图的 global_fallback 候选。
        """
        if not self._global_fallback_is_formula_dominant(ocr_all_blocks):
            return None

        valid_bboxes = [
            normalize_bbox(getattr(b, "bbox", []))
            for b in ocr_all_blocks
            if getattr(b, "bbox", [])
        ]
        valid_bboxes = [b for b in valid_bboxes if b]
        if not valid_bboxes:
            return None

        from common.geometry_utils import get_union_bbox
        mbr = get_union_bbox(valid_bboxes)
        if not mbr:
            return None

        h = mbr[3] - mbr[1]
        mbr[0] = max(0.0, mbr[0] - h * 0.1)
        mbr[1] = max(0.0, mbr[1] - h * 0.1)
        mbr[2] = min(float(image_shape[1]), mbr[2] + h * 0.1)
        mbr[3] = min(float(image_shape[0]), mbr[3] + h * 0.1)

        if not self._valid_bbox(mbr, image_shape):
            return None

        return Candidate(
            bbox=mbr,
            source="global_fallback",
            score=1.0,
            area=box_area(mbr),
            priority=1.0,
        )
