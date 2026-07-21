"""Composable formula candidate builder."""
from __future__ import annotations
from .config import *
from .types import Candidate
from .base import CandidateBaseMixin
from .global_fallback import GlobalFallbackMixin
from .sources import CandidateSourceMixin
from .rescue import CandidateRescueMixin
from .nms import CandidateNmsMixin

class CandidateBuilder(
    GlobalFallbackMixin,
    CandidateSourceMixin,
    CandidateRescueMixin,
    CandidateNmsMixin,
    CandidateBaseMixin,
):
    def __init__(
            self,
            use_ocr: bool = True,
            max_candidates: int = 250,
            dedup_iou: float = 0.5,
            ocr_min_formula_score: float = FORMULA_REC_OCR_MIN_FORMULA_SCORE,
            ocr_text_ioa_reject: float = FORMULA_REC_OCR_TEXT_IOA_REJECT,
    ):
        self.use_ocr = use_ocr
        self.max_candidates = max_candidates
        self.dedup_iou = dedup_iou
        self.ocr_min_formula_score = ocr_min_formula_score
        self.ocr_text_ioa_reject = ocr_text_ioa_reject

        # 引入抢救逻辑的专属去重参数
        self.rescue_dedup_iou = FORMULA_REC_RESCUE_DEDUP_IOU
        self.rescue_dedup_ioa = FORMULA_REC_RESCUE_DEDUP_IOA

    def build(
            self,
            layout_formula_blocks: List[Block],
            ocr_formula_blocks: List[Block],
            text_boxes: List[List[float]],
            image_shape: Tuple[int, int, int],
            layout_text_blocks: List[Block] = None,
            ocr_all_blocks: List[Block] = None,
    ) -> List[Candidate]:
        candidates = []

        # 1. 从 layout 提取候选
        candidates.extend(self._from_layout(layout_formula_blocks, image_shape))

        # 2. 从 OCR 提取候选（带文字避让）
        if self.use_ocr:
            candidates.extend(self._from_ocr(ocr_formula_blocks, text_boxes, image_shape))

            # 3. layout 把公式误判成 text paragraph 时，基于其内部 OCR 数学碎片做二次重判
            candidates.extend(self._from_layout_text_math(
                layout_text_blocks or [],
                ocr_all_blocks or [],
                image_shape,
            ))

            # 4. 混合正文页面中的局部公式岛。
            # 例如中文段落下方的 κν=αν/ρ，OCR 可能只识别出 K、α，
            # 但漏掉等号、分式线和 ρ。
            candidates.extend(self._from_local_formula_islands(
                ocr_all_blocks or [],
                image_shape,
            ))

            # 5. 针对稀疏 PPT/截图的 OCR 纯数学碎片抢救。
            candidates.extend(self._from_ocr_math_rescue(
                ocr_all_blocks or [],
                image_shape,
                text_boxes
            ))

        # =======================================================
        # 新增第 5 步：针对“整张图就是公式”的终极全局兜底
        # =======================================================
        if not candidates and ocr_all_blocks:
            global_cand = self._generate_global_fallback(ocr_all_blocks, image_shape)
            if global_cand:
                candidates.append(global_cand)

        # 4/5. NMS 去重
        candidates = self._nms(candidates)

        # 5/6. 按优先级、置信度、面积降序排列
        candidates.sort(key=lambda c: (c.priority, c.score, c.area), reverse=True)

        return candidates[:self.max_candidates]

__all__ = ["Candidate", "CandidateBuilder"]
