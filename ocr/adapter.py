from __future__ import annotations
from typing import List, Dict, Any, Union
from common.formula_utils import extract_formula_result
from common.schemas import Block, Provenance


class OcrAdapter:
    """Adapter for ocr.ocr() or ocr.predict() outputs."""

    @staticmethod
    def _accept_score(score: float) -> bool:
        from ocr import ocr_config

        try:
            threshold = max(0.0, min(1.0, float(ocr_config.OCR_TEXT_MIN_SCORE)))
            value = float(score)
        except Exception:
            return True
        # Some Paddle result formats omit confidence and use 0.0 as a placeholder.
        # Preserve those blocks when filtering is disabled; otherwise treat them as low confidence.
        return threshold <= 0.0 or value >= threshold

    @staticmethod
    def _convert_poly_to_xyxy(poly_box: List[Any]) -> List[float]:
        if not poly_box or len(poly_box) == 0:
            return [0.0, 0.0, 0.0, 0.0]
        try:
            x_coords = [float(p[0]) for p in poly_box]
            y_coords = [float(p[1]) for p in poly_box]
            return [min(x_coords), min(y_coords), max(x_coords), max(y_coords)]
        except Exception:
            return [0.0, 0.0, 0.0, 0.0]

    @classmethod
    def parse(cls, raw_result: Any) -> List[Block]:
        blocks = []
        if not raw_result or len(raw_result) == 0:
            return blocks

        ocr_result = raw_result[0]

        # Format 1: PP-Structure / PaddleX Style (Dictionary/Object)
        if hasattr(ocr_result, "rec_texts") or (isinstance(ocr_result, dict) and "rec_texts" in ocr_result):
            rec_texts = ocr_result.get("rec_texts", []) if isinstance(ocr_result, dict) else getattr(ocr_result,
                                                                                                     "rec_texts", [])
            dt_polys = ocr_result.get("dt_polys", []) if isinstance(ocr_result, dict) else getattr(ocr_result,
                                                                                                   "dt_polys", [])
            rec_scores = ocr_result.get("rec_scores", []) if isinstance(ocr_result, dict) else getattr(ocr_result,
                                                                                                       "rec_scores", [])

            for idx, text in enumerate(rec_texts):
                box = dt_polys[idx] if idx < len(dt_polys) else []
                if hasattr(box, 'tolist'):
                    box = box.tolist()
                score = float(rec_scores[idx]) if idx < len(rec_scores) else 0.0
                if not cls._accept_score(score):
                    continue

                blocks.append(Block(
                    content_type="text",
                    layout_type="paragraph",
                    bbox=cls._convert_poly_to_xyxy(box),
                    content=text,
                    score=score,
                    provenance=Provenance(detector="ocr", recognizer="ocr")
                ))

        # Format 2: PaddleOCR Native Style (List)
        elif isinstance(ocr_result, list):
            for line in ocr_result:
                if not line:
                    continue
                box = line[0] if len(line) > 0 else []
                text_info = line[1] if len(line) > 1 else ""

                text, score = "", 0.0
                if isinstance(text_info, (tuple, list)) and len(text_info) >= 2:
                    text, score = str(text_info[0]), float(text_info[1])
                elif isinstance(text_info, str):
                    text = text_info
                elif isinstance(text_info, (tuple, list)) and len(text_info) == 1:
                    text = str(text_info[0])

                if not cls._accept_score(score):
                    continue

                blocks.append(Block(
                    content_type="text",
                    layout_type="paragraph",
                    bbox=cls._convert_poly_to_xyxy(box),
                    content=text,
                    score=score,
                    provenance=Provenance(detector="ocr", recognizer="ocr")
                ))

        return blocks


class LayoutAdapter:
    """Adapter for pipeline.predict() layout analysis outputs."""

    @staticmethod
    def _map_label(label: str) -> tuple:
        """Maps layout labels to (content_type, layout_type)."""
        label = label.lower()
        if label == 'text':
            return "text", "paragraph"
        elif label in ['paragraph_title', 'title']:
            return "text", "title"
        elif label in ['table', 'figure']:
            return label, label
        elif label in ['equation', 'formula']:
            return "formula", "display_formula"
        return "text", "paragraph"

    @classmethod
    def parse(cls, raw_results: Any) -> List[Block]:
        blocks = []
        if not raw_results or len(raw_results) == 0:
            return blocks

        result = raw_results[0]
        layout_boxes = result.get("layout_det_res", {}).get("boxes", [])

        for box in layout_boxes:
            # Handle both 'coordinate' and 'bbox' keys based on different Paddle versions
            coord = box.get("coordinate", box.get("bbox", []))
            if len(coord) != 4:
                continue

            content_type, layout_type = cls._map_label(box.get("label", ""))

            score = float(box.get("score", 1.0))
            blocks.append(Block(
                content_type=content_type,
                layout_type=layout_type,
                bbox=[float(v) for v in coord],
                score=score,
                provenance=Provenance(detector="layout", recognizer="none")
            ))

        return blocks


class FormulaAdapter:
    """Adapter for pure_formula_model.predict() outputs."""

    @classmethod
    def parse(cls, raw_results: List[Any], bboxes: List[List[float]]) -> List[Block]:
        """
        Since formula recognition usually runs on cropped regions,
        this adapter pairs the recognition results with their original bounding boxes.
        """
        blocks = []
        if not raw_results:
            return blocks

        for idx, res in enumerate(raw_results):
            text, score = extract_formula_result(res)

            # Fallback coordinate assignment
            bbox = getattr(res, 'original_bbox', None)
            if bbox is None and idx < len(bboxes):
                bbox = bboxes[idx]
            if bbox is None:
                bbox = [0.0, 0.0, 0.0, 0.0]

            blocks.append(Block(
                id=idx + 1,
                content_type="formula",
                layout_type="inline_formula",
                bbox=[float(v) for v in bbox],
                content=text,
                score=score,
                provenance=Provenance(detector="layout", recognizer="formula_rec")
            ))

        return blocks
