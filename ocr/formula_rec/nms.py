"""CandidateBuilder behavior split by responsibility."""
from __future__ import annotations
import re
from typing import List, Tuple
from common.schemas import Block
from common.geometry_utils import normalize_bbox, box_area, get_iou, get_ioa, get_overlap_metrics
from ocr.paddleEnter import evaluate_formula_score, looks_like_text
from .config import *
from .types import Candidate

class CandidateNmsMixin:
    def _nms(self, candidates: List[Candidate]) -> List[Candidate]:
        kept = []
        candidates.sort(key=lambda c: (c.priority, c.score, c.area), reverse=True)

        for c in candidates:
            duplicate = False
            current_dedup_iou = (
                self.rescue_dedup_iou
                if c.source == "ocr_math_rescue"
                else self.dedup_iou
            )

            for k in kept:
                m = get_overlap_metrics(c.bbox, k.bbox)
                inter = float(m.get("inter", 0.0) or 0.0)
                if inter <= 0:
                    continue

                same_target = (
                    get_iou(c.bbox, k.bbox) >= current_dedup_iou
                    or (
                        m.get("io_min", 0.0) >= 0.88
                        and m.get("area_ratio", 1.0) >= 0.65
                        and m.get("center_dist_norm", 1.0) <= 0.18
                    )
                )

                if not same_target and c.source == "ocr_math_rescue":
                    # 当前小框落入已有框。
                    if inter / max(c.area, 1.0) >= self.rescue_dedup_ioa:
                        same_target = True

                # 完整公式画布或局部公式岛优先于其内部的小公式候选。
                if (
                    not same_target
                    and k.source in {
                        "ocr_formula_canvas",
                        "ocr_formula_segments",
                        "global_formula_union",
                        "ocr_local_formula_island",
                    }
                    and c.priority < k.priority
                ):
                    c_cx = (c.bbox[0] + c.bbox[2]) / 2.0
                    c_cy = (c.bbox[1] + c.bbox[3]) / 2.0
                    c_center_inside_k = (
                        k.bbox[0] <= c_cx <= k.bbox[2]
                        and k.bbox[1] <= c_cy <= k.bbox[3]
                    )
                    overlap_smaller = inter / max(min(c.area, k.area), 1.0)

                    if c_center_inside_k or overlap_smaller >= 0.45:
                        same_target = True

                if (
                    not same_target
                    and c.source == "ocr_math_rescue"
                    and k.source == "ocr_math_rescue"
                    and c.rescue_mode == "vertical"
                    and c.priority < k.priority
                ):
                    # 旧问题的核心：低优先级纵向大框完整包住高优先级横向公式，
                    # 但因为“大框自身 IOA 很低”无法被旧 NMS 删除。
                    kept_inside_current = inter / max(k.area, 1.0)
                    area_multiple = c.area / max(k.area, 1.0)
                    if (
                        kept_inside_current >= FORMULA_REC_RESCUE_CONTAINMENT_RATIO
                        and area_multiple >= FORMULA_REC_RESCUE_MAX_AREA_MULTIPLE
                    ):
                        same_target = True

                if same_target:
                    duplicate = True
                    break

            if not duplicate:
                kept.append(c)
                if len(kept) >= self.max_candidates:
                    break

        return kept
