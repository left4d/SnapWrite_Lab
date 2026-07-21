"""Collision/NMS stage assembled from focused mixins."""
from __future__ import annotations
from typing import List

from common.schemas import Block
from .context import BaseStage, DocumentContext
from .evidence import CollisionEvidenceMixin
from .quality import CollisionQualityMixin
from .competition import FormulaCompetitionMixin

class CollisionNmsStage(CollisionEvidenceMixin, CollisionQualityMixin, FormulaCompetitionMixin, BaseStage):
    SAME_TYPE_IOU_DUP = 0.86
    SAME_TYPE_IOA_DUP = 0.90
    CROSS_TYPE_IOU_DUP = 0.42
    CROSS_TYPE_IOA_DUP = 0.92
    INLINE_AREA_RATIO_MAX = 0.35
    LAYOUT_MATH_CHILD_IO_MIN = 0.22
    LAYOUT_MATH_CHILD_CENTER_MARGIN = 4.0
    LAYOUT_MATH_CHINESE_RATIO_MAX = 0.38

    def process(self, context: DocumentContext) -> DocumentContext:
        # merge 阶段只做融合/去重，不再把 layout text 伪转换为 formula。
        # layout text 是否是公式，应在 FormulaRec 阶段作为候选送入公式识别模型。

        # 只预清理空 OCR 公式碎片；其余交给统一竞争，避免预过滤误伤正文/行内公式。
        filtered_ocr_blocks = [
            b for b in context.ocr_blocks
            if not (b.is_formula and self._is_empty(b))
        ]

        # 过滤 FormulaRec 的循环输出和旧版 global_fallback 整页误识别。
        safe_layout_blocks = [
            b for b in context.layout_blocks
            if not self._is_pathological_formula(b)
        ]

        all_blocks = safe_layout_blocks + filtered_ocr_blocks

        # 高质量块先进入候选池；但后续仍允许 current 替换 kept，保证逻辑完备。
        all_blocks.sort(key=self._quality_score, reverse=True)

        final_blocks: List[Block] = []
        for current in all_blocks:
            suppress_current = False
            remove_indices = []

            for idx, kept in enumerate(final_blocks):
                decision = self._compete(current, kept)
                if decision == "suppress_current":
                    suppress_current = True
                    break
                if decision == "replace_kept":
                    remove_indices.append(idx)

            if suppress_current:
                continue

            for idx in reversed(remove_indices):
                final_blocks.pop(idx)
            final_blocks.append(current)

        context.merged_blocks = final_blocks
        return context
