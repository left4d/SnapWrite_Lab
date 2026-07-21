from typing import Any, Dict, Optional, Tuple

import cv2
import numpy as np


class ImageProcessor:

    # 🌟 核心改动 1：融合配置字典，找回老版的精度参数
    CONFIG = {
        "formula": {
            "pad_x_ratio": 0.03,  # 恢复老版的 3%
            "pad_y_ratio": 0.06,  # 恢复老版的 6%
            "target_h": 96,  # 高分辨率
            "min_w": 32,
            "add_border": 1,
            "preprocess": "none",
            "use_unsharp": True,  # 恢复老版：默认开启锐化增强边缘
        },
        "text": {
            "pad_x_ratio": 0.01,
            "pad_y_ratio": 0.02,
            "target_h": 48,
            "min_w": 24,
            "add_border": 0,
            "preprocess": "none",
            "use_unsharp": False,  # 纯文本通常不需要过强锐化
        },
    }

    @staticmethod
    def _safe_bbox(bbox, w_img: int, h_img: int) -> Tuple[int, int, int, int]:
        """防御性边界计算，防止裁剪越界崩溃 (来自新版)"""
        if bbox is None or len(bbox) != 4:
            return 0, 0, 0, 0
        x1, y1, x2, y2 = [float(v) for v in bbox]
        if x2 < x1:
            x1, x2 = x2, x1
        if y2 < y1:
            y1, y2 = y2, y1
        x1 = max(0, min(w_img, int(np.floor(x1))))
        y1 = max(0, min(h_img, int(np.floor(y1))))
        x2 = max(0, min(w_img, int(np.ceil(x2))))
        y2 = max(0, min(h_img, int(np.ceil(y2))))
        return x1, y1, x2, y2

    @staticmethod
    def crop_and_pad(
            img,
            bbox,
            pad_x_ratio: float = 0.0,
            pad_y_ratio: float = 0.0,
            pad_factor: float = 1.0,
            min_pad: int = 1,
    ):
        """核心裁剪与动态 Padding，融合了安全控制 (来自新版)"""
        if img is None or getattr(img, "size", 0) == 0:
            return np.zeros((0, 0, 3), dtype=np.uint8), [0, 0, 0, 0]

        h_img, w_img = img.shape[:2]
        x1, y1, x2, y2 = ImageProcessor._safe_bbox(bbox, w_img, h_img)
        box_w = x2 - x1
        box_h = y2 - y1
        if box_w <= 0 or box_h <= 0:
            return np.zeros((0, 0, 3), dtype=np.uint8), [x1, y1, x2, y2]

        pad_x = int(max(min_pad, box_w * pad_x_ratio * pad_factor)) if pad_x_ratio > 0 else 0
        pad_y = int(max(min_pad, box_h * pad_y_ratio * pad_factor)) if pad_y_ratio > 0 else 0

        px1 = max(0, x1 - pad_x)
        py1 = max(0, y1 - pad_y)
        px2 = min(w_img, x2 + pad_x)
        py2 = min(h_img, y2 + pad_y)
        return img[py1:py2, px1:px2], [px1, py1, px2, py2]

    @staticmethod
    def normalize_height(img, target_h: Optional[int]):
        """保持宽高比的高度归一化 (来自新版)"""
        if img is None or img.size == 0 or not target_h:
            return img
        h, w = img.shape[:2]
        if h <= 0 or w <= 0 or h == target_h:
            return img
        scale = target_h / float(h)
        target_w = max(1, int(round(w * scale)))
        interpolation = cv2.INTER_AREA if target_h < h else cv2.INTER_LINEAR
        return cv2.resize(img, (target_w, target_h), interpolation=interpolation)

    @staticmethod
    def ensure_min_width(img, min_w: int = 32):
        if img is None or img.size == 0 or min_w <= 0:
            return img
        h, w = img.shape[:2]
        if w >= min_w:
            return img
        left = (min_w - w) // 2
        right = min_w - w - left
        return cv2.copyMakeBorder(img, 0, 0, left, right, cv2.BORDER_CONSTANT, value=(255, 255, 255))

    @staticmethod
    def add_white_border(img, border: int = 0):
        if img is None or img.size == 0 or border <= 0:
            return img
        return cv2.copyMakeBorder(img, border, border, border, border, cv2.BORDER_CONSTANT, value=(255, 255, 255))

    @staticmethod
    def _to_bgr(img):
        if img is None or img.size == 0:
            return img
        if len(img.shape) == 2:
            return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        return img

    @staticmethod
    def _to_gray(img):
        if img is None or img.size == 0 or len(img.shape) == 2:
            return img
        return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    @staticmethod
    def apply_unsharp_mask(img, amount: float = 1.25, blur_amount: float = -0.25):
        """图像增强：USM 锐化 (参数微调，避免噪点过曝)"""
        if img is None or img.size == 0:
            return img
        blur = cv2.GaussianBlur(img, (3, 3), 1.0)
        return cv2.addWeighted(img, amount, blur, blur_amount, 0)

    @staticmethod
    def enhance_contrast(img):
        if img is None or img.size == 0:
            return img
        gray = ImageProcessor._to_gray(img)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        return ImageProcessor._to_bgr(clahe.apply(gray))

    @staticmethod
    def adaptive_threshold(img):
        if img is None or img.size == 0:
            return img
        gray = ImageProcessor._to_gray(img)
        binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11)
        return ImageProcessor._to_bgr(binary)

    @staticmethod
    def preprocess(img, mode: str = "none", use_unsharp: bool = False):
        if img is None or img.size == 0:
            return img
        if mode == "gray":
            img = ImageProcessor._to_bgr(ImageProcessor._to_gray(img))
        elif mode == "contrast":
            img = ImageProcessor.enhance_contrast(img)
        elif mode in {"adaptive_threshold", "binarize"}:
            img = ImageProcessor.adaptive_threshold(img)

        # 🌟 恢复 USM 锐化调用
        if use_unsharp:
            img = ImageProcessor.apply_unsharp_mask(img)
        return img

    @classmethod
    def process_region(
            cls,
            img,
            bbox,
            task_type: str = "formula",
            pad_factor: float = 1.0,
            strategy: Optional[Dict[str, Any]] = None,
    ):
        """
        [主入口] 完美结合了新版策略注入和老版默认高精度配置。
        外部调用（如重试引擎）可以通过 strategy 字典动态覆盖此处配置。
        """
        cfg = dict(cls.CONFIG.get(task_type, cls.CONFIG["formula"]))
        if strategy:
            cfg.update({k: v for k, v in strategy.items() if v is not None})

        # 1. 裁剪与 Padding
        crop_img, padded_bbox = cls.crop_and_pad(
            img,
            bbox,
            pad_x_ratio=float(cfg.get("pad_x_ratio", 0.0)),
            pad_y_ratio=float(cfg.get("pad_y_ratio", 0.0)),
            pad_factor=float(cfg.get("pad_factor", pad_factor)),
            min_pad=int(cfg.get("min_pad", 1)),
        )
        if crop_img is None or crop_img.size == 0:
            return crop_img, padded_bbox

        # 2. 高分辨率归一化 (96px)
        crop_img = cls.normalize_height(crop_img, cfg.get("target_h"))

        # 3. 增强处理 (默认开启 USM)
        crop_img = cls.preprocess(
            crop_img,
            mode=str(cfg.get("preprocess", "none")),
            use_unsharp=bool(cfg.get("use_unsharp", False)),
        )

        # 4. 后处理兜底
        crop_img = cls.ensure_min_width(crop_img, int(cfg.get("min_w", 0) or 0))
        crop_img = cls.add_white_border(crop_img, int(cfg.get("add_border", 0) or 0))
        crop_img = cls._to_bgr(crop_img)

        return np.ascontiguousarray(crop_img), padded_bbox

    @staticmethod
    def generate_batches(data_list, batch_size):
        for i in range(0, len(data_list), batch_size):
            yield data_list[i:i + batch_size]