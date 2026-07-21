"""CandidateBuilder behavior split by responsibility."""
from __future__ import annotations
import re
from typing import List, Tuple
from common.schemas import Block
from common.geometry_utils import normalize_bbox, box_area, get_iou, get_ioa, get_overlap_metrics
from ocr.paddleEnter import evaluate_formula_score, looks_like_text
from .config import *
from .types import Candidate

class CandidateBaseMixin:
    def _valid_bbox(self, bbox, image_shape) -> bool:
        if not bbox:
            return False

        x1, y1, x2, y2 = bbox
        w = x2 - x1
        h = y2 - y1
        area = w * h
        img_h, img_w = image_shape[:2]
        page_area = max(float(img_w * img_h), 1.0)

        if w < FORMULA_REC_MIN_W or h < FORMULA_REC_MIN_H or area < FORMULA_REC_MIN_AREA:
            return False

        # 【核心修复】：解除对“纯公式截图”的封杀！
        # 如果高度超过 1200px (说明是一整页文档)，才严格限制公式面积不得超过 50%。
        # 对于普通截图/小图，允许公式面积占比达到 98%！
        if img_h > 1200 and area / page_area > 0.50:
            return False
        if area / page_area > 0.98:
            return False

        if h > 0 and w / h > FORMULA_REC_MAX_ASPECT:
            return False
        return True

    def _from_layout(self, blocks, image_shape) -> List[Candidate]:
        candidates = []
        for block in blocks:
            bbox = normalize_bbox(block.bbox)
            if not bbox or not self._valid_bbox(bbox, image_shape):
                continue
            w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
            candidates.append(Candidate(
                bbox=bbox, source="layout",
                score=float(block.score) if hasattr(block, 'score') else 1.0,
                area=w * h, priority=4
            ))
        return candidates

    def _ocr_blocks_inside(self, layout_bbox, ocr_blocks) -> List[Block]:
        inside = []
        for ob in ocr_blocks:
            obox = normalize_bbox(getattr(ob, "bbox", []))
            if not obox:
                continue
            try:
                metrics = get_overlap_metrics(layout_bbox, obox)
                if metrics.get("inter", 0.0) > 0 and metrics.get("io_min", 0.0) >= 0.25:
                    inside.append(ob)
                    continue
            except Exception:
                pass
            cx, cy = (obox[0] + obox[2]) / 2.0, (obox[1] + obox[3]) / 2.0
            if layout_bbox[0] <= cx <= layout_bbox[2] and layout_bbox[1] <= cy <= layout_bbox[3]:
                inside.append(ob)
        return inside

    def _overlaps_text_too_much(self, bbox, text_boxes) -> bool:
        if not text_boxes: return False
        b_area = box_area(bbox)
        if b_area <= 0: return True
        for tb in text_boxes:
            metrics = get_overlap_metrics(bbox, tb)
            if metrics["inter"] <= 0: continue
            if metrics["io_min"] >= self.ocr_text_ioa_reject and metrics["area_ratio"] >= 0.55:
                return True
        return False
