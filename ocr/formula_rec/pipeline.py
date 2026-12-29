"""Layout/formula recognition pipeline orchestration."""
from __future__ import annotations

import os
import time
from typing import List

import cv2

from common.common_utils import collect_image_files, load_blocks_json, output_json_path_for_image, write_blocks_json
from common.schemas import Block
from ocr.model_manager import model_manager
from ocr.adapter import LayoutAdapter
from ocr.paddleEnter import postprocess_ocr_blocks
from .config import *
from . import config as formula_config
from .candidate import CandidateBuilder
from .crops import FormulaCropMixin
from .results import FormulaResultMixin


def _write_layout_json(blocks: List[Block], output_json_path: str) -> None:
    blocks.sort(key=lambda b: (b.bbox[1] if b.bbox else 0, b.bbox[0] if b.bbox else 0))
    write_blocks_json(output_json_path, blocks, indent=2)


class LayoutFormulaPipeline(FormulaCropMixin, FormulaResultMixin):
    def __init__(self, pipeline, formula_model):
        self.pipeline = pipeline
        self.formula_model = formula_model
        # 候选构建器（可使用全局配置，也可通过参数覆盖）
        self.candidate_builder = CandidateBuilder(
            use_ocr=formula_config.FORMULA_REC_USE_OCR_CANDIDATES,
            max_candidates=FORMULA_REC_MAX_CANDIDATES,
            dedup_iou=FORMULA_REC_DEDUP_IOU
        )
        # 运行过程中缓存的数据
        self._img = None
        self._candidates = None

    def run(self, image_path: str, output_json_path: str) -> bool:
        t0 = time.perf_counter()

        # 1. 读取图像
        self._img = cv2.imread(image_path)
        if self._img is None:
            return False

        # 2. Layout 检测
        layout_blocks = self._run_layout(image_path)
        base_blocks, formula_blocks = self._split_layout(layout_blocks)

        # 3. 仅在启用 OCR 补召回时读取 OCR JSON；默认速度优先，避免无意义磁盘 IO。
        ocr_blocks, text_boxes, all_ocr_blocks = self._load_ocr(output_json_path) if self.candidate_builder.use_ocr else ([], [], [])

        # 4. 构建候选框（融合 Layout 和 OCR 公式框，并进行文字避让）
        self._candidates = self.candidate_builder.build(
            layout_formula_blocks=formula_blocks,
            ocr_formula_blocks=ocr_blocks,
            text_boxes=text_boxes,
            image_shape=self._img.shape,
            layout_text_blocks=base_blocks,
            ocr_all_blocks=all_ocr_blocks,
        )

        # 如果没有候选框，直接输出 base_blocks
        if not self._candidates:
            self._write(base_blocks, output_json_path)
            print(f"成功: {os.path.basename(image_path)}（无公式候选）")
            return True

        # 5. 裁剪候选区域
        crops, metas = self._build_crops(self._img, self._candidates, pad_factor=formula_config.FORMULA_REC_CROP_PAD)

        # # 6. 公式识别（含重试）
        # results = self._run_formula_with_retry(crops, metas)
        #
        # # 7. 转换为 Block
        # formula_blocks = self._to_blocks(results, self._candidates)
        #
        # # =====================================================================
        # # 新增逻辑：清理被成功转换为公式的原始 base text block
        # # 找出所有通过 layout_text_math 渠道成功识别的公式的 bbox
        # # =====================================================================
        # converted_bboxes = [
        #     normalize_bbox(fb.bbox) for fb in formula_blocks
        #     if getattr(fb, "metadata", {}).get("formula_candidate_source") == "layout_text_math"
        #        and getattr(fb, "bbox", None)
        # ]
        #
        # if converted_bboxes:
        #     filtered_base_blocks = []
        #     for bb in base_blocks:
        #         bb_box = normalize_bbox(getattr(bb, "bbox", []))
        #         is_converted = False
        #         if bb_box:
        #             for cb_box in converted_bboxes:
        #                 # 如果原始文本框和生成的公式框几乎完全重合（IOU > 0.95），则说明它已被转为公式
        #                 if cb_box and get_iou(bb_box, cb_box) > 0.98:
        #                     is_converted = True
        #                     break
        #         if not is_converted:
        #             filtered_base_blocks.append(bb)
        #     # 用过滤后的 base_blocks 替换原有的
        #     base_blocks = filtered_base_blocks
        # # =====================================================================
        #
        # # 8. 合并并输出
        # self._write(base_blocks + formula_blocks, output_json_path)

        # 6. 公式识别（含重试）
        results = self._run_formula_with_retry(crops, metas)

        # 7. 转换为 Block
        formula_blocks = self._to_blocks(results, self._candidates)

        # 8. 合并并输出
        self._write(base_blocks + formula_blocks, output_json_path)

        if FORMULA_REC_VERBOSE_TIMING:
            elapsed = time.perf_counter() - t0
            print(f"成功: {os.path.basename(image_path)}，公式候选 {len(self._candidates)} 个，用时 {elapsed:.2f}s")
        else:
            print(f"成功: {os.path.basename(image_path)}，公式候选 {len(self._candidates)} 个")
        return True

    def _run_layout(self, image_path):
        raw = self.pipeline.predict(image_path)
        return LayoutAdapter.parse(raw)

    def _split_layout(self, blocks):
        base = [b for b in blocks if not b.is_formula]
        formula = [b for b in blocks if b.is_formula]
        return base, formula

    def _load_ocr(self, output_json_path):
        ocr_json = output_json_path.replace("_layout.json", "_ocr.json")
        if not os.path.exists(ocr_json):
            return [], [], []

        blocks = load_blocks_json(ocr_json)

        # 防御性再跑一次 OCR 后处理：
        # 避免旧 OCR JSON 中数学碎片仍是 text，导致 FormulaRec 完全拿不到公式候选。
        blocks = postprocess_ocr_blocks([b for b in blocks if b.content_type != "table"])

        text_boxes = []
        ocr_formula_blocks = []
        for b in blocks:
            if not getattr(b, "bbox", None):
                continue
            if getattr(b, "is_text", False) or getattr(b, "is_code", False):
                text_boxes.append(b.bbox)
            if self.candidate_builder.use_ocr and getattr(b, "is_formula", False) and not getattr(b, "is_code", False):
                ocr_formula_blocks.append(b)
        return ocr_formula_blocks, text_boxes, blocks

    def _write(self, blocks, path):
        _write_layout_json(blocks, path)

def batch_layout(input_dir, output_dir=None, pattern=r"^\d+\.png$", recursive=False, skip_existing=False):
    if output_dir is None:
        output_dir = input_dir
    else:
        os.makedirs(output_dir, exist_ok=True)

    image_files = collect_image_files(input_dir, pattern=pattern, recursive=recursive)

    if not image_files:
        print(f"在 {input_dir} 中没有找到匹配 {pattern} 的图片")
        return

    pipeline = model_manager.get_pipeline_model()
    pure_formula_model = model_manager.get_pure_formula_model()
    pipeline_obj = LayoutFormulaPipeline(pipeline, pure_formula_model)   # 实例化一次，复用模型

    success_count = 0

    for img_path in image_files:
        json_path = output_json_path_for_image(
            img_path,
            input_dir=input_dir,
            output_dir=output_dir,
            suffix="_layout.json",
            recursive=recursive,
        )

        if skip_existing and os.path.exists(json_path):
            print(f"跳过已存在结果: {os.path.basename(json_path)}")
            success_count += 1
            continue

        if pipeline_obj.run(img_path, json_path):
            success_count += 1

    print(f"批量版面分析完成：成功 {success_count} / 总 {len(image_files)}")
