"""Backward-compatible OCR entry point.

The implementation is decomposed into focused modules; existing imports from
``ocr.paddleEnter`` continue to work.
"""
from __future__ import annotations
import os
import cv2
import traceback
from common.common_utils import collect_image_files, output_json_path_for_image
from common.image_processor import ImageProcessor
from ocr.model_manager import model_manager
from ocr.adapter import OcrAdapter
from .tables import extract_grids
from .ocr_config import *
from .ocr_signals import *
from .mixed_formula import *
from .code_detection import *
from .formula_recovery import *
from .sparse_formula import *
from .postprocess import *

def ocr_single_image(ocr, image_path, output_json_path, merge_breaks=True, enhance=False, enhance_mode="unsharp"):
    """对单张图片做 OCR，并进行轻量代码/疑似公式后处理。"""
    if not os.path.exists(image_path):
        print(f"错误: 图片文件 '{image_path}' 不存在")
        return False

    try:
        img = cv2.imread(image_path)
        if img is None:
            print(f"错误: 无法读取图片 '{image_path}'")
            return False

        if enhance:
            mode = str(enhance_mode or "unsharp").strip().lower()
            if mode == "contrast":
                img = ImageProcessor.preprocess(img, mode="contrast", use_unsharp=False)
            elif mode in {"adaptive_threshold", "binarize"}:
                img = ImageProcessor.preprocess(img, mode="adaptive_threshold", use_unsharp=False)
            else:
                img = ImageProcessor.preprocess(img, mode="none", use_unsharp=True)

        if hasattr(ocr, "ocr"):
            result = ocr.ocr(img)
        else:
            result = ocr.predict(img)

        blocks = OcrAdapter.parse(result)
        blocks, tables = extract_grids(img, blocks)
        blocks = postprocess_ocr_blocks(blocks) + tables
        merged_text = merge_blocks_to_text(blocks, merge_breaks=merge_breaks)

        output_dir = os.path.dirname(output_json_path)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
        save_as_json(output_json_path, blocks, merged_text=merged_text)

        print(f"成功: {os.path.basename(image_path)} -> {output_json_path}")
        return True

    except Exception as exc:
        print(f"处理 {image_path} 时出错: {exc}")
        traceback.print_exc()
        return False

def batch_ocr(input_dir, output_dir=None, pattern=r"^\d+\.png$", recursive=False,
              merge_breaks=True, enhance=False, enhance_mode="unsharp", model_type="mobile",
              custom_det_path=None, custom_rec_path=None):
    """批量 OCR 处理。"""
    if output_dir is None:
        output_dir = input_dir
    else:
        os.makedirs(output_dir, exist_ok=True)

    image_files = collect_image_files(input_dir, pattern=pattern, recursive=recursive)

    if not image_files:
        print(f"在 {input_dir} 中没有找到匹配 {pattern} 的图片")
        return

    ocr = model_manager.get_ocr_model(model_type, custom_det_path, custom_rec_path)
    success_count = 0
    for img_path in image_files:
        json_path = output_json_path_for_image(
            img_path,
            input_dir=input_dir,
            output_dir=output_dir,
            suffix="_ocr.json",
            recursive=recursive,
        )

        if ocr_single_image(
            ocr,
            img_path,
            json_path,
            merge_breaks=merge_breaks,
            enhance=enhance,
            enhance_mode=enhance_mode,
        ):
            success_count += 1

    print(f"批量处理完成：成功 {success_count} / 总 {len(image_files)}")
