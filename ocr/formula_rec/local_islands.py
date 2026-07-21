from __future__ import annotations
import re
from typing import List
from common.schemas import Block
from common.geometry_utils import normalize_bbox, box_area, get_overlap_metrics
from ocr.paddleEnter import evaluate_formula_score
from .config import *
from .types import Candidate

class LocalFormulaIslandMixin:
    @staticmethod
    def _local_island_pair_ok(a, b) -> bool:
        """
        判断两个短数学碎片是否属于同一局部公式。

        除了同行关系，还允许“分式桥接”：
        左侧 κν 与右上方 αν 之间可能没有投影重叠，
        但它们的边缘距离很小，且下方 ρ、等号、分式线可能完全漏检。
        """
        ab = a["bbox"]
        bb = b["bbox"]
        ax1, ay1, ax2, ay2 = ab
        bx1, by1, bx2, by2 = bb

        aw, ah = max(1.0, ax2 - ax1), max(1.0, ay2 - ay1)
        bw, bh = max(1.0, bx2 - bx1), max(1.0, by2 - by1)
        h_ref = max(ah, bh)

        overlap_x = max(0.0, min(ax2, bx2) - max(ax1, bx1))
        overlap_y = max(0.0, min(ay2, by2) - max(ay1, by1))
        gap_x = max(0.0, max(ax1, bx1) - min(ax2, bx2))
        gap_y = max(0.0, max(ay1, by1) - min(ay2, by2))

        x_overlap_ratio = overlap_x / max(1.0, min(aw, bw))
        y_overlap_ratio = overlap_y / max(1.0, min(ah, bh))

        # 同行左右组成一个表达式。
        if (
            y_overlap_ratio >= 0.15
            and gap_x <= max(FORMULA_REC_LOCAL_ISLAND_MAX_GAP_X, 2.4 * h_ref)
        ):
            return True

        # 上下堆叠：分子、分母、上下标。
        if (
            x_overlap_ratio >= 0.10
            and gap_y <= max(FORMULA_REC_LOCAL_ISLAND_MAX_GAP_Y, 0.80 * h_ref)
        ):
            return True

        # 分式桥接：两个短原子错位排列，OCR 漏掉中间等号和分式线。
        if (
            gap_x <= max(150.0, 2.15 * h_ref)
            and gap_y <= max(FORMULA_REC_LOCAL_ISLAND_MAX_GAP_Y, 0.65 * h_ref)
        ):
            return True

        return False

    def _from_local_formula_islands(
        self,
        ocr_all_blocks,
        image_shape,
    ) -> List[Candidate]:
        """
        在中文正文页面中寻找局部二维公式岛。

        与 sparse_formula_canvas 不同，本方法不会因为页面含中文而整体退出，
        只在正文之外将相邻短数学碎片组成一个局部候选框。
        """
        if not ocr_all_blocks:
            return []

        fragments = []
        for block in ocr_all_blocks:
            if not self._is_local_formula_atom(block):
                continue
            bbox = normalize_bbox(getattr(block, "bbox", []))
            if not bbox:
                continue
            text = self._fragment_text(block)
            fragments.append({
                "block": block,
                "bbox": bbox,
                "text": text,
                "score": float(getattr(block, "score", 1.0) or 1.0),
            })

        if len(fragments) < 2:
            return []

        parent = list(range(len(fragments)))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        for i in range(len(fragments)):
            for j in range(i + 1, len(fragments)):
                if self._local_island_pair_ok(fragments[i], fragments[j]):
                    union(i, j)

        groups = {}
        for i in range(len(fragments)):
            groups.setdefault(find(i), []).append(fragments[i])

        img_h, img_w = image_shape[:2]
        candidates = []

        for group in groups.values():
            if len(group) < 2:
                continue

            joined_text = " ".join(item["text"] for item in group)
            strong_signal_count = sum(
                bool(re.search(
                    r"[=≈≤≥∑∫√∞∂+\-*/<>^_]|\\[A-Za-z]+|[α-ωΑ-Ω]",
                    item["text"],
                ))
                for item in group
            )
            if strong_signal_count < 1:
                continue

            x1 = min(item["bbox"][0] for item in group)
            y1 = min(item["bbox"][1] for item in group)
            x2 = max(item["bbox"][2] for item in group)
            y2 = max(item["bbox"][3] for item in group)

            h = max(1.0, y2 - y1)
            pad_x = max(14.0, FORMULA_REC_LOCAL_ISLAND_PAD_X * h)
            pad_top = max(10.0, FORMULA_REC_LOCAL_ISLAND_PAD_TOP * h)
            pad_bottom = max(18.0, FORMULA_REC_LOCAL_ISLAND_PAD_BOTTOM * h)

            # 下方扩张更大，用于找回被 OCR 漏掉的分母 ρ。
            candidate_box = [
                max(0.0, x1 - pad_x),
                max(0.0, y1 - pad_top),
                min(float(img_w), x2 + pad_x),
                min(float(img_h), y2 + pad_bottom),
            ]

            if not self._valid_bbox(candidate_box, image_shape):
                continue
            if self._rescue_has_hard_text_collision(
                candidate_box,
                group,
                ocr_all_blocks,
            ):
                continue

            avg_score = sum(item["score"] for item in group) / len(group)
            candidates.append(Candidate(
                bbox=candidate_box,
                source="ocr_local_formula_island",
                score=avg_score,
                area=box_area(candidate_box),
                priority=FORMULA_REC_LOCAL_ISLAND_PRIORITY,
                rescue_mode="local_island",
                fragment_count=len(group),
                math_score=float(evaluate_formula_score(joined_text)),
            ))

        return candidates
