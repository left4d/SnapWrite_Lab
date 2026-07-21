"""CandidateBuilder behavior split by responsibility."""
from __future__ import annotations
import re
from typing import List, Tuple
from common.schemas import Block
from common.geometry_utils import normalize_bbox, box_area, get_iou, get_ioa, get_overlap_metrics
from ocr.paddleEnter import evaluate_formula_score, looks_like_text
from .config import *
from .types import Candidate

class CandidateSourceMixin:
    def _from_ocr(self, ocr_blocks, text_boxes, image_shape) -> List[Candidate]:
        candidates = []
        img_h, img_w = image_shape[:2]

        for block in ocr_blocks:
            bbox = normalize_bbox(block.bbox)
            if not bbox:
                continue

            metadata = dict(getattr(block, "metadata", {}) or {})
            is_formula_canvas = bool(metadata.get("formula_canvas_rescued"))

            # 稀疏公式画布来自多个 OCR 碎片的并集，适度外扩以补回积分号、
            # 等号、分式线等未被 OCR 检出的墨迹。
            if is_formula_canvas:
                h = max(1.0, bbox[3] - bbox[1])
                pad_x = max(8.0, 0.08 * h)
                pad_y = max(6.0, 0.06 * h)
                bbox = [
                    max(0.0, bbox[0] - pad_x),
                    max(0.0, bbox[1] - pad_y),
                    min(float(img_w), bbox[2] + pad_x),
                    min(float(img_h), bbox[3] + pad_y),
                ]

            if not self._valid_bbox(bbox, image_shape):
                continue

            try:
                formula_score = float(metadata.get("formula_score", 0.0))
            except Exception:
                formula_score = 0.0

            if formula_score and formula_score < self.ocr_min_formula_score:
                continue

            # canvas block 已经替代了其内部文本碎片，不应再被旧 text_boxes 反向拦截。
            if not is_formula_canvas and not metadata.get("formula_segmented_crop") and self._overlaps_text_too_much(bbox, text_boxes):
                continue

            raw_segments = metadata.get("formula_segments", []) or []
            segments = []
            for seg in raw_segments:
                nseg = normalize_bbox(seg)
                if nseg and self._valid_bbox(nseg, image_shape):
                    segments.append([float(v) for v in nseg])
            is_segmented = len(segments) >= 2

            w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
            candidates.append(Candidate(
                bbox=bbox,
                source=(
                    "ocr_formula_segments" if is_segmented
                    else ("ocr_formula_canvas" if is_formula_canvas else "ocr")
                ),
                score=float(block.score) if hasattr(block, "score") else 1.0,
                area=w * h,
                priority=4.6 if is_segmented else (4.5 if is_formula_canvas else 3.0),
                rescue_mode="segments" if is_segmented else ("canvas" if is_formula_canvas else ""),
                fragment_count=int(metadata.get("cluster_size", 0) or 0),
                math_score=float(formula_score),
                segments=segments,
                stitch_mode=str(metadata.get("formula_stitch_mode", "horizontal") or "horizontal"),
            ))

        return candidates

    def _from_layout_text_math(self, layout_text_blocks, ocr_blocks, image_shape) -> List[Candidate]:
        candidates = []
        if not layout_text_blocks or not ocr_blocks:
            return candidates

        for block in layout_text_blocks:
            if getattr(block, "is_formula", False) or getattr(block, "is_code", False):
                continue
            bbox = normalize_bbox(getattr(block, "bbox", []))
            if not bbox or not self._valid_bbox(bbox, image_shape):
                continue

            inside = self._ocr_blocks_inside(bbox, ocr_blocks)
            if len(inside) < 2:
                continue
            if not self._layout_block_has_math_structure(bbox, inside):
                continue

            w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
            candidates.append(Candidate(
                bbox=bbox, source="layout_text_math",
                score=float(getattr(block, "score", 1.0) or 1.0),
                area=w * h, priority=2,
            ))
        return candidates
