from __future__ import annotations
import re
from typing import List
from common.schemas import Block
from common.geometry_utils import normalize_bbox, box_area, get_overlap_metrics
from ocr.paddleEnter import evaluate_formula_score
from .config import *
from .types import Candidate

class OcrMathRescueMixin:
    def _from_ocr_math_rescue(self, ocr_all_blocks, image_shape, text_boxes) -> List[Candidate]:
        candidates = []
        if not ocr_all_blocks:
            return candidates

        math_fragments = []
        for b in ocr_all_blocks:
            text = str(getattr(b, "content", "") or "").strip()
            if not self._is_rescue_math_fragment(text):
                continue

            bbox = normalize_bbox(getattr(b, "bbox", []))
            if not bbox:
                continue

            math_fragments.append({
                "block": b,
                "bbox": bbox,
                "text": text,
                "score": float(getattr(b, "score", 1.0) or 1.0),
                "used": False,
            })

        math_fragments.sort(key=lambda x: (x["bbox"][0], x["bbox"][1]))
        all_rescued_groups = []

        # 第一波：同行横向组合，优先级 1.5。
        for frag in math_fragments:
            frag["used"] = False

        for frag in math_fragments:
            if frag["used"]:
                continue

            current_group = [frag]
            frag["used"] = True
            g_y1, g_y2 = frag["bbox"][1], frag["bbox"][3]

            for other in math_fragments:
                if other["used"]:
                    continue

                o_y1, o_y2 = other["bbox"][1], other["bbox"][3]
                o_x1, o_x2 = other["bbox"][0], other["bbox"][2]
                g_x1 = min(f["bbox"][0] for f in current_group)
                g_x2 = max(f["bbox"][2] for f in current_group)

                overlap_y = max(0.0, min(g_y2, o_y2) - max(g_y1, o_y1))
                gap_x = max(0.0, max(g_x1, o_x1) - min(g_x2, o_x2))
                h_ref = max(1.0, min(g_y2 - g_y1, o_y2 - o_y1))

                condition_horizontal = (
                    overlap_y / h_ref > 0.20
                    and gap_x < h_ref * FORMULA_REC_RESCUE_GROUP_DIST
                )
                if condition_horizontal:
                    current_group.append(other)
                    other["used"] = True
                    g_y1 = min(g_y1, o_y1)
                    g_y2 = max(g_y2, o_y2)

            all_rescued_groups.append((current_group, 1.5, "horizontal"))

        # 第二波：只处理真实上下堆叠关系，优先级 1.2。
        for frag in math_fragments:
            frag["used"] = False

        for frag in math_fragments:
            if frag["used"]:
                continue

            current_group = [frag]
            frag["used"] = True

            changed = True
            while changed:
                changed = False
                for other in math_fragments:
                    if other["used"]:
                        continue
                    if any(self._vertical_pair_ok(member, other) for member in current_group):
                        current_group.append(other)
                        other["used"] = True
                        changed = True
                        break

            # 单个碎片不生成纵向框，避免和 1.5 横向单框重复。
            if len(current_group) >= 2:
                all_rescued_groups.append((current_group, 1.2, "vertical"))

        # 统一生成与过滤。
        for group, priority, rescue_mode in all_rescued_groups:
            joined_text = "".join(f["text"] for f in group)
            compact_text = re.sub(r"\s+", "", joined_text)
            math_score = float(evaluate_formula_score(joined_text))
            has_strong_op = bool(
                re.search(r"[=≈≤≥∑∫√∞∂+\-*/<>^_]|\\[A-Za-z]+|[α-ωΑ-Ω]", joined_text)
            )
            short_atom_group = (
                len(compact_text) <= 8
                and bool(re.fullmatch(r"[A-Za-z0-9α-ωΑ-Ω,.;:]+", compact_text))
            )

            # 单个 C、m、a、1 等弱原子不能单独送公式模型，否则极易被幻觉成下划线、上划线。
            if len(group) == 1:
                explicit_operator = bool(re.search(r"[=≈≤≥∑∫√∞∂+\-*/<>^_]", joined_text))
                if not (explicit_operator and math_score >= FORMULA_REC_OCR_MIN_FORMULA_SCORE):
                    continue

            if not (has_strong_op or math_score >= 15 or short_atom_group):
                continue

            x1 = min(f["bbox"][0] for f in group)
            y1 = min(f["bbox"][1] for f in group)
            x2 = max(f["bbox"][2] for f in group)
            y2 = max(f["bbox"][3] for f in group)

            h = max(1.0, y2 - y1)
            expand_y = h * FORMULA_REC_RESCUE_EXPAND_Y
            expand_x = h * FORMULA_REC_RESCUE_EXPAND_X
            cand_bbox = [
                max(0.0, x1 - expand_x),
                max(0.0, y1 - expand_y),
                min(float(image_shape[1]), x2 + expand_x),
                min(float(image_shape[0]), y2 + expand_y),
            ]

            if not self._valid_bbox(cand_bbox, image_shape):
                continue
            if self._rescue_has_hard_text_collision(cand_bbox, group, ocr_all_blocks):
                continue
            if self._overlaps_text_too_much(cand_bbox, text_boxes):
                continue

            avg_score = sum(f["score"] for f in group) / len(group)
            candidates.append(Candidate(
                bbox=cand_bbox,
                source="ocr_math_rescue",
                score=avg_score,
                area=box_area(cand_bbox),
                priority=priority,
                rescue_mode=rescue_mode,
                fragment_count=len(group),
                math_score=math_score,
            ))

        return candidates
