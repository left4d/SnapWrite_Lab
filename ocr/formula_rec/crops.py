"""Candidate image preparation and formula-model retry behavior."""
from __future__ import annotations

import cv2
from common.formula_utils import validate_formula_result
from common.common_utils import safe_predict_batch
from common.image_processor import ImageProcessor
from ocr.retry_engine import RetryEngine
from .config import *
from . import config as formula_config

class FormulaCropMixin:
    @staticmethod
    def _stitch_formula_segments(img, segments, pad_factor=1.0, mode="horizontal"):
        """将跨行公式的多个局部区域拼成一个干净公式图，避免矩形并集吃进两侧中文正文。"""
        segment_crops = []
        padded_boxes = []
        ordered_segments = sorted(segments, key=lambda b: (b[1], b[0]))
        img_h, img_w = img.shape[:2]
        for idx, seg in enumerate(ordered_segments):
            x1, y1, x2, y2 = [float(v) for v in seg]
            h = max(1.0, y2 - y1)
            # 跨行分段的左右边界通常紧邻中文；只做极小水平 padding，
            # 垂直方向适度留白，避免把“为/请/其中”等正文带入公式模型。
            pad_y = max(4.0, 0.08 * h * max(float(pad_factor), 1.0))
            pad_x = max(1.0, 0.015 * h * max(float(pad_factor), 1.0))
            px1 = max(0, int(x1 - pad_x))
            py1 = max(0, int(y1 - pad_y))
            px2 = min(img_w, int(x2 + pad_x + 0.999))
            py2 = min(img_h, int(y2 + pad_y + 0.999))
            crop = img[py1:py2, px1:px2]
            if crop is None or getattr(crop, "size", 0) == 0:
                continue
            segment_crops.append(crop)
            padded_boxes.append([float(px1), float(py1), float(px2), float(py2)])
        if not segment_crops:
            return None, padded_boxes
        if len(segment_crops) == 1:
            return segment_crops[0], padded_boxes

        import numpy as np
        if mode == "vertical":
            target_w = max(c.shape[1] for c in segment_crops)
            gap = max(6, int(round(sum(c.shape[0] for c in segment_crops) / len(segment_crops) * 0.08)))
            canvas_h = sum(c.shape[0] for c in segment_crops) + gap * (len(segment_crops) - 1)
            canvas = np.full((canvas_h, target_w, 3), 255, dtype=np.uint8)
            y = 0
            for c in segment_crops:
                x = (target_w - c.shape[1]) // 2
                canvas[y:y + c.shape[0], x:x + c.shape[1]] = c
                y += c.shape[0] + gap
            return canvas, padded_boxes

        # 默认水平拼接：把“上一行尾部 + 下一行头部”恢复成单行公式。
        target_h = max(c.shape[0] for c in segment_crops)
        normalized = []
        for c in segment_crops:
            if c.shape[0] != target_h:
                scale = target_h / max(c.shape[0], 1)
                c = cv2.resize(c, (max(1, int(round(c.shape[1] * scale))), target_h))
            normalized.append(c)
        gap = max(8, int(round(target_h * 0.12)))
        canvas_w = sum(c.shape[1] for c in normalized) + gap * (len(normalized) - 1)
        canvas = np.full((target_h, canvas_w, 3), 255, dtype=np.uint8)
        x = 0
        for c in normalized:
            canvas[:, x:x + c.shape[1]] = c
            x += c.shape[1] + gap
        return canvas, padded_boxes

    def _build_crops(self, img, candidates, pad_factor):
        crops, metas = [], []
        for cand in candidates:
            if cand.segments:
                crop, padded = self._stitch_formula_segments(
                    img, cand.segments, pad_factor=pad_factor, mode=cand.stitch_mode
                )
                if crop is None:
                    crop, padded_box = ImageProcessor.process_region(
                        img, cand.bbox, task_type="formula", pad_factor=pad_factor
                    )
                    padded = [padded_box]
                crops.append(crop)
                metas.append({
                    "orig": cand.bbox,
                    "segments": cand.segments,
                    "padded_segments": padded,
                    "stitch_mode": cand.stitch_mode,
                })
                continue

            crop, padded = ImageProcessor.process_region(
                img, cand.bbox, task_type="formula", pad_factor=pad_factor
            )
            crops.append(crop)
            metas.append({"orig": cand.bbox, "padded": padded})
        return crops, metas

    def _run_formula_with_retry(self, crops, metas):
        def predict_batch(x):
            return safe_predict_batch(x, self.formula_model.predict, label="公式批量识别")

        def validate(res):
            return validate_formula_result(res)

        def regenerate(indices, pad_factor):
            out_crops, out_meta = [], []
            for idx in indices:
                cand = self._candidates[idx]
                # 修复：cand["source"] 改为 cand.source，cand["bbox"] 改为 cand.bbox
                current_pad = pad_factor if cand.source == "layout" else 1.2
                if cand.segments:
                    crop, padded = self._stitch_formula_segments(
                        self._img, cand.segments, pad_factor=current_pad, mode=cand.stitch_mode
                    )
                    out_crops.append(crop)
                    out_meta.append({
                        "orig": cand.bbox,
                        "segments": cand.segments,
                        "padded_segments": padded,
                        "stitch_mode": cand.stitch_mode,
                    })
                else:
                    crop, padded = ImageProcessor.process_region(
                        self._img, cand.bbox, task_type="formula", pad_factor=current_pad
                    )
                    out_crops.append(crop)
                    out_meta.append({"orig": cand.bbox, "padded": padded})
            return out_crops, out_meta

        return RetryEngine.run_batch(
            initial_crops=crops,
            initial_meta=metas,
            predict_batch=predict_batch,
            validate=validate,
            regenerate=regenerate,
            initial_pad=formula_config.FORMULA_REC_CROP_PAD,
            retry_pads=[max(2.0, formula_config.FORMULA_REC_CROP_PAD * 1.7)] if formula_config.FORMULA_REC_RETRY_ON_INVALID else []
        )
